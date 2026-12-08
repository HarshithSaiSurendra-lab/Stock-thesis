"""Broker-position snapshot in the local decision log (LOG-ONLY).

The budget block records the paper-position snapshot sizing already
fetched, with symbol / quantity / market_notional per position. The
status distinguishes a confirmed empty account (status "ok", list [])
from positions unavailable (fetch failed; list null) and positions
not requested (sizing never ran, e.g. regime-blocked; list null, and
no broker call is added on blocked days). Sizing behavior is
unchanged: positions() still returns {} on fetch failure.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from strategy_runner import (  # noqa: E402
    _broker_positions_budget_fields,
    _broker_positions_not_requested_budget,
    _paper_positions_snapshot_for_sizing,
)
from test_b13_soak_readiness import (  # noqa: E402
    _guard_timing,
    _latest_decision_log,
    _run_main,
)
from test_b19_spread_logging import _write_fixture  # noqa: E402


def test_broker_positions_confirmed_empty_is_empty_list():
    assert _broker_positions_budget_fields({}) == {
        "broker_positions_status": "ok",
        "broker_positions": [],
    }


def test_broker_positions_records_symbol_quantity_market_notional():
    fields = _broker_positions_budget_fields({
        "NVDA": {"qty": 2.0, "notional": 334.504,
                 "avg_entry": 160.0, "unrealized_pl": 14.5},
        "F": {"qty": 1.0, "notional": 120.0,
              "avg_entry": 119.0, "unrealized_pl": 1.0},
    })
    assert fields == {
        "broker_positions_status": "ok",
        "broker_positions": [
            {"symbol": "F", "quantity": 1.0, "market_notional": 120.0},
            {"symbol": "NVDA", "quantity": 2.0,
             "market_notional": 334.5},
        ],
    }


def test_broker_positions_unavailable_is_null_not_empty():
    fields = _broker_positions_budget_fields(
        {}, status="unavailable", reason="positions fetch failed")
    assert fields == {
        "broker_positions_status": "unavailable",
        "broker_positions": None,
        "broker_positions_reason": "positions fetch failed",
    }
    # Malformed payloads are unavailable too, never fabricated.
    malformed = _broker_positions_budget_fields(
        {"F": {"qty": "not-a-number", "notional": 120.0}})
    assert malformed["broker_positions_status"] == "unavailable"
    assert malformed["broker_positions"] is None


def test_broker_positions_not_requested_is_null():
    assert _broker_positions_not_requested_budget(
        "regime check stopped the run before sizing; "
        "positions not requested") == {
        "broker_positions_status": "not_requested",
        "broker_positions": None,
        "broker_positions_reason": (
            "regime check stopped the run before sizing; "
            "positions not requested"),
    }


def test_snapshot_for_sizing_uses_the_one_fetch_and_its_status():
    calls = []

    class PaperLeg:
        last_positions_status = "not_requested"
        last_positions_error = None

        def positions(self):
            calls.append("positions")
            self.last_positions_status = "ok"
            self.last_positions_error = None
            return {"F": {"qty": 1.0, "notional": 120.0}}

    broker = SimpleNamespace(paper=PaperLeg())
    positions, fields = _paper_positions_snapshot_for_sizing(broker)
    assert calls == ["positions"]  # one fetch, reused for logging
    assert positions == {"F": {"qty": 1.0, "notional": 120.0}}
    assert fields["broker_positions"] == [
        {"symbol": "F", "quantity": 1.0, "market_notional": 120.0}]


def test_alpaca_positions_failure_is_unavailable_not_confirmed_empty(monkeypatch):
    from broker_alpaca import AccountConfig, AlpacaLeg

    monkeypatch.setenv("ALPACA_PAPER_KEY", "dummy")
    monkeypatch.setenv("ALPACA_PAPER_SECRET", "dummy")
    leg = AlpacaLeg(AccountConfig("paper", 100_000.0, 0.10, True), 0.25, {})
    assert leg.last_positions_status == "not_requested"

    def boom():
        raise RuntimeError("synthetic fetch failure")

    leg.client = SimpleNamespace(get_all_positions=boom)
    # Existing sizing behavior is preserved: failure still returns {}.
    assert leg.positions() == {}
    assert leg.last_positions_status == "unavailable"
    assert leg.last_positions_error == "positions fetch failed"

    # A successful empty fetch is confirmed empty, a different state.
    leg.client = SimpleNamespace(get_all_positions=lambda: [])
    assert leg.positions() == {}
    assert leg.last_positions_status == "ok"
    assert leg.last_positions_error is None


def test_e2e_dry_run_records_confirmed_empty_positions(tmp_path):
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    _write_fixture(fixture, quoted_spread_bps=10.0)

    rc, out = _run_main(home, fixture,
                        ["--dry-run", "--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["status"] == "dry_run", out
    assert log["budget"]["broker_positions_status"] == "ok"
    assert log["budget"]["broker_positions"] == []


def test_e2e_regime_blocked_records_positions_not_requested(tmp_path):
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    _write_fixture(fixture, spy_cycle=(-0.008,), quoted_spread_bps=10.0)

    rc, out = _run_main(home, fixture,
                        ["--dry-run", "--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["status"] == "regime_blocked", out
    assert log["budget"] == {
        "broker_positions_status": "not_requested",
        "broker_positions": None,
        "broker_positions_reason": (
            "regime check stopped the run before sizing; "
            "positions not requested"),
    }
