"""Tests for scripts/report_daily_decisions.py.

Read-only decision -> outcome report. All tests use fixture decision
logs (written to a tmp dir) and fixture bars (injected via the
fetch_bars parameter) — no network, no Alpaca, no orders.
"""

import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

# The test lives in scripts/; the module under test lives there too, and
# it (like the script) needs the repo root for `config` / `universe`.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import TradingConfig  # noqa: E402
from report_daily_decisions import (  # noqa: E402
    _entry_session,
    _forward_return,
    _trading_sessions,
    build_report,
)


def _cfg():
    return TradingConfig.from_env()


def _write_log(log_dir: Path, name: str, log: dict) -> Path:
    path = log_dir / name
    path.write_text(json.dumps(log))
    return path


def _regime_blocked_log(d: str, reason: str) -> dict:
    return {
        "date": d,
        "status": "regime_blocked",
        "reason": reason,
        "regime": {"ok": False, "symbol": "SPY", "reason": reason},
        "data_freshness": {"expected_latest_session": d},
        "quote_snapshot": {"status": "quote_not_requested", "symbols": []},
        "orders": [],
    }


def _dry_run_log(d: str, selected, skipped, skip_summary) -> dict:
    return {
        "date": d,
        "status": "dry_run",
        "regime": {"ok": True, "symbol": "SPY", "reason": "ok"},
        "breadth": {},
        "budget": {"target_positions": 5},
        "candidates": [],
        "decision_report": [],
        "decision_table": [],
        "skip_summary": skip_summary,
        "selected": selected,
        "orders": [],
        "skipped": skipped,
    }


def _fixture_bars(sessions, entry_open, exit_close, spy_entry_open,
                  spy_exit_close):
    """Bars for one symbol + SPY over the given sessions.

    The entry session's open is `entry_open`; the exit session's close
    is `exit_close`; every other session is flat (open == close ==
    entry_open) so the forward return is exactly
    exit_close / entry_open - 1.
    """
    entry, exit_s = sessions[0], sessions[-1]
    idx = pd.to_datetime([str(s) for s in sessions])
    frame = pd.DataFrame({
        "open": [entry_open] * len(sessions),
        "close": [entry_open] * len(sessions),
    }, index=idx)
    frame.loc[pd.Timestamp(str(exit_s)), "close"] = exit_close
    spy = pd.DataFrame({
        "open": [spy_entry_open] * len(sessions),
        "close": [spy_entry_open] * len(sessions),
    }, index=idx)
    spy.loc[pd.Timestamp(str(exit_s)), "close"] = spy_exit_close
    return frame, spy


def test_entry_session_skips_weekend_and_holiday():
    """The entry session is the first NYSE session strictly after the
    decision date — a Friday decision enters on Monday, and a decision
    before Thanksgiving enters on the Friday after (Nov 26 is closed)."""
    sessions = _trading_sessions(date(2026, 11, 6), date(2026, 11, 30))
    assert _entry_session(date(2026, 11, 6), sessions) == date(2026, 11, 9)
    # Nov 25 (Wed) -> Nov 27 (Fri); Nov 26 (Thu, Thanksgiving) is closed.
    assert _entry_session(date(2026, 11, 25), sessions) == date(2026, 11, 27)


def test_mature_selection_reports_first_eligible_price_and_excess(tmp_path):
    """A decision whose 20-session window has closed reports the entry
    open as the first eligible price, the 20d forward return, and the
    excess vs SPY."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-06_dry_run_x.json", _dry_run_log(
        "2026-11-06", ["AAA"], [], {}))
    sessions = _trading_sessions(date(2026, 11, 9), date(2026, 12, 7))
    assert len(sessions) == 20
    aaa, spy = _fixture_bars(sessions, 100.0, 110.0, 500.0, 510.0)

    def fetch(symbol, lookback_days, cfg):
        return {"AAA": aaa, "SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    assert len(report["decisions"]) == 1
    row = report["decisions"][0]
    assert row["date"] == "2026-11-06"
    assert row["entry_session"] == "2026-11-09"
    assert len(row["selections"]) == 1
    sel = row["selections"][0]
    assert sel["status"] == "mature"
    assert sel["first_eligible_price"] == 100.0
    assert sel["exit_session"] == "2026-12-07"
    assert sel["exit_close"] == 110.0
    assert sel["forward_return"] == pytest.approx(0.10)
    assert sel["excess_vs_benchmark"] == pytest.approx(0.08)
    assert row["benchmark"]["status"] == "mature"
    assert row["benchmark"]["forward_return"] == pytest.approx(0.02)
    assert report["summary"]["mature"] == 1


def test_immature_window_reports_pending_not_a_return(tmp_path):
    """A decision whose 20-session window has not closed reports the
    first eligible price as unavailable (no exit close yet) — it does
    NOT invent a partial-window return."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-06_dry_run_x.json", _dry_run_log(
        "2026-11-06", ["AAA"], [], {}))
    # Bars only through Nov 20 (session 10 of 20) — the window is open.
    sessions = _trading_sessions(date(2026, 11, 9), date(2026, 11, 20))
    aaa, spy = _fixture_bars(sessions, 100.0, 100.0, 500.0, 500.0)

    def fetch(symbol, lookback_days, cfg):
        return {"AAA": aaa, "SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    row = report["decisions"][0]
    sel = row["selections"][0]
    assert sel["status"] == "pending"
    assert "forward_return" not in sel
    assert row["benchmark"]["status"] == "pending"
    assert report["summary"]["pending"] == 1
    assert report["summary"]["mature"] == 0


def test_regime_blocked_row_has_no_selection_but_reports_benchmark(tmp_path):
    """A regime-blocked decision selects nothing; the report still
    records the regime reason and (once mature) what SPY did over the
    same 20-day window, as a reference — not as a selection outcome."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-06_regime_blocked_x.json",
               _regime_blocked_log(
                   "2026-11-06",
                   "benchmark below 50-day average"))
    sessions = _trading_sessions(date(2026, 11, 9), date(2026, 12, 7))
    aaa, spy = _fixture_bars(sessions, 100.0, 100.0, 500.0, 510.0)

    def fetch(symbol, lookback_days, cfg):
        return {"SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    row = report["decisions"][0]
    assert row["status"] == "regime_blocked"
    assert row["selected"] == []
    assert row["selections"] == []
    assert "below 50-day" in (row["regime_reason"] or "")
    assert row["benchmark"]["status"] == "mature"
    assert row["benchmark"]["forward_return"] == pytest.approx(0.02)
    assert report["summary"]["regime_blocked"] == 1


def test_symbol_without_bars_reports_unavailable_never_invented(tmp_path):
    """A selected symbol with no price data is reported as unavailable
    — the report never invents a price or a return for it."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-06_dry_run_x.json", _dry_run_log(
        "2026-11-06", ["ZZZ"], [], {}))
    sessions = _trading_sessions(date(2026, 11, 9), date(2026, 12, 7))
    aaa, spy = _fixture_bars(sessions, 100.0, 100.0, 500.0, 500.0)

    def fetch(symbol, lookback_days, cfg):
        if symbol == "ZZZ":
            return None
        return {"SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    sel = report["decisions"][0]["selections"][0]
    assert sel["status"] == "unavailable"
    assert "forward_return" not in sel
    assert "first_eligible_price" not in sel
    assert report["summary"]["price_unavailable"] == 1


def test_entry_session_not_yet_traded_reports_pending(tmp_path):
    """A decision whose entry session has not occurred yet (the bars
    end before it) is pending — not 'unavailable'. The Nov 30 decision
    enters Dec 1; at 01:30 EST Dec 1 that session has not happened, so
    there is no first eligible price yet, and the report waits."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-30_regime_blocked_x.json",
               _regime_blocked_log("2026-11-30", "regime blocked"))
    # SPY bars end Nov 30; the entry session is Dec 1 (not yet traded).
    sessions = _trading_sessions(date(2026, 11, 30), date(2026, 12, 1))
    spy = pd.DataFrame({
        "open": [700.0],
        "close": [701.0],
    }, index=pd.to_datetime(["2026-11-30"]))

    def fetch(symbol, lookback_days, cfg):
        return {"SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    row = report["decisions"][0]
    assert row["entry_session"] == "2026-12-01"
    assert row["benchmark"]["status"] == "pending"
    assert "not occurred yet" in row["benchmark"]["reason"]


def test_duplicate_logs_for_one_date_keep_the_latest(tmp_path):
    """A date with more than one log (re-runs) contributes ONE row —
    the latest log file for that date is the day's frozen preview.
    Both logs here are OUTSIDE the scheduled window (04:30/04:32 UTC
    = 23:30/23:32 EST, not 16:00-17:00 ET), so there is no scheduled
    preview: the row falls back to the latest log and is flagged
    ambiguous, with the earlier log kept identifiable as a rerun."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-17_regime_blocked_20261117T043033Z.json",
               _regime_blocked_log("2026-11-17", "old reason"))
    _write_log(log_dir, "2026-11-17_dry_run_20261117T043237Z.json",
               _dry_run_log("2026-11-17", [], [], {}))
    sessions = _trading_sessions(date(2026, 11, 18), date(2026, 12, 7))
    aaa, spy = _fixture_bars(sessions, 100.0, 100.0, 500.0, 500.0)

    def fetch(symbol, lookback_days, cfg):
        return {"SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    assert len(report["decisions"]) == 1
    assert report["duplicate_logs_skipped"] == 1
    # The latest file is the dry_run, not the earlier regime_blocked.
    row = report["decisions"][0]
    assert row["status"] == "dry_run"
    assert row["scheduled_preview"] is False
    assert row["ambiguous"] is True
    assert "no scheduled preview" in (row["ambiguity_reason"] or "")
    assert row["log_path"].endswith("2026-11-17_dry_run_20261117T043237Z.json")
    assert len(row["reruns"]) == 1
    assert row["reruns"][0]["log_path"].endswith(
        "2026-11-17_regime_blocked_20261117T043033Z.json")
    assert row["reruns"][0]["status"] == "regime_blocked"


def test_scheduled_preview_in_window_is_the_anchor(tmp_path):
    """Two logs for one date — one inside the scheduled window
    (16:13 ET) and one outside it (02:42 UTC = 21:42 EST the night
    before). The row anchors to the 16:13 log (the scheduled
    preview), and the 02:42 log is listed as a rerun. The two agree
    (both regime_blocked, no selection), so the date is NOT
    ambiguous."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-26_regime_blocked_20261126T024202Z.json",
               _regime_blocked_log("2026-11-26", "old reason"))
    _write_log(log_dir, "2026-11-26_regime_blocked_20261126T211303Z.json",
               _regime_blocked_log(
                   "2026-11-26",
                   "benchmark below 50-day average"))
    sessions = _trading_sessions(date(2026, 11, 27), date(2026, 12, 7))
    aaa, spy = _fixture_bars(sessions, 100.0, 100.0, 500.0, 500.0)

    def fetch(symbol, lookback_days, cfg):
        return {"SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    row = report["decisions"][0]
    assert row["scheduled_preview"] is True
    assert row["log_path"].endswith("2026-11-26_regime_blocked_20261126T211303Z.json")
    assert row["ambiguous"] is False
    assert len(row["reruns"]) == 1
    assert row["reruns"][0]["log_path"].endswith(
        "2026-11-26_regime_blocked_20261126T024202Z.json")


def test_later_rerun_changing_selection_does_not_override_scheduled_decision(tmp_path):
    """A later rerun that CHANGES a selection does not override the
    original scheduled decision. The scheduled preview (16:15 ET)
    selects AAA; a rerun at 18:00 ET selects BBB. The report still
    shows AAA (the scheduled decision), lists BBB as a rerun, and
    marks the date ambiguous."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-06_dry_run_20261106T211500Z.json",
               _dry_run_log("2026-11-06", ["AAA"], [], {}))
    _write_log(log_dir, "2026-11-06_dry_run_20261106T230000Z.json",
               _dry_run_log("2026-11-06", ["BBB"], [], {}))
    sessions = _trading_sessions(date(2026, 11, 9), date(2026, 12, 7))
    assert len(sessions) == 20
    aaa, spy = _fixture_bars(sessions, 100.0, 110.0, 500.0, 510.0)
    # BBB's bars exist too — the report must still not score it,
    # because only the scheduled decision (AAA) is scored.
    bbb = pd.DataFrame({
        "open": [200.0] * len(sessions),
        "close": [200.0] * len(sessions),
    }, index=pd.to_datetime([str(s) for s in sessions]))
    bbb.loc[pd.Timestamp("2026-12-07"), "close"] = 300.0

    def fetch(symbol, lookback_days, cfg):
        return {"AAA": aaa, "BBB": bbb, "SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    row = report["decisions"][0]
    # The row shows the ORIGINAL scheduled decision (AAA), not BBB.
    assert row["selected"] == ["AAA"]
    assert row["scheduled_preview"] is True
    assert row["log_path"].endswith("2026-11-06_dry_run_20261106T211500Z.json")
    assert len(row["selections"]) == 1
    assert row["selections"][0]["symbol"] == "AAA"
    assert row["selections"][0]["status"] == "mature"
    assert row["selections"][0]["forward_return"] == pytest.approx(0.10)
    # The rerun is identifiable, and the date is ambiguous.
    assert len(row["reruns"]) == 1
    assert row["reruns"][0]["selected"] == ["BBB"]
    assert row["reruns"][0]["log_path"].endswith(
        "2026-11-06_dry_run_20261106T230000Z.json")
    assert row["ambiguous"] is True
    assert "disagree" in (row["ambiguity_reason"] or "")
    # BBB is never scored as a selection.
    assert all(s["symbol"] != "BBB" for s in report["selections"][0]["selections"])


def test_abstentions_shown_separately_with_benchmark(tmp_path):
    """Abstentions (decisions with no selection) appear in the
    `abstentions` list with the benchmark's later outcome, and NOT
    in the `selections` list. A decision WITH a selection appears in
    `selections`, not `abstentions`. The two sets are never blended:
    an abstention's benchmark return is the market's outcome on a
    sat-out day, not a trade ATS proposed."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-06_dry_run_20261106T211500Z.json",
               _dry_run_log("2026-11-06", ["AAA"], [], {}))
    _write_log(log_dir, "2026-11-09_regime_blocked_20261109T211500Z.json",
               _regime_blocked_log("2026-11-09", "benchmark below 50-day average"))
    # Two decisions, two windows: Nov 6 enters Nov 9 and exits Dec 7;
    # Nov 9 enters Nov 10 and exits Dec 8. The fixture sets the exit
    # close on BOTH Dec 7 and Dec 8 so both windows are mature.
    sessions = _trading_sessions(date(2026, 11, 9), date(2026, 12, 8))
    assert len(sessions) == 21
    idx = pd.to_datetime([str(s) for s in sessions])
    aaa = pd.DataFrame({"open": [100.0] * len(sessions),
                        "close": [100.0] * len(sessions)}, index=idx)
    aaa.loc[pd.Timestamp("2026-12-07"), "close"] = 110.0
    aaa.loc[pd.Timestamp("2026-12-08"), "close"] = 110.0
    spy = pd.DataFrame({"open": [500.0] * len(sessions),
                        "close": [500.0] * len(sessions)}, index=idx)
    spy.loc[pd.Timestamp("2026-12-07"), "close"] = 510.0
    spy.loc[pd.Timestamp("2026-12-08"), "close"] = 510.0

    def fetch(symbol, lookback_days, cfg):
        return {"AAA": aaa, "SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    assert len(report["selections"]) == 1
    assert report["selections"][0]["date"] == "2026-11-06"
    assert report["selections"][0]["selected"] == ["AAA"]
    assert len(report["abstentions"]) == 1
    abst = report["abstentions"][0]
    assert abst["date"] == "2026-11-09"
    assert abst["selected"] == []
    assert abst["selections"] == []
    # The abstention carries the benchmark's later outcome.
    assert abst["benchmark"]["status"] == "mature"
    assert abst["benchmark"]["forward_return"] == pytest.approx(0.02)
    assert report["summary"]["abstentions"] == 1
    assert report["summary"]["with_selection"] == 1


def test_skip_reasons_are_carried_from_the_log(tmp_path):
    """The report carries the per-symbol skip reasons and the
    skip_summary counts, so a reader can see why nothing was selected."""
    log_dir = tmp_path / "logs"
    log_dir.mkdir()
    _write_log(log_dir, "2026-11-17_dry_run_x.json", _dry_run_log(
        "2026-11-17", [],
        [{"symbol": "NVDA", "stage": "signal",
          "reason": "63-day sector relative strength -20.25% vs XLK below 0.00%"},
         {"symbol": "TSLA", "stage": "signal",
          "reason": "momentum below minimum"}],
        {"signal: momentum below minimum": 18,
         "risk: valid quote unavailable": 5}))
    sessions = _trading_sessions(date(2026, 11, 18), date(2026, 12, 7))
    aaa, spy = _fixture_bars(sessions, 100.0, 100.0, 500.0, 500.0)

    def fetch(symbol, lookback_days, cfg):
        return {"SPY": spy}[symbol]

    report = build_report(log_dir, _cfg(), fetch_bars=fetch)
    row = report["decisions"][0]
    assert row["selected"] == []
    assert row["skipped_count"] == 2
    assert row["skip_reasons"]["signal: momentum below minimum"] == 18
    assert row["skip_reasons"]["risk: valid quote unavailable"] == 5


def test_forward_return_window_is_exactly_twenty_sessions():
    """The window is sessions E..E+19 (20 sessions): the exit close is
    the close of the 20th session, not the 21st."""
    sessions = _trading_sessions(date(2026, 11, 9), date(2026, 12, 7))
    assert len(sessions) == 20
    bars = {s: {"open": 100.0, "close": 100.0} for s in sessions}
    bars[sessions[-1]] = {"open": 100.0, "close": 110.0}
    out = _forward_return(bars, sessions[0], sessions, 20)
    assert out["status"] == "mature"
    assert out["exit_session"] == "2026-12-07"
    assert out["forward_return"] == pytest.approx(0.10)
    # One session short of the window -> pending, not a partial return.
    out2 = _forward_return(bars, sessions[0], sessions[:19], 20)
    assert out2["status"] == "pending"
