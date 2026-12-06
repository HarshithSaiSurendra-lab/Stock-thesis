# Ownership spec v1 — when a position enters, when it exits, and how it is valued between those events

Date: 2026-12-06. Branch: `research-historical` (worktree `~/workspace/stock-thesis-research`). Simulation only; no orders, no live trading. This spec extends the Dec 4, 2026 backtest-engine correction (`experiments/backtest-engine-correction-v1.md`, engine `backtest_v2.py`, `EXECUTION_VERSION = "v2"`). It does NOT change the January window, the frozen holdout, the fresh window, or the challenger window — none of those was read, rerun, or retuned. Nothing committed; nothing written to the Sheet, registry, or PROGRESS.md.

## Purpose

Distinguish an **accounting correction** from a **strategy change**.

- An **accounting correction** changes the *measured return of the same execution*: the same positions, entered and exited on the same days, are valued correctly. It changes no decision. Examples: valuing a split holder's equity correctly (the split is not a loss); crediting a dividend to the holder entitled to it.
- A **strategy change** changes *when a position enters or exits, or which positions are taken*. It changes the execution itself. Examples: deferring an exit because the stock is halted; changing the exit valuation from the prior close to the next open.

Every change in this spec is labelled with which one it is. A change labelled "strategy change" must be registered as such before it is used in any January or challenger comparison — it is not smuggled in as a measurement fix.

## The registered holding convention (what is already explicit)

These are taken from `backtest.py`, `backtest_v2.py`, and the Dec 4 report. Where the registered convention is *implicit* rather than explicit, that is flagged as an ambiguity below (see (f)).

- **Signal:** computed on data up to and including day t's close.
- **Entry:** a signal known at day t's close enters at day t+1's **OPEN**. The entry day credits only the intraday move `(close[t+1] - open[t+1]) / open[t+1]`. A re-entry (a symbol that exited and is selected again) is a NEW entry: the min-hold clock restarts, and the entry day credits intraday only.
- **Continuing days:** the return is the close-to-close return `(close[d] - close[d-1]) / close[d-1]`, which includes the overnight gap the holder earns because they held overnight.
- **Partial changes:** a weight increase on a continuing symbol is split — the portion already held earns close-to-close, the increment earns intraday only. A weight decrease is a sale and earns no return on the sold portion.
- **Min-hold clock:** starts on the first day a symbol is actually held at a positive weight AFTER capital scaling. A symbol scaled to 0 never enters and never starts a lock.
- **Costs:** per-leg on weight changes (`cost_bps` charged on every weight change). "@10bps" embeds ~20bps per round trip. Unchanged.
- **Capital:** long-only, gross leverage 1.0, $1,000 notional (the engine carries equity as a multiple starting at 1.0). Locked holdings are reserved first; new positions are funded only from available cash; cash and exposure are checked on every session.
- **Valuation between entry and exit:** marked to the CLOSE each day. Only open and close are used (no high/low); the open is used only for the entry-day intraday return.
- **Regime-blocked days:** the signal is zeroed by the regime mask, and `signal_to_weights` takes the first five alphabetical symbols (AAPL, ABBV, ABT, ADBE, AEP) at 20% each on those days. Unchanged by this spec (see the attribution report for why that matters).

## Scenario (a) — New buyer vs existing holder across the same overnight gap

**Fixture (hand-calculated, `test_ownership_v2.py`):** Mon close $100; Tue open $120 (overnight gap +20%); Tue close $132 (intraday +10% on the open, +32% close-to-close).

- **Existing holder** (held at Mon close, i.e. entered Mon open or earlier): Tue is a CONTINUING day. Return credited Tue = (132 - 100) / 100 = **+32%** (the overnight gap + the intraday move). Equity 1.32.
- **New buyer** (signal Mon close, enters Tue open at $120): Tue is the ENTRY day. Return credited Tue = (132 - 120) / 120 = **+10%** (intraday only). The +20% overnight gap belongs to the prior holder, not the new buyer. Equity 1.10.
- **Partial increase** (held 0.5 before the gap, adds 0.5 at the Tue open): Tue return = 0.5 x 0.32 + 0.5 x 0.10 = 0.16 + 0.05 = **+21%**. Equity 1.21. The old money earns the gap; the new money does not.
- **Entry:** holder enters Mon open (signal Fri close); buyer enters Tue open (signal Mon close). **Exit:** neither exits in the fixture. **Valuation between:** marked to the close each day; the gap is realised in the holder's equity on Tue (the day the gap appears in the close-to-close return), not before.

**Classification:** this is the v2 timing rule as registered Dec 4 (no change). The tests lock in the continuing-vs-new decomposition.

## Scenario (b) — A split that preserves equity

**Fixture (hand-calculated):** 2:1 split on Tue. Pre-split Mon close $100. Post-split Tue open $50, Tue close $50 (flat); in a second variant Tue close $55 (a +10% real move after the split).

- **Holder's equity across the split:** UNCHANGED. The price halves and the shares double. On split-adjusted prices the split is invisible: every daily return is 0 (flat variant, equity 1.00) or +10% (real-move variant, equity 1.10 — the adjusted series credits only the real move).
- **Entry:** holder enters Mon open (signal Fri close), before the split. **Exit:** none in the fixture. **Valuation between:** on adjusted prices, marked to the adjusted close each day; the split contributes exactly 0.
- **What the engine does on RAW prices (documented failure, pinned by a test):** the holder's Tue return is (50 - 100) / 100 = **-50%**, equity 0.50 (flat variant) or (55 - 100) / 100 = **-45%**, equity 0.55 (real-move variant: 0.50 x 1.10 = 0.55). The holder lost nothing. This is a DATA failure, not an engine-logic failure: the engine has no share count, only weights x prices, so a raw price series that halves without a share-count adjustment reads as a loss.

**Classification: ACCOUNTING CORRECTION (data contract).** The fix is the input contract — split-adjusted prices (Alpaca `Adjustment.ALL`, the same contract the pilot already uses) — not an engine change. There is no split-factor input to the engine, by design: a split factor would fix the returns but NOT the momentum/RSI features computed from the same prices, so adjusting the data upstream is the one place that fixes both. Rebuilding the research panels from adjusted bars is a separate, larger step; the impact report replays SAVED weights against adjusted prices (selection fixed, returns corrected) and flags the feature contamination separately.

## Scenario (c) — A dividend credited once to the entitled holder

**Fixture (hand-calculated):** $2 dividend on a $100 stock, ex-date Tue. Raw prices: Mon close $100; Tue open $98 (the price drops by the dividend at the open), Tue close $98 (flat session); Wed/Thu $98. Dividend input: Tue = $2.00 per share.

- **Entitled holder** (held at Mon close, still held Tue): Tue return = price return (98 - 100) / 100 = **-2%** PLUS dividend credit 1.0 x 2 / 100 = **+2%**, net **0.00%**. Wealth is unchanged ($98 stock + $2 cash = $100). Equity 1.00. The dividend is credited exactly once, on the ex-date (Wed/Thu returns are 0; `dividends_credited` = 0.02).
- **Buyer who enters ON the ex-date** (signal Mon close, enters Tue open at $98): Tue return = intraday (98 - 98) / 98 = **0%**, dividend credit **0** (bought ex-dividend). Equity 1.00, `dividends_credited` = 0.0.
- **Seller ON the ex-date** (held Mon only, exits Tue): Tue return = **0%**, dividend credit **0**. The exit is valued at the Mon close ($100, cum-dividend) — the seller already realised the dividend value in the sale price, so crediting the dividend as well would double-count (+2%, equity 1.02). Equity 1.00, `dividends_credited` = 0.0.
- **Partial increase on the ex-date** (held 0.5, adds 0.5 at the Tue open): dividend credit = 0.5 x 2 / 100 = **+0.01** (the old money only); price return = 0.5 x (-0.02) = -0.01; net Tue = 0.00. Equity 1.00, `dividends_credited` = 0.01.
- **Entry:** as in (a). **Exit:** as in the registered convention (valued at the close of the last held day). **Valuation between:** marked to the close; the dividend is a cash credit on the ex-date, not a price move.

**The dividend rule (the load-bearing choice):** the credit is applied to the CONTINUING portion only — `w_cont = min(weight today, weight yesterday)` — at the yield `div / close[day before ex-date]`. The continuing portion is exactly the part held both before and on the ex-date. This is the same decomposition as the price return (the continuing portion earns close-to-close + the dividend; the new portion earns intraday and no dividend; the sold portion earns nothing on the ex-date). See ambiguity (b) and (f) for why this rule, and not the simpler "weight held the day before", is the consistent one.

**Classification: ACCOUNTING CORRECTION.** The dividend input changes no entry or exit decision; it corrects the measured return of the same execution (the holder's wealth is unchanged across the ex-date, not -2%). The explicit-dividend input is for RAW prices only — do NOT combine it with dividend-adjusted prices (Adjustment.ALL already embeds the dividend in the price return; adding an explicit credit would double-count). The engine cannot detect this; it is an input-contract rule.

## Scenario (d) — A halt where an intended exit cannot fill

**Fixture (hand-calculated):** holder of X; the signal says exit (target weight 0 for Wed); Wed is halted. Prices flat $100 except Wed's bar, which prints $110 (a stale/erroneous print on the halted day).

- **Entry:** holder enters Mon open (signal Fri close). **Exit:** INTENDED Wed, EXECUTED Thu (the next tradable day). On Wed the held weight is FROZEN at Tue's 1.0 — the intended exit cannot fill. **Valuation between:** on Wed the position is valued at the LAST CLOSE ($100): the price return for that symbol-day is forced to 0, and the $110 print in the bar is ignored. No cost is charged on Wed (no trade happened); the exit's cost is charged on Thu, when the weight actually changes. Equity 1.00.
- **Control (no halt, hold through Wed):** Wed return = (110 - 100) / 100 = **+10%**, equity 1.10 — proving the 0.00 in the halt test comes from the mask, not from flat prices.
- **Min-hold clock:** a halted day COUNTS toward the min-hold clock (the position is still held; time passes). Pinned by a test: min_hold_days=3, entry Mon, halts Tue+Wed, intended exit Thu — the exit executes Thu (i - entry_day = 3, lock elapsed). Under a "pause the clock" rule it would be blocked until the following Monday.
- **What counts as a halt:** an EXPLICIT boolean mask input (`halt_mask`, same shape as closes). A missing bar is NOT a halt (it may be a data gap, a delisting, or a feed error). See ambiguity (c).
- **Scope:** exits only. The freeze mechanism also holds an entry at 0 on a halted day, but that behaviour is incidental and NOT a registered claim (see ambiguity (c)).

**Classification: EXECUTION-MODEL CORRECTION (a strategy change, registered as such).** The halt rule changes WHEN an exit executes (Wed -> Thu). It does not merely re-value the same execution. It is a correction to the execution model — the engine previously assumed every intended exit fills on the intended day, which is false for a halted symbol — but it must be registered as an execution change before it is used in any January or challenger comparison, not smuggled in as a measurement fix.

## Scenario (e) — Locked-A / no-cash-for-B, WITH fees

**Fixture (hand-calculated; the existing capital fixture, kept, with `cost_bps=10`):** $100 fully invested in A; while A is locked (`min_hold_days=5`) the target switches to B. Both symbols flat at $100. Held weights: day 0: 0/0; days 1-5: A 1.0, B 0; day 6: A 0, B 1.0. (The zero-fee variant in `test_backtest_v2.py` is NOT removed; this is the with-fees addition.)

- **Entry:** A enters day 1 (signal day 0 close). B enters day 6 (the lock releases; A exits the same day). **Exit:** A exits day 6. **Valuation between:** flat prices, so all price returns are 0; the only returns are the transaction costs.
- **Costs (hand-calculated):** weight changes: day 1: A 0 -> 1.0, change 1.0, cost 1.0 x 10/10000 = **0.001**. Days 2-5: no change, no cost. Day 6: A 1.0 -> 0 and B 0 -> 1.0, change 2.0, cost 2.0 x 10/10000 = **0.002** (BOTH legs pay — the per-leg convention; a round trip at cost_bps=10 embeds ~20bps).
- **Equity:** 1.00 x (1 - 0.001) x (1 - 0.002) = 0.999 x 0.998 = **0.997002**. Turnover: day 1 = 1.0, day 6 = 2.0. Capital check: 0 days over budget, max row-sum 1.0.

**Classification:** this is the Dec 4 capital fix (an execution-model correction) with the cost term now exercised. The fee changes no decision; it prices the decisions the fixture already makes. Legacy on the same fixture with fees still produces 200% exposure on days 3-5 (pinned by a test).

## Flagged ambiguities (flagged BEFORE choosing)

### (a) Split/dividend fix — adjusted input data vs explicit corporate-action inputs to the engine

- **Choice made:** adjusted input data (Alpaca `Adjustment.ALL`) is the contract for splits AND dividends in the return computation. The engine takes prices as given. No split-factor input was added. The explicit dividend input (`dividends`, ex-date + per-share amount) exists as an OPTIONAL input for hand-calculated tests and for raw-price replays where an adjusted series is not available — it is not the primary route.
- **Alternative:** an explicit split-factor input (and dividend input) to the engine, keeping raw prices as the input. Rejected for now, for two reasons. (1) A split factor would fix the returns but NOT the features: momentum, RSI, and the other technical features are computed from the same price panels, so a split artifact would still poison selection for weeks after the split (a 126-day momentum window spans the split for ~6 months). Adjusting the data upstream fixes returns AND features in one place. (2) A split factor needs a corporate-action source anyway (the engine cannot distinguish a split from a crash without it) — at which point adjusting the data upstream is the same work with fewer moving parts.
- **What would change the choice:** if the research panels cannot be rebuilt from adjusted bars (e.g. the adjusted feed is unavailable for some symbols), the explicit-input route becomes the fallback, and the feature contamination must then be handled separately (the features would need their own split handling).

### (b) Dividend entitlement/credit date — ex-date vs pay-date

- **Choice made:** EX-DATE. The dividend is credited on the ex-date, the day the price drops and entitlement is decided. The price drop happens on the ex-date, so crediting on the ex-date is what makes the holder's total return correct on the day the price moves.
- **Alternative:** pay-date (when the cash actually arrives, typically weeks later). Rejected: crediting on the pay-date would leave a spurious -2% on the ex-date and a spurious +2% on the pay-date, and the holder's measured return would be wrong on both days. The ex-date credit is a total-return convention (the dividend is treated as received when entitlement is fixed); the cash-timing difference is a second-order funding detail, not a return difference.
- **Related choice — the yield denominator:** `div / close[day before ex-date]` (the holder's wealth per share before the ex-date). Alternative: `div / open[ex-date]` (2 / 98 = 2.04% vs 2 / 100 = 2.00%). The close-before-ex-date is the standard: the dividend is a yield on the wealth the holder actually had. The difference is 4bps on a 2% dividend — small, but the choice is pinned so it is reproducible.
- **Related choice — the credit base (w_cont vs w_prev):** the credit is on the CONTINUING portion `min(w, w_prev)`, NOT on the weight held the day before (`w_prev`). The `w_prev` rule would double-count for a seller on the ex-date (see scenario (c): the seller's exit is valued at the prior close, cum-dividend, so they already realised the dividend value in the sale price). The `w_cont` rule is the only one consistent with the registered exit valuation. This coupling is the reason ambiguity (f) matters: if the exit valuation ever changes to the next open, the dividend rule must change to `w_prev` with it.

### (c) Halt — what counts as a halt, what happens to an intended exit, the min-hold clock, and accounting vs strategy

- **What counts as a halt:** an EXPLICIT boolean mask input. Alternative: infer halts from missing bars. Rejected: a missing bar could be a data gap, a delisting, or a feed error — inferring a halt from it would conflate data problems with market halts, and would silently freeze positions on bad data. The mask is explicit and auditable; the caller asserts the halt.
- **What happens to an intended exit:** it is DEFERRED to the next tradable day (the weight is frozen at the previous day's weight; the exit executes then). Alternative: cancel the exit (treat the signal as withdrawn and re-evaluate). Rejected: the signal still says exit; only the fill is impossible. Deferring preserves the signal's intent. A second alternative — execute the exit at the last close (a synthetic fill) — was rejected because it invents a trade that did not happen; the frozen weight + next-day execution is the honest record.
- **Valuation on the halted day:** the last close (price return forced to 0 for that symbol-day, whatever the bar prints). Alternative: use the bar's printed price. Rejected: a halted symbol has no reliable print; the bar may be stale or erroneous (the fixture's $110 print). Valuing at the last close is the conservative, auditable choice.
- **Min-hold clock:** a halted day COUNTS (the position is still held; time passes). Alternative: pause the clock (only tradable days count). The "counts" rule is the simpler reading of "minimum holding period" (a duration, not a count of tradable sessions), and it falls out of the entry-day tracking on the frozen weights. Pinned by a test (see scenario (d)).
- **Accounting correction or strategy change:** STRATEGY CHANGE (execution-model correction), as classified in scenario (d). It changes when an exit executes. It must be registered as such before use in any January or challenger comparison.
- **Entry halts:** OUT OF SCOPE. The freeze mechanism also holds an entry at 0 on a halted day (an entry that cannot fill does not happen), but that behaviour is incidental and NOT a registered claim. A registered entry-halt rule would need its own spec (what happens to the signal — is it deferred, retried, or dropped? — and whether the min-hold clock starts on the intended or the actual entry day). Not decided here.
- **Halt + dividend on the same day:** the dividend is still credited on the ex-date (cash is received even if the stock is halted) while the price return is masked to 0. When the halt lifts, the price drop to ex-dividend levels produces a return on the dividend-inflated base, leaving a second-order residual of approximately -(dividend yield)^2. This is a known approximation of return-based accounting (a cash-ledger engine would not have it). NOT covered by a registered test.

### (d) Versioning — extending `backtest_v2` vs a new `backtest_v3`

- **Choice made:** EXTEND `backtest_v2` with OPTIONAL inputs (`halt_mask`, `dividends`) that default to absent. Every existing v2 result reproduces exactly with no inputs (verified: the 10 existing `test_backtest_v2.py` tests pass unchanged, and a default call returns the same equity and the new stats keys report zero). The execution version stays `"v2"` — the ownership inputs are an extension of the v2 contract, not a new execution convention: they add inputs the engine can consume, they do not change what the engine does with the inputs it already had.
- **Alternative:** a new `backtest_v3` module. Rejected for now: the changes do not alter any existing behaviour, so a version bump would imply a break that does not exist. A v3 becomes appropriate if and only if a future change alters the return of an existing input combination (e.g. changing the exit valuation to the next open — see (f)).
- **What the version means:** `EXECUTION_VERSION = "v2"` now means "next-open entry + reserve-first capital + the ownership inputs as specified here". The Dec 4 v2 results (which used no halt mask and no dividends) are a subset of the v2 contract, not a different version.

### (e) The AVGO / BKNG / CRWD / NOW / SRE data inconsistencies — real corporate action vs bad bar

**CORRECTION (Dec 6, 2026): the brief's "suspicious" hypotheses were WRONG. All five cases are real, correctly dated splits. There are zero bad bars and zero misplaced splits among the 12 flagged symbols.** The original brief asserted (from the raw series alone, without checking a source) that AVGO's split was Oct 7, 2024 (so the July 15 drop must be misplaced), that SRE's split was Dec 11, 2023 (so the Aug 22 drop must be misplaced), and that BKNG/CRWD/NOW had no splits (so their drops must be bad bars). Each of those dates was wrong. Verified against public sources (SEC 8-K filings, company releases, split-history databases — full citations in `experiments/backtest-engine-correction-v2-ownership/data-verification-v1.md`):

- **Confirmed splits** (single-day close drops matching verified split dates/ratios): NVDA 2024-06-10 10:1 (-89.9%, adjusted +0.90% that day), CMG 2024-06-26 50:1 (-98.0%, adjusted +0.35%), WMT 2024-02-26 3:1 (-66.1%, adjusted +1.76%), PANW 2024-12-16 2:1 (-48.5%, adjusted +3.08%), ORLY 2025-06-10 15:1 (-93.2%, adjusted +2.11%), NFLX 2025-11-17 10:1 (-90.1%, adjusted -0.81%). Plus DD 2025-11-03 -57.5% (Qnity spin-off, 1 Q share per 2 DD; adjusted +1.71%).
- **AVGO 2024-07-15 -89.9%: REAL SPLIT, correctly dated.** The real 10:1 split took effect July 15, 2024 (split-adjusted trading began that day; the split completed July 12). There was NO Oct 7, 2024 split — Oct 7 was an ordinary session (raw -0.88%, adjusted -0.83%). The "double-division" hypothesis is dead: adjusted closes run Jul 12 $166.42 → Jul 15 $168.00 (no ~$17 values); Alpaca keys the split to the true July 15 date.
- **SRE 2023-08-22 -49.9%: REAL SPLIT, correctly dated.** The real 2:1 split took effect Aug 22, 2023 (post-split trading began that day). There was NO Dec 11, 2023 split. Pre-train window, so it does not affect any train result; it matters only if the window is ever extended backward.
- **BKNG 2026-04-06 -95.8%: REAL SPLIT (25:1), not a bad bar.** Announced Feb 18, 2026; effective Apr 2, 2026; split-adjusted trading from Mon Apr 6, 2026 (SEC 8-K, certificate of amendment). Adjusted +5.06% that day.
- **CRWD 2026-07-02 -74.9%: REAL SPLIT (4:1), not a bad bar.** CrowdStrike's first-ever split (announced Jun 3, 2026; record Jun 25; distributed after close Jul 1). Adjusted +0.30%.
- **NOW 2025-12-18 -80.4%: REAL SPLIT (5:1), not a bad bar.** Shareholders approved Dec 5, 2025; charter effective Dec 17. Adjusted -2.04%.
- **Net tally for the 12: 11 real splits + 1 spin-off, all correctly dated in the raw feed. Zero BAD BAR, zero MISPLACED SPLIT, zero REAL CRASH.**
- **Two further artifacts found by the raw-vs-adjusted screen (beyond the 12):** GE 2024-04-02 -22.18% (GE Vernova spin-off, 1 GEV per 4 GE; adjusted -2.42%) and DD 2026-06-24 **+195.31%** (1-for-3 REVERSE split; adjusted -1.66%). The DD reverse split is a fake GAIN inside the train window, invisible to a drop-only screen — the replay must not see it as a return.
- **What remains after adjustment:** 6 single-day drops ≤ -20% in the adjusted train window, all verified REAL CRASHES (PANW 2024-02-21 -28.5% guidance cut; INTC 2024-08-02 -26.3% Q2 miss + dividend suspension; IBM 2026-07-14 -25.2% preliminary Q2 miss; UNH 2025-04-17 -22.4% guidance cut; VRTX 2025-08-05 -20.5% trial failure; NKE 2024-06-28 -20.0% post-earnings). The adjustment removes exactly the 11 artifacts and keeps exactly the 6 real crashes. The raw train window has 17 such drops; the adjusted has 6.
- **Rule going forward (unchanged in spirit, now with the evidence):** a single-day drop is treated as a corporate action ONLY when a public source confirms the action and its effective date — and the lesson of this correction is that the source check must come FIRST, before any "bad bar" or "misplaced" hypothesis is written down. The verification note records the source URL for each verdict.
- **Adjusted-data caveats (from the verification note, binding on the replay):** (1) adjusted `volume` is on an unexplained scale (adj/raw ratios 0.0025–0.19, even for never-split names) — do NOT use it for volume filters; carry raw volume instead. (2) Adjusted price levels are rescaled total-return levels (DD adjusted $102.00 vs traded $34.69 on Nov 3, 2025) — never mix with raw levels. (3) Spin-off total return is INCOMPLETE in adjusted prices (the Qnity/GEV shares received are not credited — the holder's true return across a spin-off includes the spun-off leg; the adjusted series alone understates it). (4) Minor AVGO Dec 23–24, 2024 one-day timing wiggle (~1.9pp, two-day total unchanged) — immaterial.

### (f) Exit valuation — prior close vs next open (IMPLICIT in the registered convention)

- **The registered convention does not state at what price an exit executes.** The v2 engine's weight/return decomposition implies it: a position held on day d-1 and not on day d is valued at the close of day d-1 (the last day it was held); the overnight move from close[d-1] to open[d] is not captured by the seller (the cash sits idle from the close of the last held day). This spec PINS that reading as the registered convention.
- **Alternative:** value exits at the next open (credit the seller the overnight return on the exit day, symmetric with the entry rule). This would be a STRATEGY CHANGE (an execution change): it would alter the return of every exit and therefore every existing v2 result. It is NOT adopted here. It is recorded as a possible future change, with the coupling noted: if the exit valuation ever changes to the next open, the dividend rule must change with it (from `w_cont` to `w_prev` — see (b)).
- **Why the prior-close reading is kept:** it preserves all existing v2 results (the Dec 4 report's figures are computed under it), and it is the conservative reading of a weight-based engine that does not model exit execution prices. The entry rule is explicit (next open) because the engine DOES model entry execution (the intraday return); the exit has no equivalent execution model, so the close-of-last-held-day is the valuation the engine actually implements.

## What was NOT done

- No change to the signal, selection, rebalance grid, or min-hold durations.
- No change to the January runbook, gate reader, or base registration. The §7 proposal from the Dec 4 report (one consistent v2 convention for January) is still a proposal; nothing in this spec applies it.
- No new models, no purchases, no broader statistics build.
- The research panels were NOT rebuilt from adjusted bars (the replay in the impact report uses adjusted prices for the return computation on saved weights only; the feature contamination is flagged separately).
- Nothing committed; nothing written to the Sheet, registry, or PROGRESS.md (the parent logs after verifying).

## Files

- This spec: `experiments/ownership-spec-v1.md`.
- Engine extension: `backtest_v2.py` (optional `halt_mask` and `dividends` inputs to `run_backtest_v2`; module docstring updated with the ownership rules). `backtest.py` (legacy) UNTOUCHED.
- Tests: `test_ownership_v2.py` (19 tests, all passing; full research suite to be run).
- Impact report (draft): `experiments/backtest-engine-correction-v2-ownership.md`.
