# V20 Architecture Short Reference (Phase 0)

Use this in future prompts. Full detail: `architecture.md`. PRD: `PRD.md`.  
**Authority:** logs > source > config > README > proposals.  
**Baseline tree:** `artifacts/V20` (V24 HTF thesis + V25 management observability).

```text
V20
├── Market Context
│     MarketData (ATR, Bid/Ask, stops/freeze)
│     HTFContextEngine (D1 PDH/PDL/MID50, bias, equilibrium)
│     VolRegime, SessionLiquidity
│
├── Liquidity
│     SweepEngine (setup events)
│     LiquidityLevels (swing liquidity book)
│
├── Structure
│     StructureEngine (swings HH/HL/LH/LL, market state)
│     BOSEngine (break of structure)
│     Depends on: CandleEngine closed bars, g_exec_tf
│
├── FVG
│     FVGEngine — 3-candle imbalance on exec TF
│     Role today: confluence score bonus only (not entry)
│
├── Order Blocks
│     OrderBlockEngine — last opposing candle before break
│     Role today: confluence bonus + optional SL anchor
│
├── Signal / Confluence
│     QualityEngine (score + SelectBest)
│     SMCConfluence (FVG/OB/SD/breakout/session bonuses)
│     NormalSignalEngine, MomentumEngine
│     Path-aware quality floors; opportunity consumption
│
├── Thesis
│     PositionState fields: bias, targets, expected_next_leg, invalidation
│     Enum lifecycle underused; opens as THESIS_VALID
│     post_entry_confirmed = management flag (not full SM)
│
├── Entry
│     EntryEngine_TryEnter hub
│     Gates: AP, cooldown, HTF, session, spread, vol, quality, bias match,
│            optional require Sweep/BOS, location, opportunity
│     SL assembly → Final-SL-first → size → Governor → ExecutionEngine
│
├── Risk
│     RiskEngine (ValidateSL, entry safety mult, OCP lots)
│     Quality risk scale bands; AP risk multiplier
│
├── Execution
│     ExecutionEngine (OrderSend, geometry telemetry)
│     Adverse-only slip classify (2A); risk-budget keep/close (2B-1)
│
├── Position Management
│     PositionManager (g_position, save/load, recovery)
│     TrailingEngine:
│       EvaluatePostEntryStructure (HL/LH after open)
│       Structural trail (confirmed, not ENTRY_EST)
│       Hybrid/ATR if R ≥ InpTrailActivationR (0.35)
│       BE
│     R origin = actual fill vs Bid/Ask
│
├── Exit
│     ExitEngine: Quick Loss, flip, thesis exit, optional target_1
│     OnTradeTransaction: realized net, journal, AP register
│
├── Account Protection
│     Daily / DD / streak / cooldown
│     Session identity (login+server+magic); Save guard
│     InpAccountProtectionResetState default false
│
├── Governor
│     Aggregate + same-symbol caps; reserve / confirm / release
│     Session identity isolation
│
└── Forensic Logging
      Funnel rejects, thesis open, lifecycle open/state,
      ATR_TRAIL_*, TRADE_SL_NOT_MODIFIED reasons,
      ENTRY_REQUEST_GEOMETRY, Governor/AP events
```

## Runtime snapshot (one supplied log; not universal)

- Winners: mostly **SWEEP**  
- Losses: mostly **EXIT_QUICK_LOSS**  
- Trail modifies: **HYBRID** observed; **STRUCTURAL** not observed in sample  
- Common not-modified: `WAITING_POST_ENTRY_STRUCTURE`, `ADVERSE_NO_STRUCTURAL`  
- Sample closes: **M1**; symbols include **XAUUSD** / **US100.F**

## Preserve

AP, Governor, Final-SL-first, fill-based R, adverse slip, entry safety floor, closed-bar entry gate.

## Missing / future (not Phase 0 code)

Formal OB∩FVG setup, rejection candle, multi-TF role series, VP/POC, thesis-driven SM fully wired to exits.

## Smallest next step (after Phase 0)

Measure XAUUSD time-to-QL vs time-to-post-entry-confirm by chart TF; then log-only rejection/zone-touch contract before gating entries.
