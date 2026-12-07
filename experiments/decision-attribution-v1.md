# Decision attribution v1 — does ATS pick better stocks, or is it the sectors and the timing?

**Experiment:** `decision-attribution-v1` · **Date:** Dec 7, 2026 · **Status:** development-only, train window only
**Driver:** `experiments/decision-attribution-v1/run_decision_attribution.py`
**Output:** `experiments/decision-attribution-v1/decision-attribution-v1.json`
**Series:** `experiments/decision-attribution-v1/series/` (`h7_weights_v3.csv`, `anchor_weights_v3.csv`, `h7_daily_attribution.csv`, `anchor_daily_attribution.csv`)

Builds on the Dec 4 prior report `experiments/attribution-composite-replay-v1.md` (arm A, composite v2). It does not redo that report; it reuses its saved series and adds the sector split, the H7/anchor primary arm, and the leave-one-out tests.

---

## The one conclusion

**Next bottleneck: WEAK STOCK SELECTION.**

H7's within-sector stock picking is positive but fragile and worse than the broad anchor's, while H7's entire edge over the anchor comes from sector allocation. Execution is ruled out (the v3 return is fully explained by the held portfolio's close-to-close returns; the exit/timing residual is ~0). The sector allocation is the driver, not the problem — but it is concentrated in one fold, which is a caveat on the allocation, not a separate bottleneck. The component that is demonstrably weak, on a controlled identical-dates comparison, is the picking.

**Next single experiment: `exp-top5-anchor-selection-v1` — the anchor's signal in H7's top-5 construction.**
Run the anchor's `v3_selection` signal with H7's exact construction (`max_positions=5`, rebal 5, min-hold 10) under v3 on adjusted prices over the same 658-day train window, and decompose it the same way (Brinson, identical dates). Decision metric is the **selection effect and its leave-one-issuer-out robustness**, not total return. Pre-registered pass bar: the top-5 anchor's selection effect exceeds H7's +0.2609 log **and** stays positive after excluding its top 3 contributors. If it passes, the C1c signal is the weak link and a signal replacement or blend is warranted. If it fails (selection no better, or equally fragile), the bottleneck is the top-5 concentration itself, not the signal, and the next step is a broader construction. Development-only, train window, no reserved data, no January change.

---

## The answer to the user's question

**H7's returns mostly reflect WHICH SECTORS it holds, not better stock picking — and it is essentially always invested, so there is no timing effect to speak of.**

- H7 beats the broad anchor by +0.3302 log points (v3 @0bps: H7 +184.16% vs anchor +104.26%). That entire gap is **sector allocation (+0.4120 log)**. H7's within-sector picking is actually **worse** than the anchor's by −0.0940 log.
- H7's own picking (+0.2609 log) is positive, but it does not survive without its top 3 names (NKE, NFLX, AVGO = 101% of it). Without them the selection effect is −0.0120 — zero. The anchor's picking (+0.3549 log) survives excluding its top 5 and stays positive (+0.0916).
- Holding 5 names instead of 20 adds +0.0939 log, and that is mostly **allocation** (+0.0750), not picking (+0.0189). Concentration amplifies the sector bets; it does not improve the picking.
- Neither H7 nor the anchor uses the regime gate, and both are invested on 657 of 658 days (1 flat day each). Regime timing contributes 0 by construction and empirically. There is no "when it trades" effect for H7.
- The composite (arm A) confirms the prior report with the sector split added: the real picks do beat their sectors (+0.0633 log on real-pick days), but the alphabetical fallback on regime-blocked days has selection −0.1728 log, which erases the edge and makes the net selection negative (−0.1095 log). The fallback's damage is in **stock selection**, not sector allocation (its allocation is +0.0417 log).

In short: the picking is real but narrow and fragile; the sector bets are the engine; the timing is a non-factor for H7.

---

## Method

Log-space Brinson decomposition. Each component is the true log return of an actual basket (log of the simple mean — **not** the mean of log returns, which understates a basket's return by the cross-sectional variance drag; for arm A the mean-of-logs EW is +14.5% while the true EW basket is +26.25%). For held weights `w_s(d)` and simple close-to-close returns `r_s(d)`:

| Component | Definition |
|---|---|
| Market `M` | `log(1 + mean_s r_s(d))` — the equal-weight 133-issuer basket |
| Sector-matched `S` | `log(1 + Σ_sector w_sector(d) · R̄_sector(d))` — the portfolio's sector weights, the average stock within each sector |
| Allocation | `S − M` — which sectors it holds |
| Selection | `R_cc − S` — within-sector stock picking, where `R_cc = log(1 + Σ_s w_s(d)·r_s(d))` is the close-to-close portfolio return |
| Execution `Exec` | `log(1 + v3_ret_0bps(d)) − R_cc(d)` — the v3 exit/intraday decomposition vs close-to-close; zero when weights do not change |
| Costs | `log(1 + v3_ret_cost(d)) − log(1 + v3_ret_0bps(d))` |

Summed over days: `log equity (v3, cost) = M + Allocation + Selection + Exec + Costs`. Exact; every closure gap is 0.0000.

**Sector-matching rule (stated before computing):** a symbol's sector is its GICS sector from `sector_map.py` (11 sectors, mapped to sector ETFs). The sector-matched basket holds, in each sector, the equal-weight average of the names in that sector that day. The portfolio's own picks are **included** in their sector average (the leave-the-picks-out variant, which excludes the picks from their sector averages, is reported alongside — it makes the selection effect larger, not smaller, so including the picks is the conservative choice). Sectors are fixed per symbol; returns are that day's closes; no forward-looking information.

**Leave-one-issuer-out (exact):** recompute the whole decomposition with the issuer removed from the portfolio (remaining weights renormalized to sum to 1 each day) **and** removed from its sector's average. "Selection without X" is that recomputation, not a subtraction. Cumulative exclusion (top 1 / 3 / 5) is the same recomputation with the set removed.

**Date blocks:** the 4 walk-forward folds (131 days each) for H7/anchor; calendar quarters for arm A (matching the prior report's split). Leave-one-period-out excludes each block from the summed selection effect.

**Windows:** H7 + anchor on the train window 2024-01-02..2026-08-17 (658 days), adjusted-feature, under v3 (the registered January engine). Arm A on its 262-day eval window 2025-08-01..2026-08-17, from the saved series. No reserved window is read (no frozen holdout, no fresh window, no Feb–Mar 2027). No trading rule changed, no parameter retuned, no new design registered.

**Units:** effect sizes are in **log points × 100** (written as e.g. +0.2609 log = 26.09 log pp). Log points are additive and exact; the simple % is given for the total return. A log point is approximately a percentage point for small moves, but the two diverge for large totals (H7's total is +1.0444 log = +184.16% simple).

**Reproduction gates (all passed, driver exits 1 otherwise):**
- G1 — v2 on adjusted opens/closes + adjusted signals reproduces Check 2 exactly: H7 +160.25/+139.37/+120.15, anchor +81.33/+63.54/+47.49 @0/10/20bps; trades 210/603.
- G2 — v3 reproduces the v3 comparison exactly: H7 +184.16/+161.38/+140.40, anchor +104.26/+84.26/+66.20 @0/10/20bps; trades 210/603.
- G3 — saved arm A series reproduce the prior report: A @0bps +10.18%, EW log +0.2331 (= +26.25% simple), 559 trades, 189 allowed / 73 blocked.

---

## Primary: H7 vs the anchor (658 days, v3, adjusted)

### Decomposition of the total return (log points, 0bps)

| Component | H7 (C1c, top-5) | Anchor (v3, broad) | H7 − anchor |
|---|---|---|---|
| Market (EW basket) | +0.5068 | +0.5068 | 0 |
| Sector allocation | **+0.2760** | −0.1360 | **+0.4120** |
| Within-sector selection | +0.2609 | **+0.3549** | −0.0940 |
| Execution (v3 vs close-to-close) | +0.0007 | −0.0114 | +0.0121 |
| **Close-to-close portfolio (R_cc)** | **+1.0437** | **+0.7256** | +0.3181 |
| **v3 total @0bps (log)** | **+1.0444** | **+0.7142** | **+0.3302** |
| v3 total @0bps (simple) | +184.16% | +104.26% | +79.90 pp |
| v3 total @10bps (simple) | +161.38% | +84.26% | +77.12 pp |
| v3 total @20bps (simple) | +140.40% | +66.20% | +74.20 pp |

Shares of H7's total (log): market 48.5%, allocation 26.4%, selection 25.0%, execution 0.1%. Shares of the anchor's total: market 71.0%, allocation −19.0%, selection 49.7%, execution −1.6%.

The EW basket itself returned +66.0% simple (+0.5068 log) over the window. H7 outperformed it by +0.5376 log; of that outperformance, allocation is 51.3% and selection is 48.5%. The anchor outperformed the EW basket by +0.2074 log — entirely selection (+0.3549) minus a negative allocation (−0.1360).

**The gap, decomposed.** H7 leads the anchor by +0.3302 log. Allocation accounts for +0.4120 of it; selection is −0.0940 against H7; execution is +0.0121. H7's edge is a sector-allocation edge that more than offsets a selection deficit. If H7 had the anchor's sector mix, it would trail the anchor.

### (a) Stock selection

- **H7: +0.2609 log.** Positive — H7's picks beat the average stock in their own sectors on identical dates, at identical costs. But fragile (see leave-one-out below) and inconsistent across periods (see date blocks).
- **Anchor: +0.3549 log.** Larger than H7's, and robust. The anchor's signal picks better within sectors than H7's C1c signal, on the same dates, same universe, same engine, same costs.
- **Clean check (picks excluded from their sector average):** H7's selection rises to +0.3349 log; the anchor's to +0.3935 log. Including the picks in the sector benchmark is the conservative choice and does not create the effect — the picks drag their own sector averages up, so excluding them makes the selection look better. The selection effect is real in both designs; it is stronger and more robust in the anchor.

### (b) Regime timing

**Zero for both H7 and the anchor — by construction and empirically.**

- Neither design uses the regime gate (verified from the signal construction: `c1c_panel` carries no regime mask; `v1_composite` is the unmasked base).
- H7's signal is never all-zero (0 days); the anchor's signal is all-zero on 56 days, but min-hold keeps the portfolio invested. Both hold names on 657 of 658 days (1 flat day each). H7 holds 5 names on 242 days, mean 5.62 names (max 8 — min-hold overlap means "top-5" is 5–8 names in practice). The anchor holds mean 13.91 names (max 62).
- So there is no "when it trades" effect for H7. It is essentially always invested; its returns come from what it holds, not when.
- Descriptive split by the regime mask (411 allowed / 247 blocked days): H7's selection is positive in both regimes (allowed +0.1939, blocked +0.0670). The anchor's selection is strongly positive on allowed days (+0.4805) but negative on blocked days (−0.1256), and its close-to-close return is negative on blocked days (−0.1532) while the market is +0.1201 there. The anchor's signal is regime-sensitive — it loses on blocked days — but since the anchor does not use the gate, that is a property of the signal, not a timing contribution. H7's signal does not show the same regime sensitivity.

### (c) Concentration — top-5 vs top-20 (RECONSTRUCTION)

A diagnostic, not a registered design: the same C1c signal run with `max_positions=20` (rebal 5 / min-hold 10) under v3, 0bps, compared to the registered top-5 on identical dates and prices.

| | Top-5 (H7) | Top-20 | Difference |
|---|---|---|---|
| Close-to-close R_cc (log) | +1.0437 | +0.9498 | **+0.0939** |
| Selection (log) | +0.2609 | +0.2420 | +0.0189 |
| Allocation (log) | +0.2760 | +0.2010 | +0.0750 |
| Trades | 210 | 565 | −355 |
| Mean names held | 5.62 | 18.72 | −13.1 |

Holding 5 names instead of 20 adds +0.0939 log (+25.45 pp simple). **That is mostly allocation (+0.0750), not selection (+0.0189).** Concentration amplifies the sector bets; the within-sector picking is nearly unchanged (top-20 selection +0.2420 vs top-5 +0.2609). So the concentration effect is a sector-concentration effect. It does not make H7 pick better stocks — it makes H7's sector bets bigger.

### (d) Turnover costs

| | H7 | Anchor |
|---|---|---|
| Cost drag @10bps (log) | −0.0836 | −0.1030 |
| Cost drag @10bps (simple pp) | −22.78 pp | −20.00 pp |
| Cost drag @20bps (log) | −0.1672 | −0.2062 |
| Cost drag @20bps (simple pp) | −43.76 pp | −38.06 pp |

Costs are a real, material drag (H7 loses 22.78 pp of its +184.16% at 10bps), but they are a known, bounded drag that applies to both designs and does not change any ranking: H7 leads the anchor at every cost level (gap +79.90 pp @0bps, +77.12 pp @10bps, +74.20 pp @20bps). Costs are not the bottleneck. Note the cost drag is roughly linear in the cost level (H7: −0.0836 log at 10bps, −0.1672 at 20bps — exactly 2×), consistent with `cost_bps` being charged on every weight change.

### The exit-valuation effect, placed correctly

The v2→v3 exit change added +22.01 pp to H7 (+20.72 pp to the anchor) at 10bps. That effect lives **inside** the close-to-close return, not in the execution component: the v3 log return (+1.0444) exceeds the v2 (prior-close) log return (+0.9565) by +0.0879 log, and the close-to-close return (+1.0437) exceeds it by +0.0872 log — essentially the same gap. The prior-close convention failed to capture the overnight-gap return on exits; v3 and the close-to-close return both capture it. It is a real return of the stocks held, correctly attributed to those stocks (selection/allocation/market), not a separate execution edge. The execution residual (+0.0007 H7, −0.0114 anchor) is the net intraday/overnight timing difference between the v3 engine and the close-to-close portfolio, and it is negligible. **Execution is ruled out as the bottleneck.**

---

## Date-block uncertainty (walk-forward folds, 131 days each)

### H7, per fold (log points)

| Fold | Window | Market | Allocation | Selection | Exec | R_cc |
|---|---|---|---|---|---|---|
| fold0 | 2024-07-11..2025-01-16 | +0.0764 | +0.0123 | +0.0026 | −0.0107 | +0.0913 |
| fold1 | 2025-01-17..2025-07-28 | +0.0802 | +0.0010 | **+0.1104** | +0.0140 | +0.1917 |
| fold2 | 2025-07-29..2026-02-03 | +0.1123 | −0.0087 | **−0.0753** | −0.0003 | +0.0284 |
| fold3 | 2026-02-04..2026-08-12 | +0.1317 | **+0.1774** | +0.0073 | +0.0018 | +0.3163 |
| **Total** | | **+0.5068** | **+0.2760** | **+0.2609** | **+0.0007** | **+1.0437** |

- **Selection is positive in only 2 of 4 folds** (fold1 strongly at +0.1104; fold0 marginally at +0.0026), negative in fold2 (−0.0753), ~0 in fold3 (+0.0073). It is not a consistent per-period effect.
- **Allocation is concentrated in one fold:** fold3 contributes +0.1774 of the +0.2760 total (64.3%). In the other three folds allocation is ~0 (+0.0123, +0.0010, −0.0087). The sector edge is a recent, single-fold phenomenon in this window. That is a caveat on the allocation, not a separate bottleneck — but it means the allocation edge has not been shown to repeat across periods.
- The market is positive in every fold (the rising market is the largest single component in every fold except fold3, where allocation exceeds it).

### Anchor, per fold (log points)

| Fold | Market | Allocation | Selection | Exec | R_cc |
|---|---|---|---|---|---|
| fold0 | +0.0764 | −0.0607 | +0.0254 | +0.0085 | +0.0411 |
| fold1 | +0.0802 | −0.0458 | −0.0426 | −0.0388 | −0.0082 |
| fold2 | +0.1123 | −0.0323 | +0.0942 | −0.0169 | +0.1743 |
| fold3 | +0.1317 | −0.0978 | +0.0699 | −0.0032 | +0.1038 |
| **Total** | **+0.5068** | **−0.1360** | **+0.3549** | **−0.0114** | **+0.7256** |

- The anchor's allocation is **negative in all 4 folds** — its sector mix is a consistent drag, not a one-period artifact.
- Its selection is positive in 3 of 4 folds (fold0, fold2, fold3) and negative only in fold1. More consistent than H7's.

---

## Does one issuer or one period drive the result?

### Leave-one-issuer-out (exact recomputation)

**H7 — selection +0.2609 log; top contributors:**

| Issuer | Contribution to selection (log) |
|---|---|
| NKE | +0.1214 (46.5% of the selection effect) |
| NFLX | +0.0781 |
| AVGO | +0.0644 |
| ADBE | +0.0489 |
| ABT | +0.0471 |

- Excluding NKE alone: selection +0.1394 (still positive).
- **Excluding the top 3 (NKE + NFLX + AVGO): selection −0.0120 — the effect disappears.** The top 3 contribute 101.1% of the selection effect.
- Excluding the top 5: selection −0.1478 (clearly negative).
- 41 issuers contribute positively, 30 negatively, of 71 ever held. The breadth is there, but the net effect rests on 3 names.

**Anchor — selection +0.3549 log; top contributors:** NVDA +0.0675, CMG +0.0603, MU +0.0490, GE +0.0340, SNOW +0.0299.

- Excluding the top 1: +0.2874. Excluding the top 3: +0.1656. **Excluding the top 5: +0.0916 — still positive.** The anchor's selection survives removing its five best names. 50 issuers positive, 47 negative, of 97 ever held.

The contrast is the point: H7's selection is a 3-name effect; the anchor's is broad-based. H7's picking does not have the breadth to survive losing its best names.

### Leave-one-period-out (exclude each fold from the selection effect)

- H7: excluding fold0 +0.2583; fold1 +0.1505; fold2 +0.3362; fold3 +0.2536. Positive in every case — no single fold drives the selection effect (no single fold is more than +0.1104). The selection effect is period-robust but issuer-fragile.
- Anchor: excluding fold0 +0.3294; fold1 +0.3975; fold2 +0.2607; fold3 +0.2849. Positive in every case.

---

## Secondary: arm A (composite v2, 262 days) — the prior report, with the sector split

Reconstruction: the **saved** arm-A weights applied to **adjusted** closes for the eval window (the same saved-weight replay method as the Dec 6 ownership correction). The weights are from the legacy engine on the raw signal; the returns are recomputed on adjusted prices. The raw-price decomposition is shown alongside for comparability with the prior report.

| Component (log) | Adjusted prices | Raw prices (prior report's basis) |
|---|---|---|
| Market (EW basket) | +0.2721 | +0.2331 |
| Sector allocation | −0.0572 | −0.0710 |
| Within-sector selection | **−0.1095** | −0.0785 |
| Close-to-close portfolio (R_cc) | +0.1055 | +0.0837 |
| Engine total @0bps (log) | +0.0970 (raw) | +0.0970 |

Arm A underperformed the market (R_cc +0.1055 vs market +0.2721) because of **both** negative selection (−0.1095) and negative allocation (−0.0572). The market is the dominant component; arm A captured only a fraction of it.

**The prior report's finding, now split by component.** On the 73 alphabetical-fallback days (regime-blocked days, when the signal is all-zero and the engine holds the first 5 names alphabetically) vs the 189 real-pick days:

| | Alphabetical days (73) | Real-pick days (189) |
|---|---|---|
| Selection (log) | **−0.1728** | **+0.0633** |
| Allocation (log) | +0.0417 | −0.0988 |
| R_cc (log) | −0.0379 | +0.1434 |

The real picks **do** beat their sectors (+0.0633). The alphabetical fallback has selection −0.1728, which erases the edge and makes the net selection negative (−0.1095). **The fallback's damage is in stock selection, not sector allocation** (its allocation is +0.0417 — the alphabetical names happened to have a better sector mix than the real picks). This confirms the Dec 4 finding and localizes it: the fallback picks bad stocks, not bad sectors.

- Arm A's negative selection is broad-based, not one issuer: 36 issuers positive, 46 negative, 82 ever held. Removing the best contributors makes it more negative (excl top 1: −0.1886; excl top 3: −0.3064; excl top 5: −0.3776). The top contributors (AMAT +0.0791, AEP +0.0495, AAPL +0.0466) were the only thing keeping selection from being worse.
- Selection is negative in 3 of 5 quarters (Q4-2025 −0.0344, Q2-2026 −0.0567, Q3-2026-partial −0.0544) and positive in 2 (Q3-2025-partial +0.0131, Q1-2026 +0.0230). Leave-one-quarter-out: still negative in every case (−0.1226 to −0.0527). The negative selection is persistent, not one bad quarter.
- Regime split (adjusted): selection allowed −0.0334, blocked −0.0761 — negative in both regimes, worse on blocked days. R_cc allowed +0.1967, blocked −0.0912: arm A lost money on blocked days while the market was positive. That is the regime gate's fallback at work.

---

## Caveats and limitations

- **Train window, in-sample.** H7 and the anchor were developed on this 658-day window. The decomposition describes what happened in-sample; it is not an out-of-sample claim. The January fresh-validation gate (not read here) is the out-of-sample test. Nothing here changes January.
- **Fixed 133-issuer universe, survivorship-biased, membership unverified per date.** The EW basket and the sector averages are the 133-issuer 2026 seed list. A name that left the universe mid-window still appears in the basket for the whole window. This biases the market benchmark and the sector averages, in an unknown direction.
- **Log space.** Effect sizes are log points. They are exact and additive, but they are not simple percentage points for large totals. The simple % is given for totals only.
- **One unmapped symbol.** 1 of 134 symbols has no GICS sector in `sector_map.py` and sits in an UNMAPPED bucket. It is a negligible weight; it does not move any component.
- **Allocation concentrated in one fold.** H7's allocation (+0.2760) is 64% fold3. The sector edge has not been shown to repeat across periods in this window. Treat the allocation as a recent, single-fold phenomenon until the fresh window says otherwise.
- **Selection concentrated in three names.** H7's selection does not survive excluding NKE/NFLX/AVGO. The anchor's does. This is the finding that names the bottleneck.
- **Arm A is a reconstruction.** Its weights are saved (recorded), but its returns are recomputed on adjusted prices. The raw-price decomposition is shown alongside; the conclusion (negative selection, fallback-driven) is the same on both bases.

---

## Files

- Report: `experiments/decision-attribution-v1.md` (this file)
- Driver: `experiments/decision-attribution-v1/run_decision_attribution.py`
- Results JSON: `experiments/decision-attribution-v1/decision-attribution-v1.json`
- Series: `experiments/decision-attribution-v1/series/h7_weights_v3.csv`, `anchor_weights_v3.csv`, `h7_daily_attribution.csv`, `anchor_daily_attribution.csv`
- Sources reused: `experiments/attribution-composite-replay-v1/` (saved arm-A series), `experiments/backtest-engine-correction-v2-ownership/adjusted_bars/` (134 adjusted bar files), `experiments/h7-adjusted-rebuild-v1/` (Check 2 driver), `experiments/next-open-exit-comparison-v1/` (v3 figures), `sector_map.py` (11 GICS sectors)

Not committed, not logged to the Sheet, registry, or PROGRESS.md — the parent logs after verifying.
