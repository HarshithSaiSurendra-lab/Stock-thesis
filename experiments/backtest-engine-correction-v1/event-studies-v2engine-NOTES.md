# Event studies under the corrected backtest engine (v2) — notes

Date: 2026-12-04. Train window only (2024-01-02..2026-08-17, 658 sessions).
Frozen holdout, fresh window and Feb–Mar 2027 challenger window NOT run.
Original results files NOT overwritten. Full numbers:
`event-studies-v2engine.json` (this directory); rerun script:
`run_event_studies_v2engine.py`.

## Summary table

| Study | Uses `run_backtest`? | Primary metric affected? | Verdict changes? |
|---|---|---|---|
| exp-filing-delta-v1 (DROP) | **Yes** — via `r2.cohort_daily_returns` (H=5, rebalance 1, min-hold 10, max-pos 60, 0/10/20 bps) | **No** — primary is the IC change (−0.0126), computed from 20d sector-relative forward returns, never from the engine. Recomputed exactly: −0.012628 | **No — DROP stands.** Portfolio diff improves −6.22pp → −4.19pp @10bps but stays negative; IC still wrong-signed with CI excluding 0 |
| exp-filing-delta-10k-only-v1 (DROP) | **Yes** — same machinery as parent | **No** — IC change (+0.0084) recomputed exactly; engine-independent | **No — DROP stands.** The portfolio crater shrinks −28.33pp → −24.32pp @10bps but remains a crater; frozen rule DROPs on net diff ≤ 0 |
| exp-form4-insider-exit-v1 (DROP) | **No** — `sma.simulate` + `form4_exit.simulate_form4`; no `run_backtest` call anywhere in `sma_timing.py`, `form4_exit.py`, `run_form4_exit.py` | **No** — trigger IC (−0.0423, NW t −0.57) from forward returns via `trigger_daily_ics` | **No — DROP stands (nothing to rerun)** |
| exp-sma50-timing-v1 (NEITHER) | **No** — `sma.simulate` only; `backtest` import is just the weight-trajectory helpers (`signal_to_weights`, `_lag_weights`, `_enforce_min_hold`) | **No** — timing comparison of two `simulate()` runs | **No — NEITHER stands (nothing to rerun)** |

## Why the two simulator studies are unaffected (not just "no call")

Both bugs live in `run_backtest`'s return computation, not in the weight
helpers. `sma_timing.simulate` / `form4_exit.simulate_form4` are own
open-fill, cash-constrained position replays that already embody both
corrections: entries execute at the day's **open** (so the entry day
credits the intraday move, as v2 does), and `_enter()` sizes to available
cash (`notional = max(cash − cost, 0)`), so a locked holding can never push
exposure over capital. The `held` trajectory they replay comes from the
legacy helpers, but the returns they report are computed from actual
traded positions, not from `run_backtest`.

## Rerun results (portfolio component only, filing-delta studies)

Legacy reproduction: **exact** for both studies — every arm × cost
total return / Sharpe / turnover / max DD matches the saved JSON to
<1e-9, trades exact, selection-differs days match (658 / 648), IC change
recomputed exactly, LOO and delayed-entry sensitivities reproduce exactly.
Opens built from the same cached bars as the closes (0 mismatches,
identical NaN pattern; 0 open fallbacks under v2).

### exp-filing-delta-v1

| arm @10bps | legacy TR | corrected TR | legacy Sharpe → corrected |
|---|---|---|---|
| baseline | +53.86% | **+47.74%** | 0.909 → 0.839 |
| experiment (tilt) | +47.64% | **+43.55%** | 0.952 → 0.893 |
| net diff | −6.22pp | **−4.19pp** | — |

Legacy days over budget (held row-sum > 1.0, summed over the 5 cohorts;
max 3,290 cohort-days): baseline **70** (max row-sum 1.85), experiment
**50** (max 1.88). Even the blended (mean-of-cohorts) weights peaked at
1.68–1.71 — the bug inflated the reported portfolio, not just single
cohorts. Corrected: **0 days over budget**, capital check passes on every
cohort. Trades unchanged (798 / 664). LOO ex-CMG: +13.11pp legacy →
**+14.76pp** corrected. Delayed entry @10bps: +45.58% → **+41.80%**.

### exp-filing-delta-10k-only-v1

| arm @10bps | legacy TR | corrected TR | legacy Sharpe → corrected |
|---|---|---|---|
| baseline | +53.86% | **+47.74%** | 0.909 → 0.839 |
| experiment (tilt) | +25.53% | **+23.42%** | 0.493 → 0.468 |
| net diff | −28.33pp | **−24.32pp** | — |

Legacy days over budget: baseline **70**, experiment **210** (max row-sum
1.85; per-cohort 35/49/38/42/46) — the 10-K tilt churns selections into
locked positions far more often, so the capital bug bit this arm hardest.
Corrected: **0 days over budget**. Trades unchanged (798 / 522). LOO
ex-NVDA: −52.50pp legacy → **−47.87pp** corrected. Delayed entry @10bps:
+23.18% → **+19.81%** (still far below the corrected baseline +47.74%).

## Reading of the changes

- The corrected engine lowers **both** arms (the legacy engine was
  crediting returns on capital that did not exist and skipping the
  t→t+1 move), so the experiment-vs-baseline gap narrows by ~2pp (v1)
  and ~4pp (10k-only) — but in both cases the gap stays negative and
  the DROP conditions still trigger. No verdict flips.
- The 10k-only crater is **not** an artefact of the engine bugs: under
  the corrected engine the tilt still loses ~24pp @10bps.
- The v1 LOO sensitivity still favours the experiment ex-CMG (+14.76pp),
  as it did under legacy (+13.11pp); it does not rescue the verdict
  because the primary IC leg fails and the headline portfolio diff is
  negative.

## Fundamentals challenger (exp-ml-ranker-fundamentals-v1)

Design doc only — **not yet run, no results to rerun** (no results JSON
in `experiments/results/`). Evaluation window Feb 1–Mar 31, 2027 is
reserved and was not touched. Design: challenger vs frozen ranker, same
execution, same costs (0/10/20bps, per-leg). **When it is run, the
portfolio comparison must use the corrected engine (`run_backtest_v2`)**,
so the after-costs comparison is not distorted by the entry-timing and
min-hold capital bugs.
