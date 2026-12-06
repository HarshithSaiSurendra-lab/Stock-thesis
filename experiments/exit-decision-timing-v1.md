# Exit-decision timing — when the exit decision actually becomes known

**Date:** 2026-12-06. **Branch:** `research-historical` (worktree
`~/workspace/stock-thesis-research`). **Status:** trace/analysis only,
uncommitted. **Scope:** development-only fixtures. The frozen holdout
(Aug 18–Nov 13, 2026), the fresh window (Nov 16–Dec 31, 2026), and the
Feb–Mar 2027 challenger window were NOT read, rerun, or retuned. No
Sheet, registry, or PROGRESS.md entry was written; the parent logs after
verifying. This note does NOT change the engine: the v2 prior-close exit
valuation is the registered convention and is PRESERVED here for
comparison, shown side by side with the executable alternative. The
engine-adoption decision is HELD by the user.

## When the exit decision becomes known

The signal is computed from data through day t's close, so an exit
decided on Monday's close data is known only **after Monday's close**.
The market is closed by then. The seller therefore **cannot realise
Monday's $100 close** — there is no trade at that price after the
decision exists. The earliest executable price is **Tuesday's open**
(or Wednesday's open, if Tuesday is halted).

The v2 engine's registered exit valuation (ownership spec, ambiguity
(f)) is the **prior close**: a position held on day d-1 and not on day
d is valued at the close of day d-1 (the last day it was held); the
overnight move from close[d-1] to open[d] is NOT captured by the seller
(the cash sits idle from the close of the last held day). That is an
accounting convention — it values the exit at a price the seller could
not actually trade at, because the decision did not exist until after
that close. This note traces the gap between the convention and the
executable price.

## Setup (all scenarios)

- **10 shares**, bought at $100/share = **$1,000 notional**. Weight 1.0
  in the engine = 10 shares. Every $ figure below is for 10 shares, so
  the P&L is unambiguous.
- The position is **held at Monday's $100 close**. The exit is decided
  **after** that close.
- **Cash before** (at Monday's close) = **$0** — fully invested in the
  10 shares. The entry cost is sunk (paid when the position was entered,
  before this window); see the reconciliation note in scenario (C).
- **Cash after = cash before + shares × sale price − costs.** The ledger
  arithmetic closes on every row below.
- Scenarios (A) and (B) use **cost_bps=0** in the engine fixture, so the
  cost column is $0. The exit cost at 10bps would be $1.00 on a $1,000
  sale, identical in both conventions, so it does not affect the gap.
  Scenario (C) uses **cost_bps=10** and the cost term is shown.
- The **prior-close** column is the v2 engine's output (pinned by the
  tests in `test_exit_decision_timing_v2.py`). The **executable**
  columns are hand-calculated ledgers, NOT engine output — computing
  them in the engine would require an engine change, which is not made
  here.

## Scenario (A) — Tuesday opens at $80

| | Prior-close (v2, registered) | Executable next-open (Tue open) |
|---|---|---|
| Shares held | 10 | 10 |
| Cash before (Mon close) | $0 | $0 |
| Sale price | $100.00 (Mon close) | $80.00 (Tue open) |
| Gross proceeds (10 × sale price) | $1,000.00 | $800.00 |
| Cost (exit) | $0.00 (cost_bps=0) | $0.00 (cost_bps=0) |
| **Cash after** | **$1,000.00** | **$800.00** |
| **Overnight P&L** | **$0.00 (0.00%)** | **−$200.00 (−20.00%)** |

**The prior-close convention OVERSTATES the executable sale by
$20.00/share ($200.00 on 10 shares, 20.00%).** The engine reports the
exit as flat (overnight P&L $0); a seller who actually exits at
Tuesday's open loses $200 overnight. The $20/share is the overnight
move the seller bears because the decision came after Monday's close.

## Scenario (B) — Tuesday opens at $120

| | Prior-close (v2, registered) | Executable next-open (Tue open) |
|---|---|---|
| Shares held | 10 | 10 |
| Cash before (Mon close) | $0 | $0 |
| Sale price | $100.00 (Mon close) | $120.00 (Tue open) |
| Gross proceeds (10 × sale price) | $1,000.00 | $1,200.00 |
| Cost (exit) | $0.00 (cost_bps=0) | $0.00 (cost_bps=0) |
| **Cash after** | **$1,000.00** | **$1,200.00** |
| **Overnight P&L** | **$0.00 (0.00%)** | **+$200.00 (+20.00%)** |

**The prior-close convention UNDERSTATES the executable sale by
$20.00/share ($200.00 on 10 shares, 20.00%).** The gap is symmetric
with (A): the prior-close convention ignores the overnight move in
either direction. It is not a conservative bias — it is a missing
overnight leg, positive or negative depending on the gap.

## Scenario (C) — halted exit that reopens lower

Exit decided after Monday's close. **Tuesday is HALTED** (no trade —
the bar prints $110, which the halt mask ignores). **Wednesday
reopens at $70 (open) and closes at $75.** The exit executes Wednesday.

| | Prior-close (v2, registered, deferred exit) | Executable Wed open (choice) | Executable Wed close (alternative) |
|---|---|---|---|
| Shares held | 10 | 10 | 10 |
| Cash before (Mon close) | $0 | $0 | $0 |
| Sale price | $100.00 (Mon close — the last tradeable close) | $70.00 (Wed open) | $75.00 (Wed close) |
| Gross proceeds (10 × sale price) | $1,000.00 | $700.00 | $750.00 |
| Cost (exit, 10bps) | $1.00 | $1.00 | $1.00 |
| **Cash after** | **$999.00** | **$699.00** | **$749.00** |
| **Overnight P&L** (from Mon close) | **$0.00 (0.00%)** | **−$300.00 (−30.00%)** | **−$250.00 (−25.00%)** |

**The prior-close convention OVERSTATES the executable sale by
$30.00/share at the Wednesday open ($300.00 on 10 shares, 30.00%),
or $25.00/share at the Wednesday close ($250.00, 25.00%).**

The cost term (per-leg on the actual weight change, at 10bps,
hand-calculated): the exit is a weight change of 1.0 (10 shares),
so the cost is 1.0 × 10/10000 = 0.001 of equity = **$1.00** on the
$1,000 notional. No cost is charged on Tuesday (no trade happened —
the weight is frozen, not changed); the exit's cost is charged on
Wednesday, when the weight actually changes. That is the cost TIMING
the halt creates: the cost moves with the exit, from Tuesday to
Wednesday.

**Which close is "the last day held"?** The position is held through
Tuesday (the weight is frozen at 1.0 by the halt), so the last day
held is Tuesday. But Tuesday was halted, so there is no tradeable
Tuesday close — the $110 print on Tuesday's bar is ignored by the
halt mask (the engine forces Tuesday's return to 0). The valuation
therefore falls back to the last tradeable close: **Monday's $100**.
The engine's equity on the halted Tuesday is unchanged ($999.00 after
the entry cost), and the deferred exit on Wednesday is valued at that
same $100.

**Reconciliation with the engine.** The engine's final equity in the
halted fixture is $998.00 (0.998001 × $1,000), which is $1.00 below
the ledger's prior-close cash-after ($999.00). The $1.00 is the ENTRY
cost, charged on Monday (the entry day) and sunk before this window —
the ledger isolates the exit, so it shows only the exit cost. The
engine test asserts the full $998.00 including both costs. (The
engine applies the exit cost to the $999.00 equity at the time of the
exit, giving $0.999 rather than $1.00 — a $0.001 compounding
difference, immaterial; the ledger uses $1.00.)

**Control (no halt mask).** The same fixture without the halt mask
exits on Tuesday (weight 0 on Tuesday) with the same final engine
equity ($998.00). The halt defers the exit by a day but, under the
prior-close valuation, does not change the measured return. The
EXECUTABLE price does change: a Tuesday exit would realise Tuesday's
open, while the halted exit realises Wednesday's open ($70) — $30/share
lower in this fixture. The halt's cost is in the executable price, not
in the prior-close valuation.

## The prior-close results, preserved

The v2 engine's prior-close figures (the registered convention) are
NOT replaced by this trace — they are preserved here for comparison.
All three scenarios value the exit at Monday's $100 close, overnight
P&L $0:

| Scenario | Engine exit value | Engine overnight P&L | Engine final equity | Executable sale | Gap (prior-close minus executable) |
|---|---|---|---|---|---|
| (A) Tue open $80 | $100/share | $0 (0%) | $1,000.00 | $80/share | **+$20/share (overstates)** |
| (B) Tue open $120 | $100/share | $0 (0%) | $1,000.00 | $120/share | **−$20/share (understates)** |
| (C) Halted, Wed open $70 | $100/share | $0 (0%) | $998.00* | $70/share | **+$30/share (overstates)** |
| (C) Halted, Wed close $75 (alt.) | $100/share | $0 (0%) | $998.00* | $75/share | **+$25/share (overstates)** |

\* Scenario (C) equity is $998.00 (cost_bps=10: entry cost $1.00 +
exit cost $1.00). Scenarios (A)/(B) use cost_bps=0, so their equity
is $1,000.00. The gap column is a price gap, unaffected by the cost
(the exit cost is the same $1.00 in every (C) column).

## Ambiguities flagged (before choosing)

1. **Halted exit's Wednesday execution: open or close?** CHOICE MADE:
   the executable sale is at **Wednesday's OPEN ($70)** — the earliest
   price the seller can actually realise, consistent with the "earliest
   executable price" framing used for Tuesday in (A)/(B). The seller
   has been trying to exit since Tuesday; the open is the first
   opportunity. ALTERNATIVE: Wednesday's CLOSE ($75) — the seller
   could also hold through Wednesday and exit at the close, capturing
   the $70→$75 intraday move (+$5/share). The close alternative is
   shown in the ledger above so the choice is visible: it narrows the
   gap from $30/share to $25/share but does not change its sign. If
   the exit valuation were ever changed to next-open, the open would
   be the natural execution price (the entry rule already uses the
   next open); a close execution would be a different rule and would
   need its own registration.
2. **What "cash before" means.** Cash before is $0 because the
   investor is fully invested (10 shares, $0 cash). The entry cost is
   treated as sunk (paid when the position was entered, before this
   window). An alternative presentation would start from the total
   wealth at Monday's close ($999.00 in scenario (C), after the entry
   cost) rather than the position value ($1,000). The ledger uses the
   position value so the overnight P&L is the pure price move; the
   reconciliation with the engine's equity is stated in scenario (C).
3. **First-day cost edge case (found while building the fixtures).**
   The cost is computed from `held_w.diff().fillna(0.0)`, and the
   first day's held weight is NaN (the 1-bar lag has no prior signal).
   So an entry on the SECOND day of a fixture has its cost silently
   dropped (the diff against NaN is NaN → 0) — UNLESS
   `_enforce_min_hold_v2` runs (min_hold_days > 1, or a halt mask is
   present), which fills the NaN to 0 first. In scenario (C) the halt
   mask makes the entry cost charge; without the mask the same fixture
   would drop it (the first control-test draft failed on exactly this:
   equity 0.999 instead of 0.998001). The (C) fixture carries a
   warm-up Thursday so the entry cost is charged in both the halted
   and the control test. This is a pre-existing engine edge case, NOT
   fixed here — this is a trace, not an engine change. It is flagged
   because it affects cost accounting on the first held day, and a
   future engine pass should decide whether the first day's diff
   should be treated as a change from 0 (charging the entry cost) or
   as no change.
4. **"Decided after Monday's close" — at the close or after it?**
   The signal is computed from data through Monday's close, so the
   decision is known after the close. The engine's convention treats
   the signal at Monday's close as determining Tuesday's holding. The
   trace takes "decided after Monday's close" to mean the decision
   exists only once Monday's close data is known — which is after the
   market has closed, so Monday's close price is not executable. An
   alternative reading — that the decision is made DURING Monday's
   session, before the close — would make Monday's close executable,
   but it would require the signal to be known before the close data
   it is computed from, which is look-ahead. The after-close reading
   is the only one consistent with the engine's own signal timing.

## What this means

**Does the trace change the exit-valuation choice (prior close vs
next open)? This trace does NOT decide that.** The engine-adoption
decision is HELD by the user, and changing the exit valuation from
prior close to next open would be a STRATEGY CHANGE (it changes the
return of every exit, and therefore every existing v2 result) — it is
not decided here.

**What the trace shows:**

- The prior-close convention systematically ignores the overnight
  move between the last held close and the next open. The gap is the
  overnight return itself: −20% in (A), +20% in (B), −30% in (C).
  It is symmetric — it overstates the sale when the stock gaps down
  and understates it when the stock gaps up. It is not a conservative
  bias; it is a missing leg.
- The gap is largest exactly when it matters most: a halted exit
  that reopens lower (C) gaps by $30/share (30%), because the seller
  is stuck through the halt and the reopening move.
- Under the prior-close convention, a halt defers the exit by a day
  but does not change the measured return (the control test: same
  $998.00 equity with or without the mask). The halt's cost shows up
  only in the executable price — which the engine never reports.
- The engine already models entry execution (the next open, intraday
  only) but has no equivalent model for exit execution. The entry
  rule is explicit because the engine computes an entry-day intraday
  return; the exit has no execution price in the model, so it falls
  back to the last held close.

**What would have to be decided to change it:**

1. **Adopt the next-open exit valuation.** The exiting position
   would be credited with the overnight move from close[d-1] to
   open[d] on the exit day (symmetric with the entry rule). This is
   a strategy change, not an accounting correction.
2. **Change the engine.** The return decomposition would need an
   exit leg: the portion sold on day d earns the overnight return
   (open[d] − close[d-1]) / close[d-1], and the halt rule would need
   a defined exit execution price (open vs close — see ambiguity 1).
   The current engine has no exit execution model; adding one is an
   engine change, not a trace.
3. **Re-run every development result.** The next-open valuation
   changes the return of every exit, so every v2 (and legacy)
   development figure would move. The size of the move depends on
   how often the designs exit into overnight gaps — it is not
   quantified here.
4. **Re-register the January base and gates.** The fresh-validation
   base (construction (a)) and the gate reader compare candidates
   against the base under one execution convention. Changing the
   exit valuation changes the base, so the runbook, the gate reader,
   and the base reference would all need re-registration. The
   January window stays sealed until that is decided.
5. **Change the dividend rule with it.** The spec's ambiguity (b)
   records the coupling: if the exit valuation moves to the next
   open, the dividend credit must move from the continuing portion
   (`w_cont`) to the weight held the day before (`w_prev`) — because
   a seller on the ex-date would then realise the overnight move to
   the ex-dividend open, and crediting the dividend on `w_cont`
   would no longer be consistent with the exit valuation.

Until those decisions are made, the prior-close convention stands as
the registered valuation, and this trace is the record of what it
omits: the overnight move, in either direction, on every exit.

## Files

- This note: `experiments/exit-decision-timing-v1.md`.
- Tests: `test_exit_decision_timing_v2.py` (4 tests — the $80 open,
  the $120 open, the halted exit with costs, and the no-mask control;
  all passing). The tests pin the v2 prior-close behaviour only; the
  next-open figures are hand-calculated ledgers in this note, NOT
  engine output.
- Spec: `experiments/ownership-spec-v1.md`, ambiguity (f) (exit
  valuation pinned to the prior close).
- Engine: `backtest_v2.py` — UNCHANGED by this work (no engine
  change; trace only). `backtest.py` (legacy) — UNTOUCHED.
