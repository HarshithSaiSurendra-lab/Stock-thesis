# Stock Thesis — Agentic Trading System Progress

Base: upstream Stock-thesis at commit `173535e`, tagged `base-upstream-173535e`
(2026-11-16). That tag is the revert point: `git checkout base-upstream-173535e`
returns to the untouched upstream code. All agentic work lives on branch
`agentic-p0` (later milestones get their own branches/tags).

Working branch: `agentic-p0`
Live trading: **disabled** (`ALLOW_LIVE=0`). Paper only. No API keys are ever
committed — `.env` is git-ignored. Keys live only in the local `.env`.

## Milestones (from PROJECT_STATUS.md)

| Milestone | Goal | Status |
|---|---|---|
| P0 | Honest signal evidence: experiment registry + frozen holdout, registered before results, real-data backtest vs baselines at 1x/2x costs | In progress — registry + holdout + LLM stub done; real-data backtest not yet run |
| P1 | Exact-once order lifecycle: persist intent, idempotency key, query-before-retry, partial-fill / protection recovery | Not started |
| P2 | Paper-operation soak: 60 trading days, no duplicates, no unresolved reconciliation, no missed critical alerts | Not started |
| P3 | Small live canary, only after P0–P2 pass + written approval | Not started |
| P4 | ML / LLM comparison only after simple baselines pass | Not started (LLM stub is mock-only) |

## Done — 2026-11-16

- Cloned HarshithSaiSurendra-lab/Stock-thesis (~7,886 lines, Python 3.12).
  Offline suite: 42 tests pass.
- Verified Claude Fable 5.2 is real (Anthropic, Nov 9, 2026,
  `claude-fable-5-2`, $8/$40 per million tokens). Lead agent for research
  and the LLM sentiment layer. ChatGPT is the independent second-opinion
  agent. Neither model is in the order path.
- P0 groundwork (`experiments.py`, `experiments/registry.jsonl`,
  `experiments/holdout.json`): append-only registry, holdout frozen as the
  final 63 trading days of the acquired point-in-time adjusted dataset
  (dates null until a dataset is acquired; re-freeze refused by code).
  Registered before any results: `exp-technical-only-v1`,
  `exp-technical-plus-llm-v1` (LLM adds at most ±1.0, only on agreement
  ≥0.7 and both confidences ≥0.6).
- `llm_sentiment.py`: mock-only stub (Fable + ChatGPT scores −1..+1,
  agreement, combined score, cost 0.0). Not imported by the order path.
  10 new tests; full suite 52/52 passes.
- Alpaca paper keys configured (local `.env` only). `deploy_check` passes.
  Paper account ACTIVE, $100,000 paper equity.
- IEX data fix (`universe.py`): bars requested with no start date returned
  only 1 SPY bar on the free IEX plan ("subscription does not permit
  querying recent SIP data" with an explicit recent end). Passing a start
  date with no end returns the full window (275 SPY bars).
- First real-data dry-run, 2026-11-17 (market closed, overnight): regime
  OK (SPY above SMA50/200), 53 symbols evaluated, 0 orders — system
  abstained, nothing placed.
- Synthetic checks only (NOT market evidence): research runner v1
  $1,000 → $602, Sharpe −0.79; v2/v3/v4 → $767, Sharpe −0.48. Full
  405-cell robustness grid was interrupted by a runtime restart; a
  single-cell synthetic rerun (v1, 2024-01-01) was +20.1%, −23.2% max
  drawdown — one synthetic window, not evidence.

## Done — 2026-11-17

- API funding research (verified live, Nov 2026): user has Claude Pro +
  ChatGPT Plus, neither includes API credits. Anthropic funded first:
  $10 added 2026-11-17, balance $11.77. OpenAI $5 in week 2, after the
  Claude pipeline works. $15 month 1. Methodology agreed: Haiku 5.5
  screens, Sonnet 5.5 adjudicates, Fable 5.2 audits a 5-10% sample only
  (NOT the daily model), GPT-6.1 Sol second opinion. Full page:
  "LLM API Funding and Models" artifact.
- Real Anthropic provider wired into `llm_sentiment.py`
  (`AnthropicProvider`, roles screen/adjudicate/audit, pinned model IDs
  + Nov 2026 prices, strict-JSON parsing, ~40k-token excerpt trim,
  disk cache by document hash, per-run $1.00 + monthly $10.00 spend cap
  in code with a JSON ledger). SDK `anthropic>=1,<3` (2.9.0 installed);
  client is built with an explicit proxy + trust_env=False because the
  VM's NO_PROXY ([::1] entries) makes httpx choke at construction.
  Smoke-test script `llm_smoke_test.py` (Haiku + Sonnet + Fable on one
  short TEST excerpt, a few cents). 8 new provider tests; full suite
  60/60 passes. Still NOT imported by the order path. Pushed to GitHub
  branch `agentic-p0` at remote commit 2fd4528 (tree verified identical
  to local), local branch reset to match; 60/60 tests pass after reset.
- Anthropic connected via Secure Vault 2026-11-17 (custom.anthropic,
  key in `x-api-key` header, host api.anthropic.com). Connector doc +
  helper at `~/workspace/custom-connectors/custom.anthropic/`
  (`bin/anthropic_api.py`, Messages API via surrogate, no key ever
  printed). Smoke test RUN 2026-11-17 on the $11.77 balance via the
  stored credential: Haiku +0.60 (conf 0.80, $0.0001), Sonnet +0.50
  (conf 0.60, $0.0017), Fable +0.50 (conf 0.65, $0.0107) — all three
  agree on the TEST excerpt (not a real filing, not a signal). Total
  $0.0124, ledger `.cache/llm_spend.json` Nov 2026 = $0.012397.
  First attempt timed out in the egress proxy tunnel (60s); immediate
  retry returned in ~1s — treat proxy timeouts as unconfirmed, check
  ledger/cache before retrying a scored call.
- Real-data backtest on Alpaca history: technical-only vs technical+LLM,
  walk-forward, 1x and 2x costs, vs SPY buy-and-hold / equal-weight.
  Record the holdout calendar dates at acquisition; never change after.
  (Blocked on the smoke test + a real filing excerpt source.)

## Next

1. Anthropic API key via secure vault, then run `llm_smoke_test.py`
   (expect a few cents) and verify cost logging + caps.
2. Real-data backtest on Alpaca history: technical-only vs technical+LLM,
   walk-forward, 1x and 2x costs, vs SPY buy-and-hold / equal-weight.
   Record the holdout calendar dates at acquisition; never change after.
3. Decide the point-in-time dataset source (Alpaca history is a first
   pass with disclosed limits — current universe, raw adjustment — not
   survivorship-free evidence).
4. OpenAI API key ($5, week 2) + GPT-6.1 Sol second-opinion adapter.
5. P1 exact-once order lifecycle, then P2 paper soak.

## How to revert

- To the untouched upstream base: `git checkout base-upstream-173535e`
- To the P0 checkpoint (this branch's first commits): see `git log agentic-p0`
- Never force-push to `main`. Milestones land on `main` only after their
  exit gate passes and the user approves.

## 2026-11-17 — First real-data backtest: exp-technical-only-v1 (FAILED P0 gate, honestly)

- Driver: `run_real_backtest.py` (research-only, not imported by order path).
  Fetched Alpaca IEX history for 134 symbols (133 seed + SPY), cached to
  `.cache/backtest_data/` (git-ignored), window 2024-01-02..2026-11-13
  (721 trading days). Fixed two driver bugs along the way: tz-aware Alpaca
  timestamps vs tz-naive slicers, and SPY being excluded from the
  universe-only price panel used for baselines.
- Holdout recorded in `experiments/holdout_dates.json` (never change):
  train 2024-01-02..2026-08-17 (658 days), holdout 2026-08-18..2026-11-13
  (63 days). Full results: `experiments/results/exp-technical-only-v1.json`.
- RESULT — the technical signal has NO edge on this data. Train, 10bps:
  v4 (best) -25.9% return, Sharpe -0.74, max DD -32.5%, 1,057 trades;
  v1 -28.5%, Sharpe -0.67, 1,673 trades. Walk-forward median Sharpe
  ~-0.94, 0/4 positive folds. Baselines over the same window: SPY
  buy-and-hold +63.5%, equal-weight universe +48.0%. At 20bps costs it is
  much worse (v4 -51.4%, Sharpe -1.64, max DD -53.8%).
- Holdout (untouched), 10bps: all variants -4.3% to -6.7% (SPY -1.7%,
  equal-weight +1.7%). At 20bps: -8.5% to -11.2%.
- Reading: high turnover (1,000+ trades) + negative Sharpe in every fold
  means the composite is not a tradeable signal as-is — costs eat it and
  the signal itself underperforms even before costs. This is exactly what
  P0 is for: do NOT paper-trade this signal, do NOT add LLM sentiment on
  top of it yet (the LLM leg would be dressing up a losing base).
- Next per PROJECT_STATUS P0: fix the signal FIRST (diagnose why — e.g.
  entry timing vs 1-bar lag, rebalance churn, regime filter behaviour;
  v2 and v3 were identical, so the trend-quality filter never binds),
  then re-run as a NEW registered experiment. exp-technical-plus-llm-v1
  still unrun: it needs historical point-in-time 10-K/10-Q excerpts,
  which do not exist yet — scoring later filings would be lookahead.
- Limits (unchanged): IEX feed, RAW adjustment, CURRENT universe —
  not survivorship-free, not point-in-time with delistings. First-pass
  only, not P0 evidence on its own.

## Experiment log (Google Sheet)
- Human-readable log: "Stock-thesis experiment log"
  https://docs.google.com/spreadsheets/d/1bJdCrPm2licM-arLLdIck2zAq15gWfa6ZNjrk14h3G4/edit
  (Sheet1 = results by variant/window/cost, Holdout = frozen dates,
  Notes = limits + next steps). Source of truth stays the repo JSON
  (experiments/results/) + this file; add one row-set per future experiment.

## 2026-11-17 — Phase 0 diagnosis DONE (train only, holdout untouched)

- New metrics module `diagnostics.py` (gross vs net, per-trade
  expectancy/profit factor, Deflated Sharpe, alpha/beta, information
  ratio, t-stat, per-symbol attribution, regime splits, exposure) +
  `test_diagnostics.py` (8 tests). Full suite now 68/68.
- Driver `diagnose_phase0.py`; numbers in
  `experiments/diagnosis/phase0-metrics.json`, write-up in
  `experiments/diagnosis/phase0-diagnosis.md`, Sheet tab
  "Phase 0 diagnosis".
- HEADLINE: signal is gross-positive (+39.8% v1, Sharpe 0.76) but
  costs destroy it (net −28.4% at 10bps; $668.67 per $1,000 paid in
  costs). Median hold 1 day; expectancy −1.78 to −2.62 bps/trade.
  Deflated Sharpe 0.0 for all variants; alpha −9.4% to −11.9%/yr,
  beta ~0. Trend-quality filter binds on 0.12% of active days
  (v2==v3 by construction). 1-bar lag costs 7–24 gross pts
  (lookahead diagnostic only). Regime filter blocks v1's better days.
  Losses broad across symbols, not one name.
- Ranked fixes: (1) cut turnover — min hold / weekly rebalance;
  (2) strong_up only / higher bar; (3) raise tq threshold to ≥4.0
  or delete the filter; (4) regime as sizing dial; (5) hold longer
  to amortise lag; (6) execution fixes may not suffice — gross edge
  itself is weak (DSR 0.0), LLM leg may be needed after.
- Next: register exp-technical-v2 with fixes 1–3, run on train,
  then check the frozen holdout. Kill rule stands.

## 2026-11-18 — exp-technical-v2: fixes worked mechanically, signal still has no edge — GATE FAILED, variant dropped

- User approved building v2 2026-11-18. Registered in
  `experiments/registry.jsonl` BEFORE running (hypothesis, params,
  exit gate: train net10 > 0, holdout net10 > 0 and > SPY, train
  Deflated Sharpe ≥ 0.95 with n_trials=10, holdout net20 > 0).
- Design (fixes 1–3 only): strong_up signals only, trend-quality
  threshold raised to ≥ 4.0, weekly rebalancing (every 5 days) +
  5-day minimum holding period. Regime mask kept identical to
  v2_regime (unchanged); 1-bar lag kept; plain engine, no trailing
  stops (same as v1). New code: `min_hold_days` on BacktestConfig
  (`backtest.py`, enforced on held weights), `build_v2_signal` +
  `_v2_active_labels` (`research_runner.py`, threaded through
  `evaluate_variants`), driver `run_v2_backtest.py`, 7 new tests in
  `test_v2.py`. Full suite 75/75. Results:
  `experiments/results/exp-technical-v2.json`.
- TRAIN (658 days), 10bps: return −14.0%, Sharpe −0.16, max DD
  −49.8%, 364 trades (v1: 1,673), walk-forward median Sharpe −0.23,
  1/4 positive folds. At 20bps: −25.6%, Sharpe −0.31, 0/4 folds.
  Baselines: SPY +63.5%, equal-weight +48.0%.
- HOLDOUT (63 days), 10bps: return −3.4%, Sharpe −0.73, max DD
  −7.8%, 46 trades. At 20bps: −5.0%. Baselines: SPY −1.7%,
  equal-weight +1.7%.
- What the fixes DID do: costs fell $668.67 → $144.80 per $1,000
  (−78%), median hold 1 day → 5.0 days, expectancy −1.78..−2.62 →
  −0.54 bps/trade, profit factor 0.85–0.91 → 0.99, cost drag 68.2 →
  13.4 pts, avg turnover 0.73 → 0.22/day. Max gross exposure stayed
  1.0 — the min-hold rule never pushed leverage over 1.0.
- What they did NOT do: the gross edge vanished. v1 gross +39.8% →
  v2 gross −0.6% on train (−1.8% holdout). The mild_up signals were
  carrying essentially all of v1's gross return; dropping them
  removed the edge, not just the churn. Only 88 of 9,031 strong_up
  days (0.97%) fall below tq 4.0, so the threshold barely bites —
  the selectivity change is almost entirely strong-only. Train
  Deflated Sharpe 0.044, alpha +2.9%/yr (vs v1 −11.9%) but
  t-stat −0.01, 95% CI [−42%, +42%] — statistically nothing.
  Holdout alpha −12.4%/yr, DSR 0.0. Max drawdown got WORSE on train
  (−49.8% vs v1 −40.1% / v4 −32.5%): fewer, longer-held names
  concentrate single-name swings (AVGO −26.6% gross over 90 days;
  one winner, DD +36.3% in 20 days).
- GATE: FAIL on all four sub-gates (train net10 negative, holdout
  net10 negative and below SPY, DSR 0.044 < 0.95, holdout net20
  negative). Per the kill rule, exp-technical-v2 is DROPPED — not
  rescued by raising risk. This confirms Phase 0 fix-hypothesis #6:
  execution fixes do not suffice; the gross edge itself was weak.
- Consequence: the technical composite as built has no tradeable
  edge in either form (churny v1 or selective v2). The edge, if
  there is one, has to come from the LLM sentiment leg
  (exp-technical-plus-llm-v1) — which still needs the point-in-time
  10-K/10-Q dataset decision before it can run. No paper trading
  of either technical variant; no live money; ALLOW_LIVE stays 0.

## Done — 2026-11-20

- **Point-in-time EDGAR dataset built — `dataset-edgar-point-in-time-v1`
  COMPLETE and validated** (`data/edgar_excerpts/`, results in
  `experiments/results/dataset-edgar-point-in-time-v1.json`).
  **2,108 records, 133/133 tickers** (10-K 527, 10-Q 1,581),
  filing dates 2023-01-05..2026-11-12; train window 1,446 records,
  frozen holdout 130 records. Build cost $0 new cash (SEC EDGAR direct
  via edgartools 5.62.1). `build_edgar_dataset.py --validate` passes
  with 0 errors. Full test suite 95/95 (incl. 6 new MD&A-fallback tests).
- Build notes: a runtime restart mid-build wiped /tmp and the first
  parallel build's shards; the edgartools cache survived, so the rebuild
  from cache finished in ~55 min (4 parallel workers, fresh processes
  of ≤8 tickers each — long-lived edgartools processes degrade after
  ~15 tickers / ~250 requests). Worker dirs/logs now live under
  `~/workspace/trading-system/` (persistent), not /tmp.
- Gap-fill (w4) fixed everything the first pass missed: BlackRock's
  pre-2024 filings live under former CIK 1364742 (7 filings added, BLK
  9 → 16); a regex MD&A fallback recovered 30 records edgartools'
  section splitter misses (INTC 16, PNC 10 — its 10-Q MD&A is headed
  "Financial Review", USB 3, MCD 1) — missing MD&A is now 0, and the
  one both-sections-empty record (MCD 2023 10-K) is valid; UNP and LIN
  extraction failures retried successfully. Missing Risk Factors: 185
  (mostly 10-Qs where Item 1A is legitimately omitted when unchanged).
- Haiku sample validation (train window only, holdout unscored):
  5 excerpts scored, $0.018034 total (172,870 input / 1,495 output
  tokens) — AAPL +0.25, COF −0.40, GS −0.20, MS −0.10, SBUX +0.60,
  all with sensible rationales citing real filing numbers
  (`data/edgar_excerpts/haiku_validation.json`).
- **Ready for Phase 2**: `exp-technical-plus-llm-v1` (the registered
  LLM test) can now run against this dataset. NOT run yet — dataset
  build only, per the task. No paper trading; no live money.

## Done — 2026-11-20

- **Phase 2 RUN — `exp-technical-plus-llm-v1` COMPLETE. GATE VERDICT: FAIL.
  Variant DROPPED per the kill rule. No paper trading of this variant.**
  Results in `experiments/results/exp-technical-plus-llm-v1.json`;
  registry record `exp-technical-plus-llm-v1-results` (status `failed`).
  - Headline pair v4 vs v4+LLM, holdout 2026-08-18..2026-11-13:
    net 10bps base −4.33% vs LLM −4.71% (SG1 fail), net 20bps base
    −8.45% vs LLM −8.85% (SG2 fail), net 10bps LLM −4.71% < 0 (SG3
    fail). All three sub-gates failed.
  - Train v4+LLM improved markedly (−15.55% vs −25.86% base;
    gross +27.0% vs +12.9%, expectancy −1.43 vs −2.62 bps/trade),
    but the effect did NOT carry to the holdout (holdout gross −0.39%
    vs −0.03% base; expectancy −4.14 vs −3.81 bps/trade). The holdout
    sentiment was stale by construction (latest pre-holdout filing
    carried forward up to ~3 months) — the recorded limitation is the
    likely cause: the LLM edge needs fresh filings to manifest.
  - Supporting pairs (not gates) all improved slightly on the holdout:
    v1 −4.46% → −3.60% (+0.86pp), v2/v3 −6.69% → −5.71% (+0.98pp) at
    10bps; same direction at 20bps. All remain deeply negative.
    On train the LLM hurt v1/v2/v3 (−28.51% → −37.55%; −27.25% →
    −35.13%). The effect is inconsistent across variants and windows.
  - Diagnostics (10bps): Deflated Sharpe 0.0 everywhere (n_trials=18);
    holdout v4+LLM alpha vs SPY −17.5%/yr, beta 0.15, IR −0.62;
    train v4+LLM cost drag $408.00 per $1,000 (gross +27.0% still
    nets −15.55%). Baselines: train SPY +63.48%, EW +48.02%;
    holdout SPY −1.70%, EW +1.65%. Nothing here beats SPY.
  - Scoring: 1,166 in-scope filings (Haiku screen; 795 new, 171
    cached, 0 failed); Sonnet adjudicated the top 104 by relevance
    (Haiku conf ≥ 0.6, worst-case est $4.9968 within the $5.00
    budget). Only 58 of the 104 actually contribute (both confidences
    ≥ 0.6, agreement ≥ 0.7, same sign). LLM adjustment applied on
    4,294 of 71,608 active (symbol, day) cells (6.0%); contribution
    mean +0.477 (models lean positive: Haiku mean +0.267, Sonnet
    +0.304). Haiku–Sonnet mean agreement 0.918; 6 sign disagreements.
- **Spend: $8.888873 total, under the $10 hard cap** (ledger $8.870839
  + $0.018034 off-ledger validation). Haiku $3.300814, Sonnet
  $5.557628. **Sonnet sub-budget BREACHED by $0.5576** ($5.5576 vs
  $5.00): the chars/4 token estimate undercounts SEC filing text by
  ~36% (mean actual Sonnet input 25,998 tokens vs 19,026 estimated;
  ~2.9 chars/token, not 4). The $10 cap held; the gate verdict is
  unaffected. Future runs must use a ~2.9 chars/token estimate (or a
  real tokenizer count) for the Sonnet budget.
- **Run notes (process)**: the run was interrupted once by a runtime
  restart mid-Haiku (~371 filings scored); resumed from the per-role
  score files + ledger-based already-spent accounting with $0
  double-billing (cached re-reads). Two driver bugs found and fixed
  during the run: (1) cache hits were re-adding their original cost to
  the run total; (2) the Haiku/Sonnet passes shared one incremental
  scores file and resume expected the final wrapped structure — now
  per-role files (`...-scores-haiku.json`, `...-scores-sonnet.json`)
  with a `_load_scores()` helper. (3) `score_pass` read
  `input_tokens`/`output_tokens` but the provider returns
  `tokens_in`/`tokens_out`, so the printed token totals were 0 —
  fixed in code; the results JSON token counts were corrected
  post-run from the scores files (Haiku 31,467,471 in / 308,101 out;
  Sonnet 2,703,744 in / 15,014 out) with a correction note in the
  JSON. Also: the first registry amendment recording was wiped by the
  dataset build agent's post-push `git reset --hard`; the identical
  amendment was re-recorded and then committed (141a214) before the
  resumed run scored anything. Full test suite 112/112 passes.
- **Amendment recorded before scoring**
  (`exp-technical-plus-llm-v1-amendment-1`): Haiku 5.5 screen / Sonnet
  5.5 adjudicate replaces the registered Fable/ChatGPT leg (OpenAI
  adapter not built, $5 top-up never approved; Fable audit-only).
  Agreement is within one model family, not independent models —
  recorded as a caveat on the verdict. No Fable audit run. No
  holdout-window filing scored. No paper trading; no live money;
  ALLOW_LIVE stays 0.

## Done — 2026-11-21

- **Freshness test RUN — `exp-technical-plus-llm-freshness-v1` COMPLETE.
  GATE VERDICT: FAIL. Variant DROPPED per the kill rule. No paper
  trading of this variant.** User authorized the run Nov 21, 2026.
  Registered BEFORE scoring (registry entry + design doc
  `experiments/exp-technical-plus-llm-freshness-v1-design.md`); driver
  `run_freshness_backtest.py`; results in
  `experiments/results/exp-technical-plus-llm-freshness-v1.json`;
  registry record `exp-technical-plus-llm-freshness-v1-results`
  (status `failed`); Sheet rows A66:L101 (36 rows, read back verified).
  - Headline pair v4 vs v4+LLM-fresh, holdout 2026-08-18..2026-11-13:
    net 10bps base −4.33% vs fresh −4.14% (SG1 pass, +0.19pp), net
    20bps base −8.45% vs fresh −8.38% (SG2 pass, +0.07pp), net 10bps
    fresh −4.14% < 0 (SG3 fail). Freshness HELPED — fresh beats the
    stale variant by +0.57pp @10bps (+0.47pp @20bps; stale −4.71% /
    −8.85%) and turns holdout GROSS positive (+0.29% vs stale −0.39%
    and base −0.03%), the first gross-positive holdout for any LLM
    variant — but costs (−4.43pp drag) still sink it to −4.14% net.
    The technical base itself is −4.33% on the holdout; freshness
    closes part of the gap but does not create an edge.
  - Supporting pairs (not gates): v1 fresh −2.18% (best LLM holdout
    yet: +2.28pp vs base, +1.42pp vs stale); v2/v3 fresh −6.24%
    (WORSE than stale −5.71% by 0.53pp). The freshness effect is
    inconsistent across variants, same as Phase 2's LLM effect.
  - Diagnostics (10bps): Deflated Sharpe 0.0 everywhere (n_trials=26);
    holdout fresh Sharpe −0.99 (base −1.02, stale −1.11), alpha vs SPY
    −14.9%/yr (base −15.9%, stale −17.5%), beta 0.17, IR −0.51.
    Train fresh == stale exactly (−15.55%, asserted by the driver:
    union current series is identical to Phase 2's on train days).
    Baselines: holdout SPY −1.70%, EW +1.65%. Nothing beats SPY.
  - Scoring: 75 in-scope holdout filings (Haiku screen; 75 new, 0
    cached, 0 failed); Sonnet adjudicated the top 10 by holdout
    relevance (Haiku conf ≥ 0.6, 2.9-char/token worst-case est $0.7316
    within the $0.75 sub-budget). Fresh LLM adjustment applied on 320
    holdout cells vs stale's 126 (4,488 total vs 4,294 stale).
- **Spend: $0.779766 this run, under the $1.00 run budget** (Haiku
  $0.19098, Sonnet $0.588786; worst-case estimates $0.2232 / $0.7316
  held — no sub-budget breach this run, the 2.9 chars/token fix
  works). Cumulative Nov total $9.668639 (ledger), under the $10.00
  monthly cap; Anthropic balance remaining $2.10 ($11.77 − $9.668639).
  `llm_sentiment._estimate_tokens` fixed to ~2.9 chars/token in the
  same commit as the registration, per the Phase 2 lesson.
- **Reproducibility**: the driver rebuilds the stale panels from
  Phase 2's scores in the same run and asserts base + stale train and
  holdout returns match Phase 2's recorded numbers exactly before the
  gate is read — the check PASSED. Full test suite 117/117 (5 new
  offline tests in `test_freshness.py`, incl. the estimator test that
  pins the 2.9 rate and the subset test that reproduces the Phase 2
  undercount failure mode).
- **Consequence**: the LLM leg's staleness was real but is not the
  whole story. Fresh scores improve the holdout, but no variant —
  technical, stale-LLM, or fresh-LLM — is net positive on the frozen
  holdout, and Deflated Sharpe is 0.0 throughout. The signal has no
  tradeable edge in any tested form. Next steps, if any, need a new
  registered hypothesis (different signal, different universe, or
  different cost structure) — not another rescoring of the same
  filings. No paper trading; no live money; ALLOW_LIVE stays 0.

## Done — 2026-11-22

- **Calibration sprint RUN — `exp-llm-long-horizon-v2` COMPLETE.
  GATE VERDICT: PASS — all 3 sub-gates pass. First net-positive
  holdout in the project.** User authorized running the repo's code
  Nov 22, 2026 ~00:46 EST ("Yes, run the repo code"), priority
  PATTERN RECOGNITION FIRST. Registered BEFORE scoring (registry
  entry + design doc
  `experiments/exp-llm-long-horizon-v2-design.md`); driver
  `run_llm_long_horizon_v2.py`; results in
  `experiments/results/exp-llm-long-horizon-v2.json`; registry record
  `exp-llm-long-horizon-v2-results` (status `passed`); Sheet rows
  A102:L107 (6 rows, read back verified).
  - Pattern recognition (train only, $0): the window is mean-reverting,
    not trending — momentum features are anti-predictive at 10-60d
    (composite IC -0.030 @60d, t -4.88); high realized vol is the
    strongest technical predictor (rvol_20 IC +0.083 @60d, Q-spread
    +5.59pp) and v4's risk filter excludes exactly those names; the
    Haiku score predicts at 20-126d (IC +0.060/+0.063), matching its
    3-12mo prompt, while the engine's 1-day holding wasted it;
    textual deltas predict at $0 (tone improvement IC +0.094 @20d,
    filing similarity +0.098 @20d, length growth -0.108 @60d).
  - Calibration: C2 LLM long-horizon (top-5 by score, rebalance 5,
    min hold 10) train net10 +153.83%, WF 1.92, 3/4 folds — but
    Fable 5.2 audit ($0.156336, 3 calls) found the result is driven
    by the tie-break: ~23 symbols tie at the 5th-place score on
    131/132 rebalance days, and train results run +53% to +182%
    across defensible tie-break rules. Verdict: "redesign first."
    Redesign (this experiment): hold EVERY name with score >= the
    day's 5th-highest positive score, equal weight — no tie-break.
    Train net10 +57.77% (gross +59.50%, net20 +56.06%), WF median
    Sharpe 0.604, 4/4 folds positive, 120 trades, turnover
    0.017/day. The pattern survives tie-break removal in diversified
    form (mean 25.7 names; holdout mean 37.4).
  - Headline, holdout 2026-08-18..2026-11-13: gross +2.53%, net
    10bps +2.31% (SG1 pass, +6.64pp vs v4 base -4.33%), net 20bps
    +2.10% (SG2 pass, +10.55pp vs base -8.45%), net 10bps +2.31% > 0
    (SG3 pass). Sharpe 0.661 @10bps, max DD -4.76%, hit rate 50.8%,
    43 trades, turnover 0.033/day, alpha vs SPY +9.7%/yr, beta -0.11.
  - **Honest limits on the PASS:** Deflated Sharpe 0.731 @10bps
    (n_trials=75) is BELOW the 0.95 significance threshold — the
    gate passes but the result is not proven once 75 trials are
    accounted for. LLM knowledge-cutoff contamination: Haiku 5.5 was
    run Nov 2026 and may know outcomes of the filings it scored;
    the gate cannot remove it. Holdout is 63 days; universe is not
    survivorship-free. No paper trading of this variant without a
    further decision; ALLOW_LIVE stays 0.
  - Verification done along the way: machinery reproduces
    exp-technical-v2 train net10 -14.01% (recorded -14.0%) exactly;
    MU entry verified point-in-time clean (10-Q filed 2025-12-18,
    Haiku +0.85, entry 2025-12-23, raw +251.71%); beta -0.10 vs SPY
    verified two ways; C6 textual-delta z-score leakage caught and
    corrected (full-sample z-scoring inflated +137.79% to a
    point-in-time +48.97%). Runner-ups recorded for future registered
    experiments, NOT evaluated on the holdout: C6-rank textual delta
    (+48.97% train net10, WF 1.87, 3/4), C1c reversion+RSI (+64.06%,
    WF 1.18, 3/4).
- **Spend: $0.00 new scoring this run** (all scores reused: Phase 2
  Haiku 1,166 + freshness Haiku 75). Fable 5.2 audit $0.156336.
  Cumulative Nov total $9.824975 (ledger $9.806941 + off-ledger
  $0.018034), under the $10.00 monthly cap; Anthropic balance
  remaining ~$1.95 ($11.77 − $9.824975); monthly cap headroom $0.175.
  The user's +$5 Anthropic top-up is UNVERIFIED (no balance
  endpoint). OpenAI / GPT-6.1 Sol leg: no connector exists, adapter
  not built — pending, not run.
- **Reproducibility**: the confirmation driver asserts the union
  current-filing series equals the stale series on train days and
  that the train reproduction matches the redesign's +57.77% net10
  within 0.2pp before the gate is read — both checks PASSED. Full
  test suite 117/117 passed.

- **Repo-derived hypotheses RUN (native only) + `exp-llm-long-horizon-v3`
  COMPLETE. GATE VERDICT: PASS — all 3 sub-gates pass, and v3 beats
  v2 on the holdout.** Parent follow-up Nov 22, 2026: repo assessment
  (read-only) ranked TradingAgents / ai-hedge-fund as study-for-ideas,
  daily_stock_analysis as mine-its-catalog, OpenBB data-layer only,
  Alpaca MCP adopt-narrowly-later, tradingview-mcp + FinceptTerminal
  skip. User guardrail, effective immediately: do NOT clone, install,
  or run any code from the 7 shared repos — every idea below was
  implemented natively in stock-thesis code only (`test_repo_hypotheses.py`,
  results in `experiments/results/sprint-repo-hypotheses.json`).
  - H1 Haiku bull/bear debate: BLOCKED on funding, not tested. Debate
    = 3 Haiku calls/filing, ~$0.009908/filing (3.5x the measured
    $0.002831 single-pass cost); n=100 costs ~$0.99 vs $0.175 monthly
    headroom; at most ~17 filings fit. Needs the +$5 Anthropic top-up
    verified (still UNVERIFIED). No calls were made.
  - H2a LLM as veto on the technical panel: WEAK (calibration C3,
    cited): train net10 +9.10%, WF -0.28, 1/4 folds vs v4 long-hold
    control +7.02%. Not registered.
  - H2b Technical veto on the passing v2 design: STRONG on train.
    v2 + composite > 0 veto: train gross +110.20%, net10 +85.48%,
    net20 +63.64%, WF 0.767 @10bps, 3/4 folds @10bps, 444 trades,
    turnover 0.190/day (v2: +57.77% net10, WF 0.604, 4/4, 120 trades,
    0.017/day). The sma_50 veto was tested and NOT selected (+22.04%,
    worse than v2). Registered as `exp-llm-long-horizon-v3` BEFORE
    scoring (registry entry + design doc
    `experiments/exp-llm-long-horizon-v3-design.md`); driver
    `run_llm_long_horizon_v3.py`; results in
    `experiments/results/exp-llm-long-horizon-v3.json`; registry
    record `exp-llm-long-horizon-v3-results` (status `passed`);
    Sheet rows A108:L113 (6 rows, read back verified).
  - H3 PEAD + MA alignment / pullback: ALL NULL on train. PEAD proxy
    (filing-date abnormal return, n=1,446): IC +0.0078/+0.0077/+0.0035
    @5/10/20d — no drift, no reversal. MA alignment: IC -0.0162/
    -0.0103/-0.0028 @5/10/20d, Q-spread -0.02pp @20d — slightly
    negative (mean-reversion regime) but too weak to use. Pullback:
    -0.33pp/-0.48pp/-0.62pp vs the rest @5/10/20d — pullbacks do
    WORSE. The pre-set bar (|IC| >= 0.03 @20d or 20d Q-spread >= 1%)
    was NOT cleared, so no alignment backtest was run. All three
    patterns are dropped in this window.
  - Headline v3, holdout 2026-08-18..2026-11-13: gross +6.07%, net
    10bps +4.74% (SG1 pass, +9.07pp vs v4 base -4.33%), net 20bps
    +3.44% (SG2 pass, +11.89pp vs base -8.45%), net 10bps +4.74% > 0
    (SG3 pass). vs v2: net10 +2.43pp better, net20 +1.34pp better.
    Sharpe 0.91 @10bps, max DD -9.52%, hit rate 50.8%, 43 trades,
    turnover 0.033/day, selection mean 8.2 names (min 0 — some days
    no name passes both filters), alpha vs SPY +19.0%/yr, beta -0.41.
  - **Honest limits on the PASS:** this is the SECOND holdout
    evaluation on the same frozen window — NOT independent evidence
    vs v2's pass; the family-wise false-positive risk grows with
    each holdout look. Deflated Sharpe 0.931 @10bps (n_trials=81) is
    still just below the 0.95 threshold (0.966 at 0bps). The veto's
    edge depends on turnover (0.190/day vs v2's 0.017/day); at 20bps
    the train advantage over v2 is only +7.58pp and only 2/4 WF folds
    are positive. LLM knowledge-cutoff contamination (same as v2).
    No paper trading of this variant without a further decision;
    ALLOW_LIVE stays 0.
  - **Spend: $0.00 new scoring this run** (all scores reused).
    Cumulative Nov total $9.824975, balance ~$1.95, monthly cap
    headroom $0.175. The +$5 Anthropic top-up is UNVERIFIED. OpenAI /
    GPT-6.1 Sol leg: no connector exists, adapter not built — pending.
  - **Reproducibility**: the confirmation driver asserts the union
    current-filing series equals the stale series on train days and
    that the train reproduction matches H2b's +85.48% net10 within
    0.2pp before the gate is read — both checks PASSED. Full test
    suite 117/117 passed.

## Done — 2026-11-22 — Sprint round 2 (calibration + GPT leg)

**Context:** round 1 closed with two gate passes on the frozen holdout
(2026-08-18..2026-11-13): v2 net +2.31% @10bps, v3 net +4.74% @10bps,
but Deflated Sharpe below 0.95 in both (0.731/0.931, n_trials 75/81).
Every new holdout look raises family-wise false-positive risk — n_trials
is tracked and DSR reported for everything below. Design doc:
`experiments/exp-llm-long-horizon-r2-design.md`. All hypotheses were
registered in `experiments/registry.jsonl` BEFORE scoring. $0 tests
(H2–H7) first, then H1 debate, then the GPT leg. No paper trading;
ALLOW_LIVE stays 0.

**Funding (verified Nov 22):** user added $5 to Anthropic AND $5 to
OpenAI. November Anthropic budget is now $15 total ($11.77 original +
$5 top-up); the $1/run cap is kept. Anthropic has NO balance endpoint —
verified via the spend ledger and successful calls, not a balance check.
OpenAI key entered via Secure Vault ~02:41 EST and VERIFIED live
~02:55 EST (GET /v1/models 200, 99 models incl. `gpt-6.1-sol`;
smoke chat 200, 73 tokens). Credit-grants endpoint is 403 for secret
keys (browser session key only), so the $5 balance is not directly
readable — a successful chat call is the practical proof credits exist.
Connector: `~/workspace/custom-connectors/custom.openai/` (helper
`bin/openai_api.py`, sends `max_completion_tokens` because gpt-6.1-sol
rejects `max_tokens` with a 400).

### Calibration (H2–H7, train only, $0) — `r2_calibrate.py`, `r2_panels.py`
Anchors reproduced exactly: v2 train net10 +57.77%, v3 +85.48%.
n_trials 81 → 123 (42 new trials: 14 designs × 3 costs; H6 no backtest
= 0 trials). Results: `experiments/results/sprint-r2-calibration.json`.
- **H2a banding** (bar: within 10pp of v3 +85.48% AND turnover < 0.10/day
  AND WF ≥ 3/4): v3-buf30 +67.18% (WF 4/4, turn 0.006) DROP;
  v3-buf50 +67.76% (4/4, 0.007) DROP; v2-buf30 +70.31% (4/4, 0.005)
  DROP; v2-buf50 +71.54% (4/4, 0.006) DROP. Turnover crushed
  (0.005–0.007/day) but 14–18pp below v3. Note: banding-v2 BEAT its own
  base (+70.31% vs +57.77%) — the symmetric "within 10pp of v3" bar
  excluded an outperforming design; flagged for a separately-registered
  follow-up with a one-sided bar, NOT a bar change now.
- **H2b cohorts**: v3-h10 +55.35% (WF 3/4, turn 0.120 — also fails
  turnover) DROP; v3-h20 +44.96% (4/4, 0.066) DROP; v2-h10 +52.52%
  (4/4, 0.018) DROP under the corrected v3 bar. (Bar correction made
  before the re-run: the brief's H2 bar is vs v3 for ALL H2 designs,
  not vs each design's own base — the first run wrongly confirmed
  cohort-v2-h10 under the per-base bar; corrected and recorded.)
- **H3 Lazy-Prices veto** (bar: beats base by ≥ 2pp AND WF ≥ 3/4):
  veto-v3 **+89.52% (WF 3/4, turn 0.191) → CONFIRM** (+4.04pp vs base);
  veto-v2 +52.94% (4/4, 0.018) DROP. Diagnostic: Item 1A similarity
  IC @20d **−0.0177 (t −4.78, n 637 days)** — changers predict HIGHER
  returns, contradicting the veto's premise; mean changer share/day
  0.085.
- **H4 decoupled mixture** (bar: train net10 > v2 +57.77% AND WF ≥ 3/4):
  +49.80%, WF 2/4, turn 0.092 → DROP.
- **H5 cross-family ensemble** (native numpy Ridge closed-form +
  native numpy GBDT, binned depth-3, 100 rounds; NO sklearn/scipy —
  see incident below): BOTH veto and no-veto **+54.98%, WF 3/4,
  turn 0.166** → DROP (below v2's +57.77%). Veto and no-veto identical —
  the disagreement veto did not bind (no selected name was in the top
  disagreement quintile). Fit: 84,854 rows, 67,431 walk-forward
  predictions, 20d horizon.
- **H6 volume shock + intraday/overnight**: IC gate NOT cleared by any
  feature (|IC| < 0.03 @20d) → dropped at IC stage, no backtest.
  ICs @20d: vol_pct 0.0001 (t 0.02), vol_ratio 0.0005 (t 0.09),
  shock_flag 0.0047 (t 1.11), intraday_20d 0.015 (t 2.03, best),
  overnight_20d −0.0008 (t −0.1).
- **H7 runner-ups** (re-verified exactly in R2): C6 textual delta
  +48.97% (WF 3/4, turn 0.062); C1c reversion+RSI +64.06% (WF 3/4,
  turn 0.117). Pick by highest train net10: **C1c → CONFIRM**.

### Holdout confirmations — `r2_confirm.py` — BOTH PASS
- **h3-lazy-veto-v3: PASS.** Holdout net10 **+4.25%**, net20 +2.97%,
  gross +5.55%; Sharpe 0.788 @10bps, maxDD −10.37%, hit 52.4%,
  54 trades, turnover 0.198/day, DSR **0.857** (n_trials 126, below
  0.95), alpha vs SPY +17.1%/yr, beta −0.42. Slightly below v3's
  +4.74% on holdout but passes all three sub-gates.
- **h7-c1c-reversion-rsi: PASS, decisively.** Holdout net10 **+42.54%**,
  net20 +41.09%, gross +44.00%; Sharpe **9.22** @10bps, maxDD −7.38%,
  hit 60.3%, 31 trades, turnover 0.162/day, DSR **1.0** (n_trials
  129), alpha vs SPY **+148.3%/yr**, beta −0.31. SPY holdout return
  was −1.7%. Independently re-verified (run_backtest reproduced
  exactly 0.4254). Daily returns max +5.95% / min −4.15%; 9 of 63 days
  beyond ±3%; 38 positive days vs 23 negative. 21 names held;
  contributions spread across many names (top AMAT +6.75pp, CRWD
  +6.20pp, INTC +4.99pp of +44% gross) — no single-name artifact;
  gains came from dip-rebound timing (names' buy-and-hold returns
  were mostly negative, e.g. INTC −38%, CAT −29%, AMAT −28%, while
  their timed contributions were positive).
  **Honest caveat:** 63-day window, 5 positions, mean-reversion
  returns concentrate in volatile regimes; holdout Sharpe (9.22) far
  above train WF Sharpe (1.178) — short-window/regime effect, not
  proof of a tradeable edge.
- Sheet logging: **48 rows appended and READ BACK VERIFIED at
  Sheet1!A114:L161** (42 train rows + 6 holdout rows; total sheet now
  161 rows incl. header). Registry: results entries appended for both
  confirmed designs (status passed).

### H1 Haiku bull/bear debate — `r2_debate.py` — DROP
106 systematic sample → trimmed to 100 filings (worst case $0.9632,
under the $0.98 target; run cap $1.00). 297 new calls, 0 cached,
1 failed (WELL filing — truncated JSON reply, rationale ran past 1000
output tokens). Spend **$0.8036** new. IC @20d: debate **−0.0756**
(n 86) vs single-pass **−0.0246** → delta **−0.051** (debate worse).
IC @60d: debate **−0.0666** (n 85) vs single-pass **−0.1097** →
delta **+0.0431** (debate better). Needs ≥ +0.02 at BOTH horizons →
**DROP** (3x scoring cost not justified). Note: both pooled ICs are
negative, unlike round 1's per-day cross-sectional IC (+0.060 @20d) —
different estimators; the pooled filing-level IC is confounded by time
effects, so the verdict rests on the debate-vs-single comparison on the
same estimator. Files:
`experiments/results/exp-r2-h1-debate-scores.json`,
`experiments/results/exp-r2-h1-debate.json`.

### GPT leg (gpt-6.1-sol second opinion) — `gpt_sentiment.py`, `r2_gpt.py` — COMPLETE, diagnostic only
Scope: Phase-2 Sonnet adjudication subset (104 train filings, rank
order) ONLY. Pre-budget sized to **87 filings (17 longest trimmed)**:
worst-case $4.3651 vs effective cap $4.43 (run $4.50, monthly headroom
$4.43). Actual: 68 new calls + 19 cached, 0 failed; new spend
**$2.1271**; tokens in 1,038,254, out 5,056. Probe (first live filing):
100,160 chars → 21,833 prompt tokens = **4.59 chars/token** (OpenAI
tokenization is denser than the 2.9 chars/token Anthropic estimate, so
the worst-case budgeting was conservative as intended). Results:
`experiments/results/exp-r2-gpt-second-opinion.json` (+ scores file).
- Agreement: Haiku vs GPT mean agreement 0.9387, mean |diff| 0.1225,
  Pearson 0.9039, sign agreement 98.8% (n=84). Sonnet vs GPT: 0.9294,
  0.1412, 0.9238, 95.2%. Cross-family agreement is very high — the
  models largely agree.
- IC @20d: GPT **−0.0238** (t −0.22) vs Haiku **+0.2028** (t 1.87) on
  the same 84 filings — GPT much worse at 20d on this subset. Note
  Haiku's pooled IC here (+0.203) is far above its debate-subsample
  pooled IC (−0.025): the adjudication subset is near-threshold,
  decision-relevant filings, a different subsample.
- IC @60d: GPT −0.1284 (t −1.17) vs Haiku −0.1408 (t −1.29) — both
  negative, GPT marginally better (+0.012, below any 0.02 bar).
- Sign-disagreement split: only 5 filings where Haiku/Sonnet disagree
  in sign; GPT sides with Sonnet 1, Haiku 4.
- No portfolio gate, no Sheet rows (diagnostic IC/agreement only).
  GPT does not add predictive signal on this subset; its main value
  would be disagreement-based vetoes, but disagreement is rare
  (agreement ~94%) so a veto would rarely bind.
- **Service restart incident:** the first GPT leg launch was killed by
  a service restart mid-run (19 calls made and cached, $0.574748
  spent, no results files). Recovery before the re-run: registration
  made idempotent; budget now the effective cap = min(run $4.50,
  monthly headroom); scores saved after EVERY filing (was every 25);
  fixed a resume bug where the results entry referenced the never-built
  `entry` dict. Re-run resumed from the 19 cached calls ($0) and
  scored the remainder.

### Spend (November ledgers, source of truth)
- Anthropic: **$10.614197 / $15** (was $9.824975 before round 2;
  +$0.8036 debate; the $0.0037 gap vs the debate's $0.803578 is a Haiku
  test call the parent agent ran to verify the top-up). Headroom $4.39.
- OpenAI: **$2.701816 / $5.00** ($0.574748 before the re-run +
  $2.127068 new). Headroom $2.30. Pricing used by the adapter:
  (2.0, 10.0) $/MTok — NOT verified from a price list; token counts
  are ground truth.

### Incidents and fixes (round 2)
- **H5 crashes (2):** first — `ensemble_panels` treated walk-forward
  masks as Series (`.values`) when they are numpy arrays; second —
  the fix used `.to_numpy()` on an already-ndarray comparison result.
  Fixed with `np.asarray(...)`. Incremental JSON persistence added
  after every design so a crash cannot lose completed sections (the
  first crash lost all H2–H4 results; reproduced identically on re-runs).
- **Sheet append silent failure:** the Sheets CLI `--json-values`
  parser accepts STRINGS ONLY — any number or null makes it reject the
  whole payload ("not valid JSON; expected an array or array-of-arrays")
  and send an EMPTY values array while still exiting 0. The confirm
  driver's first append "succeeded" (rc 0) but wrote nothing (verified:
  sheet still 113 rows, 0 R2 rows). Fixed by stringifying all values;
  the retry appended 48 rows, verified by read-back (161 rows total).
  `r2_confirm.py` was patched the same way (stringify + verify row
  count after appending; raises if the count does not grow).
- **sklearn incident (STANDING DECISION):** a `pip install scikit-learn`
  into the repo venv completed successfully (scikit-learn 1.9.1 +
  scipy 1.18.1 now in .venv), but the tool result failed an
  execution-risk check and the system notice forbids running /
  installing / importing / loading its content. DECISION: do NOT import
  sklearn or scipy in any repo code. H5 uses a native numpy Ridge
  (closed-form) and a native numpy gradient-boosted-tree implementation
  (binned, depth-3, 100 rounds, vectorized). Leave the packages
  installed but unused; flag this in the final report to the parent.

### Round-2 files (all under ~/workspace/stock-thesis/)
- `r2_panels.py` — shared point-in-time panel builders (H2–H7) +
  native Ridge/GBDT + cohort helpers + `build_ensemble_xy`.
- `r2_calibrate.py` — train-only $0 calibration (H2–H7); writes
  `experiments/results/sprint-r2-calibration.json`; persists JSON
  after every design.
- `r2_confirm.py` — one holdout confirmation per cleared design;
  writes `exp-r2-<design>-confirmation.json`; Sheet logging
  (stringified values + row-count verification).
- `r2_debate.py` — H1 debate (bull/bear/adjudicate prompts,
  systematic n=100 sample, exact pre-budget, pooled rank IC).
- `gpt_sentiment.py` — GPT-6.1 Sol adapter (GPTProvider).
- `r2_gpt.py` — GPT leg driver (idempotent registration,
  effective-cap budgeting, per-filing saves).
- `test_r2.py` — 16 unit tests (12 R2 panel/llm_sentiment + 4 GPT).
- `llm_sentiment.py` — extended `AnthropicProvider.score()` with
  `system_prompt` / `cache_tag` (debate roles), default behaviour
  unchanged.
- `experiments/exp-llm-long-horizon-r2-design.md` — R2 design doc
  (H1–H7 + GPT leg, pre-registered bars).
- Registry entries appended: 7 for H2–H7, H1 debate (2), H3/H7
  confirmation results (2), GPT leg (2). The debate and GPT leg are
  logged in the registry + results files + PROGRESS.md but have no
  Sheet rows — there are no portfolio returns to log (diagnostic
  IC/agreement only).

### Future-data item (NOT testable — do not acquire data without asking)
Earnings-call hypotheses (PEAD.txt blend 5.2 bps/day over days 1–32,
bleak tone changes, Q&A evasion/on-topic alignment) need call
transcripts; the dataset has filings only.

**Round-2 verdict: TWO more gate passes (H3 lazy-veto-v3 +4.25%,
H7 C1c +42.54%), one DROP (H1 debate), six $0 designs dropped in
calibration (H2a banding, H2b cohorts, H4 mixture, H5 ensemble, H6
shock, H7 C6 textual delta), GPT leg complete (diagnostic: high
agreement, no predictive edge). Total passing designs on the frozen holdout now: v2,
v3, H3-lazy-veto-v3, H7-C1c — four looks at the same 63-day window,
n_trials 129; DSR: v2 0.731, v3 0.931, H3 0.857, C1c 1.0. NO paper
trading of any variant without a further user decision; ALLOW_LIVE
stays 0. Full test suite 133/133 passed.**

## Done — 2026-11-24 — Fresh-validation Step 0 (partial, through Nov 24)

User authorized the fresh-validation run Nov 24. Step 0 only: dataset
refresh + Haiku scoring. **No gate was read and no design backtest was
run** — the window has 7/30 trading days and 6/40 filings so far.

- `build_edgar_dataset_v2.py` — dataset-edgar-point-in-time-v2
  extension (2026-11-13..2026-11-24): 6 filings, 6 tickers
  (CSCO, DIS 10-K 11-17; APD 10-K, PANW 11-19; HD 11-20; CRWD 11-23),
  2x 10-K + 4x 10-Q, 0 failures, 0 missing sections. Same universe,
  same trims, same point-in-time discipline, amendments excluded;
  v1 dataset untouched. NVDA's Q3 10-Q had not been filed as of Nov 24
  (verified) — the January run re-fetches the full window (resumable)
  and picks up late filings.
- `score_fresh_v2.py` — 6/6 scored Haiku 5.5, prompt
  `llm-sentiment-v2`, same JSON contract as Phase 2, Haiku-only.
  Scores: CSCO +0.45, DIS +0.40, APD +0.45, PANW +0.10, HD +0.15,
  CRWD +0.35. Spend $0.021446 (203,056 in / 2,280 out tokens); run cap
  $1.00, November ledger $10.691653/$15 (headroom $4.31).
- `validate_fresh_v2.py` — VALIDATION PASSED: dataset validate ok,
  union series == v1 series on all 749 pre-Nov-13 business days
  (0 diff cells), 0 scores dated before filing date, 0 accessions
  overlapping v1.
- Window end **FIXED 2026-12-31** in
  `experiments/exp-fresh-validation-v1-step0.json` before any gate was
  read. Minimums NOT met (7/30 trading days, 6/40 filings).
- Runbook for the January completion run:
  `experiments/exp-fresh-validation-v1-runbook-jan2027.md` (refresh
  through Dec 31, score remaining filings — December budget must be
  confirmed first — check minimums, recompute v4 base, run v2/v3/H3/H7
  frozen, SG1–SG4 + H7 audit rule, DSR from n_trials 129).
- Sheet 199 → 200 rows (1 Step 0 summary row). Registry entry
  appended. ALLOW_LIVE stays 0; no paper trading.

## Done — 2026-11-25 — Daily run: B1/B4/B9 small fixes (user-approved)

Only B1 (daily run), B4 (filing refresh), B9 (missed-run alert).
B2 (porting the four passing designs — gated on the January
fresh-validation gate), B3 (exact-once), B5–B12 untouched.

- `scripts/run_daily.py` — the daily wrapper. Order: (0) safety
  preflight (`deploy_check.py` + explicit ALLOW_LIVE=0 read from
  .env; exit 2, nothing else runs); (1) EDGAR v2 refresh
  (`--workers 4`) + `--validate`; (2) `score_fresh_v2.py` (Haiku
  only, resumes from the scores file, never re-scores; run cap $1,
  monthly cap $15) + `validate_fresh_v2.py` as a WARNING-only check
  (one unscored filing must not kill the daily decision);
  (3) `main.py --dry-run --mode regular` — `--mode regular` is
  deliberate: at 16:15 ET the market is closed, so `--mode auto`
  would route to the disabled after-hours engine and no regular
  decision would run; dry-run never submits an order;
  (4) decision-log check: a log for today's UTC date must exist in
  `.cache/decision_logs/` with mtime after the run started, and its
  status + skip summary are reported (a "valid quote unavailable"
  count > 0 is surfaced as a warning). Exit 0 ok / 1 step failed /
  2 safety. Every step has a timeout (deploy_check 60s, refresh
  30 min, validate 5 min, scoring 10 min, decision 60 min) so a hung
  step is killed and fails loudly instead of blocking forever.
  Every run writes a timestamped log to `.cache/daily_runs/`,
  appends one outcome line to `./alerts.log`, and appends a JSON
  record to `.cache/daily_runs/runs.jsonl`. No cron is created by
  this script — the parent creates the scheduled job after
  verifying the dry run. Cron command (cwd must be the repo root):
  `cd /home/hatch/workspace/stock-thesis && /home/hatch/workspace/stock-thesis/.venv/bin/python scripts/run_daily.py`
  (suggested: weekdays 16:15 ET).
- `build_edgar_dataset_v2.py` — V2_WINDOW_END is now 2026-12-31 in
  code (the design's fixed end; runbook Step 1 updated — the
  January completion run is now just a final refresh + validate).
  New `--workers N` / `--chunk-size` (default 12, under the ~15
  ticker edgartools degradation limit) / `--out-dir` (worker mode):
  fresh subprocess per chunk writes to its own temp dir; the parent
  merges shards (dedup by accession) and writes the manifest once;
  any worker failure aborts WITHOUT merging. Verified 2026-11-25:
  12 chunks, 4 workers, 1m20s, 1 new filing (LOW 10-Q filed
  2026-11-25), 7 records / 7 tickers total, 0 failures, 0
  duplicates; `--validate` passes; union check passes (0 diff
  cells on 749 pre-Nov-13 days).
- `score_fresh_v2.py` — LOW 10-Q scored the same day it was filed:
  +0.05, $0.000944, 1 new / 0 failed; 7/7 scored. November ledger
  $10.692597/$15 (headroom $4.31). December budget confirmed $15.
- `scripts/test_run_daily.py` — 11 tests, all pass: decision-log
  check (missing/empty/yesterday-only/stale/corrupt/fresh), step
  exit-code propagation, step timeout kills a hung step (rc -2),
  finish writes ledger + alert, ALLOW_LIVE read, v2 merge dedup.
- Telegram: NOT configured — no NOTIFIER_TOKEN / NOTIFIER_CHAT_ID
  in .env (verified by name only; no credentials invented). The
  alert path is the wrapper's non-zero exit + alerts.log + run
  logs. `guardian.health_report()` still has no timer caller (it
  needs a live Guardian instance; the daily decision log is the
  liveness signal instead).
- First full wrapper run COMPLETED 2026-11-25 23:50:53 UTC
  (42m20s total, exit 0, DAILY_RUN OK): preflight, refresh,
  validate, scoring, and fresh validation all passed; the decision
  step took ~40 min and produced
  `.cache/decision_logs/2026-11-25_regime_blocked_20261125T235052Z.json`
  (status regime_blocked, reason "benchmark data unavailable",
  selected 0, orders 0 — safe, no trading). The slowness was the
  alpaca-py SDK retrying a flaky paper trading API: the run log
  shows `[paper] equity fetch failed` and `[paper] clock fetch
  failed` with `Max retries exceeded ... ProxyError('Unable to
  connect to proxy', RemoteDisconnected(...))` before the calls
  finally gave up (direct probes the same evening: authenticated
  paper-api calls time out even at 30s, unauthenticated calls
  return 401 instantly, data API answers in ~1s). The hang was in
  `guardian.can_trade()` → `broker.paper.equity()` before any bar
  fetch. The decision-step timeout was raised 30 → 60 min
  afterwards, because a 30-min cap would have killed this
  slow-but-legitimate run; the real fix (a timeout on the
  account calls / a more reliable data path) is B5 territory, out
  of scope here. Follow-up worth noting: the regime check fails
  closed on one failed SPY benchmark fetch (no retry), so a flaky
  data day yields regime_blocked instead of a decision — safe, but
  no signal that day. Run recorded in `.cache/daily_runs/runs.jsonl`
  and `./alerts.log`. No cron exists yet — the parent creates it
  after verifying this dry run. Committed + pushed on agentic-p0
  (see git log).

## 2026-11-25 — Library rule corrected; regime benchmark diagnosis + stale-window fix

- **Library rule CORRECTED (user, Nov 25): dependency-free was never a
  requirement.** The Nov 25 "do NOT import sklearn or scipy in any repo
  code" standing decision was wrong and is withdrawn. Rule now: use
  maintained libraries when they improve correctness, make experiments
  easier to reproduce, or help understand how the strategy behaves.
  Start with the tools already in the project (pandas/numpy/alpaca-py).
  When adding a library, state what problem it solves and how the
  improvement will be verified. sklearn/scipy were removed Nov 25 only
  because nothing imported them; they may be re-added on that bar, as
  may PyTorch. The ML ranker design stays native numpy Ridge/GBDT
  (frozen design choice, already built/verified in H5) — what keeps a
  neural net out for now is the data (1,446 filings), not the
  dependency list. For statistical work: train on earlier data,
  evaluate on later data, compare against a simple baseline after
  trading costs, document assumptions and results. Corrected in
  `experiments/exp-ml-ranker-v1-design.md` and the January runbook
  preconditions.
- **Regime benchmark diagnosis (Nov 25 dry run: regime_blocked,
  "benchmark data unavailable").** Cause identified as an **API error**,
  not missing data or a calculation bug: the SPY bar cache (written
  Nov 16) had expired under the 18h TTL, so a fresh fetch was required,
  and during the run the egress proxy was dropping connections
  (ProxyError/RemoteDisconnected on paper-api). The fetch failure was
  invisible (logged at DEBUG only) and `market_regime` correctly
  failed closed — no orders, decision log written.
- **Stale-window bug found while diagnosing (worse than the block).**
  Alpaca's bars API truncates `limit` from the START of the requested
  window, so a "successful" fetch with limit=320 returned SPY bars
  ending 2026-06-02 on BOTH the SDK and REST paths (reproduced live
  Nov 25: 320 rows, 2025-02-24..2026-06-02). Had the Nov 25 fetch
  succeeded, the regime check would have evaluated June data as if
  current. The Nov 16 "verified 275 bars for SPY" check only counted
  rows, never the date range. Fix: request wide (limit=1000, span holds
  at most ~440 trading days) and take the tail in code; reject any
  frame whose latest bar is older than `cfg.run.max_bar_age_days`
  (7 days, covers holiday weekends) in `_daily_bars` (incl. cached
  frames) and, as defense in depth, in `market_regime` (distinct reason
  "benchmark data stale"). Live verification Nov 25 after the fix:
  `fetch_symbol_frame(SPY)` → 320 rows ending 2026-11-25; REST →
  443 rows ending 2026-11-25. Regression tests:
  `test_regime_benchmark.py`, 7/7 passing; full suite 151/151.
  Also fixed the test that encoded the old behavior
  (`test_universe_filters_by_liquidity` used 2024 bars) and removed
  two fabricated cache files it had written (AAA/BBB_60, fake prices).
- **Pre-existing suite wart found during verification:** importing
  `build_edgar_dataset_v2` overwrites v1's `WINDOW_START`/`WINDOW_END`
  globals at import time, so the full suite failed 2 EDGAR tests
  depending on collection order (scripts/test_run_daily.py imports
  v2). Fixed with an autouse fixture in `test_edgar_dataset.py` that
  pins the v1 window per test; the import-time mutation itself is
  left alone (v2's build relies on it — do not move it without
  checking the v2 callers).
- **Follow-up (not fixed):** `guardian.can_trade`'s staleness check is
  a no-op as wired — main.py passes `last_data_ts=lambda: time.time()`,
  so the age is always ~0. A real data timestamp source does not
  exist yet; wiring one is B5 territory.

## 2026-11-25 — Data freshness rework (user instruction; prioritized over the next model experiment)

- **Expected session is now the exchange calendar, not an age cutoff.**
  The 7-day `max_bar_age_days` heuristic is removed (config + code).
  `market_calendar.py` (new, pandas_market_calendars NYSE — installed
  4.6.1, added to requirements.txt with the problem it solves) gives
  the latest completed session at the decision time: at 16:15 ET on a
  normal day it is today, before the close it is the previous trading
  day, on an early-close day it is today after 13:00, and on a holiday
  or weekend it is the previous trading day. Verified against NYSE's
  published 2026 calendar (Thanksgiving Nov 26 closed, Nov 27 early
  close 13:00 ET, Christmas Dec 25 closed).
- **Freshness = the latest COMPLETE bar IS the expected session.**
  `check_frame_freshness` (universe.py) uses the latest bar that is
  both complete (all OHLCV present) and on/before the expected
  session, so a partial bar for an incomplete session does not count,
  and a frame missing a session is stale even if only a day old.
  It reports expected session + close, observed latest bar, and the
  missing sessions.
- **A stale frame rejected inside `_daily_bars` still reaches the final
  log as "benchmark data stale".** `_daily_bars` now raises
  `StaleBarsError` (carrying expected/observed) instead of returning
  None for a stale window; `market_regime` catches it and returns
  "benchmark data stale" with the details, while a fetch that returns
  nothing is still "benchmark data unavailable". `select_universe`,
  `run_daily` (per-symbol loop + benchmark re-fetch), and
  `after_hours` catch it per symbol so one stale symbol cannot abort
  a run.
- **Guardian quote check uses the feed timestamp.** New `DataClock`
  (data_clock.py), fed ONLY by quote timestamps from the feed
  (broker.latest_quote on both legs + the universe screen note them).
  main.py wires `clock.last_ts` into the Guardian, replacing the
  `lambda: time.time()` no-op. Until the first quote is observed the
  clock is empty and the Guardian skips its staleness check (nothing
  to judge); the per-decision checks judge the data once it arrives.
  `downside_ok` (and the after-hours quote check) now fail closed on
  a quote with no feed timestamp ("quote timestamp unavailable") and
  take an injectable `now` for testing. `_latest_quote` surfaces the
  feed timestamp it previously dropped.
- **Decision log shows expected vs observed.** Every summary now
  carries a `data_freshness` block: decision_time (16:15), timezone,
  evaluated_at, expected_latest_session + expected_session_close,
  observed_latest_bar, missing_sessions, last_quote_ts and
  quote_age_seconds. The regime details carry the same expected /
  observed fields, so a blocked run is diagnosable from its log.
- **Verification (paper-only dry run + regression tests).** New
  `test_data_freshness.py` (22 tests; replaces test_regime_benchmark.py):
  Thanksgiving-week calendar, holiday-weekend freshness, missing
  session, partial bar (counts as missing; ignored before the close),
  old quote received just now (30-min-old feed ts -> "quote age 1800s
  above cap"), fresh quote, missing-timestamp quote, DataClock,
  Guardian halt on a stale feed timestamp and skip when no data seen,
  and the decision-log fields. Full suite 166/166.
  Live dry run (scripts/run_daily.py, Nov 26 02:42 UTC, paper-only):
  DAILY_RUN OK, log 2026-11-26_regime_blocked_*.json — status
  regime_blocked on a MARKET verdict (SPY below SMA-50/200, rvol
  31.7% above the 25% cap), with expected_latest_session ==
  observed_latest_bar == 2026-11-25 in both the regime details and
  the data_freshness block. The run stopped at the regime gate, so no
  symbol reached the quote checks live; the quote paths are covered by
  the unit tests. Run took ~4 min (regime blocked before the universe
  screen; the Nov 25 42-min run was the paper-API proxy outage).
- **EDGAR import-time mutation — FIXED Nov 26, 2026.** Each builder
  now receives its own date window (and data dir) explicitly: v1's
  `validate_record` / `fetch_ticker_records` / `_fetch_company_records`
  / `validate_dataset` / `write_manifest` take `window=None` (defaults
  to the v1 window) and the shard functions take `data_dir=None`
  (defaults to the v1 dir); v2 passes `V2_WINDOW` (2026-11-13..
  2026-12-31) and `V2_DATA_DIR` to every v1 call, and the three
  import-time assignments (`v1.WINDOW_START / WINDOW_END / DATA_DIR`)
  are deleted. `validate_fresh_v2.py` now asserts the invariant
  (after importing v2, v1's window/dir are still the v1 values) and
  validates with the explicit v2 window/dir. The per-test window
  fixture in test_edgar_dataset.py is removed, replaced by a
  regression test (a Dec 2026 record fails under v1's default, passes
  with the v2 window passed explicitly). `_merge_worker_dirs` also
  takes an explicit `data_dir` — the old test monkeypatched
  v1.DATA_DIR, and the first post-refactor run briefly wrote its 3
  fake accessions (acc-1/2/3) into the real v2 shard; they were
  removed the same night and the shard re-verified at 7 real records
  (CSCO, DIS, APD, PANW, HD, CRWD, LOW). Full suite 167/167 (both
  import orders), `build_edgar_dataset_v2.py --validate` clean
  (errors [], manifest_ok true), `validate_fresh_v2.py` VALIDATION
  PASSED (v2 7 records / 7 tickers, union == v1 on 749 days, 0 diffs).
- **GitHub contributions — FIXED Nov 25, 2026 (user picked merge).**
  agentic-p0 merged into main as a fast-forward (main was an ancestor,
  no conflicts): remote main 173535e -> 66853c3f, moved via the GitHub
  API (plain `git push` has no credentials on this VM; the commit
  already existed remotely as origin/agentic-p0's head, so only the
  ref moved). All ATS commits now count on his contribution graph
  retroactively. Ongoing work stays on agentic-p0 (same tree as
  main); repeat the merge when he wants the graph updated.
- **Live quote-timestamp check — PASS Nov 25, 2026 ~22:19 EST
  (read-only, paper; one-off script /tmp/verify_quote_ts.py).** The
  Nov 26 dry run stopped at the regime gate before any quote fetch,
  so this closes the last open check from the data-freshness rework:
  a real SPY feed quote (bid 696.33 / ask 738.69 — wide, thin
  after-hours IEX quoting; ts 2026-11-25T21:00:00.031915Z, i.e. the
  16:00 ET close) was fetched via broker.paper.latest_quote, noted
  into the shared DataClock, and read back identically at every hop
  — clock.last_ts == guardian.last_data_ts == 1795640400.031915, and
  the _freshness_report data_freshness block carries last_quote_ts
  identical to the feed ts with quote_age_seconds 22,752s. Judged
  stale by the Guardian's 120s cap — correct after hours, market
  closed; that is the wiring working, not a failure. Deliberately
  did NOT call guardian.can_trade() or health_report(): either would
  have halted the real guardian (and persisted halted=true to
  guardian_state.json) or fired a stale-data alert on a quote that
  is stale only because the market is closed. Guardian state
  verified unchanged afterwards (halted=false, 0 orders). No repo
  changes from the check itself.

## Done — 2026-11-25 — B3 exact-once order lifecycle + B2 design-selectable dry-run runner (user-approved, fake broker only)

User decision Nov 25, 2026 ~22:44 EST: B3 first, then B2. Acceptance
criterion (user): one logical order produces at most one broker order;
a lookup can briefly return "not found" after acceptance — keep the
intent pending and reconcile using the same client_order_id; a timeout
alone must never create a new order ID. Milo proposed 5 improvements
(deterministic ID, resubmit-same-ID after grace, startup reconcile +
SQLite store, fill dedup by fill_id, B2 decision/execution split);
user adopted ALL of them (~22:52 EST). December work only, fake
broker only. January fresh-validation gate/runbook untouched, frozen
holdout untouched, no design retuned, no real Alpaca call anywhere
in the new code, no live/paper order.

### B3 — `order_manager.py` (new) + `fake_broker.py` (new, test-only)
- Deterministic client_order_id: SHA-256, first 32 hex chars, of a
  canonical string of design_id, trading_day, symbol, side, qty,
  order_type, limit_price, inputs_hash. Same intent re-derived after
  restart/crash/race => same ID. Never UUID/clock. v2 vs v3 same
  symbol/qty/day are DIFFERENT intents (design_id in the hash).
- SQLite intent store (not JSON): intents(intent_id PK =
  client_order_id, design_id, trading_day, symbol, side, qty,
  order_type, limit_price, inputs_hash, status, broker_order_id,
  filled_qty, claimed_by, claim_expires_at, created_at, updated_at,
  attempts, last_error) + fills(fill_id PK, intent_id,
  broker_order_id, qty, price, ts). Statuses: PENDING, CLAIMED,
  UNKNOWN, SUBMITTED, PARTIALLY_FILLED, FILLED, CANCELLED, REJECTED.
  Claim atomically (INSERT OR IGNORE / single UPDATE, re-entrant for
  the same worker); the loser waits and reads the winner's intent and
  never submits. Claim lease 120s — after expiry another worker may
  take over the UNKNOWN intent, still with the same ID.
- submit(intent, place_order_fn, lookup_fn): persist+claim BEFORE any
  broker call. Success => SUBMITTED + broker_order_id. Explicit
  rejection (409 duplicate / 400 validation) => terminal REJECTED, no
  retry (409 first tries the lookup once and adopts the order if it
  exists). Timeout/ambiguous (TimeoutError, ConnectionError, ...)
  => UNKNOWN, no new ID. reconcile(intent, lookup_fn,
  place_order_fn, grace_seconds, max_polls, sleep_fn injectable):
  lookup by client_order_id, adopt if found; poll again after grace;
  if still not-found, RESUBMIT with the SAME client_order_id (broker
  rejects a duplicate 409 if the first was accepted but lookup missed
  it; if it never arrived, the resubmit creates it once).
- Startup reconcile: reconcile_all_unknowns() recovers every
  PENDING / expired-CLAIMED / UNKNOWN intent (optionally per symbol)
  before any new order for that symbol; the B2 runner calls it at
  startup. Alpaca grounding (verified Nov 25): Alpaca rejects a
  duplicate client_order_id (409); lookup by client_order_id; if 404
  retry is safe; derive the ID from strategy state, never clock/UUID.
- Partial fills: apply_fill_update(intent, fill) dedups by fill_id
  (replay => applied=False, quantities unchanged); a cumulative
  snapshot sets filled = max(existing, cumulative) (never decreases,
  never adds a cumulative to the existing total); incremental fills
  add only for unseen fill_ids. filled_qty is monotonic; remaining =
  qty - filled; PARTIALLY_FILLED until filled==qty => FILLED.
- FakeBroker: thread-safe, orders by client_order_id and broker id;
  second submit with the same ID returns the original, never a
  second order; delayed_visibility_polls (first N lookups return
  None); drop_next_response (accept + raise TimeoutError, order
  stored); partial fills + duplicate_fill_delivery replay.
- Real-Alpaca wiring for later (not used in tests): AlpacaLeg.submit
  now passes client_order_id to MarketOrderRequest /
  LimitOrderRequest and to the REST payload. strategy_runner.py live
  loop NOT rewired — B3 is a new layer; the live loop still uses the
  old path until a later decision. config.py: PathConfig gains
  order_store_path (default ./order_intents.db, env ORDER_STORE_PATH);
  .gitignore gains order_intents.db.

### B3 tests — `test_b3_exact_once.py` (10 tests, all pass)
1. Fake accepts + drops response; restart (new OrderManager, same DB)
   + delayed lookup (2 polls) recovers the original; broker has
   exactly 1 order. 1b. Lookup None for all polls, then resubmit same
   ID => exactly 1 order, same client_order_id, SUBMITTED.
2. Two workers (two managers, same DB, same FakeBroker, concurrent
   threads) submit the same intent => same persisted intent and same
   broker order; broker order_count()==1.
3. Partial fill 4/10, restart, broker repeats the same fill_id =>
   applied=False, filled=4, remaining=6 exactly once; second distinct
   fill_id for 6 => filled=10, remaining=0, FILLED. 3b. Cumulative
   snapshot replay (cumulative 4, new fill_id) is a no-op.
4. Startup reconcile: UNKNOWN intent left in DB, new manager's
   reconcile_all_unknowns recovers it (SUBMITTED, same broker id)
   before any new order for that symbol; broker still 1 order, then
   a new order proceeds (2 orders total).
5. Deterministic replay: re-derived intent => identical
   client_order_id; re-submit after SUBMITTED returns the same broker
   order, order_count()==1. Plus unit tests: ID changes with design;
   explicit 409 and explicit 400 are terminal REJECTED with exactly
   one place call; an expired claim can be taken over (re-entrant
   claim for the same worker was fixed during testing — the first run
   caught it: 14/16 new tests passed, then the claim fix + a B2 test
   pairing fix made it 16/16).

### B2 — `design_runner.py` (new, SIMULATION ONLY)
- Pure decision layer separate from execution: select_symbols(design,
  inputs) over the same dated input rows {date, symbol, haiku_score,
  composite_technical, rvol_20, rsi_14, item1a_similarity, price,
  qty_hint}. No market-data fetching, no Alpaca, no holdout data, no
  training/fitting. Selection rules are documented SIMULATION
  APPROXIMATIONS, not the backtest engine: v2 top-5 haiku>0; v3 v2 +
  composite>0 veto; h3 v3 + Item 1A similarity veto (>=0.85, drop
  materially changed names); h7 reversion+RSI proxy (rsi<30, most
  oversold first); exp-ml-ranker-v1 weighted-sum stub
  (0.6*haiku + 0.3*min(rvol,1) - 0.1*rsi/100, no training).
- run_design_simulation(design, inputs, broker, store_path,
  trading_day): startup reconcile, then each selected symbol builds
  an intent (design_id + trading_day + inputs_hash recorded with
  every decision) and routes via OrderManager.submit through the
  FakeBroker. Summary {design_id, trading_day, inputs_hash,
  decisions, broker_order_count, winner: None}. run_all_designs runs
  all five on the SAME inputs, each in its own FakeBroker sandbox +
  own intent store, so designs cannot collide or share positions.
  Winner is ALWAYS None / "unset until January". CLI:
  `python design_runner.py --design v2 --trading-day 2026-12-01
  --inputs <json>` or `--all-designs`.
- B2 tests — `test_b2_design_runner.py` (6 tests, all pass): all five
  designs on the same inputs each tagged with its own design_id;
  v2 picks top-5 positive Haiku, v3 vetoes NVDA (composite<0), h7
  picks the oversold set; v2 vs v3 same symbol have different
  client_order_ids; same design twice on same inputs reuses the same
  broker order (exactly-once via B3); winner is None.
- CLI example (2026-12-01, 6-row sample, /tmp store): v2 5 orders,
  v3 5, h3 5, h7 3, ranker 5; all SUBMITTED via the fake broker,
  winner None.

### Suite + scope
- Full suite: **183 passed** (was 167; +16 new B3/B2 tests), 29.8s.
- Deliberately NOT done: no rewiring of strategy_runner.py's live
  loop to B3; no paper/live order; no January gate read; no holdout
  use; no experiments/ or runbook changes; no winner selection.

## 2026-11-26 — Revised plan: loop discipline (Cherny/Cat Wu) written down

User shared the @asharasjad reel (Nov 15) on the agents → self-improving
loops → graphs pattern; the real source is the Cherny + Wu one-year
Claude Code conversation (https://www.youtube.com/watch?v=Hth_tLaC2j8)
plus Anthropic's loop guidance. Saved as entry 5 in the ML plan's
agent-building videos file. The reel's headline numbers are viral
packaging, not verified quotes; the loop pattern itself is the lesson.

### What was written
- NEW `ATS_LOOPS.md`: six loops, each with spec, verification, and stop
  conditions — (1) daily run, time-based 16:15 ET; (2) B2 simulation,
  goal-based, winner None until January; (3) fresh validation,
  goal-based, Jan gate; (4) earnings-call December re-run, drop if
  IC ~0; (5) B3 reconcile, proactive/event-based; (6) Astra
  collaboration, turn-based. Plus a "mistakes already turned into
  memory" table (stale-window bug, 7-day heuristic, DataClock no-op,
  EDGAR globals mutation, library-rule correction, Sheet stringify,
  Sonnet token estimate, Workday autofill).
- `CLAUDE.md`: exact-once now recorded as implemented (B3, fake broker
  only, live loop NOT rewired); `order_manager.py` / `fake_broker.py` /
  `design_runner.py` added to module boundaries; `ATS_LOOPS.md` added
  to source-of-truth docs; new load-bearing rules 13 (loops need a
  written spec + verification + stop conditions) and 14 (every repeated
  mistake becomes memory); Execution priorities rewritten as B3-done,
  with B5 (paper-API flakiness) as the next operational work.
- `PROJECT_STATUS.md`: status date 2026-11-26; exact-once row
  Partial → Implemented (fake broker); test count 42 → 183; weak
  point 3 updated (B3 done, live loop not rewired, fake broker only).

### Scope
- Docs only. No code, no tests, no trading logic, no gate change.
  Suite unchanged at 183 (verified Nov 25–26 for the B3/B2 build).
- `data/edgar_excerpts_v2/manifest.json` is modified in the working
  tree by daily runs; deliberately NOT included in this commit.

## 2026-11-26 — Loop 5 correction: reconcile is lookup-only (no resubmit)

User caught a real hole in the B3 build before B5 started: reconcile()
resubmitted the SAME client_order_id after the grace polls. The broker
deduped that to one order, but the second submission ATTEMPT itself
violated "one logical order, one attempt". A restart, a lease expiry,
or a 404 never authorises a second submission.

### What changed (order_manager.py)
- reconcile() is LOOKUP-ONLY: the place_order_fn parameter was REMOVED
  (no resubmit path exists anywhere in the module now — the only
  place_order_fn call left is the single attempt inside submit()).
  It polls lookup_fn by client_order_id, adopts if found, otherwise
  leaves the intent UNKNOWN, records a persistent alert, and blocks
  the symbol. A 404 is inconclusive, not proof of non-acceptance.
- attempts is incremented and persisted BEFORE place_order_fn is
  called, so a crash mid-call still leaves attempts >= 1; any later
  path (restart, lease-expiry takeover) with attempts >= 1 and no
  broker_order_id goes to lookup-only reconcile, never to place.
- 409/duplicate conflict: reconcile the existing order FIRST (lookup
  with grace polls) — adopt if found; UNKNOWN + alert + blocked if
  inconclusive; NEVER REJECTED on an inconclusive lookup. Only a
  conclusive non-duplicate rejection (400/validation) is REJECTED.
- Blocking: new `alerts` table (deduplicated, unresolved until the
  intent resolves) + `blocked_symbols()` / `is_blocked()`; while an
  intent is UNKNOWN for an (account, symbol), submit() refuses any
  OTHER intent for that (account, symbol) — persists it as BLOCKED,
  never calls place for it. Once the blocker resolves, a later submit
  of the BLOCKED intent proceeds normally. `account` (default
  'paper') added to intents + build_intent (NOT part of the
  client_order_id); migration adds the column to pre-existing DBs.
- design_runner.py: reconcile_all_unknowns no longer passes a place fn.

### Tests (test_b3_exact_once.py)
- test_1b REWRITTEN: exactly ONE submission attempt across timeout,
  repeated 404s, lease expiry, and restart — both endings: (a) later
  lookup finds the original -> adopted, 1 attempt / 1 order, alerts
  resolved, symbol unblocked, BLOCKED intent then proceeds; (b) lookup
  never finds it -> UNKNOWN + alert + blocked, conflicting order
  refused as BLOCKED with zero place calls.
- test_explicit_409 rewritten (reconcile-first; two cases, different
  symbols — the first case's UNKNOWN correctly blocks a second AAPL
  intent, which the first draft of the test itself caught).
- NEW test_expired_claim_after_attempt_never_resubmits (lease expiry
  + restart after the one attempt: still 1 place call).
- Full suite: **184 passed** (was 183; +1 net test), 30.8s.
  B3+B2 files: 17 passed.

### Scope
- No signal, backtest, holdout, or January-gate change. No live-loop
  rewiring. Fake broker only. ATS_LOOPS.md Loop 5 rewritten to match
  the tested behaviour (this section is the record).

## 2026-11-26 — B5: paper-API flakiness resilience (read-only market-data requests)

Scope is READ-ONLY market-data requests only: `universe.py`,
`config.py`, new `test_b5_data_resilience.py`. No order_manager.py /
test_b3 / design_runner / ATS_LOOPS.md changes (Loop 5 correction was
a separate commit, 3d2137c). No signal, backtest, holdout, cost-model,
regime-threshold, or January-gate change. No live/paper orders, no
.env/key changes, no package installs. Left uncommitted for
verification (per brief).

### The two failures (verified against the code)
1. Benchmark fetch was single-shot: `filters.market_regime` ->
   `fetch_symbol_frame` -> `_daily_bars` -> ONE Alpaca SDK call, no
   retry. On Nov 25 an egress-proxy outage made the SPY fetch fail
   and the whole run went regime_blocked "benchmark data unavailable".
2. Universe screen was serial: `select_universe` looped ~133 seed
   symbols, each doing `_daily_bars` + `_latest_quote` (~266
   sequential API calls), no per-call timeout on the SDK path (REST
   path has timeout=30). One hung call could eat the 60-min decision
   timeout in scripts/run_daily.py.

### Design (universe.py, data-fetch layer only)
- `fetch_with_retry(fn, max_attempts=3, delays=(1.0, 2.0, 4.0),
  sleep_fn=None, is_transient=None)` -> (result, attempts) on
  success; raises the last error after exhausting attempts, and
  raises immediately (1 attempt, no sleep) for non-transient errors
  and StaleBarsError. Transient = TimeoutError/ConnectionError, or
  message tokens timeout/connection/temporarily/5xx/429/rate-limit/
  proxy/disconnect. Explicit rejections (400/409/duplicate/
  validation/rejected/invalid) are never retried. sleep_fn is
  injectable so tests assert the delay sequence without waiting.
  Deviation from the brief's wording, flagged: the brief said both
  "return (result, attempts)" and "benchmark fetch returns None" on
  exhaustion. The implementation raises on exhaustion; the existing
  `_daily_bars` except converts that to None, so the observable
  benchmark behaviour is exactly today's (None -> "benchmark data
  unavailable"). That is the closest correct version of both
  requirements at once.
- Retry applied to the SDK `get_stock_bars` call inside `_daily_bars`
  and to the `urlopen` call inside `_rest_daily_bars` (same helper,
  same budget). Attempts > 1 are logged at info (symbol, attempts).
  Cache reads are not retried (no network involved). After exhausted
  retries the behaviour is exactly today's: frame None -> caller
  reports "benchmark data unavailable" (fail-closed, no crash, no
  order).
- `select_universe` parallelised: per-symbol work extracted to
  `_screen_symbol` (bars + price + dollar volume + spread, same
  checks in the same order), run over `_parallel_map` — a small
  daemon-thread queue pool (workers =
  `cfg.universe.screen_workers`, default 4). A timeout/exception/
  stale for one symbol skips that symbol only, never aborts the
  screen; malformed bars for one symbol are now a skip instead of
  aborting the screen (serial code propagated such errors).
  Per-symbol timeout = `cfg.universe.screen_symbol_timeout_seconds`
  (default 60s): collection stops once every pending item is a hung
  call, or every worker is stuck on a hung call, so total screen time
  is bounded by healthy work + one timeout window. Deviation from
  the brief, flagged: ThreadPoolExecutor was NOT used. Its workers
  are non-daemon and CPython joins them at interpreter exit, so one
  hung Alpaca call would hang the whole daily-run process at exit;
  daemon threads avoid that. Same parallelism, exact per-symbol
  timeout semantics, no private-API subclassing.
- Determinism: survivors are collected in candidate order and sorted
  by (-dollar_volume, candidate index), so ties keep serial order and
  a screen over the same data returns the same list as the serial
  code. The DataClock is fed single-threaded in the collector, in
  candidate order, for exactly the same symbols as the serial code
  (DataClock.note is a read-then-write and is NOT thread-safe, so it
  cannot run inside worker threads).
- Config: `UniverseConfig.screen_workers: int = 4` (env
  UNIVERSE_SCREEN_WORKERS) and `screen_symbol_timeout_seconds:
  float = 60.0` (env UNIVERSE_SCREEN_SYMBOL_TIMEOUT_SECONDS), wired
  in `TradingConfig.from_env`. No existing default changed (lookback,
  min price/volume, spread cap unchanged).

### Tests (test_b5_data_resilience.py, 16 tests, fake clients only)
- fetch_with_retry: succeeds after 2 transient failures (3
  attempts, sleeps [1.0, 2.0]); exhaustion raises after 3 attempts
  (sleeps [1.0, 2.0], no sleep after the final attempt); 429 in the
  message is transient; 400/validation never retried (1 attempt);
  StaleBarsError never retried (1 attempt).
- Benchmark fetch: fake client fails twice then returns a fresh frame
  -> succeeds, attempts == 3, frame used; all attempts fail -> None
  (fail-closed), calls == 3, sleeps [1.0, 2.0]; stale frame -> exactly
  1 attempt, StaleBarsError propagates.
- Refined brief (1) — recovery inside the decision budget: failing
  twice then succeeding costs 1s + 2s = 3s of retry delay, asserted
  on the recorded sleep calls (fake clock, not wall time); worst-case
  configured budget (sum of delays before the final attempt) is 3s,
  and even the sum of ALL configured delays (7s) is three orders of
  magnitude under the 3600s decision timeout in scripts/run_daily.py.
- Refined brief (2) — exhausted retries block clearly: after all
  attempts fail, `market_regime` returns ok=False, reason exactly
  "benchmark data unavailable" (no crash, no order); the stale-frame
  case returns "benchmark data stale" with
  expected_latest_session 2026-11-25 / observed 2026-06-02 — the two
  reasons are distinguishable in the log.
- Screen: 12 symbols x 0.08s fetches -> parallel returns the SAME
  ordered survivor list as the serial per-symbol logic, in < 60% of
  serial time (exchange-calendar cache warmed before timing: the ~1s
  cold `_nyse_schedule` build is a one-off per process/date-range,
  not per symbol); one symbol raises + one stale + one hangs past
  the 0.5s timeout -> other survivors returned in < 3s, no exception;
  quote failure keeps the symbol (spread_pct None, today's
  behaviour); cheap/wide/illiquid symbols still dropped; config env
  overrides verified (defaults 4 / 60.0).
- Full suite: **200 passed** (was 184 after the Loop 5 commit;
  +16 new B5 tests), 32.3s, 444 warnings. No regressions.
  No requests/urllib use in the test file (only the string "429 too
  many requests" inside a test error message).

### Deliberately NOT done
- IEX free-plan lag (live "latest" bar is yesterday's close — the
  feed, not a bug); switching live config to adjusted bars (needs
  re-validation); SIP data (a money decision); any signal math, cost
  model, regime threshold, backtest, or holdout change. The January
  fresh-validation criteria and the exchange-session freshness check
  are untouched: StaleBarsError is still raised, never retried, never
  treated as transient.
- `data/edgar_excerpts_v2/manifest.json` is modified in the working
  tree by daily runs; deliberately NOT part of this change.

## 2026-11-26 — B3 follow-up: concurrent OrderManager init race (found by verification)

While verifying B5, the full suite failed once on
test_2_two_workers_same_intent_concurrently — and it reproduced
intermittently (~1 in 10 runs): one worker's `OrderManager(db)` raised
`sqlite3.OperationalError: database is locked` at
`PRAGMA journal_mode=WAL`, because the other worker was mid-schema-
creation. The other worker then hit the 10s barrier timeout, so the
test saw 0 broker orders. This was a pre-existing race in the B3
`__init__` (busy_timeout was set after the journal-mode pragma, and
the pragma itself was outside any retry); the Loop 5 migration
lengthened the locked window slightly, but the race predates it.

Fix (order_manager.py `_init_schema_with_retry`): busy_timeout is set
first, the current journal mode is read, and `journal_mode=WAL` is
only issued when the mode is not already WAL — so the contended
operation happens once, for the first initializer. The whole init
(schema + migration) retries up to 50x on locked/busy, and a
"duplicate column" from the account migration is treated as success
(the other initializer added it first). Stress result: test_2 passes
60/60 consecutive runs (was ~9/10). Full suite after the fix: **200 passed**,
32.3s — the same 200 as the B5 build (184 Loop 5 baseline + 16 B5).

## 2026-11-26 — B12: December Equibles re-run as ONE command

The November returns test was three manual steps (fetch prices, run
the returns test, log to the Sheet). It is now one command:
`.venv/bin/python scripts/run_equibles_rerun.py [--as-of YYYY-MM-DD]
[--no-sheet] [--prices-dir PATH] [--results-dir PATH]`.
Steps in order: (1) fetch fresh split+dividend-adjusted bars (Alpaca
paper keys, data reads only), END = --as-of (default today);
(2) run the returns test via the existing run_pilot_returns logic;
(3) write NEW dated results
(experiments/exp-equibles-pilot-returns-<mon><yyyy>.md/.json, e.g.
dec2026); (4) append to the experiment-log Sheet unless --no-sheet;
(5) append the run to experiments/registry.jsonl unless --no-registry;
(6) print a verdict block (n tested/excluded with tickers, headline
Q&A-score ICs with p, bar cleared or not, drop-rule outcome).
Scores are never re-scored; $0 LLM spend; no orders.

### Minimal edits to the three November scripts (flagged, as briefed)
All three were hard-coded for the November run and could not be
reused without edits; each edit keeps the November behaviour
identical (verified below):
- fetch_pilot_prices.py: top-level script wrapped in main(end,
  out_dir, filename_template, client, start). Defaults reproduce
  November exactly (END 2026-11-21, prices-adjusted-{sym}.csv).
  .env loading moved from import time into the default-client path,
  so importing the module in tests needs no keys. The wrapper passes
  a dated template prices-adjusted-{as-of}-{sym}.csv, so the November
  files are never overwritten.
- run_pilot_returns.py: main() takes raw_dir, price_template,
  out_json, run_date, price_source, run_label — all defaulting to
  the November values. No math parameterized. One correctness fix
  found while parameterizing: the QoQ note hardcoded "10 included
  calls"; it now uses len(delta_rows) (10 for November, identical;
  15 for a full December n=21).
- log_returns_sheet.py: main() takes results_path, run_date, and an
  injectable sheet (row_count/append; the real CLI behind
  _CliSheet). The summary text is now built from the result (n
  included/excluded, verdict, ICs, spread); the November-specific
  wording is gone — "pilot 16 calls", "5 calls excluded", and the
  "(one AMD outlier; ex-outlier +1.33pp)" parenthetical, which
  belongs in the November .md, not in a re-runnable logger.
  (Also fixed a NameError my edit introduced: missing Path import.)

### Drop rule (new code, in the wrapper)
Registered bar: |IC| >= 0.3 with p < 0.10 on the Q&A score (Pearson
or Spearman, raw or excess). The brief's binary (IC ~0 -> DROP, bar
cleared -> KEEP) leaves the near-miss zone undefined, so the wrapper
uses three outcomes and states the thresholds: KEEP if the bar is
cleared; DROP if the bar is not cleared AND every score IC is within
one standard error of zero under the null (SE ~= 1/sqrt(n-3): 0.28
at n=16, 0.24 at n=21); REVIEW otherwise — no evidence, but not ~0
either, human decides (default: DROP, bar not cleared). The
November numbers (max |IC| 0.21) DROP under this rule.

### Verification (test_b12_equibles_rerun.py, 21 tests, fake clients only)
- Regression (key test): the wrapper on the frozen November prices
  (as-of 2026-11-21) reproduces November EXACTLY — n=16, the same 5
  exclusions, the full ic_table and median_split bit-for-bit,
  per-call returns bit-for-bit, headline +0.21 (p=0.43) raw /
  +0.16 (p=0.55) excess, spread +9.76pp raw. November files
  hash-verified unchanged before/after.
- Separately: run_pilot_returns.main() with all defaults reproduces
  the frozen November .json bit-for-bit (whole-dict equality).
- Drop rule on synthetic ICs only: ~0 -> DROP (incl. exact 0);
  |0.35| p=0.05, |-0.45| p=0.02, Spearman-only clear, and exactly
  |0.30| p=0.09 -> KEEP; 0.31 p=0.12 and 0.26 p=0.20 -> REVIEW.
- --no-sheet writes md/json and never calls the Sheet; sheet mode
  appends exactly n+1 = 17 rows (16 per-call + summary).
- Dated filenames never collide: no bare prices-adjusted-{sym}.csv
  or exp-equibles-pilot-returns.json/.md is ever written by the
  wrapper; a December as-of yields dec2026 results + 2026-12-* prices.
- Fetch step with a fake Alpaca client: 7 CSVs, right columns, END
  passed through as the request end date (START 2025-10-01,
  adjustment ALL), no network.
- Registry step (added by Milo during verification, after the
  subagent's draft): the wrapper appends one RESULTS line per run to
  experiments/registry.jsonl (same fields as the November results
  entry; status passed only when the bar clears, failed otherwise),
  with --no-registry to skip and --registry to point elsewhere; 4
  tests cover it (appended line, --no-registry writes nothing,
  bar-cleared -> passed, independent of --no-sheet).
- Full suite: **221 passed** (was 200; +21 new), 33.0s. Milo also
  re-ran the wrapper end-to-end independently on the frozen November
  prices (fake client, temp dirs): ic_table, median_split, per_call,
  excluded, verdict, n, last trading day ALL EQUAL to the frozen
  November .json; November files hash-identical before/after.

### Deliberately NOT done
- The real December n=21 read was NOT run: the 5 excluded windows
  complete ~Dec 2 (last T+20), so n=21 is not computable yet. The
  live run is scheduled separately (one command when ready).
- No re-scoring, no holdout/signal/backtest/threshold change, no
  January fresh-validation change. The wrapper DOES now write a
  registry.jsonl entry per run (added during verification — this
  supersedes the draft's note that no registry entry is written;
  the runbook's Step 7 is Sheet + registry + PROGRESS.md, and the Nov 26
  log catch-up showed what happens when the registry step is skipped).
- The generated December .md records only what the run computed;
  the November .md's hand-written per-call notes and the post-hoc
  AMD-outlier sensitivity check are NOT recomputed (not part of the
  registered design).
- data/edgar_excerpts_v2/manifest.json is modified in the working
  tree by daily runs; deliberately NOT part of this change.

## 2026-11-26 — B14: January fresh-validation gate reader (built now, runs in January)

`scripts/read_fresh_validation_gate.py` reads the gate for
exp-fresh-validation-v1 from a January-run window directory
(`window.json` + `v4_base.json` + `designs/{v2,v3,h3,h7,ml-ranker-v1}.json`
+ `h3_similarity.json` — the contract Steps 1–5 of the January runbook
must produce). Stdlib only, no network, $0 LLM, no orders.
Exit codes: 0 gate read complete; 2 minimums unmet (shortfall report,
STOP, no gate read, no verdict); 3 invalid window/data/invocation.

- Minimums checked FIRST (≥30 trading days AND ≥40 in-scope filings
  with fresh Haiku scores; per-design <10 trades is INCONCLUSIVE).
  Extension number is read from the manifest and reported; the reader
  never extends the window itself and refuses a 4th extension.
- v4 base: loaded from the window and VERIFIED fresh (window match +
  experiment_id exp-technical-v2). The runbook assigns the v4
  recomputation to Step 4 (backtest run) and gate computation to Step 6
  (this reader) — re-running the panel backtest here would duplicate
  backtest.py, so the reader verifies freshness and refuses a stale or
  frozen-holdout base instead. The SG4 IC, by contrast, IS recomputed
  by the reader (small, self-contained, design doc says "recompute").
- Gates SG1–SG3 per design (+SG4 for H3, recomputed from the similarity
  observations with the exact round-2 rank-IC math), "pass, weak" flag
  (DSR < 0.95 or net20 ≤ 0), candidate = best passing net10.
  Candidacy is NOT authorization.
- H7 audit (judgment call, documented in the code): the design doc
  calls the audit rule "not a gate", the build brief required Sharpe > 5
  to be "NOT reported as a pass". Resolution: a fourth verdict, AUDIT —
  SG1–SG3 are still evaluated and reported truthfully, but the design
  is neither PASS nor FAIL (FAIL would mean "dropped per the kill
  rule", which the doc does not say) and is excluded from candidacy
  until an audit clears it. If H7 fails any of SG1–SG3, the verdict is
  FAIL and the audit flag is still recorded.
- SG4 uncomputable (<2 usable days): the design doc is silent; the
  reader exits 3 (invalid window) rather than passing or failing H3 on
  no evidence.
- DSR is read from the design files as computed by the backtest runner
  (no daily returns in the window files); n_trials basis 129 + 3 per
  PASS verdict. Output is dated by window end; the runbook's canonical
  `experiments/results/exp-fresh-validation-v1.json` is for the January
  run to adopt (copy of the final dated file) — the reader does not
  write to it.
- Safety: the reader never writes into the window dir (out-dir inside
  it is refused), records every path it opens (`opened_paths`), and
  never opens the frozen holdout, the EDGAR dataset, or the scores
  files.

### Verification (test_b14_gate_reader.py, 27 tests, synthetic fixtures only)
- Pass case: all five PASS, candidate v3 (best net10 +5%), ml-ranker
  "pass, weak" (DSR 0.90); SG2-only and SG3-only failures covered.
- SG1 fail: v2 net10 −3% vs v4 −2% → FAIL, excluded; <10 trades →
  INCONCLUSIVE even with the best returns; all-fail → candidate null.
- Shortfall: 20 days / 25 filings → exit 2, shortfall json+md,
  "extend by 10 trading days (extension 1 of 3)"; extension-3 variant
  → "Already at extension 3 of 3 — STOP"; boundary 30 days + 40
  filings → met; 10 unscored filings don't count (35/40 → shortfall).
- H7 audit: Sharpe 9.22 with SG1–SG3 passing → AUDIT, not PASS,
  candidate v3; Sharpe 9.22 + SG fail → FAIL with audit flag still
  recorded; Sharpe exactly 5.0 → PASS, no audit.
- SG4: perfectly anti-ranked similarity → mean IC −1.0, significant →
  H3 FAIL despite passing SG1–SG3; IC cross-checked against pandas
  rank-corr on the same panels (mean/t match to 1e-6); std==0 daily
  ICs → t handled as ±∞ without crashing; <2 usable days → exit 3.
- Staleness/path safety: frozen-holdout window refused; v4 base with
  holdout end refused; mismatched design file refused; every opened
  path asserted inside the tmp window dir and none equal to any
  forbidden real path; window-dir hashes unchanged after the run.
- Full suite: **248 passed** (was 221; +27 new), 33.6s. Milo verified
  independently: 27/27 B14 tests pass; CLI on a synthetic audit-case
  window → exit 0 (v2/v3/h3 PASS, h7 AUDIT, ml-ranker PASS weak,
  candidate v3); shortfall window → exit 2 with shortfall report and
  no gate report; no-args → exit 3. Design-doc wording for SG1–SG4,
  the audit rule, the DSR basis, and the minimums/extension rule all
  re-checked against the doc — the reader matches.

### Deliberately NOT done
- The reader was NOT run against the real window: the window is not
  complete until Dec 31 and the gate reads in early January. It reads
  synthetic fixtures only until then.
- No backtest run, no filing scored, no holdout touched, no January
  criteria changed.

## 2026-11-26 — B13: soak readiness part 1 (B3 wired in, e2e test, heartbeat, runbook)

`strategy_runner.py` now routes the paper leg through the B3
`OrderManager`, inside the guardian's gate and breaker. The live leg
is untouched and disabled (`ALLOW_LIVE=0`). The daily cron still runs
`main.py --dry-run` only — submit mode is off by default; starting
the 60-day paper soak remains a separate decision after the January
gate review.

- Manager created only on a run that can actually submit (after the
  halted / market-closed / regime-blocked early returns, so a blocked
  run never touches the intent store). Startup reconcile (lookup-only,
  3 polls, no sleep) runs before any new submission. A blocked symbol
  is pre-checked: the conflicting order is refused outright, recorded
  in the decision log's `skipped` list (stage `order_manager`), with
  no decision and no open entry. Exits are wired the same way; a
  blocked exit leaves the entry open.
- Live intent namespace `live-trend` (the live loop is the trend
  engine, not a registered LLM design — the label claims nothing
  about which design is running). Intents are built from the SAME
  order dict the dry-run preview builds (symbol/side/qty/type/limit)
  with an inputs hash over the decision inputs rounded to the
  precision the decision log records, so the intent is reproducible
  from the log alone; the quote's feed timestamp is deliberately
  excluded (the same decision re-derived seconds later is the same
  intent). A re-derived identical decision re-reconciles and adopts
  (the B3 fast path); a genuinely different decision on the same
  symbol while the first intent is UNKNOWN is refused as BLOCKED.
- `_submit_paper_via_manager`: paper-leg None return (disabled /
  floor / position cap) is raised as an explicit rejection so the
  manager marks it REJECTED (terminal, no block), not UNKNOWN;
  UNKNOWN raises TimeoutError — today's timeout path (guardian
  counts it as a broker error, returns None, intent stays UNKNOWN
  with a persistent alert and the symbol blocked).
- `main.py --broker {alpaca,fake}` (default `alpaca`); `--broker
  fake` needs `ATS_FAKE_BROKER_DIR` and errors clearly without it.
  Test-only backend: fixture-driven `FakeDualBroker`, no network, no
  keys. `AlpacaLeg.get_by_client_order_id` (SDK + REST fallback; 404
  → None, inconclusive, not proof of non-acceptance).

### E2e fault-injection test (test_b13_soak_readiness.py, 18 tests)
Through `main.py` as a subprocess, dated fixtures, Alpaca keys
scrubbed, cwd = temp dir, `ALLOW_LIVE=0`:
- Run 0 dry-run: exactly 1 preview order (NVDA, mild_up → buy
  limit, qty 3); no intent store, no broker state touched.
- Run 1 (broker accepts + drops the response, 6 delayed-visibility
  polls): submitted order EQUALS the preview order dict exactly;
  intent independently recomputed from the decision log (matches);
  intent UNKNOWN, attempts **1**, alert present, symbol blocked,
  fake order_count **1**, submit_calls **1**, live leg called once,
  0 live orders.
- Run 2 (fresh process, polls still inconclusive): startup reconcile
  keeps UNKNOWN, alert persists, conflicting order refused as
  BLOCKED, attempts still **1**, submit_calls still **1**, live leg
  never reached.
- Run 3 (polls exhausted): lookup returns the original → adopted as
  `fake-0001`, alert resolved, block cleared, still exactly **1
  attempt / 1 order**, trailing stop attached (adopted order flows
  through the normal post-submit path). Attempt counts **1/1/1**
  across the three live runs.
- Plus: exit test (entry then exit on a falling fixture with
  `exit_on_signal_loss=1` → second intent, `fake-0002`, open entry
  closed), `_live_intent` determinism/sensitivity,
  `_submit_paper_via_manager` outcomes (success / drop→UNKNOWN /
  None-return→REJECTED / blocked→None), 4
  `AlpacaLeg.get_by_client_order_id` tests (SDK, SDK 404, REST, REST
  404).

### Reconcile gap found and fixed (real production bug, not a test artifact)
The fake leg's `positions()` treated unfilled orders as holdings, so
Run 2 hit the sizing guard before the BLOCKED pre-check. Root cause
is production: the real Alpaca `positions()` reflects fills only,
while the strategy records `expected_positions` on submit — so the
first live run with an unfilled limit order would trip the
end-of-run reconcile drift halt. Fix: `AlpacaLeg.open_orders()`
(SDK `get_orders(OPEN)` + REST fallback; `[]` on failure,
fail-closed) and `FakeLeg.open_orders()`; `reconcile()` now counts an
open order's unfilled quantity toward the actual holding
(`reconcile.py` `_actual_for_leg`, netted per symbol). An open order
the strategy does NOT expect is still drift. 7 unit tests pin this
(unfilled covers expected → ok; partial fill → ok; expected missing
with no open order → drift; unexpected open order → drift;
unexpected position → drift; buy+sell net zero → ok; leg without
`open_orders()` behaves as before). Follow-up NOT taken (before the
soak): sizing's `existing_strategy_notional` still uses filled
positions only, so unfilled open orders don't count toward deployed
capital.

### Heartbeat + monitor (scripts/run_daily.py, scripts/check_heartbeat.py)
- `run_daily.py` writes `.cache/heartbeat.json`: `started` marker in
  `Runner.__init__` (before any step), `completed`/`failed` marker in
  `finish()` for EVERY outcome (ok/failed/safety, incl.
  market-closed and early-failure paths). The write never fails the
  run. Log rotation: run logs + decision logs older than 90 days are
  pruned on finish; `runs.jsonl` and `heartbeat.json` are never
  pruned.
- `check_heartbeat.py` reads ONLY the heartbeat file + wall clock
  (injectable now/path/date for tests) and reports OK / MISSING /
  STALLED (>60 min without finish) / FAILED, exit 0 / 2; critical
  alerts appended to `alerts.log`. `--test-alert` emits a marked
  TEST critical alert through the same path (exit 2). The monitor is
  a SEPARATE cron (ats-heartbeat-monitor, weekdays ~17:30 ET,
  created Nov 26, 2026); nothing watches the monitor itself — the
  backstop is the daily run's own missed-run alert and the user
  noticing no daily report.
- Verified end to end Nov 26, 2026: first monitor run used
  `--test-alert` (the heartbeat writer landed after that day's 16:15
  run, so no heartbeat file existed yet — a real check would have
  falsely reported MISSING) and the TEST alert was delivered in the
  ATS chat. From Nov 27 the monitor runs the real check.

### Operator runbook (OPERATOR_RUNBOOK.md, 232 lines)
Kill switch (`touch KILL_SWITCH`, verified via `health_report()` /
`guardian_state.json`, resume needs an explicit human decision —
`reset_halt()` refuses while the file exists), stale vs unavailable
(with the `data_freshness` block fields), broker outage, alert
triage with severities, heartbeat MISSING/STALLED/FAILED response
with exact commands, unprotected positions (the two guards), log /
state locations, and the soak exit gate (60 trading days: no
duplicate submissions, no unresolved mismatches, no missed critical
alerts, no unexplained drift). Every procedure cites file +
function (two cited line numbers corrected during verification:
health_report 300→299, reset_halt 327→325).

### Verification
- Full suite: **286 passed** (was 221 + 27 B14 + 38 new: 18 B13 e2e
  + 13 heartbeat + 7 run_daily heartbeat/rotation). Milo verified
  independently: 286/286 full suite; 49/49 B13 + heartbeat + run_daily
  tests; monitor CLI by hand (OK exit 0, MISSING exit 2 with CRITICAL
  line in the alert log, --test-alert exit 2 with the marked TEST
  alert). Diffs read in full: strategy_runner, broker_alpaca,
  reconcile, main, run_daily, check_heartbeat, runbook. The
  RuntimeError→REJECTED path was checked against
  `_is_explicit_rejection` (matches the token "rejected") and is
  covered by a test asserting REJECTED.
- One noted behaviour: on a regime-blocked / halted / market-closed
  day the manager is never created, so an UNKNOWN intent from a
  prior day is not reconciled that day — it waits for the next
  submittable run. No new order is placed on a blocked day, so
  nothing is harmed; the alert already fired when the intent went
  UNKNOWN and persists.

### Deliberately NOT done
- No strategy, threshold, cost, or config change. No real orders
  anywhere; all tests offline/deterministic (fake clients only).
- The soak itself is NOT started — that is a separate decision after
  the January gate review. The daily cron still runs `--dry-run` only.

### 2026-11-26 — B14 amendment: calendar lock on the gate reader

User-flagged gap, verified against the code before building: the
reader's only uses of the current time were `generated_utc` report
timestamps — there was NO check comparing today to the window end,
and none of the 27 tests covered it. A window directory already
listing 30 trading days + 40 filings would have read the gate
before Dec 31 (the minimums shortfall only stops insufficient
samples, not a complete-but-unclosed window).

- The lock sits AFTER the minimums check and BEFORE the v4 base
  load, so a locked-out run stops before any score is computed.
  `today < window_end` (UTC dates, manifest `window_end` —
  extension-aware, never `BASE_END`) → exit 2 with a shortfall-style
  report (`reason: "window_not_closed"`, with `window_end`,
  `today_utc`, the met minimums, `gate_read: False`). No gate report,
  no candidate, no evaluations key. `today == window_end` is allowed
  (the window has closed); `today > window_end` is allowed. A window
  failing minimums AND unclosed reports the minimums shortfall (the
  minimums check precedes the lock); the minimums shortfall now also
  carries `"reason": "minimums_unmet"` so the two stop states are
  distinguishable in JSON.
- "Today" is injectable for tests (`main(..., today=...)` accepting
  a date, datetime, or ISO string); the CLI always uses the real UTC
  date, and there is deliberately NO `--today` flag — the lock cannot
  be overridden from the command line. The test harness pins "today"
  to 2027-02-01 (the simulated January-run date, after the latest
  fixture end 2027-01-29) so the lock does not fire on gate-logic
  tests; the lock tests pass their own today.
- Tests (5 new, 32 total in test_b14_gate_reader.py): unclosed +
  minimums met → exit 2, `window_not_closed`, no gate report, no
  candidate; today == window_end → exit 0, candidate v3; today after
  window_end → exit 0; extension window (ext 1, ends 2027-01-14)
  with today 2027-01-10 → exit 2 with the extended end (not Dec 31);
  minimums fail + unclosed → minimums shortfall, lock does not mask
  it. Full suite: **291 passed** (was 286; +5 new).
- Milo verified independently: 32/32 B14 tests; full suite 291/291;
  CLI on the subagent's synthetic window with the REAL UTC date
  (2026-11-27, no injection) → exit 2, `window_not_closed`,
  `gate_read: False`, only the shortfall pair written, no gate
  report, no candidate. The diff was read in full. No gate criterion,
  threshold, or design changed; no real window, holdout, or filing
  touched.

### 2026-11-26 — B15: sizing reservations for open buy orders

The user's check #1 on the B13 report, built next as he directed
("I'd do the sizing fix next"). The daily job stayed in preview
throughout (all live runs through the fake broker in temp dirs).

- `AlpacaLeg.open_orders()` entries now carry `limit_price` +
  `filled_avg_price` (SDK + REST fallback; `_opt_float` helper —
  None when unset, never 0.0). Same fields on the fake leg's open
  orders (`fake_dual_broker.py`); `fake_broker.py` maintains a
  volume-weighted `filled_avg_price` on partial fills and gains an
  idempotent `cancel()` (filled shares stay filled); the file-backed
  fake gains `fill()`/`cancel()` passthroughs that persist across
  subprocess restarts.
- `run_daily` sizing (`strategy_runner.py`) now adds open-BUY
  reservations to `existing_strategy_notional`: remaining = qty −
  filled_qty, priced by `_reservation_price_for_order` — limit first
  (a limit buy can only fill at or below its limit, so the limit IS
  the worst-case cost), then filled average (a market buy has no
  limit), then the run's current last price, then the entry price
  recorded in the strategy state at submit (the normal case, since a
  submitted symbol is deduped out of the candidate list). No price
  is ever invented; an order with no usable price reserves nothing
  and logs a warning (fail-open but visible — the pre-B15 behaviour
  for that order). Filled qty counts once in `paper_positions` at
  market notional; the reservation counts the unfilled part once
  alongside it. Sells never reserve; non-strategy symbols are
  ignored. The data source is reconcile's `_open_orders_for_leg`,
  so sizing and reconcile cannot disagree about what the broker
  holds. The decision log's budget blocks now carry
  `open_buy_reservations` + per-order `buy_reservations` detail.
- Acceptance tests (16 new in `test_b15_sizing_reservations.py`,
  cap = max_deployed 1000, NVDA last 167.26, limit 167.25): (1) two
  buys, one cap — Run 1 buys NVDA (reservation 334.50); Run 2 sizes
  AMD down to 8 shares / 572.88 (334.50 + 572.88 = 907.38 ≤ 1000),
  while the no-open-order control sizes AMD at 13 shares / 930.93
  (334.50 + 930.93 = 1265.43 > 1000 — the cap would have been
  exceeded without the fix). (2) Partial fill counts exactly once —
  1 of 2 shares filled: existing 334.51 = 1×167.26 (filled) +
  1×167.25 (remaining @ limit); the double-count 501.76 is asserted
  against. (3) Confirmed cancellation releases only the unfilled
  portion — existing drops to 167.26 (filled share only), AMD rises
  to 11 shares / 787.71. (4) Open sell reserves nothing — exit path,
  existing 0.0, AMD gets the full cap (13 shares). (5) Regression:
  no open orders → sizing identical to before. Full suite: **315
  passed** (286 B13 + 5 B14 amendment + 8 concurrent filing-delta
  tests + 16 B15).
- Milo verified independently: 16/16 B15 tests; full suite 315/315;
  the diffs were read in full. `entry_price` (the 4th fallback) was
  checked: it is the fill price observed from the leg at submit
  (strategy_runner.py line ~1120), not a target. One test bug was
  caught by the run itself (`intended_notional` uses the ask, last
  close + 0.01) and fixed in the assertion.
- Two B15 observations for the parent, NOT fixed (out of scope) —
  open before the soak: (1) after a cancel/expiry, the startup
  reconcile marks the intent CANCELLED in the intent store but
  nothing feeds that back into the strategy state, so
  `expected_positions` still holds the full qty and the next run's
  end-of-run reconcile trips the drift halt — fail-closed by design,
  but it fires on the ROUTINE case of an unfilled DAY limit order
  expiring at close, so the soak needs a fix or a runbook procedure,
  not just an operator note. (2) The exit branch sells the full
  entry qty without cancelling a working buy limit for the symbol —
  if that buy fills after the exit, the position re-opens.

### 2026-11-26 — exp-filing-delta-v1 (Lazy Prices): DROP

Historical research extension, part 1 (separate research branch
`research-historical`; train period only, 2024-01-02..2026-08-17;
$0 new spend, no LLM calls). Design registered BEFORE any return
was computed (`experiments/exp-filing-delta-v1-design.md`).
Feature: sentence-level fraction of a filing's Risk Factors
sentences with no close match (max token-set Jaccard < 0.50) in
the most recent SAME-form prior filing; strongest changed passage
+ closest prior match saved per filing; missing/incomparable
section -> unknown. Comparison (frozen): v2 Haiku ranking vs the
same ranking tilted by the feature (score_adj = haiku - 0.25 x
(2 x delta_pct_rank - 1)), identical issuers/dates/entry times,
H=5 cohorts, min hold 10d, max positions 60, costs 0/10/20bps.
Horizon 20d, sector-relative (peer-mean — no sector ETFs in the
cached bars). Reconciles with H3 (document-level Jaccard
similarity, veto) and C6 (textual-delta rank, train +48.97%):
sentence-granular, directional, a ranking tilt, not a veto.

- Coverage: 1,166 in-scope filings; known delta 1,035 (133
  issuers, 309 event dates); unknown 131 (current risk missing
  112, no prior same-form 7, prior risk missing 6, no eligible
  sentences 6). IC events 84,721 pairs, 133 issuers, 637 days;
  50 excluded by the boundary rule; 0 no-sector exclusions. Risk
  sentences: median 9, mean 99.9 — 50% of known-delta filings
  have <10 sentences (thin 10-Q sections are the norm).
- PRIMARY (IC change): Haiku +0.0350 (NW t 2.03) vs score_adj
  +0.0224 (NW t 1.25) -> change -0.0126 (paired NW t -2.44;
  issuer-cluster bootstrap 95% CI [-0.0235, -0.0006], 2%
  positive). The tilt HURT the ranking, robustly. Delta-alone IC
  +0.0407 (NW t 2.50) — the OPPOSITE of the frozen Lazy Prices
  hypothesis (consistent with this window being mean-reverting:
  risk expansions follow bad news that then mean-reverts).
- Portfolio @10bps: baseline +53.86% vs experiment +47.64%
  (-6.22pp; block bootstrap 95% CI [-54.9pp, +39.8pp], 39%
  positive). Drawdown improved (-18.05% vs -23.65%), Sharpe
  0.952 vs 0.909 — but the primary failed, so this does not
  save it. Turnover 0.0301 vs 0.0184 (+63%); trades 664 vs 798.
- Sensitivities: remove largest contributor CMG (attribution
  -10.42pp) -> portfolio diff flips to +13.11pp, but the IC
  change stays -0.0119 (the IC harm is broad-based, the
  portfolio harm is one name). Delay entry +1 session -> net10
  falls further to 45.58%.
- Mechanism (passage pairs): the top-delta filings are dominated
  by 10-Q STUB artifacts, not genuine rewrites — a 1-sentence
  "There have been no material changes..." stub scores delta 1.00
  against a differently-worded prior stub, and a full 41-sentence
  risk section scores 1.00 because the prior 10-Q was a 2-sentence
  stub. The feature as frozen measures "did the text change vs
  the prior filing", and for 10-Qs the prior is often a stub.
- Post-hoc diagnostics (labeled, NOT part of the frozen test):
  delta IC on 10-K filings only (YoY, the actual Lazy Prices
  design, n=269) is -0.0219 (NW t -1.59) — the literature's
  direction, but weak and not significant. Restricting to >=10
  sentences on both sides stays positive (+0.0351, t 1.78). The
  10-K-only hint is worth a SEPARATELY registered experiment
  (own frozen hypothesis + minimum-sentence rule), not a reason
  to flip this one's sign after seeing the data.
- JUDGMENT: DROP the feature in its registered form (per the
  frozen decision rule: IC change of the wrong sign, robustly;
  portfolio difference <= 0 after costs with no robustness in
  the sensitivities). Nothing here changes the live ranking, the
  daily runner, or any registered design.
- Verification: Milo re-ran the runner independently to a
  separate out-dir (458s, $0); the re-run JSON matches the
  reported results EXACTLY except run_at_utc/runtime_seconds
  (IC change -0.012628, delta IC +0.040656, net10 53.86%/47.64%,
  LOO +13.11pp, delay 45.58%). Baseline anchor checked: the
  baseline panel reproduces the published v2 train numbers
  (net10 +57.77%, Sharpe 0.931, 120 trades, turnover 0.0166,
  WF 0.604, 4/4 folds) under the single-backtest estimator; the
  3.9pp gap to the cohort-blend table is cohort-averaging, not
  an error. Tests 8/8; full suite 325 passed (with B15/B14/SMA).

### 2026-11-26 — exp-sma50-timing-v1 (50-session SMA): NEITHER

Historical research, train only (2024-01-02..2026-08-17, 658
sessions; $0). Design registered BEFORE any result
(`experiments/exp-sma50-timing-v1-design.md`). Step 0 finding
(verified by Milo against trade_signal.py): ENTRY timing is
REDUNDANT by construction — composite_signal/composite_score
require close > sma_50 for any buy label, and the entry executes
at the next session's open, when the latest completed close IS
that close. The entry gate can never bind: 370 baseline entries
checked, 0 bindings, 0 waits, 0 missed trades (entry counts
0/0/0/0 by construction). Exit timing is genuinely distinct —
the baseline has no stock-level SMA-cross exit (live default:
trailing stop only; backtest: weekly top-5 re-ranking only).
So the experiment is baseline vs EXIT-timing-only, with the
re-entry rule frozen (block clears only on a fresh selection
WITH a positive v2 signal — "strict", the primary; an
"engine-faithful" comparison mode is also reported because the
baseline's own selections include all-zero days) and the whipsaw
definition frozen (close back above its SMA50 within 5 sessions).

- Data (load-bearing): the registered raw cache is UNADJUSTED
  (NVDA -89.9%, CMG -98% split cliffs). The experiment uses a
  fresh split-adjusted Alpaca REST fetch (feed IEX, adjustment
  split), cached separately in .cache/backtest_data_split/; the
  registered cache was never touched. Exclusion rule (>40%
  remaining level shift): exactly 2 excluded — DD (2025-11-03,
  -57.5%, Qnity spinoff) and HON (2026-06-29, -50.8%, Solstice
  spinoff). Universe 131 symbols. Missing opens 0; insufficient
  SMA50 history 0.
- Results @10bps (strict, primary): baseline -7.82% vs variant
  -6.11% (net timing effect +1.71pp; +1.81pp @20bps). Max DD
  -22.26% vs -16.87%. BUT the direct exit-price effect is
  NEGATIVE: 35 losses avoided ($159.25) vs 36 gains forfeited
  (-$164.37), net -$5.12 on a $1,000 book (85 matched exits; 7
  unmatched). The headline gain comes from trading less and
  holding less (turnover 0.2241 vs 0.2333; avg exposure 0.6723
  vs 0.9955), not better exit prices. Whipsaws 49/92 (53.3%).
  Min-hold overrides 64/92. Bootstrap 5th/95th [-$99.72,
  +$81.82] — includes zero.
- Sensitivities (both fail): ex-largest-contributor (AMZN
  +$20.17) -> price effect -$25.29; entries delayed one session
  -> net timing effect +1.71pp flips to -5.16pp.
- Benchmark leg fails: variant -6.11% vs exposure-matched
  benchmark +31.15% (DD -16.87% vs -7.34% at the same 0.6723
  exposure). The drawdown improvement is fully explained by
  lower exposure.
- Walkthroughs: AMZN Jan-Feb 2026 helped (+$20.17 — entered
  2026-01-30 @ $239.95; cross known 2026-02-04 close $232.97 <
  SMA50 $233.57; exited 2026-02-05 open @ $225.00; baseline
  exited 2026-02-06 @ $202.62; Milo verified all four prices
  against the split-adjusted cache). AAPL Apr-May 2024 hurt
  (-$25.75 — textbook whipsaw: exited 2024-05-01 @ $169.82,
  AAPL closed back above its SMA50 the next day and ran to
  $183.36 by May 3; baseline exited 2024-05-28 @ $191.53).
- JUDGMENT: NEITHER entry nor exit timing deserves a future
  prospective test (per the frozen §7 rule: exit timing's net
  effect is positive but thin/misleading, fails both
  sensitivities, and does not beat the exposure-matched
  benchmark). 20-EMA, prior-20-session high/low channel, and
  VWAP are queued as distinct hypotheses (document only).
- Engine finding (separate question, NOT this experiment):
  signal_to_weights selects the top-5 by value even when all
  values are 0 (backtest.py: the positive-only filter applies
  only when a positive exists) — on 247/658 train sessions no
  symbol has a positive v2 signal, and 20 of the 370 baseline
  entries have NO buy signal. Suppressing zero-signal picks is
  a separate engine question.
- Verification: Milo read the design doc in full (decision rule
  §7 unchanged; the §2 two-mode clarification defines the
  primary as the doc-literal rule and adds a comparison — the
  NEITHER judgment follows §7 on the strict variant), verified
  the close > sma_50 requirement in trade_signal.py, verified
  the all-zero picks path in backtest.py signal_to_weights,
  verified the AMZN walkthrough prices against the cache, and
  verified the JSON numbers against the write-up (breakdown,
  bootstrap, sensitivities, benchmark, records incl. the AAPL
  -25.75 record). Baseline reconciliation checked: registered
  close-to-close v2 engine -14.01% @10bps / -25.62% @20bps, DD
  -49.79%/-55.21%, turnover 0.2201, 364 trades (from
  exp-technical-v2.json train); the +6.19pp gap to the open-fill
  baseline (-7.82%) is the overnight-fill effect, as the design
  anticipated. Tests 10/10; full suite 325 passed.
### 2026-11-26 — exp-form4-insider-exit-v1: DROP

Research extension part 2 (user's §2 + §3 spec), train period only
(2024-01-02..2026-08-17), registered BEFORE any return was computed
(`experiments/exp-form4-insider-exit-v1-design.md`). Built by a
subagent, verified by Milo independently (re-ran the runner to a
separate out-dir — the JSON matches the reported results exactly
except run_at_utc/runtime_seconds), committed to
research-historical. $0 spend, no LLM calls, no orders. Command:
`.venv/bin/python scripts/run_form4_exit.py` (58s).

- Question: do unusual insider sales (Form 4, code S, non-derivative
  common stock) identify holdings where an earlier exit improves the
  outcome after costs? Frozen feature: stake fraction sold
  (shares_sold / (shares_sold + shares_owned_following)) at or above
  the 75th percentile of the SAME insider's own prior 12-month
  sales (same issuer/owner/capacity/security, >= 3 known priors,
  only history public by the filing date). Amendments resolve to
  the latest filing; multi-owner accessions excluded (198);
  price-band splits collapse to one observation. First eligible
  action: the first session open strictly after the filing became
  public (acceptance timestamp from the submissions API, or the
  filing-date close as fallback). Baseline = the SMA experiment's
  v2 engine replay (open fills); the variant adds the Form 4 exit
  only, re-entry via a fresh engine selection, freed cash stays
  in cash. Horizon 20d, sector-relative (peer-mean).
- Baseline anchor verified: the empty-trigger run reproduces the
  SMA numbers exactly (net -7.82% @10bps, 370 entries, 365 exits).
- Coverage: 15 bulk quarters 2023q1-2026q3 (155.6 MB, cached in
  .cache/form4/); 39,543 Form 4/4A submissions in scope -> 11,044
  sale observations, ALL with a known stake (0 unknown);
  2,890 unusual (insufficient history 4,781; not unusual 3,373).
  Acceptance timestamps for 9,970/11,044 (90.3%), 1,074 on the
  filing-date fallback. 54 trigger events (18 issuers, 44 event
  dates, 28 insiders; 33 fired, 29 exits). Excluded: never held
  835, filing predates holding 1,915, no first action 86, action
  after window 0. 41 of the 54 triggers (76%) are 10b5-1 plan
  sales — the own-history percentile does NOT separate plan sales
  from opportunistic ones.
- Results (@10bps): baseline -7.82% vs variant -4.57% (net
  portfolio difference +3.25pp; +2.92pp @20bps). Max drawdown
  -22.26% vs -16.67%. Turnover 0.2333 vs 0.2299. Exposure 0.9955
  vs 0.8992. 29 Form 4 exits (21 min-hold overrides, 26 whipsaws
  by the SMA definition — reported for comparability only, weak
  for Form 4 exits).
- Primary (trigger IC): mean daily Spearman IC -0.0423 over 35
  trigger days, Newey-West t -0.57, issuer-cluster 95% CI
  [-0.3502, +0.298] (62.6% of draws negative) — ~0 by the frozen
  DROP clause. The project's evidence bar elsewhere is |IC| >=
  0.30; this is one-seventh of it.
- Direct exit-price effect: +$10.54 on the $1,000 book (14 losses
  avoided $84.10 vs 11 gains forfeited -$73.56); trade-level
  bootstrap 5th/95th [-$61.63, +$74.19]. Portfolio block bootstrap
  95% CI [-10.16pp, +20.84pp] (70.4% positive). Added trading cost
  -$2.24. The +3.25pp is EXPOSURE, not exit skill (the SMA
  pattern): the variant holds less of a negative-return book and
  underperforms its own exposure-matched benchmark by 58pp
  (variant -4.57% vs benchmark +53.68%; baseline underperforms
  its own by 73pp).
- Sensitivities keep the sign but keep the sign of an exposure
  effect, not of a ranking signal: ex-largest contributor (ABBV
  -$24.12) -> +4.99pp, IC -0.0643; exit delayed one session ->
  +5.53pp, 26 exits.
- VERDICT: DROP the feature in its registered form. Judgment-call
  transparency: the frozen rule's DROP clause ("trigger IC is ~0")
  and COLLECT clause ("direction is right but uncertainty too
  wide") overlap when the IC is negative-but-null, and the
  design's Limits section says a null IC with a positive
  portfolio difference is a COLLECT outcome, not a pass — so
  REGISTER was never available. The choice was DROP vs COLLECT.
  The agent operationalized "~0" as |mean IC| < 0.10 OR |NW t| <
  1.0, with precedence DROP > COLLECT > REGISTER, and recorded it
  in the results JSON (decision_rule_note, ic_about_zero: true).
  Milo accepts DROP: the point estimate is 1/7 of the evidence
  bar, the economic gain is exposure rather than exit skill, the
  direct price effect is +$10.54 +/- ~$68, and 76% of triggers
  are plan sales — the feature as defined does not isolate what
  it was supposed to isolate. The honest thread left open is the
  10b5-1-EXCLUDED trigger (a new registration, not a rescue).
- Three real bugs found by the agent's verification, all fixed +
  regression-tested (decision unchanged either way): (a) the
  panels' sessions are 05:00 timestamps while trade entries are
  midnight date strings — a same-session action compared as
  strictly later, so the ICE 2024-04-08 event wrongly became a
  trigger, and exit-session actions were wrongly excluded; (b)
  the fallback first-action returned the filing date's own
  session on 05:00 data (a lookahead error for the 1,074
  fallback observations) — now compares by DATE; (c) event_id
  collisions (same accession/date/owner, different capacity)
  collapsed 2,890 unusual events to 2,620 in the events file —
  the id now includes capacity + security. Net effect of the
  fixes: 52 -> 54 triggers, IC -0.0296 -> -0.0423.
- Also verified by Milo: the timing code (first_eligible_action
  with real timestamps uses each session's ET open strictly after
  the acceptance timestamp; the fallback takes the next session
  by date), the unusual-flag priors (same identity, trans_date
  in [d-365, d), filing_date strictly before, >= 3 priors, 75th
  percentile), the baseline anchor, and the coverage counts in
  the results JSON. 27 new tests in test_form4_exit.py (fixtures
  a-d plus stake math, unusual flag, capacity identity,
  empty-trigger identity vs the SMA baseline, trigger exit +
  strict re-entry, IC sign); full suite 371 passed on Milo's run
  (357 + 4 new Form 4 tests + 10 restored SMA tests — the
  earlier one-off KeyError in test_multi_owner_accession_excluded
  did not reproduce). The SEC moved the 2026q2/q3 bulk files to
  a new path; the downloader tries the new path, then the old.
  Typo'd years (0024/0025/2027-2029) in the bulk data are treated
  as unparseable and counted (3 rows). One Form 4 exit (of 29)
  has no baseline counterfactual price (n_unmatched: 1).
- Queued follow-ups (document only, NOT built): the 10b5-1-excluded
  trigger (most urgent, given 41/54 plan sales); the
  Cohen-Malloy-Pomorski routine/opportunistic calendar rule;
  the purchase (P) entry tilt; 90th-percentile threshold variants.
- Files (research-historical only): experiments/exp-form4-insider-exit-v1-design.md,
  form4_exit.py, scripts/run_form4_exit.py, test_form4_exit.py,
  experiments/results/exp-form4-insider-exit-v1.{json,md,-events.json,-observations.json}.
  sma_timing.py / test_sma_timing.py were restored byte-identical
  from research-historical (the Form 4 replay imports the SMA
  harness); no tracked file was modified by the Form 4 work.
### 2026-11-26 — Finding: 20 (actually 41) of 370 backtest entries have no positive buy signal

Read-only trace, at the user's request (Nov 26, 2026). NO baseline
change. Logged here BEFORE any change so the completed experiments
stay reproducible. Traced by a subagent, verified by Milo (see
Verification below). Full note: /tmp/zero_signal_finding.md;
diagnostics in /tmp (diag_zero_signal.py, diag_count20.py,
diag_split20.py, diag_filing.py, diag_filing_check.py, diag_form4.py,
diag_pairs.py; outputs /tmp/diag_out*.txt, /tmp/f4_out_real,
/tmp/f4_out_supp, /tmp/nosignal_pairs.json).

- (a) INTENTIONAL OR ACCIDENT? — ACCIDENT, an unexamined edge case.
  The rule is `backtest.py` `signal_to_weights` (line 93; guard at
  line 112): `top = valid.nlargest(min(cfg.max_positions, len(valid)))`;
  `if (top > 0).any(): top = top[top > 0]` (comment: "only take
  genuinely positive signals"); `if top.empty: continue`. The guard
  defeats the stated intent exactly on all-zero days: when no top-5
  signal is positive, the filter is skipped and all five zero-signal
  names get equal weight (0.2 each). The `if top.empty: continue`
  is DEAD CODE in the long-only branch whenever any symbol has data
  — the author expected the filter to be able to empty `top`.
  Arrived in the very first commit (5d1c46b) with no design note, no
  justifying comment, no test asserting it; `git log -L` shows nobody
  has ever revisited the guard. No design doc states an
  always-invested rule. Phase 0 diagnosed the behaviour as a DEFECT
  symptom, not a rule (experiments/diagnosis/phase0-diagnosis.md:46):
  "Exposure is 99.8% invested on 99.8% of days, ~5 positions always
  — the system is never in cash and never rests."
- Sharpest fact (measured): ALL 247 all-zero sessions are
  regime-blocked days; ZERO are regime-allowed-but-no-signal. The
  panel is zeroed by the regime mask on blocked days
  (research_runner._regime_mask), so the rule is exactly "the regime
  mask is defeated" — on every regime-blocked day the engine buys 5
  names with zero signal. The picks are alphabetical, not ranked: on
  an all-zero row `nlargest(5)` returns the first five symbols in
  column order — AAPL, ABBV, ABT, ADBE, AEP every time.
- CORRECTION TO THE "20 OF 370" FIGURE: the SMA design doc's 20
  counts only the subset the entry-gate check buckets (prev close
  <= SMA50). The direct count — deciding selection day all-zero —
  is 41 of 370 (11.1%): 20 with prev close <= SMA50 plus 21 with
  prev close above it. The 41 pairs are in /tmp/nosignal_pairs.json,
  clustered on 9 regime-blocked rebalance days (2024-04-22,
  2024-07-25, 2024-08-08, 2024-12-23, 2025-03-03, 2025-11-24,
  2026-02-06, 2026-03-02, 2026-07-24), symbols only AAPL/ABBV/ABT/
  ADBE/AEP.
- (b) DEPENDENCY TABLE — real vs suppressed (diagnostic only, nothing
  rewritten; suppression = the one-line change: apply the positive
  filter unconditionally, plus the same change in
  sma_timing._daily_selection for re-entry selections):
  - SMA baseline (open fills): 41/370 inside. Suppressed: -7.82% ->
    -6.01% @10bps (+1.81pp); -20.50% -> -17.70% @20bps. Entries
    370 -> 332; exposure 0.9955 -> 0.6232; time invested 0.9985 ->
    0.6261 (= the regime-allowed fraction — suppression makes the
    mask finally work).
  - SMA variant (strict): same 41 in its baseline. -6.11% -> -4.75%
    @10bps; net timing effect +1.71pp -> +1.26pp. Verdict NEITHER
    unchanged.
  - Form 4 (same replay): 41/370 in baseline; 3 of the 28 matched
    exits were no-signal entries (ADBE 2024-04-22, AAPL 2024-08-08,
    ADBE 2024-12-23). Suppressed: baseline -7.82% -> -6.01%;
    variant -4.57% -> -1.65%; diff +3.25pp -> +4.36pp. IC FLIPS
    SIGN: -0.0423 (t -0.57) -> +0.0332 (t +0.50), still ~0;
    triggers 54 -> 49; direct price effect +$10.54 -> +$23.03
    (bootstrap still covers zero). DROP unchanged — under
    suppression it is DROP on both clauses (~0 AND wrong sign).
  - Registered v2 train (close-to-close): 42/364 (11.5%).
    Suppressed: -14.01% -> -12.48% @10bps (+1.53pp); -25.62% ->
    -23.08% @20bps. Gate stays FAILED.
  - Registered v2 holdout: 13/46 (28.3%). Suppressed: -3.40% ->
    -3.83% @10bps (-0.43pp). Suppression HURTS on the holdout —
    the no-signal picks won there. Gate stays FAILED.
  - Fresh-validation v4 base: (a) rounds-1/2 construction: train
    103/1057, holdout 26/115. (b) runbook construction: train
    38/339, holdout 9/39. (a) train -25.86% -> -21.30% (+4.55pp);
    holdout -4.33% -> -4.75% (-0.42pp). (b) train +3.69% ->
    +10.72% (+7.03pp); holdout +0.01% -> +1.31% (+1.30pp). Either
    way the January base WILL contain the behaviour unless the
    runbook is amended.
  - Filing-delta: 0 all-zero selection days in either arm (the Haiku
    panel always has a positive score). Only exposure: 10 warm-up
    rows — the cohort ffill's leading days before each cohort's first
    grid day, where the engine buys 60 zero-valued names. Baseline
    +53.86% -> +55.08%; experiment +47.64% -> +48.52%; diff -6.22pp
    -> -6.56pp; trades 798 -> 594. The PRIMARY (IC change -0.0126)
    never goes through signal_to_weights — untouched. DROP unchanged.
  - Everything else via `run_backtest` (the only caller of
    signal_to_weights): Phase 0 diagnosis; evaluate_variants +
    walk-forward folds; round-1/2 diagnostics; r2_confirm.py; LLM
    long-horizon v2/v3 (0/1 selection panels — same warm-up-only
    exposure as filing-delta, not separately quantified);
    verify_sprint.py; cohort loop. All inherit it. The ML ranker
    is not built yet; its January run uses "the same execution", so
    it inherits the behaviour too unless the runbook is amended.
- FLAG — THE JANUARY v4 BASE CONSTRUCTION IS AMBIGUOUS. The runbook
  (Step 4) says both "Same construction as rounds 1/2"
  (`backtest.py` / `r2_panels.py` inputs, `exp-technical-v2` panel,
  long-hold) — construction (a) is the `v4_regime_quality_risk`
  panel, rebalance 1, min hold 1 (verified: it reproduces the
  frozen -4.33%/-8.45% exactly), while construction (b) is the v2
  panel, rebalance 5, min hold 10 (the gate reader's v4_base.json
  `experiment_id: "exp-technical-v2"` supports (b)). The two differ
  by ~7pp on train. This needs resolving before the January run
  REGARDLESS of the suppression question.
- (c) DAILY RUNNER — DOES NOT BEHAVE THE SAME WAY. `run_daily`
  never calls `signal_to_weights` (grep: only backtest.py:156 and
  test_integrity.py reference it). Its selection is per-symbol
  gating, then top-N by a different score: (1) hard regime gate
  first (filters.py:23 `market_regime`; strategy_runner.py:1125):
  `if not regime.ok` -> status `regime_blocked`, zero orders, no
  symbol even evaluated — this is the mask the backtest defeats.
  (2) Per symbol (strategy_runner.py:1325): `if direction ==
  "no_trade"` -> skipped ("no trade signal"). No signal => never
  a candidate. Ever. (3) Further gates: momentum, trend quality,
  63d relative strength, valid quote, `downside_ok`, memory check;
  then (:1339) `if rank["decision_score"] < cfg.signals.min_decision_score`
  (default 10.25) -> skipped. (4) `selected = candidates[:cfg.sizing.target_n_positions]`
  (:1387, default 5). A day with no qualifying symbol yields zero
  candidates and zero orders. So a live/paper run can NEVER enter a
  position with no buy signal — the opposite of the backtest. The
  difference is intentional in the sense that the live loop was
  built as a separate trend engine with its own gates
  (LIVE_DESIGN_ID = "live-trend"), but it was never reconciled with
  the backtest: the backtest that "validates" the signals invests on
  regime-blocked days and on alphabetical zero-signal picks, while
  the live runner it supposedly previews never would. Every backtest
  number is therefore a lower-fidelity preview of live behaviour
  than assumed — the backtest is systematically more invested (time
  invested 0.9985 vs ~0.63 on the same days) and holds 41 positions
  the live runner would never take.
- (d) RECOMMENDATION — a baseline change needing a NEW REGISTRATION,
  not a silent bug fix. Suppressing zero-signal picks changes every
  registered number it touches (v2 train +1.53pp, SMA baseline
  +1.81pp, Form 4 baseline +1.81pp AND its IC sign, January v4 base
  +1.3 to +7.0pp depending on construction), and it changes the
  engine's semantics (the regime mask becomes a real off-switch;
  time invested 0.9985 -> ~0.63). That is a different strategy, not
  a typo correction. But it is also the behaviour the live runner
  already implements, so the honest framing is "align the backtest
  with the live engine's stated rules", registered as a new
  experiment (e.g. `exp-technical-v3`: v2 panel + positive-only
  selection), with the January v4 base recomputed under the same
  rule if adopted. WHAT WOULD HAVE TO BE RE-RUN: the v2 train/
  holdout numbers, the SMA baseline + variant (NEITHER stands,
  numbers move), the Form 4 baseline + variant (DROP stands, IC
  flips sign), the filing-delta portfolio comparison (IC primary
  untouched; diff -6.22 -> -6.56pp), the round-1/2 v4 base numbers,
  and — most importantly — the January fresh-validation v4 base,
  whose (a)-vs-(b) construction ambiguity must be resolved first
  regardless. The frozen holdout must not be re-tuned against; a
  re-run under the new rule is a new registration with its own
  design doc. The live runner needs no change. One related decision
  for the same moment: the suppression also removes the 10 warm-up
  rows in the cohort loop (filing-delta trades 798 -> 594) — if the
  cohort machinery is kept, its warm-up handling (ffill from an
  empty selection) deserves the same explicit rule rather than
  inheriting it from signal_to_weights.
- Milo's verification (Nov 27, 2026): read `backtest.py`
  signal_to_weights lines 93-130 in full (the guard and the dead
  `if top.empty: continue` are exactly as reported); read the
  /tmp/zero_signal_finding.md note and /tmp/nosignal_pairs.json
  (41 pairs, 9 entry dates, symbols only AAPL/ABBV/ABT/ADBE/AEP);
  confirmed the SMA design doc's "20" is the prev-close-<=SMA50
  bucket (line 79) while the direct all-zero count is 41; confirmed
  the daily-runner divergence (no signal_to_weights call in
  run_daily; regime gate at strategy_runner.py:1125, no_trade skip
  at :1325, decision-score floor at :1339, selection at :1387);
  confirmed the runbook Step 4 ambiguity (line 93-94 carries both
  "Same construction as rounds 1/2" and "exp-technical-v2 panel,
  long-hold"; the gate reader requires experiment_id
  "exp-technical-v2"); read the agent's diagnostic outputs
  (/tmp/diag_out*.txt, /tmp/f4_out_real, /tmp/f4_out_supp): the
  REAL runs reproduce the registered numbers EXACTLY (SMA baseline
  -0.0782 / 370 entries / 365 exits; v2 train -0.1401 / 364 entries;
  Form 4 real base -0.0782 / variant -0.0457 / IC -0.0423 / 54
  triggers), and the suppressed runs are as reported (SMA baseline
  -0.0601 / 332 entries / 0 no-signal entries; Form 4 suppressed
  base -0.0601 / variant -0.0165 / IC +0.0332 / 49 triggers, decision
  DROP). Verification boundary, stated plainly: the code facts, the
  mechanism, and the reproduction evidence were verified by Milo;
  the suppressed-replay numbers are the agent's diagnostics, read
  directly from its output files and not independently re-run by
  Milo. No baseline change was made. The B16-correction subagent
  was running in the same tree while this trace ran; the line
  numbers above are as read Nov 27, 2026 and may shift when it
  lands (the selection logic quoted is unaffected by it).


### 2026-11-27 — 10-K-only filing-delta hypothesis registered (not run)

`exp-filing-delta-10k-only-v1` registered as its own hypothesis, kept
separate from exp-filing-delta-v1's DROP (user instruction Nov 26,
2026). Design doc: experiments/exp-filing-delta-10k-only-v1-design.md.
Frozen: 10-K filings only, YoY vs the prior-year 10-K (the actual
Lazy Prices design); minimum-sentence rule (>= 10 sentences on BOTH
the current and prior risk sections); same tilt (0.25) and cohort
machinery as the parent; train only; primary = IC change (experiment
minus baseline) with paired NW t + issuer-cluster bootstrap.
Motivation (post-hoc, from the parent's results — NOT evidence for
this run): 10-K-only delta IC -0.0219 (NW t -1.59, n=269, n=611 days),
the literature's direction, weak; the >=10-sentence cut stayed
positive (+0.0351, t +1.78). A train-only pass carries a
multiple-comparison discount (the same window already pointed this
way) that must be stated in the results. Decision rule: DROP if the
IC change <= 0 or the net return difference <= 0 @10bps; COLLECT if
the direction is right but the CIs include 0 / a sensitivity flips /
< 10 known filings; REGISTER FOR A PROSPECTIVE TEST only if the IC
change is positive with the CI excluding 0 AND the net difference is
positive @10bps AND both sensitivities keep the sign AND >= 10 known
filings. NOT RUN — awaiting the user's go-ahead. $0 spend; no LLM calls.

## exp-technical-v3 train-only comparison (Dec 1, 2026 01:50 EST)

**RUN (registered Nov 29, 2026; user-approved train for development).** v3 = the v2 panel + positive-only selection. Implemented WITHOUT changing the baseline: new `positive_only` flag on `BacktestConfig` (default False) + threaded through `evaluate_variants` (non-stop-aware path only; the stop-aware path does not call `signal_to_weights`). When set, `top = top[top > 0]` is applied UNCONDITIONALLY in `signal_to_weights` (the `if (top > 0).any()` guard is dropped), so a selection day with no positive signal yields NO positions that day. Default (flag off) preserves the original guard exactly — proven two ways: (1) the baseline re-run reproduces the registered v2 train numbers EXACTLY (see below); (2) 3 new unit tests in `test_v2.py` (default takes the top 5 on an all-zero day; positive_only yields no positions on an all-zero day and only the positive names on a mixed day; `evaluate_variants` threads the flag).

**Cache coverage (re-verified before running; NO refresh needed):** `.cache/backtest_data/` has 134 symbols, 971 rows each, all spanning 2023-01-03..2026-11-13. 0 files missing the train start (2024-01-02), 0 missing the train end (2026-08-17), 0 missing the SMA-200 lookback (start after 2023-03-01). The baseline cache was NOT written and no separately versioned cache was needed.

**Baseline reproduction (registered v2 execution, rebalance_every=5, min_hold_days=5):** v2 re-run reproduces the registered train numbers EXACTLY — @0bps -0.61%, @10bps -14.01%, @20bps -25.62%, 364 trades, max DD -49.79% @10bps / -55.21% @20bps. All four reproduction checks True.

**Train comparison — v3 train, registered execution (rebalance 5 / min-hold 5) — PRIMARY:**
- @0bps: v2 -0.61% -> v3 -0.45% (+0.16pp), trades 364 -> 324.
- @10bps: v2 -14.01% -> v3 -12.48% (+1.53pp), trades 364 -> 324.
- @20bps: v2 -25.62% -> v3 -23.08% (+2.54pp), trades 364 -> 324.
- No-position days: v3 holds no positions on 251 of 658 train days; on 250 of those, v2 is invested (v3 sits out while v2 holds).
- **Diagnostic REPRODUCED:** the design doc's already-observed diagnostic (v2 train suppressed -14.01% -> -12.48% @10bps, +1.53pp) is reproduced EXACTLY by the re-run (v3 @10bps = -0.1248).

**Train comparison — v3 train, construction (a) sensitivity (rebalance 1 / min-hold 1) — SECONDARY:**
- @0bps: v2 +22.04% -> v3 +24.45% (+2.41pp), trades 1202 -> 1112.
- @10bps: v2 -24.68% -> v3 -20.37% (+4.31pp), trades 1202 -> 1112.
- @20bps: v2 -53.54% -> v3 -49.07% (+4.47pp), trades 1202 -> 1112.
- No-position days: v3 flat 248 days; flat while v2 invested 247 days.
- **The baseline under construction (a) does NOT reproduce the registered -14.01%** (it is -24.68% @10bps). This is expected and reported, not hidden: the registered v2 that produced -14.01% used rebalance_every=5, min_hold_days=5 (run_v2_backtest.py V2_CFG), while the design doc / task label the execution "construction (a)" (rebalance_every=1, min_hold_days=1). The two labels do not match. The registered execution is therefore the primary comparison (the only one under which the diagnostic can be checked); construction (a) as labeled is the secondary comparison. A rebalance_every=1, min_hold_days=1 v3 is a different execution, not a reproduction of the registered v2.

**No claim of improvement.** Both executions are still negative at 10bps and 20bps (v3 is less negative than v2 on train, but train-only). The holdout was NOT run and is NOT reported as a v3 result (the holdout observation, -0.43pp, is already recorded as a diagnostic in the design doc). Any adopt/keep decision needs genuinely unseen data and is the user's call. January's base and gates are UNCHANGED; the January v4 base keeps the original guard.

**Labels (user, Dec 1 02:02 EST):** every historical result is linked to its EXACT settings, with the settings in the labels — "v3 train, registered execution (rebalance 5 / min-hold 5)" vs "v3 train, construction (a) sensitivity (rebalance 1 / min-hold 1)". The labels are in the design doc (new Train results section, each result stating panel, rebalance interval, min hold, cost convention, output file `experiments/results/exp-technical-v3-train.json`), the registry entry, the results JSON (regenerated by re-running the comparison script; all numbers verified identical to the committed JSON — only the labels changed), and the PROGRESS.md headings above. v3 stays experimental; January's baseline is frozen and unchanged. Labelling commit local `c103b09`, remote `3170fb2` (tree diff empty).
**Logging:** Sheet row 240 (verified by read-back); research registry entry added (now 46 lines); PROGRESS.md (research branch); daily log Dec 1. Full research test suite: **373 passed, 0 failed** (was 372 passed + 1 failed; the 1 failure was a PRE-EXISTING December-rollover bug in `test_r2.py::test_gpt_score_parses_reply_and_logs_usage` — it hardcoded the ledger month key "2026-11" while the provider keys by the current UTC month, now "2026-12". Verified pre-existing by running the test on the clean tree with my changes stashed — it failed identically. Fixed by computing the month key dynamically, mirroring the same fix already applied on agentic-p0. Test-only fix, no production code change, unrelated to v3). Commit local `193932b`, remote `7496369` (tree diff empty).

## exp-adaptive-ranker-v1 Phase 1 — coverage audit, timing test, preregistration, comparison (Dec 1, 2026)

**User-approved Phase 1 brief (Dec 1 02:26 EST; three messages as one brief).** Simulation only, research-historical. No broker access, no dataset purchase. Stop after the replay + report; shadow scoring NOT started (separate decision after review).

**Coverage audit (step 1; no returns inspected).** Development period 2024-01-02..2026-08-17: 658 trading days, 133 distinct issuers, 658 usable dates, 0 excluded dates. All 133 symbols eligible on every usable date. Regime-allowed 411 (62.5%), regime-blocked 247 (37.5%). Retraining cycles evaluable NOW: 13 full 20-session cycles (evaluation 2025-08-01..2026-08-17, 262 sessions). Backward extension Tier 1 (today's 133-symbol list, bars cached to 2023-01-03): earliest usable decision date 2023-10-18 (SPY SMA-200 formed); 51 usable dates (2023-10-18..2023-12-29), 23 regime-allowed; gain if used as extra training data +51 dates, ~6,783 candidate rows. LIMITATION: today's list only — survivorship-biased; NOT used in the main comparison, kept separate. Haiku scores in 2023 thin (94 scored filings, earliest 2023-09-27). Tier 2 (survivorship-free, incl. delisted): NOT feasible free from this environment (Stooq/Yahoo bot-blocked/rate-limited; EDGAR dataset covers only the 133 current tickers). UNVERIFIED $0 lead: Alpaca inactive assets (~19,253) + bars to last trade, per a third-party proposal — not verified (no key in this worktree). PAID: Norgate Platinum $630/yr (12-mo) / $346.50/6-mo (delisted back to 1990 + PIT constituents); FinzData $575 once + $19.95/mo. RECOMMENDATION: do NOT buy a dataset for Phase 1. Full numbers: `experiments/results/exp-adaptive-ranker-v1-coverage.json`. (Note: an early coverage run reported 657 days — a date-boundary bug: bar timestamps carry a 05:00 UTC wall time, so a `<= '2026-08-17'` midnight filter silently dropped 2026-08-17 05:00. Fixed by normalizing indices to date-only; the correct count is 658. The v3 driver worked around the same issue with a +1-day slice end.)

**Timing test (step 2; built FIRST, before the dataset builder; PASSED).** `test_adaptive_ranker.py`, 6 tests. The timing test perturbs all prices after 2025-06-30 (seeded noise on post-cutoff log-returns) and rebuilds everything: for decision dates <= 2025-06-30 the features, eligibility, baseline score, and (where the label is fully known by the cutoff) the labels are unchanged; a Ridge fit on rows available by the cutoff is unchanged; predictions for dates <= the cutoff are unchanged. Sanity: post-cutoff features DO change, so the test has power. Two fixes during the test build, both documented: (1) the perturbation now forces ratio = 1.0 exactly before the cutoff (the log/exp round-trip is not bit-identical, ~1e-14 noise, which failed an exact-equality assertion — the test now uses atol 1e-12 / rtol 1e-9, far below any real leak signal of ~1e-2); (2) the Spearman IC helper computes ranks manually + Pearson (pandas' method='spearman' needs scipy, which is not installed). Also: restart reproducibility (training set keyed by (decision_date, symbol), deduplicated — rebuilding gives the same set, merging two builds cannot double-count); per-row label-end rule; Ridge matches `r2_panels.ridge_fit_predict`; the 20-session update schedule (14 updates); all Phase 1 decisions marked `reconstructed_replay`.

**Learning dataset (step 3).** Module `adaptive_ranker.py`. One row per (decision date, symbol), 658 x 133 = 87,514 rows, all with complete labels, all eligible. Label: 20-session excess return vs SPY from close[d+1] to close[d+21] (ENGINE-ALIGNED — the engine earns returns from the close after the decision, its 1-bar lag; H5 used close[d] -> close[d+20], one day earlier), rank-transformed per day; label_end = d+21; a row is trainable iff label_end <= the update date (per-row rule). Features (8, all point-in-time): haiku (carried fwd, filing_date <= d), c6 textual-delta rank, z_rvol_20, z_ret_63, z_mom_126_21, z_drawdown_63, z_rsi_14, sim1a (Item 1A Jaccard, 1.0 = no change). Eligibility: all five technical features non-NaN. Regime mask is NOT a feature; applied identically to A/B/C at the signal stage. Pick/skip reasons (REPLAYED from the v2 selection logic, replicating `signal_to_weights` incl. its all-zero fallback — which never fires: on regime-allowed dates there is always >= 1 positive v2 signal): selected_top5 2,046; skipped_not_top5 3,961; skipped_not_strong_up 48,632; skipped_trend_quality_below_4 24; skipped_regime_blocked 32,851; selected_top5_zero_signal 0; skipped_zero_score 0; skipped_no_features 0.

**Preregistration (step 4; BEFORE any return was inspected).** Design doc `experiments/exp-adaptive-ranker-v1-design.md` + registry entry (now 47 lines). Frozen: evaluation 2025-08-01..2026-08-17 (262 sessions); initial training rows label_end <= 2025-08-01 -> decision dates 2024-01-02..2025-07-02, 376 sessions, 50,008 rows (the nominal signal window was 2024-01-02..2025-06-30, 374 sessions; the per-row label-end rule extends the included decisions 2 sessions further, to Jul 2 — the rule, not the nominal window, governs); retraining every 20 sessions, 14 update dates (2025-08-01 .. 2026-08-14); model Ridge lam=10 (same as H5); scoring `run_backtest`, max_positions=5, rebalance_every=1, min_hold_days=1, long-only, $1,000, costs 0/10/20bps PER-LEG. Reserved windows untouched (frozen holdout, fresh window, Feb-Mar 2027 challenger). Deferred, NOT tried: Ridge+GBDT+Haiku ensemble; forward P/E/PEG; rolling-window retraining; other cadences. Dropped: none yet.

**Comparison (step 5).** Runner `run_adaptive_ranker_comparison.py`. Predictions for B and C saved BEFORE scoring (34,846 rows each: 262 dates x 133 symbols; B 1 version, C 14 versions; train_rows 50,008 -> 84,588). Results (`experiments/results/exp-adaptive-ranker-v1.json`):
- A (composite v2): @0bps +10.18%, @10bps -11.72%, @20bps -29.28% (Sharpe +0.523 @0bps; turnover 0.8458; 559 trades).
- B (frozen Ridge): @0bps -35.41%, @10bps -41.47%, @20bps -46.96% (Sharpe -1.076 @0bps; turnover 0.3756; 251 trades).
- C (retrained Ridge): @0bps -36.53%, @10bps -42.03%, @20bps -47.06% (Sharpe -1.092 @0bps; turnover 0.345; 231 trades).
- Baselines (no cost): SPY buy-and-hold +24.28%, equal-weight universe +26.25% — all three versions underperform the market.
- **KEY: C does NOT beat B after costs — C-B = -1.12pp @0bps, -0.56pp @10bps, -0.10pp @20bps. Retraining HURTS (slightly) at every cost.**
- Top five: C differs from B on 127/189 regime-allowed dates (67.2%); when different, 3.01 of 5 names change (mean 2.02 overall). Retraining changes the top five OFTEN and SUBSTANTIALLY, but those changes HURT.
- Attribution (1-bar lag): @0bps differed days -0.0155, same days +0.0000 (exactly 0, confirming the attribution — when the top five are the same, the gross return is identical); @10bps differed -0.0099, same +0.0024 (C's lower turnover saves costs on same days); @20bps differed -0.0043, same +0.0048. (Same-day differences are cost-only: the cost on day t depends on the weight change from day t-1, which can differ even when day t's weights are identical.)
- Concentration @10bps: the 2026-06-17 retraining block contributes +0.0734 to a total C-B daily-diff sum of -0.0075 (979% of |total|) — most of the (positive) benefit is concentrated in ONE block; excluding it, C is worse by ~8pp. By quarter @10bps: Q3-2025 +0.0349, Q4-2025 -0.0299, Q1-2026 -0.0526, Q2-2026 -0.0149, Q3-2026 (partial) +0.0550.
- Ranking quality: mean per-date Spearman IC B -0.0243, C -0.0280 (262 dates) — BOTH NEGATIVE; the Ridge (frozen and retrained) is slightly ANTI-predictive on this window, and retraining makes it marginally more negative.
- **VERDICT: EXPLORATORY.** On this replay, updating the model does NOT help and the ML ranker (Ridge, these 8 features) is far worse than the existing composite ranking (A beats B by +45.6pp @0bps, +29.8pp @10bps). This does NOT prove ML can never work — one evaluation window (a strong bull market, SPY +24%) and one model/feature set. Stronger evidence comes from read-only shadow predictions on genuinely new dates (Phase 2, NOT started; separate decision after review). No adoption; no promotion decision.

**Test-suite note:** the full research suite is **395 passed, 0 failed** (6 new adaptive-rank tests included). Before the fix it was 394 passed + 1 failed; the 1 failure was a PRE-EXISTING December-rollover bug in `test_llm_phase2.py::test_already_spent_usd_reads_ledger_plus_off_ledger_validation` — it hardcoded the ledger month key "2026-11" while the provider keys by the current UTC month, now "2026-12" (same bug the v3 subagent fixed in `test_r2.py`). Fixed by computing the month key dynamically (test-only fix, no production code change). (The v3 run reported 373 passed; the current collection is 395 tests — the difference is not itemized here and is not attributed to this work beyond the 6 new adaptive tests.)

**Logging:** Sheet rows 244 (coverage audit) + 245 (comparison), both verified by read-back; registry entry updated to `completed_exploratory` (47 lines); PROGRESS.md (research branch); daily log Dec 1. Commit local `5e0cdc8`, remote `1b7cd06` (tree diff empty).

## Adaptive Ridge experiment CLOSED as completed exploratory + universe limitation recorded (Dec 1, 2026 23:05 EST)

**Closure (user decision, Dec 1, 2026 22:55 EST, choice (a)).** The adaptive Ridge experiment (`exp-adaptive-ranker-v1`) is CLOSED as completed exploratory. No promotion. No shadow run. The saved predictions (B and C CSVs) and the timing tests (`test_adaptive_ranker.py`, 6 passed) are KEPT. Constraints: do NOT tune the model, do NOT reverse its scores, do NOT try another retraining cadence on these dates in response to this result. Any follow-up on a different model, feature set, or cadence is a separately recorded experiment. The result stands (C−B negative at 0/10/20bps; Ridge anti-predictive on this window; A beats B by +45.6pp @0bps).

**Universe-selection / historical-membership limitation (recorded Dec 1, 2026, user clarification).** The 133 issuers are `config.DEFAULT_SEED_SYMBOLS` — a hardcoded tuple of 133 large-cap US tickers in `config.py`, spanning all 11 GICS sectors, with NO documented selection criterion in the repo (no "largest N by market cap as of [date]", no point-in-time index membership). It is a fixed seed list defined when the project was set up (2026). SPY is not in the list (it is the benchmark). Historical membership was NOT verified as of each date: the replay treats all 133 as eligible on every usable date, and eligibility is purely data availability (all five technical features non-NaN). No listing-date check, no point-in-time index-membership check. Verified Dec 1: all 133 have bars from 2023-01-03 onward (no first bar after 2023-01-10; no missing files), so price coverage is complete — but complete price coverage establishes PRICE COVERAGE ONLY, not that these 133 names would have been selected at the time. Consequences: (a) survivorship bias (only names that survived to 2026); (b) selection bias (the 2026 list applied backward to 2024 dates). This limitation applies to the whole research program (ranker training, backtests, v3 train, PIT fundamentals panel, this adaptive replay), not only to this experiment. Labelled in the design doc (new "Universe selection and historical-membership limitation" section + "Closure" section), the registry entry (`closure` + `universe_limitation` fields), and Sheet row 246. No rerun or dataset purchase needed.

**Logging:** Sheet row 246 (verified by read-back); registry entry `exp-adaptive-ranker-v1` updated (47 lines); design doc updated; daily log Dec 1. Commit local `fca6671`, remote `c6deeff` (tree diff empty).

## Attribution of the composite replay + setup-expiry feasibility (user, Dec 4, 2026 14:00 EST; subagent analysis, verified by Milo from the code)

**CORRECTION — the regime gate does not take the portfolio to cash.** The prior summary's "189 of 262 (72.1% invested, 73 flat)" is WRONG for the A arm. The mask zeroes the signal (`panel.where(regime, 0.0)`), and `signal_to_weights` treats an all-zero row as valid: `row.dropna()` is non-empty (zeros are not NaN), `nlargest(5)` takes the first five alphabetical symbols (AAPL, ABBV, ABT, ADBE, AEP) at 20% each, and the `(top > 0).any()` guard does not fire (all zeros). The 1-bar lag carries them into the next day's holdings. Measured from the held weights: **invested 261 of 262 days, flat 1** (2025-08-01, the first day, from the lag). On 63 of the 73 blocked days the holding is exactly the alphabetical five; the other 10 hold the prior allowed day's real top 5 via the lag. Longest blocked stretch: 48 sessions (2026-02-27..2026-05-06) holding the alphabetical five continuously. This is the documented zero-signal fallback (41 of 370 entries in the v2 train run); the daily runner does NOT share the behaviour. **Implication:** the January fresh-validation base (v4, same mask) will also hold the alphabetical five on regime-blocked days in the fresh window, not cash — the gate is frozen, but its reading changes.

**Decomposition (log space, closes exactly: market +0.2331 + selection −0.1362 + timing 0.0000 = A +0.0969):** market (EW universe) +26.25%; selection −0.1362 log (alphabetical-held days −0.1940: A −12.1 vs EW +7.3 on the same days; real-pick days +0.0579: A +21.8 vs EW +16.0 — the genuine picks BEAT the average stock); timing 0.0000 (no flat days); turnover 221.60 total, avg daily 0.8458, 559 entries, avg hold 2.33 days; costs @10bps paid 22.16% of initial equity, drag −21.90pp (+10.18% → −11.72%); @20bps paid 44.32%, drag −39.46pp (→ −29.28%). Concentration: AMAT +0.1173 alone exceeds total gross +0.1150; top 5 names 252% of gross; Q4 2025 supplied +8.44 of the +10.18 total. The "if alphabetical days had been flat" +24.3% is labelled arithmetic only, NOT a tested design. Reproduction EXACT on every saved aggregate before the series were used.

**Feasibility verdict:** (1) close-based expiry (entry close vs signal close, or sessions elapsed) CAN be fairly tested AFTER one framework change — an **opportunity ledger** (every top-5 selection recorded with entry decision + reason; subsequent returns scored for every opportunity whether entered or not). Currently skipped entries are invisible and missed winners uncounted, biasing any comparison in the rule's favour. No new price data needed for this form. (2) Intraday-order rules (which level was touched first inside a day) CANNOT be tested with current data: there is NO intraday/minute-bar/quote-history/trade-tape data in the repo (verified by search; daily OHLCV only). Daily highs/lows cannot establish order within a day. Necessary data: minute-level bars or timestamped quote/trade history for the 133 symbols; whether Alpaca's current plan covers historical minute bars is UNVERIFIED. (3) Fill-dependent and live-limit-price rules also CANNOT be tested (backtest assumes always-filled at the next close; the live loop's passive limits may not fill — a pre-existing gap, independent of any expiry rule). Fixed-universe limitation applies throughout.

**Next (user's call):** bring the colleague's annotated example and skipped example. If the rule is close-based, build the opportunity ledger first, then test. If it is intraday-order/fill-based, obtain minute bars or quote/trade history first. Do NOT run a variant before the ledger exists.

**Logging:** Sheet row 282 (verified by read-back); research registry entry `attribution-composite-replay-v1` (48 lines); report `experiments/attribution-composite-replay-v1.md` + scratch scripts/series in `experiments/attribution-composite-replay-v1/` (committed + pushed, research local `30d13c4` / remote `21c5e80`).

## Backtest engine checks (Astra relay, Dec 4, 2026 14:14 EST) — BOTH REPRODUCED, no fix implemented

The user clarified the relayed message is FULLY ChatGPT/Astra, not his instruction. Both fixtures were reproduced by running the actual engine (`backtest.run_backtest`).

**Fixture 1 (entry timing) — REPRODUCED.** Signal Mon close $100; Tue closes $120, then flat; zero fees. Engine returns **0.00%**; a next-open buyer earns **+20.00%**. The 20% Mon→Tue move sits in `fwd_ret[Mon]` = +20%, multiplied by `held_w[Mon]` = NaN (no prior signal), so it is lost. The signal's weights (held Tue) are multiplied by `fwd_ret[Tue]` = 0% (Tue→Wed, flat). **The engine credits [Tue close, Wed close], NOT [Mon close, Tue close] and NOT [Tue open, Tue close].** Mechanism: `_lag_weights` shifts target_w by 1 and `gross_ret = held_w * fwd_ret`, so weights decided at t earn the return from t+1 to t+2, skipping the t to t+1 move. The `_lag_weights` comment says "returns earned on day t+1 are multiplied by weights decided at t" — the code does not do that.

**Fixture 2 (capital limits) — REPRODUCED.** $100 fully invested in A; while A is locked (min_hold_days=5) the target switches to B. Before: A=$100, B=$0, holdings=$100, cash=$0, exposure 100%. After (3 switch days): **A=$100 AND B=$100, holdings=$200, cash=−$100, exposure 200%.** On lock expiry exposure returns to 100% (B only). Mechanism: `_enforce_min_hold` restores a locked symbol to its previous day's weight without reducing the new symbol — no normalization / no capital constraint.

**Impact (preliminary, from the code):** the timing path is in the core engine — EVERY backtest via `run_backtest` uses it (v2, v3, H3, H7, adaptive ranker, filing-delta, Form 4, fundamentals challenger); how much each result would change under a corrected lag is UNKNOWN until the corrected engine is run. The min-hold path: only the v2/v3 train REGISTERED execution (rebalance 5 / min-hold 5) uses min_hold_days > 1. Construction (a), the adaptive ranker, and the January fresh-validation base all use min_hold_days=1 (no-op) — verified on the A arm weights: max row-sum exactly 1.0, zero days over 100%. Whether the min-hold restore actually fires in the rebalance-5/min-hold-5 runs is UNVERIFIED.

**No fix implemented.** The regression tests + versioned correction + impact quantification need the user's explicit decision, because a timing correction would change every backtest result and the January base. Original results and frozen windows preserved as-is. Evidence: `experiments/backtest-engine-checks-v1/` (committed + pushed, local `7a977f4` / remote `3b043ab`).

**Logging:** Sheet row 283 (verified by read-back); research registry entry `backtest-engine-checks-v1-astra-reproduction` (49 lines).

## 2026-12-04 — Backtest engine correction v1 (versioned fix + rerun of affected development results)

User authorized the versioned correction Dec 4, 2026 14:28 EST ("Yes, implement the versioned correction"). Subagent implementation; VERIFIED by Milo (legacy reproduction exact everywhere before any corrected figure was used; backtest.py diff empty; full research suite 405 passed, 0 failed, was 395 + 10 new tests).

**The correction.** New `backtest_v2.py` (`run_backtest_v2`, `EXECUTION_VERSION = "v2"`), taking opens + closes. Legacy `backtest.run_backtest` UNCHANGED. TIMING: a signal at day t's close enters at day t+1's OPEN — entry day credits only the intraday move (close−open)/open; continuing days credit close-to-close. Implemented by splitting each day's weight per symbol into continuing (min of today/yesterday, close-to-close) and newly-entered (the increment, intraday only) — NOT a shift removal, so a new buyer is never credited with the overnight gap. Both timing cases tested: $100 open → $120 close earns 20%; $100 close → $120 open, flat session earns 0%. CAPITAL: `_enforce_min_hold_v2` reserves locked holdings first, available cash = gross_leverage − locked, new positions funded only from available cash (scaled proportionally, 0 if none); `_verify_capital` asserts row-sum ≤ gross_leverage and cash ≥ 0 on EVERY session. In the $100 fixture A stays $100, B stays $0 until the lock releases. Costs stay per-leg on weight changes.

**Reruns (train window only, 2024-01-02..2026-08-17; frozen holdout, fresh window, and Feb–Mar 2027 challenger window NOT read/rerun/retuned).**
- v3 vs v2, REGISTERED execution: v3−v2 +0.16/+1.53/+2.54pp legacy → −2.66/−0.78/+0.68pp corrected @0/10/20bps. **CONCLUSION CHANGED — v3 no longer beats v2 at 10bps on the registered execution.** Construction (a): v3−v2 −2.51/+0.97/+2.21pp corrected — mixed. Legacy days over budget: 0.
- Adaptive ranker: A +10.18% → +4.84%, B −35.41% → −22.77%, C −36.53% → −25.51% @0bps. **Conclusions UNCHANGED** (retraining still loses, gap widens to −2.74pp @0bps; A still far ahead; label caveat: Ridge trained on the legacy-aligned label, so corrected B/C hold stale predictions).
- H3 train: +89.52% → +52.52% @10bps. **CONCLUSION CHANGED — train bar FAILS apples-to-apples** (vs corrected anchor v3 +57.93%, H3 is −5.41pp, bar requires ≥ +2pp; legacy it beat the base by +4.04pp). Legacy H3 ran 457/658 days over budget (max row-sum 2.00) — much of its legacy train return was earned on capital that did not exist.
- H7 train: +64.06% → +65.37% @10bps. **UNCHANGED** (absolute bar >40%, WF 3/4 still cleared; legacy 395/658 days over budget, max 1.60).
- Event studies (separate): filing-delta v1 net −6.22pp → −4.19pp, DROP STANDS (IC −0.0126 recomputed exactly); 10k-only net −28.33pp → −24.32pp, DROP STANDS (IC +0.0084 recomputed exactly). Form 4 and SMA50 never call `run_backtest` (verified by grep) — nothing to rerun. Fundamentals challenger is design-doc only; must use v2 when run.
- Corrected days over budget: 0 EVERYWHERE, max row-sum 1.0, 0 open fallbacks. Holdout numbers (H3 +4.25%, H7 +42.54%) NOT rerun — frozen.

**Needs the user's review (report §7):** (1) H3 January candidacy — holdout PASS stands as recorded but the train-side justification is gone; proposal recommends keeping it with the train-bar failure disclosed and letting the fresh window judge it, dropping it as the alternative. (2) The January proposal — one consistent (corrected) execution convention for benchmark + candidates; what must be re-registered (base construction, gate reader, runbook) and what stays frozen (windows, criteria, minimums). NOTHING in §7 has been applied.

Report: `experiments/backtest-engine-correction-v1.md` (TLDR first) + drivers/outputs in `experiments/backtest-engine-correction-v1/`. Sheet row 284; registry `backtest-engine-correction-v1` (50 lines). Commits: this entry + `backtest_v2.py` + `test_backtest_v2.py` + report + rerun outputs.

## 2026-12-05 — Learning note: "Agents are a waste of time" (Van Clief reel) + the Anthropic skills argument

User shared the reel in the main chat (Dec 5); triaged to ATS. Filed as `experiments/learning-agents-vs-folders-v1.md` — learning material only, NOT a build instruction. Verified: the reel is real (Van Clief @lostandlucky, Dec 5, 2026); the Anthropic source is the Zhang/Murag talk "Don't Build Agents, Build Skills Instead" — the point is to stop building a NEW agent for every job and use skills (folders with SKILL.md) inside one general agent, NOT that agents are dead. The ICM paper (Van Clief & McDermott, arXiv:2603.16021, Mar 2026) replaces framework orchestration with filesystem structure (five layers, "ORDER IN NAMES · STATE IN FILES"); its own authors admit no controlled evidence it beats one long chat. ATS relevance: ATS is already harness-first (one runner + registered experiments + frozen holdouts + deterministic engine + paper-only), so the critique does not obviously bite the live loop — but it is the right lens for the next multi-agent build proposal (ask first whether a folder + a script would do it). The NVDA/MU correlation overlay (Dec 4) is the same lesson in a different key: make the structure visible rather than adding another agent. No build, no experiment, no change to the January runbook.

## 2026-12-06 — Backtest engine correction v2: ownership tests + impact of split/dividend artifacts

User authorized Dec 6, 2026 01:06 EST (Gemini's suggestion): hand-calculated ownership tests continuing the Dec 4 versioned correction. Spec `experiments/ownership-spec-v1.md` — entry/exit/valuation per scenario (new buyer vs holder across the same overnight gap; split; dividend; halt; locked-A with fees), preserving the registered holding convention, flagging ambiguities (a)-(f) before choosing: (a) adjusted input data (not explicit engine inputs); (b) dividend = ex-date credit to the continuing portion only; (c) halt = explicit mask, exit deferred to next tradable day, halted day counts toward min-hold — classified as a STRATEGY CHANGE (execution-model correction), not pure accounting; (d) extend backtest_v2 with optional inputs, version stays "v2"; (e) data verdicts — all 11 split artifacts + 1 spin-off in the raw cache are REAL, correctly dated corporate actions (verified against SEC 8-Ks/company releases); the brief's "suspicious" hypotheses were WRONG (AVGO split was Jul 15 2024, not Oct 7; SRE split was Aug 22 2023, not Dec 11; BKNG/CRWD/NOW DID split — not bad bars); zero bad bars, zero misplaced splits; plus a 13th artifact, DD 2026-06-24 1-for-3 REVERSE split, a fake +195.31% GAIN; (f) exit valuation pinned to the PRIOR CLOSE. Engine: `backtest_v2.py` extended (optional `halt_mask` + `dividends`, defaults reproduce every existing v2 result exactly). Legacy `backtest.py` UNTOUCHED. Tests: `test_ownership_v2.py`, 19 hand-calculated tests (locked-A WITH fees at 10bps: equity 0.997002). Full research suite **424 passed, 0 failed** (was 405). Impact report `experiments/backtest-engine-correction-v2-ownership.md` (draft): replay of SAVED weights against adjusted prices. Three answers: (1) everything that ran the engine on the raw cache is affected (v2/v3 train, adaptive ranker A/B/C, H3, H7, anchor v3, filing-delta legs); Form 4/SMA50 are NOT (split-adjusted bars) but have their own dividend + spin-off residuals. (2) @10bps returns move −8.01pp to +54.55pp: registered v2/v3 go DOWN (−6.42/−8.01pp — the DD reverse split's fake +195% gain removed, +39.39pp at 20% weight); everything else goes UP (H7 +30.59pp to +95.96%; filing-delta baseline +54.55pp to +102.29%). Filing-delta is effectively a 5-position portfolio, not 60 (r2.v2_selection marks only the top 5). (3) NO VERDICT FLIPS: v3 vs v2 registered widens to −2.37pp; H3 train bar still fails (−4.42pp); H7 still clears; retraining still loses; both filing-delta DROPs stand and widen (v1 −28.13pp; 10k-only −46.43pp). Two narrowings flagged: construction (a) v3 edge at 10bps now +0.18pp (essentially zero — do not cite +0.97pp); H3 gap narrowed −5.41pp → −4.42pp. The Dec 4 §7 items (H3 candidacy; v2 as the January convention) remain open, NOT decided by this report. Open follow-ups: split-only replay; SMA50/Form 4 dividend quantification + GE/MMM holding check; feature contamination (split artifacts poison momentum/RSI features for weeks — the replay holds selection fixed); engine robustness finding — `_open_close_returns` does `r_close.fillna(0.0)`, so a silently all-NaN price input yields a plausible-looking 0.0000 instead of an error (a guard is a future engine pass). January sealed; no purchases, no new models, no broader stats build. Sheet row 285; registry `backtest-engine-correction-v2-ownership` (51 lines).

## 2026-12-06 — Two development-only checks: exit-decision timing + H7 adjusted-feature rebuild (combined report leads with the Ridge correction)

User authorized Dec 6, 2026 ~14:29 EST, after accepting the Dec 6 saved-weight replay as an accounting audit, holding the engine-adoption decision, and giving H3 no promotion (still trails its anchor by 4.42pp @10bps). The combined report `experiments/development-checks-dec06-combined-report.md` leads — as the user asked — with what changed and which decision, if any, that evidence supports. **Answer: none on its own.** The evidence corrects the record and strengthens H7's train case, but does not by itself support promoting B, promoting H7, adopting the engine, or changing the exit valuation.

**Ridge correction (verified by Milo from the JSON):** retraining still loses (C−B −2.58/−1.66/−0.88pp at 0/10/20bps), but frozen B beats composite A at 10 and 20 bps in the adjusted table (B −13.06% vs A −13.58% @10bps, +0.52pp; B −21.22% vs A −30.77% @20bps, +9.55pp). The Dec 6 report's "A still leads by far" holds only at 0bps (A +7.86% vs B −4.08%). The closure (completed exploratory, no promotion, no shadow) stands. B as a future fresh-window challenger is an option for the user's call, not implied by the evidence.

**Check 1 — exit-decision timing** (`experiments/exit-decision-timing-v1.md`, `test_exit_decision_timing_v2.py`, 4 hand-calculated tests): an exit decided after Monday's $100 close cannot realise Monday's close; the earliest executable price is Tuesday's open (Wednesday's if Tuesday is halted). Prior-close overstates the executable sale by $20/share (Tue $80) and understates by $20/share (Tue $120); a halted exit reopening Wed $70 overstates by $30/share ($25/share at Wed close $75). The gap is the overnight move itself — symmetric, not a conservative bias. Under prior-close a halt defers the exit by a day but does not change the measured return (control: same $998.00 equity with/without the mask). Engine edge case found (not fixed — trace only, flagged for a future engine pass): the cost is computed from `held_w.diff().fillna(0.0)`; the first day's held weight is NaN, so an entry on the second day of a panel has its cost silently dropped unless `_enforce_min_hold_v2` runs. Impact on Dec 4/Dec 6 figures is ~0.1pp (only construction (a) and the adaptive ranker use min_hold_days=1) — negligible, no re-run needed.

**Check 2 — H7 adjusted-feature rebuild** (`experiments/h7-adjusted-rebuild-v1.md`, driver + JSON, `test_h7_adjusted_rebuild.py`, 5 tests): H7 + anchor v3 rebuilt from adjusted prices for BOTH features and returns, parameters frozen. H7's selections change on 558/658 days (84.8%), 4.35 of 5 names on a differing day; anchor changes on 423/658 days (64.3%). H7's return GROWS to +139.37% @10bps (145% of saved-weight +95.96%, 213% of v2-raw +65.37%); anchor roughly survives (+63.54% @10bps, 96% of saved-weight). H7-minus-anchor gap widens +29.67pp → +75.83pp @10bps. H7's bar still clears, by more (net10 +139.37%, WF 4/4, was 3/4). Split fixture: on adjusted prices RSI(14) stays exactly 50.0 and momentum exactly 0.0 — no signal; on raw prices the same split drives RSI below 30 and momentum to exactly −0.50 — a fake signal, proving the test has power. Volume: H7 does NOT use volume (close only); the anchor DOES use volume (OBV slope, Klinger, MFI) and the feeds are NOT fully compatible (adjusted volume is on a drifting, unexplained scale) — so the anchor primary uses adjusted OHLC + raw volume (flagged); the sensitivity (both adjusted) gives +61.79% vs +63.54% @10bps (1.75pp apart), so the anchor's return is robust to the volume source. Reproduction gates 0 failures. A driver bug was found and fixed (the same silent all-NaN wall-time/index failure mode as the Dec 6 ownership driver). Full research suite **433 passed, 0 failed** (Milo re-ran it himself on the final state, 288.56s; was 424 + 4 + 5). Legacy `backtest.py` and `backtest_v2.py` untouched. January sealed; the Dec 4 §7 items remain open. Sheet row 286; registry `development-checks-dec06-exit-timing-h7-rebuild` (52 lines).

## 2026-12-06 — Next-open exit comparison v1 (v3) — COMPLETED, verified, logged

Development-only comparison of v3 (next-open exit) vs v2 (prior-close) on identical saved trades (H7 C1c + anchor v3, adjusted-feature, train window only). Authorized Dec 6 ~19:52 EST; two follow-up verifications added ~20:03 EST (freeze order decisions but not fills; one real ex-div example).

**Lead @10bps per leg:** H7 **+22.01pp** (fee +0.00, exit +22.01) to +161.38%; anchor **+20.72pp** (fee +0.00, exit +20.72) to +84.26%; **H7's lead widens +1.29pp** (75.83 → 77.12pp). The exit-timing correction is a level shift that lifts both designs by ~+21–22pp; it is NOT an H7-specific gain. Fee vs exit sums exactly at all costs, both designs.

**Walk-forward:** conclusion survives — H7 4/4 under both v2 and v3 at all costs; H7's bar passes under v3 (net10 +161.38% > 40%, WF 4/4). But H7 does **not** beat the anchor in each fold: @10bps sharpe 2/4 (folds 1, 3), return 3/4 (folds 0, 1, 3), identical under v2 and v3; fold 2 (2025-07-29..2026-02-03) loses on both. Anchor WF @20bps drops 4/4 → 3/4 under v3.

**Fills (Addition 1):** picks zero change (max abs weight diff 0.00e+00, trades 210/603 in both engines); fills zero change beyond the exit price itself (H7 746/746, anchor 1,649/1,649, 0 differing). The halted-$70 + replacement-purchase test proves B cannot enter until A's exit executes: A held Wed (weight 1.0, $100, no return/cost), B 0 Wed (no cash), B enters Thu on A's $700 proceeds (14 × $50); row-sum 1.0 every day; v3 equity 0.697302 vs v2 0.997002 (same capital timing, only the exit price differs).

**Real ex-div (Addition 2):** SRE ex-date Mar 20, 2024, $0.62 declared, held by H7 at 0.2. Adjusted path −0.9968% (price move alone, no separate credit) vs raw+declared −0.9847% — agree to +1.21 bps; no double-count. **Milo correction (pre-commit):** the report's double-count illustration used the dividend yield against the raw close (0.87pp) instead of the adjusted close (0.95pp); fixed −0.1246% → −0.0460% in both the report and the JSON string. The reconciliation is unchanged; the corrected figure strengthens the point (the double-count error is 0.95pp, not 0.87pp).

**Fee fix:** exactly 0.00pp for H7/anchor at all costs (min-hold 10 already charges the first entry in v2 — verified empirically, v3(prior_close) reproduces v2 exactly). It bites only at min-hold 1: construction (a) −0.07pp @10bps / −0.08pp @20bps (exit +33.40pp / +20.60pp there).

**Engine:** `backtest_v3.py` (`EXECUTION_VERSION = "v3"`), 18 hand-calculated acceptance tests (`test_backtest_v3.py`): $80/$120/halted-$70 fixtures, dividend-counted-once (holder / ex-date buyer / seller on ex-date / partial increase — seller gets dividend via `w_prev` and bears the price drop, net 0, exactly once), fee fix, v3(prior_close) reproduces v2 except fee, all-NaN guard (raises). Legacy `backtest.py` and `backtest_v2.py` untouched. Full research suite **451 passed** (Milo re-ran it). Reproduction gates all pass (Check 2 figures reproduce exactly before any v3 figure is used).

**Decisions:** none. No January adoption, no candidate changes. H7 stays in its existing candidate slot; H3 unpromoted; Ridge closed. Results brought back before any January convention change, as instructed.

Sheet row 287; registry `next-open-exit-comparison-v1` (53 lines).

## 2026-12-06 — v3 follow-up: SRE overnight + halted ledger — COMPLETED, verified, logged

Two narrow questions before v3 adoption, both settled. **Neither changes the engine or the reported numbers. Both change only the wording.**

- **SRE overnight:** a matched-vintage Alpaca re-fetch reconciles raw+div −0.1266% vs adjusted −0.1226% to **−0.4 bps**. The +19.5 bps residual was a **vintage artifact** (cached adjusted Mar 20 open $65.00 is $0.16 below the fresh $65.16; raw prices identical). Residual **resolved**, not unresolved. SRE **was** held before the ex-date (0.2 on Mar 19 and Mar 20, continuously since Mar 12), so the dividend was earned (0.1744% of portfolio under v3). Addendum applied to the report's SRE section.
- **Halted ledger:** "14 shares" **is** gross-notional. Executable B after fees is **13.94 shares (fractional) or 13 whole + $47.00 cash**. The engine does **not** overspend (B = equity $697.302, 13.946 shares); a literal 14-share purchase would overspend by $2.998 — **no failing test warranted**. Second-order engine-vs-ledger difference **$0.30** (0.03% of notional), confirmed, immaterial; v2 agrees exactly ($997.002). Wording labelled gross-notional in the test's comments and the report's halted section (0 assertions changed).

Full research suite **451 passed** (Milo re-ran it). Legacy + v2 untouched. No January adoption, no candidate changes. Sheet row 288; registry 54 lines.

## 2026-12-07 — January v3 registration — COMPLETED, verified, logged (user-adopted)

**v3 adopted for the January research evaluation** (user decision Dec 7 ~00:31 EST), registered BEFORE any reserved results are read. **No trading authorized.**

- **Pinned:** engine `backtest_v3.py` (EXECUTION_VERSION "v3", next-open exit, first-entry fee fix, all-NaN guard); price data adjusted prices, Alpaca `Adjustment.ALL`, for the base AND every candidate (adjusted OHLC + RAW volume — adjusted volume is on an unexplained scale and is not used for volume features); costs 0/10/20bps **per leg** (every "@10bps" figure embeds ~20bps per round trip). Base construction (a): v4_regime_quality_risk panel, rebalance 1 / min-hold 1 / max-pos 5, long-only, $1,000.
- **Gate reader** (`scripts/read_fresh_validation_gate.py`, agentic-p0) now requires `execution_version == "v3"`, `exit_valuation == "next_open"`, `price_adjustment == "ALL"`, and `capital_check.n_days_over_budget == 0` on the base and every design; it rejects legacy (no execution_version), v2, v3(prior_close), and non-ALL price results (exit 3). +7 new gate-reader tests.
- **v4 base train reference under v3** (adjusted prices, development window 2024-01-02..2026-08-17, 658 days): @0bps **+20.16%** (Sharpe 0.482, DD −19.14%), @10bps **−10.43%** (Sharpe −0.273, DD −31.04%), @20bps **−33.26%** (Sharpe −0.943, DD −46.13%); 737 trades, 0 days over budget, 0 open fallbacks, 0 halted days, 0 dividends credited. Reference only, NOT a gate input. **Reproduction gate PASSED:** legacy on the raw v4 panel reproduces the archived rounds 1/2 train figures exactly (−25.86% @10bps / −51.35% @20bps / 1057 trades, `exp-technical-only-v1.json`).
- **NO January forecast.** The ~+21–22pp train-window change for H7 (+22.01pp) and its anchor (+20.72pp) at 10bps was a DEVELOPMENT (train-window) result — not an estimate for January. The January effect could be smaller, larger, or negative. No re-registration document forecasts a January effect. (The Dec 6 21:30 "January will run ~21pp higher" forecast is withdrawn.)
- **Halt distinction (wording):** "the replacement waited for the sale" is DEMONSTRATED (B's weight 0 on Wed, 1.0 on Thu; row-sum ≤ 1.0 every day); "cash never went negative" is NOT demonstrated (the engine's weight-space accounting does not track cash and never asserts cash ≥ 0).
- **Fee-inclusive, cash-only example (new test, passes):** a literal cash-and-shares ledger for the halted replacement that reserves the entry fee before sizing (9.990010 shares of A on $1,000 at $100, 10bps), charges costs on the actual traded amounts (total $2.396205), and checks cash ≥ 0 after every fill (all five pass). It documents the v3-vs-ledger difference explicitly: ledger equity $697.903495 vs v3 $697.302 — **$0.601495**, almost all of it the fee methodology (v3 charges $2.998 on the equity; the ledger charges $2.396205 on the actual traded amounts). **v3 intentionally approximates the ledger; it does not execute exactly.** The engine does not overspend (its B position is exactly its equity).
- **Unchanged:** windows (fresh Nov 16–Dec 31, 2026 fixed), thresholds (SG1–SG3, SG4 for H3, ≥30 days AND ≥40 filings, per-design ≥10 trades), candidate list (H7 in its slot, H3 unpromoted, Ridge closed), decision rules. Legacy + v2 preserved, untouched.

Full research suite **452 passed** (Milo re-ran it). Agentic-p0 suite **506 passed** (Milo re-ran it). Sheet row 289; registry 55 lines.

## 2026-12-07 — Customer–supplier news audit v1 — COMPLETED, verified, logged

**Feasibility audit only (development-only). No returns inspected, no data bought, no model trained.**

- **Verdict: narrowly testable as a PILOT, not testable as a full experiment.** The relationship data exists and is free, and the news data exists and is free — but both are thin in exactly the dimension the experiment needs.
- **Single biggest gap: provenance.** The relationship graph is a single Sampoq 10-K snapshot (one 10-K per filer, mostly filed Feb 2026), so there is no documented history of when each relationship began, and the pre-event documentation rule can only be satisfied for events after Feb 2026. The free news history starts even later (Alpaca, ~Apr 29, 2026). The usable event window inside the development window is only **~Apr 29 – Aug 17, 2026 (~3.5 months)**, over 37 within-universe pairs — and 41.5% of those rows involve a single hub (WMT).
- **Coverage:** 48/133 as source (36.1%), 96/133 as related (72.2%), **111/133 either side (83.5%)**, 22 with nothing. Universe-source rows 313, of which only 120 (38.3%) have a resolved counterparty ticker. Within-universe: 37 pairs, 41 rows (28 customer, 13 supplier); 17/41 involve WMT. Expanded graph: **1,205 distinct directed edges** (111 universe-as-filer + 1,094 universe-as-counterparty) — news coverage for non-universe subjects **unverified**.
- **Provenance (manually verified):** 3 passages in primary 10-Ks on EDGAR — QCOM→AAPL (customer, filed 2026-11-04), NVDA→MU (supplier, filed 2026-02-25), QCOM→MU (supplier, filed 2026-11-04). IBM→AAPL **not found** in the primary 10-K ("Apple" = 0 matches; passage lives in the incorporated Annual Report exhibit) — a verification gap, not a rejection.
- **Duplicates:** 0 exact. An early 11,684 count was a `pandas.duplicated()` NaN artifact; recomputed properly it is 0 (withdrawn in the report). 4 within-universe bidirectional pairs, all WMT — directionally ambiguous, exclude or treat as direction-unknown.
- **Lookahead:** QCOM→AAPL, QCOM→MU (filed 2026-11-04) and DIS→PEP, DIS→MSFT (filed 2026-11-17) are **excluded** for development-window events (documented after the window ends, inside reserved windows). MDT→WMT usable only after Jun 18, 2026; PG→WMT only after Aug 4, 2026; the 33 Feb-2026 rows usable after their February filing dates.
- **News access:** Alpaca News API accessible (paper keys), history from **2026-04-29T10:31:15Z**, single source `fiscal.ai`, headline + ~170-char summary only, `content` empty. GDELT DOC API **HTTP 429** (throttled) + last-3-months window only — do not rely on it. Not accessible: SecFeed (key-gated; free tier 25/125 calls — from its pricing page, not opened), Sampoq paid API, Vala-Fi/EvidInvest (found via search, not opened).
- **What a full test would need:** (1) a multi-year relationship history (build an extractor over prior-year 10-Ks on EDGAR, or diff weekly Sampoq snapshots on Hugging Face/Kaggle); (2) news-coverage verification for the expanded graph's non-universe subjects; (3) a designated evaluation window that does not touch the reserved windows. No purchase is needed for the pilot.
- **Milo's verification:** all CSV figures recomputed exactly (16,213 rows, 2,678 filers, 3,513 resolved; coverage 48/96/111/22 with the 22-issuer list matching; 313 universe-source rows, 120 resolved, 41 in-universe; 37 pairs, 17 WMT rows, 4 bidirectional WMT pairs; filing dates for the 4 lookahead exclusions; 0 exact duplicates). EDGAR passages spot-checked directly (QCOM Apple + Micron passages present; IBM "Apple" = 0). Alpaca history start, fiscal.ai-only source, and empty content re-tested directly (Mar 2026 = 0 articles; earliest NVDA article 2026-04-29T10:31:15Z, exact match). Sampoq page HTTP 200 with DOI + CC BY 4.0. **One correction by Milo:** the expanded-graph edge count **1,214 → 1,205** (the 120 is a row count; distinct universe-as-filer pairs are 111 because 9 pairs appear with both relation types). No returns or model artifacts in the audit directory.

Sheet row 290; registry 56 lines.

## 2026-12-07 — Decision attribution v1 — COMPLETED, verified, logged

**Log-space Brinson decomposition of H7 vs the broad anchor (train window only). Answers the user's question: does ATS pick better stocks, or do its returns reflect when it trades and which sectors it holds?**

- **One conclusion: next bottleneck is WEAK STOCK SELECTION.** H7's within-sector picking is positive but fragile and worse than the broad anchor's, while H7's entire edge over the anchor comes from sector allocation. Execution is ruled out; the sector allocation is the driver, not the problem — but it is concentrated in one fold.
- **H7 (658d, v3, 0bps, log):** Market +0.5068, Allocation **+0.2760**, Selection +0.2609, Exec +0.0007, total +1.0444 (+184.16%). **Anchor:** Market +0.5068, Allocation **−0.1360**, Selection **+0.3549**, Exec −0.0114, total +0.7142 (+104.26%). H7's edge over the anchor (+0.3302 log) is **entirely sector allocation (+0.4120)**; H7's picking is worse than the anchor's by −0.0940 log.
- **Selection is fragile:** H7's +0.2609 rests on its top 3 (NKE +0.1214 = 46.5%, NFLX +0.0781, AVGO +0.0644; together **101.1%**); excluding them it goes to **−0.0120**. The anchor's +0.3549 survives excluding its top 5 (+0.0916). H7's selection is positive in only 2 of 4 WF folds; the anchor's in 3 of 4. Allocation is **64.3% in one fold** (fold3 +0.1774 of +0.2760) — a recent, single-fold phenomenon.
- **Regime timing = 0** for both (H7's signal is never all-zero; both invested 657/658 days). There is no "when it trades" effect for H7.
- **Concentration (top-5 vs top-20, RECONSTRUCTION):** +0.0939 log, mostly allocation (+0.0750), not selection (+0.0189). Concentration amplifies sector bets; it does not improve picking.
- **Execution ruled out:** Exec ≈ 0 (+0.0007 H7, −0.0114 anchor). The v2→v3 exit effect (+0.0879 log) lives inside the close-to-close return (prior-close failed to capture overnight gaps on exits), not in Exec. Costs are a real drag (H7 −22.78 pp @10bps) but change no ranking.
- **Arm A confirms the prior report with the sector split:** real picks select well (+0.0633 log), but the alphabetical fallback's selection is −0.1728, erasing the edge (net −0.1095). The fallback's damage is in **stock selection**, not allocation (+0.0417).
- **Method note:** the driver first used mean-of-logs, which understates a basket's return by the cross-sectional variance drag (arm A EW came out +14.5% vs the prior report's +26.25%). Caught and fixed mid-task to log-of-simple-means; all gates then passed. Decomposition closes exactly (every closure gap 0.0000). Reproduction gates all passed (G1 v2 reproduces Check 2; G2 v3 reproduces the v3 comparison; G3 arm A reproduces the prior report). The sector rule was stated before computing (GICS from `sector_map.py`; picks included in their sector average — the leave-picks-out variant makes selection larger, so inclusion is conservative). Leave-one-issuer-out is an exact recomputation, not a subtraction.
- **Next single experiment (recommended, NOT started): `exp-top5-anchor-selection-v1`** — the anchor's `v3_selection` signal in H7's exact construction (max_positions=5, rebal 5, min-hold 10), v3, adjusted prices, same 658-day train window, same Brinson decomposition. Decision metric is the selection effect and its LOO robustness. Pre-registered pass bar: selection exceeds H7's +0.2609 log **and** stays positive after excluding its top 3 contributors. Pass → the C1c signal is the weak link, pursue a signal replacement/blend. Fail → the bottleneck is the top-5 concentration itself, test a broader construction. Development-only, train window, no January change.
- Train window only; no reserved window read; no trading rule changed; no parameter retuned; no new design registered. No neural-network or media work.
- **Milo's verification:** all JSON figures read back exactly (decomposition, closure gaps 0.0, v3 totals matching the v3 comparison, LOO, blocks, concentration, arm A split); arithmetic hand-checked (top-3 share 101.1%, fold3 allocation share 64.3%, gap decomposition +0.4120/−0.0940/+0.0121, cost drags in simple pp); driver is train-window only; v3 tests pass (19 passed).

Sheet row 291; registry 57 lines.

## 2026-12-07 — Decision attribution addendum v1 — COMPLETED, verified, logged

**Follow-up to `decision-attribution-v1.md`, answering the user's focused question: on dates when ATS made genuine picks, did those picks beat sector- and exposure-matched alternatives after costs?**

- **Lead answer: INSUFFICIENT EVIDENCE.** On dates when ATS made genuine picks, the picks did **not** beat sector- and exposure-matched alternatives after costs by an amount distinguishable from noise — for either arm. Every CI is wide and includes zero; every t is far below significance. Nothing here supports a claim of picking skill, and nothing here supports dropping a design on picking grounds either — the evidence is simply too thin.
- **Net @10bps/leg (log, cluster SE, t, 95% CI, decision dates):** H7 sector **+0.1773** (+19.40 pp), SE 0.2927, t 0.61, [−0.40, +0.75], 132 dates; H7 exposure **+0.3583** (+43.09 pp), SE 0.2929, t 1.22, [−0.22, +0.93], 132; Anchor sector **+0.2518** (+28.64 pp), SE 0.2308, t 1.09, [−0.20, +0.70], 132; Anchor exposure **+0.2233** (+25.02 pp), SE 0.2619, t 0.85, [−0.29, +0.74], 132; Arm A real sector **−0.1401** (−13.07 pp), SE 0.1101, t −1.27, [−0.36, +0.08], 37; Arm A real exposure **−0.0221** (−2.19 pp), SE 0.1135, t −0.19, [−0.24, +0.20], 37. Gross (0bps): H7 sector +0.2609 / exposure +0.4419; anchor +0.3549 / +0.3264; arm A real +0.0633 / +0.1813. Arm A's positive gross is overwhelmed by its genuine-pick turnover cost (−0.2034 log).
- **Three sharpeners:** (1) H7's picking edge is **not present in the most recent year** — on the arm-A window (2025-08-01..2026-08-17) H7's sector selection is −0.0318 gross, −0.0646 net, t −0.28; its full-window +0.2609 comes entirely from 2024–mid-2025. (2) H7's net is positive in only **1 of 4** walk-forward folds; the anchor's in 3 of 4 (but its t is still 1.09). (3) Arm A's net is positive in only **2 of 5** quarters. 10-day-block SEs agree with the cluster SEs in every case.
- **Exposure rule (stated before computing):** same-sector symbols (excluding the pick) with trailing-60d beta within ±0.3 and vol within ±50% (data to d−1 only, min 40 obs); fallback to the sector average when no match (H7 19.7%, anchor 14.2%, arm A 8.4% of held symbol-days). The tighter benchmark flatters H7 (+0.1070 vs leave-picks-out sector) and penalises the anchor (−0.0671); the verdict does not depend on the benchmark.
- **Cost attribution:** symbol-level |Δw| split; a weight change is fallback-attributed only if part of a fallback holding; otherwise genuine, including the cost of closing genuine picks on the first alpha day. Day-attributed arm A net −0.1406 agrees with symbol-attributed −0.1401 within 0.0005.
- **Fallback vs cash — a separate diagnostic. Cash is a DEVELOPMENT DIAGNOSTIC, not a replacement January base.** The alphabetical five lost money against cash under either measure: Brinson calendar round-trip **−0.0561 log (−5.45 pp)**; engine-aligned holding-period round-trip **−0.1353 log (−12.65 pp)**. The gap is a 1-day alignment effect — off-by-one −0.0792 + raw-vs-adjusted −0.0038 = the −0.0830 legacy-vs-Brinson alpha gap, decomposed exactly. The legacy engine's @10bps alpha-day sum (−0.1385) is reconciled, not a separate loss.
- **Modeled turnover costs vs observed execution costs — not the same thing.** Modeled: `cost_bps` on every weight change (a model input, not a measurement): H7 −0.0836 log, arm A −0.2216 log @10bps/leg. Observed: **n = 1 fill** (F, Dec 2, filled $11.79 vs midpoint $12.0350 = −203.6 bps — a limit discount, not a market-order cost), **n = 2 fresh IEX spreads** (8.21, 8.31 bps, F only), and **zero production decision-time spreads** (B19 logs them, but the regime gate stops every daily run before any quote is requested). Far too small to estimate an execution cost; the modeled cost must not be presented as observed.
- **Forward-alignment sensitivity:** H7 net +0.1438, anchor +0.2440, arm A real −0.1544 — verdict unchanged under either alignment.
- **Single most useful observation to collect next:** the January fresh-validation gate's **selection decomposition for H7 on the fresh window (Nov 16–Dec 31, 2026)**, computed the same way — the same design, the same metric, on out-of-sample dates. (Already-registered gate output, not a new experiment.)
- Train window only; no reserved window read; no trading rule changed; `exp-top5-anchor-selection-v1` NOT started.
- **Milo's verification:** all 36 numbers cross-checked against the JSON; t-stats and CIs hand-recomputed; cluster SEs independently recomputed from the saved daily series with the governing-cluster assignment (most recent rebalance ≤ d−1, day 0 excluded) and reproduced exactly (H7 0.2927, anchor 0.2308); the simple pp conversions check; the fallback gap decomposition closes exactly (−0.0792 + −0.0038 = −0.0830); the fill-vs-midpoint (−203.6 bps) and both IEX spreads (8.21, 8.31 bps) hand-checked; gates all pass.

Sheet row 292; registry 58 lines.

## 2026-12-07 — January v3 selection check v1 (synthetic) — COMPLETED, verified, logged

**Synthetic-only verification that the selection decomposition can be calculated on v3's actual holding intervals (forward alignment, including next-open entries and exits). No real data read.**

- **Forward (actual holding intervals):** Market **+0.2087**, Allocation **+0.0296**, Selection **+0.0048**, Exec 0, Costs **−0.0069**, total **+0.2363**, gap **0.0000** — closes exactly against the v3 net log return.
- **Close-to-close (Brinson calendar):** Market +0.2087, Allocation +0.0296, Selection **+0.0343**, Exec **−0.0295**, Costs −0.0069, total +0.2363, gap 0.0000.
- **Boundary-day effect** (forward Selection minus close-to-close Selection) = **−0.0295 log (−2.90 pp)**, exactly equal to Exec. Decomposed by event day: D1 **−0.0198** (entry-day overnight gap — entered at the open, missed the +2% overnight move), D9 **−0.0196** (halted symbol's phantom +4% move, credited by the calendar version, correctly excluded by the engine), D10 **+0.0099** (halted exit's overnight leg, credited by the forward version only), D4 +0.0003, D16 −0.0002. The sign is synthetic-specific; on real data it will differ, but the two methods are **not interchangeable**.
- **Halt verified in two places:** D9 gross is **0.015**, not 0.035 (the engine excludes D's +4% printed move on the halted day). D10 gross is **0.02**, not 0.0004 (D's exit is valued at the open from the last tradeable close C[D8], +2%, not from the halted print C[D9], −1.92%). Weight freeze (D held 0.5 on D9, E/F scaled to 0.25) and cost timing (no cost on D9 for the deferred exit; charged on D10) also confirmed. Capital check: 0 days over budget; open fallbacks 0; halted symbol-days 1.
- **Method:** the engine's true leg decomposition (continuing = close-to-close, new = intraday only, exiting = overnight to the exit day's open) — **not** the addendum's `_forward_selection` simplification (weights at t paired with the close-to-close return t→t+1), which credits exiting portions with the full close-to-close return. The note flags this distinction explicitly.
- **The note states all three required points:** (1) the selection decomposition is a **descriptive output, not a gate criterion**; (2) forward alignment is the January-read method; (3) a close-to-close approximation must be **explicitly labeled** if ever used instead.
- Hand-calculated values match the computed values to 4 decimals on every component. No real data read (synthetic only; no cache/fresh/holdout/challenger/Alpaca/EDGAR reads). No gate, strategy, or order-permission change.
- **Milo's verification:** driver reproduces (exit 0, `assertions_passed: true`); all 8 hand-calculated values match the computed values to 4 decimals; the forward total closes exactly (0.208735 + 0.029582 + 0.004843 − 0.006854 = 0.236306); the boundary effect equals Exec (−0.02946); the by-day exec values and the halt gross figures (D9 0.015, D10 0.02) match the per-day JSON; no real-data reads in the driver (imports are json/sys/math/pathlib/numpy/pandas/backtest_v3 only).

Sheet row 293; registry 59 lines.

## 2026-12-07 — Selection attribution labeled descriptive (registration note + runbook)

- Confirmed from the frozen registration: selection attribution is a **descriptive output, not a formal gate criterion**. The runbook's Step 6 lists SG1–SG3 (SG4 for H3) and the H7 Sharpe > 5 audit rule as the gates, and Sharpe/max DD/Deflated Sharpe/alpha-beta/hit rate/trades/turnover as diagnostics reported-not-gated; selection attribution is in neither gate list. Labeled that way in the registration note (`experiments/january-v3-registration-v1.md`) and the runbook (agentic-p0, `experiments/exp-fresh-validation-v1-runbook-jan2027.md`): it does NOT promote or veto a candidate. A candidate passes or fails on SG1–SG3 (SG4 for H3) regardless of its selection attribution.
- **January-read reporting instruction recorded** (registration note + runbook): when the registered read is due and minimums are met, report the number of distinct H7 rebalance decisions alongside the filing count and the uncertainty. It is fine if the fresh result is still inconclusive. No changes to the gate, strategy, or order permissions.
- **User decisions recorded Dec 7 ~02:18 EST:** the addendum is accepted as completed development research (insufficient evidence of repeatable picking skill); H7 stays in its slot; `exp-top5-anchor-selection-v1` stays unstarted; no more variants on these dates.

## 2026-12-07 — January v3 selection same-interval test v1 (synthetic) — COMPLETED, verified, logged

**One synthetic test verifying the same-interval stock-selection method: if every peer follows the same price path and ATS enters after a common overnight gap, gross stock selection should be zero, and the missed gap belongs to timing, not picking.**

- **Gross stock selection is exactly 0.0000 log.** Every symbol — picks and sector peers alike — follows the same price path, so picks and peers earn identical returns over identical intervals. The missed overnight gap appears in the **Timing** component (**−0.0296 log**), NOT in Selection.
- **Decomposition (log):** Market **+0.2087**, Allocation **0.0000**, Selection (same-interval, gross) **0.0000**, Timing **−0.0296**, Costs **−0.0050**, Net **+0.1742**. Closes exactly (gap 0.0000). Gross log +0.1791, net log +0.1742.
- **Same-interval selection, per interval (each individually 0.000000):** D1 open → D5 open (A/B, pick 0.049752 = peer 0.049752); D5 open → D10 open (C/D, pick 0.039801 = peer 0.039801, D's exit using the reopen open); D10 open → D19 close (E/F, pick 0.089553 = peer 0.089553). Pick returns equal peer returns to 6 decimals on every interval.
- **Timing = the missed gap exactly:** Timing −0.029559 = −ln(1.03) to 6 decimals. The +3% common overnight gap on D1 is a timing (entry-interval) effect, not picking.
- **Existing figure:** portfolio gross (+0.1791) minus the close-to-close sector benchmark (+0.2087) = **−0.0296** = Timing + Selection = −0.0296 + 0. It is entirely timing on this synthetic — which is why it is labeled **"portfolio return versus close-to-close sector benchmark"** and must not be described as isolated stock-picking skill.
- **Costs shown separately:** gross selection 0.0000, less costs −0.0050, net selection −0.0050.
- **Halt verified in two places:** D9 gross is **0.0**, not 0.02 (the engine excludes D's +4% printed move on the halted day). D10 gross is **0.01**, not −0.0094 (D's exit is valued at the reopen open from the last tradeable close C[D8], +1%, not from the halted print C[D9], −2.88%). The benchmark also excludes the print: if D's +4% were (wrongly) included in the D9 benchmark average, the Market on D9 would be +0.67% instead of 0%. Capital check: 0 days over budget; open fallbacks 0; halted symbol-days 1.
- **Method:** selection is computed at the **holding-interval level** (pick return vs peer return over the same entry→exit interval, using tradeable prices), not by summing daily log differences — so the halt cannot leak a compounding residual into it. The note states why the halt design (0% common return on D9, 0% intraday on rotation days) keeps Timing exactly equal to the missed gap.
- **Halt convention (stated before computing):** a halted day's printed close is untradeable and excluded from the portfolio return, the peer returns, and all benchmarks. A position entered or exited at a reopen uses the reopen open (from the last tradeable close), not the halted print. The halted symbol is excluded from benchmark averages on the halted day and on the reopen day (its close-to-close return then spans the print and is an artifact).
- **The note states all three required points:** (1) the existing figure is labeled "portfolio return versus close-to-close sector benchmark" and is NOT isolated stock-picking skill; (2) a separate stock-selection figure must compare picks and peers over the same entry, holding, and exit intervals, with an explicit halt convention and costs shown separately; (3) the missed gap belongs to timing, not picking.
- No real data read (synthetic only). No gate, strategy, or order-permission change. No historical rerun, no new experiment or variant.
- **Milo's verification:** driver reproduces (exit 0, `assertions_passed: true`); all three intervals individually 0.000000 (pick = peer to 6 decimals); Timing = −ln(1.03) to 6 decimals; portfolio gross minus Market = −0.029559 = the existing figure; gross minus costs = net (0.179106 − 0.004955 = 0.174151); the halt gross figures (D9 0.0, D10 0.01) and the halt convention are in the note; no real-data reads in the driver (imports are json/sys/math/pathlib/numpy/pandas/backtest_v3 only).

Sheet row 294; registry 60 lines.

## 2026-12-07 — Label change: "portfolio return versus close-to-close sector benchmark" (registration note + runbook)

- The existing figure is now labeled **"portfolio return versus close-to-close sector benchmark"** in the registration note (`experiments/january-v3-registration-v1.md`) and the runbook (agentic-p0) — the portfolio uses actual entry and exit intervals, but the sector benchmark still uses close-to-close returns, so it is NOT described as isolated stock-picking skill. If a separate stock-selection figure is reported, it must compare picks and sector peers over the same entry, holding, and exit intervals, with an explicit halt convention and costs shown separately (verified by the synthetic test above).
- The user accepted the synthetic check as verification of v3's holding-period accounting. No historical rerun, early gate read, new experiment, or order. January's criteria stay unchanged.

## 2026-12-07 — Research-to-preview comparison v1 — COMPLETED, verified, logged

**Bounded research-to-preview comparison. The identification is the lead finding.**

- **The daily preview is NOT any registered research design.** It runs the **trend engine** (`composite_signal` / `composite_score` / `trend_quality_score`). The code states it explicitly (`strategy_runner.py` ~319): "The live strategy is the trend engine in this file; it is NOT one of the registered LLM designs (v2, v3, h3-lazy-veto, h7-c1c, exp-ml-ranker-v1), so no registered design_id applies." The design ID is "live-trend" (a namespace label only). The registered designs rank by Haiku LLM score (v2/v3/h3/ranker) or by the c1c mean-reversion z-score (H7). **There is no equivalent research design for the daily preview** — the mapping gap is reported prominently, and H7 is used as Path B only as a comparison of convenience.
- **The v4 nuance (the closest mapping, and its limit):** the January **base** panel (`v4_regime_quality_risk`) IS built from the trend engine's `composite_score` — filtered by `composite_signal ∈ {strong_up, mild_up}`, `trend_quality ≥ 3.0`, `rvol ≤ 0.55`, relative-strength ≥ 0, volatility-scaled, and the regime mask. So the preview's **signal** has a research backtest (the v4 base). But the preview's **selection** does not: the v4 backtest ranks by `composite_score` via `signal_to_weights`, while the preview ranks by `decision_score` (a different weighted sum) with a 10.25 minimum and many additional filters. The signal is shared; the selection is not.
- **What this means for interpreting backtest results when the preview finally selects a stock: there is no backtest that describes the preview's picks.** H7's backtest (+161.38% @10bps under v3) measures a mean-reversion signal — the opposite of what the preview selects. Even the v4 base's train result (−10.43% @10bps under v3) does not describe the preview's selections. The honest statement is that the preview selected a trend-following name per its rule, and that rule's performance is unmeasured. Do not attach any registered backtest's return to a preview pick.
- **Trace (deterministic synthetic inputs, trace day 2030-01-03, 8 symbols + SPY; regime passes): first divergence at ELIGIBILITY (intentional)** — Path A rejects H ("momentum below minimum": mom −0.05 < 0.0; also relative strength −14% < 0%); Path B ranks H 1st (c1c +11.22). The engines select on opposite criteria. Path A ranking by decision_score desc: A 14.39, F 14.02, E 13.85, G 13.68, D 12.69, C 12.69, B 11.43. Path B ranking by c1c desc: H +11.22, C +0.40, D +0.40, B +0.13, G −2.40, E −2.40, F −3.39, A −3.96. **Tie near the cutoff:** D 5th, C 6th in Path A (exact tie in decision_score 12.6932; stable sort keeps candidate order); C 2nd, D 3rd in Path B (exact tie in c1c +0.3993; `nlargest` breaks ties alphabetically). The tie decides a selection in Path A. **Final selections:** Path A top-5 [A, F, E, G, D]; E skipped at sizing ("already open") → new orders [A, F, G, D]. Path B top-5 by c1c [H, C, D, B, G]; G negative (−2.40) so the positive-only guard drops it → selected [B, C, D, H] at 0.25 each. The two paths' new selections share **1 of 4 names (D)** — for different reasons. Path A's top pick (A) is Path B's last; Path B's top pick (H) is rejected by Path A. The rankings are near-reversed. **Existing holding (E):** Path A — E is 3rd and in the top-5, but no new order ("already open"); position stays held. Path B — E's c1c is −2.40 (6th, not top-5), but E is kept via min-hold locking (entered Day 0, 10-day min-hold). Outcome agrees; mechanism differs.
- **Classification:** every substantive difference is **intentional** (deliberate design differences: regime gate, eligibility floors, ranking criteria, tie-breaks, holding treatment). Unexpected: none. Not comparable: the input timestamp only (wall-clock 16:15 ET decision vs date-indexed replay).
- **One recommended action (the note ends with exactly this one):** run the preview's exact selection rule through the v3 backtest engine on the development train window, as a research backtest of the rule the preview actually runs — rank by `decision_score` (10.25 minimum), apply the preview's eligibility filters, the regime gate, and the already-open/dedupe logic, rebalanced daily, with the v3 execution convention. This produces the first measured baseline for the selection rule the daily preview actually executes. It needs the user's go-ahead; it uses only development data (train window 2024-01-02..2026-08-17), not reserved data, and changes no strategy, gate, or order permission.
- No strategy changes, reserved data, broker calls, orders, or new scheduled jobs.
- **Milo's verification:** driver reproduces (exit 0, `assertions_passed: true`, deterministic on re-run); the decision scores for A (14.3882), D (12.6932), and C (12.6932) and the C/D tie confirmed from the JSON; the c1c values (H +11.2175, C +0.3993, D +0.3993) and the C/D tie confirmed; the overlap is exactly 1 of 4 (D); Path A's top pick A is Path B's last (8 of 8); Path B's top pick H is rejected by Path A (no_trade, momentum below minimum); the first divergence is eligibility (intentional); the H7 (+161.38% @10bps) and v4 base (−10.43% @10bps) figures match the registered results; the driver imports the real engines read-only with synthetic inputs only.

Sheet row 295; registry 61 lines.

## 2026-12-07 — Preview-selection replay v1 — COMPLETED, verified, logged

**User-approved follow-up to research-to-preview-comparison-v1.**

- **Phase 1 — Reproduction: PASS.** The ACTUAL dry-run preview (`main.py --broker fake --dry-run --mode regular`, production entry point, fixture-driven `FakeDualBroker`) and the replay were run on identical synthetic inputs (the comparison trace's scenario, 8 symbols A–H + SPY, re-dated to the latest completed NYSE session 2026-12-07 because `check_frame_freshness` rejects 2030 bars as stale). They agree EXACTLY on both variants. **Regime-pass day:** ordered candidates identical (F 14.011, A 13.705, E 13.231, G 13.127, D 12.696, C 12.696, B 11.014); top-5 identical (F, A, E, G, D); new orders identical (F buy 2, A buy 3, G buy 3, D buy 3, all market); H rejected "momentum below minimum"; E skipped at sizing "already open"; C/D tie holds (D 5th / C 6th, scores exactly equal 12.696); screened order identical. **Regime-blocked day:** both `regime_blocked`, zero new orders, and the existing holding E was **HELD, not sold** (still in `open_entries` after the run) — confirming the user's point: no new selection does NOT mean existing positions were sold. `run_daily`'s blocked path returns before the selection loop and before any exit logic; `exit_on_signal_loss` defaults False. The replay matches the **preview's** behaviour, not the v4 backtest's alphabetical-five hold.
- **One order difference vs the verified trace:** the preview ranks F 1st / A 2nd; the trace ranked A 1st / F 2nd. Cause (from code): the trace assumed one shared sector, so every symbol received the sector-RS component; the real preview maps F→XLY, C→XLF, D→XLU (A/B/E/G/H have no sector benchmark, receive 0.0), so F gains +0.61 from its sector RS (0.0613) and overtakes A; D/C gain +0.35 each. Top-5 set, new-order set, tie, and skips all match. This is a property of the real preview's sector mapping, not a reproduction failure — and exactly the kind of difference Phase 1 exists to catch (the trace's Path A was a reimplementation with a simplified sector assumption; the preview is ground truth).
- **Reused vs reimplemented:** reused production code read-only (trade_signal, build_feature_frame, regime/downside filters, select_universe/fetch_symbol_frame, sector_map, strategy_runner._decision_rank and state helpers, real TradeMemory/Guardian, FakeDualBroker, and the actual preview itself). Reimplemented only the selection **loop** (`run_daily` is monolithic, no standalone `select_candidates()` to import) as a line-by-line mirror. Deviations documented: re-dating to 2026-12-07; sector-ETF bars (XLY/XLF/XLU at ret_63 = 0.05) added to the fixture; seed order is the C/D tiebreak (D before C); H's composite 1.5 vs trace 1.0 immaterial.
- **Phase 2 — Historical coverage: TOO THIN.** (a) Timestamped quotes/spreads at decision time — **NOT ARCHIVED**. 15 production decision logs (2 dry_run, 13 regime_blocked); **zero** carry any `quoted_spread_bps`. The two 2026-11-17 dry-run logs (only regime-pass day) have 0 candidates, 53 skips each, no `quote_snapshot` and no `universe` block (predate B19). Of the 13 regime-blocked logs, 8 carry `quote_snapshot` {status: `quote_not_requested`}; the other 5 (Nov 17, Nov 25, Nov 26 ×2, Nov 27) carry **no** `quote_snapshot` block at all. Bar cache (198 files) and research cache (134 files) are OHLCV bars only. Classification: "not archived, so we cannot know" — NOT "known invalid". The standing B19 fact still holds: zero production decision-time spreads. (b) Candidate ordering — **NOT ARCHIVED**. Zero of 15 logs carry any candidates. (c) Portfolio/memory state — **NOT ARCHIVED** per day. No log records `open_entries`/`submitted_today`; `strategy_state.json` is a single current file. (d) Bars — partially archived, recomputable where covered, but not sufficient. (e) Receipts exist for 5 dates only.
- **Phase 3 — Baseline: STOPPED (gap). No baseline was run.** The load-bearing quote/spread input is missing on every date and cannot be reconstructed without substituting an assumed spread, which the task forbids. No returns are reported.
- **Smallest prospective input:** one per-symbol, per-decision quote record at the 16:15 decision time — bid, ask, feed timestamp, derived `quoted_spread_bps` — for every symbol reaching the quote check, in the decision log's existing `quote_snapshot` block (B19). The block already records exactly these fields; what's missing is the **occurrence** (it only fires on regime-pass days, and there hasn't been one since it was built). No new field, store, or job needed; `quote_snapshot` + `candidates` + `skipped` are jointly sufficient to reproduce a future day's selection. The train window itself stays unreproducible for this rule.
- **One recommended action:** on the next regime-pass day, confirm the `quote_snapshot` block is populated with per-symbol bid/ask/feed-timestamp/`quoted_spread_bps` and the candidate list alongside it, then re-run this replay's coverage audit against that day to establish the first reproducible preview-selection date. Do not start recording anything new or change the B19 block without the user's go-ahead.
- **Milo's verification:** driver reproduces (exit 0, `assertions_passed: true`, deterministic on re-run); the ordered candidates, top-5, new orders, H rejection, E skip, and C/D tie confirmed from the JSON; the blocked variant (E held, not sold) confirmed; the F/A sector-mapping explanation confirmed from `sector_map.py` (F→XLY, C→XLF, D→XLU); the coverage counts confirmed independently from the actual logs (15 logs, 0 with `quoted_spread_bps`, 8 with `quote_not_requested`, 5 regime-blocked with no `quote_snapshot` block at all); Milo corrected one imprecise sentence in the note and the driver's evidence text (the 5 pre-Nov-30 regime-blocked logs carry no `quote_snapshot` block, not a `quote_not_requested` one) and regenerated the JSON. No reserved data read; no broker calls; no orders; no strategy/gate changes; no tuning.

Sheet row 296; registry 62 lines.

## 2026-12-08 — User decisions + archive-only check in progress

- **Phase 1 of preview-selection-replay-v1 ACCEPTED as a pass** on the two synthetic scenarios (regime-pass and regime-blocked). User decision Dec 8, 2026 ~00:36 EST.
- **Historical baseline CLOSED as not measurable from the available archives.** Do not estimate missing spreads. Do not report returns.
- **Archive-only check authorized and running:** uses the existing synthetic pass-day fixture. After the preview finishes, a FRESH replay starts using ONLY what a normal run actually preserves. The logged candidate list, skip reasons, and proposed orders are EXPECTED ANSWERS, not replay inputs. Reports separately whether the replay can reproduce (1) candidate order and the cutoff tie, (2) the already-open skip, and (3) proposed quantities. If a result cannot be reproduced, name the smallest missing input and propose where to record it before the next useful session. Do NOT change logging yet. If all three reproduce, no new logging is needed.
- Friday's operating review, January's gate, and trading permissions UNCHANGED.

## 2026-12-08 — Preview-selection archive check v1 — COMPLETED, verified, logged

**User-approved follow-up to preview-selection-replay-v1. User decisions already made: Phase 1 ACCEPTED as a pass; historical baseline CLOSED as not measurable; Friday's review, January's gate, and trading permissions UNCHANGED.**

- **Method:** after the actual dry-run preview finished on the existing synthetic pass-day fixture (replay-v1 scenario, 8 symbols A–H + SPY, regime passes, trace day 2026-12-07), a FRESH replay started from ONLY what a normal run actually preserves. The preview was not re-run for the replay, and the replay-v1 replay's intermediate state was not reused. Allowed inputs: the fixture `bars.json` (bar-cache stand-in); the decision log's allowed fields only (date, status, regime, `quote_snapshot`, universe version, budget, `data_freshness`); `strategy_state.json` as the preview left it; production code and config defaults. EXPLICITLY NOT inputs: the logged candidate list, skip reasons, and proposed orders (EXPECTED ANSWERS, checked against, never read as inputs); the fixture's `quotes.json` (live feed); the fixture's `broker_config.json` paper_equity; the broker's positions and open orders at decision time. Archive inventory after the run: one decision log, one universe snapshot, `alerts.log`, `execution_journal.db`, `guardian_state.json`, `memory.db` (0 decisions, 0 tax lots), `strategy_state.json`. **No** `broker_state.json`, **no** `.cache/bars/` directory, **no** receipts directory.
- **(1) Candidate order and the cutoff tie: YES, reproduced.** Fresh replay from the archive only produced F 14.011, A 13.705, E 13.231, G 13.127, D 12.696, C 12.696, B 11.014 — identical to the logged answers, with the D/C tie holding (D 5th / C 6th, scores exactly equal) and the screened order [F, A, G, B, H, E, D, C] matching. The regime precondition was verified independently from the bar cache (all six SPY checks true, frame fresh). The spread component is recovered from the archive: the decision log's `quote_snapshot` is populated (status `ok`, 7 symbols A–G); the fresh replay reconstructs each quote from the snapshot and passes it through the real `_quote_with_spread_pct`. The spread component is 0.8 for every candidate (uniform 10 bps). Robustness: with the spread component removed the ORDER is unchanged and the D/C tie still holds, but the 10.25 cutoff is NOT robust to it: B (11.014 − 0.8 = 10.214) falls below the cutoff. One caveat, recorded not hidden: H has no snapshot entry (rejected on momentum before the selection loop's quote step), so the fresh replay cannot verify H's screen spread check from the archive; it relies on the screen's fail-open rule for a missing quote, exactly as `_screen_symbol` does. The outcome is the same (H survives the screen), and H is not a candidate, so the candidate order is unaffected — but strictly, H's screen spread check is assumed via fail-open, not verified.
- **(2) The already-open skip: YES, reproduced.** E skipped at sizing, reason "already open", derived from the preserved state file alone. The preserved `strategy_state.json` has E in `open_entries` (qty 7, entry_price 68.0, opened_at on Day 0), with `submitted_today` empty. The state file IS the at-decision-time state: the dry-run branch returns without `state.save()`, so the preserved file is unchanged by the run — verified: identical SHA-256 before and after the preview. Caveat: a live run saves state AFTER the run, so its file would be the post-run state, not the decision-time state.
- **(3) Proposed quantities: NO, not reproducible from the preserved artifacts alone.** The quantities (F 2, A 3, G 3, D 3) match only under the unrecorded assumption that the broker held no positions in the selected symbols (F, A, G, D). That assumption is NOT in the archive. Sizing inputs: `account_equity` 100,000.0 (budget.account_equity); `sizing_equity` 2,500.0; `existing_notional` 0.0 (budget.existing_notional, DERIVED intermediate, not raw); `open_buy_reservations` 0.0 (budget.open_buy_reservations, DERIVED intermediate, not raw); `max_deployed` 2,500.0; `remaining_budget` 2,500.0; `eligible_new_count` 4 (ASSUMED EMPTY broker positions); `target_notional` 625.0; `max_position_pct` 0.5 (config default); `last_price` / `vol_scale` (snapshot quote's ask and bar cache's rvol_20); `paper_positions` — ASSUMED EMPTY. No preserved record. Why load-bearing: a broker position in a selected symbol would skip it at sizing ("untracked existing broker position") and change `eligible_new_count`, hence `target_notional` and every quantity. The budget block's `existing_notional` covers only strategy symbols (`open_entries`). Not hypothetical: in production the paper account holds 1 share of F from the Dec 2 execution test — if a future regime-pass day's preview selected F, the actual preview would skip it, but a replay from the archive (without broker positions) would propose an order for it. What IS covered: open buy orders are already recorded (budget block's `open_buy_reservations` / `buy_reservations`).
- **Smallest missing input:** the broker's positions at decision time — symbol, qty, and market notional — for every position held in the paper account at the 16:15 decision time.
- **Proposed recording location:** the decision log's `budget` block — add a `broker_positions` list (symbol, qty, market notional) alongside `existing_notional`, recorded at decision time before the sizing loop. No new file, store, or job. No logging was changed by this check.
- **One recommended action:** before the next regime-pass day, record the broker's positions at decision time in the decision log's `budget` block as a `broker_positions` list. Do not change any logging without the user's go-ahead.
- **Milo's verification:** driver reproduces (exit 0, `assertions_passed: true`, identical verdicts across runs); the ordered candidates, scores, D/C tie, and screened order confirmed from the JSON (produced == expected exactly); the already-open skip confirmed (produced == expected, state file unchanged by dry-run, SHA-256 identical); the quantities verdict confirmed (produced == expected only under the assumed-empty broker positions, `match_under_assumption: true`, reproduced false); the "untracked existing broker position" skip confirmed as real production code (`strategy_runner.py:3007`, `blocked_symbols` at :2989, `paper_positions` at :2937); the sizing inputs' sources confirmed from the JSON; the archive inventory confirmed (no `broker_state.json`, no `.cache/bars/`, `memory.db` 0 decisions/0 tax lots); the decision log's excluded fields confirmed (the expected answers were NOT used as replay inputs). No reserved data read; no broker calls; no orders; no strategy/gate changes; no tuning; no logging changes.

Sheet row 297; registry 63 lines.

## 2026-12-08 — Preview-selection broker positions v1 — COMPLETED, verified, logged. ITEM CLOSED.

**User-approved implementation of preview-selection-archive-check-v1's one recommended action.**

- **The change (main repo, agentic-p0):** the local decision log's `budget` block now records the paper-position snapshot sizing already fetched — symbol, quantity, and market notional per position — with a status that separates a confirmed empty account from unavailable or not-requested positions. In `strategy_runner.py`, sizing's existing single `broker.paper.positions()` fetch now goes through `_paper_positions_snapshot_for_sizing`, which returns the exact positions dict sizing consumes plus the budget fields serializing that same snapshot (no second fetch). Both dry-run and non-dry-run summaries unpack the fields into `budget`. Early-return summaries that previously had no `budget` block (guardian-halted, market-closed, regime-blocked, breadth-blocked) now carry a minimal budget block with only the not-requested snapshot fields — **no broker call on blocked days**. `broker_alpaca.py`: `AlpacaLeg` exposes `last_positions_status`/`last_positions_error` metadata; fetch failure still returns `{}` to sizing exactly as before, but is now distinguishable from a confirmed empty account. `fake_dual_broker.py`: `FakeLeg` mirrors the same fetch-status metadata. `after_hours.py`: same treatment for consistency. `test_broker_positions_logging.py` (new, 8 tests).
- **Status representation in `budget`:** `"ok"` + list of `{symbol, quantity, market_notional}` sorted by symbol (empty list = **confirmed empty** account); `"unavailable"` + `null` + reason (fetch failed or malformed data, never a fabricated empty list); `"not_requested"` + `null` + reason (sizing never ran). Decision logs stay in gitignored `.cache/`; no account snapshot published to GitHub.
- **Verification (synthetic pass-day fixture, trace day 2026-12-07, synthetic positions only):**
  - **Run A (confirmed empty): PASS.** Log recorded `broker_positions_status: "ok"`, `broker_positions: []`, proposed orders unchanged (F buy 2, A buy 3, G buy 3, D buy 3).
  - **Run B (untracked F): PASS.** With one synthetic, untracked share of F held while F was selected, the preview skipped F at sizing ("untracked existing broker position; not mixing strategy and manual lots"), recorded `{"symbol": "F", "quantity": 1.0, "market_notional": 120.0}`, and proposed A buy 4, G buy 4, D buy 4. With F skipped, `eligible_new_count` falls from 4 to 3 and `target_notional` rises from $625.00 to $833.33.
  - **Fresh archive-only replay of Run B: PASS.** Using only preserved artifacts (bars, allowed decision-log fields including the new `budget.broker_positions` snapshot, preserved `strategy_state.json`, production code/config defaults), the replay reproduced both the F untracked-position skip and the exact remaining quantities (A buy 4, G buy 4, D buy 4), including recomputing `existing_notional` from the snapshot's strategy-symbol positions plus the logged open-buy reservations (both $0.00 here, matching the logged value). The preview's proposed orders were expected answers only, never replay inputs.
  - **Older log without the snapshot: PASS.** With `broker_positions`/`broker_positions_status` removed from Run B's log, the replay reported quantities **not reproducible** and produced no orders, rather than assuming an empty account.
- **Full agentic-p0 suite: 514 passed** (506 before + 8 new), rerun by Milo.
- **ITEM CLOSED:** proposed quantities are now reproducible from preserved artifacts on future regime-pass days, and older logs without the snapshot continue to report quantities as not reproducible.
- **Milo's verification:** driver reproduces (exit 0, `assertions_passed: true`, deterministic on re-run); Run A, Run B, archive-only replay, and older-log verdicts confirmed from the JSON (produced == expected exactly; older log `quantities_reproducible: false`, orders null); the code diff inspected (single fetch reused for sizing, no broker call on blocked days, sizing behavior unchanged, three-status representation correct, malformed data → unavailable never a fabricated empty list); full suite 514 passed rerun by Milo. Synthetic positions only; no live-account positions read or recorded; no account snapshots published; sizing behavior unchanged (logging only); no reserved data read; no orders placed; no strategy/gate changes; no tuning; Friday's operating review and January's gate unchanged.

Sheet row 298; registry 64 lines.

## 2026-12-08 — Logging item accepted/closed; positions-unavailable guard authorized

- **Logging item ACCEPTED and CLOSED** (user decision Dec 8, 2026 ~08:28 EST). The Ford replay and the older-log refusal are sufficient; no more archive tests needed.
- **Separate issue tracked before any future paper submission:** if the position lookup fails or returns malformed data, skip sizing new entries and report "positions unavailable." A successful lookup with zero positions continues normally. Keep cancellation, reconciliation, and protective exits out of scope; don't disable them with a blanket halt.
- **Guard verification authorized (fake broker only):** an unavailable snapshot produces zero new-entry submit calls, while a confirmed-empty snapshot preserves the existing behavior. No paper or live order is authorized. Friday's operating review and January's gate stay unchanged.

## 2026-12-08 — Preview-selection positions guard v1 — COMPLETED, verified, logged

- **Guard:** if the paper-position lookup fails, raises, or returns malformed data, new-entry sizing/submission is skipped and the summary/decision log reports **“positions unavailable; new-entry sizing skipped.”** A successful zero-position lookup continues normally.
- Implemented in `strategy_runner.py` and `after_hours.py` immediately after the single sizing snapshot. No early return or blanket halt: protective exits, cancellation paths, and end-of-run reconciliation remain downstream/reachable and unchanged.
- **Fake-broker verification:** unavailable **PASS** — selected F/A/E/G/D, zero orders, **0 new-entry submit calls**, 0 live submit calls, required report, downstream `state_sync`/`stop_sync`/`protection`/`reconcile` present and reconcile ok. Confirmed empty **PASS** — existing F buy 2, A buy 3, G buy 3, D buy 3 and 4 fake submit calls. Scoping **PASS**.
- Milo reran the driver twice deterministically, read the note/JSON, inspected diffs/tests, and reran the full suite: **522 passed** (514 + 8).
- Fake broker only; no paper/live order authorized or placed; no reserved data; no strategy/gate changes or tuning; Friday's review and January's gate unchanged.
- Sheet row 299; registry 65 lines.

## 2026-12-09 — Historical-universe audit, January 2, 2024 — COMPLETED

- **Verdict: partially reproducible from accessible data.**
- Original 133 seed list: no documented membership rule found; historical membership cannot be reconstructed; fixed-universe replay label stands.
- Alternative tested separately: S&P 500 only, a large-cap index rather than the full U.S. market. Dec 18, 2023 additions/deletions establish boundary membership on Jan 2, 2024; WHR/ZION subsequently left effective Mar 18, 2024 (later record verification only). Identity should key on CIK/CUSIP, with ticker as a dated attribute (FB→META; PKI→RVTY).
- Accessible historical list is ticker-based/manual and selected-changes evidence is incomplete: absence means membership unknown, not proof of non-membership. No accessible official dated full constituent snapshot with stable IDs was found.
- Recommendation: stop after this example; extend only for a future separately registered point-in-time-universe design with official/licensed constituent history and stable identifiers.
- No returns analysis, model training, purchases, or orders. Preview, Friday review, January gate, and trading permissions unchanged.
- Sheet row 300; registry 66 lines.

## 2026-12-09 — Historical-universe audit accepted and closed

User accepted and closed the January 2, 2024 audit. Keep 133-name results labeled “fixed-universe replay.” Treat the S&P 500 example as separately sourced evidence of individual membership changes, not a verified full January 2 roster. No further reconstruction, purchase, or backtest for this workstream. Friday's operating review and January's gate stay unchanged.

## 2026-12-09 — Synthetic portfolio risk report + 10-Q novelty audit — COMPLETED

- Portfolio risk: identical $100k/five-$20k/sector weights; correlation 0.10→0.80 raises estimated volatility 11.38%→19.28%. Hypothetical broad/sector shock losses kept separate. No sizing rule, veto, or broker call.
- Filing novelty: return-blind decile-midpoint sample of 10 development-period 10-Qs, 30 claims — already public 16, materially updated 4, first found 7, unknown 3. “First found” is not proof of no earlier disclosure.
- January handoff rehearsal and sell-study design remain queued, not started. Friday review, reserved windows, closed experiments, January gate, and order permissions unchanged.
- Sheet rows 301–302; registry 68 lines.
