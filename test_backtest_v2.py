"""Regression tests for the versioned corrected engine (backtest_v2).

Locks in both reproduced fixtures (experiments/backtest-engine-checks-v1/)
and both timing cases from the user's Dec 4, 2026 authorisation:

  - Timing case A: a $100 open followed by a $120 close earns 20%
    (enter at the open, earn the intraday move).
  - Timing case B: Monday $100 close -> Tuesday $120 open, flat session
    -> the new buyer earns 0% (the overnight gap belongs to the prior
    holder, not the new buyer).
  - Capital case: the $100 fixture — A stays $100, B stays $0 while
    locked; cash >= 0 and exposure <= 100% on every session; exposure
    returns to 100% (B only) once the lock releases.
  - Legacy reproduction: the legacy engine on the same fixtures still
    returns the OLD values (0% for timing, 200% exposure for capital),
    proving the legacy path is preserved and the correction is versioned,
    not a silent overwrite.
"""
import numpy as np
import pandas as pd
import pytest

from backtest import BacktestConfig, run_backtest
from backtest_v2 import (
    _enforce_min_hold_v2,
    _verify_capital,
    run_backtest_v2,
)


def _dates(n, start="2026-01-05"):
    return pd.bdate_range(start, periods=n)


def _timing_fixture_a():
    """$100 open followed by a $120 close (entry-day intraday move)."""
    dates = _dates(4)  # Mon..Thu
    opens = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 120.0, 120.0, 120.0]}, index=dates)
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    return opens, closes, signal


def _timing_fixture_b():
    """Monday $100 close -> Tuesday $120 open, flat session (overnight gap)."""
    dates = _dates(4)  # Mon..Thu
    opens = pd.DataFrame({"X": [100.0, 120.0, 120.0, 120.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 120.0, 120.0, 120.0]}, index=dates)
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    return opens, closes, signal


def _capital_fixture():
    """$100 fully invested in A; target switches to B while A is locked."""
    dates = _dates(7)  # day 0..6
    opens = pd.DataFrame({"A": [100.0] * 7, "B": [100.0] * 7}, index=dates)
    closes = pd.DataFrame({"A": [100.0] * 7, "B": [100.0] * 7}, index=dates)
    signal = pd.DataFrame({
        "A": [1.0, 1.0, np.nan, np.nan, np.nan, np.nan, np.nan],
        "B": [np.nan, np.nan, 1.0, 1.0, 1.0, 1.0, 1.0],
    }, index=dates)
    return opens, closes, signal


def _cfg(**over):
    kw = dict(cost_bps=0, long_only=True, max_positions=1,
              rebalance_every=1, min_hold_days=1)
    kw.update(over)
    return BacktestConfig(**kw)


# ---- Timing ----

def test_v2_timing_case_a_open_100_close_120_earns_20pct():
    """Enter at the open, earn the intraday move: +20%."""
    opens, closes, signal = _timing_fixture_a()
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.20)
    # The 20% is earned on the entry day (Tue), not before.
    assert float(res.daily_returns.iloc[1]) == pytest.approx(0.20)
    assert res.stats["execution_version"] == "v2"


def test_v2_timing_case_b_overnight_gap_earns_0pct():
    """The overnight gap belongs to the prior holder, not the new buyer."""
    opens, closes, signal = _timing_fixture_b()
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.0)
    assert all(float(r) == pytest.approx(0.0) for r in res.daily_returns)
    assert res.stats["execution_version"] == "v2"


def test_v2_continuing_day_earns_close_to_close_including_overnight():
    """A holder earns the overnight gap plus the intraday move.

    The position is decided at Friday's close and enters at Monday's
    open ($100). Tuesday opens at $120 (overnight gap +20%) and closes
    at $120 (flat intraday). Tuesday is a CONTINUING day for this
    holder, so it earns the close-to-close return (120-100)/100 = +20%.
    A NEW buyer entering Tuesday at $120 would earn 0% (case B) — the
    gap belongs to the holder, not the new buyer.
    """
    dates = pd.bdate_range("2026-01-02", periods=5)  # Fri, Mon, Tue, Wed, Thu
    opens = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0, 120.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0, 120.0]}, index=dates)
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0, 1.0]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    # Fri: no holdings yet (lag). Mon: entry day, intraday 0%.
    assert float(res.daily_returns.iloc[1]) == pytest.approx(0.0)
    # Tue: continuing day, close-to-close +20% (overnight gap + flat intraday).
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.20)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.20)


# ---- Capital ----

def test_v2_capital_locked_holding_reserved_new_position_gets_zero():
    """$100 fixture: A stays $100, B stays $0 while A is locked."""
    opens, closes, signal = _capital_fixture()
    res = run_backtest_v2(opens, closes, signal, _cfg(min_hold_days=5))
    w = res.weights.fillna(0.0)
    # Days 1-2: A fully invested, B zero.
    assert float(w.iloc[1]["A"]) == pytest.approx(1.0)
    assert float(w.iloc[1]["B"]) == pytest.approx(0.0)
    assert float(w.iloc[2]["A"]) == pytest.approx(1.0)
    # Days 3-5 (locked): A stays $100, B stays $0.
    for i in (3, 4, 5):
        assert float(w.iloc[i]["A"]) == pytest.approx(1.0), f"day {i} A"
        assert float(w.iloc[i]["B"]) == pytest.approx(0.0), f"day {i} B"
    # Day 6 (lock released): A exits, B is the only holding.
    assert float(w.iloc[6]["A"]) == pytest.approx(0.0)
    assert float(w.iloc[6]["B"]) == pytest.approx(1.0)
    # Cash and exposure on EVERY session.
    row_sum = w.sum(axis=1)
    assert (row_sum <= 1.0 + 1e-9).all()
    assert ((1.0 - row_sum) >= -1e-9).all()
    assert res.stats["capital_check"]["n_days_over_budget"] == 0
    assert res.stats["capital_check"]["max_row_sum"] == pytest.approx(1.0)


def test_v2_capital_proportional_scale_down():
    """Locked weight is reserved first; new targets scale proportionally.

    A locked at 0.5; the target wants B and C at 0.5 each (total 1.0).
    Available cash is 0.5, so B and C are scaled to 0.25 each.
    Total stays exactly 1.0.
    """
    dates = _dates(4)
    held = pd.DataFrame({
        "A": [0.5, 0.5, 0.0, 0.0],
        "B": [0.5, 0.5, 0.5, 0.5],
        "C": [0.0, 0.0, 0.5, 0.5],
    }, index=dates)
    out = _enforce_min_hold_v2(held, min_hold_days=5, gross_leverage=1.0)
    # Day 2: A locked (entered day 0, 2 < 5) -> restored to 0.5.
    # B and C scaled 0.5 -> 0.25 each.
    assert float(out.iloc[2]["A"]) == pytest.approx(0.5)
    assert float(out.iloc[2]["B"]) == pytest.approx(0.25)
    assert float(out.iloc[2]["C"]) == pytest.approx(0.25)
    assert float(out.iloc[2].sum()) == pytest.approx(1.0)
    # Day 3: same (A still locked, 3 < 5).
    assert float(out.iloc[3].sum()) == pytest.approx(1.0)


def test_v2_capital_check_raises_on_violation():
    """The capital check fails loudly, never silently."""
    dates = _dates(2)
    bad = pd.DataFrame({"A": [1.0, 1.0], "B": [0.0, 1.0]}, index=dates)
    with pytest.raises(AssertionError, match="capital violation"):
        _verify_capital(bad, gross_leverage=1.0)


# ---- Legacy preservation ----

def test_legacy_engine_still_returns_old_timing_value():
    """Legacy on the timing fixture still returns 0% (versioned, not overwritten)."""
    opens, closes, signal = _timing_fixture_a()
    # Legacy takes closes only.
    res = run_backtest(closes, signal, _cfg())
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.0)
    assert all(float(r) == pytest.approx(0.0) for r in res.daily_returns)


def test_legacy_engine_still_returns_old_capital_value():
    """Legacy on the capital fixture still produces 200% exposure."""
    opens, closes, signal = _capital_fixture()
    res = run_backtest(closes, signal, _cfg(min_hold_days=5))
    w = res.weights.fillna(0.0)
    row_sum = w.sum(axis=1)
    # Days 3-5 (the switch days): 200% exposure in the legacy engine.
    for i in (3, 4, 5):
        assert float(row_sum.iloc[i]) == pytest.approx(2.0), f"day {i}"
    assert float(row_sum.max()) == pytest.approx(2.0)


def test_v2_rejects_unsupported_controls():
    """Throttle/halt/vol_target raise rather than silently using legacy."""
    opens, closes, signal = _timing_fixture_a()
    with pytest.raises(NotImplementedError):
        run_backtest_v2(opens, closes, signal,
                        _cfg(throttle_drawdown_pct=0.05))
    with pytest.raises(NotImplementedError):
        run_backtest_v2(opens, closes, signal, _cfg(vol_target=0.10))


def test_v2_missing_open_falls_back_to_prior_close():
    """A missing open falls back to the prior close and is counted."""
    dates = _dates(4)
    opens = pd.DataFrame({"X": [100.0, np.nan, 120.0, 120.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 120.0, 120.0, 120.0]}, index=dates)
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    # Entry Tue: open missing -> prior close ($100) is the entry price,
    # so the intraday return is (120-100)/100 = +20% (same as case A).
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.20)
    assert res.stats["open_fallback_count"] >= 1
