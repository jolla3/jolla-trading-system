//+------------------------------------------------------------------+
//| VolatilityFilter.mqh — Phase 5C                                    |
//| DATA_UNAVAILABLE (ATR missing) ≠ VOLATILITY_TOO_LOW (market).      |
//| VolRegime remains policy/context. This filter does NOT convert a   |
//| missing ATR into a "low volatility" strategy rejection.            |
//+------------------------------------------------------------------+
#ifndef V20_VOLATILITY_FILTER_MQH
#define V20_VOLATILITY_FILTER_MQH

#include "../Market/MarketData.mqh"

// True only when ATR is a usable positive finite value.
bool VolatilityFilter_DataAvailable(const double atr)
  {
   if(!MathIsValidNumber(atr) || atr <= 0.0)
      return false;
   return true;
  }

// Legacy name: data-availability only. Callers MUST NOT treat false as
// VOLATILITY_TOO_LOW. Use VolatilityFilter_DataAvailable at the gate.
bool VolatilityFilter_OK(const double atr)
  {
   return VolatilityFilter_DataAvailable(atr);
  }

#endif // V20_VOLATILITY_FILTER_MQH
