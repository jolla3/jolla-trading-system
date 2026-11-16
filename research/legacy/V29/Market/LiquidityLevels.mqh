//+------------------------------------------------------------------+
//| LiquidityLevels.mqh - Stage 1 from CodeBase 76586                  |
//| SOURCE ALGORITHM (LiquiditySweepDetector.mq5):                     |
//|   confirmed fractal swing (±lookback both sides, closed only)      |
//|        → persistent level                                          |
//|        → closed bar wick beyond level                              |
//|        → optional close back inside                                |
//|        → one-sweep-per-level                                       |
//| V20 MODULE: Market/LiquidityLevels.mqh                             |
//| ADAPTATION:                                                        |
//|   - Uses Candle_* shift API instead of OnCalculate arrays          |
//|   - No chart objects (EA, not indicator)                           |
//|   - Feeds SweepEngine via LiquidityLevels_FindFreshSweep           |
//|   - Lookback uses InpSwingLeftBars/RightBars (already no-repaint)   |
//| BEHAVIORAL DIFFERENCE:                                             |
//|   - Strength/display omitted; lifecycle states explicit            |
//| REASON: EA consumes events; StructureEngine already confirms pivots|
//+------------------------------------------------------------------+
#ifndef V20_LIQUIDITY_LEVELS_MQH
#define V20_LIQUIDITY_LEVELS_MQH

#include "../Core/V20SMCTypes.mqh"
#include "../Core/V20Enums.mqh"
#include "../Config/V20Config.mqh"
#include "CandleEngine.mqh"
#include "MarketData.mqh"

LiquidityLevel g_liq_levels[V20_LIQ_MAX_LEVELS];
int            g_liq_count = 0;
long           g_next_liq_id = 1;
datetime       g_liq_last_confirm_time = 0;
datetime       g_liq_last_sweep_check_time = 0;

void LiquidityLevels_Init()
  {
   g_liq_count = 0;
   g_next_liq_id = 1;
   g_liq_last_confirm_time = 0;
   g_liq_last_sweep_check_time = 0;
   for(int i = 0; i < V20_LIQ_MAX_LEVELS; i++)
     {
      ZeroMemory(g_liq_levels[i]);
      g_liq_levels[i].valid = false;
     }
  }

bool LiquidityLevels_IsSwingHigh(const int shift, const int lookback)
  {
   // shift is the candidate bar; needs 'lookback' bars on both sides (closed)
   if(shift < lookback) return false;
   if(Candle_Bars() <= shift + lookback) return false;
   double h = Candle_High(shift);
   for(int k = shift - lookback; k <= shift + lookback; k++)
     {
      if(k == shift) continue;
      if(k < 0) return false;
      if(Candle_High(k) >= h) return false;
     }
   return true;
  }

bool LiquidityLevels_IsSwingLow(const int shift, const int lookback)
  {
   if(shift < lookback) return false;
   if(Candle_Bars() <= shift + lookback) return false;
   double l = Candle_Low(shift);
   for(int k = shift - lookback; k <= shift + lookback; k++)
     {
      if(k == shift) continue;
      if(k < 0) return false;
      if(Candle_Low(k) <= l) return false;
     }
   return true;
  }

int LiquidityLevels_FindSlot()
  {
   for(int i = 0; i < V20_LIQ_MAX_LEVELS; i++)
      if(!g_liq_levels[i].valid) return i;
   // oldest: prefer already swept
   int oldest = 0;
   datetime ot = g_liq_levels[0].form_time;
   for(int i = 1; i < V20_LIQ_MAX_LEVELS; i++)
     {
      if(g_liq_levels[i].swept && !g_liq_levels[oldest].swept)
        { oldest = i; continue; }
      if(g_liq_levels[i].form_time < ot)
        { ot = g_liq_levels[i].form_time; oldest = i; }
     }
   return oldest;
  }

void LiquidityLevels_Add(const double price, const bool is_high, const datetime form_time)
  {
   // de-dupe near-identical active levels
   for(int i = 0; i < V20_LIQ_MAX_LEVELS; i++)
     {
      if(!g_liq_levels[i].valid) continue;
      if(g_liq_levels[i].is_high != is_high) continue;
      if(g_liq_levels[i].swept) continue;
      if(MathAbs(g_liq_levels[i].price - price) <= g_point * 2.0)
         return;
     }
   int slot = LiquidityLevels_FindSlot();
   ZeroMemory(g_liq_levels[slot]);
   g_liq_levels[slot].id         = g_next_liq_id++;
   g_liq_levels[slot].price      = price;
   g_liq_levels[slot].is_high    = is_high;
   g_liq_levels[slot].form_time  = form_time;
   g_liq_levels[slot].state      = LIQ_ACTIVE;
   g_liq_levels[slot].swept      = false;
   g_liq_levels[slot].valid      = true;
   if(g_liq_count < V20_LIQ_MAX_LEVELS) g_liq_count++;
   Print("[V20][LIQ] FORMED | id=", g_liq_levels[slot].id,
         " | ", (is_high ? "HIGH" : "LOW"),
         " | price=", DoubleToString(price, g_digits));
  }

// 76586 CheckSweep on closed bar shift=1
void LiquidityLevels_CheckSweepOnBar(const int bar_shift)
  {
   if(bar_shift < 1) return;
   double h = Candle_High(bar_shift);
   double l = Candle_Low(bar_shift);
   double c = Candle_Close(bar_shift);
   datetime t = Candle_Time(bar_shift);
   // Min wick: prefer ATR-aware floor so US100/XAU both work; points used as secondary
   double atr = MarketData_GetATR(0);
   double min_wick = g_point * 30.0;
   if(atr > 0) min_wick = MathMax(min_wick, atr * 0.05);

   for(int L = 0; L < V20_LIQ_MAX_LEVELS; L++)
     {
      if(!g_liq_levels[L].valid) continue;
      if(g_liq_levels[L].swept) continue;
      if(g_liq_levels[L].form_time >= t) continue; // level must pre-exist this bar

      double level = g_liq_levels[L].price;

      if(g_liq_levels[L].is_high)
        {
         // Bearish sweep: wick above high, close back below (76586)
         double wick = h - level;
         if(wick < min_wick) continue;
         if(c > level) continue; // require close back inside
         g_liq_levels[L].swept = true;
         g_liq_levels[L].state = LIQ_SWEPT;
         g_liq_levels[L].sweep_time = t;
         g_liq_levels[L].sweep_extreme = h;
         g_liq_levels[L].close_back_inside = true;
         Print("[V20][LIQ] SWEPT | id=", g_liq_levels[L].id,
               " | HIGH | level=", DoubleToString(level, g_digits),
               " | extreme=", DoubleToString(h, g_digits),
               " | close_back_inside=Y | dir=SELL_liquidity");
        }
      else
        {
         // Bullish sweep: wick below low, close back above
         double wick = level - l;
         if(wick < min_wick) continue;
         if(c < level) continue;
         g_liq_levels[L].swept = true;
         g_liq_levels[L].state = LIQ_SWEPT;
         g_liq_levels[L].sweep_time = t;
         g_liq_levels[L].sweep_extreme = l;
         g_liq_levels[L].close_back_inside = true;
         Print("[V20][LIQ] SWEPT | id=", g_liq_levels[L].id,
               " | LOW | level=", DoubleToString(level, g_digits),
               " | extreme=", DoubleToString(l, g_digits),
               " | close_back_inside=Y | dir=BUY_liquidity");
        }
     }
  }

void LiquidityLevels_UpdateOnNewBar()
  {
   int lookback = MathMax(InpSwingLeftBars, InpSwingRightBars);
   if(lookback < 1) lookback = 2;
   if(Candle_Bars() < 2 * lookback + 3) return;

   // Confirm pivot at shift=lookback (right side fully closed) — 76586 frontier
   int confirm_shift = lookback + 1; // right side shifts 1..lookback all closed (anti-repaint vs 76586 edge)
   datetime ctime = Candle_Time(confirm_shift);
   if(ctime > 0 && ctime != g_liq_last_confirm_time)
     {
      if(LiquidityLevels_IsSwingHigh(confirm_shift, lookback))
         LiquidityLevels_Add(Candle_High(confirm_shift), true, ctime);
      if(LiquidityLevels_IsSwingLow(confirm_shift, lookback))
         LiquidityLevels_Add(Candle_Low(confirm_shift), false, ctime);
      g_liq_last_confirm_time = ctime;
     }

   // Sweep check on latest closed bar only (shift 1)
   datetime bar1 = Candle_Time(1);
   if(bar1 > 0 && bar1 != g_liq_last_sweep_check_time)
     {
      LiquidityLevels_CheckSweepOnBar(1);
      g_liq_last_sweep_check_time = bar1;
     }
  }

// Fresh sweep: swept on the latest closed bar, not yet consumed by SweepEngine
bool LiquidityLevels_GetFreshSweep(const int direction, LiquidityLevel &out)
  {
   datetime bar1 = Candle_Time(1);
   for(int i = 0; i < V20_LIQ_MAX_LEVELS; i++)
     {
      if(!g_liq_levels[i].valid) continue;
      if(!g_liq_levels[i].swept) continue;
      if(g_liq_levels[i].state == LIQ_CONSUMED) continue;
      if(g_liq_levels[i].sweep_time != bar1) continue; // this bar only
      // direction: BUY needs sweep of LOW; SELL needs sweep of HIGH
      if(direction == SIGNAL_BUY && g_liq_levels[i].is_high) continue;
      if(direction == SIGNAL_SELL && !g_liq_levels[i].is_high) continue;
      out = g_liq_levels[i];
      return true;
     }
   // Also allow active unconsumed sweep still within recent window
   for(int i = 0; i < V20_LIQ_MAX_LEVELS; i++)
     {
      if(!g_liq_levels[i].valid) continue;
      if(g_liq_levels[i].state != LIQ_SWEPT) continue;
      if(direction == SIGNAL_BUY && g_liq_levels[i].is_high) continue;
      if(direction == SIGNAL_SELL && !g_liq_levels[i].is_high) continue;
      out = g_liq_levels[i];
      return true;
     }
   return false;
  }

void LiquidityLevels_MarkConsumed(const long id)
  {
   for(int i = 0; i < V20_LIQ_MAX_LEVELS; i++)
     {
      if(g_liq_levels[i].valid && g_liq_levels[i].id == id)
        {
         g_liq_levels[i].state = LIQ_CONSUMED;
         return;
        }
     }
  }

// Distance helpers for location quality (Stage 1 expose)
bool LiquidityLevels_NearestActive(const bool want_high, double &price, double &dist)
  {
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   bool found = false;
   double best = 1e100;
   for(int i = 0; i < V20_LIQ_MAX_LEVELS; i++)
     {
      if(!g_liq_levels[i].valid) continue;
      if(g_liq_levels[i].swept) continue;
      if(g_liq_levels[i].is_high != want_high) continue;
      double d = MathAbs(mid - g_liq_levels[i].price);
      if(d < best)
        {
         best = d;
         price = g_liq_levels[i].price;
         dist = d;
         found = true;
        }
     }
   return found;
  }

#endif
