//+------------------------------------------------------------------+
//| ExecutionEngine.mqh                                                  |
//| Owns: order construction, broker interaction, retry logic, result   |
//| validation. Rulebook Sec 82-83, Master Spec Sec 60-62.              |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #10, #11, #38, #39, #40.    |
//|                                                                        |
//| Fix #10/#11: OrderSend result-ticket is NEVER used as the position   |
//| ticket. The caller (EntryEngine) locates the actual broker position  |
//| via PositionManager_WaitForNewPosition() after submission.           |
//| Fix #38/#39: slippage guard - the actual fill price is compared      |
//| against the requested price; if slippage exceeds InpMaxSlippagePoints|
//| on a market order that did fill, the position is immediately closed  |
//| (Rulebook forbids accepting a materially different price silently).  |
//| Fix #40: order comment truncation guard (MQL5 limit 31 chars).       |
//+------------------------------------------------------------------+
#ifndef V20_EXECUTION_ENGINE_MQH
#define V20_EXECUTION_ENGINE_MQH

double g_last_fill_slippage_points = 0;
bool   g_last_fill_slippage_excess = false;

// STEP 3: last OrderSend telemetry (request vs result — not invented)
double g_exec_last_request_price = 0;
double g_exec_last_result_price  = 0;
double g_exec_last_sl            = 0;
double g_exec_last_volume        = 0;
ulong  g_exec_last_order         = 0;
int    g_exec_last_retcode       = 0;
bool   g_exec_last_sl_changed    = false;

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"

#include "../Market/MarketData.mqh"
#include "../Risk/RiskEngine.mqh"
#include "../Filters/SpreadFilter.mqh"
#include "../Diagnostics/Logger.mqh"

bool ExecutionEngine_IsRetryable(const int retcode)
  {
   return (retcode == TRADE_RETCODE_REQUOTE ||
           retcode == TRADE_RETCODE_TIMEOUT ||
           retcode == TRADE_RETCODE_PRICE_OFF);
  }

bool ExecutionEngine_Preflight()
  {
   if(!InpTradingEnabled)
     { Log_Failure(__FUNCTION__, g_symbol, "Preflight", 0, "V20 trading disabled"); return false; }
   if(!MarketData_TradingAllowed())
     { Log_Failure(__FUNCTION__, g_symbol, "Preflight", 0, "Trading not allowed"); return false; }
   if(!SpreadFilter_OK())
     { Log_Failure(__FUNCTION__, g_symbol, "Preflight", 0, "Spread too wide"); return false; }
   return true;
  }

//+------------------------------------------------------------------+
//| Submit a new market entry. Returns the broker-reported order       |
//| ticket on success (for logging only - NOT used as position ticket) |
//| or 0 on failure.                                                    |
//+------------------------------------------------------------------+
ulong ExecutionEngine_SubmitEntry(const int direction, double sl, const double volume, const string comment)
  {
   if(!ExecutionEngine_Preflight()) return 0;

   // Audit #40: truncate comment to 31 chars (MQL5 broker limit)
   string safe_comment = StringSubstr(comment, 0, 31);

   MqlTradeRequest req; MqlTradeResult res;

   for(int attempt = 1; attempt <= InpOrderMaxRetries; attempt++)
     {
      double price = (direction == SIGNAL_BUY) ? MarketData_Ask() : MarketData_Bid();

      // Final-SL-first: SL was finalized and sized in EntryEngine. Re-validate only.
      // If broker min-distance would push SL outward here, DO NOT send with a
      // different SL without re-sizing (would break monetary risk invariant).
      double sl_before_exec_validation = sl;
      double validated_sl = sl;
      double trigger_price = (direction == SIGNAL_BUY) ? MarketData_Bid() : MarketData_Ask();
      if(!RiskEngine_ValidateSL(direction, trigger_price, validated_sl))
        {
         Log_Failure(__FUNCTION__, g_symbol, "SL revalidation attempt " + IntegerToString(attempt),
                     0, "SL invalid at current price - aborting");
         g_exec_last_retcode = 0;
         g_exec_last_sl_changed = false;
         return 0;
        }
      if(MathAbs(validated_sl - sl) > g_point * 0.5)
        {
         // STEP 3 Final-SL-first enforcement: refuse OrderSend with mutated SL
         // TELEMETRY ONLY — decision logic unchanged
         double bid_fsf = MarketData_Bid();
         double ask_fsf = MarketData_Ask();
         long   stops_pts_fsf  = (long)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_STOPS_LEVEL);
         long   freeze_pts_fsf = (long)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_FREEZE_LEVEL);
         double stops_px_fsf   = MarketData_StopsLevelPrice();
         double freeze_px_fsf  = MarketData_FreezeLevelPrice();
         double tick_sz_fsf    = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_SIZE);
         Print("[V20][EXEC][FINAL_SL_FIRST_REJECT] symbol=", g_symbol,
               " | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
               " | original_sized_sl=", DoubleToString(sl_before_exec_validation, g_digits),
               " | final_validated_sl=", DoubleToString(validated_sl, g_digits),
               " | difference=", DoubleToString(MathAbs(validated_sl - sl_before_exec_validation), g_digits),
               " | g_point=", DoubleToString(g_point, g_digits),
               " | threshold=", DoubleToString(g_point * 0.5, g_digits),
               " | bid=", DoubleToString(bid_fsf, g_digits),
               " | ask=", DoubleToString(ask_fsf, g_digits),
               " | stops_level_pts=", stops_pts_fsf,
               " | freeze_level_pts=", freeze_pts_fsf,
               " | stops_level_price=", DoubleToString(stops_px_fsf, g_digits),
               " | freeze_level_price=", DoubleToString(freeze_px_fsf, g_digits),
               " | tick_size=", DoubleToString(tick_sz_fsf, g_digits));
         Print("[V20][EXEC] REJECT FINAL_SL_FIRST | sized_SL=", DoubleToString(sl, g_digits),
               " | would_become=", DoubleToString(validated_sl, g_digits),
               " | market moved / broker min-distance — re-size required (no silent send)");
         g_exec_last_sl_changed = true;
         g_exec_last_request_price = price;
         g_exec_last_result_price = 0;
         g_exec_last_sl = validated_sl;
         g_exec_last_volume = volume;
         g_exec_last_order = 0;
         g_exec_last_retcode = -1;
         return 0;
        }
      g_exec_last_sl_changed = false;

      ZeroMemory(req); ZeroMemory(res);
      req.action       = TRADE_ACTION_DEAL;
      req.symbol       = g_symbol;
      req.volume       = volume;
      req.magic        = InpMagicNumber;
      req.deviation    = InpMaxSlippagePoints;
      req.type_filling = MarketData_GetFilling();
      req.type         = (direction == SIGNAL_BUY) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      req.price        = price;
      req.sl           = validated_sl;
      req.comment      = safe_comment;

      // TELEMETRY ONLY: entry request geometry snapshot immediately before OrderSend
      {
       double bid_geo   = MarketData_Bid();
       double ask_geo   = MarketData_Ask();
       double ref_geo   = (direction == SIGNAL_BUY) ? bid_geo : ask_geo;
       long   stops_pts = (long)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_STOPS_LEVEL);
       long   freeze_pts= (long)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_FREEZE_LEVEL);
       double stops_px  = MarketData_StopsLevelPrice();
       double freeze_px = MarketData_FreezeLevelPrice();
       double min_dist  = MathMax(stops_px, freeze_px);
       double tick_sz   = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_SIZE);
       double sl_dist   = MathAbs(ref_geo - req.sl);
       double tick_rem  = 0.0;
       bool   tick_ok   = true;
       if(tick_sz > 0.0)
         {
          tick_rem = MathMod(MathAbs(req.sl) + tick_sz * 0.5, tick_sz);
          // remainder relative to grid: distance to nearest lower multiple
          double grid_pos = MathRound(req.sl / tick_sz) * tick_sz;
          tick_rem = MathAbs(req.sl - grid_pos);
          tick_ok  = (tick_rem <= tick_sz * 1e-6 + 1e-12);
         }
       Print("[V20][EXEC][ENTRY_REQUEST_GEOMETRY] symbol=", g_symbol,
             " | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
             " | order_type=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
             " | req_price=", DoubleToString(req.price, g_digits),
             " | bid=", DoubleToString(bid_geo, g_digits),
             " | ask=", DoubleToString(ask_geo, g_digits),
             " | sl_before_exec_validation=", DoubleToString(sl_before_exec_validation, g_digits),
             " | sl_after_exec_validation=", DoubleToString(validated_sl, g_digits),
             " | request_sl=", DoubleToString(req.sl, g_digits),
             " | volume=", DoubleToString(req.volume, 2),
             " | point=", DoubleToString(g_point, g_digits),
             " | digits=", g_digits,
             " | tick_size=", DoubleToString(tick_sz, g_digits),
             " | tick_grid_remainder=", DoubleToString(tick_rem, 10),
             " | tick_aligned=", (tick_ok ? "Y" : "N"),
             " | stops_level_pts=", stops_pts,
             " | freeze_level_pts=", freeze_pts,
             " | stops_level_price=", DoubleToString(stops_px, g_digits),
             " | freeze_level_price=", DoubleToString(freeze_px, g_digits),
             " | effective_min_distance=", DoubleToString(min_dist, g_digits),
             " | reference_price=", DoubleToString(ref_geo, g_digits),
             " | sl_distance=", DoubleToString(sl_dist, g_digits));
      }

      bool ok = OrderSend(req, res);
      int retcode = (int)res.retcode;

      // STEP 3 ORDER telemetry — request price is NOT proof of fill
      g_exec_last_request_price = price;
      g_exec_last_result_price  = (res.price > 0 ? res.price : 0.0);
      g_exec_last_sl            = validated_sl;
      g_exec_last_volume        = volume;
      g_exec_last_order         = res.order;
      g_exec_last_retcode       = retcode;

      if(ok && (retcode == TRADE_RETCODE_DONE || retcode == TRADE_RETCODE_PLACED))
        {
         Print("[V20][EXEC] Order accepted | ", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
               " | order=", res.order,
               " | retcode=", retcode,
               " | request_price=", DoubleToString(price, g_digits),
               " | result_price=", (res.price > 0 ? DoubleToString(res.price, g_digits) : "n/a"),
               " | SL=", DoubleToString(validated_sl, g_digits),
               " | vol=", DoubleToString(volume, 2),
               (attempt > 1 ? " [retry " + IntegerToString(attempt) + "]" : ""));
         Print("[V20][EXEC][ORDER] ticket=", res.order,
               " | retcode=", retcode,
               " | request_price=", DoubleToString(price, g_digits),
               " | res.price=", DoubleToString(res.price, g_digits),
               " | requested_SL=", DoubleToString(validated_sl, g_digits),
               " | requested_vol=", DoubleToString(volume, 2));

         // Audit #38/#39 + FIX 2A: post-fill slippage classification.
         // Market orders can fill outside req.deviation if the broker ignores it.
         // Excess flag uses ADVERSE slippage only (favorable fills must not close).
         // Absolute slip retained in telemetry for forensic analysis.
         if(res.price > 0)
           {
            double price_delta       = res.price - price;
            double abs_slip_pts      = MathAbs(price_delta) / g_point;
            double adverse_slip_pts  = 0.0;
            if(direction == SIGNAL_BUY)
              {
               // BUY: adverse only when fill is higher than requested
               if(price_delta > 0.0)
                  adverse_slip_pts = price_delta / g_point;
              }
            else
              {
               // SELL: adverse only when fill is lower than requested
               if(price_delta < 0.0)
                  adverse_slip_pts = (-price_delta) / g_point;
              }

            if(adverse_slip_pts > InpMaxSlippagePoints)
              {
               // POST-FILL measurement only — market order already executed.
               // Policy: emergency close after journal/position registration (EntryEngine).
               g_last_fill_slippage_points = adverse_slip_pts;
               g_last_fill_slippage_excess = true;
               Print("[V20][EXEC] SLIPPAGE_EXCESS_POSTFILL | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
                     " | requested=", DoubleToString(price, g_digits),
                     " | fill=", DoubleToString(res.price, g_digits),
                     " | abs_slip_pts=", DoubleToString(abs_slip_pts, 1),
                     " | adverse_slip_pts=", DoubleToString(adverse_slip_pts, 1),
                     " | limit=", InpMaxSlippagePoints,
                     " | excess=true",
                     " | mode=MARKET_DEAL",
                     " | policy=", (InpRejectOnExcessSlippage ? "POSTFILL_EMERGENCY_CLOSE" : "WARN_ONLY"));
              }
            else
              {
               g_last_fill_slippage_points = abs_slip_pts;
               g_last_fill_slippage_excess = false;
               // Log large favorable (or small adverse) fills for forensics without setting excess
               if(abs_slip_pts > InpMaxSlippagePoints)
                 {
                  Print("[V20][EXEC] SLIPPAGE_FAVORABLE_OR_WITHIN | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
                        " | requested=", DoubleToString(price, g_digits),
                        " | fill=", DoubleToString(res.price, g_digits),
                        " | abs_slip_pts=", DoubleToString(abs_slip_pts, 1),
                        " | adverse_slip_pts=", DoubleToString(adverse_slip_pts, 1),
                        " | limit=", InpMaxSlippagePoints,
                        " | excess=false");
                 }
              }
           }
         return res.order;
        }

      Log_Failure(__FUNCTION__, g_symbol,
                  "OrderSend attempt " + IntegerToString(attempt) + "/" + IntegerToString(InpOrderMaxRetries),
                  retcode, res.comment);

      // TELEMETRY ONLY: full geometry on entry INVALID_STOPS (10016) — no behavior change
      if(retcode == 10016 || retcode == TRADE_RETCODE_INVALID_STOPS)
        {
         double bid_is   = MarketData_Bid();
         double ask_is   = MarketData_Ask();
         double ref_is   = (direction == SIGNAL_BUY) ? bid_is : ask_is;
         long   stops_pts = (long)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_STOPS_LEVEL);
         long   freeze_pts= (long)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_FREEZE_LEVEL);
         double stops_px  = MarketData_StopsLevelPrice();
         double freeze_px = MarketData_FreezeLevelPrice();
         double min_dist  = MathMax(stops_px, freeze_px);
         double tick_sz   = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_SIZE);
         double sl_dist   = MathAbs(ref_is - req.sl);
         double tick_rem  = 0.0;
         bool   tick_ok   = true;
         if(tick_sz > 0.0)
           {
            double grid_pos = MathRound(req.sl / tick_sz) * tick_sz;
            tick_rem = MathAbs(req.sl - grid_pos);
            tick_ok  = (tick_rem <= tick_sz * 1e-6 + 1e-12);
           }
         Print("[V20][EXEC][ENTRY_INVALID_STOPS] symbol=", g_symbol,
               " | dir=", (direction == SIGNAL_BUY ? "BUY" : "SELL"),
               " | retcode=", retcode,
               " | description=", res.comment,
               " | last_error=", GetLastError(),
               " | request_price=", DoubleToString(req.price, g_digits),
               " | request_sl=", DoubleToString(req.sl, g_digits),
               " | sl_before_exec_validation=", DoubleToString(sl_before_exec_validation, g_digits),
               " | sl_after_exec_validation=", DoubleToString(validated_sl, g_digits),
               " | bid=", DoubleToString(bid_is, g_digits),
               " | ask=", DoubleToString(ask_is, g_digits),
               " | volume=", DoubleToString(req.volume, 2),
               " | stops_level_pts=", stops_pts,
               " | freeze_level_pts=", freeze_pts,
               " | stops_level_price=", DoubleToString(stops_px, g_digits),
               " | freeze_level_price=", DoubleToString(freeze_px, g_digits),
               " | effective_min_distance=", DoubleToString(min_dist, g_digits),
               " | reference_price=", DoubleToString(ref_is, g_digits),
               " | sl_distance=", DoubleToString(sl_dist, g_digits),
               " | tick_size=", DoubleToString(tick_sz, g_digits),
               " | tick_grid_remainder=", DoubleToString(tick_rem, 10),
               " | tick_aligned=", (tick_ok ? "Y" : "N"),
               " | point=", DoubleToString(g_point, g_digits),
               " | digits=", g_digits);
        }

      // Phase 3 P0: on TIMEOUT / ambiguous result, reconcile BEFORE any retry.
      // If a position already exists for this symbol+magic, adopt it - do not send another order.
      if(retcode == TRADE_RETCODE_TIMEOUT || retcode == TRADE_RETCODE_PRICE_OFF ||
         retcode == TRADE_RETCODE_REQUOTE)
        {
         // Brief pause then scan broker for an existing V20 position
         Sleep(200);
         ulong existing = 0;
         int total = PositionsTotal();
         for(int i = 0; i < total; i++)
           {
            ulong t = PositionGetTicket(i);
            if(t == 0) continue;
            if(PositionGetString(POSITION_SYMBOL) != g_symbol) continue;
            if((ulong)PositionGetInteger(POSITION_MAGIC) != InpMagicNumber) continue;
            existing = t;
            break;
           }
         if(existing != 0)
           {
            Print("[V20][EXEC] Ambiguous result but position already exists | ticket=", existing,
                  " | adopting - no retry");
            // Return 0 so caller uses PositionManager discovery; position already live.
            return 0;
           }
         Print("[V20][EXEC] Ambiguous result, no position found - safe to retry");
        }

      if(!ExecutionEngine_IsRetryable(retcode)) return 0;
      if(attempt < InpOrderMaxRetries) Sleep(InpOrderRetryDelayMs);
     }

   return 0;
  }

//+------------------------------------------------------------------+
//| Close a position at market (flip / quick-loss exits).              |
//+------------------------------------------------------------------+
bool ExecutionEngine_ClosePosition(const ulong ticket)
  {
   if(!PositionSelectByTicket(ticket)) return false;

   int    ptype  = (int)PositionGetInteger(POSITION_TYPE);
   double volume = PositionGetDouble(POSITION_VOLUME);

   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   req.action       = TRADE_ACTION_DEAL;
   req.symbol       = g_symbol;
   req.volume       = volume;
   req.magic        = InpMagicNumber;
   req.position     = ticket;
   req.deviation    = InpMaxSlippagePoints;
   req.type_filling = MarketData_GetFilling();
   req.type         = (ptype == POSITION_TYPE_BUY) ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
   req.price        = (ptype == POSITION_TYPE_BUY) ? MarketData_Bid() : MarketData_Ask();

   bool ok = (OrderSend(req, res) && (res.retcode == TRADE_RETCODE_DONE || res.retcode == TRADE_RETCODE_PLACED));
   if(!ok)
      Log_Failure(__FUNCTION__, g_symbol, "ClosePosition", res.retcode, res.comment,
                  "ticket=" + IntegerToString((long)ticket));
   return ok;
  }

#endif // V20_EXECUTION_ENGINE_MQH
