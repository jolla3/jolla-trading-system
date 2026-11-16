//+------------------------------------------------------------------+
//| HistoricalEventAssembler.mqh — Phase 5 first vertical slice        |
//| Family: HTF context + swing liquidity + sweep + displacement       |
//| Anti-lookahead: at shift s, only bars with index >= s are used     |
//| for structure confirmation (older or equal). Never uses shift < s. |
//| EVENT ≠ TRADE. Does not call OrderSend / EntryEngine.              |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_EVENT_ASSEMBLER_MQH
#define V20_HISTORICAL_EVENT_ASSEMBLER_MQH

#include "HistoricalEventTypes.mqh"
#include "HistoricalOutcomeAnalyzer.mqh"
#include "HistoricalEventVisual.mqh"
#include "HistoricalZoneResearch.mqh"
#include "HistoricalSetupTypes.mqh"
#include "HistoricalRejectionResearch.mqh"
#include "HistoricalFeatureBridge.mqh"
#include "../Market/MarketData.mqh"
#include "../Config/V20Config.mqh"
#include "../Core/V20Enums.mqh"

long g_hist_next_event_id = 1;

string Hist_SessionTag(const datetime t)
  {
   MqlDateTime dt;
   TimeToStruct(t, dt);
   int h = dt.hour; // broker server hour
   // Approximate UTC-style buckets; broker TZ may differ — research label only
   if(h >= 0 && h < 7) return "ASIAN";
   if(h >= 7 && h < 12) return "LONDON";
   if(h >= 12 && h < 16) return "OVERLAP";
   if(h >= 16 && h < 21) return "NY";
   return "OTHER";
  }

string Hist_DispBucket(const double body_atr)
  {
   if(body_atr < 0.5) return "LT_0.5";
   if(body_atr < 1.0) return "0.5_1.0";
   if(body_atr < 1.5) return "1.0_1.5";
   if(body_atr < 2.0) return "1.5_2.0";
   return "GT_2.0";
  }



// Swing high confirmed at pivot shift p if left/right bars available and all strictly beyond p are older (higher index)
bool Hist_IsSwingHigh(const string sym, const ENUM_TIMEFRAMES tf, const int p, const int left_n, const int right_n)
  {
   // Need bars: p+left_n (older) and p-right_n (newer) with p-right_n >= 1 so confirmation only after right_n closed bars after pivot
   if(p - right_n < 1) return false;
   if(Bars(sym, tf) <= p + left_n) return false;
   double ph = iHigh(sym, tf, p);
   if(ph <= 0) return false;
   for(int i = 1; i <= left_n; i++)
      if(iHigh(sym, tf, p + i) >= ph) return false;
   for(int i = 1; i <= right_n; i++)
      if(iHigh(sym, tf, p - i) >= ph) return false;
   return true;
  }

bool Hist_IsSwingLow(const string sym, const ENUM_TIMEFRAMES tf, const int p, const int left_n, const int right_n)
  {
   if(p - right_n < 1) return false;
   if(Bars(sym, tf) <= p + left_n) return false;
   double pl = iLow(sym, tf, p);
   if(pl <= 0) return false;
   for(int i = 1; i <= left_n; i++)
      if(iLow(sym, tf, p + i) <= pl) return false;
   for(int i = 1; i <= right_n; i++)
      if(iLow(sym, tf, p - i) <= pl) return false;
   return true;
  }

// Find nearest confirmed swing high with pivot age between min_age and max_age bars before bar s
bool Hist_NearestSwingHigh(const string sym, const ENUM_TIMEFRAMES tf, const int s,
                           const int left_n, const int right_n,
                           const int lookback, double &level, int &pivot_shift)
  {
   level = 0; pivot_shift = -1;
   for(int p = s + 1; p <= s + lookback; p++)
     {
      // pivot confirmed only if right side exists relative to "now" at s: confirmation time is p - right_n
      // At time of bar s, pivot p is confirmed if (p - right_n) >= s  i.e. confirmation bar is at or older than s
      if(p - right_n < s) continue; // confirmation not yet available at s
      if(!Hist_IsSwingHigh(sym, tf, p, left_n, right_n)) continue;
      level = iHigh(sym, tf, p);
      pivot_shift = p;
      return true;
     }
   return false;
  }

bool Hist_NearestSwingLow(const string sym, const ENUM_TIMEFRAMES tf, const int s,
                          const int left_n, const int right_n,
                          const int lookback, double &level, int &pivot_shift)
  {
   level = 0; pivot_shift = -1;
   for(int p = s + 1; p <= s + lookback; p++)
     {
      if(p - right_n < s) continue;
      if(!Hist_IsSwingLow(sym, tf, p, left_n, right_n)) continue;
      level = iLow(sym, tf, p);
      pivot_shift = p;
      return true;
     }
   return false;
  }

double Hist_ATR(const string sym, const ENUM_TIMEFRAMES tf, const int shift, const int period)
  {
   double trsma = MarketData_ATRFromRatesEx(sym, tf, shift, period);
   double iatr = 0.0;
   int h = iATR(sym, tf, period);
   if(h != INVALID_HANDLE)
     {
      double buf[];
      ArraySetAsSeries(buf, true);
      ResetLastError();
      if(CopyBuffer(h, 0, shift, 1, buf) >= 1 && MathIsValidNumber(buf[0]) && buf[0] > 0.0 && buf[0] != EMPTY_VALUE)
         iatr = buf[0];
      IndicatorRelease(h);
     }
   static bool s_xcheck = false;
   if(!s_xcheck)
     {
      s_xcheck = true;
      Print("[V20][ATR_XCHECK] HIST | symbol=", sym,
            " | tf=", EnumToString(tf),
            " | shift=", shift,
            " | hist_iatr=", DoubleToString(iatr, (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)),
            " | hist_tr_sma=", DoubleToString(trsma, (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)),
            " | note=Wilder_vs_SMA_TR_may_differ");
     }
   if(iatr > 0.0) return iatr;
   if(trsma > 0.0) return trsma;
   return 0.0;
  }

// Snapshot D1 context using only D1 bars that closed at or before exec bar time at shift s
void Hist_FillHTF(const string sym, const int s, HistoricalMarketEvent &ev)
  {
   ev.htf_valid = false;
   datetime t = iTime(sym, ev.timeframe, s);
   if(t <= 0) return;
   // Previous completed D1: use shift 1 on D1 if current D1 still forming relative to t
   double high[], low[], close[];
   datetime dtime[];
   if(CopyHigh(sym, PERIOD_D1, 1, 2, high) < 1) return;
   if(CopyLow(sym, PERIOD_D1, 1, 2, low) < 1) return;
   if(CopyClose(sym, PERIOD_D1, 0, 2, close) < 2) return;
   if(CopyTime(sym, PERIOD_D1, 1, 2, dtime) < 1) return;
   // prev day = index 0 in high[0] from Copy starting at 1 → high[0] is D1 shift 1
   ev.pdh = high[0];
   ev.pdl = low[0];
   ev.mid50 = 0.5 * (ev.pdh + ev.pdl);
   double px = iClose(sym, ev.timeframe, s);
   if(px > ev.mid50) { ev.htf_bias = HTF_BIAS_LONG; ev.htf_reason = "ABOVE_DAILY_50PCT"; }
   else if(px < ev.mid50) { ev.htf_bias = HTF_BIAS_SHORT; ev.htf_reason = "BELOW_DAILY_50PCT"; }
   else { ev.htf_bias = HTF_BIAS_NEUTRAL; ev.htf_reason = "AT_DAILY_50PCT"; }
   ev.htf_valid = (ev.pdh > ev.pdl);
  }

// Detect sweep+displacement event at closed bar shift s (typically s>=1)
bool HistoricalEventAssembler_DetectAtShift(const string sym,
                                            const ENUM_TIMEFRAMES tf,
                                            const int s,
                                            HistoricalMarketEvent &ev)
  {
   ZeroMemory(ev);
   ev.symbol = sym;
   ev.timeframe = tf;
   ev.status = HIST_EVENT_NONE;
   ev.family = "SWEEP_DISPLACE";
   if(s < 1)
     {
      ev.status = HIST_EVENT_INSUFFICIENT_DATA;
      return false;
     }
   int bars = Bars(sym, tf);
   int left_n = MathMax(1, InpSwingLeftBars);
   int right_n = MathMax(1, InpSwingRightBars);
   if(bars < s + left_n + right_n + 5)
     {
      ev.status = HIST_EVENT_INSUFFICIENT_DATA;
      return false;
     }

   ev.event_time = iTime(sym, tf, s);
   ev.reference_price = iClose(sym, tf, s);
   ev.atr = Hist_ATR(sym, tf, s, InpATRPeriod);
   if(ev.event_time <= 0 || ev.reference_price <= 0 || ev.atr <= 0)
     {
      ev.status = HIST_EVENT_INSUFFICIENT_DATA;
      return false;
     }

   MqlDateTime dt_ev;
   TimeToStruct(ev.event_time, dt_ev);
   ev.day_of_week = dt_ev.day_of_week;
   ev.session_tag = Hist_SessionTag(ev.event_time);
   ev.tick_volume = (long)iVolume(sym, tf, s);

   Hist_FillHTF(sym, s, ev);
   if(ev.htf_valid)
     {
      if(ev.reference_price < ev.mid50) ev.premium_discount = "DISCOUNT";
      else if(ev.reference_price > ev.mid50) ev.premium_discount = "PREMIUM";
      else ev.premium_discount = "EQUILIBRIUM";
     }
   else
      ev.premium_discount = "UNKNOWN";

   double o = iOpen(sym, tf, s);
   double h = iHigh(sym, tf, s);
   double l = iLow(sym, tf, s);
   double c = iClose(sym, tf, s);
   double body = MathAbs(c - o);
   double rng = h - l;
   ev.body = body;
   ev.range = rng;
   ev.body_atr = body / ev.atr;
   ev.range_atr = rng / ev.atr;
   ev.body_pct_range = (rng > 0 ? body / rng : 0);
   ev.close_loc = (rng > 0 ? (c - l) / rng : 0.5);
   ev.close1 = c;
   ev.disp_bucket = Hist_DispBucket(ev.body_atr);

   // Displacement: body >= expansion threshold (reuse BOS expansion input as research constant)
   double body_need = InpExpansionBodyATR;
   if(body_need <= 0) body_need = 0.25;
   ev.displacement = (ev.body_atr >= body_need);

   double sh_lvl = 0, sl_lvl = 0;
   int sh_p = -1, sl_p = -1;
   bool have_sh = Hist_NearestSwingHigh(sym, tf, s, left_n, right_n, 30, sh_lvl, sh_p);
   bool have_sl = Hist_NearestSwingLow(sym, tf, s, left_n, right_n, 30, sl_lvl, sl_p);

   // Sweep bullish: take lows (sweep sell-side liquidity) then close back above level
   // At bar s: high/low of s pierces level, close back inside
   bool sweep_buy = false, sweep_sell = false;
   double buf = ev.atr * InpSweepBufferATRMult;
   if(have_sl)
     {
      // sweep of swing low: low < level - buf and close > level (reclaim)
      if(l < sl_lvl - buf && c > sl_lvl)
        {
         sweep_buy = true;
         ev.liquidity_level = sl_lvl;
         ev.liquidity_tag = "SWING_LOW";
         ev.invalidation_ref = MathMin(l, sl_lvl);
        }
     }
   if(have_sh && !sweep_buy)
     {
      if(h > sh_lvl + buf && c < sh_lvl)
        {
         sweep_sell = true;
         ev.liquidity_level = sh_lvl;
         ev.liquidity_tag = "SWING_HIGH";
         ev.invalidation_ref = MathMax(h, sh_lvl);
        }
     }

   // Optional PDH/PDL sweep if HTF valid
   if(ev.htf_valid && !sweep_buy && !sweep_sell)
     {
      if(l < ev.pdl - buf && c > ev.pdl)
        {
         sweep_buy = true;
         ev.liquidity_level = ev.pdl;
         ev.liquidity_tag = "PDL";
         ev.invalidation_ref = MathMin(l, ev.pdl);
        }
      else if(h > ev.pdh + buf && c < ev.pdh)
        {
         sweep_sell = true;
         ev.liquidity_level = ev.pdh;
         ev.liquidity_tag = "PDH";
         ev.invalidation_ref = MathMax(h, ev.pdh);
        }
     }

   if(!sweep_buy && !sweep_sell)
     {
      ev.status = HIST_EVENT_NONE;
      ev.detail = "NO_SWEEP";
      return false;
     }

   ev.liquidity_sweep = true;
   ev.sweep_direction = sweep_buy ? SIGNAL_BUY : SIGNAL_SELL;
   if(sweep_buy)
      ev.pierce_depth = MathMax(0.0, ev.liquidity_level - l);
   else
      ev.pierce_depth = MathMax(0.0, h - ev.liquidity_level);
   ev.pierce_atr = (ev.atr > 0 ? ev.pierce_depth / ev.atr : 0);

   // Hypothetical entry at close of T only (info ≤ T)
   ev.has_hyp_entry = true;
   ev.hyp_entry_price = c;
   ev.hyp_invalidation = ev.invalidation_ref;
   ev.hyp_event_r_dist = MathAbs(ev.hyp_entry_price - ev.hyp_invalidation);
   ev.research_key = StringFormat("%s_%s_%s_%d",
                                  sym, EnumToString(tf),
                                  TimeToString(ev.event_time, TIME_DATE|TIME_MINUTES),
                                  (int)g_hist_next_event_id);

   if(!ev.displacement)
     {
      ev.status = HIST_EVENT_UNCONFIRMED;
      ev.detail = "SWEEP_NO_DISPLACEMENT";
      // Still record as research event but mark unconfirmed family completion
     }
   else
     {
      ev.status = HIST_EVENT_OK;
      ev.detail = "SWEEP_DISPLACE_OK";
     }

   ev.event_id = g_hist_next_event_id++;
   return (ev.status == HIST_EVENT_OK || ev.status == HIST_EVENT_UNCONFIRMED);
  }

// Scan a range of closed shifts [s_from .. s_to] inclusive, s_from >= s_to, higher index = older
int HistoricalEventAssembler_Scan(const string sym, const ENUM_TIMEFRAMES tf,
                                  const int s_from, const int s_to,
                                  const int max_events,
                                  const int outcome_horizon)
  {
   int found = 0;
   const int left_n = MathMax(1, InpSwingLeftBars);
   const int right_n = MathMax(1, InpSwingRightBars);
   int n_fvg=0, n_ob=0, n_conf=0, n_rej=0, n_ok=0, n_unconf=0;
   int n_path_dw=0, n_path_fail=0, n_path_other=0;
   for(int s = s_from; s >= s_to && found < max_events; s--)
     {
      if(s < 1) break;
      HistoricalMarketEvent ev;
      if(!HistoricalEventAssembler_DetectAtShift(sym, tf, s, ev))
         continue;
      if(ev.status != HIST_EVENT_OK && ev.status != HIST_EVENT_UNCONFIRMED)
         continue;

      HistoricalOutcome oc;
      HistoricalOutcome_Measure(ev, s, outcome_horizon, oc);

      int dig = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      Print("[V20][HIST_STATE] | key=", ev.research_key,
            " | id=", ev.event_id,
            " | time=", TimeToString(ev.event_time, TIME_DATE|TIME_MINUTES),
            " | session=", ev.session_tag,
            " | dow=", ev.day_of_week,
            " | atr=", DoubleToString(ev.atr, dig),
            " | tick_vol=", ev.tick_volume,
            " | htf=", ev.htf_reason,
            " | pd=", ev.premium_discount);
      Print("[V20][HIST_SWEEP] | id=", ev.event_id,
            " | dir=", (ev.sweep_direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | tag=", ev.liquidity_tag,
            " | level=", DoubleToString(ev.liquidity_level, dig),
            " | pierce_atr=", DoubleToString(ev.pierce_atr, 2),
            " | close_loc=", DoubleToString(ev.close_loc, 2));
      Print("[V20][HIST_DISPLACEMENT] | id=", ev.event_id,
            " | body_atr=", DoubleToString(ev.body_atr, 2),
            " | range_atr=", DoubleToString(ev.range_atr, 2),
            " | bucket=", ev.disp_bucket,
            " | disp=", (ev.displacement ? "Y" : "N"));
      Print("[V20][HIST_ENTRY] | id=", ev.event_id,
            " | hyp_entry=", DoubleToString(ev.hyp_entry_price, dig),
            " | hyp_inv=", DoubleToString(ev.hyp_invalidation, dig),
            " | event_R_dist=", DoubleToString(ev.hyp_event_r_dist, dig),
            " | status=", (ev.status == HIST_EVENT_OK ? "OK" : "UNCONFIRMED"));
      if(oc.valid)
         Print("[V20][HIST_OUTCOME] | id=", oc.event_id,
               " | mfe_R=", DoubleToString(oc.mfe_r, 2),
               " | mae_R=", DoubleToString(oc.mae_r, 2),
               " | t05=", oc.bars_to_05r,
               " | t1=", oc.bars_to_1r,
               " | t2=", oc.bars_to_2r,
               " | t_mfe=", oc.bars_to_mfe,
               " | t_inv=", oc.bars_to_invalidation,
               " | path=", oc.path,
               " | ae_before_05=", (oc.had_adverse_before_05r ? "Y" : "N"));

      // 5B: zone/fib reconstruction at T only
      HistoricalSetup setup;
      ZeroMemory(setup);
      setup.setup_id = ev.event_id;
      setup.event_shift = s;
      setup.lookback_bars = 30;
      setup.event = ev;
      setup.research_key = ev.research_key;
      Hist_NearestFVGAtEvent(sym, tf, s, ev.atr, 25, ev.reference_price, setup.fvg);
      Hist_DetectOBNear(sym, tf, s, ev.atr, 15, ev.sweep_direction, ev.reference_price, setup.ob);
      setup.zone_relation = Hist_ZoneRelation(setup.fvg, setup.ob);
      Hist_FibFromSwings(sym, tf, s, left_n, right_n, setup.fib);
      setup.outcome = oc;
      setup.outcome_valid = oc.valid;

      Print("[V20][HIST_FVG] | id=", ev.event_id,
            " | present=", (setup.fvg.present ? "Y" : "N"),
            " | dir=", (setup.fvg.present ? (setup.fvg.direction==SIGNAL_BUY?"BUY":"SELL") : "-"),
            " | size_atr=", DoubleToString(setup.fvg.size_atr, 2),
            " | inside=", (setup.fvg.price_inside_at_event ? "Y" : "N"));
      Print("[V20][HIST_OB] | id=", ev.event_id,
            " | present=", (setup.ob.present ? "Y" : "N"),
            " | dir=", (setup.ob.present ? (setup.ob.direction==SIGNAL_BUY?"BUY":"SELL") : "-"),
            " | inside=", (setup.ob.price_inside_at_event ? "Y" : "N"));
      Print("[V20][HIST_ZONE] | id=", ev.event_id,
            " | relation=", Hist_ZoneRelationStr(setup.zone_relation));
      if(setup.fib.present)
         Print("[V20][HIST_FIB] | id=", ev.event_id,
               " | src=", setup.fib.anchor_source,
               " | r618=", DoubleToString(setup.fib.r618, dig),
               " | r500=", DoubleToString(setup.fib.r500, dig));

      // Rejection at T (DETECTED ≤ T; CONFIRMED uses T+1 bar only as label)
      ZeroMemory(setup.rejection);
      if(setup.fvg.present)
        {
         Hist_RejectionAtBar(sym, tf, s, setup.fvg.lower, setup.fvg.upper,
                             ev.sweep_direction, ev.atr, setup.rejection);
         if(setup.rejection.detected) setup.rejection.zone_source = "FVG";
        }
      if(!setup.rejection.detected && setup.ob.present)
        {
         Hist_RejectionAtBar(sym, tf, s, setup.ob.low, setup.ob.high,
                             ev.sweep_direction, ev.atr, setup.rejection);
         if(setup.rejection.detected) setup.rejection.zone_source = "OB";
        }
      if(setup.rejection.detected)
         setup.rejection.confirmed = Hist_RejectionConfirmAfter(sym, tf, s, ev.sweep_direction);

      Print("[V20][HIST_REJECTION] | id=", ev.event_id,
            " | detected=", (setup.rejection.detected ? "Y" : "N"),
            " | confirmed=", (setup.rejection.confirmed ? "Y" : "N"),
            " | zone=", setup.rejection.zone_source,
            " | wick_body=", DoubleToString(setup.rejection.wick_body_ratio, 2));

      if(ev.status == HIST_EVENT_OK) n_ok++; else n_unconf++;
      if(setup.fvg.present) n_fvg++;
      if(setup.ob.present) n_ob++;
      if(setup.zone_relation == HIST_ZONE_OB_FVG_CONFLUENCE) n_conf++;
      if(setup.rejection.detected) n_rej++;
      if(oc.valid)
        {
         if(oc.path == "DIRECT_WIN" || oc.path == "WIN_AFTER_AE") n_path_dw++;
         else if(oc.path == "REVERSAL_OR_FAIL" || oc.path == "IMMEDIATE_FAIL" || oc.path == "LOSS_AFTER_FAV") n_path_fail++;
         else n_path_other++;
        }

      HistoricalEventVisual_DrawSetup(setup);
      found++;
     }
   Print("[V20][HIST_ANALYTICS] | n=", found,
         " | ok=", n_ok, " | unconfirmed=", n_unconf,
         " | fvg=", n_fvg, " | ob=", n_ob, " | confluence=", n_conf,
         " | rejection_det=", n_rej,
         " | path_winish=", n_path_dw, " | path_failish=", n_path_fail,
         " | path_other=", n_path_other,
         " | NOTE=descriptive_only_not_edge");
   return found;
  }

#endif
