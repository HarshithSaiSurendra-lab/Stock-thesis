# exp-fresh-validation-v1 — January 2027 completion runbook

Registered design: `experiments/exp-fresh-validation-v1-design.md`.
Step 0 (partial, through 2026-11-24) was completed 2026-11-24 — see
`experiments/exp-fresh-validation-v1-step0.json` for its counts.
This runbook is the EXACT completion procedure. Do not improvise:
any parameter change invalidates the test and must be registered as
a new experiment instead.

## Preconditions (check before starting)

- User go-ahead for the completion run (same as rounds 1/2).
- Window end is FIXED at **2026-12-31** (written into the Step 0 run
  file before any gate was read). It cannot be moved after seeing
  results.
- Minimums (both must hold, else extend — see below): ≥ 30 trading
  days AND ≥ 40 in-scope filings with fresh Haiku scores (filing date
  inside the window 2026-11-16..2026-12-31).
- ALLOW_LIVE stays 0. No paper trading, no live money.
- December Anthropic budget CONFIRMED 2026-11-25: **$15** (same as
  November; the November ledger does not carry over, and the
  provider's ledger is keyed by calendar month, so December starts
  at $0 against the $15 cap, enforced in code in `score_fresh_v2.py`).
- exp-ml-ranker-v1 is REGISTERED (`experiments/exp-ml-ranker-v1-design.md`,
  user-approved 2026-11-25) and is evaluated in this same January run
  as a fifth design (see Steps 5–6). It is built in January from the
  frozen design — no training before then, no fitting on the fresh
  window, never on the frozen holdout.
- Use the repo venv (`.venv/bin/python`). Library rule (corrected
  2026-11-25, user): dependency-free was never a requirement — use
  maintained libraries when they improve correctness, make experiments
  easier to reproduce, or help understand how the strategy behaves.
  Start with the tools already in the project (pandas/numpy/alpaca-py).
  When adding a library, state what problem it solves and how the
  improvement will be verified. sklearn/scipy were removed 2026-11-25
  only because nothing imported them; they may be re-added on that bar.
  For statistical work: train on earlier data, evaluate on later data,
  compare against a simple baseline after trading costs, and document
  assumptions and results.

## Execution convention — v3 (registered Dec 7, 2026)

The January research evaluation runs under ONE consistent v3
execution convention for the benchmark (Step 4 base) AND every
candidate (Step 5 designs) — the Dec 4, 2026 §7 re-registration
(`experiments/backtest-engine-correction-v1.md` §7, research
branch), adopted by the user Dec 7, 2026 ~00:31 EST. Full
registration: `experiments/january-v3-registration-v1.md` (research
branch).

- **Engine:** `backtest_v3.py` (`EXECUTION_VERSION = "v3"`,
  `run_backtest_v3`) — next-open exit valuation, first-entry fee
  fix, all-NaN guard. `backtest_v2.py` and the legacy engine
  (`backtest.py`) are PRESERVED in the repo for reproduction and are
  NOT modified; no January figure (base or candidate) is computed
  with them.
- **Price data:** adjusted prices, Alpaca `Adjustment.ALL`
  (total-return), for the base AND every candidate. Adjusted OHLC +
  RAW volume carried from the raw cache (adjusted volume is on an
  unexplained, drifting scale and is not used for the volume
  features — the anchor-PRIMARY convention from the Dec 6 H7
  rebuild). No explicit dividend credit is added on adjusted prices
  (the dividend is already in them).
- **Costs:** 0 / 10 / 20 bps PER LEG (per weight change). Every
  quoted "@10bps" figure embeds ~20bps per round trip; "@20bps"
  embeds ~40bps. (Restated from Step 4's cost units — the B19
  finding, Nov 29, 2026.)
- **Exit valuation:** an exit decided after day t's close is valued
  at day t+1's OPEN (the exiting portion earns the overnight return
  on the exit day — it cannot realize day t's close, which is
  already past). A halted exit is deferred to the first tradable
  day and valued at that day's open; a halted day counts toward the
  min-hold clock and is valued at the last close. A run whose
  aligned price/signal inputs yield no usable observations raises
  instead of returning a plausible-looking 0.0000 (the all-NaN
  guard).
- **Capital check:** every run asserts cash ≥ 0 and row-sum ≤ gross
  leverage on every session and records `capital_check` (max
  row-sum, days over budget). Any run with days over budget > 0 is
  invalid, not a result — the gate reader
  (`scripts/read_fresh_validation_gate.py`) rejects it (exit 3).
  The reader also records `open_fallback_count`,
  `halted_symbol_days`, and `dividends_credited` from each cost
  dict when present, and requires `execution_version == "v3"`,
  `exit_valuation == "next_open"`, and `price_adjustment == "ALL"`
  on the base and every design — a legacy or v2 result presented
  as a January result is rejected (exit 3).
- **Blocked days:** on regime-blocked days the base still holds the
  alphabetical five (AAPL, ABBV, ABT, ADBE, AEP at 20% each), not
  cash — the signal construction (`panel.where(regime, 0.0)` + the
  engine's all-zero fallback) is unchanged by the engine version.
  The gate read must not be misread as a cash position (see the
  attribution report, `experiments/attribution-composite-replay-v1.md`).
- **Pre-Dec-4 train figures are legacy-engine figures.** Any train
  figure computed before Dec 4, 2026 was produced by the legacy
  engine (off-by-one + capital bug) and is NOT comparable to
  January v3 figures. Do not compare a January v3 figure against a
  legacy-engine train figure. The v3 train reference for the base
  is in the registration note (development window only, NOT a gate
  input — the January gate compares candidates against the v4 base
  recomputed fresh on the FRESH window, Step 4).
- **No January forecast.** The ~+21–22pp train-window change for H7
  and its anchor at 10bps, reported in the v3 comparison
  (`experiments/next-open-exit-comparison-v1.md`, research branch),
  was a DEVELOPMENT (train-window) result — not an estimate for
  January. The January effect of the v3 convention could be
  smaller, larger, or negative. No document in this registration
  forecasts a January effect or states that January returns will be
  ~21pp higher.

## Step 1 — Complete the dataset refresh (through Dec 31)

The v2 extension covers 2026-11-13..2026-12-31 (window end is FIXED
at 2026-12-31 in `build_edgar_dataset_v2.py` since 2026-11-25) and
is refreshed DAILY by `scripts/run_daily.py`
(`build_edgar_dataset_v2.py --workers 4`, parallel, resumable — it
skips accessions already stored in data/edgar_excerpts_v2/).
As of 2026-11-25 the extension holds 7 filings (6 Step 0 filings +
LOW 10-Q filed 2026-11-25, scored the same day). The January
completion run is a final refresh + validate, not a fresh build:

```bash
cd ~/workspace/stock-thesis
.venv/bin/python build_edgar_dataset_v2.py --workers 4
.venv/bin/python build_edgar_dataset_v2.py --validate
```

Same extraction throughout (same universe, same trims, same
point-in-time discipline, amendments excluded).

## Step 2 — Score remaining filings (Haiku 5.5 only)

```bash
cd ~/workspace/stock-thesis
.venv/bin/python score_fresh_v2.py
.venv/bin/python validate_fresh_v2.py
```

`score_fresh_v2.py` resumes from
`experiments/results/exp-fresh-validation-v1-scores-haiku.json`
(disk cache makes re-scoring $0). Caps in code: run cap $1.00,
monthly cap = the confirmed December budget. Prompt
`llm-sentiment-v2`, same JSON score contract as Phase 2. No Sonnet
adjudication. `validate_fresh_v2.py` must PASS (union == v1 series
on pre-Nov-13 days; no score dated before its filing date).

## Step 3 — Check the minimums (do NOT read the gate yet)

Count, from the Step 0 run file + this run:

- Trading days in 2026-11-16..2026-12-31 (must be ≥ 30).
- Fresh filings with Haiku scores and filing date inside the window
  (must be ≥ 40).

If either minimum is unmet: extend the window by 10 trading days
(max 3 extensions, latest end ≈ 2027-01-29), refresh + score the
extension, and re-check. If still unmet after the third extension,
report the shortfall and STOP — do not run the gate. Record the
(final) window end in the results file BEFORE the gate is read.

## Step 4 — Recompute the v4 base on the fresh window

The ORIGINAL rounds 1/2 construction (provenance verified Nov 29,
2026 against the archived driver `run_real_backtest.py` and its
output `experiments/results/exp-technical-only-v1.json`): the
`v4_regime_quality_risk` panel (risk-adjusted scores, regime-masked;
`research_runner.py` `build_signal_variants`), `rebalance_every=1`,
`min_hold_days=1`, `max_positions=5`, costs 0/10/20bps — extended to
the fresh window. The driver calls `evaluate_variants` with
`rebalance_every=1` and does not pass `min_hold_days`, so it takes
the default 1 (both `evaluate_variants` and `BacktestConfig`
default to 1); the output JSON records `"rebalance_every": 1` in
its meta. The frozen-holdout v4 numbers (−4.33% @10bps, −8.45%
@20bps) ARE this construction's numbers (independently reproduced
exactly in the Nov 27 zero-signal trace) — they belong to the
archived construction, not to the other one. The runbook's earlier
parenthetical ("`exp-technical-v2` panel, long-hold") described
construction (b) — the v2 panel, rebalance 5, min hold 10 — which
is a DIFFERENT base with different frozen numbers (train +3.69%,
holdout +0.01% @10bps) and is NOT the January base. The gate
reader's `experiment_id == "exp-technical-v2"` check on
`v4_base.json` is a FILE-LABEL requirement, not a construction
claim: the January base file carries that ID because the reader
requires it; its construction is (a) as above. Do not confuse the
label with the construction.

Cost units (B19 finding, Nov 29, 2026): `cost_bps` is charged PER
WEIGHT CHANGE (per leg) by `run_backtest` — a full round trip
(entry + exit) costs ~2x `cost_bps` on the traded notional. The
gate's 10/20bps levels are per-leg settings, so the "10bps" level
embeds ~20bps per round trip and the "20bps" level ~40bps. State
the levels as per-leg everywhere they are reported.

The Step 4 base is computed under the v3 execution convention
(above): `run_backtest_v3` on adjusted prices, next-open exit
valuation, costs 0/10/20bps per leg, with the capital check
recorded. The gate reader compares candidates against THIS fresh
v3 base — never against a legacy-engine or v2 base.

## Step 5 — Run v2 / v3 / H3 / H7 / exp-ml-ranker-v1 with parameters FROZEN

Parameters exactly as registered in the design doc (rounds 1/2
results files). No retuning. Common execution — for the CANDIDATE
designs in this step only, NOT for the Step 4 base (whose execution
is rebalance 1, min hold 1 per the provenance above): weekly
rebalance (every 5 days), minimum hold 10 days, 1-bar lag,
long-only, $1,000 initial capital. Costs 0/10/20bps (10bps base,
20bps stress) — per-leg settings (see Step 4 cost units).
Prices: same bar panel construction as rounds 1/2, extended to the
fresh window — under the v3 execution convention (above), one
consistent execution for the benchmark and every candidate:
`run_backtest_v3` on adjusted prices, next-open exit valuation,
costs 0/10/20bps per leg, with the capital check recorded.

exp-ml-ranker-v1: build the ranker from the registered design
(`experiments/exp-ml-ranker-v1-design.md`) — native numpy Ridge +
GBDT, H5 hyperparameters, no retuning; features per the design doc;
train window only, walk-forward 4 folds — then run it on the same
fresh window with the same execution and costs. The deterministic
v3 rules are a comparison arm, not a re-fit feature.

## Step 6 — Compute the gates (per design)

PASS iff ALL of SG1–SG3 (plus SG4 for H3; the ranker is gated on
SG1–SG3 only):

- **SG1:** fresh-window net return @10bps > fresh-window v4 base @10bps.
- **SG2:** fresh-window net return @20bps > fresh-window v4 base @20bps.
- **SG3:** fresh-window net return @10bps > 0.
- **SG4 (H3 only):** Item 1A similarity IC @20d on the fresh
  window's filings. If significantly negative (IC < 0 with |t| ≥ 2),
  H3 FAILS regardless of SG1–SG3.
- **H7 audit rule (not a gate):** if H7 C1c's fresh-window Sharpe
  exceeds 5, audit the panel, the price join, and the trade list
  BEFORE any paper-trading decision.
- **Per-design minimum:** a design with < 10 trades in the window is
  INCONCLUSIVE, not PASS/FAIL.
- **Deflated Sharpe:** n_trials continues from 129 and increases by
  3 per design confirmed on the fresh window (one per cost level,
  the round-2 convention).
- Diagnostics (reported, not gated): Sharpe, max drawdown, Deflated
  Sharpe, alpha/beta vs SPY, hit rate, trades, turnover, and the
  selection attribution (Brinson decomposition, including the
  genuine-pick selection net of costs). The selection attribution is
  a DESCRIPTIVE output, not a formal gate criterion — it does NOT
  promote or veto a candidate. A candidate passes or fails on
  SG1–SG3 (SG4 for H3) regardless of its selection attribution.
  Calculate the selection decomposition on v3's actual holding
  intervals (forward alignment, including next-open entries and
  exits) — verified by the synthetic check in
  `experiments/january-v3-selection-check-v1/` (research branch) —
  or, if a close-to-close approximation is used instead, explicitly
  label it as such. **Label the existing figure "portfolio return
  versus close-to-close sector benchmark"** — the portfolio uses
  actual entry and exit intervals, but the sector benchmark still
  uses close-to-close returns, so do NOT describe it as isolated
  stock-picking skill. If a separate stock-selection figure is
  reported, compare picks and sector peers over the same entry,
  holding, and exit intervals, with an explicit halt convention and
  costs shown separately (verified by the synthetic test in
  `experiments/january-v3-selection-same-interval-test-v1/`
  (research branch)). **For January, report gross same-interval
  selection and modeled portfolio costs separately. Label the
  remainder "timing and other residual effects" unless timing is
  independently measured.** When the registered read is due and
  minimums are met, report the number of distinct H7 rebalance
  decisions alongside the filing count and the uncertainty. It is
  fine if the fresh result is still inconclusive.

Write the results to
`experiments/results/exp-fresh-validation-v1.json` (one file, all
five designs + v4 base + gate verdicts).

## Step 7 — Log, commit, push

- Log the results to the experiment log Google Sheet
  (1bJdCrPm2licM-arLLdIck2zAq15gWfa6ZNjrk14h3G4) per repo
  convention (stringify all values; append; read back and verify
  the row count grew by exactly the number of rows appended).
- Append the registry entry to `experiments/registry.jsonl`.
- Update repo PROGRESS.md.
- Commit + push everything on branch agentic-p0 (standing rule:
  every successful version gets committed and pushed).

## Decision the gate informs (paper trading)

- If ≥ 1 design passes SG1–SG3 (and SG4 for H3): the passing
  design with the best fresh-window net10 becomes the paper-trading
  CANDIDATE. Candidacy is NOT authorization: paper trading still
  requires the user's explicit decision, with written risk limits
  and a kill switch, under the plan's Phase 4 (60-day paper soak).
  A pass with DSR < 0.95 or net20 ≤ 0 is flagged "pass, weak".
- If NO design passes: all five are demoted to "holdout-only
  passes" — no paper trading. Research returns to pattern
  recognition on the larger combined sample, with a NEW frozen
  holdout for any future test. The fresh window is then train data,
  never a test set again.
- If H7 C1c passes again: same candidacy rule, plus the audit rule.
  A second pass does not by itself authorize paper trading.

## Limits (read before interpreting any pass)

- This tests holdout-overfitting, NOT knowledge-cutoff
  contamination. Fresh-window filings are scored by Haiku 5.5 after
  the window, with training knowledge that may postdate the filings.
- Universe is not survivorship-free; filing dates (not EDGAR
  acceptance timestamps) with a 1-bar lag; after-close filings are
  effectively 1 day late — same as all prior runs.
- Backtest only; no paper trading, no live money, ALLOW_LIVE stays 0.
