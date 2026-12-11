"""Morning handoff preparation for the five-session live-trend pilot.

Preparation only: this module is not wired into the daily preview, is not
scheduled, and contains no Alpaca submission path.  Callers inject a broker
leg; rehearsal/tests inject FakeDualBroker.paper.  A future paper pilot
would still need the user's separate approval and an explicit wiring step.

Safety shape:
* an eligible after-close decision is frozen immutably in SQLite;
* the target-session consumer claims it exactly once before any submit;
* quote/positions/open-orders/Guardian/kill-switch/paper-only/dollar-cap
  checks all run before submission;
* submission goes through OrderManager's deterministic client_order_id and
  lookup-only reconcile, so timeout/restart/retry never resubmits.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Callable, Optional

from execution_quality import quote_age_seconds
from guardian import Guardian
from market_calendar import is_trading_day, missing_sessions, session_close
from order_manager import OrderManager, build_intent, compute_inputs_hash

STRATEGY = "live-trend"
OUTCOMES = {"no_signal", "unsafe_to_submit", "submitted_unfilled",
            "submitted_filled", "system_failure"}


@dataclass(frozen=True)
class PilotBounds:
    """Pilot bounds.

    ``max_pilot_notional`` ($2,500) is a CUMULATIVE cap on submitted
    pilot buys: every submitted entry counts at its submission limit
    price the moment it is submitted, whether it later fills or not.
    A working (open) buy also counts toward outstanding exposure
    while it is open, at the same submission price; a filled buy
    counts toward outstanding exposure at its position notional; an
    expired/cancelled unfilled buy releases outstanding exposure but
    never releases cumulative submitted notional.  Outstanding
    exposure at entry prices is therefore bounded by the same $2,500;
    there is no separate market-value outstanding cap — market drift
    can move a held position's notional above its entry price.
    """

    start_session: str = "2026-12-14"
    end_session: str = "2026-12-18"
    max_new_entries_per_session: int = 1
    max_qty_per_entry: float = 1.0
    max_entry_notional: float = 1000.0
    max_pilot_notional: float = 2500.0
    max_quote_age_seconds: float = 120.0
    max_spread_pct: float = 0.005


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _now_iso(now: Optional[datetime] = None) -> str:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class FrozenDecision:
    decision_timestamp: str
    target_session: str
    symbol: str
    side: str
    proposed_qty: float
    source_log: str
    source_receipt: Optional[str] = None
    source_log_sha256: Optional[str] = None
    source_receipt_sha256: Optional[str] = None
    source_recorded_at: Optional[str] = None
    pilot_qty: float = 1.0
    trail_percent: Optional[float] = None
    decision_score: Optional[float] = None
    strategy: str = STRATEGY
    eligible: bool = True
    selection_reached: bool = True
    proposed_order_type: str = "limit"
    decision_id: str = ""
    decision_hash: str = ""

    def payload(self) -> dict:
        data = asdict(self)
        data.pop("decision_id", None)
        data.pop("decision_hash", None)
        data["symbol"] = self.symbol.upper()
        data["side"] = self.side.lower()
        return data

    @classmethod
    def create(cls, **kwargs) -> "FrozenDecision":
        draft = cls(**kwargs)
        digest = hashlib.sha256(_canonical(draft.payload()).encode()).hexdigest()
        return cls(**{**kwargs, "symbol": draft.symbol.upper(),
                      "side": draft.side.lower(),
                      "decision_id": f"pilot-{digest[:20]}",
                      "decision_hash": digest})


class PilotStore:
    """SQLite freeze/consume/evidence store (separate from intent store)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if self.path.parent:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=10.0)
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS frozen_decisions (
              decision_id TEXT PRIMARY KEY,
              decision_hash TEXT NOT NULL UNIQUE,
              target_session TEXT NOT NULL,
              payload_json TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'frozen',
              consumed_session TEXT,
              consumed_at TEXT,
              outcome TEXT
            );
            CREATE TABLE IF NOT EXISTS pilot_evidence (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_date TEXT NOT NULL,
              decision_id TEXT,
              outcome TEXT NOT NULL,
              payload_json TEXT NOT NULL,
              created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_pilot_evidence_session
              ON pilot_evidence(session_date, outcome);
            CREATE TABLE IF NOT EXISTS protective_stops (
              decision_id TEXT PRIMARY KEY,
              entry_client_order_id TEXT NOT NULL,
              stop_client_order_id TEXT NOT NULL UNIQUE,
              status TEXT NOT NULL,
              payload_json TEXT NOT NULL,
              updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS fill_monitor_checks (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              decision_id TEXT NOT NULL,
              entry_client_order_id TEXT NOT NULL,
              check_label TEXT NOT NULL,
              monitor_status TEXT NOT NULL,
              payload_json TEXT NOT NULL,
              checked_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_fill_monitor_decision
              ON fill_monitor_checks(decision_id, checked_at);
            """)

    def freeze(self, decision: FrozenDecision) -> FrozenDecision:
        if decision.strategy != STRATEGY:
            raise ValueError("pilot strategy must be live-trend")
        if not decision.eligible or not decision.selection_reached:
            raise ValueError("only eligible decisions with selection reached can freeze")
        if decision.side != "buy":
            raise ValueError("pilot freezes new buy entries only")
        if decision.proposed_qty < 1:
            raise ValueError("proposed_qty must be at least one share")
        if decision.pilot_qty != 1.0:
            raise ValueError("pilot_qty is capped at exactly one share")
        payload = {**decision.payload(), "decision_id": decision.decision_id,
                   "decision_hash": decision.decision_hash}
        with self.conn:
            existing = self.conn.execute(
                "SELECT decision_id,payload_json FROM frozen_decisions "
                "WHERE decision_id=? OR decision_hash=?",
                (decision.decision_id, decision.decision_hash)).fetchone()
            if existing is not None:
                raise ValueError("duplicate freeze refused")
            if decision.source_log_sha256:
                for row in self.conn.execute(
                        "SELECT payload_json FROM frozen_decisions"):
                    prior = json.loads(row[0])
                    if prior.get("source_log_sha256") == decision.source_log_sha256:
                        raise ValueError("duplicate freeze refused for source log")
            self.conn.execute(
                "INSERT INTO frozen_decisions"
                "(decision_id,decision_hash,target_session,payload_json) VALUES(?,?,?,?)",
                (decision.decision_id, decision.decision_hash,
                 decision.target_session, _canonical(payload)))
        return decision

    def get(self, decision_id: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM frozen_decisions WHERE decision_id=?", (decision_id,)).fetchone()
        if row is None:
            return None
        out = dict(row)
        out["decision"] = json.loads(out.pop("payload_json"))
        return out

    def claim_once(self, decision_id: str, session_date: str, now: datetime) -> bool:
        """Atomically consume once; every later claim returns False."""
        with self.conn:
            cur = self.conn.execute(
                "UPDATE frozen_decisions SET status='consumed',consumed_session=?,"
                "consumed_at=? WHERE decision_id=? AND status='frozen'",
                (session_date, _now_iso(now), decision_id))
            return cur.rowcount == 1

    def finish(self, decision_id: str, outcome: str) -> None:
        with self.conn:
            self.conn.execute(
                "UPDATE frozen_decisions SET outcome=? WHERE decision_id=?",
                (outcome, decision_id))

    def get_protective_stop(self, decision_id: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT payload_json FROM protective_stops WHERE decision_id=?",
            (decision_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def record_protective_stop(self, record: dict) -> dict:
        with self.conn:
            self.conn.execute(
                "INSERT INTO protective_stops(decision_id,entry_client_order_id,"
                "stop_client_order_id,status,payload_json,updated_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(decision_id) DO UPDATE SET status=excluded.status,"
                "payload_json=excluded.payload_json,updated_at=excluded.updated_at",
                (record["decision_id"], record["entry_client_order_id"],
                 record["stop_client_order_id"], record["status"],
                 _canonical(record), record.get("updated_at") or _now_iso()))
        return record

    def record_evidence(self, record: dict) -> dict:
        if record.get("outcome") not in OUTCOMES:
            raise ValueError(f"unknown pilot outcome {record.get('outcome')!r}")
        with self.conn:
            self.conn.execute(
                "INSERT INTO pilot_evidence(session_date,decision_id,outcome,payload_json,created_at)"
                " VALUES(?,?,?,?,?)",
                (record["session_date"], record.get("decision_id"), record["outcome"],
                 _canonical(record), record.get("recorded_at") or _now_iso()))
        return record

    def evidence(self, session_date: Optional[str] = None) -> list[dict]:
        if session_date:
            rows = self.conn.execute(
                "SELECT payload_json FROM pilot_evidence WHERE session_date=? ORDER BY id",
                (session_date,)).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT payload_json FROM pilot_evidence ORDER BY id").fetchall()
        return [json.loads(r[0]) for r in rows]

    def submitted_notional(self) -> float:
        """Cumulative submitted pilot notional (the $2,500 cap base).

        Sums the submission-price notional of every submitted entry,
        filled or unfilled.  Fill-monitor rows are stored in a
        separate table precisely so they never double-count here, and
        an expired/cancelled unfilled entry stays counted: the cap is
        cumulative, not outstanding exposure.
        """
        total = 0.0
        for rec in self.evidence():
            if rec.get("outcome") in {"submitted_unfilled", "submitted_filled"}:
                total += float(rec.get("submitted_notional") or 0.0)
        return total

    def record_monitor_check(self, record: dict) -> dict:
        with self.conn:
            self.conn.execute(
                "INSERT INTO fill_monitor_checks(decision_id,entry_client_order_id,"
                "check_label,monitor_status,payload_json,checked_at) VALUES(?,?,?,?,?,?)",
                (record["decision_id"], record["entry_client_order_id"],
                 record["check_label"], record["monitor_status"],
                 _canonical(record), record["checked_at"]))
        return record

    def monitor_checks(self, decision_id: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT payload_json FROM fill_monitor_checks WHERE decision_id=? ORDER BY id",
            (decision_id,)).fetchall()
        return [json.loads(r[0]) for r in rows]

    def submitted_entries(self, session_date: str) -> int:
        return sum(1 for r in self.evidence(session_date)
                   if r.get("outcome") in {"submitted_unfilled", "submitted_filled"})


def evidence_record(*, session_date: str, outcome: str, selection_reached: bool,
                    eligible_decision: bool, stop_stage: str, stop_reason: str,
                    decision: Optional[dict] = None, now: Optional[datetime] = None,
                    quote: Optional[dict] = None, quote_age: Optional[float] = None,
                    submission_timestamp: Optional[str] = None,
                    broker_ack: Optional[dict] = None,
                    fill: Optional[dict] = None,
                    reconciliation: Optional[dict] = None,
                    submitted_notional: Optional[float] = None,
                    client_order_id: Optional[str] = None) -> dict:
    return {
        "schema": "pilot-evidence-v1",
        "session_date": session_date,
        "strategy": STRATEGY,
        "outcome": outcome,
        "selection_reached": bool(selection_reached),
        "eligible_decision": bool(eligible_decision),
        "stop_stage": stop_stage,
        "stop_reason": stop_reason,
        "decision_id": (decision or {}).get("decision_id"),
        "decision_hash": (decision or {}).get("decision_hash"),
        "decision_timestamp": (decision or {}).get("decision_timestamp"),
        "symbol": (decision or {}).get("symbol"),
        "side": (decision or {}).get("side"),
        "proposed_qty": (decision or {}).get("proposed_qty"),
        "pilot_qty": (decision or {}).get("pilot_qty", 1.0) if decision else None,
        "source_log": (decision or {}).get("source_log"),
        "source_receipt": (decision or {}).get("source_receipt"),
        "source_log_sha256": (decision or {}).get("source_log_sha256"),
        "source_receipt_sha256": (decision or {}).get("source_receipt_sha256"),
        "source_recorded_at": (decision or {}).get("source_recorded_at"),
        "trail_percent": (decision or {}).get("trail_percent"),
        "submission_timestamp": submission_timestamp,
        "bid": (quote or {}).get("bid"),
        "ask": (quote or {}).get("ask"),
        "quote_timestamp": (quote or {}).get("timestamp"),
        "quote_age_seconds": quote_age,
        "client_order_id": client_order_id,
        "broker_ack": broker_ack,
        "fill": fill,
        "final_reconciliation": reconciliation,
        "submitted_notional": submitted_notional,
        "recorded_at": _now_iso(now),
    }


def evidence_from_decision_log(log_path: str | Path,
                               receipt_path: Optional[str | Path] = None) -> dict:
    """Read-only evidence from an existing preview log; no broker call."""
    log = json.loads(Path(log_path).read_text())
    receipt = json.loads(Path(receipt_path).read_text()) if receipt_path else {}
    status = str(log.get("status") or "unknown")
    blocked = status == "regime_blocked"
    selected = log.get("selected") or log.get("candidates") or []
    selection_reached = not blocked
    eligible = bool(selection_reached and selected and log.get("orders"))
    return {
        **evidence_record(
            session_date=str(log.get("date") or receipt.get("date") or "")[:10],
            outcome="no_signal" if not eligible else "unsafe_to_submit",
            selection_reached=selection_reached,
            eligible_decision=eligible,
            stop_stage="regime_gate" if blocked else "preview",
            stop_reason=(log.get("regime") or {}).get("reason") or status,
            now=None),
        "source_log": str(log_path),
        "source_receipt": str(receipt_path) if receipt_path else None,
        "preview_status": status,
        "broker_call_made": False,
    }


class FreezeRefused(ValueError):
    """Preview log/receipt cannot safely freeze a pilot decision."""


def _parse_ts(value) -> datetime:
    if not isinstance(value, str) or not value:
        raise FreezeRefused("missing timestamp")
    try:
        out = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise FreezeRefused(f"invalid timestamp {value!r}") from exc
    if out.tzinfo is None:
        out = out.replace(tzinfo=timezone.utc)
    return out.astimezone(timezone.utc)


def freeze_from_preview(store: PilotStore, log_path: str | Path,
                        receipt_path: str | Path, target_session: str,
                        *, bounds: PilotBounds = PilotBounds(),
                        now: Optional[datetime] = None) -> FrozenDecision:
    """Freeze top eligible proposed buy from a scheduled preview.

    Preparation only: reads the decision log + scheduled receipt, writes
    only PilotStore.  It never calls a broker and is not scheduled.
    Refuses blocked/stale/mismatched/no-order/sell-only/duplicate input.
    """
    log_path, receipt_path = Path(log_path), Path(receipt_path)
    try:
        log_bytes, receipt_bytes = log_path.read_bytes(), receipt_path.read_bytes()
        log, receipt = json.loads(log_bytes), json.loads(receipt_bytes)
    except (OSError, json.JSONDecodeError) as exc:
        raise FreezeRefused(f"unreadable preview log/receipt: {exc}") from exc
    if not isinstance(log, dict) or not isinstance(receipt, dict):
        raise FreezeRefused("preview log/receipt must be JSON objects")

    log_date_s, status = str(log.get("date") or ""), str(log.get("status") or "")
    if status == "regime_blocked" or (log.get("regime") or {}).get("ok") is False:
        raise FreezeRefused("regime-blocked preview cannot freeze")
    if status != "dry_run" or (log.get("regime") or {}).get("ok") is not True:
        raise FreezeRefused("only a regime-pass dry-run preview can freeze")
    if receipt.get("source") != "scheduled_preview":
        raise FreezeRefused("receipt is not from the scheduled preview")
    if str(receipt.get("date") or "") != log_date_s:
        raise FreezeRefused("receipt date does not match decision log date")
    if str(receipt.get("status") or "") != status:
        raise FreezeRefused("receipt status does not match decision log status")
    receipt_log = receipt.get("decision_log_path")
    if not receipt_log or Path(str(receipt_log)).resolve() != log_path.resolve():
        raise FreezeRefused("receipt decision_log_path does not match log path")
    if receipt.get("decision_log_name") not in (None, log_path.name):
        raise FreezeRefused("receipt decision_log_name does not match log name")
    log_universe = (log.get("universe") or {}).get("version")
    if receipt.get("universe_version") not in (None, log_universe):
        raise FreezeRefused("receipt universe version does not match log")

    try:
        log_date = date.fromisoformat(log_date_s)
        target = date.fromisoformat(target_session)
    except ValueError as exc:
        raise FreezeRefused("invalid log or target session date") from exc
    if not (bounds.start_session <= target_session <= bounds.end_session):
        raise FreezeRefused("target session outside pilot window")
    if not is_trading_day(log_date) or not is_trading_day(target):
        raise FreezeRefused("log/target date is not an NYSE trading day")
    if missing_sessions(log_date, target) != [target]:
        raise FreezeRefused("stale decision: target is not the next trading session")

    recorded_at = _parse_ts(receipt.get("recorded_at"))
    if recorded_at < session_close(log_date).astimezone(timezone.utc):
        raise FreezeRefused("receipt recorded before the decision session close")
    freeze_now = now or datetime.now(timezone.utc)
    if freeze_now.tzinfo is None:
        freeze_now = freeze_now.replace(tzinfo=timezone.utc)
    freeze_now = freeze_now.astimezone(timezone.utc)
    if freeze_now < recorded_at:
        raise FreezeRefused("freeze time precedes receipt timestamp")
    if freeze_now.astimezone(ZoneInfo("America/New_York")).date() >= target:
        raise FreezeRefused("stale decision: target session has arrived")

    selected = log.get("selected")
    orders = log.get("orders")
    if not isinstance(selected, list) or not selected:
        raise FreezeRefused("preview selected no candidates")
    if not isinstance(orders, list) or not orders:
        raise FreezeRefused("preview proposed no orders")
    by_symbol = {}
    for preview in orders:
        if isinstance(preview, dict) and preview.get("symbol"):
            by_symbol.setdefault(str(preview["symbol"]).upper(), preview)

    chosen = None
    saw_sell = False
    for symbol in selected:
        preview = by_symbol.get(str(symbol).upper())
        if not preview:
            continue
        order = preview.get("order") or {}
        side = str(order.get("side") or "").lower()
        direction = str(preview.get("direction") or "").lower()
        if side == "sell" or direction not in {"strong_up", "mild_up"}:
            saw_sell = saw_sell or side == "sell"
            continue
        if side != "buy":
            continue
        try:
            qty = float(order.get("qty"))
        except (TypeError, ValueError):
            continue
        if not math.isfinite(qty) or qty < 1:
            continue
        chosen = (str(symbol).upper(), preview, order, qty)
        break
    if chosen is None:
        raise FreezeRefused(
            "sell/short-only preview cannot freeze" if saw_sell
            else "no eligible proposed buy order in preview")

    symbol, preview, order, qty = chosen
    trail = preview.get("trail_percent")
    try:
        trail = float(trail) if trail is not None else None
    except (TypeError, ValueError):
        trail = None
    if trail is not None and not (math.isfinite(trail) and 0 < trail <= 50):
        raise FreezeRefused("preview trail_percent is invalid")
    score = preview.get("decision_score")
    decision = FrozenDecision.create(
        decision_timestamp=_now_iso(recorded_at),
        target_session=target_session, symbol=symbol, side="buy",
        proposed_qty=qty, pilot_qty=1.0,
        source_log=str(log_path.resolve()),
        source_receipt=str(receipt_path.resolve()),
        source_log_sha256=hashlib.sha256(log_bytes).hexdigest(),
        source_receipt_sha256=hashlib.sha256(receipt_bytes).hexdigest(),
        source_recorded_at=_now_iso(recorded_at),
        trail_percent=trail,
        decision_score=float(score) if isinstance(score, (int, float)) else None,
        eligible=True, selection_reached=True,
        proposed_order_type=str(order.get("order_type") or "limit"))
    try:
        return store.freeze(decision)
    except ValueError as exc:
        raise FreezeRefused(str(exc)) from exc


def independent_broker_readback(*, broker_leg, order_manager: OrderManager,
                                client_order_id: str, symbol: str) -> dict:
    """Read-only reconciliation, independent of the daily preview.

    Proposed job (not scheduled here): ats-pilot-readback, weekdays
    16:35 ET Dec 14-18 only after separate approval.  It looks up the
    client_order_id, open orders and positions; it never submits/cancels.
    """
    broker_order = broker_leg.get_by_client_order_id(client_order_id)
    intent = order_manager.get_intent(client_order_id)
    positions = broker_leg.positions()
    pos_status = getattr(broker_leg, "last_positions_status", "ok")
    open_orders = broker_leg.open_orders()
    return {
        "source": "independent_broker_readback",
        "client_order_id": client_order_id,
        "broker_order": broker_order,
        "intent_status": (intent or {}).get("status"),
        "intent_attempts": (intent or {}).get("attempts"),
        "positions_status": pos_status,
        "position": positions.get(symbol) if isinstance(positions, dict) else None,
        "open_orders_for_symbol": [o for o in (open_orders or [])
                                   if str(o.get("symbol")) == symbol],
        "reconciled": bool(broker_order and intent and
                           str(broker_order.get("client_order_id")) == client_order_id),
        "submit_called": False,
    }


class MorningHandoff:
    def __init__(self, *, store: PilotStore, broker_leg, guardian: Guardian,
                 order_manager: OrderManager, bounds: PilotBounds = PilotBounds(),
                 allow_live: Optional[Callable[[], str]] = None,
                 now_fn: Optional[Callable[[], datetime]] = None):
        self.store = store
        self.broker = broker_leg
        self.guardian = guardian
        self.manager = order_manager
        self.bounds = bounds
        self.allow_live = allow_live or (lambda: os.environ.get("ALLOW_LIVE", "0"))
        self.now_fn = now_fn or (lambda: datetime.now(timezone.utc))

    def _record(self, **kwargs) -> dict:
        return self.store.record_evidence(evidence_record(**kwargs))

    def run(self, session_date: str, decision_id: Optional[str] = None) -> dict:
        now = self.now_fn()
        if decision_id is None:
            return self._record(session_date=session_date, outcome="no_signal",
                                selection_reached=False, eligible_decision=False,
                                stop_stage="decision_lookup",
                                stop_reason="no frozen eligible decision supplied", now=now)
        row = self.store.get(decision_id)
        if row is None:
            return self._record(session_date=session_date, outcome="system_failure",
                                selection_reached=False, eligible_decision=False,
                                stop_stage="decision_lookup",
                                stop_reason="frozen decision not found", now=now)
        decision = row["decision"]
        if row["status"] != "frozen":
            return self._record(session_date=session_date, outcome="unsafe_to_submit",
                                selection_reached=True, eligible_decision=True,
                                stop_stage="consume_once",
                                stop_reason="decision already consumed; second consume/submit refused",
                                decision=decision, now=now)
        if session_date < decision["target_session"]:
            return self._record(session_date=session_date, outcome="unsafe_to_submit",
                                selection_reached=True, eligible_decision=True,
                                stop_stage="session_window",
                                stop_reason="target session has not arrived; decision not consumed",
                                decision=decision, now=now)
        if not self.store.claim_once(decision_id, session_date, now):
            return self._record(session_date=session_date, outcome="unsafe_to_submit",
                                selection_reached=True, eligible_decision=True,
                                stop_stage="consume_once",
                                stop_reason="decision already consumed; second consume/submit refused",
                                decision=decision, now=now)

        def unsafe(stage: str, reason: str, quote=None, age=None) -> dict:
            rec = self._record(session_date=session_date, outcome="unsafe_to_submit",
                               selection_reached=True, eligible_decision=True,
                               stop_stage=stage, stop_reason=reason,
                               decision=decision, now=self.now_fn(),
                               quote=quote, quote_age=age)
            self.store.finish(decision_id, rec["outcome"])
            return rec

        try:
            if not (self.bounds.start_session <= session_date <= self.bounds.end_session):
                return unsafe("session_window", "outside Dec 14-18 pilot window; no entry")
            if session_date != decision["target_session"]:
                return unsafe("stale_decision",
                              "decision target session does not match; stale decisions are not carried")
            if self.store.submitted_entries(session_date) >= self.bounds.max_new_entries_per_session:
                return unsafe("session_cap", "one new entry already submitted this session")
            if str(self.allow_live()) != "0":
                return unsafe("paper_only", "ALLOW_LIVE is not 0; live disabled requirement failed")
            if getattr(self.broker, "mode", "paper") != "paper" or not getattr(self.broker, "enabled", True):
                return unsafe("paper_only", "broker leg is not an enabled paper leg")
            if Path(self.guardian.cfg.kill_switch_path).exists():
                return unsafe("kill_switch", "kill switch engaged")
            if not self.guardian.can_trade():
                return unsafe("guardian", f"Guardian halted: {self.guardian.state.halt_reason}")

            quote = self.broker.latest_quote(decision["symbol"])
            if not quote:
                return unsafe("quote", "quote unavailable")
            try:
                bid, ask = float(quote["bid"]), float(quote["ask"])
            except (KeyError, TypeError, ValueError):
                return unsafe("quote", "quote malformed", quote=quote)
            age = quote_age_seconds(quote, self.now_fn())
            if not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask):
                return unsafe("quote", "quote invalid or crossed", quote, age)
            if age is None or age > self.bounds.max_quote_age_seconds:
                return unsafe("quote", "quote stale or timestamp unavailable", quote, age)
            mid = (bid + ask) / 2.0
            if (ask - bid) / mid > self.bounds.max_spread_pct:
                return unsafe("quote", "quoted spread above pilot bound", quote, age)
            if ask > self.bounds.max_entry_notional:
                return unsafe("dollar_cap", "one-share ask exceeds per-entry dollar cap", quote, age)
            if self.store.submitted_notional() + ask > self.bounds.max_pilot_notional:
                return unsafe("dollar_cap", "pilot total dollar cap would be exceeded", quote, age)

            positions = self.broker.positions()
            pos_status = getattr(self.broker, "last_positions_status", "ok")
            if pos_status != "ok" or not isinstance(positions, dict):
                return unsafe("positions", "positions unavailable; unsafe to submit", quote, age)
            try:
                for payload in positions.values():
                    float(payload["qty"]); float(payload["notional"])
            except (KeyError, TypeError, ValueError):
                return unsafe("positions", "positions malformed; unsafe to submit", quote, age)
            if decision["symbol"] in positions:
                return unsafe("positions", "symbol already held; not mixing lots", quote, age)
            open_orders = self.broker.open_orders()
            if open_orders is None:
                return unsafe("open_orders", "open orders unavailable", quote, age)
            if any(str(o.get("symbol")) == decision["symbol"] for o in open_orders):
                return unsafe("open_orders", "open order already exists for symbol", quote, age)
            if self.manager.is_blocked(decision["symbol"], account="paper"):
                return unsafe("intent_store", "unresolved intent blocks symbol", quote, age)

            order = {"symbol": decision["symbol"], "side": "buy", "qty": 1.0,
                     "order_type": "limit", "limit_price": round(ask, 2)}
            equity = float(self.broker.equity() or 0.0)
            ok, reason = self.guardian.validate_order(order, last_price=mid,
                                                      equity=equity, positions=positions)
            if not ok:
                return unsafe("guardian", reason, quote, age)

            intent = build_intent(
                design_id=STRATEGY, trading_day=session_date,
                symbol=decision["symbol"], side="buy", qty=1.0,
                order_type="limit", limit_price=order["limit_price"],
                inputs_hash=compute_inputs_hash({
                    "pilot_decision_id": decision_id,
                    "pilot_decision_hash": decision["decision_hash"]}),
                account="paper")
            submission_ts = _now_iso(self.now_fn())
            result = self.guardian.submit(
                order,
                lambda _order: self.manager.submit(
                    intent, self.broker.submit,
                    lookup_fn=self.broker.get_by_client_order_id,
                    claimed_by="pilot-morning-handoff",
                    sleep_fn=lambda _s: None, grace_seconds=0.0, max_polls=3))
            if result is None:
                rec = self._record(session_date=session_date, outcome="system_failure",
                                   selection_reached=True, eligible_decision=True,
                                   stop_stage="guardian_submit",
                                   stop_reason="Guardian refused submission",
                                   decision=decision, now=self.now_fn(), quote=quote,
                                   quote_age=age, submission_timestamp=submission_ts,
                                   client_order_id=intent["intent_id"])
                self.store.finish(decision_id, rec["outcome"])
                return rec

            readback = independent_broker_readback(
                broker_leg=self.broker, order_manager=self.manager,
                client_order_id=intent["intent_id"], symbol=decision["symbol"])
            broker_order = readback.get("broker_order") or {}
            filled_qty = float(broker_order.get("filled_qty") or result.get("filled_qty") or 0.0)
            status = str(result.get("status") or "").upper()
            if status in {"FILLED", "PARTIALLY_FILLED"} or filled_qty > 0:
                outcome = "submitted_filled"
            elif status in {"SUBMITTED", "DONE_FOR_DAY"}:
                outcome = "submitted_unfilled"
            else:
                outcome = "system_failure"
            rec = self._record(
                session_date=session_date, outcome=outcome,
                selection_reached=True, eligible_decision=True,
                stop_stage="submitted" if outcome != "system_failure" else "broker_ack",
                stop_reason=f"intent status {status or 'unknown'}",
                decision=decision, now=self.now_fn(), quote=quote, quote_age=age,
                submission_timestamp=submission_ts,
                broker_ack={"intent_status": status,
                            "broker_order_id": result.get("broker_order_id"),
                            "attempts": result.get("attempts")},
                fill={"filled_qty": filled_qty,
                      "filled_avg_price": broker_order.get("filled_avg_price")},
                reconciliation=readback,
                submitted_notional=round(ask, 2) if outcome != "system_failure" else None,
                client_order_id=intent["intent_id"])
            self.store.finish(decision_id, outcome)
            return rec
        except Exception as exc:  # unexpected: consumed, never retry-submit
            rec = self._record(session_date=session_date, outcome="system_failure",
                               selection_reached=True, eligible_decision=True,
                               stop_stage="exception",
                               stop_reason=f"{type(exc).__name__}: {exc}",
                               decision=decision, now=self.now_fn())
            self.store.finish(decision_id, rec["outcome"])
            return rec

    def _protective_readback(self, stop_coid: str, symbol: str) -> dict:
        lookup = self.broker.get_by_client_order_id(stop_coid)
        open_orders = self.broker.open_orders()
        open_stop = next((o for o in (open_orders or [])
                          if str(o.get("client_order_id")) == stop_coid), None)
        other_stops = [o for o in (open_orders or [])
                       if str(o.get("symbol")) == symbol
                       and str(o.get("order_type") or "").lower() == "trailing_stop"
                       and str(o.get("client_order_id")) != stop_coid]
        return {"lookup": lookup, "open_stop": open_stop,
                "other_open_trailing_stops": other_stops,
                "open_orders_available": open_orders is not None}

    def attach_protective_stop(self, decision_id: str,
                               entry_client_order_id: str) -> dict:
        """Attach one trailing stop after broker-confirmed fill.

        Fake-broker rehearsal only in preparation; not scheduled/wired.
        Deterministic stop id is ``<entry client_order_id>-trail``.
        Lookup/read-back precedes attach; an existing/open stop is
        returned without a second attach.  Ambiguous attach failure is
        recorded unconfirmed and never blindly retried.
        """
        row = self.store.get(decision_id)
        if row is None:
            raise KeyError(decision_id)
        decision = row["decision"]
        symbol = decision["symbol"]
        stop_coid = f"{entry_client_order_id}-trail"
        base = {"decision_id": decision_id,
                "entry_client_order_id": entry_client_order_id,
                "stop_client_order_id": stop_coid, "symbol": symbol,
                "trail_percent": decision.get("trail_percent"),
                "updated_at": _now_iso(self.now_fn())}
        if row["status"] != "consumed":
            return {**base, "status": "refused_not_consumed",
                    "attach_called": False}
        if str(self.allow_live()) != "0" or getattr(self.broker, "mode", "paper") != "paper" \
                or not getattr(self.broker, "enabled", True):
            return {**base, "status": "refused_not_paper", "attach_called": False}
        if Path(self.guardian.cfg.kill_switch_path).exists():
            return {**base, "status": "refused_kill_switch", "attach_called": False}
        trail = decision.get("trail_percent")
        if not isinstance(trail, (int, float)) or not (0 < float(trail) <= 50):
            return {**base, "status": "blocked_missing_trail_percent",
                    "attach_called": False}
        intent = self.manager.get_intent(entry_client_order_id)
        if not intent or intent.get("design_id") != STRATEGY \
                or intent.get("account") != "paper" \
                or intent.get("symbol") != symbol or intent.get("side") != "buy":
            return {**base, "status": "refused_intent_mismatch",
                    "attach_called": False}
        readback = independent_broker_readback(
            broker_leg=self.broker, order_manager=self.manager,
            client_order_id=entry_client_order_id, symbol=symbol)
        broker_order = readback.get("broker_order") or {}
        filled = float(broker_order.get("filled_qty") or 0.0)
        position = readback.get("position") or {}
        held = float(position.get("qty") or 0.0)
        base.update({"entry_readback": readback, "filled_qty": filled,
                     "held_qty": held})
        if not readback.get("reconciled") or filled <= 0 or held <= 0:
            return {**base, "status": "refused_fill_unconfirmed",
                    "attach_called": False}
        if held > 1.000001:
            return {**base, "status": "refused_position_over_pilot_cap",
                    "attach_called": False}
        qty = min(1.0, filled, held)

        prior = self.store.get_protective_stop(decision_id)
        stop_rb = self._protective_readback(stop_coid, symbol)
        base["stop_readback_before"] = stop_rb
        if stop_rb["other_open_trailing_stops"]:
            return {**base, "status": "refused_existing_other_stop",
                    "attach_called": False}
        open_stop = stop_rb["open_stop"]
        if open_stop:
            if str(open_stop.get("symbol")) != symbol \
                    or str(open_stop.get("side")).lower() != "sell" \
                    or str(open_stop.get("order_type")).lower() != "trailing_stop" \
                    or abs(float(open_stop.get("qty") or 0) - qty) > 1e-9:
                return {**base, "status": "refused_existing_stop_mismatch",
                        "attach_called": False}
            record = {**base, "status": "attached_confirmed", "qty": qty,
                      "stop": open_stop, "attach_called": False,
                      "already_attached": True}
            return self.store.record_protective_stop(record)
        lookup = stop_rb["lookup"]
        if lookup:
            return {**base, "status": "refused_existing_stop_terminal_or_unconfirmed",
                    "attach_called": False, "stop": lookup}
        if prior and prior.get("status") == "attach_unconfirmed":
            return {**base, "status": "attach_unconfirmed",
                    "attach_called": False,
                    "reason": "prior ambiguous attach; lookup still absent; manual resolution required"}
        attach = getattr(self.broker, "attach_trailing_stop", None)
        if attach is None:
            return {**base, "status": "blocked_no_attach_component",
                    "attach_called": False}
        try:
            stop = attach(symbol, qty, float(trail), client_order_id=stop_coid)
        except Exception as exc:
            stop = None
            base["attach_error"] = f"{type(exc).__name__}: {exc}"
        stop_rb_after = self._protective_readback(stop_coid, symbol)
        base["stop_readback_after"] = stop_rb_after
        open_stop = stop_rb_after["open_stop"]
        if stop and open_stop and str(open_stop.get("symbol")) == symbol \
                and str(open_stop.get("side")).lower() == "sell" \
                and str(open_stop.get("order_type")).lower() == "trailing_stop" \
                and abs(float(open_stop.get("qty") or 0) - qty) <= 1e-9:
            record = {**base, "status": "attached_confirmed", "qty": qty,
                      "stop": open_stop, "attach_called": True,
                      "already_attached": False}
            return self.store.record_protective_stop(record)
        if open_stop:
            record = {**base, "status": "attached_confirmed", "qty": qty,
                      "stop": open_stop, "attach_called": True,
                      "already_attached": False,
                      "recovered_by_lookup_after_ambiguous_attach": True}
            return self.store.record_protective_stop(record)
        record = {**base, "status": "attach_unconfirmed", "qty": qty,
                  "stop": stop, "attach_called": True,
                  "reason": "attach returned no confirmable open stop; do not retry blindly"}
        return self.store.record_protective_stop(record)

    def cancel_protective_stop(self, decision_id: str) -> dict:
        """Cancel/confirm semantics for a later exit.

        Confirmation requires a terminal lookup status (cancelled or
        filled) and absence from open orders.  Absence alone, a None
        cancel response, or a non-terminal lookup is unconfirmed: do
        not submit another exit and do not blindly retry.
        """
        prior = self.store.get_protective_stop(decision_id)
        if not prior:
            return {"decision_id": decision_id, "status": "no_stop_record",
                    "cancel_called": False, "confirmed": False}
        symbol, stop_coid = prior["symbol"], prior["stop_client_order_id"]
        before = self._protective_readback(stop_coid, symbol)
        lookup = before["lookup"] or {}
        status = str(lookup.get("status") or "").lower()
        terminal = {"cancelled", "canceled", "filled", "expired", "rejected"}
        if status in terminal and not before["open_stop"]:
            record = {**prior, "status": f"{status}_confirmed",
                      "confirmed": True, "cancel_called": False,
                      "stop_readback": before, "updated_at": _now_iso(self.now_fn())}
            return self.store.record_protective_stop(record)
        if not before["open_stop"] and not lookup:
            record = {**prior, "status": "cancel_unconfirmed",
                      "confirmed": False, "cancel_called": False,
                      "reason": "stop absent from lookup/open orders; absence is not confirmation",
                      "stop_readback": before, "updated_at": _now_iso(self.now_fn())}
            return self.store.record_protective_stop(record)
        cancel = getattr(self.broker, "cancel_order", None)
        if cancel is None:
            return {**prior, "status": "blocked_no_cancel_component",
                    "confirmed": False, "cancel_called": False}
        try:
            result = cancel(client_order_id=stop_coid)
        except Exception as exc:
            result = {"error": f"{type(exc).__name__}: {exc}"}
        after = self._protective_readback(stop_coid, symbol)
        after_status = str((after["lookup"] or {}).get("status") or "").lower()
        confirmed = after_status in terminal and not after["open_stop"]
        record = {**prior,
                  "status": f"{after_status}_confirmed" if confirmed else "cancel_unconfirmed",
                  "confirmed": confirmed, "cancel_called": True,
                  "cancel_result": result, "stop_readback": after,
                  "updated_at": _now_iso(self.now_fn())}
        return self.store.record_protective_stop(record)


    def reconcile_consumed(self, decision_id: str, client_order_id: str) -> dict:
        """Restart/retry path after ambiguity: lookup only, never submit."""
        row = self.store.get(decision_id)
        if row is None:
            raise KeyError(decision_id)
        intent = self.manager.reconcile(
            {"intent_id": client_order_id},
            lookup_fn=self.broker.get_by_client_order_id,
            grace_seconds=0.0, max_polls=3, sleep_fn=lambda _s: None)
        return independent_broker_readback(
            broker_leg=self.broker, order_manager=self.manager,
            client_order_id=client_order_id,
            symbol=row["decision"]["symbol"]) | {"intent_after_reconcile": intent}

    def outstanding_exposure(self, symbol: Optional[str] = None) -> dict:
        """Outstanding pilot exposure from broker state (read-only).

        Held positions at position notional plus the unfilled remainder
        of open pilot buys at their limit price (filled_avg_price
        fallback).  A working buy counts here while it is open; an
        expired/cancelled unfilled buy drops out.  This is exposure,
        not the cumulative cap: see PilotBounds.
        """
        positions = self.broker.positions() or {}
        open_orders = self.broker.open_orders() or []
        held = 0.0
        for sym, payload in positions.items():
            if symbol is None or sym == symbol:
                held += float(payload.get("notional") or 0.0)
        working = 0.0
        for order in open_orders:
            if symbol is not None and str(order.get("symbol")) != symbol:
                continue
            if str(order.get("side", "")).lower() != "buy":
                continue
            remaining = float(order.get("qty") or 0.0) - float(order.get("filled_qty") or 0.0)
            if remaining <= 0:
                continue
            price = order.get("limit_price")
            if price is None:
                price = order.get("filled_avg_price")
            working += remaining * float(price or 0.0)
        return {"held_notional": held, "working_buy_notional": working,
                "outstanding_notional": held + working}

    def monitor_open_order(self, decision_id: str, entry_client_order_id: str,
                           *, check_label: str = "ats-pilot-readback-16:35",
                           now: Optional[datetime] = None) -> dict:
        """Detect a delayed fill and confirm the protective stop.

        This is the delayed-fill monitor, owned by the proposed
        ``ats-pilot-readback`` job (16:35 ET, Dec 14-18).  It reuses
        the existing lifecycle only: ``OrderManager.reconcile_open_intents``
        adopts the broker's current order status by lookup, then
        ``independent_broker_readback`` reads order/positions/open
        orders, then ``attach_protective_stop`` attaches the stop for
        the actual filled quantity.  It never submits an entry and
        never re-submits anything.

        The morning job exits when it submits; it does NOT watch the
        order afterwards.  Detection latency is therefore the gap
        between the morning submission (~09:35 ET) and this check
        (16:35 ET): about 7h00m worst case for a fill just after
        submission.  The 16:30 decision report and 17:30 heartbeat do
        not detect fills (read-only report; heartbeat file only), so
        16:35 is the only same-day detector in the current schedule.

        Restart-safe: the broker/intent stores are persistent, the
        reconcile is lookup-only, the stop id is deterministic, and a
        second monitor call returns ``already_attached`` without a
        second attach.  An ambiguous stop acknowledgment is recorded
        ``filled_stop_unconfirmed`` and is never blindly retried: the
        position stays unprotected-unconfirmed until a human resolves
        it from the broker's own records.
        """
        checked = now or self.now_fn()
        row = self.store.get(decision_id)
        if row is None:
            return {"decision_id": decision_id,
                    "entry_client_order_id": entry_client_order_id,
                    "check_label": check_label, "checked_at": _now_iso(checked),
                    "monitor_status": "unknown_decision", "stop_confirmed": False,
                    "detection_latency_seconds": None}
        decision = row["decision"]
        symbol = decision["symbol"]

        submission_ts = None
        for rec in self.store.evidence():
            if rec.get("decision_id") == decision_id and rec.get("submission_timestamp"):
                submission_ts = rec["submission_timestamp"]
        latency = None
        if submission_ts:
            try:
                submitted_at = _parse_ts(submission_ts)
                latency = (checked.astimezone(timezone.utc) - submitted_at).total_seconds()
            except FreezeRefused:
                latency = None

        # Adopt the broker's current status first (lookup-only, B16).
        try:
            adopted = self.manager.reconcile_open_intents(
                lookup_fn=self.broker.get_by_client_order_id,
                symbol=symbol, account="paper")
        except Exception as exc:  # noqa: BLE001 - lookup failure is a monitor result
            adopted = []
            lookup_error = f"{type(exc).__name__}: {exc}"
        else:
            lookup_error = None
        readback = independent_broker_readback(
            broker_leg=self.broker, order_manager=self.manager,
            client_order_id=entry_client_order_id, symbol=symbol)
        broker_order = readback.get("broker_order") or {}
        filled = float(broker_order.get("filled_qty") or 0.0)
        held = float((readback.get("position") or {}).get("qty") or 0.0)
        order_status = str(broker_order.get("status") or "").lower()
        intent_status = readback.get("intent_status")
        exposure = self.outstanding_exposure(symbol)
        base = {"decision_id": decision_id,
                "entry_client_order_id": entry_client_order_id,
                "symbol": symbol, "check_label": check_label,
                "checked_at": _now_iso(checked),
                "detection_latency_seconds": latency,
                "submission_timestamp": submission_ts,
                "broker_status": order_status or None,
                "intent_status": intent_status,
                "filled_qty": filled, "held_qty": held,
                "broker_order_id": broker_order.get("broker_order_id"),
                "reconciled_intents": len(adopted),
                "lookup_error": lookup_error,
                "readback": readback,
                "outstanding_exposure": exposure,
                "stop_confirmed": False, "stop": None,
                "submit_calls_observed": None}

        if not broker_order and intent_status not in {"FILLED", "SUBMITTED",
                                                      "PARTIALLY_FILLED", "DONE_FOR_DAY"}:
            result = {**base, "monitor_status": "fill_unconfirmed",
                      "reason": "broker lookup inconclusive; no stop attempted"}
            return self.store.record_monitor_check(result)
        if filled > 0:
            if held <= 0:
                result = {**base, "monitor_status": "filled_position_missing",
                          "reason": "broker reports a fill but no held position; manual resolution required"}
                return self.store.record_monitor_check(result)
            attach = self.attach_protective_stop(decision_id, entry_client_order_id)
            stop_coid = f"{entry_client_order_id}-trail"
            qty = min(1.0, filled, held)
            rb = self._protective_readback(stop_coid, symbol)
            open_stop = rb["open_stop"]
            confirmed = bool(
                attach.get("status") == "attached_confirmed" and open_stop
                and str(open_stop.get("symbol")) == symbol
                and str(open_stop.get("side")).lower() == "sell"
                and str(open_stop.get("order_type")).lower() == "trailing_stop"
                and abs(float(open_stop.get("qty") or 0) - qty) <= 1e-9)
            if confirmed:
                result = {**base, "monitor_status": "filled_stop_confirmed",
                          "stop_confirmed": True, "stop": open_stop,
                          "stop_status": attach.get("status"),
                          "stop_qty": qty}
            else:
                result = {**base, "monitor_status": "filled_stop_unconfirmed",
                          "stop_confirmed": False, "stop": open_stop,
                          "stop_status": attach.get("status"),
                          "stop_qty": qty,
                          "reason": "stop attach not confirmable by lookup + open orders; "
                                    "do not retry blindly; position unprotected-unconfirmed"}
            return self.store.record_monitor_check(result)
        if order_status in {"expired", "cancelled", "canceled", "rejected"}:
            result = {**base, "monitor_status": "expired_unfilled",
                      "reason": f"DAY order ended {order_status} with no fill"}
            return self.store.record_monitor_check(result)
        if order_status in {"submitted", "partially_filled", "done_for_day"} or not order_status:
            result = {**base, "monitor_status": "still_open_unfilled",
                      "reason": "entry order still working, no fill yet; no stop (nothing held)"}
            return self.store.record_monitor_check(result)
        result = {**base, "monitor_status": "fill_unconfirmed",
                  "reason": f"unrecognized broker status {order_status!r}; no stop attempted"}
        return self.store.record_monitor_check(result)
