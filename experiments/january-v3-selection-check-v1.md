# January v3 selection check v1 — synthetic check

**TLDR.** The forward-aligned Brinson decomposition — the method the January
read will use — is verified on synthetic data: it closes exactly against the
v3 engine's net log return (gap 0.0000), and the computed Market, Allocation,
Selection, and Costs match hand-calculated values to 4 decimals. The
close-to-close (Brinson calendar) version differs by the boundary-day effect:
forward Selection is **−0.0295 log (−2.90 pp)** below close-to-close
Selection on this synthetic. The difference is real and quantified below, so
a close-to-close approximation must be labeled as such if it is ever used
instead of the forward method.

## 1. Status — three statements

1. **The selection decomposition is a DESCRIPTIVE output, not a gate
   criterion.** It does not promote or veto a candidate. The January gate
   criteria are SG1–SG3 (SG4 for H3) and the H7 Sharpe > 5 audit rule only,
   per the registration note
   (`experiments/january-v3-registration-v1.md`).
2. **The forward-alignment method verified here is the method the January
   read will use.** Weights held on day t are credited with the return the
   v3 engine actually credits on day t (see §2).
3. **If a close-to-close approximation is ever used instead, it must be
   explicitly labeled as such.** §6 quantifies how far it can differ from the
   forward method on this synthetic; on real data the sign and magnitude
   will differ, but the direction of the bias is the same kind of
   boundary-day effect.

## 2. Alignment rule (stated before computing)

The v3 engine credits, on each day t, three legs of the held weights
(`backtest_v3.py`):

- **continuing** portion min(w[t], w_prev) — the close-to-close return
  (close[t] − ref_close) / ref_close;
- **newly-entered** portion max(0, w[t] − w_prev) — the intraday return only
  (close[t] − open[t]) / open[t];
- **exiting** portion max(0, w_prev − w[t]) — the overnight return to the
  exit day's open (open[t] − ref_close) / ref_close in next-open mode.

The **forward-aligned** decomposition credits weights held on day t with
exactly that engine return: Selection_fwd[t] = log(1 + gross[t]) −
log(1 + S_simple[t]), where gross[t] is the engine's 0-bps return and
S_simple[t] is the sector-matched simple return (same sector weights as the
portfolio, sector average within each sector). Costs[t] = log(1 + net[t]) −
log(1 + gross[t]), where net[t] is the engine's 10-bps return. Market[t] =
log(1 + equal-weight close-to-close return of the universe) and Allocation[t]
= log(1 + S_simple[t]) − Market[t]. Exec is 0 by construction in the forward
version (the engine's return IS the portfolio return).

The **close-to-close** (Brinson calendar) decomposition pairs the same
weights with the FULL close-to-close return of day t:
R_cc_simple[t] = Σ_s w[s,t] × r_close[s,t]. Selection_cc[t] =
log(1 + R_cc_simple[t]) − log(1 + S_simple[t]), and Exec[t] =
log(1 + gross[t]) − log(1 + R_cc_simple[t]). The difference between the two
Selections is exactly the Exec term — the **boundary-day effect**: the
overnight leg a next-open entrant never earns, the overnight leg a next-open
exiter does earn, and any untradeable printed move on a halted day that the
engine excludes but the calendar version credits.

This is NOT the addendum's `_forward_selection` simplification (weights at t
paired with the close-to-close return t→t+1). That version credits exiting
portions with the full close-to-close return, not the overnight leg only.
The check here uses the engine's true leg decomposition.

## 3. Synthetic data (invented; fictional year 2030)

No real data is read: no price cache, no fresh window, no holdout, no
challenger window. All prices and signals are generated in the driver.

- **Universe:** 6 symbols, 2 sectors — TECH: A, B, C; BANK: D, E, F.
- **Sessions:** 20, 2030-01-02 … 2030-01-29 (business days; D0 … D19).
- **Prices:** all levels start at 100. Closes are built from specified
  close-to-close returns; opens from specified overnight gaps; intraday is
  implied, (1 + r_close) / (1 + r_overnight) − 1.
- **Signal** (NaN = not selected; known at day t's close, held from day
  t+1 — the engine lags weights by one session, so entry is at day t+1's
  open): D0–D2 A=3, B=2; D3–D7 C=3, D=2; D8–D14 E=3, F=2; D15–D19 A=3,
  C=2.
- **Config:** cost 10 bps per leg, long-only, max_positions=2,
  gross_leverage=1.0, rebalance_every=1, min_hold_days=1.
- **Halt:** D halted on D9 only (2030-01-15). D's printed close on D9 moves
  +4% (untradeable); D's D10 open is set explicitly to 1.02 × C[D8], the
  LAST TRADEABLE close — not 1.02 × C[D9]. D exits on D10 at the open.

Price design (close-to-close returns; overnight gaps in brackets):

| day | A | B | C | D | E | F |
|-----|---|---|---|---|---|---|
| D1 | +5.06% [+2%] | +3.02% [+2%] | +2% [+2%] | +2% [+2%] | +2% [+2%] | +2% [+2%] |
| D2–D3 | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] |
| D4 | −1% [−1%] | −1% [−1%] | +4.94% [−1%] | −1% [−1%] | −1% [−1%] | −1% [−1%] |
| D5–D8 | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] |
| D9 | +1% [+1%] | +1% [+1%] | +1% [+1%] | **+4% [0] halted** | +5.04% [+1%] | +1% [+1%] |
| D10 | 0 [0] | 0 [0] | 0 [0] | +1% [exit +2% from C[D8]] | +2% [0] | 0 [0] |
| D11–D15 | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] |
| D16 | +3.02% [+1%] | +1% [+1%] | +3.02% [+1%] | +1% [+1%] | +1% [+1%] | +1% [+1%] |
| D17–D19 | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] | +1% [0] |

Implied intraday moves (the part a next-open entrant earns): D1 A +3%,
B +1%, others 0%; D4 C +6%, others 0%; D9 E +4%, D +4% (printed on the
halted day — untradeable, the engine excludes it), others 0%; D10 D +2.98%
(from the reopen open 1.02×C[D8] to the close 1.0504×C[D8]), E +2%, others
0%; D16 A +2%, C +2%, others 0%.

## 4. Hand calculation (arithmetic shown; the driver asserts these literals)

### 4.1 Held weights and gross returns (leg structure)

The engine's held weights, verified against the design:

| days | weights |
|------|---------|
| D0 | {} (empty) |
| D1–D3 | A 0.5, B 0.5 |
| D4–D8 | C 0.5, D 0.5 |
| D9 | D 0.5 (frozen by the halt), E 0.25, F 0.25 (scaled down by the locked 0.5) |
| D10–D15 | E 0.5, F 0.5 |
| D16–D19 | A 0.5, C 0.5 |

Gross returns at 0 bps, hand-derived from the leg structure (and verified
against the engine):

- D1: A/B enter at the open, intraday only: 0.5×(+3%) + 0.5×(+1%) = **+2%**.
- D4: A/B exit (overnight −1% each), C enters (+6% intraday), D enters (0%):
  0.5×(−1%) + 0.5×(−1%) + 0.5×(+6%) + 0 = **+2%**.
- D9: C exits (overnight +1% × 0.5), D halted (forced to 0 — its +4%
  print excluded), E enters (+4% × 0.25), F enters (0%):
  0.5×(+1%) + 0 + 0.25×(+4%) + 0 = **+1.5%**.
- D10: D exits (overnight +2% from C[D8] × 0.5), E continues (+2% × 0.5):
  0.5×(+2%) + 0.5×(+2%) = **+2%**. (If the exit were valued from the
  halted print C[D9], D's leg would be (1.02/1.04)−1 = −1.92% and gross
  would be +0.04%, not +2%.)
- D16: E/F exit (overnight +1% each), A/C enter (+2% intraday each):
  0.5×(+1%) + 0.5×(+1%) + 0.5×(+2%) + 0.5×(+2%) = **+3%**.
- Every other day: all continuing, all +1% → **+1%** (D2, D3, D5–D8,
  D11–D15, D17–D19); D0 = 0.

Weight changes and costs (10 bps per leg = 0.001 per unit of weight change):
D1 1.0 → 0.001; D4 2.0 → 0.002; D9 1.0 → 0.001; D10 1.0 → 0.001;
D16 2.0 → 0.002; all other days 0. Total weight change 7.0, total cost
0.007. Net = gross − cost on each event day.

### 4.2 Per-event-day Brinson components (log space, 4 decimals)

**D1 — entry day.** Mean r_close = +2.68% → Market = log(1.0268) = +0.0264.
TECH avg +3.36%, BANK +2%; portfolio all TECH → S_simple +3.36%,
S = log(1.0336) = 0.0330 → Allocation = 0.0330 − 0.0264 = **+0.0066**.
Selection_fwd = log(1.02) − 0.0330 = 0.0198 − 0.0330 = **−0.0132**.
R_cc = 0.5×5.06% + 0.5×3.02% = +4.04% → Selection_cc = log(1.0404) − 0.0330
= 0.0396 − 0.0330 = **+0.0066**. Exec = 0.0198 − 0.0396 = **−0.0198**
(the entry-day overnight gap: the portfolio entered at the open and missed
the +2% overnight move on both A and B). Costs = log(1.019) − log(1.02)
= **−0.0010**.

**D4 — rotation.** Mean r_close = −0.01% → Market = log(0.9999) =
**−0.0001**. TECH avg +0.98%, BANK −1%; portfolio C 0.5 / D 0.5 →
S_simple −0.01%, S = −0.0001 → Allocation = **0.0000**. Selection_fwd =
log(1.02) − (−0.0001) = **+0.0199**. R_cc = 0.5×4.94% + 0.5×(−1%) =
+1.97% → Selection_cc = log(1.0197) − (−0.0001) = **+0.0196**.
Exec = 0.0198 − 0.0195 = **+0.0003**. Costs = log(1.018) − log(1.02)
= **−0.0020**.

**D9 — halt day.** Mean r_close = +2.1733% → Market = log(1.021733) =
**+0.0215**. TECH avg +1%, BANK avg +3.3467%; portfolio all BANK →
S_simple +3.3467%, S = log(1.033467) = 0.0329 → Allocation = 0.0329 −
0.0215 = **+0.0114**. Selection_fwd = log(1.015) − 0.0329 = 0.0149 −
0.0329 = **−0.0180**. R_cc = 0.5×4% + 0.25×5.04% + 0.25×1% = +3.51% →
Selection_cc = log(1.0351) − 0.0329 = 0.0345 − 0.0329 = **+0.0016**.
Exec = 0.0149 − 0.0345 = **−0.0196** (the close-to-close version credits
D's phantom +4% move × 0.5 weight = +2% that the engine correctly
excluded). Costs = log(1.014) − log(1.015) = **−0.0010**.

**D10 — halted exit.** Mean r_close = +0.5% → Market = log(1.005) =
**+0.0050**. TECH avg 0%, BANK avg +1%; portfolio all BANK → S_simple +1%,
S = log(1.01) = 0.0100 → Allocation = 0.0100 − 0.0050 = **+0.0050**.
Selection_fwd = log(1.02) − 0.0100 = **+0.0099**. R_cc = 0.5×2% +
0.5×0% = +1% → Selection_cc = log(1.01) − 0.0100 = **0.0000**.
Exec = 0.0198 − 0.0100 = **+0.0099** (D's overnight exit leg — the
forward version credits it, the close-to-close version does not).
Costs = log(1.019) − log(1.02) = **−0.0010**.

**D16 — rotation.** Mean r_close = +1.6733% → Market = log(1.016733) =
**+0.0166**. TECH avg +2.3467%, BANK +1%; portfolio all TECH → S_simple
+2.3467%, S = log(1.023467) = 0.0232 → Allocation = 0.0232 − 0.0166 =
**+0.0066**. Selection_fwd = log(1.03) − 0.0232 = 0.0296 − 0.0232 =
**+0.0064**. R_cc = 0.5×3.02% + 0.5×3.02% = +3.02% → Selection_cc =
log(1.0302) − 0.0232 = 0.0298 − 0.0232 = **+0.0066**. Exec = 0.0296 −
0.0298 = **−0.0002**. Costs = log(1.028) − log(1.03) = **−0.0019**.

**Quiet days (14: D2, D3, D5–D8, D11–D15, D17–D19).** All symbols +1% →
Market = log(1.01) = +0.0100 per day, Allocation = Selection = Exec =
Costs = 0. Total: Market 14 × 0.009950 = **+0.1393**, everything else 0.
D0 contributes 0 to everything.

### 4.3 Totals (log space)

| component | event days | quiet days | total |
|-----------|-----------|-----------|-------|
| Market | +0.0694 | +0.1393 | **+0.2087** |
| Allocation | +0.0296 | 0 | **+0.0296** |
| Selection (forward) | +0.0048 | 0 | **+0.0048** |
| Selection (close-to-close) | +0.0343 | 0 | **+0.0343** |
| Exec | −0.0295 | 0 | **−0.0295** |
| Costs | −0.0069 | 0 | **−0.0069** |

Forward total: 0.208735 + 0.029582 + 0.004843 − 0.006854 = **+0.236306**.
Close-to-close total: 0.208735 + 0.029582 + 0.034302 − 0.029460 − 0.006854
= **+0.236306**. Both equal the engine's net log return (0.236306; gross log
0.243160). (At 4 decimals the rounded components sum to 0.2362 — a rounding
artifact; the exact total is 0.236306 → 0.2363.) Boundary-day effect:
Selection_fwd − Selection_cc = 0.004843 − 0.034302 = **−0.029460 log =
−2.90 pp** (exp(−0.029460) − 1), and it equals Exec exactly.

## 5. Engine run (what was verified)

- Engine `backtest_v3.py`, EXECUTION_VERSION "v3", exit_valuation
  "next_open", costs 10 bps per leg. Runs at 10 bps (net) and 0 bps (gross).
- Held weights match the §4.1 table exactly; gross returns match the
  hand-derived leg structure exactly; equity final (net) 1.266562, log
  0.236306; gross equity 1.275273, log 0.243160.
- Capital check: max row sum 1.0, **0 days over budget**. Open fallbacks 0.
  Halted symbol-days 1.
- **Halt handling verified in two places.** (i) D9 gross is 0.015, not
  0.035: the engine excludes D's +4% printed move on the halted day. (ii)
  D10 gross is 0.02, not 0.0004: D's exit is valued at the open from the
  last tradeable close C[D8] (+2%), not from the halted print C[D9]
  (−1.92%). The weight freeze (D held 0.5 on D9, E/F scaled to 0.25) and
  the cost timing (no cost on D9 for D's deferred exit; charged on D10
  when the weight actually changes) are also confirmed in the weight and
  cost tables.

## 6. Results

| decomposition | Market | Allocation | Selection | Exec | Costs | total | gap vs engine net log |
|---------------|--------|-----------|-----------|------|-------|-------|----------------------|
| Forward (actual holding intervals) | +0.2087 | +0.0296 | **+0.0048** | 0 (by construction) | −0.0069 | +0.2363 | **0.0000** |
| Close-to-close (Brinson calendar) | +0.2087 | +0.0296 | **+0.0343** | −0.0295 | −0.0069 | +0.2363 | **0.0000** |

- **The forward-aligned decomposition closes exactly** (gap 0.0000) and
  matches the hand-calculated values to 4 decimals on every component.
  The driver asserts this; it is not a rounding coincidence.
- **The close-to-close version also closes exactly** (it is a valid
  decomposition of the same net return), but its Selection is **+0.0295
  log (+2.90 pp) higher** than the forward Selection. The difference is
  the boundary-day effect, decomposed by event day: D1 −0.0198 (entry-day
  overnight gap — the portfolio entered at the open and missed the +2%
  overnight move), D9 −0.0196 (the halted symbol's phantom +4% move,
  credited by the calendar version and correctly excluded by the engine),
  D10 +0.0099 (the halted exit's overnight leg, credited by the forward
  version only), D4 +0.0003, D16 −0.0002.
- The sign is synthetic-specific: on this design the close-to-close
  Selection OVERSTATES the forward Selection by 2.90 pp. On real data the
  sign and magnitude will differ — the point is that the two methods are
  not interchangeable, and the difference is the size of the overnight and
  halt effects on the boundary days, not a rounding error.

## 7. What this means for the January read

- Use the **forward-aligned** decomposition (Selection_fwd), computed on
  v3's actual holding intervals exactly as in §2. The method is verified
  here end-to-end against hand calculation, including a halted exit and
  10-bps-per-leg costs.
- If a close-to-close approximation is ever used instead, **label it
  explicitly** as a close-to-close approximation and report the boundary-day
  effect alongside it (Selection_fwd − Selection_cc, i.e. the Exec term).
  Do not present a close-to-close Selection as the forward Selection.
- The selection decomposition remains a **descriptive output**, not a gate
  criterion. This check changes no gate, no strategy, and no order
  permission, and it reads no real data.

## 8. Files and reproduction

- Driver: `experiments/january-v3-selection-check-v1/run_selection_check.py`
  (builds the synthetic data, runs `backtest_v3.py` at 0 and 10 bps,
  computes both decompositions, asserts the computed values match the
  hand-calculated literals in §4 to 4 decimals and that both decompositions
  close with gap 0.0000).
- Output: `experiments/january-v3-selection-check-v1/selection_check_v1.json`
  (totals, per-day components, weights, halt and capital-check fields,
  hand-calculated literals, `assertions_passed: true`).
- Reproduce: `python experiments/january-v3-selection-check-v1/run_selection_check.py`
  from the research repo root. It prints the two decompositions and the
  boundary-day effect, and exits non-zero if any assertion fails.
- No real data is read by the driver (synthetic prices and signals only,
  generated in the driver). No commit, Sheet, registry, or PROGRESS.md
  write was made by this check.
