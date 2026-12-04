# Attribution of the composite replay + feasibility of testing a setup-expiry rule

**Status:** ANALYSIS ONLY — a report, not a build. No rule was encoded, no
variant was run, nothing was retrained. The January window, the frozen
holdout (Aug 18–Nov 13, 2026), the fresh-validation criteria, and the
Feb–Mar 2027 challenger window were not touched. Simulation only.

**Label: fixed-universe replays.** Every result below uses the 133 issuers
in the hardcoded 2026 seed list (`config.DEFAULT_SEED_SYMBOLS`).
Historical membership was NOT verified as of each date. Price coverage is
complete (all 133 have bars from 2023-01-03), but selection is
survivorship-biased: names that were delisted before 2026 are absent, and
names that were not in the index at the time are present throughout. This
limitation applies to the whole attribution and to any future variant test
on this data.

## Summary

**Part 1 — attribution.** The composite (arm A) earned **+10.18% at zero
cost** over the 262-session evaluation window (2025-08-01..2026-08-17),
while the equal-weight 133-stock universe earned **+26.25%** and SPY
buy-and-hold **+24.28%**. The shortfall is almost entirely **stock
selection**, and within selection it is almost entirely one artifact:
on the 73 regime-blocked days the signal is zeroed, and the engine's
all-zero fallback fills the portfolio with the first five alphabetical
symbols (AAPL, ABBV, ABT, ADBE, AEP). Those 73 days lost **−12.1 log
points** while the average stock gained **+7.3 log points** on the same
days. On the 188 days the ranker actually picked stocks, it **beat**
the average stock by **+5.8 log points**. The regime gate contributes
**zero** as market timing — not because its timing was neutral, but
because it never takes the portfolio to cash: the portfolio was invested
on 261 of 262 days. Costs then dominate: at the modeled 10bps per leg
the return falls to **−11.72%** (a −21.9pp drag); at 20bps per leg it
falls to **−29.28%**. Turnover is high (559 entries, average holding
2.33 days), and the return is concentrated in one name (AMAT, +11.7pp
of gross) and one quarter (Q4 2025, +8.4 of the +10.2 total).

**Part 2 — feasibility.** A setup-expiry rule **can** be fairly tested
against the existing entry policy on identical signals **if the rule is
defined on daily closes alone** (e.g. entry price vs signal close, or
sessions elapsed since the signal) — but only after a framework change,
because the backtest currently records no opportunity ledger: skipped
entries are invisible, so missed winners cannot be counted. A rule that
depends on **intraday order** (which level was touched first inside a
day) or on **fill behaviour** (a limit not filling) **cannot** be tested
with current data: there is no intraday, minute-bar, quote-history, or
trade-tape data in the repo — daily OHLCV only — and daily highs and
lows cannot establish which of two levels was touched first. The
necessary data is minute-level bars (or timestamped quote/trade
history) for the 133 symbols over the test window; it is not currently
stored, and whether the existing data source covers it is unverified.

---

# Part 1 — Attribution of the composite replay (arm A)

## 1.1 What was re-measured, and how exactly it was verified

The baseline is arm A of `exp-adaptive-ranker-v1`: the v2 composite
signal panel (`build_v2_signal` — strong_up only, trend-quality ≥ 4.0,
regime mask applied at the panel stage), scored by `backtest.run_backtest`
with `max_positions=5, rebalance_every=1, min_hold_days=1, long-only,
$1,000`, over the evaluation window 2025-08-01..2026-08-17 (262 sessions).
The saved aggregates are in
`experiments/results/exp-adaptive-ranker-v1.json`.

The daily series (returns, equity, weights, turnover) are **not** in the
saved JSON — only aggregates. They were extracted by re-running the
saved baseline with the identical design, settings, and window (the same
functions: `adaptive_ranker.load_raw`, `adaptive_ranker.build_panels`,
`backtest.run_backtest`; B/C fitting skipped, nothing written to
`experiments/results/`, output to `/tmp` only). This re-run is a
re-measurement of the saved baseline, not a variant.

**Reproduction check — EXACT.** Every saved aggregate was reproduced
before the series were used:

| | Saved | Re-measured | |
|---|---|---|---|
| A @0bps total return | +10.18% | +10.18% | exact |
| A @10bps total return | −11.72% | −11.72% | exact |
| A @20bps total return | −29.28% | −29.28% | exact |
| A Sharpe @0bps / @10bps / @20bps | +0.523 / −0.606 / −1.518 | identical | exact |
| A max drawdown @0bps / @10bps / @20bps | −11.79% / −14.00% / −29.28% | identical | exact |
| A hit rate @0bps | 0.5267 | 0.5267 | exact |
| A avg daily turnover (all costs) | 0.8458 | 0.8458 | exact |
| A trades (entries) | 559 | 559 | exact |
| n_days | 262 | 262 | exact |
| Regime-allowed dates | 189 | 189 | exact |
| SPY buy-and-hold (no cost) | +24.28% | +24.28% | exact |
| Equal-weight universe (no cost) | +26.25% | +26.25% | exact |

(All figures rounded as saved: returns to 4 decimals, Sharpe to 3,
turnover to 4. The re-measurement matched every rounded value.)

## 1.2 Correction: the regime gate does not take the portfolio to cash

The prior summary described the evaluation window as "189 of 262
(72.1% invested, 73 flat)". **That is wrong for the A arm.** Measured
from the held-weights series:

- **Invested days: 261 of 262. Flat days: 1.**
- The single flat day is **2025-08-01**, the first evaluation day —
  flat because of the 1-bar lag (no prior signal exists yet), not
  because of the regime gate.
- **On all 73 regime-blocked days the portfolio held positions.**

Why: the regime mask is applied at the signal-panel stage
(`build_v2_signal`: `panel.where(regime, 0.0)`), so on a blocked day
the signal row is all zeros. `signal_to_weights` does not treat an
all-zero row as "no signal": `row.dropna()` is non-empty (zeros are
not NaN), so `nlargest(5)` takes the first five symbols in column
order — the first five alphabetical names — at 20% each. This is the
documented zero-signal fallback (41 of 370 entries in the v2 train
run; all all-zero sessions are regime-blocked days). The 1-bar lag
(`_lag_weights`) then carries those names into the next day's holdings.

Verified directly from the weights:

| Day | Regime | Held (20% each) | Why |
|---|---|---|---|
| 2025-08-01 | allowed | *(none — flat)* | first day, no prior signal |
| 2025-11-17 | **blocked** | CVX, D, MPC, MU, NUE | prior day's real top 5 (1-bar lag) |
| 2025-11-18 | **blocked** | AAPL, ABBV, ABT, ADBE, AEP | prior day's signal was all-zero |
| 2026-03-16 | **blocked** | AAPL, ABBV, ABT, ADBE, AEP | mid-stretch, signal all-zero |
| 2025-09-02 | allowed | AMZN, AVGO, BA, COF, CSCO | genuine top 5 |

On 63 of the 73 blocked days the held portfolio is exactly the
alphabetical five; on the other 10 (the first blocked day of each of
the 10 blocked stretches) it holds the prior allowed day's real top 5,
via the lag. Zero mismatches: every blocked day's holdings are either
the alphabetical five or the prior day's top 5.

The longest blocked stretch is **48 sessions, 2026-02-27..2026-05-06** —
nearly ten weeks holding the alphabetical five continuously (same
names, no turnover between them). The other stretches are 6, 6, 5, 2,
2, 1, 1, 1, 1 sessions.

**Consequence for the attribution:** there is no "time invested"
effect to measure in the usual sense. The gate's contribution shows up
entirely inside **stock selection** (it swaps real picks for
alphabetical picks), not as market timing. Any reading of the A arm
that treats the 73 blocked days as "sat out" is wrong.

## 1.3 Decomposition — where performance was gained or lost

The decomposition is done in **log space**, where it is exact and
additive: log(total) = sum of daily log returns. The table gives the
compounded (pp) figure alongside, for readability.

| Component | Value (log) | Value (compounded) | Exact or approximate | Why |
|---|---|---|---|---|
| **Market** — equal-weight 133-stock universe, all 262 days, no cost | +0.2331 | **+26.25%** | **Exact** | Recomputed from the same price panel; matches the saved baseline to 4 decimals. |
| **Market** — SPY buy-and-hold, no cost | — | **+24.28%** | **Exact** | Same; matches saved. |
| **A total, 0bps** | +0.0969 | **+10.18%** | **Exact** | Reproduction matched the saved total exactly. |
| **Selection** — A minus EW, on invested days only | **−0.1362** | ≈ −12.7pp vs EW | Exact decomposition; approximate as a "pure selection" measure | The log-space split sums exactly to the total. As a *pure* selection measure it is approximate: EW is equal-weighted across 133 names while A holds 5 names at 20% each, so concentration differs; and the day-matching attributes the 1-bar lag to the selection day, not the signal day. |
| — of which, on alphabetical-held days (73) | **−0.1940** | A −12.1 log pts; EW +7.3 log pts on the same days | **Exact** | Directly measured: the 73 days are identified from the signal panel (all-zero) and the lagged weights; both series are the re-measured daily returns. |
| — of which, on real-pick days (188) | **+0.0579** | A +21.8 log pts; EW +16.0 log pts on the same days | **Exact** | Same measurement, on the complementary day set. |
| **Timing** — EW on invested days minus EW on all days | **−0.0000** | **0.00pp** | **Exact** | There is only 1 flat day (2025-08-01) and its EW return is 0 by construction (first bar, no prior close). The gate never takes the portfolio flat, so there is no timing effect to measure. |
| **Turnover** — total L1 weight change | 221.60 | avg daily **0.8458**; 559 entries; avg holding **2.33 days**; turnover on 194 of 262 days | **Exact** | Read directly off the weights series, which reproduces the saved turnover (0.8458) and trade count (559) exactly. Turnover is identical at 0/10/20bps: costs do not feed back into weights in this engine. |
| **Costs @10bps per leg** — total cost paid; drag on total return | cost paid 0.2216 (22.16% of initial equity); drag **−21.90pp** (+10.18% → −11.72%) | | Exact *within the model*; approximate as a real-world cost | The cost is a deterministic function of the measured turnover series and `cost_bps` (charged on every weight change). But `cost_bps` is a modeling assumption, not a measured spread: the real cost of trading these names would differ, and the model has no slippage, no partial fills, and no market-impact term. |
| **Costs @20bps per leg** — total cost paid; drag | cost paid 0.4432 (44.32%); drag **−39.46pp** (+10.18% → −29.28%) | | Same as above | Same. Note the drag is *less* than the cost paid at 20bps (−39.46 vs 44.32) because the cost is a sum of daily fractions of a shrinking equity base while the drag is the difference of two compounded totals — compounding, not an error. |
| **Cost per round trip** | 20bps of traded notional (10 in + 10 out); for one 20% position = **4bps of portfolio value**; avg cost per entry @10bps = 4.0bps of portfolio value | | **Exact** (model arithmetic) | Follows directly from the per-leg convention (`backtest.py`: cost charged on every weight change). A round trip on a 20% position pays 0.20 × 10bps on entry and 0.20 × 10bps on exit. |

**Check (log space, exact):** market +0.2331 + selection −0.1362 +
timing −0.0000 = **+0.0969** = A total. The decomposition closes.

### Reading the decomposition

- **Selection is the whole shortfall, and the alphabetical artifact is
  the whole selection shortfall.** A trails EW by 13.6 log points.
  On the 73 alphabetical-held days it trails EW by 19.4 log points
  (A −12.1, EW +7.3 on the same days). On the 188 real-pick days it
  *beats* EW by 5.8 log points (A +21.8, EW +16.0). The ranker's
  genuine picks were good; the fallback picks were bad enough to erase
  that edge and more.
- **Arithmetic illustration (not a tested design):** removing only the
  alphabetical days' returns — changing nothing else — would leave
  +0.2178 log (≈ +24.3% compounded), close to EW's +26.25%. This is
  arithmetic, not a variant: a real flat-on-blocked-days rule would
  also change turnover, costs, and the entry days that follow, so this
  number measures the artifact's size, not the return of an
  alternative design.
- **Timing is zero because the gate does not gate.** The 48-session
  blocked stretch (Feb 27–May 6, 2026) was spent holding AAPL, ABBV,
  ABT, ADBE, AEP — not in cash. Whether the gate *would* have helped
  as timing cannot be read from this replay, because the portfolio was
  never actually out of the market on blocked days.
- **Costs are the largest single drag.** At 10bps per leg the cost
  (22.16% of initial equity, paid out over 262 days) exceeds the
  entire gross return (+10.18%), turning it to −11.72%. At 20bps per
  leg the drag (−39.46pp) is nearly four times the gross return. The
  engine charges `cost_bps` on *every* weight change, so a daily
  rebalance with 2.33-day average holds pays the spread constantly.
  Turnover on alphabetical days is only 17.60 of the 221.60 total
  (7.9%) — the churn is mostly the daily rebalance of real picks
  (204.00), not the fallback.
- **Concentration (names).** 82 of 133 names were ever held; 42 ended
  positive, 40 negative. The top contributors (sum of daily gross
  contributions, 0bps): AMAT **+0.1173** (alone larger than the total
  gross +0.1150), AMD +0.0719, CB +0.0380, AAPL +0.0331, CAT +0.0295,
  F +0.0279. The largest drags: ABT −0.0818, ABBV −0.0678, BA −0.0472.
  The top 5 names account for **252%** of the gross return and the top
  10 for **337%** — the return is carried by a few winners while the
  long tail of losers offsets most of it. Note ABT and ABBV are both
  alphabetical names: their drag (−0.1496 combined) is mostly the
  fallback, not the ranker. (Per-name contributions are exact as
  accounting — weights × forward returns, summed — but approximate as
  *skill* attribution, because a name's return includes the market
  move on the days it was held.)
- **Concentration (time).** A @0bps by quarter: Q3 2025 (partial)
  −1.91%, Q4 2025 **+8.44%**, Q1 2026 +3.34%, Q2 2026 +0.90%, Q3 2026
  (partial) −0.67%. EW by quarter: +5.67%, +1.22%, +2.59%, +9.41%,
  +5.17%. **Q4 2025 supplied +8.44 of the +10.18 total** — four-fifths
  of the whole window's return came in one quarter, while A missed
  most of the Q2 2026 rally (EW +9.41%, A +0.90%). Best day
  2026-06-24 +5.18%; worst day 2025-09-23 −3.32%. Hit rate 0.5267
  (138 of 262 days positive) vs EW 0.5878 (154 of 262).
- **Reference: the 658-day development window.** Construction (a)
  (same execution — rebalance 1 / min-hold 1) over 2024-01-02..2026-08-17
  gives v2 @0bps **+22.04%**, @10bps **−24.68%**, @20bps **−53.54%**,
  1,202 trades (`exp-technical-v3-train.json`, saved — not re-measured
  here). The 262-day evaluation window (+10.18% @0bps) is a weaker
  sub-period than the full window; the attribution above is for the
  evaluation window only, and the same alphabetical-fallback mechanism
  operates in both.

## 1.4 What the attribution does and does not establish

- It establishes, from the measured daily series, that the A arm's
  shortfall vs the universe is a **selection** shortfall, that the
  selection shortfall is dominated by the **alphabetical fallback** on
  regime-blocked days, that the ranker's genuine picks beat the average
  stock, and that **modeled costs exceed the gross return** at 10bps
  per leg.
- It does **not** establish that the regime gate is useless as timing
  (the replay never tests a flat portfolio), nor that a flat-on-blocked
  rule would earn the +24.3% arithmetic illustration (that would be a
  different design, untested), nor that the ranker's genuine-pick edge
  (+5.8 log points on 188 days) is real rather than a
  fixed-universe/regime artifact. All of it is a fixed-universe replay
  (see the label at the top).

---

# Part 2 — Feasibility: can historical data fairly test one setup-expiry rule?

The hypothesis (not yet encoded — an annotated example and a skipped
example are to come from the colleague): a stock can still score well
while the available entry price or elapsed time makes the original
setup unattractive. The rule would sit **between the signal and the
entry** — it skips an entry the signal would otherwise take.

## 2.1 The existing entry policy, as it stands

**Backtest (`backtest.py`).** The signal is computed at the close of
day *t*. `_lag_weights` shifts the target weights forward one bar, so
the position decided at *t* is held during [*t*+1, *t*+2) and earns the
return from *t*+1 to *t*+2. The entry price is therefore **the close of
day *t*+1** — one bar after the signal. Fills are **assumed**: every
top-5 name is entered at that close, in full, with no limit price, no
fill probability, no partial fills, and no slippage beyond the modeled
per-leg cost. There is no order object, no working order, and no record
of an entry that did not happen.

**Live loop.** The regular-session entry is a market-vs-limit hybrid
(`broker_alpaca.py: decide_order_type`):

- Strong signal (`strong_up` for buys) + tight spread (≤ 0.5%) →
  **market** order ("don't miss the move").
- Wide spread (> 0.5%) → **limit at the passive side** (bid for buys).
- Mild/uncertain signal → **limit at the passive side**, accepting it
  may not fill.
- Missing or invalid quote → **skip** (fail closed).

The Guardian then applies a **5% price-sanity cap** (strict `>`) to the
limit price (`guardian.py`: `max_price_deviation_pct = 0.05`). The
after-hours loop uses its own limit (`min(ask, mid × (1 +
limit_offset_pct))`, floored at the bid). The **0.98× midpoint** rule
(limit = 0.98 × the fresh IEX midpoint, DAY limit) is the **one-shot
execution test's** rule (`scripts/run_one_shot_execution_test.py`), not
the live strategy's rule — it was the test's pricing, and the live
strategy does not use it.

So the backtest and the live loop already differ on entry: the backtest
always fills at the next close; the live loop sometimes uses a passive
limit that may not fill, and sometimes goes to market. A setup-expiry
rule would sit between signal and entry in **both** — in the backtest
it would skip (zero) the entry, in the live loop it would skip
submitting (or cancel) the order. For the test to be fair, the two
skips must be the same rule applied to the same information (no
lookahead in either).

## 2.2 The opportunity set — unfilled orders and missed winners

**The backtest assumes the top 5 are filled.** It does not model
unfilled orders at all. There is no fill probability, no limit-price
interaction, and no record of an entry that was considered but not
taken. `signal_to_weights` returns only weights; nothing it drops is
remembered.

**A setup-expiry rule that skips an entry creates missed winners —
and the current framework does not count them.** If the rule skips a
name that then rises, the backtest simply never holds it; there is no
row, no return, and no counterfactual for that skipped entry. The
comparison would then be biased in the rule's favour: the rule's
portfolio avoids the losers it skips, but the winners it skips are
never charged against it. The existing v3 positive-only filter is the
precedent: it *does* skip (248 flat days of 658 in the train run) —
but it also records nothing about what the skipped names did, so its
+1.53pp @10bps (registered execution) is a portfolio comparison, not
an opportunity-level comparison.

**What would have to change (framework, before any variant):**

1. **An opportunity ledger.** Every (date, symbol) the signal selects
   for the top 5 is recorded as an opportunity, with the entry
   decision (entered / skipped) and the reason (regime, positive-only,
   min-hold, rebalance cadence, or the expiry rule). This is a new
   record the engine does not currently produce.
2. **Subsequent returns for every opportunity, entered or not.** Each
   opportunity is scored over its intended holding window (e.g. the
   20-session forward return from the entry date) regardless of
   whether it was entered. Skipped opportunities with positive
   subsequent returns are **missed winners**; skipped ones with
   negative subsequent returns are **avoided losers**. Both must be
   reported, not just the net portfolio return.
3. **The comparison on identical signals.** Both arms (existing entry
   policy vs expiry rule) run on the same signal panel, the same
   dates, and the same top-5 selections, differing only in the entry
   decision. The ledger is what makes that comparison auditable.

Note the live loop already has half of (1): the execution journal
(`execution_journal.py`) records skipped symbols and their skip
reasons from the live decision summary. But it does not track what the
skipped symbols subsequently did, and the backtest has no equivalent
at all. The ledger is a research-framework addition, not a live-loop
change.

## 2.3 Intraday sequencing — what daily data can and cannot establish

**Data inventory (verified by searching the repo).** All price data is
**daily OHLCV only**:

- `.cache/backtest_data/`: 134 CSVs (133 symbols + SPY), columns
  `timestamp, open, high, low, close, volume`, one row per trading
  day from 2023-01-03 (timestamp 05:00 UTC = midnight ET). 971 rows
  per file.
- Every bar fetch in the repo uses `TimeFrame.Day` / `"1Day"`
  (`universe.py`, `fetch_pilot_prices.py`). No other interval is
  fetched or stored.
- `.cache/` holds only `backtest_data`, `backtest_data_split`, and
  `pit_financials` — no quote history, no trade tape, no minute bars.
- The grep hits for "minute" / "intraday" are false positives: a
  "30-minute-old feed timestamp" (a freshness concept), a
  "max_orders_per_minute" rate guard, a "call on a timer (e.g. every
  minute)" liveness check, and the word "minutes" inside earnings-call
  transcripts. None is intraday market data.

**The finding: daily highs and lows cannot establish intraday order.**
If a setup-expiry rule depends on which of two levels was touched
first *within* a day — e.g. "enter if the price reaches the entry
level, unless it first touches the invalidation level" — and both
levels lie inside that day's [low, high], the daily bar cannot say
which happened first. The high and the low are unordered within the
day; the bar records that both were reached (or that one was), not the
sequence. Any test that assigns an entry or an invalidation from a
daily bar alone, when both levels were in range that day, is
**assuming** an order it cannot observe. The same applies to fill
behaviour: whether a limit order would have filled, and at what price,
depends on the intraday quote path, which daily bars do not contain.

**Necessary data.** To test an intraday-order-dependent rule fairly,
you need, for the 133 symbols over the test window, either **minute-
level bars** (OHLCV at 1- or 5-minute resolution) or **timestamped
quote/trade history** (NBBO quotes or trades with timestamps, so the
first-touch order of two levels can be established). Neither is
currently stored. The repo's only market-data source is Alpaca (daily
bars via `TimeFrame.Day`); whether the current Alpaca plan covers
historical minute bars for these symbols is **unverified** and would
need to be checked before assuming the data is obtainable. No other
intraday source is wired up.

**What daily closes CAN test.** A rule defined purely on daily closes
is testable with current data, because both the signal and the expiry
condition are observable at the close:

- *Entry-price form (close-based):* "skip if the entry close (day
  *t*+1) is more than X% above the signal close (day *t*)" — both
  closes are in the data; the backtest's entry price is that close.
- *Elapsed-time form:* "skip if N sessions have passed since the
  signal date" — session counts are observable; the backtest's 1-bar
  lag already measures time in sessions.

**What daily closes CANNOT test:**

- *Intraday-order form:* "skip if the invalidation level was touched
  before the entry level within the entry day" — needs the intraday
  sequence (see above).
- *Fill form:* "skip if the limit order did not fill within N minutes
  / hours" — the backtest has no fill model and no intraday quotes;
  the live loop's passive limits may not fill, but that behaviour is
  not in the data.
- *Live-limit-price form:* "skip if the available entry price (the
  live 0.98× midpoint, or the passive bid) is too far from the setup
  level" — the live limit depends on the intraday quote at decision
  time, which daily closes do not contain. (The backtest's entry price
  is the close, not the live limit.)

## 2.4 Verdict

| Question | Verdict | What it needs |
|---|---|---|
| Can we fairly test **one close-based expiry rule** (entry close vs signal close, or sessions elapsed) against the existing entry policy on identical signals? | **Yes, after one framework change** | The **opportunity ledger** (§2.2): record every top-5 selection with its entry decision and reason, and score every opportunity's subsequent return whether entered or not. Without it, skipped entries are invisible and missed winners are never counted — the comparison would be biased in the rule's favour. No new price data is needed for this form. |
| Can we fairly test an **intraday-order** expiry rule (which level was touched first inside the day)? | **No, with current data** | **Minute-level bars or timestamped quote/trade history** for the 133 symbols over the test window. Daily highs/lows cannot establish order within a day. Whether the existing source (Alpaca) covers historical minute bars is unverified — check before assuming it is obtainable. |
| Can we fairly test a **fill-dependent** expiry rule (limit not filling in time)? | **No, with current data or framework** | Both the **intraday data** above *and* a **fill model** in the backtest (the engine currently assumes every entry fills at the next close). The live loop's passive limits may not fill, but that behaviour is not modeled anywhere. |
| Can we fairly test a **live-limit-price** expiry rule (available entry price vs setup level)? | **No, with current data** | The **intraday quote at decision time** (the live limit is set from the fresh IEX quote, not the close). Daily closes contain neither the quote nor the path. |
| Is the **existing entry policy** itself fairly represented by the backtest? | **Only partially** | The backtest assumes always-filled at the next close. The live loop sometimes uses passive limits (may not fill) and sometimes market orders. That gap already exists, independent of any expiry rule, and it means backtest returns overstate the fill certainty of the live policy. Any expiry-rule test inherits this gap unless the fill model is added. |
| Does the **fixed-universe** limitation affect the expiry test? | **Yes** | Same as all results on this data: the 133 are the 2026 seed list, membership unverified per date, survivorship-biased. An expiry rule tested here is a fixed-universe replay; its result does not automatically generalise to the live universe. |

**Bottom line for the decision.** Bring the colleague's annotated
example and skipped example first (as planned — do not encode the
rule before they arrive). When they arrive, the first question is
which form the rule takes: if it is stated on **daily closes** (entry
close vs signal close, or sessions elapsed), it can be tested fairly
once the opportunity ledger is built. If it is stated on **intraday
order or fill behaviour**, it cannot be tested until minute-level bars
(or quote/trade history) are obtained — and the ledger is still
needed. Either way, do not run a variant before the ledger exists:
without it, a skip rule's missed winners are invisible and the
comparison is biased.

---

# Appendix

## A. Method — how the attribution was produced

1. Re-ran the saved arm-A baseline with identical design, settings,
   and window (`adaptive_ranker.load_raw` → `adaptive_ranker.build_panels`
   → `backtest.run_backtest`, `BacktestConfig(cost_bps, long_only=True,
   max_positions=5, rebalance_every=1, min_hold_days=1)`), writing
   output to `/tmp` only. Verified the reproduction against the saved
   aggregates in `experiments/results/exp-adaptive-ranker-v1.json`
   (§1.1) — exact on every figure — before using the series.
2. Extracted `daily_returns`, `equity_curve`, `weights`, `turnover`
   (0/10/20bps), plus the signal panel, regime mask, and price panel,
   all for 2025-08-01..2026-08-17.
3. Decomposition in log space: market = EW log return over all days;
   selection = A log minus EW log on invested days; timing = EW log on
   invested days minus EW log on all days. Split selection by whether
   the held weights reflected an all-zero signal day (alphabetical) or
   a genuine signal day. Turnover and costs read directly off the
   weights/turnover series. Per-name contributions = Σ (held weight ×
   next-bar forward return) per symbol.
4. Data inventory (§2.3) by searching the repo for intraday/minute/
   tick/tape/quote-history references and inspecting `.cache/` and the
   bar loaders' timeframes. Entry-policy description from
   `backtest.py` (`_lag_weights`, `signal_to_weights`, `run_backtest`),
   `broker_alpaca.py: decide_order_type`, `guardian.py`, and
   `scripts/run_one_shot_execution_test.py` (agentic-p0 branch,
   `~/workspace/stock-thesis`).

## B. Files

- This report: `experiments/attribution-composite-replay-v1.md`
  (research branch, uncommitted).
- Saved baseline: `experiments/results/exp-adaptive-ranker-v1.json`;
  coverage: `experiments/results/exp-adaptive-ranker-v1-coverage.json`;
  design: `experiments/exp-adaptive-ranker-v1-design.md`.
- Train reference: `experiments/results/exp-technical-v3-train.json`
  (construction (a): v2 @0bps +22.04%, @10bps −24.68%, @20bps −53.54%,
  1,202 trades, 658 days).
- Reproduction script (scratch, not committed): `/tmp/reproduce_arm_a.py`;
  attribution scripts (scratch, not committed): `/tmp/attribute_arm_a.py`,
  `/tmp/attribute_arm_a2.py`. Re-measured series (scratch):
  `/tmp/arm_a_repro/` (daily returns, equity, weights, turnover,
  signal, regime, prices).

## C. Limitations of this analysis

- The re-measurement reproduces the saved aggregates exactly, but it
  re-runs the same code on the same cached data — it cannot detect an
  error that is baked into both the original run and the re-run (e.g.
  a bug in `signal_to_weights` or in the panel construction). The
  alphabetical-fallback finding is a property of that shared code, and
  it is confirmed by direct inspection of the weights, not only by the
  reproduction.
- The log-space decomposition is exact arithmetically, but the labels
  "selection" and "timing" are interpretations: the EW benchmark is an
  equal-weight average, not a risk-matched benchmark, and the day
  attribution follows the 1-bar lag (a day's return is attributed to
  the signal that produced the weights held that day).
- The "if flat" arithmetic illustration (§1.3) is not a tested
  design.
- The feasibility verdict assumes the colleague's rule will be one
  rule, applied uniformly. A rule with discretionary or chart-pattern
  elements that cannot be stated as a function of observable prices
  and dates cannot be tested at all, in any form, until it is stated
  precisely.
- Nothing here touches the January window, the frozen holdout, the
  fresh-validation criteria, or the Feb–Mar 2027 challenger window.
