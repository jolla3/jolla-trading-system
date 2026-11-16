//+------------------------------------------------------------------+
//| CandleQuality.mqh - Stage 2 objective closed-candle features       |
//| SOURCE inspiration: OS VSA/candle helpers + 76878 body%            |
//| Features (closed bar shift=1 only):                                |
//|   body/range, wick ratios, close location, range/ATR,              |
//|   displacement, rejection, exhaustion, prev-bar break              |
//| NOT a standalone entry trigger.                                    |
//+------------------------------------------------------------------+
#ifndef V20_CANDLE_QUALITY_MQH
#define V20_CANDLE_QUALITY_MQH

#include "../Core/V20Enums.mqh"
#include "CandleEngine.mqh"
#include "MarketData.mqh"

struct CandleQuality
  {
   bool   valid;
   int    direction;       // SIGNAL_BUY/SELL/NONE from close vs open
   double body_ratio;      // |c-o| / range
   double upper_wick_ratio;
   double lower_wick_ratio;
   double close_loc;       // 0=low .. 1=high
   double range_atr;
   double body_atr;
   bool   bullish_body;
   bool   bearish_body;
   bool   rejection_buy;   // long lower wick, close strong
   bool   rejection_sell;
   bool   exhaustion_buy;  // long upper wick after up body
   bool   exhaustion_sell;
   bool   breaks_prev_high;
   bool   breaks_prev_low;
   int    score;           // 0-100 directional quality of the candle itself
   string detail;
  };

CandleQuality CandleQuality_Evaluate(const double atr, const int preferred_dir = 0)
  {
   CandleQuality q;
   ZeroMemory(q);
   double o = Candle_Open(1), h = Candle_High(1), l = Candle_Low(1), c = Candle_Close(1);
   double range = h - l;
   if(range <= 0 || atr <= 0)
     {
      q.valid = false;
      q.detail = "INVALID";
      return q;
     }
   q.valid = true;
   double body = MathAbs(c - o);
   q.body_ratio = body / range;
   q.upper_wick_ratio = (h - MathMax(o, c)) / range;
   q.lower_wick_ratio = (MathMin(o, c) - l) / range;
   q.close_loc = (c - l) / range;
   q.range_atr = range / atr;
   q.body_atr = body / atr;
   q.bullish_body = (c > o);
   q.bearish_body = (c < o);
   q.direction = q.bullish_body ? SIGNAL_BUY : (q.bearish_body ? SIGNAL_SELL : SIGNAL_NONE);

   q.rejection_buy  = (q.lower_wick_ratio >= 0.40 && q.close_loc >= 0.60 && q.body_ratio >= 0.25);
   q.rejection_sell = (q.upper_wick_ratio >= 0.40 && q.close_loc <= 0.40 && q.body_ratio >= 0.25);
   q.exhaustion_buy  = (q.bullish_body && q.upper_wick_ratio >= 0.45 && q.body_ratio < 0.45);
   q.exhaustion_sell = (q.bearish_body && q.lower_wick_ratio >= 0.45 && q.body_ratio < 0.45);

   q.breaks_prev_high = (c > Candle_High(2) && h >= Candle_High(2));
   q.breaks_prev_low  = (c < Candle_Low(2)  && l <= Candle_Low(2));

   // Score: strength of this closed candle as directional evidence
   int sc = 40;
   sc += (int)MathMin(25.0, q.body_ratio * 30.0);
   sc += (int)MathMin(15.0, q.body_atr * 20.0);
   if(preferred_dir == SIGNAL_BUY)
     {
      if(q.bullish_body) sc += 10;
      if(q.close_loc >= 0.70) sc += 8;
      if(q.rejection_buy) sc += 12;
      if(q.exhaustion_buy) sc -= 15;
      if(q.breaks_prev_high) sc += 8;
      if(q.upper_wick_ratio > 0.50) sc -= 10;
     }
   else if(preferred_dir == SIGNAL_SELL)
     {
      if(q.bearish_body) sc += 10;
      if(q.close_loc <= 0.30) sc += 8;
      if(q.rejection_sell) sc += 12;
      if(q.exhaustion_sell) sc -= 15;
      if(q.breaks_prev_low) sc += 8;
      if(q.lower_wick_ratio > 0.50) sc -= 10;
     }
   else
     {
      // neutral preferred: reward clear directional candle
      if(q.body_ratio >= 0.55 && q.range_atr >= 0.40) sc += 10;
     }
   if(sc < 0) sc = 0;
   if(sc > 100) sc = 100;
   q.score = sc;
   q.detail = StringFormat("body=%.2f rngATR=%.2f closeLoc=%.2f uw=%.2f lw=%.2f sc=%d",
                           q.body_ratio, q.range_atr, q.close_loc,
                           q.upper_wick_ratio, q.lower_wick_ratio, q.score);
   return q;
  }

#endif
