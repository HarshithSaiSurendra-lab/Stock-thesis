"""B19 — decision-time quote logging in the daily run (LOG-ONLY).

The daily run records the bid/ask it already fetched for each symbol
reaching the selection loop's quote check — the EXACT quote the
decision consumed, no second fetch — so a future gate can tell a cost
failure (wide quoted spreads at decision time) from a signal failure
(no qualifying symbols). Nothing in this build changes a decision:
no cost, threshold, signal, ranking, sizing, order-type, or gate
change; the January design stays frozen.

Decision-log shape (see strategy_runner._quote_snapshot):
  {"status": "ok", "symbols": [entries]}     # collection ran
  {"status": "quote_not_requested",
   "reason": "<human cause>", "symbols": []} # run stopped before the
                                              # selection loop (halt /
                                              # market closed / regime)
Per-symbol entry — nothing else except "reason" when applicable:
  {"symbol", "bid", "ask", "quote_feed", "quote_timestamp",
   "decision_timestamp", "quoted_spread_bps"}.
quoted_spread_bps = 10,000 x (ask - bid) / midpoint. A reasoned entry
keeps its bid/ask as fetched but its usable spread is null: missing,
stale, crossed, non-positive, malformed, or timestamp-unverifiable.
A valid locked quote (bid == ask) reads zero — spread 0, not null,
not an error.

TERMINOLOGY (user, Nov 29, 2026): the measurement is
quoted_spread_bps on quote_feed "iex" by default. That name is
deliberate: with the default feed the quote comes from the IEX feed
only — it is not a consolidated quote across venues, and must never
be labelled as one. The consolidated-quote word appears nowhere in
the two production files touched by this build (enforced by a test
below).

The fake broker derives its quotes from the fixture's last close with
a configurable "quoted_spread_bps" (default 10), so e2e tests assert
exact numbers; legacy "bid_offset"/"ask_offset" fixtures are
untouched.

Tests: unit tests for the bps math and every reason shape (incl. the
stale boundary and the locked quote), e2e through main.py --dry-run
asserting the decision log carries the snapshot with exact fixture
values, e2e regime_blocked asserting the quote_not_requested shape,
an e2e proving a disabled live leg consumes zero guardian
submissions (paper-path readiness, from Milo's B18 verification),
and a structural test proving no decision path reads the new block
(log-only) and the consolidated-quote word appears nowhere in the
B19 code.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pytest

import sys

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from strategy_runner import (  # noqa: E402
    _quote_entry,
    _quote_snapshot,
    _quoted_spread_bps,
)
from test_b13_soak_readiness import (  # noqa: E402
    _broker_state,
    _frame,
    _guard_timing,
    _latest_decision_log,
    _order_count,
    _run_main,
    _sessions,
)

VENV_PY = REPO / ".venv" / "bin" / "python"

# Fixed decision time for exact unit assertions. The fixture quote is
# timestamped 2026-11-27T21:00:00Z, so at this "now" its age is 30s —
# fresh under the 120s cap.
NOW = datetime(2026, 11, 27, 21, 0, 30, tzinfo=timezone.utc)
QUOTE_TS = "2026-11-27T21:00:00Z"


# ---------------------------------------------------------------- fixtures

def _write_fixture(fixture_dir: Path, *,
                   nvda_cycle=(0.016, 0.016, -0.016),
                   spy_cycle=(0.0012,),
                   quoted_spread_bps: float = 10.0,
                   cycles: dict[str, tuple] | None = None) -> dict[str, float]:
    """B13-style bars + quotes, but the quotes carry a deterministic
    "quoted_spread_bps" (B19) instead of absolute offsets: bid/ask
    symmetric around the last close, so the midpoint IS the last close
    and quoted_spread_bps is exact. AMD rides the same uptrend cycle
    as NVDA (same start price, so the same final price) — a second
    qualifying symbol, so a live run submits two paper orders. AAPL
    and MSFT ride a downtrend cycle by default, so they do not
    qualify; the guardian test flips "cycles" between runs to give
    the restart fresh symbols to submit. Returns {symbol: last close}
    for exact assertions."""
    fixture_dir.mkdir(parents=True, exist_ok=True)
    sessions = _sessions()
    cycles = cycles or {
        "NVDA": nvda_cycle, "AMD": nvda_cycle,
        "AAPL": (-0.016, -0.016, 0.016), "MSFT": (-0.016, -0.016, 0.016),
    }
    frames = {
        "SPY": _frame(400.0, spy_cycle, 80_000_000, sessions),
        "NVDA": _frame(30.0, cycles["NVDA"], 5_000_000, sessions),
        "AMD": _frame(30.0, cycles["AMD"], 5_000_000, sessions),
        "AAPL": _frame(30.0, cycles["AAPL"], 5_000_000, sessions),
        "MSFT": _frame(30.0, cycles["MSFT"], 5_000_000, sessions),
        "XLK": _frame(150.0, (0.008, -0.008), 20_000_000, sessions),
    }
    (fixture_dir / "bars.json").write_text(json.dumps(frames))
    quotes = {sym: {"quoted_spread_bps": quoted_spread_bps,
                    "last": frame["close"][-1]}
              for sym, frame in frames.items()}
    (fixture_dir / "quotes.json").write_text(json.dumps(quotes))
    (fixture_dir / "broker_config.json").write_text(json.dumps({
        "paper_equity": 100_000.0,
    }))
    return {sym: float(frame["close"][-1]) for sym, frame in frames.items()}


def _read_guardian_state(home: Path) -> dict:
    return json.loads((home / "guardian_state.json").read_text())


# ---------------------------------------------------------------- unit: bps math

def test_quoted_spread_bps_exact_values():
    # Symmetric 10 bps around a 100.00 midpoint.
    assert _quoted_spread_bps(99.95, 100.05) == pytest.approx(10.0)
    # 1.00 on a 100.50 midpoint.
    assert _quoted_spread_bps(100.00, 101.00) == pytest.approx(99.50248756218906)
    # Locked quote: zero spread.
    assert _quoted_spread_bps(150.0, 150.0) == 0.0
    # Non-positive midpoint: the ratio is meaningless, not zero.
    assert _quoted_spread_bps(0.0, 0.0) is None
    assert _quoted_spread_bps(-5.0, 5.0) is None


def test_quote_entry_valid_exact():
    entry = _quote_entry(
        "NVDA",
        {"bid": 99.95, "ask": 100.05, "spread": 0.10,
         "timestamp": QUOTE_TS},
        "iex", now=NOW,
    )
    assert entry == {
        "symbol": "NVDA",
        "bid": 99.95,
        "ask": 100.05,
        "quote_feed": "iex",
        "quote_timestamp": QUOTE_TS,
        "decision_timestamp": "2026-11-27T21:00:30+00:00",
        "quoted_spread_bps": 10.0,
    }


def test_quote_entry_locked_quote_reads_zero_not_error():
    entry = _quote_entry("NVDA", {"bid": 150.0, "ask": 150.0,
                                  "timestamp": QUOTE_TS}, "iex", now=NOW)
    assert entry["quoted_spread_bps"] == 0.0
    assert "reason" not in entry


def test_quote_entry_crossed_quote_reason_null_spread():
    entry = _quote_entry("NVDA", {"bid": 101.0, "ask": 100.0,
                                  "timestamp": QUOTE_TS}, "iex", now=NOW)
    # Recorded as-is: the crossed prices stay, but the usable spread
    # is null — never a negative number from a bad quote.
    assert entry["bid"] == 101.0
    assert entry["ask"] == 100.0
    assert entry["quoted_spread_bps"] is None
    assert entry["reason"] == "crossed"


def test_quote_entry_zero_or_negative_side():
    for bid, ask in [(0.0, 100.0), (100.0, 0.0), (-1.0, 100.0)]:
        entry = _quote_entry("NVDA", {"bid": bid, "ask": ask,
                                      "timestamp": QUOTE_TS}, "iex", now=NOW)
        assert entry["bid"] == bid and entry["ask"] == ask
        assert entry["quoted_spread_bps"] is None
        assert entry["reason"] == "non_positive_bid_ask"


def test_quote_entry_missing_quote_is_null_never_fabricated():
    entry = _quote_entry("NVDA", None, "iex", now=NOW)
    assert entry == {
        "symbol": "NVDA",
        "bid": None,
        "ask": None,
        "quote_feed": "iex",
        "quote_timestamp": None,
        "decision_timestamp": "2026-11-27T21:00:30+00:00",
        "quoted_spread_bps": None,
        "reason": "quote_unavailable",
    }


def test_quote_entry_stale_and_boundary():
    quote = {"bid": 99.95, "ask": 100.05, "timestamp": QUOTE_TS}
    # Age 180s > 120s cap: stale, spread null — the same rule
    # downside_ok uses.
    stale = _quote_entry("NVDA", quote, "iex",
                         now=datetime(2026, 11, 27, 21, 3, 0, tzinfo=timezone.utc))
    assert stale["quoted_spread_bps"] is None
    assert stale["reason"] == "quote_stale"
    # Age exactly 120s == cap: NOT stale (the rule is age > cap).
    edge = _quote_entry("NVDA", quote, "iex",
                        now=datetime(2026, 11, 27, 21, 2, 0, tzinfo=timezone.utc))
    assert edge["quoted_spread_bps"] == 10.0
    assert "reason" not in edge
    # Age 121s: stale.
    over = _quote_entry("NVDA", quote, "iex",
                        now=datetime(2026, 11, 27, 21, 2, 1, tzinfo=timezone.utc))
    assert over["reason"] == "quote_stale"


def test_quote_entry_missing_timestamp_unverifiable():
    # A quote with no feed timestamp cannot be verified fresh;
    # downside_ok fails closed on it, and so does the snapshot.
    entry = _quote_entry("NVDA", {"bid": 99.95, "ask": 100.05}, "iex", now=NOW)
    assert entry["quoted_spread_bps"] is None
    assert entry["reason"] == "quote_timestamp_unavailable"
    assert entry["quote_timestamp"] is None


def test_quote_entry_malformed_quote():
    entry = _quote_entry("NVDA", {"bid": "abc", "ask": 100.0,
                                  "timestamp": QUOTE_TS}, "iex", now=NOW)
    assert entry["quoted_spread_bps"] is None
    assert entry["reason"] == "missing_bid_ask"
    entry = _quote_entry("NVDA", "not-a-dict", "iex", now=NOW)
    assert entry["quoted_spread_bps"] is None
    assert entry["reason"] == "quote_malformed"


def test_quote_entry_feed_label_recorded():
    entry = _quote_entry("NVDA", {"bid": 99.95, "ask": 100.05,
                                  "timestamp": QUOTE_TS}, "iex", now=NOW)
    assert entry["quote_feed"] == "iex"
    entry = _quote_entry("NVDA", {"bid": 99.95, "ask": 100.05,
                                  "timestamp": QUOTE_TS}, "sip", now=NOW)
    assert entry["quote_feed"] == "sip"


# ---------------------------------------------------------------- unit: snapshot

def test_quote_snapshot_ok_shape():
    entry = _quote_entry("NVDA", {"bid": 99.95, "ask": 100.05,
                                  "timestamp": QUOTE_TS}, "iex", now=NOW)
    block = _quote_snapshot([entry])
    assert block == {"status": "ok", "symbols": [entry]}
    # The block is exactly these fields: no summary, no median.
    assert set(block.keys()) == {"status", "symbols"}


def test_quote_snapshot_not_requested_shape():
    block = _quote_snapshot(
        [], status="quote_not_requested",
        reason="regime check stopped the run before any quote was requested")
    assert block == {
        "status": "quote_not_requested",
        "symbols": [],
        "reason": "regime check stopped the run before any quote was requested",
    }


# ---------------------------------------------------------------- e2e: snapshot

def test_e2e_dry_run_quote_snapshot_exact_values(tmp_path):
    """Dry run through main.py: the decision log carries quote_snapshot
    with exact fixture values, and selection is unchanged (NVDA + AMD
    preview orders, as the fixture qualifies both)."""
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    lasts = _write_fixture(fixture, quoted_spread_bps=10.0)

    rc, out = _run_main(home, fixture,
                        ["--dry-run", "--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["status"] == "dry_run", out
    # Selection unchanged by the logging-only change.
    assert sorted(o["symbol"] for o in log["orders"]) == ["AMD", "NVDA"], log

    snap = log["quote_snapshot"]
    assert snap["status"] == "ok"
    assert set(snap.keys()) == {"status", "symbols"}
    by_symbol = {e["symbol"]: e for e in snap["symbols"]}
    assert sorted(by_symbol) == ["AMD", "NVDA"]
    for symbol in ("NVDA", "AMD"):
        last = lasts[symbol]
        bid = round(last * (1.0 - 10.0 / 20000.0), 6)
        ask = round(last * (1.0 + 10.0 / 20000.0), 6)
        entry = by_symbol[symbol]
        # Exactly the specified fields, nothing else.
        assert set(entry.keys()) == {
            "symbol", "bid", "ask", "quote_feed", "quote_timestamp",
            "decision_timestamp", "quoted_spread_bps",
        }, entry
        assert entry["bid"] == bid
        assert entry["ask"] == ask
        assert entry["quoted_spread_bps"] == 10.0
        assert entry["quote_feed"] == "iex"
        assert entry["quote_timestamp"] is not None
        assert entry["decision_timestamp"] is not None
        # Both timestamps parse, and the decision consumed the quote
        # after the feed stamped it.
        assert (datetime.fromisoformat(entry["decision_timestamp"])
                >= datetime.fromisoformat(entry["quote_timestamp"]))
    # The consolidated-quote word appears nowhere in the log.
    assert "NBBO" not in json.dumps(log)


def test_e2e_regime_blocked_quote_snapshot(tmp_path):
    """Regime-blocked day: the run stops before any quote is
    requested, so the block records quote_not_requested."""
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    # SPY in a steady -0.8%/day downtrend: below SMA-50/200, negative
    # momentum, deep 63-day drawdown — the regime gate blocks.
    _write_fixture(fixture, spy_cycle=(-0.008,), quoted_spread_bps=10.0)

    rc, out = _run_main(home, fixture,
                        ["--dry-run", "--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["status"] == "regime_blocked", out
    assert log["orders"] == []
    assert log["quote_snapshot"] == {
        "status": "quote_not_requested",
        "symbols": [],
        "reason": "regime check stopped the run before any quote was requested",
    }


# ---------------------------------------------------------------- e2e: guardian

def test_e2e_disabled_live_leg_consumes_zero_guardian_submissions(tmp_path):
    """A disabled live leg must consume ZERO guardian submissions
    (B19, from Milo's B18 verification) AND must never be invoked at
    all (the zero-invocation rule): the entry/exit loops used to
    route the disabled leg's no-op submit through guardian.submit,
    which counted a phantom order toward orders_today and the 5/min
    rate ceiling — a restart or several legitimate paper orders in
    one run could trip it. Now the live branch is skipped entirely
    while disabled: no submit, no quote, no positions, no equity, no
    lookup, no cancel, no stop — the live adapter records zero calls
    (live_calls == {}) and zero intents, and the guardian counts
    exactly the paper submissions.

    Run 1 submits 2 paper orders (NVDA + AMD). A simulated restart
    with fresh market data (a second run, fresh process; the fixture
    cycles flip so AAPL + MSFT now qualify while NVDA/AMD stay open
    and unfilled) submits 2 more paper orders. The guardian must
    therefore count exactly the 4 paper submissions (2 + 2) and
    nothing else. Had the disabled live leg still gone through
    guardian.submit, orders_today would be 8, not 4.
    """
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    up = (0.016, 0.016, -0.016)
    down = (-0.016, -0.016, 0.016)
    _write_fixture(fixture, quoted_spread_bps=10.0)

    # --- Run 1: live run, 2 paper orders.
    rc, out = _run_main(home, fixture, ["--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log1 = _latest_decision_log(home)
    assert log1["status"] == "ok", out
    assert sorted(o["symbol"] for o in log1["orders"]) == ["AMD", "NVDA"], log1
    g1 = _read_guardian_state(home)
    assert g1["orders_today"] == 2, g1
    assert len(g1["recent_order_times"]) == 2, g1
    assert g1["halted"] is False, g1
    b1 = _broker_state(fixture)
    assert _order_count(b1) == 2 and b1["submit_calls"] == 2, b1
    assert b1["live_submit_calls"] == 0, b1  # the live leg is never invoked
    assert b1.get("live_calls", {}) == {}, b1  # zero live adapter calls of any kind

    # --- Simulated restart (fresh process, fresh market data).
    _write_fixture(fixture, quoted_spread_bps=10.0, cycles={
        "NVDA": down, "AMD": down, "AAPL": up, "MSFT": up,
    })
    rc, out = _run_main(home, fixture, ["--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log2 = _latest_decision_log(home)
    assert log2["status"] == "ok", out
    assert sorted(o["symbol"] for o in log2["orders"]) == ["AAPL", "MSFT"], log2
    g2 = _read_guardian_state(home)
    # ...but the guardian counted only the paper submissions: 2 + 2.
    assert g2["orders_today"] == 4, g2
    assert len(g2["recent_order_times"]) == 4, g2
    assert g2["halted"] is False, g2  # the 5/min ceiling never tripped
    b2 = _broker_state(fixture)
    assert _order_count(b2) == 4, b2  # 2 entries + 2 fresh entries
    assert b2["submit_calls"] == 4, b2
    assert b2["live_submit_calls"] == 0, b2  # still never invoked, across the restart
    assert b2.get("live_calls", {}) == {}, b2  # zero live adapter calls of any kind


def _live_intent_count(home: Path) -> int:
    """Intents recorded for the live account — zero while the live
    leg is disabled (no live intent is ever created)."""
    with sqlite3.connect(home / "order_intents.db") as conn:
        return int(conn.execute(
            "SELECT COUNT(*) FROM intents WHERE account = 'live'"
        ).fetchone()[0])


def _intent_accounts(home: Path) -> set[str]:
    with sqlite3.connect(home / "order_intents.db") as conn:
        return {str(r[0]) for r in conn.execute(
            "SELECT DISTINCT account FROM intents")}


def test_e2e_disabled_live_leg_zero_calls_zero_intents_entries_exits_restart(tmp_path):
    """Zero live adapter calls AND zero live intents across paper
    entries, paper exits, and a restart — the first check of the
    user's decision 5 (Nov 29, 2026).

    Run 1 submits 2 paper entries (NVDA + AMD). Both fill fully.
    Run 2 (fresh process, cycles flipped so NVDA/AMD lose their
    signal) submits 2 paper exits (the filled qty only). Run 3
    (fresh process, same flipped fixture — a restart with open paper
    positions: the exits accepted but unfilled) submits nothing.
    Across all three runs the live leg must record zero adapter calls
    of any kind (live_calls == {} — no submit, quote, positions,
    equity, lookup, cancel, or stop), zero live submits, zero live
    intents, and the guardian must count exactly the 4 paper
    submissions (2 entries + 2 exits), never halted.
    """
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    up = (0.016, 0.016, -0.016)
    down = (-0.016, -0.016, 0.016)
    _write_fixture(fixture, quoted_spread_bps=10.0)

    # --- Run 1: 2 paper entries.
    rc, out = _run_main(home, fixture, ["--mode", "regular", "--broker", "fake"],
                        exit_on_signal_loss=1)
    assert rc == 0, out
    log1 = _latest_decision_log(home)
    assert log1["status"] == "ok", out
    assert sorted(o["symbol"] for o in log1["orders"]) == ["AMD", "NVDA"], log1
    b1 = _broker_state(fixture)
    assert _order_count(b1) == 2 and b1["submit_calls"] == 2, b1
    assert b1["live_submit_calls"] == 0, b1
    assert b1.get("live_calls", {}) == {}, b1
    assert _live_intent_count(home) == 0
    assert _intent_accounts(home) == {"paper"}
    g1 = _read_guardian_state(home)
    assert g1["orders_today"] == 2 and g1["halted"] is False, g1

    # Fill both entries fully (the exits sell the filled qty only).
    from fake_dual_broker import FileBackedFakeBroker
    store = FileBackedFakeBroker(fixture)
    for order in b1["orders"].values():
        store.fill(order["client_order_id"], f"fill-{order['symbol']}",
                   float(order["qty"]), float(order["limit_price"]))

    # --- Run 2 (fresh process): NVDA/AMD lose their signal -> exits.
    _write_fixture(fixture, quoted_spread_bps=10.0, cycles={
        "NVDA": down, "AMD": down, "AAPL": down, "MSFT": down,
    })
    rc, out = _run_main(home, fixture, ["--mode", "regular", "--broker", "fake"],
                        exit_on_signal_loss=1)
    assert rc == 0, out
    log2 = _latest_decision_log(home)
    assert log2["status"] == "ok", out
    assert log2["orders"] == [], "no new entry while exiting"
    b2 = _broker_state(fixture)
    assert _order_count(b2) == 4 and b2["submit_calls"] == 4, b2
    assert b2["live_submit_calls"] == 0, b2
    assert b2.get("live_calls", {}) == {}, b2
    assert _live_intent_count(home) == 0
    assert _intent_accounts(home) == {"paper"}
    g2 = _read_guardian_state(home)
    assert g2["orders_today"] == 4 and g2["halted"] is False, g2
    # The exits are the 2 new orders, selling the filled qty only.
    sells = [o for o in b2["orders"].values() if o["side"] == "sell"]
    assert len(sells) == 2, b2
    buys = {o["symbol"]: float(o["qty"])
            for o in b2["orders"].values() if o["side"] == "buy"}
    assert {o["symbol"]: float(o["qty"]) for o in sells} == buys, b2

    # --- Run 3 (fresh process): restart with open paper positions
    # (exits accepted but unfilled) — submits nothing.
    rc, out = _run_main(home, fixture, ["--mode", "regular", "--broker", "fake"],
                        exit_on_signal_loss=1)
    assert rc == 0, out
    log3 = _latest_decision_log(home)
    assert log3["status"] == "ok", out
    assert log3["orders"] == [], "restart submits nothing"
    b3 = _broker_state(fixture)
    assert _order_count(b3) == 4 and b3["submit_calls"] == 4, b3
    assert b3["live_submit_calls"] == 0, b3
    assert b3.get("live_calls", {}) == {}, b3
    assert _live_intent_count(home) == 0
    assert _intent_accounts(home) == {"paper"}
    g3 = _read_guardian_state(home)
    assert g3["orders_today"] == 4 and g3["halted"] is False, g3


# ---------------------------------------------------------------- log-only proof

def test_quote_block_is_log_only_no_decision_path_reads_it():
    """Structural proof the block is log-only: the names
    "quote_snapshot" / "quote_entries" appear in exactly one
    production file (strategy_runner.py), only inside the B19 helpers
    and run_daily (collection + the six summary assemblies) — never
    in a gate, ranking, sizing, skip, or order-type helper, and never
    in any other module (filters, universe, broker, reconcile,
    order_manager, guardian, memory, main, run_daily.py). The old
    names are fully gone from the two production files, and the
    consolidated-quote word appears nowhere in them either — the
    measurement is never labelled as one."""
    readers = []
    for path in sorted(REPO.glob("*.py")):
        if path.name in {"test_b19_spread_logging.py"}:
            continue
        text = path.read_text()
        if "quote_snapshot" in text or "quote_entries" in text:
            readers.append(path.name)
    assert readers == ["strategy_runner.py"], readers

    lines = (REPO / "strategy_runner.py").read_text().splitlines()
    b19_start = next(i for i, line in enumerate(lines)
                     if line.startswith("def _quoted_spread_bps"))
    b19_end = next(i for i, line in enumerate(lines)
                   if line.startswith("def _entry_price"))
    run_daily_start = next(i for i, line in enumerate(lines)
                           if line.startswith("def run_daily("))
    for i, line in enumerate(lines):
        if "quote_snapshot" in line or "quote_entries" in line:
            assert b19_start <= i < b19_end or i >= run_daily_start, (
                f"line {i + 1} outside the B19 helpers / run_daily: {line!r}")
    # Exact call sites: one append in the selection loop, six summary
    # assemblies (halted, market_closed, regime_blocked,
    # breadth_blocked, dry_run, ok). A future read would have to add
    # a site — this count pins the shape.
    joined = "\n".join(lines)
    assert joined.count("quote_entries.append(_quote_entry(") == 1
    assert joined.count('"quote_snapshot": _quote_snapshot(') == 6

    for name in ("strategy_runner.py", "fake_dual_broker.py"):
        text = (REPO / name).read_text()
        assert "NBBO" not in text, f"consolidated-quote word in {name}"
        assert "spread_snapshot" not in text, f"old block name in {name}"
        assert "spread_entries" not in text, f"old collector name in {name}"
        assert "_spread_entry" not in text, f"old helper name in {name}"
        assert "_spread_snapshot" not in text, f"old helper name in {name}"
        assert '"spread_bps"' not in text, f"old field name in {name}"
