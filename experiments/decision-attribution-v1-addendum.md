# Decision attribution — follow-up addendum v1

**Addendum to `decision-attribution-v1.md`. Development-only, train window only. No reserved window read. No trading rule changed, no parameter retuned, no new design registered. `exp-top5-anchor-selection-v1` NOT started.**

Driver: `experiments/decision-attribution-v1-addendum/run_addendum.py`.
Outputs: `experiments/decision-attribution-v1-addendum/decision-attribution-v1-addendum.json`
and `experiments/decision-attribution-v1-addendum/series/`.

## Lead answer: INSUFFICIENT EVIDENCE

**On dates when ATS made genuine picks, the picks did NOT beat sector- and exposure-matched alternatives after costs by an amount distinguishable from noise — for either arm.** The point estimates are positive for H7 and the anchor and negative for arm A, but every confidence interval is wide and includes zero (and large negatives), every t-statistic is far below conventional significance, and the per-fold / per-quarter pattern is unstable. The sample cannot distinguish stock-picking skill from noise. Nothing here supports a claim of picking skill, and nothing here supports dropping a design on picking grounds either — the evidence is simply too thin.

| Arm | Benchmark | Gross (0bps) | Cost @10bps/leg | Net @10bps/leg | Cluster SE | t | 95% CI | Decision dates |
|---|---|---|---|---|---|---|---|---|
| H7 | sector | +0.2609 log (+29.81 pp) | −0.0836 | **+0.1773 log (+19.40 pp)** | 0.2927 | 0.61 | [−0.3963, +0.7510] | 132 |
| H7 | exposure | +0.4419 log (+55.57 pp) | −0.0836 | **+0.3583 log (+43.09 pp)** | 0.2929 | 1.22 | [−0.2157, +0.9324] | 132 |
| Anchor | sector | +0.3549 log (+42.60 pp) | −0.1030 | **+0.2518 log (+28.64 pp)** | 0.2308 | 1.09 | [−0.2006, +0.7043] | 132 |
| Anchor | exposure | +0.3264 log (+38.59 pp) | −0.1030 | **+0.2233 log (+25.02 pp)** | 0.2619 | 0.85 | [−0.2899, +0.7366] | 132 |
| Arm A (real picks) | sector | +0.0633 log (+6.53 pp) | −0.2034 | **−0.1401 log (−13.07 pp)** | 0.1101 | −1.27 | [−0.3560, +0.0758] | 37 |
| Arm A (real picks) | exposure | +0.1813 log (+19.88 pp) | −0.2034 | **−0.0221 log (−2.19 pp)** | 0.1135 | −0.19 | [−0.2445, +0.2003] | 37 |

"Net" is the genuine-pick selection effect net of the costs incurred on genuine-pick dates (see Cost attribution below), at 10bps per leg; "gross" is the same effect at 0bps for reference. Simple pp = exp(log) − 1, the same quantity in different units.

Three facts that sharpen the "insufficient evidence" verdict:

1. **H7's picking edge is not present in the most recent year.** Restricted to the arm-A window (2025-08-01..2026-08-17, 53 decision dates), H7's sector-matched selection is **−0.0318 log gross, −0.0646 log net, t = −0.28** (exposure net +0.1291). H7's full-window selection (+0.2609) comes entirely from the earlier period (2024-01-02..2025-07-31: +0.2927); the last 12 months are negative. A picking edge that is absent in the most recent year is not a basis for a skill claim.
2. **The per-fold / per-quarter pattern is unstable.** H7's net selection by walk-forward fold is positive in only **1 of 4 folds** (fold0 −0.0159, fold1 +0.0925, fold2 −0.0909, fold3 −0.0088). The anchor's is positive in 3 of 4 folds (fold0 +0.0043, fold1 −0.0641, fold2 +0.0753, fold3 +0.0487) but its t-statistic is still 1.09. Arm A's net selection by quarter is positive in only **2 of 5 quarters** (Q3-2025-partial −0.0317, Q4-2025 −0.0708, Q1-2026 +0.0356, Q2-2026 +0.0083, Q3-2026-partial −0.0815).
3. **Costs are the difference between a positive gross and a negative net for arm A.** Arm A's real picks select positively before costs (+0.0633 log sector, +0.1813 log exposure) but the genuine-pick turnover cost (−0.2034 log) overwhelms both, leaving the net negative under either benchmark. For H7 and the anchor the gross is large enough that the net stays positive, but the uncertainty swamps it.

### The single most useful observation to collect next

**The January fresh-validation gate's selection decomposition for H7 on the fresh window (Nov 16–Dec 31, 2026), computed the same way** — H7's genuine-pick selection net of costs, with its cluster standard error, on dates the model has never seen. It is the same design, the same metric, on out-of-sample data, and it directly tests whether H7's picking edge persists where it has not been measured before. (The gate is already registered; this is the selection decomposition of its output when it is read in January, not a new experiment.)

## Methods (stated before computing)

**Genuine picks.** Arm A on its 189 real-pick days (not the 73 alphabetical-fallback days); H7 on all its 658 days (its signal is never all-zero, so all its days are genuine picks). The anchor is shown alongside on identical dates (its signal is all-zero on 56 days, but min-hold keeps it invested in genuine picks — it never holds the alphabetical fallback, which is an arm-A-only construct). Train window for H7/anchor: 2024-01-02..2026-08-17 (658 days). Arm A: 2025-08-01..2026-08-17 (262 days), from its saved series only.

**Sector-matched alternative.** The sector-matched basket from the main report: each pick's sector average (leave-picks-in, the conservative choice), the same Brinson decomposition. Reproduction gates re-verify the Brinson totals against the main report before any new figure is computed (all pass).

**Exposure-matched alternative.** For each held symbol on each day, the benchmark is the equal-weighted mean simple return of the same-sector symbols (excluding the pick itself) whose trailing-60-day market beta (vs the equal-weighted universe basket) is within ±0.3 **and** whose trailing-60-day realised volatility is within ±50% (relative). Beta and volatility use data up to day *d−1* only (no lookahead); trailing 60 trading days, minimum 40 observations. When no symbol matches, the benchmark falls back to the sector average for that pick. Fallback rates on held symbol-days: H7 19.7% (the first 60 days have no trailing beta by construction), anchor 14.2%, arm A 8.4%. The exposure benchmark excludes the pick (unlike the sector benchmark, which includes it); the leave-picks-out sector figure from the main report is the bridge between the two — H7's exposure gross (+0.4419) exceeds its leave-picks-out sector gross (+0.3349) by +0.1070 (the beta/vol-matching effect), while the anchor's exposure gross (+0.3264) is *below* its leave-picks-out figure (+0.3935) by −0.0671. So the tighter benchmark flatters H7 and penalises the anchor; the verdict does not depend on which benchmark is used.

**Cost attribution (symbol-level |Δw| split).** The backtest charges `cost_bps` on every weight change. The day's log cost is split between "genuine" and "fallback" by the simple-cost shares: a weight change is attributed to the fallback if it is part of a fallback holding (the alpha-day entry, or the exit on a transition day); otherwise it is genuine — including an alphabetical-five symbol held as a genuine pick on a real day, and including the cost of *closing* genuine picks on the first alpha day of each episode (that closing cost belongs to the genuine picks, so it is charged to the genuine total). Cross-check: the weights-based simple cost total (0.2216) equals the log-cost total (−0.2216) to 4 decimals at full precision (−0.221564 vs 0.221600, difference 0.000036 — a rounding-level coincidence of small daily returns, not an identity). Split: genuine −0.2034 log (simple 0.2034), fallback −0.0182 log (simple 0.0182). The day-attributed alternative (charging each day's whole cost to whichever holding the day belongs to) gives arm A's net as −0.1406 log, agreeing with the symbol-attributed −0.1401 within 0.0005 — the attribution choice does not move the answer.

**Uncertainty.** Cluster-robust standard error, clusters = governing genuine rebalance decision dates (every 5th session for H7/anchor; the most recent genuine rebalance for arm A, since min-hold can carry picks across a zero-signal rebalance). SE = sqrt(n) × sd(cluster sums); 95% CI = total ± 1.96 × SE. A 10-day-block SE (two rebalance cycles = the min-hold horizon) is the sensitivity: H7 sector t = 0.59 (block SE 0.3016), anchor sector t = 1.20 (0.2106), arm A sector t = −1.31 (0.1072); exposure block-10 t's are 1.12 / 0.95 / −0.23 respectively. The block SE agrees with the cluster SE in every case — the dependence structure does not rescue the t-statistics.

**Decision-date counts.** Distinct rebalance/decision dates on which genuine picks were made, not days: H7 132, anchor 132, arm A 37 genuine (of 53 rebalance dates; 16 fallback), H7 on the arm-A window 53. The cluster counts equal the decision-date counts by construction (one cluster per governing decision date).

## Fallback vs cash — a separate diagnostic

**Cash is a DEVELOPMENT DIAGNOSTIC, not a replacement January base.** This comparison does NOT propose changing the January base (which holds the alphabetical five on blocked days). It is only a diagnostic for understanding what the fallback contributed.

On the 73 blocked days (10 fallback episodes, the longest 48 days, 2026-03-02..2026-05-07), the alphabetical five (AAPL, ABBV, ABT, ADBE, AEP, 0.2 each) lost money against cash (0% return, no costs) under either measure of its return:

| Measure | Gross return | Entry cost | Exit cost | Round-trip vs cash |
|---|---|---|---|---|
| Brinson calendar (alpha days) | −0.0379 log | −0.0088 | −0.0094 | **−0.0561 log (−5.45 pp)** |
| Engine-aligned holding period (the money actually earned while holding the five) | −0.1171 log (adjusted) | −0.0088 | −0.0094 | **−0.1353 log (−12.65 pp)** |

The two measures differ because of a 1-day alignment. The Brinson pairs each alpha day's weights with the return *on* that day (the previous day's close to that day's close); the engine credits the weights held on a day with the return *from* that day to the next. The fallback's holding periods start on the alpha days and end the day after the last alpha day of each episode, so the holding-period return includes the five's return on the day after each episode and excludes the return on the day before it. Those boundary days account for −0.0792 log of the gap; raw-vs-adjusted prices account for only −0.0038 (the legacy engine's raw-price alpha return at 0bps is −0.1209 vs −0.1171 adjusted). The legacy engine's @10bps alpha-day sum (−0.1385 log) is on the raw-price, holding-period basis and already includes the entry cost plus the cost of closing the genuine picks on the first alpha day (−0.0088); adding the fallback exit cost (−0.0094) and removing the genuine closing cost gives the same −0.1353 holding-period round-trip on adjusted prices.

The headline is the holding-period figure: **the fallback cost about 13 pp against cash over the 73 blocked days** (about 5.5 pp on the calendar-day measure). Either way it lost money. The main report's fallback *selection* (−0.1728 log vs its sector benchmark) is a different quantity — a selection effect, not an absolute return — and is not directly comparable to either absolute figure here.

## Modeled turnover costs vs observed execution costs

These are **not the same thing** and must not be conflated.

**Modeled turnover costs (what the backtest charges).** `cost_bps` charged on every weight change — a per-leg charge, so at 10bps a round trip costs ~20bps. It is a model input, not a measurement. Totals at 10bps/leg: H7 −0.0836 log over 658 days; arm A −0.2216 log over 262 days (genuine −0.2034, fallback −0.0182). The modeled cost is what turns arm A's positive gross selection into a negative net. It is not an observed cost and must not be presented as one.

**Observed execution costs (what actually happened).** Exactly one paper fill and two fresh spread observations exist:

- **One-shot fill, Dec 2, 2026:** 1 paper share of F, limit buy at $11.79, submission midpoint $12.0350 (bid 12.03 / ask 12.04, fresh, age 0.0s), filled at $11.79 at 11:38:15 a.m. ET (broker order `7b9b12b9-6888-475e-8b39-4c98bd53ab5e`). Fill vs midpoint **−203.6 bps** — a limit discount (the order was placed at 0.98× the midpoint and filled at its limit), *not* a market-order execution cost. n = 1.
- **Fresh IEX quoted spreads for F:** Dec 1, 2026 09:35 ET open, bid 12.18 / ask 12.19 → **8.21 bps**; Dec 2, 2026 10:19 ET one-shot decision time, bid 12.03 / ask 12.04 → **8.31 bps**. n = 2, one symbol (F), same week. Not a universe spread estimate.
- **B19 decision-time spreads in production: zero.** B19 logs `quoted_spread_bps` at decision time, but the regime gate stops every production daily run before any quote is requested (verified in the Dec 4, 2026 decision log: `quote_snapshot` status `'quote_not_requested'`). No decision-time spread has ever been logged in production.
- Stale/invalid quotes are not spread observations: Nov 30, 2026 16:11 ET, SPY ~601 bps and NVDA ~1184 bps (both stale, 16:00 close stamp, age ~674s); F at 16:10 ET, ask $0.00, invalid; Dec 1 07:59 ET pre-market, the same stale F quote (age ~16h).

**Verdict: the observed sample (n = 1 fill, n = 2 fresh spreads on one symbol, zero production decision-time spreads) is far too small to estimate an execution cost.** The modeled 10bps/leg cost cannot be validated or refuted from it, and the modeled cost must not be presented as if it were observed.

## Sensitivity: engine-aligned (forward) returns

Recomputing the headline selections with the engine's forward alignment (weights held on day *t* credited with the return from *t* to *t+1*, instead of the Brinson's return on day *t*) moves every figure down slightly and leaves the verdict unchanged:

| Arm | Brinson net @10bps | Forward net @10bps |
|---|---|---|
| H7 | +0.1773 log (+19.40 pp) | +0.1438 log (+15.47 pp) |
| Anchor | +0.2518 log (+28.64 pp) | +0.2440 log (+27.63 pp) |
| Arm A (real picks) | −0.1401 log (−13.07 pp) | −0.1544 log (−14.31 pp) |
| Fallback round-trip vs cash | −0.0561 log (−5.45 pp) | −0.1353 log (−12.65 pp) |

The fallback's forward round-trip is the holding-period figure from the previous section. The selection differences are boundary-day effects (the first and last days of the window, and the alpha-episode boundaries for arm A). Under either alignment, no arm's net selection is distinguishable from noise.

## Reproduction

- All reproduction gates pass: H7 and anchor Brinson totals reproduce the main report exactly (selection/allocation/market/R_cc within 0.0005); arm A Brinson selection reproduces (−0.1095 vs −0.1095).
- Cluster SEs recomputed independently from the saved daily series match the JSON exactly (H7 sector t = 0.61, anchor 1.09; H7 exposure t = 1.22, anchor 0.85, arm A exposure t = −0.19).
- Arm A cost cross-check: weights-based simple cost total 0.2216 = log-cost total −0.2216 (full precision −0.221564 vs 0.221600).
- H7's selection on the arm-A window (−0.0318) and pre-window (+0.2927) sum to the full-window +0.2609 up to rounding.
- The legacy-vs-Brinson alpha gap (−0.0830) decomposes exactly: off-by-one −0.0792 + raw-vs-adjusted −0.0038.
- No reserved window read. No new trading rule, no parameter change, no retuning, no new design registered.
