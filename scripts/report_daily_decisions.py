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
log (the daily preview runs at ~16:15 ET; a log is the scheduled
preview when its UTC timestamp converts to America/New_York on the
decision date with a local time in [16:00, 17:00)). A later rerun
that changes a selection does NOT override it — the row still shows
the original scheduled decision, and the rerun is listed (path,
timestamp, status, selection) so it stays identifiable. When no log
is in the window, the row falls back to the latest log and is flagged.
A date is marked AMBIGUOUS when its logs disagree (different status
or different selection) or when there is no scheduled preview.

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


def _read_decision_logs(log_dir: Path) -> tuple[list[dict], int]:
    """All decision logs in the dir, one group per decision date.

    The daily job writes one log per run, and a date can have more
    than one (re-runs, development runs). Each date's group has:
      - anchor: the log the row is built from. This is the SCHEDULED
        preview's log (the earliest log in the 16:00-17:00 ET window
        for that date) when one exists. A later rerun that changes a
        selection does NOT override it — the row still shows the
        original scheduled decision. When no log is in the window,
        the anchor falls back to the latest log, and the date is
        flagged (no scheduled preview).
      - reruns: the other logs for the date (path, timestamp, status,
        selected), kept identifiable — never silently dropped.
      - has_scheduled_preview: whether an anchor in the window exists.
      - ambiguous: True when the date's logs disagree (different
        status or different selection) OR when there is no scheduled
        preview. ambiguity_reason explains which.
    'Latest' / 'earliest' are by the UTC timestamp embedded in the
    filename, not by filename order (the status sorts before the
    timestamp, so filename order is not chronological).
    """
    by_date: dict[date, list[dict]] = {}
    for path in sorted(log_dir.glob("*.json")):
        try:
            log = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        d = _parse_date(log.get("date"))
        if d is None:
            continue
        tail = _log_timestamp(path)
        ts = _parse_log_timestamp(tail)
        by_date.setdefault(d, []).append(
            {"date": d, "path": str(path), "log": log,
             "timestamp": tail, "ts": ts})
    groups = []
    duplicates = 0
    for d in sorted(by_date):
        items = sorted(by_date[d],
                       key=lambda it: (it["ts"] or datetime.min.replace(
                           tzinfo=timezone.utc), it["path"]))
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
        duplicates += len(reruns)
        # Ambiguous when the logs disagree, or when there is no
        # scheduled preview to anchor on (even a single non-scheduled
        # log is flagged — it may be a rerun, not the scheduled
        # decision, so the row is not the canonical preview).
        anchor_dec = _extract_decision(anchor["log"])
        disagree = False
        for it in reruns:
            dec = _extract_decision(it["log"])
            if (dec["status"] != anchor_dec["status"]
                    or dec["selected"] != anchor_dec["selected"]):
                disagree = True
                break
        if not has_scheduled:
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


def build_report(log_dir: Path, cfg: TradingConfig, horizon: int = HORIZON_SESSIONS,
                 benchmark: str = BENCHMARK,
                 fetch_bars=None) -> dict:
    """Build the decision-outcome report (read-only).

    `fetch_bars(symbol, lookback_days, cfg)` defaults to
    universe._rest_daily_bars; tests inject fixture bars. Returns the
    report dict (also written to disk by main()).
    """
    fetch = fetch_bars or _rest_daily_bars
    groups, duplicates = _read_decision_logs(log_dir)
    today = datetime.now(timezone.utc).date()
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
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
            "decisions": len(groups),
            "with_selection": 0,
            "abstentions": 0,
            "regime_blocked": 0,
            "ambiguous_dates": 0,
            "mature": 0,
            "pending": 0,
            "price_unavailable": 0,
        },
    }
    if not groups:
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
            # Anchor: the exact log this row is built from (the
            # scheduled preview's log when one exists). This is the
            # run ID / traceability the row hangs on.
            "log_path": anchor["path"],
            "log_timestamp": anchor["timestamp"],
            "scheduled_preview": group["has_scheduled_preview"],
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
        # Roll up the row's outcome state.
        states = [s["status"] for s in row["selections"]]
        if states:
            if all(s == "mature" for s in states):
                report["summary"]["mature"] += 1
            elif any(s == "unavailable" for s in states):
                report["summary"]["price_unavailable"] += 1
            else:
                report["summary"]["pending"] += 1
        elif decision["selected"]:
            report["summary"]["price_unavailable"] += 1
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
    return report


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
    anchor_kind = ("scheduled preview" if row.get("scheduled_preview")
                   else "latest available (no scheduled preview)")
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
        f"{report['summary']['pending']} pending, "
        f"{report['summary']['price_unavailable']} price-unavailable).",
        "",
        "## Selections (proposed trades)",
        "",
    ]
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
