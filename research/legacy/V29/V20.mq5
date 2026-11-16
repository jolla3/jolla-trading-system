//+------------------------------------------------------------------+
//| V20.mq5                                                              |
//| Professional Structure-Driven Scalping Expert Advisor               |
//| Version 20.0 — Engineering Baseline                                 |
//| Orchestration layer only (Master Spec Sec 55). All strategy logic   |
//| lives in the included modules.                                       |
//+------------------------------------------------------------------+
#property copyright "V20 Structure-Driven Scalper"
#property version   "20.25"
#property strict

// Config MUST be first: every included module references its input vars.
#include "Config/V20Config.mqh"

// Pull in all modules via the deepest dependency chains.
// EntryEngine includes BOSEngine, SweepEngine, all Risk, all Filters,
// ExecutionEngine, PositionManager, TradeJournal, VisualManager, FunnelStats.
// TrailingEngine includes PositionManager, StructureEngine, RiskEngine, TradeJournal.
// ExitEngine includes PositionManager, FlipEngine, ExecutionEngine.
#include "Signals/EntryEngine.mqh"
#include "Trading/TrailingEngine.mqh"
#include "Trading/ExitEngine.mqh"
#include "Diagnostics/Logger.mqh"
#include "Research/HistoricalEventAssembler.mqh"
#include "Research/HistoricalEventVisual.mqh"
#include "Research/HistoricalResearchLive.mqh"

// Cached per-bar BOS event - detected unconditionally in OnNewBar section,
// consumed by EntryEngine_TryEnter in the same pass.
bool        g_bar_have_bos = false;
BOSEventData g_bar_bos_ev;

//+------------------------------------------------------------------+
//| OnInit                                                               |
//+------------------------------------------------------------------+
int OnInit()
  {
   if(!MarketData_Init(Symbol(), Period(), InpContextTimeframe, InpATRPeriod))
     {
      Print("[V20][INIT] MarketData_Init failed - EA cannot start");
      return INIT_FAILED;
     }

   int need_bars = 1 + InpSwingRightBars + InpSwingLeftBars + 5;
   if(Candle_Bars() < need_bars)
     {
      Print("[V20][INIT] Insufficient bars (", Candle_Bars(), " < ", need_bars, ") on ", Symbol(),
            " ", EnumToString(Period()));
      return INIT_FAILED;
     }

   StructureEngine_Init();
   HTFContextEngine_Init();
   HTFContextEngine_Update();
   HTFContextEngine_LogSnapshot();
   SMC_InitAll();
   if(!NormalSignalEngine_Init())
     {
      Print("[V20][INIT] NormalSignalEngine_Init failed - continuing without normal signal");
     }
   PositionManager_Init();
   AccountProtection_Init();
   AccountRiskGovernor_Init();
   TradeJournal_Init(Symbol());

   // Restart recovery: resume management of any existing V20 position.
   PositionManager_RecoverFromBroker();

   Print("[V20][INIT] V20.25 READY",
         " | symbol=", Symbol(),
         " | ExecutionTF=", EnumToString((ENUM_TIMEFRAMES)Period()),
         " | ContextTF=", EnumToString(InpContextTimeframe),
         " | daily_htf=", (InpUseDailyHTFContext ? "ON" : "OFF"),
         " | post_entry_struct=", (InpRequirePostEntryStruct ? "ON" : "OFF"),
         " | magic=", InpMagicNumber,
         " | risk=", InpRiskPercent, "%",
         " | enabled=", (string)InpTradingEnabled,
         " | ap_reset=", (InpAccountProtectionResetState ? "ON" : "OFF"),
         " | trail_activation_R=", InpTrailActivationR,
         " | hist_research=", (InpHistoricalResearchScan ? "ON" : "OFF"),
         " | hist_continuous=", (InpHistoricalResearchContinuous ? "ON" : "OFF"));
   HistLive_ResetCursor();

   // Phase 5: optional historical research scan — never places orders
   if(InpHistoricalResearchScan)
     {
      HistoricalEventVisual_Clear();
      int n = HistoricalEventAssembler_Scan(Symbol(), (ENUM_TIMEFRAMES)Period(),
                                            MathMax(2, InpHistScanBars), 2,
                                            InpHistMaxEvents, InpHistOutcomeHorizon);
      Print("[V20][HIST_SCAN] complete | events=", n,
            " | bars=", InpHistScanBars,
            " | horizon=", InpHistOutcomeHorizon,
            " | TRADING_UNCHANGED");
     }

   return INIT_SUCCEEDED;
  }

//+------------------------------------------------------------------+
//| OnDeinit                                                             |
//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   AccountRiskGovernor_Deinit();
   AccountProtection_Deinit(); // STEP 1: persist account protection before exit
   FunnelStats_PrintSummary();
   NormalSignalEngine_Deinit();
   MarketData_Deinit();
   VisualManager_ClearAll();
   Print("[V20][INIT] V20.0 STOPPED | reason=", reason);
  }

//+------------------------------------------------------------------+
//| OnTick — Master Spec Sec 55 / Rulebook Sec 105-107.                  |
//|                                                                        |
//| ORDERING INVARIANTS (must not be reordered):                         |
//| 1. Sync position state first (detect external close / SL changes).   |
//| 2. Invariant check (>1 position guard).                               |
//| 3. Tick-level protective management (quick-loss, MFE/MAE).           |
//| 4. New-bar structural processing (once per bar, gated by IsNewBar).  |
//|    a. Update structure (swings, market state).                        |
//|    b. Detect BOS / update sweep (unconditionally - Audit #6/#8).      |
//|    c. Refresh trailing anchor + manage SL (if position open).         |
//|    d. Check flip (if position open, after SL has been updated).       |
//|    e. Try entry (only if flat after flip check - Rulebook Sec 57/116).|
//+------------------------------------------------------------------+
void OnTick()
  {
   //--- 1. Detect external position closure (broker SL/TP, manual, margin call)
   if(g_position.is_open)
     {
      bool closed_externally = PositionManager_SyncAndDetectExternalClose();
      if(closed_externally)
        {
         // Final PnL and journal entry are written in OnTradeTransaction.
         // Clear visuals immediately since the position no longer exists.
         VisualManager_ClearAll();
        }
     }

   //--- 2. Invariant: at most one V20 position per symbol (Audit #48)
   PositionManager_CheckInvariant();

   //--- 3. Tick-level protective management (EVERY TICK while position open)
   // V20.4/V21.1: trailing starts when profit_delta > 0 — does NOT wait for new bar/swing.
   if(g_position.is_open)
     {
      double live_price = (g_position.direction == SIGNAL_BUY) ? MarketData_Bid() : MarketData_Ask();
      TradeJournal_UpdateMFEMAE(live_price);
      PositionManager_ReconcileBrokerSL(); // adopt broker SL if more protective / detect external change
      ExitEngine_CheckQuickLoss();         // emergency exit — every tick
      ExitEngine_CheckTarget();            // V20(24): optional structural target_1
      // Live ATR: prefer closed bar for stability; fall back to shift 0
      double atr_tick = MarketData_GetATR(1);
      if(atr_tick <= 0) atr_tick = MarketData_GetATR(0);
      TrailingEngine_Manage(atr_tick);     // hybrid % + ATR + structure — every tick
     }

   //--- 4. Structural processing — ONCE per confirmed CLOSED candle only
   // Entry timing: never finalize direction from forming candle 0.
   if(!CandleEngine_IsNewBar()) return;

   double atr = MarketData_GetATR(1); // closed-candle ATR (shift 1)

   // 4a. Structure update (swings, market state)
   StructureEngine_OnNewBar(InpSwingLeftBars, InpSwingRightBars);
   HTFContextEngine_Update(); // V20(24): previous daily H/L/50% bias

   // 4b. Detect BOS/Sweep/SMC on closed data only
   ZeroMemory(g_bar_bos_ev);
   EntryEngine_DetectSetupsThisBar(atr, g_bar_have_bos, g_bar_bos_ev);

   if(g_position.is_open)
     {
      // Structural anchor refresh only needs new confirmed HL/LH
      TrailingEngine_EvaluatePostEntryStructure(); // V20(25): confirm HL/LH after entry
      TrailingEngine_RefreshAnchor();
      ExitEngine_CheckFlip(atr); // flip uses confirmed structure
      ExitEngine_CheckThesis(atr); // thesis VALID/WEAKENING/INVALIDATED on closed bar
     }

   // 4c. Entry only after closed-candle confirmation — session is permission only
   if(!g_position.is_open)
     {
      if(InpRequireClosedCandleConfirmation)
         EntryEngine_TryEnter(atr, g_bar_have_bos, g_bar_bos_ev);
      else
         EntryEngine_TryEnter(atr, g_bar_have_bos, g_bar_bos_ev); // same path; flag reserved for future intra-bar research
     }

   // 4d. Phase 5D: continuous research on THIS closed bar only (never places orders)
   HistoricalResearchLive_OnClosedBar(Symbol(), (ENUM_TIMEFRAMES)Period());
  }

//+------------------------------------------------------------------+
//| OnTradeTransaction — single source of truth for trade outcomes.    |
//| Rulebook Sec 70; Master Spec Sec 57; Audit #15.                    |
//|                                                                        |
//| Only DEAL_ENTRY_OUT/INOUT (closing deals) trigger journal/account    |
//| protection updates. The pending reason is correlated to the exact    |
//| ticket that generated it (Audit #15), preventing stale reasons from  |
//| a failed close from being applied to an unrelated later close.        |
//+------------------------------------------------------------------+
void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest     &request,
                        const MqlTradeResult      &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD || trans.deal == 0) return;
   if(!HistoryDealSelect(trans.deal)) return;
   if(HistoryDealGetString(trans.deal, DEAL_SYMBOL) != g_symbol) return;
   if(HistoryDealGetInteger(trans.deal, DEAL_MAGIC) != (long)InpMagicNumber) return;

   long deal_entry = HistoryDealGetInteger(trans.deal, DEAL_ENTRY);
   if(deal_entry != DEAL_ENTRY_OUT && deal_entry != DEAL_ENTRY_INOUT) return;

   ulong closed_ticket = (ulong)HistoryDealGetInteger(trans.deal, DEAL_POSITION_ID);

   double profit     = HistoryDealGetDouble(trans.deal, DEAL_PROFIT);
   double swap       = HistoryDealGetDouble(trans.deal, DEAL_SWAP);
   double commission = HistoryDealGetDouble(trans.deal, DEAL_COMMISSION);
   double close_price= HistoryDealGetDouble(trans.deal, DEAL_PRICE);
   double net        = profit + swap + commission;

   // Audit #15: only accept a pending exit reason if it was set for
   // THIS specific ticket. If the ticket doesn't match (e.g. stale reason
   // from an earlier failed request) fall through to EXIT_SL classification.
   ENUM_EXIT_REASON reason = EXIT_SL; // default: broker SL hit or external close
   if(g_exit_request_pending && g_pending_exit_ticket == closed_ticket)
     {
      reason = g_pending_exit_reason;
      g_exit_request_pending = false;
      g_pending_exit_reason  = EXIT_NONE;
      g_pending_exit_ticket  = 0;
     }
   else if(g_exit_request_pending && g_pending_exit_ticket != closed_ticket)
     {
      // Stale pending reason from a different ticket - clear it and leave reason as EXIT_SL
      Print("[V20][EXIT] Stale pending exit reason for ticket ", g_pending_exit_ticket,
            " cleared (closing deal is for ticket ", closed_ticket, ") - classifying as EXIT_SL");
      g_exit_request_pending = false;
      g_pending_exit_reason  = EXIT_NONE;
      g_pending_exit_ticket  = 0;
     }

   // STEP 3: DEAL_OUT component telemetry (do not invent values)
   Print("[V20][EXEC][DEAL_OUT] deal=", trans.deal,
         " | position=", closed_ticket,
         " | price=", DoubleToString(close_price, g_digits),
         " | DEAL_PROFIT=", DoubleToString(profit, 2),
         " | DEAL_COMMISSION=", DoubleToString(commission, 2),
         " | DEAL_SWAP=", DoubleToString(swap, 2),
         " | net=", DoubleToString(net, 2));

   // Forensic EXIT_SNAPSHOT (before clearing g_position) — no trading effect
   if(InpForensicTrailLogging && g_position.is_open)
     {
      double realized_r = 0.0;
      if(g_position.initial_risk_distance > 0.0)
        {
         if(g_position.direction == SIGNAL_BUY)
            realized_r = (close_price - g_position.entry_price) / g_position.initial_risk_distance;
         else
            realized_r = (g_position.entry_price - close_price) / g_position.initial_risk_distance;
        }
      int age_s = (g_position.open_time > 0) ? (int)(TimeCurrent() - g_position.open_time) : 0;
      Print("[V20][FORENSIC][EXIT_SNAPSHOT]",
            " | symbol=", g_position.symbol,
            " | ticket=", closed_ticket,
            " | direction=", (g_position.direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | entry_price=", DoubleToString(g_position.entry_price, g_digits),
            " | exit_price=", DoubleToString(close_price, g_digits),
            " | initial_sl=", DoubleToString(g_position.initial_sl, g_digits),
            " | final_sl=", DoubleToString(g_position.current_sl, g_digits),
            " | initial_risk_distance=", DoubleToString(g_position.initial_risk_distance, g_digits),
            " | realized_R=", DoubleToString(realized_r, 3),
            " | profit_money=", DoubleToString(net, 2),
            " | exit_reason=", EnumToString(reason),
            " | entry_anchor=", DoubleToString(g_position.entry_reference_price, g_digits),
            " | entry_anchor_source=", g_position.anchor_source,
            " | final_anchor=", DoubleToString(g_position.protected_anchor_price, g_digits),
            " | final_anchor_source=", g_position.anchor_source,
            " | time_in_trade_s=", age_s,
            " | expected_next_leg=NOT_IMPLEMENTED",
            " | post_entry_confirmation=NOT_IMPLEMENTED");
     }

   TradeJournal_CloseRecord(reason, close_price, profit, net, commission, swap, trans.deal);
   AccountProtection_RegisterTradeClosed(profit);
   AccountRiskGovernor_OnPositionClosed(closed_ticket);

   PositionManager_MarkClosed(); // deletes state file; clears g_position
   VisualManager_ClearAll();

   Print("[V20][EXIT] Deal confirmed | ticket=", closed_ticket,
         " | reason=", EnumToString(reason),
         " | close=", DoubleToString(close_price, g_digits),
         " | net=", DoubleToString(net, 2),
         " | profit=", DoubleToString(profit, 2),
         " | commission=", DoubleToString(commission, 2),
         " | swap=", DoubleToString(swap, 2));
  }

//+------------------------------------------------------------------+
//| OnTradeServerError — called if the trade server sends an error     |
//| notification outside of an explicit OrderSend context.             |
//+------------------------------------------------------------------+
void OnTradeServerError(const int error)
  {
   Log_Failure(__FUNCTION__, g_symbol, "OnTradeServerError", error,
               "Trade server error received outside OrderSend context");
  }
//+------------------------------------------------------------------+
