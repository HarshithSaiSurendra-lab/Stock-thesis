# Two development-only checks — combined report (Dec 6, 2026)

**Date:** 2026-12-06. **Branch:** `research-historical` (worktree
`~/workspace/stock-thesis-research`). **Status:** draft, uncommitted.
**Scope:** development-only (train window 2024-01-02..2026-08-17, 658
days, plus hand-calculated fixtures). The frozen holdout (Aug 18–Nov
13, 2026), the fresh window (Nov 16–Dec 31, 2026), and the Feb–Mar
2027 challenger window were NOT read, rerun, or retuned. No engine
change was made. The engine-adoption decision is HELD by the user.

This report covers the two development-only checks the user authorized
Dec 6, 2026 ~14:29 EST, and leads — as the user asked — with what
changed and which decision, if any, that evidence supports. Full
detail is in the two companion reports: `experiments/exit-decision-
timing-v1.md` (check 1) and `experiments/h7-adjusted-rebuild-v1.md`
(check 2).

---

## Lead — what changed, and which decision, if any, it supports

### What changed

1. **The Ridge summary is corrected.** Retraining still loses, but
   frozen B beats composite A at 10 and 20 bps in the adjusted table
   (B −13.06% vs A −13.58% @10bps, +0.52pp; B −21.22% vs A −30.77%
   @20bps, +9.55pp). The Dec 6 ownership report's "A still leads by
   far" holds only at 0bps (A +7.86% vs B −4.08%) and is wrong at the
   costs that matter. The retraining verdict (C < B at every cost)
   stands; the closure (completed exploratory, no promotion, no
   shadow) stands.

2. **Check 1 — exit-decision timing.** An exit decided after Monday's
   $100 close cannot realise Monday's close. The prior-close
   convention (the registered valuation) overstates the executable
   sale by $20/share when Tuesday opens at $80, understates it by
   $20/share when Tuesday opens at $120, and overstates it by
   $30/share for a halted exit that reopens Wednesday at $70. The gap
   is the overnight move itself — symmetric, not a conservative bias.
   Under prior-close, a halt defers the exit by a day but does not
   change the measured return; the halt's cost shows up only in the
   executable price, which the engine never reports.

3. **Check 2 — H7 rebuilt from adjusted inputs.** H7's selections
   change on 558 of 658 days (84.8%) — on a differing day, 4.35 of
   the 5 names change. H7's return does not merely survive — it
   **grows to +139.37% @10bps** (145% of the Dec 6 saved-weight
   figure +95.96%, 213% of the Dec 4 v2-raw figure +65.37%). The
   anchor roughly survives (+63.54% @10bps, 96% of saved-weight).
   The H7-minus-anchor gap widens from +29.67pp to **+75.83pp**
   @10bps. H7's absolute bar still clears, by more (net10 +139.37%,
   WF 4/4, was 3/4). A split alone cannot create an RSI or momentum
   signal on adjusted prices (verified by fixture). H7 uses no
   volume; the anchor uses volume from a different adjustment than
   its prices (flagged), but its return is robust to the volume
   source (±1.75pp).

### Which decision, if any, that evidence supports

**None on its own.** That is the honest answer, and it is the same
for all three pieces of evidence:

- **The Ridge correction supports no promotion.** The B-beats-A
  finding is on the same development dates (2025-08-01..2026-08-17)
  that the Dec 1 closure covered. Promoting B to the January base
  (frozen) or starting a shadow run on those dates would violate
  the closure. The correction supports correcting the record —
  which this report does — and it notes that the Ridge's terrible
  performance was partly artifact (B and C each gained ~17pp from
  removing the single NFLX fake loss). Whether B deserves a
  **fresh-window evaluation as a separate challenger** (like the
  fundamentals challenger, Feb–Mar 2027) is a new decision for the
  user; the evidence alone does not imply it, because a challenger
  is registered for a future window, not promoted on development
  dates. It is offered as an option below, not as a decision the
  evidence supports.

- **Check 1 supports no change.** It is a trace, not a build. The
  prior-close convention stands as registered; changing the exit
  valuation to next-open would be a strategy change (it changes the
  return of every exit), requiring a re-run of every development
  result, a re-registration of the January base and gates, and a
  change to the dividend rule (from `w_cont` to `w_prev`). The
  engine-adoption decision is held. The trace supports keeping the
  convention while recording the gap — which is what it does — and
  it flags one engine edge case (the first-day cost drop, §2) for a
  future engine pass.

- **Check 2 supports no promotion.** It strengthens H7's train case
  (the bar clears by a wider margin, WF 4/4), but H7's January
  candidacy is the user's decision — H7 already entered January as
  a candidate when its bar cleared on Dec 4, and the rebuild only
  changes how strong the train evidence behind that bar is. The
  engine adoption stays on hold. **H3 gets no promotion on this
  evidence** — this rebuild says nothing about H3, and H3 still
  trails its anchor by 4.42pp @10bps on the Dec 6 evidence (the
  user already ruled on this Dec 6).

**The decisions that remain are the user's:** H3 candidacy (no
promotion — already ruled), engine adoption (held), H7's January
candidacy (H7 enters as before; whether the strengthened train case
changes anything about its standing is the user's call), and whether
to register frozen B as a future fresh-window challenger (an option,
not implied by the evidence).

---

## §1. The Ridge correction (verified)

From the Dec 6 adjusted table (`experiments/backtest-engine-
correction-v2-ownership/ownership-replay-v1.json`, adaptive ranker
arms — Milo re-verified every figure from the JSON Dec 6):

| | @0bps | @10bps | @20bps |
|---|---|---|---|
| A (composite v2) | +7.86% | −13.58% | −30.77% |
| B (frozen Ridge) | −4.08% | **−13.06%** | **−21.22%** |
| C (retrained Ridge) | −6.66% | −14.72% | −22.10% |
| B − A | −11.94pp | **+0.52pp** | **+9.55pp** |
| C − B (retraining) | −2.58pp | −1.66pp | −0.88pp |

- **Retraining still loses.** C is behind B at every cost
  (−2.58 / −1.66 / −0.88pp at 0/10/20bps). The closure stands.
- **But frozen B beats composite A at 10 and 20 bps.** The Dec 6
  report's "A still leads by far" was the 0bps reading (A +7.86%
  vs B −4.08%, a 11.94pp lead). At 10bps B is ahead by 0.52pp; at
  20bps by 9.55pp. The summary is corrected as the user asked.
- **Why B improved so much.** B and C each gained ~17pp from the
  ownership correction (B +16.95pp @10bps, C +17.23pp) — almost all
  of it from removing the single NFLX fake loss (NFLX w 0.20 →
  −17.85pp). A gained only +2.41pp @10bps (it held no affected
  symbol on any artifact date). The correction did not make the
  Ridge good — B and C are still deeply negative after costs — it
  removed a fake loss that was flattering A by comparison.

---

## §2. Check 1 — when the exit decision actually becomes known

Full detail: `experiments/exit-decision-timing-v1.md`. Tests:
`test_exit_decision_timing_v2.py` (4 hand-calculated tests, all
passing). The engine is unchanged; the prior-close results are
preserved for comparison.

**When the decision becomes known.** The signal is computed from
data through Monday's close, so an exit decided on Monday's close
data is known only **after Monday's close**. The market is closed
by then. The seller cannot realise Monday's $100 close. The
earliest executable price is Tuesday's open (Wednesday's open, if
Tuesday is halted).

**The three scenarios (10 shares, $1,000 notional; cash before $0,
fully invested; entry cost sunk):**

| Scenario | Prior-close (v2, registered) | Executable | Gap |
|---|---|---|---|
| (A) Tue open $80 | Sale $100, cash $1,000.00, P&L $0 (0%) | Sale $80, cash $800.00, P&L −$200 (−20%) | Prior-close **OVERSTATES by $20/share** |
| (B) Tue open $120 | Sale $100, cash $1,000.00, P&L $0 (0%) | Sale $120, cash $1,200.00, P&L +$200 (+20%) | Prior-close **UNDERSTATES by $20/share** |
| (C) Halted, Wed open $70 | Sale $100, cash $999.00, P&L $0 (0%) | Sale $70, cash $699.00, P&L −$300 (−30%) | Prior-close **OVERSTATES by $30/share** |
| (C) Wed close $75 (alt.) | Sale $100, cash $999.00, P&L $0 (0%) | Sale $75, cash $749.00, P&L −$250 (−25%) | Prior-close **OVERSTATES by $25/share** |

The gap is the overnight move itself — symmetric, not a
conservative bias. It is largest for the halted exit (30%), because
the seller is stuck through the halt and the reopening move. Under
the prior-close convention a halt defers the exit by a day but does
not change the measured return (control test: same $998.00 engine
equity with or without the mask); the halt's cost shows up only in
the executable price.

**What the tests pin (v2 prior-close behaviour only):** (A) and (B)
— exit valued at Monday's $100 close, overnight P&L 0, equity 1.00
(cost_bps=0). (C) — weight frozen Tuesday at 1.0 (valued at $100,
Tuesday's $110 print ignored by the halt mask, no cost Tuesday),
exit executes Wednesday, equity 0.998001 at cost_bps=10 (entry cost
$1.00 + exit cost $1.00; no cost is charged Tuesday because no trade
happened — the cost moves with the exit to Wednesday). The next-open
figures are hand-calculated ledgers in the note, NOT engine output.

**Engine edge case found (not fixed — trace only, flagged for a
future engine pass).** The cost is computed from
`held_w.diff().fillna(0.0)` (`backtest_v2.py:452`); the first day's
held weight is NaN (the 1-bar lag has no prior signal), so an entry
on the second day of a panel has its cost silently dropped — unless
`_enforce_min_hold_v2` runs (min_hold_days > 1 or a halt mask),
which fills the NaN to 0 first. Milo verified the code path.
Impact on the Dec 4/Dec 6 figures: only construction (a) and the
adaptive ranker use min_hold_days=1; the dropped cost is one 10bps
entry (~0.1pp) at the start of a 658-day panel — negligible, no
re-run needed. Registered v2/v3 (min_hold 5) and H3/H7 (min_hold
10) are unaffected (the min-hold path fills the NaN).

**What would have to be decided to change the exit valuation:**
(1) adopt next-open exit valuation (a strategy change); (2) change
the engine (add an exit execution leg; define the halt exit price);
(3) re-run every development result; (4) re-register the January
base and gates; (5) change the dividend rule with it (from `w_cont`
to `w_prev`, per spec ambiguity (b)). None of that is decided here.

---

## §3. Check 2 — H7 rebuilt from corporate-action-consistent inputs

Full detail: `experiments/h7-adjusted-rebuild-v1.md`. Driver:
`experiments/h7-adjusted-rebuild-v1/run_h7_adjusted_rebuild.py`.
Results: `experiments/h7-adjusted-rebuild-v1/h7-adjusted-rebuild-
v1.json`. Tests: `test_h7_adjusted_rebuild.py` (5 tests, all
passing). Parameters frozen (H7 rebal 5 / min-hold 10 / max-pos 5;
anchor v3 the same; C1c signal; v3 selection). Train window only.

**How many selections change.** H7's top-5 differ on **558 of 658
days (84.8%)** — on a differing day, **4.35 of the 5 names change**
(the adjusted-feature top-5 is almost entirely different). The
anchor v3's selected set changes on 423/658 days (64.3%), by ~11.6
names on a differing day. In the 30 days after every one of the 13
split/spin-off events, H7's picks differ on **100% of days** (PANW
84%) — the feature-contamination mechanism from the Dec 6 report
§6, confirmed directly. But the changes are not confined to split
windows (~74% even far from splits): the dividend adjustment shifts
the cross-sectional z-scores everywhere.

**How much of H7's reported return survives.** It grows:

| | @0bps | @10bps | @20bps | Trades | WF |
|---|---|---|---|---|---|
| H7 v2-raw (Dec 4) | +78.74% | +65.37% | +52.99% | 198 | 3/4 |
| H7 saved weights (Dec 6) | +111.80% | +95.96% | +81.29% | 198 | 3/4 |
| **H7 adjusted feature** | **+160.25%** | **+139.37%** | **+120.15%** | **210** | **4/4** |
| Anchor v2-raw (Dec 4) | +75.16% | +57.93% | +42.38% | 444 | 3/4 |
| Anchor saved weights (Dec 6) | +84.44% | +66.29% | +49.92% | 444 | 3/4 |
| **Anchor adjusted feature** | **+81.33%** | **+63.54%** | **+47.49%** | **603** | **4/4** |

H7 adjusted-feature is **145% of the saved-weight figure** and
**213% of the v2-raw figure** @10bps (+43.41pp and +74.00pp). The
anchor roughly survives (96% of saved-weight, 110% of v2-raw).
The H7-minus-anchor gap widens from +29.67pp (saved-weight) to
**+75.83pp** (adjusted-feature) @10bps (+27.36pp → +78.92pp @0bps;
+31.37pp → +72.66pp @20bps). H7's absolute bar (net10 > 40%, WF ≥
3/4) **still clears, by more: net10 +139.37%, WF 4/4**.

Why it grows: H7 is a mean-reversion design — it buys oversold
names (RSI < 30). On raw prices a split creates a FAKE oversold
signal, so the raw-feature H7 buys stocks right after a split,
mistaking a corporate action for a dip. Those fake entries
underperform. Removing them removes the drag, and the return rises.
The saved-weight replay kept those fake picks (it only fixed the
prices), so it understated H7. The adjusted-feature rebuild is the
first H7 number that reflects genuinely oversold picks.

**Verification (c) — a split alone cannot create an RSI or momentum
signal.** Fixture (2:1 split, flat $100 series, day 150): on
**adjusted** prices RSI(14) stays **exactly 50.0** and
momentum(126,21) stays **exactly 0.0** — no signal. On **raw**
prices the same split drives RSI **below 30** (H7's oversold
trigger) and momentum to **exactly −0.50** for days 171–276 — a fake
signal, proving the test has power.

**Verification (d) — price and volume inputs come from compatible
feeds.** **H7 does not use volume** — its five C1c features are
computed from `close` only; a 10× volume step leaves them exactly
identical (test with power check). The **anchor v3 does use volume**
(OBV slope, Klinger, MFI), and the feeds are **not fully
compatible**: adjusted volume is on a drifting, unexplained scale
(NVDA adj/raw ratio median 0.0273, range 0.0017–0.2796; it drops
0.28× across NVDA's 10:1 split while raw volume rises 4.51×).
So the anchor PRIMARY uses **adjusted OHLC + raw volume** (different
adjustments — flagged explicitly); the SENSITIVITY (both adjusted)
gives +61.79% vs the primary's +63.54% @10bps — only **1.75pp**
apart, so the anchor's return is robust to the volume source. A
split-consistent volume series was not built; the primary +
sensitivity bracket the answer instead.

**Reproduction gates: 0 failures.** Legacy reproduces exactly (H7
+64.06% @10bps, 198 trades; anchor +85.48%, 444 trades). v2-raw
reproduces the Dec 4 figures exactly (H7 +65.37%; anchor +57.93%).
v2-on-adjusted with raw signals reproduces the Dec 6 replay exactly
(H7 +95.96%; anchor +66.29%). The driver stops (exit 1, no output)
on any failure. A driver bug was found and fixed during the work
(the first run failed all gates — 0.0000, 0 trades — because the
raw signal's date-normalized index was reindexed against the
wall-time prices index, matching nothing; the same silent all-NaN
failure mode as the Dec 6 ownership driver; fixed by normalizing
all raw panels to the date-only index before alignment). The
adjusted-feature figures in that first (failed) run were invalid
and were not used; the numbers above are from the fixed run,
verified by the 0-failure gates.

---

## §4. Verification (for the record)

- **Full research suite: 433 passed, 0 failed** (Milo re-ran it
  himself on the final state, Dec 6, 2026, 288.56s). That is the
  424 from the Dec 6 ownership work + 4 exit-timing tests + 5
  H7-rebuild tests.
- **Legacy engine untouched:** `backtest.py` not modified.
  `backtest_v2.py` not modified by either check (the rebuild uses
  the existing v2 engine on adjusted inputs; the trace pins the
  existing prior-close behaviour).
- **January sealed.** Train window and fixtures only; the holdout,
  fresh window, and challenger window were not read, rerun, or
  retuned. No change to the January runbook, gate reader, or base
  registration.
- **The Dec 4 §7 items are still open and are NOT decided by this
  report:** H3 candidacy (no promotion on this evidence — user,
  Dec 6) and engine adoption (held — user, Dec 6).
- **The Dec 6 ownership follow-ups that are still NOT done:** the
  split-only replay (separates dividends from compounding in the
  §2.3 residual); the SMA50/Form 4 dividend quantification + GE/MMM
  spin-off holding check; the split-consistent volume series (§3d
  above); the engine all-NaN guard (raise on all-NaN prices) and
  the first-day cost edge case (§2 above) — both are future engine
  passes, each needing its own decision.

## Files (all in the research worktree)

- This report: `experiments/development-checks-dec06-combined-report.md`.
- Check 1: `experiments/exit-decision-timing-v1.md`,
  `test_exit_decision_timing_v2.py`.
- Check 2: `experiments/h7-adjusted-rebuild-v1.md`,
  `experiments/h7-adjusted-rebuild-v1/run_h7_adjusted_rebuild.py`,
  `experiments/h7-adjusted-rebuild-v1/h7-adjusted-rebuild-v1.json`,
  `test_h7_adjusted_rebuild.py`.
