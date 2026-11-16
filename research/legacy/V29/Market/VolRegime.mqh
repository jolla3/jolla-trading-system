//+------------------------------------------------------------------+
//| VolRegime.mqh - Stage 2 from CodeBase 75723 Volatility Regime      |
//| SOURCE: ATR/Parkinson vol → percentile rank → regime with persist  |
//|   LOW (<=20) NORMAL (<65) ELEVATED (<85) HIGH (<95) EXTREME        |
//| V20: policy/context only — NEVER "HIGH ATR = no trade" hard gate   |
//| ADAPTATION: ATR-based vol series via iATR; closed-bar percentile   |
//| DIFFERENCE: no chart/dashboard; exposes enum + multiplier helpers  |
//+------------------------------------------------------------------+
#ifndef V20_VOL_REGIME_MQH
#define V20_VOL_REGIME_MQH

#include "../Core/V20Enums.mqh"
#include "MarketData.mqh"
#include "CandleEngine.mqh"

enum ENUM_VOL_REGIME
  {
   VOL_NORMAL   = 0,
   VOL_LOW      = 1,
   VOL_ELEVATED = 2,
   VOL_HIGH     = 3,
   VOL_EXTREME  = 4
  };

ENUM_VOL_REGIME g_vol_regime = VOL_NORMAL;
double          g_vol_percentile = 50.0;
int             g_vol_persist_cnt = 0;
int             g_vol_pending_raw = 0;
datetime        g_vol_last_bar = 0;

void VolRegime_Init()
  {
   g_vol_regime = VOL_NORMAL;
   g_vol_percentile = 50.0;
   g_vol_persist_cnt = 0;
   g_vol_pending_raw = 0;
   g_vol_last_bar = 0;
  }

// Percentile of current ATR among last lookback ATR values (75723 rank logic)
void VolRegime_UpdateOnNewBar()
  {
   datetime bar1 = Candle_Time(1);
   if(bar1 <= 0 || bar1 == g_vol_last_bar) return;
   g_vol_last_bar = bar1;

   int period = 14;
   int lookback = 100;
   int persist = 3;
   double thr_low = 20.0, thr_elev = 65.0, thr_ext = 85.0;

   double atr_now = MarketData_GetATR(0);
   if(atr_now <= 0)
     {
      g_vol_percentile = 50.0;
      return;
     }

   // Build simple ATR sample via true range average on closed bars
   double samples[];
   ArrayResize(samples, lookback);
   int valid = 0;
   for(int s = 1; s <= lookback; s++)
     {
      double tr;
      double h = Candle_High(s), l = Candle_Low(s), pc = Candle_Close(s + 1);
      if(pc <= 0) pc = Candle_Open(s);
      tr = MathMax(h - l, MathMax(MathAbs(h - pc), MathAbs(l - pc)));
      if(tr > 0)
        {
         samples[valid++] = tr;
        }
     }
   if(valid < 10)
     {
      g_vol_percentile = 50.0;
      return;
     }

   // Current vol proxy = average TR of last 'period' bars
   double cur = 0; int cn = 0;
   for(int i = 0; i < period && i < valid; i++)
     { cur += samples[i]; cn++; }
   if(cn <= 0) return;
   cur /= cn;

   int below = 0;
   for(int i = 0; i < valid; i++)
      if(samples[i] <= cur) below++;
   double pct = 100.0 * below / valid;
   if(pct < 0) pct = 0;
   if(pct > 100) pct = 100;
   g_vol_percentile = pct;

   int rawR = VOL_NORMAL;
   if(pct <= thr_low)            rawR = VOL_LOW;
   else if(pct < thr_elev)       rawR = VOL_NORMAL;
   else if(pct < thr_ext)        rawR = VOL_ELEVATED;
   else if(pct < 95.0)           rawR = VOL_HIGH;
   else                          rawR = VOL_EXTREME;

   if(rawR == g_vol_pending_raw)
      g_vol_persist_cnt++;
   else
     {
      g_vol_pending_raw = rawR;
      g_vol_persist_cnt = 1;
     }

   if(g_vol_persist_cnt >= persist)
     {
      if(g_vol_regime != (ENUM_VOL_REGIME)rawR)
         Print("[V20][VOL] REGIME=", EnumToString((ENUM_VOL_REGIME)rawR),
               " | pct=", DoubleToString(pct, 1));
      g_vol_regime = (ENUM_VOL_REGIME)rawR;
     }
  }

ENUM_VOL_REGIME VolRegime_Current() { return g_vol_regime; }
double VolRegime_Percentile() { return g_vol_percentile; }

// Policy adjustment for final score (not a hard veto)
int VolRegime_ScoreAdj(const int strategy_hint)
  {
   // strategy_hint: 0=any/continuation, 1=breakout/displacement heavy
   switch(g_vol_regime)
     {
      case VOL_LOW:
         // weak breakouts less trustworthy
         return (strategy_hint == 1) ? -8 : -2;
      case VOL_NORMAL:
         return 0;
      case VOL_ELEVATED:
         return (strategy_hint == 1) ? 4 : 2;
      case VOL_HIGH:
         return 0; // require better invalidation elsewhere; no free lunch
      case VOL_EXTREME:
         return -6; // tax, do not hard-block
     }
   return 0;
  }

// Risk multiplier suggestion (RiskEngine may ignore; Stage2 expose only)
double VolRegime_RiskMult()
  {
   switch(g_vol_regime)
     {
      case VOL_LOW:      return 0.90;
      case VOL_NORMAL:   return 1.00;
      case VOL_ELEVATED: return 1.00;
      case VOL_HIGH:     return 0.85;
      case VOL_EXTREME:  return 0.70;
     }
   return 1.0;
  }

string VolRegime_Name()
  {
   switch(g_vol_regime)
     {
      case VOL_LOW: return "LOW";
      case VOL_NORMAL: return "NORMAL";
      case VOL_ELEVATED: return "ELEVATED";
      case VOL_HIGH: return "HIGH";
      case VOL_EXTREME: return "EXTREME";
     }
   return "NORMAL";
  }

#endif
