//+------------------------------------------------------------------+
//| V20Constants.mqh                                                   |
//| Locked V20.0 baseline parameter VALUES - Rulebook Sec 102.          |
//| These are used purely as the default values for the configurable   |
//| inputs in Config/V20Config.mqh. Changing an input at runtime is    |
//| a controlled-research action (Rulebook Sec 92-95); these constants |
//| are the production baseline the Rulebook locked and must not be    |
//| silently altered here.                                             |
//+------------------------------------------------------------------+
#ifndef V20_CONSTANTS_MQH
#define V20_CONSTANTS_MQH

// --- Structure (Rulebook Sec 7)
#define V20_DEFAULT_SWING_LEFT_BARS          3
#define V20_DEFAULT_SWING_RIGHT_BARS         3

// --- BOS (Rulebook Sec 14-16)
#define V20_DEFAULT_BOS_BUFFER_ATR_MULT       0.05
#define V20_DEFAULT_EXPANSION_BODY_ATR        0.25
#define V20_DEFAULT_BOS_MIN_DISTANCE_ATR      0.10

// --- Sweep (Rulebook Sec 19-21)
#define V20_DEFAULT_SWEEP_BUFFER_ATR_MULT     0.05
#define V20_DEFAULT_SWEEP_MAX_SETUP_AGE_BARS  3

// --- Entry (Rulebook Sec 29)
#define V20_DEFAULT_ENTRY_AGE_LIMIT_BARS      1

// --- ATR / Stops (Rulebook Sec 36-37, 40-41)
#define V20_DEFAULT_ATR_PERIOD                14
#define V20_DEFAULT_INITIAL_SL_ATR_MULT        0.50
#define V20_DEFAULT_STRUCT_TRAIL_ATR_MULT       0.30

// --- Flip (Rulebook Sec 53-55)
#define V20_DEFAULT_FLIP_BUFFER_ATR_MULT       0.05

// --- Breakeven (Rulebook Sec 45)
#define V20_DEFAULT_BREAKEVEN_TRIGGER_R         1.00
#define V20_DEFAULT_BREAKEVEN_BUFFER_R          0.00

// --- Quick loss (Rulebook Sec 47)
#define V20_DEFAULT_QUICK_LOSS_TIME_SECONDS     30
#define V20_DEFAULT_QUICK_LOSS_THRESHOLD_R      0.20

// --- Risk (Rulebook Sec 60, 64-68)
#define V20_DEFAULT_RISK_PERCENT               0.50
#define V20_DEFAULT_DAILY_LOSS_LIMIT_PERCENT    2.00
#define V20_DEFAULT_MAX_DRAWDOWN_PERCENT        5.00
#define V20_DEFAULT_MAX_CONSECUTIVE_LOSSES      5
#define V20_DEFAULT_RISK_MULT_AFTER_2_LOSSES     0.50

// --- Cooldown (Rulebook Sec 68)
#define V20_DEFAULT_COOLDOWN_AFTER_1_LOSS_MIN    15
#define V20_DEFAULT_COOLDOWN_AFTER_2_LOSS_MIN    30
#define V20_DEFAULT_COOLDOWN_AFTER_3PLUS_LOSS_MIN 60

// --- Spread / Session (Rulebook Sec 69, 71)
#define V20_DEFAULT_MAX_SPREAD_POINTS            60.0
#define V20_DEFAULT_SESSION_START_HOUR            7
#define V20_DEFAULT_SESSION_END_HOUR              18

// --- Position model (Rulebook Sec 34)
#define V20_MAX_POSITIONS_PER_SYMBOL              1

#endif // V20_CONSTANTS_MQH
