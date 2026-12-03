"""Reconcile one test intent's local fill ledger with the broker.

Read-only broker reads + local bookkeeping ONLY. NEVER submits,
cancels, or closes an order. The paper position is left as it is.
The intent's design_id is never touched, so the fill stays out of
strategy results.

Usage:
  python scripts/reconcile_one_shot_fill.py --intent-id <id>
      [--store path] [--broker alpaca|fake] [--confirm]
      [--readback path]

What it does:
  1. Reads the local intent + its fills (BEFORE).
  2. Looks the order up by client order ID on the broker
     (read-only GET).
  3. Reads the broker's position for the symbol (read-only GET)
     (BEFORE).
  4. Applies the broker's fill to the local store exactly once
     (OrderManager.apply_fill_update — deduped by fill_id, and a
     cumulative snapshot that does not advance the total is a
     no-op) and adopts the broker's status
     (OrderManager.adopt_lookup).
  5. Reads the local intent + its fills + the broker position
     (AFTER).
  6. Prints BEFORE and AFTER (broker order ID, status, filled
     quantity, average fill price, fill count, broker position
     qty) and whether a fill was recorded.

Without --confirm it reports only (broker read + local read, no
writes). Idempotent: a second run with the same broker state
records no additional fill (apply_fill_update returns
applied=False) and the intent's filled quantity and the broker
position are unchanged.

Safety: this script reconciles ONLY an execution-test intent
(design_id == "execution_test_v1"). Any other design_id is
refused. It never touches the strategy state, the guardian, or
the full reconcile() (which would flag the test position as
unexpected drift, because the strategy never expected it).

The fill timestamp is the broker's filled_at when it can be read
(raw order body, then the saved read-back file), else the time
the fill is applied. The source is reported.

Exit codes: 0 = local now matches the broker (or already did);
1 = the broker lookup failed / the order was not found / the
local record still does not match after applying; 2 = usage
error (unknown intent, wrong design_id, broker unavailable).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

DESIGN_ID = "execution_test_v1"
DEFAULT_READBACK = (
    Path.home()
    / "workspace/goals/agentic-stock-trading-system/hidden_files"
    / "one-shot-readback-2026-12-02-1620.json"
)


def _parse_iso_ts(value) -> float | None:
    """Parse an ISO-8601 timestamp to epoch seconds, or None."""
    if not value:
        return None
    try:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        return datetime.fromisoformat(text).timestamp()
    except (ValueError, TypeError):
        return None


def _fetch_filled_at(leg, broker_order_id: str,
                     readback_path: Path | None) -> tuple[float | None, str]:
    """The broker's filled_at for this order, as epoch seconds.

    Sources, in order: (1) a raw REST GET of the full order body
    (the leg's own _rest_json, the same pattern the one-shot
    runner's read-back uses); (2) the saved 4:20 p.m. read-back
    file (itself a broker read); (3) None (the caller falls back
    to the time the fill is applied). Returns (epoch, source).
    """
    rest = getattr(leg, "_rest_json", None)
    base = getattr(leg, "_base_url", None)
    if rest is not None and base:
        try:
            body = rest("GET", f"{base}/v2/orders/{broker_order_id}")
            if isinstance(body, dict) and body.get("filled_at"):
                epoch = _parse_iso_ts(body.get("filled_at"))
                if epoch is not None:
                    return epoch, "broker order body (raw REST GET)"
        except Exception:
            pass
    if readback_path is not None:
        try:
            data = json.loads(Path(readback_path).read_text())
            for key in ("by_broker_id", "all_orders"):
                entry = data.get(key)
                if isinstance(entry, dict):
                    entry = entry.get(broker_order_id)
                elif isinstance(entry, list):
                    entry = next(
                        (o for o in entry
                         if str(o.get("id")) == str(broker_order_id)),
                        None,
                    )
                else:
                    entry = None
                if isinstance(entry, dict) and entry.get("filled_at"):
                    epoch = _parse_iso_ts(entry.get("filled_at"))
                    if epoch is not None:
                        return epoch, f"saved read-back file ({readback_path.name})"
        except (OSError, ValueError):
            pass
    return None, "not available (fill applied at reconciliation time)"


def _broker_position_qty(leg, symbol: str) -> float | None:
    """The broker's current position qty for the symbol, or None."""
    try:
        positions = leg.positions() or {}
    except Exception:
        return None
    payload = positions.get(symbol)
    if payload is None:
        return 0.0
    try:
        return float(payload.get("qty", 0.0) or 0.0)
    except (TypeError, ValueError):
        return None


def _avg_fill_price(fills: list[dict]) -> float | None:
    """Quantity-weighted average fill price, or None when no fills."""
    total_qty = 0.0
    total_notional = 0.0
    for f in fills:
        try:
            qty = float(f.get("qty") or 0.0)
            price = float(f.get("price")) if f.get("price") is not None else None
        except (TypeError, ValueError):
            continue
        if qty <= 0 or price is None:
            continue
        total_qty += qty
        total_notional += qty * price
    if total_qty <= 0:
        return None
    return total_notional / total_qty


def reconcile_fill(manager, leg, intent_id: str,
                   readback_path: Path | None = None,
                   confirm: bool = True) -> dict:
    """Reconcile one execution-test intent with the broker.

    Returns a result dict with before/after local state, the
    broker's state, whether a fill was recorded, and the filled_at
    source. Raises KeyError for an unknown intent, ValueError for
    a non-test intent, and RuntimeError when the broker lookup
    fails or the order is not found.
    """
    from order_manager import OrderManager  # noqa: F401  (type hint only)

    intent = manager.get_intent(intent_id)
    if intent is None:
        raise KeyError(f"unknown intent {intent_id}")
    if str(intent.get("design_id")) != DESIGN_ID:
        raise ValueError(
            f"intent {intent_id} has design_id "
            f"{intent.get('design_id')!r}, not {DESIGN_ID!r}: refusing "
            "— this script reconciles only the execution-test intent"
        )
    symbol = str(intent.get("symbol"))
    account = str(intent.get("account") or "paper")
    before = manager.get_fill_state(intent_id)
    before_avg = _avg_fill_price(before["fills"])
    before_position = _broker_position_qty(leg, symbol)

    broker_order = leg.get_by_client_order_id(intent_id)
    if broker_order is None:
        raise RuntimeError(
            f"broker lookup by client_order_id {intent_id} returned "
            "nothing (order not found): refusing to change the local "
            "record — the broker is the source of truth and it has no "
            "order to reconcile against"
        )
    broker_id = str(broker_order.get("id") or broker_order.get("broker_order_id") or "")
    broker_status = str(broker_order.get("status") or "")
    try:
        broker_filled = float(broker_order.get("filled_qty") or 0.0)
    except (TypeError, ValueError):
        broker_filled = 0.0
    try:
        broker_avg = float(broker_order["filled_avg_price"]) \
            if broker_order.get("filled_avg_price") is not None else None
    except (TypeError, ValueError):
        broker_avg = None

    # The fill timestamp: the lookup's own filled_at first (the
    # broker's record), then a raw order-body read, then the saved
    # read-back file, else the time the fill is applied.
    filled_at_epoch = _parse_iso_ts(broker_order.get("filled_at"))
    if filled_at_epoch is not None:
        filled_at_source = "broker lookup (filled_at)"
    else:
        filled_at_epoch, filled_at_source = _fetch_filled_at(
            leg, broker_id, readback_path)
    fill_id = f"reconcile-{broker_id}" if broker_id else f"reconcile-{intent_id}"

    applied = False
    if not confirm:
        would_apply = broker_filled > float(before["filled_qty"])
        return {
            "intent_id": intent_id, "symbol": symbol, "account": account,
            "design_id": intent.get("design_id"),
            "broker_order_id": broker_id, "broker_status": broker_status,
            "broker_filled_qty": broker_filled, "broker_avg_price": broker_avg,
            "filled_at_epoch": filled_at_epoch, "filled_at_source": filled_at_source,
            "before": {"status": before["status"], "filled_qty": before["filled_qty"],
                       "fills": before["fills"], "avg_price": before_avg,
                       "broker_position_qty": before_position},
            "after": None, "fill_applied": False, "would_apply": would_apply,
            "fill_id": fill_id, "confirm": False,
        }

    if broker_filled > 0 and broker_avg is not None:
        applied, _filled, _remaining = manager.apply_fill_update(
            intent_id,
            {"fill_id": fill_id,
             "cumulative_filled_qty": broker_filled,
             "price": broker_avg,
             "broker_order_id": broker_id,
             "ts": filled_at_epoch},
        )
    manager.adopt_lookup(intent_id, broker_order)
    after = manager.get_fill_state(intent_id)
    after_avg = _avg_fill_price(after["fills"])
    after_position = _broker_position_qty(leg, symbol)
    return {
        "intent_id": intent_id, "symbol": symbol, "account": account,
        "design_id": intent.get("design_id"),
        "broker_order_id": broker_id, "broker_status": broker_status,
        "broker_filled_qty": broker_filled, "broker_avg_price": broker_avg,
        "filled_at_epoch": filled_at_epoch, "filled_at_source": filled_at_source,
        "before": {"status": before["status"], "filled_qty": before["filled_qty"],
                   "fills": before["fills"], "avg_price": before_avg,
                   "broker_position_qty": before_position},
        "after": {"status": after["status"], "filled_qty": after["filled_qty"],
                  "fills": after["fills"], "avg_price": after_avg,
                  "broker_position_qty": after_position},
        "fill_applied": applied, "would_apply": None,
        "fill_id": fill_id, "confirm": True,
    }


def _fmt_ts(epoch: float | None) -> str:
    if epoch is None:
        return "n/a"
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _build_broker(cfg, broker_name: str):
    """Build the broker (for the lookup + positions read only)."""
    if broker_name == "fake":
        fixture_dir = os.environ.get("ATS_FAKE_BROKER_DIR")
        if not fixture_dir:
            raise SystemExit("--broker fake requires ATS_FAKE_BROKER_DIR (fixture dir)")
        from fake_dual_broker import FakeDualBroker

        return FakeDualBroker(fixture_dir)
    from main import build_components

    broker, _guardian, _memory = build_components(cfg, broker_name)
    return broker


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Reconcile one execution-test intent's local fill "
                    "ledger with the broker. Broker reads + local "
                    "bookkeeping only; never submits, cancels, or "
                    "closes an order.")
    parser.add_argument("--store", default=None,
                        help="intent store path (default: ORDER_STORE_PATH or ./order_intents.db)")
    parser.add_argument("--broker", choices=("alpaca", "fake"), default="alpaca",
                        help="broker backend for the lookup (default: alpaca)")
    parser.add_argument("--intent-id", default="31c9a41f376655ed7db8830cfb8dfed2",
                        help="the test intent to reconcile")
    parser.add_argument("--readback", default=None,
                        help="saved broker read-back file for filled_at "
                             "(default: the Dec 2 4:20 p.m. read-back)")
    parser.add_argument("--confirm", action="store_true",
                        help="apply the reconciliation (without it, report only)")
    args = parser.parse_args(argv)

    from config import TradingConfig
    from order_manager import OrderManager

    store = args.store or os.environ.get("ORDER_STORE_PATH") or "./order_intents.db"
    manager = OrderManager(store)
    try:
        cfg = TradingConfig.from_env()
        try:
            broker = _build_broker(cfg, args.broker)
        except SystemExit as exc:
            print(f"error: cannot build the {args.broker} broker: {exc}", file=sys.stderr)
            return 2
        intent = manager.get_intent(args.intent_id)
        if intent is None:
            print(f"error: no intent {args.intent_id} in {store}", file=sys.stderr)
            return 2
        account = str(intent.get("account") or "paper")
        leg = getattr(broker, account, None)
        if leg is None:
            print(f"error: broker has no leg for account {account!r}", file=sys.stderr)
            return 2
        readback = Path(args.readback) if args.readback else DEFAULT_READBACK
        if not readback.is_file():
            readback = None
        try:
            result = reconcile_fill(manager, leg, args.intent_id,
                                    readback_path=readback, confirm=args.confirm)
        except (KeyError, ValueError, RuntimeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1

        b = result["before"]
        print(f"Intent {result['intent_id']} ({result['design_id']}, "
              f"{result['symbol']}, {result['account']})")
        print(f"Broker order ID: {result['broker_order_id']}")
        print(f"Broker status: {result['broker_status']}  "
              f"filled qty: {result['broker_filled_qty']}  "
              f"avg fill price: {result['broker_avg_price']}")
        print(f"Fill timestamp: {_fmt_ts(result['filled_at_epoch'])} "
              f"(source: {result['filled_at_source']})")
        print(f"BEFORE — local status: {b['status']}  filled qty: {b['filled_qty']}  "
              f"fills: {len(b['fills'])}  avg fill price: {b['avg_price']}  "
              f"broker position qty: {b['broker_position_qty']}")
        if not args.confirm:
            print(f"Would record fill {result['fill_id']} "
                  f"(cumulative {result['broker_filled_qty']} @ "
                  f"{result['broker_avg_price']}): "
                  f"{'yes' if result['would_apply'] else 'no — already recorded'}")
            print("No --confirm: reporting only, changed nothing. "
                  "Re-run with --confirm to apply it.")
            return 0
        a = result["after"]
        print(f"AFTER  — local status: {a['status']}  filled qty: {a['filled_qty']}  "
              f"fills: {len(a['fills'])}  avg fill price: {a['avg_price']}  "
              f"broker position qty: {a['broker_position_qty']}")
        if result["fill_applied"]:
            print(f"Fill recorded: {result['fill_id']} "
                  f"({result['broker_filled_qty']} @ {result['broker_avg_price']}).")
        else:
            print("No additional fill recorded (already in the ledger; "
                  "second pass is a no-op).")
        # Verify the local record now matches the broker.
        local = manager.get_intent(args.intent_id)
        ok = (str(local.get("status")) == "FILLED"
              and float(local.get("filled_qty") or 0.0) == result["broker_filled_qty"]
              and a["avg_price"] == result["broker_avg_price"])
        if not ok:
            print("error: local record does not match the broker after "
                  "reconciliation", file=sys.stderr)
            return 1
        print("Local intent ledger now agrees with Alpaca. "
              "No order submitted, cancelled, or closed; "
              "the paper position is unchanged.")
        return 0
    finally:
        manager.close()


if __name__ == "__main__":
    raise SystemExit(main())
