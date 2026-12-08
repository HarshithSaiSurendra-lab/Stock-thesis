"""Positions-unavailable guard for new-entry sizing.

If the paper-position lookup fails or returns malformed data, sizing
must not proceed as though the account were confirmed empty. The
guard skips only new-entry sizing/submission and reports
"positions unavailable"; it is not a blanket halt, so cancellation,
reconciliation, and protective-exit paths remain downstream.
A successful lookup with zero positions continues normally.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from strategy_runner import (  # noqa: E402
    _paper_positions_snapshot_for_sizing,
    _positions_unavailable_new_entry_guard,
)
from test_b13_soak_readiness import (  # noqa: E402
    _broker_state,
    _guard_timing,
    _latest_decision_log,
    _run_main,
)
from test_b19_spread_logging import _write_fixture  # noqa: E402


def _broker_with_positions(positions, *, status="ok", error=None):
    class PaperLeg:
        last_positions_status = "not_requested"
        last_positions_error = None

        def positions(self):
            self.last_positions_status = status
            self.last_positions_error = error
            if isinstance(positions, Exception):
                raise positions
            return positions

    return SimpleNamespace(paper=PaperLeg())


@pytest.mark.parametrize("positions,status,error", [
    ({}, "unavailable", "positions fetch failed"),
    (RuntimeError("synthetic lookup failure"), "ok", None),
    ({"F": {"qty": "malformed", "notional": 120.0}}, "ok", None),
    ([], "ok", None),
])
def test_unavailable_or_malformed_snapshot_arms_guard(positions, status, error):
    sizing_positions, fields = _paper_positions_snapshot_for_sizing(
        _broker_with_positions(positions, status=status, error=error))

    assert sizing_positions == {}
    assert fields["broker_positions_status"] == "unavailable"
    assert fields["broker_positions"] is None
    guard = _positions_unavailable_new_entry_guard(fields)
    assert guard["status"] == "skipped"
    assert guard["reason"] == (
        "positions unavailable; new-entry sizing skipped")


def test_confirmed_empty_snapshot_does_not_arm_guard():
    positions, fields = _paper_positions_snapshot_for_sizing(
        _broker_with_positions({}))

    assert positions == {}
    assert fields == {
        "broker_positions_status": "ok",
        "broker_positions": [],
    }
    assert _positions_unavailable_new_entry_guard(fields) is None


def _set_positions_failure(fixture: Path, failure: str) -> None:
    path = fixture / "broker_config.json"
    config = json.loads(path.read_text())
    config["positions_failure"] = failure
    path.write_text(json.dumps(config))


@pytest.mark.parametrize("failure", ["unavailable", "malformed"])
def test_e2e_unavailable_positions_zero_new_entry_submits(tmp_path, failure):
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    _write_fixture(fixture, quoted_spread_bps=10.0)
    _set_positions_failure(fixture, failure)

    # Non-dry-run against the FAKE broker only: this is the path that
    # would call submit for new entries if the guard were absent.
    rc, out = _run_main(home, fixture, ["--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["orders"] == [], log
    assert log["budget"]["broker_positions_status"] == "unavailable"
    assert log["budget"]["broker_positions"] is None
    assert log["new_entry_sizing"]["status"] == "skipped"
    assert log["new_entry_sizing"]["reason"] == (
        "positions unavailable; new-entry sizing skipped")
    assert any(
        skip.get("stage") == "sizing"
        and skip.get("reason") == (
            "positions unavailable; new-entry sizing skipped")
        for skip in log["skipped"]
    ), log["skipped"]
    # Scoping evidence: the run completed through its downstream
    # summary/reconciliation fields rather than blanket-halting.
    assert "reconcile" in log
    assert "state_sync" in log
    assert "stop_sync" in log
    assert "protection" in log

    state = _broker_state(fixture)
    assert state["submit_calls"] == 0, state
    assert state["live_submit_calls"] == 0, state
    assert state.get("orders", {}) == {}, state


def test_e2e_confirmed_empty_positions_preserves_existing_behavior(tmp_path):
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    _write_fixture(fixture, quoted_spread_bps=10.0)

    rc, out = _run_main(home, fixture, ["--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["budget"]["broker_positions_status"] == "ok"
    assert log["budget"]["broker_positions"] == []
    assert log["new_entry_sizing"] == {"status": "ok"}
    assert len(log["orders"]) == 2, log

    state = _broker_state(fixture)
    assert state["submit_calls"] == 2, state
    assert state["live_submit_calls"] == 0, state
