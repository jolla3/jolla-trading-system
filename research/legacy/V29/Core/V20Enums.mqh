//+------------------------------------------------------------------+
//| V20Enums.mqh                                                      |
//| Core enumerations - Master Spec Part IX / Rulebook throughout      |
//| V20 (24): HTF bias + thesis state machine                          |
//| V20 (25) Phase 5C: ATR / trail / position / error taxonomy         |
//+------------------------------------------------------------------+
#ifndef V20_ENUMS_MQH
#define V20_ENUMS_MQH

enum ENUM_SIGNAL
  {
   SIGNAL_NONE = 0,
   SIGNAL_BUY  = 1,
   SIGNAL_SELL = 2
  };

enum ENUM_ENTRY_TYPE
  {
   ENTRY_BOS       = 0,
   ENTRY_SWEEP     = 1,
   ENTRY_NORMAL    = 2,
   ENTRY_MOMENTUM  = 3
  };

enum ENUM_MARKET_STATE
  {
   MARKET_NEUTRAL    = 0,
   MARKET_BULLISH    = 1,
   MARKET_BEARISH    = 2,
   MARKET_TRANSITION = 3
  };

enum ENUM_SWING_TYPE
  {
   SWING_HIGH = 0,
   SWING_LOW  = 1
  };

// Classification of a confirmed swing relative to the previous
// confirmed swing of the same type (Rulebook Sec 10).
enum ENUM_SWING_CLASS
  {
   SWING_CLASS_NONE = 0, // not enough history to classify
   SWING_CLASS_HH   = 1,
   SWING_CLASS_LH   = 2,
   SWING_CLASS_HL   = 3,
   SWING_CLASS_LL   = 4
  };

enum ENUM_TRAIL_DECISION
  {
   TRAIL_NO_CHANGE = 0,
   TRAIL_MOVE_STOP = 1,
   TRAIL_INVALID   = 2
  };

// Required exit reasons - Rulebook Sec 87
enum ENUM_EXIT_REASON
  {
   EXIT_NONE               = 0,
   EXIT_SL                 = 1,
   EXIT_MARKET_FLIP        = 2,
   EXIT_QUICK_LOSS         = 3,
   EXIT_ACCOUNT_PROTECTION = 4,
   EXIT_MANUAL             = 5,
   EXIT_EMERGENCY          = 6,
   EXIT_SLIPPAGE           = 7,  // post-fill excess slip emergency close
   EXIT_TARGET             = 8   // V20(24): structural target hit
  };

// V20 (24): HTF directional bias from previous daily candle model
enum ENUM_HTF_BIAS
  {
   HTF_BIAS_NEUTRAL = 0,
   HTF_BIAS_LONG    = 1,
   HTF_BIAS_SHORT   = 2
  };

// V20 (24): trade thesis lifecycle
enum ENUM_THESIS_STATE
  {
   THESIS_NONE        = 0,
   THESIS_FORMING     = 1,
   THESIS_ARMED       = 2,
   THESIS_CONFIRMED   = 3, // LTF confirmation seen pre-entry
   THESIS_VALID       = 4, // position open, thesis still valid
   THESIS_INVALIDATED = 5,
   THESIS_COMPLETED   = 6  // target / expected path completed
  };

// Phase 5C: production ATR contract state (transition-logged)
enum ENUM_ATR_STATE
  {
   ATR_ST_UNKNOWN  = 0,
   ATR_ST_OK       = 1,
   ATR_ST_FALLBACK = 2,
   ATR_ST_INVALID  = 3
  };

// Phase 5C: why the position is currently alive
enum ENUM_POSITION_STAGE
  {
   POS_FLAT                = 0,
   POS_ENTERED             = 1,
   POS_INITIAL_PROTECTION  = 2,
   POS_EARLY_DEVELOPMENT   = 3,
   POS_PROGRESSING         = 4,
   POS_THESIS_CONFIRMING   = 5,
   POS_PROTECTED           = 6,
   POS_MATURE              = 7,
   POS_ADVERSE             = 8,
   POS_THESIS_INVALIDATED  = 9,
   POS_EXITING             = 10
  };

// Phase 5C: trail forensic class (ineligible ≠ blocked ≠ failed modify)
enum ENUM_TRAIL_CLASS
  {
   TRAIL_CLASS_NONE                   = 0,
   TRAIL_NOT_ELIGIBLE                 = 1,
   TRAIL_ELIGIBLE_BUT_BLOCKED         = 2,
   TRAIL_CANDIDATE_NOT_IMPROVING      = 3,
   TRAIL_MODIFICATION_FAILED          = 4,
   TRAIL_MODIFIED                     = 5
  };

// Phase 5C: error taxonomy
enum ENUM_ERROR_CLASS
  {
   ERR_CLASS_NONE      = 0,
   ERR_CLASS_DATA      = 1,
   ERR_CLASS_CONFIG    = 2,
   ERR_CLASS_BROKER    = 3,
   ERR_CLASS_EXECUTION = 4,
   ERR_CLASS_STRATEGY  = 5,
   ERR_CLASS_RISK      = 6,
   ERR_CLASS_POS_MGMT  = 7
  };

#endif // V20_ENUMS_MQH
