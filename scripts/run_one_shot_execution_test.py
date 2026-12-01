#!/usr/bin/env python3
"""One-shot execution test: one automated paper submission (Alpaca Paper Trading).

AUTHORIZATION (user, Nov 29, 2026): exactly ONE automated submission
attempt in Alpaca Paper Trading as an execution test, placed by ATS
itself through its normal Guardian + order-manager path. This script
is the runner for that single attempt. The actual submission happens
Monday Nov 30, 2026 during regular session (~10:00 ET). This script
does NOT schedule itself; the Monday run is invoked once and reports
to the ATS chat.

AUTHORIZATION (user, Dec 1, 2026): Monday's one-shot is CLOSED
("Guardian block verified; broker submission untested" — three runs,
all blocked, zero submissions; the 0.95x rule is RETIRED, do not
rerun it to catch a passing midpoint). A NEW single attempt is
approved for Wednesday Dec 2, 2026, 10:19 a.m. ET, regular session,
with the 0.98x limit-price rule below (one scheduled run, at most
one submission attempt). A separate one-time read-only status check
is approved for Wednesday Dec 2, 4:20 p.m. ET, reporting the broker
order ID, status, filled quantity, and any F paper position
independently. This approval ends with that scheduled run, even if
it blocks. No replacement order or automatic sale.

DESIGN (fixed — do not change):
- Symbol F (Ford): liquid, cheap (~$12/share), in the 133-issuer
  universe (verified: F is in the seed list; last close $11.91 on
  2026-11-13 per the PIT panel, $12.10 on 2026-10-13 per the cached
  60-day bars).
- Side buy, qty 1, LIMIT order. Limit price = 0.98 x the fresh IEX
  midpoint at submission time, rounded DOWN to the nearest cent.
  The rule is recorded here; the exact limit price is computed at
  submission time from the fresh quote and recorded in the intent
  BEFORE the order is sent. A limit 2% below the market should be
  accepted by Alpaca and is comfortably inside the unchanged 5%
  Guardian cap (see the Guardian note below). It COULD fill: if F
  trades at or below the limit during the session, the order fills
  and the paper account holds 1 share of F until it is closed (the
  test does not close it automatically). If it does not fill by the
  close, the DAY order expires. Either outcome is reported.
- The order goes through the normal Guardian + order-manager path
  (guardian.validate_order, then guardian.submit wrapping
  strategy_runner._submit_paper_via_manager, which routes through
  the B3 OrderManager), EXCEPT the regime gate is NOT applied: the
  test intent is not a strategy decision — the regime gate evaluates
  whether the market regime suits the strategy, not whether the
  execution machinery works. No regime check is performed here.
- Four checks MUST pass before submitting:
  (1) the paper endpoint is reachable (Alpaca paper API, paper
      account — ALLOW_LIVE=0 enforced, never the live endpoint);
  (2) a fresh IEX quote (<=120s old, valid bid/ask, not crossed);
  (3) buying-power limits (the paper account has enough buying
      power for 1 share at the limit price);
  (4) the kill switch is NOT engaged.
  If any check blocks, the reason is recorded, reported, and the
  run STOPS (no submission).
- Exact-once: submit via the OrderManager (deterministic
  client_order_id from build_intent; the intent store; fill dedup).
  On timeout or any ambiguous submit result, reconcile by client
  order ID (OrderManager.reconcile, lookup-only) WITHOUT
  resubmitting. Never resubmit.
- The intent is marked as an execution test by design_id
  "execution_test_v1" (the intent's design namespace), so it stays
  out of strategy-performance results — any performance query must
  exclude design_id "execution_test_v1".
- ONE-SHOT guard: the runner refuses to submit if a test intent
  already exists. It checks BOTH the intent store (any intent with
  design_id "execution_test_v1") AND a flag file
  (.cache/one_shot_execution_test.json). A second run refuses to
  submit and reports that it already ran. A run blocked by a check
  (no submission attempted) does NOT consume the one-shot — the flag
  is written only when a submission is actually attempted.
- Report (the Monday run produces this): the paper order ID,
  timestamps (decision/submission/acknowledgment), broker status,
  and any open order or paper position left afterward.

GUARDIAN PRICE-DEVIATION NOTE (fixed Nov 29/30, 2026; rule changed
Dec 1, 2026): the Guardian's validate_order used to read the "limit"
key of the order dict for its price-sanity check, but the strategy's
order shape (and this runner's, matching it) carries the limit price
under "limit_price" — so the check fell back to last_price and passed
trivially. The Guardian now validates the EXACT limit_price the
broker adapter will receive (test_guardian_limit_price.py, 14
passed). The 0.95x-midpoint rule (used Monday Nov 30) usually landed
just over the unchanged 5% cap (e.g. midpoint $12.10 -> limit $11.49,
deviation 5.041% -> BLOCK; midpoint $11.91 -> $11.31, 5.038% ->
BLOCK; midpoint $11.99 -> $11.39, 5.004% -> BLOCK; only an exact-cap
midpoint such as $12.00 -> $11.40, 5.000000% -> PASS). Monday's
one-shot closed as "Guardian block verified; broker submission
untested" and the 0.95x rule was RETIRED Dec 1 (user decision: do not
rerun it to catch a passing midpoint). The rule is now 0.98x
(user-approved Dec 1, 2026 for the Wednesday Dec 2 test): the
0.98x-midpoint limit, rounded DOWN to the cent, lands ~2.00-2.08%
below the midpoint across realistic F prices (e.g. midpoint $12.20
-> limit $11.95, deviation 2.049% -> PASS with a 2.951pp margin;
midpoint $12.00 -> $11.76, 2.000% -> PASS; midpoint $12.285 ->
$12.03, 2.076% -> PASS), comfortably inside the UNCHANGED 5% cap.
The cap was NOT changed to make it pass.

Usage:
  # Dry run (no submission, no intent-store write, no flag):
  .venv/bin/python scripts/run_one_shot_execution_test.py --dry-run
  # Live run (Monday, regular session only):
  .venv/bin/python scripts/run_one_shot_execution_test.py
  # Fake-broker run (tests only; needs ATS_FAKE_BROKER_DIR):
  .venv/bin/python scripts/run_one_shot_execution_test.py --broker fake
  # Override the store / flag (tests only; keeps production clean):
  .venv/bin/python scripts/run_one_shot_execution_test.py --broker fake \\
      --store /tmp/test_intents.db --flag-path /tmp/test_flag.json

Exit codes:
  0 = submitted (a broker order exists) or dry-run all-checks-pass
      (would-submit).
  1 = BLOCKED by a check (no submission; reason recorded).
  2 = ALREADY_RAN (the one-shot guard refused).
  3 = UNKNOWN after reconcile (the submission was attempted but the
      outcome is ambiguous; operator attention needed; NO resubmit).
  4 = ERROR (the runner itself failed to run the checks).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import sys
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from broker_alpaca import AlpacaLeg  # noqa: E402
from config import TradingConfig, load_dotenv  # noqa: E402
from order_manager import OrderManager, build_intent, compute_inputs_hash  # noqa: E402
from strategy_runner import _submit_paper_via_manager  # noqa: E402

SYMBOL = "F"
SIDE = "buy"
QTY = 1
ORDER_TYPE = "limit"
DESIGN_ID = "execution_test_v1"
LIMIT_FACTOR = Decimal("0.98")
# A quote dated this far in the future is genuine clock skew (block).
# A smaller future offset is feed clock skew (clamp to age 0, accept).
# Widened 2026-11-30 (user-approved) from 1.0s to 5.0s: the IEX feed's
# quote timestamp runs ~3s ahead of the VM clock (measured on both
# one-shot runs, Nov 30: age -3.021s and -3.007s; the VM clock is within
# ~1s of a public time source). A 5s tolerance accepts the measured
# ~3s feed skew with ~2s of headroom, while still blocking a quote
# dated grossly in the future. The Guardian 5% price cap is UNCHANGED
# (user decision, Nov 29). The limit-price rule changed Dec 1, 2026
# (user-approved): 0.95x RETIRED (Monday's one-shot closed as
# "Guardian block verified; broker submission untested"); the rule is
# now 0.98x (see the Guardian note above).
FUTURE_TOLERANCE_SECONDS = 5.0
FLAG_PATH = REPO / ".cache" / "one_shot_execution_test.json"
RECORD_DIR = REPO / ".cache" / "one_shot_execution_test"

EXIT_OK = 0
EXIT_BLOCKED = 1
EXIT_ALREADY_RAN = 2
EXIT_UNKNOWN = 3
EXIT_ERROR = 4


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def compute_limit_price(midpoint: float) -> float:
    """0.98 x the midpoint, rounded DOWN to the nearest cent.

    Decimal arithmetic (not binary float) so the floor is exact: a
    binary float product like 11.4049999 must not floor to 11.40
    when the true value is 11.405 (which floors to 11.40 anyway) —
    the Decimal path makes the rounding deterministic and auditable.
    """
    cents = (Decimal(str(midpoint)) * LIMIT_FACTOR * 100).quantize(
        Decimal("1"), rounding=ROUND_DOWN
    )
    return float(cents) / 100.0


def _parse_quote_timestamp(raw):
    """Parse an Alpaca quote timestamp to an aware UTC datetime, or None.

    Same logic as scripts/check_iex_quote_freshness.py::_parse_quote_timestamp
    (RFC3339 string with up to nanosecond precision, or a datetime).
    """
    if raw is None:
        return None
    if isinstance(raw, datetime):
        ts = raw
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        if "." in text:
            head, frac = text.split(".", 1)
            digits = "".join(c for c in frac if c.isdigit())
            rest = frac[len(digits):]
            text = f"{head}.{digits[:6]}{rest}"
        try:
            ts = datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def _account_state(leg) -> tuple[float | None, float | None]:
    """(equity, buying_power) for a leg.

    Real Alpaca leg: the SDK account (buying_power + equity), else
    the REST /v2/account payload. Fake leg: equity() for both (a cash
    account's buying power; the fake leg has no margin and no client).
    Returns (None, None) when the account cannot be read at all.
    """
    client = getattr(leg, "client", None)
    if client is not None:
        try:
            acct = client.get_account()
            return (float(acct.equity), float(acct.buying_power))
        except Exception:
            pass
    rest = getattr(leg, "_rest_json", None)
    base = getattr(leg, "_base_url", None)
    if rest is not None and base:
        try:
            payload = rest("GET", f"{base}/v2/account")
            return (float(payload.get("equity")), float(payload.get("buying_power")))
        except Exception:
            pass
    try:
        eq = leg.equity()
    except Exception:
        return (None, None)
    return (eq, eq)


def _leg_mode(leg) -> str | None:
    """The leg's account mode ('paper'/'live'). The real AlpacaLeg
    carries it on .cfg.mode; the FakeLeg carries it on .mode."""
    mode = getattr(leg, "mode", None)
    if mode is None:
        mode = getattr(getattr(leg, "cfg", None), "mode", None)
    return mode


def _leg_enabled(leg) -> bool:
    """Whether the leg is enabled. The real AlpacaLeg carries it on
    .cfg.enabled; the FakeLeg carries it on .enabled."""
    enabled = getattr(leg, "enabled", None)
    if enabled is None:
        enabled = getattr(getattr(leg, "cfg", None), "enabled", False)
    return bool(enabled)


def check_paper_endpoint(cfg: TradingConfig, leg) -> tuple[bool, str]:
    """Check 1: the paper endpoint is reachable (paper account only).

    Verifies ALLOW_LIVE=0 (the live leg is disabled), the leg is the
    paper account on the paper URL (never the live URL — the URL
    check applies only to a real leg; the fake leg has no URL), the
    paper leg is enabled, and the paper API answers (equity()
    returns a number — a GET /v2/account read, not an order).
    """
    if cfg.live.enabled:
        return False, "ALLOW_LIVE=1: live trading is enabled; refusing"
    mode = _leg_mode(leg)
    if mode != "paper":
        return False, f"leg mode is {mode!r}, not 'paper'"
    base = getattr(leg, "_base_url", None)
    if base is not None and base != AlpacaLeg.PAPER_URL:
        return False, f"leg base URL is {base!r}, not the paper URL {AlpacaLeg.PAPER_URL}"
    if not _leg_enabled(leg):
        return False, "paper leg is disabled (Alpaca paper keys missing)"
    equity, _ = _account_state(leg)
    if equity is None:
        return False, "paper API did not answer (equity() returned None)"
    return True, f"paper endpoint reachable; equity=${equity:,.2f}"


def check_fresh_quote(leg, symbol: str, max_age_seconds: int,
                      now: datetime | None = None) -> tuple[bool, dict, str]:
    """Check 2: a fresh IEX quote (<=max_age_seconds, valid, not crossed).

    Returns (ok, quote_info, reason). quote_info carries bid, ask,
    midpoint, quote_timestamp, age_seconds, and the verdict. The
    verdict logic mirrors scripts/check_iex_quote_freshness.py
    (structural validity first, then freshness) with one deliberate
    tightening: a quote dated more than FUTURE_TOLERANCE_SECONDS in
    the future (genuine clock skew) BLOCKS a real submission here,
    where the freshness script merely reports it — a submission is
    higher-stakes than a diagnostic. A future offset within the
    tolerance is feed clock skew, not a stale quote: it is clamped
    to age 0 and accepted. (Tolerance widened 2026-11-30 from 1.0s
    to 5.0s, user-approved, for the measured ~3s IEX feed skew.)
    `now` is captured AFTER the quote fetch, so a locally-stamped
    quote cannot read as "future" merely because `now` was taken
    before the fetch.
    """
    quote = leg.latest_quote(symbol)
    now = now or datetime.now(timezone.utc)
    info: dict = {
        "symbol": symbol,
        "bid": None,
        "ask": None,
        "midpoint": None,
        "quote_timestamp": None,
        "age_seconds": None,
        "verdict": None,
    }
    if quote is None:
        info["verdict"] = "quote_unavailable"
        return False, info, "quote_unavailable"
    bid, ask = quote.get("bid"), quote.get("ask")
    info["bid"], info["ask"] = bid, ask
    structural = None
    if bid is None or ask is None:
        structural = "missing_bid_ask"
    elif bid <= 0 or ask <= 0:
        structural = "non_positive_bid_ask"
    elif ask < bid:
        structural = "crossed"
    ts = _parse_quote_timestamp(quote.get("timestamp"))
    if ts is None:
        info["verdict"] = "quote_timestamp_unavailable"
        return False, info, structural or "quote_timestamp_unavailable"
    info["quote_timestamp"] = ts.isoformat()
    age = (now - ts).total_seconds()
    info["age_seconds"] = round(age, 3)
    if age < -FUTURE_TOLERANCE_SECONDS:
        info["verdict"] = "future_timestamp"
        return False, info, structural or "future_timestamp"
    if age < 0:
        # Future offset within FUTURE_TOLERANCE_SECONDS: feed clock
        # skew (measured ~3s), not a stale quote. Clamp to age 0.
        age = 0.0
        info["age_seconds"] = 0.0
    if structural:
        info["verdict"] = "invalid"
        return False, info, structural
    if age > max_age_seconds:
        info["verdict"] = "stale"
        return False, info, "quote_stale"
    info["midpoint"] = round((float(bid) + float(ask)) / 2.0, 6)
    info["verdict"] = "fresh"
    return True, info, ""


def check_buying_power(leg, qty: float, limit_price: float) -> tuple[bool, str]:
    """Check 3: the paper account has enough buying power for the order.

    notional = qty x limit_price. Requires notional <= buying_power
    AND notional <= equity (a sanity bound). 1 share of F at ~$12 is
    ~$12 against ~$100,000 of paper equity, so this passes by orders
    of magnitude — it is still verified, never assumed.
    """
    equity, buying_power = _account_state(leg)
    notional = float(qty) * float(limit_price)
    if equity is None or buying_power is None:
        return False, "account state unreadable (equity/buying_power None)"
    if buying_power <= 0:
        return False, f"buying_power=${buying_power:,.2f} (not positive)"
    if notional > buying_power:
        return False, (f"notional ${notional:,.2f} > buying_power "
                       f"${buying_power:,.2f}")
    if notional > equity:
        return False, f"notional ${notional:,.2f} > equity ${equity:,.2f}"
    return True, (f"notional ${notional:,.2f} <= buying_power "
                  f"${buying_power:,.2f} (equity ${equity:,.2f})")


def check_kill_switch(cfg: TradingConfig) -> tuple[bool, str]:
    """Check 4: the kill switch is NOT engaged."""
    path = Path(cfg.paths.kill_switch_path)
    if path.exists():
        return False, f"kill switch present ({path}); refusing"
    return True, "kill switch absent"


def find_test_intent(store_path: str | Path) -> dict | None:
    """Any intent with design_id execution_test_v1 in the store, or None.

    Read-only (a URI mode=ro connection). A missing store file means
    no test intent exists (zero orders have ever been submitted).
    This is the durable half of the one-shot guard: it catches a test
    intent even if the flag file was deleted.
    """
    path = Path(store_path)
    if not path.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return None
    try:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT intent_id, design_id, trading_day, symbol, account, "
            "side, qty, order_type, limit_price, status, broker_order_id, "
            "filled_qty, attempts, created_at FROM intents WHERE design_id = ? "
            "ORDER BY created_at LIMIT 1",
            (DESIGN_ID,),
        ).fetchone()
    except sqlite3.Error:
        return None
    finally:
        conn.close()
    return dict(row) if row else None


def count_test_intents(store_path: str | Path) -> int:
    """The number of persisted test intents in the store.

    Counts intents with design_id execution_test_v1. Read-only (a URI
    mode=ro connection). A missing store file means zero (no test
    intent has ever been persisted). This is the number of persisted
    test intents — NOT a count of broker submit calls, and NOT proof
    Alpaca received anything: an intent is persisted (with attempts
    incremented) BEFORE the broker call, so a crash in between leaves
    attempts == 1 on disk with no broker_order_id and no proof Alpaca
    received the order. Only Alpaca's independently observed order ID
    and status prove receipt. Exact-once means the count is 0 before
    a run and at most 1 after — a second persisted test intent would
    mean a second submission attempt happened.
    """
    path = Path(store_path)
    if not path.exists():
        return 0
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return 0
    try:
        row = conn.execute(
            "SELECT COUNT(*) FROM intents WHERE design_id = ?",
            (DESIGN_ID,),
        ).fetchone()
    except sqlite3.Error:
        return 0
    finally:
        conn.close()
    return int(row[0]) if row else 0


_CONFIRMED_RECEIPT_STATUSES = {"SUBMITTED", "PARTIALLY_FILLED", "FILLED", "DONE_FOR_DAY"}


def _receipt(broker_order_id, broker_status, attempts) -> str:
    """Receipt of the order by Alpaca, from independent observation only.

    "confirmed": Alpaca's order ID is independently observed (a broker
    lookup returned it) and the status is a confirmed state — Alpaca
    received the order.
    "unknown": a submission was attempted (attempts >= 1) but Alpaca's
    order ID/status was NOT independently observed. `attempts` is
    persisted BEFORE the broker call, so a crash in between leaves
    attempts == 1 on disk with no proof Alpaca received anything.
    Report receipt as unknown and use lookup only — never assume
    receipt, never resubmit.
    "not_attempted": no submission was attempted (blocked, dry-run,
    or an error before submission).
    """
    if broker_order_id and broker_status in _CONFIRMED_RECEIPT_STATUSES:
        return "confirmed"
    if (attempts or 0) >= 1:
        return "unknown"
    return "not_attempted"


def check_one_shot_guard(store_path: str | Path, flag_path: str | Path) -> tuple[bool, str]:
    """True if the test already ran (refuse to submit), else False.

    Checks BOTH the flag file and the intent store. Either one
    showing a prior test run is enough to refuse.
    """
    flag = Path(flag_path)
    if flag.exists():
        try:
            data = json.loads(flag.read_text())
            return True, (f"flag file exists ({flag}): test already ran "
                          f"(intent_id={data.get('intent_id')}, "
                          f"submitted_at={data.get('submitted_at_utc')}, "
                          f"status={data.get('status')})")
        except Exception:
            return True, f"flag file exists ({flag}) but is unreadable; refusing"
    existing = find_test_intent(store_path)
    if existing is not None:
        return True, (f"intent store already has a test intent "
                      f"(intent_id={existing['intent_id']}, "
                      f"status={existing['status']}, "
                      f"broker_order_id={existing.get('broker_order_id')})")
    return False, "no prior test run (no flag file, no test intent in the store)"


def _write_json(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2, default=str))


def run_once(cfg: TradingConfig, broker, guardian, manager: OrderManager | None, *,
             dry_run: bool, store_path: str | Path, flag_path: str | Path,
             record_dir: str | Path, now: datetime | None = None) -> dict:
    """Run the one-shot execution test once. Returns a structured result.

    `broker` is the DualBroker (real Alpaca or fake); `guardian` the
    Guardian from build_components; `manager` the OrderManager for
    `store_path` (None in dry-run — the dry-run path never touches
    the intent store, so it must not create the store file). `now` is
    an injectable clock (tests only).
    """
    now = now or datetime.now(timezone.utc)
    trading_day = now.astimezone(timezone.utc).date().isoformat()
    # The trading day is the date in the trading timezone.
    try:
        from zoneinfo import ZoneInfo
        trading_day = now.astimezone(ZoneInfo(cfg.run.timezone)).date().isoformat()
    except Exception:
        pass
    result: dict = {
        "test": "one_shot_execution_test_v1",
        "design_id": DESIGN_ID,
        "symbol": SYMBOL,
        "side": SIDE,
        "qty": QTY,
        "order_type": ORDER_TYPE,
        "mode": "dry_run" if dry_run else "live",
        "trading_day": trading_day,
        "started_at_utc": now.isoformat(),
        "outcome": None,
        "blocked_reason": None,
        "checks": {},
        "quote": None,
        "limit_price": None,
        "intent": None,
        "broker_order_id": None,
        "broker_status": None,
        "open_order_left": None,
        "position_left": None,
        "persisted_test_intents": count_test_intents(store_path),
        "receipt": "not_attempted",
        "timestamps": {},
    }

    # ---- Preflight: ALLOW_LIVE=0 + paper keys (deploy_check's gate).
    # The kill switch is checked here too (deploy_check does), and
    # re-checked as check 4 immediately before submitting.
    if cfg.live.enabled:
        result["outcome"] = "error"
        result["blocked_reason"] = "ALLOW_LIVE=1: live trading is enabled; refusing"
        return result
    leg = broker.paper
    if not _leg_enabled(leg):
        result["outcome"] = "error"
        result["blocked_reason"] = "paper leg is disabled (Alpaca paper keys missing)"
        return result

    # ---- One-shot guard (flag file + intent store). Read-only here.
    already, guard_reason = check_one_shot_guard(store_path, flag_path)
    result["checks"]["one_shot_guard"] = {
        "ok": not already, "detail": guard_reason,
    }
    if already:
        result["outcome"] = "already_ran"
        result["blocked_reason"] = guard_reason
        # Report the existing intent separately, alongside the client
        # order ID and Alpaca's independently observed order ID and
        # status — so a restart after a crash does not hide whether
        # Alpaca received anything. The intent's `attempts` is its
        # own field (persisted BEFORE the broker call); it does not
        # prove receipt. If attempts >= 1 with no broker_order_id,
        # receipt is unknown and the path is lookup only.
        existing = find_test_intent(store_path)
        if existing is not None:
            result["intent"] = {
                "intent_id": existing.get("intent_id"),
                "design_id": existing.get("design_id"),
                "trading_day": existing.get("trading_day"),
                "symbol": existing.get("symbol"),
                "account": existing.get("account"),
                "side": existing.get("side"),
                "qty": existing.get("qty"),
                "order_type": existing.get("order_type"),
                "limit_price": existing.get("limit_price"),
                "status": existing.get("status"),
                "broker_order_id": existing.get("broker_order_id"),
                "filled_qty": existing.get("filled_qty"),
                "attempts": existing.get("attempts"),
            }
            result["broker_order_id"] = existing.get("broker_order_id")
            result["broker_status"] = existing.get("status")
            result["receipt"] = _receipt(
                existing.get("broker_order_id"),
                existing.get("status"),
                existing.get("attempts"),
            )
        return result

    # ---- Check 1: paper endpoint reachable.
    ok, detail = check_paper_endpoint(cfg, leg)
    result["checks"]["paper_endpoint"] = {"ok": ok, "detail": detail}
    if not ok:
        result["outcome"] = "blocked"
        result["blocked_reason"] = f"check 1 (paper endpoint): {detail}"
        return result

    # ---- Check 2: fresh IEX quote.
    ok, quote_info, reason = check_fresh_quote(
        leg, SYMBOL, cfg.risk.max_quote_age_seconds, now=now)
    result["quote"] = quote_info
    result["checks"]["fresh_quote"] = {
        "ok": ok, "detail": reason or f"fresh (age {quote_info.get('age_seconds')}s)",
    }
    if not ok:
        result["outcome"] = "blocked"
        result["blocked_reason"] = f"check 2 (fresh quote): {reason}"
        return result

    midpoint = quote_info["midpoint"]
    limit_price = compute_limit_price(midpoint)
    result["limit_price"] = limit_price
    result["checks"]["limit_price_rule"] = {
        "ok": True,
        "detail": f"0.98 x midpoint ${midpoint:.4f} rounded down = ${limit_price:.2f}",
    }

    # ---- Check 3: buying power.
    ok, detail = check_buying_power(leg, QTY, limit_price)
    result["checks"]["buying_power"] = {"ok": ok, "detail": detail}
    if not ok:
        result["outcome"] = "blocked"
        result["blocked_reason"] = f"check 3 (buying power): {detail}"
        return result

    # ---- Check 4: kill switch (re-checked immediately before submitting).
    ok, detail = check_kill_switch(cfg)
    result["checks"]["kill_switch"] = {"ok": ok, "detail": detail}
    if not ok:
        result["outcome"] = "blocked"
        result["blocked_reason"] = f"check 4 (kill switch): {detail}"
        return result

    # ---- Build the intent (symbol + limit price recorded BEFORE sending).
    inputs = {
        "design": DESIGN_ID,
        "symbol": SYMBOL,
        "side": SIDE,
        "qty": QTY,
        "order_type": ORDER_TYPE,
        "limit_price": limit_price,
        "limit_factor": "0.98",
        "quote_bid": quote_info["bid"],
        "quote_ask": quote_info["ask"],
        "quote_timestamp": quote_info["quote_timestamp"],
        "trading_day": trading_day,
    }
    intent = build_intent(
        DESIGN_ID, trading_day, SYMBOL, SIDE, QTY, ORDER_TYPE,
        limit_price, compute_inputs_hash(inputs), account="paper",
    )
    result["intent"] = {
        "intent_id": intent["intent_id"],
        "design_id": intent["design_id"],
        "trading_day": intent["trading_day"],
        "symbol": intent["symbol"],
        "account": intent["account"],
        "side": intent["side"],
        "qty": intent["qty"],
        "order_type": intent["order_type"],
        "limit_price": intent["limit_price"],
        "inputs_hash": intent["inputs_hash"],
    }
    result["timestamps"]["decision"] = now.isoformat()

    # The order dict matches the strategy's shape exactly
    # ({"symbol","side","qty","order_type","limit_price"} — no "limit"
    # key; see the module docstring's Guardian note).
    order = {
        "symbol": SYMBOL,
        "side": SIDE,
        "qty": QTY,
        "order_type": ORDER_TYPE,
        "limit_price": limit_price,
    }

    if dry_run:
        # Dry run: validate (pure logic, no broker call) and record
        # what WOULD have been submitted. Never call guardian.submit
        # or the leg's submit; never insert the intent; never set the
        # flag. Zero adapter calls to Alpaca's order endpoint.
        positions = leg.positions() if hasattr(leg, "positions") else {}
        equity, _ = _account_state(leg)
        ok, reason = guardian.validate_order(
            order, last_price=midpoint, equity=equity or 0.0,
            positions={SYMBOL: {"notional": 0.0}},
        )
        result["checks"]["guardian_validate_order"] = {"ok": ok, "detail": reason}
        if not ok:
            result["outcome"] = "blocked"
            result["blocked_reason"] = f"guardian validate_order: {reason}"
            return result
        result["outcome"] = "would_submit"
        result["would_submit"] = order
        return result

    # ---- Live mode: the normal Guardian + order-manager path.
    # guardian.start_day() is the normal session-open step (it resets
    # the day's counters; a halt, if one existed, is kept).
    if manager is None:  # pragma: no cover - main() always builds it live
        result["outcome"] = "error"
        result["blocked_reason"] = "no OrderManager (live mode requires one)"
        return result
    try:
        guardian.start_day()
    except Exception:
        pass
    positions = leg.positions() if hasattr(leg, "positions") else {}
    equity, _ = _account_state(leg)
    ok, reason = guardian.validate_order(
        order, last_price=midpoint, equity=equity or 0.0,
        positions={SYMBOL: {"notional": 0.0}},
    )
    result["checks"]["guardian_validate_order"] = {"ok": ok, "detail": reason}
    if not ok:
        result["outcome"] = "blocked"
        result["blocked_reason"] = f"guardian validate_order: {reason}"
        return result

    submitted_at = datetime.now(timezone.utc)
    result["timestamps"]["submission"] = submitted_at.isoformat()
    broker_result = None
    submit_error = None
    try:
        broker_result = guardian.submit(
            order,
            lambda o, _intent=intent: _submit_paper_via_manager(o, _intent, manager, broker),
        )
    except Exception as exc:  # noqa: BLE001 - guardian.submit already catches; this is a belt
        submit_error = str(exc)

    # The submission attempt was made (the intent was inserted and
    # place_order_fn was called, or the attempt was recorded) — the
    # one-shot is consumed. Write the flag BEFORE reconciling, so a
    # crash during reconcile cannot authorize a second attempt.
    submitted_intent = manager.get_intent(intent["intent_id"])
    flag_record = {
        "test": "one_shot_execution_test_v1",
        "design_id": DESIGN_ID,
        "symbol": SYMBOL,
        "intent_id": intent["intent_id"],
        "trading_day": trading_day,
        "submitted_at_utc": submitted_at.isoformat(),
        "broker_order_id": (submitted_intent or {}).get("broker_order_id"),
        "status": (submitted_intent or {}).get("status"),
        "mode": "live",
    }
    _write_json(Path(flag_path), flag_record)
    result["flag_path"] = str(flag_path)
    # The submission attempt is now persisted (the intent is in the
    # store and the flag is written). Re-count from the store so the
    # record shows the durable post-run count of persisted test
    # intents (exact-once: at most 1). This count is the number of
    # persisted test intents — it does NOT prove Alpaca received the
    # order; only Alpaca's independently observed order ID does.
    result["persisted_test_intents"] = count_test_intents(store_path)

    # Reconcile-on-timeout: if the submit returned None (guardian
    # counted an error, or _submit_paper_via_manager raised
    # TimeoutError for an UNKNOWN intent), look the order up by
    # client order ID — lookup-only, NEVER resubmit.
    final_intent = submitted_intent
    if broker_result is None or (submitted_intent or {}).get("status") == "UNKNOWN":
        lookup_fn = getattr(leg, "get_by_client_order_id", None)
        if lookup_fn is not None and final_intent is not None:
            try:
                final_intent = manager.reconcile(
                    final_intent, lookup_fn=lookup_fn,
                    grace_seconds=0.0, max_polls=3, sleep_fn=lambda s: None,
                )
            except Exception as exc:  # noqa: BLE001 - reconcile must not mask the outcome
                submit_error = submit_error or str(exc)

    if final_intent is not None:
        result["broker_order_id"] = final_intent.get("broker_order_id")
        result["broker_status"] = final_intent.get("status")
        result["intent"]["status"] = final_intent.get("status")
        result["intent"]["broker_order_id"] = final_intent.get("broker_order_id")
        result["intent"]["filled_qty"] = final_intent.get("filled_qty")
        result["intent"]["attempts"] = final_intent.get("attempts")
        # Receipt is from Alpaca's independently observed order ID and
        # status ONLY. The intent's `attempts` is reported separately
        # (it is persisted before the broker call, so attempts == 1
        # with no broker_order_id means receipt is unknown — a crash
        # in between leaves no proof Alpaca received anything, and
        # the path is lookup only, never a resubmit).
        result["receipt"] = _receipt(
            final_intent.get("broker_order_id"),
            final_intent.get("status"),
            final_intent.get("attempts"),
        )
    result["timestamps"]["acknowledgment"] = datetime.now(timezone.utc).isoformat()
    if submit_error:
        result["submit_error"] = submit_error

    # Any open order or paper position left afterward (the report).
    try:
        open_orders = leg.open_orders() or []
        result["open_order_left"] = [
            o for o in open_orders if str(o.get("symbol")) == SYMBOL
        ]
    except Exception:
        result["open_order_left"] = None
    try:
        positions = leg.positions() or {}
        result["position_left"] = positions.get(SYMBOL)
    except Exception:
        result["position_left"] = None

    status = (final_intent or {}).get("status")
    if status in ("SUBMITTED", "PARTIALLY_FILLED", "FILLED", "DONE_FOR_DAY"):
        result["outcome"] = "submitted"
    elif status == "UNKNOWN":
        result["outcome"] = "unknown"
    elif status == "REJECTED":
        result["outcome"] = "rejected"
    elif status == "BLOCKED":
        result["outcome"] = "blocked"
        result["blocked_reason"] = (final_intent or {}).get("last_error") or "blocked by the order manager"
    else:
        result["outcome"] = "unknown"
        result["blocked_reason"] = f"unexpected intent status {status!r}"
    return result


def _exit_code(outcome: str) -> int:
    return {
        "submitted": EXIT_OK,
        "would_submit": EXIT_OK,
        "blocked": EXIT_BLOCKED,
        "already_ran": EXIT_ALREADY_RAN,
        "unknown": EXIT_UNKNOWN,
        "rejected": EXIT_OK,
        "error": EXIT_ERROR,
    }.get(outcome, EXIT_ERROR)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="run the checks + validation only; never submit")
    parser.add_argument("--broker", choices=("alpaca", "fake"), default="alpaca",
                        help="broker backend (default: alpaca paper)")
    parser.add_argument("--store", default=None,
                        help="intent store path (default: ORDER_STORE_PATH or ./order_intents.db)")
    parser.add_argument("--flag-path", default=None,
                        help="one-shot flag file (default: .cache/one_shot_execution_test.json)")
    parser.add_argument("--record-dir", default=None,
                        help="run-record dir (default: .cache/one_shot_execution_test)")
    args = parser.parse_args(argv)

    load_dotenv(str(REPO / ".env"))
    cfg = TradingConfig.from_env()
    cfg.ensure_paths()

    from main import build_components

    try:
        broker, guardian, _memory = build_components(cfg, broker_name=args.broker)
    except SystemExit as exc:
        print(f"error: cannot build the {args.broker} broker: {exc}", file=sys.stderr)
        return EXIT_ERROR

    store_path = args.store or os.environ.get("ORDER_STORE_PATH") or str(cfg.paths.order_store_path)
    flag_path = args.flag_path or str(FLAG_PATH)
    record_dir = Path(args.record_dir) if args.record_dir else RECORD_DIR

    # The manager owns the intent store. It is created ONLY in live
    # mode: the dry-run path never touches the intent store, so it
    # must not create the store file. The one-shot guard reads the
    # store directly (find_test_intent, read-only) and needs no manager.
    manager = None
    if not args.dry_run:
        manager = OrderManager(store_path)
    try:
        result = run_once(
            cfg, broker, guardian, manager,
            dry_run=args.dry_run,
            store_path=store_path,
            flag_path=flag_path,
            record_dir=record_dir,
        )
    finally:
        if manager is not None:
            manager.close()

    # Write the run record (the audit trail) for every outcome.
    record_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    record_path = record_dir / f"{result['trading_day']}_{result['mode']}_{stamp}.json"
    _write_json(record_path, result)
    result["record_path"] = str(record_path)

    print(json.dumps(result, indent=2, default=str))
    return _exit_code(result["outcome"])


if __name__ == "__main__":
    raise SystemExit(main())
