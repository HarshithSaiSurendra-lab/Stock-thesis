# January 2027 fresh-validation — v3 registration (v1)

**Registered Dec 7, 2026, by the user's adoption decision (Dec 7, 2026 ~00:31 EST):
adopt v3's next-open exit convention for the January research evaluation.
Register it before reading any reserved results. This note is the
registration; the runbook
(`experiments/exp-fresh-validation-v1-runbook-jan2027.md`, agentic-p0)
is updated to match. No trading is authorized by this registration.**

## What is registered (pinned)

| Item | Registered value |
|---|---|
| Engine | `backtest_v3.py`, `EXECUTION_VERSION = "v3"`, `run_backtest_v3` — next-open exit valuation (`exit_valuation = "next_open"`), first-entry fee fix, all-NaN guard. |
| Price-data convention | Adjusted prices, Alpaca `Adjustment.ALL` (total-return), for the base AND every candidate. Adjusted OHLC + RAW volume carried from the raw cache (adjusted volume is on an unexplained, drifting scale and is not used for the volume features — the anchor-PRIMARY convention from the Dec 6 H7 rebuild). No explicit dividend credit is added on adjusted prices (the dividend is already in them). |
| Costs | 0 / 10 / 20 bps **per leg** (per weight change). Every quoted "@10bps" figure embeds ~20bps per round trip; "@20bps" embeds ~40bps. |
| Base construction | (a): `v4_regime_quality_risk` panel (risk-adjusted scores, regime-masked), `rebalance_every=1`, `min_hold_days=1`, `max_positions=5`, long-only, $1,000 initial capital. |
| Preserved for reproduction | `backtest_v2.py` (EXECUTION_VERSION "v2") and the legacy engine `backtest.py` are PRESERVED in the repo and NOT modified. No January figure (base or candidate) is computed with them. |

## What stays frozen (unchanged by this registration)

- **Windows:** frozen holdout Aug 18–Nov 13, 2026; fresh window Nov 16–Dec 31, 2026 (fixed); challenger window Feb 1–Mar 31, 2027. None is re-read, re-run, or retuned. This registration read NO reserved window (the train reference below is the development window only).
- **Criteria and minimums:** SG1–SG3 vs the freshly recomputed v3 base (SG4 for H3; H7 Sharpe > 5 → AUDIT); ≥30 trading days AND ≥40 newly scored filings, per-design ≥10 trades. The minimums do not change because the engine changed.
- **Selection attribution is a DESCRIPTIVE output, not a formal gate criterion.** The Brinson selection decomposition (including the genuine-pick selection net of costs, from the Dec 7, 2026 attribution addendum) is reported for interpretation only. It does NOT promote or veto a candidate. The gate criteria are SG1–SG3 (SG4 for H3) and the H7 Sharpe > 5 audit rule only. A candidate passes or fails on SG1–SG3 (SG4 for H3) regardless of its selection attribution. When the gate is read, the selection decomposition is calculated on v3's actual holding intervals (forward alignment, including next-open entries and exits) — see the synthetic check in `experiments/january-v3-selection-check-v1/` — or, if a close-to-close approximation is used instead, it is explicitly labeled as such. **Label the existing figure "portfolio return versus close-to-close sector benchmark"** — the portfolio uses actual entry and exit intervals, but the sector benchmark still uses close-to-close returns, so do NOT describe it as isolated stock-picking skill. If a separate stock-selection figure is reported, compare picks and sector peers over the same entry, holding, and exit intervals, with an explicit halt convention and costs shown separately (verified by the synthetic test in `experiments/january-v3-selection-same-interval-test-v1/`). **For January, report gross same-interval selection and modeled portfolio costs separately. Label the remainder "timing and other residual effects" unless timing is independently measured.** When the registered read is due and minimums are met, the report includes the number of distinct H7 rebalance decisions alongside the filing count and the uncertainty. It is fine if the fresh result is still inconclusive.
- **Candidate list:** H7 in its existing slot; H3 unpromoted (in its existing candidate slot, no promotion); Ridge closed. No candidate is added or removed. No promotion.
- **Decision rules:** the runbook's decision rules are unchanged; only the execution convention changes (see below).
- **No retuning, no rescue:** the kill rule stands. H3's train-bar failure (see below) is disclosed, not rescued.

## Execution convention (§7.1, under v3)

A signal known at day t's close enters at day t+1's open. The entry
day credits only the intraday move `(close[t+1] − open[t+1]) / open[t+1]`;
continuing days credit the close-to-close return, so the holder earns
the overnight gap. An exit decided after day t's close is valued at
day t+1's OPEN: the exiting portion earns the overnight return
`(open[t+1] − close[t]) / close[t]` on the exit day — it cannot realize
day t's close, which is already past. A halted exit is deferred to the
first tradable day and valued at that day's open; a halted day counts
toward the min-hold clock and is valued at the last close. Locked
holdings are reserved first; new positions are funded only from
available cash (`gross_leverage − locked weights`), scaled down
proportionally if needed, and get zero if no cash is available. Costs
stay per-leg on weight changes ("@10bps" embeds ~20bps per round
trip). Every run asserts cash ≥ 0 and row-sum ≤ gross leverage on
every session and records `capital_check` (max row-sum, days over
budget) in its output; any run with days over budget > 0 is invalid,
not a result. The first entry's cost is charged (the v2 fee fix).
A run whose aligned price/signal inputs yield no usable observations
raises instead of returning a plausible-looking 0.0000 (the all-NaN
guard).

On regime-blocked days the base still holds the alphabetical five
(AAPL, ABBV, ABT, ADBE, AEP at 20% each), not cash — the signal
construction (`panel.where(regime, 0.0)` + the engine's all-zero
fallback) is unchanged by the engine version. The gate read must not
be misread as a cash position (see the attribution report,
`experiments/attribution-composite-replay-v1.md`).

## V4 base train reference under v3 (development window only)

Driver: `experiments/january-v3-registration-v1/run_v4_base_train_reference_v3.py`.
Output: `experiments/january-v3-registration-v1/v4-base-train-reference-v3.json`.
Window: **2024-01-02..2026-08-17, 658 days** (the development window).
The v4 panel was rebuilt from adjusted prices (features re-computed
on adjusted OHLC + raw volume), and the returns were computed on
adjusted opens/closes under `run_backtest_v3`.

| Cost (per leg) | Total return | Sharpe | Max drawdown | Trades | Days over budget | Open fallbacks |
|---|---|---|---|---|---|---|
| @0bps | **+20.16%** | 0.482 | −19.14% | 737 | 0 | 0 |
| @10bps | **−10.43%** | −0.273 | −31.04% | 737 | 0 | 0 |
| @20bps | **−33.26%** | −0.943 | −46.13% | 737 | 0 | 0 |

Halted symbol-days: 0. Dividends credited: 0.0 (adjusted prices — no
separate credit, correct). Exit valuation: next_open. Engine: v3.

**Reproduction gate (passed):** the legacy engine on RAW prices + the
RAW v4 panel reproduces the archived rounds 1/2 train figures exactly
(`experiments/results/exp-technical-only-v1.json`, train section):
@10bps −25.86%, @20bps −51.35%, 1057 trades, 658 days. This verifies
the panel construction and the date alignment before any v3 figure
was used. (The archived run recorded no @0bps level, so the gate
checks 10/20bps only.)

**How the v3 reference differs from the legacy/raw figures, and why:**
the legacy/raw v4 base is −25.86% @10bps (1057 trades); the v3/adjusted
reference is −10.43% @10bps (737 trades). Two changes compound: (1)
adjusted prices remove the fake split losses from the returns AND
re-select on clean features (the trade count drops 1057 → 737 because
the adjusted features pick different names/days — the split artifacts
no longer create fake oversold entries); (2) the next-open exit
valuation credits the overnight move to the shares actually held.
The frozen-holdout v4 numbers (−4.33% @10bps, −8.45% @20bps) are
legacy-engine figures and stay as recorded; they are not re-reported
and not recomputed.

**This train reference is a sanity check on the development window
only. It is NOT a gate input** — the January gate compares candidates
against the v4 base recomputed fresh on the FRESH window (runbook
Step 4), not against this train reference.

## No January forecast

**No January effect is forecast in this registration.** The ~+21–22pp
train-window change for H7 (+22.01pp) and its anchor (+20.72pp) at
10bps, reported in the v3 comparison
(`experiments/next-open-exit-comparison-v1.md`), was a DEVELOPMENT
(train-window) result for those two designs — **not an estimate for
January**. The January effect of the v3 convention could be smaller,
larger, or negative. No document in this registration forecasts a
January effect or states that January returns will be ~21pp higher.
Any citation of the ~21pp train-window figure must label it explicitly
as a train-window development result, not a January estimate.

## Gate reader contract (v3)

`scripts/read_fresh_validation_gate.py` (agentic-p0) now requires,
for `v4_base.json` and every `designs/<id>.json`:

- Top level: `execution_version == "v3"`, `exit_valuation == "next_open"`,
  `price_adjustment == "ALL"`.
- Every cost dict (`cost_0bps`, `cost_10bps`, `cost_20bps`): a
  `capital_check` with `n_days_over_budget == 0`. Any run with days
  over budget > 0 is invalid (exit 3), not a result.
- The reader records `open_fallback_count`, `halted_symbol_days`,
  and `dividends_credited` from each cost dict when present.

A legacy result (no `execution_version`) or a v2 result
(`execution_version == "v2"`) presented as the January base is
REJECTED (exit 3, invalid window). A v3(prior_close) result
(`exit_valuation == "prior_close"`) is also rejected — it is the
comparison harness, not the registered execution. The reader compares
candidates against the freshly recomputed v3 base (runbook Step 4);
it never re-runs the backtest itself.

## Candidate status (unchanged)

- **H7 (C1c):** in its existing January candidate slot. Its absolute
  bar still clears under the corrected engines (v2-raw train net10
  +65.37%; adjusted-feature train net10 +139.37% under v2 and
  +161.38% under v3, WF 4/4). The next-open exit lifts H7 and the
  anchor by the same ~21–22pp, so it is not an H7-specific gain.
- **H3 (lazy-veto):** unpromoted, in its existing candidate slot.
  Its train bar FAILS apples-to-apples (−4.42pp vs the
  ownership-corrected anchor at 10bps under the v2 engine; the bar
  needs ≥ +2pp). Its holdout PASS (+4.25% @10bps) stands as
  recorded — frozen, not rerun. H3 stays a January candidate with
  the train-bar failure disclosed here and in the runbook; the fresh
  window judges it. (The v3 next-open comparison covered H7 + anchor
  only; no H3-under-v3 train figure is claimed.)
- **Ridge (adaptive ranker B/C):** closed (completed exploratory, no
  promotion, no shadow). Not a January candidate.
- **v2 / v3 (exp-llm-long-horizon):** January candidates as
  registered. Under the corrected engine on train, v3 no longer beats
  v2 at 10bps on the registered execution — the train comparison is
  execution-dependent. No candidate is added or removed on this
  basis; the fresh window judges them.

## Related documentation fixes (Dec 7, 2026, same change set)

- **Halt-fixture distinction.** The v3 report (`experiments/next-open-exit-comparison-v1.md`, halted-replacement section) and the follow-up note (`experiments/next-open-exit-comparison-v1/sre-overnight-and-halted-ledger-v1.md`, Question 2(c)) now distinguish explicitly: "the replacement waited for the sale" is DEMONSTRATED (the test asserts B's weight is 0 on Wed and 1.0 on Thu; row-sum ≤ 1.0 every day), while "cash never went negative" is NOT demonstrated (the engine's weight-space accounting does not track cash and never asserts cash ≥ 0; the literal ledger's −$1.00 after Tue is an artifact of the gross-notional "10 shares" — the engine's actual position is 9.99 shares / $999.00 with cash $0). No number or assertion changed.
- **Fee-inclusive, cash-only example.** `test_backtest_v3.py` gains `test_v3_cash_only_ledger_fee_reserved_before_sizing` (passes): a literal cash-and-shares ledger for the halted-replacement fixture that reserves the entry fee before sizing (9.990010 shares of A on $1,000 at $100, 10bps), charges costs on the actual traded amounts (total $2.396205), and checks cash ≥ 0 after every fill (all five pass). It documents the v3-vs-ledger difference explicitly: the ledger's equity is $697.903495 vs v3's $697.302 — a $0.601495 gap, almost all of it the fee methodology (v3 charges $2.998 on the equity; the ledger charges $2.396205 on the actual traded amounts). v3 intentionally approximates the ledger; it does not execute exactly. The follow-up note (§ "Dec 7, 2026 — Fee-inclusive, cash-only example") records the same figures.

## Files

- This note: `experiments/january-v3-registration-v1.md` (research branch).
- Driver + output: `experiments/january-v3-registration-v1/run_v4_base_train_reference_v3.py`,
  `experiments/january-v3-registration-v1/v4-base-train-reference-v3.json`.
- Runbook (updated): `experiments/exp-fresh-validation-v1-runbook-jan2027.md` (agentic-p0).
- Gate reader + tests (updated): `scripts/read_fresh_validation_gate.py`,
  `test_b14_gate_reader.py` (agentic-p0).
- Engines (unchanged): `backtest_v3.py` (registered), `backtest_v2.py` and
  `backtest.py` (preserved for reproduction, not modified).
- Halt distinction + cash-only example: `experiments/next-open-exit-comparison-v1.md`
  (halted-replacement section), `experiments/next-open-exit-comparison-v1/sre-overnight-and-halted-ledger-v1.md`
  (§2(c) and the Dec 7, 2026 cash-only section), `test_backtest_v3.py`
  (`test_v3_cash_only_ledger_fee_reserved_before_sizing`).
