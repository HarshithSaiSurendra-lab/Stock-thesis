# Preview-selection archive check v1

**Lead — the three verdicts, one line each:**
- **(1) Candidate order and the cutoff tie: YES, reproduced.** Ordered candidates F 14.011, A 13.705, E 13.231, G 13.127, D 12.696, C 12.696, B 11.014 — identical to the logged answers, with the D/C tie holding (D 5th / C 6th, scores exactly equal).
- **(2) The already-open skip: YES, reproduced.** E skipped at sizing with reason "already open", derived from the preserved state file alone.
- **(3) Proposed quantities: NO, not reproducible from the preserved artifacts alone.** The quantities (F 2, A 3, G 3, D 3) match only under the unrecorded assumption that the broker held no positions in the selected symbols. The smallest missing input is the broker's positions at decision time.

Scope: user decisions already made — Phase 1 of preview-selection-replay-v1 is ACCEPTED as a pass on the two synthetic scenarios; the historical baseline is CLOSED as not measurable from the available archives (no spreads estimated, no returns reported); Friday's operating review, January's gate, and trading permissions are UNCHANGED. This check uses the existing synthetic pass-day fixture only; no reserved data (frozen holdout Aug 18–Nov 13, 2026; fresh window Nov 16–Dec 31, 2026) was read; no broker calls, no orders, no strategy/gate changes, no tuning, and no logging changes were made.

Driver: `experiments/preview-selection-archive-check-v1/run_archive_check.py`
Output: `experiments/preview-selection-archive-check-v1/preview-selection-archive-check-v1.json`
(driver reproduces from the research root with `.venv/bin/python`, deterministic, exit 0, `assertions_passed: true` — verified by two consecutive runs with identical verdicts)

## 1. Method — what the fresh replay was allowed to use

After the actual dry-run preview finished on the existing synthetic pass-day fixture (the replay-v1 scenario, 8 symbols A–H + SPY, regime passes, re-dated to the latest completed session 2026-12-07), a FRESH replay started from ONLY what a normal run actually preserves. The preview was not re-run for the replay, and the replay-v1 replay's intermediate state was not reused.

**Allowed inputs (all preserved artifacts):**
- **Bars** — the fixture's `bars.json`, standing in for the bar cache (`.cache/bars/`). The production default is `bar_cache_enabled=True`, so a normal production run preserves its bars there. (The preview in this check runs with `BAR_CACHE_ENABLED=0`, as in replay-v1, so its temp home writes no `.cache/bars/` of its own — verified in the inventory. The fixture `bars.json` is the preserved bar record for this check.)
- **Decision log, allowed fields only** — date, status, regime, `quote_snapshot`, universe version, budget, `data_freshness`. The driver extracts this subset explicitly; the full log is used only by the comparison step, outside the fresh replay.
- **strategy_state.json** — as the preview left it.
- **Production code and config defaults.**

**Explicitly NOT inputs:**
- The logged candidate list, skip reasons, and proposed orders — these are the EXPECTED ANSWERS, checked against, never read as inputs.
- The fixture's `quotes.json` (the live quote feed — in production the live IEX quotes are not preserved; only the decision log's `quote_snapshot` is).
- The fixture's `broker_config.json` paper_equity (the live broker account — the only preserved record of it is the decision log's `budget.account_equity`, which IS used).
- The broker's positions and open orders at decision time — no `broker_state.json` is written by a dry run, and no decision-log block records the broker's positions as raw data.
- The replay-v1 replay's intermediate state.

**Archive inventory (what the preview's temp home actually contained after the run):** one decision log (`2026-12-08_dry_run_...json`), one universe snapshot, `alerts.log`, `execution_journal.db`, `guardian_state.json`, `memory.db` (0 decisions, 0 tax lots), `strategy_state.json`. **No** `broker_state.json`, **no** `.cache/bars/` directory, **no** receipts directory (a direct `main.py` run writes none; `run_daily.py` writes them — a receipt carries only status/date/decision-log-name/universe version, no selection inputs, so its absence does not affect the three verdicts).

**The state file is the at-decision-time state.** The dry-run branch returns without `state.save()`, so the preserved `strategy_state.json` is unchanged by the run — verified: identical SHA-256 before and after the preview. That is what makes verdict (2) possible, and it holds for a dry-run preview (the daily preview). Caveat: a live run saves state AFTER the run, so its file would be the post-run state, not the decision-time state.

## 2. Verdict (1) — Candidate order and the cutoff tie: YES

**Produced (fresh replay, archive only):** F 14.011, A 13.705, E 13.231, G 13.127, D 12.696, C 12.696, B 11.014.
**Expected (preview's decision log):** identical, to three decimals, in the same order.

- **The tie holds:** D and C both 12.696, D 5th / C 6th, straddling the cutoff — exactly as logged.
- **The screened order reproduces:** F, A, G, B, H, E, D, C, derived from the bar cache (20-day mean dollar volume) + the seed order from config. The C/D tiebreak comes from the screened order (identical dollar volumes → seed order, D before C).
- **The regime precondition was verified independently from the bar cache:** all six SPY checks true (above SMA-50/200, SMA-20 above SMA-50, positive momentum, drawdown and volatility within caps), frame fresh, observed latest bar matching the log's regime details.
- **The spread component is recovered from the archive.** The decision log's `quote_snapshot` is populated (status `ok`, 7 symbols: A–G) with per-symbol bid/ask/quote-timestamp/`quoted_spread_bps`. The fresh replay reconstructs each quote from the snapshot (bid/ask/spread/timestamp) and passes it through the real `_quote_with_spread_pct` — it never reads the live feed. The spread component is 0.8 for every candidate (uniform 10 bps).
- **Robustness:** with the spread component removed, the ORDER is unchanged (F, A, E, G, D, C, B) and the D/C tie still holds — the ordering is robust to the spread component in this fixture, because it is uniform. But the 10.25 cutoff is NOT robust to it: B (11.014 − 0.8 = 10.214) falls below the cutoff. So the spread matters for which symbols qualify, not for their order here.
- **One caveat, recorded not hidden:** H has no snapshot entry (it was rejected on momentum before the selection loop's quote step), so the fresh replay cannot verify H's screen spread check from the archive. It relies on the screen's fail-open rule for a missing quote (spread unknown → passes), exactly as `_screen_symbol` does. The outcome is the same (H survives the screen), and H is not a candidate, so the candidate order is unaffected — but strictly, H's screen spread check is assumed via fail-open, not verified.

## 3. Verdict (2) — The already-open skip: YES

**Produced (fresh replay):** E skipped at sizing, reason "already open".
**Expected (preview's decision log):** identical.

- The preserved `strategy_state.json` has E in `open_entries` (qty 7, entry_price 68.0, `opened_at` on Day 0, the session before the trace day), with `submitted_today` empty. The sizing loop's `if symbol in state.open_entries` check therefore fires from the preserved state alone.
- The distinction the task asked for: the preserved file is the **at-decision-time** state, not the after-run state, because a dry run never calls `state.save()`. That is why (2) reproduces. For a live run this would not hold — its file would be the post-run state — but the daily preview is a dry run, so this is the relevant case.

## 4. Verdict (3) — Proposed quantities: NO

**Produced (fresh replay, under the assumption):** F buy 2, A buy 3, G buy 3, D buy 3.
**Expected (preview's decision log):** identical.

The numbers match — but only because the fresh replay **assumed the broker held no positions in the selected symbols (F, A, G, D)**. That assumption is NOT in the archive, so the quantities are NOT derivable from the preserved artifacts alone. Verdict: NO.

**Sizing inputs used, and where each came from:**
- `account_equity` 100,000.0 — decision log `budget.account_equity` (the raw equity input; the only preserved record of the broker's equity at decision time).
- `sizing_equity` 2,500.0 — `min(strategy_capital=2500, account_equity)`.
- `existing_notional` 0.0 — decision log `budget.existing_notional` (**derived** intermediate, not raw).
- `open_buy_reservations` 0.0 — decision log `budget.open_buy_reservations` (**derived** intermediate, not raw).
- `max_deployed` 2,500.0 — equity × `max_deployed_pct` (config 1.00); matches the log's `budget.max_deployed`.
- `remaining_budget` 2,500.0 — max_deployed − existing_notional; matches the log's `budget.remaining_budget`.
- `eligible_new_count` 4 — selected symbols not in `open_entries` (state file) and not in paper positions (**assumed empty**).
- `target_notional` 625.0 — remaining_budget / eligible_new_count.
- `max_position_pct` 0.5 — config default.
- `last_price` / `vol_scale` — the snapshot quote's ask and the bar cache's `rvol_20`, per symbol.
- `paper_positions` — **ASSUMED EMPTY. No preserved record.** No `broker_state.json` is written by a dry run, and no decision-log block records the broker's positions as raw data.

**Why the assumption is load-bearing:** a broker position in a selected symbol would skip it at sizing ("untracked existing broker position") and change `eligible_new_count`, hence `target_notional` and every quantity. The budget block's `existing_notional` covers only strategy symbols (`open_entries`), so it says nothing about F/A/G/D as broker positions. This is not hypothetical: in production the paper account holds 1 share of F from the Dec 2 execution test — if a future regime-pass day's preview selected F, the actual preview would skip it, but a replay from the archive (without broker positions) would propose an order for it.

**What IS covered:** open buy orders are already recorded — the budget block's `open_buy_reservations` / `buy_reservations` carry them (both 0 / empty here). The gap is specifically the broker's positions.

## 5. Missing input and proposed recording location

**Smallest missing input:** the broker's positions at decision time — symbol, qty, and market notional — for every position held in the paper account at the 16:15 decision time.

**Proposed recording location:** the decision log's `budget` block — add a `broker_positions` list (symbol, qty, market notional) alongside `existing_notional`, recorded at decision time before the sizing loop. No new file, store, or job: the block already carries the budget; this adds the raw positions behind it. (Open buy orders need no new recording — the budget block's `open_buy_reservations` / `buy_reservations` already carry them.)

No logging was changed by this check.

## 6. Recommended action

**Before the next regime-pass day, record the broker's positions at decision time (symbol, qty, market notional) in the decision log's `budget` block as a `broker_positions` list, alongside `existing_notional`. That is the one missing input that blocks reproducing the proposed quantities from the archive alone. Do not change any logging without the user's go-ahead.**

---

*Method note: synthetic fixture only (the replay-v1 pass-day fixture, trace day 2026-12-07); no reserved data was read; no broker calls were made; no orders were placed; no strategy or gate changes were made; no tuning was performed; no logging was changed. The January gate remains sealed.*
