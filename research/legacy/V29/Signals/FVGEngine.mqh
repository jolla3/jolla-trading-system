//+------------------------------------------------------------------+
//| FVGEngine.mqh - Stage 1 aligned with CodeBase 74209                |
//| SOURCE: three-candle FVG                                           |
//|   Bullish: high[i-2] < low[i]  (gap up)                            |
//|   Bearish: low[i-2]  > high[i] (gap down)                          |
//| V20: confluence only — never FVG exists = BUY/SELL                 |
//| ADAPTATION: ATR min size + point min; fill via low/high through    |
//| DIFFERENCE: zones stored for HasActive/distance; no chart objects  |
//+------------------------------------------------------------------+
#ifndef V20_FVG_ENGINE_MQH
#define V20_FVG_ENGINE_MQH

#include "../Core/V20SMCTypes.mqh"
#include "../Core/V20Enums.mqh"
#include "../Market/CandleEngine.mqh"
#include "../Market/MarketData.mqh"

FVGZone g_fvg_zones[V20_SMC_MAX_ZONES];
long    g_next_fvg_id = 1;
datetime g_fvg_last_bar = 0;

void FVGEngine_Init()
  {
   g_next_fvg_id = 1;
   g_fvg_last_bar = 0;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++) g_fvg_zones[i].valid = false;
  }

void FVGEngine_Prune(const double atr)
  {
   // 74209 fill: later low reaches gapBottom (bull) / high reaches gapTop (bear)
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
     {
      if(!g_fvg_zones[i].valid) continue;
      double h1 = Candle_High(1), l1 = Candle_Low(1);
      if(g_fvg_zones[i].direction == SIGNAL_BUY)
        {
         if(l1 <= g_fvg_zones[i].lower)
           { g_fvg_zones[i].mitigated = true; g_fvg_zones[i].valid = false; }
        }
      else
        {
         if(h1 >= g_fvg_zones[i].upper)
           { g_fvg_zones[i].mitigated = true; g_fvg_zones[i].valid = false; }
        }
      if(TimeCurrent() - g_fvg_zones[i].created > 50 * PeriodSeconds(g_exec_tf))
         g_fvg_zones[i].valid = false;
     }
  }

int FVGEngine_Slot()
  {
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
      if(!g_fvg_zones[i].valid) return i;
   return 0;
  }

void FVGEngine_UpdateOnNewBar(const double atr)
  {
   if(atr <= 0) return;
   datetime bar1 = Candle_Time(1);
   if(bar1 <= 0 || bar1 == g_fvg_last_bar) { FVGEngine_Prune(atr); return; }
   g_fvg_last_bar = bar1;
   FVGEngine_Prune(atr);

   // 74209: at closed bar i=1, older candle is shift 3 (i-2), middle is 2
   double h3 = Candle_High(3), l3 = Candle_Low(3);
   double h1 = Candle_High(1), l1 = Candle_Low(1);

   double min_gap = g_point * 80.0; // 74209 default 80 points
   if(atr > 0) min_gap = MathMax(g_point * 10.0, MathMin(min_gap, atr * 0.15));

   // Bullish FVG: high of older < low of newer
   if(h3 < l1)
     {
      double size = l1 - h3;
      if(size >= min_gap)
        {
         int slot = FVGEngine_Slot();
         ZeroMemory(g_fvg_zones[slot]);
         g_fvg_zones[slot].id = g_next_fvg_id++;
         g_fvg_zones[slot].direction = SIGNAL_BUY;
         g_fvg_zones[slot].upper = l1;
         g_fvg_zones[slot].lower = h3;
         g_fvg_zones[slot].created = bar1;
         g_fvg_zones[slot].source_time = Candle_Time(3);
         g_fvg_zones[slot].size = size;
         g_fvg_zones[slot].size_atr = size / atr;
         g_fvg_zones[slot].mitigated = false;
         g_fvg_zones[slot].invalidated = false;
         g_fvg_zones[slot].valid = true;
         Print("[V20][FVG] BULLISH | id=", g_fvg_zones[slot].id,
               " | ", DoubleToString(h3, g_digits), "-", DoubleToString(l1, g_digits),
               " | size_atr=", DoubleToString(g_fvg_zones[slot].size_atr, 2));
        }
     }

   // Bearish FVG: low of older > high of newer
   if(l3 > h1)
     {
      double size = l3 - h1;
      if(size >= min_gap)
        {
         int slot = FVGEngine_Slot();
         ZeroMemory(g_fvg_zones[slot]);
         g_fvg_zones[slot].id = g_next_fvg_id++;
         g_fvg_zones[slot].direction = SIGNAL_SELL;
         g_fvg_zones[slot].upper = l3;
         g_fvg_zones[slot].lower = h1;
         g_fvg_zones[slot].created = bar1;
         g_fvg_zones[slot].source_time = Candle_Time(3);
         g_fvg_zones[slot].size = size;
         g_fvg_zones[slot].size_atr = size / atr;
         g_fvg_zones[slot].mitigated = false;
         g_fvg_zones[slot].invalidated = false;
         g_fvg_zones[slot].valid = true;
         Print("[V20][FVG] BEARISH | id=", g_fvg_zones[slot].id,
               " | ", DoubleToString(h1, g_digits), "-", DoubleToString(l3, g_digits),
               " | size_atr=", DoubleToString(g_fvg_zones[slot].size_atr, 2));
        }
     }
  }

bool FVGEngine_HasActive(const int direction, FVGZone &out)
  {
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
     {
      if(!g_fvg_zones[i].valid) continue;
      if(g_fvg_zones[i].direction != direction) continue;
      if(mid >= g_fvg_zones[i].lower - g_fvg_zones[i].size &&
         mid <= g_fvg_zones[i].upper + g_fvg_zones[i].size)
        {
         out = g_fvg_zones[i];
         return true;
        }
     }
   return false;
  }

bool FVGEngine_DistanceATR(const int direction, const double atr, double &dist_atr)
  {
   FVGZone z;
   if(!FVGEngine_HasActive(direction, z) || atr <= 0) return false;
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   double mid_zone = 0.5 * (z.upper + z.lower);
   dist_atr = MathAbs(mid - mid_zone) / atr;
   return true;
  }

#endif
