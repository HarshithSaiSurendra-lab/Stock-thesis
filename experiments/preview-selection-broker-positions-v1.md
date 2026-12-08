# Preview-selection broker positions v1 — logging change and verification

**TLDR:** The local decision log's `budget` block now records the
paper-position snapshot sizing already fetched — symbol, quantity, and
market notional per position — with a status that separates a
confirmed empty account from unavailable or not-requested positions.
All four verification checks pass. **This item is closed.**

## Verdicts

- **Run A (confirmed empty): PASS.** The synthetic preview recorded
  `broker_positions_status: "ok"` and `broker_positions: []`, with the
  unchanged proposed orders F buy 2, A buy 3, G buy 3, D buy 3.
- **Run B (untracked F): PASS.** With one synthetic, untracked share
  of F held while F was selected, the preview skipped F at sizing
  ("untracked existing broker position; not mixing strategy and
  manual lots"), recorded
  `{"symbol": "F", "quantity": 1.0, "market_notional": 120.0}`, and
  proposed A buy 4, G buy 4, D buy 4.
- **Fresh archive-only replay of Run B: PASS.** Using only preserved
  artifacts — bars, allowed decision-log fields including the new
  `budget.broker_positions` snapshot, preserved
  `strategy_state.json`, and production code/config defaults — the
  replay reproduced both the F untracked-position skip and the exact
  remaining quantities (A buy 4, G buy 4, D buy 4). The preview's
  proposed orders were expected answers only, never replay inputs.
- **Older log without the snapshot: PASS.** With
  `broker_positions`/`broker_positions_status` removed from Run B's
  log, the replay reported quantities **not reproducible** and
  produced no orders, rather than assuming an empty account.

## The change

In `strategy_runner.py`, sizing's existing single
`broker.paper.positions()` fetch now goes through
`_paper_positions_snapshot_for_sizing`, which returns the exact
positions dict sizing consumes plus the budget fields serializing
that same snapshot. No second fetch is made. The `budget` block gains:

- `broker_positions_status: "ok"` and `broker_positions: [...]` when
  the fetch succeeded. Each entry records exactly `symbol`,
  `quantity`, and `market_notional`, sorted by symbol. An empty list
  is a **confirmed empty** account.
- `broker_positions_status: "unavailable"` and
  `broker_positions: null` (plus `broker_positions_reason`) when the
  positions fetch failed or returned malformed data — never a
  fabricated empty list. `AlpacaLeg.positions()` and the fake leg now
  expose fetch-status metadata (`last_positions_status`) so a failed
  fetch, which still returns `{}` to sizing exactly as before, is not
  mistaken for a confirmed empty account.
- `broker_positions_status: "not_requested"` and
  `broker_positions: null` (plus reason) when the run stopped before
  sizing. Those early-return summaries previously had no `budget`
  block at all; they now carry a minimal budget block containing only
  these snapshot fields, which preserves the distinction for replay
  **without any broker call on blocked days** (guardian-halted,
  market-closed, regime-blocked, and breadth-blocked paths in
  `run_daily`; the same treatment was applied to the after-hours
  path's early returns and budget block for consistency, since it
  also sizes from paper positions and writes a decision log).

Decision logs live under the gitignored local `.cache/` directory
(the execution journal copy is likewise local and gitignored), so no
account snapshot is published to GitHub. The recorded snapshot is the
paper leg's, as approved; the daily preview's live leg remains
disabled.

## Evidence

Verification reuses the synthetic pass-day fixture from
preview-selection-replay-v1 / preview-selection-archive-check-v1
(8 symbols A–H + SPY, regime passes, trace day 2026-12-07, C/D tie
at the cutoff, E already open). Run B seeds the fixture broker with
one filled synthetic buy of 1 share of F; F is not in
`open_entries`, so it is untracked. With F skipped at sizing,
`eligible_new_count` falls from 4 to 3 and `target_notional` rises
from $625.00 to $833.33, which is why the remaining quantities move
from 3 to 4 shares each — the fresh archive-only replay reproduced
those quantities exactly from the preserved snapshot, including
recomputing `existing_notional` from the snapshot's strategy-symbol
positions plus the logged open-buy reservations (both $0.00 here,
matching the logged value).

Driver: `experiments/preview-selection-broker-positions-v1/run_verification.py`
(deterministic, assertions, exit 0; reproduced twice from the
research root with `.venv/bin/python`). Output:
`experiments/preview-selection-broker-positions-v1/preview-selection-broker-positions-v1.json`,
with both runs' recorded snapshots, the replay's reproduced F skip
and quantities against the expected answers, and the older-log
verdict.

New tests in `test_broker_positions_logging.py` (8 tests) cover the
confirmed-empty, populated, unavailable, malformed, and
not-requested shapes; the single-fetch snapshot helper; Alpaca
fetch-failure vs confirmed-empty metadata; and end-to-end dry-run
(confirmed empty) and regime-blocked (not requested) decision logs.
Full agentic-p0 suite: **514 passed** (506 before + 8 new).

## Scope compliance

Synthetic positions only — the live paper account's positions were
never read or recorded in any artifact. No account snapshots
published. No broker call added on blocked days. Sizing behavior
unchanged (logging only; the same positions dict reaches sizing, and
fetch failure still returns `{}`). No reserved data read. No orders
placed. No strategy or gate changes, no tuning. Friday's operating
review and January's gate are unchanged.

**Item closed:** proposed quantities are now reproducible from
preserved artifacts on future regime-pass days, and older logs
without the snapshot continue to report quantities as not
reproducible.
