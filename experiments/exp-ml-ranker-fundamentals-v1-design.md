# exp-ml-ranker-fundamentals-v1 — design (registered BEFORE any training)

Registered 2026-11-29 (research branch, user-approved Nov 29, 2026).
A SEPARATE CHALLENGER to `exp-ml-ranker-v1` — it does not amend it.
The January ranker stays FROZEN on its registered features (Haiku
score level, textual deltas, realized vol, reversion/RSI); this
challenger does not touch the January run, the January base, or the
January gate.

## Hypothesis

Adding fundamentals features — trailing P/E, forward P/E, PEG, FCF
yield, net cash / market cap — to the ranker improves 20-day forward
excess-return ranking vs the frozen ranker, on genuinely unseen data,
after trading costs.

## Step 0 — point-in-time coverage audit (FIRST, before any training)

No training until the audit is complete and the evaluation window is
designated. For EACH feature, document:

- Source: where the values come from.
- As-of availability: the value that was knowable ON the signal date.
  Trailing fundamentals need the values available on the signal date
  (filing dates, not report dates; no lookahead from restatements or
  late filings). A value that only becomes known later is missing
  as-of, not present.
- Forward P/E and PEG need DATED HISTORICAL ANALYST ESTIMATES.
  Today's estimates cannot reconstruct what the model knew then. If
  no dated-estimates source exists, forward P/E and PEG are EXCLUDED
  from the challenger — documented, not approximated.
- Coverage: fraction of universe x dates with a value, per feature.
- Missing values: how many, where, and the handling rule (decided
  before training, not after seeing results).
- Negative earnings: P/E and PEG are undefined or negative when
  earnings <= 0. Document the rule before training (exclude, cap,
  or transform — decided in the audit, not in the model).

The audit alone can kill a feature: if point-in-time data does not
exist for it, the feature is excluded before training. That is an
audit outcome, not a training result.

## Evaluation

- Window: a SEPARATELY DESIGNATED FUTURE window — not the frozen
  holdout, not the January fresh window (the January window belongs
  to the five registered designs). The window is designated after the
  audit, before training.
- Comparison: the challenger (frozen ranker features + audited
  fundamentals features) vs the frozen ranker on the same window,
  same execution, same costs (0/10/20bps, per-leg units).
- Target: 20-day forward excess return (same as the ranker).

## Decision rule

- ADOPT (the features join the ranker) only if the challenger beats
  the frozen ranker on the designated future window after costs,
  under the same gates (SG1–SG3 style comparison).
- Otherwise DROP. A train-only improvement does not establish an
  edge and does not adopt anything.

## Limits

- No training until the audit is complete and the window is
  designated. No holdout use. No retuning against any window.
- The January ranker, the January base, and the January gate are
  untouched by this registration.
- Source note: the five features come from a fundamentals reel
  (@thebigdaddymax, Sep 22, 2026; filed as
  `experiments/candidate-features-fundamentals-v1.md`). The reel is
  a lead, not evidence; the audit is what establishes whether the
  features are testable at all.
