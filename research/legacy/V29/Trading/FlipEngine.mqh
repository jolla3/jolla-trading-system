//+------------------------------------------------------------------+
//| FlipEngine.mqh                                                       |
//| Owns: market invalidation, directional flip confirmation.           |
//| Rulebook Sec 52-58.                                                  |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #3, #50.                    |
//|                                                                        |
//| Fix #3: flip threshold is derived from the anchor stored on the       |
//| position, which TrailingEngine_RefreshAnchor now keeps up to date   |
//| via StructureEngine_GetLatestValidHL/LH (full history), so there is  |
//| no separate flip-specific query to update here.                      |
//| Fix #50: explicit guard - if no anchor exists the flip check cannot  |
//| execute (would compare against an uninitialized price). This is      |
//| already the correct Rulebook behavior (there is no "protected        |
//| structure" to invalidate until at least one HL/LH has confirmed),   |
//| but it is now enforced with a logged reason rather than a silent     |
//| early return.                                                          |
//|                                                                        |
//| HARD RULE (Rulebook Sec 32, 57): this module exposes no function     |
//| that opens a position. The caller (V20.mq5) must treat the exit      |
//| and any subsequent opposite-direction entry as two fully independent  |
//| passes through separate code paths.                                  |
//+------------------------------------------------------------------+
#ifndef V20_FLIP_ENGINE_MQH
#define V20_FLIP_ENGINE_MQH

#include "PositionManager.mqh"
#include "../Market/CandleEngine.mqh"

bool FlipEngine_CheckFlip(const double atr)
  {
   if(!g_position.is_open) return false;
   if(atr <= 0) return false;

   if(!g_position.has_anchor)
     {
      // Audit #50: log this on every candle so it is visible in backtests
      // where trades open but never form a HL/LH before stopping out.
      static datetime last_print = 0;
      if((int)(TimeCurrent() - last_print) > 60)
        {
         Print("[V20][FLIP] No protected anchor yet - flip check skipped (no confirmed HL/LH since entry)");
         last_print = TimeCurrent();
        }
      return false;
     }

   double c1     = Candle_Close(1);
   double buffer = atr * InpFlipBufferATRMult;

   if(g_position.direction == SIGNAL_BUY)
     {
      // Rulebook Sec 53: Close[1] < ProtectedHigherLow - buffer
      double threshold = g_position.protected_anchor_price - buffer;
      if(c1 < threshold)
        {
         Print("[V20][FLIP] BUY -> BEARISH FLIP | anchor_HL=",
               DoubleToString(g_position.protected_anchor_price, g_digits),
               " | threshold=", DoubleToString(threshold, g_digits),
               " | close=", DoubleToString(c1, g_digits),
               " | anchor_swing_id=", g_position.protected_anchor_swing_id);
         return true;
        }
     }
   else
     {
      // Rulebook Sec 54: Close[1] > ProtectedLowerHigh + buffer
      double threshold = g_position.protected_anchor_price + buffer;
      if(c1 > threshold)
        {
         Print("[V20][FLIP] SELL -> BULLISH FLIP | anchor_LH=",
               DoubleToString(g_position.protected_anchor_price, g_digits),
               " | threshold=", DoubleToString(threshold, g_digits),
               " | close=", DoubleToString(c1, g_digits),
               " | anchor_swing_id=", g_position.protected_anchor_swing_id);
         return true;
        }
     }

   return false;
  }

#endif // V20_FLIP_ENGINE_MQH
