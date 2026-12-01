"""One-shot execution test runner: fake-broker tests.

Fake broker only — no real Alpaca, no network, no production state.
Verifies the submission path (checks -> intent -> Guardian ->
OrderManager -> fake broker), reconcile-on-timeout without a
resubmit, and the one-shot guard (a second run refuses).

The dry-run-against-real-paper check (Sunday: blocks on the stale
Friday quote) is run by hand, not here — it needs the real paper
endpoint and is recorded in experiments/one-shot-execution-test-v1.md.
"""

import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

from config import TradingConfig
from main import build_components
from order_manager import OrderManager
from run_one_shot_execution_test import (
    DESIGN_ID,
    SYMBOL,
    check_fresh_quote,
    compute_limit_price,
    run_once,
)


def _write_fixture(fixture_dir: Path, *, last_close: float = 12.00,
                   drop_next_response: bool = False) -> None:
    """Minimal F fixture: 5 sessions, last close `last_close`, a 10 bps
    quoted spread (so the midpoint IS the last close), paper equity
    $100,000. Optionally arm drop_next_response (the timeout test)."""
    fixture_dir.mkdir(parents=True, exist_ok=True)
    sessions = ["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27"]
    closes = [11.90, 11.95, 12.00, 12.05, last_close]
    frames = {
        "F": {
            "open": closes,
            "high": [c + 0.05 for c in closes],
            "low": [c - 0.05 for c in closes],
            "close": closes,
            "volume": [30_000_000] * 5,
            "index": sessions,
        }
    }
    (fixture_dir / "bars.json").write_text(json.dumps(frames))
    (fixture_dir / "quotes.json").write_text(
        json.dumps({"F": {"quoted_spread_bps": 10.0}})
    )
    (fixture_dir / "broker_config.json").write_text(json.dumps({
        "paper_equity": 100_000.0,
        "drop_next_response": drop_next_response,
    }))


@pytest.fixture
def _env(tmp_path, monkeypatch):
    """Point every state path at tmp_path so the test never touches
    production state (guardian state, kill switch, alert log, store)."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("GUARDIAN_STATE_PATH", str(home / "guardian_state.json"))
    monkeypatch.setenv("KILL_SWITCH_PATH", str(home / "KILL_SWITCH"))
    monkeypatch.setenv("ALERT_LOG_PATH", str(home / "alerts.log"))
    monkeypatch.setenv("ORDER_STORE_PATH", str(home / "order_intents.db"))
    return home


def _run(tmp_path, monkeypatch, home, *, drop_next_response=False, dry_run=False):
    fixture = tmp_path / "fixture"
    _write_fixture(fixture, drop_next_response=drop_next_response)
    monkeypatch.setenv("ATS_FAKE_BROKER_DIR", str(fixture))
    cfg = TradingConfig.from_env()
    broker, guardian, _memory = build_components(cfg, broker_name="fake")
    store = home / "order_intents.db"
    manager = OrderManager(store)
    flag = home / "one_shot_flag.json"
    record_dir = home / "records"
    try:
        result = run_once(
            cfg, broker, guardian, manager,
            dry_run=dry_run,
            store_path=store,
            flag_path=flag,
            record_dir=record_dir,
        )
    finally:
        manager.close()
    return result, broker, store, flag


def test_compute_limit_price_rounds_down():
    # 0.98 x 12.00 = 11.76 exactly (no rounding loss).
    assert compute_limit_price(12.00) == 11.76
    # 0.98 x 12.005 = 11.7649 -> floor to 11.76.
    assert compute_limit_price(12.005) == 11.76
    # 0.98 x 11.91 = 11.6718 -> floor to 11.67.
    assert compute_limit_price(11.91) == 11.67
    # 0.98 x 11.99 = 11.7502 -> floor to 11.75.
    assert compute_limit_price(11.99) == 11.75
    # Worked example from the Dec 1, 2026 approval: 0.98 x 12.20 =
    # 11.956 -> floor to 11.95 (deviation 2.049% vs the 5% cap).
    assert compute_limit_price(12.20) == 11.95


def test_fake_broker_submission_exact_once(tmp_path, monkeypatch, _env):
    home = _env
    result, broker, store, flag = _run(tmp_path, monkeypatch, home)
    assert result["outcome"] == "submitted", result
    assert result["broker_order_id"], result
    assert result["broker_status"] == "SUBMITTED", result
    # The limit price is 0.98 x the $12.00 midpoint, rounded down.
    assert result["limit_price"] == 11.76, result
    assert result["quote"]["midpoint"] == 12.00, result
    # Exactly one broker order — the exact-once guarantee.
    assert broker.paper._store.order_count() == 1
    # Exactly one persisted submission attempt (the durable count).
    assert result["persisted_submission_attempts"] == 1, result
    # The intent is in the store, marked as an execution test.
    manager = OrderManager(store)
    try:
        intent = manager.get_intent(result["intent"]["intent_id"])
    finally:
        manager.close()
    assert intent is not None
    assert intent["design_id"] == DESIGN_ID
    assert intent["symbol"] == SYMBOL
    assert intent["side"] == "buy"
    assert intent["qty"] == 1.0
    assert intent["order_type"] == "limit"
    assert intent["limit_price"] == 11.76
    assert intent["status"] == "SUBMITTED"
    assert intent["attempts"] == 1
    assert intent["broker_order_id"] == result["broker_order_id"]
    # The one-shot flag is written (live mode only).
    assert flag.exists()
    flag_data = json.loads(flag.read_text())
    assert flag_data["intent_id"] == result["intent"]["intent_id"]
    assert flag_data["status"] == "SUBMITTED"
    # No open order is left unfilled in the fake broker's view of
    # positions (the limit is 2% below the market, so it does not
    # fill — but it IS an open order, which the report must show).
    assert result["open_order_left"], result
    assert result["open_order_left"][0]["symbol"] == "F"
    assert result["position_left"] is None, result


def test_fake_broker_drop_response_reconciles_without_resubmit(
        tmp_path, monkeypatch, _env):
    home = _env
    # drop_next_response: the broker ACCEPTS the order but drops the
    # response (a TimeoutError). The OrderManager must reconcile by
    # client order ID and adopt the order — never resubmit.
    result, broker, store, flag = _run(
        tmp_path, monkeypatch, home, drop_next_response=True)
    assert result["outcome"] == "submitted", result
    assert result["broker_order_id"], result
    assert result["broker_status"] == "SUBMITTED", result
    # Still exactly ONE broker order — no resubmission happened.
    assert broker.paper._store.order_count() == 1
    # Still exactly ONE persisted submission attempt.
    assert result["persisted_submission_attempts"] == 1, result
    manager = OrderManager(store)
    try:
        intent = manager.get_intent(result["intent"]["intent_id"])
    finally:
        manager.close()
    assert intent["attempts"] == 1, intent
    assert intent["status"] == "SUBMITTED", intent
    assert flag.exists()


def test_one_shot_guard_refuses_second_run(tmp_path, monkeypatch, _env):
    home = _env
    first, broker, store, flag = _run(tmp_path, monkeypatch, home)
    assert first["outcome"] == "submitted", first
    assert broker.paper._store.order_count() == 1
    # A second run (same store + same flag) must refuse — and must
    # not create a second broker order.
    cfg = TradingConfig.from_env()
    broker2, guardian2, _memory = build_components(cfg, broker_name="fake")
    manager2 = OrderManager(store)
    try:
        second = run_once(
            cfg, broker2, guardian2, manager2,
            dry_run=False,
            store_path=store,
            flag_path=flag,
            record_dir=home / "records",
        )
    finally:
        manager2.close()
    assert second["outcome"] == "already_ran", second
    assert "already ran" in second["blocked_reason"], second
    assert broker2.paper._store.order_count() == 1
    # The persisted count is still 1 (the first run's intent); the
    # refused second run persisted nothing.
    assert second["persisted_submission_attempts"] == 1, second
    # The guard also refuses a second DRY run (it is still a run).
    broker3, guardian3, _memory = build_components(cfg, broker_name="fake")
    manager3 = OrderManager(store)
    try:
        third = run_once(
            cfg, broker3, guardian3, manager3,
            dry_run=True,
            store_path=store,
            flag_path=flag,
            record_dir=home / "records",
        )
    finally:
        manager3.close()
    assert third["outcome"] == "already_ran", third
    # The persisted count is still 1 (the dry run persisted nothing).
    assert third["persisted_submission_attempts"] == 1, third


def test_dry_run_would_submit_persists_nothing(tmp_path, monkeypatch, _env):
    """A dry run that passes the checks reports would_submit and
    persists NOTHING: no intent in the store, no flag file, and the
    persisted submission-attempt count is 0."""
    home = _env
    result, broker, store, flag = _run(
        tmp_path, monkeypatch, home, dry_run=True)
    assert result["outcome"] == "would_submit", result
    assert result["limit_price"] == 11.76, result
    assert result["persisted_submission_attempts"] == 0, result
    assert not flag.exists()
    # No test intent in the store.
    manager = OrderManager(store)
    try:
        assert manager.get_intent(result["intent"]["intent_id"]) is None
    finally:
        manager.close()


def test_fresh_quote_check_blocks_stale_and_accepts_fresh(tmp_path):
    """check_fresh_quote: a stale quote blocks; a fresh one passes."""
    from datetime import datetime, timezone, timedelta

    class _StubLeg:
        def __init__(self, quote):
            self._quote = quote

        def latest_quote(self, symbol):
            return self._quote

    now = datetime.now(timezone.utc)
    stale = {"bid": 11.66, "ask": 12.91,
             "timestamp": (now - timedelta(hours=56)).isoformat()}
    ok, info, reason = check_fresh_quote(_StubLeg(stale), "F", 120, now=now)
    assert not ok
    assert reason == "quote_stale"
    assert info["verdict"] == "stale"

    fresh = {"bid": 11.99, "ask": 12.01, "timestamp": now.isoformat()}
    ok, info, reason = check_fresh_quote(_StubLeg(fresh), "F", 120, now=now)
    assert ok, info
    assert info["verdict"] == "fresh"
    assert info["midpoint"] == 12.00

    crossed = {"bid": 12.05, "ask": 12.00, "timestamp": now.isoformat()}
    ok, info, reason = check_fresh_quote(_StubLeg(crossed), "F", 120, now=now)
    assert not ok
    assert reason == "crossed"


def test_fresh_quote_future_tolerance_5s(tmp_path):
    """check_fresh_quote: a quote ~3s in the future passes (5s tolerance);
    a quote >5s in the future still blocks as future_timestamp.

    The 5s tolerance is user-approved (Nov 30, 2026): the IEX feed's
    quote timestamp runs ~3s ahead of the VM clock (measured on both
    one-shot runs: age -3.021s and -3.007s). A quote dated grossly in
    the future must still block.
    """
    from datetime import datetime, timezone, timedelta

    class _StubLeg:
        def __init__(self, quote):
            self._quote = quote

        def latest_quote(self, symbol):
            return self._quote

    now = datetime.now(timezone.utc)
    # Sub-second future offset: clamped to age 0, accepted.
    sub = {"bid": 12.23, "ask": 12.24,
           "timestamp": (now + timedelta(seconds=0.5)).isoformat()}
    ok, info, reason = check_fresh_quote(_StubLeg(sub), "F", 120, now=now)
    assert ok, info
    assert info["verdict"] == "fresh"
    assert info["age_seconds"] == 0.0

    # Measured IEX feed skew (~3s ahead): within the 5s tolerance.
    skew3 = {"bid": 12.23, "ask": 12.24,
             "timestamp": (now + timedelta(seconds=3.0)).isoformat()}
    ok, info, reason = check_fresh_quote(_StubLeg(skew3), "F", 120, now=now)
    assert ok, info
    assert info["verdict"] == "fresh"
    assert info["age_seconds"] == 0.0
    assert info["midpoint"] == 12.235

    # Beyond the tolerance: 6s in the future still blocks.
    skew6 = {"bid": 12.23, "ask": 12.24,
             "timestamp": (now + timedelta(seconds=6.0)).isoformat()}
    ok, info, reason = check_fresh_quote(_StubLeg(skew6), "F", 120, now=now)
    assert not ok
    assert reason == "future_timestamp"
    assert info["verdict"] == "future_timestamp"
