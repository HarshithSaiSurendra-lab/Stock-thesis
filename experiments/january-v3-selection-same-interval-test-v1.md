# January v3 selection same-interval test v1 — synthetic test

**TLDR.** The same-interval stock-selection figure — picks and sector peers
compared over the SAME entry, holding, and exit intervals — is verified on
synthetic data: **gross stock selection is exactly 0.0000 log**, because every
symbol (picks and peers alike) follows the same price path and earns identical
returns over identical intervals. The missed overnight gap appears in the
TIMING component (**−0.0296 log**), NOT in Selection. The existing figure
("portfolio return versus close-to-close sector benchmark", **−0.0296 log**) is
entirely timing, not picking — which is why it must not be described as
isolated stock-picking skill. Costs are shown separately (gross selection
0.0000, costs −0.0050, net selection −0.0050). The decomposition closes
exactly (gap 0.0000) and matches hand-calculated values to 4 decimals.

## 1. Status — three statements

1. **The existing figure is labeled "portfolio return versus close-to-close
   sector benchmark" and is NOT isolated stock-picking skill.** The portfolio
   uses actual entry and exit intervals, but the sector benchmark still uses
   close-to-close returns. The difference between them mixes timing and
   picking, so it must not be described as picking skill. (Label applied in
   the registration note and the runbook.)
2. **A separate stock-selection figure must compare picks and peers over the
   same entry, holding, and exit intervals, with an explicit halt convention
   and costs shown separately.** This test verifies that method end-to-end.
3. **The missed gap belongs to timing, not picking.** The portfolio enters
   after a common overnight gap and misses it; that loss is a timing
   (entry-interval) effect, and it appears in the Timing component, while
   Selection stays at zero.

## 2. Method and halt convention (stated before computing)

**Same-interval selection.** For each holding interval (entry open → exit
open, or window-end close for the final interval): the pick return is
log(exit price / entry price) for each held symbol, using TRADEABLE prices;
the peer return is the same log ratio averaged over the OTHER symbols in the
pick's sector, over the SAME interval. Selection for the interval is the
weight-weighted sum of (pick return − peer return). Total Selection is the
sum over intervals. Costs are NOT inside Selection — they are shown
separately (gross selection, then costs, then net).

**Timing.** Timing = portfolio forward gross log return − close-to-close
sector benchmark − Selection. It is the difference between what the
portfolio actually earned over its holding intervals and what the
close-to-close benchmark credits — the entry/exit boundary effects.

**Halt convention (stated before computing).**
- A halted day's printed close is untradeable and EXCLUDED from the
  portfolio return, the peer returns, and all benchmarks (Market, sector).
- A position entered or exited at a reopen uses the REOPEN OPEN (from the
  last tradeable close), not the halted print.
- The halted symbol is excluded from benchmark averages on the halted day
  AND on the reopen day: its close-to-close return on the reopen day spans
  the printed close (−2.88% here) and is an artifact, not a tradeable
  return. (Excluding it changes nothing numerically on the reopen day —
  every other symbol earns the same +1% — but it keeps the artifact out.)

**Benchmark.** Market = log equal-weight close-to-close return of the
universe (halt convention applied). Allocation = sector-matched benchmark S
minus Market. S uses the same sector weights as the portfolio and the sector
average inside each sector (simple mean, then log).

## 3. Synthetic data (invented; fictional year 2030)

No real data is read: no price cache, no fresh window, no holdout, no
challenger window. All prices and signals are generated in the driver.

- **Universe:** 6 symbols, 2 sectors — TECH: A, B, C; BANK: D, E, F.
- **Sessions:** 20, 2030-01-02 … 2030-01-29 (business days; D0 … D19).
- **Prices:** all levels start at 100. EVERY symbol follows the SAME price
  path (identical open/close returns on every day). Closes are built from
  specified close-to-close returns; opens from specified overnight gaps.
- **The common gap:** on D1 (2030-01-03) every symbol gaps up +3% overnight
  (open = 1.03 × prior close) and rises +1% intraday. The portfolio enters
  at the D1 open, so it misses the +3% gap.
- **Signal** (NaN = not selected; known at day t's close, held from day
  t+1 — the engine lags weights by one session, so entry is at day t+1's
  open): D0–D3 A=3, B=2; D4–D8 C=3, D=2; D9–D19 E=3, F=2. Rotations on D5
  and D10 give next-open entries AND next-open exits.
- **Config:** cost 10 bps per leg, long-only, max_positions=2,
  gross_leverage=1.0, rebalance_every=1, min_hold_days=1.
- **Halt:** D halted on D9 only (2030-01-15). D's printed close on D9 is
  +4% from C[D8] (untradeable); D's D10 open is the common (reopen) open =
  1.01 × C[D8], from the last tradeable close — not from the halted print.
  D exits at the D10 open. The common return on D9 is 0% and the D10
  intraday is 0%, so the halt creates no compounding residual (see §4.3).

Common price path (close-to-close returns; overnight gaps in brackets):

| day | all symbols |
|-----|-------------|
| D1 | +4.03% [+3% overnight, +1% intraday] — THE COMMON GAP |
| D2–D8 | +1% [+1% overnight, 0% intraday] |
| D9 | 0% [0%, 0%] — D halted; D's printed close +4% (excluded) |
| D10–D19 | +1% [+1% overnight, 0% intraday] |

## 4. Hand calculation (arithmetic shown; the driver asserts these literals)

### 4.1 Held weights and gross returns (leg structure)

The engine's held weights, verified against the design:

| days | weights |
|------|---------|
| D0 | {} (empty) |
| D1–D4 | A 0.5, B 0.5 |
| D5–D9 | C 0.5, D 0.5 (D9: D halted) |
| D10–D19 | E 0.5, F 0.5 (held through the window end) |

Gross returns at 0 bps, hand-derived from the leg structure (and verified
against the engine):

- D1: A/B enter at the open, intraday only: 0.5×(+1%) + 0.5×(+1%) = **+1%**.
  (The +3% overnight gap is missed — it is the timing effect, §4.4.)
- D5: A/B exit (overnight +1% each), C/D enter (intraday 0%):
  0.5×(+1%) + 0.5×(+1%) + 0 + 0 = **+1%**.
- D9: C continues (0%), D halted (0%): **0%**. (If D's +4% print were
  credited, gross would be 0.5×(+4%) = +2%.)
- D10: C exits (overnight +1%), D exits (reopen +1% from C[D8]), E/F enter
  (intraday 0%): 0.5×(+1%) + 0.5×(+1%) + 0 + 0 = **+1%**. (If the exit
  were valued from the halted print C[D9], D's leg would be
  (1.01/1.04)−1 = −2.88% and gross would be 0.5×(+1%) + 0.5×(−2.88%) =
  −0.94%, not +1%.)
- Every other held day: all continuing, all +1% → **+1%** (D2–D4, D6–D8,
  D11–D19). D0 = 0.

18 days at +1%, 1 day at 0% (D9), D0 = 0. Gross log return =
18 × log(1.01) = **+0.1791**.

Weight changes and costs (10 bps per leg = 0.001 per unit of weight change):
D1 1.0 → 0.001; D5 2.0 → 0.002; D10 2.0 → 0.002; all other days 0. Total
weight change 5.0, total cost 0.005. Net log return = log(1.009) +
3×log(1.01) + log(1.008) + 3×log(1.01) + log(1.008) + 9×log(1.01) =
**+0.1742**. Costs (log) = 0.174151 − 0.179106 = **−0.0050**.

### 4.2 Same-interval selection (interval level)

| interval | picks | pick log return | peer log return | selection |
|----------|-------|-----------------|-----------------|-----------|
| D1 open → D5 open | A 0.5, B 0.5 | A 0.049752, B 0.049752 | A 0.049752, B 0.049752 | **0.000000** |
| D5 open → D10 open | C 0.5, D 0.5 | C 0.039801, D 0.039801 | C 0.039801, D 0.039801 | **0.000000** |
| D10 open → D19 close | E 0.5, F 0.5 | E 0.089553, F 0.089553 | E 0.089553, F 0.089553 | **0.000000** |

Every pick return equals its peer return exactly, because every symbol
follows the same price path and the intervals are identical — including D's
interval (D5 open → D10 open), whose exit uses the reopen open (common
open), never the halted print. **Total gross selection = 0.000000.**

### 4.3 Why the halt leaves no residual

The halt is designed so it cannot leak into Selection or Timing. The common
return on the halted day (D9) is 0%, so D earns 0% whether halted or not,
and the peers earn 0% too. D's exit leg on D10 (+1% from C[D8]) equals the
peers' overnight leg on D10 (+1% from C[D9] = C[D8]). The rotation days
(D5, D10) have intraday 0%, so a rotation's legs (overnight + intraday)
sum exactly to the close-to-close return with no compounding gap. The only
day with both an overnight and an intraday move is D1 — the entry day —
and that is exactly the missed gap. If the halted day had carried a
non-zero common return, the halt would leave a second-order compounding
residual in the daily log split; the interval-level computation would still
show Selection = 0, but Timing would carry the residual. The design here
keeps Timing exactly equal to the missed gap.

### 4.4 Timing = the missed gap

- Close-to-close sector benchmark S (log) = log(1.0403) + 17×log(1.01)
  = **+0.2087**. (D1 +4.03%; 17 days at +1%; D9 0%; D0 0. Market = S
  because every sector earns the same return, so Allocation = 0.)
- Timing = portfolio forward gross log − S − Selection
  = 0.179106 − 0.208665 − 0 = **−0.029559**.
- Missed gap = −log(1.03) = **−0.029559** (the +3% common overnight gap
  on D1, missed because the portfolio entered at the open).
- **Timing equals the missed gap exactly** (to 6 decimals). The gap is a
  timing (entry-interval) effect, not picking.

### 4.5 Totals (log space)

| component | total |
|-----------|-------|
| Market | **+0.2087** |
| Allocation | **0.0000** |
| Selection (same-interval, gross) | **0.0000** |
| Timing | **−0.0296** |
| Costs | **−0.0050** |
| **Net log return** | **+0.1742** |

0.208665 + 0 + 0 − 0.029559 − 0.004955 = 0.174151. The decomposition
closes exactly (gap 0.0000).

**Selection figure, costs shown separately:** gross selection **0.0000**,
less costs **−0.0050**, net selection **−0.0050**. (The costs are the
portfolio's trading costs on its entries/exits, shown separately so the
gross picking figure — zero — stays visible.)

**Existing figure:** portfolio gross return (+0.1791) minus the
close-to-close sector benchmark (+0.2087) = **−0.0296** = Timing +
Selection = −0.0296 + 0. It is labeled "portfolio return versus
close-to-close sector benchmark" and is NOT isolated stock-picking skill:
on this synthetic it is entirely the missed entry gap.

## 5. Engine run (what was verified)

- Engine `backtest_v3.py`, EXECUTION_VERSION "v3", exit_valuation
  "next_open", costs 10 bps per leg. Runs at 10 bps (net) and 0 bps (gross).
- Held weights match the §4.1 table exactly; gross returns match the
  hand-derived leg structure exactly; equity final (net) 1.190235, log
  0.174151; gross equity 1.196147, log 0.179106.
- Capital check: max row sum 1.0, **0 days over budget**. Open fallbacks 0.
  Halted symbol-days 1.
- **Halt handling verified in two places.** (i) D9 gross is 0.0, not 0.02:
  the engine excludes D's +4% printed move on the halted day. (ii) D10
  gross is 0.01, not −0.0094: D's exit is valued at the reopen open from
  the last tradeable close C[D8] (+1%), not from the halted print C[D9]
  (−2.88%). The benchmark also excludes the print: if D's +4% were (wrongly)
  included in the D9 benchmark average, the Market on D9 would be +0.67%
  instead of 0%.

## 6. Results

| decomposition | Market | Allocation | Selection (gross) | Timing | Costs | total | gap |
|---------------|--------|-----------|-------------------|--------|-------|-------|-----|
| Same-interval | +0.2087 | 0.0000 | **0.0000** | −0.0296 | −0.0050 | +0.1742 | **0.0000** |

- **Gross stock selection is exactly 0.0000 log.** Every interval's
  selection is individually 0.000000 (pick returns equal peer returns to
  6 decimals). There is no picking difference to find here, because the
  picks and the peers earned identical returns over identical intervals.
- **Timing is exactly the missed gap** (−0.029559 log = −log(1.03)), the
  +3% common overnight gap on D1 that the portfolio missed by entering at
  the open. The missed gap belongs to timing, not picking.
- **The existing figure (−0.0296 log) is entirely timing.** Portfolio gross
  minus the close-to-close benchmark equals Timing + Selection, and
  Selection is zero — so the existing figure contains no picking signal at
  all on this synthetic. That is why it is labeled "portfolio return versus
  close-to-close sector benchmark" and must not be described as isolated
  stock-picking skill.
- Costs are shown separately: gross selection 0.0000, costs −0.0050, net
  selection −0.0050.

## 7. What this means for the January read

- The existing figure stays labeled **"portfolio return versus close-to-close
  sector benchmark"**. Do not describe it as isolated stock-picking skill.
- If a separate stock-selection figure is reported, use the same-interval
  method verified here: picks vs sector peers over the SAME entry, holding,
  and exit intervals, with the halt convention stated explicitly (§2) and
  costs shown separately (gross, then costs, then net).
- The selection decomposition remains a **descriptive output**, not a gate
  criterion. This test changes no gate, no strategy, and no order
  permission, and it reads no real data.

## 8. Files and reproduction

- Driver: `experiments/january-v3-selection-same-interval-test-v1/run_same_interval_test.py`
  (builds the synthetic data, runs `backtest_v3.py` at 0 and 10 bps,
  computes the interval-level same-interval selection, the close-to-close
  sector benchmark with the halt convention, and the timing, and asserts the
  computed values match the hand-calculated literals in §4 to 4 decimals,
  that Selection is exactly 0, that Timing equals the missed gap exactly,
  and that the decomposition closes with gap 0.0000).
- Output: `experiments/january-v3-selection-same-interval-test-v1/selection_same_interval_test_v1.json`
  (decomposition, selection figure with costs separate, existing figure with
  its label, per-interval selection detail, halt convention, hand-calculated
  literals, `assertions_passed: true`).
- Reproduce: `python experiments/january-v3-selection-same-interval-test-v1/run_same_interval_test.py`
  from the research repo root. It prints the decomposition and exits
  non-zero if any assertion fails.
- No real data is read by the driver (synthetic prices and signals only,
  generated in the driver). No commit, Sheet, registry, or PROGRESS.md
  write was made by this test.
