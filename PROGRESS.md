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

### 2026-11-26 — B16: cancel/expiry state feedback + exit cancels working buy

User-approved Nov 26, 2026 (options widget, "Yes, build B16 next").
Closes both B15 observations. Built by a subagent, verified by Milo
independently, committed to agentic-p0. The daily job stayed in
preview throughout; every live run went through the fake broker in
temp dirs. No strategy/threshold/cost/config change; no guardian,
regime gate, or January criteria change; no real or paper orders.

- (a) Startup state feedback: after the Loop 5 startup reconcile,
  `manager.reconcile_open_intents(lookup_fn)` syncs every
  SUBMITTED/PARTIALLY_FILLED intent that has a broker_order_id
  against the broker (lookup-only, never submits; an inconclusive
  lookup leaves the intent untouched — a confirmed-accepted order
  is not ambiguous in the Loop 5 sense). `_mirror_cancelled_intents_into_state`
  then mirrors CANCELLED intents into the strategy state — matched
  by the intent_id recorded at submit time ONLY (entries with no
  recorded intent_id, i.e. pre-B16, are skipped; the end-of-run
  reconcile remains the backstop for them). The expected position
  is reduced to the filled qty (removed when nothing filled) and
  the open entry updated/removed consistently. Gated on
  `not dry_run` — dry-run never mutates strategy state.
  Adjustments are logged and reported in a new `state_sync` key
  in both summaries. Entries now record their `intent_id`.
- (b) Exit cancels first: before an exit, `_cancel_entry_orders_for_exit`
  cancels the working entry order(s) on the paper leg AND the live
  leg (no-op while disabled) and sizes the sell to the FILLED qty.
  Confirmation is a fresh open-orders re-fetch (no entry-side order
  with remaining qty may still be open) plus an intent-store
  tripwire: if the entry's intent is still non-terminal, the
  per-order lookup must agree it is terminal — a WORKING status or
  a raising lookup vetoes. Any failure -> the exit is recorded as
  `skipped` with `stage: "exit_cancel"` and the entry stays open
  for the next run (fail-closed). A zero-fill exit closes the entry
  with NO sell. The dry-run preview keeps the entry qty.
- (c) `AlpacaLeg.cancel_order(order_id= / client_order_id=)` (SDK +
  REST fallback; 404 on the DELETE -> None = already gone, success;
  non-404 errors propagate; the SDK's cancel returns None, so the
  final state comes from a follow-up GET; if the GET fails the
  cancel is still confirmed by the successful DELETE and
  filled_qty is None, so the caller uses its pre-cancel snapshot.
  Disabled legs return None). `FakeLeg.cancel_order` + 
  `FileBackedFakeBroker.expire` passthrough. `FakeBroker.expire`
  (DAY order reaching the close unfilled; filled shares stay
  filled) and `apply_partial_fill` now refuses fills on
  cancelled/canceled/expired/rejected orders — a late fill is a
  zero-qty no-op instead of silently re-opening the position.
  `FakeLeg.open_orders()` now also excludes expired/done_for_day,
  matching Alpaca's OPEN query.
- REAL BUG FOUND AND FIXED: `str(OrderStatus.EXPIRED)` is
  `"OrderStatus.EXPIRED"`, so the SDK path's old `.lower()` mapping
  fell through to SUBMITTED — an expired order adopted as SUBMITTED
  would never have cleared. `_normalize_broker_status` /
  `_status_str` map the enum, the value, and the repr to the same
  string; expired/done_for_day -> CANCELLED (an expired DAY order
  is terminally not-filled, not a rejection).
- E2E (test_b16_cancel_expiry.py, 27 tests, all passing): (1)
  expiry overnight — Run 1 buys NVDA qty 2 (limit, unfilled);
  broker expires it; Run 2 -> status `ok` (no drift halt),
  `state_sync` = `[{removed, filled 0}]`, old intent CANCELLED, a
  NEW NVDA buy submitted (fake-0002, new intent), state matches
  the new order's qty. (2) partial fill + cancel — 1 of 2 filled,
  remainder cancelled -> Run 2 `ok`, `state_sync` =
  `[{reduced_to_filled, 1.0}]`, expected/open-entry qty 1.0,
  `existing_notional` = 1 x last close, `open_buy_reservations`
  = 0.0, no new order. (3) exit with working buy — entry 1/2
  filled, signal lost -> buy cancelled FIRST, exit sells only 1
  share via the manager (exit intent sell qty 1, SUBMITTED,
  fake-0002), entry closed; a late fill on the cancelled buy is a
  no-op; Run 3 -> `ok`, no re-opened position, order count stays
  2. (3b) exit with unfilled buy — no sell submitted at all, entry
  closed, only 1 intent ever created. (4) regression — no open
  orders -> behaviour identical. Unit tests cover the status
  mapping, inconclusive lookups, mirror cases, cancel helper
  outcomes, tripwire veto/pass/None, and AlpacaLeg cancel
  (SDK/REST/404/by-client-order-id/disabled).
- Two existing tests were updated for the new exit behaviour
  (both now fill 1 of 2 shares before the exit and assert the
  exit sells 1, not 2, with the buy cancelled): B13
  `test_exit_goes_through_manager_after_entry` and B15
  `test_e2e_open_sell_reserves_nothing` (AMD still gets the full
  cap, 13 shares).
- Milo's verification: read all diffs in full; ran
  test_b16_cancel_expiry.py himself (27/27); ran the full suite
  himself (**357 passed**, 0 failed — the one failure the agent
  saw in its own run, test_form4_exit.py::test_multi_owner_accession_excluded
  (KeyError), did NOT reproduce on Milo's full run: it passes
  alone, passes in its file (23 tests), and the full suite is
  green — a one-off ordering flake in the agent's run, in a file
  B16 never touched; the Form 4 agent is still working in the
  same tree). Verified the `str(OrderStatus.EXPIRED)` claim
  against the live SDK in the venv (str is "OrderStatus.EXPIRED",
  value is "expired"; both normalizers map all three forms to
  "expired"). Verified `intent_id == client_order_id`
  (build_intent sets intent_id = derive_client_order_id), so the
  startup and tripwire lookups keyed by intent_id are correct.
  Verified the updated B13/B15 tests pin the new behaviour. The
  suite-count arithmetic reconciles: 325 (pre-B16, incl. 18
  filing/SMA tests that live on research-historical, not in this
  tree) - 18 + 27 B16 + 23 Form 4 = 357. A stray byte-identical
  copy of sma_timing.py in the agentic-p0 tree (left over from
  the research-branch checkout) was removed — the file is safe
  on research-historical.
- Known limitations (not in B16): the exit does not cancel the
  attached trailing stop (pre-existing — needs a decision, since
  cancelling it touches the stop-protection path); crash-mid-exit
  is safe by intent determinism (the next run re-derives the same
  exit intent and submit() returns the existing SUBMITTED intent
  — no second sell); a raising per-order lookup in the exit
  tripwire vetoes the exit (fail-closed; the exit decision is re-made
  next run — no exit intent exists yet at the tripwire stage, so
  nothing is re-submitted); a
  never-filled buy's tax lot would close at 0 proceeds only if
  the live leg is ever enabled (lot_id is None in the paper-only
  path, so the close is skipped today); mirror matches by
  intent_id only — no symbol+day+qty fallback for pre-B16
  entries (deliberate: a same-day re-entry with the same qty
  could be wrongly cleared; the live state has no pre-B16 open
  entries since the daily job has only ever run in preview).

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

### 2026-11-27 — B16 reopen: done_for_day correction + trailing-stop coordination

User instruction Nov 26, 2026 (Alpaca order-lifecycle docs): B16
wrongly mapped `done_for_day` to CANCELLED. Verified against the
docs (page updated 2026-11-24): done_for_day = "The order is done
executing for the day, and will not receive further updates until
the next trading day" — NOT terminal; canceled / expired / filled
all say "no further updates will occur". An order may be canceled
"up until the point it reaches a state of either filled, canceled,
or expired" — so a done_for_day order can still be canceled. And an
unfilled order "will continue to count against your available
buying power until it is either executed or canceled" — so a
done_for_day order still reserves budget. The correction has four
parts, all landed:

- (1) DONE_FOR_DAY IS ITS OWN INTENT STATE (order_manager.py). A
  broker report of done_for_day adopts to DONE_FOR_DAY (non-terminal;
  RECOVERABLE_STATUSES, BLOCKING_STATUSES = ("UNKNOWN",
  "DONE_FOR_DAY")). The mirror NEVER touches a DONE_FOR_DAY
  intent's expected position. From there, the startup lookup each
  run adopts: filled -> FILLED, expired/canceled -> CANCELLED
  (releasing the remainder), still done_for_day or inconclusive ->
  stays DONE_FOR_DAY (no UNKNOWN escalation, no alert: the order
  was confirmed accepted, so there is nothing ambiguous to resolve).
  `reconcile_open_intents` now includes DONE_FOR_DAY intents.
  `submit()` re-submitting a DONE_FOR_DAY intent goes to lookup-only
  reconcile (never a second attempt).
- (2) RESERVATION PRESERVED (reconcile.py, strategy_runner.py).
  B15 sizing counts a DONE_FOR_DAY intent's unfilled qty from the
  intent store (the broker's OPEN query excludes it), priced by the
  same chain (limit -> filled average -> last price -> entry price).
  The merge dedupes by broker order id, preferring the broker list
  — an order the broker still lists as open is counted once, via the
  broker list. The filled shares are never in both (reservation uses
  remaining = qty - filled only). The end-of-run reconcile counts
  the same remainder (via _open_orders_including_done_for_day, so
  sizing and reconcile cannot disagree).
- (3) ORIGINAL RECONCILED BEFORE ANY REPLACEMENT: while a
  DONE_FOR_DAY intent is unresolved for a symbol, NO new order for
  that symbol may be submitted — it blocks like UNKNOWN (a second
  intent is persisted BLOCKED with no place call; re-submitting the
  SAME intent reconciles by lookup only). The block clears only when
  the lookup adopts FILLED or CANCELLED. Only a confirmed expired or
  canceled status releases the unfilled remainder.
- (4) TRAILING STOP + STRATEGY EXIT COORDINATION (the third test's
  requirement). The exit now cancels the trailing stop FIRST (on
  both legs, confirmed by a fresh open-orders re-fetch, fail-closed:
  if the stop cannot be confirmed cancelled, the exit is skipped and
  the entry stays open, so the stop remains in place). The exit
  size is then re-derived from the leg's current position (the stop
  may have sold shares between the buy-cancel and the stop-cancel)
  — never more than is held. If the exit then fails to submit (a
  None result — broker failure, guardian gate, or manager UNKNOWN)
  after the stop was cancelled, the shares are UNPROTECTED: a
  CRITICAL alert fires (alerts.log + the intent store, stage
  `exit_unprotected`), the entry stays open, and the next run retries
  the LOOKUP only — the exit itself is never re-submitted (exact-once);
  a new exit can only be derived after the UNKNOWN intent resolves
  (lookup adoption or human resolution). [Wording corrected Nov 27,
  2026: the earlier text said "the exit retries next run", which is
  wrong for an UNKNOWN exit.] The buy-cancel path also
  handles the invisible DONE_FOR_DAY order (cancel by client_order_id
  when the intent is non-terminal) and the tripwire no longer treats
  done_for_day as confirmation the order is gone (it VETOES). A None
  cancel result is adopted as CANCELLED only when the per-order
  lookup ALSO returns None (two independent "not found" answers).
  The startup mirror syncs trailing stops after state changes: a
  removed entry's stop is cancelled (an orphaned stop could
  short-sell); a reduced entry's stop is cancelled and re-attached
  for the filled qty, with a CRITICAL alert on failure. Entries
  record `trail_stop_id` + `trail_percent`.

TWO REAL BUGS FOUND + FIXED DURING THIS WORK:
- Account scoping in reconcile(): the merged list counted the paper
  DONE_FOR_DAY remainder on the LIVE leg too, producing a
  `live:NVDA unexpected open position 1.0` drift halt. Fixed by
  scoping intent-derived orders by account (reconcile() passes
  account=leg_name; sizing passes account="paper"); pinned by a
  unit test.
- `StrategyState` has no `.get()`: the first
  `_sync_trailing_stops_after_mirror` called
  `state.get("open_entries")` and crashed two B16 e2e tests. Fixed
  to `getattr(state, "open_entries", None)`.

THE THREE FAKE-BROKER TESTS (test_b16_done_for_day.py, 26 tests: 20
unit + 6 e2e; full suite 360 passed, Milo's run):
- (1) OVERNIGHT RESUMPTION: Run 1 buys NVDA qty 2 @ limit 167.25,
  fills 1, becomes done_for_day. Run 2: status ok (no drift halt),
  state_sync [], done_for_day [{NVDA, filled 1.0, remaining 1.0}],
  intent DONE_FOR_DAY, attempts 1, order count 1, open_buy_reservations
  167.25, existing_notional 334.51 (1 x 167.26 + 1 x 167.25), expected
  position stays 2.0. Then the 2nd share fills. Run 3: status ok,
  done_for_day [], intent FILLED, attempts still 1, order count still
  1, open_buy_reservations 0.0, existing_notional 334.52, 2 held.
  Exactly ONE submission attempt; no replacement while unresolved.
  (1b) With AMD in an uptrend, AMD is sized to 8 shares (vs 13 with
  no reservation); intended notional 572.87 — B15's 572.88 differs by
  a cent because the fixture's latest session shifted (ask 71.6092,
  not 71.61); the test derives it from the fixture and the qty (8)
  is the proof.
- (2) FILL DURING CANCELLATION: Run 1 buys NVDA qty 2, fills 1; the
  2nd share is armed to fill mid-cancel. Run 2 (signal lost): the
  hook fills the 2nd share, completing the order — the cancel result
  reports filled 2.0 (status filled, not cancelled: a fill that
  completes the order before the cancel lands is the broker's
  correct answer). The exit sells 2 (not the pre-cancel 1); exit
  intent sell qty 2.0, SUBMITTED, fake-0002; buy status filled,
  filled 2.0; stop cancelled; entry closed; expected positions {};
  2 held (sell unfilled).
- (3) TRAILING STOP + STRATEGY EXIT: (3a) Exit first: stop
  cancelled, sell qty 2 submitted; after filling the sell,
  triggering the cancelled stop sells 0 — total sold stays 2.0,
  held 0. (3b) Stop first: stop sells 2, then Run 2 sees 0 held and
  submits no sell (order count stays 1), entry closes, total sold
  2.0, no alert, alerts table empty. (3c) Exit failure: stop
  cancelled, exit submit fails (never accepted) -> CRITICAL
  "unprotected" alert in alerts.log + 2 intent-store alerts for the
  exit intent (the manager's "lookup inconclusive" + the exit's
  "unprotected", both unresolved), skipped stage exit_unprotected,
  entry stays open (qty 2.0), no sell submitted, total sold 0.0,
  exit intent UNKNOWN, attempts 1, broker_order_id None. Run 3:
  exit NOT re-submitted (UNKNOWN blocks NVDA), order count still 1,
  total sold 0.0, entry still open, alert persists, still 2 alerts.

REMAINING EXPOSURE (for the user's soak decision — reported, not
decided):
- An UNKNOWN exit intent blocks its symbol INDEFINITELY with no
  admin/resolution path. Test 3c is the case: the exit may or may
  not have been accepted; the strategy must not submit a second
  exit, so the position stays unprotected and blocked until a human
  resolves it. This is the B3 exact-once tradeoff, not a bug — but
  it needs a human procedure before the soak.
- A stop firing with no signal-loss exit leaves a STALE ENTRY: the
  stop is not in the intent store, so nothing mirrors a stop fill
  into the strategy state; the end-of-run reconcile then halts on
  drift (fail-closed). The startup sync only handles mirror
  adjustments (cancelled/expired entries), not stop fills.
- A stop-fill's P&L is not attributed to the decision: when the
  stop already sold the shares, the exit records realized_pl 0
  (exit_qty 0); the stop fill price is not fetched.
- RESIDUAL RACE: the stop could elect between the cancel
  confirmation and the exit submit. Only an OCO/bracket order
  eliminates that; the strategy does not use bracket orders.
- The LIVE leg's exit has no intent/exact-once protection
  (pre-existing; the live leg is disabled in the paper-only
  configuration, so it is unreachable today).
- The real leg's get_by_client_order_id returns no prices, so a
  DONE_FOR_DAY market buy's reservation prices from
  last_price/entry_price (the existing chain), not from a filled
  average.
- Milo's verification (Nov 27, 2026): read all diffs in full
  (order_manager, reconcile, strategy_runner, fake_broker,
  fake_dual_broker, broker_alpaca, test_b16_cancel_expiry); ran the
  new tests himself (26/26) and the full suite (360 passed, 0
  failed); checked the three tests' exact assertions against the
  user's criteria (all match); verified guardian.submit returns
  None on failure (so the exit_unprotected path is reachable);
  verified the real AlpacaLeg.open_orders() gains client_order_id +
  order_type on both the SDK and REST paths. Count reconciliation:
  the pre-reopen 371 was measured on a tree that included the
  research files (Form 4: 27 + SMA: 10 = 37), which now live on
  research-historical; the agentic-p0 baseline is 334, and 334 + 26
  new = 360.

### 2026-11-27 — B16 CLOSED as passed in simulation (user decision)

B16 (cancel/expiry state feedback + the done_for_day reopen) is
closed as PASSED in simulation, per the user's decision Nov 27,
2026. The overnight reservation trace (1 share reserved overnight,
167.25; attempts 1; final 2 held / 0 reserved; no replacement while
unresolved) and the fill-during-cancel trace (exit sells the final
confirmed 2, not the pre-cancel 1) answer the original B16
questions. Overall SOAK READINESS stays OPEN for B17 (operator
resolution path, stop-fill startup mirror, stop-fill P&L
attribution, race detection, live-leg exact-once, real-leg lookup
prices; plus the three-outcome traces, the unprotected-shares
measurement, and the oversized-stop interval). OCO/bracket stays
DEFERRED; the daily job stays in preview; the January decision
stays separate. No B16 code changed in this closure — it is a
status decision on the work already landed (agentic-p0 b20fb52 /
remote 475496d) and verified (26/26 new tests, full suite 360
passed, Milo's run).

### 2026-11-27 — B17: remaining-exposure fixes (simulation only)

B17 closes the six remaining-exposure items from the B16 reopen,
plus the three-outcome simulator traces, the unfilled-exit
measurement, and the oversized-stop interval the user pinned down
for sign-off. Fake broker only; daily job stays in preview
(dry-run); no strategy/threshold/cost/config change; OCO/bracket
stays DEFERRED per the user's Nov 27, 2026 decision. B16 itself is
already closed as passed in simulation; overall SOAK READINESS
stays OPEN for the user's call after this report. No B17 item
touches the January gate, the frozen holdout, or any registered
design.

**B17.1 — Operator resolution path for UNKNOWN/BLOCKED intents.**
New `scripts/resolve_intent.py` + `OrderManager.resolve_intent`
(17 tests: 11 unit + 5 CLI + 1 e2e). Lookup FIRST via
`get_by_client_order_id`; if the broker has the order it is adopted
through the normal reconcile path. If inconclusive, a human
decision is required (`never_accepted` -> REJECTED, or `accepted`
with the broker's confirmed status/filled qty), with a reason AND a
structured evidence reference `{source, scope, result}`. A timeout
or repeated 404 alone is INSUFFICIENT — refused, block stays. An
empty orders list ALONE is explicitly insufficient — the reference
must name the symbol AND the client_order_id (or broker order id)
in its scope/result; "the orders list came back empty" names
neither and is refused. `--check-orders-list` builds the evidence
from the leg's full-history list (`list_orders(status="all")`) and,
if that list HAS the order, flips the decision to `accepted` and
adopts it instead of recording a false "never accepted". The
resolution is an APPENDED row in a new `resolutions` table
(intent, resolver, timestamp, decision, reason, evidence JSON,
previous/new status, attempts at resolution, broker_order_id at
resolution) plus `resolved_by`/`resolution_reason` on the intent;
attempts, broker_order_id, and prior status history are never
overwritten. Without `--confirm` the CLI only reports and changes
nothing; it NEVER submits an order (exit codes 0 OK / 1 refused /
2 usage error). A BLOCKED intent is refused ("never submitted;
resolve its blocker instead") and unblocks after its blocker
resolves. E2e (B16 test-3c scenario): UNKNOWN exit REJECTED with
attempts 1 preserved; Run 3 re-derives the exit with a fresh intent
id (`exit_attempt=1`), SUBMITTED, attempts 1; order_count 2.

**B17.2 — Startup mirror of trailing-stop fills.** New
`_stop_fill_state` (stop's status + cumulative filled_qty BY ORDER
ID, never inferred from absence in the open-orders list; the list
is used only to FIND the stop) and `_mirror_stop_fills_at_startup`
(after the intent mirror, before any new submission). If the leg's
position is lower and the stop's fills account for the shortfall
exactly, the entry is reduced to held (or removed at 0 held) and
recorded in `stop_sync`; if the fills do NOT account for it ->
`unaccounted_shortfall`, genuine drift, the reconcile halts as
today; higher position -> halt as today. Ambiguous stop state
(lookup None / raises / unrecognized status) -> the entry is
marked `stop_state_unknown` and the exit stays BLOCKED across
restart. When the mirror REMOVES an entry it also closes the
decision + tax lot with the stop's fill price and realized P&L
(B17.3 overnight path). E2e: full stop fill 2 @ 160.00 -> entry
removed, `stop_fill_mirrored_removed`, decision realized_pl -14.53
(entry 167.26668907752102); partial 1 @ 160.00 -> entry reduced to
1.0, decision stays open.

**B17.3 — Attribute stop-fill P&L.** When the exit closes an entry
whose shares the stop already sold (exit_qty 0 after
re-derivation), the stop's `filled_avg_price` is fetched by
order-id lookup and realized_pl = (stop price - entry price) x
stop-sold qty + (exit price - entry price) x exit qty, in the same
decision/tax-lot fields the normal exit records. If the price
cannot be fetched, realized_pl is NULL (unknown), explicitly NOT 0,
plus a CRITICAL alert (`memory.close_decision` / `close_tax_lot`
now accept None; `actually_up` is None when the exit price is
unknown). E2e (trace (a)): stop_sold_qty 2.0 @ 160.00, exit_qty
0.0, decision exit_price 160.00, realized_pl -14.53, no
unprotected alert.

**B17.4 — Race detection (detection, NOT prevention).** After the
exit submits, `_check_exit_oversell` re-checks each cancelled stop
BY ORDER ID; if (stop filled delta since cancel + exit ORDERED
qty) > held at exit time -> `guardian.manual_halt` + CRITICAL
alert. An inconclusive post-submit lookup halts the same way
(fail-closed). Stated plainly in the code comments and alert text:
the oversell has already happened when it fires. E2e (fake-broker
hook elects the stop between the cancel confirmation and the
submit): detection {held 2.0, exit_qty 2.0, stop_filled_qty 2.0,
total_committed 4.0}; run status `needs_attention`; filling the
exit takes total sold to 4.0 and held to -2.0 (the short is
visible — the detection was real, not a false alarm).

**B17.5 — Live-leg exact-once protection.** The live entry AND
live exit are routed through the OrderManager (account="live",
live leg's lookup) WHEN THE LIVE LEG IS ENABLED; while disabled
the direct no-op call stays exactly as today — NO intents are
created for a disabled leg (a disabled leg's submit returns None,
which would wrongly become UNKNOWN). Live startup reconcile is
account-filtered. One real bug found and fixed by the live-exit
test: the exit loop popped BOTH paper and live expected positions
even when the live exit did not submit — the live leg still held
the shares, so the end-of-run reconcile halted on live drift
(expected 0, actual 2). Now the live expected position is KEPT
when the live exit is pending and cleared only when it resolves
(FILLED -> flat; CANCELLED/REJECTED -> entry re-created with its
expected position). E2e (fake live leg enabled, test-only config,
separate `broker_state_live.json` store): live entry fail -> live
intent UNKNOWN attempts 1, live order_count 0, paper SUBMITTED,
Run 2 still 0/UNKNOWN/attempts 1; live entry drop -> adopted by
post-submit lookup, 1 live order, Run 2 still 1; live exit fail ->
paper order_count 2, live order_count 1 (buy only), live exit
UNKNOWN attempts 1, `pending_exits["live:NVDA"]` exit_unknown,
status ok (no drift halt after the fix), Run 3 still 1/UNKNOWN/
attempts 1 with the same exposure_started_at.

**B17.6 — Real-leg lookup returns prices.**
`AlpacaLeg.get_by_client_order_id` now returns `limit_price` +
`filled_avg_price` on BOTH the SDK and REST paths (404 still
None; None means "no price", never 0.0). New
`list_orders(status="all", limit=500)` — the broker's own full
order history, the B17.1 independent-confirmation source.
`attach_trailing_stop` passes a deterministic client_order_id
through on both paths. Reservation chain (unit): market buy with
filled_avg 167.20 -> (167.20, "filled_avg_price") (not last_price
170.00 or entry_price 165.00); without a filled average ->
(170.00, "last_price"); limit buy -> (167.25, "limit_price").
Verified only against stubbed SDK/REST responses (B13 tests) —
NOT against live Alpaca (paper-only, live leg disabled).

**Event traces (all e2e through main.py, fake broker; NVDA entry
price 167.26668907752102). Rules asserted in all three: the
strategy exit stays BLOCKED while the stop can still execute; once
the stop's final state is confirmed, fills are reconciled and any
exit is sized from the REMAINING position (never the pre-cancel
qty); total sold never exceeds the position held; the oversell halt
+ CRITICAL alert stay.**

- **(a) Stop FILLS while cancellation is pending.** Run 2: exit
  loop cancels the stop; the stop sells 2 @ 160.00 before the
  cancel confirms; exit re-derived -> exit_qty 0, NO sell
  submitted; order_count 1 (buy only); total sold 2.0; held 0.0;
  stop attribution 2.0 @ 160.00, decision realized_pl -14.53; no
  unprotected alert. Unprotected window: none — the shares were
  sold by the stop itself.
- **(b) Stop PARTIALLY FILLS before cancellation is confirmed.**
  Run 2: stop sells 1 @ 160.00, then the cancel confirms; exit
  re-derived -> sell SUBMITTED qty 1.0 (not the pre-cancel 2.0);
  order_count 2; total sold 1.0 (the stop's 1; the sell unfilled);
  held 1.0; attribution stop_sold_qty 1 @ 160.00, stop_realized_pl
  -7.27, exit_qty 1; pending record `paper:NVDA` qty 1, filled 0,
  exposure_uncertain False; protection held=1, exit-pending=1,
  protected=0, unprotected=1. Filling the exit -> total sold 2.0,
  held 0.0.
- **(c) Cancellation status UNKNOWN across restart.** Run 2: exit
  loop asks to cancel the stop; the broker applies the cancel but
  DROPS the response (TimeoutError) and hides the stop from the
  open-orders view for the rest of the process; lookup
  inconclusive; NO exit submitted; run ends skipped stage
  `exit_stop_cancel`; entry stays qty 2; order_count 1; total sold
  0.0; held 2.0; `stop_cancel_requested_at` persisted on the entry
  (2026-11-27T08:06:23.930013+00:00). Run 3: startup reconcile
  looks the stop up BY ORDER ID -> status cancelled, filled 0;
  records `stop_cancel_confirmed` with the unprotected window
  start 08:06:23.93 -> end 08:06:25.83 (~1.90s), uncertain=True
  ("the exact moment the stop stopped protecting is unknowable
  while its status was unknown — the true unprotected duration is
  bounded by the cancel-request time and the confirmation time");
  then the exit is derived and sell SUBMITTED qty 2.0; order_count
  2; held 2.0.

**Unfilled-exit trace (Detail 2) — exposure record DURABLE across
restart.** Stop confirmed cancelled, replacement exit ACCEPTED but
UNFILLED. The record lives in `StrategyState.pending_exits`
(persisted in the state file), not in memory. Run 2 (exit
accepted): held 2.0, exit-pending 2.0, protected 0.0, unprotected
2.0, exposure_started_at 2026-11-27T08:05:08.992074+00:00. Run 3
(restart): SAME values, SAME exposure start — not reset, not zero;
order_count stays 2 (no duplicate exit). Run 4 (exit partially
fills 1): held 1.0, exit-pending 1.0, unprotected 1.0 — reduced by
EXACTLY the quantity sold. Run 5 (remaining 1 fills): held 0.0,
unprotected 0.0, exposure ended 08:05:14.532702 reason "sold",
record removed, total sold 2.0. Each share's exposure interval
ends when it is sold OR protection is confirmed restored. Wording
corrected everywhere (Detail 2): for an UNKNOWN exit, the next run
retries the LOOKUP only — the exit itself is never re-submitted
(exact-once); a new exit can only be derived after the UNKNOWN
intent resolves. (B16 test 3c now also asserts the UNKNOWN exit's
exposure record survives restart: same exposure_started_at, still
2 unprotected shares in Run 3.)

**Oversized-stop interval (Detail 3) — SAME no-cap fake broker
before AND after the fix.** Before fix (reproduced the short):
entry qty 2, only 1 share filled, stop attached at qty 2 (the
entry qty); trigger before any resize with the cap disabled
(`stop_cap_disabled` — the stop sells its full nominal qty):
stop sells 2.0 against 1 held share -> position -1.0, a visible
short; stop filled_qty 2.0. After fix — per-step table (resize
order is cancel-old-then-attach-new, chosen so two independently
executable stops never protect the same shares twice; the cost is
a brief unprotected window, recorded explicitly). Attach (stop
sized to the FILLED qty only, 1, not the entry qty 2): step 1
attach_start_no_working_stop sellable 0.0 / held 1.0 /
unprotected 1.0; step 2 new_stop_attached sellable 1.0 / held 1.0
/ unprotected 0.0. Unprotected window start 08:05:16.77 (bounded
by the last run — the exact fill time is unknowable from the
store) -> end 08:05:18.36, ~1.58s, uncertain=True, 1 share. 2nd
share fills -> resize (old stop qty 1 cancelled BY ORDER ID, new
stop attached qty 2 — a NEW broker id under the same deterministic
coid): step 1 resize_start_old_stop_working sellable 1.0 / held
2.0 / unprotected 1.0; step 2 old_stop_cancel_confirmed sellable
0.0 / held 2.0 / unprotected 2.0; step 3 new_stop_attached
sellable 2.0 / held 2.0 / unprotected 0.0. Unprotected window
(step 2 -> step 3): 08:05:20.147562 -> 08:05:20.147728, 0.0s
in-simulation (sub-millisecond), uncertain=False, 2 shares.
Sellable never exceeds held at any step (max 2.0 vs 2.0 held).
The double-protection window (old stop qty 1 still working when a
new stop qty 2 attaches -> sellable 3 vs held 2) does NOT occur
under cancel-first ordering — that is exactly what
attach-new-then-cancel-old would create, and why it was rejected:
both stops could fire and oversell (the B17.4 failure), which is
worse than the brief unprotected gap. Protective quantity
verified at attach and as fills arrive: at attach the stop is
sized to the filled qty (1); the startup size sync attaches it
when the first fill arrives (an unfilled limit buy gets NO stop —
this deliberately changed the B13 `trail_calls` assertion 1 -> 0
and the B16 3a/3b/3c setups, which now need an intermediate resize
run); if the old cancel cannot be confirmed by order id, the
resize is DEFERRED (old stop stays working, possibly undersized —
no new stop is attached, so two live stops can never protect the
same shares twice). A bug the after-fix test caught and fixed: the
size sync originally read `held` from the entry record's qty (the
entry qty for a partially-filled buy), which would have attached
an oversized stop (2) for 1 held share — it now reads held from
`positions()` (the shares actually held); if positions() cannot be
fetched it logs a warning and returns without resizing
(fail-closed). Orphaned stops (0 held) are cancelled.

**The protection tradeoff.** What the stop protects: adverse price
moves while the position is held — it sells automatically at the
trail without any runner decision; its cost is that it can fire on
noise and it can fire while the runner is mid-exit (the oversell).
What the exit protects: signal loss — the thesis is gone, so the
position should be closed even if the price has not fallen to the
trail; its cost is that it only protects once it executes — an
accepted-but-unfilled exit leaves shares held with no stop (the
unfilled-exit trace: 2 shares unprotected from the stop-cancel
confirmation until the exit fills). Cancel-stop-then-exit (B17's
order): a brief unprotected gap between the stop's cancel
confirmation and the exit's submission/confirmation — measured and
recorded (trace (c): ~1.90s, 2 shares, bounded/uncertain; resize:
0.0s in-simulation, 2 shares). Exit-then-cancel-stop: no
unprotected gap, but the stop can fire while the exit is in flight
— the oversell (4.0 committed vs 2.0 held in the B17.4 test,
ending at held -2.0). B17 chooses cancel-first because an oversell
(a short) is worse than a brief unprotected gap, and the gap is
measured, bounded, and recorded per share. The stop-first path
(stop fills during cancel) costs nothing in protection — the
shares were sold by the stop itself — and the exit is re-derived
from the remaining position with the stop's P&L attributed.

**Intervals where the runner could only alert (detection, not
prevention).** (1) B17.4 oversell: detection fires after the exit
submitted and the stop also filled — the oversell (4.0 committed
vs 2.0 held) has already happened; 2 shares beyond the position;
the fill then takes held to -2.0. The runner halts + CRITICAL
alert; it cannot undo the sells. Prevention (OCO/bracket) is
deferred by the user. (2) Trace (c) unprotected window: ~1.90s, 2
shares, uncertain=True (bounded by cancel-request and confirmation
times). The runner records it; it cannot know the exact moment
the stop stopped protecting while its status was unknown. (3)
Oversized-stop attach window: ~1.58s, 1 share, uncertain=True
(bounded by the last run; the exact fill time is unknowable from
the store). The runner records it; it cannot retroactively protect
shares between a fill arriving and the next run's startup sync.
(4) Resize gap (cancel-old-then-attach-new): 0.0s in-simulation, 2
shares, uncertain=False — but in production this is the real
broker round-trip between the cancel confirmation and the attach
(network latency + broker processing). The runner cannot eliminate
it; cancel-first was chosen because the alternative
(attach-new-then-cancel-old) creates a double-protection window
(sellable 3 vs held 2) where both stops could fire. (5)
Unfilled-exit exposure: 2 shares unprotected from the stop-cancel
confirmation until the exit fills (in the test, 08:05:08.99 ->
08:05:14.53, ~5.5s in-simulation; in production this is however
long the exit sits unfilled — minutes to a session). The runner
records it durably and reduces it exactly as fills arrive; it
cannot shorten it.

**Milo's verification (Nov 27, 2026):** read all diffs in full
(order_manager, broker_alpaca, memory, fake_broker,
fake_dual_broker, strategy_runner (1,688 diff lines),
scripts/resolve_intent.py, both new test files, the B13/B16 test
changes); ran the full suite himself (399 passed, 0 failed,
226.90s) and re-ran the four affected test files after a
comment-only fix (83 passed); checked every criterion against the
user's requirements: B17.1 (lookup-first; no change without
--confirm; timeout/404 alone AND empty-list alone both refused;
evidence reference recorded; attempt history preserved; never
submits — confirmed by reading the CLI: no submit call anywhere);
B17.2 (stop state BY ORDER ID via _stop_fill_state; ambiguous ->
exit blocked; mirror only when the stop's fills account for the
shortfall; unaccounted shortfall / higher position still halt);
B17.3 (stop fill price attributed; NULL not 0 when unfetchable,
with CRITICAL alert); B17.4 (post-submit oversell -> halt +
CRITICAL, detection wording in code and alert); B17.5 (live entry
+ exit through the manager only when enabled; no intents while
disabled — verified in the code and the e2e tests); B17.6
(limit_price + filled_avg_price on both SDK and REST lookup paths,
404 still None — stub-tested only, NOT against live Alpaca);
traces (a)/(b)/(c) assertions read and matched to the user's
criteria exactly; unfilled-exit case (durable record, 2
unprotected after restart, partial fill reduces by exactly 1);
oversized-stop before/after on the SAME no-cap broker (short
reproduced before: net -1.0; after: per-step sellable vs held,
sellable never exceeds held); wording ("retries the LOOKUP only"
— grep confirms zero "retries next run" remnants in
strategy_runner.py/order_manager.py). Two real findings in
verification: (1) the subagent's comment claimed the default
"paper" account keeps existing paper intent ids unchanged — FALSE.
Adding "account" to the canonical hash changes EVERY intent id
(Milo computed it: old 6456fc7093677ae4be78a0900b2a2ae5 vs new
671a24452d2fb4d7f45d3a57d9cd57b9). Milo corrected the comment in
both places (order_manager.py, strategy_runner.py) to state the
truth: safe only because no production intent store exists yet
(soak not started, daily run dry-run/preview, zero orders ever
submitted) — do NOT deploy mid-soak with open intents, or a
re-derived order would get a new id and the old intent would
never be reconciled. (2) The B13 trail_calls 1 -> 0 change is a
real behavior change (an unfilled adopted order now gets NO stop
until the startup size sync attaches one on the first fill) —
justified by Detail 3 and asserted explicitly in the updated
test, and it is the source of the ~1.58s attach window above.
Files changed: strategy_runner.py +1,407; order_manager.py +332;
fake_broker.py +233; fake_dual_broker.py +160; broker_alpaca.py
+104; memory.py +33; test_b13_soak_readiness.py +25;
test_b16_done_for_day.py +79; new scripts/resolve_intent.py,
test_resolve_intent.py (17 tests), test_b17_remaining_exposure.py
(22 tests). Full suite 399 passed (360 baseline + 17 + 22),
Milo's run. `data/edgar_excerpts_v2/manifest.json` modified by
the daily run as usual — excluded from the commit.

**REMAINING EXPOSURE / OPEN ITEMS (for the user's soak decision —
reported, not decided):**
- B17.4 is DETECTION, not prevention. The oversell has already
  happened when it fires; only OCO/bracket eliminates the race.
  OCO/bracket stays DEFERRED per the user's Nov 27, 2026 decision.
- SAME-DAY RE-ENTRY INTENT-ID COLLISION (found Nov 27, 2026, NOT
  fixed — B17 scope): the intent id has no attempt/sequence
  component for ENTRIES, so a same-day re-entry after a close
  reuses the old intent id and the manager returns the old FILLED
  intent, creating a phantom position (expected 2, actual 0 ->
  drift halt). Exits got the fix (`exit_attempts` in the inputs,
  first attempt omits the field so its id is unchanged). Blocked in
  production by `submitted_today`, but needs a decision on whether
  the entry id needs an attempt component too.
- LIVE-LEG STOP NEVER SIZED: the size sync is paper-only, and the
  live stop is attached only in the entry loop if
  `live_filled_qty > 0` at submit time (0 for an unfilled limit
  buy). B17.5's brief was only exact-once protection for the live
  entry/exit; live stop sizing is a separate gap (unreachable
  today — live disabled).
- LIVE-LEG OVERSELL CHECK IS PAPER-ONLY: `_check_exit_oversell`
  re-checks only the paper stop after the exit submits; a live
  stop electing in the same window would not be detected the same
  way (unreachable today — live disabled).
- `pending_exit_filled` snapshot blemish (cosmetic, not fixed):
  the snapshot still shows exit-pending 1.0 because the pending
  record's `filled_qty` is only updated in the
  SUBMITTED/PARTIALLY_FILLED branch — the record itself is removed
  and unprotected is correctly 0. One-line fix in a later pass if
  wanted.
- Trace (b) P&L quirk (PRE-EXISTING, not a B17 change): the
  decision's realized_pl mixes the stop's real fill price (160.00)
  with the exit's unfilled order price (the fixture's dummy last
  price) because the decision is closed at exit-SUBMISSION time.
  The P&L is only final when the exit fills; the stop's attribution
  (-7.27) is recorded separately in `stop_attribution`. Closing a
  decision at submission rather than at fill predates B17.
- After a resize re-attach, the OLD stop's record under the
  deterministic coid is REPLACED by the new stop (new broker id,
  same coid). The old stop's cancel was confirmed by its cancel
  response + the pre-cancel order-ID lookup + the re-fetch before
  the re-attach — but it cannot be re-read by coid afterwards. The
  real Alpaca leg has the same shape (a coid is reusable once the
  original order is terminal; the old order stays retrievable by
  its broker id, which the fake broker's coid-keyed dict does not
  model).
- B17.6 prices and the B17.5 live path are verified against
  STUBS / the fake live leg only — never against live Alpaca
  (paper-only, live leg disabled). Same caveat as B13.
- The five alert-only intervals above (B17.4 oversell; trace (c)
  ~1.90s; attach ~1.58s; resize round-trip; unfilled-exit
  exposure) are inherent to the cancel-first design, not bugs to
  fix inside B17 — they are the cost side of the protection
  tradeoff the user asked to see.

### 2026-11-27 — B18: remaining-exposure fixes (simulation only)

User decision Nov 27, 2026 14:40 EST ("Not yet — let's fix the remaining
exposure first", on the B17 report's soak-readiness question). B18 fixes
the fixable remainder from the B17 report. Fake broker only; daily job
stays in preview (dry-run); no strategy / threshold / cost / config
change; no real or paper orders; no January-gate, holdout, or
registered-design change. Out of scope by the user's own decision or by
construction: OCO/bracket orders (deferred); the alert-only intervals
(inherent to the cancel-first design); verification against live Alpaca
(unverifiable in simulation); the old-stop coid-archive nuance (the
cancel was confirmed before the re-attach).

Files: `strategy_runner.py` (+539/-125), `memory.py` (+11:
`decision_closed()`), `test_b17_remaining_exposure.py` (+41/-7: the
B17 trace-(b) rewrite + one live-exit comment), NEW
`test_b18_remaining_exposure.py` (771 lines, 15 tests: 6 e2e through
`main.py` with the fake broker, 9 unit). Full suite **397 passed, 17
skipped, 0 failed** (Milo's run, 183.42s; the B18 file alone 15 passed).
The 17 skips are 17 separate `_guard_timing` call sites (2 in B13, 4
in B15, 5 in B16-cancel-expiry, 6 in B16-done-for-day — corrected Nov
29, 2026; an earlier line here wrongly called them one parametrized
test) skipped by the pre-existing guard — today was an early-close day
(13:00 ET), so every run after ~12:57 ET skips them; Milo's B17 run
(pre-close) had 0 skipped. Arithmetic: 399 (B17) - 17 skipped + 15
new = 397. No test was weakened.

#### B18.1 — Entry intent-id collision (the headline item)

The entry intent id had no attempt/sequence component: a same-day
re-entry after a close re-derived the SAME intent id as the old FILLED
entry intent, the manager returned the old FILLED intent, and the loop
saw a phantom position (expected 2, actual 0) that halted on drift.
Blocked in production by `submitted_today`, but the intent-store
contract was still wrong. Fix, mirroring the B17 exit fix
(`exit_attempts` in the exit inputs): `StrategyState.entry_attempts`,
a per-symbol sequence persisted in the state file (old state files
load fine via the default), bumped whenever an entry record leaves
`open_entries` because the trade ended — the exit-loop close, the
cancelled-intent mirror removal (filled 0 only; a reduction does not
bump), the stop-fill mirror removal (partial reduction does not bump).
NOT bumped when an entry is re-created after a CANCELLED/REJECTED exit
(same trade continuing; the exit_attempts bump already gives the
re-derived exit its fresh id). Never bumped in dry-run (the exit-loop
pop sits after the dry-run `continue`; the mirrors run under
`if not dry_run`). The entry loop reads the count and includes
`entry_attempt` in the inputs only when > 0, via one shared helper
`_entry_intent_inputs` (it replaced the two identical inline literals
for the paper and live intents — the live entry is the same trade on
the second account, so it carries the SAME attempt). First-attempt ids
are unchanged (unit test: the first-attempt inputs equal the pre-B18
literal exactly, and its id equals the pre-B18 id); attempt 1 differs;
re-deriving at the same attempt reuses the same id (exact-once across
restarts); deriving twice with no attempt component yields the same id
(the pre-fix collision shape, proven by derivation, bug not
reintroduced).

E2e trace (through `main.py`, fake broker): Run 1 buys NVDA qty 2 and
it fills (entry price 167.26668907752102); Run 2 exits on signal loss,
exit submits qty 2, `entry_attempts == {"NVDA": 1}` persisted, decision
still open (B18.5); fill the exit @ 160.00 (total sold 2.0, held 0.0);
Run 3 (submitted_today reset, fixture back to an uptrend) re-buys — a
FRESH intent id ≠ old buy coid, order_count 3 (buy + exit + new buy),
status ok, no drift halt, expected position 2; the decision closed in
Run 3's startup sync with exit_price 160.00, realized_pl -14.53.

#### B18.2 — Live-leg stop sizing

`_sync_trailing_stop_sizes_at_startup` was paper-only. It is now
generalized with a `leg_name` parameter ("paper" / "live"): per-leg
stop fields on the entry record (paper `trail_stop_id/coid/qty` +
`intent_id`; live `live_trail_stop_id/coid/qty` + `live_intent_id` —
the entry loop now stores both), per-leg unknown flag
(`stop_state_unknown` / `live_stop_state_unknown`, each popped only by
its own leg's sync), `"account"` on every synced dict, same
cancel-old-then-attach-new order, per-step sellable-vs-held trace, and
unprotected window. `run_daily` runs the live sync when the live leg is
enabled. The exit loop blocks while EITHER unknown flag is set (a live
stop in an unknown state can still execute). `_protection_record` now
reads the per-leg stop fields (a live pending exit reads the live stop,
not the paper one).

E2e trace (live enabled): live buy partially fills 1/2 — the live stop
attaches at qty 1.0 (held 1.0, sellable ≤ held); the 2nd live share
fills — the live resize old 1.0 → new 2.0, trace sellable [1.0, 0.0,
2.0] vs held [2.0, 2.0, 2.0], window `uncertain: False`, a NEW broker
id under the same deterministic coid; the paper stop resized 1 → 2 as
well; order counts unchanged (no re-buy in the resize runs).

#### B18.3 — Live-leg oversell check

`_check_exit_oversell` re-checked only the paper stop after the exit
submitted. It now runs per leg: `_cancel_trailing_stop_on_leg` tags
every fill with `"account"` (paper/live), `_stop_leg_attribution`
splits the combined fills by that tag (an untagged fill counts as
paper — the pre-B18 shape), the exit loop captures `live_held_at_exit`
(fail-closed on fetch failure, mirroring paper), passes only the paper
fills to the paper check, and runs the live check only when the live
exit actually submitted. The split is load-bearing: a live coid looked
up on the paper leg returns None and would false-halt as inconclusive.
The detection record gains `"account"`.

E2e trace (live enabled, hook electing the LIVE stop between the live
stop-cancel confirmation and the live exit submit — mirroring the B17.4
paper test): exactly 1 detection, account "live" — held 2.0, exit 2.0,
stop 2.0, total_committed 4.0, note contains "DETECTION", "already
happened", "(live leg)"; status `needs_attention`, CRITICAL alert; the
paper check silent. Filling the live exit takes live total sold to 4.0
and live held to -2.0 (the short is visible — real, not a false alarm);
the paper leg is unaffected (sold 0.0, held 2.0).

#### B18.4 — pending_exit_filled snapshot blemish

One-line fix: in `_sync_pending_exits`' FILLED branch,
`pending["filled_qty"]` is now updated from the intent BEFORE the
protection snapshot is built. E2e: exit submits qty 2, fills @ 160.00,
next run's snapshot — action `pending_exit_filled`, exit_pending 0.0
(not the stale 1.0), held 0.0, unprotected 0.0, reason "sold"; the
record is removed; the decision closed at the real fill price (B18.5).

#### B18.5 — Close decisions at fill, not at submission

The trace-(b) P&L quirk (pre-existing, not a B17 change): the exit loop
closed the decision + tax lot immediately when the exit SUBMITTED, using
the quote price as the exit price — so an unfilled exit's recorded P&L
was fiction, and a later CANCELLED/REJECTED exit closed the decision a
second time, overwriting the first close. Now the exit loop does NOT
close when the exit submits (exit_qty > 0 with a manager). The close
happens in `_sync_pending_exits`' FILLED branch via new
`_close_pending_exit_decision(broker, pending, intent, memory,
guardian)`: the exit's `filled_avg_price` fetched BY ORDER ID from the
leg for the pending record's account, combined with the stop attribution
persisted in the pending record at submit time (`stop_sold_qty`,
`stop_fill_price`, `stop_pl` — now on all four pending-record creation
sites, per leg, via `_stop_leg_attribution`). If the exit's fill price
cannot be fetched (lookup None / no `filled_avg_price` / raises), the
entry price is unknown, or the stop leg sold shares whose P&L is
unknown, the close records realized_pl NULL (unknown, explicitly NOT
0 — the B17.3 standard) and fires a CRITICAL alert; proceeds are
likewise NULL when either leg's price is unknown and that leg sold
shares. New `memory.decision_closed()` guards against double-close of
stale pre-B18.5 pending records (close_decision is an unconditional
UPDATE). Immediate close is kept where the price is already final:
exit_qty 0 (the stop sold everything — stop price final), no manager
(no intent store tracks the fill, so there is no pending record and no
later close), or no exit actually submitted (a sell-side entry — old
behaviour preserved). Dry-run unchanged (closes nothing). The submit
run's attribution records the stop leg as final and the exit leg as
`exit_pending: True` (exit_price / realized_pl None); the fill run
appends the final attribution (`final_close: True`). `run_daily`
passes `memory` + the run's `stop_attribution` into
`_sync_pending_exits`; the fill run's `daily_summary` reports the close
(verified: trades_closed 0 → 1).

Test ripple — flagged as required, and only one test changed:
`test_trace_stop_partially_fills_during_cancel` (B17 trace (b)). Its old
assertion (decision closed == 1 right after the exit submits, P&L from
the quote price) encoded the old behaviour B18.5 deliberately replaces
— the builder judged that behaviour the bug (fictional P&L +
double-close hazard), so the update asserts the NEW correct behaviour
with exact numbers, and asserts more, not less: decision open after
submit, pending attribution (`exit_price` / `realized_pl` None,
`exit_pending` True), submit-run `trades_closed` 0, then fill at a
distinctive price (quote+5, ≠ 160.00 and ≠ quote), then close at the
REAL fill price with `trades_closed` 1 and a `final_close` attribution.
Also updated: one stale comment in the B17.5 live-exit test (the live
stop now exists after the resize run). No other test's assertions
changed. B16 3a/3b, B17 trace (a), unfilled-exit, and B13 exit tests
are unaffected (trace (a) is exit_qty 0, immediate close kept; the
others assert entry/protection state, not decision closure).

E2e traces: close-at-fill — exit submits unfilled (closed 0,
trades_closed 0) → fill @ quote+5 → next run closed 1, exit_price ==
fill price, realized_pl == (fill−entry)×2, trades_closed 1.
Cancelled-exit — exit#1 CANCELLED before filling → decision stays
open, entry re-created, re-derived exit#2 (fresh id,
`entry_attempts` 2) → fill exit#2 @ quote+5 → Run 4 closed 1 with
exit#2's price, realized_pl == (fill2−entry)×2, trades_closed 1,
exit#1 still CANCELLED. Unit: real price 165.00 + stop 160.00 →
realized_pl −9.50, proceeds 325.00, no alert; unfetchable in all three
shapes (None / no price / raises) → NULL + CRITICAL, proceeds NULL;
already-closed → returns None, preserved exit_price 160.00 /
realized_pl −14.50.

Protection tradeoff (B18.5): none on protection timing — the
stop-cancel → exit-submit → fill sequence and the unprotected window
are unchanged; only the bookkeeping moves. The cost is visibility lag:
the decision's realized_pl is unknown until the fill run, the submit
run's summary shows trades_closed 0 for that trade (the fill run shows
1), and a decision stays open until its exit fills (or is re-derived
and fills). The gain: no fictional P&L from the quote price, and no
double-close overwriting the first close.

#### Milo's verification (Nov 27, 2026 ~15:2x EST)

Read ALL diffs in full (`strategy_runner.py` 1,082 diff lines,
`memory.py`, the B17 test changes, the new test file's key assertions);
ran the full suite HIMSELF: 397 passed, 17 skipped, 0 failed in
183.42s — matches the builder's numbers exactly; ran the B18 file
alone: 15 passed. The 17 skips are the pre-existing early-close
`_guard_timing` guard (test_b13_soak_readiness.py:248), not B18.

Checked every criterion: B18.1 (first-attempt inputs equal the pre-B18
literal exactly — the unit test is non-vacuous; the three bump sites
are exactly the `open_entries.pop` sites, the exit-loop pop sits after
the dry-run `continue`, reductions and re-created entries do not bump;
e2e fresh id, order_count 3, status ok, no drift halt, expected 2).
B18.2 (per-leg fields + per-leg unknown flags, live sync gated on the
live leg being enabled, exit blocked on EITHER flag, per-leg stop
reads in `_protection_record`; e2e live stop 1 → resize 1 → 2, trace
sellable never exceeds held). B18.3 (account-tagged fills, the split
is load-bearing — a cross-leg lookup returns None; live held captured
fail-closed; live check runs only when the live exit actually
submitted; e2e exactly 1 detection, account "live", 4.0 vs 2.0, paper
silent, live held -2.0 after the fill). B18.4 (filled_qty updated
before the snapshot; e2e exit_pending 0.0). B18.5 (deferred close via
`_close_pending_exit_decision`; NULL + CRITICAL on unfetchable price;
`decision_closed` guard; immediate-close paths preserved; stop
attribution on all four pending-record sites; the trace-(b) rewrite
asserts more, not less, and the other affected tests are untouched).

Findings (Milo's own, all verified in code):
1. **Live-leg mirror gap — REAL, and broader than the builder stated.**
   The ENTIRE mirror layer is paper-only: `_mirror_cancelled_intents_into_state`
   matches the paper `intent_id` only (a live CANCELLED intent reaches
   it — `cancelled_intents()` is an unfiltered query — but never
   matches), `_mirror_stop_fills_at_startup` reads `broker.paper`
   positions + stop only, and `_sync_trailing_stops_after_mirror`
   cancels paper stops only. So a live CANCELLED entry is never
   mirrored, a live stop fill is never mirrored, and a live stop can be
   orphaned while live expected positions stay — the end-of-run
   reconcile would halt on live drift (fail-closed). Live is disabled
   in production, so this is simulation-only today. It is the headline
   item for the next build (B19), not a B18 blocker.
2. **Guardian 5/min rate counts disabled-live-leg no-op submits — REAL.**
   `guardian.submit` counts every successful `place_order_fn` call
   toward `orders_today` and `recent_order_times`, and the exit loop
   routes the disabled live leg's no-op submit through
   `guardian.submit`. Three submit runs compressed into <60s record 6
   invocations (paper + the disabled-live-leg no-op each) and trip the
   5/min guard mid-run — the cancelled-exit test works around it with
   a `_reset_order_rate` helper. In production runs are a day apart,
   so it is moot there; rapid manual re-runs can trip it. Pre-existing
   B17.5 design wart, not a B18 regression. B19 candidate: skip the
   guardian wrapper for a disabled leg entirely.
3. **First-leg-wins close (builder's finding #2) — REAL, minor.** The
   decision is closed by the first leg's exit to fill (paper first in
   dict order); the other leg's fill finds it already closed via the
   `decision_closed` guard and is not separately attributed. The
   decision's P&L stays paper-centric, as before B18.5.
   Simulation-only while live is disabled.
4. Nit, not a bug: the `paper_result is None` disjunct in the B18.5
   immediate-close guard is unreachable defensive code — the earlier
   `if paper_result is None: ... continue` fires first. Harmless.

No new alert-only intervals. B18.2's live resize carries the same
cancel-first unprotected window as paper (recorded per-step; 0.0s
in-simulation for the resize, first-attach window bounded by the last
run, `uncertain=True`). B18.3's live oversell is detection-only like
B17.4.

#### REMAINING EXPOSURE / OPEN ITEMS (for the user's soak decision — reported, not decided)

- Oversell is DETECTION, not prevention; only OCO/bracket eliminates
  the race. OCO/bracket stays DEFERRED per the user's Nov 27, 2026
  decision — do not re-offer it as pending.
- **Live-leg mirror gap (NEW, found in B18 verification):** the entire
  mirror layer is paper-only (above). Needs a future build (B19
  candidate). Live is disabled, so simulation-only today.
- **First-leg-wins close:** the decision's P&L is closed by the first
  leg's exit to fill; the other leg's fill is not separately
  attributed. Simulation-only while live is disabled.
- **Guardian rate counts disabled-live-leg no-ops:** rapid manual
  re-runs can trip the 5/min guard; production runs are a day apart.
  B19 candidate.
- **B18.5 open-decision tail:** a decision stays open until its exit
  fills; if an exit never fills and is never re-derived, it stays open
  indefinitely (the durable pending record means the close happens
  whenever it eventually fills).
- B18.2/B18.3/B17.6/B17.5 are stub/fake-leg verified only, never
  against live Alpaca (paper-only, live leg disabled). Same caveat as
  B13/B17.
- The five alert-only intervals from B17 (oversell, trace (c) ~1.90s,
  attach ~1.58s, resize round-trip, unfilled-exit exposure) are
  unchanged and inherent to the cancel-first design.
- Old-stop coid-archive nuance (carried): after a resize, the old
  stop's record is replaced under the deterministic coid — the cancel
  was confirmed before the re-attach.

### 2026-11-29 — B19: decision-time quote logging + disabled-live-leg guardian fix (simulation only)

Scope (user, Nov 29, 2026): two items from the market-structure primer — (1) log the decision-time quoted spread in the daily run (LOG-ONLY, no decision change, January design frozen); (2) verify a disabled live leg consumes zero Guardian submissions (the paper-path precondition from Milo's B18 verification). Fake broker only for tests; daily job stays in preview; OCO/bracket stays DEFERRED (user, Nov 27, 2026). The primer's liquidity-filter question (question 1) was NOT chosen and stays open.

#### B19.1 — Decision-time quote snapshot (refined spec)

Terminology (user, Nov 29, 2026): for an IEX quote use `quote_feed: iex` and call the measurement `quoted_spread_bps`; reserve `NBBO` for a confirmed consolidated quote. The primer was corrected the same way (section 7: ATS's bars and quotes come from the IEX feed, so what ATS logs is a quoted spread, not the NBBO; open question 2 now reads "quoted spread (quote_feed: iex)").

Implementation (`strategy_runner.py` +216/-6; `fake_dual_broker.py` +20/-3; NEW `test_b19_spread_logging.py`, 16 tests): three helpers — `_quoted_spread_bps(bid, ask)` = 10,000 x (ask - bid) / midpoint, None when the midpoint is not positive; `_quote_entry(symbol, raw_quote, quote_feed, *, now, max_quote_age_seconds)`; `_quote_snapshot(entries, *, status, reason)`. The selection loop snapshots the RAW quote it already fetched for each symbol reaching the quote check — the exact quote the decision consumed, no second fetch — before `_quote_with_spread_pct` discards crossed/non-positive quotes. Per-symbol fields are exactly {symbol, bid, ask, quote_feed, quote_timestamp, decision_timestamp, quoted_spread_bps} plus `reason` when applicable; no median, no mid field. Block shape is exactly {status, symbols, reason?}. Staleness uses the SAME rule `downside_ok` uses (quote_age_seconds vs cfg.risk.max_quote_age_seconds, default 120s, age > cap = stale); a quote with no parseable feed timestamp gets `quote_timestamp_unavailable` (downside_ok fails closed on it too). Reasons, in precedence order: quote_unavailable, quote_malformed, missing_bid_ask, non_positive_bid_ask, crossed (ask < bid — recorded as-is, spread null, never negative), quote_timestamp_unavailable, quote_stale. A valid locked quote (bid == ask) reads 0.0, not null, not an error. If the regime check (or a halt, or market close) stops the run before any quote is requested, the block records status `quote_not_requested` with symbols [] and a human-readable reason. The block is attached on all six summary paths (halted, market_closed, regime_blocked, breadth_blocked, dry_run, ok). Log-only proof: `quote_snapshot`/`quote_entries` appear in exactly one production file (strategy_runner.py), only inside the B19 helpers and run_daily — exactly 1 append call and 6 summary assemblies, pinned by `test_quote_block_is_log_only_no_decision_path_reads_it`, which also asserts the consolidated-quote word and the old names (spread_snapshot, spread_entries, _spread_entry, _spread_snapshot, "spread_bps") appear nowhere in the two production files. `run_daily.py`'s check_decision_log and ExecutionJournal.log_summary read only fixed keys, so the new block is ignored by both — purely additive. Exit-loop quotes are NOT snapshotted (selection only); a future gate wanting exit-time spreads needs a separate capture.

Snapshots (real e2e dry-run output, fake broker, NVDA last close 167.256689):
- Valid: status ok; NVDA bid 167.173061 ask 167.340317 quote_feed iex, quote_timestamp 2026-11-29T22:36:01.348888+00:00, decision_timestamp 2026-11-29T22:36:01.348920+00:00, quoted_spread_bps 10.0; AMD identical (same fixture last close).
- Regime-blocked: {status: "quote_not_requested", symbols: [], reason: "regime check stopped the run before any quote was requested"}.

Fake broker: FakeDataClient accepts a deterministic `quoted_spread_bps` fixture key (bid/ask symmetric around the last close, midpoint == last close exactly, so the bps read exactly); legacy bid_offset/ask_offset still apply when present; a symbol with neither defaults to 10 bps.

#### B19.2 — Disabled live leg consumes zero Guardian submissions

Both loops had the same leak: the disabled leg's no-op went through `guardian.submit`, which counts every non-raising place_order_fn call toward orders_today and recent_order_times. Fix (entry + exit loops): when the leg is disabled, call `broker.live.submit(order)` directly — never through the guardian. The broker-level invocation record is preserved (live_submit_calls still increments); live_result stays None exactly as before; downstream behavior identical. The manager-None-but-enabled case still goes through the guardian (a real order, so it counts). The real AlpacaLeg.submit returns None with no side effects when disabled, so the direct call is safe on both legs.

Test (test_e2e_disabled_live_leg_consumes_zero_guardian_submissions, live runs through main.py, fake broker, live disabled): Run 1 submits 2 paper orders (NVDA+AMD, qty 3 each) → orders_today == 2, recent_order_times length 2, halted == False, broker orders 2, live_submit_calls == 2. Simulated restart (fresh process, fixture cycles flipped so AAPL+MSFT now qualify; NVDA/AMD stay open and unfilled) submits 2 more paper orders (qty 2 each) → orders_today == 4, recent_order_times length 4, halted == False (5/min ceiling never tripped), broker orders 4, submit_calls == 4, live_submit_calls == 4. The live leg was invoked 4 times and the guardian counted only the 4 paper submissions; pre-fix it would have been 8. B18's _reset_order_rate workaround is now unnecessary in principle (the phantom counts are gone) but was left untouched; it still passes.

#### B19.3 — Cost-arithmetic finding (Check 1, user, Nov 29, 2026) — the "10 bps" label is per-leg, not round-trip

The user asked to verify the cost arithmetic on the exact backtest implementation used by the research baseline (backtest.run_backtest): flat price, $10,000 starting capital, one full entry, one full exit, cost_bps=10. Script: NEW scripts/check_cost_arithmetic.py (re-runnable; .venv/bin/python scripts/check_cost_arithmetic.py). Result: entry fee $10.00 (2026-01-08), exit fee $10.00 (2026-01-15), TOTAL $20.00, total_return -0.001999; control cost_bps=0 totals $0.00. The engine charges cost_bps on EVERY weight change (cost = sum |dW| x cost_bps / 1e4) — ~$10 PER LEG, ~20 bps per round trip at the "10bps" setting. The "round-trip" label in BacktestConfig.cost_bps (backtest.py:33) is MISLEADING. (Both branches charge the same way: the non-path-dependent branch computes cost from held_w.diff(), and the path-dependent branch from (desired_w - prev_w).abs().sum().) A first attempt with the entry on day 0/1 showed only the $10 exit leg — a construction artifact (_lag_weights leaves held_w NaN on day 0, and the NaN->1.0 diff is fillna(0), swallowing the entry leg's cost); the corrected script puts the entry on day 3 (signal days 2-6, NaN thereafter — a zero or negative signal would NOT exit, per the zero-signal finding). Consequence: every registered figure quoted at 10bps embeds ~20 bps per round trip; every @20bps figure embeds ~40 bps per round trip; 0bps figures are unaffected. Affected results (registry: 27 @10bps mentions, 1 @20bps): exp-technical-v2 train -14.01% @10 / -25.62% @20 and holdout -3.40% @10 / -4.98% @20; v3 +4.74%, H3 +4.25%, H7 +42.54%; SMA baseline/variant; Form 4 baseline/variant; filing-delta portfolio numbers; the fresh-validation v4 base -4.33% @10 / -8.45% @20; walk-forward folds and round-1/2 diagnostics. The results were tested against a HARSHER cost than their labels imply (e.g. the v2 holdout's cost_drag_10bps is 1.6% of capital, $16.40 on $1,000, 46 trades; train 13.4%, $144.80 on $1,000, 364 trades). NO baseline change was made — documented only, per the user's instruction; the January gate's cost levels (10/20bps) carry the same per-leg convention and the runbook should state it. This also corrects Milo's Nov 29 reply, which said a 10bps quoted spread eats the entire 10bps round-trip budget — wrong on two counts: (1) the modeled budget at the "10bps" setting is really ~20bps round-trip; (2) a single entry spread estimates (entry+exit)/2 of round-trip spread cost vs mid, so the exit spread is an assumption, not a measurement. The primer section 3 now carries that qualification: "If both entry and exit cross the spread, the round-trip spread cost relative to midpoint is roughly half the entry spread plus half the exit spread. A single 10 bps IEX quote therefore estimates the round-trip spread cost only under an assumption about the exit spread — it cannot by itself establish that the trade consumed its entire round-trip budget."

#### Verification on identifiable revisions (Check 2, user, Nov 29, 2026)

- Working tree (B19 code, pre-commit): full suite 430 passed, 0 failed, 0 skipped in 313.80s (Milo's own run) — matches the builder's 430 exactly. Arithmetic: 397 (B18) + 17 previously-skipped guarded tests (Sunday — the guard doesn't fire) + 16 new B19 tests.
- Clean B18 commit 378b08b (worktree /tmp/b18-clean): the 17 guarded cases run under the FIXED clock and pass — 87 passed, 0 failed, 0 skipped in 98.98s for the four files (B13/B15/B16-cancel/B16-done-for-day). Combined with Milo's original B18 run (397 passed + 17 skipped), the B18 suite is 414 passed, 0 skipped, 0 failed on commit 378b08b — independent of the in-progress B19 NameError. The regime-blocked path completes on the clean B18 commit (rc=0, status regime_blocked, orders [], quote_snapshot null — correct, no snapshot block exists in B18 code). Fixed-clock lesson: the first freeze (Fri Nov 27 17:00 UTC, mid-session on the early-close day) broke the fixtures — the latest session was still open, so the fixture's latest bar (Nov 27) mismatched the latest COMPLETED session (Nov 25) and the regime gate blocked (assert 'regime_blocked' == 'ok'); the control run with the real Sunday clock passed. The correct fixed clock is a weekend time — Sat Nov 28 18:00 UTC (latest session Friday Nov 27 complete, next close Monday, UTC midnight 6h away; tick=True so time-based waits still work). freezegun 1.5.5 was added to requirements.txt (test-only, with a comment recording why) for this rerun.
- Completed B19 commit d4da767 (remote 67d7f09, Nov 29, 2026) — Check 2b, all three parts run on the commit itself (Milo's runs): (a) the 17 guarded cases under the fixed weekend clock (Sat Nov 28 18:00 UTC, /tmp/freeze_plugin.py) — 87 passed, 0 failed, 0 skipped in 94.38s for the four files (B13/B15/B16-cancel/B16-done-for-day); (b) the full suite — 430 passed, 0 failed, 0 skipped in 276.76s, matching the pre-commit working-tree run (430 passed, 313.80s); (c) the regime-blocked path completes on the B19 tree (rc=0, status regime_blocked, orders [], quote_snapshot present with status quote_not_requested and the exact reason string). Recovery note: the first 2b attempt was interrupted by a runtime restart after parts (a) and (c) completed — its log showed no full-suite output, so the suite was re-run cleanly on the same commit (pytest is idempotent here; no repo mutation). The B19 commit is verified on identifiable revisions: local d4da767, remote 67d7f09.

#### Remaining exposure / limits

- Exit-loop quotes are not snapshotted (selection only).
- The real quote's staleness at 16:15 is untested: the snapshot mirrors downside_ok's 120s cap faithfully, but no live-Alpaca verification was done (fake only). If the real IEX latest quote at decision time is routinely older than 120s (e.g. last quote stamped at the 16:00 close), live entries would read quote_stale — which is exactly the diagnostic value, but it means the first live days may show all-stale snapshots. Watch on the first non-blocked live day.
- Restart re-derivation is not identical (test-design finding, pre-existing B15 behavior, not a B19 bug): clearing open_entries and re-running re-derives a smaller qty because the B15 reservation counts the first run's open buys against the budget, and the end-of-run reconcile correctly flags expected 2.0 actual 5.0 (needs_attention). A real restart keeps open_entries persisted, so the symbol is skipped as "already open".
- B18's _reset_order_rate workaround is now unnecessary in principle but left untouched.
- Live-only blockers for B20 (user, Nov 29, 2026): live-leg mirroring gap (the entire mirror layer is paper-only) and separate fill attribution (first-leg-wins close). Tracked as B20; they block the live path only, not the paper path.
- The B18 soak-readiness question is STILL unanswered (the B18 report's widget is pending); the disabled-live-leg zero-submissions precondition is now verified, but soak readiness itself is the user's call. Daily job stays in preview; January criteria frozen; OCO/bracket deferred.

## User decisions — Nov 29, 2026 (five) — provenance, v3, 10-K, challenger, soak checks

The user gave five decisions (18:28 EST) after Milo's decision list.
Verbatim intent preserved; Milo's verification is in the sub-bullets.

1. **January base: use the original rounds 1/2 comparison.** Provenance
   VERIFIED Nov 29, 2026: the archived driver `run_real_backtest.py`
   calls `evaluate_variants` with `rebalance_every=1` and does not pass
   `min_hold_days` (default 1, in both `evaluate_variants` and
   `BacktestConfig`); `exp-technical-only-v1.json` meta records
   `"rebalance_every": 1`. The archived comparison used construction
   (a): `v4_regime_quality_risk` panel, rebalance 1, min hold 1 — NOT
   (b). The frozen −4.33%/−8.45% figures ARE (a)'s numbers (verified by
   exact reproduction in the Nov 27 zero-signal trace). Step 5's
   candidate rules and the reader's experiment-ID check do not establish
   the base's construction (the user's correction of Milo's earlier
   reasoning). Runbook Step 4 amended to (a) + per-leg cost units;
   Step 5 clarified as candidates-only; the reader's ID check is a
   file-label requirement, not a construction claim. Commit 8fe1ce0,
   remote agentic-p0 4b72b75.
2. **exp-technical-v3 registered** (research-historical):
   positive-only selection as a separate technical-engine experiment
   (v2 panel + unconditional `top = top[top > 0]`). January's base
   UNCHANGED. Reconciliation (verified Nov 29): signal field =
   composite v2 panel values in `signal_to_weights` (top-5 `nlargest`);
   predicate = none of the top-5 > 0 (all exactly 0.0 in the observed
   data); "20" = the 370 SMA-baseline entries restricted to the
   prev-close-<=SMA50 bucket (design doc line 79); "41" = the same 370
   with no restriction (20 + 21 above SMA50). Already observed
   (diagnostic only): v2 train +1.53pp @10bps, holdout −0.43pp @10bps.
   Train for development; any claim of improvement reserved for
   genuinely unseen data. Design doc + registry entry written Nov 29
   (registry 43 -> 45 lines with the challenger); commit pending with
   the 10-K results.
3. **exp-filing-delta-10k-only-v1 run STARTED** (subagent,
   research-historical): train only, existing thresholds, log under
   its own ID; report distinct issuers + filings; verify the
   ≥10-sentence minimum on BOTH sides of every comparison; between
   DROP and promotion = INCONCLUSIVE; parent DROP untouched.
4. **exp-ml-ranker-fundamentals-v1 registered** (research-historical)
   as a SEPARATE CHALLENGER: January ranker stays FROZEN. Step 0
   first: point-in-time coverage audit (trailing as-of; forward P/E &
   PEG need dated historical analyst estimates — today's estimates
   cannot reconstruct then-knowledge, excluded if no dated source
   exists; coverage, missing values, negative-earnings handling
   documented before training). Evaluation on a separately designated
   future window. Design doc + registry entry written Nov 29; commit
   pending with the 10-K results; audit not yet run.
5. **Soak readiness stays PENDING on two checks.** (a) Zero live
   adapter calls + zero live intents across paper entries, exits, and
   restart — build started (subagent, agentic-p0): guard every
   live-leg adapter invocation on the leg being enabled; the B19
   guardian test's `live_submit_calls == 4` becomes 0. (b) Read-only
   IEX quote at the scheduled decision time on a trading day — script
   `scripts/check_iex_quote_freshness.py` written and tested Nov 29
   (Sunday: SPY/NVDA quotes stamped Fri Nov 27 18:19/18:00 UTC, age
   ~53h, verdict stale, runner would skip; SPY ask=0.0 recorded as
   `non_positive_bid_ask` after a reason-precedence fix); one-time cron
   `iex-quote-freshness-nov30` set for Mon Nov 30, 2026 16:15 EST.
   B20's live-account work stays deferred. Daily job stays in preview.
   Starting a paper soak remains a separate decision after January's
   review.

## exp-filing-delta-10k-only-v1 — DROP (train only, Nov 29, 2026)

Registered Nov 27, run Nov 29 (subagent, verified by Milo: 19/19 tests
passed, baseline reproduced exactly, sentence rule verified from the
delta table). Train 2024-01-02..2026-08-17, $0 spend, 396s.

Coverage: 278 in-scope 10-K, 265 known (128 issuers, 103 event dates),
84,721 IC events. Sentence rule: 265 pass both sides, 4 fail both, 0
fail one side only; 0 known filings with <10 sentences on either side.
Primary (IC change): +0.0084 (paired NW t 1.37; bootstrap 95% CI
[-0.0054, +0.0241]) — the tilt improves the ranking, CI includes 0.
Delta-alone IC -0.0238 (t -1.74, 611 days) — the Lazy Prices direction,
weak. Portfolio @10bps: baseline +53.86% vs experiment +25.53%
(net diff -28.33pp; -27.93pp @0bps, -28.70pp @20bps). Sharpe 0.909 vs
0.493; max DD -23.65% vs -25.13%; trades 798 vs 522; turnover
0.0184 vs 0.0273. Sensitivities: leave-one-out NVDA -> net10 diff
-52.50pp, IC change +0.0090 (collapse broad-based, not one name);
delay entry 1d -> net10 diff -30.68pp. Decision: DROP (net diff <= 0
@10bps). Parent DROP stands. Diagnostic (a) reproduced EXACTLY
(10-K-only delta IC -0.0219, t -1.59, n=269, 611 days); diagnostic
(b) (+0.0351, t +1.78, 497 days, 260 filings) did NOT reproduce under
either construction (10-K-only both-sides -0.0238; all-forms
both-sides -0.0074) — exact construction not determinable from the
record; post-hoc motivation only, verdict unaffected. The tilt
improves the ranking IC but craters the portfolio: the daily rank IC
and the concentrated top-5 cohort book measure different things.
Sheet row 222; registry status failed. Research commit local 853a9ff,
remote 341af07.

## B19a — zero live adapter calls + zero live intents (decision 5a, Nov 29, 2026)

Decision 5(a) PROVEN in simulation (fake broker, live disabled). The
B19 direct-submit no-op branches are deleted: when the live leg is
disabled the live entry/exit branches are skipped entirely — no
submit, quote, positions, equity, lookup, cancel, or stop. One shared
rule, `_live_leg_enabled` (reconcile.py, positively enabled), plus
`_live_leg_disabled` for reconcile() (positively disabled — a flag-less
stub leg is still reconciled; production legs always carry the flag).
Guards: `_latest_quote` (paper first, live only if enabled) at both
quote sites; `_account_leg_enabled` on the pending-exit/protection
paths (a stale live record fails closed to realized_pl NULL +
CRITICAL alert); safety floor, equity/positions, entry + exit loops,
`_cancel_entry_orders_for_exit`, `_cancel_trailing_stops_for_exit`;
`DualBroker.status()`/`is_market_open()` (real + fake) report the
disabled values without invoking the leg; `main.py guarded_account()`
reads live equity only if enabled. Fake broker: persistent `live_calls`
counter (method -> count, noted BEFORE the enabled check in all 12
FakeLeg methods); a disabled submit still refuses + records
(defense-in-depth). NEW e2e test
`test_e2e_disabled_live_leg_zero_calls_zero_intents_entries_exits_restart`:
Run 1 = 2 paper entries (NVDA+AMD, both fill); Run 2 (fresh process,
cycles flipped) = 2 paper exits at the filled qty; Run 3 (fresh
process, exits unfilled) = nothing submitted. Across all three:
`live_calls == {}`, `live_submit_calls == 0`, zero live intents, all
intents account == "paper", guardian orders_today 2 -> 4, halted
False. B19 guardian test updated live_submit_calls 2/4 -> 0/0 (+
`live_calls == {}`); B13 fault-injection/exit assertions 1/1/2/2 ->
0. Full suite 431 passed, 0 failed, 0 skipped (Milo's run, 344.20s;
agent's run 290.93s, same count). Live-enabled path unchanged (all
B17.5 live-enabled e2e tests pass). REMAINING: after_hours.py still
calls the live leg (floor/quote/equity/positions/submit, lines 152,
223, 371-377, 465-466) — reachable only via --mode after-hours/auto;
the daily cron runs --mode regular, so it is out of this build's
scope (noted, not fixed). The B18 `_reset_order_rate` workaround is
now unnecessary in principle but left untouched (harmless no-op).
Decision 5(a) PROVEN; soak readiness still needs check (b) — the
Monday Nov 30 16:15 ET IEX quote capture. Sheet row 223; registry
`B19a-zero-live-adapter-calls` (passed). Commit local 88b558b, remote
3f0535d. (First push attempt failed transiently at the branch update —
422 "Object does not exist" — re-run succeeded; the remote commit was
recreated with a new SHA.)

## exp-ml-ranker-fundamentals-v1 — Step 0 audit COMPLETE (Nov 29, 2026)

No training done. Audit doc:
`experiments/exp-ml-ranker-fundamentals-v1-audit.md`
(research-historical). Forward P/E and PEG EXCLUDED — no dated
historical analyst-estimates source available to the project
(IBES subscription-only via LSEG/WRDS; FMP's analyst-estimates
endpoint returns forward consensus by fiscal period with no
as-of parameter; the earnings-calendar surprise history is dated
but is the estimate for the just-reported quarter, not a forward
consensus — rejected as an approximation). CONDITIONAL on a PIT
financials build (SEC EDGAR companyfacts, free, no key): trailing
P/E (coverage ceiling 95.87% of issuer-days), FCF yield (~82.9%),
net cash / market cap (~82.9%). Filing-inventory proxy measured
on 133 issuers x 658 train days (87,514 issuer-days): no prior
filing 2.79%; filing age median 59d, p90 185d; the inventory has
holes (CMG 735d gap, OXY 652d — the build must use EDGAR
directly, not this inventory). 18 XLF financials excluded from
FCF yield and net cash (not defined the same way for banks).
Rules decided now: missing -> (issuer, date) pair excluded from
both arms (no imputation; frozen ranker re-evaluated on the
covered subset); TTM EPS <= 0 -> pair excluded; stale values are
NOT missing (latest filed value carried forward); restatements
count only from their filing date. Proposed evaluation window
2027-02-01..2027-03-31 (needs the user's confirmation before
training). The trainable challenger is the frozen ranker + 3
trailing features, not 5. The PIT build is scoped in the audit
and needs a go-ahead; no training until it exists and coverage
is measured from it. Sheet row 224; registry challenger entry
amended with the audit outcome. Research commit local a99d60e,
remote f6a26a5; this entry's commit local dae210d, remote 5c5e708.

## PIT financials dataset — built, audited, verified (Nov 29, 2026)

**Challenger:** `exp-ml-ranker-fundamentals-v1` (Step 1 — the dataset build; NO training). Built by a subagent in the research worktree (research-historical); verified independently by Milo.
**Dataset:** `data/pit_financials_v1/` — `panel.csv.gz` (9.1 MB, 95,893 rows, 133 tickers, 2024-01-02..2026-11-13; the uncompressed panel.csv is 42.0 MB and cannot be pushed via the GitHub Data API — see the push note below), `manifest.json`, `coverage.json`. Builder `scripts/build_pit_financials.py` (SEC EDGAR companyfacts + submissions APIs, free, no key; User-Agent + ≤10 req/s; raw cache `.cache/pit_financials/` 582 MB, gitignored). Per-observation provenance: source filing (accession + form), filing date, price date, share-count date, unavailability reason codes. Prices are raw (unadjusted) closes from `.cache/backtest_data`.
**Coverage (train window 2024-01-02..2026-08-17, 87,514 rows):** trailing P/E 93.55% (81,873), FCF yield 74.18% (64,922), net cash / market cap 80.80% (70,708). Worst P/E issuers: SNOW 0.00 (TTM EPS negative all 658 days), V 0.00 (no plain EPS tag), BA 0.21, INTC 0.37, CRWD 0.38, BLK 0.47 (SEC API EPS facts begin 2024-11-06); 110 issuers at 1.00. No collapse date (worst date is the window start, a ramp).
**Acceptance test PASSES (TSLA restatement):** Q1 2024 NI $1,129M / EPS $0.34 (10-Q filed 2024-04-24, accn 0001628280-24-017503; FY2024 10-K filed 2025-01-30 still carried the originals) restated to $1,390M / $0.41 in the Q1 2025 10-Q filed 2025-04-23 (accn 0001628280-25-018911). Same-window (ending 2024-12-31) TTM EPS 2.04 on 2025-04-22 → 2.11 on 2025-04-23; panel TSLA TTM EPS 2.04 on 2025-04-22 (PE 116.65). Milo verified it independently from the RAW companyfacts cache (the three EPS/NI instances for end 2024-03-31, with their filing dates and accessions), from the panel rows, and by running the 22 tests himself. Note: /A amendments in this universe carry only immaterial restatements — material ones arrive via regular filings restating comparatives, which the as-of rule handles.
**Known values:** AAPL 2024-11-04 TTM EPS 6.08, TTM NI $93,736M, TTM OCF $118,254M, TTM capex $9,447M, P/E 36.51 (panel close 222.01; the audit text says 222.05 — a 4-cent transcription difference, immaterial; the TTM values match exactly). NVDA 10:1 split (2024-06-10): EPS 17.09 → 1.709, P/E 70.74 → 71.26, market cap $2,973.8B → $2,996.0B (no 10x jump; a naive unadjusted EPS would give P/E ≈ 7.13).
**Forward P/E / PEG EXCLUDED** (verification attempt confirms the audit): IBES subscription-only; FMP analyst-estimates has no as-of parameter and needs a key the project does not have (endpoint not called); earnings-calendar surprise history is the just-reported quarter, not forward consensus — rejected as an approximation.
**Build fixes (all verified):** XOM CIK override (34088, not the holding co 2115436); APD OCF merge (plain + ContinuingOperations); EOG capex merge (additive pair); derived annual EPS (FCX/HAL/EXC, flagged `ttm_eps_derived=1`, 1,912 rows; verified vs the 10-Ks within $0.01); EPS scale guard (|val| > 1000 dropped; HAL's 1e6-scaled 2024 quarterly EPS). `zero_assumed` is populated (43,527 of 95,893 rows; missing components treated as zero AND flagged, not silently dropped).
**Usable:** trailing P/E for 127/133 issuers at ≥0.50; FCF yield + net cash for the 115 non-financial issuers with a share count. **Not usable:** forward P/E/PEG; V (all three features); the 10 no-shares issuers (CMCSA, CME, F, MA, META, NKE, REGN, SPG, UPS, V) for FCF/NC; the 6 non-financial no-capex issuers (NEE, O, PLD, PSA, PSX, WELL) for FCF; HAL P/E for the quarters needing the bad 2024 EPS facts; BLK P/E Jan–Nov 2024; XOM TTM Jun–Aug 2026 (stale, carried from Q1 2026). **Known limitation (recorded):** the annual-branch preference means a quarterly restatement filed after the 10-K but before the next 10-Q would not override the annual fact until the window shifts; in practice restatements arrive with the next 10-Q so it never bites in this universe.
**Tests:** 22 new tests, all passed (Milo's run, 3.11s, reading panel.csv.gz). **Full research suite: 385 passed, 0 failed** (Milo's run, 207.64s) — after fixing two PRE-EXISTING environmental causes of 8 failures in the first run (the research worktree had no `.venv` symlink, so 6 e2e tests failed with FileNotFoundError; `.cache/backtest_data_split/` was empty, so 2 SMA tests failed with "no split-adjusted bars loaded"). Both are gitignored environment/cache fixes (the same .venv-symlink fix as B18 Check 2a; the same cache-copy pattern as the 10-K run); neither was caused by this build, and neither touched any repo file. $0 spend; no LLM calls; no orders; NO TRAINING. January ranker and gates frozen.
**Push note:** the first research commit (741a403) carried the uncompressed panel.csv (42.0 MB); the GitHub Data API rejected the blob (422 "input was too large"). The builder + tests were switched to `panel.csv.gz` (9.1 MB; pandas reads it transparently; the .gz content re-verified identical — same 95,893 rows, same coverage, same TSLA/AAPL/NVDA values), and the push helpers (`push_branch.py`, `push_new_commits.py`) were fixed to handle binary files (they decoded `git show` output as UTF-8 and crashed on the gzip magic bytes; they now fall back to base64 for non-UTF-8 content — text-file behaviour unchanged). The amended commit pushed cleanly with the tree assertion passing.
**Logging:** Sheet row 225; research registry challenger entry amended (status stays `registered`; `dataset_file` + `dataset_audit_file` added). Research commit local `5879eb6`, remote `c0945ba` (tree c2fed14, diff empty). The evaluation window (proposed 2027-02-01..2027-03-31) still needs the user's confirmation before any training. The dataset + audit are ready for his review.

Record: PIT dataset — research commit 5879eb6 (remote c0945ba, tree c2fed14); agentic-p0 PROGRESS commit 9a76edd (remote dc91127). Sheet row 225. Registry challenger entry amended (dataset_file panel.csv.gz).

## PIT rebuild under the next-trading-session convention + training-cutoff clarification + pilot proposal (Nov 29, 2026)

**PIT rebuild (research-historical).** The user asked for one final PIT check: show the SEC acceptance timestamp and the feature value immediately before and after it, and — since the panel only knows the filing date — make the update eligible from the next trading session and document that convention. Built by a subagent; verified independently by Milo.
- **Acceptance timestamps (verified from the SEC submissions API, CIK 1318605):** Q1 2025 10-Q (accn 0001628280-25-018911) filed 2025-04-23, accepted **2025-04-23T01:02:10Z** = 21:02 ET Tue Apr 22 — before the Apr 23 open. FY2024 10-K accepted 2025-01-30T01:42:33Z; Q1 2024 10-Q accepted 2024-04-24T00:27:48Z.
- **Convention implemented in the builder:** facts filed < D (strict) in all 8 fact-selection sites; splits with sdate ≤ D (unchanged — a split takes effect on its own date). Knowledge dates are now EFFECTIVE dates (the first trading day strictly after the filing date) via a new `_next_session` helper; the panel loop is unchanged. Neither naive fix works (bisect_left would delay splits; changing only the fact selectors would delay a filing until the next knowledge date, months later, not the next trading session) — documented as a WARNING comment in the builder.
- **Rebuild:** panel.csv.gz 95,893 rows, 133 tickers, 2024-01-02..2026-11-13 (identical row count/range). Coverage (train window): P/E 93.55% (81,872, was 81,873), FCF 74.18% (64,917, was 64,922), NC 80.80% (70,707, was 70,708) — 7 rows lost total. Worst date/issuers unchanged.
- **Tests:** 23 passed (was 22; one new panel-level convention test). No test weakened.
- **Spot checks (Milo's recompute from panel.csv.gz):** TSLA Apr 22 TTM EPS 2.04 (eps_filed 2025-01-30) / Apr 23 TTM EPS 2.04 (eps_filed 2025-01-30 — the Apr 23 filing NOT used on its own date, no lookahead) / Apr 24 TTM EPS **1.82** (eps_filed 2025-04-23 — the filing IS now eligible). AAPL Nov 4, 2024 unchanged (TTM EPS 6.08, OCF $118,254M, capex $9,447M, close 222.01). NVDA split exact (Jun 7: 1208.88 / 17.09 / 70.74 → Jun 10: 121.79 / 1.709 / 71.26 → Jun 11: 120.91 / 1.709 / 70.75).
- **CORRECTION (Milo's earlier statement was wrong):** Milo told the user Nov 29 that "Apr 24 shows 2.11". The panel's live TTM EPS on Apr 24 is **1.82, not 2.11**. The 2.11 is the same-window demonstration (the TTM for the window ending 2024-12-31, with the restated Q1 2024 value) — verified by the builder's as-of functions on the raw facts — but the panel's live TTM on Apr 24 uses the window ending 2025-03-31, because the Q1 2025 10-Q (which carries the restatement) also shifts the window forward and Q1 2024 drops out of the rolling TTM. The restatement therefore never changes the panel's live TTM EPS (it arrives too late to matter for the window it restates). The acceptance test still passes as a test of the as-of rule (the same-window TTM is 2.04 before and 2.11 after, for the window ending 2024-12-31), and the convention works (Apr 23 = 2.04, no lookahead; Apr 24 is the first eligible session). The subagent caught this and reported it plainly; Milo verified it independently from the panel. The audit doc + JSON carry the corrected values and the window-shift explanation; the AAPL close transcription is also fixed (222.05 → 222.01).
- **Useful number for the comparison rule:** train-window rows with all three features 60,888/87,514 (69.58%); excluded share 30.42% (dominated by structural exclusions: the 18 financials, the 10 no-shares issuers). The actual Feb–Mar 2027 excluded share is computed at evaluation time.
- **Logging:** Sheet row 226; research registry challenger entry amended (TSLA dates corrected to the convention + the rebuild note; dataset_file already panel.csv.gz). Research commit local `f97b6ff`, remote `ad244a5` (tree aa03956, diff empty).
**Training-cutoff clarification (challenger design doc + registry, user-directed Nov 29, 2026).** Aug 17, 2026 is the last date by which a training OUTCOME (label) can be known — NOT the last training signal date. The target is 20-day forward excess return, so the last included training SIGNAL date is **Jul 20, 2026**, and its 20-day label ends **Aug 17, 2026**. No training label uses any price after Aug 17 — verified against the NYSE calendar (the 20th trading day after Jul 20 is Aug 17; the 20th after Aug 17 is Sep 15, inside the holdout). The frozen (January) design trains on the 1,446 filings with signal dates through Aug 17, 2026 — the broader set — and its labels for Jul 21–Aug 17 extend into the holdout (last label Sep 15, 2026). That design is NOT changed; its Nov–Dec fresh-window result is a SEPARATE operational comparison. The feature comparison trains BOTH arms on the identical eligible rows (signal dates ≤ Jul 20, 2026, labels ending ≤ Aug 17, 2026) AND evaluates them on identical issuer-days (Feb–Mar 2027), isolating the feature value from the training-sample effect. The Feb–Mar window stays fixed; results are read once the final 20-session labels mature (April 2027).
**Pilot proposal (agentic-p0, `experiments/pilot-5-session-proposal-v1.md`).** The user deferred the decision until after Monday's quote check. The proposal: a frozen 16:15 decision carried into the next session by a morning submission step that PRESERVES the original signal and rechecks the current quote, position, and risk limits before submission (a blocked order records its reason). Three values recorded separately per order (opening price, timestamped submission quote, simulated fill). Judged on reconciliation (orders/fills/positions); fill-versus-open is a diagnostic. **Reference for simulated execution cost is the timestamped submission quote** (fill minus the submission quote) — fill-versus-open also includes the price movement before submission. The pilot stays a proposal until the user reviews the results; no paper orders approved; the daily job stays in preview.
**Monday's quote check:** cron `iex-quote-freshness-nov30` fires Mon Nov 30, 2026 16:15 ET (read-only). The report will bring back per-symbol quote, timestamp, age, validity, and what the runner would have done — nothing else.

Record: PIT rebuild — research commit f97b6ff (remote ad244a5, tree aa03956); agentic-p0 PROGRESS + pilot proposal commit 3e1cd77 (remote c6597a6). Sheet row 226. Registry challenger entry amended (TSLA dates corrected to the convention + rebuild note + cutoff enforcement + overlap documentation).

Record: cutoff enforcement + overlap documentation — research commit aacf4f7 (remote 0d4a394); agentic-p0 commit 6514733 (remote d77bd87).

## One-shot execution test v1 — runner built, dry-run tested, ready for Monday (Nov 29, 2026)

**Authorization (user, Nov 29, 2026):** exactly ONE automated submission attempt in Alpaca Paper Trading as an execution test, placed by ATS itself through its normal Guardian + order-manager path. Prepare and test the one-shot run today (Sunday); the actual submission happens Monday Nov 30, 2026 during regular session. This approval covers one paper submission attempt only. Live trading stays disabled, the recurring daily job stays in preview, and the five-session pilot stays pending.
**Runner (subagent, verified by Milo):** `scripts/run_one_shot_execution_test.py`; tests `test_one_shot_execution_test.py` (5 passed); record `experiments/one-shot-execution-test-v1.md`. Test intent: buy 1 share of F (Ford — liquid, cheap ~$12, in the 133-issuer universe, verified in the PIT panel), LIMIT order, limit price = 0.95 × the fresh IEX midpoint at submission time, rounded DOWN to the nearest cent (the rule recorded today; the exact limit price computed Monday from the fresh quote and recorded in the intent BEFORE sending). Normal Guardian + order-manager path EXCEPT the regime gate is NOT applied (the test intent is not a strategy decision — flagged to the user; he has until Monday morning to correct this). Four checks, all must pass: (1) paper endpoint reachable (ALLOW_LIVE=0, paper URL, equity $100,000), (2) fresh IEX quote ≤120s, (3) buying-power limits, (4) kill switch NOT engaged. If any check blocks, record the reason and STOP (no submission). Exact-once via the OrderManager (deterministic client_order_id, design_id execution_test_v1, intent store, fill dedup); on timeout reconcile by client order ID WITHOUT resubmitting. ONE-SHOT guard (flag file + intent store; a second run refuses with already_ran; a blocked run does NOT consume the one-shot). Marked as an execution test (design_id execution_test_v1) so it stays out of strategy-performance results.
**Dry-run (Sun Nov 29, real paper endpoint) — Milo re-ran and verified:** BLOCKED on quote_stale (F bid $11.66, ask $12.91, timestamp 2026-11-27T18:00:01 UTC, age ~203,879s vs the 120s cap) — correct Sunday behaviour; exit 1; no intent store created, no flag file created, paper account 0 orders / 0 positions / 0 open orders. Paper endpoint reachable (equity $100,000.00). **Fake-broker tests (5 passed, Milo re-ran):** exact-once submission (broker fake-0001, limit $11.40 = 0.95 × $12.00 midpoint, 1 broker order, open order left accepted-but-unfilled, no position), reconcile-on-timeout without resubmission (still 1 broker order), one-shot guard refuses a second run, quote check blocks stale/crossed and accepts fresh. Regression (new tests + B3, resolve_intent, B16, B17, B18, B19, B13): 159 passed, 0 failed. **Full agentic-p0 suite: 436 passed, 0 failed** (was 431 at B19a; +5 one-shot tests). Two bugs found and fixed in the NEW script only (FakeLeg has no .cfg — duck-typed helpers; sub-millisecond future timestamp — now captured after the fetch + a 1s future tolerance).
**GUARDIAN FINDING (flagged, NOT fixed — needs the user's call):** Guardian `validate_order` reads the `"limit"` key for its 5% price-sanity check (guardian.py:243), but strategy-shaped orders carry the limit under `"limit_price"` (strategy_runner.py:356, 2075), so the check falls back to `last_price` and the deviation is 0 (passes trivially). No production code sets a `"limit"` key (verified by grep — only the Guardian's own docstring + its own tests use `"limit"`). The price-sanity check does NOT actually validate a limit price for strategy-shaped orders — a latent gap. The test order passes `validate_order` on its notional/position caps, not on a price-deviation check. Fixing the Guardian is a separate change (not authorized); flagged to the user Nov 29.
**Monday run:** cron `ats-one-shot-execution-test-nov30`, Mon Nov 30, 2026 ~10:19 ET (runonce, during regular session; the runtime saved 10:19:37 inside the 10:00–11:00 window). Invoked once as `.venv/bin/python scripts/run_one_shot_execution_test.py` (no flags — real Alpaca paper). Reports the paper order ID, timestamps, broker status, and any open order or paper position left afterward to the ATS chat. Afterward the one-shot is consumed. The IEX quote freshness check (cron `iex-quote-freshness-nov30`, Mon Nov 30 16:15 ET) is separate and still runs.
**Logging:** Sheet row 227 (verified by read-back); registry entry added (agentic-p0 registry now 52 lines); daily log Nov 29. Commit local `e998c15`, remote `3255612` (tree 4f4d86e, diff empty).

## Extended-hours session comparison v1 — read-only observations built + scheduled (Nov 29, 2026)

**User's instruction (Nov 29, 2026 ~21:52 EST):** evaluate pre-market and after-hours as separate paper-research sessions, starting with read-only observations for the same frozen signal at 4:15 p.m., the following pre-market, and the regular open. Record bid, ask, feed, quote age, spread, and whether the safeguards would allow an order. Show how often an earlier entry offered a better or worse displayed price and how long a position would lack active trailing-stop protection. Keep the first one-shot paper test in regular hours and fix the Guardian limit-price check before it runs. Bring the session comparison before enabling extended-hours submissions. Keep live trading disabled.
**Built + tested (subagent, verified by Milo):** script `scripts/observe_extended_hours.py` + design record `experiments/extended-hours-session-comparison-v1.md`. Same frozen signal (F, the one-shot test symbol) at three times: Mon Nov 30 16:15 ET (the 4:15 p.m. decision), Tue Dec 1 ~08:00 ET (pre-market), Tue Dec 1 ~09:35 ET (regular open). Per observation records bid, ask, feed (iex), quote age, spread (quoted_spread_bps), midpoint, would-be limit (0.95 × midpoint, rounded down, reference only), limit deviation, Guardian verdict (pass when deviation ≤ 5%, block when > 5%), each safeguards check (paper endpoint, fresh quote ≤120s, buying power, kill switch, Guardian price deviation) with pass/block + reason, overall verdict (would_allow / would_block), and the trailing-stop protection gap in minutes to the next NYSE regular open. TRULY read-only: no order submission, no intent-store writes, no flag-file writes, no OrderManager creation. The script computes the Guardian verdict itself from the recorded midpoint and rounded limit (it does NOT call guardian.validate_order, which is being fixed in parallel).
**Sunday test (market closed) — Milo re-ran the live observation and verified:** session 1615, outcome would_block. Quote: bid $11.66, ask $12.91, midpoint $12.285, feed iex, age ~205,038s, verdict stale, spread 1,017.5 bps. Would-be limit $11.67, deviation 0.050061 (500.61 bps) → Guardian BLOCK (the cent rounding pushes it just over the 5% cap). Paper endpoint pass ($100,000 equity), buying power pass, kill switch pass. Overall would_block. Exit 0, observation JSON written. Nothing submitted (no intent store, no flag file). The subagent's fixture tests: midpoint exactly $12.00 (bid 11.99, ask 12.01) → would_allow, limit $11.40, deviation exactly 500.0 bps (5.00%) → Guardian PASS; midpoint $12.01 → would_block on the Guardian check only, limit $11.40, deviation 507.91 bps (5.08%) → Guardian BLOCK (the rounding-crosses-the-cap case). Gap verified: Mon 16:15 → 1,035 min (to Tue 09:30); Tue 08:00 → 90 min; Tue 09:35 → 0 min (inside regular session). Milo verified the gap arithmetic independently (Mon 16:15→Tue 09:30 = 1,035 min; Tue 08:00→Tue 09:30 = 90 min; Tue 09:35 inside regular session = 0; Sun 21:57→Mon 09:30 = 693 min, matching the live run).
**Three observation runs set (timing exact, verified by cron.view):** `ats-extended-hours-observe-1615-nov30` (Mon Nov 30 16:15 ET), `ats-extended-hours-observe-premarket-dec01` (Tue Dec 1 08:00 ET), `ats-extended-hours-observe-open-dec01` (Tue Dec 1 09:35 ET). All runonce, mode task, enabled true, owner goal:agentic-stock-trading-system, timeout 1800s, delivery to this chat. The subagent corrected the crons from timing window (which resolved 37–58 min late: 16:53:40, 08:57:54, 10:12:22) to timing exact, so they fire at the requested times. The one-shot cron stays DISABLED (verified via cron.status) and the 16:15 quote-freshness cron stays scheduled (verified: enabled, next run Mon Nov 30 16:15:00 EST). Extended-hours submissions are NOT enabled; the session comparison is brought to the user BEFORE enabling them.
**Logging:** Sheet row 228 (verified by read-back); registry entry added (agentic-p0 registry now 53 lines); daily log Nov 29. Commit local `e0fca37`, remote `418812e` (tree 9eefb79, diff empty).
**Guardian fix:** still in progress (separate subagent). Its results + the test-results/example report come separately once verified.

## Guardian limit_price fix — verified (Nov 29, 2026)

**User's instruction (Nov 29, 2026 ~21:52 EST):** pause the Monday 10:19 one-shot first, then fix the Guardian to validate the exact `limit_price` the broker adapter will receive. Test an in-range price, a price beyond the cap, and a price that crosses the cap only after cent rounding. A missing or invalid limit on a limit order should block submission. For every blocked case, assert zero broker submission attempts. Keep the existing 5% price cap and let the original test rule block if its rounded price falls outside it. The regime-gate omission is accepted for the explicitly labeled, paper-only execution test only; the ordinary strategy path still enforces it.
**Fix (subagent, verified by Milo):** `guardian.py` (+84/−~15 lines, the only production-code change). Added `_parse_limit_price(value)` — returns a positive finite float, or `None` with a named reason (`"missing"`, `"not a number"`, `"not finite"`, `"not positive"`); rejects bools. `validate_order` now reads `"limit_price"` first (the exact value `broker_alpaca._rest_order_payload` sends as `str(order["limit_price"])`); `"limit"` is read only as a backward-compatible fallback when `"limit_price"` is **absent** from the dict (if `"limit_price"` is present, even if `None`/invalid, that is what the adapter gets, so no fallback). The rounded price is validated as-is; it is never recomputed. A limit order with no limit price, or an invalid one (None, ≤ 0, non-numeric, NaN/inf, bool), is **BLOCKED**. The 5% cap (`max_price_deviation_pct`) is **unchanged** and is a strict `>` comparison (guardian.py:60, 0.05; :333, `dev > cap` — a deviation of exactly 5.00% passes; anything above blocks). The regime gate was **not touched** (no regime changes in the diff). The one-shot runner docstring was updated to record the fix (no behaviour change).
**Tests (test_guardian_limit_price.py, new, 14 passed, 0 failed):** in-range limit $11.50 vs $12.00 (dev 4.167%) PASS + exactly 1 broker submission; beyond cap $11.04 vs $12.00 (dev 8.0%) BLOCK + 0 submissions (sell $12.96 vs $12.00 also BLOCK + 0); rounding boundary $11.49 vs $12.10 (dev 5.041%) BLOCK + 0 submissions (the block reason names the rounded price $11.49, proving the exact dict value was validated) and exact-cap $11.40 vs $12.00 (dev 5.000000%) PASS; missing limit (no key; limit_price=None) BLOCK + 0 submissions each; invalid limit (0, 0.0, −11.40, "abc", NaN, inf, True) BLOCK + 0 submissions each (7 parametrized); legacy `"limit"` key (260 vs 200, 30% BLOCK + 0; 200 vs 199, 0.5% PASS + 1 submission); market order PASS + 1 submission; one-shot 0.95x-rule verdicts (below). **Every blocked case asserts zero broker submission attempts** (counting fake broker, real call path: validate, then submit only when validate passes). **Full agentic-p0 suite: 450 passed, 0 failed** (was 436; +14 new tests). Milo re-ran the new tests (14 passed) + the full suite (450 passed, 0 failed) and verified the diff, the cap, the regime gate untouched, the one-shot cron still DISABLED (cron.status), and no order submitted (no intent store, no flag file, paper account 0 open orders / 0 positions / $100,000 equity).
**Rounding-boundary example:** reference midpoint **$12.10**; final limit (the rounded price the broker adapter would receive) **$11.49** (0.95 × $12.10 = $11.495 unrounded, floored to the cent); percentage deviation **5.041%**; Guardian verdict **BLOCKED** (5.041% > 5%, strict `>`); fake broker submissions **0**. For contrast, midpoint $12.00 → limit $11.40, deviation exactly 5.000000% → **PASS**.
**0.95x-rule verdicts (fixed Guardian):** $12.00 → $11.40, 5.000000%, **PASS**; $12.10 → $11.49, 5.041322%, **BLOCK**; $11.91 → $11.31, 5.037783%, **BLOCK**; $11.99 → $11.39, 5.004170%, **BLOCK**. The rule and the cap were **not** changed to make it pass — the one-shot test will submit only when Monday's fresh midpoint yields a rounded limit at or under the 5% cap; on most midpoints the rounded price falls just outside the cap and the run blocks (exit 1) and the one-shot is **not** consumed. The user decides whether to reschedule the single paper attempt; no automatic retry or replacement order.
**Logging:** Sheet row 229 (verified by read-back); registry entry added (agentic-p0 registry now 54 lines); daily log Nov 29. Commit local `0188871`, remote `4e26718` (tree af7bedb, diff empty).

## One-shot rescheduled — user approved Monday Nov 30 ~10:19 ET (Nov 29, 2026)

**User's decision (Nov 29, 2026 ~22:17 EST, via the options widget + a follow-up message):** reschedule the one-shot for Monday, Nov 30, around 10:19 a.m. ET. He approves ONE scheduled run with at most ONE submission attempt: one share of F in the Alpaca paper account, using the existing limit-price rule and the corrected Guardian. Keep live trading disabled. If a check blocks, report the midpoint, rounded limit, and reason, then end the run. Do not retry, change the price, or reschedule automatically. If Alpaca accepts the order, report the order ID, status, and whether an open order or paper position remains. If the response times out, use lookup-only reconciliation. Keep the daily job in preview and the extended-hours observations read-only. This approval applies only to this one-shot.
**Action taken:** cron `ats-one-shot-execution-test-nov30` re-enabled (was disabled after the Guardian fix). Verified by read-back (cron.view + cron.status): enabled true, next run Mon Nov 30, 2026 10:19:37 EST, runonce, America/New_York, timeout 1800s. The cron body was updated to carry his explicit bounds verbatim: the one-shot-only approval, the block-report rule (midpoint + rounded limit + reason, then end the run, no retry / price change / automatic reschedule), the accept-report rule (order ID, status, open order / paper position), lookup-only reconciliation on timeout, the daily job stays in preview, the extended-hours observations stay read-only. The Guardian fix (verified: 14 tests passed, full suite 450 passed) is in place before the run. The one-shot guard (flag + intent store) is still clear, so the run is the single authorized attempt.
**Logging:** daily log Nov 29; one-shot execution test record updated (rescheduling section). Commit local `8421081`, remote `6c617db` (tree 17ba4f2, diff empty).

## One-shot status check added to Monday's 4:15 p.m. report (Nov 30, 2026)

**User's instruction (Nov 30, 2026 ~00:03 EST):** add a one-time read-only status check to Monday's 4:15 p.m. report. If the morning result is missing, check the scheduler history and intent record first. If submission was attempted, look up the original client order ID and report its latest broker status, filled quantity, remaining quantity, and any Ford paper position. Also tell him whether the preview or reconciliation observed that order or position. If the Guardian blocked before submission, simply report zero attempts. If the status is still unresolved, say so. This follow-up authorizes lookup and reporting only.
**Action taken:** new one-time cron `ats-one-shot-status-check-nov30` created (runonce, Mon Nov 30, 2026 16:20 ET, America/New_York, timing exact, timeout 1800s, owner goal:agentic-stock-trading-system, delivery to this chat). Verified by read-back (cron.view): enabled true, next run Mon Nov 30, 2026 16:20:00 EST. It runs at 16:20 ET (just after the 4:15 p.m. jobs) so it can see whether the daily preview and reconciliation observed the F order/position. The body carries his rules verbatim: check the morning result first (daily log + scheduler history); if missing, check the scheduler history and intent record first; if submission was attempted, look up the original client order ID and report the latest broker status, filled quantity, remaining quantity, and any Ford paper position; report whether the preview or reconciliation observed the order/position; if the Guardian blocked, report zero attempts; if unresolved, say so. Lookup and reporting only — no submission, modification, or cancellation; the daily job stays in preview, the pilot stays pending, the extended-hours observations stay read-only.
**Logging:** daily log Nov 29; one-shot execution test record updated (status-check section). Commit local `b2e9982`, remote `9959554` (tree a7f7f90, diff empty).

## One-shot execution test — Monday run BLOCKED before submission (Nov 30, 2026 10:19:58 EST)

**Outcome: BLOCKED at check 2 (fresh quote): `future_timestamp`. No order placed; the one-shot was NOT consumed.**
**Run (live mode, 2026-11-30 10:19:58 EST):** the F quote (bid $12.23 / ask $12.24) was timestamped 2026-11-30T15:20:01.830669Z, ~3.021s AHEAD of the VM clock (age −3.021s vs the 1.0s future tolerance), so the runner blocked and stopped with exit 1. Derived midpoint $12.235, would-be limit $11.62 (never used). NO order placed, NO flag file, NO test intent in the store (the intent store file exists but the intents table has 0 rows — the runner created the DB file by initializing the schema but wrote no intent). Read-only Alpaca paper verification: open orders [], positions {}, equity $100,000.00. Nothing left behind; daily job/pilot/holdout untouched. Run record `.cache/one_shot_execution_test/2026-11-30_live_20261130T152000Z.json` (started 15:19:58.809633Z, outcome blocked, limit_price null, intent null, broker_order_id null). The worker appended the outcome to `~/memory/2026-11-30.md` and added a goal timeline entry.
**Milo's independent verification:** read the run record (matches the worker's report exactly); re-ran the paper account check (0 open orders / 0 positions / $100,000 equity); confirmed the guard is clear (no flag file; intents table 0 rows; the guard refuses only on a test intent ROW or the flag file, so an empty store does not consume the one-shot).
**KEY FINDING (Milo, verified against the fixed Guardian):** even if the quote had been fresh, the Guardian would have BLOCKED the $11.62 limit — deviation 5.026563% (502.66 bps) > the 5% cap (strict `>`), verified by running `compute_limit_price(12.235)` = $11.62 + `validate_order` → BLOCK ("order price 11.62 is 5.0% off last 12.235"). So the run would not have submitted at this midpoint regardless; the $12.235 midpoint was not a pass midpoint.
**Clock:** a quick check shows the VM clock within ~1s of a public time source (time.google.com Date header, 0.63s difference, 1s resolution), so the ~3s future timestamp is more likely the feed's timestamp running ahead than a ~3s VM clock skew — but that is not proven from one check alone. No automatic retry per the user's rules; any future attempt needs fresh authorization + clock-sync review. The 4:20 p.m. read-only status check (cron `ats-one-shot-status-check-nov30`) will confirm zero attempts and no order/position.
**Logging:** Sheet row 230 (verified by read-back); registry entry added (agentic-p0 registry now 55 lines); daily log Nov 30 (worker + Milo's verification notes). Commit local `4a59e9b`, remote `a64888e` (tree 93568a9, diff empty).

## One-shot execution test — RERUN (user-directed) BLOCKED before submission (Nov 30, 2026 10:42:36 EST)

**User's instruction (Nov 30, 2026 ~10:41 EST, iOS):** "Rerun the submission and is there any other issues when placing the order."
**Outcome: BLOCKED at check 2 (fresh quote): `future_timestamp` — the SAME block as the 10:19 run. No order placed; the one-shot was NOT consumed.**
**Rerun (live mode, 2026-11-30 10:42:36 EST):** the F quote (bid $12.23 / ask $12.24) was timestamped 2026-11-30T15:42:39.988852Z, ~3.007s AHEAD of the VM clock (age −3.007s vs the 1.0s future tolerance), so the runner blocked and stopped with exit 1. Derived midpoint $12.235, would-be limit $11.62 (never used). NO order placed, NO flag file, NO test intent in the store (intents table 0 rows). Read-only Alpaca paper verification: open orders [], positions {}, equity $100,000.00. Nothing left behind; daily job/pilot/holdout untouched. Run record `.cache/one_shot_execution_test/2026-11-30_live_20261130T154239Z.json` (started 15:42:36.981662Z, outcome blocked, limit_price null, intent null, broker_order_id null). Milo verified the run record, re-ran the paper account check (0 orders / 0 positions / $100,000), and confirmed the guard is clear.
**SYSTEMATIC FINDING (Milo):** the `future_timestamp` block is NOT a fluke — both runs blocked with the quote ~3.0s ahead of the VM clock (−3.021s at 10:19, −3.007s at 10:42). The IEX feed's quote timestamp runs ~3s ahead of the VM clock (the VM clock is within ~1s of a public time source, time.google.com, 0.63s). The runner's 1.0s future tolerance blocks any freshly-updated quote; Milo's pre-check at 10:42:26 caught a quote that had not updated in ~3.7s (age +0.66s, fresh) — that is the only reason it looked fine. During market hours quotes update frequently, so most fetches will block at check 2.
**GUARDIAN FINDING (re-confirmed):** even with a fresh quote, the Guardian would have BLOCKED the $11.62 limit — deviation 5.026563% (502.66 bps) > the 5% cap (strict `>`), verified against the fixed Guardian. So the run would block at the Guardian anyway at this midpoint (the one-shot only submits when 0.95× the midpoint is almost an exact cent, e.g. $12.00 → $11.40). The user already decided Nov 29 to keep the existing cap and let the rule block — the cap is NOT changed.
**Other checks all clear:** paper endpoint reachable ($100,000 equity), buying power (1 share ~$12), kill switch not engaged, market open, one-shot guard clear.
**Next step (user's call):** widen the future tolerance (e.g. 1.0s → 5s) to accommodate the ~3s feed skew, then rerun — a code change to a safety check, needs his approval — or leave it as-is (the one-shot stays available; blocked runs do not consume it).
**Logging:** Sheet row 231 (verified by read-back); registry entry added (agentic-p0 registry now 56 lines); daily log Nov 30. Commit local `3918c84`, remote `c602cdf` (tree 998dace, diff empty).

## One-shot — tolerance widened to 5s + rerun BLOCKED at the Guardian (Nov 30, 2026 10:51:12 EST)

**User's approval (Nov 30, 2026 ~10:45 EST, via options widget):** "Widen the future tolerance to 5s and rerun."
**Change:** `FUTURE_TOLERANCE_SECONDS` 1.0 → 5.0 in `scripts/run_one_shot_execution_test.py`, with a comment citing the measured ~3s IEX feed skew (both runs: age −3.021s and −3.007s; VM clock within ~1s of a public time source) + the docstring and the clamp comment updated to match. The Guardian 5% price cap and the 0.95× limit-price rule are UNCHANGED (user decision, Nov 29). New test `test_fresh_quote_future_tolerance_5s`: a quote 0.5s and 3.0s in the future passes (age clamped to 0.0, verdict fresh, midpoint 12.235); a quote 6.0s in the future still blocks as `future_timestamp`. One-shot test file: 6 passed. Full agentic-p0 suite: **451 passed, 0 failed** (was 450; +1 new test).
**Rerun (live mode, 2026-11-30 10:51:12 EST): BLOCKED at the Guardian — NOT at check 2.** The fresh-quote check PASSED (verdict fresh, age clamped to 0.0s): the quote (bid $12.19 / ask $12.20, midpoint $12.195) was timestamped 2026-11-30T15:51:15.242708Z, ~3.003s AFTER the run start — under the old 1.0s tolerance it would have blocked as `future_timestamp`; under the new 5.0s tolerance it passed. **THE TOLERANCE WIDENING WORKED.** Then the Guardian blocked the submission: limit $11.58 (0.95 × midpoint $12.1950, rounded down), deviation 5.043% > the 5% cap (strict `>`), blocked_reason "guardian validate_order: order price 11.58 is 5.0% off last 12.195". NO order placed, NO flag file, NO test intent in the store (intents table 0 rows — the intent was built in memory and recorded in the run record, but NOT persisted to the store because the Guardian blocked before submission). The one-shot was NOT consumed. Read-only Alpaca paper verification: open orders [], positions {}, equity $100,000.00. Nothing left behind; daily job/pilot/holdout untouched. Run record `.cache/one_shot_execution_test/2026-11-30_live_20261130T155114Z.json` (started 15:51:12.239564Z, outcome blocked, limit_price 11.58, intent_id 854492c2153913cbec6717bf049a2b1b in the record only, broker_order_id null). Milo verified the run record, re-ran the paper account check (0 orders / 0 positions / $100,000), and confirmed the guard is clear.
**Midpoint movement:** $12.235 (10:19, 10:42) → $12.195 (10:51); would-be limit $11.62 → $11.58; deviation 5.027% → 5.043% — still over the cap.
**Next step (user's call):** the one-shot is still available (a blocked run does not consume it). A future rerun would need the midpoint to move to a pass value (e.g. $12.00 → $11.40, exactly 5.00%) for the Guardian to pass; the cap and the 0.95× rule stay as he decided. No automatic further rerun.
**Logging:** Sheet row 232 (verified by read-back); registry entry added (agentic-p0 registry now 57 lines); daily log Nov 30. Commit local `2614630`, remote `2055472` (tree c278cbc, diff empty).

## IEX quote freshness check 16:15 (decision 5b) — BOTH SYMBOLS STALE (Nov 30, 2026 16:11:14 EST)

**DECISION 5(b) ANSWERED.** One-time read-only check, run 2026-11-30 16:11:14 EST; cache `.cache/quote_freshness/2026-11-30.json`.
- **SPY:** bid $709.79 / ask $753.77, feed iex, quote timestamp 2026-11-30T21:00:00.359394Z (16:00:00.359 EST), age **674.135s** (> the 120s cap), verdict **stale**, reason `quote_stale`, runner would **skip**.
- **NVDA:** bid $142.94 / ask $160.93, feed iex, quote timestamp 2026-11-30T21:00:00.853116Z (16:00:00.853 EST), age **673.641s**, verdict **stale**, reason `quote_stale`, runner would **skip**.
Downside_ok fails closed on a stale quote (B19 `quote_stale` reason).
**ASSESSMENT: the 16:15 schedule is NOT workable with the 120s cap and the IEX latest-quote source** — the IEX latest quote at decision time is routinely stamped at the 16:00 close, ~11 min old (674s vs the 120s cap), so the runner would skip every symbol. Options (do NOT change the schedule or the cap without the user's decision): decide earlier while the market is open, use a different quote source, or revisit the cap with justification.
**SECONDARY FLAG:** the close-stamped quotes show absurd spreads — SPY $43.98 wide (~6.0% of the $731.78 midpoint), NVDA $17.99 wide (~11.8% of the $151.94 midpoint) — so even if the age cap were lifted, the close-stamped quote is not a usable decision price.
Script exit 0; paper leg enabled; no orders or state writes. Milo verified the cache JSON (matches the worker's report exactly; SPY spread 6.01% of midpoint, NVDA 11.84% of midpoint). Outcome recorded in `~/memory/2026-11-30.md` and the goal timeline. **Decision 5(b) is now answered, but soak readiness is NOT marked complete and the soak is NOT started — that stays the user's explicit decision (post-January).**
**Logging:** Sheet row 233 (verified by read-back); registry entry added (agentic-p0 registry now 58 lines); daily log Nov 30. Commit local `d053442`, remote `b5e3a12` (tree 9c6ac92, diff empty).

## Daily run 16:15 (Nov 30, 2026) — regime_blocked, 0 orders

Daily preview (dry-run only), wrapper exit 0, all 6 steps ok. New filing scored: Walmart (WMT) 10-Q, Haiku 0.40, confidence 0.60 (operating income +16% on 5.1% sales growth; diluted EPS down $0.15, FCF down $2.0B on higher capex). Cost $0.001821. Fresh-validation window now 8 filings, 7 previously scored, 0 failures, 0 unscored. December LLM spend so far: $0.024211 total, well within the $15/month cap. Decision: regime_blocked (SPY below SMA-50/200, short trend below medium trend, 20d rvol 32.1% > 25% cap). Quotes were not requested (the regime check stopped the run first) — so today's stale-quote finding does NOT affect the daily run. Fresh-validation progress: 8/40 filings, 7/30 trading days — gate not readable until early January. Decision log `.cache/decision_logs/2026-11-30_regime_blocked_20261130T211208Z.json`; run log `.cache/daily_runs/daily_run_20261130T211044Z.log`. Milo verified the decision log + run log tail.

## One-shot status check 16:20 (read-only) — ZERO submission attempts; one-shot NOT consumed (Nov 30, 2026 16:20 EST)

**STATUS CHECK (one-time, read-only, user-authorized Nov 30 ~00:03 EST; run 2026-11-30 16:20 EST). Outcome: ZERO submission attempts across all three one-shot runs today; the one-shot was NOT consumed.**
- (1) 10:19:58 EST scheduled run: blocked at check 2 (fresh quote) `future_timestamp`, midpoint $12.235, would-be limit $11.62.
- (2) 10:42:36 EST user-directed rerun: blocked identically at check 2 `future_timestamp`.
- (3) 10:51:12 EST rerun after the tolerance was widened to 5s: fresh-quote check PASSED, Guardian blocked (midpoint $12.195, limit $11.58, 5.043% > 5% cap).
**Independent verification at ~16:20 EST (worker + Milo):** flag file absent; intents table 0 rows; read-only Alpaca paper account equity $100,000.00, open_orders [], positions {} — NO F order, NO F position. Milo re-verified the flag file, the intent store (0 rows), and the paper account (0 orders / 0 positions / $100,000) himself, and confirmed the three live run records exist.
**Daily preview (16:15, ats-daily-run): did NOT observe the order or position** — decision `regime_blocked`, orders [], `quote_not_requested`; the daily job has no broker-reconciliation step. The extended-hours 16:15 observation likewise submitted nothing.
No order was submitted, modified, or cancelled. The one-shot remains available and not consumed. Run records: `.cache/one_shot_execution_test/` (3 live records). Decision log: `.cache/decision_logs/2026-11-30_regime_blocked_20261130T211208Z.json`. Outcome appended to `~/memory/2026-11-30.md` and the goal timeline.
**Logging:** Sheet row 234 (verified by read-back); registry entry added (agentic-p0 registry now 59 lines); daily log Nov 30. Commit local `86661b3`, remote `e30e2b7` (tree 83653a7, diff empty).

## Extended-hours observation 1615 (Nov 30 16:10) — IEX quote for F UNUSABLE (ask $0.00, invalid); safeguards would_block

**EXTENDED-HOURS OBSERVATION 1 of 3 (session 1615, read-only, no order placed).** Observed 2026-11-30 16:10:29 EST; cache `.cache/extended_hours_observations/2026-11-30_1615_20261130T211030Z.json`.
- **F:** bid $11.64 / ask $0.00, feed iex, quote timestamp 2026-11-30T21:00:01.574051Z (16:00:01.574 EST), age **627.561s** (~10.5 min), verdict **INVALID** (`non_positive_bid_ask` — the ask is $0.00, a degenerate quote). Midpoint null, spread null, would-be limit null, deviation null; Guardian verdict `cannot_evaluate` (no valid midpoint or limit price).
- **Checks:** paper endpoint PASS (equity $100,000.00), fresh quote FAIL (`non_positive_bid_ask`), Guardian FAIL (no valid midpoint/limit), buying power FAIL (cannot evaluate, no would-be limit price), kill switch PASS (absent). **Safeguards would_allow: FALSE. Outcome: would_block.**
- **Trailing-stop protection gap: 1,040 min** (to Tue Dec 1 09:30 open). Read-only: true, submitted: false.
This reinforces the decision-5(b) finding: the IEX latest quote after the close is not a usable decision price — for F it is not merely stale, it is invalid (ask $0.00). Milo verified the observation JSON (matches the main-chat 4:11 PM report; the quote timestamp is the 16:00:01 close stamp, age 627.561s; the 1,040-min gap is correct for a 16:10 observation to the Tue 09:30 open). Remaining observations: pre-market Tue Dec 1 08:00 ET and open Tue Dec 1 09:35 ET; the session comparison comes after Tuesday's open, before extended-hours submissions are even considered.
**Logging:** Sheet row 235 (verified by read-back); registry entry added (agentic-p0 registry now 60 lines); daily log Nov 30. Commit local `8b89b33`, remote `2dfff34` (tree bc3c251, diff empty).

## One-shot Mon Nov 30 CLOSED — "Guardian block verified; broker submission untested" (Dec 1, 2026 00:47 EST)

**MONDAY'S ONE-SHOT CLOSED (user, Dec 1 00:47 EST). Final verdict: "Guardian block verified; broker submission untested."**
Three runs Mon Nov 30, all blocked, zero submission attempts: (1) 10:19:58 EST blocked at check 2 (fresh quote) `future_timestamp`, midpoint $12.235, would-be limit $11.62; (2) 10:42:36 EST user-directed rerun blocked identically at check 2; (3) 10:51:12 EST rerun after the future tolerance was widened to 5s — fresh-quote check PASSED, Guardian blocked (midpoint $12.195, limit $11.58, 5.043% > 5% cap). The Guardian block is VERIFIED (the corrected Guardian read the exact `limit_price` and blocked at a 5.043% deviation, 0 submissions; the 14-test Guardian suite + the 451-test full suite pass). Broker submission is UNTESTED — no order was ever sent to Alpaca, so the paper endpoint, the submission path, and fill handling remain unverified. The 0.95× limit-price rule is RETIRED for this purpose — do NOT rerun it just to catch a midpoint that passes (it only passes at exact values like $12.00 → $11.40). The one-shot cron `ats-one-shot-execution-test-nov30` is disabled (enabled: false, last run Mon Nov 30 10:21:37 EST, next run null) and will not fire again. Final state re-verified Dec 1 00:47 EST: flag file absent, intents table 0 rows, paper account 0 open orders / 0 positions / $100,000 equity. The next regular-session paper test needs a NEW limit-price rule (proposed separately: 0.98×, comfortably inside the unchanged 5% Guardian cap) and the user's decision before anything is scheduled. Nothing is scheduled for the next test yet.
**Logging:** Sheet row 236 (verified by read-back); registry entry added (agentic-p0 registry now 61 lines); daily log Dec 1. Commit local `b9d7c7f`, remote `84a1cf4` (tree 0bef816, diff empty).

## Documentation discrepancy RECONCILED — daily preview does NOT reconcile; no scheduled job owns broker reconciliation (Dec 1, 2026)

**The discrepancy:** the earlier plan (readiness reply, Nov 29 22:26 EST) said the test intent "reconciles cleanly" in the daily preview/reconciliation, while Monday's status-check report (Nov 30 16:20 EST) said the daily job has no broker-reconciliation step. **The status check was correct; the readiness reply was wrong.** Milo verified this in the code (`strategy_runner.py`, `main.py`, `scripts/run_daily.py`):
- The daily job runs `main.py --dry-run --mode regular`. In dry-run mode the OrderManager is NEVER created (`strategy_runner.py:2578`: `if not dry_run and manager is None: manager = OrderManager(...)` — so `manager` stays None in dry-run).
- The startup reconcile (Loop 5, `strategy_runner.py:2589-2625`) is inside `if manager is not None:` — so it is SKIPPED in dry-run (manager is None).
- The end-of-run `reconcile()` (`strategy_runner.py:3764`) is AFTER the `if dry_run:` early return (`strategy_runner.py:~3725`: the dry-run branch builds the preview summary, calls `_write_strategy_outputs`, and returns) — so it is NEVER reached in dry-run.
- `main.py` and `scripts/run_daily.py` contain NO reconcile calls at all.
- The Nov 30 daily decision log confirms it: status `regime_blocked`, orders [], `quote_not_requested`, no reconcile section.
**So the daily preview never looks at the broker or the intent store.** A test order (accepted, filled, or open) is completely invisible to it — it cannot affect the preview, but it also cannot be detected by it. The earlier "reconciles cleanly" claim was wrong and is corrected here.
**Which job actually owns the broker-reconciliation check? NONE, as a scheduled job.** The reconciliation lives in two places, neither of which is a scheduled job: (1) the live loop itself (`strategy_runner.py` — the startup reconcile Loop 5 + the end-of-run `reconcile()`), which runs ONLY in live (non-dry-run) mode, and the live loop does not run because live trading is disabled and the daily job is dry-run only; (2) the manual operator tool `scripts/resolve_intent.py` (B17), invoked by a human, not a job. The 16:20 status check was a one-time, manually-authorized read-only lookup (runonce, done) — not a recurring owner. **GAP:** if a future test order were accepted, no scheduled job would notice it or report it. The mitigation is the explicit independent read-back proposed for the next test (a separate one-time read-only status check, same shape as the 16:20 one), not a reliance on the daily preview.
**Logging:** PROGRESS.md + daily log Dec 1 (finding, not an experiment result — no Sheet/registry row).

## Tuesday's extended-hours observations — scheduled, not yet run (verified Dec 1, 2026 00:47 EST)

Both Tuesday observation crons are set and enabled (verified via `cron.status`): `ats-extended-hours-observe-premarket-dec01` — runonce Tue Dec 1 08:00:00 EST, has not run yet; `ats-extended-hours-observe-open-dec01` — runonce Tue Dec 1 09:35:00 EST, has not run yet. They have NOT run yet (it is 00:47 EST Dec 1), so their results cannot be delivered now. When they run, they will be delivered with the format the user specified: the actual capture times, the raw signed quote ages (negative = quote in the future, positive = stale), bid/ask validity (valid / stale / invalid, with the reason), and the spread where a valid midpoint exists. Monday's finding is kept specific to the symbols and times observed: SPY + NVDA at 16:11:14 EST (stale, 16:00 close stamp, ~674s) and F at 16:10:29 EST (invalid, ask $0.00, ~628s) — no broader claim about IEX beyond those observations.
**Logging:** PROGRESS.md + daily log Dec 1 (status, not a result — no Sheet/registry row).

## Wednesday Dec 2 one-shot APPROVED (0.98× rule) + scheduled (Dec 1, 2026 00:52 EST)

**APPROVED (user, Dec 1 00:52 EST, relaying ChatGPT/Astra logic vetted by Milo against the repo and his 0.98× proposal — it matches, with two good additions).** ONE scheduled run Wed Dec 2, 2026, 10:19 a.m. ET, regular session, at most ONE submission attempt: buy 1 paper share of F, DAY limit at 0.98 × the fresh IEX midpoint, rounded down to the cent. Corrected Guardian + all agreed safeguards in place. Report the actual midpoint, final limit, Guardian verdict, and persisted submission-attempt count. If blocked, stop. If submission times out, reconcile by the original client order ID without resubmitting. Separate one-time read-only status check Wed Dec 2, 4:20 p.m. ET: independently report the broker order ID, status, filled quantity, and any F paper position; if the status is still pending, report it as pending rather than assuming expiry. This approval ends with that scheduled run, even if it blocks. No replacement order or automatic sale. Keep live trading disabled, the daily job in preview, and this execution test out of strategy-performance results.

**My assessment of Astra's logic (delivered to the user):** it matches my 0.98× proposal on every point (rule, time, DAY limit, one run / one attempt, Guardian + safeguards, timeout → reconcile by client order ID, approval ends with the run, live disabled, daily job in preview, test out of strategy results). The two additions are good: (1) "persisted submission-attempt count" — the count of test intents durably in the store, the exact-once evidence (0 before, at most 1 after); (2) "report pending as pending rather than assuming expiry" — the 4:20 check must report the broker's actual status, never infer expiry from the clock (the same confirm-by-order-ID standard as B17). One clarification I made: the order is a DAY limit because the broker adapter defaults time_in_force to "day" (broker_alpaca.py:79) — the runner does not set TIF explicitly, and I did not change that.

**Runner updated to the 0.98× rule** (`scripts/run_one_shot_execution_test.py`): LIMIT_FACTOR = 0.98; docstrings/comments updated (the 0.95× rule is recorded as retired Dec 1, Monday's one-shot closed as "Guardian block verified; broker submission untested"); the authorization section now records both the Nov 29 (Monday) and Dec 1 (Wednesday) approvals; `limit_factor` in the intent inputs "0.98"; worked example midpoint $12.20 → limit $11.95, deviation 2.049% vs the UNCHANGED 5% Guardian cap → PASS, 2.951pp margin. **NEW: persisted submission-attempt count** reported (`result["persisted_submission_attempts"]`, via a read-only `count_test_intents` helper; set to the pre-run count at start and re-counted from the store after a submission). Design doc (`experiments/one-shot-execution-test-v1.md`) updated with Monday's outcome + close, the rule change, and the Wednesday bounds.

**Tests:** one-shot tests 7 passed (was 6 — one new dry-run test asserting would_submit + count 0 + no flag + no intent); Guardian one-shot verdicts test updated to 0.98× (all five cases PASS, deviations 2.000–2.066%). **Full agentic-p0 suite 452 passed, 0 failed** (was 451). Two pre-existing calendar-rollover test failures fixed along the way (they hardcoded "2026-11" as the current month and broke when the calendar rolled to December; both now compute the current UTC month dynamically): `test_r2.py::test_gpt_score_parses_reply_and_logs_usage` (KeyError '2026-11') and `test_llm_phase2.py::test_already_spent_usd_reads_ledger_plus_off_ledger_validation`. Neither was caused by the runner change (those files were not in the diff).

**Crons (verified by read-back):** `ats-one-shot-execution-test-dec02` (runonce Wed Dec 2 10:19:00 EST, enabled true, next run confirmed) + `ats-one-shot-status-check-dec02` (runonce Wed Dec 2 16:20:00 EST, enabled true, next run confirmed). Both bodies carry the user's approved bounds verbatim. Nothing else scheduled; the 0.95× rule is retired and Monday's one-shot stays closed.
**Logging:** Sheet row 237 (verified by read-back); registry entry added (agentic-p0 registry now 62 lines); daily log Dec 1. Commit local `8b12efc`, remote `7582025` (tree 7dbbd5f, diff empty).

## Reporting correction: persisted test intents + receipt unknown (Dec 1, 2026 01:15 EST)

**REPORTING CORRECTION (user, Dec 1 01:15 EST; Wednesday's schedule and authorization UNCHANGED — no extra paper attempt).** `count_test_intents` is now labelled the **number of persisted test intents**, NOT a "submission-attempt count": an intent is persisted (with `attempts` incremented) BEFORE the broker call, so a persisted intent does not prove Alpaca received anything. The run record field is renamed `persisted_submission_attempts` → `persisted_test_intents`. The intent's own `attempts` field is reported **separately**, alongside the client order ID and Alpaca's independently observed order ID and status. **NEW explicit `receipt` field:** "confirmed" only when Alpaca's order ID is independently observed and the status is a confirmed state (SUBMITTED / PARTIALLY_FILLED / FILLED / DONE_FOR_DAY); "unknown" when a submission was attempted (attempts ≥ 1) but Alpaca's order ID/status was NOT independently observed — a crash between persisting attempts and the broker call leaves attempts == 1 on disk with no proof Alpaca received anything, and in that case receipt is reported as unknown and the path is lookup only (never assume receipt, never resubmit); "not_attempted" when no submission was attempted. The already_ran path now reports the existing intent's details (client order ID, attempts, status, broker_order_id) instead of leaving `intent` empty. This matches the OrderManager's own design: `order_manager.py` persists the attempt before calling the broker (`attempts` incremented, then `place_order_fn`), and on a re-fetch with attempts ≥ 1 and no broker_order_id it goes to lookup-only reconcile, never a second attempt.

**CONFIRMED: the fake-broker timeout test now asserts exactly ONE actual submit call across restart.** After a timeout + reconcile (which adopts the order), a second run refuses (already_ran) and the broker still has exactly one order; the second run reports the existing intent (same client order ID, attempts 1, same broker order ID, receipt confirmed). **NEW crash test** (`test_crash_after_persist_reports_receipt_unknown`): seeds an intent with attempts == 1 and no broker_order_id (the state after a crash between persist and broker call) and asserts the restart refuses (already_ran), makes NO broker submit call (broker order count 0), and reports receipt unknown with attempts reported separately. One-shot tests **8 passed** (was 7); full agentic-p0 suite **453 passed, 0 failed**.

**Both Wed Dec 2 cron bodies' reporting wording updated to the corrected labels** (the verbatim approval quotes and the schedules are unchanged: test Wed Dec 2 10:19:00 EST, status check Wed Dec 2 16:20:00 EST, both verified by read-back). No extra paper attempt was made.
**Logging:** Sheet row 238 (verified by read-back); registry entry added (agentic-p0 registry now 63 lines); daily log Dec 1. Commit local `513e363`, remote `0083571` (tree ddd63e1, diff empty).

## Daily decision report (read-only): decision -> outcome loop (Dec 1, 2026 01:35 EST)

**BUILT (user, Dec 1 01:25 EST: continue developing ATS; implement the highest-value unblocked item; the read-only daily decision report was his candidate).** Nothing in the repo read the decision logs back to learn from them — the only readers were tests (verifying a log is written) and `run_daily.py`'s existence check. NEW script `scripts/report_daily_decisions.py` (+ 9 tests in `scripts/test_report_daily_decisions.py`, all passing): for each frozen daily preview in `.cache/decision_logs/` it records the decision date, status, regime verdict, what ATS selected (symbols) and skipped (with reasons), and — for each selected symbol — the **first eligible price** (the open of the first NYSE session strictly after the decision date; the preview is at 16:15, after the close, so the next session's open is the first executable price), the **20-trading-day forward return** (close of session E+19 / open of E − 1) once the window matures, and the **excess vs SPY** over the same window. "Pending" means time has not passed yet (the entry/exit session is after the latest bar — e.g. the Nov 30 decision enters Dec 1, which had not occurred at 01:30 EST Dec 1); "unavailable" means a data gap (the session is on/before the latest bar date but we have no bar for it, or the fetch returned nothing). A pending window is never reported as a return, and a price is never invented. One row per decision DATE (the latest log file for that date is the day's frozen preview; 3 duplicates skipped across the 8 logs); the dedup sorts by the UTC timestamp embedded in the filename, not by filename order (the status sorts before the timestamp, so filename order is not chronological — caught by a failing test and fixed, with the 16-char timestamp length corrected). Entry sessions use `pandas_market_calendars` (NYSE), so weekends/holidays are never counted (Thanksgiving Nov 26 correctly skipped: a Nov 25 decision enters Nov 27). **Price source:** daily bars from the Alpaca data API via the existing read-only `universe._rest_daily_bars` (B5 bounded retries, None = "price data unavailable"); the on-disk bar cache (`.cache/bars/`) is stale for most symbols (80 of 133 end 2026-10-13; only SPY is current through Nov 30), so the report fetches on demand rather than trusting it. The prices used are recorded in the output JSON, so a run is reproducible from the JSON. **Read-only:** no orders, no intent store, no guardian, no strategy/config change, no experiment registration change, no January-criteria change, no touch to Wednesday's one-shot runner (which stays on its verified revision). Output: `.cache/decision_reports/<today>_decision_outcomes.json` + a markdown summary printed to stdout.

**FIRST REPORT (run Dec 1, 2026 01:30 EST, `.cache/decision_reports/20261201_decision_outcomes.json`):** 5 decisions (Nov 17, 25, 26, 27, 30), 0 with a selection, 4 regime-blocked. Nov 17 is a dry_run (regime ok, selected none, skipped 53; top skip reasons: "signal: momentum below minimum" x18, "risk: valid quote unavailable" x5, "signal: trend quality below minimum" x2). Nov 25–30 are regime_blocked (SPY below SMA-50/200, 20d rvol ~32% > 25% cap; Nov 25's reason is "benchmark data unavailable"). **No selection outcome is mature yet** — the earliest decision (Nov 17) matures Dec 16 (its 20-session window closes Dec 16); all five benchmarks are pending. That is the honest state: the report is live and correct, but it has nothing to score until the first window closes. **What remains open:** (1) the report is NOT yet scheduled — it was run once by hand; scheduling it daily (e.g. after the daily preview) is a follow-up the user can approve; (2) the stale bar cache (80 symbols end Oct 13) is a separate backlog item — a refresh would let the backtest and price-based analysis use current data; (3) the v3 train re-run (registered, authorized, unrun) is the next research item. Full agentic-p0 suite **462 passed, 0 failed** (was 453; +9 for the new report tests). Wednesday's Dec 2 one-shot schedule and authorization are UNCHANGED; the runner was not touched.
**Logging:** Sheet row 239 (verified by read-back); registry entry added (agentic-p0 registry now 64 lines); daily log Dec 1.

## Daily decision report v2: scheduled-preview anchor, reruns, abstentions + one-shot submit-call spy (Dec 1, 2026 01:55 EST)

**REPORT ENHANCEMENTS (user, Dec 1 01:43 EST: schedule the report after the daily preview; anchor each row to the scheduled preview's run ID or exact log path; keep reruns identifiable; mark ambiguous dates; show abstentions separately).** `scripts/report_daily_decisions.py` now anchors each row to ONE log — the SCHEDULED preview's log. The daily preview runs at ~16:15 ET; a log is the scheduled preview when its UTC timestamp converts to America/New_York on the decision date with a local time in [16:00, 17:00) (wide enough for a run that fires a few minutes early; DST handled by the zone, not a fixed offset). Decision logs carry NO run ID (keys: date, status, reason, regime, data_freshness, quote_snapshot, orders), so the anchor is the EXACT LOG PATH (the run ID the user allowed as the alternative). A later rerun that changes a selection does NOT override the anchor — the row still shows the original scheduled decision, and the rerun is listed (path, timestamp, status, selected) so it stays identifiable, never silently dropped. When no log is in the window, the row falls back to the latest log and is flagged. A date is marked AMBIGUOUS when its logs disagree (different status or selection) or when there is no scheduled preview (even a single non-scheduled log is flagged — it may be a rerun, not the scheduled decision). Each row now carries: log_path, log_timestamp, scheduled_preview, reruns[], ambiguous, ambiguity_reason. **NEW TEST** (`test_later_rerun_changing_selection_does_not_override_scheduled_decision`): a 16:15 ET scheduled preview selects AAA and an 18:00 ET rerun selects BBB — the report shows AAA (not BBB), lists BBB as a rerun, and marks the date ambiguous. Two more tests: the scheduled preview in the window is the anchor (Nov 26's 16:13 log wins over the 02:42 log) and the no-scheduled-preview fallback (Nov 17's 04:30-04:33 logs). **ABSTENTIONS vs SELECTIONS:** the report now keeps two learning sets apart in both the JSON (top-level `selections` and `abstentions` lists) and the markdown (two separate sections). A selection's outcome is a proposed trade's outcome. An abstention (a decision with no selection — a day ATS sat out) is reported with the benchmark's later outcome as the market's result on that sat-out day, never counted as a trade ATS proposed. **REAL REPORT (Dec 1 01:48 EST):** 5 decisions, 0 selections, 5 abstentions, 2 ambiguous (Nov 17 — no scheduled preview, 3 logs; Nov 25 — a single 18:50 ET log, no scheduled preview). Nov 26 anchors to its 16:13 scheduled preview with the 02:42 log listed as a rerun (both agree, so not ambiguous). Nov 27 + Nov 30 anchor to their 16:12 scheduled previews. All benchmarks pending (earliest matures Dec 16). **SCHEDULED:** cron `ats-daily-decision-report`, weekdays Mon-Fri 16:30:00 EST (after the daily preview at 16:15), owner goal:agentic-stock-trading-system, timeout 1800s (runtime extended to 86400s); next run Tue Dec 1 16:30:00 EST. Read-only: it runs the report script and delivers the markdown summary to this chat; it touches nothing else.
**ONE-SHOT SUBMIT-CALL SPY (user, Dec 1 01:43 EST).** The old assertion counted STORED ORDERS (`broker.paper._store.order_count() == 1`), but the inner FakeBroker.submit is IDEMPOTENT (fake_broker.py:171-173: `if coid in self._orders: return dict(self._orders[coid])` — returns the original, never a second order), so a stored-order count of 1 does NOT prove the submit method was called only once — two calls with the same client_order_id would still store one order. The method-entry counter ALREADY EXISTED in the fake broker and did not need to be added: `FileBackedFakeBroker.submit` (fake_dual_broker.py:245) does `self.submit_calls += 1` at method entry, BEFORE the inner broker's dedup, and the counter is persisted in the state file (fake_dual_broker.py:208, 221) so it survives a restart. The tests now assert on it. **The assertion that counts calls to the fake broker's submit method (timeout test, after the restart run):** `assert broker2.paper._store.submit_calls == 1` — because submit_calls is persisted, broker2's count is the TOTAL across both runs: exactly one submit method call (the first run's), zero new calls from the restart. The same assertion is added to the submission test (`assert broker.paper._store.submit_calls == 1`) and the guard test (1 after the first run, 1 total after the second). **Crash test:** `assert broker.paper._store.submit_calls == 0` — zero submit method calls during the seeded crash restart (a fresh fixture starts at 0 and the refused restart must leave it at 0). One-shot tests **8 passed** (unchanged count; the assertions are stronger, not more numerous). **OFFLINE ONLY:** the runner (`scripts/run_one_shot_execution_test.py`) was not modified; Wednesday's Dec 2 schedule (10:19 test, 16:20 read-back) and authorization are UNCHANGED.
**V3 TRAIN (user, Dec 1 01:43 EST): delegated to a subagent on the research branch (in progress at this write). CACHE COVERAGE VERIFIED FIRST (by Milo): the research backtest loads bars from `.cache/backtest_data/` (run_real_backtest.py:54), NOT from `.cache/bars/`. That cache has 134 symbols, 971 rows each, 2023-01-03..2026-11-13 — it FULLY covers the v3 train window (2024-01-02..2026-08-17): 0 files missing the train start or end, plus the SMA-200 lookback (starts 2023-01-03) and the holdout (ends 2026-11-13). So NO data refresh is needed for the train run; the subagent was told to re-verify, and to refresh ONLY into a separately versioned cache if it finds a genuine gap (never overwriting .cache/backtest_data/). The October cutoff in `.cache/bars/` (80 symbols end Oct 13) is the STRATEGY/universe cache, not the research backtest's cache — it does not affect the v3 train run. The subagent implements positive-only as a config flag (the default preserves the baseline exactly; it must verify the baseline reproduces first), runs the train-only comparison (v2 vs v3, costs 0/10/20bps, construction (a), --use-cache), and logs + commits on research-historical only.**
**Logging:** Sheet row 241 (verified by read-back); registry entry added (agentic-p0 registry now 65 lines); daily log Dec 1. Full agentic-p0 suite **465 passed, 0 failed** (was 462; +3 for the new report tests). Commit local `4cf2110`, remote `114be16` (tree diff empty).

## Daily decision report v3: scheduled-preview receipt anchor + submit-call test item closed (Dec 1, 2026 02:10 EST)

**User's Dec 1 02:02 EST instructions — all done. Judgment: yes, this is the right move on all three fronts.** (1) The submit-call test item: the persisted method-entry counter is exactly the evidence needed — it counts submit method-entry calls before the inner broker's idempotent dedup, and it is persisted across restarts, so `submit_calls == 1` after a timeout+restart proves one call total, where a stored-order count of 1 could not. Closing it is right, and keeping Wednesday unchanged is right because the test item is offline evidence, not a change to the runner or authorization. (2) v3 experimental + January baseline frozen: v3 is train-only evidence, still negative at 10bps/20bps on train, holdout not run — adopting it or changing January's base on train-only numbers would be exactly the retuning the rules forbid. The exact-settings labels are the right fix for the 5/5-vs-1/1 confusion. (3) The receipt anchor: the time-window inference was a heuristic, not a fact. Having the preview record the exact log path it produced makes the anchor a fact, and reporting a missing record as pending (instead of silence) is the honest read. Labelling older dates "inferred" keeps the record trustworthy without backfilling anything.

**Submit-call test item — CLOSED.** The user closed it Dec 1 02:02 EST ("The persisted method-entry counter is the evidence I was looking for"). The timeout test asserts `assert broker2.paper._store.submit_calls == 1` after the restart run; the crash test asserts `assert broker.paper._store.submit_calls == 0` during the seeded crash restart. Wednesday Dec 2 paper test (10:19, 0.98×) and its authorization are UNCHANGED. No extra paper attempt. Logged Sheet row 242.

**v3 exact-settings labels — DONE, research-branch push CONFIRMED.** The v3 subagent added the labels to the design doc and registry before pushing (local `0c62f6a`, remote `dbb7e69`, tree diff empty). Design doc `experiments/exp-technical-v3-design.md` now has two labelled sections, each stating its panel, rebalance interval, minimum hold, train window, cost convention, and output file: "v3 train, registered execution (rebalance 5 / min-hold 5)" — panel v2, rebalance_every=5, min_hold_days=5, costs 0/10/20bps per-leg, output `experiments/results/exp-technical-v3-train.json` (executions.registered_v2); v2 @10bps -14.01% → v3 -12.48% (+1.53pp), REPRODUCES the registered v2 train numbers exactly. "v3 train, construction (a) sensitivity (rebalance 1 / min-hold 1)" — same panel, rebalance_every=1, min_hold_days=1, output same file (executions.construction_a); v2 @10bps -24.68% → v3 -20.37% (+4.31pp). The label mismatch is documented explicitly: the registered v2 that produced -14.01% used rebalance_every=5, min_hold_days=5 (run_v2_backtest.py V2_CFG); construction (a) as labelled (rebalance 1 / min-hold 1) is a different execution. Registry entry `exp-technical-v3-train` carries the same labels. v3 stays EXPERIMENTAL; January's base and gates UNCHANGED. No claim of improvement (both executions still negative at 10bps/20bps on train; holdout not run).

**Decision report v3 — receipt anchor (the mechanism).** `scripts/run_daily.py`: after Step 4 (decision-log check) passes, it writes a scheduled-preview receipt — `.cache/decision_logs/scheduled_preview_receipts/<date>.json` — with the exact decision-log path, run id, status, and recorded_at. A manual `main.py` rerun does NOT write a receipt, so it can never hijack the anchor. A receipt failure never fails the run (the report falls back to inference). Receipts are pruned with the same 90-day retention as the logs, so a receipt never outlives its log. `scripts/report_daily_decisions.py`: reads the receipts; a row anchored by a receipt is labelled `anchor_source: "recorded"` (a fact); older dates with no receipt fall back to the 16:00-17:00 ET time-window inference and are labelled `"inferred"`. A receipt pointing to a missing log is flagged ambiguous, never silently fallen back. When the report runs at/after 16:15 ET and today has no receipt and no log yet, it adds a PENDING row ("scheduled preview still running or did not complete") instead of silently omitting the day; before 16:15 no pending row. The pending row is neither a selection nor an abstention. Ambiguous dates stay visible. The summary now reports `pending_preview`, `anchor_recorded`, and `anchor_inferred` counts, and the markdown shows a "Pending preview" section and the anchor kind per row. NO receipts were backfilled for Nov 17–30 — those stay inferred, as the user directed. The mechanism starts working from today's Dec 1 16:15 preview onward.
- Tests: report tests 17 passed (was 12; +5 new: receipt anchors a log outside the window, receipt wins over a disagreeing rerun, receipt pointing to a missing log is flagged, pending preview, no pending before 16:15); run_daily tests 23 passed (was 18; +5 new: newest-fresh-log x2, receipt writer x2, receipt pruning). Existing tests updated to pass a fixed `now` so the pending logic is deterministic (one fixture test now uses its real scenario time, Dec 1 06:30 UTC). Full suite **475 passed, 0 failed** (was 465; +10). Commit local `3cd962b`, remote `5a9bea9` (tree diff empty).
- Verified live: the real report (Dec 1 02:06 EST) shows 5 decisions, 0 selections, 5 abstentions, 2 ambiguous, anchors **0 recorded, 5 inferred** — Nov 26/27 "scheduled preview (inferred — time-window match)", Nov 17/25 "latest available (inferred — no scheduled preview)". A receipt for Nov 30 in a copy of the logs flips it to "scheduled preview (recorded)" (1 recorded / 4 inferred). No fake receipt was left in the real repo.

**Logging:** Sheet rows 242 (submit-call closed) + 243 (report v3), both verified by read-back; registry entries added (agentic-p0 registry now 67 lines); daily log Dec 1.

## Daily decision report v4: headline split — pending selected-trade outcomes vs pending abstention benchmarks (Dec 1, 2026 23:05 EST)

**User instruction (Dec 1, 2026 22:55 EST).** The daily decision report's headline pending counts are split so the two learning sets are never blended: "pending selected-trade outcomes" = selections whose 20d forward return is not yet known; "pending abstention benchmarks" = sat-out days whose SPY benchmark 20d forward is not yet known. As the benchmarks mature, they show what the market did while ATS sat out — without counting hypothetical stock picks.

**Change (agentic-p0, `scripts/report_daily_decisions.py`).** The summary gains `pending_selected_outcomes` and `pending_abstention_benchmarks`; the old `pending` key is renamed to `pending_selected_outcomes` (the one test asserting on it was updated). The roll-up counts an abstention row's benchmark only when it exists and is pending. The markdown headline now reads, for Dec 1: "Decisions: 6 (0 with a selection, 6 abstentions, 5 regime-blocked; 2 ambiguous; 0 mature, 0 pending selected-trade outcomes, 6 pending abstention benchmarks, 0 price-unavailable; 0 pending preview; anchors 1 recorded, 5 inferred)." Verified live on the real Dec 1 decision logs (0 and 6, matching the user's stated totals). The Dec 1 report file (old format, already delivered) is kept as the historical record; the new format applies from the Dec 2 16:30 report onward. A verification run's Dec 2 file (generated before Dec 2's preview) was removed to avoid confusion; the scheduled Dec 2 16:30 run regenerates it.

**Tests.** New test `test_headline_splits_pending_selected_outcomes_from_pending_abstention_benchmarks` (one pending selection + one pending abstention; asserts both counts and both headline phrases). Report tests 18 passed (was 17). Full agentic-p0 suite **476 passed, 0 failed** (was 475).

**Logging:** Sheet row 247 (verified by read-back); registry entry `daily-decision-report-v4-headline-split` (registry now 68 lines); daily log Dec 1. Commit local `dd2eccd`, remote `8d8278d` (tree diff empty).

## Universe versioning — a verifiable candidate list going forward (Dec 1, 2026 23:30 EST)

**User instruction (Dec 1, 2026 23:24 EST).** Accepted: keep Ridge closed; label historical results that used the 2026 seed list as fixed-universe replays. For future previews, check whether each decision already references an immutable snapshot or version of the candidate list — if it does, point to it; if it doesn't, record the list version alongside the decision receipt and preserve the underlying symbols whenever the list changes. On regime-blocked days, distinguish the configured list from the stocks actually screened. No historical rerun or dataset purchase needed. Wednesday's paper test unchanged.

**Finding: no decision referenced a version.** There was nothing to point to — no versioning existed anywhere in the code, and the Dec 1 decision log carried no universe field at all (top-level keys: data_freshness, date, orders, quote_snapshot, reason, regime, status). The regime-blocked path returns before `select_universe` is ever called, so on those days no stocks are screened and the configured list was never recorded.

**Built (agentic-p0).**
- `universe.py`: `universe_version(cfg, symbols)` — a 12-char SHA-256 of the canonical universe definition (source + min dollar volume + min price + max spread + max candidates + sorted configured symbol list). The version changes when the list changes, the source changes, or a screen threshold changes; it does NOT change with market data. `ensure_universe_snapshot(cfg, symbols, snapshot_dir=None)` — writes `.cache/universe_snapshots/<version>.json` (alongside the decision logs) if absent, and NEVER overwrites an existing snapshot; the snapshot carries the version, source, thresholds, the full sorted symbol list, count, and created_at. A write failure is logged, not raised.
- `strategy_runner.py` (`run_daily`): the version + snapshot are computed BEFORE the regime check, so even a regime-blocked day records the configured list. A `universe` block is added to ALL six summary assemblies (halted, market_closed, regime_blocked, breadth_blocked, dry_run, ok): `{version, source, configured_count, snapshot_path, screened_count, screened_symbols, screened_note}`. On early-return days `screened_count` is 0 with a note explaining why; on normal days it carries the survivors of `select_universe` as the actually-screened list.
- `scripts/run_daily.py`: the scheduled-preview receipt now carries `universe_version` + `universe_snapshot_path` read from the log's `universe` block, so the receipt itself says which list the decision used. A pre-versioning log records None.

**Verified live.** A real dry-run (Dec 2, 2026 04:27 UTC, regime_blocked) wrote a decision log carrying version **904841e3ffef**, source seed, configured_count 133, screened_count 0, screened_symbols [], snapshot `.cache/universe_snapshots/904841e3ffef.json`. The snapshot holds 133 symbols, sorted, thresholds 5,000,000 / 5.0 / 0.005 / 200; the recomputed version matches. (The manual Dec 2 log is a rerun for Dec 2, not the scheduled preview; the Dec 2 16:30 report will anchor to the scheduled preview's receipt and list it as a rerun, not scored.)

**Tests.** New file `test_universe_versioning.py` (10 tests: 8 unit + 2 e2e via main.py — regime-blocked and dry-run). New receipt test in `scripts/test_run_daily.py`. Affected files: 99 passed. Full suite running at log time.

**Logging:** Sheet row 248 (verified by read-back); registry entry `universe-versioning-verifiable-candidate-list-v1` (registry now 69 lines); daily log Dec 1. Commit local `aefaab1`, remote `6a54058` (tree diff empty). Full suite 487 passed, 0 failed (was 476; +11 new tests).

## ATS one-shot paper execution test — ran Wed Dec 2, 2026, 10:19 a.m. ET (submitted)

**Run.** `scripts/run_one_shot_execution_test.py` in LIVE mode (paper, ALLOW_LIVE=0). Outcome **submitted**; all checks passed (paper endpoint, fresh IEX quote age 0.0s, buying power, kill switch absent, Guardian validate_order ok).

**Numbers.** IEX midpoint $12.0350 (bid $12.03 / ask $12.04); final limit $11.79 (0.98 × midpoint, floored to the cent). Guardian verdict PASS. Persisted test intents 1; intent attempts field (separate) 1. Client order ID 31c9a41f376655ed7db8830cfb8dfed2. Broker order ID 7b9b12b9-6888-475e-8b39-4c98bd53ab5e, status SUBMITTED ("new"), filled 0.0. Receipt confirmed (broker order ID + status independently observed from Alpaca).

**Left afterward.** One open paper order (buy 1 F, limit $11.79, unfilled); no F paper position. Record: `.cache/one_shot_execution_test/2026-12-02_live_20261202T151929Z.json`. Reported to the ATS side chat. Approval ends with this run — no replacement order, no automatic sale, no reschedule. Separate 4:20 p.m. ET read-only check still to come.

## Wednesday Dec 2 one-shot paper execution test — SUBMITTED (Dec 2, 2026 10:19 EST)

**The first successful submission.** Monday's three runs were all blocked (twice at the fresh-quote check, once at the Guardian). The 0.98× rule worked as designed.

**The run (scheduled cron `ats-one-shot-execution-test-dec02`, approved Dec 1, 2026 00:52 EST).** IEX midpoint **$12.0350** (bid $12.03 / ask $12.04, quote 15:19:28 UTC, age 0.0s, fresh). Final limit **$11.79** (0.98 × midpoint, floored to the cent); deviation **2.036%** vs the 5% Guardian cap — PASS. All four pre-checks passed: paper endpoint reachable (equity $100,000.00), fresh quote, buying power $400,000 vs $11.79 notional, kill switch absent. Guardian `validate_order` ok. **Persisted test intents: 1** (count_test_intents — the number of persisted intents, not a submission-attempt count). **Intent attempts field: 1** (reported separately). Client order ID `31c9a41f376655ed7db8830cfb8dfed2`. Broker order ID (independently observed from Alpaca) `7b9b12b9-6888-475e-8b39-4c98bd53ab5e`. Broker status **SUBMITTED** (order state "new"), filled qty 0.0. **Receipt: confirmed** (broker order ID + status observed from Alpaca). Left afterward: one open paper order (buy 1 F, limit $11.79, unfilled); no F paper position.

**One-shot consumed.** Flag file `.cache/one_shot_execution_test.json` written (intent id, broker order id, status SUBMITTED, mode live). Intent store: intents 1 row (the test intent), fills 0, alerts 0. Run record: `.cache/one_shot_execution_test/2026-12-02_live_20261202T151929Z.json`. This approval ends with this scheduled run — no replacement order, no automatic sale. The separate 4:20 p.m. ET read-only check will independently report the broker order ID, status, filled quantity, and any F paper position; if still pending then, reported as pending, not assumed expired.

**Logging:** Sheet row 249 (verified by read-back); registry entry `one-shot-execution-test-v2-submitted-dec02` (registry now 70 lines); daily log Dec 2.

## Wednesday Dec 2 one-shot — 4:20 p.m. independent read-back: FILLED (Dec 2, 2026 16:20 EST)

**The order filled at the limit before the close; it did not expire.** Independent Alpaca paper read-back (GETs only, queried by broker order ID and cross-checked against the full order list).

**Broker record (source of truth).** Order ID `7b9b12b9-6888-475e-8b39-4c98bd53ab5e`; client order ID on the broker record matches `31c9a41f376655ed7db8830cfb8dfed2`. Status **FILLED**. Filled quantity 1 of 1; remaining 0. Filled avg price **$11.79** (exactly the $11.79 limit). Filled at 2026-12-02T16:38:15Z (11:38:15 a.m. ET). Time in force: day. Expired_at / canceled_at / failed_at: null. **F paper position: 1 share long**, avg entry $11.79, market value $11.50, current price $11.50, cost basis $11.79, unrealized P&L **-$0.29 (-2.46%)**. Open paper orders: 0; total orders in the paper account: 1 (only this test order); paper equity $99,999.71. **Receipt: CONFIRMED.** Verified from the broker's own record in the read-back file (`by_broker_id` + `all_orders` cross-check). The local intent store still reads SUBMITTED / filled_qty 0.0 — the read-back is lookup-only and does not reconcile the store; the broker record is the source of truth. Morning result re-verified first: cron run 82ae6afa succeeded; run record matches; intent store 1 persisted test intent, attempts 1. Read-back saved at `~/workspace/goals/agentic-stock-trading-system/hidden_files/one-shot-readback-2026-12-02-1620.json`.

**The one-shot test is complete end to end:** submitted at 10:19 a.m., filled at 11:38 a.m. at exactly the $11.79 limit, independently confirmed at 4:20 p.m. This approval ends with this run — no replacement order, no automatic sale.

**Logging:** Sheet row 250 (verified by read-back); registry entry `one-shot-execution-test-v2-readback-filled-dec02` (registry now 71 lines); daily log Dec 2.

## Wednesday Dec 2 one-shot — marked PASSED (user, Dec 2, 2026 22:21 EST)

**PASSED: (1) submission** at 10:19 a.m. ET (IEX midpoint $12.0350, limit $11.79, Guardian PASS, 1 persisted test intent, attempts 1, receipt confirmed); **(2) fill** at 11:38:15 a.m. ET (1 of 1 at $11.79, exactly the limit); **(3) independent broker verification** at 4:20 p.m. ET (Alpaca paper read-back, GETs only, by broker order ID + full order list cross-check: status FILLED, filled qty 1 of 1, filled avg price $11.79, F position 1 share, unrealized -$0.29, 0 open orders, paper equity $99,999.71, receipt CONFIRMED). Broker order ID `7b9b12b9-6888-475e-8b39-4c98bd53ab5e` (client order ID `31c9a41f376655ed7db8830cfb8dfed2`). The order filled at the limit before the close; it did not expire. The paper account holds 1 share of F (test position, design_id `execution_test_v1`, out of strategy-performance results). No replacement order, no automatic sale.

**Logging:** Sheet row 251 (verified by read-back); registry entry `one-shot-execution-test-v2-passed-dec02` (registry 72 lines).

## Local fill reconciliation — Wed Dec 2 one-shot (user-authorized Dec 2, 2026 22:21 EST)

**Broker reads + local bookkeeping only; the one-share paper position stays as it is.** New script `scripts/reconcile_one_shot_fill.py` reconciles ONE execution-test intent (design_id `execution_test_v1`; any other design_id is refused) by (1) looking the order up by client order ID on the broker (read-only GET), (2) applying the broker's fill exactly once (`OrderManager.apply_fill_update`, deduped by fill_id + cumulative snapshot) and adopting the broker's status (`OrderManager.adopt_lookup`), (3) reporting the local record BEFORE and AFTER. The full `reconcile()` is NOT used — it would flag the test position as unexpected drift, because the strategy never expected it. Never submits, cancels, or closes an order. The design_id is never touched, so the fill stays out of strategy results.

**BEFORE (pass 1):** local SUBMITTED, filled_qty 0.0, fills 0, avg fill price None; broker FILLED, filled_qty 1.0, avg $11.79, filled_at 2026-12-02T16:38:15Z (from the broker lookup), broker position 1.0. **AFTER (pass 1):** local FILLED, filled_qty 1.0, fills 1, avg fill price $11.79, broker position 1.0. Fill recorded: `reconcile-7b9b12b9-6888-475e-8b39-4c98bd53ab5e` (1.0 @ 11.79, ts 1796229495.63954 = the actual fill time). **PASS 2 (same broker state, --confirm):** BEFORE = AFTER — FILLED, 1.0, 1 fill, $11.79, position 1.0; "No additional fill recorded (already in the ledger; second pass is a no-op)." Direct store read confirms: 1 intent, 1 fill, attempts unchanged (1), design_id `execution_test_v1` preserved. No order submitted, cancelled, or closed.

**Logging:** Sheet row 252 (verified by read-back); registry entry `one-shot-fill-reconciliation-dec02` (registry 73 lines); tests `scripts/test_reconcile_one_shot_fill.py` (6 passed).

## Broker SDK lookup fix (found during the fill reconciliation)

**PRE-EXISTING BUG:** `AlpacaLeg.get_by_client_order_id` (`broker_alpaca.py:529`) called `self.client.get_order_by_client_order_id`, which does not exist on the installed Alpaca SDK (the method is `get_order_by_client_id`). Every SDK lookup raised AttributeError, which callers treat as "inconclusive" — so the SDK lookup path never worked. The one-shot submission and the 4:20 p.m. read-back were unaffected (they used the REST path / raw REST GETs). **Fix:** call `get_order_by_client_id`, and return `filled_at` on both paths (SDK + REST) so the reconciliation records the actual fill time. Verified live: the dry run and both reconciliation passes read the broker order via the leg (FILLED, 1.0, $11.79, filled_at 2026-12-02T16:38:15Z — matches the 4:20 read-back exactly). Regression test added (stub client proves the right SDK method is called).

**Logging:** Sheet row 253 (verified by read-back); registry entry `broker-alpaca-sdk-lookup-fix-dec02` (registry 74 lines).

## Daily decision report v5: New York decision-date grouping (user correction Dec 2, 2026 22:21 EST)

**Grouping now uses the NEW YORK decision date** (helper `_ny_decision_date`: the America/New_York date of the log's UTC timestamp from the filename; fallback to the log's `date` field when no parseable timestamp). **UTC timestamps retained for event ordering within a group. Historical receipts PRESERVED** (not rewritten; md5s verified before/after: 2026-12-01 cf25049f..., 2026-12-02 58205461...). Receipt keys already match the NY grouping dates (a scheduled preview runs at 16:15 ET, so its UTC date = its NY date).

**Verified live on the real logs** (verification run; the Dec 3-dated artifact was removed afterward — the scheduled Dec 3 16:30 run regenerates the report). Decisions still 7, same headline totals (0 selections, 7 abstentions, 6 regime-blocked, 2 ambiguous, 0 mature, 0 pending selected, 7 pending abstention benchmarks, 2 recorded, 5 inferred). Regrouped: Nov 17 UTC logs (04:30 UTC = 23:30 EST Nov 16) now form a **Nov 16** row; the 02:42 UTC Nov 26 log (21:42 EST Nov 25) now groups under **Nov 25** (Nov 25 has 2 logs, Nov 26 has only its scheduled preview); the two Dec 2 manual verification runs (04:27/04:28 UTC = 23:27/23:28 EST Dec 1) are now **Dec 1 reruns** under the recorded Dec 1 anchor, and Dec 2 has only its scheduled preview.

**Logging:** Sheet row 254 (verified by read-back); registry entry `daily-decision-report-v5-ny-date-grouping` (registry 75 lines); tests `scripts/test_report_daily_decisions.py` (21 passed, incl. 3 new NY-grouping tests; 1 existing test updated — the 02:42 UTC log is now a Nov 25 row, not a Nov 26 rerun).

## Adaptive Ridge review — stale tracker item check (user correction Dec 2, 2026 22:21 EST)

The user asked to close the stale tracker item for the adaptive Ridge review (already ended with choice (a), close as exploratory). **Verification (Dec 2, 2026): the review is already closed in every record — there is no separate open tracker item.** Research registry entry `exp-adaptive-ranker-v1`: status `completed_exploratory` + `closure` field (decision Dec 1, 2026 22:55 EST, choice (a)). Sheet row 246: "CLOSED as completed exploratory". Design doc: status line "CLOSED Dec 1, 2026" + Closure section. Research PROGRESS.md: closure section. Goal timeline: "Adaptive Ridge experiment closed" entry. Tracking system: no adaptive/ranker/Ridge item exists (searched "adaptive", "ranker", "Ridge", "review Phase 1 experiment", "experiment closed exploratory"). GOAL.md: no mention. Todo list: empty. Nothing was invented to close; the closure records stand as written Dec 1.

**Full suite after this work: 496 passed, 0 failed** (was 487 at the universe-versioning build). New tests: 6 reconciliation tests (`scripts/test_reconcile_one_shot_fill.py`, incl. the SDK-lookup regression test), 3 new NY-grouping tests in `scripts/test_report_daily_decisions.py` (21 passed). The first full-suite run surfaced 3 failures in `test_b13_soak_readiness.py` — those three lookup tests stubbed the WRONG SDK method name (`get_order_by_client_order_id`), encoding the same bug the fix corrected. They now stub `get_order_by_client_id` and expect `filled_at` in the return dict; all three pass. No production behaviour changed beyond the SDK method-name fix and the `filled_at` passthrough.

## Ford execution test — CLOSED as passed, reconciliation included (user, Dec 2, 2026 23:02 EST)

**CLOSURE:** the Ford execution test is closed as PASSED, including local reconciliation. The second reconciliation pass leaving exactly one fill is the evidence the user wanted (pass 2 was a verified no-op: BEFORE = AFTER — FILLED, filled_qty 1.0, 1 fill, avg $11.79, broker position 1.0). The paper account keeps 1 share of F, tagged design_id `execution_test_v1`, excluded from strategy performance. **No further order is authorized.**

**Exclusion verified Dec 2, 2026 23:02 EST:** the fills table is read only per-intent (`get_fill_state`) and by the dedup check — no strategy-performance report aggregates fills from the intent store (performance comes from backtests/panels and decision logs, neither of which reads intents); the only `execution_test_v1` references are the one-shot runner (which sets the tag) and the reconcile script (which refuses any other design_id). The share stays tagged and excluded.

**Logging:** Sheet row 255 (verified by read-back); registry entry `one-shot-execution-test-v2-closed-passed-dec02` (registry 76 lines). The user confirmed the existing Ridge closure is sufficient (no separate tracker item) and the New York date-grouping correction resolves his question.

## B12 Equibles December re-run — proceeds as scheduled (user, Dec 2, 2026 23:02 EST)

The user confirmed the already-scheduled rerun proceeds. Cron `equibles-december-rerun-dec2026` is enabled, runonce **Thu Dec 3, 2026 16:15:00 ET**, delivery to this chat. The Dec 3 date is the first day all 21 return windows can be tested (the 5 excluded November calls' T+20 windows complete ~Dec 2). The rerun runs `scripts/run_equibles_rerun.py --as-of 2026-12-03` (frozen scores, $0 LLM spend, no orders, no live trading) and reports: n tested of 21, n excluded with tickers and reasons, headline Q&A-score ICs (Pearson/Spearman vs raw and excess, with p), whether the pre-registered bar cleared (|IC| >= 0.3, p < 0.10), and the drop-rule outcome (KEEP / DROP / REVIEW). **The registered verdict is applied only if all 21 are ready; if n < 21, the rerun reports the exclusions plainly** — no invented window, no re-scoring, no touching the frozen holdout/signals/January criteria. The drop rule: KEEP = bar cleared (a wider follow-up is justified, still no trading on the scores); DROP = bar not cleared AND every score IC within one SE of zero (the earnings-call leg is dropped); REVIEW = bar not cleared but some score IC exceeds one SE (a human decides; default DROP).

## Extended-hours session comparison — RESULTS (all three observations recorded)

**HEADLINE: there is no displayed price outside regular session.**
The 16:15 observation (Mon Nov 30 16:10:29 EST: F bid $11.64 / ask
$0.00, quote timestamp 16:00:01.574 EST, age +627.561s, INVALID
`non_positive_bid_ask`) and the pre-market observation (Tue Dec 1
07:59:52 EST: same bid $11.64 / ask $0.00, same quote timestamp,
age +57,590.494s, INVALID) show the SAME stale quote — the IEX
latest-quote feed serves the 16:00 close quote with an empty ask
side and does not update overnight. **The price comparison cannot
be computed:** no valid 16:15 or pre-market midpoint exists to
compare against the open's $12.185 midpoint (bid $12.18 / ask
$12.19, spread 8.21 bps, age 0.0s, fresh).

**Safeguards:** would_block at 16:15 and pre-market (correctly —
no valid quote), would_allow at the open (all checks pass,
would-be limit $11.94, deviation 2.01%).

**CORRECTION:** the open's $11.94 limit was computed at **0.98×**
(the runner's current `LIMIT_FACTOR`), not 0.95× as the design doc
says — the observe script's own `LIMIT_FACTOR = "0.95"` (line 92)
is dead code (`compute_limit_price` is imported from the runner).
Under the retired 0.95× rule the open limit would have been $11.57,
deviation 5.05%, Guardian BLOCK — the open's `would_allow` is
specific to the 0.98× rule.

**Protection gaps:** 16:15 = 1,040 min (to Tue 09:30 open),
pre-market = 90 min, open = 0 min.

**Context (kept specific):** the Nov 30 16:11 EST freshness check
found SPY bid $709.79 / ask $753.77 (age +674.135s, spread 6.01%)
and NVDA bid $142.94 / ask $160.93 (age +673.641s, spread 11.84%),
both stale, runner would skip both — the same after-hours pattern,
for those symbols at that time only.

**CONCLUSION:** extended-hours entry is not viable with the current
IEX latest-quote source — not because of price or protection gap,
but because there is no valid quote to trade on. The regular open
is the only session where the frozen signal could have been acted
on. Enabling extended-hours submissions needs a quote source with
real extended-hours quotes, or a decision time inside regular
session. The protection gap (1,040 min overnight, 90 min
pre-market) is a separate real cost any extended-hours design must
carry.

**Logging:** registry entry `extended-hours-session-comparison-v1-results`
(registry 77 lines). Results doc:
`experiments/extended-hours-session-comparison-v1-results.md`.
Sheet row 256 PENDING — the Sheet append is blocked in the
background-preparation session (egress restriction); it must be
appended from the main chat when this is delivered.

## Extended-hours comparison — CLOSED as read-only (user, Dec 2, 2026 23:35 EST, relaying GPT Astra)

**CLOSURE:** the 0.98× correction is accepted and the comparison is closed as read-only. No extra run or order is needed. Extended hours stays disabled.

**Effective factor preserved per observation** (in the results doc, so a later change to the shared pricing function can't change how an old result is interpreted): Nov 30 16:10 ran under **0.95×** (the runner's factor until commit `8b12efc`, Dec 1 01:06 EST); Dec 1 pre-market and open ran under **0.98×**. No limit was computed at the two outside-hours sessions (invalid quote), so their factor is the factor in force, recorded for the record; the open's $11.94 limit was computed at 0.98×.

**Two reporting corrections:** (1) Monday's 16:10 capture is labelled a **pre-decision** observation (it ran at 16:10:29 EST, five minutes before the scheduled 16:15 decision); the session identifier in the observation file is still `1615`. (2) Tuesday's 09:35 quote: raw signed age **−2.058s** (the quote timestamp 09:35:42.001 is 2.058s ahead of the 09:35:39.944 capture) vs the **clamped 0.0s** the safeguard used (`check_fresh_quote` clamps a future offset within the 5s tolerance to age 0; the tolerance was widened Nov 30 from 1.0s to 5.0s for the measured ~3s IEX feed skew; −2.058s is inside it, so the quote was accepted as fresh). The two numbers are different things: −2.058s is what the timestamps say; 0.0s is what the safeguard used.

**Conclusion, scoped to Ford at these three times only:** two unusable outside-hours quotes, one usable regular-session quote, and no earlier-price comparison possible. Nothing generalises beyond F at these times.

**Logging:** Sheet row 257 (verified by read-back); registry entry `extended-hours-session-comparison-v1-closed-readonly-dec02` (registry 78 lines); results doc + design doc updated.

## B12 Equibles December re-run — confirmed again (user, Dec 2, 2026 23:35 EST)

Proceeds as scheduled: cron `equibles-december-rerun-dec2026`, runonce **Thu Dec 3, 2026 16:15:00 ET**, delivery to this chat. Report the **signed IC** (Pearson/Spearman vs raw and excess, with p) and apply the registered verdict (KEEP / DROP / REVIEW) **only if all 21 windows are complete**; otherwise report the exclusions plainly.

## B12 Equibles December re-run — DROP (Dec 3, 2026 16:15 ET; scheduled cron)

**Live n=21 read, as-of 2026-12-03. All 21 T+20 windows complete; 0 excluded.** The registered verdict applies (all 21 ready).

**Headline Q&A-score ICs (frozen scores, T to T+20; signed):**
- vs raw returns: Pearson **+0.14** (p=0.53); Spearman **+0.07** (p=0.77)
- vs excess (SPY) returns: Pearson **+0.13** (p=0.58); Spearman **−0.06** (p=0.80)
- Secondary: QoQ score delta (n=15) Pearson +0.14 raw / −0.07 excess; evasion Pearson −0.20 raw / −0.13 excess; analyst tone Pearson −0.17 raw / −0.11 excess. All p > 0.38.
- Median-split spread: **+6.03pp raw / +6.38pp excess** (5 calls at the median excluded from the split per design).

**Pre-registered bar (|IC| ≥ 0.3, p < 0.10): NOT cleared.**

**Drop-rule outcome: DROP.** The bar was not cleared and every score IC is within one standard error of zero (SE ≈ 0.24 at n=21; max |IC| = 0.14) — the signal is still ~0.

**What this means:** the earnings-call leg is dropped. No trading on the Equibles scores. A wider follow-up is not justified on this evidence. (November read the same way: n=16, IC +0.213, p=0.428 — no evidence. Two reads, same answer.)

**Files:** `experiments/exp-equibles-pilot-returns-dec2026.md` and `.json`; 7 dated price files `prices-adjusted-2026-12-03-*.csv` in `experiments/equibles-pilot-raw/` (ABBV, ABT, AMD, AMGN, AMT, AMZN, SPY). Registry line `exp-equibles-pilot-returns-dec2026` (registry 79 lines); Sheet grew 257 → 279 rows (+22). $0 LLM spend, no orders, no live trading. Frozen holdout, signals, and January fresh-validation criteria untouched.

**Note on the registry status:** the new registry line reads status "failed". That is the script's own label for "the bar was not cleared" — the November results line carries the identical status for the identical reason. The run itself succeeded (21 of 21, 0 excluded, files written, Sheet appended). The verdict is DROP, not a run error.

## Push for version control (user, Dec 4, 2026 13:49 EST)

**"Push what you think we could to GitHub for control."** Committed and pushed everything in the working tree that belongs under version control:
- **EDGAR data (Dec 3 daily run):** `data/edgar_excerpts_v2/excerpts_2026_Q4.jsonl` (+4 lines — the CRM + MDT filing excerpts) and `haiku_validation.json` (validation data for the new filings). Both tracked, both small (1.9M and 8K — well under the ~15 MB blob limit).
- **Fresh-validation scores:** `experiments/results/exp-fresh-validation-v1-scores-haiku.json` (+80 lines — the CRM and MDT Haiku scores; filings now 11/40).
- **Research/learning notes (previously uncommitted working-tree files, now preserved):** `experiments/candidate-features-fundamentals-v1.md`, `experiments/hypothesis-oracle-ai-infrastructure-v1.md`, `experiments/hypothesis-situational-awareness-rotation-v1.md`, `experiments/learning-harness-engineering-v1.md` — all small markdown (4–12K), all part of the research record.
- **NOT committed:** `data/edgar_excerpts_v2/manifest.json` (standing rule — excluded from every commit; daily runs regenerate it). Nothing on `research-historical` was pending (only the untracked `.venv` symlink, which is never committed); that branch is already fully pushed (local `422325d` / remote `6c6b05d`).

## B12 accepted as COMPLETE with the registered DROP verdict (user, Dec 4, 2026 13:52 EST)

**December is the completed 21-call sample:** the 16 calls tested in November PLUS the 5 calls excluded in November whose T+20 windows completed ~Dec 2 (ABBV 2026-10-30, AMD 2026-11-03, AMGN 2026-11-03, AMT 2026-10-27, AMZN 2026-10-29 — all five verified present in the December per-call list; December n_included 21, n_excluded 0). November (n=16, IC +0.213, p=0.428) and December (n=21, IC +0.144, p=0.532) agree: no evidence.

**Why the positive median split (+6.03pp raw / +6.38pp excess) does NOT justify using the score** — verified Dec 4 from the per-call rows (recomputed, matches the JSON exactly): the May 5, 2026 AMD call (score 0.45, above the 0.20 median) returned **+52.71% raw / +48.50% excess** over its 20-day window — the largest 20d return in the whole sample by far (next largest: AMGN +17.3%). It contributes **+5.27pp** of the above-median group's +6.61% raw average. **Without that one call**, the above-median mean falls to +1.49% raw / +0.89% excess and the spread collapses to **+0.91pp raw / +1.62pp excess** (from +6.03pp / +6.38pp). The split is a one-call story. Combined with the small correlations (max |IC| = 0.14, every IC within one SE of zero, SE ≈ 0.24, all p > 0.38), there is no basis to use the score.

**The earnings-call score stays OUT of ATS's ranking** (verified: it appears nowhere in the ranking path — the only Equibles references in code are the pilot's own scripts; the ranker uses Haiku filing scores + technical features). The leg is dropped; no trading on the scores; no wider follow-up.

**Logging:** Sheet row 280 (verified by read-back); registry entry `equibles-pilot-b12-accepted-complete-drop-dec04` (registry 80 lines).

## Daily decision report v6: matured abstentions show the decision + reason alongside the SPY return (user, Dec 4, 2026 13:52 EST)

**Change:** when an abstention benchmark matures, the markdown now shows the original dated decision and its reason directly alongside the subsequent SPY return, so the decision and the market's later outcome read as one piece of evidence. New helper `_decision_reason(row)`: a regime-blocked decision's reason is the regime reason; a decision whose regime was fine (dry_run) sat out because the screen rejected every candidate, so its reason is the skip summary ("regime ok; all N candidates skipped — top: ..."). For rows whose benchmark is MATURE, a `- Decision {date} ({status}): {reason}.` line is inserted immediately before the benchmark line. Pending rows keep the current rendering (no return to pair yet). No JSON schema change — the Decision line presents fields the row already carries.

**Tests:** `scripts/test_report_daily_decisions.py` (24 passed, incl. 3 new: matured regime_blocked Decision line adjacent to the SPY return; matured dry_run reason is the skip summary; pending abstention has no Decision line). **Verified live on the real logs** (temp out-dir, no artifact left): exit 0, same 8 decisions and totals; pending rows unchanged. No real abstention is mature yet — the first (Nov 16) has exit session Dec 15, so it matures once bars through Dec 15 exist, expected in the Dec 15 16:30 report (or Dec 16 if that bar is not available in time). That report will be the first to show the Decision line live.

**Logging:** Sheet row 281 (verified by read-back); registry entry `daily-decision-report-v6-matured-abstention-decision-reason` (registry 81 lines).

## Standing items (unchanged, user-confirmed Dec 4, 2026 13:52 EST)

- The scheduled daily previews and fresh-filing collection continue under the existing January rules (crons `ats-daily-run` 16:15 ET, `ats-daily-decision-report` 16:30 ET, `ats-heartbeat-monitor` 17:30 ET). Nothing about the schedule, the ranker, the gates, or the January criteria changes.
- The earnings-call score is out of the ranking and stays out (see the B12 acceptance above).

**Full suite after this work: 499 passed, 0 failed** (was 496; +3 new report tests).

## 2026-12-04 — Daily preview (16:15 ET): SNOW 10-Q scored, regime blocked

- New filing: **SNOW 10-Q** (filed Dec 4, accession 0001640147-26-000051) — Haiku score **0.45**, confidence 0.80. Rationale: product revenue +45% YoY, NRR 129%, 906 customers above $1M, RPO and FCF improving, offset by rising cloud/AI cost pressures, margin compression, persistent GAAP losses, and convertible-note dilution risk. Cost $0.0046. **Fresh-validation filings now 12/40** (APD, CRM, CRWD, CSCO, DIS, HD, LOW, MDT, PANW, SNOW, TJX, WMT).
- Decision: **regime_blocked** — SPY below its 50- and 200-day averages, short trend below medium trend, 20-day realized volatility 27.7% above the 25% cap. 0 stocks screened, 0 orders. Universe version 904841e3ffef (133 configured, 0 screened). Receipt recorded.
- December Haiku spend so far: $0.037 total, within the $1/run and $15/month caps. Validation passed: 12 v2 filings scored, 0 failures, 0 overlap with v1.
- Log: `.cache/decision_logs/2026-12-04_regime_blocked_20261204T211238Z.json`. Receipt: `.cache/decision_logs/scheduled_preview_receipts/2026-12-04.json`.

## 2026-12-06 — Two development-only checks (research branch): exit-decision timing + H7 adjusted-feature rebuild

User authorized Dec 6 ~14:29 EST, after accepting the Dec 6 saved-weight replay as an accounting audit, holding the engine-adoption decision, and giving H3 no promotion (still trails its anchor by 4.42pp @10bps). Both checks are on the research branch; the combined report `experiments/development-checks-dec06-combined-report.md` leads with what changed and which decision, if any, that evidence supports: **none on its own**. The Ridge summary is corrected (retraining still loses, but frozen B beats composite A at 10 and 20 bps in the adjusted table — B −13.06% vs A −13.58% @10bps, B −21.22% vs A −30.77% @20bps; "A still leads by far" holds only at 0bps). Check 1: an exit decided after Monday's $100 close cannot realise Monday's close — prior-close overstates by $20/share (Tue $80), understates by $20/share (Tue $120), overstates by $30/share for a halted exit reopening Wed $70. Check 2: H7 rebuilt from adjusted inputs (parameters frozen) — selections change on 558/658 days (84.8%), and H7's return grows to +139.37% @10bps (145% of saved-weight, 213% of v2-raw); anchor roughly survives (+63.54%); gap widens to +75.83pp; H7's bar clears by more (WF 4/4). A split alone cannot create an RSI/momentum signal on adjusted prices (verified). H7 uses no volume; the anchor's volume comes from a different adjustment than its prices (flagged, return robust ±1.75pp). Full research suite 433 passed, 0 failed (Milo re-ran it himself). Legacy and v2 engines untouched. January sealed; the Dec 4 §7 items remain open. Sheet row 286; research registry 52 lines; research-historical local `7cdf792` / remote `b5ca03d`.

## 2026-12-06 — Next-open exit comparison v1 (v3) — COMPLETED, verified, logged (research branch)

Development-only comparison of v3 (next-open exit) vs v2 (prior-close) on identical saved trades (H7 + anchor, adjusted-feature, train window only). At 10bps: H7 **+22.01pp** (fee +0.00, exit +22.01) to +161.38%; anchor **+20.72pp** (fee +0.00, exit +20.72) to +84.26%; **H7's lead widens +1.29pp** (75.83 → 77.12pp) — a level shift, not an H7 edge. WF conclusion survives (H7 4/4, bar passes); H7 does NOT beat the anchor in each fold (sharpe 2/4, return 3/4 @10bps, identical under v2 and v3). Picks zero change; fills zero change beyond the exit price (H7 746/746, anchor 1,649/1,649). Halted-$70 + replacement test proves B waits for A's proceeds (equity 0.697302 vs v2 0.997002). Real ex-div example SRE Mar 20, 2024 ($0.62): adjusted −0.9968% vs raw+declared −0.9847%, +1.21 bps, no double-count. Milo correction: SRE double-count illustration fixed −0.1246% → −0.0460% (yield on the adjusted base). Fee fix 0.00pp for H7/anchor; −0.07pp @10bps on construction (a) (min-hold 1). 18 tests, full research suite 451 passed. Legacy + v2 untouched. No January adoption, no candidate changes.

Sheet row 287; research registry `next-open-exit-comparison-v1` (53 lines).

## 2026-12-06 — v3 follow-up: SRE overnight + halted ledger — COMPLETED, verified, logged (research branch)

Two narrow questions before v3 adoption, both settled. **Neither changes the engine or the reported numbers — wording only.** SRE overnight: matched-vintage re-fetch reconciles to −0.4 bps (the +19.5 bps residual was a vintage artifact — cached adjusted Mar 20 open $0.16 stale); SRE was held before the ex-date (0.2 on Mar 19 and Mar 20), so the dividend was earned. Halted ledger: "14 shares" is gross-notional; executable B is 13.94 shares (fractional) or 13 whole + $47.00 cash; the engine does not overspend (no failing test warranted); second-order difference $0.30, immaterial. Wording labelled gross-notional; SRE addendum applied. Suite 451 passed. Legacy + v2 untouched. No January adoption, no candidate changes.

Sheet row 288; research registry 54 lines.

## 2026-12-07 — January v3 registration — COMPLETED, verified, logged (research branch; gate reader + runbook here)

**v3 adopted for the January research evaluation** (user decision Dec 7 ~00:31 EST), registered before any reserved results are read. **No trading authorized.**

- **Pinned:** engine `backtest_v3.py` (EXECUTION_VERSION "v3", next-open exit, fee fix, all-NaN guard); price data adjusted prices, Alpaca `Adjustment.ALL`, for base AND every candidate (adjusted OHLC + RAW volume); costs 0/10/20bps per leg. Base construction (a): v4_regime_quality_risk panel, rebal 1 / min-hold 1 / max-pos 5.
- **Gate reader updated** (`scripts/read_fresh_validation_gate.py`): requires `execution_version == "v3"`, `exit_valuation == "next_open"`, `price_adjustment == "ALL"`, `capital_check.n_days_over_budget == 0`; rejects legacy, v2, v3(prior_close), non-ALL (exit 3). +7 tests. **Runbook updated** (`experiments/exp-fresh-validation-v1-runbook-jan2027.md`): new "Execution convention — v3" section (one consistent execution, alphabetical-five blocked-day reading, per-leg cost restatement, pre-Dec-4 train figures are legacy-engine figures, no January forecast).
- **v4 base train reference under v3** (adjusted prices, development window 2024-01-02..2026-08-17): @0bps +20.16%, @10bps −10.43%, @20bps −33.26%; 737 trades, 0 days over budget. Reproduction gate PASSED (legacy on raw v4 panel = −25.86% @10bps / −51.35% @20bps / 1057 trades, exact match to archived). Reference only, not a gate input.
- **NO January forecast.** The ~21pp train-window change for H7/anchor is a development result, not a January estimate; the January effect could be smaller, larger, or negative. (The Dec 6 21:30 forecast is withdrawn.)
- Halt distinction + fee-inclusive cash-only ledger test (ledger $697.903495 vs v3 $697.302, difference $0.601495, documented as an intentional approximation) on the research branch. Legacy + v2 preserved, untouched.

Agentic-p0 suite **506 passed** (Milo re-ran it). Research suite 452 passed. Sheet row 289; research registry 55 lines.

## 2026-12-10 — Pilot handoff preparation v1

- Preparation/read-only only; submissions disabled and unscheduled.
- Live-trend execution test target Dec 14–18; not H7, profitability proof, or January soak.
- Freeze adapter, consume-once morning handoff, quote/positions/risk/kill rechecks, blocked=no order, timeout=no second submission, evidence ledger, protective-stop fake rehearsal, independent `ats-pilot-readback` proposed.
- Proposed bounds: paper only, live disabled, one one-share entry/session, $1,000/entry and $2,500 total caps.
- Tests: 15 passed. Explicit GO/NO-GO Fri Dec 11 by 5 p.m. ET; separate yes required to enable/schedule submissions. Sheet row 303; registry 82 lines.

## 2026-12-10 — Pilot delayed-fill trace — COMPLETED (fake broker only)

- DAY limit submitted 09:35, job ends unfilled; fill detected by proposed `ats-pilot-readback` 16:35 ET, worst-case latency 25,200s (~7h). Daily preview/decision report/heartbeat do not detect fills.
- Protective stop confirmed only by deterministic `<entry>-trail` order-id lookup plus open-order quantity `min(1, filled, held)`. Restart returns already-attached; ambiguous acknowledgment stays `filled_stop_unconfirmed`, no blind retry.
- $2,500 cap is cumulative submitted notional; working buys also count toward outstanding exposure while open; expired/cancelled unfilled buys release outstanding exposure but not cumulative notional. No separate market-value outstanding cap.
- Monitoring owners: delayed fills `ats-pilot-readback` Dec 14–18 16:35 ET (proposed); post-Dec 18 `ats-pilot-closeout` Dec 21 09:35 ET (proposed). If Friday GO does not approve/schedule both, NO-GO for submissions; read-only continues. If no eligible Friday decision, "no Monday entry".
- Simulated pass only. Unverified against Alpaca paper: 09:35 quote freshness/spread, DAY acceptance/fill timing, trailing stop accepted after close, DAY partial-fill expiry, real read-back latency. A 16:35-attached stop cannot protect the overnight gap.
- Tests: 19 passed. Sheet row 304; registry 83 lines. Commit 0bf0eea, remote 06f5e9d, tree clean. Submissions disabled/unscheduled.
