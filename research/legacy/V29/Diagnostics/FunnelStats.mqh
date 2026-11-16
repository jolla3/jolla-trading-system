//+------------------------------------------------------------------+
//| FunnelStats.mqh                                                     |
//| Funnel counters requested for Strategy Tester validation:           |
//| STRUCTURE EVENTS -> SIGNAL CANDIDATES -> REJECTED:<reason> ->       |
//| QUALIFIED SIGNALS -> ORDERS -> TRADES                                |
//| Phase 5C: DATA_UNAVAILABLE is not VOLATILITY.                       |
//+------------------------------------------------------------------+
#ifndef V20_FUNNEL_STATS_MQH
#define V20_FUNNEL_STATS_MQH

int g_stat_bos_events        = 0;
int g_stat_sweep_events      = 0;
int g_stat_candidates        = 0;
int g_stat_qualified         = 0;
int g_stat_orders_sent       = 0;
int g_stat_orders_accepted   = 0;
int g_stat_positions_opened  = 0;

int g_stat_rej_position_limit   = 0;
int g_stat_rej_trading_disabled = 0;
int g_stat_rej_account_protect  = 0;
int g_stat_rej_cooldown         = 0;
int g_stat_rej_session          = 0;
int g_stat_rej_spread           = 0;
int g_stat_rej_volatility       = 0;
int g_stat_rej_data_unavailable = 0;
int g_stat_rej_market_state     = 0;
int g_stat_rej_no_anchor        = 0;
int g_stat_rej_invalid_sl       = 0;
int g_stat_rej_stale_setup       = 0;
int g_stat_rej_risk             = 0;
int g_stat_rej_other            = 0;
int g_stat_rej_quality_floor    = 0;
int g_stat_rej_opportunity      = 0;
int g_stat_rej_poor_location    = 0;
int g_stat_rej_entry_lock       = 0;
int g_stat_rej_no_candidate     = 0;
int g_stat_rej_thesis_incomplete= 0;
int g_stat_slippage_closes      = 0;

void FunnelStats_PrintSummary()
  {
   Print("[V20][FUNNEL] ================ SUMMARY ================");
   Print("[V20][FUNNEL] BOS events               = ", g_stat_bos_events);
   Print("[V20][FUNNEL] Sweep events              = ", g_stat_sweep_events);
   Print("[V20][FUNNEL] Signal candidates         = ", g_stat_candidates);
   Print("[V20][FUNNEL]   REJECTED: POSITION_LIMIT   = ", g_stat_rej_position_limit);
   Print("[V20][FUNNEL]   REJECTED: TRADING_DISABLED = ", g_stat_rej_trading_disabled);
   Print("[V20][FUNNEL]   REJECTED: ACCOUNT_PROTECT  = ", g_stat_rej_account_protect);
   Print("[V20][FUNNEL]   REJECTED: COOLDOWN         = ", g_stat_rej_cooldown);
   Print("[V20][FUNNEL]   REJECTED: SESSION          = ", g_stat_rej_session);
   Print("[V20][FUNNEL]   REJECTED: SPREAD           = ", g_stat_rej_spread);
   Print("[V20][FUNNEL]   REJECTED: DATA_UNAVAILABLE = ", g_stat_rej_data_unavailable);
   Print("[V20][FUNNEL]   REJECTED: VOLATILITY       = ", g_stat_rej_volatility);
   Print("[V20][FUNNEL]   REJECTED: MARKET_STATE     = ", g_stat_rej_market_state);
   Print("[V20][FUNNEL]   REJECTED: NO_ANCHOR        = ", g_stat_rej_no_anchor);
   Print("[V20][FUNNEL]   REJECTED: INVALID_SL       = ", g_stat_rej_invalid_sl);
   Print("[V20][FUNNEL]   REJECTED: STALE_SETUP      = ", g_stat_rej_stale_setup);
   Print("[V20][FUNNEL]   REJECTED: RISK             = ", g_stat_rej_risk);
   Print("[V20][FUNNEL]   REJECTED: QUALITY_FLOOR   = ", g_stat_rej_quality_floor);
   Print("[V20][FUNNEL]   REJECTED: OPPORTUNITY     = ", g_stat_rej_opportunity);
   Print("[V20][FUNNEL]   REJECTED: POOR_LOCATION   = ", g_stat_rej_poor_location);
   Print("[V20][FUNNEL]   REJECTED: ENTRY_LOCK      = ", g_stat_rej_entry_lock);
   Print("[V20][FUNNEL]   REJECTED: NO_CANDIDATE    = ", g_stat_rej_no_candidate);
   Print("[V20][FUNNEL]   REJECTED: THESIS_INCOMPLETE= ", g_stat_rej_thesis_incomplete);
   Print("[V20][FUNNEL]   REJECTED: OTHER           = ", g_stat_rej_other);
   Print("[V20][FUNNEL] Slippage emergency closes  = ", g_stat_slippage_closes);
   Print("[V20][FUNNEL] Qualified signals         = ", g_stat_qualified);
   Print("[V20][FUNNEL] Orders sent               = ", g_stat_orders_sent);
   Print("[V20][FUNNEL] Orders accepted           = ", g_stat_orders_accepted);
   Print("[V20][FUNNEL] Positions opened          = ", g_stat_positions_opened);
   Print("[V20][FUNNEL] ==========================================");
  }

#endif // V20_FUNNEL_STATS_MQH
