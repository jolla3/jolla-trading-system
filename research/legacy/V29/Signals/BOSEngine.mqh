//+------------------------------------------------------------------+
//| BOSEngine.mqh                                                       |
//| Owns: structural break detection and confirmation.                  |
//| Rulebook Sec 13-17.                                                  |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #6, #7, #14.                 |
//|                                                                       |
//| Fix #6/#14: bullish and bearish BOS state are now tracked            |
//| independently (g_struct.last_bullish_bos / last_bearish_bos) so a    |
//| SELL BOS can never be filtered by a BUY BOS's level, and vice versa. |
//| Fix #7: every BOS records the exact broken_swing_id; a swing that    |
//| has already produced a BOS in a given direction cannot fire another  |
//| BOS in that same direction (re-fire prevention), independent of the  |
//| min-distance heuristic.                                              |
//+------------------------------------------------------------------+
#ifndef V20_BOS_ENGINE_MQH
#define V20_BOS_ENGINE_MQH

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"

#include "../Market/StructureEngine.mqh"

// Phase 3B — diagnostic only (does not affect Detect return value / trading)
string g_bos_diag_reason    = "UNSPECIFIED";
bool   g_bos_diag_detected  = false;
int    g_bos_diag_direction = SIGNAL_NONE;
double g_bos_diag_close1    = 0.0;
double g_bos_diag_level     = 0.0;
double g_bos_diag_buffer    = 0.0;
double g_bos_diag_atr       = 0.0;

bool BOSEngine_Detect(const double atr, BOSEventData &ev)
  {
   g_bos_diag_detected  = false;
   g_bos_diag_direction = SIGNAL_NONE;
   g_bos_diag_close1    = 0.0;
   g_bos_diag_level     = 0.0;
   g_bos_diag_buffer    = 0.0;
   g_bos_diag_atr       = atr;
   g_bos_diag_reason    = "UNSPECIFIED";

   if(atr <= 0)
     {
      g_bos_diag_reason = "NO_ATR";
      return false;
     }

   SwingPoint latest_high, latest_low;
   bool have_high = StructureEngine_GetLatestSwingHigh(latest_high);
   bool have_low  = StructureEngine_GetLatestSwingLow(latest_low);
   if(!have_high && !have_low)
     {
      g_bos_diag_reason = "NO_CONFIRMED_SWING";
      return false;
     }

   double c1 = Candle_Close(1);
   double o1 = Candle_Open(1);
   double body = MathAbs(c1 - o1);
   double body_req = atr * InpExpansionBodyATR;
   g_bos_diag_close1 = c1;
   if(body < body_req)
     {
      g_bos_diag_reason = "BODY_EXPANSION";
      return false;
     }

   double buffer   = atr * InpBOSBufferATRMult;
   double min_dist = atr * InpBOSMinDistanceATR;
   g_bos_diag_buffer = buffer;

   //--- Bullish BOS
   if(have_high)
     {
      double level = latest_high.price;
      g_bos_diag_level = level;
      if(c1 > level + buffer)
        {
         // Audit #7: this exact swing must not have already fired a bullish BOS.
         bool already_fired = g_struct.has_last_bullish_bos && g_struct.last_bullish_bos.broken_swing_id == latest_high.id;
         if(already_fired)
            g_bos_diag_reason = "ALREADY_FIRED_BULL";
         else
           {
            double dist = g_struct.has_last_bullish_bos ? MathAbs(level - g_struct.last_bullish_bos.broken_level) : DBL_MAX;
            if(!g_struct.has_last_bullish_bos || dist >= min_dist)
              {
               ev.id                = g_struct.next_bos_id++;
               ev.direction         = SIGNAL_BUY;
               ev.broken_level      = level;
               ev.broken_swing_id   = latest_high.id;
               ev.break_price       = c1;
               ev.candle_time       = Candle_Time(1);
               ev.confirmation_time = Candle_Time(1);
               if(ev.confirmation_time <= 0) ev.confirmation_time = TimeCurrent();
               ev.atr               = atr;
               ev.body_size         = body;
               ev.buffer_distance   = buffer;
               ev.break_distance    = MathAbs(c1 - level);
               ev.displacement_ok   = (body >= body_req);

               g_struct.last_bullish_bos     = ev;
               g_struct.has_last_bullish_bos = true;

               g_bos_diag_detected  = true;
               g_bos_diag_direction = SIGNAL_BUY;
               g_bos_diag_reason    = "DETECTED_BULL";

               Print("[V20][BOS] Bullish BOS confirmed | id=", ev.id, " | broken_swing_id=", latest_high.id,
                     " | level=", DoubleToString(level, g_digits), " | close=", DoubleToString(c1, g_digits));
               return true;
              }
            else
               g_bos_diag_reason = "MIN_DISTANCE_BULL";
           }
        }
      else
         g_bos_diag_reason = "NO_BREAK_HIGH";
     }

   //--- Bearish BOS
   if(have_low)
     {
      double level = latest_low.price;
      // Prefer bearish level in diag only if bull path did not already set a more specific filter
      if(g_bos_diag_reason == "UNSPECIFIED" || g_bos_diag_reason == "NO_BREAK_HIGH" || !have_high)
         g_bos_diag_level = level;
      if(c1 < level - buffer)
        {
         bool already_fired = g_struct.has_last_bearish_bos && g_struct.last_bearish_bos.broken_swing_id == latest_low.id;
         if(already_fired)
            g_bos_diag_reason = "ALREADY_FIRED_BEAR";
         else
           {
            double dist = g_struct.has_last_bearish_bos ? MathAbs(level - g_struct.last_bearish_bos.broken_level) : DBL_MAX;
            if(!g_struct.has_last_bearish_bos || dist >= min_dist)
              {
               ev.id                = g_struct.next_bos_id++;
               ev.direction         = SIGNAL_SELL;
               ev.broken_level      = level;
               ev.broken_swing_id   = latest_low.id;
               ev.break_price       = c1;
               ev.candle_time       = Candle_Time(1);
               ev.confirmation_time = Candle_Time(1);
               if(ev.confirmation_time <= 0) ev.confirmation_time = TimeCurrent();
               ev.atr               = atr;
               ev.body_size         = body;
               ev.buffer_distance   = buffer;
               ev.break_distance    = MathAbs(c1 - level);
               ev.displacement_ok   = (body >= body_req);

               g_struct.last_bearish_bos     = ev;
               g_struct.has_last_bearish_bos = true;

               g_bos_diag_detected  = true;
               g_bos_diag_direction = SIGNAL_SELL;
               g_bos_diag_reason    = "DETECTED_BEAR";

               Print("[V20][BOS] Bearish BOS confirmed | id=", ev.id, " | broken_swing_id=", latest_low.id,
                     " | level=", DoubleToString(level, g_digits), " | close=", DoubleToString(c1, g_digits));
               return true;
              }
            else
               g_bos_diag_reason = "MIN_DISTANCE_BEAR";
           }
        }
      else if(g_bos_diag_reason == "UNSPECIFIED" || g_bos_diag_reason == "NO_BREAK_HIGH")
         g_bos_diag_reason = "NO_BREAK_LOW";
     }

   if(g_bos_diag_reason == "UNSPECIFIED")
      g_bos_diag_reason = "NO_BOS";
   return false;
  }

#endif // V20_BOS_ENGINE_MQH
