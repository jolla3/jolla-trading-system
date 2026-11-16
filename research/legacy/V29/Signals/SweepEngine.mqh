//+------------------------------------------------------------------+
//| SweepEngine.mqh - Stage 1: consumes LiquidityLevels (76586)        |
//| SOURCE: LiquiditySweepDetector confirmed level + wick + close back |
//| V20: pending sweep slots + expiry/consume for entry pipeline       |
//| DIFFERENCE: min wick ATR floor for multi-symbol; no chart objects  |
//+------------------------------------------------------------------+
#ifndef V20_SWEEP_ENGINE_MQH
#define V20_SWEEP_ENGINE_MQH

#include "../Config/V20Config.mqh"
#include "../Market/StructureEngine.mqh"
#include "../Market/LiquidityLevels.mqh"

void SweepEngine_UpdateOnNewBar(const double atr)
  {
   // Expire stale pending sweeps
   if(g_struct.has_pending_bull_sweep && g_struct.pending_bull_sweep.valid && !g_struct.pending_bull_sweep.consumed)
      if(TimeCurrent() >= g_struct.pending_bull_sweep.expiry_time)
        {
         Print("[V20][SWEEP] Bullish sweep #", g_struct.pending_bull_sweep.id, " expired unconsumed");
         g_struct.pending_bull_sweep.valid = false;
        }

   if(g_struct.has_pending_bear_sweep && g_struct.pending_bear_sweep.valid && !g_struct.pending_bear_sweep.consumed)
      if(TimeCurrent() >= g_struct.pending_bear_sweep.expiry_time)
        {
         Print("[V20][SWEEP] Bearish sweep #", g_struct.pending_bear_sweep.id, " expired unconsumed");
         g_struct.pending_bear_sweep.valid = false;
        }

   // Update liquidity levels (76586 algorithm)
   LiquidityLevels_UpdateOnNewBar();

   if(atr <= 0) return;

   datetime candle_time = Candle_Time(1);
   long tf_seconds = (long)PeriodSeconds(g_exec_tf);
   long age_seconds = (long)InpSweepMaxSetupAgeBars * tf_seconds;
   datetime expiry = (datetime)((long)candle_time + age_seconds);

   // Consume fresh 76586 sweeps into V20 pending slots
   LiquidityLevel liq;
   if(LiquidityLevels_GetFreshSweep(SIGNAL_BUY, liq))
     {
      if(!g_struct.has_pending_bull_sweep || !g_struct.pending_bull_sweep.valid ||
         g_struct.pending_bull_sweep.consumed ||
         g_struct.pending_bull_sweep.liquidity_level != liq.price)
        {
         SweepEventData ev;
         ZeroMemory(ev);
         ev.id                 = g_struct.next_sweep_id++;
         ev.direction          = SIGNAL_BUY;
         ev.liquidity_level    = liq.price;
         ev.liquidity_swing_id = liq.id;
         ev.candle_time        = liq.sweep_time > 0 ? liq.sweep_time : candle_time;
         ev.confirmation_time  = candle_time;
         if(ev.confirmation_time <= 0) ev.confirmation_time = TimeCurrent();
         ev.expiry_time        = expiry;
         ev.consumed           = false;
         ev.valid              = true;
         ev.pierce_extreme     = liq.sweep_extreme;
         ev.close_reclaim      = liq.close_back_inside;
         ev.liquidity_source   = "SWING_LOW";
         g_struct.pending_bull_sweep     = ev;
         g_struct.has_pending_bull_sweep = true;
         Print("[V20][SWEEP] Bullish sweep confirmed | id=", ev.id,
               " | level=", DoubleToString(liq.price, g_digits),
               " | extreme=", DoubleToString(liq.sweep_extreme, g_digits),
               " | close_back_inside=", (liq.close_back_inside ? "Y" : "N"),
               " | liq_id=", liq.id,
               " | expires=", TimeToString(expiry));
        }
     }

   if(LiquidityLevels_GetFreshSweep(SIGNAL_SELL, liq))
     {
      if(!g_struct.has_pending_bear_sweep || !g_struct.pending_bear_sweep.valid ||
         g_struct.pending_bear_sweep.consumed ||
         g_struct.pending_bear_sweep.liquidity_level != liq.price)
        {
         SweepEventData ev;
         ZeroMemory(ev);
         ev.id                 = g_struct.next_sweep_id++;
         ev.direction          = SIGNAL_SELL;
         ev.liquidity_level    = liq.price;
         ev.liquidity_swing_id = liq.id;
         ev.candle_time        = liq.sweep_time > 0 ? liq.sweep_time : candle_time;
         ev.confirmation_time  = candle_time;
         if(ev.confirmation_time <= 0) ev.confirmation_time = TimeCurrent();
         ev.expiry_time        = expiry;
         ev.consumed           = false;
         ev.valid              = true;
         ev.pierce_extreme     = liq.sweep_extreme;
         ev.close_reclaim      = liq.close_back_inside;
         ev.liquidity_source   = "SWING_HIGH";
         g_struct.pending_bear_sweep     = ev;
         g_struct.has_pending_bear_sweep = true;
         Print("[V20][SWEEP] Bearish sweep confirmed | id=", ev.id,
               " | level=", DoubleToString(liq.price, g_digits),
               " | extreme=", DoubleToString(liq.sweep_extreme, g_digits),
               " | close_back_inside=", (liq.close_back_inside ? "Y" : "N"),
               " | liq_id=", liq.id,
               " | expires=", TimeToString(expiry));
        }
     }
  }

bool SweepEngine_HasActive(const int direction, SweepEventData &out)
  {
   if(direction == SIGNAL_BUY)
     {
      if(!g_struct.has_pending_bull_sweep) return false;
      if(!g_struct.pending_bull_sweep.valid || g_struct.pending_bull_sweep.consumed) return false;
      if(TimeCurrent() >= g_struct.pending_bull_sweep.expiry_time) return false;
      out = g_struct.pending_bull_sweep;
      return true;
     }
   else
     {
      if(!g_struct.has_pending_bear_sweep) return false;
      if(!g_struct.pending_bear_sweep.valid || g_struct.pending_bear_sweep.consumed) return false;
      if(TimeCurrent() >= g_struct.pending_bear_sweep.expiry_time) return false;
      out = g_struct.pending_bear_sweep;
      return true;
     }
  }

void SweepEngine_MarkConsumed(const int direction)
  {
   if(direction == SIGNAL_BUY && g_struct.has_pending_bull_sweep)
     {
      g_struct.pending_bull_sweep.consumed = true;
      LiquidityLevels_MarkConsumed(g_struct.pending_bull_sweep.liquidity_swing_id);
     }
   else if(direction == SIGNAL_SELL && g_struct.has_pending_bear_sweep)
     {
      g_struct.pending_bear_sweep.consumed = true;
      LiquidityLevels_MarkConsumed(g_struct.pending_bear_sweep.liquidity_swing_id);
     }
  }

#endif
