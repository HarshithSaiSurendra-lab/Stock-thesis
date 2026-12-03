# Extended-hours session comparison v1 — RESULTS

**Status: CLOSED Dec 2, 2026 — read-only.** The comparison is complete
and closed. No further observation runs are planned; extended hours
stays disabled. The 0.98× correction (Dec 2, 2026) and the reporting
corrections below (Dec 2, 2026, relayed from GPT Astra) are recorded
here, in the durable record, so the result reads the same later.

All three observations are recorded. This is the comparison the user
asked for on Dec 1, 2026 (00:47 EST): Tuesday's read-only
observations with the actual capture times, raw signed quote ages,
bid/ask validity, and spread where valid. Monday's finding is kept
specific to the symbols and times observed.

**Nothing here enables extended-hours submissions.** Enabling them
is a separate decision, after the user reviews this comparison.

## The three observations (same frozen signal, F)

Same signal — the Monday 4:15 p.m. decision — observed at three
entry times. All three are read-only (`read_only: true`,
`submitted: false`). No order was submitted at any session.

**Effective limit factor, recorded per observation.** The factor is
the runner's `LIMIT_FACTOR` in force when that observation ran —
the factor `compute_limit_price` actually used (the observe script
imports it from the one-shot runner). It is preserved alongside
each observation so a later change to the shared pricing function
can't change how an old result is interpreted. The runner's factor
was 0.95× until commit `8b12efc` (Dec 1, 2026 01:06 EST), then
0.98×. The Nov 30 observation ran under 0.95×; both Dec 1
observations ran under 0.98×. No limit was computed at the two
outside-hours sessions (invalid quote), so their factor is the
factor in force, recorded for the record.

| Session | Captured (ET) | Bid | Ask | Quote timestamp (ET) | Quote age | Effective factor | Verdict |
|---|---|---|---|---|---|---|---|
| `1615` — **pre-decision** | Mon Nov 30, 16:10:29 | $11.64 | $0.00 | Mon Nov 30, 16:00:01.574 | **+627.561s** | 0.95× (in force; no limit computed) | INVALID (`non_positive_bid_ask`) |
| `premarket` | Tue Dec 1, 07:59:52 | $11.64 | $0.00 | Mon Nov 30, 16:00:01.574 | **+57,590.494s** (~16h) | 0.98× (in force; no limit computed) | INVALID (`non_positive_bid_ask`) |
| `open` | Tue Dec 1, 09:35:39 | $12.18 | $12.19 | Tue Dec 1, 09:35:42.001 | **raw −2.058s, clamped 0.0s** | 0.98× (limit $11.94) | fresh |

**Monday's 16:10 capture is a pre-decision observation.** It ran at
16:10:29 EST, five minutes *before* the scheduled 16:15 decision,
so it is labelled pre-decision, not a 16:15 observation. (The
session identifier in the observation file is still `1615` — that
is what the script recorded; the label here is the correction.)

**Tuesday's 09:35 quote age: raw signed vs clamped.** The quote
timestamp (09:35:42.001) is **2.058 seconds ahead of the capture
time** (09:35:39.944), so the raw signed age is **−2.058s**. The
safeguard (`check_fresh_quote`, `run_one_shot_execution_test.py`)
treats a future offset within the 5s tolerance as feed clock skew
and clamps it to age **0.0s**, which is what the observation file
records (`age_seconds: 0.0`) and what the safeguard used. The
tolerance was widened Nov 30 from 1.0s to 5.0s for the measured
~3s IEX feed skew; −2.058s is inside it, so the quote was accepted
as fresh. The two numbers are different things: −2.058s is what the
timestamps say; 0.0s is what the safeguard used.

Files: `.cache/extended_hours_observations/2026-11-30_1615_20261130T211030Z.json`,
`2026-12-01_premarket_20261201T125954Z.json`,
`2026-12-01_open_20261201T143542Z.json`.

## The headline finding: there is no displayed price outside regular session

The pre-decision (16:10) and pre-market observations show the
**same stale quote** — bid $11.64, ask $0.00, timestamped Mon Nov 30
16:00:01.574 EST. The IEX latest-quote feed does not update after
the close: at 07:59 on Tuesday it is still serving Monday's 16:00
close quote, and the ask side is empty ($0.00), so there is no
midpoint at all.

That means the price comparison the comparison was designed to
make **cannot be computed for this signal**:

- There is no valid pre-decision midpoint and no valid pre-market
  midpoint. Nothing to compare the open's $12.185 midpoint against.
- The open's midpoint was **$12.185** (bid $12.18 / ask $12.19,
  spread **8.21 bps** — tight). But "better or worse than 4:15"
  has no answer, because 4:15 had no price.
- The question "how often an earlier entry offered a better or
  worse displayed price" is answered only by repeating the
  observation across more signals — and this run establishes that
  with the current IEX latest-quote source, the outside-hours
  sessions have no displayed price to compare in the first place.

This is a finding about the quote source, not about the sessions.
It applies to **F at these three times only** — it does not prove
IEX is unusable after 4 p.m. for every symbol (see the Nov 30
freshness check below, which is the same pattern for SPY and NVDA
at 16:11 EST, and nothing more).

## Safeguards — would they have allowed an order?

| Session | Paper endpoint | Fresh quote | Guardian | Buying power | Kill switch | Overall |
|---|---|---|---|---|---|---|
| `1615` — pre-decision | PASS | FAIL (`non_positive_bid_ask`) | FAIL (cannot evaluate) | FAIL (cannot evaluate) | PASS | **would_block** |
| `premarket` | PASS | FAIL (`non_positive_bid_ask`) | FAIL (cannot evaluate) | FAIL (cannot evaluate) | PASS | **would_block** |
| `open` | PASS | PASS (raw −2.058s, clamped 0.0s) | PASS (2.01% ≤ 5%) | PASS ($11.94 ≤ $400,000) | PASS | **would_allow** |

The safeguards correctly blocked both outside-hours sessions —
there was no valid quote to trade on. The open is the only session
where an order could have gone out.

## The open's would-be limit — and a correction

The open observation's would-be limit was **$11.94**, deviation
**2.01%** (201.07 bps) — Guardian PASS. That limit was computed at
**0.98× the midpoint**, not 0.95×:

- `scripts/observe_extended_hours.py` imports `compute_limit_price`
  from the one-shot runner, and the runner's `LIMIT_FACTOR` is
  `0.98` (changed Dec 1, 2026). The observe script's own
  `LIMIT_FACTOR = "0.95"` (line 92) is dead code — it is never
  passed to the function. The design doc's "0.95×" description is
  stale; the recorded $11.94 is 0.98×.
- Under the retired 0.95× rule the open limit would have been
  $11.57, deviation 5.05% — **Guardian BLOCK**. The open's
  `would_allow` verdict is specific to the current 0.98× rule.

## Trailing-stop protection gap

Minutes from the observation time to the next NYSE regular-session
open (09:30 ET), from the NYSE calendar:

| Session | Gap | Meaning |
|---|---|---|
| `1615` — pre-decision (Mon 16:10) | **1,040 min** (17h 20m) | Overnight — a position would have no trailing-stop protection until Tue 09:30 |
| `premarket` (Tue 07:59) | **90 min** | The ~90 minutes before the open |
| `open` (Tue 09:35) | **0 min** | Inside regular session |

(The design doc's 1,035 min figure is Mon 16:15 → Tue 09:30; the
recorded observation ran at 16:10:29, so its gap is 1,040 min.
Same overnight window, five minutes longer because the
observation ran five minutes early.)

The gap is a real cost that would apply even with a valid quote:
a position entered at 16:15 or pre-market has no active
trailing-stop protection until the regular open. The 16:15 gap is
the longest; the pre-market gap is the ~90 minutes before the open.

## Context: the Nov 30 IEX quote-freshness check (16:11 EST)

A separate read-only check, same evening, same pattern, different
symbols — kept specific to what it observed:

| Symbol | Bid | Ask | Quote timestamp (ET) | Age | Spread | Runner would |
|---|---|---|---|---|---|---|
| SPY | $709.79 | $753.77 | 16:00:00.359 | **+674.135s** | $43.98 = 6.01% of $731.78 midpoint | skip |
| NVDA | $142.94 | $160.93 | 16:00:00.853 | **+673.641s** | $17.99 = 11.84% of $151.94 midpoint | skip |

Both stale (age > 120s cap), both with wide spreads. The runner
would skip both. File: `.cache/quote_freshness/2026-11-30.json`.
This is the same after-hours pattern as F at 16:10 — the IEX
latest-quote feed serving the 16:00 close quote, stale and wide —
for SPY and NVDA at 16:11 EST Nov 30, and nothing more.

## The Sunday test (Nov 29, market closed) — for completeness

Live run, session `1615`: BLOCKED on `quote_stale` (F bid $11.66,
ask $12.91, timestamp Nov 27 18:00:01 UTC, age ~204,914s). Spread
1,017.5 bps. Would-be limit $11.67, deviation 5.01% — Guardian
BLOCK (cent rounding pushes it just over the cap). Same conclusion
as the weekday observations: no usable quote outside regular
session. (Full detail in the design doc.)

## What this means

**Scoped to Ford at these three times only.** The comparison
establishes: **two unusable outside-hours quotes** (the pre-decision
16:10 capture and the pre-market 07:59 capture — both the same stale
16:00 close quote with an empty ask side), **one usable
regular-session quote** (the 09:35 open — F $12.18/$12.19, fresh,
spread 8.21 bps, all safeguards passing, would-be limit $11.94 at
0.98×, deviation 2.01%), and **no earlier-price comparison
possible** (there is no valid outside-hours midpoint to compare the
open's $12.185 against). Nothing here generalises beyond F at these
times.

1. **Extended-hours entry is not viable with the current IEX
   latest-quote source — not because of price or protection gap,
   but because there is no valid quote to trade on.** At the
   pre-decision capture and at pre-market, the feed serves the
   previous 16:00 close quote with an empty ask side. The
   safeguards block, correctly. Extended hours stays disabled.
2. **The regular open is the only session where the frozen signal
   could have been acted on.** F $12.18/$12.19, fresh, spread
   8.21 bps, all safeguards passing, would-be limit $11.94 at
   0.98× (deviation 2.01%). Protection gap 0.
3. **The protection gap is a separate, real cost.** Even with a
   valid quote, a 16:15 entry leaves a position unprotected for
   ~17 hours overnight; a pre-market entry for ~90 minutes. Any
   extended-hours design has to carry that gap explicitly.
4. **To enable extended-hours submissions, one of these has to
   change:** a quote source that provides real extended-hours
   quotes (the IEX latest-quote endpoint does not), or a decision
   time inside regular session. The 120s freshness cap and the
   Guardian 5% cap are not the binding constraint here — the
   missing quote is.

**Closed as read-only, Dec 2, 2026.** No extra run or order is
needed. The comparison is the record; it is not re-run.

## What this work does NOT do

- It does not submit any order (paper or live).
- It does not enable extended-hours submissions.
- It does not change the Guardian, the 120s cap, the quote source,
  the January ranker, the gates, the runbook, the frozen holdout,
  or the daily job.
- Enabling extended-hours submissions is a separate decision, after
  the user reviews this comparison.

## Files

- This comparison: `experiments/extended-hours-session-comparison-v1-results.md`
- Design/record: `experiments/extended-hours-session-comparison-v1.md`
- Observations: `.cache/extended_hours_observations/2026-11-30_1615_20261130T211030Z.json`,
  `2026-12-01_premarket_20261201T125954Z.json`,
  `2026-12-01_open_20261201T143542Z.json`
- Freshness check: `.cache/quote_freshness/2026-11-30.json`
- Script: `scripts/observe_extended_hours.py`
