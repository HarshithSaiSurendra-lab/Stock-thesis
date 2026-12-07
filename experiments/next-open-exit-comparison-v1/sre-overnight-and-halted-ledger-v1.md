# SRE overnight reconciliation + halted-replacement ledger — follow-up v1

**Development-only. Train window only. No January adoption, no candidate changes.**
Follow-up to the v3 next-open exit comparison (`experiments/next-open-exit-comparison-v1.md`),
answering the two narrow questions asked Dec 6, 2026 ~21:03 EST. The reserved windows
(frozen holdout, fresh window, Feb–Mar 2027 challenger) stay sealed; trading untouched.

## Lead — does either finding change the engine, the reported numbers, or only the wording?

**Neither finding changes the engine or the reported numbers. Both change only the wording.**

- **Question 1 (SRE overnight):** a matched-vintage re-fetch reconciles the overnight move
  to **−0.4 bps**. The +19.5 bps overnight residual in the report was a **vintage artifact**
  (the cached adjusted CSVs' Mar 20 open, $65.00, is $0.16 below a fresh same-vintage
  fetch, $65.16). The residual is **resolved**, not unresolved. SRE **was** held before the
  ex-date (weight 0.2 on Mar 19 and Mar 20), so the dividend was earned. The comparison's
  reported numbers are unchanged (they were computed on the cached prices; the
  matched-vintage fetch is a separate check, and the full-day reconciliation still agrees
  to ~1.2 bps). Wording change needed: the report's SRE section should note the
  matched-vintage overnight reconciliation (an addendum for the parent to apply — the
  report's SRE section was not edited here).
- **Question 2 (halted ledger):** "14 shares" **is** a gross-notional illustration. The
  executable B position after fees is **13.94 shares (fractional) or 13 whole shares +
  $47.00 cash**. The engine does **not** overspend — its B position is exactly the equity
  ($697.302), so **no failing test is warranted**. The second-order difference is **$0.30**
  (engine $697.302 vs literal ledger $697.002), confirmed, 0.03% of the notional. Wording
  change applied: "14 shares" (and "10 shares") are now labelled gross-notional in the
  test's comments and in the report's halted-replacement section, with the executable
  figure stated. No engine change, no reported-number change.

## Question 1(a) — SRE overnight reconciliation, matched vintage

The report's SRE overnight figures (cached prices, mixed vintages):
raw overnight −0.9987% + declared yield +0.8721% = **−0.1266% (−0.127%)** vs adjusted
overnight **−0.3220%** — a residual of **+19.5 bps** (raw+div minus adjusted). The full day
agreed to +1.21 bps, so the intraday residual (−18.98 bps) nearly cancelled it.

Matched-vintage re-fetch (Alpaca, Dec 7, 2026 ~02:07 UTC, both adjustments in the same
session; script `fetch_sre_matched_vintage.py`, output
`sre-matched-vintage-refetch-v1.json`):

| | Raw | Adjusted |
|---|---|---|
| Close Mar 19 (prev) | $71.09 | $65.24 (cached $65.21) |
| Open Mar 20 (ex-date) | $70.38 | $65.16 (cached $65.00) |
| Close Mar 20 (ex-date) | $69.77 | $64.59 (cached $64.56) |
| Overnight (open ex vs close prev) | −0.9987% | **−0.1226%** |
| Overnight + declared dividend ($0.62) | **−0.1266% (−0.127%)** | — |
| **Overnight residual (raw+div − adj)** | **−0.0040pp = −0.4 bps** | |
| Full day (close ex vs close prev) | raw+div −0.9847% | adj −0.9963% (residual −1.17 bps) |

The matched-vintage pair reconciles the overnight move to **−0.4 bps** (essentially zero).
The +19.5 bps residual in the report was a **vintage artifact**: the cached adjusted CSVs'
Mar 20 open ($65.00) is $0.16 below a fresh same-vintage fetch ($65.16), while the raw
prices are identical between the cache and the fresh fetch (Mar 19 close $71.09, Mar 20
open $70.38, Mar 20 close $69.77 — all match). The discrepancy is entirely in the
adjusted series' vintage. Cross-check: the fresh fetch's adj/raw ratio step on the
ex-date implies a $0.62 dividend (yield 0.876%, vs declared 0.8721%), while the cached
CSVs' OPEN-based ratio step implies only ~$0.48. The cached CSVs' CLOSE-based ratio step
correctly implies $0.62 — which is why the full-day reconciliation agreed to +1.21 bps
while the overnight disagreed by +19.5 bps. The cached adjusted Mar 20 open is stale.

**Conclusion: the overnight residual is RESOLVED (matched vintage, −0.4 bps), not
unresolved.** No price was adjusted to force it. The report's full-day reconciliation
stands (the comparison ran on the cached prices; the matched-vintage full day still
agrees to ~1.2 bps).

## Question 1(b) — Was SRE held before the ex-date?

Yes. Regenerated H7's target weights (Check 2 adjusted-feature signal, rebal 5 /
min-hold 10) AND held weights (the same 1-bar lag the engine uses) around Mar 19–20,
2024 (script `check_sre_held_weights.py`, output `sre-held-weights-v1.json`):

| Date | Target weight | Held weight | w_prev |
|---|---|---|---|
| Mar 12–15, 18, 19, 20, 21, 22, 25 | 0.2 | 0.2 | 0.2 |

- **Held on Mar 19 (day before ex-date): 0.2.** Held on Mar 20 (ex-date): 0.2.
  Target on Mar 20: 0.2. w_prev on the ex-date: 0.2.
- **The dividend was earned by H7.** Under the v3 rule (raw prices + explicit
  dividends) the credit on Mar 20 would be 0.2 × (0.62/71.09) = 0.2 × 0.8721% =
  **0.1744% of portfolio**. (In the actual adjusted-price comparison runs the dividend
  is already in the adjusted prices — no separate credit — so the "earned dividend" is
  reflected in the adjusted price move, not as a separate credit.)
- The position had been held continuously since at least Mar 12 (the min-hold lock kept
  it in). The report's "held by H7" claim is confirmed. A note on method: the
  `find_real_exdiv.py` script's "held" criterion (target weight positive ON the ex-date)
  is imprecise on its own — a target weight on Mar 20 means the stock is held on Mar 21
  under the engine's lag, not Mar 20. It happens to give the right answer here because
  the position was held continuously, but the held weights (not the target on the
  ex-date) are the correct check, and they confirm it.

## Question 2(a) — Halted-replacement ledger after fees

Fixture (from the test): A = 10 shares at $100, halted Wed, exits Thu at $70 open;
B = flat $50, enters Thu. Cost 10bps per leg. Starting cash $1,000. Script
`build_halted_ledger.py`, output `halted-ledger-v1.json`. The engine's numbers were
reproduced exactly (v3 equity 0.697302, v2 0.997002).

| Step | Cash | Shares | Position value | Equity |
|---|---|---|---|---|
| Start | $1,000.00 | 0 | $0 | $1,000.00 |
| Tue Jan 6 — buy 10 A @ $100, entry cost $1.00 (1.0 × 10bps) | −$1.00 | 10 A | $1,000.00 | $999.00 |
| Wed Jan 7 (halted) — no trade, no return, no cost | −$1.00 | 10 A | $1,000.00 | $999.00 |
| Thu Jan 8 — sell 10 A @ $70 = $700; Thu cost $1.998 (weight change 2.0 × 10bps on $999.00) | $697.002 | 0 A, then B | $697.002 | $697.002 |
| Thu — buy B @ $50 with $697.002 | $0 (fractional) / $47.002 (whole) | 13.94 B (fractional) / 13 B (whole) | $697.002 / $650.00 | $697.002 |
| Fri Jan 9 — B held flat | $0 / $47.002 | 13.94 B / 13 B | $697.002 / $650.00 | $697.002 |

Engine v3 equity after Fri: **$697.302**. Engine v2 equity: **$997.002** (exit at Tue's
$100 close, so no exit return; the ledger agrees exactly with v2).

## Question 2(b) — Is "14 shares" only a gross-notional illustration?

**Yes.** "14 shares × $50 = $700" uses the gross proceeds ($700) without deducting the
$1.998 Thu cost. After fees the cash available for B is $697.002, so the executable B
position is **13.94 shares (fractional) or 13 whole shares + $47.00 cash**. The engine's
implied B shares (weight 1.0 × $697.302 equity / $50) are **13.946**. The test's comments
and the report's halted-replacement section now label "14 shares" (and "10 shares") as
gross-notional, with the executable figure stated.

## Question 2(c) — Does the executable ledger spend more cash than it has?

**No. The engine does not overspend, so no failing test is warranted.** The engine holds
B at weight 1.0, i.e. $697.302 of B (13.946 shares) — exactly the equity, so it is
fundable. A literal 14-share purchase ($700) would overspend by $2.998 against the
$697.002 available after fees, but the engine does not buy 14 shares; "14 shares" is a
gross-notional illustration in the comments, not the engine's position. There is no cash
shortfall in the engine's own accounting. (If a reader takes the comments literally,
they will find the $2.998 shortfall — which is why the gross-notional label matters.)

Two claims must not be conflated here. **"The replacement waited for the sale" is
DEMONSTRATED** — the test asserts B's weight is 0 on Wed and 1.0 on Thu, and the
row-sum ≤ 1.0 constraint holds every day, so B's entry waited until A's exit actually
executed. **"Cash never went negative" is NOT demonstrated** — the engine's
weight-space accounting does not track cash and never asserts cash ≥ 0; it proves the
replacement waited, not that cash stayed non-negative. (The literal ledger, built on
the gross-notional "10 shares," shows cash at −$1.00 after Tue — but that −$1.00 is an
artifact of the gross-notional share count: the engine's actual position is 9.99
shares / $999.00 with cash $0, not 10 shares for $1,000 plus a $1.00 fee. Whether
cash "never went negative" is not proven by the engine. The fee-inclusive, cash-only
example added in the Dec 7, 2026 registration follow-up addresses it directly: it
reserves the entry fee before sizing, charges costs on the actual traded amounts, and
checks cash after every fill.)

## Question 2(d) — Second-order: engine equity vs literal ledger

**Confirmed: the difference is $0.30** (engine $697.302 vs literal ledger $697.002), 0.03%
of the $1,000 notional. The engine applies the −30% exit return to the equity ($999.00,
after the $1.00 entry cost), so its exit loss is $299.70; the literal dollar loss on the
gross position is 30% of $1,000 = $300.00. The $0.30 is exactly 30% × the $1.00 entry
cost. **It does not matter:** it does not change the engine or the reported numbers. It
is a property of the return-based accounting (returns are applied to the equity, which
the entry cost has reduced) versus a literal dollar ledger (returns applied to the gross
position). The fixture's share counts (10 A, 14 B) are gross-notional illustrations tied
to the $1,000 notional; the engine is self-consistent in weight space (position = equity
× weight). In v2 the engine and the ledger agree exactly ($997.002, difference $0.00)
because the exit return is 0, so no return is applied to the reduced equity base.

## Dec 7, 2026 — Fee-inclusive, cash-only example (v3 registration follow-up)

The halted-replacement fixture now has a second ledger: a literal cash-and-shares
accounting that is **fee-inclusive and cash-only** (`test_backtest_v3.py`,
`test_v3_cash_only_ledger_fee_reserved_before_sizing`). It differs from the
gross-notional ledger above in three ways, and it answers the "cash never went
negative" question directly:

- **It reserves the entry fee BEFORE sizing.** The position is sized to the cash
  net of the fee — N = cash / (price × (1 + f)) — so on $1,000 at $100 and 10bps
  the entry is 9.990010 shares, not 10. (The gross-notional ledger bought 10
  shares for $1,000 plus a $1.00 fee on top, which is why its cash went to
  −$1.00 after Tue. The cash-only ledger never goes negative because the fee
  is reserved first.)
- **It charges costs on the ACTUAL TRADED AMOUNTS.** Fee = f × dollars traded,
  not f × weight change × equity.
- **It checks cash after EVERY fill** (cash ≥ 0 after Tue's buy, Wed's halt, Thu's
  sell, Thu's buy, and Fri's hold). All five checks pass.

Ledger (hand-computed, $1,000 start, 10bps):
- Tue: buy A — 9.990010 shares × $100 = $999.000999 traded, fee $0.999001,
  total $1,000.00, cash $0.00, equity $999.000999.
- Wed (halted): no trade, no return, no cost. Cash $0.00, equity $999.000999.
- Thu: sell A — 9.990010 × $70 = $699.300699 proceeds, sell fee $0.699301,
  cash $698.601399. Buy B — 13.958070 shares × $50 = $697.903495 traded,
  fee $0.697903, total $698.601399, cash $0.00, equity $697.903495.
- Fri: B held flat at $50. Cash $0.00, equity $697.903495.
- Total ledger fees = $0.999001 + $0.699301 + $0.697903 = $2.396205.

**Documented difference vs v3:** v3's equity on the same fixture is $697.302;
the cash-only ledger's is $697.903495 — a **$0.601495** gap (ledger higher).
Almost all of it is the **fee methodology**: v3 charges cost = weight_change ×
cost_bps as a fraction of the EQUITY (Tue $1.00 + Thu $1.998 = $2.998), while
the ledger charges cost_bps × the ACTUAL dollars traded ($2.396205). On a
losing exit the actual traded amounts ($699.30 out, $697.90 in) are smaller
than the equity-based charge, so v3 charges $0.601795 more. The remaining
$0.0003 is the return-base effect (v3's −30% exit on the $999.00 equity loses
$299.70; the ledger's loss is 9.990010 × $30 = $299.700300 — negligible here
because the position is sized net of the fee, so gross ≈ equity; the $0.30 in
§2(d) above is the gross-notional ledger's figure, where the position was 10
shares / $1,000 on $999.00 equity). **v3 intentionally approximates this
ledger** — its return-based accounting on the equity is not literal dollar
accounting on the gross position — and the $0.601495 gap is documented, not
claimed away. The engine does not overspend: its B position ($697.302) is
exactly its equity.

## Files

- `experiments/next-open-exit-comparison-v1/sre-overnight-and-halted-ledger-v1.md` — this note.
- `experiments/next-open-exit-comparison-v1/sre-overnight-and-halted-ledger-v1.json` — the numbers.
- `experiments/next-open-exit-comparison-v1/fetch_sre_matched_vintage.py` + `sre-matched-vintage-refetch-v1.json` — the matched-vintage re-fetch (Alpaca, Dec 7, 2026 ~02:07 UTC).
- `experiments/next-open-exit-comparison-v1/check_sre_held_weights.py` + `sre-held-weights-v1.json` — H7 target vs held weights around Mar 19–20, 2024.
- `experiments/next-open-exit-comparison-v1/build_halted_ledger.py` + `halted-ledger-v1.json` — the halted-replacement ledger.
- `test_backtest_v3.py` — the halted-replacement test's comments now label the share counts gross-notional (no assertion changed). Plus `test_v3_cash_only_ledger_fee_reserved_before_sizing` (added Dec 7, 2026, v3 registration): the fee-inclusive, cash-only ledger for the same fixture — fee reserved before sizing, costs on actual traded amounts, cash ≥ 0 after every fill — and the documented $0.601495 v3-vs-ledger difference.
- `experiments/next-open-exit-comparison-v1.md` — the halted-replacement section now labels "14 shares" gross-notional with the executable figure (no number changed). The SRE section was not edited here; it needs a short addendum noting the matched-vintage overnight reconciliation (−0.4 bps, residual resolved as a vintage artifact).
