//+------------------------------------------------------------------+
//| RiskEngine.mqh                                                      |
//| Owns: risk calculation, volume, initial SL, stop validation.        |
//| Rulebook Sec 35-38, 60-63.                                          |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #26, #27, #28, #30, #31.    |
//|                                                                        |
//| Fix #26: SL validation now uses separate MIN-distance checks for     |
//| StopsLevel AND FreezeLevel against the relevant price side (Bid for  |
//| BUY SL, Ask for SELL SL), not the same mid-price for both.           |
//| Fix #27: lot normalization uses MathRound, not MathFloor, on the     |
//| volume-step grid so the step quantization is symmetric.              |
//| Fix #28: the broker-minimum-volume risk test uses equity * risk%     |
//| as the denominator (not just the computed raw risk), giving the      |
//| correct "would this minimum lot cost more % risk than I allow?"      |
//| Fix #30/#31: tick-value economics sanity check added to prevent      |
//| degenerate lot sizes on exotic/CFD instruments.                     |
//+------------------------------------------------------------------+
#ifndef V20_RISK_ENGINE_MQH
#define V20_RISK_ENGINE_MQH

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"

#include "../Market/MarketData.mqh"

//+------------------------------------------------------------------+
//| Initial SL anchored to structural reference ± ATR buffer.          |
//+------------------------------------------------------------------+
double RiskEngine_InitialSL_Buy(const double higher_low_price, const double atr)
  {
   return higher_low_price - (atr * InpInitialSLATRMult);
  }

double RiskEngine_InitialSL_Sell(const double lower_high_price, const double atr)
  {
   return lower_high_price + (atr * InpInitialSLATRMult);
  }

//+------------------------------------------------------------------+
//| Full stop validation before order submission (Rulebook Sec 38,     |
//| Master Spec Sec 22/60). Audit #26 fix: side-aware price input.     |
//| Caller must pass the price that would TRIGGER the SL:              |
//|   BUY SL -> Bid   SELL SL -> Ask                                   |
//+------------------------------------------------------------------+
bool RiskEngine_ValidateSL(const int direction, const double trigger_price, double &sl)
  {
   if(direction == SIGNAL_BUY && sl >= trigger_price)
     {
      Print("[V20][RISK] BUY SL ", DoubleToString(sl, g_digits), " >= trigger price ", DoubleToString(trigger_price, g_digits));
      return false;
     }
   if(direction == SIGNAL_SELL && sl <= trigger_price)
     {
      Print("[V20][RISK] SELL SL ", DoubleToString(sl, g_digits), " <= trigger price ", DoubleToString(trigger_price, g_digits));
      return false;
     }

   double dist = MathAbs(trigger_price - sl);
   double stops_level_price = MarketData_StopsLevelPrice();
   double freeze_level_price = MarketData_FreezeLevelPrice();
   double min_dist = MathMax(stops_level_price, freeze_level_price);

   // If structural SL is inside broker minimum distance, push it OUTWARD
   // (away from market) to preserve structural meaning while satisfying broker rules.
   if(min_dist > 0 && dist < min_dist)
     {
      double old_sl = sl;
      if(direction == SIGNAL_BUY)
         sl = trigger_price - min_dist;
      else
         sl = trigger_price + min_dist;
      sl = NormalizeDouble(sl, g_digits);
      dist = MathAbs(trigger_price - sl);
      Print("[V20][RISK] SL adjusted outward for broker stops/freeze | ",
            DoubleToString(old_sl, g_digits), " -> ", DoubleToString(sl, g_digits),
            " | min_dist=", DoubleToString(min_dist, g_digits));
     }

   // Re-validate side after adjustment
   if(direction == SIGNAL_BUY && sl >= trigger_price) return false;
   if(direction == SIGNAL_SELL && sl <= trigger_price) return false;

   sl = NormalizeDouble(sl, g_digits);
   return true;
  }

//+------------------------------------------------------------------+
//| ENTRY SIZING-TIME SL validation with safety floor above broker min.|
//| broker_min = max(stops, freeze)  [unchanged semantics]             |
//| safe_min   = broker_min * InpEntrySLSafetyMinMult  (POLICY)        |
//| If structural dist < safe_min → push SL outward to safe_min.       |
//| Far structural SLs (dist >= safe_min) are left unchanged.          |
//| Execution must still call RiskEngine_ValidateSL (true broker min). |
//+------------------------------------------------------------------+
bool RiskEngine_ValidateSLForEntrySizing(const int direction, const double trigger_price, double &sl)
  {
   if(direction == SIGNAL_BUY && sl >= trigger_price)
     {
      Print("[V20][RISK] BUY SL ", DoubleToString(sl, g_digits), " >= trigger price ", DoubleToString(trigger_price, g_digits));
      return false;
     }
   if(direction == SIGNAL_SELL && sl <= trigger_price)
     {
      Print("[V20][RISK] SELL SL ", DoubleToString(sl, g_digits), " <= trigger price ", DoubleToString(trigger_price, g_digits));
      return false;
     }

   double orig_sl  = sl;
   double dist     = MathAbs(trigger_price - sl);
   double stops_level_price  = MarketData_StopsLevelPrice();
   double freeze_level_price = MarketData_FreezeLevelPrice();
   double broker_min = MathMax(stops_level_price, freeze_level_price);

   double mult = InpEntrySLSafetyMinMult;
   if(mult < 1.0)
      mult = 1.0; // never use a floor tighter than broker min

   double safe_min = broker_min * mult;

   // Only adjust when too close to the entry safety floor (includes exact broker min).
   if(safe_min > 0.0 && dist < safe_min)
     {
      if(direction == SIGNAL_BUY)
         sl = trigger_price - safe_min;
      else
         sl = trigger_price + safe_min;
      sl = NormalizeDouble(sl, g_digits);
      // If normalization shrank distance back under safe_min, step one point farther out
      double dist_after = MathAbs(trigger_price - sl);
      if(dist_after < safe_min)
        {
         if(direction == SIGNAL_BUY)
            sl = NormalizeDouble(trigger_price - safe_min - g_point, g_digits);
         else
            sl = NormalizeDouble(trigger_price + safe_min + g_point, g_digits);
         dist_after = MathAbs(trigger_price - sl);
        }
      Print("[V20][RISK] ENTRY_SL_SAFETY_ADJUST | symbol=", g_symbol,
            " | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
            " | original_sl=", DoubleToString(orig_sl, g_digits),
            " | final_sl=", DoubleToString(sl, g_digits),
            " | original_dist=", DoubleToString(dist, g_digits),
            " | final_dist=", DoubleToString(dist_after, g_digits),
            " | broker_min=", DoubleToString(broker_min, g_digits),
            " | safety_mult=", DoubleToString(mult, 2),
            " | safe_min=", DoubleToString(safe_min, g_digits),
            " | point=", DoubleToString(g_point, g_digits),
            " | digits=", g_digits);
     }

   if(direction == SIGNAL_BUY && sl >= trigger_price) return false;
   if(direction == SIGNAL_SELL && sl <= trigger_price) return false;

   sl = NormalizeDouble(sl, g_digits);
   return true;
  }

//+------------------------------------------------------------------+
//| Position sizing (Rulebook Sec 61-63). Audit #27/#28/#30/#31.       |
//+------------------------------------------------------------------+
double RiskEngine_CalculateLots(const double sl_distance, const double risk_multiplier)
  {
   if(sl_distance <= 0)
     {
      Print("[V20][RISK] CalculateLots: SL distance <= 0");
      return 0.0;
     }

   double equity     = AccountInfoDouble(ACCOUNT_EQUITY);
   double risk_money = equity * (InpRiskPercent / 100.0) * risk_multiplier;
   if(risk_money <= 0.0)
     {
      Print("[V20][RISK] CalculateLots: non-positive risk budget");
      return 0.0;
     }

   double min_lot = SymbolInfoDouble(g_symbol, SYMBOL_VOLUME_MIN);
   double max_lot = SymbolInfoDouble(g_symbol, SYMBOL_VOLUME_MAX);
   double step    = SymbolInfoDouble(g_symbol, SYMBOL_VOLUME_STEP);
   if(step <= 0) step = 0.01;
   if(min_lot <= 0) min_lot = step;

   // Preferred path: OrderCalcProfit for actual monetary loss at SL.
   // We solve for volume such that |OrderCalcProfit(vol, entry, sl)| <= risk_money.
   // Entry is approximated by current Bid/Ask; direction is inferred from SL side.
   double entry_buy  = MarketData_Ask();
   double entry_sell = MarketData_Bid();
   double loss_per_lot = 0.0;
   bool used_ocp = false;

   // Probe 1.0 lot to discover loss-per-lot via OrderCalcProfit
   double profit_buy = 0.0, profit_sell = 0.0;
   // For a BUY, SL is below entry → negative profit = loss
   if(OrderCalcProfit(ORDER_TYPE_BUY, g_symbol, 1.0, entry_buy, entry_buy - sl_distance, profit_buy))
     {
      loss_per_lot = MathAbs(profit_buy);
      used_ocp = true;
     }
   else if(OrderCalcProfit(ORDER_TYPE_SELL, g_symbol, 1.0, entry_sell, entry_sell + sl_distance, profit_sell))
     {
      loss_per_lot = MathAbs(profit_sell);
      used_ocp = true;
     }

   // Fallback: classic tick-value path
   if(!used_ocp || loss_per_lot <= 0.0)
     {
      if(g_tick_size <= 0 || g_tick_value <= 0)
        {
         Print("[V20][RISK] CalculateLots: OrderCalcProfit unavailable and invalid tick economics");
         return 0.0;
        }
      double sl_in_ticks = sl_distance / g_tick_size;
      loss_per_lot = sl_in_ticks * g_tick_value;
      Print("[V20][RISK] Using tick-value fallback | loss_per_lot=", DoubleToString(loss_per_lot, 2));
     }
   else
     {
      Print("[V20][RISK] OrderCalcProfit path | loss_per_lot=", DoubleToString(loss_per_lot, 2));
     }

   if(loss_per_lot <= 0.0)
     {
      Print("[V20][RISK] CalculateLots: non-positive loss-per-lot - rejecting");
      return 0.0;
     }

   double raw_lots = risk_money / loss_per_lot;
   // INVARIANT: never round UP past monetary risk budget (MathRound could exceed)
   double lots = MathFloor(raw_lots / step + 1e-12) * step;
   lots = MathMin(lots, InpMaxLotSize);
   lots = MathMin(lots, max_lot);
   lots = NormalizeDouble(lots, 2);

   if(lots < min_lot - 1e-12)
     {
      // Critical invariant: never force min lot if it exceeds risk budget
      double risk_at_min = min_lot * loss_per_lot;
      double risk_at_min_pct = (risk_at_min / equity) * 100.0;
      Print("[V20][RISK CHECK] equity=", DoubleToString(equity, 2),
            " | risk_percent=", DoubleToString(InpRiskPercent * risk_multiplier, 2),
            " | allowed_risk_money=", DoubleToString(risk_money, 2),
            " | loss_per_lot=", DoubleToString(loss_per_lot, 2),
            " | broker_min_lot=", DoubleToString(min_lot, 2),
            " | minimum_lot_risk=", DoubleToString(risk_at_min, 2),
            " (", DoubleToString(risk_at_min_pct, 2), "%) | result=REJECT");
      return 0.0;
     }

   // Final monetary revalidation after step normalization
   double risk_at_lots = lots * loss_per_lot;
   if(risk_at_lots > risk_money * 1.001)
     {
      // Step down one volume step if possible
      lots = NormalizeDouble(lots - step, 2);
      if(lots < min_lot - 1e-12)
        {
         Print("[V20][RISK] REJECT after normalize | lots risk=", DoubleToString(risk_at_lots, 2),
               " > budget=", DoubleToString(risk_money, 2));
         return 0.0;
        }
      risk_at_lots = lots * loss_per_lot;
      if(risk_at_lots > risk_money * 1.001)
        {
         Print("[V20][RISK] REJECT residual over-budget | ", DoubleToString(risk_at_lots, 2));
         return 0.0;
        }
     }

   Print("[V20][RISK] LOTS_OK | raw=", DoubleToString(raw_lots, 4),
         " | final=", DoubleToString(lots, 2),
         " | risk_at_lots=", DoubleToString(lots * loss_per_lot, 2),
         " | budget=", DoubleToString(risk_money, 2));
   return lots;
  }

#endif // V20_RISK_ENGINE_MQH
