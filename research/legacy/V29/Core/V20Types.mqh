//+------------------------------------------------------------------+
//| V20Types.mqh                                                       |
//| Core data structures - Master Spec Sec 56-58                       |
//| Revised per V20_IMPLEMENTATION_AUDIT.md (P0/P1 correctness pass)    |
//| Phase 5C: explicit TradeThesis + position stage                    |
//+------------------------------------------------------------------+
#ifndef V20_TYPES_MQH
#define V20_TYPES_MQH

#include "V20Enums.mqh"

//--- A single confirmed swing point (Rulebook Sec 9)
struct SwingPoint
  {
   long              id;
   ENUM_SWING_TYPE   swing_type;
   double            price;
   datetime          candle_time;
   datetime          confirmation_time;
   int               bar_index_at_confirm; // informational only, never a persistent identity (Audit #55)
   ENUM_SWING_CLASS  swing_class;
  };

//--- A confirmed Break of Structure event (Rulebook Sec 13-17)
struct BOSEventData
  {
   long     id;
   int      direction;
   double   broken_level;
   double   break_price;
   long     broken_swing_id;   // Audit #7: exact swing identity broken - prevents re-fire
   datetime candle_time;
   datetime confirmation_time;
   double   atr;
   double   body_size;
   double   buffer_distance;
   double   break_distance;
   bool     displacement_ok;
  };

//--- A liquidity sweep setup event (Rulebook Sec 18-22)
struct SweepEventData
  {
   long     id;
   int      direction;
   double   liquidity_level;
   long     liquidity_swing_id;
   datetime candle_time;
   datetime confirmation_time;
   datetime expiry_time;
   bool     consumed;
   bool     valid;
   // Phase 5C: sweep contribution to thesis (not an automatic entry)
   double   pierce_extreme;
   bool     close_reclaim;
   string   liquidity_source;
  };

//--- Persistent structural memory (Rulebook Sec 12; Audit #1/#2 fix:
//    bounded chronological history instead of only last+prev).
#define V20_SWING_HISTORY_MAX 200

struct StructureMemory
  {
   SwingPoint       swing_highs[V20_SWING_HISTORY_MAX];
   int              swing_high_count;
   SwingPoint       swing_lows[V20_SWING_HISTORY_MAX];
   int              swing_low_count;

   ENUM_MARKET_STATE state;
   ENUM_MARKET_STATE prev_state;

   long             next_swing_id;
   long             next_bos_id;
   long             next_sweep_id;
   long             next_signal_id;

   // Audit #6/#14: BOS state tracked per direction, not one shared slot.
   bool             has_last_bullish_bos;
   BOSEventData     last_bullish_bos;
   bool             has_last_bearish_bos;
   BOSEventData     last_bearish_bos;

   // Audit #8: minimal sweep persistence (single pending slot per
   // direction is sufficient since only the most recent sweep per
   // direction is ever actionable before it expires).
   bool             has_pending_bull_sweep;
   SweepEventData   pending_bull_sweep;
   bool             has_pending_bear_sweep;
   SweepEventData   pending_bear_sweep;
  };

//--- Phase 5C: explicit entry thesis (WHY BUY / WHY SELL)
// Live fields only — never store future MFE/MAE/outcome.
struct TradeThesis
  {
   string   strategy;
   int      direction;
   long     event_id;
   string   entry_reason;
   string   liquidity_source;
   double   liquidity_level;
   string   htf_context;
   string   structure_event;
   bool     displacement;
   bool     fvg;
   bool     ob;
   bool     rejection;
   string   zone;
   string   expected_leg;
   double   target_reference;
   double   invalidation_reference;
   double   initial_R;
   string   why_market;
   string   why_direction;
   string   why_level;
   string   why_now;
   string   what_invalidates;
   string   completeness;      // COMPLETE / INCOMPLETE:<missing>
   bool     vehicle_structural;
   // Phase 5E thesis progression (pre-entry)
   string   progression_state; // CONTEXT_ONLY…GEOMETRY_VALIDATED…READY_FOR_GATES/REJECTED
   bool     geometry_valid;
   bool     ready_for_gates;
   string   geometry_reason;
   datetime setup_created_time;
   int      setup_age_bars;
  };

//--- Live V20 position state (Rulebook Sec 34-46, Master Spec Sec 57)
struct PositionState
  {
   bool     is_open;
   ulong    ticket;
   string   symbol;
   int      direction;
   double   entry_price;
   double   initial_sl;
   double   current_sl;
   double   initial_risk_distance;
   double   initial_risk_money;     // Audit #38: monetary risk at entry
   datetime open_time;

   double   protected_anchor_price;
   bool     has_anchor;
   long     protected_anchor_swing_id;
   // Forensic only (not used in trading decisions): ENTRY_EST|SWING|BOS|SWEEP|SMC|OTHER|UNAVAILABLE
   string   anchor_source;
   datetime anchor_bar_time;        // swing/event candle time if known; else 0

   bool     breakeven_done;         // set ONLY after broker confirms (Audit #46)

   long     entry_signal_id;
   ENUM_ENTRY_TYPE entry_setup_type;

   // Audit #37: entry structural forensics
   long     entry_reference_swing_id;
   double   entry_reference_price;
   long     entry_bos_id;
   long     entry_sweep_id;
   double   entry_atr;
   ENUM_MARKET_STATE entry_market_state;

   int      thesis_score;
   int      thesis_state;            // legacy 0=VALID 1=WEAKENING 2=INVALIDATED
   string   thesis_detail;
   bool     metadata_reconstructed;  // true if recovered from broker only (Audit #13) - fields above may be UNKNOWN

   //--- V20 (24): explicit structural thesis
   ENUM_THESIS_STATE thesis_lifecycle;
   ENUM_HTF_BIAS     htf_bias;
   string            htf_bias_reason;
   double            htf_level_high;
   double            htf_level_low;
   double            htf_level_mid;
   double            invalidation_level;
   double            target_1;
   double            target_2;
   string            expected_next_leg;
   string            trigger_event;
   bool              post_entry_confirmed;
   datetime          post_entry_confirm_time;
   long              post_entry_swing_id;

   //--- Phase 5C
   TradeThesis           thesis;
   ENUM_POSITION_STAGE   stage;
   ENUM_TRAIL_CLASS      trail_class;
   string                trail_block_reason;
  };

//--- One completed trade record for the Trade Journal (Rulebook Sec 86)
struct TradeRecord
  {
   long             signal_id;
   ENUM_ENTRY_TYPE  setup_type;
   int              direction;
   string           symbol;
   ENUM_TIMEFRAMES  timeframe;

   datetime         entry_time;
   double           entry_price;
   double           volume;
   double           initial_sl;
   double           initial_risk_distance;
   double           initial_risk_money;
   ENUM_MARKET_STATE market_state_at_entry;

   // Audit #37 forensics
   long             entry_reference_swing_id;
   double           entry_reference_price;
   long             entry_bos_id;
   long             entry_sweep_id;
   double           entry_atr;
   bool             metadata_reconstructed;

   datetime         exit_time;
   double           exit_price;
   ENUM_EXIT_REASON exit_reason;

   double           gross_pnl;
   double           net_pnl;
   double           r_multiple;       // price-based R
   double           realized_net_r;   // Audit #34: NetPnL / InitialRiskMoney
   int              duration_seconds;

   double           mfe_price;
   double           mae_price;
   double           mfe_r;            // Audit #14
   double           mae_r;
   double           max_trailing_protection;

   // STEP 3 execution telemetry (observability only)
   ulong            order_ticket;
   int              order_retcode;
   double           request_entry_price;   // OrderSend request price — NOT proof of fill
   double           result_price;          // res.price when provided by broker
   double           deal_in_price;         // DEAL_ENTRY_IN price when known
   ulong            deal_in_ticket;
   ulong            deal_out_ticket;
   double           deal_out_profit;
   double           deal_out_commission;
   double           deal_out_swap;
   double           risk_budget;           // equity * % * mult before OCP actual
   double           ocp_expected_loss;     // monetary risk used for sizing/governor
   double           tick_size_at_entry;
   double           tick_value_at_entry;
   double           point_at_entry;
  };

#endif // V20_TYPES_MQH
