# exp-adaptive-ranker-v1 — Phase 1 design (PREREGISTERED)

Status: PREREGISTERED 2026-12-01 (user-approved Phase 1 brief, Dec 1
2026 02:26 EST). The settings below were frozen BEFORE the comparison
was run and BEFORE any return was inspected. The coverage audit, the
timing test, and the dataset builder ran first; no portfolio return,
no label-return relationship, and no A/B/C outcome was read before
this doc was written. Any change to the scoring rule, the benchmark,
or the evaluation dates requires a SEPARATELY recorded experiment
(new registry entry, new design-doc section) — never a silent edit
here.

**CLOSED Dec 1, 2026 (user decision, 22:55 EST) as completed
exploratory — no promotion, no shadow run. See the Closure section
at the end. The saved predictions and timing tests are kept; do not
tune the model, reverse its scores, or try another retraining cadence
on these dates in response to this result.**

## The question

Does updating the ranker help? Three versions, scored on the same
eligible stocks and dates:
- **A** = the current composite stock ranking (the existing ATS ranker:
  the v2 panel, `build_v2_signal` — composite score where strong_up
  AND trend-quality >= 4.0, regime-masked).
- **B** = a regularized model (Ridge, lam=10, same as H5) trained ONCE
  on the initial training rows, then FROZEN.
- **C** = the SAME model (same features, same initial training rows,
  same settings as B), retrained every 20 trading sessions using ONLY
  outcomes known by that decision time.

The key comparison is C vs B: did learning from another batch improve
the next decisions enough to cover the extra trading? A is the
reference for whether the ML model is even as good as the existing
ranker.

## Development vs evaluation (explicit)

Phase 1 is a CHRONOLOGICAL REPLAY INSIDE THE HISTORICAL DEVELOPMENT
PERIOD (2024-01-02..2026-08-17). It is EXPLORATORY. The training rows
and the evaluation dates both come from the same development period,
separated only by time (train on earlier, evaluate on later) — this is
a walk-forward replay, not a clean out-of-sample test on untouched
data. The stronger evidence comes LATER, from read-only shadow
predictions saved on genuinely new dates (Phase 2, not started; a
separate decision after this report is reviewed). Label all Phase 1
results EXPLORATORY.

## Reserved windows — untouched

- Frozen holdout Aug 18–Nov 13, 2026: NOT used (not training, not
  evaluation). The adaptive model's retraining never ingests a label
  whose outcome uses a holdout-period price, because Phase 1's
  evaluation ends Aug 17, 2026 and its last label ends Sep 16, 2026
  — but no Phase 1 training row uses a label ending after Aug 14,
  2026 (the last update), and the evaluation itself is inside the
  development period. The holdout is preserved for its existing
  purpose.
- Fresh window Nov 16–Dec 31, 2026 (January gate): NOT used.
- Feb 1–Mar 31, 2027 challenger window: NOT used.
- The January ranker (`exp-ml-ranker-v1`) and the fundamentals
  challenger (`exp-ml-ranker-fundamentals-v1`) are NOT changed by this
  experiment.

## Coverage audit (done first; full numbers in
## `experiments/results/exp-adaptive-ranker-v1-coverage.json`)

- Development period 2024-01-02..2026-08-17: **658 trading days**,
  **133 distinct issuers**, **658 usable dates, 0 excluded dates**.
  All 133 symbols are eligible on every usable date. Regime-allowed
  411 dates (62.5%), regime-blocked 247 dates (37.5%).
- Backward extension, Tier 1 (today's 133-symbol list, bars already
  cached back to 2023-01-03): earliest usable decision date
  2023-10-18 (SPY SMA-200 formed); **51 usable dates**
  (2023-10-18..2023-12-29), 23 regime-allowed. LIMITATION: today's
  list only — no company that later delisted is in the universe, so
  this extension is SURVIVORSHIP-BIASED. It is NOT used in the main
  comparison; its results (if any) are kept separate. Haiku scores in
  2023 are thin (94 scored filings across 94 tickers, earliest
  2023-09-27); C6 is computable for 399 of 532 pre-2024 filings.
  Gain if used as extra training data: +51 dates, ~6,783 candidate
  rows before label filtering. It adds training rows, NOT evaluation
  cycles.
- Backward extension, Tier 2 (survivorship-free, incl. delisted):
  NOT feasible free from this environment. Stooq and Yahoo Finance
  endpoints are bot-blocked / rate-limited for direct access here.
  The EDGAR dataset covers only the 133 current tickers, so delisted
  companies' filings are not in it (they could be fetched free from
  EDGAR, but that is a separate build). UNVERIFIED $0 LEAD: a
  third-party proposal claims Alpaca lists ~19,253 INACTIVE
  US-equity assets and serves their historical bars to last trade
  (2016+) for free — not verified here (no Alpaca key in this
  worktree); worth a $0 test before any purchase. PAID OPTION:
  Norgate Data Platinum, **$630/yr** (12-mo) or $346.50/6-mo —
  US EOD bars back to 1990, 25,222 delisted securities, point-in-time
  index constituents. (Silver $270/yr and Gold $360/yr do NOT include
  delisted. Diamond $787.50/yr back to 1950. 3-week free trial at
  Platinum, history capped at 2 years. Data is rented: the local
  database locks when the subscription lapses.) FinzData 25-year
  bundle $575 once + $19.95/mo is an alternative. RECOMMENDATION: do
  NOT buy a dataset for Phase 1. Proceed on the existing 658-day
  development period.
- Retraining cycles evaluable NOW (existing data, proposed split):
  **13 full 20-session cycles** in evaluation (262 sessions). The
  Tier 1 extension would not add evaluation cycles (it sits before
  the initial training window).

## Universe selection and historical-membership limitation (recorded Dec 1, 2026)

How the 133 issuers were selected: they are `config.DEFAULT_SEED_SYMBOLS`
— a hardcoded tuple of 133 large-cap US tickers in `config.py`, spanning
all 11 GICS sectors (AAPL, MSFT, NVDA, AMZN, GOOGL, META, TSLA, JPM, …
through O, SPG, WELL, PSA, CCI). There is NO documented selection
criterion in the repo — no "largest N by market cap as of [date]", no
point-in-time index membership. It is a fixed seed list defined when
the project was set up (2026), used as the seed universe for the EDGAR
dataset and for every backtest. SPY is NOT in the list (it is the
benchmark, fetched separately; the research cache holds 134 files —
the 133 plus SPY).

Whether historical membership was verified as of each date: NO. The
replay treats all 133 as eligible on every usable date. Eligibility is
determined purely by DATA AVAILABILITY — all five technical features
non-NaN (bars/features exist for that date). There is no listing-date
check, no point-in-time index-membership check, and no verification
that each name met the (undocumented) selection criterion as of each
historical date.

Verified Dec 1, 2026: all 133 symbols have bars from 2023-01-03
onward (no symbol's first bar is after 2023-01-10; no missing files),
so price coverage is complete across the development window, and the
coverage audit's "133 eligible on every usable date" is a true
statement about data availability. But complete price coverage
establishes PRICE COVERAGE ONLY — it does NOT establish that these
133 names would have been selected at the time.

Consequences (labelled wherever this experiment's results appear):
(a) the list is fixed as of 2026, so it includes only names that
survived to 2026 — any company that was a plausible candidate in
2024 but later delisted, was acquired, or fell out is absent
(survivorship bias); (b) the 2026 list is applied backward to 2024
dates without checking that each name was in the intended universe
then (selection bias). This limitation applies to the whole research
program (ranker training, backtests, v3 train, the PIT fundamentals
panel, and this adaptive replay), not only to this experiment. No
rerun or dataset purchase is needed to record it — it is a limitation
of the record, stated here, in the registry entry, and in the Sheet
closure row.

## The learning dataset (built before preregistration; no returns read)

Module `adaptive_ranker.py`; builder `build_learning_dataset`.
One row per (decision date, symbol), 658 dates x 133 symbols =
**87,514 rows**, all with complete labels, all eligible. Columns:
decision_date, symbol, the 8 features, baseline_score (v2 panel
value), eligible, regime_allowed, label (rank 0..1 or NaN),
label_end, pick_reason, source. Every row's source is
`reconstructed_replay` (recorded decisions exist only from Nov 17,
2026, after the development period ends). The pick/skip reason is
REPLAYED from the v2 selection logic (replicating
`backtest.signal_to_weights`, including its all-zero fallback — which
never fires in the development period: on regime-allowed dates there
is always at least one positive v2 signal). Reason counts:
selected_top5 2,046; skipped_not_top5 3,961;
skipped_not_strong_up 48,632; skipped_trend_quality_below_4 24;
skipped_regime_blocked 32,851; selected_top5_zero_signal 0;
skipped_zero_score 0; skipped_no_features 0.

## Label (frozen)

- For decision date d (session index i): the 20-session excess return
  vs SPY from **close[d+1] to close[d+21]**, i.e.
  (close_s[d+21]/close_s[d+1] - 1) - (close_SPY[d+21]/close_SPY[d+1] - 1).
  This is ENGINE-ALIGNED: the backtest engine earns returns from the
  close after the decision (its 1-bar lag), so the label matches what
  the portfolio actually earns for a decision at d. (H5 used
  close[d] -> close[d+20], one day earlier; the 1-day shift aligns
  the label with the portfolio. The horizon is still 20 sessions and
  the benchmark is still SPY excess return — the project's existing
  label definition.)
- Target = the cross-sectional percentile rank (0..1) of that excess
  return among symbols with a complete label on day d.
- label_end = d+21 (the date the outcome is fully known).
- A row is available for training at update date U iff
  label_end <= U (per-row enforcement on the actual label-end date,
  the same pattern as the fundamentals challenger). No imputation.

## Features (frozen; 8)

All point-in-time (data dated <= the decision date):
1. `haiku` — Haiku score (0-1), carried forward from the latest
   scored, error-free filing with filing_date <= d; 0.0 if none.
   (Same construction as `r2_panels.load_r2_data`.)
2. `c6` — C6 textual-delta rank panel (`r2_panels.c6_rank_panel`).
3. `z_rvol_20` — cross-sectional z-score of rvol_20 on day d.
4. `z_ret_63` — cross-sectional z-score of ret_63.
5. `z_mom_126_21` — cross-sectional z-score of mom_126_21.
6. `z_drawdown_63` — cross-sectional z-score of drawdown_63.
7. `z_rsi_14` — cross-sectional z-score of rsi_14.
8. `sim1a` — Item 1A similarity (Jaccard, carried forward);
   1.0 = no change / no comparison yet.
Eligibility: all five technical features non-NaN. (haiku/c6/sim1a
default to 0/0/1.0, so they never exclude a symbol.) The regime mask
is NOT a feature; it is applied at the signal-panel stage, identically
to A, B, and C.

NOT included (deferred variants, not tried): the Ridge+GBDT+Haiku
rank-average ensemble from the frozen ranker design (more complex;
the brief asks for a simple regularized model first); GPT score;
earnings-call score; volume-shock / intraday / overnight features.
These are candidates for a separately recorded follow-up, not silent
additions.

## Model (frozen)

Ridge regression, closed-form, native numpy (`adaptive_ranker.ridge_fit`
/ `ridge_predict`; same math as `r2_panels.ridge_fit_predict`, split
into fit + predict so fits can be compared — verified identical by
test). Penalty lam = 10.0 (same as H5). Features standardized on the
training rows (mean/sd from the training set, intercept unpenalized).
The model predicts the label rank (0..1); the engine rank-selects the
top 5 by predicted rank.

## Initial training set (frozen; defined by the per-row rule)

All rows with label_end <= 2025-08-01 (the first evaluation date).
This yields decision dates **2024-01-02..2025-07-02** (376 sessions,
**50,008 rows**). (The nominal signal window was
2024-01-02..2025-06-30, 374 sessions; the per-row label-end rule
extends the included decisions 2 sessions further, to Jul 2, because
a Jul 2 decision's label ends exactly Aug 1. The rule, not the
nominal window, governs — as the user directed for the challenger.)
B is fit ONCE on these 50,008 rows and frozen. C's first fit uses the
same 50,008 rows.

## Evaluation dates (frozen)

**2025-08-01..2026-08-17, 262 trading sessions.** All three versions
are scored on identical dates, identical candidates (the 133-symbol
universe, eligibility as above), and identical portfolio rules.

## Retraining schedule (frozen)

Every 20 trading sessions, starting at the first evaluation date.
Update dates (14): 2025-08-01, 2025-08-29, 2025-09-29, 2025-10-27,
2025-11-24, 2025-12-23, 2026-01-23, 2026-02-23, 2026-03-23,
2026-04-21, 2026-05-19, 2026-06-17, 2026-07-17, 2026-08-14.
At each update U, C retrains on ALL rows with label_end <= U
(expanding window: newly matured labels PLUS all prior training
history). B never retrains. Each of the 13 retrainings after the
initial fit adds exactly 2,660 new rows (20 sessions x 133 symbols);
the training set grows 50,008 -> 84,588 rows by the last update
(2026-08-14). The last update's predictions cover only 2 sessions
(2026-08-14, 2026-08-17).

## Scoring rule (frozen)

- Signal panels on the evaluation window (2025-08-01..2026-08-17):
  A = v2 panel; B = frozen-Ridge predictions; C = retrained-Ridge
  predictions. Predictions are made only for eligible symbols; the
  signal is 0.0 where ineligible or regime-blocked (regime mask
  applied identically to all three).
- Engine: `backtest.run_backtest` (plain engine, no stops, no
  throttle/halt). max_positions = 5 (top five), rebalance_every = 1
  (daily), min_hold_days = 1, long_only, gross_leverage = 1.0,
  initial capital $1,000.
- Costs: 0 / 10 / 20 bps, PER-LEG convention (the engine charges
  cost_bps on every weight change, so "@10bps" embeds ~20bps per
  round trip). Report all three.
- Predictions for B and C are SAVED (dated, with model version and
  latest training-label end date) BEFORE either is scored. The saved
  predictions and the results are preserved; a revised version keeps
  the original predictions and results.
- Baselines for reference (not scored as versions): SPY buy-and-hold
  and equal-weight universe over the same window, no costs.

## Report (what will be shown)

- Coverage: 658 usable dates, 133 issuers, 0 excluded dates, 13
  retraining cycles that add new labels (each +2,660 rows).
- A vs B vs C at 0/10/20bps: total return, Sharpe, max drawdown,
  avg daily turnover, trades.
- Top-five change frequency: the fraction of regime-allowed
  evaluation dates where C's top-5 set differs from B's.
- Whether the changes help after costs: the C-vs-B return difference
  at 0/10/20bps, attributed to dates where the top five differed vs
  dates where it was the same (accounting for the engine's 1-bar lag:
  a top-five change at day d affects the return at day d+1).
- Whether most of the benefit (or harm) comes from one period: the
  C-vs-B daily return difference split by retraining block / quarter.
- Ranking quality (secondary): mean per-date Spearman IC of B's and
  C's predictions vs the realized 20-day excess-return ranks, on
  evaluation dates.
- If rankings barely change or there are too few cycles to draw a
  conclusion, SAY SO plainly. Label all results EXPLORATORY.

## Timing test (built FIRST, before the dataset builder; PASSED)

`test_adaptive_ranker.py`, 6 tests, all passing (run Dec 1, 2026).
The timing test perturbs all prices after 2025-06-30 (seeded noise on
post-cutoff log-returns) and rebuilds everything: for decision dates
<= 2025-06-30 the features, eligibility, baseline score, and (where
the label is fully known by the cutoff) the labels are unchanged; a
Ridge fit on rows available by the cutoff is unchanged; predictions
for dates <= the cutoff are unchanged. Sanity: post-cutoff features
DO change, so the test has power. Also: restart reproducibility (the
training set is keyed by (decision_date, symbol) and deduplicated —
rebuilding gives the same set, merging two builds cannot
double-count); the per-row label-end rule; Ridge consistency with
`r2_panels.ridge_fit_predict`; the 20-session update schedule; and
the reconstructed-decision marking. A failure in the timing test
would void the comparison.

## Variants tried (record)

- exp-adaptive-ranker-v1 (this experiment): Ridge lam=10, 8 features
  above, expanding-window retraining every 20 sessions. RUN Dec 1,
  2026; **CLOSED Dec 1, 2026 as completed exploratory — no promotion,
  no shadow run** (user decision, 22:55 EST). See the Closure section.
- Deferred, NOT tried: Ridge+GBDT+Haiku rank-average ensemble;
  adding forward P/E / PEG (excluded — no dated estimates source,
  same as the fundamentals challenger); rolling-window retraining
  (drop old data) instead of expanding window; a different retraining
  cadence (10 or 40 sessions). Each needs a separately recorded
  experiment if pursued. **Per the closure decision, none of these is
  to be tried on these dates in response to this result.**
- Dropped: none (no design change was made after seeing a result;
  the design above is the first version, and it stands as run).

## Files

- Design doc: `experiments/exp-adaptive-ranker-v1-design.md` (this file).
- Module: `adaptive_ranker.py` (dataset builder, Ridge, replay).
- Tests: `test_adaptive_ranker.py` (6 passed).
- Coverage audit: `run_adaptive_ranker_coverage.py`,
  `experiments/results/exp-adaptive-ranker-v1-coverage.json`.
- Comparison runner: `run_adaptive_ranker_comparison.py` (to be run
  after this preregistration).
- Results: `experiments/results/exp-adaptive-ranker-v1.json` (to be
  written by the comparison run).
- Predictions (saved before scoring):
  `experiments/results/exp-adaptive-ranker-v1-predictions-b.csv`,
  `experiments/results/exp-adaptive-ranker-v1-predictions-c.csv`.

## Closure (user decision, Dec 1, 2026 22:55 EST)

CLOSED as **completed exploratory**. No promotion. No shadow run.

- The result stands: on this replay, retraining does NOT beat
  freezing (C−B = −1.12pp @0bps, −0.56pp @10bps, −0.10pp @20bps),
  and the Ridge (frozen and retrained) is anti-predictive on this
  window (mean Spearman IC B −0.0243, C −0.0280) and far worse than
  the composite ranking (A beats B by +45.6pp @0bps, +29.8pp @10bps).
  This does NOT prove ML can never work — one evaluation window (a
  strong bull market, SPY +24%) and one model/feature set.
- The saved predictions (B and C CSVs) and the timing tests are KEPT.
- Constraints going forward (user, Dec 1, 2026): do NOT tune the
  model, do NOT reverse its scores, and do NOT try another retraining
  cadence on these dates in response to this result. Any follow-up on
  a different model, feature set, or cadence is a SEPARATELY recorded
  experiment (new registry entry, new design doc) — never a silent
  edit to this one, and never a rerun of this comparison with a
  changed setting.
- The universe-selection limitation above stands as part of the
  record. No rerun or dataset purchase was needed to record it.
