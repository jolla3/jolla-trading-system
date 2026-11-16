//+------------------------------------------------------------------+
//| TrailingEngine.mqh                                                   |
//| Owns: structural SL, breakeven. Rulebook Sec 39-46.                  |
//| CORE V20 FEATURE - not optional (Rulebook Sec 39).                  |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #3, #43, #44, #46, #47.     |
//|                                                                        |
//| Fix #3: RefreshAnchor now queries StructureEngine_GetLatestValidHL/  |
//| LatestValidLH from the full history (not a single mutable slot), so  |
//| a genuinely newer HL/LH is never missed because the most-recent       |
//| swing happened to classify as LL/HH.                                  |
//| Fix #44: breakeven_done is only set AFTER broker confirms the SL      |
//| modification (not optimistically on trigger condition alone). If the  |
//| SLTP modify fails, the trigger remains active so the next candle      |
//| retry path can retry.                                                  |
//| Fix #47: PositionManager_SaveState() is called after every            |
//| confirmed SL improvement so a restart between trail events always     |
//| recovers the most recent anchor.                                      |
//+------------------------------------------------------------------+
#ifndef V20_TRAILING_ENGINE_MQH
#define V20_TRAILING_ENGINE_MQH

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"

#include "PositionManager.mqh"
#include "../Market/StructureEngine.mqh"
#include "../Risk/RiskEngine.mqh"
#include "../Diagnostics/TradeJournal.mqh"
#include "../Market/MarketData.mqh"
#include "PositionLifecycle.mqh"

// Trail throttle / anti-spam state
ulong  g_trail_next_allowed_ms = 0;  // MODEL B: next time trail modify is allowed
double g_trail_last_attempt_sl = 0;
int    g_trail_nochange_streak = 0;
datetime g_trail_last_log = 0;
datetime g_lifecycle_last_state_log = 0;
ENUM_TRAIL_CLASS g_trail_last_class = TRAIL_CLASS_NONE;
ENUM_POSITION_STAGE g_trail_last_stage = POS_FLAT;
string g_trail_last_block = "";
ulong  g_trail_last_ticket = 0;

//+------------------------------------------------------------------+
//| V20(25): detect post-entry structure WITHOUT requiring a better   |
//| protective anchor. Confirmation is separate from trail upgrade.   |
//| BUY: any valid HL with candle_time > open_time                     |
//| SELL: any valid LH with candle_time > open_time                    |
//| Never invents confirmation from ENTRY_EST.                         |
//+------------------------------------------------------------------+
void TrailingEngine_EvaluatePostEntryStructure()
  {
   if(!g_position.is_open) return;
   if(g_position.post_entry_confirmed) return;
   if(g_position.open_time <= 0) return;

   if(g_position.direction == SIGNAL_BUY)
     {
      SwingPoint latest_hl;
      if(!StructureEngine_GetLatestValidHL(latest_hl)) return;
      if(latest_hl.candle_time > g_position.open_time)
        {
         g_position.post_entry_confirmed = true;
         g_position.post_entry_confirm_time = latest_hl.candle_time;
         g_position.post_entry_swing_id = latest_hl.id;
         // Prefer confirmed post-entry HL as structural anchor when it improves
         // or when current anchor is ENTRY_EST (not real structure).
         bool use_as_anchor = false;
         if(g_position.anchor_source == "ENTRY_EST" || !g_position.has_anchor)
            use_as_anchor = true;
         else if(latest_hl.price > g_position.protected_anchor_price)
            use_as_anchor = true;
         if(use_as_anchor)
           {
            g_position.protected_anchor_price = latest_hl.price;
            g_position.protected_anchor_swing_id = latest_hl.id;
            g_position.has_anchor = true;
            g_position.anchor_source = "SWING";
            g_position.anchor_bar_time = latest_hl.candle_time;
           }
         Print("[V20][THESIS] POST_ENTRY_CONFIRM | BUY HL id=", latest_hl.id,
               " | price=", DoubleToString(latest_hl.price, g_digits),
               " | after_entry=YES | anchor_now=", g_position.anchor_source);
        }
     }
   else
     {
      SwingPoint latest_lh;
      if(!StructureEngine_GetLatestValidLH(latest_lh)) return;
      if(latest_lh.candle_time > g_position.open_time)
        {
         g_position.post_entry_confirmed = true;
         g_position.post_entry_confirm_time = latest_lh.candle_time;
         g_position.post_entry_swing_id = latest_lh.id;
         bool use_as_anchor = false;
         if(g_position.anchor_source == "ENTRY_EST" || !g_position.has_anchor)
            use_as_anchor = true;
         else if(latest_lh.price < g_position.protected_anchor_price)
            use_as_anchor = true;
         if(use_as_anchor)
           {
            g_position.protected_anchor_price = latest_lh.price;
            g_position.protected_anchor_swing_id = latest_lh.id;
            g_position.has_anchor = true;
            g_position.anchor_source = "SWING";
            g_position.anchor_bar_time = latest_lh.candle_time;
           }
         Print("[V20][THESIS] POST_ENTRY_CONFIRM | SELL LH id=", latest_lh.id,
               " | price=", DoubleToString(latest_lh.price, g_digits),
               " | after_entry=YES | anchor_now=", g_position.anchor_source);
        }
     }
  }

//+------------------------------------------------------------------+
//| V20(25): human-readable management stage from live R + structure    |
//+------------------------------------------------------------------+
string TrailingEngine_ManagementStage(const double r_now)
  {
   if(!g_position.is_open) return "FLAT";
   ENUM_POSITION_STAGE st = PositionLifecycle_Classify(g_position, r_now);
   g_position.stage = st;
   return PositionLifecycle_StageName(st);
  }

void TrailingEngine_LogSLNotModified(const string reason,
                                     const double market_px,
                                     const double current_sl,
                                     const double atr,
                                     const double r_now,
                                     const double candidate)
  {
   ENUM_POSITION_STAGE st = PositionLifecycle_Classify(g_position, r_now);
   bool chg = (g_position.ticket != g_trail_last_ticket) ||
              (st != g_trail_last_stage) ||
              (reason != g_trail_last_block);
   if(!chg)
      return;
   g_trail_last_ticket = g_position.ticket;
   g_trail_last_stage = st;
   g_trail_last_block = reason;
   g_trail_last_log = TimeCurrent();
   Print("[V20][TRAIL_STATE] BLOCKED",
         " | ticket=", g_position.ticket,
         " | class=", PositionLifecycle_TrailClassName(g_position.trail_class),
         " | reason=", reason,
         " | stage=", PositionLifecycle_StageName(st),
         " | dir=", (g_position.direction == SIGNAL_BUY ? "BUY" : "SELL"),
         " | market=", DoubleToString(market_px, g_digits),
         " | current_SL=", DoubleToString(current_sl, g_digits),
         " | candidate=", DoubleToString(candidate, g_digits),
         " | R=", DoubleToString(r_now, 3),
         " | ATR=", DoubleToString(atr, g_digits),
         " | post_entry_confirmed=", (g_position.post_entry_confirmed ? "Y" : "N"),
         " | anchor_source=", g_position.anchor_source);
  }

//+------------------------------------------------------------------+
//| Refresh the position's protected structural anchor (Rulebook Sec   |
//| 40-42). Audit #3: queries full swing history via StructureEngine   |
//| query API instead of a single mutable 'last_swing_*' slot.         |
//+------------------------------------------------------------------+
void TrailingEngine_RefreshAnchor()
  {
   if(!g_position.is_open) return;

   if(g_position.direction == SIGNAL_BUY)
     {
      SwingPoint latest_hl;
      if(!StructureEngine_GetLatestValidHL(latest_hl)) return;
      if(g_position.has_anchor && latest_hl.id == g_position.protected_anchor_swing_id)
         return; // already using this swing - idempotency
      if(g_position.has_anchor && latest_hl.price <= g_position.protected_anchor_price)
         return; // new HL is not higher than current anchor - no improvement possible

      double old_a = g_position.protected_anchor_price;
      long   old_id = g_position.protected_anchor_swing_id;
      string old_src = g_position.anchor_source;
      datetime old_bt = g_position.anchor_bar_time;
      g_position.protected_anchor_price    = latest_hl.price;
      g_position.protected_anchor_swing_id = latest_hl.id;
      g_position.has_anchor = true;
      g_position.anchor_source = "SWING";
      g_position.anchor_bar_time = latest_hl.candle_time;
      // V20 (24): mark post-entry confirmation only if swing formed after open
      if(g_position.open_time > 0 && latest_hl.candle_time > g_position.open_time)
        {
         g_position.post_entry_confirmed = true;
         g_position.post_entry_confirm_time = latest_hl.candle_time;
         g_position.post_entry_swing_id = latest_hl.id;
         Print("[V20][THESIS] POST_ENTRY_CONFIRM | BUY HL id=", latest_hl.id,
               " | price=", DoubleToString(latest_hl.price, g_digits),
               " | after_entry=YES");
        }
      Print("[V20][TRAIL] BUY anchor refreshed | new HL id=", latest_hl.id,
            " | price=", DoubleToString(latest_hl.price, g_digits));
      if(InpForensicTrailLogging)
         Print("[V20][FORENSIC][ANCHOR_REFRESH]",
               " | symbol=", g_position.symbol, " | ticket=", g_position.ticket, " | direction=BUY",
               " | old_anchor=", DoubleToString(old_a, g_digits),
               " | new_anchor=", DoubleToString(latest_hl.price, g_digits),
               " | old_anchor_source=", old_src, " | new_anchor_source=SWING",
               " | old_structure_id=", old_id, " | new_structure_id=", latest_hl.id,
               " | new_bar_time=", TimeToString(latest_hl.candle_time, TIME_DATE|TIME_SECONDS),
               " | entry_time=", TimeToString(g_position.open_time, TIME_DATE|TIME_SECONDS),
               " | created_after_entry=", ((g_position.open_time > 0 && latest_hl.candle_time > g_position.open_time) ? "YES" : "NO"),
               " | reason=NEWER_HL");
     }
   else
     {
      SwingPoint latest_lh;
      if(!StructureEngine_GetLatestValidLH(latest_lh)) return;
      if(g_position.has_anchor && latest_lh.id == g_position.protected_anchor_swing_id)
         return;
      if(g_position.has_anchor && latest_lh.price >= g_position.protected_anchor_price)
         return; // new LH is not lower than current anchor - no improvement possible

      double old_a = g_position.protected_anchor_price;
      long   old_id = g_position.protected_anchor_swing_id;
      string old_src = g_position.anchor_source;
      g_position.protected_anchor_price    = latest_lh.price;
      g_position.protected_anchor_swing_id = latest_lh.id;
      g_position.has_anchor = true;
      g_position.anchor_source = "SWING";
      g_position.anchor_bar_time = latest_lh.candle_time;
      if(g_position.open_time > 0 && latest_lh.candle_time > g_position.open_time)
        {
         g_position.post_entry_confirmed = true;
         g_position.post_entry_confirm_time = latest_lh.candle_time;
         g_position.post_entry_swing_id = latest_lh.id;
         Print("[V20][THESIS] POST_ENTRY_CONFIRM | SELL LH id=", latest_lh.id,
               " | price=", DoubleToString(latest_lh.price, g_digits),
               " | after_entry=YES");
        }
      Print("[V20][TRAIL] SELL anchor refreshed | new LH id=", latest_lh.id,
            " | price=", DoubleToString(latest_lh.price, g_digits));
      if(InpForensicTrailLogging)
         Print("[V20][FORENSIC][ANCHOR_REFRESH]",
               " | symbol=", g_position.symbol, " | ticket=", g_position.ticket, " | direction=SELL",
               " | old_anchor=", DoubleToString(old_a, g_digits),
               " | new_anchor=", DoubleToString(latest_lh.price, g_digits),
               " | old_anchor_source=", old_src, " | new_anchor_source=SWING",
               " | old_structure_id=", old_id, " | new_structure_id=", latest_lh.id,
               " | new_bar_time=", TimeToString(latest_lh.candle_time, TIME_DATE|TIME_SECONDS),
               " | entry_time=", TimeToString(g_position.open_time, TIME_DATE|TIME_SECONDS),
               " | created_after_entry=", ((g_position.open_time > 0 && latest_lh.candle_time > g_position.open_time) ? "YES" : "NO"),
               " | reason=NEWER_LH");
     }
  }

//+------------------------------------------------------------------+
//| Compute the best legal SL candidate from structural trail +        |
//| breakeven. Apply strict monotonicity (Rulebook Sec 43, 46) and     |
//| send TRADE_ACTION_SLTP only if a genuine improvement exists.       |
//| ATR shift 1 (closed candle) prevents intra-bar repaint.            |
//+------------------------------------------------------------------+
void TrailingEngine_Manage(const double atr)
  {
   if(!g_position.is_open) return;
   if(atr <= 0) return;
   if(g_position.ticket == 0) return;

   // V20(25): evaluate post-entry structure every management pass
   TrailingEngine_EvaluatePostEntryStructure();

   //--- Interval gate MODEL B: next_allowed in future — no unsigned wrap subtraction
   ulong now_ms = GetTickCount();
   if(g_trail_next_allowed_ms != 0 && now_ms < g_trail_next_allowed_ms)
      return;

   //--- Always start from FRESH market + broker distances
   double bid = MarketData_Bid();
   double ask = MarketData_Ask();
   double market_px = (g_position.direction == SIGNAL_BUY) ? bid : ask;
   double current_sl = g_position.current_sl;

   // Sync local SL from broker if available (stale local vs broker)
   if(PositionSelectByTicket(g_position.ticket))
     {
      double bsl = PositionGetDouble(POSITION_SL);
      if(bsl > 0) current_sl = bsl;
     }

   double stops_dist = MarketData_StopsLevelPrice();
   double freeze_dist = MarketData_FreezeLevelPrice();
   double min_legal = MathMax(stops_dist, freeze_dist);
   if(min_legal <= 0) min_legal = g_point * 10;
   // Broker 10016 often needs stricter than reported StopsLevel (race + freeze)
   // Use 1.5x reported minimum + 2 points safety
   double min_legal_safe = min_legal * 1.5 + g_point * 2.0;

   // Direction-aware legal boundary from FRESH price
   double max_buy_sl  = bid - min_legal_safe;
   double min_sell_sl = ask + min_legal_safe;

   double best_sl = current_sl;
   bool   have_candidate = false;
   bool   be_triggered = false;
   string trail_reason = "NONE";
   double sl_pct = 0, sl_atr = 0, trail_pct = InpBaseTrailPercent;

   // Observation candidates (also drive production ATR trail logs)
   double forensic_struct_cand = 0;
   double forensic_hybrid_cand = 0;
   double forensic_be_cand = 0;
   bool   forensic_struct_elig = false;
   bool   forensic_hybrid_elig = false;
   bool   forensic_be_elig = false;
   double forensic_before_clamp = 0;
   string block_reason = "";

   // profit for structural gate (computed early) — origin = actual fill
   double profit_delta_early = (g_position.direction == SIGNAL_BUY)
      ? (market_px - g_position.entry_price)
      : (g_position.entry_price - market_px);

   double profit_delta = profit_delta_early;
   double r_now_act = 0.0;
   if(g_position.initial_risk_distance > 0.0)
      r_now_act = profit_delta / g_position.initial_risk_distance;

   // Lifecycle state log: stage change or every 30s (not 5s, not every tick)
   ENUM_POSITION_STAGE life_st = PositionLifecycle_Classify(g_position, r_now_act);
   g_position.stage = life_st;
   bool life_chg = (g_position.ticket != g_trail_last_ticket) || (life_st != g_trail_last_stage);
   if(life_chg || (TimeCurrent() - g_lifecycle_last_state_log >= 30))
     {
      g_lifecycle_last_state_log = TimeCurrent();
      if(life_chg)
         Print("[V20][POSITION_STATE] CHANGED | ticket=", g_position.ticket,
               " | stage=", PositionLifecycle_StageName(life_st),
               " | prev=", PositionLifecycle_StageName(g_trail_last_stage),
               " | R=", DoubleToString(r_now_act, 3),
               " | post_entry_confirmed=", (g_position.post_entry_confirmed ? "Y" : "N"));
      double leg_progress = 0.0;
      if(g_position.target_1 > 0.0 && g_position.initial_risk_distance > 0.0)
        {
         if(g_position.direction == SIGNAL_BUY)
            leg_progress = (market_px - g_position.entry_price) / MathMax(g_point, MathAbs(g_position.target_1 - g_position.entry_price));
         else
            leg_progress = (g_position.entry_price - market_px) / MathMax(g_point, MathAbs(g_position.entry_price - g_position.target_1));
        }
      Print("[V20][TRADE_LIFECYCLE_STATE]",
            " | ticket=", g_position.ticket,
            " | age_s=", (int)(TimeCurrent() - g_position.open_time),
            " | stage=", PositionLifecycle_StageName(life_st),
            " | market=", DoubleToString(market_px, g_digits),
            " | R=", DoubleToString(r_now_act, 3),
            " | ATR=", DoubleToString(atr, g_digits),
            " | current_SL=", DoubleToString(current_sl, g_digits),
            " | post_entry_confirmed=", (g_position.post_entry_confirmed ? "Y" : "N"),
            " | trail_class=", PositionLifecycle_TrailClassName(g_position.trail_class),
            " | expected_leg=", g_position.expected_next_leg,
            " | leg_progress≈", DoubleToString(leg_progress, 3),
            " | target_1=", DoubleToString(g_position.target_1, g_digits));
     }

   //--- 1. Structural trail — confirmed structure + ATR buffer (not ENTRY_EST)
   // V20(25): post-entry confirmation is evaluated above; ENTRY_EST never qualifies.
   bool struct_ok = g_position.has_anchor && profit_delta_early >= 0.0
                    && (g_position.anchor_source != "ENTRY_EST");
   if(InpRequirePostEntryStruct)
      struct_ok = struct_ok && g_position.post_entry_confirmed;
   if(struct_ok)
     {
      forensic_struct_elig = true;
      // confirmed structural anchor ± ATR buffer
      double struct_candidate = (g_position.direction == SIGNAL_BUY)
         ? g_position.protected_anchor_price - (atr * InpStructTrailATRMult)
         : g_position.protected_anchor_price + (atr * InpStructTrailATRMult);
      forensic_struct_cand = struct_candidate;
      bool improves = (g_position.direction == SIGNAL_BUY)
         ? (struct_candidate > best_sl) : (struct_candidate < best_sl);
      if(improves) { best_sl = struct_candidate; have_candidate = true; trail_reason = "STRUCTURAL"; }
      else
         block_reason = "STRUCTURAL_NO_IMPROVEMENT";
     }
   else
     {
      if(profit_delta_early < 0.0)
         block_reason = "ADVERSE_NO_STRUCTURAL";
      else if(!g_position.has_anchor)
         block_reason = "NO_VALID_ANCHOR";
      else if(g_position.anchor_source == "ENTRY_EST")
         block_reason = "ANCHOR_IS_ENTRY_EST";
      else if(InpRequirePostEntryStruct && !g_position.post_entry_confirmed)
         block_reason = "WAITING_POST_ENTRY_STRUCTURE";
     }

   //--- 2. Breakeven
   if(InpBreakevenEnabled && !g_position.breakeven_done && g_position.initial_risk_distance > 0)
     {
      double r_progress = r_now_act;
      if(r_progress >= InpBreakevenTriggerR)
        {
         forensic_be_elig = true;
         double be_candidate = (g_position.direction == SIGNAL_BUY)
            ? g_position.entry_price + (InpBreakevenBufferR * g_position.initial_risk_distance)
            : g_position.entry_price - (InpBreakevenBufferR * g_position.initial_risk_distance);
         forensic_be_cand = be_candidate;
         bool improves = (g_position.direction == SIGNAL_BUY)
            ? (be_candidate > best_sl) : (be_candidate < best_sl);
         if(improves) { best_sl = be_candidate; have_candidate = true; be_triggered = true; trail_reason = "BREAKEVEN"; }
        }
     }

   //--- 3. Hybrid % + ATR — still gated by InpTrailActivationR (FIX 1 frozen)
   // When post-entry structure is confirmed, ATR is also applied as buffer in stage 1.
   bool trail_activation_ready = (g_position.initial_risk_distance > 0.0) && (r_now_act >= InpTrailActivationR);

   if(!trail_activation_ready)
     {
      g_position.trail_class = TRAIL_NOT_ELIGIBLE;
      g_position.trail_block_reason = "R_BELOW_InpTrailActivationR";
      if(g_trail_last_class != TRAIL_NOT_ELIGIBLE || g_position.ticket != g_trail_last_ticket)
        {
         Print("[V20][TRAIL_STATE] NOT_ELIGIBLE",
               " | ticket=", g_position.ticket,
               " | activation_reason=R_BELOW_InpTrailActivationR",
               " | R=", DoubleToString(r_now_act, 3),
               " | need_R>=", DoubleToString(InpTrailActivationR, 3),
               " | ATR=", DoubleToString(atr, g_digits),
               " | current_SL=", DoubleToString(current_sl, g_digits),
               " | post_entry_confirmed=", (g_position.post_entry_confirmed ? "Y" : "N"));
         g_trail_last_class = TRAIL_NOT_ELIGIBLE;
        }
      if(block_reason == "")
         block_reason = "ATR_ACTIVATION_NOT_READY";
     }
   else if(trail_activation_ready && (!InpTrailStartsInProfit || profit_delta > 0) && atr > 0)
     {
      forensic_hybrid_elig = true;
      if(InpUseAdaptivePercent && g_position.initial_risk_distance > 0)
        {
         double r_now = r_now_act;
         if(r_now < 0.5) trail_pct = InpMinTrailPercent;
         else if(r_now > 2.0) trail_pct = InpMaxTrailPercent;
         else trail_pct = InpBaseTrailPercent;
        }
      double lock = profit_delta * (trail_pct / 100.0);
      sl_pct = (g_position.direction == SIGNAL_BUY)
         ? g_position.entry_price + lock
         : g_position.entry_price - lock;
      // ATR trail relative to market (protective side only)
      sl_atr = (g_position.direction == SIGNAL_BUY)
         ? market_px - InpTrailATRMult * atr
         : market_px + InpTrailATRMult * atr;

      double hybrid;
      string atr_mode = "HYBRID";
      if(InpTrailMethod == 0) { hybrid = sl_pct; atr_mode = "PCT"; }
      else if(InpTrailMethod == 1) { hybrid = sl_atr; atr_mode = "ATR"; }
      else
        {
         hybrid = (g_position.direction == SIGNAL_BUY) ? MathMax(sl_pct, sl_atr) : MathMin(sl_pct, sl_atr);
         atr_mode = "HYBRID";
        }
      forensic_hybrid_cand = hybrid;
      if(g_trail_last_class != TRAIL_MODIFIED && g_trail_last_class != TRAIL_CANDIDATE_NOT_IMPROVING)
         Print("[V20][ATR_TRAIL_CANDIDATE]",
            " | ticket=", g_position.ticket,
            " | mode=", atr_mode,
            " | candidate=", DoubleToString(hybrid, g_digits),
            " | sl_pct=", DoubleToString(sl_pct, g_digits),
            " | sl_atr=", DoubleToString(sl_atr, g_digits),
            " | R=", DoubleToString(r_now_act, 3),
            " | ATR=", DoubleToString(atr, g_digits),
            " | market=", DoubleToString(market_px, g_digits),
            " | current_SL=", DoubleToString(current_sl, g_digits));
      bool improves = (g_position.direction == SIGNAL_BUY)
         ? (hybrid > best_sl) : (hybrid < best_sl);
      if(improves)
        {
         best_sl = hybrid;
         have_candidate = true;
         trail_reason = atr_mode;
        }
      else
        {
         if(g_trail_last_class != TRAIL_CANDIDATE_NOT_IMPROVING)
           {
            Print("[V20][TRAIL_STATE] CANDIDATE_NOT_IMPROVING",
                  " | ticket=", g_position.ticket,
                  " | candidate=", DoubleToString(hybrid, g_digits),
                  " | current_SL=", DoubleToString(current_sl, g_digits),
                  " | R=", DoubleToString(r_now_act, 3));
            g_trail_last_class = TRAIL_CANDIDATE_NOT_IMPROVING;
           }
         if(block_reason == "")
            block_reason = "NO_IMPROVEMENT";
        }
     }

   if(!have_candidate)
     {
      if(block_reason == "")
         block_reason = "NO_CANDIDATE";
      g_position.trail_class = PositionLifecycle_TrailClass(trail_activation_ready, false, false, false, block_reason);
      g_position.trail_block_reason = block_reason;
      TrailingEngine_LogSLNotModified(block_reason, market_px, current_sl, atr, r_now_act, best_sl);
      return;
     }

   forensic_before_clamp = best_sl;

   //--- Clamp candidate into broker-legal zone FROM FRESH prices BEFORE validate
   if(g_position.direction == SIGNAL_BUY)
     {
      if(best_sl > max_buy_sl) best_sl = max_buy_sl;
     }
   else
     {
      if(best_sl < min_sell_sl) best_sl = min_sell_sl;
     }
   best_sl = NormalizeDouble(best_sl, g_digits);

   // Forensic TRAIL_CANDIDATES — observation only (after clamp; before send)
   if(InpForensicTrailLogging)
     {
      string struct_gate = (g_position.has_anchor && profit_delta_early >= 0.0) ? "PASS" : "FAIL";
      string hybrid_gate = trail_activation_ready ? "PASS" : "FAIL";
      string be_gate = forensic_be_elig ? "PASS" : "FAIL";
      Print("[V20][FORENSIC][TRAIL_CANDIDATES]",
            " | symbol=", g_position.symbol,
            " | ticket=", g_position.ticket,
            " | time=", TimeToString(TimeCurrent(), TIME_DATE|TIME_SECONDS),
            " | direction=", (g_position.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | entry_price=", DoubleToString(g_position.entry_price, g_digits),
            " | current_bid=", DoubleToString(bid, g_digits),
            " | current_ask=", DoubleToString(ask, g_digits),
            " | initial_sl=", DoubleToString(g_position.initial_sl, g_digits),
            " | current_sl=", DoubleToString(current_sl, g_digits),
            " | initial_risk_distance=", DoubleToString(g_position.initial_risk_distance, g_digits),
            " | profit_delta=", DoubleToString(profit_delta, g_digits),
            " | R=", DoubleToString(r_now_act, 3),
            " | atr=", DoubleToString(atr, g_digits),
            " | anchor_price=", DoubleToString(g_position.protected_anchor_price, g_digits),
            " | anchor_source=", g_position.anchor_source,
            " | anchor_bar_time=", (g_position.anchor_bar_time > 0 ? TimeToString(g_position.anchor_bar_time, TIME_DATE|TIME_SECONDS) : "UNAVAILABLE"),
            " | anchor_structure_id=", g_position.protected_anchor_swing_id,
            " | structural_eligible=", (forensic_struct_elig ? "YES" : "NO"),
            " | structural_candidate=", (forensic_struct_elig ? DoubleToString(forensic_struct_cand, g_digits) : "NOT_ELIGIBLE"),
            " | hybrid_eligible=", (forensic_hybrid_elig ? "YES" : "NO"),
            " | hybrid_candidate=", (forensic_hybrid_elig ? DoubleToString(forensic_hybrid_cand, g_digits) : "NOT_ELIGIBLE"),
            " | breakeven_eligible=", (forensic_be_elig ? "YES" : "NO"),
            " | breakeven_candidate=", (forensic_be_elig ? DoubleToString(forensic_be_cand, g_digits) : "NOT_ELIGIBLE"),
            " | structural_gate_result=", struct_gate,
            " | hybrid_gate_result=", hybrid_gate,
            " | breakeven_gate_result=", be_gate,
            " | broker_stops_level=", DoubleToString(stops_dist, g_digits),
            " | broker_freeze_level=", DoubleToString(freeze_dist, g_digits),
            " | min_legal_safe=", DoubleToString(min_legal_safe, g_digits),
            " | candidate_before_clamp=", DoubleToString(forensic_before_clamp, g_digits),
            " | candidate_after_clamp=", DoubleToString(best_sl, g_digits),
            " | selected_candidate=", DoubleToString(best_sl, g_digits),
            " | selected_reason=", trail_reason,
            " | improves_current_sl=", (((g_position.direction == SIGNAL_BUY) ? (best_sl > current_sl) : (best_sl < current_sl)) ? "YES" : "NO"));
     }

   //--- Meaningful improvement gate (points)
   double improve_pts = MathAbs(best_sl - current_sl) / g_point;
   if(improve_pts < InpTrailMinImprovePoints)
     {
      g_trail_nochange_streak++;
      // Throttled log only
      if(g_trail_nochange_streak == 1 || (g_trail_nochange_streak % 50) == 0)
        {
         if(TimeCurrent() != g_trail_last_log)
           {
            Print("[V20][TRAIL] TRAIL_SKIPPED_NO_IMPROVEMENT | improve_pts=", DoubleToString(improve_pts, 1),
                  " < min=", DoubleToString(InpTrailMinImprovePoints, 1),
                  " | streak=", g_trail_nochange_streak);
            g_trail_last_log = TimeCurrent();
           }
        }
      return;
     }

   // Monotonicity
   bool improves = (g_position.direction == SIGNAL_BUY)
      ? (best_sl > current_sl) : (best_sl < current_sl);
   if(!improves)
     {
      g_trail_nochange_streak++;
      if(g_trail_nochange_streak == 1 || (g_trail_nochange_streak % 50) == 0)
        {
         if(TimeCurrent() != g_trail_last_log)
           {
            Print("[V20][TRAIL] TRAIL_SKIPPED_NO_IMPROVEMENT | candidate=", DoubleToString(best_sl, g_digits),
                  " current=", DoubleToString(current_sl, g_digits),
                  " | streak=", g_trail_nochange_streak);
            g_trail_last_log = TimeCurrent();
           }
        }
      return;
     }

   // Duplicate candidate suppression
   if(g_trail_last_attempt_sl > 0 && MathAbs(best_sl - g_trail_last_attempt_sl) < g_point * 0.5)
     {
      g_trail_nochange_streak++;
      return;
     }

   // Final ValidateSL (may adjust further) — re-read price
   bid = MarketData_Bid();
   ask = MarketData_Ask();
   double reference_price = (g_position.direction == SIGNAL_BUY) ? bid : ask;
   double validated_sl = best_sl;
   if(!RiskEngine_ValidateSL(g_position.direction, reference_price, validated_sl))
     {
      if(TimeCurrent() != g_trail_last_log)
        {
         Print("[V20][TRAIL] TRAIL_BROKER_INVALID | cand=", DoubleToString(best_sl, g_digits),
               " | retaining ", DoubleToString(current_sl, g_digits));
         g_trail_last_log = TimeCurrent();
        }
      g_trail_last_attempt_sl = best_sl;
      return;
     }

   // Re-check monotonicity after validation adjust
   improves = (g_position.direction == SIGNAL_BUY)
      ? (validated_sl > current_sl + g_point * InpTrailMinImprovePoints * 0.5)
      : (validated_sl < current_sl - g_point * InpTrailMinImprovePoints * 0.5);
   if(!improves)
     {
      g_trail_nochange_streak++;
      g_trail_last_attempt_sl = validated_sl;
      // Throttled — was the main spam source
      if(g_trail_nochange_streak == 1 || (g_trail_nochange_streak % 100) == 0)
        {
         Print("[V20][TRAIL] TRAIL_SKIPPED_NO_IMPROVEMENT | validated=", DoubleToString(validated_sl, g_digits),
               " current=", DoubleToString(current_sl, g_digits), " streak=", g_trail_nochange_streak);
        }
      return;
     }

   //--- Submit immediately after fresh validation
   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   req.action   = TRADE_ACTION_SLTP;
   req.symbol   = g_symbol;
   req.position = g_position.ticket;
   req.sl       = validated_sl;
   if(PositionSelectByTicket(g_position.ticket))
      req.tp = PositionGetDouble(POSITION_TP);

   g_trail_last_attempt_sl = validated_sl;
   g_trail_next_allowed_ms = GetTickCount() + (ulong)MathMax(50, InpTrailMinIntervalMs);

   if(OrderSend(req, res) && (res.retcode == TRADE_RETCODE_DONE || res.retcode == TRADE_RETCODE_PLACED))
     {
      g_position.current_sl = req.sl;
      if(be_triggered) g_position.breakeven_done = true;
      g_trail_nochange_streak = 0;
      TradeJournal_UpdateTrailProtection(req.sl, g_position.direction,
                                          g_position.entry_price, g_position.initial_risk_distance);
      PositionManager_SaveState();
      // STEP 3 trailing forensics (behavior unchanged)
      double r_now = 0.0;
      if(g_position.initial_risk_distance > 0)
         r_now = profit_delta / g_position.initial_risk_distance;
      int age_s = (int)(TimeCurrent() - g_position.open_time);
      g_position.trail_class = TRAIL_MODIFIED;
      g_trail_last_class = TRAIL_MODIFIED;
      Print("[V20][TRAIL] TRAIL_MODIFIED | ", (g_position.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | ticket=", g_position.ticket,
            " | ", DoubleToString(current_sl, g_digits), " -> ", DoubleToString(req.sl, g_digits),
            " | reason=", trail_reason,
            " | profit=", DoubleToString(profit_delta, g_digits),
            " | R=", DoubleToString(r_now, 3),
            " | age_s=", age_s,
            " | bid=", DoubleToString(bid, g_digits),
            " | ask=", DoubleToString(ask, g_digits),
            " | ATR=", DoubleToString(atr, g_digits),
            " | retcode=", res.retcode);
      Print("[V20][TRADE_SL_MODIFIED]",
            " | ticket=", g_position.ticket,
            " | old_SL=", DoubleToString(current_sl, g_digits),
            " | new_SL=", DoubleToString(req.sl, g_digits),
            " | reason=", trail_reason,
            " | ATR=", DoubleToString(atr, g_digits),
            " | R=", DoubleToString(r_now, 3),
            " | anchor=", DoubleToString(g_position.protected_anchor_price, g_digits),
            " | anchor_source=", g_position.anchor_source,
            " | post_entry_confirmed=", (g_position.post_entry_confirmed ? "Y" : "N"),
            " | stage=", TrailingEngine_ManagementStage(r_now),
            " | broker_min=", DoubleToString(min_legal_safe, g_digits));
      if(trail_reason == "ATR" || trail_reason == "HYBRID" || trail_reason == "PCT")
         Print("[V20][ATR_TRAIL_MODIFIED]",
               " | ticket=", g_position.ticket,
               " | mode=", trail_reason,
               " | old_SL=", DoubleToString(current_sl, g_digits),
               " | new_SL=", DoubleToString(req.sl, g_digits),
               " | R=", DoubleToString(r_now, 3),
               " | ATR=", DoubleToString(atr, g_digits));
     }
   else
     {
      g_position.trail_class = TRAIL_MODIFICATION_FAILED;
      ulong backoff = (ulong)MathMax(800, InpTrailMinIntervalMs * 2);
      g_trail_next_allowed_ms = GetTickCount() + backoff;
      if(g_trail_last_class != TRAIL_MODIFICATION_FAILED)
        {
         g_trail_last_class = TRAIL_MODIFICATION_FAILED;
         if(res.retcode == 10016)
           {
            double dist_mkt = (g_position.direction == SIGNAL_BUY)
               ? (bid - validated_sl) : (validated_sl - ask);
            Print("[V20][TRAIL_STATE] MODIFY_FAILED | class=BROKER_ERROR | retcode=10016",
                  " | symbol=", g_symbol,
                  " | dir=", (g_position.direction == SIGNAL_BUY ? "BUY" : "SELL"),
                  " | bid=", DoubleToString(bid, g_digits),
                  " | ask=", DoubleToString(ask, g_digits),
                  " | currentSL=", DoubleToString(current_sl, g_digits),
                  " | finalSL=", DoubleToString(validated_sl, g_digits),
                  " | stops=", DoubleToString(stops_dist, g_digits),
                  " | freeze=", DoubleToString(freeze_dist, g_digits),
                  " | minLegalSafe=", DoubleToString(min_legal_safe, g_digits),
                  " | distToMkt=", DoubleToString(dist_mkt, g_digits),
                  " | reason=", trail_reason,
                  " | ATR=", DoubleToString(atr, g_digits),
                  " | backoff_ms=", backoff,
                  " | comment=", res.comment);
           }
         else
           {
            Print("[V20][TRAIL_STATE] MODIFY_FAILED | class=BROKER_ERROR | retcode=", res.retcode,
                  " | comment=", res.comment);
           }
        }
     }
  }


#endif // V20_TRAILING_ENGINE_MQH
