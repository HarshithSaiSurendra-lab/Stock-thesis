# H3 / H7 train rerun under the corrected backtest engine (v2)

Date: 2026-12-04. TRAIN ONLY. The frozen holdout (Aug 18–Nov 13, 2026)
was not run, not read, and its numbers are not re-reported as corrected
here. Nothing was committed; the Sheet, registry, and PROGRESS.md were
not touched; no design was retuned or changed.

Companion files (same directory):
- `exp-r2-h3-h7-train-v2engine.json` — full numbers
- `run_h3_h7_train_v2engine.py` — the rerun script

## Trace: where the train numbers came from

The confirmation JSONs only *copy* train from
`experiments/results/sprint-r2-calibration.json` (`r2_confirm.py`
line: `train = calib["designs"][name]["results"]`). The train numbers
were produced by **`r2_calibrate.py::eval_panel`** → 
`research_runner.evaluate_variants`, with:

- Window: train 2024-01-02..2026-08-17 (658 trading days), from
  `r2_panels.load_r2_data()` (`train_days` = window days before the
  63-day frozen holdout).
- BacktestConfig: `rebalance_every=5, min_hold_days=10, long_only=True`,
  costs 0/10/20 bps, `n_splits=4` walk-forward folds, no throttle/halt
  (so v2 supports the config). `max_positions=60` for H3, `5` for H7.
- H3 panel (train-only construction, exactly as in `r2_calibrate.py`):
  `v3_selection(score, composite)` vetoed by the lazy-changer panel
  (`lazy_prices_similarity` on the EDGAR filings → `lazy_changer_panel`
  on train days → `lazy_veto_selection`).
- H7 panel: `c1c_panel(features, train_days, sorted(score.columns))`
  (reversion + oversold rank score; engine rank-selects top 5).
- Opens panel built from the same cached bars
  (`{symbol: frame["open"] for ... in data.bars}`), reindexed exactly to
  the closes panel's index and the signal's columns; zero missing opens.

## Legacy reproduction: exact

The original `evaluate_variants` path reproduces the registered train
numbers **exactly** on every checked field (total_return, sharpe,
trades, avg_daily_turnover, max_drawdown, wf_median_sharpe,
wf_positive_folds) for both designs at all three costs
(`legacy_reproduction_all: true`). The corrected numbers are therefore
comparable to the registered ones.

## The min-hold capital bug fired heavily here (unlike v2/v3 train)

Legacy days over budget (held row-sum > 1.0), identical at all costs
(weights don't depend on cost):

| design | days over budget / 658 | max row-sum |
|---|---|---|
| H3 lazy-veto-v3 | **457** | **2.00** |
| H7 C1c reversion-RSI | **395** | **1.60** |

Contrast with the v2/v3 train rerun, which found 0 days over budget.
The reason is the execution grid: with `rebalance_every=5` and
`min_hold_days=10`, a lock taken at one rebalance is still active at
the next rebalance 5 days later, so the legacy engine restores the
locked holding at full weight *and* adds the new target at full weight
— up to 200% exposure. In the v2/v3 rerun (`min_hold_days=5` =
rebalance interval) the lock expired exactly on the next rebalance day,
so the bug never fired. The v2 engine's capital check passes on every
run below (0 days over budget, max row-sum 1.0, 0 open fallbacks).

## Old vs corrected (train)

| design | cost | legacy total_return | corrected | delta | legacy sharpe → corrected | legacy max DD → corrected | trades | WF (legacy → corrected) |
|---|---|---|---|---|---|---|---|---|
| H3 | 0 bps | +114.88% | **+69.67%** | −45.21 pp | 1.561 → 1.281 | −0.2997 → −0.2361 | 483 → 483 | 4/4 → 3/4 |
| H3 | 10 bps | +89.52% | **+52.52%** | −37.00 pp | 1.272 → 1.002 | −0.3065 → −0.2412 | 483 → 483 | 3/4 → 3/4 |
| H3 | 20 bps | +67.12% | **+37.08%** | −30.04 pp | 0.996 → 0.732 | −0.3134 → −0.2462 | 483 → 483 | 2/4 → 3/4 |
| H7 | 0 bps | +77.22% | **+78.74%** | +1.52 pp | 0.696 → 0.863 | −0.2775 → −0.2234 | 198 → 198 | 3/4 → 3/4 |
| H7 | 10 bps | +64.06% | **+65.37%** | +1.31 pp | 0.593 → 0.736 | −0.2846 → −0.2269 | 198 → 198 | 3/4 → 3/4 |
| H7 | 20 bps | +51.87% | **+52.99%** | +1.12 pp | 0.493 → 0.612 | −0.2915 → −0.2308 | 198 → 198 | 3/4 → 3/4 |

Trade counts are unchanged (the signal, selection, and rebalance grid
are untouched — only execution changed). Both designs' drawdowns
improve under the corrected engine, consistent with the legacy engine
having run them levered.

## Whether the prior conclusion changes

- **H3 — CHANGED.** The pre-registered train bar was "beats the v3
  base (+85.48%) by ≥ 2 pp, WF ≥ 3/4". Corrected train net10 is
  **+52.52%**, i.e. 32.96 pp *below* the v3 base — the bar fails
  outright, even though WF holds at 3/4. The diagnosis is visible in
  the table above: H3's legacy train edge was largely leverage, not
  signal — 457 of 658 days at up to 2.0× exposure roughly doubled the
  legacy return, and removing the excess capital removes ~37 pp at
  10 bps. The H3 confirmation (holdout PASS) was gated on this train
  bar, so the train-side justification for H3 no longer holds.
- **H7 — UNCHANGED.** The bar was "picked by highest train net10;
  confirm if net10 > +40% and WF ≥ 3/4". Corrected train net10 is
  **+65.37%** with WF 3/4 — the pick stands comfortably. H7's legacy
  numbers were also levered (395 days over budget, max 1.6×), but the
  entry-timing fix (next-open entry capturing the intraday move)
  roughly offsets the leverage removal for this design, so its
  corrected return is slightly *higher* (+1.31 pp at 10 bps).

## Caveats

- The H3 bar comparison is against the **legacy-measured** v3 base
  (+85.48%). An apples-to-apples corrected comparison would need the
  v3 base itself rerun under v2 with the same settings (rebalance 5,
  min-hold 10, max_positions 60) — that rerun was not part of this
  task, and the existing v3 corrected rerun used different settings
  (min-hold 5). Either way, H3's corrected +52.52% is far below any
  plausible corrected v3 base near +85%, so the bar failure is not a
  close call — but the exact corrected gap is unmeasured.
- No holdout conclusion is restated: the holdout numbers in the
  confirmation JSONs (+4.25% H3, +42.54% H7 @10 bps) are legacy-engine
  numbers on a frozen window and were not rerun. Whether H3's holdout
  PASS survives is a separate decision for the parent, not a finding
  of this rerun.
- Walk-forward medians under v2: H3 1.032 / 0.785 / 0.547 (0/10/20 bps),
  H7 1.370 / 1.238 / 1.109 — both designs keep 3/4 positive folds at
  every cost under the corrected engine.
