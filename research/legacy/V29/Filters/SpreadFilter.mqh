//+------------------------------------------------------------------+
//| SpreadFilter.mqh - SINGLE authoritative instrument-aware decision  |
//+------------------------------------------------------------------+
#ifndef V20_SPREAD_FILTER_MQH
#define V20_SPREAD_FILTER_MQH

#include "../Config/V20Config.mqh"
#include "../Market/MarketData.mqh"

struct SpreadDecision
  {
   bool   allowed;
   double spread_points;
   double configured_limit;
   int    instrument_class;
   double atr;
   double atr_ratio;
   string rejection_reason; // "" if allowed
  };

double SpreadFilter_ClassLimitPoints(const ENUM_INSTRUMENT_CLASS cls)
  {
   switch(cls)
     {
      case INSTR_FX:     return InpMaxSpreadPoints;                 // FX baseline (default 60)
      case INSTR_METAL:  return MathMax(InpMaxSpreadPoints, 80.0);
      case INSTR_INDEX:  return MathMax(InpMaxSpreadPoints * 5.0, 400.0); // indices: broker spreads often 250-400
      case INSTR_CRYPTO: return MathMax(InpMaxSpreadPoints * 10.0, 500.0);
      default:           return InpMaxSpreadPoints * 2.0;
     }
  }

double SpreadFilter_MaxATRRatio(const ENUM_INSTRUMENT_CLASS cls)
  {
   // Absolute point limits remain primary. ATR ratio is secondary:
   // M1 ATR on indices/metals is often small vs broker spread, so prior
   // 0.20-0.25 rejected valid sessions (log: XAU 0.22, US100 0.57-0.67).
   switch(cls)
     {
      case INSTR_FX:     return 0.25;
      case INSTR_METAL:  return 0.45;
      case INSTR_INDEX:  return 0.85;
      case INSTR_CRYPTO: return 0.50;
      default:           return 0.30;
     }
  }

// Authoritative decision - only place that may reject on spread.
SpreadDecision SpreadFilter_Evaluate()
  {
   SpreadDecision d;
   d.spread_points     = MarketData_SpreadPoints();
   d.atr               = MarketData_GetATR(0);
   ENUM_INSTRUMENT_CLASS cls = MarketData_GetInstrumentClass();
   d.instrument_class  = (int)cls;
   d.configured_limit  = SpreadFilter_ClassLimitPoints(cls);
   d.atr_ratio         = (d.atr > 0.0) ? (MarketData_SpreadPrice() / d.atr) : 999.0;
   d.allowed           = true;
   d.rejection_reason  = "";

   // Small tolerance avoids absurd binary reject at exact boundary (e.g. 301 vs 300)
   double effective_limit = d.configured_limit * 1.02;
   if(d.spread_points > effective_limit)
     {
      d.allowed = false;
      d.rejection_reason = "SPREAD_INSTRUMENT_LIMIT";
     }
   else if(d.atr > 0.0 && d.atr_ratio > SpreadFilter_MaxATRRatio(cls))
     {
      d.allowed = false;
      d.rejection_reason = "SPREAD_ATR_RATIO";
     }

   // Always-visible structured diagnostic (throttled when rejecting)
   static datetime last_print = 0;
   bool should_print = (!d.allowed && (int)(TimeCurrent() - last_print) > 60) || false;
   if(!d.allowed && (int)(TimeCurrent() - last_print) > 60)
     {
      Print("[V20][SPREAD CHECK] symbol=", g_symbol,
            " | class=", d.instrument_class,
            " | spread_points=", DoubleToString(d.spread_points, 1),
            " | configured_limit=", DoubleToString(d.configured_limit, 1),
            " | ATR=", DoubleToString(d.atr, g_digits),
            " | ATR_relative_ratio=", DoubleToString(d.atr_ratio, 3),
            " | result=REJECT | reason=", d.rejection_reason);
      last_print = TimeCurrent();
     }
   return d;
  }

bool SpreadFilter_OK()
  {
   SpreadDecision d = SpreadFilter_Evaluate();
   return d.allowed;
  }

#endif // V20_SPREAD_FILTER_MQH
