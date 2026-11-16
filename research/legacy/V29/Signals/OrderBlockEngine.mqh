//+------------------------------------------------------------------+
//| OrderBlockEngine.mqh - Stage 1 from CodeBase 76878                 |
//| SOURCE SEQUENCE:                                                   |
//|   confirmed swing → pending level → close break ≥ min points       |
//|   → impulse body% ≥ threshold → search last opposing candle → OB   |
//|   → mitigate on touch/close                                        |
//| V20: confluence + optional SL anchor; NOT a universal hard gate    |
//| ADAPTATION: Candle_* API; ATR floor on break distance for indices  |
//| DIFFERENCE: no chart boxes; max zones bounded                      |
//+------------------------------------------------------------------+
#ifndef V20_ORDER_BLOCK_ENGINE_MQH
#define V20_ORDER_BLOCK_ENGINE_MQH

#include "../Core/V20SMCTypes.mqh"
#include "../Core/V20Enums.mqh"
#include "../Config/V20Config.mqh"
#include "../Market/CandleEngine.mqh"
#include "../Market/MarketData.mqh"

OrderBlockZone g_ob_zones[V20_SMC_MAX_ZONES];
long           g_next_ob_id = 1;

// Pending unbroken structure (76878)
double g_ob_pending_high = 0;
datetime g_ob_pending_high_time = 0;
bool   g_ob_pending_high_valid = false;
double g_ob_pending_low = 0;
datetime g_ob_pending_low_time = 0;
bool   g_ob_pending_low_valid = false;
datetime g_ob_last_pivot_scan = 0;
datetime g_ob_last_break_scan = 0;

void OrderBlockEngine_Init()
  {
   g_next_ob_id = 1;
   g_ob_pending_high_valid = false;
   g_ob_pending_low_valid = false;
   g_ob_last_pivot_scan = 0;
   g_ob_last_break_scan = 0;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++) g_ob_zones[i].valid = false;
  }

double OrderBlockEngine_BodyPercent(const int shift)
  {
   double h = Candle_High(shift), l = Candle_Low(shift);
   double o = Candle_Open(shift), c = Candle_Close(shift);
   double range = h - l;
   if(range <= 0) return 0;
   return 100.0 * MathAbs(c - o) / range;
  }

int OrderBlockEngine_FindLastDownCandle(const int from_shift, const int floor_shift)
  {
   // Search from from_shift toward older bars for last bearish candle
   for(int s = from_shift; s <= floor_shift; s++)
     {
      if(Candle_Close(s) < Candle_Open(s))
         return s;
     }
   return -1;
  }

int OrderBlockEngine_FindLastUpCandle(const int from_shift, const int floor_shift)
  {
   for(int s = from_shift; s <= floor_shift; s++)
     {
      if(Candle_Close(s) > Candle_Open(s))
         return s;
     }
   return -1;
  }

int OrderBlockEngine_Slot()
  {
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
      if(!g_ob_zones[i].valid) return i;
   return 0;
  }

void OrderBlockEngine_TryAdd(const int ob_shift, const int break_shift, const bool bullish, const double break_level)
  {
   double h = Candle_High(ob_shift), l = Candle_Low(ob_shift);
   // Optional body-only zone would shrink; keep full range like default 76878
   if(h <= l) return;
   double min_size = g_point * 30.0;
   double atr = MarketData_GetATR(0);
   if(atr > 0) min_size = MathMax(min_size, atr * 0.05);
   if((h - l) < min_size) return;

   int slot = OrderBlockEngine_Slot();
   ZeroMemory(g_ob_zones[slot]);
   g_ob_zones[slot].id = g_next_ob_id++;
   g_ob_zones[slot].direction = bullish ? SIGNAL_BUY : SIGNAL_SELL;
   g_ob_zones[slot].upper = h;
   g_ob_zones[slot].lower = l;
   g_ob_zones[slot].created = Candle_Time(break_shift);
   g_ob_zones[slot].source_bar_time = Candle_Time(ob_shift);
   g_ob_zones[slot].break_level = break_level;
   g_ob_zones[slot].mitigated = false;
   g_ob_zones[slot].invalidated = false;
   g_ob_zones[slot].valid = true;
   g_ob_zones[slot].impulse_body_pct = OrderBlockEngine_BodyPercent(break_shift);
   g_ob_zones[slot].strength = g_ob_zones[slot].impulse_body_pct / 100.0;
   Print("[V20][OB] CREATED | id=", g_ob_zones[slot].id,
         " | ", (bullish ? "BULLISH" : "BEARISH"),
         " | zone=", DoubleToString(l, g_digits), "-", DoubleToString(h, g_digits),
         " | break=", DoubleToString(break_level, g_digits),
         " | impulse_body%=", DoubleToString(g_ob_zones[slot].impulse_body_pct, 1));
  }

void OrderBlockEngine_UpdateOnNewBar(const double atr)
  {
   int lookback = MathMax(InpSwingLeftBars, InpSwingRightBars);
   if(lookback < 1) lookback = 2;
   if(Candle_Bars() < 2 * lookback + 5) return;

   // 1) Confirm new pending swings (closed right side)
   int confirm_shift = lookback + 1;
   datetime ct = Candle_Time(confirm_shift);
   if(ct > 0 && ct != g_ob_last_pivot_scan)
     {
      // strict local high/low same as 76878 IsSwingHigh/Low
      bool is_h = true, is_l = true;
      double hh = Candle_High(confirm_shift), ll = Candle_Low(confirm_shift);
      for(int k = confirm_shift - lookback; k <= confirm_shift + lookback; k++)
        {
         if(k == confirm_shift) continue;
         if(k < 1) { is_h = false; is_l = false; break; }
         if(Candle_High(k) >= hh) is_h = false;
         if(Candle_Low(k) <= ll) is_l = false;
        }
      if(is_h)
        {
         g_ob_pending_high = hh;
         g_ob_pending_high_time = ct;
         g_ob_pending_high_valid = true;
        }
      if(is_l)
        {
         g_ob_pending_low = ll;
         g_ob_pending_low_time = ct;
         g_ob_pending_low_valid = true;
        }
      g_ob_last_pivot_scan = ct;
     }

   // 2) Break + impulse on closed bar shift=1
   datetime bar1 = Candle_Time(1);
   if(bar1 > 0 && bar1 != g_ob_last_break_scan)
     {
      double c1 = Candle_Close(1);
      double min_break = g_point * 30.0;
      if(atr > 0) min_break = MathMax(min_break, atr * 0.08);
      double min_body_pct = 50.0; // 76878 default

      // Bullish break of pending high
      if(g_ob_pending_high_valid && (c1 - g_ob_pending_high) >= min_break)
        {
         if(OrderBlockEngine_BodyPercent(1) >= min_body_pct)
           {
            // search last down candle before break
            int floor_s = 1 + 10;
            int form_sh = -1;
            // map form time distance roughly
            for(int s = 2; s <= floor_s; s++)
              {
               if(Candle_Close(s) < Candle_Open(s))
                 { form_sh = s; break; }
              }
            if(form_sh > 0)
               OrderBlockEngine_TryAdd(form_sh, 1, true, g_ob_pending_high);
           }
         g_ob_pending_high_valid = false; // consumed either way (76878)
        }

      // Bearish break of pending low
      if(g_ob_pending_low_valid && (g_ob_pending_low - c1) >= min_break)
        {
         if(OrderBlockEngine_BodyPercent(1) >= min_body_pct)
           {
            int floor_s = 1 + 10;
            int form_sh = -1;
            for(int s = 2; s <= floor_s; s++)
              {
               if(Candle_Close(s) > Candle_Open(s))
                 { form_sh = s; break; }
              }
            if(form_sh > 0)
               OrderBlockEngine_TryAdd(form_sh, 1, false, g_ob_pending_low);
           }
         g_ob_pending_low_valid = false;
        }
      g_ob_last_break_scan = bar1;
     }

   // 3) Mitigation / invalidation on closed bar
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   double h1 = Candle_High(1), l1 = Candle_Low(1), c1m = Candle_Close(1);
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
     {
      if(!g_ob_zones[i].valid) continue;
      double top = g_ob_zones[i].upper, bot = g_ob_zones[i].lower;
      bool touched = (l1 <= top && h1 >= bot);
      if(touched)
        {
         g_ob_zones[i].mitigated = true;
         // keep valid for confluence until fully invalidated beyond
        }
      // full invalidate if price closes through far side
      if(g_ob_zones[i].direction == SIGNAL_BUY && c1m < bot)
        { g_ob_zones[i].invalidated = true; g_ob_zones[i].valid = false; }
      if(g_ob_zones[i].direction == SIGNAL_SELL && c1m > top)
        { g_ob_zones[i].invalidated = true; g_ob_zones[i].valid = false; }
      if(TimeCurrent() - g_ob_zones[i].created > 60 * PeriodSeconds(g_exec_tf))
         g_ob_zones[i].valid = false;
     }
  }

bool OrderBlockEngine_HasActive(const int direction, OrderBlockZone &out)
  {
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   double atr = MarketData_GetATR(0);
   if(atr <= 0) atr = g_point * 100;
   for(int i = 0; i < V20_SMC_MAX_ZONES; i++)
     {
      if(!g_ob_zones[i].valid) continue;
      if(g_ob_zones[i].direction != direction) continue;
      // near or inside zone (within 1 ATR)
      if(mid >= g_ob_zones[i].lower - atr && mid <= g_ob_zones[i].upper + atr)
        {
         out = g_ob_zones[i];
         return true;
        }
     }
   return false;
  }

bool OrderBlockEngine_GetSLAnchor(const int direction, double &anchor)
  {
   OrderBlockZone z;
   if(!OrderBlockEngine_HasActive(direction, z)) return false;
   anchor = (direction == SIGNAL_BUY) ? z.lower : z.upper;
   return true;
  }

#endif
