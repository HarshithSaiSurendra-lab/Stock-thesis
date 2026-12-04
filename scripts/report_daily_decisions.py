"""Read-only daily decision report: connect each frozen preview to its outcome.

The daily preview (main.py --dry-run) freezes a decision every session
and writes it to .cache/decision_logs/ — what ATS selected or skipped,
and why (regime verdict, per-symbol skip reasons). Nothing in the repo
reads those logs back to learn from them. This script closes that loop.

For each decision log it records:
  - the decision date, status, and regime verdict;
  - what ATS selected (symbols) and what it skipped (with reasons);
  - for each selected symbol, the FIRST ELIGIBLE PRICE: the open of the
    first NYSE session strictly after the decision date (the preview is
    taken at 16:15, after the close, so the next session's open is the
    first price at which the previewed order could have executed);
  - the 20-trading-day forward return from that entry open
    (close of session E+19 / open of session E - 1), once the window
    has matured — "pending" until the bars contain session E+19;
  - the same 20-day forward return for SPY over the same window, and
    each selection's excess vs SPY, once both are mature.

ANCHOR: each row is anchored to ONE log — the SCHEDULED preview's
log. The authoritative anchor is a SCHEDULED PREVIEW RECEIPT
(.cache/decision_logs/scheduled_preview_receipts/<date>.json), written
by run_daily.py when the scheduled 16:15 preview completes, recording
the EXACT decision-log path it produced. A row anchored by a receipt
is labelled "recorded" — a fact, not an inference. For older dates
with no receipt, the row falls back to the time-window inference (a
log whose UTC timestamp converts to America/New_York on the decision
date with a local time in [16:00, 17:00)) and is labelled "inferred".
A later rerun that changes a selection does NOT override the anchor —
the row still shows the original scheduled decision, and the rerun is
listed (path, timestamp, status, selection) so it stays identifiable.
When no log is in the window and there is no receipt, the row falls
back to the latest log and is flagged. A date is marked AMBIGUOUS
when its logs disagree (different status or different selection), when
there is no scheduled preview, or when a receipt points to a missing
log. Ambiguous dates stay visible — they are never cleaned up.

PENDING PREVIEW: when the report runs at or after 16:15 ET and
today's scheduled preview has produced no receipt and no decision log
yet, the report adds a PENDING row for today ("scheduled preview
still running or did not complete") instead of silently omitting the
day. Before 16:15 ET (the preview has not started) no pending row is
added.

ABSTENTIONS vs SELECTIONS: the report keeps two learning sets apart.
A selection's outcome is a proposed trade's outcome. An abstention
(a decision with no selection — a day ATS sat out) is reported with
the benchmark's later outcome as the market's result on that sat-out
day, never counted as a trade ATS proposed. The markdown renders the
two sets in separate sections.

FORECAST WINDOW: 20 trading days, matching the ranker's 20-day horizon
and the fresh-validation gate's label horizon. A decision's outcome is
mature only when the price data contains the close of session E+19.

PRICE SOURCE: daily bars from the Alpaca data API via universe.
_rest_daily_bars (read-only GETs, the same path the universe builder
uses; B5 bounded retries, None on failure = "price data unavailable").
The on-disk bar cache (.cache/bars/) is stale for most symbols (it ends
2026-10-13 for 80 of 133 symbols), so the report fetches on demand
rather than trusting it. The prices the report used are recorded in its
output JSON, so a run is reproducible from the JSON.

READ-ONLY: no orders, no intent store, no guardian, no strategy or
config change, no experiment registration change, no January-criteria
change. It reads decision logs, fetches bars (GETs only), and writes
one report JSON under .cache/decision_reports/. A symbol with no price
data is reported as "unavailable", never invented.

Usage:
  .venv/bin/python scripts/report_daily_decisions.py
      [--log-dir .cache/decision_logs] [--out-dir .cache/decision_reports]
      [--horizon 20] [--benchmark SPY]

Exit codes: 0 = the report ran and was written (even if every outcome
is pending or a price is unavailable); 1 = the report itself could not
run (e.g. no decision logs found, or the config could not load).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import pandas as pd  # noqa: E402

from config import TradingConfig, load_dotenv  # noqa: E402
from universe import _rest_daily_bars  # noqa: E402

HORIZON_SESSIONS = 20
BENCHMARK = "SPY"


def _parse_date(value) -> date | None:
    """Parse a decision-log date (YYYY-MM-DD string) to a date, or None."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value).strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _trading_sessions(start: date, end: date) -> list[date]:
    """NYSE trading sessions from `start` to `end` inclusive, as dates.

    Uses pandas_market_calendars (the same source the fresh-validation
    gate uses for its session arithmetic), so a weekend or holiday is
    never counted as a session.
    """
    import pandas_market_calendars as mcal

    cal = mcal.get_calendar("NYSE")
    schedule = cal.schedule(start_date=start, end_date=end)
    return [d.date() for d in schedule.index]


def _entry_session(decision_date: date, sessions: list[date]) -> date | None:
    """The first trading session strictly after the decision date."""
    for s in sessions:
        if s > decision_date:
            return s
    return None


def _bars_by_date(frame: pd.DataFrame) -> dict[date, dict]:
    """Index a daily-bars frame by session date -> {open, close}."""
    out = {}
    if frame is None or frame.empty:
        return out
    for ts, row in frame.iterrows():
        try:
            d = pd.Timestamp(ts).date()
        except (TypeError, ValueError):
            continue
        open_px = row.get("open")
        close_px = row.get("close")
        if open_px is None or close_px is None:
            continue
        try:
            out[d] = {"open": float(open_px), "close": float(close_px)}
        except (TypeError, ValueError):
            continue
    return out


def _forward_return(bars: dict[date, dict], entry: date,
                    sessions: list[date], horizon: int) -> dict:
    """20-session forward return from the entry open.

    Entry session E is the first session after the decision date. The
    window is sessions E..E+(horizon-1); the exit close is the close of
    session E+(horizon-1). The return is close(E+horizon-1)/open(E)-1.
    Mature only when the bars contain that exit close.

    "pending" means time has not passed yet: the entry or exit session
    is after the latest bar we have (the session has not been traded /
    bar'd yet). "unavailable" means a data gap: the session is on or
    before the latest bar date but we have no bar for it (or the fetch
    returned nothing). A pending window is never reported as a return.
    """
    latest_bar = max(bars) if bars else None
    if entry not in sessions:
        return {"status": "unavailable",
                "reason": "entry session not in session list"}
    entry_idx = sessions.index(entry)
    exit_idx = entry_idx + horizon - 1
    if exit_idx >= len(sessions):
        return {"status": "pending",
                "reason": "session list ends before the window closes"}
    exit_session = sessions[exit_idx]
    entry_bar = bars.get(entry)
    if entry_bar is None:
        if latest_bar is not None and entry > latest_bar:
            return {"status": "pending",
                    "reason": f"entry session {entry} has not occurred yet"}
        return {"status": "unavailable",
                "reason": f"no bars for entry session {entry}"}
    exit_bar = bars.get(exit_session)
    if exit_bar is None:
        if latest_bar is not None and exit_session > latest_bar:
            return {"status": "pending",
                    "reason": f"bars end before exit session {exit_session}"}
        return {"status": "unavailable",
                "reason": f"no bars for exit session {exit_session}"}
    entry_open = entry_bar["open"]
    exit_close = exit_bar["close"]
    if not entry_open or entry_open <= 0:
        return {"status": "unavailable",
                "reason": "entry open is not positive"}
    return {
        "status": "mature",
        "entry_session": str(entry),
        "exit_session": str(exit_session),
        "first_eligible_price": round(entry_open, 4),
        "exit_close": round(exit_close, 4),
        "forward_return": round(exit_close / entry_open - 1, 6),
    }


def _log_timestamp(path: Path) -> str:
    """The UTC timestamp embedded in a decision-log filename.

    Filenames are {date}_{status}_{YYYYMMDDTHHMMSSZ}.json. Sorting by
    filename alone does NOT order by time (the status sorts before the
    timestamp), so the dedup sorts by this timestamp instead.
    """
    stem = path.stem
    tail = stem.rsplit("_", 1)[-1]
    # YYYYMMDD (8) + T (1) + HHMMSS (6) + Z (1) = 16 chars.
    if len(tail) == 16 and tail[8] == "T" and tail.endswith("Z"):
        return tail
    return ""


def _parse_log_timestamp(tail: str) -> datetime | None:
    """Parse a decision-log filename timestamp (YYYYMMDDTHHMMSSZ) to an
    aware UTC datetime, or None when it does not parse."""
    try:
        return datetime.strptime(tail, "%Y%m%dT%H%M%SZ").replace(
            tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _is_scheduled_preview(ts: datetime | None, decision_date: date) -> bool:
    """Is this log the SCHEDULED preview for its decision date?

    The daily preview runs at ~16:15 ET (cron ats-daily-run, weekdays
    16:15). A log is the scheduled preview for its decision date when
    its UTC timestamp converts to America/New_York on that date and
    the local time is in [16:00, 17:00). The window is wide enough
    for a run that fires a few minutes early (the Nov 30 run fired at
    16:12) and for the log to be written a few minutes after the run
    starts. A dev run or a manual rerun lands outside the window
    (e.g. the Nov 17 logs at 23:30 EST, or a rerun at 18:00 ET) and
    is NOT the scheduled preview. DST is handled by the zone, not by
    a fixed UTC offset.
    """
    if ts is None:
        return False
    try:
        from zoneinfo import ZoneInfo
        local = ts.astimezone(ZoneInfo("America/New_York"))
    except Exception:
        return False
    return (local.date() == decision_date
            and local.hour == 16)


def _read_receipts(log_dir: Path) -> dict[date, dict]:
    """Scheduled-preview receipts: date -> receipt record.

    A receipt is written by run_daily.py (the scheduled 16:15 job)
    when it completes, recording the EXACT decision-log path it
    produced. It is the authoritative anchor for that date — a fact,
    not an inference. Receipts live in
    <log_dir>/scheduled_preview_receipts/ (one JSON per date). A
    receipt whose log path is missing is still returned here; the
    grouping step flags it (the log may have been pruned).
    """
    receipts: dict[date, dict] = {}
    receipt_dir = log_dir / "scheduled_preview_receipts"
    if not receipt_dir.is_dir():
        return receipts
    for path in sorted(receipt_dir.glob("*.json")):
        try:
            rec = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        d = _parse_date(rec.get("date"))
        if d is None:
            continue
        log_path = rec.get("decision_log_path")
        if not log_path:
            continue
        receipts[d] = {"date": d,
                       "decision_log_path": str(log_path),
                       "recorded_at": rec.get("recorded_at"),
                       "run_id": rec.get("run_id"),
                       "status": rec.get("status")}
    return receipts


def _ny_decision_date(log: dict, ts: datetime | None) -> date | None:
    """The New York decision date for one decision log.

    The grouping date is the America/New_York date of the decision,
    not the UTC date. The log's `date` field is the UTC date
    (strategy_runner records it that way), so a run in the late
    evening in New York lands on the NEXT UTC date — e.g. a manual
    verification run at 23:27 EST Dec 1 (04:27 UTC Dec 2) carries
    `date` 2026-12-02 but its New York decision date is Dec 1.
    Grouping by the UTC date puts that run under Dec 2; grouping by
    the New York date puts it under Dec 1, with the Dec 1 scheduled
    preview — the decision it actually re-ran.

    The date comes from the UTC timestamp embedded in the filename
    (the same timestamp used for ordering within a group), converted
    to America/New_York. When the filename has no parseable
    timestamp, fall back to the log's `date` field (the UTC date).
    DST is handled by the zone, not by a fixed UTC offset.
    """
    if ts is not None:
        try:
            from zoneinfo import ZoneInfo
            return ts.astimezone(ZoneInfo("America/New_York")).date()
        except Exception:
            pass
    return _parse_date(log.get("date"))


def _read_decision_logs(log_dir: Path,
                        receipts: dict[date, dict] | None = None) -> tuple[list[dict], int]:
    """All decision logs in the dir, one group per decision date.

    The decision date is the NEW YORK date (see _ny_decision_date),
    not the UTC date in the log's `date` field. A late-evening New
    York run therefore groups with the day it decided, not the next
    UTC day. Receipts are keyed by the date their scheduled preview
    recorded; a scheduled preview runs at 16:15 ET, so its UTC date
    and its New York date are the same calendar day, and the receipt
    keys already match the New York grouping dates. Historical
    receipts are preserved as written — this change regroups the
    logs, it does not rewrite any receipt.

    The daily job writes one log per run, and a date can have more
    than one (re-runs, development runs). Each date's group has:
      - anchor: the log the row is built from. This is the log the
        SCHEDULED PREVIEW RECEIPT names (anchor_source "recorded")
        when a receipt exists for the date — the exact path the
        scheduled preview recorded, a fact. Otherwise it is the
        earliest log in the 16:00-17:00 ET window for that date
        (anchor_source "inferred" — a time-window match, not a
        record). A later rerun that changes a selection does NOT
        override it — the row still shows the original scheduled
        decision. When no receipt exists and no log is in the window,
        the anchor falls back to the latest log, and the date is
        flagged (no scheduled preview).
      - anchor_source: "recorded" (a receipt named this log) or
        "inferred" (the time-window heuristic; all dates before the
        receipt mechanism are inferred).
      - reruns: the other logs for the date (path, timestamp, status,
        selected), kept identifiable — never silently dropped.
      - has_scheduled_preview: whether an anchor in the window exists
        (a receipt counts as one).
      - ambiguous: True when the date's logs disagree (different
        status or different selection), when there is no scheduled
        preview, or when a receipt points to a missing log.
        Ambiguity stays visible — it is never cleaned up.
    'Latest' / 'earliest' are by the UTC timestamp embedded in the
    filename, not by filename order (the status sorts before the
    timestamp, so filename order is not chronological). The UTC
    timestamp is retained for event ordering within a group.
    """
    receipts = receipts or {}
    by_date: dict[date, list[dict]] = {}
    for path in sorted(log_dir.glob("*.json")):
        try:
            log = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        tail = _log_timestamp(path)
        ts = _parse_log_timestamp(tail)
        d = _ny_decision_date(log, ts)
        if d is None:
            continue
        by_date.setdefault(d, []).append(
            {"date": d, "path": str(path), "log": log,
             "timestamp": tail, "ts": ts})
    groups = []
    duplicates = 0
    for d in sorted(by_date):
        items = sorted(by_date[d],
                       key=lambda it: (it["ts"] or datetime.min.replace(
                           tzinfo=timezone.utc), it["path"]))
        receipt = receipts.get(d)
        receipt_broken = False
        if receipt is not None:
            # The receipt names the exact log the scheduled preview
            # produced. Match it by path (resolved, so a relative
            # receipt path still matches).
            target = str(Path(receipt["decision_log_path"]).resolve())
            match = [it for it in items
                     if str(Path(it["path"]).resolve()) == target]
            if match:
                anchor = match[0]
                reruns = [it for it in items if it is not anchor]
                has_scheduled = True
                anchor_source = "recorded"
            else:
                # The receipt points to a log that is not on disk
                # (pruned, or the receipt was written for a log that
                # never landed). Do not silently fall back — flag it.
                receipt_broken = True
                anchor = items[-1]
                reruns = [it for it in items if it is not anchor]
                has_scheduled = False
                anchor_source = "inferred"
        else:
            scheduled = [it for it in items
                         if _is_scheduled_preview(it["ts"], d)]
            if scheduled:
                anchor = scheduled[0]
                reruns = [it for it in items if it is not anchor]
                has_scheduled = True
            else:
                anchor = items[-1]
                reruns = [it for it in items if it is not anchor]
                has_scheduled = False
            anchor_source = "inferred"
        duplicates += len(reruns)
        # Ambiguous when the logs disagree, when there is no
        # scheduled preview to anchor on (even a single non-scheduled
        # log is flagged — it may be a rerun, not the scheduled
        # decision, so the row is not the canonical preview), or
        # when a receipt points to a missing log.
        anchor_dec = _extract_decision(anchor["log"])
        disagree = False
        for it in reruns:
            dec = _extract_decision(it["log"])
            if (dec["status"] != anchor_dec["status"]
                    or dec["selected"] != anchor_dec["selected"]):
                disagree = True
                break
        if receipt_broken:
            reason = ("scheduled preview receipt points to a missing "
                      "log; showing the latest")
            ambiguous = True
        elif not has_scheduled:
            if reruns:
                reason = ("no scheduled preview log for this date; "
                          f"{len(items)} logs, showing the latest")
            else:
                reason = ("no scheduled preview log for this date; "
                          "showing the only available log")
            ambiguous = True
        elif disagree:
            reason = ("logs disagree: a rerun changed the status or "
                      "selection; showing the scheduled preview")
            ambiguous = True
        else:
            reason = None
            ambiguous = False
        groups.append({
            "date": d,
            "anchor": anchor,
            "reruns": reruns,
            "has_scheduled_preview": has_scheduled,
            "anchor_source": anchor_source,
            "ambiguous": ambiguous,
            "ambiguity_reason": reason,
        })
    return groups, duplicates


def _extract_decision(log: dict) -> dict:
    """What ATS selected / skipped, from one decision log.

    Handles both log shapes: regime_blocked logs (no selected/skipped
    fields — nothing was selected, the regime reason explains why) and
    dry_run logs (selected = list of symbols, skipped = per-symbol
    {symbol, stage, reason}, skip_summary = reason counts).
    """
    status = str(log.get("status", "unknown"))
    regime = log.get("regime") or {}
    regime_ok = bool(regime.get("ok")) if isinstance(regime, dict) else None
    regime_reason = regime.get("reason") if isinstance(regime, dict) else None
    selected = log.get("selected")
    if not isinstance(selected, list):
        selected = []
    selected = [str(s) for s in selected]
    # In a non-dry-run the planned orders are the selection, if any.
    if not selected and isinstance(log.get("orders"), list):
        selected = [str(o.get("symbol")) for o in log["orders"]
                    if isinstance(o, dict) and o.get("symbol")]
    skipped = log.get("skipped")
    if not isinstance(skipped, list):
        skipped = []
    skip_summary = log.get("skip_summary")
    if not isinstance(skip_summary, dict):
        skip_summary = {}
    return {
        "status": status,
        "regime_ok": regime_ok,
        "regime_reason": regime_reason,
        "selected": selected,
        "skipped_count": len(skipped),
        "skip_reasons": {str(k): int(v) for k, v in skip_summary.items()},
        "skipped": [
            {"symbol": str(s.get("symbol")),
             "stage": str(s.get("stage", "")),
             "reason": str(s.get("reason", ""))}
            for s in skipped if isinstance(s, dict) and s.get("symbol")
        ],
    }


def _pending_preview_date(moment: datetime, groups: list[dict]) -> date | None:
    """The date for a PENDING PREVIEW row, or None.

    When the report runs at or after 16:15 ET and today's scheduled
    preview has produced no receipt and no decision log yet, the day
    gets a pending row instead of being silently omitted. Before
    16:15 ET the preview has not started, so nothing is pending. The
    groups' dates are New York decision dates (see
    _ny_decision_date), so today's ET date is compared to them
    directly.
    """
    try:
        from zoneinfo import ZoneInfo
        today_et = moment.astimezone(ZoneInfo("America/New_York"))
    except Exception:
        return None
    if (today_et.hour, today_et.minute) < (16, 15):
        return None
    today_et_date = today_et.date()
    if any(g["date"] == today_et_date for g in groups):
        return None
    return today_et_date


def _pending_preview_row(d: date) -> dict:
    """A pending-preview row: today's preview has no record yet.

    It is a decision with no record — neither a selection nor an
    abstention, so it goes in `decisions` only. A preview that failed
    before writing a log also shows as pending here; a failure is
    surfaced by the daily run's own alert path (cron exit code,
    alerts.log, heartbeat), not by this report.
    """
    return {
        "date": str(d),
        "status": "pending",
        "regime_ok": None,
        "regime_reason": None,
        "selected": [],
        "skipped_count": 0,
        "skip_reasons": {},
        "entry_session": None,
        "selections": [],
        "benchmark": None,
        "log_path": None,
        "log_timestamp": None,
        "scheduled_preview": False,
        "anchor_source": None,
        "pending_preview": True,
        "reruns": [],
        "ambiguous": False,
        "ambiguity_reason": None,
        "note": ("scheduled preview still running or did not "
                 "complete (no record yet)"),
    }


def build_report(log_dir: Path, cfg: TradingConfig, horizon: int = HORIZON_SESSIONS,
                 benchmark: str = BENCHMARK,
                 fetch_bars=None, now: datetime | None = None) -> dict:
    """Build the decision-outcome report (read-only).

    `fetch_bars(symbol, lookback_days, cfg)` defaults to
    universe._rest_daily_bars; tests inject fixture bars. `now` is the
    report's clock (aware datetime, defaults to the real current UTC
    time); tests pass it explicitly so the pending-preview check is
    deterministic. Returns the report dict (also written to disk by
    main()).
    """
    fetch = fetch_bars or _rest_daily_bars
    receipts = _read_receipts(log_dir)
    groups, duplicates = _read_decision_logs(log_dir, receipts)
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    today = moment.date()
    report = {
        "generated_at": moment.isoformat(),
        "log_dir": str(log_dir),
        "horizon_sessions": horizon,
        "benchmark": benchmark,
        "duplicate_logs_skipped": duplicates,
        "decisions": [],
        # Selections and abstentions are the two LEARNING sets, kept
        # apart: a selection's outcome is a proposed trade's outcome;
        # an abstention's outcome is what the benchmark did on a day
        # ATS sat out. The two must never be blended — an abstention
        # is not a trade ATS proposed, so its benchmark return is
        # reported as the market's outcome on a sat-out day, not as a
        # selection return.
        "selections": [],
        "abstentions": [],
        "summary": {
            "decisions": 0,
            "with_selection": 0,
            "abstentions": 0,
            "regime_blocked": 0,
            "ambiguous_dates": 0,
            "mature": 0,
            # Pending outcomes, split so the two learning sets are
            # never blended: pending selected-trade outcomes are
            # selections whose 20d forward return is not yet known;
            # pending abstention benchmarks are sat-out days whose
            # SPY benchmark 20d forward is not yet known. As the
            # benchmarks mature, they show what the market did while
            # ATS sat out — without counting hypothetical stock picks.
            "pending_selected_outcomes": 0,
            "pending_abstention_benchmarks": 0,
            "price_unavailable": 0,
            # The preview for today, when it has produced no record
            # yet and the report runs at/after its scheduled time.
            "pending_preview": 0,
            # How each row's anchor was established: a receipt (a
            # fact the preview recorded) or a time-window inference.
            "anchor_recorded": 0,
            "anchor_inferred": 0,
        },
    }
    pending_date = _pending_preview_date(moment, groups)
    if not groups:
        if pending_date is not None:
            # No decision logs at all, but today's preview is due and
            # has produced no record yet — report it as pending
            # instead of erroring with "no decision logs found".
            report["decisions"].append(_pending_preview_row(pending_date))
            report["summary"]["pending_preview"] = 1
            report["summary"]["decisions"] = 1
        else:
            report["summary"]["note"] = "no decision logs found"
        return report

    earliest = groups[0]["date"]
    latest_needed = today + timedelta(days=horizon * 2)
    sessions = _trading_sessions(earliest, latest_needed)
    lookback_days = max((today - earliest).days + 45, horizon + 30)

    # Fetch bars once per symbol (the ANCHOR log's selected symbols +
    # the benchmark). A rerun's changed selection is never fetched or
    # scored — only the scheduled decision is.
    symbols = {benchmark}
    for group in groups:
        symbols.update(
            _extract_decision(group["anchor"]["log"])["selected"])
    bars_by_symbol: dict[str, dict[date, dict]] = {}
    for symbol in sorted(symbols):
        try:
            frame = fetch(symbol, lookback_days, cfg)
        except Exception:
            frame = None
        bars_by_symbol[symbol] = _bars_by_date(frame)

    for group in groups:
        anchor = group["anchor"]
        decision = _extract_decision(anchor["log"])
        d = group["date"]
        entry = _entry_session(d, sessions)
        row = {
            "date": str(d),
            "status": decision["status"],
            "regime_ok": decision["regime_ok"],
            "regime_reason": decision["regime_reason"],
            "selected": decision["selected"],
            "skipped_count": decision["skipped_count"],
            "skip_reasons": decision["skip_reasons"],
            "entry_session": str(entry) if entry else None,
            "selections": [],
            "benchmark": None,
            # Anchor: the exact log this row is built from. When a
            # scheduled preview receipt names it, anchor_source is
            # "recorded" (a fact the preview recorded when it
            # completed). Otherwise it is "inferred" — the 16:00-17:00
            # ET time-window match, which is all older dates have.
            "log_path": anchor["path"],
            "log_timestamp": anchor["timestamp"],
            "scheduled_preview": group["has_scheduled_preview"],
            "anchor_source": group["anchor_source"],
            "pending_preview": False,
            # Reruns, kept identifiable: every other log for this
            # date, with its own path/timestamp/status/selection.
            "reruns": [
                {"log_path": it["path"],
                 "log_timestamp": it["timestamp"],
                 "status": _extract_decision(it["log"])["status"],
                 "selected": _extract_decision(it["log"])["selected"]}
                for it in group["reruns"]
            ],
            "ambiguous": group["ambiguous"],
            "ambiguity_reason": group["ambiguity_reason"],
        }
        if decision["status"] == "regime_blocked":
            report["summary"]["regime_blocked"] += 1
        if group["ambiguous"]:
            report["summary"]["ambiguous_dates"] += 1
        if group["anchor_source"] == "recorded":
            report["summary"]["anchor_recorded"] += 1
        else:
            report["summary"]["anchor_inferred"] += 1
        if decision["selected"]:
            report["summary"]["with_selection"] += 1
        else:
            report["summary"]["abstentions"] += 1
        if entry is None:
            row["note"] = "no trading session after the decision date"
        else:
            bench = _forward_return(
                bars_by_symbol.get(benchmark, {}), entry, sessions, horizon)
            row["benchmark"] = bench
            for symbol in decision["selected"]:
                outcome = _forward_return(
                    bars_by_symbol.get(symbol, {}), entry, sessions, horizon)
                sel = {"symbol": symbol, **outcome}
                if outcome["status"] == "mature" and bench["status"] == "mature":
                    sel["excess_vs_benchmark"] = round(
                        outcome["forward_return"] - bench["forward_return"], 6)
                row["selections"].append(sel)
        # Roll up the row's outcome state. Selections and abstentions
        # are rolled up separately: a selection's pending outcome is
        # a proposed trade not yet matured; an abstention's pending
        # benchmark is a sat-out day's market outcome not yet known.
        states = [s["status"] for s in row["selections"]]
        if states:
            if all(s == "mature" for s in states):
                report["summary"]["mature"] += 1
            elif any(s == "unavailable" for s in states):
                report["summary"]["price_unavailable"] += 1
            else:
                report["summary"]["pending_selected_outcomes"] += 1
        elif decision["selected"]:
            report["summary"]["price_unavailable"] += 1
        elif (row["benchmark"] is not None
              and row["benchmark"]["status"] == "pending"):
            report["summary"]["pending_abstention_benchmarks"] += 1
        report["decisions"].append(row)
        # Keep the two learning sets apart. A selection row goes to
        # `selections` (a proposed trade's outcome). An abstention row
        # goes to `abstentions` (a sat-out day, with the benchmark's
        # later outcome as the market's result on that day) — never
        # counted as a trade ATS proposed.
        if decision["selected"]:
            report["selections"].append(row)
        else:
            report["abstentions"].append(row)
    # PENDING PREVIEW: when the report runs at or after 16:15 ET and
    # today's scheduled preview has produced no receipt and no
    # decision log yet, add a pending row for today instead of
    # silently omitting the day.
    if pending_date is not None:
        report["decisions"].append(_pending_preview_row(pending_date))
        report["summary"]["pending_preview"] += 1
    report["summary"]["decisions"] = len(report["decisions"])
    return report


def _decision_reason(row: dict) -> str:
    """Why ATS sat out on this decision, as one plain sentence.

    A regime-blocked decision's reason is the regime reason. A
    decision whose regime was fine (e.g. a dry_run) sat out because
    the screen rejected every candidate — its reason is the skip
    summary. This is the reason shown alongside a matured
    abstention benchmark, so the original decision and the market's
    later outcome read as one piece of evidence.
    """
    if row.get("regime_ok") is False and row.get("regime_reason"):
        reason = str(row["regime_reason"])
    else:
        parts = []
        if row.get("regime_reason"):
            parts.append(f"regime {row['regime_reason']}")
        skipped = int(row.get("skipped_count") or 0)
        if skipped:
            top = sorted((row.get("skip_reasons") or {}).items(),
                         key=lambda kv: -kv[1])[:3]
            detail = (" — top: " + "; ".join(
                f"{reason} x{n}" for reason, n in top) + "."
                      ) if top else "."
            parts.append(f"all {skipped} candidates skipped{detail}")
        if not parts:
            return "no reason recorded."
        reason = "; ".join(parts)
    # One sentence: end with a period exactly once.
    return reason if reason.endswith(".") else reason + "."


def _bench_line(row: dict, benchmark: str) -> str:
    """The benchmark's 20d forward for a row (mature or pending)."""
    bench = row.get("benchmark")
    if not bench:
        return ""
    if bench["status"] == "mature":
        return (f"Benchmark {benchmark} 20d forward: "
                f"{bench['forward_return']:+.2%} "
                f"(entry {bench['entry_session']} -> "
                f"exit {bench['exit_session']}).")
    return (f"Benchmark {benchmark} 20d forward: {bench['status']} "
            f"({bench.get('reason', '')}).")


def _anchor_lines(row: dict) -> list[str]:
    """Traceability lines for a row: the anchor log, and any reruns."""
    lines = []
    if row.get("pending_preview"):
        lines.append("- No record yet — the scheduled preview has not "
                     "completed; reported as pending, not as a decision.")
        return lines
    source = row.get("anchor_source")
    if source == "recorded":
        anchor_kind = "scheduled preview (recorded)"
    elif row.get("scheduled_preview"):
        anchor_kind = "scheduled preview (inferred — time-window match)"
    else:
        anchor_kind = "latest available (inferred — no scheduled preview)"
    lines.append(f"- Anchor log ({anchor_kind}): {row.get('log_path', '')}")
    if row.get("ambiguous"):
        lines.append(f"- AMBIGUOUS: {row.get('ambiguity_reason', '')}")
    for r in row.get("reruns", []):
        lines.append(
            f"- Rerun (not scored): {r['log_path']} — "
            f"{r['status']}, selected "
            f"{', '.join(r['selected']) if r['selected'] else 'none'}")
    return lines


def _markdown(report: dict) -> str:
    lines = [
        "# Daily decision report",
        "",
        f"Generated {report['generated_at']} — horizon "
        f"{report['horizon_sessions']} trading days, benchmark "
        f"{report['benchmark']}.",
        "",
        f"Decisions: {report['summary']['decisions']} "
        f"({report['summary']['with_selection']} with a selection, "
        f"{report['summary']['abstentions']} abstentions, "
        f"{report['summary']['regime_blocked']} regime-blocked; "
        f"{report['summary']['ambiguous_dates']} ambiguous; "
        f"{report['summary']['mature']} mature, "
        f"{report['summary']['pending_selected_outcomes']} pending "
        f"selected-trade outcomes, "
        f"{report['summary']['pending_abstention_benchmarks']} pending "
        f"abstention benchmarks, "
        f"{report['summary']['price_unavailable']} price-unavailable; "
        f"{report['summary']['pending_preview']} pending preview; "
        f"anchors {report['summary']['anchor_recorded']} recorded, "
        f"{report['summary']['anchor_inferred']} inferred).",
        "",
    ]
    pending = [r for r in report["decisions"] if r.get("pending_preview")]
    if pending:
        lines.append("## Pending preview")
        lines.append("")
        for row in pending:
            lines.append(
                f"### {row['date']} — scheduled preview still running")
            lines.extend(_anchor_lines(row))
            lines.append("")
    lines.extend([
        "## Selections (proposed trades)",
        "",
    ])
    if not report["selections"]:
        lines.append("None yet — no decision selected a symbol.")
        lines.append("")
    for row in report["selections"]:
        lines.append(
            f"### {row['date']} — {row['status']}"
            + (f" (regime: {row['regime_reason']})"
               if row.get("regime_reason") else ""))
        lines.extend(_anchor_lines(row))
        for sel in row["selections"]:
            if sel["status"] == "mature":
                excess = sel.get("excess_vs_benchmark")
                lines.append(
                    f"- {sel['symbol']}: entry {sel['entry_session']} @ "
                    f"${sel['first_eligible_price']:.2f}, exit "
                    f"{sel['exit_session']} @ ${sel['exit_close']:.2f}, "
                    f"20d forward {sel['forward_return']:+.2%}"
                    + (f", excess vs {report['benchmark']} "
                       f"{excess:+.2%}" if excess is not None else "")
                    + ".")
            else:
                lines.append(
                    f"- {sel['symbol']}: {sel['status']} "
                    f"({sel.get('reason', '')}).")
        if row["skipped_count"] and row["skip_reasons"]:
            top = sorted(row["skip_reasons"].items(),
                         key=lambda kv: -kv[1])[:3]
            lines.append("- Top skip reasons: " + "; ".join(
                f"{reason} x{n}" for reason, n in top) + ".")
        lines.append("")
    lines.append("## Abstentions (days ATS sat out)")
    lines.append("")
    lines.append("What the benchmark did on days ATS proposed nothing — "
                 "reported as the market's outcome on a sat-out day, "
                 "not as a trade ATS proposed.")
    lines.append("")
    if not report["abstentions"]:
        lines.append("None — every decision selected a symbol.")
        lines.append("")
    for row in report["abstentions"]:
        lines.append(
            f"### {row['date']} — {row['status']}"
            + (f" (regime: {row['regime_reason']})"
               if row.get("regime_reason") else ""))
        lines.extend(_anchor_lines(row))
        lines.append(f"- Selected: none (skipped {row['skipped_count']}).")
        bench = _bench_line(row, report["benchmark"])
        # Matured abstention: show the original dated decision and
        # its reason directly alongside the subsequent SPY return,
        # so the decision and the market's later outcome read as one
        # piece of evidence (user, Dec 4, 2026). Pending rows keep
        # the current rendering — there is no return to pair yet.
        if bench and row.get("benchmark", {}).get("status") == "mature":
            lines.append(
                f"- Decision {row['date']} ({row['status']}): "
                f"{_decision_reason(row)}")
        if bench:
            lines.append(f"- {bench}")
        if row["skipped_count"] and row["skip_reasons"]:
            top = sorted(row["skip_reasons"].items(),
                         key=lambda kv: -kv[1])[:3]
            lines.append("- Top skip reasons: " + "; ".join(
                f"{reason} x{n}" for reason, n in top) + ".")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only daily decision report (decision -> outcome).")
    parser.add_argument("--log-dir", default=".cache/decision_logs")
    parser.add_argument("--out-dir", default=".cache/decision_reports")
    parser.add_argument("--horizon", type=int, default=HORIZON_SESSIONS)
    parser.add_argument("--benchmark", default=BENCHMARK)
    args = parser.parse_args(argv)

    load_dotenv()
    try:
        cfg = TradingConfig.from_env()
    except Exception as exc:
        print(f"config could not load: {exc}", file=sys.stderr)
        return 1
    log_dir = REPO / args.log_dir if not Path(args.log_dir).is_absolute() \
        else Path(args.log_dir)
    if not log_dir.is_dir():
        print(f"no decision-log directory: {log_dir}", file=sys.stderr)
        return 1
    report = build_report(log_dir, cfg, horizon=args.horizon,
                          benchmark=args.benchmark)
    if not report["decisions"]:
        print("no decision logs found; nothing to report.", file=sys.stderr)
        return 1
    out_dir = REPO / args.out_dir if not Path(args.out_dir).is_absolute() \
        else Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    out_path = out_dir / f"{stamp}_decision_outcomes.json"
    out_path.write_text(json.dumps(report, indent=2, default=str))
    print(_markdown(report))
    print(f"Report written to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
