//+------------------------------------------------------------------+
//| EntryEngine.mqh                                                       |
//| Owns: setup assembly, final BUY/SELL decision. Rulebook Sec 23-33,    |
//| 105 (Entry Decision Flow).                                            |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #10, #11, #42, #43, #47, #57  |
//| and the Strategy Tester debugging task (explicit REJECTED: reasons,  |
//| funnel counters, real ticket discovery, execution lock).             |
//|                                                                        |
//| BOS/Sweep detection now happen UNCONDITIONALLY once per new bar      |
//| (called from V20.mq5 before this function), regardless of whether    |
//| a position is open or filters would block entry - this fixes a       |
//| latent bug where BOS re-fire tracking (g_struct.last_bullish_bos/    |
//| last_bearish_bos) and sweep expiry only updated when the EA was      |
//| flat and unfiltered, which could corrupt min-distance/re-fire state. |
//|                                                                        |
//| DESIGN NOTE ON CONFLICTING SIGNALS (Rulebook Sec 33): a BUY setup     |
//| is only ever considered valid when market state == MARKET_BULLISH    |
//| (Sec 27/30 condition 7), and a SELL setup only when MARKET_BEARISH   |
//| (Sec 27/31 condition 7). Since the Structure Engine can never report |
//| both states simultaneously, a genuine BUY-vs-SELL conflict cannot    |
//| arise by construction - Sec 33 is therefore satisfied structurally.  |
//|                                                                        |
//| DESIGN NOTE ON THE MARKET_NEUTRAL REJECTION RATE (Strategy Tester     |
//| debugging task Sec 1-3): confirmed via code trace, NOT assumed:      |
//| StructureEngine_OnNewBar() (which updates market state) is called     |
//| BEFORE BOS/Sweep detection and BEFORE this function, every bar, so   |
//| there is no ordering bug where state is read stale. The MARKET_      |
//| NEUTRAL rejections seen in testing are caused by a real asymmetry in |
//| the LOCKED Rulebook parameters: BOS confirms on a SINGLE closed      |
//| candle (Sec 13), but a swing (and therefore market state) requires   |
//| SwingRightBars=3 additional closed candles before it confirms (Sec   |
//| 7). A BOS can therefore fire 1-3 candles before the swing structure  |
//| that would classify the market BULLISH/BEARISH has finished          |
//| confirming. This is a property of the locked SwingLeftBars/          |
//| SwingRightBars values, not an entry-pipeline defect, and is not      |
//| "fixed" here per the explicit instruction not to loosen the market-  |
//| state gate without authorization - see V20_TESTER_DEBUG_REPORT.md.   |
//+------------------------------------------------------------------+
#ifndef V20_ENTRY_ENGINE_MQH
#define V20_ENTRY_ENGINE_MQH

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"

#include "BOSEngine.mqh"
#include "SweepEngine.mqh"
#include "NormalSignalEngine.mqh"
#include "SMCConfluence.mqh"
#include "QualityEngine.mqh"
#include "MomentumEngine.mqh"
#include "../Risk/RiskEngine.mqh"
#include "../Risk/AccountProtection.mqh"
#include "../Risk/AccountRiskGovernor.mqh"
#include "../Filters/SpreadFilter.mqh"
#include "../Filters/SessionFilter.mqh"
#include "../Filters/VolatilityFilter.mqh"
#include "../Market/HTFContextEngine.mqh"
#include "../Trading/ExecutionEngine.mqh"
#include "../Trading/ExitEngine.mqh"
#include "../Trading/PositionManager.mqh"
#include "../Diagnostics/TradeJournal.mqh"
#include "../Diagnostics/VisualManager.mqh"
#include "../Diagnostics/FunnelStats.mqh"
#include "ThesisCoordinator.mqh"

bool g_entry_in_flight = false; // Audit #42: execution lock, no overlapping entry attempts

//+------------------------------------------------------------------+
//| Call ONCE per new closed candle, unconditionally (before any       |
//| position/filter checks) so BOS/sweep structural bookkeeping never  |
//| depends on whether the EA happened to be eligible to trade.        |
//+------------------------------------------------------------------+
void EntryEngine_DetectSetupsThisBar(const double atr, bool &have_bos, BOSEventData &bos_ev)
  {
   have_bos = InpUseBOSEntry && BOSEngine_Detect(atr, bos_ev);
   if(have_bos) g_stat_bos_events++;

   SweepEngine_UpdateOnNewBar(atr);
   SMC_UpdateAll(atr); // FVG / OB / SD / Breakout zones (confluence only)
   // Count newly-created sweep events this bar for the funnel (best-effort:
   // both slots are re-checked; only genuinely new ones increment next_sweep_id,
   // so compare against a static high-watermark).
   static long last_seen_sweep_id = 0;
   if(g_struct.next_sweep_id - 1 > last_seen_sweep_id)
     {
      g_stat_sweep_events += (int)(g_struct.next_sweep_id - 1 - last_seen_sweep_id);
      last_seen_sweep_id = g_struct.next_sweep_id - 1;
     }
  }

//+------------------------------------------------------------------+
//| Attempt exactly one entry for the bar that just closed. Every       |
//| rejection path logs an explicit REJECTED: <reason> tag and          |
//| increments the matching funnel counter (Strategy Tester debugging   |
//| task Sec 5).                                                         |
//+------------------------------------------------------------------+
void EntryEngine_TryEnter(const double atr, const bool have_bos, const BOSEventData &bos_ev)
  {
   // Condition 6 (single position model, Rulebook Sec 34, Invariant 4)
   if(g_position.is_open) return; // not a rejection - there is no candidate to reject yet

   if(g_invariant_violation)
     {
      g_stat_rej_position_limit++;
      Print("[V20][SIGNAL] REJECTED: POSITION_LIMIT | invariant violation - manual reconciliation required");
      return;
     }
   if(g_entry_in_flight)
     {
      g_stat_rej_entry_lock++;
      Print("[V20][SIGNAL] REJECTED: ENTRY_LOCK | entry already in flight, execution lock held");
      return;
     }

   // Condition 1 (trading enabled)
   if(!InpTradingEnabled)
     {
      g_stat_rej_trading_disabled++;
      Print("[V20][SIGNAL] REJECTED: TRADING_DISABLED");
      return;
     }

   // Condition 2 (account protection)
   if(!AccountProtection_CheckDailyLimits())
     {
      g_stat_rej_account_protect++;
      Print("[V20][SIGNAL] REJECTED: ACCOUNT_PROTECTION | daily loss / drawdown / streak limit active");
      return;
     }
   if(AccountProtection_InCooldown())
     {
      g_stat_rej_cooldown++;
      Print("[V20][SIGNAL] REJECTED: COOLDOWN");
      return;
     }

   // V20 (24): HTF daily context gate (Model A) — before LTF scoring spend
   HTFContextEngine_Update();
   if(InpUseDailyHTFContext)
     {
      if(!g_htf.valid)
        {
         Print("[V20][SIGNAL] REJECTED: HTF_CONTEXT | D1 levels unavailable | ", g_htf.bias_reason);
         return;
        }
      if(g_htf.equilibrium || g_htf.bias == HTF_BIAS_NEUTRAL)
        {
         Print("[V20][SIGNAL] REJECTED: HTF_EQUILIBRIUM | bias=", HTFContextEngine_BiasString(),
               " | reason=", g_htf.bias_reason,
               " | MID50=", DoubleToString(g_htf.prev_mid, g_digits));
         return;
        }
     }

   // Condition 3 (session)
   if(!SessionFilter_OK())
     {
      g_stat_rej_session++;
      // SessionFilter_OK() already logs the "Outside session window" detail line.
      Print("[V20][SIGNAL] REJECTED: SESSION");
      return;
     }

   // Condition 4 (spread)
   if(!SpreadFilter_OK())
     {
      g_stat_rej_spread++;
      Print("[V20][SIGNAL] REJECTED: SPREAD");
      return;
     }

   // Condition 5 — DATA contract first. Missing ATR is NOT "low volatility".
   if(!VolatilityFilter_DataAvailable(atr))
     {
      g_stat_rej_data_unavailable++;
      Print("[V20][SIGNAL] REJECTED: DATA_UNAVAILABLE | class=DATA_ERROR",
            " | atr=", DoubleToString(atr, g_digits),
            " | source=", MarketData_ATRSource(),
            " | state=", (MarketData_ATRState()==ATR_ST_OK?"OK":(MarketData_ATRState()==ATR_ST_FALLBACK?"FALLBACK":"INVALID")),
            " | NOT VOLATILITY_TOO_LOW");
      return;
     }

   // --- Read this bar's already-detected structural events (see           ---
   // --- EntryEngine_DetectSetupsThisBar, called unconditionally earlier). ---
   SweepEventData sweep_buy_ev, sweep_sell_ev;
   bool have_sweep_buy  = InpUseSweepEntry && SweepEngine_HasActive(SIGNAL_BUY, sweep_buy_ev);
   bool have_sweep_sell = InpUseSweepEntry && SweepEngine_HasActive(SIGNAL_SELL, sweep_sell_ev);

   // Allow normal signal even when no structural event this bar
   bool may_have_normal = InpUseNormalSignal;
   // Always allow bar evaluation when NORMAL or momentum path can run
   if(!have_bos && !have_sweep_buy && !have_sweep_sell && !may_have_normal)
      return;

   g_stat_candidates++;

   // === P0 STRATEGY COMPETITION (not fixed priority chain) ===
   int direction = SIGNAL_NONE;
   ENUM_ENTRY_TYPE setup_type = ENTRY_BOS;
   datetime signal_time = 0;
   long entry_bos_id = 0, entry_sweep_id = 0;
   int score = 0;
   string score_detail = "";

   MarketEvidence ev = QualityEngine_SnapshotEvidence(atr);

   CandidateScore cand_bos, cand_sweep, cand_normal, cand_momentum, best;
   ZeroMemory(cand_bos); ZeroMemory(cand_sweep); ZeroMemory(cand_normal); ZeroMemory(cand_momentum); ZeroMemory(best);
   cand_bos.valid = cand_sweep.valid = cand_normal.valid = cand_momentum.valid = false;

   // Evaluate BOS independently
   if(have_bos)
     {
      cand_bos = QualityEngine_ScoreBOS(bos_ev, atr, ev);
      Print("[V20][CANDIDATE] strategy=BOS | dir=", (cand_bos.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | event_id=", bos_ev.id,
            " | DIR=", cand_bos.direction_quality, " LOC=", cand_bos.location_quality,
            " | REL=", cand_bos.relationship_bonus, " REG=", cand_bos.regime_adj,
            " | EXT=", cand_bos.extension_penalty, " FINAL=", cand_bos.final_score,
            " | known_bad=", (cand_bos.location_known_bad ? "Y" : "N"),
            " | ", cand_bos.detail);
     }

   // Evaluate Sweep independently (prefer active direction with higher quality if both)
   if(have_sweep_buy)
     {
      CandidateScore cs = QualityEngine_ScoreSweep(sweep_buy_ev, atr, ev);
      if(!cand_sweep.valid || cs.final_score > cand_sweep.final_score) cand_sweep = cs;
      Print("[V20][CANDIDATE] strategy=SWEEP | dir=BUY | event_id=", sweep_buy_ev.id,
            " | DIR=", cs.direction_quality, " LOC=", cs.location_quality,
            " | REL=", cs.relationship_bonus, " REG=", cs.regime_adj,
            " | EXT=", cs.extension_penalty, " FINAL=", cs.final_score,
            " | known_bad=", (cs.location_known_bad ? "Y" : "N"),
            " | ", cs.detail);
     }
   if(have_sweep_sell)
     {
      CandidateScore cs = QualityEngine_ScoreSweep(sweep_sell_ev, atr, ev);
      if(!cand_sweep.valid || cs.final_score > cand_sweep.final_score) cand_sweep = cs;
      Print("[V20][CANDIDATE] strategy=SWEEP | dir=SELL | event_id=", sweep_sell_ev.id,
            " | DIR=", cs.direction_quality, " LOC=", cs.location_quality,
            " | REL=", cs.relationship_bonus, " REG=", cs.regime_adj,
            " | EXT=", cs.extension_penalty, " FINAL=", cs.final_score,
            " | known_bad=", (cs.location_known_bad ? "Y" : "N"),
            " | ", cs.detail);
     }

   // Evaluate Normal independently (even when BOS/Sweep exist)
   if(InpUseNormalSignal)
     {
      double ns_ai = 0.0;
      string ns_detail = "";
      int ns = NormalSignalEngine_Detect(atr, ns_ai, ns_detail);
      Print("[V20][NORMAL] CHECK | result=",
            (ns == SIGNAL_BUY ? "BUY" : (ns == SIGNAL_SELL ? "SELL" : "NONE")),
            " | AI=", DoubleToString(ns_ai, 0), " | ", ns_detail);
      if(ns == SIGNAL_BUY || ns == SIGNAL_SELL)
        {
         cand_normal = QualityEngine_ScoreNormal(ns, atr, ev);
         Print("[V20][CANDIDATE] strategy=NORMAL | dir=", (ns == SIGNAL_BUY ? "BUY" : "SELL"),
               " | event_id/opp_id=", cand_normal.event_id,
               " | DIR=", cand_normal.direction_quality, " LOC=", cand_normal.location_quality,
               " | REL=", cand_normal.relationship_bonus, " REG=", cand_normal.regime_adj,
               " | EXT=", cand_normal.extension_penalty, " FINAL=", cand_normal.final_score,
               " | known_bad=", (cand_normal.location_known_bad ? "Y" : "N"),
               " | ", cand_normal.detail);
        }
     }

   // Independent MOMENTUM candidate (safe KCI-lite math only — no grid/MM)
   {
    MomentumState ms = MomentumEngine_Evaluate(atr);
    if(ms.valid && ms.direction != SIGNAL_NONE && ms.strength >= 55)
      {
       cand_momentum = QualityEngine_ScoreMomentum(ms.direction, atr, ev);
       if(cand_momentum.valid)
          Print("[V20][CANDIDATE] strategy=MOMENTUM | dir=",
                (cand_momentum.direction == SIGNAL_BUY ? "BUY" : "SELL"),
                " | FINAL=", cand_momentum.final_score,
                " | known_bad=", (cand_momentum.location_known_bad ? "Y" : "N"),
                " | ", cand_momentum.detail);
      }
   }

   // Phase 3B — STRUCT_DIAG (logging only; no decision effect)
   {
    string bos_state = have_bos ? (cand_bos.valid ? "CONSTRUCTED_VALID" : "CONSTRUCTED_INVALID") : "NOT_CONSTRUCTED";
    string sw_buy_st = have_sweep_buy ? "CONSTRUCTED_VALID" : "NOT_CONSTRUCTED";
    string sw_sell_st = have_sweep_sell ? "CONSTRUCTED_VALID" : "NOT_CONSTRUCTED";
    string nm_state = (InpUseNormalSignal && cand_normal.valid) ? "CONSTRUCTED_VALID"
                      : (InpUseNormalSignal ? "CONSTRUCTED_INVALID_OR_NONE" : "NOT_CONSTRUCTED");
    string mo_state = cand_momentum.valid ? "CONSTRUCTED_VALID" : "NOT_CONSTRUCTED";

    int buy_age = -1, sell_age = -1;
    double buy_lvl = 0.0, sell_lvl = 0.0;
    if(g_struct.has_pending_bull_sweep && g_struct.pending_bull_sweep.valid)
      {
       buy_lvl = g_struct.pending_bull_sweep.liquidity_level;
       if(g_struct.pending_bull_sweep.confirmation_time > 0)
          buy_age = (int)((TimeCurrent() - g_struct.pending_bull_sweep.confirmation_time) / MathMax(1, (int)PeriodSeconds(g_exec_tf)));
      }
    if(g_struct.has_pending_bear_sweep && g_struct.pending_bear_sweep.valid)
      {
       sell_lvl = g_struct.pending_bear_sweep.liquidity_level;
       if(g_struct.pending_bear_sweep.confirmation_time > 0)
          sell_age = (int)((TimeCurrent() - g_struct.pending_bear_sweep.confirmation_time) / MathMax(1, (int)PeriodSeconds(g_exec_tf)));
      }

    int sw_buy_sc = -1, sw_sell_sc = -1;
    if(have_sweep_buy && cand_sweep.valid && cand_sweep.direction == SIGNAL_BUY) sw_buy_sc = cand_sweep.final_score;
    if(have_sweep_sell && cand_sweep.valid && cand_sweep.direction == SIGNAL_SELL) sw_sell_sc = cand_sweep.final_score;
    // If both existed, cand_sweep holds the higher-scoring one only — report shared score carefully
    if(have_sweep_buy && have_sweep_sell && cand_sweep.valid)
      {
       if(cand_sweep.direction == SIGNAL_BUY) sw_buy_sc = cand_sweep.final_score;
       else sw_sell_sc = cand_sweep.final_score;
      }

    Print("[V20][STRUCT_DIAG] | symbol=", g_symbol,
          " | tf=", EnumToString(g_exec_tf),
          " | bar_time=", TimeToString(Candle_Time(1), TIME_DATE|TIME_MINUTES),
          " | BOS_detected=", (g_bos_diag_detected ? "Y" : "N"),
          " | BOS_dir=", (g_bos_diag_direction == SIGNAL_BUY ? "BUY" : (g_bos_diag_direction == SIGNAL_SELL ? "SELL" : "NONE")),
          " | BOS_reason=", g_bos_diag_reason,
          " | BOS_close1=", DoubleToString(g_bos_diag_close1, g_digits),
          " | BOS_level=", DoubleToString(g_bos_diag_level, g_digits),
          " | BOS_buffer=", DoubleToString(g_bos_diag_buffer, g_digits),
          " | BOS_atr=", DoubleToString(g_bos_diag_atr, g_digits),
          " | SWEEP_buy_active=", (have_sweep_buy ? "Y" : "N"),
          " | SWEEP_sell_active=", (have_sweep_sell ? "Y" : "N"),
          " | SWEEP_buy_age_bars=", buy_age,
          " | SWEEP_sell_age_bars=", sell_age,
          " | SWEEP_buy_level=", DoubleToString(buy_lvl, g_digits),
          " | SWEEP_sell_level=", DoubleToString(sell_lvl, g_digits),
          " | CAND_bos=", bos_state,
          " | CAND_bos_score=", (have_bos ? IntegerToString(cand_bos.final_score) : "NA"),
          " | CAND_sweep_buy=", sw_buy_st,
          " | CAND_sweep_buy_score=", (sw_buy_sc >= 0 ? IntegerToString(sw_buy_sc) : "NA"),
          " | CAND_sweep_sell=", sw_sell_st,
          " | CAND_sweep_sell_score=", (sw_sell_sc >= 0 ? IntegerToString(sw_sell_sc) : "NA"),
          " | CAND_normal=", nm_state,
          " | CAND_normal_score=", (cand_normal.valid ? IntegerToString(cand_normal.final_score) : "NA"),
          " | CAND_momentum=", mo_state,
          " | CAND_momentum_score=", (cand_momentum.valid ? IntegerToString(cand_momentum.final_score) : "NA"),
          " | have_bos=", (have_bos ? "Y" : "N"),
          " | InpAllowNormalWithoutSweep=", (InpAllowNormalWithoutSweep ? "Y" : "N"),
          " | InpUseDailyHTFContext=", (InpUseDailyHTFContext ? "Y" : "N"),
          " | htf_bias=", HTFContextEngine_BiasString());
   }

   ThesisAssembly thesis_asm;
   bool require_struct = (InpUseDailyHTFContext && !InpAllowNormalWithoutSweep);
   if(!ThesisCoordinator_Assemble(cand_bos, cand_sweep, cand_normal, cand_momentum,
                                  require_struct, atr, thesis_asm))
     {
      if(thesis_asm.missing == "LTF_STRUCTURAL_TRIGGER")
        {
         g_stat_rej_thesis_incomplete++;
         Print("[V20][STRUCT_DIAG][SELECT] | winner=NONE_VEHICLE | winner_score=-1 | gate_result=NO_LTF_STRUCTURAL_TRIGGER");
         Print("[V20][STRUCT_DIAG][GATE] | best_strategy=NONE_VEHICLE",
               " | contributors_momentum=", (cand_momentum.valid ? "Y" : "N"),
               " | contributors_normal=", (cand_normal.valid ? "Y" : "N"),
               " | htf_bias=", HTFContextEngine_BiasString(),
               " | direction_match=", ((cand_momentum.valid && HTFContextEngine_DirectionMatches(cand_momentum.direction)) ? "Y" : "n/a"),
               " | daily_htf_enabled=Y",
               " | allow_normal_without_sweep=N",
               " | structural_type_required=Y",
               " | structural_trigger=N",
               " | gate_result=NO_LTF_STRUCTURAL_TRIGGER");
         Print("[V20][SIGNAL] REJECTED: NO_LTF_STRUCTURAL_TRIGGER | class=STRATEGY_REJECTION",
               " | vehicle=NONE | momentum/normal are contributors not vehicles",
               " | htf=", HTFContextEngine_BiasString());
         return;
        }
      g_stat_rej_no_candidate++;
      Print("[V20][STRUCT_DIAG][SELECT] | winner=NONE | winner_score=-1 | gate_result=NO_CANDIDATE");
      Print("[V20][SIGNAL] NO_CANDIDATE | no independently valid BOS/Sweep/Normal/Momentum this bar");
      return;
     }
   best = thesis_asm.vehicle;

   Print("[V20][STRUCT_DIAG][SELECT] | winner=",
         (best.strategy == ENTRY_BOS ? "BOS" : (best.strategy == ENTRY_SWEEP ? "SWEEP" : (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"))),
         " | winner_dir=", (best.direction == SIGNAL_BUY ? "BUY" : "SELL"),
         " | winner_score=", best.final_score,
         " | vehicle_structural=", (thesis_asm.thesis.vehicle_structural ? "Y" : "N"));

   Print("[V20][SCORE] ", best.detail);

   Print("[V20][SCORE] ", best.detail);

   // Path-aware quality floor (not a global threshold cut):
   // SWEEP with ACCEPTABLE location: evidence is the liquidity event itself
   // NORMAL with solid candle/location: slightly lower bar than textbook A+
   // KNOWN_BAD location never gets a soft floor
   int quality_floor = InpMinQualityScore;
   if(!best.location_known_bad)
     {
      if(best.strategy == ENTRY_SWEEP && best.location_quality >= 55)
         quality_floor = MathMax(62, InpMinQualityScore - 12);
      else if(best.strategy == ENTRY_NORMAL && best.location_quality >= 55 && best.direction_quality >= 70)
         quality_floor = MathMax(65, InpMinQualityScore - 8);
      else if(best.strategy == ENTRY_MOMENTUM && best.candle_quality >= 70 && !best.location_known_bad)
         quality_floor = MathMax(65, InpMinQualityScore - 8);
     }

   if(best.final_score < quality_floor)
     {
      g_stat_rej_quality_floor++;
      g_struct.next_signal_id++;
      Print("[V20][SIGNAL] REJECTED: QUALITY_FLOOR | best=",
            (best.strategy == ENTRY_BOS ? "BOS" : (best.strategy == ENTRY_SWEEP ? "SWEEP" : (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"))),
            " ", (best.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | score=", best.final_score, " < floor=", quality_floor,
            " (base_min=", InpMinQualityScore, ")",
            " | DIR=", best.direction_quality, " LOC=", best.location_quality,
            " | known_bad=", (best.location_known_bad ? "Y" : "N"),
            " | ", best.detail);
      return;
     }

   // V20 (24): direction must match HTF bias
   if(InpUseDailyHTFContext && !HTFContextEngine_DirectionMatches(best.direction))
     {
      Print("[V20][SIGNAL] REJECTED: HTF_BIAS_MISMATCH | setup_dir=",
            (best.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | htf_bias=", HTFContextEngine_BiasString(),
            " | reason=", g_htf.bias_reason);
      return;
     }

   // V20 (24): structural trigger preference — NORMAL/MOMENTUM alone are not a full thesis
   if(InpUseDailyHTFContext && !InpAllowNormalWithoutSweep)
     {
      bool structural_trigger = (best.strategy == ENTRY_SWEEP || best.strategy == ENTRY_BOS);
      // Phase 3B — gate diagnostic (logging only)
      Print("[V20][STRUCT_DIAG][GATE] | best_strategy=",
            (best.strategy == ENTRY_BOS ? "BOS" : (best.strategy == ENTRY_SWEEP ? "SWEEP" : (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"))),
            " | best_direction=", (best.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | htf_bias=", HTFContextEngine_BiasString(),
            " | direction_match=", (HTFContextEngine_DirectionMatches(best.direction) ? "Y" : "N"),
            " | daily_htf_enabled=Y",
            " | allow_normal_without_sweep=", (InpAllowNormalWithoutSweep ? "Y" : "N"),
            " | structural_type_required=Y",
            " | structural_trigger=", (structural_trigger ? "Y" : "N"),
            " | gate_result=", (structural_trigger ? "PASS" : "NO_LTF_STRUCTURAL_TRIGGER"));
      if(!structural_trigger)
        {
         Print("[V20][SIGNAL] REJECTED: NO_LTF_STRUCTURAL_TRIGGER | setup=",
               (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"),
               " | need SWEEP/BOS aligned to HTF bias | htf=", HTFContextEngine_BiasString());
         return;
        }
     }

   // Thesis snapshot for accepted quality candidates
   {
    string loc_class = best.location_known_bad ? "KNOWN_BAD" :
                       (best.location_quality >= 75 ? "KNOWN_GOOD" :
                        (best.location_quality >= 55 ? "ACCEPTABLE" : "UNKNOWN"));
    string inv = (best.direction == SIGNAL_BUY) ? "below_signal_structure/sweep_extreme" : "above_signal_structure/sweep_extreme";
    Print("[V20][THESIS] strategy=",
          (best.strategy == ENTRY_BOS ? "BOS" : (best.strategy == ENTRY_SWEEP ? "SWEEP" : (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"))),
          " | dir=", (best.direction == SIGNAL_BUY ? "BUY" : "SELL"),
          " | score=", best.final_score,
          " | loc_class=", loc_class,
          " | DIR=", best.direction_quality, " LOC=", best.location_quality,
          " | invalidation=", inv,
          " | ", best.detail);
   }

   // P0: Opportunity state — same-direction indicator rediscovery is not a new trade
   if(!QualityEngine_IsFreshOpportunity(best))
     {
      g_stat_rej_opportunity++;
      g_struct.next_signal_id++;
      Print("[V20][SIGNAL] REJECTED: OPPORTUNITY_CONSUMED | setup=",
            (best.strategy == ENTRY_BOS ? "BOS" : (best.strategy == ENTRY_SWEEP ? "SWEEP" : (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"))),
            " ", (best.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | score=", best.final_score,
            " | DIR=", best.direction_quality, " LOC=", best.location_quality,
            " | need new BOS/sweep/disp/retest/location regeneration");
      return;
     }

   // Location gate ONLY when location is KNOWN_BAD (not when UNKNOWN)
   // UNKNOWN must not invent a reject; KNOWN_BAD still blocks
   if(best.location_known_bad && best.location_quality < InpMinLocationQuality)
     {
      g_stat_rej_poor_location++;
      g_struct.next_signal_id++;
      Print("[V20][SIGNAL] REJECTED: POOR_LOCATION | setup=",
            (best.strategy == ENTRY_BOS ? "BOS" : (best.strategy == ENTRY_SWEEP ? "SWEEP" : (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"))),
            " ", (best.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | LOC=", best.location_quality, " < min=", InpMinLocationQuality,
            " | known_bad=true | DIR=", best.direction_quality, " score=", best.final_score);
      return;
     }

   direction  = best.direction;
   setup_type = best.strategy;
   score      = best.final_score;
   score_detail = best.detail;
   signal_time = Candle_Time(1);
   if(signal_time <= 0) signal_time = TimeCurrent();

   if(setup_type == ENTRY_BOS) { entry_bos_id = best.event_id; }
   if(setup_type == ENTRY_SWEEP) { entry_sweep_id = best.event_id; }

   string setup_label = (setup_type == ENTRY_BOS ? "BOS"
                         : (setup_type == ENTRY_SWEEP ? "SWEEP"
                         : (setup_type == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL")));
   Print("[V20][SELECTION] COMPETITION_WINNER | setup=", setup_label,
         " ", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
         " | score=", score,
         " | event_id=", best.event_id,
         " | DIR=", best.direction_quality, " LOC=", best.location_quality,
         " | rivals: BOS=", (cand_bos.valid ? IntegerToString(cand_bos.final_score) : "n/a"),
         " SWEEP=", (cand_sweep.valid ? IntegerToString(cand_sweep.final_score) : "n/a"),
         " NORMAL=", (cand_normal.valid ? IntegerToString(cand_normal.final_score) : "n/a"),
         " MOM=", (cand_momentum.valid ? IntegerToString(cand_momentum.final_score) : "n/a"),
         " | ", score_detail);

   long signal_id = g_struct.next_signal_id++;
   Print("[V20][TRADE THESIS] strategy=", setup_label,
         " | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
         " | score=", score,
         " | signal#", signal_id,
         " | event_id=", best.event_id,
         " | regime=", EnumToString(g_struct.state),
         " | evidence=", score_detail);

   // Structural SL from the STRATEGY EVENT itself — not an unrelated HL/LH gate.
   // BOS: invalidation relative to broken_level / break candle
   // SWEEP: invalidation relative to liquidity_level
   // NORMAL: ATR from entry (fallback)
   double sl;
   double anchor_price = 0.0;
   long   anchor_swing_id = 0;
   string anchor_source = "UNAVAILABLE";
   datetime anchor_bar_time = 0;
   double entry_est = (direction == SIGNAL_BUY) ? MarketData_Ask() : MarketData_Bid();
   bool   pure_atr_path = false; // NORMAL/MOMENTUM pure-ATR or ATR-fallback only

   if(setup_type == ENTRY_BOS)
     {
      // BOS carries broken_level + break candle structure
      anchor_price = bos_ev.broken_level;
      anchor_swing_id = bos_ev.broken_swing_id;
      anchor_source = "BOS";
      anchor_bar_time = bos_ev.candle_time;
      if(direction == SIGNAL_BUY)
        {
         // Invalidation: below break structure (use min of broken level and break-candle low)
         double c_low = Candle_Low(1);
         anchor_price = MathMin(bos_ev.broken_level, c_low);
         sl = RiskEngine_InitialSL_Buy(anchor_price, atr);
        }
      else
        {
         double c_high = Candle_High(1);
         anchor_price = MathMax(bos_ev.broken_level, c_high);
         sl = RiskEngine_InitialSL_Sell(anchor_price, atr);
        }
      Print("[V20][SIGNAL] SL from BOS structure | anchor=", DoubleToString(anchor_price, g_digits),
            " | broken_level=", DoubleToString(bos_ev.broken_level, g_digits));
     }
   else if(setup_type == ENTRY_SWEEP)
     {
      SweepEventData sw = (direction == SIGNAL_BUY) ? sweep_buy_ev : sweep_sell_ev;
      anchor_price = sw.liquidity_level;
      anchor_swing_id = sw.liquidity_swing_id;
      anchor_source = "SWEEP";
      anchor_bar_time = sw.candle_time;
      if(direction == SIGNAL_BUY)
         sl = RiskEngine_InitialSL_Buy(anchor_price, atr); // below swept low
      else
         sl = RiskEngine_InitialSL_Sell(anchor_price, atr); // above swept high
      Print("[V20][SIGNAL] SL from SWEEP liquidity | anchor=", DoubleToString(anchor_price, g_digits));
     }
   else
     {
      // NORMAL / MOMENTUM: ATR stop from entry; optional swing assist if available
      SwingPoint sw;
      bool have_sw = false;
      if(direction == SIGNAL_BUY)
         have_sw = StructureEngine_GetLatestSwingLow(sw);
      else
         have_sw = StructureEngine_GetLatestSwingHigh(sw);
      if(have_sw)
        {
         anchor_price = sw.price;
         anchor_swing_id = sw.id;
         anchor_source = "SWING";
         anchor_bar_time = sw.candle_time;
         sl = (direction == SIGNAL_BUY) ? RiskEngine_InitialSL_Buy(anchor_price, atr)
                                        : RiskEngine_InitialSL_Sell(anchor_price, atr);
         // If swing-based SL is on wrong side of entry, fall back to pure ATR
         if((direction == SIGNAL_BUY && sl >= entry_est) || (direction == SIGNAL_SELL && sl <= entry_est))
           {
            anchor_price = entry_est;
            anchor_source = "ENTRY_EST";
            anchor_bar_time = 0;
            anchor_swing_id = 0;
            sl = (direction == SIGNAL_BUY) ? entry_est - atr * InpInitialSLATRMult
                                           : entry_est + atr * InpInitialSLATRMult;
            pure_atr_path = true;
            Print("[V20][SIGNAL] SL ATR fallback for NORMAL (swing wrong side)");
           }
         else
            Print("[V20][SIGNAL] SL from swing assist for NORMAL | anchor=", DoubleToString(anchor_price, g_digits));
        }
      else
        {
         anchor_price = entry_est;
         anchor_source = "ENTRY_EST";
         anchor_bar_time = 0;
         sl = (direction == SIGNAL_BUY) ? entry_est - atr * InpInitialSLATRMult
                                        : entry_est + atr * InpInitialSLATRMult;
         pure_atr_path = true;
         Print("[V20][SIGNAL] SL pure ATR for NORMAL | entry=", DoubleToString(entry_est, g_digits));
        }
     }

   // Optional SMC zone may tighten SL if more protective
   // NOTE: for pure_atr_path, geometry floor is re-applied AFTER this stage so SMC
   // cannot silently undo the min SL/ATR invariant before sizing.
   double smc_anchor = 0.0;
   if(SMC_GetStructuralSL(direction, smc_anchor))
     {
      double smc_sl = (direction == SIGNAL_BUY)
         ? smc_anchor - (atr * InpInitialSLATRMult)
         : smc_anchor + (atr * InpInitialSLATRMult);
      bool smc_protective = (direction == SIGNAL_BUY) ? (smc_sl < entry_est) : (smc_sl > entry_est);
      bool smc_tighter = (direction == SIGNAL_BUY) ? (smc_sl > sl) : (smc_sl < sl);
      if(smc_protective && smc_tighter)
        {
         sl = smc_sl;
         anchor_price = smc_anchor;
         anchor_source = "SMC";
         // SMC path does not currently expose a bar_time on this call
         Print("[V20][SIGNAL] SL tightened from SMC zone | anchor=", DoubleToString(smc_anchor, g_digits));
        }
     }

   // --- Pure-ATR / ATR-fallback geometry floor (NORMAL/MOMENTUM only) ---
   // Applied AFTER SMC so tighten cannot bypass the floor. BOS/SWEEP/swing untouched.
   string setup_label_geo = (setup_type == ENTRY_BOS ? "BOS"
                            : (setup_type == ENTRY_SWEEP ? "SWEEP"
                            : (setup_type == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL")));
   if(pure_atr_path)
     {
      if(atr <= 0.0)
        {
         Print("[V20][SL_GEOMETRY] REJECTED | reason=INVALID_ATR | setup=", setup_label_geo,
               " | symbol=", g_symbol, " | TF=", EnumToString(Period()));
         g_stat_rej_invalid_sl++;
         return;
        }
      double orig_sl = sl;
      double orig_dist = MathAbs(entry_est - orig_sl);
      double orig_ratio = orig_dist / atr;
      double min_ratio = InpMinPureATR_SL_ATR;
      if(min_ratio > 0.0 && orig_ratio + 1e-12 < min_ratio)
        {
         double target_dist = min_ratio * atr;
         if(direction == SIGNAL_BUY)
            sl = entry_est - target_dist;
         else
            sl = entry_est + target_dist;
         sl = NormalizeDouble(sl, g_digits);
         // Protective side check
         if((direction == SIGNAL_BUY && sl >= entry_est) || (direction == SIGNAL_SELL && sl <= entry_est))
           {
            Print("[V20][SL_GEOMETRY] REJECTED | reason=NON_PROTECTIVE_AFTER_FLOOR | setup=", setup_label_geo,
                  " | entry=", DoubleToString(entry_est, g_digits),
                  " | adjusted_SL=", DoubleToString(sl, g_digits));
            g_stat_rej_invalid_sl++;
            return;
           }
         double adj_dist = MathAbs(entry_est - sl);
         double adj_ratio = adj_dist / atr;
         Print("[V20][SL_GEOMETRY] ADJUSTED | setup=", setup_label_geo,
               " | symbol=", g_symbol,
               " | TF=", EnumToString(Period()),
               " | entry_ref=", DoubleToString(entry_est, g_digits),
               " | ATR=", DoubleToString(atr, g_digits),
               " | orig_SL=", DoubleToString(orig_sl, g_digits),
               " | orig_dist=", DoubleToString(orig_dist, g_digits),
               " | orig_SL/ATR=", DoubleToString(orig_ratio, 3),
               " | min_SL/ATR=", DoubleToString(min_ratio, 3),
               " | adjusted_SL=", DoubleToString(sl, g_digits),
               " | adjusted_dist=", DoubleToString(adj_dist, g_digits),
               " | adjusted_SL/ATR=", DoubleToString(adj_ratio, 3));
        }
      else
        {
         Print("[V20][SL_GEOMETRY] PASS | setup=", setup_label_geo,
               " | symbol=", g_symbol,
               " | TF=", EnumToString(Period()),
               " | entry_ref=", DoubleToString(entry_est, g_digits),
               " | ATR=", DoubleToString(atr, g_digits),
               " | strategy_SL=", DoubleToString(sl, g_digits),
               " | dist=", DoubleToString(orig_dist, g_digits),
               " | SL/ATR=", DoubleToString(orig_ratio, 3),
               " | min_SL/ATR=", DoubleToString(min_ratio, 3));
        }
     }

   // Entry reference (order price side) vs SL trigger side (Final-SL-first)
   double strategy_sl = sl; // stage 1: strategy-generated SL (post geometry floor) before broker normalize
   double entry_price_estimate = (direction == SIGNAL_BUY) ? MarketData_Ask() : MarketData_Bid();
   double trigger_price = (direction == SIGNAL_BUY) ? MarketData_Bid() : MarketData_Ask();
   double validated_sl = sl;
   // ENTRY sizing-time SL: broker min + entry safety floor (ValidateSLForEntrySizing).
   // Execution still uses RiskEngine_ValidateSL (true broker min) + Final-SL-first.
   // Phase 5E: thesis current-price geometry (does not move SL)
   int age_bars_geo = 0;
   if(anchor_bar_time > 0)
     {
      datetime t1g = iTime(g_symbol, g_exec_tf, 1);
      if(t1g > 0 && anchor_bar_time <= t1g)
         age_bars_geo = iBarShift(g_symbol, g_exec_tf, anchor_bar_time, true);
     }
   if(!ThesisCoordinator_ValidateGeometry(direction, trigger_price, validated_sl,
                                          anchor_price, anchor_source, age_bars_geo,
                                          thesis_asm.thesis))
     {
      g_stat_rej_stale_setup++;
      Print("[V20][LIVE_SETUP_INVALIDATED]",
            " | reason=STALE_SETUP_GEOMETRY",
            " | strategy=", (best.strategy == ENTRY_BOS ? "BOS" : (best.strategy == ENTRY_SWEEP ? "SWEEP" : (best.strategy == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL"))),
            " | direction=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | original_anchor=", DoubleToString(anchor_price, g_digits),
            " | candidate_sl=", DoubleToString(validated_sl, g_digits),
            " | trigger_price=", DoubleToString(trigger_price, g_digits),
            " | entry_ref=", DoubleToString(entry_price_estimate, g_digits),
            " | anchor_source=", anchor_source,
            " | setup_age_bars=", age_bars_geo,
            " | progression=", thesis_asm.thesis.progression_state,
            " | class=STRATEGY");
      Print("[V20][SIGNAL] REJECTED: STALE_SETUP_GEOMETRY | class=STRATEGY",
            " | NOT broker INVALID_STOPS | SL on wrong side of live price");
      return;
     }

   if(!RiskEngine_ValidateSLForEntrySizing(direction, trigger_price, validated_sl))
     {
      g_stat_rej_invalid_sl++;
      Print("[V20][SIGNAL] REJECTED: INVALID_SL | class=BROKER_OR_DISTANCE",
            " | sl=", DoubleToString(validated_sl, g_digits),
            " | trigger=", DoubleToString(trigger_price, g_digits));
      return;
     }
   if(MathAbs(validated_sl - strategy_sl) > g_point * 0.5)
     {
      Print("[V20][SIGNAL] FINAL_SL_FIRST | broker-normalize before sizing | strategy_SL=",
            DoubleToString(strategy_sl, g_digits), " -> broker_SL=", DoubleToString(validated_sl, g_digits));
     }
   sl = validated_sl; // stage 2: broker-normalized SL becomes sizing SL

   double sl_distance = MathAbs(entry_price_estimate - validated_sl);
   Print("[V20][SIGNAL][SL_STAGES] strategy_SL=", DoubleToString(strategy_sl, g_digits),
         " | broker_norm_SL=", DoubleToString(validated_sl, g_digits),
         " | entry_ref=", DoubleToString(entry_price_estimate, g_digits),
         " | trigger=", DoubleToString(trigger_price, g_digits),
         " | dist=", DoubleToString(sl_distance, g_digits));

   // Condition 12 (risk-based volume - Rulebook Sec 61-63, 67 risk multiplier)
   double risk_mult = AccountProtection_RiskMultiplier();
   // Quality-aware sizing — SOURCE bands (frozen policy review: scores 75-89 currently half):
   //   score >= 90              → full risk_mult
   //   score >= InpMinQualityScore (75) → * InpMediumQualityRiskMult (0.50)
   //   score >= 65              → * InpMediumQualityRiskMult (soft-floor accept path)
   //   score < path floor       → rejected upstream
   // FORENSIC: frozen APPROVED policy says >=75 full; current SOURCE applies half for 75-89.
   // Step 3 does NOT change this policy — only documents it in telemetry.
   if(InpQualityRiskScale)
     {
      if(score >= 90)
        {
         Print("[V20][RISK] Quality scale | score=", score, " | band=FULL_90PLUS | mult*=1.00");
        }
      else if(score >= InpMinQualityScore)
        {
         risk_mult *= InpMediumQualityRiskMult;
         Print("[V20][RISK] Quality scale | score=", score,
               " | band=MEDIUM_GE_MINQ | mult*=", DoubleToString(InpMediumQualityRiskMult, 2),
               " | note=source_applies_half_for_75_89");
        }
      else if(score >= 65)
        {
         risk_mult *= InpMediumQualityRiskMult;
         Print("[V20][RISK] Soft-floor risk scale | score=", score,
               " | band=SOFT_65_74 | mult*=", DoubleToString(InpMediumQualityRiskMult, 2));
        }
     }
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double initial_risk_money = equity * (InpRiskPercent / 100.0) * risk_mult;

   double lots_raw_engine = RiskEngine_CalculateLots(sl_distance, risk_mult);
   double lots = lots_raw_engine;
   // Index exposure hard cap (policy unchanged — forensic log only)
   ENUM_INSTRUMENT_CLASS icls = MarketData_GetInstrumentClass();
   double lots_before_index_cap = lots;
   bool index_capped = false;
   if(icls == INSTR_INDEX && lots > InpMaxIndexLot)
     {
      Print("[V20][RISK] Index lot cap | ", DoubleToString(lots, 2), " -> ", DoubleToString(InpMaxIndexLot, 2));
      lots = InpMaxIndexLot;
      index_capped = true;
     }
   if(lots <= 0)
     {
      g_stat_rej_risk++;
      Print("[V20][SIGNAL] REJECTED: UNEXECUTABLE_RISK_SIZE | class=RISK",
            " | reason=min_lot_or_budget | NOT forced to 0.01");
      return;
     }
   // Revalidate monetary risk after ANY cap — store ACTUAL risk for journal R
   {
    double entry_px = (direction == SIGNAL_BUY) ? MarketData_Ask() : MarketData_Bid();
    double loss_probe = 0.0;
    if(OrderCalcProfit((direction == SIGNAL_BUY) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,
                       g_symbol, lots, entry_px, validated_sl, loss_probe))
      {
       double actual_loss = MathAbs(loss_probe);
       if(actual_loss > initial_risk_money * 1.02)
         {
          Print("[V20][RISK] REJECT post-cap over budget | actual=", DoubleToString(actual_loss, 2),
                " | budget=", DoubleToString(initial_risk_money, 2),
                " | lots=", DoubleToString(lots, 2));
          g_stat_rej_risk++;
          return;
         }
       if(actual_loss > 0)
          initial_risk_money = actual_loss; // journal/realizedR uses true exposure
      }
    Print("[V20][RISK][LOTS_FORENSIC] budget=", DoubleToString(equity * (InpRiskPercent / 100.0) * risk_mult, 2),
          " | engine_lots=", DoubleToString(lots_raw_engine, 4),
          " | before_index_cap=", DoubleToString(lots_before_index_cap, 4),
          " | index_capped=", (index_capped ? "Y" : "N"),
          " | final_lots=", DoubleToString(lots, 2),
          " | sizing_SL=", DoubleToString(validated_sl, g_digits),
          " | ocp_at_final_lots=", DoubleToString(initial_risk_money, 2),
          " | entry_ref=", DoubleToString(entry_px, g_digits));
    if(pure_atr_path)
      {
       double fdist = MathAbs(entry_px - validated_sl);
       double fratio = (atr > 0.0 ? fdist / atr : 0.0);
       Print("[V20][SL_GEOMETRY] SIZING | pure_atr=Y | final_sizing_SL=", DoubleToString(validated_sl, g_digits),
             " | final_dist=", DoubleToString(fdist, g_digits),
             " | final_SL/ATR=", DoubleToString(fratio, 3),
             " | final_lots=", DoubleToString(lots, 2),
             " | budget=", DoubleToString(equity * (InpRiskPercent / 100.0) * risk_mult, 2),
             " | risk_at_lots=", DoubleToString(initial_risk_money, 2));
      }
   }

   g_stat_qualified++;

   // STEP 3: entry economics snapshot (before governor / OrderSend)
   Print("[V20][EXEC][ECON] budget=", DoubleToString(equity * (InpRiskPercent / 100.0) * risk_mult, 2),
         " | ocp_expected=", DoubleToString(initial_risk_money, 2),
         " | final_SL=", DoubleToString(validated_sl, g_digits),
         " | entry_ref=", DoubleToString(entry_price_estimate, g_digits),
         " | lots=", DoubleToString(lots, 2),
         " | tick_size=", DoubleToString(g_tick_size, g_digits),
         " | tick_value=", DoubleToString(g_tick_value, 5),
         " | point=", DoubleToString(g_point, g_digits));

   // Condition 13 (execution preflight happens inside ExecutionEngine_SubmitEntry)
   string setup_name = (setup_type == ENTRY_BOS ? "BOS" : (setup_type == ENTRY_SWEEP ? "SWEEP" : (setup_type == ENTRY_MOMENTUM ? "MOMENTUM" : "NORMAL")));
   string comment = StringFormat("V20 %s %s sig=%I64d",
                                  (direction == SIGNAL_BUY ? "BUY" : "SELL"),
                                  setup_name,
                                  signal_id);

   // STEP 2/3: reserve AFTER final sizing_SL + final lots + final OCP risk
   Print("[V20][GOVERNOR][RISK_PASS] symbol=", g_symbol,
         " | risk_money=", DoubleToString(initial_risk_money, 2),
         " | sizing_SL=", DoubleToString(validated_sl, g_digits),
         " | lots=", DoubleToString(lots, 2));
   long gov_res_id = AccountRiskGovernor_Reserve(g_symbol, initial_risk_money);
   if(gov_res_id <= 0)
     {
      g_stat_rej_risk++;
      Print("[V20][SIGNAL] REJECTED: GOVERNOR");
      return;
     }

   g_entry_in_flight = true;
   g_stat_orders_sent++;
   Print("[V20][SIGNAL][SL_SUBMIT] sizing_SL=", DoubleToString(validated_sl, g_digits),
         " | strategy_SL=", DoubleToString(strategy_sl, g_digits),
         " | lots=", DoubleToString(lots, 2));
   ulong exec_result = ExecutionEngine_SubmitEntry(direction, validated_sl, lots, comment);

   // Final-SL-first: if market moved and SL would change at send, re-size once then retry
   if(exec_result == 0 && g_exec_last_sl_changed)
     {
      AccountRiskGovernor_Release(gov_res_id);
      gov_res_id = 0;
      double new_sl = g_exec_last_sl;
      Print("[V20][SIGNAL] FINAL_SL_FIRST_RETRY | adopt_SL=", DoubleToString(new_sl, g_digits),
            " | re-size then re-reserve once");
      validated_sl = new_sl;
      sl = new_sl;
      entry_price_estimate = (direction == SIGNAL_BUY) ? MarketData_Ask() : MarketData_Bid();
      sl_distance = MathAbs(entry_price_estimate - validated_sl);
      lots = RiskEngine_CalculateLots(sl_distance, risk_mult);
      if(icls == INSTR_INDEX && lots > InpMaxIndexLot)
         lots = InpMaxIndexLot;
      if(lots <= 0)
        {
         g_entry_in_flight = false;
         g_stat_rej_risk++;
         Print("[V20][SIGNAL] REJECTED: RISK after FINAL_SL_FIRST_RETRY");
         return;
        }
      {
       double entry_px2 = (direction == SIGNAL_BUY) ? MarketData_Ask() : MarketData_Bid();
       double loss_probe2 = 0.0;
       double budget2 = equity * (InpRiskPercent / 100.0) * risk_mult;
       initial_risk_money = budget2;
       if(OrderCalcProfit((direction == SIGNAL_BUY) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL,
                          g_symbol, lots, entry_px2, validated_sl, loss_probe2))
         {
          double al = MathAbs(loss_probe2);
          if(al > budget2 * 1.02)
            {
             g_entry_in_flight = false;
             g_stat_rej_risk++;
             Print("[V20][SIGNAL] REJECTED: RISK post-retry over budget");
             return;
            }
          if(al > 0) initial_risk_money = al;
         }
      }
      gov_res_id = AccountRiskGovernor_Reserve(g_symbol, initial_risk_money);
      if(gov_res_id <= 0)
        {
         g_entry_in_flight = false;
         g_stat_rej_risk++;
         Print("[V20][SIGNAL] REJECTED: GOVERNOR after FINAL_SL_FIRST_RETRY");
         return;
        }
      Print("[V20][SIGNAL][SL_SUBMIT] retry sizing_SL=", DoubleToString(validated_sl, g_digits),
            " | lots=", DoubleToString(lots, 2),
            " | risk=", DoubleToString(initial_risk_money, 2));
      exec_result = ExecutionEngine_SubmitEntry(direction, validated_sl, lots, comment);
      if(exec_result == 0 && g_exec_last_sl_changed)
        {
         AccountRiskGovernor_Release(gov_res_id);
         g_entry_in_flight = false;
         Print("[V20][SIGNAL] REJECTED: FINAL_SL_FIRST unstable after one retry");
         return;
        }
     }

   if(exec_result == 0)
     {
      if(gov_res_id > 0) AccountRiskGovernor_Release(gov_res_id);
      g_entry_in_flight = false;
      return; // ExecutionEngine already logged the failure reason
     }
   g_stat_orders_accepted++;
   Print("[V20][SIGNAL][SL_SENT] submitted_SL=", DoubleToString(g_exec_last_sl, g_digits),
         " | sizing_SL=", DoubleToString(validated_sl, g_digits),
         " | request_price=", DoubleToString(g_exec_last_request_price, g_digits),
         " | result_price=", DoubleToString(g_exec_last_result_price, g_digits),
         " | order=", g_exec_last_order);

   // Audit #10: never trust the returned order ticket as the position
   // ticket. Locate the actual resulting position by symbol+magic.
   ulong ticket = PositionManager_WaitForNewPosition();
   if(ticket == 0)
     {
      // Order may have filled without discoverable position — keep reservation until TTL reconcile
      // but release to avoid permanent capacity lock if discovery failed after accept
      AccountRiskGovernor_Release(gov_res_id);
      g_invariant_violation = true;
      g_entry_in_flight = false;
      Print("[V20][ERROR] CRITICAL | order accepted (broker confirmed) but no resulting position could be located - "
            "NEW ENTRIES BLOCKED pending manual reconciliation");
      return;
     }
   AccountRiskGovernor_Confirm(gov_res_id, ticket);
   if(!PositionSelectByTicket(ticket))
     {
      g_invariant_violation = true;
      g_entry_in_flight = false;
      Print("[V20][ERROR] CRITICAL | position ", ticket, " was found but could not be selected - NEW ENTRIES BLOCKED");
      return;
     }

   g_stat_positions_opened++;

   //--- Success: populate position state, seed the initial structural anchor,
   //    open the journal record, draw visuals.
   ZeroMemory(g_position);
   g_position.is_open                    = true;
   g_position.ticket                     = ticket;
   g_position.symbol                     = g_symbol;
   g_position.direction                  = direction;
   g_position.entry_price                = PositionGetDouble(POSITION_PRICE_OPEN);
   g_position.initial_sl                 = PositionGetDouble(POSITION_SL);
   g_position.current_sl                 = g_position.initial_sl;
   g_position.initial_risk_distance      = MathAbs(g_position.entry_price - g_position.initial_sl);
   g_position.initial_risk_money         = initial_risk_money;
   g_position.open_time                  = (datetime)PositionGetInteger(POSITION_TIME);
   g_position.protected_anchor_price     = anchor_price;
   g_position.protected_anchor_swing_id  = anchor_swing_id;
   g_position.has_anchor                 = true;
   g_position.anchor_source              = anchor_source;
   g_position.anchor_bar_time            = anchor_bar_time;
   g_position.breakeven_done             = false;
   g_position.entry_signal_id            = signal_id;
   g_position.entry_setup_type           = setup_type;
   g_position.entry_reference_swing_id   = anchor_swing_id;
   g_position.entry_reference_price      = anchor_price;
   g_position.entry_bos_id               = entry_bos_id;
   g_position.entry_sweep_id             = entry_sweep_id;
   g_position.entry_atr                  = atr;
   g_position.entry_market_state         = g_struct.state;
   g_position.thesis_score               = score;
   g_position.thesis_state               = 0; // VALID (legacy)
   g_position.thesis_detail              = score_detail;
   g_position.metadata_reconstructed     = false;

   // V20 (24): populate machine-readable thesis from HTF + setup
   g_position.thesis_lifecycle           = THESIS_VALID;
   g_position.htf_bias                   = g_htf.bias;
   g_position.htf_bias_reason            = g_htf.bias_reason;
   g_position.htf_level_high             = g_htf.prev_high;
   g_position.htf_level_low              = g_htf.prev_low;
   g_position.htf_level_mid              = g_htf.prev_mid;
   g_position.invalidation_level         = g_position.initial_sl;
   g_position.post_entry_confirmed       = false;
   g_position.post_entry_confirm_time    = 0;
   g_position.post_entry_swing_id        = 0;
   g_position.thesis                     = thesis_asm.thesis;
   g_position.stage                      = POS_ENTERED;
   g_position.trail_class                = TRAIL_NOT_ELIGIBLE;
   g_position.trail_block_reason         = "";
   if(setup_type == ENTRY_SWEEP)
      g_position.trigger_event = (direction == SIGNAL_BUY ? "SWEEP_PDL_OR_LTF_LOW" : "SWEEP_PDH_OR_LTF_HIGH");
   else if(setup_type == ENTRY_BOS)
      g_position.trigger_event = "BOS_LTF";
   else
      g_position.trigger_event = setup_name;
   if(InpUseStructuralTargets && g_htf.valid)
     {
      if(direction == SIGNAL_BUY)
        {
         g_position.target_1 = g_htf.prev_mid;
         g_position.target_2 = g_htf.prev_high;
         g_position.expected_next_leg = "BUY_toward_DAILY_50_then_PDH";
        }
      else
        {
         g_position.target_1 = g_htf.prev_mid;
         g_position.target_2 = g_htf.prev_low;
         g_position.expected_next_leg = "SELL_toward_DAILY_50_then_PDL";
        }
     }
   else
     {
      g_position.target_1 = 0;
      g_position.target_2 = 0;
      g_position.expected_next_leg = "NOT_SET";
     }
   g_position.thesis.liquidity_level = anchor_price;
   g_position.thesis.invalidation_reference = g_position.initial_sl;
   g_position.thesis.target_reference = g_position.target_1;
   g_position.thesis.expected_leg = g_position.expected_next_leg;
   g_position.thesis.initial_R = 1.0;
   if(g_position.thesis.what_invalidates == "")
      g_position.thesis.what_invalidates = "beyond_initial_SL";

   Print("[V20][THESIS] OPEN | state=VALID | strategy=", setup_name,
         " | score=", score, " | ", score_detail);
   Print("[V20][THESIS][V25]",
         " | why_market=", g_position.thesis.why_market,
         " | why_direction=", g_position.thesis.why_direction,
         " | why_level=", g_position.thesis.why_level,
         " | why_now=", g_position.thesis.why_now,
         " | invalidates=", g_position.thesis.what_invalidates,
         " | fvg=", (g_position.thesis.fvg ? "Y" : "N"),
         " | ob=", (g_position.thesis.ob ? "Y" : "N"),
         " | rejection=", (g_position.thesis.rejection ? "Y" : "N"),
         " | zone=", g_position.thesis.zone,
         " | completeness=", g_position.thesis.completeness);
   Print("[V20][THESIS][V24]",
         " | lifecycle=VALID",
         " | htf_bias=", HTFContextEngine_BiasString(),
         " | htf_reason=", g_htf.bias_reason,
         " | trigger=", g_position.trigger_event,
         " | invalidation=", DoubleToString(g_position.invalidation_level, g_digits),
         " | target_1=", DoubleToString(g_position.target_1, g_digits),
         " | target_2=", DoubleToString(g_position.target_2, g_digits),
         " | expected_next_leg=", g_position.expected_next_leg,
         " | PDH=", DoubleToString(g_htf.prev_high, g_digits),
         " | PDL=", DoubleToString(g_htf.prev_low, g_digits),
         " | MID50=", DoubleToString(g_htf.prev_mid, g_digits));
   Print("[V20][TRADE_LIFECYCLE_OPEN]",
         " | ticket=", ticket,
         " | strategy=", setup_name,
         " | direction=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
         " | score=", score,
         " | htf_bias=", HTFContextEngine_BiasString(),
         " | trigger=", g_position.trigger_event,
         " | entry=", DoubleToString(g_position.entry_price, g_digits),
         " | initial_SL=", DoubleToString(g_position.initial_sl, g_digits),
         " | initial_risk_distance=", DoubleToString(g_position.initial_risk_distance, g_digits),
         " | initial_risk_money=", DoubleToString(g_position.initial_risk_money, 2),
         " | invalidation=", DoubleToString(g_position.invalidation_level, g_digits),
         " | target_1=", DoubleToString(g_position.target_1, g_digits),
         " | target_2=", DoubleToString(g_position.target_2, g_digits),
         " | expected_next_leg=", g_position.expected_next_leg,
         " | anchor_source=", g_position.anchor_source,
         " | anchor=", DoubleToString(g_position.protected_anchor_price, g_digits),
         " | post_entry_confirmed=N",
         " | stage=INITIAL_PROTECTION");
   Print("[V20][LIVE_ENTRY]",
         " | ticket=", ticket,
         " | strategy=", setup_name,
         " | direction=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
         " | entry=", DoubleToString(g_position.entry_price, g_digits),
         " | sl=", DoubleToString(g_position.initial_sl, g_digits),
         " | risk_money=", DoubleToString(g_position.initial_risk_money, 2),
         " | volume=", DoubleToString(lots, 2),
         " | htf=", HTFContextEngine_BiasString(),
         " | trigger=", g_position.trigger_event,
         " | anchor_source=", g_position.anchor_source,
         " | class=EXECUTION");

   // Forensic only — no decision effect
   if(InpForensicTrailLogging)
     {
      bool before_entry = (anchor_bar_time > 0 && g_position.open_time > 0 && anchor_bar_time <= g_position.open_time);
      bool after_entry  = (anchor_bar_time > 0 && g_position.open_time > 0 && anchor_bar_time > g_position.open_time);
      Print("[V20][FORENSIC][ENTRY_SNAPSHOT]",
            " | symbol=", g_symbol,
            " | time=", TimeToString(TimeCurrent(), TIME_DATE|TIME_SECONDS),
            " | ticket=", ticket,
            " | strategy=", setup_name,
            " | direction=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | chart_timeframe=", EnumToString((ENUM_TIMEFRAMES)Period()),
            " | context_timeframe=", EnumToString(InpContextTimeframe),
            " | entry_reference=", DoubleToString(entry_est, g_digits),
            " | actual_fill=", DoubleToString(g_position.entry_price, g_digits),
            " | initial_sl=", DoubleToString(g_position.initial_sl, g_digits),
            " | sizing_sl=", DoubleToString(g_position.initial_sl, g_digits),
            " | initial_risk_distance=", DoubleToString(g_position.initial_risk_distance, g_digits),
            " | initial_risk_money=", DoubleToString(g_position.initial_risk_money, 2),
            " | volume=", DoubleToString(PositionGetDouble(POSITION_VOLUME), 2),
            " | score=", score,
            " | score_detail=", score_detail,
            " | thesis_state=VALID",
            " | thesis_direction=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | thesis_invalidation=NOT_TRACKED_AS_STRUCTURED_FIELD",
            " | expected_next_leg=", g_position.expected_next_leg,
            " | target_1=", DoubleToString(g_position.target_1, g_digits),
            " | target_2=", DoubleToString(g_position.target_2, g_digits),
            " | htf_bias=", HTFContextEngine_BiasString(),
            " | htf_reason=", g_htf.bias_reason,
            " | trigger_event=", g_position.trigger_event,
            " | post_entry_confirmed=NO",
            " | post_entry_confirmation_rule=REQUIRE_HL_LH_AFTER_ENTRY",
            " | anchor_source=", g_position.anchor_source,
            " | anchor_price=", DoubleToString(g_position.protected_anchor_price, g_digits),
            " | anchor_type=", g_position.anchor_source,
            " | anchor_bar_time=", (g_position.anchor_bar_time > 0 ? TimeToString(g_position.anchor_bar_time, TIME_DATE|TIME_SECONDS) : "UNAVAILABLE"),
            " | anchor_structure_id=", g_position.protected_anchor_swing_id,
            " | anchor_created_before_entry=", (before_entry ? "YES" : (g_position.anchor_bar_time == 0 ? "UNAVAILABLE" : "NO")),
            " | anchor_created_after_entry=", (after_entry ? "YES" : (g_position.anchor_bar_time == 0 ? "UNAVAILABLE" : "NO")),
            " | pure_atr_path=", (pure_atr_path ? "Y" : "N"),
            " | entry_atr=", DoubleToString(atr, g_digits));
     }

   if(setup_type == ENTRY_SWEEP)
      SweepEngine_MarkConsumed(direction); // Audit #8: one sweep -> at most one entry

   QualityEngine_MarkOpportunityConsumed(best); // event-based opportunity state

   // Journal MUST exist before any emergency close (lifecycle invariant)
   TradeJournal_OpenRecord(signal_id, setup_type, direction, g_position.entry_price,
                            PositionGetDouble(POSITION_VOLUME), g_position.initial_sl,
                            g_position.initial_risk_distance, g_struct.state,
                            initial_risk_money, anchor_swing_id, anchor_price,
                            entry_bos_id, entry_sweep_id, atr);

   // STEP 3: attach ORDER/POSITION/DEAL_IN telemetry to active journal record
   if(g_current_trade_active)
     {
      g_current_trade.order_ticket         = g_exec_last_order;
      g_current_trade.order_retcode        = g_exec_last_retcode;
      g_current_trade.request_entry_price  = g_exec_last_request_price;
      g_current_trade.result_price         = g_exec_last_result_price;
      g_current_trade.risk_budget          = equity * (InpRiskPercent / 100.0) * risk_mult;
      g_current_trade.ocp_expected_loss    = initial_risk_money;
      g_current_trade.tick_size_at_entry   = g_tick_size;
      g_current_trade.tick_value_at_entry  = g_tick_value;
      g_current_trade.point_at_entry       = g_point;

      // Best-effort DEAL_ENTRY_IN lookup (do not invent prices)
      double deal_in_px = 0.0;
      ulong  deal_in_tk = 0;
      if(HistorySelectByPosition(ticket))
        {
         int total_deals = HistoryDealsTotal();
         for(int di = total_deals - 1; di >= 0; di--)
           {
            ulong dtk = HistoryDealGetTicket(di);
            if(dtk == 0) continue;
            if(HistoryDealGetInteger(dtk, DEAL_POSITION_ID) != (long)ticket) continue;
            long entry_type = HistoryDealGetInteger(dtk, DEAL_ENTRY);
            if(entry_type != DEAL_ENTRY_IN && entry_type != DEAL_ENTRY_INOUT) continue;
            deal_in_px = HistoryDealGetDouble(dtk, DEAL_PRICE);
            deal_in_tk = dtk;
            break;
           }
        }
      g_current_trade.deal_in_price  = deal_in_px;
      g_current_trade.deal_in_ticket = deal_in_tk;

      Print("[V20][EXEC][POSITION] ticket=", ticket,
            " | open=", DoubleToString(g_position.entry_price, g_digits),
            " | SL=", DoubleToString(g_position.initial_sl, g_digits),
            " | vol=", DoubleToString(PositionGetDouble(POSITION_VOLUME), 2));
      if(deal_in_tk > 0)
         Print("[V20][EXEC][DEAL_IN] ticket=", deal_in_tk,
               " | DEAL_PRICE=", DoubleToString(deal_in_px, g_digits),
               " | volume=", DoubleToString(PositionGetDouble(POSITION_VOLUME), 2));
      else
         Print("[V20][EXEC][DEAL_IN] unavailable | position=", ticket,
               " | open_price_used=", DoubleToString(g_position.entry_price, g_digits));
     }

   PositionManager_SaveState();
   VisualManager_DrawEntry(g_position.entry_price, direction, ticket);
   VisualManager_DrawSL(g_position.current_sl, ticket);

   // POST-FILL excess slippage policy (FIX 2B-1: risk-budget conditional)
   // FIX 2A already classified adverse excess into g_last_fill_slippage_excess.
   // Close only when actual money risk to structural SL exceeds the same
   // canonical budget used at sizing: equity × InpRiskPercent% × risk_mult.
   // Within budget → keep position; normal QL / thesis / trail / SL manage it.
   if(InpRejectOnExcessSlippage && g_last_fill_slippage_excess)
     {
      double vol_pf   = PositionGetDouble(POSITION_VOLUME);
      double entry_pf = g_position.entry_price;
      double sl_pf    = g_position.initial_sl;
      double risk_budget = equity * (InpRiskPercent / 100.0) * risk_mult; // canonical sizing budget
      // Reuse existing 1.02 money tolerance from post-cap risk revalidation above
      const double money_eps_mult = 1.02;

      bool risk_known = false;
      double actual_money_risk = 0.0;
      if(vol_pf > 0.0 && entry_pf > 0.0 && sl_pf > 0.0 && risk_budget > 0.0)
        {
         double ocp_pnl = 0.0;
         ENUM_ORDER_TYPE ocp_type = (direction == SIGNAL_BUY) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
         if(OrderCalcProfit(ocp_type, g_symbol, vol_pf, entry_pf, sl_pf, ocp_pnl))
           {
            actual_money_risk = MathAbs(ocp_pnl);
            risk_known = true;
           }
        }

      if(!risk_known)
        {
         // Unknown risk ≠ confirmed safe: preserve existing emergency-close path
         g_stat_slippage_closes++;
         Print("[V20][EXEC] SLIPPAGE_EXCESS_RISK_UNKNOWN | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
               " | ticket=", ticket,
               " | entry=", DoubleToString(entry_pf, g_digits),
               " | SL=", DoubleToString(sl_pf, g_digits),
               " | vol=", DoubleToString(vol_pf, 2),
               " | slip_pts=", DoubleToString(g_last_fill_slippage_points, 1),
               " | limit=", InpMaxSlippagePoints,
               " | policy=FALLBACK_EXIT_SLIPPAGE");
         ExitEngine_RequestClose(EXIT_SLIPPAGE);
         g_last_fill_slippage_excess = false;
         g_entry_in_flight = false;
         return;
        }

      if(actual_money_risk > risk_budget * money_eps_mult)
        {
         // Over budget → existing EXIT_SLIPPAGE path unchanged
         g_stat_slippage_closes++;
         Print("[V20][EXEC] SLIPPAGE_EXCESS_OVER_RISK_BUDGET | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
               " | ticket=", ticket,
               " | entry=", DoubleToString(entry_pf, g_digits),
               " | SL=", DoubleToString(sl_pf, g_digits),
               " | vol=", DoubleToString(vol_pf, 2),
               " | actual_money_risk=", DoubleToString(actual_money_risk, 2),
               " | risk_budget=", DoubleToString(risk_budget, 2),
               " | slip_pts=", DoubleToString(g_last_fill_slippage_points, 1),
               " | limit=", InpMaxSlippagePoints,
               " | policy=EXIT_SLIPPAGE");
         ExitEngine_RequestClose(EXIT_SLIPPAGE);
         g_last_fill_slippage_excess = false;
         g_entry_in_flight = false;
         return;
        }

      // Within budget → keep position; clear excess so no EXIT_SLIPPAGE
      Print("[V20][EXEC] SLIPPAGE_EXCESS_ACCEPTED | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | ticket=", ticket,
            " | entry=", DoubleToString(entry_pf, g_digits),
            " | SL=", DoubleToString(sl_pf, g_digits),
            " | vol=", DoubleToString(vol_pf, 2),
            " | actual_money_risk=", DoubleToString(actual_money_risk, 2),
            " | risk_budget=", DoubleToString(risk_budget, 2),
            " | slip_pts=", DoubleToString(g_last_fill_slippage_points, 1),
            " | limit=", InpMaxSlippagePoints,
            " | excess_cleared=true | policy=KEEP_NORMAL_MANAGEMENT");
      g_last_fill_slippage_excess = false;
     }

   g_entry_in_flight = false;
  }

#endif // V20_ENTRY_ENGINE_MQH
