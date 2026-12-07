# Next-open exit comparison v1 — v2 (prior-close) vs v3 (next-open)

**Development-only. Train window only (2024-01-02..2026-08-17, 658 days). This is a
comparison, NOT an adoption.** It does not change the January runbook, gate reader, or
base registration, and it does not adopt v3 for January. The engine-adoption decision
stays HELD. H7 stays in its existing January candidate slot; H3 stays unpromoted; Ridge
stays closed. The frozen holdout (Aug 18–Nov 13, 2026), the fresh window
(Nov 16–Dec 31, 2026), and the Feb–Mar 2027 challenger window were NOT read, rerun, or
retuned.

The user authorized this Dec 6, 2026 ~19:52 EST, with the two follow-up verifications
added Dec 6, 2026 ~20:03 EST ("Proceed as planned"): (1) freeze the same ORDER
decisions but do NOT force identical FILLS — report any fill difference as its own line,
separate from a pick change; add a replacement purchase to the halted-$70 test so the
capital-timing constraint is visible; (2) one REAL ex-dividend example from the actual
H7/anchor data, reconciling the adjusted-price path and the raw-price-plus-dividend path
to a single total return.

Driver + JSON: `experiments/next-open-exit-comparison-v1/` (driver
`run_next_open_exit_comparison.py`, output `next-open-exit-comparison-v1.json`, real
ex-dividend finder `find_real_exdiv.py` + `real-exdiv-example-v1.json`). Engine:
`backtest_v3.py` (`EXECUTION_VERSION = "v3"`), tests `test_backtest_v3.py` (18 tests).

## Lead — the three numbers at 10bps per leg

| | H7 | Anchor | H7's lead (gap) |
|---|---|---|---|
| v2 (prior-close) | +139.37% | +63.54% | +75.83pp |
| v3 (next-open) | **+161.38%** | **+84.26%** | **+77.12pp** |
| **Change (v3 − v2)** | **+22.01pp** | **+20.72pp** | **+1.29pp** |

- **H7's change: +22.01pp** at 10bps (fee +0.00pp, exit +22.01pp).
- **The anchor's change: +20.72pp** at 10bps (fee +0.00pp, exit +20.72pp).
- **The change in H7's LEAD: +1.29pp** — the H7-minus-anchor gap widens from +75.83pp
  to +77.12pp. The next-open exit lifts both designs by roughly the same amount
  (~+21–22pp), so H7's lead barely moves. The exit-timing correction is a level shift
  that applies to the anchor almost as much as to H7; it is NOT an H7-specific gain.

The fee vs exit split adds up exactly (fee + exit = total) at every cost, for both
designs:

| | fee (v3pc − v2) | exit (v3no − v3pc) | total (v3no − v2) |
|---|---|---|---|
| H7 @0bps | +0.00pp | +23.91pp | +23.91pp |
| H7 @10bps | +0.00pp | +22.01pp | +22.01pp |
| H7 @20bps | +0.00pp | +20.25pp | +20.25pp |
| Anchor @0bps | +0.00pp | +22.93pp | +22.93pp |
| Anchor @10bps | +0.00pp | +20.72pp | +20.72pp |
| Anchor @20bps | +0.00pp | +18.71pp | +18.71pp |

The first-entry fee effect is **exactly 0.00pp for H7 and the anchor at all three costs**,
as expected: H7/anchor use min_hold_days=10, so `_enforce_min_hold` already fills the
NaN first held weight in v2 and the first entry's cost IS charged there. This was
verified empirically (v3(prior_close) reproduces v2 exactly: +139.37% / +63.54% @10bps),
not assumed. The fee fix only bites where min-hold is 1 — see construction (a) below.

## Walk-forward — does the conclusion survive?

**Yes. The walk-forward conclusion survives.** H7 is 4/4 under both v2 and v3 at all three
costs; the anchor is 4/4 under both at 0/10bps. H7's bar under v3(next_open) at 10bps —
net +161.38% (> 40%) AND WF 4/4 (≥ 3/4) — **PASSES**.

One nuance: the anchor's WF at **20bps drops to 3/4 under v3** (from 4/4 under v2). The
anchor still clears its own bar (its bar is not the H7 bar), but the 20bps fold is the
one place where the next-open exit costs a fold. H7's WF is 4/4 under v3 at every cost.

### H7 vs the anchor in EACH walk-forward period (per-fold, not just the count)

H7 does **not** beat the anchor in each fold — and the next-open exit **changes nothing
about this**: the per-fold winners are identical under v2 and v3 at every cost.

@10bps (131 days per fold):

| Fold | Window | v2: H7 sharpe vs anchor | v2: H7 ret vs anchor | v3: H7 sharpe vs anchor | v3: H7 ret vs anchor | H7 wins? |
|---|---|---|---|---|---|---|
| 0 | 2024-07-11..2025-01-16 | 1.834 vs 1.857 | +22.06% vs +17.68% | 1.831 vs 1.851 | +22.26% vs +18.06% | Return yes, sharpe no (narrow) |
| 1 | 2025-01-17..2025-07-28 | 1.813 vs 0.229 | +32.74% vs +2.56% | 1.716 vs 0.175 | +31.18% vs +1.90% | Yes (both) |
| 2 | 2025-07-29..2026-02-03 | 0.537 vs 2.662 | +5.49% vs +20.71% | 0.877 vs 3.264 | +8.90% vs +24.38% | No (both) |
| 3 | 2026-02-04..2026-08-12 | 2.708 vs 0.753 | +38.33% vs +6.18% | 2.609 vs 0.864 | +37.55% vs +7.24% | Yes (both) |

- **Sharpe: H7 beats the anchor in 2/4 folds** (folds 1, 3) — identical under v2 and v3.
- **Return: H7 beats the anchor in 3/4 folds** (folds 0, 1, 3) — identical under v2 and v3.
- At 20bps the sharpe count is 3/4 (fold 0 flips to H7: 1.639 vs 1.609 v2, 1.638 vs 1.605
  v3); at 0bps it is 2/4, the same as 10bps. The return count is 3/4 at all costs.
- **Fold 2 (2025-07-29..2026-02-03) is the one where H7 loses on both metrics**, under
  both engines. The next-open exit lifts both designs there (H7 sharpe 0.537 → 0.877,
  anchor 2.662 → 3.264) but the anchor lifts more, so H7 still loses the fold.
- The overall WF count (4/4 for each design) and the per-fold H7-vs-anchor comparison
  are two different things. The first survives v3; the second is unchanged by v3.

## Fills — order decisions frozen, fills NOT forced identical (Addition 1)

The comparison freezes the **order decisions** (same signal → same target weights → same
exit/enter decisions) but does NOT force identical fills. The fill time/price differs
between v2 (prior-close) and v3 (next-open) — that difference IS the point of the
comparison.

**Fill difference, as its own line, separate from any pick change:**

- **Picks: zero change.** The signals are identical, so the target weights are
  identical (max abs weight difference 0.00e+00 at every cost, trade counts 210 / 603
  in both engines).
- **Fills: zero change beyond the exit price/timing itself.** H7 has 746 fills under v2,
  746 under v3(prior_close), and 746 under v3(next_open) — 0 differing fills. The
  anchor has 1,649 fills under each leg — 0 differing fills. No trade executes on a
  different day, and no entry is delayed because proceeds are not available yet, in
  either design. (A "fill" here is a (symbol, date) on which a held weight changes.)
- **The only fill difference is the exit execution price/timing itself**: an exit is
  valued at the next open in v3 vs the prior close in v2, on the same day. That is the
  exit effect (+22.01pp / +20.72pp at 10bps), not a pick change and not a fill-day
  change.

### Halted-$70 + replacement purchase (the capital-timing constraint, made visible)

New acceptance test `test_v3_halted_exit_replacement_purchase_waits_for_proceeds`
(`test_backtest_v3.py`). A is the halted-$70 fixture; B is flat $50 (the replacement).
The signal wants A out and B in, both decided after Tue's close. Dates (correct labels —
the single-symbol halted test's comments label these one day earlier; its numbers are
right): Fri Jan 2, Mon Jan 5, **Tue Jan 6, Wed Jan 7, Thu Jan 8**, Fri Jan 9, 2026.

Shares / cash / timing (on $1,000 notional). Share counts are gross-notional
illustrations tied to the $1,000 notional — the engine is self-consistent in
weight space (position = equity × weight), so after the $1.00 Tue entry cost
it holds A at weight 1.0 of the $999.00 equity, i.e. 9.99 shares, not 10:

- **Tue Jan 6:** buy A — 10 shares × $100 = $1,000 (gross-notional). Entry cost $1.00. Equity $999.00.
  Weights A 1.0, B 0.
- **Wed Jan 7 (halted):** A still held — 10 shares (gross-notional), valued at the last close $100 =
  $1,000. No return, no cost. **B: 0 shares — cannot buy: no cash** (the full $999
  equity is in A). Weights A 1.0, B 0. Row-sum 1.0.
- **Thu Jan 8:** A sells at the $70 open — 10 × $70 = $700 (gross-notional). **B buys
  with the proceeds — 14 shares × $50 = $700 (gross-notional: after the $1.998 Thu
  cost the cash available is $697.002, so the executable B position is 13.94 shares
  (fractional) or 13 whole shares + $47.00 cash; the engine holds B at weight 1.0 =
  $697.302, i.e. 13.946 shares. A literal 14-share purchase would overspend by
  $2.998, but the engine does not buy 14 shares).** Weights A 0, B 1.0. Row-sum 1.0. Exit/entry
  cost: weight change 2.0 (A 1.0 out + B 1.0 in) × 10/10000 = 0.002.
- **Fri Jan 9:** B held, ~13.94 shares at $50 (gross-notional 14), flat. Weights A 0, B 1.0.

Second-order note: the engine's equity ($697.302) differs from a literal cash-and-shares
ledger ($697.002) by $0.30. The engine applies the −30% exit return to the equity
($999.00, after the $1.00 entry cost), so its exit loss is $299.70; the literal dollar
loss on the gross position is 30% of $1,000 = $300.00. The $0.30 is exactly 30% × the
$1.00 entry cost (0.03% of the notional) and does not change the engine or the reported
numbers. In v2 the engine and the ledger agree exactly ($997.002) because the exit
return is 0.

The test asserts all three: (a) A's weight is 1.0 on Wed (frozen, valued at $100, no
return, no cost Wed); (b) B's weight is 0 on Wed and 1.0 on Thu (B's entry waits until
Thu, after A's exit actually executes — A's $700 proceeds cannot fund B before Thu);
(c) the capital constraint holds every day (row-sum exactly 1.0 on Tue, Wed, Thu, Fri;
0 days over budget; B is never held alongside A). Daily returns (v3, cost_bps=10): Tue
−0.001, Wed 0.00, Thu −0.302 (−0.30 exit + 0.002 cost), Fri 0. Equity **0.697302**.
Contrast: v2 gives the same capital timing (B deferred to Thu) but values A's exit at
Tuesday's $100 close, so equity **0.997002**. The capital timing is the same in both
engines; only the exit PRICE differs.

Two claims must not be conflated here. **"The replacement waited for the sale" is
DEMONSTRATED** — assertion (b) above (B's weight 0 on Wed, 1.0 on Thu) plus the
row-sum ≤ 1.0 constraint every day prove B's entry waited until A's exit actually
executed. **"Cash never went negative" is NOT demonstrated** — the engine's
weight-space accounting does not track cash and never asserts cash ≥ 0; it proves the
replacement waited, not that cash stayed non-negative. (The literal ledger, built on
the gross-notional "10 shares," shows cash at −$1.00 after Tue — but that −$1.00 is an
artifact of the gross-notional share count: the engine's actual position is 9.99
shares / $999.00 with cash $0, not 10 shares for $1,000 plus a $1.00 fee. Whether
cash "never went negative" is not proven by the engine; the fee-inclusive, cash-only
example in the follow-up note addresses it directly by reserving the fee before sizing
and checking cash after every fill.)

## Real ex-dividend example — SRE, ex-date Mar 20, 2024 (Addition 2)

One real ex-dividend date for a stock held by H7 in the train window, verified against
the issuer's declared dividend history (not just a synthetic fixture).

- **Stock:** SRE (Sempra). **Ex-date:** Wed Mar 20, 2024 (prev trading day Tue Mar 19,
  2024). **Dividend:** **$0.62/share** (declared Feb 27, 2024, payable Apr 15, 2024 —
  confirmed by stockanalysis.com, digrin.com, dividend.com, smarterdividends.com).
  **Held by H7** with target weight 0.2 on the ex-date.
- **Price adjustment used:** adjusted prices, Alpaca Adjustment.ALL — total-return,
  which already includes dividends.
- **Prices:** raw close prev $71.09, raw open ex $70.38, raw close ex $69.77; adjusted
  close prev $65.21, adjusted open ex $65.00, adjusted close ex $64.56.
- **Dividend inferred from the data** (adj/raw ratio step on the ex-date): $0.6175
  (yield 0.8687%). Declared $0.62 (yield 0.8721%). They agree to $0.0025 (0.4%).

Reconciliation to a SINGLE total return for the ex-date:

| Path | Total return |
|---|---|
| **Adjusted prices** (adjusted price move alone, NO separate dividend credit) | **−0.9968%** |
| Raw prices (raw price move −1.8568% + declared dividend +0.8721%) | **−0.9847%** |
| Raw prices (raw price move + inferred dividend +0.8687%) | −0.9881% |
| **Difference (raw+declared vs adjusted)** | **+0.0121pp (+1.21 bps)** |

The two paths reconcile to the same total return to ~1.2 bps. The residual is data noise
(the raw cache and the adjusted CSVs are different vintages), not a double-count.

- **The adjusted-price path does NOT double-count the dividend.** If the $0.62 dividend
  were added AGAIN to the adjusted prices, the adjusted total return would be −0.0460%
  instead of −0.9968% — off by the full 0.95pp yield (0.62/65.21 on the adjusted base,
  not the 0.87pp yield against the raw close). The adjusted path without a
  separate credit matches raw+declared to +1.21 bps, so no dividend is added twice.
- **The overnight move shows the mechanism.** Raw overnight (open ex vs prior close):
  −0.9987% — this includes the ex-dividend drop (~−0.87%) plus the overnight market
  move (~−0.13%). Adjusted overnight: −0.3220% — the adjusted open does NOT drop by
  the dividend; it only carries the overnight market move on a total-return basis.
  Intraday: raw −0.8667%, adjusted −0.6769%.

**Addendum (Dec 6, 2026, follow-up): the overnight residual is RESOLVED, not
unresolved.** The cached figures above disagree overnight (raw+div −0.127% vs adjusted
−0.3220%, a +19.5 bps residual) even though the full day agrees to +1.21 bps. A
matched-vintage re-fetch (Alpaca, Dec 7, 2026 ~02:07 UTC, both adjustments in the same
session) reconciles the overnight move to **−0.4 bps**: raw+div −0.1266% vs adjusted
−0.1226%. The cached adjusted Mar 20 open ($65.00) is $0.16 below the fresh
same-vintage fetch ($65.16); the raw prices are identical between cache and fresh fetch.
The +19.5 bps residual was a vintage artifact in the cached adjusted open. The
comparison's reported numbers are unchanged (they ran on the cached prices; the
matched-vintage full day still agrees to ~1.2 bps). SRE **was** held before the
ex-date — target 0.2, held 0.2, w_prev 0.2 on Mar 19 and Mar 20, continuously since
Mar 12 — so the dividend was earned by H7 (0.1744% of portfolio under the v3 rule;
in the adjusted-price runs it is already in the prices). Details in
`sre-overnight-and-halted-ledger-v1.md`.

**Method caveat (honest):** the adj/raw ratio-step scan is NOISY. It returned 1,633
candidates, including clear false positives on non-dividend payers (MU, SNOW, NFLX,
AMD, VRTX, BKNG, REGN, ISRG, NOW, ORLY — none pay a dividend). The raw cache and the
adjusted CSVs are different vintages, so small data discrepancies create spurious ratio
steps. Every candidate MUST be verified against the issuer's declared dividend history
before use. The script's first pick (SRE ex-date Mar 20, 2025, inferred $0.7031) was
SUPERSEDED for exactly this reason: the declared dividend for that ex-date is $0.645,
and raw+declared differs from the adjusted path by −7.63 bps there (a data discrepancy
in the raw/adjusted series around Mar 2025 for SRE). The Mar 20, 2024 example above is
the one that verifies against the declared dividend, so it replaces the 2025 pick.
Details in `real-exdiv-example-v1.json`.

This is IN ADDITION TO the synthetic dividend-counted-once fixture tests (which pin the
rule: holder gets the dividend exactly once, seller on the ex-date gets it and bears the
price drop, buyer entering on the ex-date gets nothing). The synthetic fixture pins the
rule; this real example proves it on actual data.

## Where the fee fix actually bites — construction (a) v2 (min-hold 1)

H7/anchor (min-hold 10) show a fee effect of exactly 0.00pp. Construction (a) v2 — the
January-base execution (rebal 1 / min-hold 1 / max-pos 5), development window only, raw
prices — is where the first-entry fee fix bites:

| | v2 | v3(prior_close) | v3(next_open) | fee | exit | total |
|---|---|---|---|---|---|---|
| @0bps | +13.63% | +13.63% | +67.70% | +0.00pp | +54.07pp | +54.07pp |
| @10bps | −29.87% | −29.94% | +3.46% | **−0.07pp** | +33.40pp | +33.33pp |
| @20bps | −56.74% | −56.82% | −36.22% | **−0.08pp** | +20.60pp | +20.52pp |

The fee fix costs **−0.07pp @10bps and −0.08pp @20bps** on construction (a) — the first
entry's cost, previously dropped by v2's `held_w.diff().fillna(0.0)`, now charged. It is
small (a single 10bps charge on the first entry, diluted across 1,202 trades) but it is
real and it is separate from the exit effect. Note the exit effect is much larger on
construction (a) (+33.40pp @10bps) than on H7/anchor (+22.01pp / +20.72pp) — construction
(a) turns over far more (1,202 trades vs 210 / 603), so more exits realise overnight
gaps. The exit effect shrinks with cost (fewer / costlier round trips survive), while
the fee effect is essentially flat.

## Other figures (for the record)

- **Sharpe @10bps:** H7 1.380 (v2) → 1.536 (v3); anchor 0.972 → 1.215. Both rise —
  the next-open exit adds return without adding proportional volatility.
- **Max drawdown @10bps:** H7 −18.73% (v2) → −19.04% (v3); anchor −24.97% → −26.58%.
  Slightly worse under v3 (the overnight gaps that add return also add drawdown).
- **Capital check:** 0 days over budget, max row-sum 1.0, in every leg and every cost.
  Open fallbacks: 0.
- **Dividends credited:** 0.0 in all three legs (the adjusted-feature runs use adjusted
  prices with NO explicit dividends input — the dividend is already in the prices, so
  no separate credit is added; see the SRE example above for why that is correct).
- **Trades:** identical between v2 and v3 (H7 210, anchor 603) at every cost.

## Reproduction gates (all pass)

The driver stops with exit 1 if any gate fails. All pass (reproduction_all = True):

1. v2 on adjusted opens/closes + adjusted-feature signals reproduces the Check 2 figures
   EXACTLY (H7 +160.25/+139.37/+120.15% @0/10/20bps, 210 trades, WF 4/4; anchor
   +81.33/+63.54/+47.49%, 603 trades, WF 4/4).
2. v2 on raw opens/closes + raw signals reproduces the Dec 4 corrected figures (H7
   +78.74/+65.37/+52.99%, 198 trades; anchor +75.16/+57.93/+42.38%, 444 trades).
3. v2 on adjusted opens/closes + RAW signals (saved weights) reproduces the Dec 6 replay
   (H7 +95.96%, anchor +66.29% @10bps).
4. v2 on raw opens/closes + v2 signal under construction (a) reproduces the Dec 4
   corrected figures (+13.63/−29.87/−56.74% @0/10/20bps, 1,202 trades).

The driver was run twice (once for the original brief, once after adding the per-fold
WF detail and the fill-difference check); both runs produced identical figures and all
gates passed both times.

## What this does NOT decide

- **No January adoption.** The January runbook, gate reader, and base registration are
  unchanged. v3 is not adopted for January. The engine-adoption decision stays HELD.
- **No candidate changes.** H7 stays in its existing January candidate slot (its bar
  passes under v3, but that is a comparison result, not a promotion — it was already a
  candidate). H3 stays unpromoted. Ridge stays closed.
- **The exit-timing correction is a level shift, not an H7 edge.** It lifts H7 by
  +22.01pp and the anchor by +20.72pp at 10bps, so H7's lead widens by only +1.29pp.
  It does not change which walk-forward folds H7 wins (2/4 on sharpe, 3/4 on return,
  identical under v2 and v3). It does not change the WF conclusion (H7 4/4, bar passes).
  The decision the evidence supports is the one already recorded: bring the results
  back before changing the January convention — and that is what this report does.

## Files

- `experiments/next-open-exit-comparison-v1.md` — this report.
- `experiments/next-open-exit-comparison-v1/next-open-exit-comparison-v1.json` — full
  figures (legs, effects, weights identity, fill difference, per-fold WF, construction
  (a), lead, WF conclusion).
- `experiments/next-open-exit-comparison-v1/run_next_open_exit_comparison.py` — the
  driver (reproduction gates; exits 1 if any fails).
- `experiments/next-open-exit-comparison-v1/find_real_exdiv.py` — the real ex-dividend
  finder (ratio-step scan + held check).
- `experiments/next-open-exit-comparison-v1/real-exdiv-example-v1.json` — the verified
  SRE 2024-03-20 example + the superseded 2025 pick + the method caveat.
- `backtest_v3.py` — the v3 engine (`EXECUTION_VERSION = "v3"`). `backtest.py` (legacy)
  and `backtest_v2.py` untouched.
- `test_backtest_v3.py` — 18 hand-calculated acceptance tests (17 original + the new
  halted-$70 replacement-purchase test). Every expected value is a literal with the
  arithmetic in a comment.
