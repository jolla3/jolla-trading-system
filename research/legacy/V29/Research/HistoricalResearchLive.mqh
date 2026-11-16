//+------------------------------------------------------------------+
//| HistoricalResearchLive.mqh — Phase 5D continuous closed-bar research|
//| NEVER places orders. Incremental; no full rescan every tick.       |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_RESEARCH_LIVE_MQH
#define V20_HISTORICAL_RESEARCH_LIVE_MQH

#include "HistoricalEventAssembler.mqh"
#include "HistoricalOutcomeAnalyzer.mqh"
#include "HistoricalSetupTypes.mqh"
#include "HistoricalZoneResearch.mqh"
#include "HistoricalRejectionResearch.mqh"
#include "HistoricalEventVisual.mqh"
#include "../Config/V20Config.mqh"

#define HIST_LIVE_ACTIVE_MAX 32

struct HistLiveActive
  {
   bool                 used;
   HistoricalMarketEvent ev;
   HistoricalOutcome     oc;
   datetime              last_update;
  };

HistLiveActive g_hist_active[HIST_LIVE_ACTIVE_MAX];
datetime       g_hist_cursor_bar_time = 0;
string         g_hist_cursor_symbol = "";
ENUM_TIMEFRAMES g_hist_cursor_tf = PERIOD_CURRENT;
int            g_hist_live_events = 0;
int            g_hist_live_ok = 0;
int            g_hist_live_unconf = 0;
int            g_hist_live_outcomes_done = 0;
datetime       g_hist_last_analytics = 0;
int            g_hist_live_with_fvg = 0;
int            g_hist_live_with_ob = 0;
int            g_hist_live_with_conf = 0;
int            g_hist_live_with_rej = 0;

void HistLive_ResetCursor()
  {
   g_hist_cursor_bar_time = 0;
   g_hist_cursor_symbol = "";
   g_hist_cursor_tf = PERIOD_CURRENT;
   for(int i = 0; i < HIST_LIVE_ACTIVE_MAX; i++)
      g_hist_active[i].used = false;
  }

int HistLive_FindSlot()
  {
   for(int i = 0; i < HIST_LIVE_ACTIVE_MAX; i++)
      if(!g_hist_active[i].used) return i;
   // recycle oldest
   int oldest = 0;
   datetime ot = g_hist_active[0].last_update;
   for(int i = 1; i < HIST_LIVE_ACTIVE_MAX; i++)
     {
      if(g_hist_active[i].last_update < ot)
        { ot = g_hist_active[i].last_update; oldest = i; }
     }
   return oldest;
  }

bool HistLive_AlreadyTracked(const HistoricalMarketEvent &ev)
  {
   for(int i = 0; i < HIST_LIVE_ACTIVE_MAX; i++)
     {
      if(!g_hist_active[i].used) continue;
      // Same closed bar + same sweep direction = same research event
      if(g_hist_active[i].ev.event_time == ev.event_time &&
         g_hist_active[i].ev.sweep_direction == ev.sweep_direction &&
         g_hist_active[i].ev.symbol == ev.symbol &&
         g_hist_active[i].ev.timeframe == ev.timeframe)
         return true;
     }
   return false;
  }

void HistLive_UpdateOutcomes(const string sym, const ENUM_TIMEFRAMES tf)
  {
   for(int i = 0; i < HIST_LIVE_ACTIVE_MAX; i++)
     {
      if(!g_hist_active[i].used) continue;
      if(g_hist_active[i].ev.symbol != sym) continue;
      if(g_hist_active[i].ev.timeframe != tf) continue;
      if(g_hist_active[i].oc.valid &&
         g_hist_active[i].oc.path != "NO_RESOLUTION" &&
         g_hist_active[i].oc.path != "")
         continue; // already classified

      int sh = iBarShift(sym, tf, g_hist_active[i].ev.event_time, true);
      if(sh < 2) continue; // need bars after T

      HistoricalOutcome oc;
      if(HistoricalOutcome_Measure(g_hist_active[i].ev, sh, InpHistOutcomeHorizon, oc))
        {
         bool was_open = !g_hist_active[i].oc.valid || g_hist_active[i].oc.path == "NO_RESOLUTION";
         g_hist_active[i].oc = oc;
         g_hist_active[i].last_update = TimeCurrent();
         if(was_open && oc.valid && oc.path != "NO_RESOLUTION")
           {
            g_hist_live_outcomes_done++;
            Print("[V20][HIST_OUTCOME] | id=", g_hist_active[i].ev.event_id,
                  " | path=", oc.path,
                  " | mfe_r=", DoubleToString(oc.mfe_r, 3),
                  " | mae_r=", DoubleToString(oc.mae_r, 3),
                  " | t05=", oc.bars_to_05r,
                  " | t1=", oc.bars_to_1r,
                  " | t2=", oc.bars_to_2r,
                  " | NOTE=EVENT_R_research_only");
           }
        }
     }
  }

void HistLive_PrintAnalytics()
  {
   int n_fvg = 0, n_ob = 0, n_rej = 0, n_win = 0, n_fail = 0;
   double sum_mfe = 0, sum_mae = 0;
   int n_oc = 0;
   for(int i = 0; i < HIST_LIVE_ACTIVE_MAX; i++)
     {
      if(!g_hist_active[i].used) continue;
      // lightweight: outcome aggregates only
      if(g_hist_active[i].oc.valid)
        {
         n_oc++;
         sum_mfe += g_hist_active[i].oc.mfe_r;
         sum_mae += g_hist_active[i].oc.mae_r;
         if(StringFind(g_hist_active[i].oc.path, "WIN") >= 0) n_win++;
         if(StringFind(g_hist_active[i].oc.path, "FAIL") >= 0 ||
            StringFind(g_hist_active[i].oc.path, "LOSS") >= 0 ||
            StringFind(g_hist_active[i].oc.path, "REVERSAL") >= 0) n_fail++;
        }
     }
   string sample_note = (g_hist_live_events < 10 ? "INSUFFICIENT_SAMPLE" : "n_ok_for_descriptive");
   Print("[V20][HIST_LIVE_ANALYTICS]",
         " | events_seen=", g_hist_live_events,
         " | ok=", g_hist_live_ok,
         " | unconf=", g_hist_live_unconf,
         " | active_slots=", n_oc,
         " | outcomes_resolved=", g_hist_live_outcomes_done,
         " | avg_mfe_r=", (n_oc > 0 ? DoubleToString(sum_mfe / n_oc, 3) : "n/a"),
         " | avg_mae_r=", (n_oc > 0 ? DoubleToString(sum_mae / n_oc, 3) : "n/a"),
         " | path_winish=", n_win,
         " | path_failish=", n_fail,
         " | SWEEP=", g_hist_live_ok + g_hist_live_unconf,
         " | SWEEP+FVG=", g_hist_live_with_fvg,
         " | SWEEP+OB=", g_hist_live_with_ob,
         " | SWEEP+FVG+OB=", g_hist_live_with_conf,
         " | SWEEP+REJ=", g_hist_live_with_rej,
         " | sample=", sample_note,
         " | NOTE=research_only_not_edge_EVENT_R_not_TRADE_R");
  }

// Process exactly one newly closed bar (shift 1). Idempotent via cursor bar_time.
void HistoricalResearchLive_OnClosedBar(const string sym, const ENUM_TIMEFRAMES tf)
  {
   if(!InpHistoricalResearchContinuous && !InpHistoricalResearchScan)
      return;

   datetime bar_t = iTime(sym, tf, 1);
   if(bar_t <= 0) return;

   // Idempotent: same closed bar already processed
   if(g_hist_cursor_symbol == sym && g_hist_cursor_tf == tf && g_hist_cursor_bar_time == bar_t)
     {
      // still refresh outcomes for older events on this same bar pass once — skip
      return;
     }

   g_hist_cursor_symbol = sym;
   g_hist_cursor_tf = tf;
   g_hist_cursor_bar_time = bar_t;

   // Update outcomes for previously tracked events (uses bars AFTER their T)
   HistLive_UpdateOutcomes(sym, tf);

   HistoricalMarketEvent ev;
   if(!HistoricalEventAssembler_DetectAtShift(sym, tf, 1, ev))
     {
      // No event this bar — still OK
      if(TimeCurrent() - g_hist_last_analytics >= 300)
        {
         HistLive_PrintAnalytics();
         g_hist_last_analytics = TimeCurrent();
        }
      return;
     }

   if(ev.status != HIST_EVENT_OK && ev.status != HIST_EVENT_UNCONFIRMED)
      return;

   if(HistLive_AlreadyTracked(ev))
      return;

   g_hist_live_events++;
   if(ev.status == HIST_EVENT_OK) g_hist_live_ok++;
   else g_hist_live_unconf++;

   HistoricalOutcome oc;
   ZeroMemory(oc);
   // shift=1 just closed: outcome not yet measurable (needs bars after T)
   // stored for progressive update on later bars


   HistoricalSetup setup;
   ZeroMemory(setup);
   setup.setup_id = ev.event_id;
   setup.event_shift = 1;
   setup.lookback_bars = 30;
   setup.event = ev;
   setup.research_key = ev.research_key;
   Hist_NearestFVGAtEvent(sym, tf, 1, ev.atr, 25, ev.reference_price, setup.fvg);
   Hist_DetectOBNear(sym, tf, 1, ev.atr, 15, ev.sweep_direction, ev.reference_price, setup.ob);
   setup.zone_relation = Hist_ZoneRelation(setup.fvg, setup.ob);
   int left_n = MathMax(1, InpSwingLeftBars);
   int right_n = MathMax(1, InpSwingRightBars);
   Hist_FibFromSwings(sym, tf, 1, left_n, right_n, setup.fib);
   setup.outcome = oc;
   setup.outcome_valid = oc.valid;

   ZeroMemory(setup.rejection);
   if(setup.fvg.present)
     {
      Hist_RejectionAtBar(sym, tf, 1, setup.fvg.lower, setup.fvg.upper,
                          ev.sweep_direction, ev.atr, setup.rejection);
      if(setup.rejection.detected) setup.rejection.zone_source = "FVG";
     }
   if(!setup.rejection.detected && setup.ob.present)
     {
      Hist_RejectionAtBar(sym, tf, 1, setup.ob.low, setup.ob.high,
                          ev.sweep_direction, ev.atr, setup.rejection);
      if(setup.rejection.detected) setup.rejection.zone_source = "OB";
     }

   if(setup.fvg.present) g_hist_live_with_fvg++;
   if(setup.ob.present) g_hist_live_with_ob++;
   if(setup.zone_relation == HIST_ZONE_OB_FVG_CONFLUENCE) g_hist_live_with_conf++;
   if(setup.rejection.detected) g_hist_live_with_rej++;

   Print("[V20][HIST_LIVE] | bar=", TimeToString(bar_t, TIME_DATE|TIME_MINUTES),
         " | key=", ev.research_key,
         " | dir=", (ev.sweep_direction == SIGNAL_BUY ? "BUY" : "SELL"),
         " | status=", (ev.status == HIST_EVENT_OK ? "OK" : "UNCONFIRMED"),
         " | zone=", Hist_ZoneRelationStr(setup.zone_relation),
         " | rej=", (setup.rejection.detected ? "Y" : "N"),
         " | TRADING_UNCHANGED");
   Print("[V20][HIST_SETUP] | key=", ev.research_key,
         " | family=", ev.family,
         " | disp=", (ev.displacement ? "Y" : "N"),
         " | fvg=", (setup.fvg.present ? "Y" : "N"),
         " | ob=", (setup.ob.present ? "Y" : "N"),
         " | confluence=", (setup.zone_relation == HIST_ZONE_OB_FVG_CONFLUENCE ? "Y" : "N"),
         " | rejection=", (setup.rejection.detected ? "Y" : "N"),
         " | htf=", (ev.htf_valid ? (ev.htf_bias == HTF_BIAS_LONG ? "LONG" : (ev.htf_bias == HTF_BIAS_SHORT ? "SHORT" : "NEUTRAL")) : "n/a"),
         " | EVENT_R_dist=", DoubleToString(ev.hyp_event_r_dist, (int)SymbolInfoInteger(sym, SYMBOL_DIGITS)),
         " | NOTE=EVENT_R_not_TRADE_R");

   if(InpShowHistoricalResearch)
      HistoricalEventVisual_DrawSetup(setup);

   int slot = HistLive_FindSlot();
   g_hist_active[slot].used = true;
   g_hist_active[slot].ev = ev;
   g_hist_active[slot].oc = oc;
   g_hist_active[slot].last_update = TimeCurrent();

   if(TimeCurrent() - g_hist_last_analytics >= 300)
     {
      HistLive_PrintAnalytics();
      g_hist_last_analytics = TimeCurrent();
     }
  }

#endif
