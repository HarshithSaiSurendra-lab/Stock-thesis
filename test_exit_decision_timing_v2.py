"""Hand-calculated exit-decision-timing tests for the versioned corrected engine (backtest_v2).

WHEN does the exit decision become known? The signal is computed from data
through day t's close, so an exit decided on Monday's close data is known
only AFTER Monday's close. The seller therefore cannot realise Monday's
close — the earliest executable price is Tuesday's open (or Wednesday's
open if Tuesday is halted).

These tests pin the v2 engine's REGISTERED exit valuation: a position held
on day d-1 and not on day d is valued at the CLOSE of day d-1 (the last
day it was held); the overnight move from close[d-1] to open[d] is NOT
captured by the seller. See experiments/ownership-spec-v1.md, ambiguity
(f). The tests pin the CURRENT prior-close behaviour only. The executable
next-open figures are hand-calculated in the trace note
(experiments/exit-decision-timing-v1.md), NOT engine output — computing
them would require an engine change, and the engine-adoption decision is
HELD.

Setup (all scenarios): 10 shares, $1,000 notional (weight 1.0 = 10 shares
at $100). The position is held at Monday's $100 close; the exit is
decided after that close. Every expected value is a hand-computed literal
with the arithmetic in a comment.
"""
import numpy as np
import pandas as pd
import pytest

from backtest import BacktestConfig
from backtest_v2 import run_backtest_v2


def _dates(n, start="2026-01-02"):
    # 2026-01-02 is a Friday; bdate_range gives Fri, Mon, Tue, Wed, Thu, ...
    return pd.bdate_range(start, periods=n)


def _cfg(**over):
    kw = dict(cost_bps=0, long_only=True, max_positions=1,
              rebalance_every=1, min_hold_days=1)
    kw.update(over)
    return BacktestConfig(**kw)


# ---- Scenario (A): Tuesday opens at $80 ----

def _exit_a_prices():
    """Mon close $100; Tue open $80 (overnight -20%), Tue close $80.

    The exit is decided after Monday's close. The v2 engine values it at
    Monday's $100 close (overnight P&L $0). The executable sale at
    Tuesday's open would be $80/share: 10 x ($80 - $100) = -$200 (-20%).
    So the prior-close convention OVERSTATES the executable sale by
    $20/share ($200 on 10 shares).
    """
    dates = _dates(4)  # Fri, Mon, Tue, Wed
    opens = pd.DataFrame({"X": [100.0, 100.0, 80.0, 80.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 80.0, 80.0]}, index=dates)
    return dates, opens, closes


def test_exit_timing_tuesday_open_80_prior_close_values_at_100():
    """Exit decided after Mon close; Tue opens $80. v2 values it at $100.

    Signal Fri=1 (held Mon), Mon=NaN (exit decided after Mon close, so
    not held Tue). Held weights: Fri 0, Mon 1.0, Tue 0, Wed 0.
    Mon is the entry day (intraday (100-100)/100 = 0). Tue the position
    is not held, so it earns nothing — the overnight move to $80 is NOT
    captured. Equity = 1.00 x 1.00 x 1.00 x 1.00 = 1.00.
    (cost_bps=0, so no cost term; the exit cost at 10bps would be $1.00
    on a $1,000 sale, identical in both conventions, so it does not
    affect the $20/share gap.)
    """
    dates, opens, closes = _exit_a_prices()
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    # Held Monday, exited Tuesday.
    assert float(res.weights.iloc[1]["X"]) == pytest.approx(1.0)
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(0.0)
    # Monday: entry day, flat. Tuesday: not held — no overnight P&L.
    assert float(res.daily_returns.iloc[1]) == pytest.approx(0.0)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.0)
    # Exit valued at Monday's $100 close: equity unchanged.
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)


# ---- Scenario (B): Tuesday opens at $120 ----

def _exit_b_prices():
    """Mon close $100; Tue open $120 (overnight +20%), Tue close $120.

    Same exit decision as (A). The v2 engine again values it at Monday's
    $100 close (overnight P&L $0). The executable sale at Tuesday's open
    would be $120/share: 10 x ($120 - $100) = +$200 (+20%). So the
    prior-close convention UNDERSTATES the executable sale by $20/share
    ($200 on 10 shares). The gap is symmetric: the prior-close
    convention ignores the overnight move in either direction.
    """
    dates = _dates(4)  # Fri, Mon, Tue, Wed
    opens = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0]}, index=dates)
    return dates, opens, closes


def test_exit_timing_tuesday_open_120_prior_close_values_at_100():
    """Exit decided after Mon close; Tue opens $120. v2 values it at $100.

    Signal Fri=1 (held Mon), Mon=NaN (exit). Held weights: Fri 0,
    Mon 1.0, Tue 0, Wed 0. Mon entry day flat; Tue not held, so the
    overnight move to $120 is NOT captured. Equity = 1.00.
    (cost_bps=0, as in (A).)
    """
    dates, opens, closes = _exit_b_prices()
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.weights.iloc[1]["X"]) == pytest.approx(1.0)
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(0.0)
    assert float(res.daily_returns.iloc[1]) == pytest.approx(0.0)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.0)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)


# ---- Scenario (C): halted exit that reopens lower ----

def _exit_c_prices():
    """Mon close $100; Tue HALTED (bar prints $110, ignored); Wed open $70.

    Tue is halted, so the exit decided after Mon close cannot fill Tue.
    Wed reopens at $70 (open) and closes at $75 — the open and the close
    differ on purpose, so the open-vs-close execution choice is visible.
    The v2 engine values the deferred exit at the last close: Monday's
    $100 (Tue was halted, so its $110 print is ignored). The executable
    Wednesday-open sale would be $70/share: 10 x ($70 - $100) = -$300
    (-30%). The Wednesday-close alternative would be $75/share:
    10 x ($75 - $100) = -$250 (-25%). So the prior-close convention
    OVERSTATES the executable sale by $30/share at the open ($25/share
    at the close).

    NOTE on the fixture shape (6 days, Thu first): the first day's held
    weight is NaN (the 1-bar lag has no prior signal), and the cost is
    computed from held_w.diff().fillna(0.0) — so an entry on the SECOND
    day would have its cost silently dropped (the diff against NaN is
    NaN -> 0). The warm-up Thu makes Fri's held weight a real 0, so the
    Mon entry cost IS charged. This matters here because cost_bps=10;
    scenarios (A)/(B) use cost_bps=0, so the quirk does not affect them.
    The quirk is a pre-existing engine edge case (first-day cost), NOT
    fixed here — this is a trace, not an engine change.
    """
    dates = _dates(6)  # Thu, Fri, Mon, Tue, Wed, Thu
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 110.0, 70.0, 75.0]},
                         index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 110.0, 70.0, 75.0]},
                          index=dates)
    return dates, opens, closes


def _exit_c_halt_mask(dates):
    """Tue halted (True); all other days tradable (False). Tue is idx 3."""
    return pd.DataFrame({"X": [False, False, False, True, False, False]},
                        index=dates)


def _exit_c_signal(dates):
    """Fri=1 (held Mon), Mon=NaN (exit decided after Mon close)."""
    return pd.DataFrame({"X": [np.nan, 1.0, np.nan, np.nan, np.nan, np.nan]},
                        index=dates)


def test_exit_timing_halted_exit_frozen_tuesday_executes_wednesday():
    """Halted exit: weight frozen Tue (valued $100), exit executes Wed.

    Signal Fri=1 (held Mon), Mon=NaN (exit). Halt mask Tue=True.
    Held weights: Thu 0, Fri 0, Mon 1.0, Tue 1.0 (FROZEN — the exit
    cannot fill), Wed 0 (exit executes), Thu 0.
    cost_bps=10. Price returns are all 0 under the mask (Mon flat
    intraday; Tue's +10% print is forced to 0 by the halt mask; Wed/Thu
    the position is not held). Costs: Mon entry 1.0 x 10/10000 = 0.001;
    Tue no weight change, no cost; Wed exit 1.0 x 10/10000 = 0.001.
    Equity = 1.00 x 1.00 x (1 - 0.001) x (1 - 0.001) x 1.00 x 1.00
           = 0.999 x 0.999 = 0.998001.
    In $: $1,000 x 0.998001 = $998.00 (entry cost $1.00 + exit cost
    $1.00). The exit is valued at Monday's $100 close — the last
    tradeable close — not at Tue's $110 print and not at Wed's $70 open.
    """
    dates, opens, closes = _exit_c_prices()
    res = run_backtest_v2(opens, closes, _exit_c_signal(dates),
                          _cfg(cost_bps=10),
                          halt_mask=_exit_c_halt_mask(dates))
    # Weight frozen Tuesday, exit executes Wednesday.
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(1.0)  # Mon held
    assert float(res.weights.iloc[3]["X"]) == pytest.approx(1.0)  # Tue frozen
    assert float(res.weights.iloc[4]["X"]) == pytest.approx(0.0)  # Wed exited
    # Mon: entry cost only. Tue: halted — no return, no cost.
    # Wed: exit cost only (no price return — not held Wed).
    assert float(res.daily_returns.iloc[2]) == pytest.approx(-0.001)
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.0)
    assert float(res.daily_returns.iloc[4]) == pytest.approx(-0.001)
    # Exit valued at Monday's $100 close: only the two costs move equity.
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(0.998001)
    assert res.stats["halted_symbol_days"] == 1
    assert res.stats["dividends_credited"] == pytest.approx(0.0)


def test_exit_timing_halted_exit_no_mask_exits_tuesday():
    """Control: the same fixture WITHOUT the halt mask exits on Tuesday.

    Without the mask the exit decided after Mon close executes Tue
    (weight 0 on Tue). The $110 Tue print is NOT credited to the exiting
    position (it is not held Tue — the exit is valued at Mon's $100
    close, same as the halted case). Costs: Mon entry 0.001, Tue exit
    0.001. Equity = 0.999 x 0.999 = 0.998001 — the SAME final equity as
    the halted case. The halt defers the exit by a day but, under the
    prior-close valuation, does not change the measured return. The
    EXECUTABLE price does change ($70 Wed open vs the Tue open) — that
    gap is in the trace note, not the engine.
    """
    dates, opens, closes = _exit_c_prices()
    res = run_backtest_v2(opens, closes, _exit_c_signal(dates),
                          _cfg(cost_bps=10))
    # Exit executes Tuesday (no halt to defer it).
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(1.0)  # Mon held
    assert float(res.weights.iloc[3]["X"]) == pytest.approx(0.0)  # Tue exited
    assert float(res.weights.iloc[4]["X"]) == pytest.approx(0.0)
    # Mon: entry cost. Tue: exit cost (no price return — not held Tue).
    assert float(res.daily_returns.iloc[2]) == pytest.approx(-0.001)
    assert float(res.daily_returns.iloc[3]) == pytest.approx(-0.001)
    assert float(res.daily_returns.iloc[4]) == pytest.approx(0.0)
    # Same final equity as the halted case: the prior-close valuation
    # is $100 in both; only the exit DAY differs.
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(0.998001)
    assert res.stats["halted_symbol_days"] == 0
