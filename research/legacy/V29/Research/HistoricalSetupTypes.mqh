//+------------------------------------------------------------------+
//| HistoricalSetupTypes.mqh — Phase 5B modular setup reconstruction |
//| RESEARCH ONLY. EVENT ≠ TRADE. data ≤ T for setup fields.         |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_SETUP_TYPES_MQH
#define V20_HISTORICAL_SETUP_TYPES_MQH

#include "HistoricalEventTypes.mqh"

enum ENUM_HIST_ZONE_RELATION
  {
   HIST_ZONE_NEITHER = 0,
   HIST_ZONE_FVG_ONLY,
   HIST_ZONE_OB_ONLY,
   HIST_ZONE_OB_FVG_CONFLUENCE
  };

// FVG geometry knowable at creation time (3 closed candles ending at create_shift)
struct HistoricalFVGState
  {
   bool     present;
   long     fvg_id;
   int      direction;       // SIGNAL_BUY = bullish gap (up), SIGNAL_SELL = bearish
   datetime creation_time;
   int      create_shift;    // bar index of candle 3 (youngest of the 3)
   double   upper;
   double   lower;
   double   midpoint;
   double   size;
   double   size_atr;
   // Interaction with event T (only if create_shift >= event_shift — FVG already existed at T)
   bool     existed_at_event;
   double   dist_to_event_price;
   bool     price_inside_at_event;
  };

struct HistoricalOBState
  {
   bool     present;
   long     ob_id;
   int      direction;       // SIGNAL_BUY = bullish OB (demand), SIGNAL_SELL = supply
   datetime creation_time;
   int      create_shift;
   double   high;
   double   low;
   double   body_high;
   double   body_low;
   double   size_atr;
   bool     existed_at_event;
   double   dist_to_event_price;
   bool     price_inside_at_event;
  };

struct HistoricalRejectionState
  {
   bool     detected;          // at event bar T only (info ≤ T)
   bool     confirmed;         // requires bar T-1 (after T) — only set in outcome phase
   double   wick_size;
   double   body_size;
   double   wick_body_ratio;
   double   close_location;
   double   penetration;
   double   reclaim_distance;
   string   zone_source;       // FVG / OB / LEVEL / NONE
   string   detail;
  };

struct HistoricalFibState
  {
   bool     present;
   double   anchor_a;
   double   anchor_b;
   int      direction;       // up leg = bullish measurement
   double   r382, r500, r618, r705, r786;
   double   e1272, e1618;
   string   anchor_source;   // SWING_LEG / NONE
  };

// Modular setup: one research key ties everything
struct HistoricalSetup
  {
   string                  research_key;
   long                    setup_id;
   int                     event_shift;
   int                     lookback_bars;

   HistoricalMarketEvent   event;          // ≤ T
   HistoricalFVGState      fvg;            // ≤ T
   HistoricalOBState       ob;             // ≤ T
   HistoricalFibState      fib;            // ≤ T
   ENUM_HIST_ZONE_RELATION zone_relation;
   HistoricalRejectionState rejection;

   HistoricalOutcome       outcome;        // > T only
   bool                    outcome_valid;
  };

#endif
