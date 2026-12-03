"""Tests for scripts/reconcile_one_shot_fill.py.

The reconciliation applies the broker's fill to the local intent
store exactly once (OrderManager.apply_fill_update, deduped by
fill_id) and adopts the broker's status (OrderManager.adopt_lookup).
A second run with the same broker state records no additional
fill and changes nothing. The intent's design_id is never
touched, so the fill stays out of strategy results.
"""

import json
from pathlib import Path

import pytest

from fake_dual_broker import FakeDualBroker
from order_manager import OrderManager, build_intent

from reconcile_one_shot_fill import reconcile_fill, DESIGN_ID


def _write_fixture(fixture_dir: Path) -> None:
    """Minimal fixture: F + SPY bars, quotes, broker config."""
    fixture_dir.mkdir(parents=True, exist_ok=True)
    sessions = ["2026-12-01", "2026-12-02"]
    frames = {}
    for symbol, start in (("F", 12.0), ("SPY", 700.0)):
        closes = [start, start * 0.999]
        frames[symbol] = {
            "index": sessions,
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "volume": [1_000_000, 1_000_000],
        }
    (fixture_dir / "bars.json").write_text(json.dumps(frames))
    quotes = {s: {"bid_offset": -0.01, "ask_offset": 0.01,
                  "last": frames[s]["close"][-1]} for s in frames}
    (fixture_dir / "quotes.json").write_text(json.dumps(quotes))
    (fixture_dir / "broker_config.json").write_text(json.dumps(
        {"paper_equity": 100_000.0}))


def _setup_filled(tmp_path: Path, *, qty: float = 1.0,
                 price: float = 11.79):
    """A fake broker + intent store with one filled test order.

    Returns (broker, manager, intent_id). The intent is SUBMITTED
    locally (filled_qty 0, no fills recorded) while the broker has
    it FILLED — the exact state the Dec 2 one-shot left behind.
    """
    fixture = tmp_path / "fixture"
    _write_fixture(fixture)
    broker = FakeDualBroker(fixture)
    manager = OrderManager(tmp_path / "intents.db")
    intent = build_intent(DESIGN_ID, "2026-12-02", "F", "buy", qty,
                          "limit", 11.79, "test-reconcile")
    result = manager.submit(
        intent, place_order_fn=broker.paper.submit,
        lookup_fn=broker.paper.get_by_client_order_id,
        sleep_fn=lambda s: None, grace_seconds=0,
    )
    assert result["status"] == "SUBMITTED"
    assert float(result["filled_qty"]) == 0.0
    broker._store.fill(result["intent_id"], "fill-1", qty, price)
    filled = broker.paper.get_by_client_order_id(result["intent_id"])
    assert filled["status"] == "filled"
    assert float(filled["filled_qty"]) == qty
    assert float(filled["filled_avg_price"]) == price
    return broker, manager, result["intent_id"]


def test_broker_sdk_lookup_uses_get_order_by_client_id(monkeypatch):
    """The Alpaca leg's SDK lookup calls the SDK's real method.

    Regression test for the Dec 2, 2026 fix: broker_alpaca.py
    called self.client.get_order_by_client_order_id, which does
    not exist on the installed SDK (the method is
    get_order_by_client_id). Every SDK lookup raised
    AttributeError and was treated as "inconclusive", so the SDK
    lookup path never worked. The leg now calls the right method
    and returns filled_at too.
    """
    import os
    from types import SimpleNamespace

    from broker_alpaca import AccountConfig, AlpacaLeg

    monkeypatch.setenv("ALPACA_PAPER_KEY", "test-key")
    monkeypatch.setenv("ALPACA_PAPER_SECRET", "test-secret")
    leg = AlpacaLeg(AccountConfig("paper", 100_000.0, 0.10, False), 0.25, {})
    assert leg.client is not None  # SDK client constructed (keys present)

    calls = []

    class StubClient:
        def get_order_by_client_id(self, client_id):
            calls.append(client_id)
            return SimpleNamespace(
                id="broker-1", symbol="F", status="filled",
                filled_qty=1.0, limit_price=11.79,
                filled_avg_price=11.79,
                filled_at="2026-12-02T16:38:15Z",
            )

    leg.client = StubClient()
    found = leg.get_by_client_order_id("coid-1")
    assert calls == ["coid-1"]
    assert found["id"] == "broker-1"
    assert found["symbol"] == "F"
    assert found["status"] == "filled"
    assert found["filled_qty"] == 1.0
    assert found["filled_avg_price"] == 11.79
    assert found["filled_at"] == "2026-12-02T16:38:15Z"


def test_first_run_records_fill_and_marks_filled(tmp_path):
    broker, manager, intent_id = _setup_filled(tmp_path)
    try:
        result = reconcile_fill(manager, broker.paper, intent_id,
                                readback_path=None, confirm=True)
        assert result["fill_applied"] is True
        assert result["broker_order_id"]
        assert result["broker_status"] == "filled"
        assert result["broker_filled_qty"] == 1.0
        assert result["broker_avg_price"] == 11.79
        assert result["before"]["status"] == "SUBMITTED"
        assert result["before"]["filled_qty"] == 0.0
        assert result["before"]["fills"] == []
        assert result["before"]["avg_price"] is None
        assert result["after"]["status"] == "FILLED"
        assert result["after"]["filled_qty"] == 1.0
        assert len(result["after"]["fills"]) == 1
        assert result["after"]["avg_price"] == 11.79
        # The execution-test marker is preserved.
        assert manager.get_intent(intent_id)["design_id"] == DESIGN_ID
        # The broker position is the filled share.
        assert result["after"]["broker_position_qty"] == 1.0
    finally:
        manager.close()


def test_second_run_records_no_additional_fill(tmp_path):
    broker, manager, intent_id = _setup_filled(tmp_path)
    try:
        first = reconcile_fill(manager, broker.paper, intent_id,
                               readback_path=None, confirm=True)
        assert first["fill_applied"] is True
        second = reconcile_fill(manager, broker.paper, intent_id,
                                readback_path=None, confirm=True)
        assert second["fill_applied"] is False
        assert second["before"]["status"] == "FILLED"
        assert second["before"]["filled_qty"] == 1.0
        assert len(second["before"]["fills"]) == 1
        assert second["after"]["status"] == "FILLED"
        assert second["after"]["filled_qty"] == 1.0
        assert len(second["after"]["fills"]) == 1
        assert second["after"]["avg_price"] == 11.79
        assert second["after"]["broker_position_qty"] == 1.0
        # No position change between the two passes.
        assert (second["before"]["broker_position_qty"]
                == second["after"]["broker_position_qty"] == 1.0)
    finally:
        manager.close()


def test_dry_run_changes_nothing(tmp_path):
    broker, manager, intent_id = _setup_filled(tmp_path)
    try:
        result = reconcile_fill(manager, broker.paper, intent_id,
                                readback_path=None, confirm=False)
        assert result["fill_applied"] is False
        assert result["would_apply"] is True
        state = manager.get_fill_state(intent_id)
        assert state["status"] == "SUBMITTED"
        assert state["filled_qty"] == 0.0
        assert state["fills"] == []
    finally:
        manager.close()


def test_refuses_non_test_intent(tmp_path):
    fixture = tmp_path / "fixture"
    _write_fixture(fixture)
    broker = FakeDualBroker(fixture)
    manager = OrderManager(tmp_path / "intents.db")
    try:
        intent = build_intent("v2", "2026-12-02", "F", "buy", 1,
                              "limit", 11.79, "test-reconcile")
        result = manager.submit(
            intent, place_order_fn=broker.paper.submit,
            lookup_fn=broker.paper.get_by_client_order_id,
            sleep_fn=lambda s: None, grace_seconds=0,
        )
        with pytest.raises(ValueError, match="execution_test_v1"):
            reconcile_fill(manager, broker.paper, result["intent_id"],
                           readback_path=None, confirm=True)
        # The strategy intent is untouched.
        assert manager.get_intent(result["intent_id"])["status"] == "SUBMITTED"
    finally:
        manager.close()


def test_broker_order_not_found_changes_nothing(tmp_path):
    fixture = tmp_path / "fixture"
    _write_fixture(fixture)
    broker = FakeDualBroker(fixture)
    manager = OrderManager(tmp_path / "intents.db")
    try:
        intent = build_intent(DESIGN_ID, "2026-12-02", "F", "buy", 1,
                              "limit", 11.79, "test-reconcile")
        result = manager.submit(
            intent, place_order_fn=broker.paper.submit,
            lookup_fn=broker.paper.get_by_client_order_id,
            sleep_fn=lambda s: None, grace_seconds=0,
        )
        # The broker has no such order (never submitted there).
        # Use a fresh broker whose store never saw the order.
        fixture2 = tmp_path / "fixture2"
        _write_fixture(fixture2)
        broker2 = FakeDualBroker(fixture2)
        with pytest.raises(RuntimeError, match="not found"):
            reconcile_fill(manager, broker2.paper, result["intent_id"],
                           readback_path=None, confirm=True)
        state = manager.get_fill_state(result["intent_id"])
        assert state["status"] == "SUBMITTED"
        assert state["filled_qty"] == 0.0
        assert state["fills"] == []
    finally:
        manager.close()
