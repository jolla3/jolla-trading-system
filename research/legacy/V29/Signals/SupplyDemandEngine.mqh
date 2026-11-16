//+------------------------------------------------------------------+
//| SupplyDemandEngine.mqh - demand/supply from displacement bases     |
//| Demand: base then strong bullish expansion                         |
//| Supply: base then strong bearish expansion                         |
//| Confluence only - does not generate orders alone.                  |
//+------------------------------------------------------------------+
#ifndef V20_SUPPLY_DEMAND_ENGINE_MQH
#define V20_SUPPLY_DEMAND_ENGINE_MQH

#include "../Core/V20SMCTypes.mqh"
#include "../Market/CandleEngine.mqh"
#include "../Market/MarketData.mqh"

SupplyDemandZone g_sd_zones[V20_SMC_MAX_ZONES];
long             g_next_sd_id = 1;

void SupplyDemandEngine_Init()
  {
   g_next_sd_id = 1;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++) g_sd_zones[i].valid = false;
  }

void SupplyDemandEngine_UpdateOnNewBar(const double atr)
  {
   if(atr <= 0) return;

   double o1 = Candle_Open(1), c1 = Candle_Close(1);
   double body1 = MathAbs(c1 - o1);
   if(body1 < atr * 0.50) return; // need strong expansion

   // Base = range of candles 2-4
   double base_high = Candle_High(2);
   double base_low  = Candle_Low(2);
   for(int sh = 3; sh <= 4; sh++)
     {
      if(Candle_High(sh) > base_high) base_high = Candle_High(sh);
      if(Candle_Low(sh)  < base_low)  base_low  = Candle_Low(sh);
     }
   double base_size = base_high - base_low;
   if(base_size <= 0 || base_size > atr * 2.0) return; // too wide = not a base

   int slot = -1;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
      if(!g_sd_zones[i].valid) { slot = i; break; }
   if(slot < 0) slot = 0;

   if(c1 > o1 && c1 > base_high) // bullish expansion from base = DEMAND
     {
      g_sd_zones[slot].id = g_next_sd_id++;
      g_sd_zones[slot].direction = SIGNAL_BUY;
      g_sd_zones[slot].upper = base_high;
      g_sd_zones[slot].lower = base_low;
      g_sd_zones[slot].created = Candle_Time(1);
      g_sd_zones[slot].mitigated = false;
      g_sd_zones[slot].invalidated = false;
      g_sd_zones[slot].valid = true;
      g_sd_zones[slot].strength = body1 / atr;
     }
   else if(c1 < o1 && c1 < base_low) // bearish expansion = SUPPLY
     {
      g_sd_zones[slot].id = g_next_sd_id++;
      g_sd_zones[slot].direction = SIGNAL_SELL;
      g_sd_zones[slot].upper = base_high;
      g_sd_zones[slot].lower = base_low;
      g_sd_zones[slot].created = Candle_Time(1);
      g_sd_zones[slot].mitigated = false;
      g_sd_zones[slot].invalidated = false;
      g_sd_zones[slot].valid = true;
      g_sd_zones[slot].strength = body1 / atr;
     }

   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
     {
      if(!g_sd_zones[i].valid) continue;
      if(g_sd_zones[i].direction == SIGNAL_BUY && mid < g_sd_zones[i].lower)
        { g_sd_zones[i].invalidated = true; g_sd_zones[i].valid = false; }
      if(g_sd_zones[i].direction == SIGNAL_SELL && mid > g_sd_zones[i].upper)
        { g_sd_zones[i].invalidated = true; g_sd_zones[i].valid = false; }
      if(TimeCurrent() - g_sd_zones[i].created > 50 * PeriodSeconds(g_exec_tf))
         g_sd_zones[i].valid = false;
     }
  }

bool SupplyDemandEngine_HasActive(const int direction, SupplyDemandZone &out)
  {
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   double atr = MarketData_GetATR(0);
   if(atr <= 0) atr = g_point * 100;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
     {
      if(!g_sd_zones[i].valid) continue;
      if(g_sd_zones[i].direction != direction) continue;
      if(mid >= g_sd_zones[i].lower - atr && mid <= g_sd_zones[i].upper + atr)
        {
         out = g_sd_zones[i];
         return true;
        }
     }
   return false;
  }

bool SupplyDemandEngine_GetSLAnchor(const int direction, double &anchor)
  {
   SupplyDemandZone z;
   if(!SupplyDemandEngine_HasActive(direction, z)) return false;
   anchor = (direction == SIGNAL_BUY) ? z.lower : z.upper;
   return true;
  }

#endif
