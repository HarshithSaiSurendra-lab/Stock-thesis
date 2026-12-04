# exp-adaptive-ranker-v1 under the corrected engine (v2) — notes

**Date:** 2026-12-04 · **Window:** preregistered evaluation 2025-08-01..2026-08-17, 262 sessions
(inside the development period; frozen holdout, fresh window, and Feb–Mar 2027
challenger window untouched) · **Driver:**
`experiments/backtest-engine-correction-v1/run_adaptive_ranker_v2engine.py` ·
**Results:** `exp-adaptive-ranker-v1-v2engine.json` (same directory)

## What was done

The A/B/C comparison was rerun with the corrected engine
(`backtest_v2.run_backtest_v2`), holding everything else fixed: A from
`panels["v2"]`, B/C from the **saved** predictions
(`exp-adaptive-ranker-v1-predictions-{b,c}.csv`, 34,846 non-NaN each — nothing
refit or retrained), same `BacktestConfig` (long-only, max 5 positions,
rebalance every 1, min-hold 1), same costs 0/10/20 bps per leg. The opens panel
was built from the raw bars (`frame["open"]`), 262×133, zero missing and zero
non-positive opens (0 open fallbacks in every run). Baselines (SPY +24.28%,
equal-weight universe +26.25%, no cost) are carried forward unchanged from the
saved JSON — they are computed from close-to-close returns and do not use the
engine.

## Step 1 — legacy reproduction: EXACT

Running the legacy engine on the same panels/predictions reproduced the saved
JSON **exactly** on total_return, sharpe, max_drawdown, hit_rate,
avg_daily_turnover, and trades for all 3 arms × 3 costs (e.g. A +10.18% /
−11.72% / −29.28% @0/10/20 bps, Sharpe +0.523, turnover 0.8458, 559 trades;
B −35.41% / −41.47% / −46.96%; C −36.53% / −42.03% / −47.06%). The 6-decimal
rounding in the saved prediction CSVs did not change any top-5 selection.
The corrected numbers below are therefore a clean engine-only comparison.

## Step 2 — legacy days over budget: 0 for every arm

`min_hold_days=1` is a no-op as expected, so the legacy min-hold capital bug
never fires here: held row-sum never exceeded 1.0 on any day, for any arm, at
any cost (max row-sum ≤ 1.0). The v2 capital check likewise reports 0
over-budget days for every arm/cost — the engine change in this rerun is
purely the entry-timing correction, not the capital fix.

## Step 3 — old vs corrected total return

| Arm | @0 bps legacy → corrected | @10 bps legacy → corrected | @20 bps legacy → corrected |
|---|---|---|---|
| A composite v2 | +10.18% → **+4.84%** (−5.34 pp) | −11.72% → **−15.99%** (−4.27 pp) | −29.28% → **−32.71%** (−3.43 pp) |
| B frozen Ridge | −35.41% → **−22.77%** (+12.64 pp) | −41.47% → **−30.01%** (+11.46 pp) | −46.96% → **−36.58%** (+10.38 pp) |
| C retrained Ridge | −36.53% → **−25.51%** (+11.02 pp) | −42.03% → **−31.95%** (+10.08 pp) | −47.06% → **−37.83%** (+9.23 pp) |

The correction moves the arms in **opposite directions**: the composite loses
~3–5 pp while both Ridge arms gain ~9–13 pp. That is the signature of the
timing fix, not noise: the legacy engine credited the close[t+1]→close[t+2]
move and skipped the entry day entirely, while v2 credits the entry day's
intraday (open→close) move. The anti-predictive Ridge picks were apparently
losing more on the skipped/legacy-credited window than on the entry-day
window, and vice versa for the composite's picks. Turnover and trade counts
are identical under both engines (same weights; only the return attribution
changes), e.g. A 0.8458 / 559 trades, B 0.3756 / 251, C 0.3450 / 231 at every
cost. Sharpe and max drawdown move with the returns: A Sharpe +0.523 → +0.298
@0 bps (max DD −11.79% → −14.37%); B Sharpe −1.076 → −0.780; C −1.092 → −0.839.

## Do the prior conclusions change?

**(a) Retraining does NOT beat freezing — UNCHANGED, and the gap widens.**
C−B under the corrected engine: **−2.74 pp @0 bps, −1.94 pp @10 bps,
−1.25 pp @20 bps** (legacy: −1.12 / −0.56 / −0.10 pp). C still loses to B at
every cost level, by roughly 2–12× the legacy margin. The daily-diff
attribution under corrected returns agrees: the loss concentrates on
top-5-differed days (−3.73 pp @0 bps) with a small positive offset on
same-top-5 days (+0.47 pp). Retraining still does not beat freezing.

**(b) Composite A is far better than both Ridge arms — UNCHANGED.**
A−B under the corrected engine: **+27.61 pp @0 bps, +14.02 pp @10 bps,
+3.87 pp @20 bps**; A−C: **+30.35 pp / +15.96 pp / +5.12 pp**. The margin
narrows at higher costs (the Ridge arms gain more from the timing fix than A
loses), but A still beats both Ridge arms by a wide margin at every cost, and
A is the only arm with a positive return at 0 bps (+4.84%).

**(c) Ridge arms are anti-predictive — UNCHANGED (by construction, verified).**
The mean per-date Spearman IC is computed from the predictions, not the
engine, and the predictions are unchanged. Recomputed from the saved
predictions and the same labels: **B −0.0243, C −0.0280** — identical to the
saved values. Both Ridge arms remain anti-predictive.

## Label caveat (read before acting on the corrected numbers)

The Ridge models were trained on the label "20-session excess return from
close[d+1] to close[d+21]" — a label aligned to the **legacy** engine's
timing. The corrected engine credits a different return window (entry at the
open on day t+1; intraday move on the entry day, close-to-close thereafter).
The predictions are therefore optimised for the old label, so the corrected
B/C numbers measure the engine change holding stale predictions fixed; they
are **not** a fair test of what a Ridge retrained on an engine-aligned label
would do. Retraining on a new label would be a design change and was not done
here. The same caveat applies in the other direction to A: the composite was
not trained on this label at all, so its −5.34 pp move is a pure timing effect
on a fixed signal. Any follow-up that retrains on a v2-aligned label needs its
own preregistration.

## Bottom line

No prior conclusion changes. The engine correction is material in magnitude
(up to ~13 pp per arm) but does not reorder anything: A ≫ B > C at every cost,
retraining still loses, and the Ridge arms are still anti-predictive. The
one number that does change qualitatively is A's 0-bps return (+10.18% →
+4.84%): the composite's edge over the +24.28% SPY / +26.25% equal-weight
baselines was already negative under the legacy engine and is more negative
under the corrected one.
