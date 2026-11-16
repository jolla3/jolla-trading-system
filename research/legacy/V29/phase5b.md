# V20 Phase 5B — Historical Setup Reconstruction (status)

**Research only. Zero orders. Live entry/risk/execution/trailing not modified by this phase.**  
*(Separate surgical fix: MarketData_GetATR recovery — data path only, still requires atr>0.)*  
**COMPILATION NOT VERIFIED**

## Implemented modules

| File | Role |
|------|------|
| HistoricalEventTypes | Event <= T, outcome > T |
| HistoricalSetupTypes | Setup + FVG/OB/Fib/Rejection/zone relation |
| HistoricalZoneResearch | FVG 3-candle, OB, confluence, swing Fib |
| HistoricalRejectionResearch | DETECTED at T; CONFIRMED on T+1 bar (label only) |
| HistoricalOutcomeAnalyzer | MFE/MAE/paths |
| HistoricalEventAssembler | Scan + HIST_* + analytics |
| HistoricalEventVisual | V20HIST_ levels, FVG/OB rects, arrows |

## A-Z summary

| Topic | Status |
|--------|--------|
| A-C Data/setup lifecycle | Done (modular) |
| D-F Liquidity/structure/displacement | Done (slice-level) |
| G-I FVG/OB/confluence | Geometry at T; full multi-bar lifecycle partial |
| J-K Fib / PD | Swing-leg Fib + D1 PD proxy |
| L-M Volume / VP | Tick volume yes; VP not implemented |
| N Rejection | Detected at T; confirmed = next bar |
| O-P Hyp entry / Event_R vs Trade_R | Hyp=close(T); TRADE_R reserved |
| Q Outcome paths | Done |
| R-S Gold stats | Re-scan for n; 5A sample is not edge |
| T Visualization | Levels + FVG/OB boxes |
| U Trend lines | Not produced by V20 |
| V Lookahead | create_shift >= event; confirm flag may use T+1 |
| W Live vs hist | Still separate (Option B) |
| X Live gold | Gates unchanged |
| Y Gaps | Full FVG return path, MTF grid, VP, parity tests |
| Z Phase 6 | Re-scan -> rejection-entry research -> shared detectors |

## Logging

HIST_STATE, HIST_SWEEP, HIST_DISPLACEMENT, HIST_ENTRY, HIST_OUTCOME,
HIST_FVG, HIST_OB, HIST_ZONE, HIST_FIB, HIST_REJECTION, HIST_ANALYTICS,
HIST_SCAN complete | TRADING_UNCHANGED

## Change control

FILES CREATED: HistoricalRejectionResearch.mqh
FILES MODIFIED: HistoricalSetupTypes, HistoricalEventAssembler, HistoricalEventVisual, phase5b.md
LIVE LOGIC CHANGED? NO
RISK CHANGED? NO
EXECUTION CHANGED? NO
