//+------------------------------------------------------------------+
//| CandleEngine.mqh                                                    |
//| Owns: candle synchronization, new-candle detection, OHLC access.   |
//| Rulebook Sec 5-6: strategic calculations use closed candles only;  |
//| repeated ticks inside the same candle must not create repeated     |
//| structural events.                                                  |
//+------------------------------------------------------------------+
#ifndef V20_CANDLE_ENGINE_MQH
#define V20_CANDLE_ENGINE_MQH

#include "MarketData.mqh"

datetime g_candle_last_bar_time = 0;

//+------------------------------------------------------------------+
//| Returns true exactly once per new bar open on the Execution/       |
//| Structure timeframe (they are the same timeframe in V20.0,         |
//| Rulebook Sec 4).                                                    |
//+------------------------------------------------------------------+
bool CandleEngine_IsNewBar()
  {
   datetime t = iTime(g_symbol, g_exec_tf, 0);
   if(t == 0) return false; // no data yet
   if(t != g_candle_last_bar_time)
     {
      g_candle_last_bar_time = t;
      return true;
     }
   return false;
  }

//--- Closed-candle OHLC helpers. shift must be >= 1 for "closed" data.
double Candle_Open (const int shift) { return iOpen (g_symbol, g_exec_tf, shift); }
double Candle_High  (const int shift) { return iHigh  (g_symbol, g_exec_tf, shift); }
double Candle_Low   (const int shift) { return iLow   (g_symbol, g_exec_tf, shift); }
double Candle_Close (const int shift) { return iClose (g_symbol, g_exec_tf, shift); }
datetime Candle_Time(const int shift) { return iTime  (g_symbol, g_exec_tf, shift); }

int Candle_Bars()
  {
   return Bars(g_symbol, g_exec_tf);
  }

#endif // V20_CANDLE_ENGINE_MQH
