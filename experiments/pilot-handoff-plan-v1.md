# Five-session live-trend pilot — preparation plan v1

Status: preparation/read-only collection only. Submissions are **not**
enabled or scheduled. This is an execution test of `live-trend`, not H7,
not proof of profitability, and not the January soak.

## Built and rehearsed

- `pilot_handoff.py`: immutable SQLite freeze record (decision id/hash,
  timestamp, strategy, symbol/side/proposed qty capped to one share,
  source log/receipt), atomic consume-once, morning rechecks, evidence
  ledger, and independent read-only broker read-back function.
- Reuses Guardian (kill switch, can-trade, validate-order), OrderManager
  deterministic `client_order_id`/intent store/lookup-only reconcile,
  FakeDualBroker in rehearsal, quote-age validation, and the
  positions-unavailable unsafe-skip semantics.
- Rechecks before any submit: pilot session window and exact target
  session (stale decisions refused), one-entry session cap,
  `ALLOW_LIVE=0`, enabled paper leg only, kill switch, Guardian, fresh
  valid quote (bid/ask, age ≤120s, spread ≤0.5%), per-entry and total
  dollar caps, positions available and symbol not held, no open order
  for symbol, no unresolved intent, Guardian order validation.
- Timeout/ambiguous submission: OrderManager persists the attempt before
  the broker call and reconciles by the same `client_order_id` only.
  Consume-once plus intent-store attempts prevent a second submission
  across restart/retry.
- Evidence outcomes are separated: `no_signal`, `unsafe_to_submit`,
  `submitted_unfilled`, `submitted_filled`, `system_failure`, with
  selection reached, eligible decision, stop stage/reason, decision and
  submission timestamps, bid/ask/quote age, broker ack, fill/nonfill,
  and final order/position reconciliation.
- Freeze adapter wired in `pilot_handoff.freeze_from_preview`: reads a
  real-format regime-pass preview decision log plus its scheduled
  receipt, validates receipt/log date/status/path/universe match,
  next-trading-session target, after-close receipt timestamp, and
  freeze-before-target timing; extracts only the top eligible proposed
  buy in selected ranking, preserves source log/receipt paths, SHA-256
  hashes, receipt timestamp, proposed qty/order type/trail percent,
  and caps pilot qty at one share. Refuses regime-blocked, stale,
  mismatched receipt, no orders, sell/short-only, and duplicate freeze
  (same decision/hash/source-log hash). Preparation only; not scheduled
  and no broker call.
- Protective trailing-stop attach/cancel rehearsed with fake broker:
  after consume + independent entry read-back confirms filled/held qty,
  attach exactly the filled pilot qty (≤1) at the preview trail percent
  with deterministic `<entry client_order_id>-trail`; lookup/open-order
  read-back precedes attach, existing stop returns without duplicate,
  other/mismatched stop refuses, ambiguous attach is recorded
  `attach_unconfirmed` and never blindly retried. Cancel confirmation
  requires terminal lookup status plus absence from open orders;
  absence/None alone is `cancel_unconfirmed` and blocks another exit.
- Rehearsal: `experiments/pilot-handoff-rehearsal-v1/` — synthetic
  pass-day freeze adapter, blocked-log no-freeze, eligible submit once,
  protective stop after fake fill/no duplicate/cancel-confirm,
  blocked/no-signal, positions unavailable, kill switch, Guardian cap,
  timeout/no-resubmit, plus the delayed-fill trace below.
  Read-only Dec 7–9 evidence: all three sessions
  regime-blocked, selection not reached, no eligible decision, no
  broker call.

## Delayed-fill trace (fake broker) — who detects the fill

Timeline, one share, DAY limit, morning job ~09:35 ET:

1. **09:35 — morning job submits, exits unfilled.** `MorningHandoff.run`
   submits once through Guardian + OrderManager, records
   `submitted_unfilled` with decision/submission timestamps, bid/ask,
   quote age, and client order id, then exits. **It does not watch the
   order afterwards.** There is no continuous monitor and no intraday
   fill watcher in the existing system.
2. **09:35–16:00 — fill may land at any time; nothing detects it.**
   The 16:15 daily preview is dry-run and does not reconcile pilot
   orders; the 16:30 decision report is read-only; the 17:30 heartbeat
   only reads `.cache/heartbeat.json`. None of them detects a fill.
3. **16:35 — `ats-pilot-readback` detects it (proposed, not scheduled).**
   `MorningHandoff.monitor_open_order` (owned by that job) reuses the
   existing lifecycle: `OrderManager.reconcile_open_intents` adopts the
   broker's current order status by lookup only, then
   `independent_broker_readback` reads the order, position, and open
   orders, then `attach_protective_stop` attaches the stop for the
   actual filled quantity. It never submits an entry.
4. **Stop confirmation — by order id, for the actual filled quantity.**
   Confirmed only when all hold: the stop lookup by deterministic id
   `<entry client_order_id>-trail` returns it, it appears in open
   orders as a sell `trailing_stop` for the symbol, and its qty equals
   `min(1, filled_qty, held_qty)`. A return value from the attach call
   alone is not confirmation.
5. **Restart of the monitor.** The broker/intent stores are persistent,
   the reconcile is lookup-only, and the stop id is deterministic, so a
   restarted monitor re-detects the same fill and returns
   `already_attached` with no second attach (rehearsed: 1 trail call
   across two monitor runs).
6. **Ambiguous stop acknowledgment.** If the attach returns a stop that
   never appears in lookup/open orders, the monitor records
   `filled_stop_unconfirmed`, makes no blind retry (rehearsed: 1 attach
   attempt across two monitor runs), and the position stays
   unprotected-unconfirmed until a human resolves it from the broker's
   own records (`scripts/resolve_intent.py` path).

**Maximum detection latency: ~7h00m.** A fill at 09:36 ET is first
detected at 16:35 ET (6h59m later); a fill at 15:59 ET is detected
~36m later. Rehearsed latency for the 09:35 → 16:35 gap is exactly
25,200 seconds. If the 16:35 run itself fails or is missed, the next
detection is the next trading day's 09:35 morning pre-check — which is
not yet a scheduled job — so detection slips ~24h and the stop attach
slips overnight with it. A DAY order cannot fill after the 16:00 close,
so 16:35 catches every same-day fill *if the run succeeds*.

**Overnight-gap caveat (unverified against Alpaca paper):** a stop
attached at 16:35 is after the close. Whether Alpaca accepts a trailing
stop then, and that it becomes working for the next session, is
unverified. Even if accepted, it cannot protect the overnight gap: a
stop triggers on market trades, so a gap-down open can print below the
stop level. A late fill therefore means an unprotected overnight
position until the next session's first trades.

## Cap definition — $2,500 is cumulative submitted notional

- **$2,500 = cumulative pilot buys (submitted notional).** Every
  submitted entry counts at its submission limit price the moment it is
  submitted, filled or not. `PilotStore.submitted_notional()` sums
  exactly that; fill-monitor rows live in a separate table so they
  never double-count.
- **How working buys count.** A working (open) buy counts toward the
  cumulative cap at submission (already counted) and toward outstanding
  exposure while open, at its limit price times the unfilled remainder.
  A filled buy counts toward outstanding exposure at its position
  notional. An expired/cancelled unfilled buy releases outstanding
  exposure but never releases cumulative submitted notional.
- **Outstanding exposure** is tracked separately by
  `MorningHandoff.outstanding_exposure` (held notional + working-buy
  notional from broker state). At entry prices it is bounded by the
  same $2,500, because every outstanding buy was counted when
  submitted — but there is **no separate market-value outstanding cap**:
  market drift can move a held position's notional above its entry
  price, and that is not enforced anywhere.
- Per-entry cap stays $1,000 (one-share ask at submission); symbols
  above it are skipped, not sized around.

## Monitoring owner

- **Delayed fills (intraday): owner is `ats-pilot-readback`**,
  proposed weekdays 16:35 ET Dec 14–18, running
  `monitor_open_order` for every submitted-but-unfilled pilot entry.
  It is an independent check, not a substitute for open-order
  monitoring: it is the *only* same-day fill detector, it runs once
  per day, and it cannot shorten the ~7h worst-case latency.
- **Positions open after Dec 18: owner is `ats-pilot-closeout`**,
  a proposed one-off read-only check Mon Dec 21, 09:35 ET (lookup by
  client order id + positions/open orders + stop confirmation for any
  held pilot share; never submits/cancels). It is not scheduled.
- **NO-GO rule:** if Friday's GO does not also approve and schedule
  both `ats-pilot-readback` (Dec 14–18, 16:35 ET) and
  `ats-pilot-closeout` (Dec 21, 09:35 ET), the decision is **NO-GO
  for submissions** and read-only collection continues. A delayed fill
  with no scheduled detector, or an open Dec 18 position with no
  named post-pilot owner, is not an acceptable submission condition.

## Simulated pass vs unverified against Alpaca paper

**Simulated (fake broker) — passed:** freeze/consume-once, morning
rechecks, blocked=no order, timeout/no-resubmit, delayed-fill
detection at 16:35 with 25,200s latency, stop confirmed by order id
for actual filled qty, restart idempotence, ambiguous-stop no-retry,
cumulative-cap refusal. Tests: 19 passed.

**Still unverified against Alpaca paper:** real 09:35 ET IEX quote
freshness/spread; Alpaca DAY-limit acceptance and fill timing;
whether a trailing stop submitted at 16:35 after the close is accepted
and working for the next session; overnight-gap protection (a stop
cannot protect a gap-down open — see caveat above); Alpaca DAY expiry
semantics for a partially filled order; real read-back latency under
live API conditions. None of these is established by the fake-broker
rehearsal, and the rehearsal must not be cited as Alpaca verification.

## Proposed exact bounds for separate approval

- Sessions: Mon Dec 14–Fri Dec 18, 2026 regular sessions only. Monday
  may use Friday Dec 11's frozen decision only if it exists and is
  eligible. No backfilling, forced picks, stale decisions, or relaxed
  thresholds. Daily job remains preview/dry-run.
- Paper account only; `ALLOW_LIVE=0`; live leg never invoked.
- At most one new entry per session, exactly one share, buy only.
- Hard caps: **$1,000 per entry** and **$2,500 cumulative pilot
  submitted notional** (see Cap definition: every submitted entry
  counts at its submission limit price, filled or not; a working buy
  also counts toward outstanding exposure while open). Rationale:
  one-share engineering exposure, about 2.5% of the $100k paper
  account in total, tighter than Guardian's existing $2,500
  single-order cap; symbols above the cap are skipped, not sized
  around.
- Order: DAY limit at the rechecked ask (never above the $1,000 cap).
  Unfilled at close expires; no chasing or repricing.
- Protective orders/exits: if separately approved as part of the pilot,
  after independent read-back confirms a fill, attach the preview's
  trailing stop for the filled pilot qty (≤1 share) with deterministic
  `<entry client_order_id>-trail`; no duplicate attach, ambiguous attach
  stays unconfirmed/manual, and cancel/confirm the stop before any
  other exit. No discretionary exits or tuning during the pilot. If
  protective-stop submission is not approved, the position is explicitly
  unprotected and that must be in the GO decision.
- Open at end: positions still open after Dec 18 remain open and are
  reported with reconciliation; no forced liquidation and no new pilot
  entries after Dec 18 without fresh approval. Monitoring owner after
  Dec 18 is `ats-pilot-closeout` (proposed Mon Dec 21, 09:35 ET
  read-only check); see NO-GO rule in Monitoring owner.
- Stop immediately for a safety issue: kill switch, Guardian halt,
  positions/open-order lookup failure, ambiguous intent, reconciliation
  mismatch, or any live-leg invocation.
- Independent read-back job proposed, not scheduled:
  `ats-pilot-readback`, weekdays 16:35 ET Dec 14–18, read-only lookup by
  `client_order_id` plus positions/open orders, running
  `monitor_open_order` for delayed fills. It must not rely on the
  daily preview and must never submit/cancel. It is the only same-day
  fill detector; it is not a substitute for open-order monitoring —
  see Delayed-fill trace. Post-pilot closeout `ats-pilot-closeout`
  (Mon Dec 21, 09:35 ET, read-only) is also proposed, not scheduled.

## Blockers before GO

1. **Morning/read-back/closeout jobs not scheduled:** by design in
   preparation. Scheduling freeze/morning/read-back/closeout jobs and
   wiring the Alpaca paper leg require the user's separate yes after
   Friday's GO/NO-GO. **NO-GO rule:** if the GO does not also approve
   and schedule `ats-pilot-readback` (Dec 14–18, 16:35 ET) and
   `ats-pilot-closeout` (Dec 21, 09:35 ET), the decision is NO-GO for
   submissions and read-only collection continues.
2. **Protective-stop approval/wiring:** fake-broker attach/cancel is
   implemented and rehearsed, but it is not wired/scheduled for Alpaca.
   Decide Friday whether trailing-stop attach after fill is inside the
   pilot approval; otherwise record unprotected one-share exposure.
   After-close stop acceptance and overnight-gap protection are
   unverified against Alpaca paper (see Simulated vs unverified).
3. **Morning quote freshness unproven:** rehearsal uses fake fresh quotes;
   real 09:35 ET IEX quote age/spread must be observed read-only before
   or on the first approved session, with unsafe skip if stale/wide.
4. **No intraday fill monitoring exists:** the only same-day detector
   is the 16:35 read-back; worst-case detection latency is ~7h00m.
   If Friday produces no eligible decision, the answer is "no Monday
   entry" — no manufactured entry, no moved goalposts.

Friday Dec 11 by 5 p.m. ET: parent gives one explicit GO or NO-GO.
January registered designs/thresholds and formal soak decision unchanged.
