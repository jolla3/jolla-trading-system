//+------------------------------------------------------------------+
//| HistoricalRejectionResearch.mqh — objective rejection at ≤ T       |
//| CONFIRMED rejection uses bar after T only in outcome phase.        |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_REJECTION_RESEARCH_MQH
#define V20_HISTORICAL_REJECTION_RESEARCH_MQH

#include "HistoricalSetupTypes.mqh"

// Rejection DETECTED on event bar relative to a zone [zlo, zhi]
void Hist_RejectionAtBar(const string sym, const ENUM_TIMEFRAMES tf, const int shift,
                         const double zlo, const double zhi, const int setup_dir,
                         const double atr, HistoricalRejectionState &rej)
  {
   ZeroMemory(rej);
   rej.detected = false;
   rej.confirmed = false;
   rej.zone_source = "NONE";
   if(atr <= 0 || zhi < zlo) return;

   double o = iOpen(sym, tf, shift);
   double h = iHigh(sym, tf, shift);
   double l = iLow(sym, tf, shift);
   double c = iClose(sym, tf, shift);
   if(c <= 0) return;

   double body = MathAbs(c - o);
   double rng = h - l;
   if(rng <= 0) return;

   double upper_wick = h - MathMax(o, c);
   double lower_wick = MathMin(o, c) - l;
   bool bull = (setup_dir == SIGNAL_BUY);

   // Penetration into zone
   double mid = 0.5 * (zlo + zhi);
   bool touched = (h >= zlo && l <= zhi);
   if(!touched) return;

   double pen = 0.0;
   if(bull)
     {
      // demand zone: wick below into zone, close back up
      pen = MathMax(0.0, MathMin(zhi, mid) - l);
      if(lower_wick < 0.15 * atr) return;
      if(c <= zlo) return; // closed still under zone
      rej.wick_size = lower_wick;
      rej.reclaim_distance = c - l;
     }
   else
     {
      pen = MathMax(0.0, h - MathMax(zlo, mid));
      if(upper_wick < 0.15 * atr) return;
      if(c >= zhi) return;
      rej.wick_size = upper_wick;
      rej.reclaim_distance = h - c;
     }

   rej.detected = true;
   rej.body_size = body;
   rej.wick_body_ratio = (body > 0 ? rej.wick_size / body : 99.0);
   rej.close_location = (c - l) / rng;
   rej.penetration = pen;
   rej.detail = "WICK_RECLAIM_AT_T";
  }

// CONFIRMED: next closed bar after event (shift-1) continues in setup direction — outcome phase only
bool Hist_RejectionConfirmAfter(const string sym, const ENUM_TIMEFRAMES tf,
                                const int event_shift, const int setup_dir)
  {
   int sh = event_shift - 1;
   if(sh < 1) return false;
   double o = iOpen(sym, tf, sh);
   double c = iClose(sym, tf, sh);
   if(c <= 0) return false;
   if(setup_dir == SIGNAL_BUY) return (c > o);
   return (c < o);
  }

#endif
