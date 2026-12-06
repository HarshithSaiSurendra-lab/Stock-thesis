# Backtest engine correction v2 — ownership impact report (DRAFT)

**Date:** 2026-12-06. **Status:** draft, uncommitted. **Scope:** TRAIN ONLY
(2024-01-02..2026-08-17; adaptive ranker 2025-08-01..2026-08-17). The frozen
holdout (Aug 18–Nov 13, 2026), the fresh window (Nov 16–Dec 31, 2026), and the
Feb–Mar 2027 challenger window were NOT read, rerun, or retuned. No Sheet,
registry, or PROGRESS.md entry was written; the parent logs after verifying.

This report extends the Dec 4, 2026 engine-correction report
(`experiments/backtest-engine-correction-v1.md`). It answers the ownership
question the user approved on Dec 6 (Gemini's suggestion): when a position
enters, when it exits, and how it is valued between those events — for a new
buyer vs an existing holder across the same overnight gap, a split, a
dividend, a halt, and the locked-A fixture with fees. The spec is
`experiments/ownership-spec-v1.md`; the hand-calculated tests are
`test_ownership_v2.py` (19 tests, all passing); the engine extension is in
`backtest_v2.py` (optional `halt_mask` + `dividends` inputs, defaulting to
absent). The replay driver + output are
`experiments/backtest-engine-correction-v2-ownership/run_ownership_replay.py`
and `ownership-replay-v1.json`.

## TL;DR — the three answers

**1. Which development results used the affected code?**
Every result that ran `run_backtest` (legacy) or `run_backtest_v2` on the raw
price cache (`.cache/backtest_data/`, `market_data_adjustment="raw"`): the
v2/v3 train (registered + construction (a)), the adaptive ranker A/B/C, H3,
H7, anchor v3, and the filing-delta v1 + 10k-only portfolio legs. Form 4 and
SMA50 did NOT use the affected code — they never call `run_backtest` and they
run on split-adjusted bars (`.cache/backtest_data_split/`), not the raw
cache. The fundamentals challenger is design-doc only; it has no results to
correct, but when it is run it must use the corrected engine on adjusted
prices (see §5).

**2. How much did their returns change?**
Replaying the SAVED weights (same signal, same config — a pure return
recomputation, weights verified identical in every run) against
split/dividend-adjusted prices (Alpaca `Adjustment.ALL`, fetched Dec 6)
moves the @10bps returns by **−8.01pp to +54.55pp**. The direction is NOT
uniform: the registered v2/v3 execution goes DOWN (the DD 1-for-3 reverse
split's fake +195% gain is removed), while every other design goes UP (fake
split losses removed + dividends credited). The largest moves are the
filing-delta baseline (+54.55pp @10bps) and H7 (+30.59pp). The full table is
in §2.

**3. Does any earlier conclusion need the user's review?**
**No verdict flips.** Every Dec 4 conclusion stands: v3 still does not beat
v2 on the registered execution (the gap widens to −2.37pp @10bps); H3's train
bar still fails (−4.42pp vs its anchor, where the bar needs ≥ +2pp); H7's
absolute bar still clears (+95.96% @10bps); the adaptive ranker still says
retraining loses (C−B −1.66pp @10bps) and A still leads by far; both
filing-delta DROPs stand — and both widen sharply (v1 net −4.19pp →
−28.13pp; 10k-only net −24.32pp → −46.43pp). Two narrowings are flagged for
his attention (§3): construction (a)'s v3 edge at 10bps shrinks to +0.18pp
(essentially zero), and H3's gap to its anchor narrows from −5.41pp to
−4.42pp (still a fail). Neither changes a verdict, so neither is a
must-review — but the construction-(a) 10bps edge is now too thin to cite.

## §1. Which results used the affected code

The "affected code" is two things together: the backtest engine
(`backtest.py` legacy / `backtest_v2.py` corrected) AND the raw price data it
consumes (`.cache/backtest_data/`, unadjusted closes/opens). A result is
affected if it used the engine on raw prices. The trace:

| Result | Used `run_backtest` / `run_backtest_v2`? | Used the raw price cache? | Affected? |
|---|---|---|---|
| v2/v3 train, registered (rebal 5 / min-hold 5) | Yes (both) | Yes | **Yes** |
| v2/v3 train, construction (a) (rebal 1 / min-hold 1) | Yes (both) | Yes | **Yes** |
| Adaptive ranker A (composite v2) | Yes (both) | Yes | **Yes** |
| Adaptive ranker B (frozen Ridge) | Yes (both) | Yes | **Yes** |
| Adaptive ranker C (retrained Ridge) | Yes (both) | Yes | **Yes** |
| H3 lazy-veto | Yes (both) | Yes | **Yes** |
| H7 C1c reversion-RSI | Yes (both) | Yes | **Yes** |
| Anchor v3 (H3's base) | Yes (both) | Yes | **Yes** |
| Filing-delta v1, portfolio leg | Yes, via the `cohort_run` mirror | Yes | **Yes** |
| Filing-delta 10k-only, portfolio leg | Yes, via the `cohort_run` mirror | Yes | **Yes** |
| Form 4 insider-exit | **No** — own share-based simulator, never calls `run_backtest` (verified by grep, Dec 4) | **No** — runs on split-adjusted bars (`.cache/backtest_data_split/`, `adjustment='split'`) | **No (splits)** — but see the dividend + spin-off residual below |
| SMA50 timing | **No** — own share-based simulator, never calls `run_backtest` | **No** — split-adjusted bars, same cache | **No (splits)** — same residual as Form 4 |
| Fundamentals challenger (`exp-ml-ranker-fundamentals-v1`) | Design-doc only, not run | — (PIT panel is SEC filings, not prices) | **No results to correct** — but see §5 |

### Form 4 / SMA50 — the precise trace (not raw-cache users)

`SMA50`/`Form 4` load prices through `sma_timing.load_split_adjusted_bars`
(Alpaca REST, IEX, `adjustment='split'`) into `.cache/backtest_data_split/`
(134 files). Their simulators are share-based and size entries to available
cash. So the 11 split artifacts in the raw cache never reach them. What
remains is two separate gaps, both in THEIR data, not the raw cache:

1. **Dividends.** Their data is split-adjusted only (`'split'`, not
   `'ALL'`), so ex-date price drops stay in the series and the simulators do
   not credit dividends. The portfolio therefore understates returns by the
   dividends on its holdings. Scale: the universe's cumulative dividend yield
   over the train window (ALL-adjusted minus split-adjusted total return) is
   **median 7.37%, mean 10.26%** (133 symbols; the mean is lifted by
   spin-offs — see below). A fully-invested baseline over 2.65 years is
   understated by roughly that order. This is a real, uncorrected gap in
   both studies' baselines — but it does not change either verdict, because
   both verdicts are engine-independent (Form 4 trigger IC −0.0423; SMA50
   NEITHER). It is flagged here so the baselines are not quoted as
   dividend-inclusive.
2. **Spin-offs below the 40% threshold.** Their `level_shift_exclusions`
   drops any symbol with a remaining single-day |return| > 40% after split
   adjustment — that caught DD 2025-11-03 (−57.46%) and HON 2026-06-29
   (−50.78%), both spin-offs, so the universe is 131, ex-DD/HON. But GE's
   Apr 2, 2024 GE Vernova spin-off (raw −22.18%, adj −2.42%) and MMM's
   Apr 1, 2024 Solventum spin-off (raw ≈ −20%, 1 SOLV per 4 MMM, SEC 8-K
   Apr 1, 2024) are BELOW 40%, so they are NOT excluded — their spin-off
   drops remain in the SMA50/Form 4 data as (smaller) fake losses. Whether
   the baseline held GE on Apr 2, 2024 or MMM on Apr 1, 2024 is not
   established here (it needs the SMA50 baseline's holdings); it is a
   flagged residual, not a quantified correction. The split adjustment
   handles splits; it does not handle spin-offs, and the 40% threshold only
   catches the big ones.

## §2. How much their returns changed

Method (driver `run_ownership_replay.py`, output
`ownership-replay-v1.json`): for each design, the SAME signal and config
are run three ways — legacy on raw closes (must reproduce the saved result
exactly), `run_backtest_v2` on raw opens/closes (must reproduce the Dec 4
v2engine figure exactly), and `run_backtest_v2` on adjusted opens/closes
(Alpaca `Adjustment.ALL`). The weights are asserted identical between the
v2-raw and v2-adjusted runs in every case (all `weights_identical: true`),
so the replay is a pure return recomputation, not a re-selection.
**Reproduction failures: 0.** Every legacy figure and every Dec 4 v2 figure
reproduced exactly before any corrected figure was used.

The adjusted prices come from `adjusted_bars/` (134 files, 91,928 rows;
alignment 134/134 exact). All 13 in-window corporate actions are real and
correctly dated (see §4); the adjusted series removes every one.

### §2.1 Corrected returns — legacy vs v2-on-raw vs v2-on-adjusted

All figures are total return over the train window (2024-01-02..2026-08-17;
adaptive ranker 2025-08-01..2026-08-17). Costs are per-leg, as labelled
(§6 of the Dec 4 report). "Δ adj−raw" is the ownership correction
(v2-on-adjusted minus v2-on-raw).

| Design | @0bps legacy / v2-raw / v2-adj | @10bps legacy / v2-raw / v2-adj | @20bps legacy / v2-raw / v2-adj | Δ adj−raw @10bps |
|---|---|---|---|---|
| v2, registered (rebal 5 / min-hold 5) | −0.61% / +12.67% / **+5.25%** | −14.01% / −2.62% / **−9.04%** | −25.62% / −15.86% / **−21.41%** | **−6.42pp** |
| v3, registered | −0.45% / +10.01% / **+0.88%** | −12.48% / −3.40% / **−11.41%** | −23.08% / −15.18% / **−22.22%** | **−8.01pp** |
| v2, construction (a) (rebal 1 / min-hold 1) | +22.04% / +13.63% / **+20.92%** | −24.68% / −29.87% / **−25.36%** | −53.54% / −56.74% / **−53.96%** | **+4.51pp** |
| v3, construction (a) | +24.45% / +11.12% / **+16.93%** | −20.37% / −28.90% / **−25.18%** | −49.07% / −54.53% / **−52.15%** | **+3.72pp** |
| Adaptive A (composite v2) | +10.18% / +4.84% / **+7.86%** | −11.72% / −15.99% / **−13.58%** | −29.28% / −32.71% / **−30.77%** | **+2.41pp** |
| Adaptive B (frozen Ridge) | −35.41% / −22.77% / **−4.08%** | −41.47% / −30.01% / **−13.06%** | −46.96% / −36.58% / **−21.22%** | **+16.95pp** |
| Adaptive C (retrained Ridge) | −36.53% / −25.51% / **−6.66%** | −42.03% / −31.95% / **−14.72%** | −47.06% / −37.83% / **−22.10%** | **+17.23pp** |
| H3 lazy-veto | +114.88% / +69.67% / **+80.08%** | +89.52% / +52.52% / **+61.87%** | +67.12% / +37.08% / **+45.48%** | **+9.35pp** |
| H7 C1c reversion-RSI | +77.22% / +78.74% / **+111.80%** | +64.06% / +65.37% / **+95.96%** | +51.87% / +52.99% / **+81.29%** | **+30.59pp** |
| Anchor v3 (H3's base) | +110.20% / +75.16% / **+84.44%** | +85.48% / +57.93% / **+66.29%** | +63.64% / +42.38% / **+49.92%** | **+8.36pp** |
| Filing-delta v1, baseline | +55.73% / +49.72% / **+105.00%** | +53.86% / +47.74% / **+102.29%** | +52.01% / +45.79% / **+99.61%** | **+54.55pp** |
| Filing-delta v1, experiment | +50.59% / +46.62% / **+77.87%** | +47.64% / +43.55% / **+74.16%** | +44.75% / +40.56% / **+70.52%** | **+30.60pp** |
| Filing-delta 10k-only, baseline | +55.73% / +49.72% / **+105.00%** | +53.86% / +47.74% / **+102.29%** | +52.01% / +45.79% / **+99.61%** | **+54.55pp** |
| Filing-delta 10k-only, experiment | +27.80% / +25.91% / **+59.01%** | +25.53% / +23.42% / **+55.86%** | +23.30% / +20.97% / **+52.77%** | **+32.44pp** |

Notes:
- The filing-delta portfolio leg is effectively a **5-position** portfolio,
  not 60: `r2.v2_selection` marks only the names at or above the day's
  5th-highest positive score, so `signal_to_weights` (max_positions=60, a
  cap that never binds) assigns 1/5 = 0.20 each. That is why single-symbol
  artifacts move it by ~18pp. The "60" in the config is a cap, not the
  holding count.
- Trades are unchanged in every replay (the weights are identical), so the
  cost term is identical between the raw and adjusted runs; the entire Δ is
  price-data, not turnover.

### §2.2 The artifact contributions (exact, per date)

For each design, the contribution of one artifact date is
`w_cont × (r_close_raw − r_close_adj) + w_new × (r_intra_raw − r_intra_adj)`
— the weight held that day times the fake return. Positive = the raw data
OVERSTATED the return that day (a fake gain); negative = the raw data
UNDERSTATED it (a fake loss). The cost term cancels (identical weights).
Only dates where the design actually HELD the affected symbol are listed;
a design that held no affected symbol on any artifact date is dormant for
splits and its Δ is dividends + compounding only (see §2.3).

| Design (@10bps) | Artifact dates held (weight × fake return → contribution) | Σ artifacts |
|---|---|---|
| v2, registered | AVGO 2024-07-15, w 0.20 → **−18.17pp**; DD 2026-06-24 (reverse split), w 0.20 → **+39.39pp** | **+21.22pp** (raw overstated) |
| v3, registered | Same two dates, same weights | **+21.22pp** |
| v2, construction (a) | — held no affected symbol on any artifact date | **0** (dormant) |
| v3, construction (a) | — held no affected symbol on any artifact date | **0** (dormant) |
| Adaptive A | — (eval window 2025-08-01..; held none of DD/NFLX/NOW/BKNG/DD-rev/CRWD) | **0** (dormant) |
| Adaptive B | NFLX 2025-11-17, w 0.20 → **−17.85pp** | **−17.85pp** (raw understated) |
| Adaptive C | NFLX 2025-11-17, w 0.20 → **−17.85pp** | **−17.85pp** |
| H3 | GE 2024-04-02, w 0.0909 → −1.80pp; CMG 2024-06-26, w 0.0167 (new entry that day) → −0.01pp; BKNG 2026-04-06, w 0.0167 → −1.68pp | **−3.48pp** |
| H7 | NOW 2025-12-18, w 0.152 → **−11.91pp** | **−11.91pp** |
| Anchor v3 | GE 2024-04-02, w 0.0833 → −1.65pp; BKNG 2026-04-06, w 0.0121 → −1.22pp | **−2.86pp** |
| Filing-delta v1, baseline | GE −0.86pp (w 0.0435); NVDA 2024-06-10, w 0.20 → **−18.16pp**; NFLX −2.98pp (w 0.0333); NOW −2.70pp (w 0.0345); CRWD −2.03pp (w 0.0270) | **−26.73pp** |
| Filing-delta v1, experiment | CMG −7.56pp (w 0.0769); NFLX −4.46pp (w 0.05); NOW −3.92pp (w 0.05) | **−15.95pp** |
| Filing-delta 10k-only, baseline | Same as v1 baseline | **−26.73pp** |
| Filing-delta 10k-only, experiment | NFLX 2025-11-17, w 0.20 → **−17.85pp** | **−17.85pp** |

The single largest artifact in the whole program is the **DD 1-for-3 reverse
split, 2026-06-24: a fake +195.31% day**. The registered v2/v3 execution
held DD at 20% that day, so the raw data credited it +39.39pp that never
happened. Removing it is most of why the registered execution goes DOWN
under the correction. Every other artifact is a fake loss (a split or
spin-off drop), so removing them raises returns.

### §2.3 The residual: dividends + compounding

The total Δ (adj−raw) is NOT the artifact sum alone. Decomposing
Δ = −(Σ artifacts) + residual, where the residual is the dividend correction
(the raw data misses every dividend) plus the compounding of the removed
fake returns (an early fake loss removed leaves a larger equity base for
everything after it). The residual is reported as one number because the
two parts are not additively separable in simple-return space (a split-only
replay would separate them exactly — flagged as a refinement, §6).

| Design (@10bps) | Δ adj−raw | −(Σ artifacts) | Residual (dividends + compounding) |
|---|---|---|---|
| v2, registered | −6.42pp | −21.22pp | **+14.80pp** |
| v3, registered | −8.01pp | −21.22pp | **+13.21pp** |
| v2, construction (a) | +4.51pp | 0 | **+4.51pp** (dividends only — dormant for splits) |
| v3, construction (a) | +3.72pp | 0 | **+3.72pp** (dividends only) |
| Adaptive A | +2.41pp | 0 | **+2.41pp** (dividends only) |
| Adaptive B | +16.95pp | +17.85pp | **−0.90pp** |
| Adaptive C | +17.23pp | +17.85pp | **−0.62pp** |
| H3 | +9.35pp | +3.48pp | **+5.87pp** |
| H7 | +30.59pp | +11.91pp | **+18.68pp** |
| Anchor v3 | +8.36pp | +2.86pp | **+5.50pp** |
| Filing-delta v1, baseline | +54.55pp | +26.73pp | **+27.82pp** |
| Filing-delta v1, experiment | +30.60pp | +15.95pp | **+14.66pp** |
| Filing-delta 10k-only, experiment | +32.44pp | +17.85pp | **+14.59pp** |

Reading the residual: for the dormant designs (construction (a) v2/v3,
adaptive A) the residual IS the dividend effect, cleanly — +2.41 to
+4.51pp over the window, consistent with the universe's median cumulative
dividend yield of 7.37% (the held portfolios are concentrated, so their
yield differs from the universe median). For the filing-delta baseline the
residual is +27.82pp — the largest — because it combines the dividends on
a continuously-held 5-stock portfolio with the compounding of the removed
NVDA fake loss (−18.16pp in June 2024, early in the window, so ~2 years of
subsequent returns compound on the larger base). For adaptive B/C the
residual is slightly negative (−0.62 to −0.90pp): their only artifact (NFLX,
Nov 2025) is late in the eval window, so there is almost no compounding
after it, and the Ridge arms hold few dividend payers — the artifact
accounts for essentially all of their move.

## §3. Does any earlier conclusion need the user's review?

**No verdict flips.** Each Dec 4 conclusion, re-checked on the corrected
(v2-on-adjusted) figures:

| Dec 4 conclusion | Corrected (v2-adj) check | Verdict |
|---|---|---|
| v3 vs v2, REGISTERED: v3 no longer beats v2 at 10bps (−0.78pp) | v3−v2: **−4.37pp @0bps, −2.37pp @10bps, −0.81pp @20bps** — v3 behind at ALL costs (it was ahead at 20bps under v2-raw) | **STANDS, strengthens.** The registered-execution case for v3 is weaker, not stronger. No review needed — the direction is the same, only the margin grew. |
| v3 vs v2, construction (a): MIXED (v3 ahead at 10/20bps, behind at 0bps) | v3−v2: **−3.99pp @0bps, +0.18pp @10bps, +1.81pp @20bps** — still mixed, but the 10bps edge shrinks from +0.97pp to **+0.18pp** | **STANDS, but flagged.** The 10bps edge is now essentially zero. Do not cite "+0.97pp at 10bps" for construction (a) — the corrected figure is +0.18pp. Not a flip, but the thinnest margin in the program. |
| H3 train bar fails (apples-to-apples −5.41pp @10bps vs the ≥ +2pp bar) | H3 − anchor: **−4.36pp @0bps, −4.42pp @10bps, −4.44pp @20bps** — the gap narrows from −5.41pp to −4.42pp, but H3 is still ~4.4pp BELOW its anchor where the bar needs ≥ +2pp above it | **STANDS.** The train-side justification for H3 is still gone. Flagged as a narrowing only. |
| H7 unchanged (absolute bar net10 > 40%, WF ≥ 3/4) | H7 @10bps: **+95.96%** (was +65.37% v2-raw) — clears the 40% bar by more, not less | **STANDS.** |
| Adaptive ranker unchanged (retraining loses; A far ahead) | C−B: **−2.58pp @0bps, −1.66pp @10bps, −0.88pp @20bps** (was −2.74/−1.94/−1.25pp) — retraining still loses at every cost. A +7.86% vs B −4.08% / C −6.66% @0bps — A still leads by far | **STANDS.** Note the Ridge arms' terrible performance was partly artifact: B/C each gain ~+17pp from removing the single NFLX fake loss — but even corrected they are far behind A, so the closure (completed exploratory, no promotion, no shadow) stands unchanged. |
| Filing-delta v1 DROP stands (net −4.19pp @10bps v2-raw) | Net (exp − base): **−27.13pp @0bps, −28.13pp @10bps, −29.09pp @20bps** — the underperformance widens ~7× | **STANDS, strengthens.** The experiment benefits LESS from the correction than the baseline (it holds fewer split-affected names), so the gap widens. The DROP is more emphatic, not less. |
| Filing-delta 10k-only DROP stands (net −24.32pp @10bps v2-raw) | Net: **−45.99pp @0bps, −46.43pp @10bps, −46.84pp @20bps** — widens ~2× | **STANDS, strengthens.** |

The two items flagged for his attention (not must-review, since no verdict
changes): (i) construction (a)'s v3 edge at 10bps is now +0.18pp — cite it
as ~0, not as evidence v3 helps there; (ii) H3's gap to its anchor narrowed
to −4.42pp — still a fail, but if he wants the H3 candidacy re-argued, the
corrected gap is the number to use. The Dec 4 §7 items (H3 January
candidacy; adopting the corrected v2 engine as the single January
convention) remain open and are NOT decided by this report — this report
only adds the ownership-corrected train figures to the evidence for them.

## §4. Data-inconsistency findings (verified against real sources)

The brief's "suspicious" hypotheses were WRONG. All five cases are real,
correctly dated corporate actions; the brief's dates/claims for AVGO, SRE,
BKNG, CRWD, and NOW were each wrong. Full citations in
`experiments/backtest-engine-correction-v2-ownership/data-verification-v1.md`.
Summary (raw close return → adjusted close return on the event date):

| Symbol | Date | What it is | Raw → Adj |
|---|---|---|---|
| WMT | 2024-02-26 | 3:1 split | −66.1% → +1.76% |
| GE | 2024-04-02 | GE Vernova spin-off 1:4 | −22.18% → −2.42% |
| NVDA | 2024-06-10 | 10:1 split | −89.9% → +0.90% |
| CMG | 2024-06-26 | 50:1 split | −98.0% → +0.35% |
| AVGO | **2024-07-15** | 10:1 split (there was NO Oct 7 split; Oct 7 was an ordinary session, raw −0.88%) | −89.9% → +0.95% |
| PANW | 2024-12-16 | 2:1 split | −48.5% → +3.08% |
| ORLY | 2025-06-10 | 15:1 split | −93.2% → +2.11% |
| DD | 2025-11-03 | Qnity spin-off 1:2 | −57.5% → +1.71% |
| NFLX | 2025-11-17 | 10:1 split | −90.1% → −0.81% |
| NOW | 2025-12-18 | 5:1 split (SEC 8-K) | −80.4% → −2.04% |
| BKNG | 2026-04-06 | 25:1 split (SEC 8-K) | −95.8% → +5.06% |
| DD | 2026-06-24 | **1-for-3 REVERSE split** (a fake GAIN) | **+195.31% → −1.66%** |
| CRWD | 2026-07-02 | 4:1 split, first-ever | −74.9% → +0.30% |
| SRE | 2023-08-22 | 2:1 split — PRE-TRAIN, listed only (there was NO Dec 11 split) | −49.9% → +0.23% |

Two further artifacts found by the raw-vs-adjusted screen (both real
spin-offs, both in the adjusted data's favour): GE Apr 2, 2024 (above) and
MMM Apr 1, 2024 Solventum spin-off (1 SOLV per 4 MMM, SEC 8-K Apr 1, 2024).
The DD reverse split is the only fake GAIN in the window and the only
artifact that makes the corrected return LOWER — it is the reason the
registered execution goes down while everything else goes up. Lesson
recorded in the spec §(e): the source check comes FIRST, before any "bad
bar" or "misplaced" hypothesis is written down.

Adjusted-data caveats (binding on this replay and on any future use of
`adjusted_bars/`): adjusted `volume` is on an unexplained scale (adj/raw
0.0025–0.19, even for never-split names) — do NOT use it for volume
filters; adjusted price levels are rescaled total-return levels (DD
adjusted $102.00 vs traded $34.69 on Nov 3, 2025) — never mix with raw
levels; spin-off total return is INCOMPLETE in adjusted prices (the
Qnity/GEV shares received are not credited — the holder's true return on
those dates is higher than the adjusted series shows, by the spin-off
shares' value); a minor AVGO Dec 23–24, 2024 one-day timing wiggle (~1.9pp,
two-day total unchanged). NOW 2026-10-29 adjusted drop (−26.9%) falls in
the frozen holdout — flagged only, not investigated. The remaining >20%
single-day drops in the adjusted train window are 6, all verified real
crashes (PANW 2024-02-21 −28.5% guidance cut; INTC 2024-08-02 −26.3% Q2
miss + dividend suspension; IBM 2026-07-14 −25.2% preliminary Q2 miss;
UNH 2025-04-17 −22.4% guidance cut; VRTX 2025-08-05 −20.5% trial
failure; NKE 2024-06-28 −20.0% post-earnings). Raw has 17 such drops;
adjustment removes exactly the 11 artifacts and keeps exactly the 6 real
crashes.

## §5. What the fundamentals challenger must do when it is run

The challenger (`exp-ml-ranker-fundamentals-v1`, design-doc only, Feb 1–Mar
31, 2027 window) has no results to correct. When it is run, it must use:
(1) the corrected engine `run_backtest_v2` (per the Dec 4 report §6.3), AND
(2) the ownership-corrected data contract — adjusted prices
(`Adjustment.ALL`) for the portfolio comparison, with the dividend rule from
the spec (ex-date credit to the continuing portion only) if it ever runs on
raw prices with an explicit dividend input. It must NOT be run on the raw
cache: the raw cache's split artifacts poison the momentum/RSI features for
weeks after each split (see §6), which would contaminate the challenger's
selection as well as its returns, and the challenger's whole point is a
clean comparison against the frozen January ranker. The Jan-2027
fresh-validation base (v4 panel, construction (a)) is a separate matter —
see the Dec 4 §7 proposal, which this report does not decide.

## §6. Feature contamination (flagged, not quantified as a return)

The artifact table in §2.2 is the RETURN effect — the fake return on the
day the design held the symbol. There is a second, separate effect the
replay does NOT correct and this report does not quantify as a return:
**a split artifact poisons the features for weeks after the split.** The
ranker's momentum/RSI/drawdown features are computed from the raw prices,
so a −90% fake drop on NVDA's split date makes NVDA look like an extreme
loser (or, for a mean-reversion design like H7, an extreme buying
opportunity) for the whole lookback window after it. The replay replays the
SAVED weights, so it holds the selection fixed — it corrects the returns
given the selection, but it does not re-select. A design re-run on adjusted
prices from scratch would select DIFFERENTLY around splits. That is a
strategy question (do the features change the picks?), not an accounting
one, and it is out of scope here: the replay's job was to say how much the
recorded returns move when the prices are corrected, holding the decisions
fixed. The one place this matters most is H7: it is a mean-reversion
design, so fake −90% drops are exactly the signal it buys — the corrected
H7 return (+95.96% @10bps) is the return of the picks the RAW features
chose, not the picks adjusted features would choose. If H7 is ever
re-developed, its features must be rebuilt on adjusted prices first.

## §7. Flagged ambiguities and the choices made

Full text in `experiments/ownership-spec-v1.md` (§2 of the spec). Summary:

| # | Ambiguity | Choice made | Alternative (rejected, and why) |
|---|---|---|---|
| (a) | Split/dividend fix — adjusted input data vs explicit corporate-action inputs to the engine | **Adjusted input data** (Alpaca `Adjustment.ALL`). The engine takes prices as given; the data contract carries the correction. | Explicit split-factor input: fixes returns but NOT the momentum/RSI features computed from the same prices — the selection would still be poisoned. A split factor would also need a dividend input to be complete. |
| (b) | Dividend entitlement/credit date — ex-date vs pay-date; credit base `w_cont` vs `w_prev` | **Ex-date; credit the continuing portion only (`w_cont = min(w, w_prev)`)**, at `div / close[day before ex-date]`, exactly once. | Pay-date: the holder shows a spurious −2% then +2%. Credit on `w_prev`: double-counts, because the engine values exits at the prior close, cum-dividend — a seller ON the ex-date already realised the dividend in the sale price (pinned by a test: seller-on-ex-date gets 0). If the exit valuation ever changes to the next open, this rule must change to `w_prev` with it. |
| (c) | Halt — what counts as a halt; what happens to an intended exit; does a halted day count toward the min-hold clock; accounting correction or strategy change? | **Explicit halt mask** (a missing bar is NOT a halt — that conflates data gaps with halts). Intended exit DEFERRED to the next tradable day, valued at the last close. A halted day COUNTS toward the min-hold clock (the position is still held). **A halt rule is a STRATEGY change, not an accounting correction** — it changes when an exit executes. Entry halts are OUT OF SCOPE. | Missing-bar-as-halt (rejected: conflates gaps with halts); cancel the exit (rejected: silently drops the exit); synthetic fill at the last close (rejected: invents a fill that never happened). Halt+dividend same-day: dividend still credited, price masked; second-order residual ≈ −(div yield)², not covered by a registered test. |
| (d) | Versioning — extend `backtest_v2` vs a new `backtest_v3` | **Extend v2 with optional inputs defaulting to absent.** No existing input combination's return changes (verified: all 10 existing v2 tests pass unchanged; a default call returns the same equity and the new stats keys report zero). | New v3: appropriate only if a future change alters an existing input combination's return. |
| (e) | AVGO/BKNG/CRWD/NOW/SRE data inconsistencies — real corporate action vs bad bar | **All real, correctly dated** (see §4). The brief's hypotheses were wrong; the spec §(e) was rewritten with the verified verdicts. | — (the "bad bar" hypothesis was the error; the correction is owned plainly in the spec). |
| (f) | Exit valuation — prior close vs next open | **Prior close, pinned as the registered reading.** The convention never stated it explicitly; the v2 engine's exit valuation is the prior close, and the dividend rule (b) is consistent with it. | Next open: would change every exit's return and all v2 figures — a strategy change, not adopted. |

For each change, accounting correction vs strategy change: the timing fix
(Dec 4) and the split/dividend/halt-valuation corrections are ACCOUNTING
corrections — they make the engine report what the holder actually owned.
The halt-EXIT DEFERRAL is a STRATEGY change (it changes when an exit
executes). The min-hold capital enforcement (Dec 4) is an accounting
correction (it enforces the leverage the strategy already claimed). No
signal, selection, rebalance grid, or min-hold duration was changed
anywhere in this work.

## §8. What was NOT done

- January sealed: the frozen holdout, the fresh window, and the Feb–Mar
  2027 challenger window were not read, rerun, or retuned. No gate was
  read early.
- No purchases, no new models, no broader statistics build.
- No commit, no Sheet row, no registry entry, no PROGRESS.md entry (the
  parent logs after verifying).
- No paper order, no live trading (simulation only, as throughout).
- The split-only replay that would separate the dividend part of the
  residual (§2.3) from the compounding part was NOT run — it is a
  refinement, flagged here, not a blocker.
- The SMA50/Form 4 dividend quantification and the GE/MMM spin-off
  holding check (§1) were NOT run — flagged residuals, not corrections.
- The feature-contamination question (§6) was NOT tested — it needs a
  from-scratch re-run on adjusted prices, which is a strategy experiment,
  not an accounting correction.

## §9. Verification (for the parent's check)

- **Legacy reproduction:** every legacy figure in §2.1 reproduces the saved
  results JSON exactly (the driver stops if any does not). Failures: 0.
- **v2-raw reproduction:** every v2-on-raw figure reproduces the Dec 4
  v2engine JSON exactly. Failures: 0.
- **Weights identity:** v2-raw vs v2-adjusted weights identical in every
  design/cost (`weights_identical: true`, max abs diff 0.0) — the replay is
  a pure return recomputation.
- **Capital:** 0 days over budget, max row-sum 1.0, in every v2 run (raw
  and adjusted). Open fallbacks: 0 everywhere.
- **Hand-calculated tests:** `test_ownership_v2.py`, 19 tests, all passing
  (29 with the 10 existing v2 tests). Every expected value is a
  hand-computed literal with the arithmetic in a comment.
- **Full research suite:** **424 passed, 0 failed** (405 + the 19 new
  ownership tests), run Dec 6, 2026.
- **Legacy engine untouched:** `git diff --stat -- backtest.py` is empty.
- **Existing v2 results reproduce exactly:** the 10 existing
  `test_backtest_v2.py` tests pass unchanged; a default
  `run_backtest_v2` call (no halt/dividend inputs) returns the same equity
  and the new stats keys (`halted_symbol_days`, `dividends_credited`)
  report zero.
- **Two driver bugs found and fixed during this work** (both in the replay
  driver, not the engine): (1) `_load_adjusted` reindexed midnight
  adjusted series to the raw-cache panel index, which carries a 04:00/05:00
  wall time — matched nothing, returned all-NaN, and the engine's
  `fillna(0.0)` in `_open_close_returns` silently turned it into zero
  returns (0.0000 at 0bps, cost-drag only at 10/20bps). Fixed by looking
  up on the normalized index and re-labelling with the panel index, plus a
  NaN assertion. The Section 2 (adaptive ranker) numbers were never
  affected — its panels already normalize indices to date-only. (2)
  `_artifact_day_contribution` looked up artifact dates against the same
  wall-time index and returned "not in window" for everything. Fixed with
  a normalized-date lookup. (3) A dict-overwrite bug in Section 1 dropped
  the v2-design summaries from the JSON (only v3 survived); fixed with
  `setdefault` and Section 1 re-run + merged (0 failures, numbers
  reproduced exactly). The first, wrong v2-adj run's figures (0.0000 at
  0bps) must NOT be used — the corrected figures in §2.1 are from the
  fixed driver, verified by the 0-failure reproduction checks.
- **Engine robustness note (finding, not a fix):** `_open_close_returns`
  does `r_close.fillna(0.0)` / `r_intra.fillna(0.0)`, so a silently
  all-NaN price input produces a plausible-looking 0.0000 instead of an
  error. That is how bug (1) above went unnoticed in the first run. Worth
  a guard (raise on all-NaN prices) in a future engine pass; out of scope
  here because it would change the engine's behaviour on missing data,
  which is a separate decision.

## Files (all uncommitted, research branch)

- `experiments/backtest-engine-correction-v2-ownership.md` — this report.
- `experiments/ownership-spec-v1.md` — the ownership spec (entry/exit/
  valuation per scenario + fixture; flagged ambiguities (a)–(f)).
- `test_ownership_v2.py` — 19 hand-calculated ownership tests.
- `backtest_v2.py` — extended (optional `halt_mask`, `dividends`).
- `experiments/backtest-engine-correction-v2-ownership/` — `run_ownership_replay.py`
  (driver), `ownership-replay-v1.json` (results), `adjusted_bars/` (134
  adjusted price files), `data-verification-v1.md` (the corrected
  data-inconsistency verdicts with citations).
