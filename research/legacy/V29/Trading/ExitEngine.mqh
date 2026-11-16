//+------------------------------------------------------------------+
//| ExitEngine.mqh                                                       |
//| Owns: final exit decision, exit reason. Rulebook Sec 47-48, 52-58,   |
//| 59 (priority), 119-120 (broker-SL-wins edge cases).                  |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #15, #16, #21.               |
//|                                                                        |
//| g_pending_exit_reason/g_pending_exit_ticket communicate WHY and FOR   |
//| WHICH TICKET we are voluntarily closing a position to                |
//| OnTradeTransaction (in V20.mq5), which is the only place that knows  |
//| the actual broker-confirmed exit price/PnL. Audit #15 fix: the       |
//| reason is now correlated to a specific ticket, not just a bare       |
//| global, so a stale reason from an earlier failed request can never   |
//| be misapplied to a later, unrelated close. Audit #16 fix: a          |
//| close-request-pending lock stops quick-loss (or flip) from sending   |
//| a new close request every tick while an earlier one is still in      |
//| flight - "close once" (Rulebook Sec 48) is now actually enforced,    |
//| not just stated in a comment.                                         |
//+------------------------------------------------------------------+
#ifndef V20_EXIT_ENGINE_MQH
#define V20_EXIT_ENGINE_MQH

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"

#include "PositionManager.mqh"
#include "../Market/CandleEngine.mqh"
#include "../Market/StructureEngine.mqh"
#include "../Config/V20Config.mqh"
#include "FlipEngine.mqh"
#include "ExecutionEngine.mqh"

ENUM_EXIT_REASON g_pending_exit_reason = EXIT_NONE;
ulong            g_pending_exit_ticket = 0;   // which ticket the pending reason applies to
bool             g_exit_request_pending = false; // Audit #16: one in-flight close request at a time

//+------------------------------------------------------------------+
//| Central close-request sender used by both quick-loss and flip.     |
//| Refuses to send a second request while one is already pending, and  |
//| records the reason keyed to the exact ticket being closed.          |
//+------------------------------------------------------------------+
bool ExitEngine_RequestClose(const ENUM_EXIT_REASON reason)
  {
   if(g_exit_request_pending)
     {
      Print("[V20][EXIT] Close already requested for ticket ", g_pending_exit_ticket,
            " - suppressing duplicate request (reason=", EnumToString(reason), ")");
      return false;
     }

   g_exit_request_pending = true;
   g_pending_exit_reason  = reason;
   g_pending_exit_ticket  = g_position.ticket;

   bool sent = ExecutionEngine_ClosePosition(g_position.ticket);
   if(!sent)
     {
      // The request itself failed to even reach/execute at the broker -
      // clear the lock immediately so a subsequent tick can retry; do NOT
      // leave a stale reason attached to a ticket that never actually closed.
      g_exit_request_pending = false;
      g_pending_exit_reason  = EXIT_NONE;
      g_pending_exit_ticket  = 0;
     }
   return sent;
  }

//+------------------------------------------------------------------+
//| Quick-loss protection (Rulebook Sec 47-48). Evaluated every tick   |
//| using LIVE price (protective management, not a structural          |
//| decision - Rulebook Sec 5 explicitly permits this).                |
//+------------------------------------------------------------------+
void ExitEngine_CheckQuickLoss()
  {
   if(!InpQuickLossEnabled) return;
   if(!g_position.is_open) return;
   if(g_position.initial_risk_distance <= 0) return;
   if(g_exit_request_pending) return; // Audit #16

   int age_sec = (int)(TimeCurrent() - g_position.open_time);
   if(age_sec < InpQuickLossTimeSeconds) return;

   // Live R from actual fill (profit origin = entry_price = fill)
   double market_price = (g_position.direction == SIGNAL_BUY) ? MarketData_Bid() : MarketData_Ask();
   double profit_dist  = (g_position.direction == SIGNAL_BUY)
                          ? (market_price - g_position.entry_price)
                          : (g_position.entry_price - market_price);
   double r = profit_dist / g_position.initial_risk_distance;

   if(r <= -InpQuickLossThresholdR)
     {
      Print("[V20][EXIT] Quick-loss condition met | R=", DoubleToString(r, 2),
            " <= -", DoubleToString(InpQuickLossThresholdR, 2), " | age=", age_sec, "s");
      ExitEngine_RequestClose(EXIT_QUICK_LOSS);
     }
  }

//+------------------------------------------------------------------+
//| V20(24): optional structural target_1 exit (disabled by default)   |
//+------------------------------------------------------------------+
void ExitEngine_CheckTarget()
  {
   if(!InpEnableTargetExit) return;
   if(!InpUseStructuralTargets) return;
   if(!g_position.is_open) return;
   if(g_exit_request_pending) return;
   if(g_position.target_1 <= 0) return;

   double market_price = (g_position.direction == SIGNAL_BUY) ? MarketData_Bid() : MarketData_Ask();
   bool hit = false;
   if(g_position.direction == SIGNAL_BUY && market_price >= g_position.target_1)
      hit = true;
   if(g_position.direction == SIGNAL_SELL && market_price <= g_position.target_1)
      hit = true;
   if(hit)
     {
      Print("[V20][EXIT] TARGET_1 hit | price=", DoubleToString(market_price, g_digits),
            " | target_1=", DoubleToString(g_position.target_1, g_digits),
            " | leg=", g_position.expected_next_leg);
      g_position.thesis_lifecycle = THESIS_COMPLETED;
      ExitEngine_RequestClose(EXIT_TARGET);
     }
  }

//+------------------------------------------------------------------+
//| Market flip check (Rulebook Sec 52-58). Must only be called once   |
//| per new closed candle (never intra-bar - no repainting, Sec 5-7).  |
//+------------------------------------------------------------------+
void ExitEngine_CheckFlip(const double atr)
  {
   if(!g_position.is_open) return;
   if(g_exit_request_pending) return; // Audit #16

   if(FlipEngine_CheckFlip(atr))
      ExitEngine_RequestClose(EXIT_MARKET_FLIP); // Sec 56-57: close only, never auto-reverse
  }


//+------------------------------------------------------------------+
//| Thesis monitor — closed-bar aware invalidation (P1)                |
//| Does not replace SL/QL/trail; adds intelligent exit when thesis dies|
//+------------------------------------------------------------------+
void ExitEngine_CheckThesis(const double atr)
  {
   if(!InpThesisExitEnabled) return;
   if(!g_position.is_open) return;
   if(atr <= 0) return;

   // Forming candle must not kill thesis — use closed bar structure/momentum cues
   double c1 = Candle_Close(1);
   double o1 = Candle_Open(1);
   double body = MathAbs(c1 - o1);
   bool strong_against = false;
   if(g_position.direction == SIGNAL_BUY)
      strong_against = (c1 < o1 && body >= atr * 0.50 && c1 < g_position.entry_price);
   else
      strong_against = (c1 > o1 && body >= atr * 0.50 && c1 > g_position.entry_price);

   ENUM_MARKET_STATE st = g_struct.state;
   bool regime_flip = (g_position.direction == SIGNAL_BUY && st == MARKET_BEARISH) ||
                      (g_position.direction == SIGNAL_SELL && st == MARKET_BULLISH);

   int prev = g_position.thesis_state;
   if(strong_against && regime_flip)
     {
      g_position.thesis_state = 2; // INVALIDATED
      Print("[V20][THESIS] INVALIDATED | strong opposite displacement + regime flip | prev=", prev);
      ExitEngine_RequestClose(EXIT_MARKET_FLIP); // may need enum — fallback EXIT_MARKET_FLIP
     }
   else if(strong_against || regime_flip)
     {
      g_position.thesis_state = 1; // WEAKENING
      if(prev != 1)
         Print("[V20][THESIS] WEAKENING | against=", strong_against, " regime_flip=", regime_flip);
     }
   else if(prev != 0)
     {
      g_position.thesis_state = 0;
      Print("[V20][THESIS] VALID | recovered");
     }
  }


#endif // V20_EXIT_ENGINE_MQH
