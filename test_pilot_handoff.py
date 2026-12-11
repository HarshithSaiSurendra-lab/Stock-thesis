import hashlib
import json

import pytest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fake_dual_broker import FakeDualBroker
from guardian import Guardian, GuardianConfig
from order_manager import OrderManager
from pilot_handoff import (FreezeRefused, FrozenDecision, MorningHandoff,
                           PilotBounds, PilotStore, evidence_from_decision_log,
                           evidence_record, freeze_from_preview)

NOW = datetime(2026, 12, 14, 14, 35, tzinfo=timezone.utc)


def make_env(tmp_path, *, positions_failure=None, drop=False, kill=False,
             guardian_notional=1000.0):
    fixture = tmp_path / "fixture"
    fixture.mkdir(parents=True)
    (fixture / "bars.json").write_text(json.dumps({"AAA": {
        "index": ["2026-12-11"], "open": [100], "high": [101],
        "low": [99], "close": [100], "volume": [1000000]}}))
    (fixture / "quotes.json").write_text(json.dumps(
        {"AAA": {"bid_offset": -0.05, "ask_offset": 0.05}}))
    config = {"paper_equity": 100000.0, "drop_next_response": drop}
    if positions_failure:
        config["positions_failure"] = positions_failure
    (fixture / "broker_config.json").write_text(json.dumps(config))
    broker = FakeDualBroker(fixture)
    # Fake quote timestamps are generated at call time; align test clock.
    clock = {"now": datetime.now(timezone.utc)}
    cfg = GuardianConfig(kill_switch_path=str(tmp_path / "KILL_SWITCH"),
                         state_path=str(tmp_path / "guardian.json"),
                         alert_log_path=str(tmp_path / "alerts.log"),
                         max_order_notional=guardian_notional)
    if kill:
        Path(cfg.kill_switch_path).touch()
    guardian = Guardian(cfg, get_account=lambda: {"equity": 100000.0},
                        last_data_ts=lambda: clock["now"].timestamp())
    store = PilotStore(tmp_path / "pilot.db")
    manager = OrderManager(tmp_path / "intents.db")
    handoff = MorningHandoff(store=store, broker_leg=broker.paper,
                             guardian=guardian, order_manager=manager,
                             allow_live=lambda: "0",
                             now_fn=lambda: clock["now"])
    return broker, store, manager, handoff, clock


def freeze(store, target="2026-12-14"):
    decision = FrozenDecision.create(
        decision_timestamp="2026-12-11T21:15:00Z", target_session=target,
        symbol="AAA", side="buy", proposed_qty=7,
        source_log=".cache/decision_logs/example.json",
        source_receipt=".cache/decision_logs/scheduled_preview_receipts/2026-12-11.json",
        trail_percent=8.0)
    return store.freeze(decision)


def test_eligible_submits_once_and_second_consume_refused(tmp_path):
    broker, store, manager, handoff, _ = make_env(tmp_path)
    decision = freeze(store)
    first = handoff.run("2026-12-14", decision.decision_id)
    second = handoff.run("2026-12-14", decision.decision_id)
    assert first["outcome"] == "submitted_unfilled"
    assert first["pilot_qty"] == 1.0
    assert first["final_reconciliation"]["reconciled"] is True
    assert second["outcome"] == "unsafe_to_submit"
    assert broker._store.submit_calls == 1
    assert broker._store.live_submit_calls == 0


def test_blocked_no_signal_evidence_no_order(tmp_path):
    broker, store, manager, handoff, _ = make_env(tmp_path)
    rec = handoff.run("2026-12-14", None)
    assert rec["outcome"] == "no_signal"
    assert rec["selection_reached"] is False
    assert broker._store.submit_calls == 0


def test_positions_unavailable_unsafe_zero_submits(tmp_path):
    broker, store, manager, handoff, _ = make_env(
        tmp_path, positions_failure="unavailable")
    decision = freeze(store)
    rec = handoff.run("2026-12-14", decision.decision_id)
    assert rec["outcome"] == "unsafe_to_submit"
    assert rec["stop_stage"] == "positions"
    assert broker._store.submit_calls == 0


def test_kill_switch_and_guardian_cap_unsafe(tmp_path):
    broker, store, manager, handoff, _ = make_env(tmp_path / "kill", kill=True)
    rec = handoff.run("2026-12-14", freeze(store).decision_id)
    assert rec["stop_stage"] == "kill_switch"
    assert broker._store.submit_calls == 0

    broker, store, manager, handoff, _ = make_env(
        tmp_path / "cap", guardian_notional=50.0)
    rec = handoff.run("2026-12-14", freeze(store).decision_id)
    assert rec["outcome"] == "unsafe_to_submit"
    assert rec["stop_stage"] == "guardian"
    assert broker._store.submit_calls == 0


def test_stale_quote_unsafe(tmp_path):
    broker, store, manager, handoff, clock = make_env(tmp_path)
    original = broker.paper.latest_quote
    broker.paper.latest_quote = lambda symbol: {
        **original(symbol),
        "timestamp": (clock["now"] - timedelta(seconds=121)).isoformat()}
    rec = handoff.run("2026-12-14", freeze(store).decision_id)
    assert rec["stop_stage"] == "quote"
    assert broker._store.submit_calls == 0


def test_timeout_reconciles_by_client_order_id_never_resubmits(tmp_path):
    broker, store, manager, handoff, _ = make_env(tmp_path, drop=True)
    decision = freeze(store)
    rec = handoff.run("2026-12-14", decision.decision_id)
    # OrderManager lookup finds the accepted fake order after dropped response.
    assert rec["outcome"] == "submitted_unfilled"
    assert broker._store.submit_calls == 1
    again = handoff.run("2026-12-14", decision.decision_id)
    readback = handoff.reconcile_consumed(decision.decision_id,
                                          rec["client_order_id"])
    assert again["outcome"] == "unsafe_to_submit"
    assert readback["reconciled"] is True
    assert broker._store.submit_calls == 1


def test_evidence_from_existing_blocked_log(tmp_path):
    log = tmp_path / "log.json"
    receipt = tmp_path / "receipt.json"
    log.write_text(json.dumps({"date": "2026-12-09", "status": "regime_blocked",
                               "orders": [], "regime": {"reason": "blocked"}}))
    receipt.write_text(json.dumps({"date": "2026-12-09"}))
    rec = evidence_from_decision_log(log, receipt)
    assert rec["outcome"] == "no_signal"
    assert rec["selection_reached"] is False
    assert rec["broker_call_made"] is False


def write_preview(tmp_path, *, status="dry_run", regime_ok=True,
                  selected=("AAA", "BBB"), orders=None,
                  receipt_log_path=None, day="2026-12-11"):
    if orders is None:
        orders = [
            {"symbol": "AAA", "direction": "strong_up", "decision_score": 14.0,
             "trail_percent": 8.0, "dry_run": True,
             "order": {"symbol": "AAA", "side": "buy", "qty": 7,
                       "order_type": "limit", "limit_price": 100.05}},
            {"symbol": "BBB", "direction": "mild_up", "decision_score": 13.0,
             "trail_percent": 9.0, "dry_run": True,
             "order": {"symbol": "BBB", "side": "buy", "qty": 3,
                       "order_type": "market"}},
        ]
    tmp_path.mkdir(parents=True, exist_ok=True)
    log = tmp_path / f"{day}_{status}_20261211T211500Z.json"
    receipt = tmp_path / f"{day}.json"
    log.write_text(json.dumps({
        "date": day, "status": status,
        "regime": {"ok": regime_ok, "reason": "ok" if regime_ok else "blocked"},
        "universe": {"version": "904841e3ffef"},
        "selected": list(selected), "candidates": [], "orders": orders}))
    receipt.write_text(json.dumps({
        "date": day, "decision_log_path": receipt_log_path or str(log),
        "decision_log_name": log.name, "recorded_at": "2026-12-11T21:15:00Z",
        "run_id": "20261211T211031Z", "status": status,
        "universe_version": "904841e3ffef", "source": "scheduled_preview"}))
    return log, receipt


def test_freeze_adapter_synthetic_pass_day_top_buy_capped_and_duplicate_refused(tmp_path):
    store = PilotStore(tmp_path / "pilot.db")
    log, receipt = write_preview(tmp_path)
    decision = freeze_from_preview(
        store, log, receipt, "2026-12-14",
        now=datetime(2026, 12, 11, 21, 20, tzinfo=timezone.utc))
    assert decision.symbol == "AAA"
    assert decision.proposed_qty == 7
    assert decision.pilot_qty == 1.0
    assert decision.trail_percent == 8.0
    assert decision.decision_timestamp == "2026-12-11T21:15:00Z"
    assert decision.source_log == str(log.resolve())
    assert decision.source_receipt == str(receipt.resolve())
    assert decision.source_log_sha256 == hashlib.sha256(log.read_bytes()).hexdigest()
    assert decision.source_receipt_sha256 == hashlib.sha256(receipt.read_bytes()).hexdigest()
    with pytest.raises(FreezeRefused, match="duplicate freeze"):
        freeze_from_preview(store, log, receipt, "2026-12-14",
                            now=datetime(2026, 12, 11, 21, 21, tzinfo=timezone.utc))


def test_freeze_adapter_blocked_log_no_freeze(tmp_path):
    store = PilotStore(tmp_path / "pilot.db")
    log, receipt = write_preview(tmp_path, status="regime_blocked",
                                 regime_ok=False, selected=(), orders=[])
    with pytest.raises(FreezeRefused, match="regime-blocked"):
        freeze_from_preview(store, log, receipt, "2026-12-14",
                            now=datetime(2026, 12, 11, 21, 20, tzinfo=timezone.utc))
    assert store.conn.execute("SELECT COUNT(*) FROM frozen_decisions").fetchone()[0] == 0


@pytest.mark.parametrize("kwargs,target,match", [
    ({"receipt_log_path": "/tmp/other.json"}, "2026-12-14", "does not match"),
    ({}, "2026-12-15", "stale decision"),
    ({"orders": []}, "2026-12-14", "no orders"),
    ({"selected": ("AAA",), "orders": [
        {"symbol": "AAA", "direction": "strong_down", "trail_percent": 8.0,
         "order": {"symbol": "AAA", "side": "sell", "qty": 7,
                   "order_type": "market"}}]},
     "2026-12-14", "sell/short-only"),
])
def test_freeze_adapter_refusals(tmp_path, kwargs, target, match):
    store = PilotStore(tmp_path / "pilot.db")
    log, receipt = write_preview(tmp_path, **kwargs)
    with pytest.raises(FreezeRefused, match=match):
        freeze_from_preview(store, log, receipt, target,
                            now=datetime(2026, 12, 11, 21, 20, tzinfo=timezone.utc))
    assert store.conn.execute("SELECT COUNT(*) FROM frozen_decisions").fetchone()[0] == 0


def test_protective_stop_after_confirmed_fill_no_duplicate_and_cancel_confirm(tmp_path):
    broker, store, manager, handoff, _ = make_env(tmp_path)
    decision = freeze(store)
    rec = handoff.run("2026-12-14", decision.decision_id)
    entry_coid = rec["client_order_id"]
    before = handoff.attach_protective_stop(decision.decision_id, entry_coid)
    assert before["status"] == "refused_fill_unconfirmed"
    assert broker._store.trail_calls == []

    broker._store.fill(entry_coid, "fill-1", 1.0, 100.05)
    attached = handoff.attach_protective_stop(decision.decision_id, entry_coid)
    assert attached["status"] == "attached_confirmed"
    assert attached["stop_client_order_id"] == f"{entry_coid}-trail"
    assert attached["qty"] == 1.0
    assert len(broker._store.trail_calls) == 1

    again = handoff.attach_protective_stop(decision.decision_id, entry_coid)
    assert again["status"] == "attached_confirmed"
    assert again["already_attached"] is True
    assert len(broker._store.trail_calls) == 1

    cancelled = handoff.cancel_protective_stop(decision.decision_id)
    assert cancelled["status"] == "cancelled_confirmed"
    assert cancelled["confirmed"] is True
    cancelled_again = handoff.cancel_protective_stop(decision.decision_id)
    assert cancelled_again["confirmed"] is True
    assert cancelled_again["cancel_called"] is False
    assert broker._store.live_submit_calls == 0


def test_protective_stop_ambiguous_attach_never_blindly_retries(tmp_path):
    broker, store, manager, handoff, _ = make_env(tmp_path)
    decision = freeze(store)
    rec = handoff.run("2026-12-14", decision.decision_id)
    broker._store.fill(rec["client_order_id"], "fill-1", 1.0, 100.05)
    calls = {"n": 0}
    def ambiguous_attach(*args, **kwargs):
        calls["n"] += 1
        return None
    broker.paper.attach_trailing_stop = ambiguous_attach
    first = handoff.attach_protective_stop(decision.decision_id, rec["client_order_id"])
    second = handoff.attach_protective_stop(decision.decision_id, rec["client_order_id"])
    assert first["status"] == "attach_unconfirmed"
    assert second["status"] == "attach_unconfirmed"
    assert calls["n"] == 1


# --- Delayed-fill trace: morning submits unfilled, fill lands later ---
def _restart_handoff(broker, store, manager, guardian, clock):
    return MorningHandoff(store=store, broker_leg=broker.paper,
                          guardian=guardian, order_manager=manager,
                          allow_live=lambda: "0", now_fn=lambda: clock["now"])


def test_delayed_fill_trace_monitor_detects_and_confirms_stop(tmp_path):
    broker, store, manager, handoff, clock = make_env(tmp_path)
    decision = freeze(store)
    submitted = handoff.run("2026-12-14", decision.decision_id)
    assert submitted["outcome"] == "submitted_unfilled"
    coid = submitted["client_order_id"]
    # Morning job has exited; nothing watches the order until read-back.
    still_open = handoff.monitor_open_order(
        decision.decision_id, coid, check_label="ats-pilot-readback-16:35")
    assert still_open["monitor_status"] == "still_open_unfilled"
    assert still_open["stop_confirmed"] is False
    assert len(broker._store.trail_calls) == 0
    # Fill lands later in the session; advance the clock to 16:35 ET.
    broker._store.fill(coid, "fill-late-1", 1.0, 100.05)
    # 16:35 ET is 7h after the 09:35 ET morning submission.
    clock["now"] = clock["now"] + timedelta(hours=7)
    restarted = _restart_handoff(broker, store, manager, handoff.guardian, clock)
    detected = restarted.monitor_open_order(
        decision.decision_id, coid, check_label="ats-pilot-readback-16:35")
    assert detected["monitor_status"] == "filled_stop_confirmed"
    assert detected["stop_confirmed"] is True
    assert detected["filled_qty"] == 1.0 and detected["held_qty"] == 1.0
    assert detected["stop_qty"] == 1.0
    assert detected["detection_latency_seconds"] == pytest.approx(7 * 3600, abs=120)
    assert len(broker._store.trail_calls) == 1
    assert broker._store.submit_calls == 1
    # Restart the monitor again: idempotent, no second attach.
    again = restarted.monitor_open_order(
        decision.decision_id, coid, check_label="ats-pilot-readback-16:35")
    assert again["monitor_status"] == "filled_stop_confirmed"
    assert len(broker._store.trail_calls) == 1
    assert broker._store.submit_calls == 1


def test_delayed_fill_expired_unfilled_no_stop(tmp_path):
    broker, store, manager, handoff, clock = make_env(tmp_path)
    decision = freeze(store)
    submitted = handoff.run("2026-12-14", decision.decision_id)
    broker._store.expire(submitted["client_order_id"])
    clock["now"] = clock["now"] + timedelta(hours=7)
    result = handoff.monitor_open_order(
        decision.decision_id, submitted["client_order_id"])
    assert result["monitor_status"] == "expired_unfilled"
    assert result["stop_confirmed"] is False
    assert len(broker._store.trail_calls) == 0


def test_ambiguous_stop_ack_never_retried(tmp_path):
    broker, store, manager, handoff, clock = make_env(tmp_path)
    decision = freeze(store)
    submitted = handoff.run("2026-12-14", decision.decision_id)
    coid = submitted["client_order_id"]
    broker._store.fill(coid, "fill-ambig-1", 1.0, 100.05)
    attempts = []
    real_attach = broker.paper.attach_trailing_stop

    def drop_attach(symbol, qty, trail_pct, client_order_id=None):
        # Broker accepts (returns a stop) but the stop never appears
        # in lookup/open orders: an ambiguous acknowledgment.
        attempts.append(client_order_id)
        return {"id": "ghost", "client_order_id": client_order_id,
                "symbol": symbol, "trail_pct": trail_pct}

    broker.paper.attach_trailing_stop = drop_attach
    clock["now"] = clock["now"] + timedelta(hours=7)
    first = handoff.monitor_open_order(decision.decision_id, coid)
    assert first["monitor_status"] == "filled_stop_unconfirmed"
    assert first["stop_confirmed"] is False
    assert len(attempts) == 1
    restarted = _restart_handoff(broker, store, manager, handoff.guardian, clock)
    second = restarted.monitor_open_order(decision.decision_id, coid)
    assert second["monitor_status"] == "filled_stop_unconfirmed"
    assert len(attempts) == 1  # no blind retry after ambiguity
    broker.paper.attach_trailing_stop = real_attach


def test_cap_is_cumulative_working_buy_counts_at_submission(tmp_path):
    broker, store, manager, handoff, clock = make_env(tmp_path)
    # 2,450 already submitted this pilot: a ~100.05 ask would breach 2,500.
    store.record_evidence(evidence_record(
        session_date="2026-12-14", outcome="submitted_unfilled",
        selection_reached=True, eligible_decision=True,
        stop_stage="submitted", stop_reason="prior entry",
        decision=freeze(store).payload(), now=clock["now"],
        submitted_notional=2450.0))
    assert store.submitted_notional() == pytest.approx(2450.0)
    decision = freeze(store, target="2026-12-15")
    rec = handoff.run("2026-12-15", decision.decision_id)
    assert rec["outcome"] == "unsafe_to_submit"
    assert rec["stop_stage"] == "dollar_cap"
    assert broker._store.submit_calls == 0
