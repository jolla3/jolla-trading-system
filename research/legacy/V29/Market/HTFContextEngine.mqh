//+------------------------------------------------------------------+
//| HTFContextEngine.mqh                                               |
//| V20 (24): Previous Daily candle context (Model A)                   |
//|                                                                      |
//| Previous D1: HIGH, LOW, 50% midpoint                                 |
//| Location of price vs 50% + optional sweep of PDH/PDL drives bias.    |
//| Equilibrium band around 50% → no trade.                              |
//|                                                                      |
//| Does NOT replace StructureEngine. Consumed by EntryEngine.           |
//+------------------------------------------------------------------+
#ifndef V20_HTF_CONTEXT_ENGINE_MQH
#define V20_HTF_CONTEXT_ENGINE_MQH

#include "../Config/V20Config.mqh"
#include "../Core/V20Enums.mqh"
#include "MarketData.mqh"

struct HTFContextState
  {
   bool              valid;
   datetime          prev_day_time;
   double            prev_high;
   double            prev_low;
   double            prev_mid;          // 50%
   double            range;
   ENUM_HTF_BIAS     bias;
   bool              equilibrium;       // price near 50% → avoid
   bool              inside_prev_range; // still within prev H-L
   string            bias_reason;
   // Model B assist (informational / optional arming)
   bool              daily_break_long;  // current D1 close above prev high (uses bar 1 if available)
   bool              daily_break_short;
  };

HTFContextState g_htf;

void HTFContextEngine_Clear()
  {
   ZeroMemory(g_htf);
   g_htf.bias = HTF_BIAS_NEUTRAL;
   g_htf.bias_reason = "UNINITIALIZED";
  }

bool HTFContextEngine_Init()
  {
   HTFContextEngine_Clear();
   return true;
  }

// shift=1 → last completed daily candle
bool HTFContextEngine_LoadPreviousDaily(void)
  {
   double high[], low[], close[];
   datetime time[];
   ArraySetAsSeries(high, true);
   ArraySetAsSeries(low, true);
   ArraySetAsSeries(close, true);
   ArraySetAsSeries(time, true);

   // Need at least bar 1 (completed). Bar 0 is forming current day.
   if(CopyHigh(g_symbol, PERIOD_D1, 1, 2, high) < 1) return false;
   if(CopyLow(g_symbol, PERIOD_D1, 1, 2, low) < 1) return false;
   if(CopyTime(g_symbol, PERIOD_D1, 1, 2, time) < 1) return false;
   if(CopyClose(g_symbol, PERIOD_D1, 0, 2, close) < 2) return false;

   g_htf.prev_high = high[0];
   g_htf.prev_low  = low[0];
   g_htf.prev_day_time = time[0];
   g_htf.range = g_htf.prev_high - g_htf.prev_low;
   if(g_htf.range <= g_point)
     {
      g_htf.valid = false;
      g_htf.bias_reason = "ZERO_RANGE";
      return false;
     }
   g_htf.prev_mid = (g_htf.prev_high + g_htf.prev_low) * 0.5;

   // Model B: current forming/last closed vs previous extremes
   // close[0]=current bar, close[1]=previous completed (same as shift 1)
   double ref_close = close[0];
   g_htf.daily_break_long  = (ref_close > g_htf.prev_high);
   g_htf.daily_break_short = (ref_close < g_htf.prev_low);

   g_htf.valid = true;
   return true;
  }

void HTFContextEngine_Update(void)
  {
   if(!InpUseDailyHTFContext)
     {
      g_htf.valid = false;
      g_htf.bias = HTF_BIAS_NEUTRAL;
      g_htf.equilibrium = false;
      g_htf.bias_reason = "HTF_CONTEXT_DISABLED";
      return;
     }

   if(!HTFContextEngine_LoadPreviousDaily())
     {
      g_htf.bias = HTF_BIAS_NEUTRAL;
      g_htf.bias_reason = "D1_LOAD_FAIL";
      return;
     }

   double bid = MarketData_Bid();
   double mid = g_htf.prev_mid;
   double half = g_htf.range * 0.5;
   double eq_band = half * InpDailyEquilibriumPct; // fraction of half-range around mid

   g_htf.equilibrium = (MathAbs(bid - mid) <= eq_band);
   g_htf.inside_prev_range = (bid <= g_htf.prev_high + g_point && bid >= g_htf.prev_low - g_point);

   // Model A location bias (base):
   // above 50% → looking for SELL setups (after PDH sweep)
   // below 50% → looking for BUY setups (after PDL sweep)
   // around 50% → NEUTRAL / avoid
   if(g_htf.equilibrium)
     {
      g_htf.bias = HTF_BIAS_NEUTRAL;
      g_htf.bias_reason = "EQUILIBRIUM_50PCT";
     }
   else if(bid > mid)
     {
      g_htf.bias = HTF_BIAS_SHORT;
      g_htf.bias_reason = "ABOVE_DAILY_50PCT";
     }
   else
     {
      g_htf.bias = HTF_BIAS_LONG;
      g_htf.bias_reason = "BELOW_DAILY_50PCT";
     }

   // Optional Model B override when strict breakout context is enabled
   if(InpUseDailyBreakoutBias)
     {
      if(g_htf.daily_break_long)
        {
         g_htf.bias = HTF_BIAS_LONG;
         g_htf.bias_reason = "DAILY_CLOSE_ABOVE_PDH";
         g_htf.equilibrium = false;
        }
      else if(g_htf.daily_break_short)
        {
         g_htf.bias = HTF_BIAS_SHORT;
         g_htf.bias_reason = "DAILY_CLOSE_BELOW_PDL";
         g_htf.equilibrium = false;
        }
     }
  }

bool HTFContextEngine_AllowsTrading(void)
  {
   if(!InpUseDailyHTFContext)
      return true; // feature off → do not block (legacy path)
   if(!g_htf.valid)
      return false;
   if(g_htf.equilibrium)
      return false;
   if(g_htf.bias == HTF_BIAS_NEUTRAL)
      return false;
   return true;
  }

bool HTFContextEngine_DirectionMatches(const int signal_dir)
  {
   if(!InpUseDailyHTFContext)
      return true;
   if(g_htf.bias == HTF_BIAS_LONG && signal_dir == SIGNAL_BUY) return true;
   if(g_htf.bias == HTF_BIAS_SHORT && signal_dir == SIGNAL_SELL) return true;
   return false;
  }

string HTFContextEngine_BiasString(void)
  {
   if(g_htf.bias == HTF_BIAS_LONG) return "LONG";
   if(g_htf.bias == HTF_BIAS_SHORT) return "SHORT";
   return "NEUTRAL";
  }

void HTFContextEngine_LogSnapshot(void)
  {
   if(!g_htf.valid)
     {
      Print("[V20][HTF] invalid | reason=", g_htf.bias_reason);
      return;
     }
   Print("[V20][HTF] D1_CONTEXT",
         " | prev_day=", TimeToString(g_htf.prev_day_time, TIME_DATE),
         " | PDH=", DoubleToString(g_htf.prev_high, g_digits),
         " | PDL=", DoubleToString(g_htf.prev_low, g_digits),
         " | MID50=", DoubleToString(g_htf.prev_mid, g_digits),
         " | range=", DoubleToString(g_htf.range, g_digits),
         " | bias=", HTFContextEngine_BiasString(),
         " | reason=", g_htf.bias_reason,
         " | equilibrium=", (g_htf.equilibrium ? "Y" : "N"),
         " | inside_range=", (g_htf.inside_prev_range ? "Y" : "N"),
         " | break_long=", (g_htf.daily_break_long ? "Y" : "N"),
         " | break_short=", (g_htf.daily_break_short ? "Y" : "N"));
  }

#endif // V20_HTF_CONTEXT_ENGINE_MQH
