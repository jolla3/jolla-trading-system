//+------------------------------------------------------------------+
//| RejectionEngine.mqh — Phase 5C                                     |
//| Objective reaction at a proposed zone. A touch is not a rejection. |
//| Contributes to thesis; never authorizes entry alone.               |
//+------------------------------------------------------------------+
#ifndef V20_REJECTION_ENGINE_MQH
#define V20_REJECTION_ENGINE_MQH

#include "../Market/CandleEngine.mqh"
#include "../Market/MarketData.mqh"

struct RejectionEvidence
  {
   bool     detected;
   double   wick;
   double   body;
   double   wick_body;
   double   penetration;
   double   close_loc;      // 0=low .. 1=high of bar 1
   bool     close_reclaim;
   double   atr;
   long     tick_volume;
   string   zone_source;
   string   detail;
  };

void RejectionEngine_Clear(RejectionEvidence &r)
  {
   ZeroMemory(r);
   r.zone_source = "NONE";
   r.detail = "";
  }

bool RejectionEngine_MeasureAtZone(const int direction, const double z_lo, const double z_hi,
                                   const double atr, RejectionEvidence &r)
  {
   RejectionEngine_Clear(r);
   r.atr = atr;
   if(atr <= 0.0 || z_hi <= z_lo) return false;

   double o = Candle_Open(1), c = Candle_Close(1);
   double h = Candle_High(1), l = Candle_Low(1);
   if(h <= l || o <= 0.0 || c <= 0.0) return false;

   r.body = MathAbs(c - o);
   r.close_loc = (h > l) ? ((c - l) / (h - l)) : 0.5;
   r.tick_volume = (long)iVolume(g_symbol, g_exec_tf, 1);

   if(direction == SIGNAL_BUY)
     {
      r.wick = MathMin(o, c) - l;
      r.penetration = (l < z_lo) ? (z_lo - l) : 0.0;
      r.close_reclaim = (c >= z_lo);
     }
   else
     {
      r.wick = h - MathMax(o, c);
      r.penetration = (h > z_hi) ? (h - z_hi) : 0.0;
      r.close_reclaim = (c <= z_hi);
     }
   r.wick_body = (r.body > 0.0) ? (r.wick / r.body) : 0.0;

   bool wick_ok = (atr > 0 && r.wick >= atr * 0.15) || r.wick_body >= 1.20;
   bool pen_ok  = (r.penetration > 0.0 && r.penetration <= atr * 0.60);
   bool loc_ok  = (direction == SIGNAL_BUY) ? (r.close_loc >= 0.55) : (r.close_loc <= 0.45);

   r.detected = wick_ok && r.close_reclaim && loc_ok && (pen_ok || r.penetration == 0.0);
   r.detail = StringFormat("wick=%.2f body=%.2f wb=%.2f pen=%.2f cloc=%.2f reclaim=%s",
                           r.wick, r.body, r.wick_body, r.penetration, r.close_loc,
                           (r.close_reclaim ? "Y" : "N"));
   return r.detected;
  }

#endif // V20_REJECTION_ENGINE_MQH
