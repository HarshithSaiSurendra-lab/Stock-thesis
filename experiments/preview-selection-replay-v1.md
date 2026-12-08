# Preview-selection replay v1

**Lead: the reproduction PASSES. The actual dry-run preview and the replay agree exactly on ordered candidates, rejection reasons, and proposed new orders, on a regime-pass day and on a regime-blocked day. The historical coverage is TOO THIN to run a baseline: no timestamped quote or spread was ever archived for any decision, and the train window has no decision logs at all. Phase 3 therefore STOPS with the gap. No baseline was run. No returns are reported.**

Scope: synthetic inputs only for Phase 1; development train window only for Phase 3 (not run); no reserved data (frozen holdout Aug 18–Nov 13, 2026 and fresh window Nov 16–Dec 31, 2026 were never read); no broker calls; no orders; no strategy or gate changes; no tuning.

Driver: `experiments/preview-selection-replay-v1/run_replay.py`
Output: `experiments/preview-selection-replay-v1/preview-selection-replay-v1.json`
(driver reproduces from the research root with `.venv/bin/python`, deterministic, exit 0, `assertions_passed: true`)

## 1. Phase 1 — Reproduction: PASS

The actual dry-run preview (`main.py --broker fake --dry-run --mode regular`, the production entry point, against a fixture-driven `FakeDualBroker`) and the replay were run on identical synthetic inputs: the comparison trace's scenario (8 symbols A–H + SPY, regime passes, C and D identical features, E entered Day 0 and already open), re-dated to the latest completed NYSE session, 2026-12-07 (see "Deviations" below).

### Regime-pass variant

| | Preview | Replay |
|---|---|---|
| Status | `dry_run` | `dry_run` |
| Ordered candidates | F 14.011, A 13.705, E 13.231, G 13.127, D 12.696, C 12.696, B 11.014 | identical |
| Selected top-5 | F, A, E, G, D | identical |
| New orders | F buy 2, A buy 3, G buy 3, D buy 3 (all market) | identical |
| H | rejected, `signal` / "momentum below minimum" | identical |
| E | skipped at sizing, "already open" | identical |
| C/D tie | D 5th / C 6th, scores exactly equal (12.696) | identical |
| Screened order | F, A, G, B, H, E, D, C | identical |

**Agrees: yes.** No first divergence exists; there is nothing to classify.

### Regime-blocked variant

Same synthetic universe, SPY rebuilt to fail the regime gate on several checks at once (ret_63 −0.25, momentum −0.20, rvol 0.40).

| | Preview | Replay |
|---|---|---|
| Status | `regime_blocked` | `regime_blocked` |
| New orders | none | none |
| Existing holding E | **held** — still in `open_entries` after the run | held |

**Agrees: yes.** The user's point is confirmed in production behaviour: no new selection does **not** mean existing positions were sold. `run_daily`'s regime-blocked path returns before the selection loop and before any exit logic, so the holding survives a blocked day untouched. The replay matches the **preview's** behaviour, not the v4 backtest's (which holds alphabetical five on blocked days). Note also that `exit_on_signal_loss` defaults to `False`, so the exit loop is skipped entirely under production defaults even on regime-pass days.

### Comparison with the verified trace (Path A)

The top-5 **set** {A, F, E, G, D}, the new-order **set** {A, F, G, D}, H's rejection, E's "already open" skip, and the D/C tie (D 5th / C 6th, straddling the cutoff) all match the trace. **One order difference:** the preview ranks F 1st and A 2nd; the trace ranked A 1st and F 2nd.

Cause, identified from code: the trace assumed all symbols share one sector, so every symbol received the sector-RS component. The real preview looks each symbol up in `sector_map`: F→XLY, C→XLF, D→XLU receive a sector component, while A/B/E/G/H have no sector benchmark (`None`) and receive 0.0. F gains +0.61 from its sector RS (0.0613) and overtakes A; D/C gain +0.35 each. This is a property of the real preview's sector mapping on these symbols, not a reproduction failure — and it is exactly the kind of difference Phase 1 exists to catch: the trace's Path A was a reimplementation with a simplified sector assumption; the preview is the ground truth.

Decision scores are close to the trace's (trace: A 14.3882, F 14.0177, E 13.8461, G 13.6759, D/C 12.6932, B 11.4282). The small differences come from the sector mapping above and from mom/ret_63 landing within ~0.004 of the trace targets. The **order within the top-5** differs only in the F/A swap; the **set** is unchanged.

### Reused vs reimplemented

**Reused (production code from the main repo, read-only):** `trade_signal.composite_signal / composite_score / trend_quality_score`; `indicators.build_feature_frame`; `filters.market_regime / downside_ok / volatility_scale`; `universe.select_universe / fetch_symbol_frame`; `sector_map.sector_benchmark_for / sector_benchmarks_for`; `strategy_runner._decision_rank / _relative_strength_63 / _latest_quote / _quote_with_spread_pct / _decision_snapshot / _build_order / _strategy_equity / _strategy_owned_symbols / _positions_notional / _open_buy_reservations / _latest_row / _side_for_signal / _trail_percent_for_row / StrategyState`; `reconcile._open_orders_for_leg`; the real `TradeMemory.flag_if_repeating_loss` and real `Guardian.validate_order`; `FakeDualBroker` itself; and the actual preview itself (`main.py` subprocess) as the reference.

**Reimplemented (and why):** only the selection **loop**. `run_daily` is monolithic — it fetches bars from a broker, writes decision logs, and touches state/guardian/manager — so there is no standalone `select_candidates()` to import. The replay loop is a line-by-line mirror of `run_daily`'s selection + sizing loops (same filter order, same skip reasons, same sort keys, same top-5, same sizing skips). No v3-engine signal panel is built in Phase 1: no returns are computed there.

### Deviations from the trace (all documented, all in the driver)

1. **Re-dating.** The trace's fictional 2030-01-03 could not be reused: `check_frame_freshness` anchors to the real exchange calendar, and bars dated 2030 have no complete bar on or before the latest completed session, so they are rejected as stale. The scenario is re-dated to the latest completed NYSE session (2026-12-07 at run time), 330 sessions computed at runtime, with the same feature values on the trace day, the same tie, the same already-open holding, and the same regime outcome. Bars are synthetic (fabricated prices); no real market data is read.
2. **Sector benchmark bars.** C, D, and F are real tickers in `sector_map` (C→XLF, D→XLU, F→XLY). Without their bars the sector-RS check fails closed (NaN → skip), which the first run demonstrated: F/C/D were skipped for "63-day sector relative strength nan% vs XLY/XLF/XLU below 0.00%". Production always has these bars, so the fixture provides XLY/XLF/XLU bars, all at ret_63 = 0.05 (the trace's single sector return). They are not in the seed list and are never screened.
3. **Seed order.** The screen sorts by dollar volume desc with ties broken by seed order, and C/D have identical dollar volume, so the seed order **is** the C/D tiebreak. The seed list is the trace's candidate order, `["A", "F", "G", "E", "D", "C", "B", "H"]` (D before C), preserving the trace's tiebreak.
4. **H's composite.** H is rejected on momentum first, so its composite/quality (1.5 vs the trace's 1.0) is immaterial and is noted, not fixed.

## 2. Phase 2 — Historical coverage: TOO THIN

Audited programmatically from the actual archives. The question is which inputs the preview's selection actually needs were available at the 16:15 decision time, on the development train window.

### (a) Timestamped quotes and spreads per candidate — NOT ARCHIVED

- **Decision logs:** 15 production logs in `~/workspace/stock-thesis/.cache/decision_logs/` (2 `dry_run`, 13 `regime_blocked`). **Zero** carry any `quoted_spread_bps` value. The two 2026-11-17 dry-run logs (the only regime-pass day) have 0 candidates, 53 skips each, and **no** `quote_snapshot` block and **no** `universe` block at all — they predate B19 and universe versioning. Of the 13 `regime_blocked` logs, 8 (Nov 30, Dec 1, Dec 2 ×3, Dec 3, Dec 4, Dec 7) carry a `quote_snapshot` of `{status: "quote_not_requested", symbols: [], reason: "regime check stopped the run before any quote was requested"}`; the other 5 (Nov 17, Nov 25, Nov 26 ×2, Nov 27) carry **no** `quote_snapshot` block at all. In every case, no quote or spread was recorded.
- **The standing B19 fact still holds:** B19 logs `quoted_spread_bps` at decision time, but the regime gate stops every daily run before a quote is requested, so there are **zero production decision-time spreads**. Verified again here: the latest log (2026-12-07) is `quote_not_requested`.
- **Bar cache:** `~/workspace/stock-thesis/.cache/bars/` — 198 files (133 at 60-day lookback, 65 at 320-day; all `raw` adjustment; SPY 320-day file 2025-08-29–2026-12-07, 320 rows). **OHLCV bars only** — no bid/ask, no spread, no quote timestamp.
- **Research cache:** `~/workspace/stock-thesis-research/.cache/backtest_data/` — 134 files (the 133-symbol universe + SPY), raw (unadjusted) prices per the ownership correction. No quotes, spreads, or quote timestamps.
- **Classification: "not archived, so we cannot know"** — not "known invalid". No record exists, so the spread component of `decision_score` (0–1.0 of ~13 points) and the `downside_ok` spread/age/gap checks cannot be recomputed from closing prices. A missing quote check must not be assumed passed, and closing prices must not be substituted for quotes.

### (b) Candidate ordering (decision_score and components) — NOT ARCHIVED

- **Zero** of the 15 decision logs carry any candidates. The only regime-pass day (2026-11-17) has 0 candidates and 53 skips; its skip reasons survive (e.g. NVDA "63-day sector relative strength −20.25% vs XLK below 0.00%"), which shows the sector-RS check in action, but no decision_score was recorded for any symbol.
- **Partially recomputable:** the feature-based components (momentum, RS, trend quality, rvol, sector RS) can be recomputed from the research price cache where the symbol/date is covered — but not the spread component, not sector RS without sector bars, and not the downside/memory/dedupe outcomes without quotes and per-day portfolio state.
- **Classification: "not archived, so we cannot know"** for the ordering as actually produced; partial recomputation is possible only for the feature components, and that is not the selection.

### (c) Portfolio / memory state — NOT ARCHIVED historically per day

- No decision log records `open_entries` / `submitted_today` at decision time. The dry-run summary records `budget.existing_notional` and "already open" skips, but no holdings list.
- The current `strategy_state.json` is a single current file, overwritten each run — no per-day history. (Current contents at audit time: `open_entries: []`, `trading_day: 2026-12-07`.)
- **Reconstructible by simulation only:** the engine can simulate state forward from empty, but that reproduces a simulated history, not any specific historical decision — so it does not unblock a baseline.

### (d) Bars for the train window — PARTIALLY ARCHIVED, recomputable where covered

- The research cache holds raw OHLCV for the 133-symbol universe + SPY over the train window (the same raw bars the preview consumes, since `market_data_adjustment=raw`), so feature components are recomputable where covered. This is the only input class that is not missing — but it is not sufficient, because (a) and (b) are load-bearing.

### (e) Receipts

- Scheduled-preview receipts exist for 5 dates only (2026-12-01, 02, 03, 04, 07). No receipts were backfilled for Nov 17–30, 2026. They add no quotes or candidates.

### Verdict

**Coverage is NOT adequate.** The load-bearing quote/spread input is not archived anywhere and cannot be reconstructed: zero production decision-time spreads exist, the bar cache is OHLCV only, and **no decision logs exist for train-window dates at all**. The spread component of `decision_score` and the `downside_ok` quote checks (spread / age / gap) decide both the ranking and the 10.25 cutoff, so the selection cannot be reproduced on historical dates without substituting an assumed spread — which the task forbids.

## 3. Phase 3 — Baseline: STOPPED (gap)

**No baseline was run.** Per the task's condition, coverage is too thin, so Phase 3 stops here.

**The gap, precisely:** the missing input is the per-symbol, per-decision **quote at the 16:15 decision time** (bid, ask, feed timestamp, derived `quoted_spread_bps`), for every symbol that reaches the quote check. It is missing on **every** date: on the 2 regime-pass logs it was never recorded (they predate B19), and on the 13 regime-blocked logs it was never requested. For the train window specifically, the gap is total — no decision logs exist for train-window dates, and the IEX quotes that the preview would have consumed at 16:15 on those dates were never stored anywhere, so they cannot be reconstructed from any archive. Substituting a closing price (or an assumed spread) would fabricate the one input that decides the 10.25 cutoff, so it is not done.

## 4. Smallest input to start recording prospectively

**One per-symbol, per-decision quote record at the 16:15 decision time — bid, ask, feed timestamp, and the derived `quoted_spread_bps` — for every symbol that reaches the quote check, written into the decision log's `quote_snapshot` block.**

That block (B19) already exists and already records exactly these fields; what is missing is not the format but the **occurrence**: it only fires on regime-pass days, and there has not been one since it was built. The smallest action is to keep the B19 block as-is and, on the next regime-pass day, confirm the `quote_snapshot` is populated — plus record the decision log's candidate list (`decision_score` + components, already written) alongside it. No new field, no new store, no new job: the `quote_snapshot` + `candidates` + `skipped` already in the dry-run summary are jointly sufficient to reproduce a future day's selection.

For the train window itself, no prospective recording can recover the missing quotes — that window stays unreproducible for this rule.

## 5. Recommended action

**Confirm, on the next regime-pass day, that the decision log's `quote_snapshot` block is populated with per-symbol bid/ask/feed-timestamp/`quoted_spread_bps` for every symbol reaching the quote check, and that the candidate list is recorded alongside it — then re-run this replay's coverage audit against that day to establish the first reproducible preview-selection date. Do not start recording anything new, and do not change the B19 block, without the user's go-ahead.**

---

*Method note: Phase 1 used synthetic inputs only; Phase 3 was not run (coverage too thin); no reserved data was read; no broker calls were made; no orders were placed; no strategy or gate changes were made; no tuning was performed. The January gate remains sealed.*
