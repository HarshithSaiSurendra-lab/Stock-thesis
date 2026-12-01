# One-shot execution test v1 — record

**Authorization (user, Nov 29, 2026):** exactly ONE automated submission
attempt in Alpaca Paper Trading as an execution test, placed by ATS
itself through its normal Guardian + order-manager path. The actual
submission happens **Monday Nov 30, 2026 during regular session
(~10:00 ET)**. The runner is built and tested today (Sunday, market
closed); the Monday run is invoked once and reports to the ATS chat.
This approval covers one paper submission attempt only. Live trading
stays disabled, the recurring daily job stays in preview, and the
five-session pilot stays pending.

## Design (fixed)

- **Symbol: F (Ford).** Liquid, cheap (~$12/share), in the 133-issuer
  universe — verified: F is in the seed list (133 symbols). Last close
  $11.91 on 2026-11-13 (PIT panel, the most recent bars) and $12.10 on
  2026-10-13 (cached 60-day bars). No cheaper liquid universe name was
  needed; F stands as specified.
- **Side buy, qty 1, LIMIT order.** Limit price = **0.95 x the fresh IEX
  midpoint at submission time, rounded DOWN to the nearest cent**
  (Decimal arithmetic, so the floor is exact). The rule is recorded
  here; the exact limit price is computed on Monday from the fresh
  quote and recorded in the intent BEFORE the order is sent. A limit
  5% below the market should be accepted by Alpaca but not fill (an
  accepted-but-unfilled limit still demonstrates submission). If it
  does fill, it is 1 share of a cheap stock — trivial; report it.
- **Normal Guardian + order-manager path, EXCEPT the regime gate is NOT
  applied.** The test intent is not a strategy decision — the regime
  gate evaluates whether the market regime suits the strategy, not
  whether the execution machinery works. No regime check is performed.
  The path is: `guardian.validate_order` (pre-trade sanity caps), then
  `guardian.submit` wrapping `strategy_runner._submit_paper_via_manager`
  (the B3 OrderManager: deterministic client_order_id, intent store,
  fill dedup). The live leg is never touched (ALLOW_LIVE=0 enforced).
- **Four checks, all must pass before submitting:**
  1. Paper endpoint reachable — the leg is the paper account on the
     paper URL (`https://paper-api.alpaca.markets`, never the live URL),
     ALLOW_LIVE=0, the paper leg is enabled, and the paper API answers
     (equity() returns a number — a GET /v2/account read, not an order).
  2. Fresh IEX quote — bid/ask present, positive, not crossed, and age
     <= 120s (the runner's `max_quote_age_seconds`). A quote dated more
     than 1s in the future (genuine clock skew) blocks; a sub-second
     future offset is clock granularity and is clamped to age 0.
  3. Buying-power limits — notional (qty x limit price) <= buying_power
     AND <= equity. 1 share of F at ~$12 is ~$12 against ~$100,000 of
     paper equity, so this passes by orders of magnitude — it is still
     verified, never assumed.
  4. Kill switch NOT engaged — the `KILL_SWITCH` file is absent
     (re-checked immediately before submitting, after the preflight).
  If any check blocks, the reason is recorded, reported, and the run
  STOPS (no submission).
- **Exact-once.** Submit via the OrderManager (deterministic
  client_order_id from `build_intent`; the intent store; fill dedup).
  On timeout or any ambiguous submit result, reconcile by client order
  ID (`OrderManager.reconcile`, lookup-only) WITHOUT resubmitting.
  Never resubmit.
- **Marked as an execution test.** The intent's design namespace is
  `execution_test_v1` (design_id). Any strategy-performance query must
  exclude design_id `execution_test_v1`, so the test order never
  contaminates strategy results.
- **ONE-SHOT guard.** The runner refuses to submit if a test intent
  already exists. It checks BOTH the intent store (any intent with
  design_id `execution_test_v1`) AND a flag file
  (`.cache/one_shot_execution_test.json`). A second run refuses and
  reports that it already ran. A run blocked by a check (no submission
  attempted) does NOT consume the one-shot — the flag is written only
  when a submission is actually attempted.
- **Report (the Monday run produces this):** the paper order ID,
  timestamps (decision / submission / acknowledgment), broker status,
  and any open order or paper position left afterward.

## Guardian price-deviation note (verified Nov 29, 2026)

The Guardian's `validate_order` reads the `"limit"` key of the order
dict for its price-sanity check (`max_price_deviation_pct` = 5%), but
the strategy's order shape — and this runner's, matching it — carries
the limit price under `"limit_price"`, not `"limit"`. So the check
falls back to `last_price` and the deviation is 0 (it passes
trivially). No production code sets a `"limit"` key on an order dict
(verified by grep). This means the price-sanity check does NOT
actually validate a limit price for strategy-shaped orders — a latent
gap. It is flagged here, NOT fixed here (fixing the Guardian is a
separate change the user would need to approve). The test order
therefore passes `validate_order` on its notional and position caps
(1 share x ~$12 is far below both), not on a price-deviation check.
If the `"limit"` key were ever set, a 0.95x-midpoint limit rounded
down would read as a 5.00–5.08% deviation and would usually be
rejected by the 5% cap — the runner deliberately matches the
strategy's shape (no `"limit"` key) so it follows the normal path
exactly.

## Dry-run result (Sunday Nov 29, 2026, real paper endpoint)

Command: `.venv/bin/python scripts/run_one_shot_execution_test.py --dry-run`

- One-shot guard: ok — no prior test run (no flag file, no test intent).
- Check 1 (paper endpoint): **ok** — paper endpoint reachable;
  equity **$100,000.00**.
- Check 2 (fresh quote): **BLOCKED — quote_stale.** F bid $11.66,
  ask $12.91 (a $1.25 spread — a stale after-hours quote), timestamp
  2026-11-27T18:00:01 UTC (Friday's close), age **~203,600s**
  (~56.6 hours) vs the 120s cap. This is the correct Sunday
  behaviour: the runner blocked cleanly, recorded the reason, and
  submitted NOTHING. Exit code 1.
- Limit price: not computed (the quote check blocked first). Intent:
  not built. Broker order: none.
- Verified afterward: `./order_intents.db` was NOT created, the flag
  file was NOT created, and the Alpaca paper account has **0 orders,
  0 positions, 0 open orders** — nothing was submitted to Alpaca.
- Record: `.cache/one_shot_execution_test/2026-11-29_dry_run_20261130T023332Z.json`
  (a second dry-run record, `...T023109Z.json`, was written by the
  first dry-run pass before a fix; both show the same stale-quote block).

## Fake-broker test result (Sunday Nov 29, 2026)

Test file: `test_one_shot_execution_test.py` — **5 passed** (pytest).
The fake broker uses a fixture (F bars, last close $12.00, a 10 bps
quoted spread so the midpoint IS $12.00, paper equity $100,000).

- `test_compute_limit_price_rounds_down`: 0.95 x $12.00 = $11.40;
  0.95 x $12.005 = $11.40 (floor); 0.95 x $11.91 = $11.31;
  0.95 x $11.99 = $11.39. The rounding-down rule is exact.
- `test_fake_broker_submission_exact_once`: the full path (checks ->
  intent -> Guardian -> OrderManager -> fake broker) submits once.
  Outcome `submitted`, broker order id `fake-0001`, status SUBMITTED,
  limit price **$11.40** (0.95 x the $12.00 midpoint), exactly **1**
  broker order, the intent in the store with design_id
  `execution_test_v1`, qty 1, limit $11.40, attempts 1, and the flag
  file written. The open order is left (F buy 1 @ $11.40, submitted,
  filled_qty 0 — accepted but unfilled, as designed) and no position
  is left.
- `test_fake_broker_drop_response_reconciles_without_resubmit`: the
  broker accepts the order but drops the response (TimeoutError). The
  OrderManager reconciles by client order ID and adopts the order
  (SUBMITTED) — still exactly **1** broker order, attempts 1, no
  resubmission.
- `test_one_shot_guard_refuses_second_run`: a second run (same store
  + same flag) returns `already_ran` and creates no second broker
  order (order count stays 1). A second dry run is also refused.
- `test_fresh_quote_check_blocks_stale_and_accepts_fresh`: a stale
  quote blocks (`quote_stale`), a fresh quote passes (midpoint
  $12.00), and a crossed quote blocks (`crossed`).
- The CLI was also verified end-to-end in fake mode: dry-run returns
  `would_submit` (exit 0, all checks pass, limit $11.40); live run
  returns `submitted` (exit 0, broker order `fake-0001`); a repeat
  returns `already_ran` (exit 2). The production flag file and the
  production intent store were NOT touched by any fake test (temp
  paths were used).
- Regression: the new test file plus the B3 exact-once, resolve_intent,
  B16, B17, B18, B19, and B13 suites pass together — **159 passed,
  0 failed** (the warnings are pre-existing pandas_market_calendars
  DeprecationWarnings, not failures).

## What the Monday run will do (Mon Nov 30, 2026 ~10:00 ET)

- Command (invoked once, during regular session):
  `.venv/bin/python scripts/run_one_shot_execution_test.py`
  (no `--dry-run`, no `--broker fake` — the real Alpaca paper endpoint).
- It runs the preflight (ALLOW_LIVE=0, paper keys), the one-shot guard
  (flag + intent store — both currently clear), then the four checks in
  order. If any check blocks, it records the reason, reports it, and
  stops with exit 1 — no submission, and the one-shot is NOT consumed
  (a blocked run can be retried).
- If all four checks pass, it computes the limit price from the fresh
  IEX midpoint (0.95x, rounded down), records the symbol + limit price
  in the intent BEFORE sending, validates via the Guardian, and
  submits via the Guardian + OrderManager. On a timeout or ambiguous
  result it reconciles by client order ID without resubmitting.
- It writes the flag file (`.cache/one_shot_execution_test.json`) when
  a submission is attempted, and a run record
  (`.cache/one_shot_execution_test/<date>_live_<stamp>.json`).
- It reports to the ATS chat: the paper order ID, the timestamps
  (decision / submission / acknowledgment), the broker status, and any
  open order or paper position left afterward. An accepted-but-unfilled
  limit order still demonstrates that ATS can submit.
- After the Monday run, the one-shot is consumed: any further run
  refuses with `already_ran`.

## Files

- Runner: `scripts/run_one_shot_execution_test.py`
- Tests: `test_one_shot_execution_test.py` (5 passed)
- This record: `experiments/one-shot-execution-test-v1.md`
- Run records: `.cache/one_shot_execution_test/` (dry-run JSONs)
- Flag (written only when a submission is attempted):
  `.cache/one_shot_execution_test.json`
- Intent store (production): `./order_intents.db` (does not exist yet;
  created on the first live submission)

## Rescheduling (Nov 29, 2026 ~22:17 EST — user-approved)

The Monday 10:19 run was PAUSED (cron disabled) after the Guardian limit-price finding, so the Guardian could be fixed first. The Guardian fix is now verified (test_guardian_limit_price.py, 14 passed; full agentic-p0 suite 450 passed, 0 failed) and committed. The user then approved rescheduling the single paper attempt for **Monday, Nov 30, 2026 ~10:19 a.m. ET** (cron `ats-one-shot-execution-test-nov30`, re-enabled; verified by read-back: enabled true, next run Mon Nov 30, 2026 10:19:37 EST, runonce, America/New_York, timeout 1800s).

**The user's explicit bounds for this run (carried verbatim into the cron body):** ONE scheduled run with at most ONE submission attempt — one share of F in the Alpaca paper account, using the existing limit-price rule (0.95 × the fresh IEX midpoint, rounded down) and the corrected Guardian (which validates the exact `limit_price`). Keep live trading disabled (ALLOW_LIVE=0). If a check blocks, report the midpoint, rounded limit, and reason, then end the run. Do not retry, change the price, or reschedule automatically. If Alpaca accepts the order, report the order ID, status, and whether an open order or paper position remains. If the response times out, use lookup-only reconciliation (reconcile by client order ID without resubmitting). Keep the daily job in preview and the extended-hours observations read-only. This approval applies only to this one-shot.

**Note on the Guardian and the 0.95× rule:** with the corrected Guardian, the one-shot test submits only when Monday's fresh midpoint yields a rounded limit at or under the 5% cap (e.g. $12.00 → $11.40, 5.000000%, PASS). On most midpoints the rounded price falls just outside the cap (e.g. $12.10 → $11.49, 5.041%, BLOCK; $11.91 → $11.31, 5.038%, BLOCK; $11.99 → $11.39, 5.004%, BLOCK) and the run blocks with exit 1 — and a blocked run does NOT consume the one-shot, so the user can decide whether to reschedule again after seeing Monday's midpoint. The rule and the cap were not changed to make it pass.

## 4:15 p.m. status check (Nov 30, 2026 ~00:03 EST — user-directed)

A one-time read-only status check is scheduled for **Monday, Nov 30, 2026 16:20 ET** (cron `ats-one-shot-status-check-nov30`, runonce, timing exact, timeout 1800s, delivery to the ATS side chat). It runs just after the 4:15 p.m. jobs so it can see whether the daily preview and reconciliation observed the F order/position. It is lookup and reporting ONLY — no submission, modification, or cancellation.

The check: first, whether the morning (10:19 ET) result was reported (daily log + scheduler history). If the morning result is missing, check the scheduler history and the intent record FIRST (cron status/runs, the intent store, the flag file). If a submission was attempted, look up the ORIGINAL client order ID and report its latest broker status, filled quantity, remaining quantity, and any Ford paper position. Also report whether the 4:15 p.m. preview or reconciliation observed that order or position. If the Guardian blocked before submission, simply report zero attempts. If the status is still unresolved, say so plainly.

## Monday's outcome + close (Nov 30–Dec 1, 2026)

Three runs Mon Nov 30, all blocked, zero submission attempts: (1) 10:19:58 EST blocked at check 2 (fresh quote) `future_timestamp`, midpoint $12.235, would-be limit $11.62; (2) 10:42:36 EST user-directed rerun blocked identically at check 2; (3) 10:51:12 EST rerun after the future tolerance was widened to 5s (user-approved) — fresh-quote check PASSED, Guardian blocked (midpoint $12.195, limit $11.58, 5.043% > 5% cap). The 16:20 status check confirmed zero attempts, one-shot NOT consumed (no flag file, intents 0 rows, paper account 0 orders / 0 positions / $100,000 equity).

**CLOSED (user, Dec 1, 2026 00:47 EST): "Guardian block verified; broker submission untested."** The Guardian block is VERIFIED (the corrected Guardian read the exact `limit_price` and blocked at a 5.043% deviation, 0 submissions). Broker submission is UNTESTED — no order was ever sent to Alpaca. **The 0.95× limit-price rule is RETIRED** — do NOT rerun it just to catch a midpoint that passes. The Monday one-shot cron (`ats-one-shot-execution-test-nov30`) is disabled and will not fire again. Logged: Sheet row 236, registry (61 lines), commits `b9d7c7f` and `127df3d`.

## Wednesday test — new rule 0.98× (approved Dec 1, 2026 00:52 EST)

The user (relaying ChatGPT/Astra's logic, which Milo vetted against the repo and his own proposal — it matches, with two good additions) approved a NEW single attempt for **Wednesday, Dec 2, 2026, 10:19 a.m. ET**, regular session, plus a separate one-time read-only status check at **4:20 p.m. ET**.

**The new limit-price rule:** limit = **0.98 × the fresh IEX midpoint** at submission time, rounded DOWN to the nearest cent. Buy 1 share of F, LIMIT order, time_in_force DAY (the broker adapter's default; the runner does not set TIF explicitly). Worked example: midpoint $12.20 → 0.98 × $12.20 = $11.956 → floored to $11.95 → deviation 2.049% vs the UNCHANGED 5.000% Guardian cap → PASS with a 2.951pp margin. Across realistic F midpoints ($11.91–$12.50) the deviation is 2.00–2.08%, always ~2.9–3.0pp inside the cap. The Guardian cap is UNCHANGED (`guardian.py:60` max_price_deviation_pct = 0.05, strict `>` at :333). The runner was updated to the 0.98× rule (`LIMIT_FACTOR = Decimal("0.98")`, docstrings/comments updated, `limit_factor` in the intent inputs "0.98"); one-shot tests 7 passed (was 6 — one new dry-run test), full suite re-run (see the logging record).

**The order could fill.** This is a real limit order, not a placeholder. If F trades at or below the limit during the session, it fills and the paper account holds 1 share of F (~$12) until it is closed — the test does NOT close it automatically. If it does not fill by the close, the DAY order expires. Either outcome is reported.

**New reporting requirement (from the Dec 1 approval):** the run must report the actual midpoint, the final limit, the Guardian verdict, AND the **number of persisted test intents** — the count of test intents (design_id `execution_test_v1`) durably persisted in the intent store (`result["persisted_test_intents"]`, via a read-only `count_test_intents` helper; set to the pre-run count at start and re-counted from the store after a submission). Exact-once means it is 0 before the run and at most 1 after.

**REPORTING CORRECTION (Dec 1, 2026 — user):** `count_test_intents` is labelled the **number of persisted test intents**, NOT a "submission-attempt count" — an intent is persisted (with `attempts` incremented) BEFORE the broker call, so a persisted intent does not prove Alpaca received anything. The intent's own `attempts` field is reported SEPARATELY, alongside the client order ID and Alpaca's independently observed order ID and status. The run record also carries an explicit `receipt` field: "confirmed" only when Alpaca's order ID is independently observed and the status is a confirmed state (SUBMITTED / PARTIALLY_FILLED / FILLED / DONE_FOR_DAY); "unknown" when a submission was attempted (attempts >= 1) but Alpaca's order ID/status was NOT independently observed — a crash between persisting attempts and the broker call leaves attempts == 1 on disk with no proof Alpaca received anything, and in that case receipt is reported as unknown and the path is lookup only (never assume receipt, never resubmit); "not_attempted" when no submission was attempted (blocked, dry-run, or an error before submission). The already_ran path now reports the existing intent's details (client order ID, attempts, status, broker_order_id) instead of leaving `intent` empty. Tests: the fake-broker timeout test asserts exactly ONE actual submit call across restart (a second run after the timeout + reconcile refuses, and the broker still has exactly one order); a new crash test seeds an intent with attempts == 1 and no broker_order_id and asserts the restart refuses, makes no broker call, and reports receipt unknown.

**The user's explicit bounds for the Wednesday run (carried verbatim into the cron bodies):** One scheduled run, at most one submission attempt: buy one paper share of F with a DAY limit at 0.98 × the fresh IEX midpoint, rounded down to the cent. Keep the corrected Guardian and all agreed safeguards in place. Report the actual midpoint, final limit, Guardian verdict, and persisted submission-attempt count. If blocked, stop. If submission times out, reconcile by the original client order ID without resubmitting. At 4:20, independently report the broker order ID, status, filled quantity, and any F paper position. If the status is still pending, report it as pending rather than assuming expiry. This approval ends with that scheduled run, even if it blocks. No replacement order or automatic sale. Keep live trading disabled, the daily job in preview, and this execution test out of strategy-performance results.

**"Report pending as pending" (the second addition, and why it matters):** a DAY order expires at the 16:00 close, so at 4:20 p.m. it should be filled or expired — but the 4:20 check must report the broker's ACTUAL status, not infer expiry from the clock. If the broker still shows the order as pending/new (a delay, a quirk, a held order), the check reports it as pending. This is the same "confirm by order ID, never infer from absence" standard as B17. (The discrepancy reconciliation, Dec 1: the daily preview has NO broker-reconciliation step, so the 4:20 check is the only independent read-back — it is not redundant with the daily job.)
