//+------------------------------------------------------------------+
//| HistoricalZoneResearch.mqh — FVG/OB geometry at shift (≤ T only)   |
//| Separate from live FVGEngine/OrderBlockEngine (Option B).          |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_ZONE_RESEARCH_MQH
#define V20_HISTORICAL_ZONE_RESEARCH_MQH

#include "HistoricalSetupTypes.mqh"

long g_hist_fvg_id = 1;
long g_hist_ob_id  = 1;

// Classic 3-candle FVG ending at shift s3 (youngest). Only uses s3, s3+1, s3+2 (older).
bool Hist_DetectFVGAt(const string sym, const ENUM_TIMEFRAMES tf, const int s3,
                      const double atr, HistoricalFVGState &fvg)
  {
   ZeroMemory(fvg);
   fvg.present = false;
   if(s3 < 1 || atr <= 0) return false;
   int s2 = s3 + 1;
   int s1 = s3 + 2;
   if(Bars(sym, tf) <= s1) return false;

   double h1 = iHigh(sym, tf, s1), l1 = iLow(sym, tf, s1);
   double h2 = iHigh(sym, tf, s2), l2 = iLow(sym, tf, s2);
   double h3 = iHigh(sym, tf, s3), l3 = iLow(sym, tf, s3);
   if(h1 <= 0 || h3 <= 0) return false;

   // Bullish FVG: gap between h1 and l3 (candle2 is impulse)
   if(l3 > h1)
     {
      fvg.present = true;
      fvg.direction = SIGNAL_BUY;
      fvg.lower = h1;
      fvg.upper = l3;
     }
   // Bearish FVG: gap between l1 and h3
   else if(h3 < l1)
     {
      fvg.present = true;
      fvg.direction = SIGNAL_SELL;
      fvg.upper = l1;
      fvg.lower = h3;
     }
   else
      return false;

   fvg.fvg_id = g_hist_fvg_id++;
   fvg.create_shift = s3;
   fvg.creation_time = iTime(sym, tf, s3);
   fvg.midpoint = 0.5 * (fvg.upper + fvg.lower);
   fvg.size = MathAbs(fvg.upper - fvg.lower);
   fvg.size_atr = fvg.size / atr;
   if(fvg.size_atr < 0.05) // noise floor
     { ZeroMemory(fvg); fvg.present = false; return false; }
   return true;
  }

// Nearest FVG created in lookback ending at or before event_shift (existed at T)
bool Hist_NearestFVGAtEvent(const string sym, const ENUM_TIMEFRAMES tf,
                            const int event_shift, const double atr, const int lookback,
                            const double event_price, HistoricalFVGState &fvg)
  {
   ZeroMemory(fvg);
   fvg.present = false;
   double best_dist = 1e100;
   HistoricalFVGState best;
   ZeroMemory(best);

   int from = event_shift;
   int to = event_shift + lookback;
   for(int s = from; s <= to; s++)
     {
      HistoricalFVGState cand;
      if(!Hist_DetectFVGAt(sym, tf, s, atr, cand)) continue;
      // FVG exists at event if create_shift >= event_shift (created on or before T in index terms: larger shift = older)
      // create at s means FVG known after close of s; available for event at e if s >= e
      if(cand.create_shift < event_shift) continue; // created after event (younger bar) — forbidden
      double mid = cand.midpoint;
      double d = MathAbs(event_price - mid);
      if(d < best_dist)
        {
         best_dist = d;
         best = cand;
         best.existed_at_event = true;
         best.dist_to_event_price = d;
         best.price_inside_at_event = (event_price <= cand.upper && event_price >= cand.lower);
        }
     }
   if(!best.present) return false;
   fvg = best;
   return true;
  }

// OB: last opposing candle before a strong body bar at shift s (displacement bar)
bool Hist_DetectOBNear(const string sym, const ENUM_TIMEFRAMES tf, const int event_shift,
                       const double atr, const int lookback, const int event_dir,
                       const double event_price, HistoricalOBState &ob)
  {
   ZeroMemory(ob);
   ob.present = false;
   if(atr <= 0) return false;

   // Search for displacement bars at or before event
   for(int s = event_shift; s <= event_shift + lookback; s++)
     {
      double o = iOpen(sym, tf, s), h = iHigh(sym, tf, s), l = iLow(sym, tf, s), c = iClose(sym, tf, s);
      if(c <= 0) continue;
      double body = MathAbs(c - o);
      if(body < 0.5 * atr) continue;

      bool bull_disp = (c > o);
      // Opposing candle = previous bar (s+1 older)
      int ps = s + 1;
      if(Bars(sym, tf) <= ps) continue;
      double po = iOpen(sym, tf, ps), ph = iHigh(sym, tf, ps), pl = iLow(sym, tf, ps), pc = iClose(sym, tf, ps);
      if(pc <= 0) continue;

      HistoricalOBState cand;
      ZeroMemory(cand);
      if(bull_disp && pc < po) // bearish candle before bull displacement = demand OB
        {
         cand.present = true;
         cand.direction = SIGNAL_BUY;
         cand.high = ph; cand.low = pl;
         cand.body_high = MathMax(po, pc); cand.body_low = MathMin(po, pc);
        }
      else if(!bull_disp && pc > po) // bullish candle before bear displacement = supply OB
        {
         cand.present = true;
         cand.direction = SIGNAL_SELL;
         cand.high = ph; cand.low = pl;
         cand.body_high = MathMax(po, pc); cand.body_low = MathMin(po, pc);
        }
      else
         continue;

      // Prefer direction aligned with event sweep
      if(event_dir != 0 && cand.direction != event_dir) continue;

      cand.ob_id = g_hist_ob_id++;
      cand.create_shift = ps;
      cand.creation_time = iTime(sym, tf, ps);
      cand.size_atr = MathAbs(cand.high - cand.low) / atr;
      if(cand.create_shift < event_shift) continue; // created after T
      cand.existed_at_event = true;
      cand.dist_to_event_price = MathAbs(event_price - 0.5 * (cand.high + cand.low));
      cand.price_inside_at_event = (event_price <= cand.high && event_price >= cand.low);
      ob = cand;
      return true;
     }
   return false;
  }

ENUM_HIST_ZONE_RELATION Hist_ZoneRelation(const HistoricalFVGState &fvg, const HistoricalOBState &ob)
  {
   if(fvg.present && ob.present)
     {
      // Overlap if ranges intersect and same direction
      bool overlap = !(fvg.upper < ob.low || fvg.lower > ob.high);
      bool same_dir = (fvg.direction == ob.direction);
      if(overlap && same_dir) return HIST_ZONE_OB_FVG_CONFLUENCE;
      // still both present → treat as confluence only if overlap; else report both via flags
      if(same_dir) return HIST_ZONE_OB_FVG_CONFLUENCE; // adjacent same-direction counts as confluence research class
      return HIST_ZONE_OB_FVG_CONFLUENCE; // research: both present
     }
   if(fvg.present) return HIST_ZONE_FVG_ONLY;
   if(ob.present) return HIST_ZONE_OB_ONLY;
   return HIST_ZONE_NEITHER;
  }

string Hist_ZoneRelationStr(const ENUM_HIST_ZONE_RELATION r)
  {
   if(r == HIST_ZONE_FVG_ONLY) return "FVG_ONLY";
   if(r == HIST_ZONE_OB_ONLY) return "OB_ONLY";
   if(r == HIST_ZONE_OB_FVG_CONFLUENCE) return "OB_FVG_CONFLUENCE";
   return "NEITHER";
  }

// Structural Fib from nearest confirmed swings available at event_shift
bool Hist_FibFromSwings(const string sym, const ENUM_TIMEFRAMES tf, const int event_shift,
                        const int left_n, const int right_n, HistoricalFibState &fib)
  {
   ZeroMemory(fib);
   fib.present = false;
   fib.anchor_source = "NONE";
   double sh = 0, sl = 0;
   int psh = -1, psl = -1;
   // reuse nearest swing logic inline
   for(int p = event_shift + 1; p <= event_shift + 40; p++)
     {
      if(p - right_n < event_shift) continue;
      if(Bars(sym, tf) <= p + left_n) break;
      double ph = iHigh(sym, tf, p);
      bool is_sh = true;
      for(int i = 1; i <= left_n && is_sh; i++) if(iHigh(sym, tf, p + i) >= ph) is_sh = false;
      for(int i = 1; i <= right_n && is_sh; i++) if(iHigh(sym, tf, p - i) >= ph) is_sh = false;
      if(is_sh) { sh = ph; psh = p; break; }
     }
   for(int p = event_shift + 1; p <= event_shift + 40; p++)
     {
      if(p - right_n < event_shift) continue;
      if(Bars(sym, tf) <= p + left_n) break;
      double pl = iLow(sym, tf, p);
      bool is_sl = true;
      for(int i = 1; i <= left_n && is_sl; i++) if(iLow(sym, tf, p + i) <= pl) is_sl = false;
      for(int i = 1; i <= right_n && is_sl; i++) if(iLow(sym, tf, p - i) <= pl) is_sl = false;
      if(is_sl) { sl = pl; psl = p; break; }
     }
   if(psh < 0 || psl < 0 || sh <= sl) return false;

   // leg direction: if swing low is older than swing high → up leg
   fib.present = true;
   fib.anchor_source = "SWING_LEG";
   if(psl > psh) // low older → up
     { fib.anchor_a = sl; fib.anchor_b = sh; fib.direction = SIGNAL_BUY; }
   else
     { fib.anchor_a = sh; fib.anchor_b = sl; fib.direction = SIGNAL_SELL; }

   double rng = MathAbs(fib.anchor_b - fib.anchor_a);
   if(rng <= 0) { fib.present = false; return false; }
   if(fib.direction == SIGNAL_BUY)
     {
      fib.r382 = fib.anchor_b - 0.382 * rng;
      fib.r500 = fib.anchor_b - 0.500 * rng;
      fib.r618 = fib.anchor_b - 0.618 * rng;
      fib.r705 = fib.anchor_b - 0.705 * rng;
      fib.r786 = fib.anchor_b - 0.786 * rng;
      fib.e1272 = fib.anchor_b + 0.272 * rng;
      fib.e1618 = fib.anchor_b + 0.618 * rng;
     }
   else
     {
      fib.r382 = fib.anchor_b + 0.382 * rng;
      fib.r500 = fib.anchor_b + 0.500 * rng;
      fib.r618 = fib.anchor_b + 0.618 * rng;
      fib.r705 = fib.anchor_b + 0.705 * rng;
      fib.r786 = fib.anchor_b + 0.786 * rng;
      fib.e1272 = fib.anchor_b - 0.272 * rng;
      fib.e1618 = fib.anchor_b - 0.618 * rng;
     }
   return true;
  }

#endif
