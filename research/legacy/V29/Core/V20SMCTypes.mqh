//+------------------------------------------------------------------+
//| V20SMCTypes.mqh - SMC / price-action zone structures               |
//| Stage 1: liquidity lifecycle, FVG fill, OB metadata                |
//+------------------------------------------------------------------+
#ifndef V20_SMC_TYPES_MQH
#define V20_SMC_TYPES_MQH

enum ENUM_LIQ_STATE
  {
   LIQ_FORMED   = 0,
   LIQ_ACTIVE   = 1,
   LIQ_SWEPT    = 2,
   LIQ_CONSUMED = 3
  };

enum ENUM_LOCATION_CLASS
  {
   LOC_KNOWN_GOOD  = 0,
   LOC_ACCEPTABLE  = 1,
   LOC_UNKNOWN     = 2,
   LOC_KNOWN_BAD   = 3
  };

struct LiquidityLevel
  {
   long              id;
   double            price;
   bool              is_high;
   datetime          form_time;
   ENUM_LIQ_STATE    state;
   bool              swept;
   datetime          sweep_time;
   double            sweep_extreme;
   bool              close_back_inside;
   double            strength;
   bool              valid;
  };

struct FVGZone
  {
   long     id;
   int      direction;
   double   upper;
   double   lower;
   datetime created;
   datetime source_time;
   double   size;
   double   size_atr;
   bool     mitigated;
   bool     invalidated;
   bool     valid;
  };

struct OrderBlockZone
  {
   long     id;
   int      direction;
   double   upper;
   double   lower;
   datetime created;
   datetime source_bar_time;
   long     broken_swing_id;
   double   break_level;
   bool     mitigated;
   bool     invalidated;
   bool     valid;
   double   strength;
   double   impulse_body_pct;
  };

struct SupplyDemandZone
  {
   long     id;
   int      direction;
   double   upper;
   double   lower;
   datetime created;
   bool     mitigated;
   bool     invalidated;
   bool     valid;
   double   strength;
  };

struct SessionLiquiditySnapshot
  {
   bool     valid;
   double   asian_high;
   double   asian_low;
   double   london_high;
   double   london_low;
   double   ny_high;
   double   ny_low;
   datetime updated;
  };

struct SMCConfluence
  {
   bool   has_fvg;
   bool   has_ob;
   bool   has_sd;
   bool   has_bos_same_dir;
   bool   has_sweep_same_dir;
   bool   has_session_liq;
   int    score_bonus;
   string detail;
  };

#define V20_SMC_MAX_ZONES  12
#define V20_LIQ_MAX_LEVELS 24

#endif
