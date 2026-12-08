"""Preview-selection positions guard v1 — fake-broker verification.

Uses the existing synthetic pass-day fixture (8 symbols A-H + SPY,
regime passes, C/D tie, E already open) and the FAKE broker only.
The runs are non-dry-run so fake submit calls can be counted; no
paper or live order is authorized or placed.

Cases:
  unavailable: the fake paper-position lookup fails. New-entry
    sizing must be skipped, zero new-entry submit calls must occur,
    and the run must still complete through downstream summary /
    reconciliation fields (no blanket halt).
  confirmed_empty: the fake lookup succeeds with zero positions.
    Existing behavior must be preserved: F buy 2, A buy 3, G buy 3,
    D buy 3, with four fake submit calls.

No reserved data, live-account calls, strategy/gate changes, or
tuning. Friday's review and January's gate are unchanged.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

MAIN_REPO = Path("/home/hatch/workspace/stock-thesis")
RESEARCH_ROOT = Path(__file__).resolve().parent.parent.parent
REPLAY_DIR = RESEARCH_ROOT / "experiments" / "preview-selection-replay-v1"
OUT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPLAY_DIR))
sys.path.insert(0, str(RESEARCH_ROOT))
sys.path.insert(0, str(MAIN_REPO))

import run_replay as rr  # noqa: E402

EXPECTED_CONFIRMED_EMPTY_ORDERS = [
    ["F", "buy", 2], ["A", "buy", 3], ["G", "buy", 3], ["D", "buy", 3]
]
GUARD_REASON = "positions unavailable; new-entry sizing skipped"


def run_fake_case(tmp, sess, *, positions_failure=None):
    label = "unavailable" if positions_failure else "confirmed-empty"
    fixture_dir = tmp / f"fixture-{label}"
    home = tmp / f"home-{label}"
    home.mkdir(parents=True)
    rr.write_fixture(fixture_dir, sess, None)
    if positions_failure:
        config_path = fixture_dir / "broker_config.json"
        config = json.loads(config_path.read_text())
        config["positions_failure"] = positions_failure
        config_path.write_text(json.dumps(config))
    rr.seed_state(home, sess)

    proc = subprocess.run(
        [str(rr.MAIN_VENV_PY), str(MAIN_REPO / "main.py"),
         "--broker", "fake", "--mode", "regular"],
        cwd=str(home), env=rr._preview_env(home, fixture_dir),
        capture_output=True, text=True, timeout=300,
    )
    assert proc.returncode == 0, (
        f"fake run failed rc={proc.returncode}:\n{proc.stdout}\n{proc.stderr}")
    logs = sorted((home / ".cache" / "decision_logs").glob("*.json"))
    assert logs, "fake run wrote no decision log"
    log = json.loads(logs[-1].read_text())
    broker_state_path = fixture_dir / "broker_state.json"
    broker_state = (
        json.loads(broker_state_path.read_text())
        if broker_state_path.exists() else {})
    orders = [
        [o["symbol"], o["order"]["side"], o["order"]["qty"]]
        for o in log.get("orders", [])
    ]
    return {
        "status": log.get("status"),
        "selected": log.get("selected"),
        "broker_positions_status": log["budget"]["broker_positions_status"],
        "broker_positions": log["budget"]["broker_positions"],
        "broker_positions_reason": log["budget"].get(
            "broker_positions_reason"),
        "new_entry_sizing": log.get("new_entry_sizing"),
        "orders": orders,
        "sizing_skips": [
            skip for skip in log.get("skipped", [])
            if skip.get("stage") == "sizing"
        ],
        "new_entry_submit_calls": int(broker_state.get("submit_calls", 0)),
        "live_submit_calls": int(broker_state.get("live_submit_calls", 0)),
        "downstream_fields_present": {
            field: field in log
            for field in ("state_sync", "stop_sync", "protection", "reconcile")
        },
        "reconcile_ok": (log.get("reconcile") or {}).get("ok"),
    }


def main():
    sess = rr.nyse_sessions()
    trace_day = sess[-1].date().isoformat()
    print(f"trace day (latest completed session): {trace_day}")
    out = {
        "check": "preview-selection-positions-guard-v1",
        "synthetic": True,
        "fake_broker_only": True,
        "trace_day": trace_day,
        "trace_day_note": (
            "Existing synthetic pass-day fixture from "
            "preview-selection-replay-v1 (8 symbols A-H + SPY, regime "
            "passes, C/D tie, E already open), re-dated to the latest "
            "completed NYSE session. Fake broker only; no paper or "
            "live order authorized or placed; no reserved data."),
        "assertions_passed": False,
    }

    with tempfile.TemporaryDirectory(
            prefix="preview-positions-guard-") as tmp:
        tmp = Path(tmp)

        unavailable = run_fake_case(
            tmp, sess, positions_failure="unavailable")
        assert unavailable["selected"] == ["F", "A", "E", "G", "D"]
        assert unavailable["broker_positions_status"] == "unavailable"
        assert unavailable["broker_positions"] is None
        assert unavailable["new_entry_sizing"]["status"] == "skipped"
        assert unavailable["new_entry_sizing"]["reason"] == GUARD_REASON
        assert unavailable["orders"] == []
        assert unavailable["new_entry_submit_calls"] == 0
        assert unavailable["live_submit_calls"] == 0
        assert all(unavailable["downstream_fields_present"].values())
        assert any(skip["reason"] == GUARD_REASON
                   for skip in unavailable["sizing_skips"])
        unavailable["verdict"] = True
        out["unavailable"] = unavailable

        confirmed_empty = run_fake_case(tmp, sess)
        assert confirmed_empty["selected"] == ["F", "A", "E", "G", "D"]
        assert confirmed_empty["broker_positions_status"] == "ok"
        assert confirmed_empty["broker_positions"] == []
        assert confirmed_empty["new_entry_sizing"] == {"status": "ok"}
        assert confirmed_empty["orders"] == EXPECTED_CONFIRMED_EMPTY_ORDERS
        assert confirmed_empty["new_entry_submit_calls"] == 4
        assert confirmed_empty["live_submit_calls"] == 0
        assert all(confirmed_empty["downstream_fields_present"].values())
        confirmed_empty["verdict"] = True
        out["confirmed_empty"] = confirmed_empty

    out["scoping"] = {
        "guard_scope": "new-entry sizing/submission only",
        "blanket_halt": False,
        "downstream_fields_present_unavailable": (
            unavailable["downstream_fields_present"]),
        "reconcile_ran_unavailable": (
            unavailable["downstream_fields_present"]["reconcile"]),
        "verdict": True,
    }
    out["assertions_passed"] = True
    (OUT_DIR / "preview-selection-positions-guard-v1.json").write_text(
        json.dumps(out, indent=2, default=str))
    print(json.dumps({
        "trace_day": trace_day,
        "unavailable_zero_new_entry_submits": True,
        "confirmed_empty_existing_behavior": True,
        "scoping_no_blanket_halt": True,
        "assertions_passed": True,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
