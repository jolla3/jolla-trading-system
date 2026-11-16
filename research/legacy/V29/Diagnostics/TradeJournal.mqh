//+------------------------------------------------------------------+
//| TradeJournal.mqh                                                     |
//| Rulebook Sec 86-88. Revised per V20_IMPLEMENTATION_AUDIT.md #14,     |
//| #32, #33, #34, #13.                                                   |
//+------------------------------------------------------------------+
#ifndef V20_TRADE_JOURNAL_MQH
#define V20_TRADE_JOURNAL_MQH

#include "../Core/V20Types.mqh"
#include "../Market/MarketData.mqh"

TradeRecord g_journal[];
TradeRecord g_current_trade;
bool        g_current_trade_active = false;
string      g_journal_filename = "";

void TradeJournal_Init(const string symbol)
  {
   ArrayFree(g_journal);
   g_current_trade_active = false;
   g_journal_filename = "V20_TradeJournal_" + symbol + ".csv";

   if(!FileIsExist(g_journal_filename))
     {
      int h = FileOpen(g_journal_filename, FILE_WRITE|FILE_CSV|FILE_ANSI, ',');
      if(h != INVALID_HANDLE)
        {
         FileWrite(h, "SignalID","SetupType","Direction","Symbol","EntryTime","EntryPrice","Volume",
                    "InitialSL","InitialRiskDistance","InitialRiskMoney","MarketStateAtEntry",
                    "EntryRefSwingID","EntryRefPrice","EntryBOSID","EntrySweepID","EntryATR","Reconstructed",
                    "ExitTime","ExitPrice","ExitReason","GrossPnL","NetPnL",
                    "PriceR","RealizedNetR","DurationSeconds","MFE","MAE","MFE_R","MAE_R","MaxTrailingProtectionR",
                    "OrderTicket","RequestPrice","ResultPrice","DealInPrice","DealInTicket",
                    "DealOutTicket","DealOutProfit","DealOutCommission","DealOutSwap",
                    "RiskBudget","OcpExpected","TickSize","TickValue","Point");
         FileClose(h);
        }
      else
         Print("[V20][ERROR] TradeJournal_Init | could not create journal file ", g_journal_filename);
     }
  }

//+------------------------------------------------------------------+
//| Open a new trade record. Forensic fields (Audit #37) are optional  |
//| with UNKNOWN-safe defaults so restart recovery can still open a     |
//| record without fabricating specific values (metadata_reconstructed  |
//| distinguishes a real entry from a recovered one everywhere it's     |
//| read).                                                               |
//+------------------------------------------------------------------+
void TradeJournal_OpenRecord(const long signal_id, const ENUM_ENTRY_TYPE setup_type, const int direction,
                              const double entry_price, const double volume, const double initial_sl,
                              const double initial_risk_distance, const ENUM_MARKET_STATE market_state,
                              const double initial_risk_money = 0.0,
                              const long entry_reference_swing_id = 0, const double entry_reference_price = 0.0,
                              const long entry_bos_id = 0, const long entry_sweep_id = 0, const double entry_atr = 0.0)
  {
   ZeroMemory(g_current_trade);
   g_current_trade.signal_id             = signal_id;
   g_current_trade.setup_type            = setup_type;
   g_current_trade.direction             = direction;
   g_current_trade.symbol                = g_symbol;
   g_current_trade.timeframe             = g_exec_tf;
   g_current_trade.entry_time            = TimeCurrent();
   g_current_trade.entry_price           = entry_price;
   g_current_trade.volume                = volume;
   g_current_trade.initial_sl            = initial_sl;
   g_current_trade.initial_risk_distance = initial_risk_distance;
   g_current_trade.initial_risk_money    = initial_risk_money;
   g_current_trade.market_state_at_entry = market_state;
   g_current_trade.entry_reference_swing_id = entry_reference_swing_id;
   g_current_trade.entry_reference_price = entry_reference_price;
   g_current_trade.entry_bos_id          = entry_bos_id;
   g_current_trade.entry_sweep_id        = entry_sweep_id;
   g_current_trade.entry_atr             = entry_atr;
   g_current_trade.metadata_reconstructed= false; // caller (PositionManager) flips this after the call if recovering
   // STEP 3 telemetry defaults (filled by EntryEngine after OrderSend when available)
   g_current_trade.order_ticket = 0;
   g_current_trade.order_retcode = 0;
   g_current_trade.request_entry_price = 0;
   g_current_trade.result_price = 0;
   g_current_trade.deal_in_price = 0;
   g_current_trade.deal_in_ticket = 0;
   g_current_trade.deal_out_ticket = 0;
   g_current_trade.deal_out_profit = 0;
   g_current_trade.deal_out_commission = 0;
   g_current_trade.deal_out_swap = 0;
   g_current_trade.risk_budget = initial_risk_money;
   g_current_trade.ocp_expected_loss = initial_risk_money;
   g_current_trade.tick_size_at_entry = 0;
   g_current_trade.tick_value_at_entry = 0;
   g_current_trade.point_at_entry = 0;
   g_current_trade.mfe_price             = entry_price;
   g_current_trade.mae_price             = entry_price;
   g_current_trade.max_trailing_protection = -1.0;
   g_current_trade_active = true;
  }

void TradeJournal_UpdateMFEMAE(const double current_price)
  {
   if(!g_current_trade_active) return;
   if(g_current_trade.direction == SIGNAL_BUY)
     {
      if(current_price > g_current_trade.mfe_price) g_current_trade.mfe_price = current_price;
      if(current_price < g_current_trade.mae_price) g_current_trade.mae_price = current_price;
     }
   else
     {
      if(current_price < g_current_trade.mfe_price) g_current_trade.mfe_price = current_price;
      if(current_price > g_current_trade.mae_price) g_current_trade.mae_price = current_price;
     }
  }

void TradeJournal_UpdateTrailProtection(const double new_sl, const int direction,
                                         const double entry_price, const double initial_risk_distance)
  {
   if(!g_current_trade_active) return;
   if(initial_risk_distance <= 0) return;

   double protection_r = (direction == SIGNAL_BUY)
                          ? (new_sl - entry_price) / initial_risk_distance
                          : (entry_price - new_sl) / initial_risk_distance;

   if(protection_r > g_current_trade.max_trailing_protection)
      g_current_trade.max_trailing_protection = protection_r;
  }

void TradeJournal_CloseRecord(const ENUM_EXIT_REASON exit_reason, const double exit_price,
                               const double gross_pnl, const double net_pnl,
                               const double deal_commission = 0.0,
                               const double deal_swap = 0.0,
                               const ulong deal_out_ticket = 0)
  {
   if(!g_current_trade_active)
     {
      Print("[V20][ERROR] TradeJournal_CloseRecord | no active trade record to close");
      return;
     }

   g_current_trade.exit_time     = TimeCurrent();
   g_current_trade.exit_price    = exit_price;
   g_current_trade.exit_reason   = exit_reason;
   g_current_trade.gross_pnl     = gross_pnl;
   g_current_trade.net_pnl       = net_pnl;
   g_current_trade.deal_out_commission = deal_commission;
   g_current_trade.deal_out_swap       = deal_swap;
   g_current_trade.deal_out_profit     = gross_pnl;
   g_current_trade.deal_out_ticket     = deal_out_ticket;
   g_current_trade.duration_seconds = (int)(g_current_trade.exit_time - g_current_trade.entry_time);

   if(g_current_trade.initial_risk_distance > 0)
     {
      double price_move = (g_current_trade.direction == SIGNAL_BUY)
                           ? (exit_price - g_current_trade.entry_price)
                           : (g_current_trade.entry_price - exit_price);
      g_current_trade.r_multiple = price_move / g_current_trade.initial_risk_distance;

      double mfe_dist = (g_current_trade.direction == SIGNAL_BUY)
                         ? (g_current_trade.mfe_price - g_current_trade.entry_price)
                         : (g_current_trade.entry_price - g_current_trade.mfe_price);
      double mae_dist = (g_current_trade.direction == SIGNAL_BUY)
                         ? (g_current_trade.mae_price - g_current_trade.entry_price)
                         : (g_current_trade.entry_price - g_current_trade.mae_price);
      g_current_trade.mfe_r = mfe_dist / g_current_trade.initial_risk_distance;
      g_current_trade.mae_r = mae_dist / g_current_trade.initial_risk_distance;
     }
   else
     {
      g_current_trade.r_multiple = 0.0;
      g_current_trade.mfe_r = 0.0;
      g_current_trade.mae_r = 0.0;
     }

   // Audit #34: realized R normalized by actual monetary risk, not just price.
   if(g_current_trade.initial_risk_money > 0)
      g_current_trade.realized_net_r = net_pnl / g_current_trade.initial_risk_money;
   else
      g_current_trade.realized_net_r = 0.0; // unknown (e.g. reconstructed-after-restart trade)

   int n = ArraySize(g_journal);
   ArrayResize(g_journal, n + 1);
   g_journal[n] = g_current_trade;

   int h = FileOpen(g_journal_filename, FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI, ',');
   if(h != INVALID_HANDLE)
     {
      FileSeek(h, 0, SEEK_END);
      FileWrite(h,
                g_current_trade.signal_id,
                EnumToString(g_current_trade.setup_type),
                (g_current_trade.direction == SIGNAL_BUY ? "BUY" : "SELL"),
                g_current_trade.symbol,
                TimeToString(g_current_trade.entry_time, TIME_DATE|TIME_SECONDS),
                DoubleToString(g_current_trade.entry_price, g_digits),
                DoubleToString(g_current_trade.volume, 2),
                DoubleToString(g_current_trade.initial_sl, g_digits),
                DoubleToString(g_current_trade.initial_risk_distance, g_digits),
                DoubleToString(g_current_trade.initial_risk_money, 2),
                EnumToString(g_current_trade.market_state_at_entry),
                g_current_trade.entry_reference_swing_id,
                DoubleToString(g_current_trade.entry_reference_price, g_digits),
                g_current_trade.entry_bos_id,
                g_current_trade.entry_sweep_id,
                DoubleToString(g_current_trade.entry_atr, g_digits),
                (g_current_trade.metadata_reconstructed ? "TRUE" : "FALSE"),
                TimeToString(g_current_trade.exit_time, TIME_DATE|TIME_SECONDS),
                DoubleToString(g_current_trade.exit_price, g_digits),
                EnumToString(g_current_trade.exit_reason),
                DoubleToString(g_current_trade.gross_pnl, 2),
                DoubleToString(g_current_trade.net_pnl, 2),
                DoubleToString(g_current_trade.r_multiple, 3),
                DoubleToString(g_current_trade.realized_net_r, 3),
                g_current_trade.duration_seconds,
                DoubleToString(g_current_trade.mfe_price, g_digits),
                DoubleToString(g_current_trade.mae_price, g_digits),
                DoubleToString(g_current_trade.mfe_r, 3),
                DoubleToString(g_current_trade.mae_r, 3),
                DoubleToString(g_current_trade.max_trailing_protection, 3),
                IntegerToString((long)g_current_trade.order_ticket),
                DoubleToString(g_current_trade.request_entry_price, g_digits),
                DoubleToString(g_current_trade.result_price, g_digits),
                DoubleToString(g_current_trade.deal_in_price, g_digits),
                IntegerToString((long)g_current_trade.deal_in_ticket),
                IntegerToString((long)g_current_trade.deal_out_ticket),
                DoubleToString(g_current_trade.deal_out_profit, 2),
                DoubleToString(g_current_trade.deal_out_commission, 2),
                DoubleToString(g_current_trade.deal_out_swap, 2),
                DoubleToString(g_current_trade.risk_budget, 2),
                DoubleToString(g_current_trade.ocp_expected_loss, 2),
                DoubleToString(g_current_trade.tick_size_at_entry, g_digits),
                DoubleToString(g_current_trade.tick_value_at_entry, 5),
                DoubleToString(g_current_trade.point_at_entry, g_digits));
      FileClose(h);
     }
   else
      Print("[V20][ERROR] TradeJournal_CloseRecord | could not open journal file for append");

   Print("[V20][EXIT] Trade closed | reason=", EnumToString(exit_reason),
         " | R=", DoubleToString(g_current_trade.r_multiple, 2),
         " | realizedR=", DoubleToString(g_current_trade.realized_net_r, 2),
         " | net=", DoubleToString(net_pnl, 2),
         " | profit=", DoubleToString(gross_pnl, 2),
         " | commission=", DoubleToString(deal_commission, 2),
         " | swap=", DoubleToString(deal_swap, 2),
         (g_current_trade.metadata_reconstructed ? " | [RECONSTRUCTED TRADE - entry metadata was a placeholder]" : ""));

   g_current_trade_active = false;
  }

#endif // V20_TRADE_JOURNAL_MQH
