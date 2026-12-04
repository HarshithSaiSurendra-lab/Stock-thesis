# Backtest engine correction v1 — versioned fix, regression tests, and rerun of affected development results

Date: 2026-12-04. Branch: `research-historical` (worktree `~/workspace/stock-thesis-research`). Simulation only; no orders, no live trading. Nothing in this report touches the frozen holdout (Aug 18–Nov 13, 2026), the fresh window (Nov 16–Dec 31, 2026), or the Feb–Mar 2027 challenger window — none of those was read, rerun, or retuned against. The legacy engine and every original result stay reproducible. Nothing committed; nothing written to the Sheet, registry, or PROGRESS.md.

## TL;DR

**What reproduced.** Both Astra-relayed fixtures reproduced exactly by running the engine (`experiments/backtest-engine-checks-v1/`): (1) the legacy engine credits the return **[Tue close, Wed close]** for a signal known Mon close — it skips the Mon→Tue move entirely, returning 0.00% where a next-open buyer earns +20.00%; (2) with `min_hold_days > 1` the legacy engine can hold 200% exposure (cash −$100) by restoring a locked position at full weight *and* adding the new target at full weight.

**What changed.** A new versioned engine, `backtest_v2.py` (`run_backtest_v2`, `EXECUTION_VERSION = "v2"`). Legacy `backtest.run_backtest` is untouched — every original number below was reproduced exactly before the corrected number was computed. The corrected engine enters at the **next open** (entry day credits only the intraday move, never the overnight gap), and enforces capital by reserving locked holdings first and funding new positions only from available cash, with a cash/exposure check on **every** session. 10 new regression tests lock in both fixtures and both timing cases; full research suite **405 passed, 0 failed**.

**What changed in the results (train window only, 2024-01-02..2026-08-17, 658 days).**

| Result | Legacy → corrected (@10bps unless noted) | Conclusion |
|---|---|---|
| v3 vs v2, registered execution (rebal 5 / min-hold 5) | v3−v2 +1.53pp → **−0.78pp** | **CHANGED — v3 no longer beats v2 at 10bps on the registered execution** (was +0.16/+1.53/+2.54pp @0/10/20; now −2.66/−0.78/+0.68pp) |
| v3 vs v2, construction (a) (rebal 1 / min-hold 1) | v3−v2 +0.97pp at 10bps (was not previously quoted this way) | Mixed — v3 still ahead at 10/20bps (+0.97/+2.21pp), behind at 0bps (−2.51pp) |
| Adaptive ranker (A/B/C) | A +10.18% → **+4.84%**; B −35.41% → **−22.77%**; C −36.53% → **−25.51%** (@0bps) | **UNCHANGED** — retraining still does not beat freezing (gap widens); composite A still far ahead of both Ridge arms |
| H3 lazy-veto (train) | +89.52% → **+52.52%** | **CHANGED — its train bar FAILS apples-to-apples** (needs ≥ +59.93% vs corrected base +57.93%; it is −5.41pp). Legacy it beat the base by +4.04pp |
| H7 C1c (train) | +64.06% → **+65.37%** | **UNCHANGED** — absolute bar (net10 > 40%, WF ≥ 3/4) still cleared |
| Filing-delta v1 (portfolio leg) | net −6.22pp → **−4.19pp** | **UNCHANGED — DROP stands** (primary IC −0.0126 recomputed exactly; engine-independent) |
| Filing-delta 10k-only (portfolio leg) | net −28.33pp → **−24.32pp** | **UNCHANGED — DROP stands** (primary IC +0.0084 recomputed exactly; the crater is not an engine artefact) |
| Form 4 / SMA50 | — | **UNCHANGED — nothing to rerun** (neither calls `run_backtest`; both already use open-fill, cash-constrained simulators) |

**What needs the user's review.** Two items: (1) **H3** — its holdout PASS (+4.25% @10bps) stands as recorded (frozen, not rerun), but the train-side justification for that confirmation is gone under the corrected engine; whether H3 stays a January candidate is a decision, not a finding of these reruns (proposal in §7). (2) **The January proposal (§7)** — applying one consistent (corrected) execution convention to the benchmark and candidates before January. Nothing in §7 has been applied; it is a proposal only.

**Days over budget (legacy row-sum > 1.0):** v2/v3 train 0 days (the capital bug never fires there); adaptive ranker 0 days; H3 457/658 days (max row-sum 2.00); H7 395/658 (max 1.60); anchor v3 472/658 (max 2.00); filing-delta baseline 70 cohort-days, v1 experiment 50, 10k-only experiment 210 (max row-sum 1.85–1.88). Corrected: **0 everywhere**, capital check passes on every session of every rerun.

---

## 1. Background: the two bugs (already reproduced)

Evidence: `experiments/backtest-engine-checks-v1/` (`reproduce_astra_checks.py`, README.md). Both fixtures were reproduced by running the actual engine.

### 1.1 Fixture 1 — entry timing

Signal known Mon close, price $100. Tue closes $120, then flat. Zero fees.

- Legacy engine: **0.00%**. A next-open buyer earns **+20.00%**.
- Mechanism: `_lag_weights` shifts `target_w` by 1 and `gross_ret = held_w * fwd_ret`, so weights decided at t earn the return from t+1 to t+2, skipping the t→t+1 move. The 20% Mon→Tue move sits in `fwd_ret[Mon]` = +20%, multiplied by `held_w[Mon]` = NaN (no prior signal), so it is lost. The signal's weights (held Tue) are multiplied by `fwd_ret[Tue]` = 0% (Tue→Wed, flat). The engine credits **[Tue close, Wed close]**, not [Mon close, Tue close] and not [Tue open, Tue close].
- The `_lag_weights` comment says "returns earned on day t+1 are multiplied by weights decided at t" — the code does not do that. The legacy module docstring already promises "positions are entered at the NEXT bar's open (t+1)" — the code does not do that either.

### 1.2 Fixture 2 — capital limits

$100 fully invested in A; while A is locked (`min_hold_days=5`) the target switches to B.

- Legacy engine: after 3 switch days, **A = $100 AND B = $100, holdings $200, cash −$100, exposure 200%**. On lock expiry exposure returns to 100% (B only).
- Mechanism: `_enforce_min_hold` restores a locked symbol to its previous day's weight without reducing the new symbol — no normalization, no capital constraint.

### 1.3 Cost convention (unchanged, load-bearing)

The backtest charges `cost_bps` on **every** weight change (`backtest.py:169,220`), so every figure quoted "@10bps" embeds ~**20bps per round trip** and "@20bps" embeds ~40bps. The `backtest.py:33` comment calling it "round-trip" is misleading. The corrected engine keeps this convention exactly (per-leg on weight changes) so old-vs-corrected comparisons isolate the two bug fixes and nothing else.

---

## 2. Part 1 — The corrected engine (`backtest_v2.py`)

**Versioning choice.** The corrected engine is a separate module, `backtest_v2.py`, with its own entry point `run_backtest_v2(opens, closes, signal, cfg)` and `EXECUTION_VERSION = "v2"`. It imports `BacktestConfig`, `BacktestResult`, `signal_to_weights`, `compute_stats`, and `_lag_weights` from legacy `backtest`; **`backtest.py` was not modified** (verified: `git diff --stat -- backtest.py` is empty). A separate module — rather than a config flag defaulting to legacy — makes the version explicit in every call site and makes it impossible to silently change legacy behaviour. Every legacy result in this report was reproduced exactly by the legacy engine before the corrected figure was computed.

**Inputs.** `run_backtest_v2` takes **both** opens and closes. The price data in `.cache/backtest_data/` has open/high/low/close/volume; the opens panel is built from the cached bars the same way `_feature_panels` builds closes (`pd.DataFrame({symbol: frame["open"] ...})`), reindexed to the closes panel's index and the signal's columns. (Signal columns must be a subset of the price columns — the signal excludes SPY while the price panels include it.)

### 2.1 Timing fix — enter at the next open, using actual opening prices

**The rule.** A signal known at day t's close enters at day t+1's **OPEN**.

- **Entry day:** the return credited is the intraday move `(close[t+1] − open[t+1]) / open[t+1]`.
- **Continuing days:** the return is the close-to-close return `(close[d] − close[d−1]) / close[d−1]` — the holder earns the overnight gap because they held overnight.

This is **not** implemented by removing a shift: removing the shift would credit a new buyer with the overnight gap before they owned the stock. It is implemented by decomposing each day's weight per symbol into a **continuing** portion (`min` of today and yesterday's weight) and a **newly-entered** portion (the increment), crediting each with its own return. A weight increase on a continuing symbol is split the same way: only the increment is "new" (intraday); the portion already held earns close-to-close.

**The two timing cases, as specified:**

- **Case A — $100 open followed by $120 close earns 20%.** Signal Mon close; Tue opens $100, closes $120. The buyer enters at Tue's open and earns the intraday move: **+20%**, credited on the entry day. (Legacy: 0%.)
- **Case B — Mon $100 close → Tue $120 open, flat session earns the new buyer 0%.** The buyer enters at Tue's open of $120; the session is flat, so the intraday move is 0%. The overnight gap ($100 → $120) belongs to the prior holder, not the new buyer. (Legacy also returns 0% here, but for the wrong reason — it skips the move entirely rather than attributing it correctly; the distinction shows up on continuing days, where the corrected engine credits the holder the close-to-close return including the gap.)

**Edge cases, documented in the module docstring:**

- **First day of the series:** no prior day; the first day's held weights are 0 from the lag, so the return is 0.
- **Missing / non-positive open:** falls back to the prior close as the entry price (the intraday return becomes close-to-close), counted in `open_fallback_count`. Across all reruns in this report the fallback count was **0** (opens panel had zero missing values).
- **Missing close:** the return is treated as 0 (matching legacy's NaN-skip).
- **Entry-day clock (min-hold):** the entry day is the first day a symbol is actually held at a positive weight *after* capital scaling — a symbol scaled to 0 never enters.

**Not supported (by design):** throttle / halt drawdown controls and `vol_target` raise `NotImplementedError` in `run_backtest_v2`. None of the rerun experiments uses them.

### 2.2 Capital fix — reserve the locked holding first

`_enforce_min_hold_v2`:

1. Restore locked symbols to their previous day's weight **first**.
2. Available cash = `gross_leverage − sum(locked weights)`.
3. Fund non-locked target positions only from available cash, **scaling them down proportionally** if their total target exceeds it.
4. If available cash ≤ 0, new positions get 0.

In the $100 fixture this yields **A = $100, B = $0** until the lock releases, then B only at 100%.

**Cash and exposure are checked on every session** (`_verify_capital`): if any day's row-sum exceeds `gross_leverage` beyond a 1e-9 tolerance it raises `AssertionError` rather than proceeding silently. The result stats carry `capital_check` (max row-sum, `n_days_over_budget`, over-budget dates). In every rerun in this report the corrected `capital_check` is 0 days over budget with max row-sum exactly 1.0.

---

## 3. Part 2 — Regression tests (`test_backtest_v2.py`)

10 tests, **all 10 passed**. Full research test suite: **405 passed, 0 failed** (was 395 before the 10 new tests). The tests lock in:

- **Timing case A:** $100 open → $120 close earns 20% (equity 1.20, the 20% earned on the entry day).
- **Timing case B:** Mon $100 close → Tue $120 open, flat session → new buyer earns 0% (equity 1.0).
- **Continuing-day test:** a position decided Friday, entering Monday's open, earns the close-to-close +20% on Tuesday including the overnight gap. (The first draft of this test wrongly treated Tuesday as a continuing day when it was actually the entry day; corrected to a 5-day Fri–Thu fixture, then passed.)
- **Capital fixture:** A stays $100, B stays $0 on locked days 3–5; A exits and B is the only holding on day 6; row-sum ≤ 1.0 and cash ≥ 0 on every session; `capital_check` `n_days_over_budget == 0`, `max_row_sum == 1.0`.
- **Proportional scale-down:** locked A at 0.5, targets B and C at 0.5 each → B and C scaled to 0.25 each, total exactly 1.0.
- **Capital check raises** `AssertionError` on a violating weights frame.
- **Two legacy-preservation tests:** the legacy engine on the same fixtures still returns the OLD values (0% for timing, 200% exposure for capital) — proving the legacy path is preserved and the correction is versioned, not a silent overwrite.
- **v2 rejects** throttle / halt / `vol_target` with `NotImplementedError`.
- **Missing-open fallback:** open NaN → prior close as entry price, counted in `open_fallback_count`, still earns 20% in that fixture.

---

## 4. Part 3 — Trace: which experiments called the affected engine

The timing path (1-bar lag) is in the core `run_backtest`, so **every** backtest uses it. The min-hold path only fires when `min_hold_days > 1`.

| Experiment | Engine path | Settings | Timing bug | Min-hold bug triggered? | Legacy days over budget |
|---|---|---|---|---|---|
| v2/v3 train, registered execution | `run_backtest` | rebal 5 / min-hold 5, max-pos 5 | Yes | **No — 0 days.** The 5-day lock expires exactly on the next rebalance day, so the restore never overlaps a new target | 0 |
| v2/v3 train, construction (a) | `run_backtest` | rebal 1 / min-hold 1, max-pos 5 | Yes | No (min-hold 1 is a no-op) | 0 |
| Adaptive ranker A/B/C | `run_backtest` | rebal 1 / min-hold 1, max-pos 5 | Yes | No (min-hold 1 is a no-op) | 0 |
| H3 lazy-veto (train) | `r2_calibrate.eval_panel → research_runner.evaluate_variants → run_backtest` | rebal 5 / min-hold 10, max-pos 60 | Yes | **Yes, heavily** — 10-day lock outlasts the 5-day rebalance | **457 / 658** (max row-sum 2.00) |
| H7 C1c (train) | same | rebal 5 / min-hold 10, max-pos 5 | Yes | **Yes** | **395 / 658** (max row-sum 1.60) |
| Anchor v3 (H3's base) | same | rebal 5 / min-hold 10, max-pos 60 | Yes | **Yes** | **472 / 658** (max row-sum 2.00) |
| Filing-delta v1 (portfolio leg) | `run_filing_delta.py → r2.cohort_daily_returns → run_backtest` | H=5, rebal 1, min-hold 10, max-pos 60 | Yes | **Yes** | baseline 70, experiment 50 cohort-days (max 1.85–1.88; blended weights peaked 1.68–1.71) |
| Filing-delta 10k-only (portfolio leg) | same machinery | same | Yes | **Yes** | baseline 70, experiment **210** cohort-days (max 1.85) |
| Form 4 insider-exit | **does not call `run_backtest`** — `sma.simulate` + `form4_exit.simulate_form4` | — | No | No | — (nothing to rerun) |
| SMA50 timing | **does not call `run_backtest`** — `sma.simulate` only (the `backtest` import is just the weight-trajectory helpers) | — | No | No | — (nothing to rerun) |
| Fundamentals challenger (`exp-ml-ranker-fundamentals-v1`) | design doc only — **not yet run, no results to rerun** | — | — | — | — |
| January base, construction (a) | `run_backtest` (legacy, in the frozen holdout/fresh window) | rebal 1 / min-hold 1 | Yes, in principle | No (min-hold 1) | **Not rerun — frozen windows unread** |

Two further notes on the trace:

- **The two simulator studies are genuinely unaffected, not just uncalled.** Both bugs live in `run_backtest`'s return computation, while `sma.simulate` / `form4_exit.simulate_form4` are own open-fill, cash-constrained position replays that already embody both corrections: entries execute at the day's **open**, and `_enter()` sizes to available cash (`notional = max(cash − cost, 0)`), so a locked holding can never push exposure over capital.
- **The regime-gate reading (from `experiments/attribution-composite-replay-v1.md`) is unchanged by this correction.** The corrected engine does not change the weights — `signal_to_weights` still takes the first five alphabetical symbols (AAPL, ABBV, ABT, ADBE, AEP) at 20% each on regime-blocked days. Only the returns credited on those holdings change. The January base (v4, same mask) will therefore still hold the alphabetical five on regime-blocked days in the fresh window, not cash — the gate is frozen, but its reading changes (§7).

---

## 5. Rerun results — portfolio designs (train window only)

All reruns replicate the original driver exactly (same panels, same window 2024-01-02..2026-08-17, same executions, same designs, same costs) with `run_backtest` replaced by `run_backtest_v2`. **Legacy reproduction was exact in every case** (all reported fields, trades exact) before the corrected figure was used. Costs are per-leg on weight changes, as legacy. "pp" = percentage points.

### 5.1 v2 / v3 train (`exp-technical-v3-train-v2engine.json`)

Driver: `experiments/backtest-engine-correction-v1/run_v3_train_v2engine.py` (replicates `run_v3_train_comparison.py`).

**Registered execution (rebalance 5 / min-hold 5)** — legacy days over budget: **0** (both designs); corrected: 0; open fallbacks: 0.

| Design | Legacy @0 / 10 / 20bps | Corrected @0 / 10 / 20bps | Change (pp) @0 / 10 / 20 |
|---|---|---|---|
| v2 | −0.61% / −14.01% / −25.62% | **+12.67% / −2.62% / −15.86%** | +13.28 / +11.39 / +9.76 |
| v3 | −0.45% / −12.48% / −23.08% | **+10.01% / −3.40% / −15.18%** | +10.46 / +9.08 / +7.90 |
| **v3 − v2** | **+0.16 / +1.53 / +2.54pp** | **−2.66 / −0.78 / +0.68pp** | — |

Trades unchanged (v2 364, v3 324). No-position days (corrected): 251 flat days (250 while v2 invested).

**Construction (a) (rebalance 1 / min-hold 1)** — legacy days over budget: **0**; corrected: 0.

| Design | Corrected @0 / 10 / 20bps | v3 − v2 (pp) |
|---|---|---|
| v2 | **+13.63% / −29.87% / −56.74%** | — |
| v3 | **+11.12% / −28.90% / −54.53%** | **−2.51 / +0.97 / +2.21** |

No-position days (corrected): 248 flat days (247 while v2 invested).

**Conclusion — CHANGED (registered execution).** The v3 positive-only advantage largely disappears and reverses at 0bps/10bps on the registered execution (was +0.16/+1.53/+2.54pp; now −2.66/−0.78/+0.68pp). At 10bps registered, v3 no longer beats v2. On construction (a) the picture is mixed: v3 still beats v2 at 10/20bps but loses at 0bps.

**Why the direction differs by execution.** The timing fix credits the entry-day intraday move but NOT the overnight gap to new money. High-turnover executions (construction (a), daily rebalance) lose overnight-gap return on constantly-entering weight, while lower-turnover executions (registered, weekly) gain the entry-day intraday move. The corrected engine does not uniformly raise or lower returns — it depends on rebalance frequency and the overnight-vs-intraday return split. Note the corrected construction-(a) numbers are far worse after costs than the corrected registered numbers (−29.87% vs −2.62% @10bps for v2): daily rebalancing at these cost levels is expensive, and the legacy engine had been understating that by skipping the t→t+1 move.

### 5.2 Adaptive ranker (`exp-adaptive-ranker-v1-v2engine.json`)

Driver: `experiments/backtest-engine-correction-v1/run_adaptive_ranker_v2engine.py`. Preregistered evaluation window 2025-08-01..2026-08-17 (262 sessions) only. Used the **saved** B/C predictions (no refitting/retraining). Legacy reproduction exact on total return, Sharpe, max drawdown, hit rate, turnover, trades for all 3 arms × 3 costs. Days over budget: 0 every arm at every cost. Open fallbacks: 0 (opens panel 262×133, zero missing). Baselines carried forward unchanged (SPY +24.28%, EW +26.25%).

| Arm | Legacy @0 / 10 / 20bps | Corrected @0 / 10 / 20bps | Change (pp) @0 / 10 / 20 |
|---|---|---|---|
| A (composite, frozen) | +10.18% / −11.72% / −29.28% | **+4.84% / −15.99% / −32.71%** | −5.34 / −4.27 / −3.43 |
| B (Ridge, retrained) | −35.41% / −41.47% / −46.96% | **−22.77% / −30.01% / −36.58%** | +12.64 / +11.46 / +10.38 |
| C (Ridge, frozen) | −36.53% / −42.03% / −47.06% | **−25.51% / −31.95% / −37.83%** | +11.02 / +10.08 / +9.23 |

Trades and turnover identical (same weights; A 0.8458/559, B 0.3756/251, C 0.3450/231). Sharpe: A +0.523 → +0.298 @0bps; B −1.076 → −0.780; C −1.092 → −0.839. Ridge ICs recomputed identical (B −0.0243, C −0.0280) — IC is computed from the predictions, not the engine.

**Conclusions — none change:**

- (a) Retraining still does **not** beat freezing, and the gap **widens**: C−B −2.74pp @0bps, −1.94pp @10bps, −1.25pp @20bps (legacy −1.12/−0.56/−0.10pp).
- (b) Composite A still far better than both Ridge arms: A−B +27.61/+14.02/+3.87pp, A−C +30.35/+15.96/+5.12pp @0/10/20bps.
- (c) The Ridge models remain anti-predictive on IC.

**Label caveat (recorded in the JSON and notes).** The Ridge models were trained on the legacy-aligned label (20-session excess return close[d+1]→close[d+21]); the corrected engine credits a different return window (entry at the open), so the corrected B/C numbers measure the engine change holding stale predictions fixed — **not** a fair test of a Ridge retrained on a v2-aligned label. No retraining was done.

### 5.3 H3 / H7 train (`exp-r2-h3-h7-train-v2engine.json`)

Driver: `experiments/backtest-engine-correction-v1/run_h3_h7_train_v2engine.py`. Train window 2024-01-02..2026-08-17 (658 days); rebalance 5, min-hold 10, long-only; max-pos 60 for H3, 5 for H7; costs 0/10/20; 4 walk-forward folds. H3 panel = v3_selection vetoed by the lazy-changer panel; H7 panel = c1c_panel. Legacy reproduction exact (all 7 fields × 3 costs × 2 designs). Corrected: 0 days over budget everywhere, max row-sum 1.0, 0 open fallbacks. Trades unchanged (H3 483, H7 198). Walk-forward stays 3/4 at every cost for both, under both engines.

| Design | Legacy @0 / 10 / 20bps | Corrected @0 / 10 / 20bps | Change (pp) @0 / 10 / 20 | Legacy days over budget |
|---|---|---|---|---|
| H3 lazy-veto | +114.88% / +89.52% / +67.12% | **+69.67% / +52.52% / +37.08%** | −45.21 / −37.00 / −30.04 | **457 / 658** (max 2.00) |
| H7 C1c | +77.22% / +64.06% / +51.87% | **+78.74% / +65.37% / +52.99%** | +1.52 / +1.31 / +1.12 | **395 / 658** (max 1.60) |

Drawdowns improve for both under v2. The capital bug fired heavily here (unlike v2/v3's 0 days) because a 10-day lock outlasts the 5-day rebalance: legacy restored locked holdings AND added new targets at full weight, so much of H3's legacy train return was earned on capital that did not exist.

**The H3 bar, apples-to-apples.** H3's train bar (from `experiments/results/sprint-r2-calibration.json`) is `beats base by >= 2pp, WF >= 3/4`. The base is the **anchor v3** (+85.48% @10bps legacy) — `r2.v3_selection(score, composite)` evaluated at max-pos 60, rebalance 5, min-hold 10 — **not** the v2 signal at H3's settings. (A first attempt at rerunning the base with `build_v2_signal` + positive_only gave +14.72% @10bps — the wrong panel; that script, `run_v3base_h3settings.py`, is kept for the record and its figure must not be used.) The correct anchor rerun (script `run_anchor_v3_corrected.py`, using `r2.load_r2_data()` + `r2.v3_selection`):

| | Legacy @0 / 10 / 20bps | Corrected @0 / 10 / 20bps | Legacy days over budget |
|---|---|---|---|
| Anchor v3 (H3's base) | +110.20% / **+85.48%** / +63.64% | **+75.16% / +57.93% / +42.38%** | **472 / 658** (max 2.00) |

Apples-to-apples @10bps: **H3 +52.52% vs corrected base +57.93% = −5.41pp**, where the bar requires beating it by ≥ 2pp (i.e. ≥ +59.93%). Legacy it beat the base by +4.04pp (+89.52% vs +85.48%).

**H3 conclusion — CHANGED.** Its train edge is gone on an apples-to-apples basis; the train-side justification for its holdout confirmation no longer holds. The corrected anchor numbers are appended to the H3/H7 JSON under `anchor_v3_corrected` (including `h3_train_bar_apples_to_apples_10bps`).

**H7 conclusion — UNCHANGED.** H7's bar is absolute, not relative: `picked by highest train net10; confirm if net10 > 40% and WF >= 3/4`. Corrected H7 net10 is **+65.37%** with WF 3/4 → the pick stands.

**What was NOT rerun.** The holdout numbers (H3 +4.25%, H7 +42.54% @10bps) were not rerun or re-reported as corrected — the holdout is frozen and unread. Whether H3's holdout PASS survives is a parent/user decision, not a finding of these reruns (see §7).

---

## 6. Event studies — kept separate (not merged into portfolio-design results)

Full numbers: `experiments/backtest-engine-correction-v1/event-studies-v2engine.json`; notes: `event-studies-v2engine-NOTES.md`; driver: `run_event_studies_v2engine.py`. Train window only. Legacy reproduction exact for both filing-delta studies (all arms × costs to <1e-9, trades exact, ICs and both sensitivities reproduced exactly; opens from the same cached bars, 0 open fallbacks under v2).

| Study | Uses `run_backtest`? | Primary metric affected? | Verdict changes? |
|---|---|---|---|
| exp-filing-delta-v1 (DROP) | **Yes** — via `r2.cohort_daily_returns` (H=5, rebal 1, min-hold 10, max-pos 60, 0/10/20bps) | **No** — IC change −0.0126 recomputed exactly from forward returns; never touches the engine | **No — DROP stands** |
| exp-filing-delta-10k-only-v1 (DROP) | **Yes** — same machinery | **No** — IC change +0.0084 recomputed exactly | **No — DROP stands** |
| exp-form4-insider-exit-v1 (DROP) | **No** — `sma.simulate` + `form4_exit.simulate_form4`; zero `run_backtest` calls in all three files | **No** — trigger IC −0.0423 via `trigger_daily_ics` from forward returns | **No (nothing to rerun)** |
| exp-sma50-timing-v1 (NEITHER) | **No** — `sma.simulate` only; the `backtest` import is just the weight-trajectory helpers | **No** — timing comparison of two `simulate()` runs | **No (nothing to rerun)** |

### 6.1 Filing-delta v1 — portfolio component only

| Arm @10bps | Legacy | Corrected | Legacy Sharpe → corrected |
|---|---|---|---|
| Baseline | +53.86% | **+47.74%** | 0.909 → 0.839 |
| Experiment (tilt) | +47.64% | **+43.55%** | 0.952 → 0.893 |
| Net diff | −6.22pp | **−4.19pp** | — |

Full corrected: baseline +49.72%/+47.74%/+45.79% @0/10/20bps; experiment +46.62%/+43.55%/+40.56%; net −3.11/−4.19/−5.23pp (legacy net −5.15/−6.22/−7.25pp). Legacy days over budget (held row-sum > 1.0, summed over the 5 cohorts; max 3,290 cohort-days): baseline **70** (max row-sum 1.85), experiment **50** (max 1.88). Even the blended (mean-of-cohorts) weights peaked at 1.68–1.71 — the bug inflated the reported portfolio, not just single cohorts. Corrected: **0 days over budget**, capital check passes on every cohort. Trades unchanged (798 / 664). LOO ex-CMG: +13.11pp legacy → **+14.76pp** corrected. Delayed entry @10bps: +45.58% → **+41.80%**.

**Reading.** The corrected engine lowers both arms (the legacy engine was crediting returns on capital that did not exist and skipping the t→t+1 move), so the gap narrows by ~2pp — but it stays negative and the DROP conditions still trigger. The v1 LOO sensitivity still favours the experiment ex-CMG (+14.76pp), as under legacy; it does not rescue the verdict because the primary IC leg fails and the headline portfolio diff is negative.

### 6.2 Filing-delta 10k-only — portfolio component only

| Arm @10bps | Legacy | Corrected | Legacy Sharpe → corrected |
|---|---|---|---|
| Baseline | +53.86% | **+47.74%** | 0.909 → 0.839 |
| Experiment (tilt) | +25.53% | **+23.42%** | 0.493 → 0.468 |
| Net diff | −28.33pp | **−24.32pp** | — |

Full corrected: experiment +25.91%/+23.42%/+20.97% @0/10/20bps; net −23.81/−24.32/−24.81pp (legacy net −27.93/−28.33/−28.70pp). Legacy days over budget: baseline **70**, experiment **210** (max row-sum 1.85; per-cohort 35/49/38/42/46) — the 10-K tilt churns selections into locked positions far more often, so the capital bug bit this arm hardest. Corrected: **0 days over budget**. Trades unchanged (798 / 522). LOO ex-NVDA: −52.50pp legacy → **−47.87pp** corrected. Delayed entry @10bps: +23.18% → **+19.81%** (still far below the corrected baseline +47.74%). WF positive folds for the experiment fall 3/4 → 2/4 under the corrected engine at every cost.

**Reading.** The 10k-only crater is **not** an artefact of the engine bugs: under the corrected engine the tilt still loses ~24pp @10bps. The gap narrows by ~4pp, but the DROP condition (net diff ≤ 0) still triggers by a wide margin.

### 6.3 Fundamentals challenger (`exp-ml-ranker-fundamentals-v1`)

Design doc only — **not yet run, no results to rerun** (no results JSON in `experiments/results/`; only the design doc, the PIT dataset, and its audit). Evaluation window Feb 1–Mar 31, 2027 is reserved and was not touched. **When it is run, its after-costs portfolio comparison must use the corrected engine (`run_backtest_v2`), not the legacy engine**, so the comparison is not distorted by the entry-timing and min-hold capital bugs.

---

## 7. Part 4 — Proposal: one consistent execution convention for January (for the user's decision — NOT applied)

**Proposed convention: the corrected engine (`run_backtest_v2`) is the single execution convention for the January fresh-validation run — for the benchmark and for every candidate design.** The legacy engine remains available for reproducing historical results, but no January figure (base or candidate) is computed with it.

### 7.1 What the convention is (one paragraph, to be pasted into the runbook)

A signal known at day t's close enters at day t+1's open. The entry day credits only the intraday move `(close[t+1] − open[t+1]) / open[t+1]`; continuing days credit the close-to-close return, so the holder earns the overnight gap. Locked holdings are reserved first; new positions are funded only from available cash (`gross_leverage − locked weights`), scaled down proportionally if needed, and get zero if no cash is available. Costs stay per-leg on weight changes (same as legacy: "@10bps" embeds ~20bps per round trip). Every run asserts cash ≥ 0 and row-sum ≤ gross leverage on every session and records `capital_check` (max row-sum, days over budget) in its output; any run with days over budget > 0 is invalid, not a result.

### 7.2 What it changes, per design

- **January base (v4 panel, construction (a), rebal 1 / min-hold 1).** The capital bug is a no-op at min-hold 1, so only the timing fix bites. The base's corrected train reference has **not** been computed in this work (the v2/v3 construction-(a) rerun above is the v2 signal, not the v4 panel) — computing it on the development window is a recommended pre-January sanity check (reference only, not a gate input). Its frozen-holdout numbers (−4.33% @10bps / −8.45% @20bps) are legacy-engine figures and stay as recorded; they are not re-reported. On regime-blocked days in the fresh window the base will still hold the alphabetical five (AAPL, ABBV, ABT, ADBE, AEP at 20% each), not cash — the runbook must state this explicitly so the gate read is not misread as a cash position (see the attribution report).
- **v2 / v3.** Both are January candidates; under the corrected engine on train, v3 no longer beats v2 at 10bps on the registered execution, but still beats it at 10/20bps under construction (a) — the execution the January comparison actually uses. No candidate is added or removed on this basis; the fresh window judges them. The runbook should note the train comparison is execution-dependent under v2.
- **H3.** Its train bar **fails** apples-to-apples under v2 (−5.41pp vs the corrected base, bar ≥ +2pp). Its holdout PASS (+4.25% @10bps) stands as recorded — frozen, not rerun. **Decision needed:** (a) keep H3 as a January candidate with the train-bar failure disclosed in the runbook and let the fresh window judge it (recommended — the January gate is a fresh, independent window, and the train bar was a development screen, not the holdout verdict); or (b) drop H3 from January candidacy on the strength of the corrected train result. Either way, the runbook must record which was chosen and why; do not silently keep it.
- **H7.** Unchanged: corrected train net10 +65.37% still clears its absolute bar (> 40%, WF ≥ 3/4). It enters January as before.
- **Adaptive ranker (frozen composite A; Ridge B/C).** Conclusions unchanged under v2; the ranker is not a January candidate in the same sense (its Phase 1 closed with option (a): completed exploratory, no promotion). If its predictions are ever re-scored in January, use v2 — and note the label caveat: the Ridge models were trained on the legacy-aligned label, so a fair Ridge test under v2 would need retraining on a v2-aligned label (a new registered design, not a silent re-score).
- **Fundamentals challenger (Feb–Mar 2027).** When run, use `run_backtest_v2` for the after-costs comparison (already recorded in §6.3).

### 7.3 What must be re-registered

- **Base construction:** v4 panel + construction (a), executed under `run_backtest_v2` (opens loaded from the cached bars alongside closes). The runbook's execution section is rewritten to the §7.1 convention; the legacy engine is referenced only as the reproducibility path for pre-Dec-4 results.
- **Gate reader (`scripts/read_fresh_validation_gate.py`):** must accept v2 result fields (`capital_check`, `open_fallback_count`), assert 0 days over budget on every run it reads, and compare candidates against the **freshly recomputed v2 base** (runbook Step 5 already applies to candidates only — that rule is unchanged, but the base it compares against is now a v2 base).
- **Runbook (`experiments/exp-fresh-validation-v1-runbook-jan2027.md`):** execution-convention section (§7.1); the alphabetical-five blocked-day reading; the cost convention restated (per-leg; @10bps ≈ 20bps round trip); a note that pre-Dec-4 train figures quoted in design docs are legacy-engine figures and are not comparable to January v2 figures without the corrected reruns in this report.
- **Candidate design docs:** each candidate's registered train bar should carry a one-line v2 status (v3: mixed/execution-dependent; H3: train bar failed, holdout PASS stands, January candidacy per the decision in §7.2; H7: bar still cleared; adaptive ranker: conclusions unchanged).

### 7.4 What stays frozen

- **Windows:** frozen holdout Aug 18–Nov 13, 2026; fresh window Nov 16–Dec 31, 2026; challenger window Feb 1–Mar 31, 2027. None is re-read, re-run, or retuned.
- **Criteria and minimums:** SG1–SG3 vs the freshly recomputed base (SG4 for H3; H7 Sharpe > 5 → AUDIT); ≥30 trading days AND ≥40 newly scored filings, per-design ≥10 trades. The minimums do not change because the engine changed.
- **No retuning.** No design is re-tuned against any window on the strength of these reruns. The corrected train numbers are a measurement correction, not a new search.
- **The kill rule stands:** a variant that fails its holdout or 2x costs is dropped, never rescued. The H3 decision in §7.2 is about candidacy in a *fresh* window, not a rescue of a failed holdout.

### 7.5 Sequencing (proposed)

1. User decides H3's January candidacy (§7.2, option (a) or (b)) and approves the v2 convention.
2. Re-register the base construction, gate reader, and runbook (§7.3) — a documentation + code change, no window reads.
3. Compute the corrected train reference for the v4-panel construction-(a) base (development window only) as a sanity check.
4. January fresh-validation read proceeds under v2, on the existing schedule and minimums.

---

## 8. Files, reproducibility, and what was NOT done

**New files (research branch, uncommitted):**

- `backtest_v2.py` — corrected engine (`run_backtest_v2`, `EXECUTION_VERSION = "v2"`).
- `test_backtest_v2.py` — 10 regression tests (405 passed, 0 failed in the full research suite).
- `experiments/backtest-engine-correction-v1/` — drivers and outputs:
  - `run_v3_train_v2engine.py`, `exp-technical-v3-train-v2engine.json`
  - `run_adaptive_ranker_v2engine.py`, `exp-adaptive-ranker-v1-v2engine.json`, `exp-adaptive-ranker-v1-v2engine-NOTES.md`
  - `run_h3_h7_train_v2engine.py`, `exp-r2-h3-h7-train-v2engine.json`, `exp-r2-h3-h7-train-v2engine-NOTES.md`
  - `run_anchor_v3_corrected.py` (correct anchor-v3 rerun; `run_v3base_h3settings.py` is the earlier wrong-panel attempt — kept for the record, its +14.72% figure must not be used)
  - `run_event_studies_v2engine.py`, `event-studies-v2engine.json`, `event-studies-v2engine-NOTES.md`
- This report: `experiments/backtest-engine-correction-v1.md`.

**Verification performed by the author of this report (not just the subagents):** every legacy figure in §5–§6 was checked against its saved results JSON (`experiments/results/exp-technical-v3-train.json`, `exp-adaptive-ranker-v1.json`, `exp-r2-h3-lazy-veto-v3-confirmation.json`, `exp-r2-h7-c1c-reversion-rsi-confirmation.json`, `sprint-r2-calibration.json`, `exp-filing-delta-v1.json`, `exp-filing-delta-10k-only-v1.json`, `exp-form4-insider-exit-v1.json`); the event-study JSON's IC changes, portfolio figures, trades, LOO sensitivities (+13.11pp ex-CMG, −52.50pp ex-NVDA) and delayed-entry sensitivities were verified exactly against the saved files; the absence of `run_backtest` in `sma_timing.py`, `form4_exit.py`, and `run_form4_exit.py` was verified by grep; the fundamentals challenger was confirmed design-doc-only (no results JSON); `backtest.py` was confirmed unmodified (`git diff --stat -- backtest.py` empty).

**Not done (by instruction):** nothing committed; nothing written to the Sheet, registry, or PROGRESS.md (the parent agent logs after verifying); no rerun on the frozen holdout, fresh window, or challenger window; no retuning; no paper or live orders; no change to the January runbook, gate reader, or base registration — §7 is a proposal only.
