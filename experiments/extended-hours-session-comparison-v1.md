# Extended-hours session comparison v1 — read-only observations

## Purpose

Evaluate pre-market and after-hours as separate paper-research
sessions, starting with read-only observations. The question is
whether entering at an earlier (pre-market) or later (after-hours)
time offers a better or worse displayed price than the 4:15 p.m.
decision, and how long a position would lack active trailing-stop
protection if entered outside regular session. Nothing here enables
extended-hours submissions. The session comparison is brought to the
user BEFORE any extended-hours submission is enabled.

## The three observation times (the SAME frozen signal, three times)

| Session | Time | Why |
|---|---|---|
| `1615` | Mon Nov 30, 2026 16:15 ET | The 4:15 p.m. decision time — the frozen signal. The reference point every other session is compared against. |
| `premarket` | Tue Dec 1, 2026 ~08:00 ET | Pre-market: the earliest the frozen signal could be acted on the next morning, before the regular open. |
| `open` | Tue Dec 1, 2026 ~09:35 ET | Just after the 09:30 regular open: the first regular-session entry for the same signal. |

The 16:15 observation and the pre-market / open observations are
for the SAME frozen signal (the Monday 4:15 p.m. decision). That is
what makes the three displayed prices comparable: same signal, three
different entry times.

**Note (Dec 2, 2026):** the `1615` observation actually ran at
16:10:29 EST — five minutes before the scheduled 16:15 decision —
so the results doc labels it a **pre-decision** observation. The
session identifier in the observation file is still `1615`.

## Reference symbol

**F (Ford).** Liquid, cheap (~$12/share), in the 133-issuer
universe (verified in the PIT panel). It is the one-shot test
symbol, so the observations use the same reference the execution
test will use. One share is ~$12 against ~$100,000 of paper equity,
so the buying-power check passes by orders of magnitude — it is
still verified, never assumed.

## What is recorded per observation

For F, each observation records (in
`.cache/extended_hours_observations/<date>_<session>_<stamp>.json`):
- **bid, ask** — the IEX quote the decision would consume.
- **feed** — `iex` (the market-data feed).
- **quote age** — seconds from the quote timestamp to now.
- **spread** — `quoted_spread_bps = 10,000 x (ask - bid) / midpoint`.
- **midpoint** — (bid + ask) / 2.
- **safeguards verdict, per check** — each with pass/block + reason:
  - (a) paper endpoint reachable (ALLOW_LIVE=0, paper URL, equity read);
  - (b) fresh quote (<=120s, valid bid/ask, not crossed);
  - (c) buying-power limits for 1 share at the would-be limit price;
  - (d) kill switch NOT engaged;
  - (e) the price-deviation check on the would-be limit price (5% cap).
- **would-be limit price** — the runner's current limit factor x the
  midpoint, rounded DOWN to the nearest cent (the same rule as the
  one-shot test, computed for reference only, never submitted).
  As of Dec 1, 2026 the factor is **0.98** (`LIMIT_FACTOR` in
  `scripts/run_one_shot_execution_test.py`; the observe script
  imports `compute_limit_price` from the runner, so it uses the
  runner's factor — the observe script's own `LIMIT_FACTOR =
  "0.95"` is dead code, never passed to the function). The Nov 29
  Sunday test used 0.95×, the rule then in force; the Dec 1 open
  observation used 0.98× (limit $11.94, deviation 2.01%, PASS —
  under 0.95× it would have been $11.57, 5.05%, BLOCK).
  structurally valid (positive bid/ask, not crossed), even when it
  is stale — the price is still informative; the overall verdict
  stays blocked on the stale quote.
- **limit deviation** — |limit - midpoint| / midpoint, as a fraction
  and in basis points.
- **Guardian verdict** — pass when the deviation is <= 5%, block
  when it is > 5% (the Guardian's strict rule). Computed here from
  the recorded midpoint and the rounded limit; the script does NOT
  call `guardian.validate_order` (it is being fixed in parallel).
- **overall safeguards verdict** — `would_allow` only when every
  check passes; otherwise `would_block` with the blocking reasons.
- **trailing-stop protection gap** — minutes from the observation
  time to the next NYSE regular-session open (09:30 ET), from the
  NYSE calendar; 0 inside regular session.
- **read_only: true, submitted: false** — the observation is
  explicitly marked as not a submission.

The script (`scripts/observe_extended_hours.py`) is TRULY
read-only: no order submission, no intent-store writes, no
flag-file writes, no OrderManager creation. It reads the paper
account (equity/buying power) and the IEX quote only. It reuses the
one-shot runner's read-only check helpers (`check_paper_endpoint`,
`check_fresh_quote`, `check_buying_power`, `check_kill_switch`,
`compute_limit_price`) and the IEX quote-check pattern from
`scripts/check_iex_quote_freshness.py`.

## How the comparison will be computed

Once all three observations are recorded, the comparison is:

1. **Displayed price — better or worse.** Compare the pre-market
   and open midpoints (and spreads) against the 4:15 p.m.
   midpoint (and spread). For a buy, a LOWER midpoint at an
   earlier entry is a better displayed price; a HIGHER midpoint is
   worse. The spread matters too: a wider spread at an earlier
   time means a worse executable price even at the same midpoint
   (the would-be limit is set off the midpoint, so a wider spread
   also widens the distance between the limit and the ask). Report,
   for each of the pre-market and open sessions: the midpoint
   difference vs 4:15 p.m. (in dollars and in bps), the spread
   difference (in bps), and whether the earlier entry offered a
   better or worse displayed price. With one signal this is a
   single example, not a rate — "how often" is answered only by
   repeating the observation across more signals; this run
   establishes the method and the first data point.
2. **Trailing-stop protection gap.** The trailing stop is only
   active during regular session (09:30–16:00 ET), so a position
   entered outside regular session lacks active trailing-stop
   protection until the next regular open. Quantified per entry
   time (verified against the NYSE calendar):
   - 16:15 (after-hours): **1,035 min** — Mon 16:15 to Tue 09:30.
   - Pre-market ~08:00: **90 min** — Tue 08:00 to Tue 09:30.
   - Regular open ~09:35: **0 min** — inside regular session.
   The gap is the window in which a position would have no
   trailing-stop protection if the market moved against it. The
   16:15 gap is the longest (overnight); the pre-market gap is the
   ~90 minutes before the open; the open has no gap.
3. **Safeguards — would they have allowed an order?** For each
   session, whether the four checks + the Guardian price-deviation
   check would have allowed an order at that time. A session whose
   quote is routinely stale (or whose spread is routinely wide)
   would block, which itself is a finding about that session's
   usability.

## What this work does NOT do

- It does NOT submit any order (paper or live).
- It does NOT enable extended-hours submissions.
- It does NOT modify the Guardian or any core module (the Guardian
  limit-price fix is a separate parallel task).
- It does NOT touch the January ranker, gates, or runbook; the
  frozen holdout; the daily job; or the one-shot cron (which is
  paused/disabled and stays in regular hours).
- The session comparison is brought to the user BEFORE enabling
  extended-hours submissions. Enabling them is a separate decision,
  after the user reviews the comparison.

## Observation runs

| Cron | Time | Session | Daily log |
|---|---|---|---|
| `ats-extended-hours-observe-1615-nov30` | Mon Nov 30, 2026 16:15 ET | `1615` | `~/memory/2026-11-30.md` |
| `ats-extended-hours-observe-premarket-dec01` | Tue Dec 1, 2026 ~08:00 ET | `premarket` | `~/memory/2026-12-01.md` |
| `ats-extended-hours-observe-open-dec01` | Tue Dec 1, 2026 ~09:35 ET | `open` | `~/memory/2026-12-01.md` |

Each run is a one-time (`runonce`) job, owned by
`goal:agentic-stock-trading-system`, reporting to the ATS chat. The
existing 16:15 quote-freshness cron (`iex-quote-freshness-nov30`)
also runs Mon Nov 30 16:15 ET; it is a separate read-only check and
stays scheduled.

## Sunday test (Nov 29, 2026, market closed)

- Live run, session `1615`: BLOCKED on `quote_stale` (F bid $11.66,
  ask $12.91, timestamp 2026-11-27T18:00:01 UTC, age ~204,914s vs
  the 120s cap) — the correct Sunday behaviour. Spread 1,017.5 bps
  (the wide stale after-hours quote). Would-be limit $11.67
  (0.95 x the $12.285 midpoint, rounded down); deviation 500.61 bps
  (5.01%) — Guardian verdict BLOCK, because the cent rounding
  pushes the deviation just over the 5% cap. Buying power and kill
  switch pass; paper endpoint reachable ($100,000 equity). Overall
  `would_block`. Exit 0 (the observation was recorded).
- Fresh fixture, midpoint exactly $12.00 (bid 11.99, ask 12.01):
  `would_allow`. Spread 16.67 bps. Would-be limit $11.40,
  deviation exactly 500.0 bps (5.00%) — Guardian verdict PASS
  (5.00% is not > 5%). All checks pass.
- Fresh fixture, midpoint $12.01 (bid 12.00, ask 12.02):
  `would_block` on the Guardian check only. Would-be limit $11.40,
  deviation 507.91 bps (5.08%) — Guardian verdict BLOCK. This is
  the rounding-crosses-the-cap case: the unrounded 5% becomes
  5.08% after the cent floor.
- Gap computation verified directly: Mon 16:15 → 1,035 min;
  Tue 08:00 → 90 min; Tue 09:35 → 0 min; Tue 12:00 → 0 min.
- Nothing submitted: no `./order_intents.db`, no
  `.cache/one_shot_execution_test.json`, and the paper account has
  0 open orders and 0 positions.

## Files

- Script: `scripts/observe_extended_hours.py`
- This record: `experiments/extended-hours-session-comparison-v1.md`
- Observation JSONs: `.cache/extended_hours_observations/`
