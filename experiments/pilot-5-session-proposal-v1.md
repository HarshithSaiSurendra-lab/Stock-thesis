# Five-session paper-only pilot — proposal (v1)

**Status:** PROPOSAL, not approved. No paper orders are approved. The
daily job stays in preview (dry-run only). The formal 60-trading-day
soak stays after January's review. The pilot does NOT start the soak
clock.

**Purpose:** test order submission, fills, and reconciliation against
the REAL Alpaca paper broker — the machinery is verified only against
the fake broker so far. Finding quirks in 5 sessions and fixing them
beats discovering them on day 1 of the soak, where a machinery bug
would contaminate the soak's exit gate.

## The mechanism: a frozen 4:15 p.m. decision carried into the next session

The daily run decides at 16:15 ET, after the close. A submission at
16:15 is impossible — the market is closed, and the runner blocks real
submissions when the market is closed (`strategy_runner.py:2534-2535`).
So the pilot adds a MORNING submission step that carries the frozen
decision into the next session:

1. **Freeze the decision at 16:15.** The 16:15 run records the
   decision exactly as today: the symbol, the side (buy/sell), the
   quantity, the signal that produced it, and the decision timestamp.
   That record is the frozen decision. It is NOT re-derived in the
   morning.
2. **Morning submission step (new, ~09:30 ET the next trading day).**
   The step reads the frozen decision and, BEFORE submitting, rechecks
   three things against CURRENT state:
   - **The current quote** — a fresh IEX quote for the symbol (same
     validity rules the runner uses: bid/ask present and positive,
     not crossed, age within the 120s cap). If the quote is missing,
     stale, or crossed, the order is BLOCKED and the reason is
     recorded.
   - **The current position** — the paper account's actual holding in
     the symbol, and whether an intent or open order already exists
     for it. If the position already matches the decision (or an
     order is already working), the order is BLOCKED (or skipped) and
     the reason is recorded. This is the duplicate guard.
   - **The risk limits** — the same limits the 16:15 run used
     (guardian floor, regime gate, position sizing). If the regime
     flipped overnight or the floor tripped, the order is BLOCKED and
     the reason is recorded.
   If all three rechecks pass, the order is submitted exactly as the
   frozen decision specifies (same symbol, side, quantity). The
   morning step never changes the signal, the symbol, or the
   quantity — it only decides submit-or-block.
3. **If a check blocks the order, record the reason.** The block is a
   finding, not a failure: the per-session report records the frozen
   decision, which check blocked it, and why. A blocked order
   submits nothing.

## What is recorded, separately, per order

Three values, kept distinct — they are NOT the same number:

- **The opening price** — the open of the next session (the price the
  backtest uses as the entry price).
- **The timestamped quote at the actual submission time** — the IEX
  quote the morning step consumed (bid, ask, feed, quote timestamp,
  decision/submission timestamp). A 9:30 submission can arrive AFTER
  the opening trade, so this quote is the price at submission, not
  the open.
- **Any simulated fill** — the fill price and timestamp from the
  paper broker (the actual fill, whenever it happens). A market order
  submitted at 09:30 may fill at ~09:35, not at the 09:30 open
  auction — so the fill is recorded with its own timestamp, separate
  from the open and from the submission quote.

## How the machinery is judged

- **Pass/fail: reconciliation.** Orders, fills, and positions must
  reconcile: the intent store matches Alpaca, no unprotected
  positions, no missed critical alerts, exact-once submissions
  (one logical order → at most one broker order), no duplicate
  submissions across the restart. If the machinery reconciles cleanly
  across the 5 sessions, it passes.
- **Diagnostic, not pass/fail: fill-versus-open.** The difference
  between the actual fill and the opening price is recorded as a
  diagnostic — it does NOT decide whether the machinery works. But
  fill-versus-open mixes two things: the price movement between the
  open and the submission time, and the execution cost between
  submission and the fill. So the REFERENCE for simulated execution
  cost is the timestamped submission quote, not the open. The
  submission quote is recorded as BOTH bid and ask; its midpoint is
  (bid + ask) / 2. The simulated execution cost is reported versus
  the submission midpoint in basis points, with a positive number
  meaning a worse fill: for a buy, 10,000 × (fill − midpoint) /
  midpoint; for a sell, 10,000 × (midpoint − fill) / midpoint. It is
  labeled as simulated and IEX-referenced. This gives a consistent
  comparison across buys and sells (a positive number always means a
  worse fill). Fill-versus-open is reported separately as the total
  (movement before submission + execution cost). (The overnight move
  — Tuesday open minus Monday close — is a market move the decision
  could not capture, not an execution cost; it is reported separately
  from both.)

## Bounds

- **5 trading sessions, paper money only.** $0 live capital.
- Kill switch (`touch KILL_SWITCH`), guardian halt, alerts, and the
  heartbeat all active, as in the soak design.
- SEPARATE from the daily job, which stays in preview/dry-run. The
  pilot is its own run, its own report.
- Per-session reports + a final report with the per-order analysis
  (frozen decision, recheck results, submission or block reason,
  opening price, submission quote, fill, reconciliation).
- **Caveat:** if all 5 sessions are regime-blocked, the pilot submits
  nothing and reports that the gate held — useful, not a machinery
  test.
- The 60-day soak clock does NOT start with the pilot.

## What needs deciding before the pilot starts

- The morning-submission mechanism above (this proposal) — approved
  by the user before any paper order.
- The 5 sessions' dates (the first eligible session after approval,
  skipping regime-blocked days as they come).
- The exact morning submission time (09:30 ET at the open, or a few
  minutes after the open so the opening auction has settled — the
  fill-versus-open diagnostic is recorded either way).

## Open design point — resolved by this proposal

The earlier open point was: the 16:15 run decides, but nothing yet
submits at the open. This proposal resolves it: the morning step
PRESERVES the original signal (no re-derivation) and rechecks the
current quote, position, and risk limits before submission. If a
check blocks the order, the reason is recorded.
