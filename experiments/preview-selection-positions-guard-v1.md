# Preview-selection positions guard v1 — implementation and verification

**TLDR:** If the paper-position lookup fails or returns malformed
data, new-entry sizing is now skipped and the decision log reports
“positions unavailable; new-entry sizing skipped.” A successful
lookup with zero positions continues normally. Fake-broker
verification passes: unavailable produced zero new-entry submit
calls; confirmed empty preserved the existing orders and submit
count.

## Verdicts

- **Unavailable: PASS.** On the synthetic pass-day fixture with the
  fake paper-position lookup forced unavailable, the run selected
  F/A/E/G/D but proposed no orders, recorded
  `broker_positions_status: "unavailable"` and
  `broker_positions: null`, reported
  `new_entry_sizing: {status: "skipped", reason: "positions
  unavailable; new-entry sizing skipped"}`, and made **0** fake
  new-entry submit calls (0 live submit calls).
- **Confirmed empty: PASS.** With a successful zero-position lookup,
  the log recorded `broker_positions_status: "ok"` and
  `broker_positions: []`, `new_entry_sizing: {status: "ok"}`, and
  the existing proposed orders F buy 2, A buy 3, G buy 3, D buy 3,
  with 4 fake submit calls.
- **Scoping: PASS.** The guard empties only the list iterated by the
  new-entry sizing/submission loop. It does not return early or halt
  the run. In `run_daily`, the protective-exit loop follows that
  loop and end-of-run reconciliation follows it; cancellation calls
  remain inside the existing exit paths. The unavailable fake run
  completed with `state_sync`, `stop_sync`, `protection`, and
  `reconcile` present, and reconciliation reported ok. Cancellation,
  reconciliation, and protective exits are therefore not disabled
  by a blanket halt. They were out of scope and were not otherwise
  changed.

## The guard

`_paper_positions_snapshot_for_sizing` in `strategy_runner.py` still
makes the one existing paper-position fetch. It now also converts a
raised lookup, an unavailable fetch status, or malformed position
data into unavailable budget fields. `_positions_unavailable_new_entry_guard`
turns that status into the report block above. `run_daily` checks it
immediately after the snapshot and, only when unavailable, records a
sizing skip for each selected symbol and iterates an empty
new-entry list. The summary/decision log carries the greppable
`new_entry_sizing` report in both dry-run and non-dry-run summaries.

The same narrow guard was applied in `after_hours.py`, which also
sizes new entries from the paper-position snapshot. Its summary
carries the same `new_entry_sizing` report.

For verification, `fake_dual_broker.py` gained a test-only
`broker_config.json` hook, `positions_failure`, with
`"unavailable"` and `"malformed"` modes. The unavailable mode
mirrors a failed lookup (`{}` plus unavailable status); malformed
mode returns a payload whose market notional is malformed, so the
snapshot serializer marks it unavailable. New tests in
`test_positions_unavailable_guard.py` cover unavailable, raised,
and malformed snapshots; confirmed empty; and end-to-end fake
non-dry-run unavailable/malformed (zero submits) and confirmed-empty
(existing submit behavior) cases.

Full agentic-p0 suite: **522 passed** (514 before + 8 new guard
tests).

Driver:
`experiments/preview-selection-positions-guard-v1/run_verification.py`
(deterministic, assertions, exit 0; reproduced twice from the
research root with `.venv/bin/python`). Output:
`experiments/preview-selection-positions-guard-v1/preview-selection-positions-guard-v1.json`,
with both cases' submit-call counts, reports, proposed orders, and
downstream-field evidence. The driver runs non-dry-run against the
fake broker solely so submit calls can be counted.

## Scope compliance

Fake broker only. No paper or live order was authorized or placed.
Cancellation, reconciliation, and protective exits were out of
scope and were not disabled. No reserved data was read. No strategy
or gate changes, no tuning. Friday's operating review and January's
gate are unchanged.
