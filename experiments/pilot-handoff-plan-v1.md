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
  timeout/no-resubmit. Read-only Dec 7–9 evidence: all three sessions
  regime-blocked, selection not reached, no eligible decision, no
  broker call.

## Proposed exact bounds for separate approval

- Sessions: Mon Dec 14–Fri Dec 18, 2026 regular sessions only. Monday
  may use Friday Dec 11's frozen decision only if it exists and is
  eligible. No backfilling, forced picks, stale decisions, or relaxed
  thresholds. Daily job remains preview/dry-run.
- Paper account only; `ALLOW_LIVE=0`; live leg never invoked.
- At most one new entry per session, exactly one share, buy only.
- Hard caps: **$1,000 per entry** and **$2,500 total pilot submitted
  notional**. Rationale: one-share engineering exposure, about 2.5% of
  the $100k paper account in total, tighter than Guardian's existing
  $2,500 single-order cap; symbols above the cap are skipped, not sized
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
  entries after Dec 18 without fresh approval.
- Stop immediately for a safety issue: kill switch, Guardian halt,
  positions/open-order lookup failure, ambiguous intent, reconciliation
  mismatch, or any live-leg invocation.
- Independent read-back job proposed, not scheduled:
  `ats-pilot-readback`, weekdays 16:35 ET Dec 14–18, read-only lookup by
  `client_order_id` plus positions/open orders. It must not rely on the
  daily preview and must never submit/cancel.

## Blockers before GO

1. **Morning/read-back jobs not scheduled:** by design in preparation.
   Scheduling freeze/morning/read-back jobs and wiring the Alpaca paper
   leg require the user's separate yes after Friday's GO/NO-GO.
2. **Protective-stop approval/wiring:** fake-broker attach/cancel is
   implemented and rehearsed, but it is not wired/scheduled for Alpaca.
   Decide Friday whether trailing-stop attach after fill is inside the
   pilot approval; otherwise record unprotected one-share exposure.
3. **Morning quote freshness unproven:** rehearsal uses fake fresh quotes;
   real 09:35 ET IEX quote age/spread must be observed read-only before
   or on the first approved session, with unsafe skip if stale/wide.

Friday Dec 11 by 5 p.m. ET: parent gives one explicit GO or NO-GO.
January registered designs/thresholds and formal soak decision unchanged.
