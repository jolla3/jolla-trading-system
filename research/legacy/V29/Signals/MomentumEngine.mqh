//+------------------------------------------------------------------+
//| MomentumEngine.mqh - Stage2 KCI-lite SAFE signal extract only      |
//| SOURCE inspiration: 74840 directional state / slope / extension    |
//| FORBIDDEN: continuous entry, grid, averaging, lot multiply, hedge  |
//| Produces optional direction hint for NORMAL confluence, not MM.    |
//+------------------------------------------------------------------+
#ifndef V20_MOMENTUM_ENGINE_MQH
#define V20_MOMENTUM_ENGINE_MQH

#include "../Core/V20Enums.mqh"
#include "../Market/CandleEngine.mqh"
#include "../Market/MarketData.mqh"

struct MomentumState
  {
   bool   valid;
   int    direction;      // SIGNAL_BUY/SELL/NONE
   double slope_atr;      // close change over N bars / ATR
   double extension_atr;  // distance from mid-range / ATR
   int    strength;       // 0-100
   string detail;
  };

MomentumState MomentumEngine_Evaluate(const double atr)
  {
   MomentumState m;
   ZeroMemory(m);
   if(atr <= 0) return m;
   // Closed bars only: slope from shift 5 close to shift 1 close
   double c1 = Candle_Close(1);
   double c5 = Candle_Close(5);
   if(c1 <= 0 || c5 <= 0) return m;
   double slope = (c1 - c5) / atr;
   m.slope_atr = slope;
   // Extension from 10-bar mid
   double hi = Candle_High(1), lo = Candle_Low(1);
   for(int s = 2; s <= 10; s++)
     {
      if(Candle_High(s) > hi) hi = Candle_High(s);
      if(Candle_Low(s) < lo) lo = Candle_Low(s);
     }
   double mid = 0.5 * (hi + lo);
   m.extension_atr = (c1 - mid) / atr;
   m.valid = true;

   if(slope >= 0.35 && m.extension_atr < 2.0)
     {
      m.direction = SIGNAL_BUY;
      m.strength = (int)MathMin(100, 55 + slope * 25);
     }
   else if(slope <= -0.35 && m.extension_atr > -2.0)
     {
      m.direction = SIGNAL_SELL;
      m.strength = (int)MathMin(100, 55 + MathAbs(slope) * 25);
     }
   else
     {
      m.direction = SIGNAL_NONE;
      m.strength = 30;
     }
   m.detail = StringFormat("slopeATR=%.2f extATR=%.2f str=%d", m.slope_atr, m.extension_atr, m.strength);
   return m;
  }

#endif
