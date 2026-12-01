# exp-technical-v3 — design (registered BEFORE any return for THIS experiment)

Registered 2026-11-29 (research branch, user-approved Nov 29, 2026).
Written before any NEW return was computed for this experiment. The
suppressed-replay numbers quoted below are ALREADY OBSERVED
diagnostics from the Nov 27 zero-signal trace (PROGRESS.md finding
section) — they are recorded here as observations, not as results of
this experiment, and no claim of improvement is made on their
strength.

## Origin — why this is a separate registration

The technical backtest engine (`backtest.signal_to_weights`) takes
zero-signal picks: on a selection day where no symbol has a positive
signal, it still buys the top 5 by value (alphabetical on an all-zero
row). The live runner never does this (per-symbol `no_trade` skip).
This experiment registers the positive-only rule as a separate
technical-engine variant — v2 panel + positive-only selection — so
the backtest can be aligned with the live engine's stated rules. It
is a baseline change, not a bug fix, and it needs its own
registration: suppressing zero-signal picks changes every registered
number it touches and changes the engine's semantics (the regime mask
becomes a real off-switch; time invested 0.9985 -> ~0.63).

January's base is UNCHANGED by this registration. The January
fresh-validation v4 base keeps the original guard (construction (a),
locked Nov 29, 2026 — see the runbook Step 4 provenance note). v3 is
a separate experiment; it does not retune the January base.

## The 20/370 vs 41/370 reconciliation (verified Nov 29, 2026)

Signal field: the composite v2 signal panel values passed to
`backtest.signal_to_weights` — per selection day, the row's non-NaN
values (`valid`), and specifically the top-5 values selected by
`valid.nlargest(min(cfg.max_positions, len(valid)))`.

Predicate ("no positive buy signal"): on the selection day, none of
the top-5 values is > 0 (in the observed data all are exactly 0.0) —
i.e. `(top > 0).any()` is False, so the guard at `backtest.py:112-113`
(`if (top > 0).any(): top = top[top > 0]`) does not filter and the
engine takes the top 5 anyway (alphabetical on an all-zero row: AAPL,
ABBV, ABT, ADBE, AEP).

- "20": the 370 entries of the SMA baseline replay (open fills,
  split-adjusted train panel; `exp-sma50-timing-v1` Step 0),
  restricted to the subset the SMA design doc's entry-gate check
  bucketed — entries whose prev close <= SMA50 (design doc line 79).
  Count: 20.
- "41": the same 370 entries with NO bucket restriction — the direct
  count of entries tracing to all-zero selection days. Count: 41 = 20
  (prev close <= SMA50) + 21 (prev close above SMA50). The 41 pairs
  cluster on 9 regime-blocked rebalance days (2024-04-22, 2024-07-25,
  2024-08-08, 2024-12-23, 2025-03-03, 2025-11-24, 2026-02-06,
  2026-03-02, 2026-07-24); symbols only AAPL/ABBV/ABT/ADBE/AEP.

## Frozen spec

- Panel: the v2 panel (same as the registered v2 engine, rounds 1/2).
- Selection: positive-only — apply `top = top[top > 0]`
  UNCONDITIONALLY (drop the `if (top > 0).any()` guard) in
  `signal_to_weights`. A selection day with no positive signal yields
  NO positions that day (the regime mask becomes a real off-switch).
  The live runner needs no change (it already implements this).
- Execution: identical to the registered v2 (archived construction
  (a)): `BacktestConfig`, costs 0/10/20bps, `max_positions=5`,
  `rebalance_every=1`, `min_hold_days=1`, 1-bar lag, long-only.
- Windows: train (2024-01-02..2026-08-17) for development; the frozen
  holdout (Aug 18–Nov 13, 2026, 63 days) is NOT retuned against.
- Out of scope: the cohort-loop warm-up handling (the suppression
  also removes the 10 warm-up rows in the filing-delta cohort loop) —
  that belongs to the filing-delta machinery, not the technical
  engine, and gets its own explicit rule if the cohort machinery is
  kept.

## Already-observed numbers (diagnostic only, Nov 27 trace)

- v2 train, suppressed: -14.01% -> -12.48% @10bps (+1.53pp);
  -25.62% -> -23.08% @20bps.
- v2 holdout, suppressed: -3.40% -> -3.83% @10bps (-0.43pp).
  Suppression HURTS on the holdout — the no-signal picks won there.
  Recorded here as already observed, per the user's instruction.
- SMA baseline, suppressed: -7.82% -> -6.01% @10bps (+1.81pp).
- Form 4 baseline, suppressed: -7.82% -> -6.01%; variant -4.57% ->
  -1.65%; trigger IC flips sign (-0.0423 -> +0.0332), still ~0.
- January v4 base under suppression (diagnostic): (a) train +4.55pp,
  holdout -0.42pp; (b) train +7.03pp, holdout +1.30pp.

## Decision rule

This experiment does not pass/fail a gate and does not change any
live baseline. Its deliverable is the train re-run under
positive-only selection, developed on train data only, plus the
recorded holdout observation above. Any adopt/keep decision for the
technical engine (replace the selection rule with positive-only, or
retain the original guard) is separate, made by the user, and
requires genuinely unseen data (a future window) — not the train
re-run and not the already-observed holdout difference. The January
base and the January gate are unaffected by this registration.

## Train results (Dec 1, 2026 — run, train only)

Every historical result below is linked to its EXACT settings. The
labels carry the settings (rebalance interval + minimum hold) so the
two train executions are distinguishable at a glance. Each result
states its panel, rebalance interval, minimum hold, cost convention,
and output file. v3 stays experimental; January's baseline is frozen
and unchanged by these results.

### v3 train, registered execution (rebalance 5 / min-hold 5)

- Panel: v2 panel (`build_v2_signal`: strong_up only, trend-quality
  >= 4.0, regime mask same as v2_regime).
- Rebalance interval: every 5 trading days (`rebalance_every=5`).
- Minimum hold: 5 days (`min_hold_days=5`).
- Train window: 2024-01-02..2026-08-17 (658 trading days).
- Costs: 0/10/20bps, per-leg convention (the backtest charges
  `cost_bps` on every weight change, so a figure quoted "@10bps"
  embeds ~20bps per round trip).
- Output file: `experiments/results/exp-technical-v3-train.json`
  (executions.registered_v2).
- v2 (baseline, flag off): @0bps -0.61%, @10bps -14.01%, @20bps
  -25.62%, 364 trades. This REPRODUCES the registered v2 train
  numbers exactly (exp-technical-v2.json) — all four reproduction
  checks True. This is the execution that reproduces the registered
  v2 train numbers.
- v3 (positive-only, flag on): @0bps -0.45%, @10bps -12.48%, @20bps
  -23.08%, 324 trades. Differences: +0.16pp @0bps, +1.53pp @10bps,
  +2.54pp @20bps. No-position days: v3 holds no positions on 251 of
  658 train days; on 250 of those, v2 is invested.
- Diagnostic REPRODUCED: the already-observed diagnostic (v2 train
  suppressed -14.01% -> -12.48% @10bps, +1.53pp) is reproduced
  EXACTLY by this re-run (v3 @10bps = -0.1248).

### v3 train, construction (a) sensitivity (rebalance 1 / min-hold 1)

- Panel: v2 panel (same as above).
- Rebalance interval: every trading day (`rebalance_every=1`).
- Minimum hold: 1 day (`min_hold_days=1`).
- Train window: 2024-01-02..2026-08-17 (658 trading days).
- Costs: 0/10/20bps, per-leg convention (same as above).
- Output file: `experiments/results/exp-technical-v3-train.json`
  (executions.construction_a).
- v2 (baseline, flag off): @0bps +22.04%, @10bps -24.68%, @20bps
  -53.54%, 1202 trades.
- v3 (positive-only, flag on): @0bps +24.45%, @10bps -20.37%,
  @20bps -49.07%, 1112 trades. Differences: +2.41pp @0bps,
  +4.31pp @10bps, +4.47pp @20bps. No-position days: v3 flat 248
  days; flat while v2 invested 247 days.
- Labelled explicitly as the SENSITIVITY under the design doc's
  construction-(a) label. Its baseline (-24.68% @10bps) does NOT
  reproduce the registered -14.01% — the two labels do not match,
  and the 5/5 execution (above) is the registered one. The
  registered v2 that produced -14.01% used rebalance_every=5,
  min_hold_days=5 (run_v2_backtest.py V2_CFG); construction (a) as
  labelled here (rebalance 1 / min-hold 1) is a different execution.

No claim of improvement: both executions are still negative at
10bps and 20bps on train. The holdout was NOT run and is NOT
reported as a v3 result. Any adopt/keep decision needs genuinely
unseen data and is the user's call.
