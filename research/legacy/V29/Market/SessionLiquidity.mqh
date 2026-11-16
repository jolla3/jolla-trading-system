//+------------------------------------------------------------------+
//| SessionLiquidity.mqh - Stage 1 from CodeBase 76756                 |
//| SOURCE: Session_Liquidity_Map_MT5.mq5 Asia/London/NY H/L           |
//| V20: context levels only — never an entry trigger                  |
//| Windows default: Asia 00-08, London 08-13, NY 13-21 broker time    |
//+------------------------------------------------------------------+
#ifndef V20_SESSION_LIQUIDITY_MQH
#define V20_SESSION_LIQUIDITY_MQH

#include "../Core/V20SMCTypes.mqh"
#include "../Core/V20Enums.mqh"
#include "CandleEngine.mqh"
#include "MarketData.mqh"

SessionLiquiditySnapshot g_session_liq;

void SessionLiquidity_Init()
  {
   ZeroMemory(g_session_liq);
  }

datetime SessionLiquidity_DayStart(const datetime t)
  {
   MqlDateTime dt;
   TimeToStruct(t, dt);
   dt.hour = 0; dt.min = 0; dt.sec = 0;
   return StructToTime(dt);
  }

bool SessionLiquidity_Range(const datetime t0, const datetime t1, double &hi, double &lo)
  {
   hi = -1e100; lo = 1e100;
   bool any = false;
   int bars = Candle_Bars();
   for(int s = 1; s < bars && s < 2000; s++)
     {
      datetime ct = Candle_Time(s);
      if(ct <= 0) break;
      if(ct >= t1) continue;
      if(ct < t0) break;
      double h = Candle_High(s), l = Candle_Low(s);
      if(h > hi) hi = h;
      if(l < lo) lo = l;
      any = true;
     }
   return any && hi > lo;
  }

void SessionLiquidity_Update()
  {
   datetime now = TimeCurrent();
   datetime day = SessionLiquidity_DayStart(now);
   // 76756 defaults
   datetime asia0 = day + 0 * 3600;
   datetime asia1 = day + 8 * 3600;
   datetime lon0  = day + 8 * 3600;
   datetime lon1  = day + 13 * 3600;
   datetime ny0   = day + 13 * 3600;
   datetime ny1   = day + 21 * 3600;

   double ah, al, lh, ll, nh, nl;
   bool a = SessionLiquidity_Range(asia0, asia1, ah, al);
   bool l = SessionLiquidity_Range(lon0, lon1, lh, ll);
   bool n = SessionLiquidity_Range(ny0, ny1, nh, nl);

   g_session_liq.valid = (a || l || n);
   g_session_liq.updated = now;
   if(a) { g_session_liq.asian_high = ah; g_session_liq.asian_low = al; }
   if(l) { g_session_liq.london_high = lh; g_session_liq.london_low = ll; }
   if(n) { g_session_liq.ny_high = nh; g_session_liq.ny_low = nl; }
  }

bool SessionLiquidity_NearestLevel(double &level, double &dist, string &tag)
  {
   if(!g_session_liq.valid) return false;
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   double best = 1e100;
   bool found = false;
   double cands[6]; string tags[6]; int n = 0;
   if(g_session_liq.asian_high > 0)  { cands[n]=g_session_liq.asian_high;  tags[n++]="ASIA_H"; }
   if(g_session_liq.asian_low  > 0)  { cands[n]=g_session_liq.asian_low;   tags[n++]="ASIA_L"; }
   if(g_session_liq.london_high > 0) { cands[n]=g_session_liq.london_high; tags[n++]="LON_H"; }
   if(g_session_liq.london_low  > 0) { cands[n]=g_session_liq.london_low;  tags[n++]="LON_L"; }
   if(g_session_liq.ny_high > 0)     { cands[n]=g_session_liq.ny_high;     tags[n++]="NY_H"; }
   if(g_session_liq.ny_low  > 0)     { cands[n]=g_session_liq.ny_low;      tags[n++]="NY_L"; }
   for(int i = 0; i < n; i++)
     {
      double d = MathAbs(mid - cands[i]);
      if(d < best) { best = d; level = cands[i]; dist = d; tag = tags[i]; found = true; }
     }
   return found;
  }

bool SessionLiquidity_OpposingNear(const int direction, const double atr, double &level)
  {
   // BUY: resistance session highs near/above; SELL: support session lows near/below
   if(!g_session_liq.valid || atr <= 0) return false;
   double mid = (MarketData_Bid() + MarketData_Ask()) * 0.5;
   double best = 1e100; bool found = false;
   double hs[3]; int nh = 0;
   double ls[3]; int nl = 0;
   if(g_session_liq.asian_high > 0) hs[nh++] = g_session_liq.asian_high;
   if(g_session_liq.london_high > 0) hs[nh++] = g_session_liq.london_high;
   if(g_session_liq.ny_high > 0) hs[nh++] = g_session_liq.ny_high;
   if(g_session_liq.asian_low > 0) ls[nl++] = g_session_liq.asian_low;
   if(g_session_liq.london_low > 0) ls[nl++] = g_session_liq.london_low;
   if(g_session_liq.ny_low > 0) ls[nl++] = g_session_liq.ny_low;

   if(direction == SIGNAL_BUY)
     {
      for(int i = 0; i < nh; i++)
        {
         if(hs[i] < mid) continue;
         double d = hs[i] - mid;
         if(d < best && d <= atr * 1.5) { best = d; level = hs[i]; found = true; }
        }
     }
   else
     {
      for(int i = 0; i < nl; i++)
        {
         if(ls[i] > mid) continue;
         double d = mid - ls[i];
         if(d < best && d <= atr * 1.5) { best = d; level = ls[i]; found = true; }
        }
     }
   return found;
  }

#endif
