//+------------------------------------------------------------------+
//| V20Config.mqh                                                      |
//| All V20 input parameters. Include this exactly once, from V20.mq5, |
//| before any other module. Values default to the locked V20.0        |
//| baseline (Rulebook Sec 102); they are exposed as inputs only for    |
//| controlled research (Rulebook Sec 103) and must not be casually     |
//| re-optimized in production (Rulebook Sec 96).                      |
//+------------------------------------------------------------------+
#ifndef V20_CONFIG_MQH
#define V20_CONFIG_MQH

#include "../Core/V20Constants.mqh"

input group "=== GENERAL ==="
input ulong  InpMagicNumber          = 20260001;   // V20 magic number (position ownership, Rulebook Sec 84)
input bool   InpTradingEnabled       = true;       // Master enable/disable switch

input group "=== TIMEFRAME ROLES (Rulebook Sec 4) ==="
// ExecutionTimeframe and StructureTimeframe are both the chart timeframe
// per Rulebook Sec 4 baseline; kept as explicit named roles rather than
// silently reusing PERIOD_CURRENT everywhere, per Master Spec Sec 48.
input ENUM_TIMEFRAMES InpContextTimeframe = PERIOD_H4; // Secondary context TF (H4 soft filters)

//--- V20 (24): Daily HTF context (Model A) — primary directional framework
input group "=== HTF DAILY CONTEXT (V20.24) ==="
input bool   InpUseDailyHTFContext      = true;   // Require previous D1 H/L/50% bias for entries
input bool   InpUseDailyBreakoutBias    = false;  // Model B: close beyond PDH/PDL overrides location bias
input double InpDailyEquilibriumPct     = 0.10;   // Fraction of half-range around 50% = avoid zone
input bool   InpRequireHTFSweepEvent    = true;   // Prefer/require sweep of PDH (sell) or PDL (buy)
input bool   InpAllowNormalWithoutSweep = false;  // If false, NORMAL/MOMENTUM need HTF-aligned BOS/Sweep
input bool   InpUseStructuralTargets    = true;   // target_1=50%, target_2=PDL/PDH
input bool   InpEnableTargetExit        = false;  // Optional market exit at target_1 (off by default)
input bool   InpRequirePostEntryStruct  = true;   // Structural trail only after post-entry HL/LH

input group "=== STRUCTURE / SWINGS (Rulebook Sec 7-9) ==="
input int    InpSwingLeftBars        = V20_DEFAULT_SWING_LEFT_BARS;   // Swing confirmation bars (left/older side)
input int    InpSwingRightBars       = V20_DEFAULT_SWING_RIGHT_BARS;  // Swing confirmation bars (right/newer side)

input group "=== BOS (Rulebook Sec 13-17) ==="
input double InpBOSBufferATRMult     = V20_DEFAULT_BOS_BUFFER_ATR_MULT;    // BOS buffer, in ATR multiples
input double InpExpansionBodyATR     = V20_DEFAULT_EXPANSION_BODY_ATR;     // Min BOS candle body, in ATR multiples
input double InpBOSMinDistanceATR    = V20_DEFAULT_BOS_MIN_DISTANCE_ATR;   // Min distance from last BOS level, in ATR multiples

input group "=== LIQUIDITY SWEEP (Rulebook Sec 18-22) ==="
input double InpSweepBufferATRMult   = V20_DEFAULT_SWEEP_BUFFER_ATR_MULT;  // Sweep penetration buffer, in ATR multiples
input int    InpSweepMaxSetupAgeBars = V20_DEFAULT_SWEEP_MAX_SETUP_AGE_BARS; // Sweep validity window, closed candles

input group "=== ENTRY (Rulebook Sec 24-33) ==="
input bool   InpUseBOSEntry          = true;    // Enable BOS-based entries
input bool   InpUseSweepEntry        = true;    // Enable sweep-based entries
input int    InpEntryAgeLimitBars    = V20_DEFAULT_ENTRY_AGE_LIMIT_BARS; // Signal validity window, closed candles

input group "=== ATR / INITIAL STOP (Rulebook Sec 21, 35-38) ==="
input int    InpATRPeriod            = V20_DEFAULT_ATR_PERIOD;
input double InpInitialSLATRMult     = V20_DEFAULT_INITIAL_SL_ATR_MULT;   // Initial SL buffer beyond HL/LH, in ATR multiples
// TEST CONFIGURATION (not final strategy decision): min SL/ATR for NORMAL/MOMENTUM pure-ATR path only.
// Forensic: 0.50×ATR drove XAU M1 ~3.7–3.9 lots. Floor 1.00×ATR doubles distance → ~half lots for same $ risk.
input double InpMinPureATR_SL_ATR    = 1.00;  // TEST: min SL_distance/ATR for pure-ATR / ATR-fallback only

// ENTRY SL safety floor (sizing-time only — not trailing, not exec broker-min).
// POLICY CHOICE (not derived from trail-log 0.52/0.66 race samples):
// safe_min = broker_min * InpEntrySLSafetyMinMult
// Applied only when structural distance < safe_min; far SLs unchanged.
// Execution still validates against true broker min + Final-SL-first.
input group "=== ENTRY SL SAFETY FLOOR (sizing-time) ==="
input double InpEntrySLSafetyMinMult = 1.25;  // POLICY: safe_min = broker_min × this (≥1.0); 1.0 = off (broker min only)

input group "=== STRUCTURAL TRAILING (Rulebook Sec 39-46) ==="
input double InpStructTrailATRMult   = V20_DEFAULT_STRUCT_TRAIL_ATR_MULT; // Trail buffer beyond new HL/LH, in ATR multiples

input group "=== MARKET FLIP (Rulebook Sec 52-58) ==="
input double InpFlipBufferATRMult    = V20_DEFAULT_FLIP_BUFFER_ATR_MULT;  // Flip confirmation buffer, in ATR multiples

input group "=== BREAKEVEN (Rulebook Sec 45-46) ==="
input bool   InpBreakevenEnabled     = true;
input double InpBreakevenTriggerR    = V20_DEFAULT_BREAKEVEN_TRIGGER_R;   // Trigger, in R multiples
input double InpBreakevenBufferR     = V20_DEFAULT_BREAKEVEN_BUFFER_R;    // Buffer beyond entry, in R multiples

input group "=== QUICK LOSS PROTECTION (Rulebook Sec 47-48) ==="
input bool   InpQuickLossEnabled     = true;
input int    InpQuickLossTimeSeconds = V20_DEFAULT_QUICK_LOSS_TIME_SECONDS;
input double InpQuickLossThresholdR  = V20_DEFAULT_QUICK_LOSS_THRESHOLD_R; // in R multiples (negative territory)

input group "=== FIXED TP / PARTIAL CLOSE (Rulebook Sec 49-50) - OFF BY DEFAULT ==="
input bool   InpFixedTPEnabled       = false; // Rulebook Sec 49 - core V20 does not use a fixed TP
input bool   InpPartialCloseEnabled  = false; // Rulebook Sec 50 - core V20 does not use partial close

input group "=== RISK (Rulebook Sec 60-63) ==="
input double InpRiskPercent          = V20_DEFAULT_RISK_PERCENT;
input double InpMaxLotSize           = 5.0;   // Hard safety cap - Master Spec Sec 40 (value not locked in Rulebook; conservative default, must be reviewed per account)

input group "=== ACCOUNT RISK GOVERNOR (portfolio) ==="
input double InpAggregateRiskPercent   = 1.0;  // max open+reserved V20 risk % of equity (APPROVED)
input double InpSameSymbolRiskPercent  = 0.5;  // max same-symbol open+reserved % (APPROVED)
input int    InpReservationTTLSeconds  = 30;   // reservation expiry before reconcile release

input group "=== ACCOUNT PROTECTION (Rulebook Sec 64-68) ==="
input double InpDailyLossLimitPercent      = V20_DEFAULT_DAILY_LOSS_LIMIT_PERCENT;
input double InpMaxDrawdownPercent         = V20_DEFAULT_MAX_DRAWDOWN_PERCENT;
input int    InpMaxConsecutiveLosses       = V20_DEFAULT_MAX_CONSECUTIVE_LOSSES;
input double InpRiskMultAfter2Losses       = V20_DEFAULT_RISK_MULT_AFTER_2_LOSSES;
input int    InpCooldownAfter1LossMinutes  = V20_DEFAULT_COOLDOWN_AFTER_1_LOSS_MIN;
input int    InpCooldownAfter2LossMinutes  = V20_DEFAULT_COOLDOWN_AFTER_2_LOSS_MIN;
input int    InpCooldownAfter3PlusLossMin  = V20_DEFAULT_COOLDOWN_AFTER_3PLUS_LOSS_MIN;
// Explicit opt-in: one-shot clean baseline for CURRENT account only. Default OFF.
// After reset succeeds, set back to false for normal operation.
input bool   InpAccountProtectionResetState = false; // true = reset AP state once on Init (current account)

input group "=== SPREAD / SLIPPAGE (Rulebook Sec 69-70) ==="
input double InpMaxSpreadPoints      = V20_DEFAULT_MAX_SPREAD_POINTS;
input int    InpMaxSlippagePoints    = 30;  // execution deviation - value not explicitly locked, conservative legacy-consistent default

input group "=== INTELLIGENCE (quality competition) ==="
input int    InpMinQualityScore      = 75;   // best candidate must meet floor or NO TRADE
input bool   InpQualityRiskScale     = true; // medium quality → reduced risk multiplier
input double InpMediumQualityRiskMult = 0.50; // score floor..89 → half risk
input double InpMaxIndexLot           = 1.00; // hard cap for INDEX class (US100 etc.)
input bool   InpThesisExitEnabled     = true; // exit when thesis INVALIDATED (confirmed)
input int    InpMinLocationQuality    = 45;   // location gate (direction alone insufficient)
input double InpTrailMinImprovePoints = 2.0;  // min SL improvement in points before modify
input int    InpTrailMinIntervalMs    = 300;  // min ms between trail modify attempts
input bool   InpRejectOnExcessSlippage = true; // close if fill slip > max (deterministic)

input group "=== ENTRY TIMING ==="
input bool   InpRequireClosedCandleConfirmation = true; // final setup uses closed candle only

input group "=== SESSION (multi-window, broker server time) ==="
input bool   InpSessionEnabled       = true;
// Primary window (backward compatible)
input int    InpSessionStartHour     = V20_DEFAULT_SESSION_START_HOUR;
input int    InpSessionEndHour       = V20_DEFAULT_SESSION_END_HOUR;
// Optional additional windows (disabled when start==end==0)
input bool   InpSession2Enabled      = false;
input int    InpSession2StartHour    = 13; // e.g. New York
input int    InpSession2EndHour      = 20;
input bool   InpSession3Enabled      = false;
input int    InpSession3StartHour    = 0;  // e.g. Asian
input int    InpSession3EndHour      = 8;

input group "=== EXECUTION (Rulebook Sec 83, Master Spec Sec 61) ==="
input int    InpOrderMaxRetries      = 3;
input int    InpOrderRetryDelayMs    = 500;

input group "=== VISUALS ==="
input bool   InpShowArrows           = true;
input bool   InpShowSLLine           = true;
input color  InpBuyColor             = clrLime;
input color  InpSellColor            = clrRed;

input group "=== PHASE 5 RESEARCH (no trading) ==="
input bool   InpHistoricalResearchScan = false; // One-shot backfill on init — does NOT place trades
input bool   InpHistoricalResearchContinuous = true; // Process each new closed bar — does NOT place trades
input bool   InpShowHistoricalResearch = false; // Draw HIST_EVENT markers from research state
input int    InpHistScanBars           = 50;    // Closed bars to scan (shift 1..)
input int    InpHistOutcomeHorizon     = 20;    // Forward bars for MFE/MAE research only
input int    InpHistMaxEvents          = 15;    // Cap events logged/drawn per scan

input group "=== NORMAL SIGNAL (V20.4 behavior) ==="
input bool   InpUseNormalSignal      = true;   // Enable normal momentum/signal entries
input int    InpEMA_Period           = 50;
input int    InpMACD_Fast            = 12;
input int    InpMACD_Slow            = 26;
input int    InpMACD_Signal          = 9;
input int    InpRSI_Period           = 14;
input int    InpMinRSI_Buy           = 42;
input int    InpMaxRSI_Sell          = 58;
input double InpMinMomentum          = 150.0;
input bool   InpUseH4Filter          = true;
input int    InpAI_MinScore          = 50;
input double InpMinATR_Points        = 50.0;
input double InpMaxATR_Points        = 5000.0;
input double InpOverboughtRSI        = 75.0;
input double InpOversoldRSI          = 25.0;
input double InpMaxDistanceFromEMA_ATR = 3.0;

input group "=== TRAILING (V20.4 adaptive / hybrid) ==="
input int    InpTrailMethod          = 2;      // 0=pct, 1=ATR, 2=hybrid
input bool   InpUseAdaptivePercent   = true;
input double InpBaseTrailPercent     = 70.0;
input double InpMinTrailPercent      = 50.0;
input double InpMaxTrailPercent      = 85.0;
input double InpTrailATRMult         = 0.60;
input bool   InpTrailStartsInProfit  = true;   // trail only when position is profitable
// FIX 1 (frozen): Hybrid/%/ATR trailing activates only after meaningful R progress
input double InpTrailActivationR     = 0.35;   // min R (profit/initial_risk_distance) before Hybrid/%/ATR trail

// Diagnostic only — does NOT change trading decisions when true or false
input group "=== FORENSIC DIAGNOSTICS (no trading effect) ==="
input bool   InpForensicTrailLogging = false; // detailed ENTRY/ANCHOR/TRAIL/EXIT snapshots (default OFF)

input group "=== EXPERIMENTAL (Rulebook Sec 74-75) - MUST STAY FALSE IN CORE ==="
input bool   InpUseEMAFilter         = false;
input bool   InpUseMACDFilter        = false;
input bool   InpUseRSIFilter         = false;
input bool   InpUseAIScore           = false;
input bool   InpUseH4Override        = false;
input bool   InpUsePercentageTrail   = false;

#endif // V20_CONFIG_MQH
