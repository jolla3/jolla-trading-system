//+------------------------------------------------------------------+
//| HistoricalEventTypes.mqh — Phase 5/5A research types               |
//| EVENT DETECTION ≠ TRADE SIGNAL                                     |
//| Outcome fields NEVER used for event classification.                |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_EVENT_TYPES_MQH
#define V20_HISTORICAL_EVENT_TYPES_MQH

#include "../Core/V20Enums.mqh"

enum ENUM_HIST_EVENT_STATUS
  {
   HIST_EVENT_NONE = 0,
   HIST_EVENT_OK,
   HIST_EVENT_INSUFFICIENT_DATA,
   HIST_EVENT_UNCONFIRMED
  };

// Features knowable at event time T only
struct HistoricalMarketEvent
  {
   long              event_id;
   datetime          event_time;
   string            symbol;
   ENUM_TIMEFRAMES   timeframe;
   ENUM_HIST_EVENT_STATUS status;
   string            research_key;     // stable correlator id

   // Market context at T
   int               day_of_week;      // 0=Sun .. 6=Sat (TimeDayOfWeek)
   string            session_tag;      // ASIAN / LONDON / NY / OVERLAP / OTHER
   long              tick_volume;      // iVolume at T; 0 if unavailable
   double            atr;
   double            body;
   double            range;
   double            body_atr;
   double            range_atr;
   double            body_pct_range;
   double            close_loc;        // 0=low .. 1=high of bar T

   // HTF context (D1 closed history)
   bool              htf_valid;
   int               htf_bias;
   double            pdh;
   double            pdl;
   double            mid50;
   string            htf_reason;
   string            premium_discount; // DISCOUNT / PREMIUM / EQUILIBRIUM / UNKNOWN vs D1 mid

   // Liquidity / sweep at T
   bool              liquidity_sweep;
   int               sweep_direction;
   double            liquidity_level;
   string            liquidity_tag;
   double            pierce_depth;
   double            pierce_atr;

   // Structure / BOS (optional; filled when detectable without lookahead)
   bool              bos;
   int               bos_direction;
   double            bos_level;

   // Displacement flag (threshold research; multiple buckets analyzed offline)
   bool              displacement;
   string            disp_bucket;      // LT_0.5 / 0.5_1.0 / 1.0_1.5 / 1.5_2.0 / GT_2.0

   // Hypothetical entry reconstruction (still only info ≤ T)
   bool              has_hyp_entry;
   double            hyp_entry_price;  // close of T
   double            hyp_invalidation;
   double            hyp_event_r_dist; // |entry - inv|

   double            reference_price;
   double            invalidation_ref;
   double            close1;

   string            family;
   string            detail;
  };

// Future-only measurements (after T)
struct HistoricalOutcome
  {
   long              event_id;
   bool              valid;
   int               horizon_bars;
   double            mfe_price;
   double            mae_price;
   double            mfe_r;
   double            mae_r;
   int               bars_to_05r;
   int               bars_to_1r;
   int               bars_to_2r;
   int               bars_to_mfe;
   int               bars_to_invalidation;
   bool              hit_invalidation;
   bool              had_adverse_before_05r;
   string            path; // DIRECT_WIN / WIN_AFTER_AE / LOSS_AFTER_FAV / IMMEDIATE_FAIL / NO_RESOLUTION / MIXED
  };

#endif
