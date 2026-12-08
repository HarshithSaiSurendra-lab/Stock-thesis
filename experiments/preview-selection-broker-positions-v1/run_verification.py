"""Preview-selection broker-positions v1 — verification.

User-approved follow-up to preview-selection-archive-check-v1. The
production change records the paper-position snapshot sizing already
fetched in the local decision log's budget block:
``broker_positions_status`` plus ``broker_positions`` (a list of
{symbol, quantity, market_notional} on a confirmed fetch — empty
means confirmed empty — or null when unavailable / not requested).

This driver verifies with SYNTHETIC positions only:
  Run A: confirmed empty positions. The log must record status "ok"
    and an empty list.
  Run B: one pre-existing, untracked share of F while F is selected.
    The preview must skip F at sizing ("untracked existing broker
    position") and record F in broker_positions. A FRESH archive-only
    replay (bars + allowed decision-log fields including the new
    snapshot + preserved strategy_state.json + production code/config)
    must then reproduce BOTH the F skip and the exact proposed
    quantities for the remaining names. The preview's proposed
    orders are expected answers only, never replay inputs.
  Older log: with the broker_positions snapshot removed, quantities
    must be reported NOT REPRODUCIBLE — never assumed empty.

No reserved data, no live-account broker calls, no orders, no
strategy/gate changes, no tuning. Friday's review and January's
gate are unchanged.
"""

import json
import math
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

MAIN_REPO = Path("/home/hatch/workspace/stock-thesis")
RESEARCH_ROOT = Path(__file__).resolve().parent.parent.parent
REPLAY_DIR = RESEARCH_ROOT / "experiments" / "preview-selection-replay-v1"
ARCHIVE_DIR = RESEARCH_ROOT / "experiments" / "preview-selection-archive-check-v1"
OUT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPLAY_DIR))
sys.path.insert(0, str(ARCHIVE_DIR))
sys.path.insert(0, str(RESEARCH_ROOT))
sys.path.insert(0, str(MAIN_REPO))

import run_archive_check as ac  # noqa: E402
import run_replay as rr  # noqa: E402

from filters import volatility_scale  # noqa: E402
from guardian import Guardian, GuardianConfig  # noqa: E402
from strategy_runner import (  # noqa: E402
    StrategyState,
    _build_order,
    _position_payload_for_validation,
    _strategy_equity,
    _strategy_owned_symbols,
)

EXPECTED_RUN_A_ORDERS = [("F", "buy", 2), ("A", "buy", 3),
                         ("G", "buy", 3), ("D", "buy", 3)]
UNTRACKED_REASON = (
    "untracked existing broker position; "
    "not mixing strategy and manual lots")


def seed_untracked_f(fixture_dir):
    """Seed the fixture broker with one filled, untracked share of F.

    The fake broker derives positions from filled orders in
    broker_state.json. This synthetic order is not in the strategy
    state (open_entries holds only E), so sizing must treat F as an
    untracked existing broker position. Status "filled" keeps it out
    of open_orders (no reservation); filled_qty 1 makes it a holding.
    """
    state = {
        "seq": 1,
        "orders": {
            "synthetic-untracked-f": {
                "id": "fake-0001",
                "client_order_id": "synthetic-untracked-f",
                "symbol": "F",
                "side": "buy",
                "qty": 1.0,
                "order_type": "market",
                "limit_price": None,
                "status": "filled",
                "filled_qty": 1.0,
                "filled_avg_price": 120.0,
            }
        },
        "visibility_counts": {},
        "drop_next_response": False,
        "submit_calls": 0,
        "live_submit_calls": 0,
        "live_calls": {},
        "trail_calls": [],
        "stops": {},
        "trail_seq": 0,
        "fill_during_cancel": {},
        "fail_next_submit": False,
        "stop_cap_disabled": False,
        "drop_next_stop_cancel": False,
        "stop_elect_during_submit": {},
        "hidden_stop_coids": [],
    }
    (Path(fixture_dir) / "broker_state.json").write_text(
        json.dumps(state, indent=2))


def run_preview_variant(tmp, sess, *, untracked_f):
    """One actual dry-run preview on the synthetic pass-day fixture."""
    label = "run-b" if untracked_f else "run-a"
    fixture_dir = tmp / f"fixture-{label}"
    home = tmp / f"home-{label}"
    home.mkdir(parents=True)
    rr.write_fixture(fixture_dir, sess, None)
    if untracked_f:
        seed_untracked_f(fixture_dir)
    preview = rr.run_actual_preview(fixture_dir, home, sess)
    return fixture_dir, home, preview


def sizing_replay_from_archive(archive, candidate_stage, home_fresh):
    """Fresh sizing replay from preserved artifacts only.

    Inputs: the archive (bars, allowed decision-log fields including
    budget.broker_positions, preserved strategy_state.json), the
    candidate stage's archive-derived candidates/selected, and
    production code/config defaults. The preview's proposed orders
    and skip reasons are NOT inputs.

    If the broker_positions snapshot is absent or not confirmed
    (status != "ok"), quantities are NOT REPRODUCIBLE: this function
    refuses to assume an empty account and returns no orders.
    """
    allowed = archive["log_allowed"]
    budget = allowed.get("budget") or {}
    status = budget.get("broker_positions_status")
    snapshot = budget.get("broker_positions")
    if status != "ok" or not isinstance(snapshot, list):
        return {
            "quantities_reproducible": False,
            "reason": (
                "broker_positions snapshot absent or not confirmed "
                f"(status={status!r}); quantities not reproducible "
                "rather than assuming an empty account"),
            "orders": None,
            "sizing_skips": None,
        }

    home_fresh = Path(home_fresh)
    home_fresh.mkdir(parents=True, exist_ok=True)
    cfg = ac._archive_cfg(home_fresh)
    cfg.ensure_paths()
    decision_time = datetime.fromisoformat(
        allowed["data_freshness"]["evaluated_at"])
    if decision_time.tzinfo is None:
        decision_time = decision_time.replace(tzinfo=timezone.utc)

    state = StrategyState(**{
        k: v for k, v in archive["state"].items()
        if k in StrategyState.__dataclass_fields__})
    state.start_day(allowed["date"])

    # Broker positions from the preserved snapshot ONLY.
    paper_positions = {
        str(p["symbol"]): {
            "qty": float(p["quantity"]),
            "notional": float(p["market_notional"]),
        }
        for p in snapshot
    }
    strategy_symbols = _strategy_owned_symbols(state)
    account_equity = float(budget["account_equity"])
    equity = _strategy_equity(cfg, account_equity)
    # Existing notional recomputed from raw preserved inputs: the
    # snapshot's strategy-symbol positions plus the budget block's
    # recorded open-buy reservations.
    existing_position_notional = sum(
        abs(p["notional"]) for sym, p in paper_positions.items()
        if sym in strategy_symbols)
    reservation_total = float(budget["open_buy_reservations"])
    existing_notional = existing_position_notional + reservation_total
    max_deployed = equity * cfg.sizing.max_deployed_pct
    remaining_budget = max(0.0, max_deployed - existing_notional)
    blocked_symbols = set(state.open_entries) | set(paper_positions)
    selected = candidate_stage["selected"]
    eligible_new_count = len(
        [s for s in selected if s not in blocked_symbols])
    target_notional = remaining_budget / max(eligible_new_count, 1)

    candidates = {c["symbol"]: c for c in candidate_stage["candidates"]}
    snap_by_symbol = {
        e["symbol"]: e
        for e in (allowed.get("quote_snapshot") or {}).get("symbols", [])}
    guardian = Guardian(
        GuardianConfig(
            kill_switch_path=cfg.paths.kill_switch_path,
            state_path=cfg.paths.guardian_state_path,
            alert_log_path=cfg.paths.alert_log_path,
            max_position_pct=cfg.sizing.max_position_pct,
        ),
        get_account=lambda: {"equity": equity},
        last_data_ts=lambda: decision_time.timestamp(),
        alerter=None,
    )

    orders, sizing_skips = [], []
    for symbol in selected:
        if symbol in state.open_entries:
            sizing_skips.append({"symbol": symbol, "stage": "sizing",
                                 "reason": "already open"})
            continue
        if symbol in paper_positions:
            sizing_skips.append({"symbol": symbol, "stage": "sizing",
                                 "reason": UNTRACKED_REASON})
            continue
        cand = candidates[symbol]
        entry = snap_by_symbol[symbol]
        bid, ask = float(entry["bid"]), float(entry["ask"])
        quote = {"bid": bid, "ask": ask, "spread": ask - bid,
                 "timestamp": entry.get("quote_timestamp")}
        # _quote_with_spread_pct equivalent for the order builder:
        # spread_pct from the preserved bid/ask.
        quote["spread_pct"] = (ask - bid) / ((ask + bid) / 2.0)
        price_for_sizing = ask
        capped_notional = min(target_notional,
                              equity * cfg.sizing.max_position_pct)
        vol_scale = volatility_scale(float(cand["rvol_20"]), cfg)
        capped_notional *= vol_scale
        qty = max(0, math.floor(
            capped_notional / max(price_for_sizing, 0.01)))
        if qty <= 0:
            sizing_skips.append({
                "symbol": symbol, "stage": "sizing",
                "reason": "calculated whole-share quantity is zero",
                "price": round(price_for_sizing, 2),
                "target_notional": round(capped_notional, 2)})
            continue
        side = "buy" if cand["direction"] in {"strong_up", "mild_up"} else "sell"
        order = _build_order(symbol, side, qty, quote,
                             cand["direction"], cfg)
        paper_ok, paper_reason = guardian.validate_order(
            order, last_price=price_for_sizing, equity=equity,
            positions=_position_payload_for_validation(
                paper_positions, strategy_symbols | {symbol}))
        live_ok, live_reason = guardian.validate_order(
            order, last_price=price_for_sizing, equity=equity,
            positions=_position_payload_for_validation(
                {}, strategy_symbols | {symbol}))
        if not paper_ok or not live_ok:
            sizing_skips.append({
                "symbol": symbol, "stage": "guardian",
                "reason": f"paper={paper_reason}; live={live_reason}",
                "intended_notional": round(qty * price_for_sizing, 2)})
            continue
        orders.append({
            "symbol": symbol, "side": order.get("side"),
            "qty": order.get("qty"),
            "order_type": order.get("order_type"),
            "limit_price": order.get("limit_price"),
        })

    return {
        "quantities_reproducible": True,
        "orders": orders,
        "sizing_skips": sizing_skips,
        "sizing_inputs": {
            "broker_positions_status": status,
            "broker_positions": snapshot,
            "account_equity": account_equity,
            "sizing_equity": equity,
            "existing_position_notional": round(
                existing_position_notional, 2),
            "open_buy_reservations": reservation_total,
            "existing_notional_recomputed": round(existing_notional, 2),
            "existing_notional_logged": budget.get("existing_notional"),
            "max_deployed": round(max_deployed, 2),
            "remaining_budget": round(remaining_budget, 2),
            "eligible_new_count": eligible_new_count,
            "target_notional": round(target_notional, 2),
        },
    }


def orders_simple(log):
    return [(o["symbol"], o["side"], o["qty"])
            for o in ac.expected_from_log(log)["new_orders"]]


def main():
    sess = rr.nyse_sessions()
    trace_day = sess[-1].date().isoformat()
    print(f"trace day (latest completed session): {trace_day}")
    out = {
        "check": "preview-selection-broker-positions-v1",
        "synthetic": True,
        "trace_day": trace_day,
        "trace_day_note": (
            "Existing synthetic pass-day fixture from "
            "preview-selection-replay-v1 (8 symbols A-H + SPY, regime "
            "passes, C/D tie, E already open), re-dated to the latest "
            "completed NYSE session. Synthetic positions only; no "
            "real data, no reserved data, no live-account calls."),
        "assertions_passed": False,
    }

    with tempfile.TemporaryDirectory(
            prefix="preview-broker-positions-") as tmp:
        tmp = Path(tmp)

        # --- Run A: confirmed empty positions.
        _, _, preview_a = run_preview_variant(tmp, sess, untracked_f=False)
        log_a = preview_a["decision_log"]
        budget_a = log_a["budget"]
        orders_a = orders_simple(log_a)
        assert log_a["status"] == "dry_run"
        assert budget_a["broker_positions_status"] == "ok", budget_a
        assert budget_a["broker_positions"] == [], budget_a
        assert orders_a == EXPECTED_RUN_A_ORDERS, orders_a
        out["run_a_confirmed_empty"] = {
            "status": log_a["status"],
            "broker_positions_status": budget_a["broker_positions_status"],
            "broker_positions": budget_a["broker_positions"],
            "orders": [list(o) for o in orders_a],
            "verdict": True,
        }

        # --- Run B: one untracked share of F while F is selected.
        fixture_b, home_b, preview_b = run_preview_variant(
            tmp, sess, untracked_f=True)
        log_b = preview_b["decision_log"]
        budget_b = log_b["budget"]
        expected_b = ac.expected_from_log(log_b)
        orders_b = orders_simple(log_b)
        assert log_b["status"] == "dry_run"
        assert log_b["selected"] == ["F", "A", "E", "G", "D"], log_b["selected"]
        assert budget_b["broker_positions_status"] == "ok", budget_b
        assert budget_b["broker_positions"] == [
            {"symbol": "F", "quantity": 1.0, "market_notional": 120.0}
        ], budget_b
        assert expected_b["skip_reasons"].get("F") == {
            "stage": "sizing", "reason": UNTRACKED_REASON}, expected_b
        assert expected_b["skip_reasons"].get("E") == {
            "stage": "sizing", "reason": "already open"}, expected_b
        assert [o[0] for o in orders_b] == ["A", "G", "D"], orders_b
        out["run_b_untracked_f"] = {
            "status": log_b["status"],
            "selected": log_b["selected"],
            "broker_positions_status": budget_b["broker_positions_status"],
            "broker_positions": budget_b["broker_positions"],
            "expected_orders": [list(o) for o in orders_b],
            "expected_skip_reasons": expected_b["skip_reasons"],
            "verdict": True,
        }

        # --- Fresh archive-only replay for Run B.
        # Archive = bars (bar-cache stand-in) + allowed decision-log
        # fields (including budget.broker_positions) + preserved
        # strategy_state.json. Expected answers are never inputs.
        bars = ac.load_bar_cache(fixture_b)
        allowed = ac.extract_allowed(log_b)
        archive = {"bars": bars, "log_allowed": allowed,
                   "state": preview_b["state_after"]}
        candidate_stage = ac.run_archive_replay(
            archive, tmp / "home-fresh-candidates")
        assert candidate_stage["selected"] == log_b["selected"]
        replay = sizing_replay_from_archive(
            archive, candidate_stage, tmp / "home-fresh-sizing")
        assert replay["quantities_reproducible"] is True, replay
        replay_orders = [(o["symbol"], o["side"], o["qty"])
                         for o in replay["orders"]]
        replay_skips = {s["symbol"]: {"stage": s["stage"],
                                      "reason": s["reason"]}
                        for s in replay["sizing_skips"]}
        assert replay_orders == orders_b, (replay_orders, orders_b)
        assert replay_skips.get("F") == {
            "stage": "sizing", "reason": UNTRACKED_REASON}, replay_skips
        assert replay_skips.get("E") == {
            "stage": "sizing", "reason": "already open"}, replay_skips
        assert (replay["sizing_inputs"]["existing_notional_recomputed"]
                == replay["sizing_inputs"]["existing_notional_logged"])
        out["archive_only_replay_run_b"] = {
            "reproduced_f_skip": True,
            "reproduced_quantities": True,
            "produced_orders": [list(o) for o in replay_orders],
            "expected_orders": [list(o) for o in orders_b],
            "produced_sizing_skips": replay_skips,
            "sizing_inputs": replay["sizing_inputs"],
            "verdict": True,
        }

        # --- Older log: snapshot removed -> not reproducible.
        allowed_old = json.loads(json.dumps(allowed))
        for key in ("broker_positions", "broker_positions_status",
                    "broker_positions_reason"):
            allowed_old["budget"].pop(key, None)
        archive_old = {"bars": bars, "log_allowed": allowed_old,
                       "state": preview_b["state_after"]}
        older = sizing_replay_from_archive(
            archive_old, candidate_stage, tmp / "home-fresh-older")
        assert older["quantities_reproducible"] is False, older
        assert older["orders"] is None, older
        out["older_log_without_snapshot"] = {
            "quantities_reproducible": False,
            "orders": None,
            "reason": older["reason"],
            "verdict": True,
        }

    out["assertions_passed"] = True
    (OUT_DIR / "preview-selection-broker-positions-v1.json").write_text(
        json.dumps(out, indent=2, default=str))
    print(json.dumps({
        "trace_day": trace_day,
        "run_a_confirmed_empty": True,
        "run_b_untracked_f": True,
        "archive_only_replay_run_b": True,
        "older_log_not_reproducible": True,
        "assertions_passed": True,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
