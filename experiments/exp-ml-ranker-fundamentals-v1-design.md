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

- Window: **Feb 1–Mar 31, 2027 (CONFIRMED by the user Nov 29, 2026).**
  A separately designated future window — not the frozen holdout, not
  the January fresh window (the January window belongs to the five
  registered designs).
- Comparison: the challenger (frozen ranker features + audited
  fundamentals features) vs the frozen ranker on the same window,
  same execution, same costs (0/10/20bps, per-leg units).
- Target: 20-day forward excess return (same as the ranker).

## Pinned (Nov 29, 2026 — user-confirmed, before any training)

- **Training cutoff: Aug 17, 2026 is the last date by which a
  training OUTCOME (label) can be known — NOT the last training
  signal date.** The target is 20-day forward excess return, so a
  training signal dated S needs prices through the 20th trading day
  after S. The last included training SIGNAL date is **Jul 20,
  2026**, and its 20-day label ends **Aug 17, 2026**. No training
  label uses any price after Aug 17, 2026 — so no training label
  uses prices from the excluded holdout (Aug 18–Nov 13, 2026).
  (Verified against the NYSE calendar: the 20th trading day after
  Jul 20 is Aug 17; the 20th trading day after Aug 17 is Sep 15,
  which is inside the holdout — so Aug 17 as a SIGNAL date would
  leak holdout prices into the labels.) **Enforced per row on each
  row's ACTUAL label-end date (≤ Aug 17, 2026).** Jul 20 is a useful
  calendar check, but the saved labels are what the models actually
  consume — so the filter is applied to the label-end dates, not
  the signal dates. The frozen holdout (Aug 18–Nov 13, 2026) and
  the January fresh window (Nov 16–Dec 31, 2026) are never training
  data for either model — neither as signal dates nor as label
  prices.
- **Baseline: exp-ml-ranker-v1 (the frozen ranker) as built in the
  January run.** Same features, same execution, same costs
  (0/10/20bps, per-leg units). The challenger is the frozen ranker
  + the three trailing features (trailing P/E, FCF yield, net cash /
  market cap), trained on the same cutoff, evaluated on the same
  window.
- **January's frozen model is a SEPARATE operational comparison.**
  The registered January design trains on the 1,446 filings with
  signal dates through Aug 17, 2026 — the broader set. Its labels
  for the last ~20 trading days of signals (Jul 21–Aug 17) extend
  into the holdout (the last label ends Sep 15, 2026). That design
  is NOT changed; its result on the Nov–Dec fresh window is kept
  as a separate operational comparison. Do NOT compare the January
  model's result directly against the feature-comparison baseline
  as a feature test — they were trained on different samples.
  **The overlap, precisely:** the January model's training labels
  use prices from Aug 18–Sep 15, 2026 (inside the frozen holdout
  Aug 18–Nov 13, 2026). Therefore, results from the Aug–Nov
  holdout interval cannot serve as a fully independent test of the
  January model — its training already used prices from Aug 18–Sep
  15 of that interval. The later fresh window (Nov 16–Dec 31,
  2026) remains a separate evaluation: it is independent of the
  January model's training (the latest training label ends Sep 15,
  well before Nov 16), so the January gate read on the fresh window
  is a valid independent test.
- **Comparison rule: identical rows for training AND evaluation.**
  Both arms are TRAINED on the IDENTICAL eligible rows (signal
  dates ≤ Jul 20, 2026, labels ending ≤ Aug 17, 2026) and
  EVALUATED on the IDENTICAL set of (issuer, date) pairs in the
  Feb–Mar 2027 window (the intersection of pairs where BOTH arms
  have all required features). Any pair missing a feature in EITHER
  arm is excluded from BOTH arms (no imputation, per the audit).
  Report: the number and share of issuer-days excluded (out of the
  original universe x window), the number of issuers excluded
  entirely, and the per-feature exclusion breakdown. The performance
  comparison (SG1–SG3-style gates) is computed on the identical
  covered subset only. The excluded share is reported as the cost
  of the features. Training both arms on the same eligible rows
  isolates the value of the three features from the effect of
  changing the training sample.
- **Forward-return labels finishing after Mar 31:** the evaluation
  window defines the SIGNAL dates (Feb 1–Mar 31, 2027). The 20-day
  forward excess-return labels are computed from the actual
  subsequent 20 trading days, even when they extend beyond Mar 31
  (into late April 2027). The labels are NOT truncated at Mar 31 —
  truncating would bias the labels for late-March signals and would
  exclude most of March from the evaluation. The price data for the
  label window is fetched when the labels are computed (in April
  2027, after the window closes). The evaluation is read in April
  2027, once all labels are complete. A signal whose 20-day forward
  window cannot be completed (because the price data ends) is
  excluded and reported.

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
