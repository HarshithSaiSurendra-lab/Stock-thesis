"""Fake-broker rehearsal + read-only Dec 7-9 evidence. No broker submission
to Alpaca, no scheduling, no daily-preview wiring."""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from datetime import datetime, timezone
from test_pilot_handoff import make_env, freeze, write_preview, _restart_handoff
from pilot_handoff import (FreezeRefused, MorningHandoff, PilotStore,
                           evidence_from_decision_log, freeze_from_preview)

root = Path(__file__).resolve().parents[2]
scenarios = []
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    broker, store, manager, handoff, _ = make_env(td/"eligible")
    d = freeze(store); r = handoff.run("2026-12-14", d.decision_id)
    r2 = handoff.run("2026-12-14", d.decision_id)
    scenarios.append({"scenario":"eligible_submit_once","outcome":r["outcome"],
      "second_consume":r2["outcome"],"submit_calls":broker._store.submit_calls,
      "live_submit_calls":broker._store.live_submit_calls,
      "reconciled":r["final_reconciliation"]["reconciled"]})
    # Freeze adapter: synthetic regime-pass preview log + scheduled receipt.
    adapter_store = PilotStore(td/"adapter.db")
    log, receipt = write_preview(td/"adapter")
    frozen = freeze_from_preview(adapter_store, log, receipt, "2026-12-14",
        now=datetime(2026,12,11,21,20,tzinfo=timezone.utc))
    duplicate_refused = False
    try:
        freeze_from_preview(adapter_store, log, receipt, "2026-12-14",
            now=datetime(2026,12,11,21,21,tzinfo=timezone.utc))
    except FreezeRefused:
        duplicate_refused = True
    scenarios.append({"scenario":"freeze_adapter_synthetic_pass_day",
      "symbol":frozen.symbol,"proposed_qty":frozen.proposed_qty,
      "pilot_qty":frozen.pilot_qty,"source_hash_preserved":bool(frozen.source_log_sha256),
      "duplicate_refused":duplicate_refused,"submit_calls":0})
    blocked_store = PilotStore(td/"adapter-blocked.db")
    blog, breceipt = write_preview(td/"adapter-blocked", status="regime_blocked",
        regime_ok=False, selected=(), orders=[])
    blocked_refused = False
    try:
        freeze_from_preview(blocked_store, blog, breceipt, "2026-12-14",
            now=datetime(2026,12,11,21,20,tzinfo=timezone.utc))
    except FreezeRefused:
        blocked_refused = True
    scenarios.append({"scenario":"freeze_adapter_blocked_no_freeze",
      "refused":blocked_refused,
      "frozen_rows":blocked_store.conn.execute(
        "SELECT COUNT(*) FROM frozen_decisions").fetchone()[0],
      "submit_calls":0})
    # Protective trailing stop: fake fill, attach once, cancel/confirm.
    broker, store, manager, handoff, _ = make_env(td/"protective")
    d = freeze(store); r = handoff.run("2026-12-14", d.decision_id)
    before_fill = handoff.attach_protective_stop(d.decision_id, r["client_order_id"])
    broker._store.fill(r["client_order_id"], "rehearsal-fill-1", 1.0, 100.05)
    attached = handoff.attach_protective_stop(d.decision_id, r["client_order_id"])
    attached_again = handoff.attach_protective_stop(d.decision_id, r["client_order_id"])
    cancelled = handoff.cancel_protective_stop(d.decision_id)
    scenarios.append({"scenario":"protective_trailing_stop_fake_fill",
      "before_fill":before_fill["status"],"attach":attached["status"],
      "second_attach_already_attached":attached_again.get("already_attached"),
      "trail_attach_calls":len(broker._store.trail_calls),
      "cancel":cancelled["status"],"cancel_confirmed":cancelled["confirmed"],
      "submit_calls":broker._store.submit_calls,
      "live_submit_calls":broker._store.live_submit_calls})
    broker, store, manager, handoff, _ = make_env(td/"blocked")
    r = handoff.run("2026-12-14", None)
    scenarios.append({"scenario":"blocked_no_signal","outcome":r["outcome"],
      "submit_calls":broker._store.submit_calls})
    # Delayed-fill trace: morning submits DAY limit and exits unfilled;
    # the fill lands later; only the 16:35 read-back detects it.
    from datetime import timedelta
    broker, store, manager, handoff, clock = make_env(td/"delayed-fill")
    d = freeze(store); r = handoff.run("2026-12-14", d.decision_id)
    coid = r["client_order_id"]
    still_open = handoff.monitor_open_order(
        d.decision_id, coid, check_label="ats-pilot-readback-16:35")
    broker._store.fill(coid, "fill-late-1", 1.0, 100.05)
    clock["now"] = clock["now"] + timedelta(hours=7)  # 09:35 -> 16:35 ET
    restarted = _restart_handoff(broker, store, manager, handoff.guardian, clock)
    detected = restarted.monitor_open_order(
        d.decision_id, coid, check_label="ats-pilot-readback-16:35")
    again = restarted.monitor_open_order(
        d.decision_id, coid, check_label="ats-pilot-readback-16:35")
    scenarios.append({"scenario":"delayed_fill_trace_16h35_readback",
      "morning_outcome":r["outcome"],
      "before_fill":still_open["monitor_status"],
      "after_fill":detected["monitor_status"],
      "stop_confirmed":detected["stop_confirmed"],
      "stop_qty":detected.get("stop_qty"),
      "detection_latency_seconds":detected["detection_latency_seconds"],
      "restart_second_monitor":again["monitor_status"],
      "trail_attach_calls":len(broker._store.trail_calls),
      "submit_calls":broker._store.submit_calls,
      "live_submit_calls":broker._store.live_submit_calls})
    # Ambiguous stop acknowledgment: attach returns a stop that never
    # appears in lookup/open orders; monitor must not retry blindly.
    broker, store, manager, handoff, clock = make_env(td/"ambiguous-stop")
    d = freeze(store); r = handoff.run("2026-12-14", d.decision_id)
    coid = r["client_order_id"]
    broker._store.fill(coid, "fill-ambig-1", 1.0, 100.05)
    attempts = []
    def drop_attach(symbol, qty, trail_pct, client_order_id=None):
        attempts.append(client_order_id)
        return {"id": "ghost", "client_order_id": client_order_id,
                "symbol": symbol, "trail_pct": trail_pct}
    broker.paper.attach_trailing_stop = drop_attach
    clock["now"] = clock["now"] + timedelta(hours=7)
    first = handoff.monitor_open_order(d.decision_id, coid)
    restarted = _restart_handoff(broker, store, manager, handoff.guardian, clock)
    second = restarted.monitor_open_order(d.decision_id, coid)
    scenarios.append({"scenario":"ambiguous_stop_ack_no_retry",
      "first_monitor":first["monitor_status"],
      "second_monitor_after_restart":second["monitor_status"],
      "attach_attempts":len(attempts),
      "stop_confirmed":second["stop_confirmed"]})
    for name, kwargs in [("positions_unavailable",{"positions_failure":"unavailable"}),
                         ("kill_switch",{"kill":True}),
                         ("guardian_cap",{"guardian_notional":50.0})]:
        broker, store, manager, handoff, _ = make_env(td/name, **kwargs)
        r = handoff.run("2026-12-14", freeze(store).decision_id)
        scenarios.append({"scenario":name,"outcome":r["outcome"],
          "stop_stage":r["stop_stage"],"submit_calls":broker._store.submit_calls})
    broker, store, manager, handoff, _ = make_env(td/"timeout", drop=True)
    d = freeze(store); r = handoff.run("2026-12-14", d.decision_id)
    rb = handoff.reconcile_consumed(d.decision_id, r["client_order_id"])
    scenarios.append({"scenario":"timeout_no_resubmit","outcome":r["outcome"],
      "submit_calls":broker._store.submit_calls,"reconciled":rb["reconciled"]})

existing = []
for day in ("2026-12-07","2026-12-08","2026-12-09"):
    logs = sorted((root/".cache/decision_logs").glob(day+"*.json"))
    receipt = root/f".cache/decision_logs/scheduled_preview_receipts/{day}.json"
    if logs:
        existing.append(evidence_from_decision_log(logs[-1], receipt if receipt.exists() else None))

out = {"rehearsal":"pilot-handoff-rehearsal-v1","strategy":"live-trend",
 "label":"execution test only; not H7, not profitability proof, not January soak",
 "submissions_enabled":False,"scheduled":False,"scenarios":scenarios,
 "existing_read_only_evidence_dec7_9":existing,
 "assertions_passed": all(s["submit_calls"] <= 1 for s in scenarios if "submit_calls" in s) and len(existing)==3 and any(s["scenario"]=="freeze_adapter_synthetic_pass_day" and s["duplicate_refused"] for s in scenarios) and any(s["scenario"]=="protective_trailing_stop_fake_fill" and s["trail_attach_calls"]==1 and s["cancel_confirmed"] for s in scenarios) and any(s["scenario"]=="delayed_fill_trace_16h35_readback" and s["after_fill"]=="filled_stop_confirmed" and s["trail_attach_calls"]==1 and abs(s["detection_latency_seconds"]-25200) <= 120 for s in scenarios) and any(s["scenario"]=="ambiguous_stop_ack_no_retry" and s["attach_attempts"]==1 and s["second_monitor_after_restart"]=="filled_stop_unconfirmed" for s in scenarios)}
Path(__file__).with_name("rehearsal.json").write_text(json.dumps(out,indent=2)+"\n")
print(json.dumps(out,indent=2))
