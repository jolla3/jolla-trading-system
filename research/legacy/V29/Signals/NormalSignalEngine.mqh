//+------------------------------------------------------------------+
//| NormalSignalEngine.mqh - V20.4 momentum + Stage2 strong-candle path|
//| Closed-bar (shift 1) for final directional decision.               |
//| Strong candle path: high AI + candle quality without requiring     |
//| textbook HL/LH (location handled in QualityEngine).                |
//+------------------------------------------------------------------+
#ifndef V20_NORMAL_SIGNAL_ENGINE_MQH
#define V20_NORMAL_SIGNAL_ENGINE_MQH

#include "../Config/V20Config.mqh"
#include "../Market/MarketData.mqh"
#include "../Market/CandleQuality.mqh"
#include "../Core/V20Enums.mqh"

int    g_ns_ema_handle  = INVALID_HANDLE;
int    g_ns_macd_handle = INVALID_HANDLE;
int    g_ns_rsi_handle  = INVALID_HANDLE;
int    g_ns_h4ema_handle= INVALID_HANDLE;
double g_ns_last_ai_score = 0.0;

bool NormalSignalEngine_Init()
  {
   if(!InpUseNormalSignal) return true;
   g_ns_ema_handle  = iMA(g_symbol, g_exec_tf, InpEMA_Period, 0, MODE_EMA, PRICE_CLOSE);
   g_ns_macd_handle = iMACD(g_symbol, g_exec_tf, InpMACD_Fast, InpMACD_Slow, InpMACD_Signal, PRICE_CLOSE);
   g_ns_rsi_handle  = iRSI(g_symbol, g_exec_tf, InpRSI_Period, PRICE_CLOSE);
   if(InpUseH4Filter)
      g_ns_h4ema_handle = iMA(g_symbol, PERIOD_H4, InpEMA_Period, 0, MODE_EMA, PRICE_CLOSE);

   if(g_ns_ema_handle == INVALID_HANDLE || g_ns_macd_handle == INVALID_HANDLE ||
      g_ns_rsi_handle == INVALID_HANDLE)
     {
      Print("[V20][ERROR] NormalSignalEngine_Init | indicator handle failed");
      return false;
     }
   return true;
  }

void NormalSignalEngine_Deinit()
  {
   if(g_ns_ema_handle  != INVALID_HANDLE) { IndicatorRelease(g_ns_ema_handle);  g_ns_ema_handle  = INVALID_HANDLE; }
   if(g_ns_macd_handle != INVALID_HANDLE) { IndicatorRelease(g_ns_macd_handle); g_ns_macd_handle = INVALID_HANDLE; }
   if(g_ns_rsi_handle  != INVALID_HANDLE) { IndicatorRelease(g_ns_rsi_handle);  g_ns_rsi_handle  = INVALID_HANDLE; }
   if(g_ns_h4ema_handle!= INVALID_HANDLE) { IndicatorRelease(g_ns_h4ema_handle);g_ns_h4ema_handle= INVALID_HANDLE; }
  }

int NormalSignalEngine_Detect(const double atr, double &ai_score, string &detail)
  {
   ai_score = 0.0;
   detail = "";
   if(!InpUseNormalSignal) return SIGNAL_NONE;
   if(atr <= 0) return SIGNAL_NONE;

   double atr_pts = atr / g_point;
   if(atr_pts < InpMinATR_Points || atr_pts > InpMaxATR_Points)
     {
      detail = "ATR_BOUNDS";
      return SIGNAL_NONE;
     }

   double em[], mm[], ms[], rs[];
   ArraySetAsSeries(em, true); ArraySetAsSeries(mm, true);
   ArraySetAsSeries(ms, true); ArraySetAsSeries(rs, true);

   // Need closed bar evidence: index 1 = last closed
   if(CopyBuffer(g_ns_ema_handle,  0, 0, 4, em) < 4) return SIGNAL_NONE;
   if(CopyBuffer(g_ns_macd_handle, 0, 0, 4, mm) < 4) return SIGNAL_NONE;
   if(CopyBuffer(g_ns_macd_handle, 1, 0, 4, ms) < 4) return SIGNAL_NONE;
   if(CopyBuffer(g_ns_rsi_handle,  0, 0, 3, rs) < 3) return SIGNAL_NONE;

   double tf_c = iClose(g_symbol, g_exec_tf, 1); // CLOSED candle
   double ema1 = em[1];
   double macd1 = mm[1], sig1 = ms[1];
   double rsi = rs[1];

   bool   above = (tf_c > ema1);
   double diff  = macd1 - sig1;
   if(MathAbs(diff) < 1e-10) return SIGNAL_NONE;
   bool   mbull = (macd1 > sig1), mbear = (macd1 < sig1);
   double momentum = diff / atr * 1000.0;
   bool   aligned  = (above && momentum > 0) || (!above && momentum < 0);

   ai_score = MathMax(0, MathMin(100,
      50.0 + (aligned ? 25.0 : -15.0) + MathMin(25.0, MathAbs(momentum) / 20.0)));
   g_ns_last_ai_score = ai_score;

   if(MathAbs(momentum) < InpMinMomentum)
     {
      detail = StringFormat("MOMENTUM=%.1f<min", MathAbs(momentum));
      return SIGNAL_NONE;
     }

   bool h4_bull = true, h4_bear = true;
   if(InpUseH4Filter && g_ns_h4ema_handle != INVALID_HANDLE)
     {
      double hb[];
      ArraySetAsSeries(hb, true);
      if(CopyBuffer(g_ns_h4ema_handle, 0, 0, 3, hb) >= 3)
        {
         double hc = iClose(g_symbol, PERIOD_H4, 1);
         h4_bull = (hc > hb[1]);
         h4_bear = (hc < hb[1]);
        }
     }

   CandleQuality cq_buy  = CandleQuality_Evaluate(atr, SIGNAL_BUY);
   CandleQuality cq_sell = CandleQuality_Evaluate(atr, SIGNAL_SELL);

   // --- Classic V20.4 path (closed bar) ---
   if(h4_bull && above && mbull && rsi >= InpMinRSI_Buy && ai_score >= InpAI_MinScore)
     {
      if(rsi > InpOverboughtRSI) { detail = "RSI_OVERBOUGHT"; return SIGNAL_NONE; }
      if((tf_c - ema1) > InpMaxDistanceFromEMA_ATR * atr)
        { detail = "OVEREXTENDED_BUY"; return SIGNAL_NONE; }
      detail = StringFormat("EMA=ABOVE MACD=BULL RSI=%.1f MOM=%.1f AI=%.0f H4=BULL CQ=%d",
                            rsi, momentum, ai_score, cq_buy.score);
      return SIGNAL_BUY;
     }

   if(h4_bear && !above && mbear && rsi <= InpMaxRSI_Sell && ai_score >= InpAI_MinScore)
     {
      if(rsi < InpOversoldRSI) { detail = "RSI_OVERSOLD"; return SIGNAL_NONE; }
      if((ema1 - tf_c) > InpMaxDistanceFromEMA_ATR * atr)
        { detail = "OVEREXTENDED_SELL"; return SIGNAL_NONE; }
      detail = StringFormat("EMA=BELOW MACD=BEAR RSI=%.1f MOM=%.1f AI=%.0f H4=BEAR CQ=%d",
                            rsi, momentum, ai_score, cq_sell.score);
      return SIGNAL_SELL;
     }

   // --- PA_STRONG path: CQ is the door; indicators are confidence only ---
   // No requirement for EMA/MACD/H4 stack agreement. Closed candle only.
   if(cq_buy.score >= 78 && cq_buy.bullish_body && !cq_buy.exhaustion_buy &&
      cq_buy.body_ratio >= 0.50 && cq_buy.close_loc >= 0.65 &&
      rsi < InpOverboughtRSI && (tf_c - ema1) <= InpMaxDistanceFromEMA_ATR * atr * 1.25)
     {
      detail = StringFormat("PA_STRONG_BUY CQ=%d body=%.2f closeLoc=%.2f AI=%.0f %s",
                            cq_buy.score, cq_buy.body_ratio, cq_buy.close_loc, ai_score, cq_buy.detail);
      return SIGNAL_BUY;
     }
   if(cq_sell.score >= 78 && cq_sell.bearish_body && !cq_sell.exhaustion_sell &&
      cq_sell.body_ratio >= 0.50 && cq_sell.close_loc <= 0.35 &&
      rsi > InpOversoldRSI && (ema1 - tf_c) <= InpMaxDistanceFromEMA_ATR * atr * 1.25)
     {
      detail = StringFormat("PA_STRONG_SELL CQ=%d body=%.2f closeLoc=%.2f AI=%.0f %s",
                            cq_sell.score, cq_sell.body_ratio, cq_sell.close_loc, ai_score, cq_sell.detail);
      return SIGNAL_SELL;
     }

   detail = StringFormat("NO_ALIGN AI=%.0f RSI=%.1f MOM=%.1f CQb=%d CQs=%d",
                         ai_score, rsi, momentum, cq_buy.score, cq_sell.score);
   return SIGNAL_NONE;
  }

#endif
