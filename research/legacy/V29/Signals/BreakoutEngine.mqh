//+------------------------------------------------------------------+
//| BreakoutEngine.mqh - range breakout detection (confluence / note)  |
//| Does NOT create a separate entry path when BOS already fired.      |
//| Used for confluence scoring and false-breakout awareness.          |
//+------------------------------------------------------------------+
#ifndef V20_BREAKOUT_ENGINE_MQH
#define V20_BREAKOUT_ENGINE_MQH

#include "../Market/CandleEngine.mqh"
#include "../Market/MarketData.mqh"
#include "../Core/V20Enums.mqh"

struct BreakoutEvent
  {
   bool     valid;
   int      direction;
   double   range_high;
   double   range_low;
   double   break_price;
   datetime time;
  };

BreakoutEvent g_last_breakout;

void BreakoutEngine_Init() { g_last_breakout.valid = false; }

// Detect simple N-bar range breakout on closed candle (not a primary entry source)
void BreakoutEngine_UpdateOnNewBar(const double atr, const int lookback = 10)
  {
   g_last_breakout.valid = false;
   if(atr <= 0 || lookback < 3) return;

   double rh = Candle_High(2), rl = Candle_Low(2);
   for(int i = 3; i <= lookback + 1; i++)
     {
      if(Candle_High(i) > rh) rh = Candle_High(i);
      if(Candle_Low(i)  < rl) rl = Candle_Low(i);
     }
   double range = rh - rl;
   if(range < atr * 0.5) return; // too tight

   double c1 = Candle_Close(1);
   double body = MathAbs(c1 - Candle_Open(1));
   if(body < atr * 0.25) return; // weak break

   if(c1 > rh)
     {
      g_last_breakout.valid = true;
      g_last_breakout.direction = SIGNAL_BUY;
      g_last_breakout.range_high = rh;
      g_last_breakout.range_low = rl;
      g_last_breakout.break_price = c1;
      g_last_breakout.time = Candle_Time(1);
     }
   else if(c1 < rl)
     {
      g_last_breakout.valid = true;
      g_last_breakout.direction = SIGNAL_SELL;
      g_last_breakout.range_high = rh;
      g_last_breakout.range_low = rl;
      g_last_breakout.break_price = c1;
      g_last_breakout.time = Candle_Time(1);
     }
  }

bool BreakoutEngine_HasActive(const int direction)
  {
   return g_last_breakout.valid && g_last_breakout.direction == direction;
  }

#endif
