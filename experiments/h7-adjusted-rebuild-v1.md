# H7 adjusted-feature rebuild v1 — what changed, and what decision it supports

**Date:** 2026-12-06. **Status:** draft, uncommitted. **Scope:** TRAIN ONLY
(2024-01-02..2026-08-17, 658 days). The frozen holdout (Aug 18–Nov 13,
2026), the fresh window (Nov 16–Dec 31, 2026), and the Feb–Mar 2027
challenger window were NOT read, rerun, or retuned. No Sheet, registry,
or PROGRESS.md entry was written; the parent logs after verifying.

This is development-only check 2 (user authorized Dec 6, 2026). It is
the follow-up to the Dec 6 ownership report
(`experiments/backtest-engine-correction-v2-ownership.md`), whose §6
(feature contamination) flagged that split artifacts poison the
momentum/RSI features for weeks after the split, and whose saved-weight
replay corrected the RETURNS given the selection but did NOT re-select.
This rebuild re-selects: it rebuilds the FEATURES (RSI, momentum,
drawdown, etc.) from split/dividend-adjusted prices
(Alpaca `Adjustment.ALL`) and reruns H7 (C1c reversion-RSI) and its
comparison baseline (anchor v3) on those features. Parameters frozen:
H7 rebal 5 / min-hold 10 / max-pos 5; anchor v3 the same; the C1c signal
definition; the v3 selection. The driver is
`experiments/h7-adjusted-rebuild-v1/run_h7_adjusted_rebuild.py`;
results in `h7-adjusted-rebuild-v1.json`.

## Lead — what changed, and which decision, if any, it supports

**What changed (the headline).** H7's selections change on **558 of
658 days (84.8%)** — on a differing day, **4.35 of the 5 names change**
on average (the top-5 are almost entirely different). And H7's return
does not merely survive the rebuild — it **grows**: the adjusted-feature
H7 return is **+139.37% @10bps**, vs **+95.96%** for the Dec 6
saved-weight replay and **+65.37%** for the Dec 4 v2-on-raw figure.
That is **145% of the saved-weight figure** and **213% of the v2-raw
figure**. The anchor v3's return roughly survives: **+63.54% @10bps**
adjusted-feature, vs **+66.29%** saved-weight (96%) and **+57.93%**
v2-raw (110%). So the H7-minus-anchor gap widens from **+29.67pp**
(saved-weight) to **+75.83pp** (adjusted-feature) at 10bps — and from
+27.36pp to +78.92pp at 0bps, +31.37pp to +72.66pp at 20bps. H7's
absolute bar (net10 > 40%, WF ≥ 3/4) **still clears, and by more**:
net10 +139.37% (was +65.37% v2-raw), WF **4/4** (was 3/4).

**Which decision, if any, does that evidence support?** The evidence
strengthens H7's TRAIN case — the bar clears by a wider margin and the
walk-forward improves to 4/4. But it supports **no decision on its
own**, and this report makes none:
- The **engine-adoption decision is on hold** (user, Dec 6, 2026).
  This rebuild uses the v2 engine, but it does not adopt v2 for
  January and does not re-register the base, the gate reader, or the
  runbook.
- **H7's January candidacy is the user's decision.** The rebuild does
  NOT promote H7 and does NOT change the January base. H7 enters
  January as before (its bar cleared); the rebuild only changes how
  strong the train evidence behind that bar is.
- **H3 gets no promotion on this evidence.** H3 is a different design
  (the lazy-veto); it still trails its anchor by 4.42pp at 10bps on
  the Dec 6 evidence, and this rebuild says nothing about H3.

In short: the rebuild says H7's train return was UNDERSTATED by the
raw features (the fake split signals were dragging it down), not
overstated. But whether that changes H7's January standing is the
user's call, and the engine adoption stays on hold.

## Correction — the Ridge summary (Dec 6 report)

The user asked to correct the Ridge summary. Verified from the Dec 6
adjusted table (`ownership-replay-v1.json`, adaptive ranker arms):

- **Retraining still loses.** C−B = −2.58pp @0bps, **−1.66pp @10bps**,
  −0.88pp @20bps (C is behind B at every cost). The closure (completed
  exploratory, no promotion, no shadow) stands unchanged.
- **But frozen B beats composite A at 10 and 20 bps in the adjusted
  table.** A (composite v2) adjusted: −13.58% @10bps, −30.77% @20bps.
  B (frozen Ridge) adjusted: **−13.06% @10bps, −21.22% @20bps.**
  So B beats A by **+0.52pp @10bps** and **+9.55pp @20bps**. At 0bps A
  still leads (+7.86% vs B −4.08%). The Dec 6 report's "A still leads
  by far" was the 0bps reading; at 10 and 20 bps the frozen Ridge is
  ahead. This does not change the retraining verdict (C still loses to
  B) and does not revive the Ridge — B and C are both far behind A at
  0bps and both deeply negative after costs — but the summary is
  corrected as the user asked.

## §1. How many selections change (a)

Method: the engine's own selection logic (`backtest.signal_to_weights`,
max_positions 5 for H7 / 60 for the anchor, rebal 5, long-only) applied
to the raw-feature signal panel and to the adjusted-feature signal
panel, per day. A "pick" is a symbol with a positive target weight
that day. The count is over all 658 train days; the rebalance-date
count is over the 132 rebalance dates (every 5th day, the dates the
picks can actually change).

| Design | Days differ | Rebalance dates differ | Avg names changed (differing days) | Avg names changed (all days) | Max one day |
|---|---|---|---|---|---|
| H7 (top 5) | **558 / 658 (84.8%)** | **112 / 132 (84.8%)** | **4.35 of 5** | 3.69 | 10 (a completely disjoint top-5) |
| Anchor v3 (selected set, up to 60) | **423 / 658 (64.3%)** | **85 / 132 (64.4%)** | **11.63** | 7.48 | 63 |
| Anchor v3, sensitivity (adjusted volume) | 523 / 658 (79.5%) | 105 / 132 (79.5%) | 10.07 | 8.00 | 63 |

Reading it: H7's top-5 are almost entirely different on 85% of days.
On a differing day, 4.35 of the 5 names change — the adjusted features
pick a nearly disjoint set. The anchor's selected set changes on 64%
of days, by ~12 names on a differing day (out of a set that averages
~20 names). The anchor's sensitivity (adjusted volume) changes MORE
selections than the primary (523 vs 423 days) yet its return is nearly
the same (see §2) — the anchor's return is robust to the volume
source even though the picks differ.

**Where the changes concentrate.** In the 30 days after EVERY one of
the 13 split/spin-off events, H7's picks differ on **100% of days**
(12 of 13 events; PANW is 84%). That is the feature-contamination
mechanism from the Dec 6 report §6, confirmed directly: the raw
features are poisoned for weeks after a split, so the picks change
there first. But the changes are NOT confined to split windows — even
far from any split the picks differ ~74% of the time. That is the
dividend adjustment: adjusted prices are total-return prices, so they
differ from raw prices for every symbol at every date (the cumulative
dividends), and the cross-sectional z-scores shift everywhere. Both
effects move the picks; the split effect is the sharpest, the dividend
effect is the pervasive one.

## §2. How much of H7's reported return survives (b)

All figures are total return over the train window. Costs are per-leg,
as labelled. "v2-raw" is the Dec 4 corrected-engine figure; "saved
weights" is the Dec 6 replay (adjusted prices, RAW-feature selections);
"adjusted feature" is this rebuild (adjusted prices AND adjusted
features — the selections change).

### H7 (C1c reversion-RSI)

| | @0bps | @10bps | @20bps | Sharpe @10bps | Trades | WF | Max DD @10bps |
|---|---|---|---|---|---|---|---|
| Legacy (raw) | +77.22% | +64.06% | +51.87% | — | 198 | — | — |
| v2-raw (Dec 4) | +78.74% | **+65.37%** | +52.99% | 0.736 | 198 | 3/4 | −22.69% |
| Saved weights (Dec 6) | +111.80% | **+95.96%** | +81.29% | 1.062 | 198 | 3/4 | −15.45% |
| **Adjusted feature (this rebuild)** | **+160.25%** | **+139.37%** | **+120.15%** | **1.380** | **210** | **4/4** | **−18.73%** |

H7's return does not merely survive — it **grows by +43.41pp @10bps**
over the saved-weight replay (145% of it) and by **+74.00pp** over
v2-raw (213% of it). At 0bps the gain over saved-weight is +48.45pp
(143%); at 20bps +38.86pp (148%). The Sharpe improves (0.736 →
1.380 @10bps), the walk-forward improves (3/4 → 4/4, median fold
Sharpe 1.824 @10bps), and the trade count rises slightly (198 → 210).
The max drawdown is worse than the saved-weight replay (−18.73% vs
−15.45% @10bps) but better than v2-raw (−22.69%).

Why it grows: H7 is a mean-reversion design — it buys oversold names
(RSI < 30). On raw prices a split creates a FAKE oversold signal
(RSI crashes below 30, momentum ≈ −0.5 — verified in §3), so the
raw-feature H7 buys stocks right after a split, mistaking a corporate
action for a dip. Those fake entries underperform. Removing them (by
rebuilding the features on adjusted prices) removes the drag, and the
return rises. The saved-weight replay kept those fake picks (it only
fixed the prices), so it understated H7. The adjusted-feature rebuild
is the first H7 number that reflects genuinely oversold picks.

### Anchor v3 (H7's comparison baseline)

| | @0bps | @10bps | @20bps | Sharpe @10bps | Trades | WF | Max DD @10bps |
|---|---|---|---|---|---|---|---|
| Legacy (raw) | +110.20% | +85.48% | +63.64% | — | 444 | — | — |
| v2-raw (Dec 4) | +75.16% | **+57.93%** | +42.38% | 1.109 | 444 | 3/4 | −25.47% |
| Saved weights (Dec 6) | +84.44% | **+66.29%** | +49.92% | 1.246 | 444 | 3/4 | −25.61% |
| **Adjusted feature (primary, raw volume)** | **+81.33%** | **+63.54%** | **+47.49%** | **0.972** | **603** | **4/4** | **−24.97%** |
| Adjusted feature, sensitivity (adjusted volume) | +79.79% | +61.79% | +45.58% | — | 604 | 4/4 (@0/10), 3/4 (@20) | — |

The anchor's return **roughly survives**: +63.54% @10bps adjusted-
feature vs +66.29% saved-weight (**96%**, −2.75pp) and vs +57.93%
v2-raw (**110%**, +5.61pp). At 0bps it is 96% of saved-weight
(−3.11pp); at 20bps 95% (−2.43pp). The trade count rises sharply
(444 → 603) — the adjusted composite selects more names more often —
and the WF improves to 4/4 (from 3/4), but the Sharpe falls (1.109 →
0.972 @10bps). The anchor's sensitivity (adjusted volume instead of
raw volume) gives +61.79% @10bps — only **1.75pp** below the primary
— so the volume source does NOT materially change the anchor's return,
even though it changes the selections more (523 vs 423 differing days).
The anchor's return is robust to the volume feed; H7's is not
applicable (H7 uses no volume — see §4).

### The H7-minus-anchor gap

| | @0bps | @10bps | @20bps |
|---|---|---|---|
| v2-raw (Dec 4) | +3.58pp | **+7.44pp** | +10.61pp |
| Saved weights (Dec 6) | +27.36pp | **+29.67pp** | +31.37pp |
| **Adjusted feature (this rebuild)** | **+78.92pp** | **+75.83pp** | **+72.66pp** |

The gap widens by ~+46pp at 10bps (and ~+52pp at 0bps, ~+41pp at
20bps) when the features are rebuilt. H7 was already ahead of its
anchor on the saved-weight replay; on adjusted features it is ahead by
a much wider margin. The widening comes almost entirely from H7's
return growing (+43.41pp) while the anchor's roughly holds (−2.75pp).

### H7's absolute bar — still clears, by more

H7's bar is absolute: `net10 > 40% and WF >= 3/4`. On the
adjusted-feature rebuild: **net10 +139.37%** (bar: > 40%) and **WF
4/4** (bar: ≥ 3/4). **PASSES.** It cleared before (v2-raw net10
+65.37%, WF 3/4); it clears by a wider margin now. The bar is a
train bar; it does not by itself promote H7 or change the January
base — see the lead section.

## §3. A split alone cannot create an RSI or momentum signal (c)

Fixture (test file `test_h7_adjusted_rebuild.py`, 5 tests, all
passing): a 2:1 split on day 150 of a 300-day flat $100 series.
Raw prices: $100, then $50 after the split. Adjusted prices: $50
throughout (the split is invisible). RSI(14) and momentum(126, 21)
computed with the actual `indicators.rsi` and `indicators.momentum`.

| | RSI(14) after the split | Momentum(126, 21) after the split |
|---|---|---|
| **Adjusted prices** | **50.0 everywhere** (no gains, no losses — flat) | **0.0 everywhere** (no price change) |
| **Raw prices** | **crashes below 30** (min < 30 within the 14-day window) — exactly H7's oversold trigger (H7_RSI_MAX = 30) | **−0.50** (close[d−21]/close[d−126] − 1 = 50/100 − 1) for days 171–276 |

On adjusted prices the split creates **no signal at all** — RSI sits
at exactly 50 and momentum at exactly 0, the flat-series values. On
raw prices the SAME split creates a **fake oversold signal**: RSI
below 30 (H7 would buy) and momentum −0.50 (a fake −50% trend). The
test has power because the raw case shows the signal the adjusted
case lacks. This is the mechanism behind §1: on raw data H7 buys
splits, mistaking them for dips; on adjusted data it does not.

Note the momentum window: the fake −0.50 appears 21 days after the
split (once the 21-day lag is post-split while the 126-day lag is
still pre-split) and persists for ~105 days. The RSI fake lasts ~14
days (the Wilder window). A split therefore poisons the features for
weeks to months after it — consistent with the Dec 6 report §6.

## §4. Price and volume inputs come from compatible feeds (d)

### H7 — does NOT use volume

H7's five C1c features are all computed from `close` only
(`r2_panels.c1c_panel` reads only `rvol_20`, `ret_63`, `mom_126_21`,
`drawdown_63`, `rsi_14`):
- `rvol_20` = `indicators.realized_vol(close, 20)` (log returns of close).
- `ret_63` = `indicators.trailing_return(close, 63)`.
- `mom_126_21` = `indicators.momentum(close, 126, 21)`.
- `drawdown_63` = `indicators.rolling_drawdown(close, 63)`.
- `rsi_14` = `indicators.rsi(close, 14)`.

None of these functions receives volume. Verified by test
(`test_h7_c1c_features_do_not_use_volume`): building the feature
frame with a 10x volume step leaves all five features EXACTLY
identical, while the same step DOES change `obv_slope_20`,
`mfi_14`, and `kvo_hist` (the power check). So H7's rebuild uses
adjusted prices only — there is no volume feed to reconcile, and no
volume incompatibility for H7. The price input is the adjusted
(Adjustment.ALL) feed, consistently, for both the features and the
returns.

### Anchor v3 — DOES use volume, and the feeds are NOT fully compatible

The anchor's composite (`v1_composite`) is built by
`research_runner.build_signal_variants` from
`trade_signal.composite_score` / `composite_signal`, which use three
volume-based features:
- `obv_slope_20` (On-Balance Volume slope — cumulative signed volume).
- `kvo_hist` (Klinger Volume Oscillator histogram — volume × trend × range).
- `mfi_14` (Money Flow Index — volume-weighted RSI, uses typical price
  × volume).

Verified by test (`test_anchor_composite_depends_on_volume`):
concentrating volume on UP days vs DOWN days changes the composite on
at least some days. (A plain volume LEVEL step does not flip the
composite — the conditions are sign/threshold tests and a constant
scale cancels in `obv_slope_20` and `mfi_14` — so the test varies the
DIRECTION of the volume, which is what the features measure.)

**The incompatibility, with evidence.** The adjusted volume
(Adjustment.ALL) is on a drifting, unexplained scale and cannot be
used for the volume features:
- NVDA adj/raw volume ratio: median 0.0273, range 0.0017–0.2796
  (first 0.1869, last 0.0299 — the ratio DRIFTS over time, it is not
  a constant factor).
- AAPL (never split in-window): median 0.0235, range 0.0060–0.0575.
  MSFT (never split): median 0.0229, range 0.0025–0.0464. The scale
  is unexplained even where there is no split to adjust for.
- Across NVDA's 10:1 split, the adjusted volume DROPS to 0.28x
  (2 days before → 2 days after) while the raw volume rises 4.51x.
  A split-adjusted volume should be smooth (or scale the pre-split
  values up); dropping is backwards.
- CMG's 50:1 split: raw volume rises 53.56x (the expected step);
  adjusted volume rises only 1.48x.

**What the rebuild does about it (the choice, flagged).** The anchor
PRIMARY uses **adjusted OHLC + RAW volume** (the raw volume carried
from the raw cache, aligned on the date index). The price and volume
therefore come from DIFFERENT adjustments — flagged explicitly here.
Rationale: raw volume is the actual traded shares, a real quantity;
its split step (NVDA 4.51x, CMG 53.56x) is a known, explainable
distortion that affects the volume features for ~14–55 days after
each split (the MFI/KVO/OBV lookbacks). Adjusted volume's distortion
is unbounded and unexplainable (it drifts even for never-split
names), so it is the worse input. The SENSITIVITY run (adjusted
prices + adjusted volume, both from the same Adjustment.ALL feed)
gives +61.79% @10bps vs the primary's +63.54% — a 1.75pp difference
— so the choice of volume source does not materially change the
anchor's return, even though it changes the selections more. The
anchor's return is robust to this incompatibility; the incompatibility
is recorded, not hidden.

**What would resolve it properly.** A split-consistent volume series
built from the raw volume by rescaling pre-split volumes by the split
factor (the same rescaling the price adjustment applies) — so the
volume is continuous across splits AND on a real scale. That is a
separate data build, not done here; the primary + sensitivity bracket
the answer instead (the anchor's return moves by ≤ 1.75pp between
them).

## §5. Verification (for the parent's check)

- **Reproduction gates: 0 failures.** Legacy reproduces the
  registered train numbers exactly (H7 +64.06% @10bps, 198 trades;
  anchor +85.48% @10bps, 444 trades). v2-on-raw reproduces the Dec 4
  corrected figures exactly (H7 +65.37% @10bps; anchor +57.93%
  @10bps). v2-on-adjusted with RAW signals reproduces the Dec 6
  replay exactly (H7 +95.96% @10bps; anchor +66.29% @10bps). The
  driver stops (exit 1, no output written) if any gate fails.
- **The first run failed all gates (0.0000, 0 trades)** because the
  raw signal (date-normalized index) was reindexed against the
  wall-time prices index, matching nothing. Fixed by normalizing ALL
  raw panels to the date-only index BEFORE any alignment. The
  adjusted-feature runs in that first (failed) run were unaffected
  and reproduced exactly on the re-run — the numbers in §2 are from
  the fixed run, verified by the 0-failure gates.
- **Selection counts** are computed from the engine's own
  `signal_to_weights` picks (not from summary stats), per day and
  per rebalance date, for H7 and for the anchor separately.
- **Split fixture (c):** hand-checked values — adjusted RSI exactly
  50.0, adjusted momentum exactly 0.0; raw RSI below 30, raw
  momentum exactly −0.50 in the window. 5 tests, all passing.
- **Volume trace (d):** H7's five features cite the code
  (`indicators.py`, `r2_panels.c1c_panel`); the anchor's volume use
  cites `trade_signal.py` (REQUIRED_COLUMNS and the three volume
  features); the adjusted-volume scale is measured from the actual
  files (ratios and split-step factors above).
- **Full research suite:** **433 passed, 0 failed** (run Dec 6, 2026,
  294.67s). That is the 424 from the Dec 6 ownership work plus the
  5 new tests in `test_h7_adjusted_rebuild.py` (verified separately:
  5 passed) plus the companion exit-timing check's tests. The suite
  stays green.
- **Legacy engine untouched:** `backtest.py` not modified.
  `backtest_v2.py` not modified — the rebuild uses the EXISTING v2
  engine on adjusted inputs, as specified.
- **Parameters frozen:** H7 and anchor use rebal 5 / min-hold 10,
  the C1c signal definition, and the v3 selection, exactly as
  registered. No retuning, no signal change, no rebalance change.
- **January sealed:** train window only; the holdout, fresh window,
  and challenger window were not read, rerun, or retuned.

## §6. What was NOT done

- No commit, no Sheet row, no registry entry, no PROGRESS.md entry
  (the parent logs after verifying).
- No change to the January runbook, gate reader, or base registration.
  The engine-adoption decision stays on hold; H3 gets no promotion.
- No purchases, no new models, no broader statistics build.
- The split-consistent volume series (§4) was NOT built — the
  primary + sensitivity bracket the anchor instead.
- The exit-timing check (development-only check 1) is NOT in this
  report — it is the companion check, reported separately.
- H3 was NOT rebuilt. H3's train bar still fails on the Dec 6
  evidence (−4.42pp vs its anchor); nothing here changes that.

## Files (all uncommitted, research branch)

- `experiments/h7-adjusted-rebuild-v1.md` — this report.
- `experiments/h7-adjusted-rebuild-v1/run_h7_adjusted_rebuild.py` — the
  rebuild driver (reproduction gates first; stops on any failure).
- `experiments/h7-adjusted-rebuild-v1/h7-adjusted-rebuild-v1.json` — the
  results (legacy / v2-raw / saved-weights / adjusted-feature per
  design per cost, selection changes, H7 bar check).
- `test_h7_adjusted_rebuild.py` — 5 tests (the split fixture (c) and
  the volume trace (d)).
