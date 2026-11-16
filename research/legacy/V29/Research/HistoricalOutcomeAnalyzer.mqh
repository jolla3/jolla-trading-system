//+------------------------------------------------------------------+
//| HistoricalOutcomeAnalyzer.mqh — Phase 5A                           |
//| ONLY bars after event shift. Never feeds event classification.     |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_OUTCOME_ANALYZER_MQH
#define V20_HISTORICAL_OUTCOME_ANALYZER_MQH

#include "HistoricalEventTypes.mqh"

bool HistoricalOutcome_Measure(const HistoricalMarketEvent &ev,
                               const int event_shift,
                               const int horizon_bars,
                               HistoricalOutcome &out)
  {
   ZeroMemory(out);
   out.event_id = ev.event_id;
   out.horizon_bars = horizon_bars;
   out.bars_to_05r = -1;
   out.bars_to_1r = -1;
   out.bars_to_2r = -1;
   out.bars_to_mfe = -1;
   out.bars_to_invalidation = -1;
   out.path = "NO_RESOLUTION";
   out.had_adverse_before_05r = false;

   if(ev.status != HIST_EVENT_OK && ev.status != HIST_EVENT_UNCONFIRMED)
     { out.valid = false; return false; }
   if(event_shift < 2)
     { out.valid = false; return false; }

   double risk = MathAbs(ev.hyp_event_r_dist);
   if(risk <= 0.0)
      risk = MathAbs(ev.reference_price - ev.invalidation_ref);
   if(risk <= 0.0)
     { out.valid = false; return false; }

   const bool is_buy = (ev.sweep_direction == SIGNAL_BUY);
   double mfe = 0.0, mae = 0.0;
   bool inv_hit = false;
   bool saw_fav_05 = false;
   bool saw_adv_1r = false;

   int max_k = MathMin(horizon_bars, event_shift - 1);
   for(int k = 1; k <= max_k; k++)
     {
      int sh = event_shift - k;
      if(sh < 1) break;
      double hi = iHigh(ev.symbol, ev.timeframe, sh);
      double lo = iLow(ev.symbol, ev.timeframe, sh);
      if(hi <= 0 || lo <= 0) continue;

      double fav = 0.0, adv = 0.0;
      if(is_buy)
        {
         fav = hi - ev.reference_price;
         adv = ev.reference_price - lo;
         if(lo <= ev.invalidation_ref)
           {
            inv_hit = true;
            if(out.bars_to_invalidation < 0) out.bars_to_invalidation = k;
           }
        }
      else
        {
         fav = ev.reference_price - lo;
         adv = hi - ev.reference_price;
         if(hi >= ev.invalidation_ref)
           {
            inv_hit = true;
            if(out.bars_to_invalidation < 0) out.bars_to_invalidation = k;
           }
        }

      if(fav > mfe) { mfe = fav; out.bars_to_mfe = k; }
      if(adv > mae) mae = adv;

      double mfe_r = mfe / risk;
      double mae_r_now = mae / risk;
      if(out.bars_to_05r < 0 && mfe_r >= 0.5) { out.bars_to_05r = k; saw_fav_05 = true; }
      if(out.bars_to_1r < 0 && mfe_r >= 1.0) out.bars_to_1r = k;
      if(out.bars_to_2r < 0 && mfe_r >= 2.0) out.bars_to_2r = k;
      if(!saw_fav_05 && mae_r_now >= 0.5) out.had_adverse_before_05r = true;
      if(mae_r_now >= 1.0) saw_adv_1r = true;
     }

   out.mfe_price = mfe;
   out.mae_price = mae;
   out.mfe_r = mfe / risk;
   out.mae_r = mae / risk;
   out.hit_invalidation = inv_hit;

   if(out.bars_to_1r == 1 && !out.had_adverse_before_05r)
      out.path = "DIRECT_WIN";
   else if(out.bars_to_1r > 0 && out.had_adverse_before_05r)
      out.path = "WIN_AFTER_AE";
   else if(out.mfe_r >= 0.5 && inv_hit && out.bars_to_invalidation > 0 &&
           (out.bars_to_1r < 0 || out.bars_to_invalidation < out.bars_to_1r))
      out.path = "LOSS_AFTER_FAV";
   else if(inv_hit && out.bars_to_invalidation == 1 && out.mfe_r < 0.35)
      out.path = "IMMEDIATE_FAIL";
   else if(out.mfe_r >= 1.0 && !inv_hit)
      out.path = "DIRECT_WIN";
   else if(inv_hit && saw_adv_1r)
      out.path = "REVERSAL_OR_FAIL";
   else
      out.path = "MIXED";

   out.valid = true;
   return true;
  }

#endif
