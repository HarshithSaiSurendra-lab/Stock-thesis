"""Hand-calculated acceptance tests for the versioned next-open exit engine (backtest_v3).

v3 changes FOUR things relative to v2 (see backtest_v3.py):
  1. NEXT-OPEN EXIT VALUATION (registered): the exiting portion earns
     the OVERNIGHT return (open[d] - close[d-1]) / close[d-1] on the
     exit day, so the exit is valued at the next open. v2 values it at
     the prior close (the exiting portion earns 0).
  2. DIVIDEND CREDIT BASE (coupled change): the dividend is credited
     to w_prev (the weight held the day before), NOT to w_cont. A
     seller on the ex-date now gets the dividend (they bear the
     ex-dividend price drop via the overnight return); a buyer
     entering on the ex-date still gets nothing.
  3. FIRST-ENTRY FEE FIX: the first entry's cost is charged (v2
     dropped it via held_w.diff().fillna(0.0) on the NaN first row).
  4. ALL-NaN GUARD: raises (never returns a plausible 0.0000) when
     the aligned inputs yield no usable observations.

Acceptance fixtures (from experiments/exit-decision-timing-v1.md):
  $80: position held at Mon $100 close, exit decided after close,
       Tue opens $80. Executable sale $80; overnight P&L -$200 (-20%).
  $120: same, Tue opens $120. Sale $120; P&L +$200 (+20%).
  Halted-$70: exit decided after Mon close; Tue halted; Wed reopens
       at $70 open. Sale $70; P&L -$300 (-30%).
  Dividend: $2 on a $100 stock, ex-date Tue (raw prices; the
       ownership-spec scenario (c) fixture).

Every expected value is a hand-computed literal with the arithmetic
in a comment. Nothing here is computed by the engine and then
asserted against itself. v2 figures are asserted alongside as the
contrast (v2 is frozen; its behaviour is pinned, not changed).
"""
import numpy as np
import pandas as pd
import pytest

from backtest import BacktestConfig
from backtest_v2 import run_backtest_v2
from backtest_v3 import run_backtest_v3


def _dates(n, start="2026-01-02"):
    # 2026-01-02 is a Friday; bdate_range gives Fri, Mon, Tue, Wed, Thu, ...
    return pd.bdate_range(start, periods=n)


def _cfg(**over):
    kw = dict(cost_bps=0, long_only=True, max_positions=1,
              rebalance_every=1, min_hold_days=1)
    kw.update(over)
    return BacktestConfig(**kw)


def _zeros(dates, cols):
    return pd.DataFrame(0.0, index=dates, columns=cols)


# ---- $80 fixture: exit decided after Mon close, Tue opens $80 ----

def _exit_80_prices():
    """Mon close $100; Tue open $80 (overnight -20%), Tue close $80.

    v3 (next-open): the exiting shares earn (80 - 100) / 100 = -0.20
    on Tue. Sale price $80; overnight P&L 10 x ($80 - $100) = -$200
    (-20%); cash after $800.00 (cost_bps=0). v2 (prior-close) values
    the exit at Monday's $100 close: P&L $0, cash $1,000.00.
    """
    dates = _dates(4)  # Fri, Mon, Tue, Wed
    opens = pd.DataFrame({"X": [100.0, 100.0, 80.0, 80.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 80.0, 80.0]}, index=dates)
    return dates, opens, closes


def test_v3_exit_80_next_open_credits_overnight_minus_20():
    """Tue opens $80: v3 credits the exiting shares -20% (sale $80).

    Signal Fri=1 (held Mon), Mon=NaN (exit decided after Mon close).
    Held weights: Fri 0, Mon 1.0, Tue 0, Wed 0. Mon is the entry day
    (intraday (100-100)/100 = 0). Tue the exiting portion (w_exit =
    1.0) earns the overnight return (80 - 100) / 100 = -0.20.
    Equity = 1.00 x 1.00 x 0.80 x 1.00 = 0.80 ($800.00 on $1,000).
    Contrast: v2 on the same fixture gives equity 1.00 (exit valued
    at Monday's $100 close, overnight P&L $0) — asserted below.
    """
    dates, opens, closes = _exit_80_prices()
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v3(opens, closes, signal, _cfg())
    assert float(res.weights.iloc[1]["X"]) == pytest.approx(1.0)
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(0.0)
    assert float(res.daily_returns.iloc[1]) == pytest.approx(0.0)   # Mon entry, flat
    assert float(res.daily_returns.iloc[2]) == pytest.approx(-0.20)  # Tue exit, overnight
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(0.80)
    assert res.stats["execution_version"] == "v3"
    assert res.stats["exit_valuation"] == "next_open"
    # Contrast: v2 values the same exit at the prior close ($100).
    v2 = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(v2.daily_returns.iloc[2]) == pytest.approx(0.0)
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(1.00)


# ---- $120 fixture: exit decided after Mon close, Tue opens $120 ----

def _exit_120_prices():
    """Mon close $100; Tue open $120 (overnight +20%), Tue close $120.

    v3 (next-open): the exiting shares earn (120 - 100) / 100 = +0.20
    on Tue. Sale price $120; overnight P&L 10 x ($120 - $100) = +$200
    (+20%); cash after $1,200.00 (cost_bps=0). v2 (prior-close) values
    the exit at Monday's $100 close: P&L $0, cash $1,000.00.
    """
    dates = _dates(4)  # Fri, Mon, Tue, Wed
    opens = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0]}, index=dates)
    return dates, opens, closes


def test_v3_exit_120_next_open_credits_overnight_plus_20():
    """Tue opens $120: v3 credits the exiting shares +20% (sale $120).

    Same shape as the $80 fixture. Tue the exiting portion earns the
    overnight return (120 - 100) / 100 = +0.20.
    Equity = 1.00 x 1.00 x 1.20 x 1.00 = 1.20 ($1,200.00 on $1,000).
    Contrast: v2 gives equity 1.00 (exit valued at Monday's $100
    close, overnight P&L $0) — asserted below.
    """
    dates, opens, closes = _exit_120_prices()
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v3(opens, closes, signal, _cfg())
    assert float(res.weights.iloc[1]["X"]) == pytest.approx(1.0)
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(0.0)
    assert float(res.daily_returns.iloc[1]) == pytest.approx(0.0)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.20)  # Tue exit, overnight
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.20)
    v2 = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(v2.daily_returns.iloc[2]) == pytest.approx(0.0)
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(1.00)


# ---- Halted-$70 fixture: exit decided after Mon close, Tue halted ----

def _exit_halted_prices():
    """Mon close $100; Tue HALTED (bar prints $110, ignored); Wed open $70.

    Same fixture as test_exit_decision_timing_v2.py scenario (C):
    6 days (Thu, Fri, Mon, Tue, Wed, Thu); opens/closes
    [100, 100, 100, 110, 70, 75]. The warm-up Thu makes Fri's held
    weight a real 0, so the Mon entry cost IS charged (see the
    first-day-cost note in the exit-timing test file).
    v3 (next-open): the exit executes Wed at the $70 OPEN. The
    overnight return is measured from the LAST TRADEABLE close
    (Monday's $100 — Tue's $110 print is ignored): (70 - 100) / 100
    = -0.30. Sale price $70; overnight P&L 10 x ($70 - $100) = -$300
    (-30%). The ledger cash after (excluding the sunk $1.00 entry
    cost) is $700 - $1.00 exit cost = $699.00; the engine equity
    includes both costs, compounded — see the test.
    v2 (prior-close): the deferred exit is valued at Monday's $100
    close; equity 0.998001 (entry + exit costs only).
    """
    dates = _dates(6)  # Thu, Fri, Mon, Tue, Wed, Thu
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 110.0, 70.0, 75.0]},
                         index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 110.0, 70.0, 75.0]},
                          index=dates)
    return dates, opens, closes


def _exit_halted_mask(dates):
    """Tue halted (True); all other days tradable (False). Tue is idx 3."""
    return pd.DataFrame({"X": [False, False, False, True, False, False]},
                        index=dates)


def _exit_halted_signal(dates):
    """Fri=1 (held Mon), Mon=NaN (exit decided after Mon close)."""
    return pd.DataFrame({"X": [np.nan, 1.0, np.nan, np.nan, np.nan, np.nan]},
                        index=dates)


def test_v3_halted_exit_reopens_at_70_open():
    """Halted exit: carried through Tue, exits Wed at the $70 open.

    Signal Fri=1 (held Mon), Mon=NaN (exit). Halt mask Tue=True.
    Held weights: Thu 0, Fri 0, Mon 1.0, Tue 1.0 (FROZEN — the exit
    cannot fill), Wed 0 (exit executes), Thu 0. cost_bps=10.
    Daily returns: Mon -0.001 (entry cost only; entry-day intraday
    is 0). Tue 0.00 (halted — price return forced to 0, no cost).
    Wed: the exiting portion (w_exit = 1.0) earns the overnight
    return from the last tradeable close (Mon $100) to the Wed open
    ($70): (70 - 100) / 100 = -0.30; exit cost 1.0 x 10/10000 =
    0.001; total Wed = -0.30 - 0.001 = -0.301. Thu 0.
    Equity = 0.999 x 1.00 x 0.699 x 1.00 = 0.698301 ($698.30 on
    $1,000). Reconciliation with the trace-note ledger ($699.00):
    the ledger excludes the sunk $1.00 entry cost; the engine
    includes it, and the -30% price move applies to the $999.00
    equity after the entry cost (a $0.30 smaller loss) while the
    exit cost is $0.999 on that base (not $1.00): $699.00 - $1.00
    + $0.30 + $0.001 = $698.301. Contrast: v2 on the same fixture
    gives equity 0.998001 (exit valued at Monday's $100 close).
    """
    dates, opens, closes = _exit_halted_prices()
    res = run_backtest_v3(opens, closes, _exit_halted_signal(dates),
                          _cfg(cost_bps=10),
                          halt_mask=_exit_halted_mask(dates))
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(1.0)  # Mon held
    assert float(res.weights.iloc[3]["X"]) == pytest.approx(1.0)  # Tue frozen
    assert float(res.weights.iloc[4]["X"]) == pytest.approx(0.0)  # Wed exited
    assert float(res.daily_returns.iloc[2]) == pytest.approx(-0.001)  # Mon entry cost
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.0)     # Tue halted
    assert float(res.daily_returns.iloc[4]) == pytest.approx(-0.301)  # Wed exit -0.30 + cost
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(0.698301)
    assert res.stats["halted_symbol_days"] == 1
    assert res.stats["dividends_credited"] == pytest.approx(0.0)
    # Contrast: v2 values the deferred exit at Monday's $100 close.
    v2 = run_backtest_v2(opens, closes, _exit_halted_signal(dates),
                         _cfg(cost_bps=10),
                         halt_mask=_exit_halted_mask(dates))
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(0.998001)


def test_v3_halted_exit_no_mask_exits_tuesday_at_open():
    """Control: without the mask the exit executes Tue at the $110 open.

    Same fixture, no halt mask. The exit decided after Mon close
    executes Tue. The exiting portion earns the overnight return
    (110 - 100) / 100 = +0.10 on Tue (the $110 open is tradeable
    here — there is no halt). Costs: Mon entry 0.001, Tue exit
    0.001. Daily returns: Mon -0.001, Tue +0.10 - 0.001 = +0.099.
    Equity = 0.999 x 1.099 = 1.097901. This is the v3 next-open
    behaviour on an ordinary (unhalted) exit into a gap up; the
    halted case above shows the same exit deferred a day and
    realising the lower reopen.
    """
    dates, opens, closes = _exit_halted_prices()
    res = run_backtest_v3(opens, closes, _exit_halted_signal(dates),
                          _cfg(cost_bps=10))
    assert float(res.weights.iloc[2]["X"]) == pytest.approx(1.0)  # Mon held
    assert float(res.weights.iloc[3]["X"]) == pytest.approx(0.0)  # Tue exited
    assert float(res.daily_returns.iloc[2]) == pytest.approx(-0.001)
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.099)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.097901)
    assert res.stats["halted_symbol_days"] == 0


# ---- Halted-$70 + REPLACEMENT purchase (order decisions frozen, fills differ) ----

def _exit_halted_replacement_prices():
    """A + B. A is the halted-$70 fixture; B is flat $50 (the replacement).

    Dates (from _dates(6)): Fri Jan 2, Mon Jan 5, Tue Jan 6,
    Wed Jan 7, Thu Jan 8, Fri Jan 9, 2026. (Note: the single-symbol
    halted test's comments label these one day earlier — Mon/Tue/Wed
    — but the actual dates are Tue/Wed/Thu; the numbers there are
    right and this test uses the correct labels.)
    A: opens/closes [100, 100, 100, 110, 70, 75] — Tue close $100,
    Wed HALTED (bar prints $110, ignored), Thu open $70.
    B: flat $50 (open = close = $50 every day) — no price return,
    so B adds no return of its own; it only shows the capital
    timing. B is never halted.
    """
    dates = _dates(6)  # Fri, Mon, Tue, Wed, Thu, Fri
    a_open = [100.0, 100.0, 100.0, 110.0, 70.0, 75.0]
    a_close = [100.0, 100.0, 100.0, 110.0, 70.0, 75.0]
    b_flat = [50.0, 50.0, 50.0, 50.0, 50.0, 50.0]
    opens = pd.DataFrame({"A": a_open, "B": b_flat}, index=dates)
    closes = pd.DataFrame({"A": a_close, "B": b_flat}, index=dates)
    return dates, opens, closes


def _exit_halted_replacement_signal(dates):
    """A: Mon=1 (held Tue), Tue=NaN (exit decided after Tue close).
    B: Tue..Fri=1 (buy B, decided after Tue close — the same moment
    A is decided out — and B continues). The ORDER decisions are
    frozen: the signal wants A out and B in from Wed. The FILLS are
    what differ: A cannot fill Wed (halted), so B cannot fill Wed
    either (no cash — A still holds the full capital)."""
    return pd.DataFrame({
        "A": [np.nan, 1.0, np.nan, np.nan, np.nan, np.nan],
        "B": [np.nan, np.nan, 1.0, 1.0, 1.0, 1.0],
    }, index=dates)


def _exit_halted_replacement_mask(dates):
    """A halted Wed only (idx 3); B never halted."""
    return pd.DataFrame({
        "A": [False, False, False, True, False, False],
        "B": [False, False, False, False, False, False],
    }, index=dates)


def test_v3_halted_exit_replacement_purchase_waits_for_proceeds():
    """Halted exit + replacement: B cannot enter until A's exit executes.

    The ORDER decisions are frozen (signal: A out, B in, both decided
    after Tue's close). The FILLS differ from the order: A cannot fill
    Wed (halted), so B cannot fill Wed either — A's sale proceeds are
    not available until Thu, when the exit actually executes. The
    engine must NOT hold B on Wed while A is still held (halted);
    the capital constraint (row-sum <= 1.0) must hold every day and
    B's entry is deferred to Thu.

    Shares / cash / timing (on $1,000 notional). Share counts below are
    GROSS-NOTIONAL illustrations tied to the $1,000 notional (the engine
    is self-consistent in weight space: position = equity x weight, so
    after the $1.00 Tue entry cost the engine holds A at weight 1.0 of
    the $999.00 equity, i.e. 9.99 shares, not 10):
      Tue Jan 6: buy A — 10 shares x $100 = $1,000 (gross-notional).
        Entry cost $1.00. Equity $999.00. Weights A 1.0, B 0.
      Wed Jan 7 (halted): A still held — 10 shares (gross-notional),
        valued at the last close $100 = $1,000. No return, no cost.
        B: 0 shares — cannot buy: no cash (the full $999 equity is in
        A). Weights A 1.0, B 0. Row-sum 1.0.
      Thu Jan 8: A sells at the $70 open — 10 x $70 = $700
        (gross-notional). B buys with the proceeds — 14 shares x $50
        = $700 (GROSS-NOTIONAL: after the $1.998 Thu cost the cash
        available is $697.002, so the executable B position is 13.94
        shares (fractional) or 13 whole shares + $47.00 cash; the
        engine holds B at weight 1.0 = $697.302, i.e. 13.946 shares.
        A literal 14-share purchase would overspend by $2.998, but
        the engine does not buy 14 shares). Weights A 0, B 1.0.
        Row-sum 1.0. Exit/entry cost: weight change 2.0 (A 1.0 out +
        B 1.0 in) x 10/10000 = 0.002.
      Fri Jan 9: B held, ~13.94 shares at $50 (gross-notional 14),
        flat. Weights A 0, B 1.0.

    Second-order note: the engine's equity ($697.302) differs from a
    literal cash-and-shares ledger ($697.002) by $0.30. The engine
    applies the -30% exit return to the equity ($999.00, after the
    $1.00 entry cost), so its exit loss is $299.70; the literal dollar
    loss on the gross position is 30% of $1,000 = $300.00. The $0.30
    is exactly 30% x the $1.00 entry cost (0.03% of the notional) and
    does not change the engine or the reported numbers. In v2 the
    engine and the ledger agree exactly ($997.002) because the exit
    return is 0.

    Daily returns (v3, cost_bps=10): Tue -0.001 (entry cost only;
    entry-day intraday is 0). Wed 0.00 (halted — A forced to 0, B
    weight 0, no cost). Thu: A exiting 1.0 x overnight
    (70 - 100) / 100 = -0.30; B entry intraday 0; cost 0.002; total
    -0.302. Fri 0. Equity = 0.999 x 1.00 x 0.698 x 1.00 = 0.697302
    ($697.30 on $1,000). Contrast: v2 on the same fixture gives
    equity 0.997002 (A's exit valued at Tuesday's $100 close, B's
    weights identical — the capital timing is the same in both
    engines; only the exit PRICE differs).
    """
    dates, opens, closes = _exit_halted_replacement_prices()
    signal = _exit_halted_replacement_signal(dates)
    mask = _exit_halted_replacement_mask(dates)
    res = run_backtest_v3(opens, closes, signal, _cfg(cost_bps=10, max_positions=2),
                          halt_mask=mask)
    # (a) A remains held through Wed (weight 1.0, valued at $100, no
    #     return, no cost Wed).
    assert float(res.weights.iloc[2]["A"]) == pytest.approx(1.0)  # Tue held
    assert float(res.weights.iloc[3]["A"]) == pytest.approx(1.0)  # Wed frozen (halted)
    assert float(res.weights.iloc[4]["A"]) == pytest.approx(0.0)  # Thu exited
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.0)  # Wed: no return, no cost
    # (b) B's entry waits until Thu, after A's exit actually executes.
    assert float(res.weights.iloc[2]["B"]) == pytest.approx(0.0)  # Tue: not yet
    assert float(res.weights.iloc[3]["B"]) == pytest.approx(0.0)  # Wed: deferred (no cash)
    assert float(res.weights.iloc[4]["B"]) == pytest.approx(1.0)  # Thu: enters on A's proceeds
    assert float(res.weights.iloc[5]["B"]) == pytest.approx(1.0)  # Fri: held
    # (c) The capital constraint holds every day: row-sum <= 1.0, and
    #     it is exactly 1.0 on the days a position is held (Tue, Wed,
    #     Thu, Fri) — B is never held alongside A.
    row_sums = res.weights.fillna(0.0).sum(axis=1)
    assert float(row_sums.max()) == pytest.approx(1.0)
    assert float(row_sums.iloc[2]) == pytest.approx(1.0)  # Tue: A 1.0 + B 0
    assert float(row_sums.iloc[3]) == pytest.approx(1.0)  # Wed: A 1.0 + B 0 (not 2.0)
    assert float(row_sums.iloc[4]) == pytest.approx(1.0)  # Thu: A 0 + B 1.0
    assert float(row_sums.iloc[5]) == pytest.approx(1.0)  # Fri: A 0 + B 1.0
    assert res.stats["capital_check"]["n_days_over_budget"] == 0
    # Daily returns and equity (v3).
    assert float(res.daily_returns.iloc[2]) == pytest.approx(-0.001)  # Tue entry cost
    assert float(res.daily_returns.iloc[4]) == pytest.approx(-0.302)  # Thu exit -0.30 + cost
    assert float(res.daily_returns.iloc[5]) == pytest.approx(0.0)     # Fri flat
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(0.697302)
    assert res.stats["halted_symbol_days"] == 1
    # Contrast: v2 gives the same capital timing (B deferred to Thu)
    # but values A's exit at Tuesday's $100 close, so no -0.30.
    v2 = run_backtest_v2(opens, closes, signal, _cfg(cost_bps=10, max_positions=2),
                         halt_mask=mask)
    assert float(v2.weights.iloc[3]["A"]) == pytest.approx(1.0)  # Wed frozen (same)
    assert float(v2.weights.iloc[3]["B"]) == pytest.approx(0.0)  # Wed deferred (same)
    assert float(v2.weights.iloc[4]["B"]) == pytest.approx(1.0)  # Thu enters (same)
    assert float(v2.daily_returns.iloc[4]) == pytest.approx(-0.002)  # Thu: cost only
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(0.997002)


# ---- Dividend: credited to w_prev, exactly once ----

def _dividend_fixture():
    """$2 dividend on a $100 stock, ex-date Tue (ownership-spec (c)).

    Raw prices: Fri/Mon $100; Tue open $98 (price drops by the $2
    dividend at the open), Tue close $98 (flat session); Wed/Thu $98.
    Dividends input: Tue = $2.00 per share, 0 elsewhere. Yield
    2 / 100 = 0.02 on the close before the ex-date.
    """
    dates = _dates(5)  # Fri, Mon, Tue, Wed, Thu
    opens = pd.DataFrame({"X": [100.0, 100.0, 98.0, 98.0, 98.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 98.0, 98.0, 98.0]}, index=dates)
    div = _zeros(dates, ["X"])
    div.iloc[2, 0] = 2.0  # ex-date Tue
    return dates, opens, closes, div


def test_v3_dividend_holder_gets_price_drop_plus_dividend_once():
    """The entitled holder's Tue return is 0%: -2% price + 2% dividend, once.

    Holder (signal Fri..Thu = 1, enters Mon open): Tue is continuing.
    Price return (98 - 100) / 100 = -0.02. Dividend credit
    w_prev(1.0) * 2 / 100 = +0.02. Net Tue = 0.00. Wed/Thu are 0
    (flat prices, no further dividend). Equity = 1.00.
    dividends_credited = 0.02 (exactly once, on the ex-date).
    Same as v2 (the holder's credit is identical under both rules).
    """
    dates, opens, closes, div = _dividend_fixture()
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0, 1.0]}, index=dates)
    res = run_backtest_v3(opens, closes, signal, _cfg(), dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.00)
    assert float(res.daily_returns.iloc[4]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.02)


def test_v3_dividend_ex_date_buyer_gets_nothing():
    """A buyer who enters ON the ex-date (at the open) gets NO dividend.

    Buyer signal Mon only: enters Tue open at $98 (ex-dividend). Tue
    is the entry day: intraday (98 - 98) / 98 = 0. The dividend credit
    is on w_prev = 0, so it is 0. Equity = 1.00,
    dividends_credited = 0.0. Same as v2.
    """
    dates, opens, closes, div = _dividend_fixture()
    signal = pd.DataFrame({"X": [np.nan, 1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v3(opens, closes, signal, _cfg(), dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.0)


def test_v3_dividend_seller_on_ex_date_gets_dividend_and_bears_price_drop():
    """A seller ON the ex-date gets the dividend AND bears the price drop.

    Seller signal Fri only: held Mon only, exits Tue (the ex-date).
    Under v3 the exit is valued at the next open ($98), so the
    exiting portion earns the overnight return (98 - 100) / 100 =
    -0.02 (the seller bears the ex-dividend price drop). The
    dividend credit is on w_prev = 1.0: 1.0 * 2 / 100 = +0.02.
    Net Tue = -0.02 + 0.02 = 0.00. Equity = 1.00.
    dividends_credited = 0.02 — the dividend is counted exactly once
    (on the ex-date; Wed/Thu returns are 0 and the credit does not
    grow). Contrast with v2: v2 values the exit at the Mon close
    ($100, cum-dividend) and credits w_cont = 0, so the seller gets
    dividends_credited = 0.0 — asserted below. The seller's TOTAL is
    1.00 under both engines; the decomposition differs (v2: $100
    sale, no dividend; v3: $98 sale + $2 dividend). This is the
    coupled change: the dividend rule moved with the exit valuation.
    """
    dates, opens, closes, div = _dividend_fixture()
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v3(opens, closes, signal, _cfg(), dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.00)
    assert float(res.daily_returns.iloc[4]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.02)
    # Contrast: v2 gives the same total (1.00) but no dividend credit.
    v2 = run_backtest_v2(opens, closes, signal, _cfg(), dividends=div)
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert v2.stats["dividends_credited"] == pytest.approx(0.0)


def test_v3_dividend_partial_increase_credits_w_prev_once():
    """A partial increase on the ex-date: the dividend is counted exactly once.

    X and Y, same prices. Fri signal picks both (0.5 each); Mon signal
    picks X only (X -> 1.0, Y -> 0). Held Tue: X 1.0 (0.5 continuing,
    0.5 new), Y 0 (exiting 0.5). Tue dividend credit = w_prev * yield
    summed over symbols: X 0.5 * 0.02 = +0.01, Y 0.5 * 0.02 = +0.01,
    total +0.02 — exactly yield (0.02) x total weight held the day
    before (1.0). No share gets it twice. Tue price returns: X
    continuing 0.5 * (98-100)/100 = -0.01 (new 0.5 earns intraday 0);
    Y exiting 0.5 * overnight (98-100)/100 = -0.01. Total price
    -0.02, total dividend +0.02, net Tue = 0.00. Equity = 1.00.
    Contrast with v2: v2 credits only X's continuing portion
    (0.5 * 0.02 = 0.01) and Y's exit earns 0, so v2 also nets 0.00
    but with dividends_credited = 0.01. v3's total credit (0.02) is
    the full yield on the full weight held the day before.
    """
    dates, opens1, closes1, div1 = _dividend_fixture()
    opens = pd.DataFrame({"X": opens1["X"], "Y": opens1["X"]}, index=dates)
    closes = pd.DataFrame({"X": closes1["X"], "Y": closes1["X"]}, index=dates)
    div = pd.DataFrame({"X": div1["X"], "Y": div1["X"]}, index=dates)
    signal = pd.DataFrame({
        "X": [1.0, 1.0, 1.0, 1.0, 1.0],
        "Y": [1.0, np.nan, np.nan, np.nan, np.nan],
    }, index=dates)
    res = run_backtest_v3(opens, closes, signal, _cfg(max_positions=2),
                          dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.02)
    v2 = run_backtest_v2(opens, closes, signal, _cfg(max_positions=2),
                         dividends=div)
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert v2.stats["dividends_credited"] == pytest.approx(0.01)


# ---- v2 preservation: prior-close behaviour and the fee bug are pinned ----

def test_v2_still_prior_close_on_exit_fixtures():
    """v2 is frozen: it still values exits at the prior close ($100).

    $80, $120, and halted-$70 fixtures under v2 give equity 1.00,
    1.00, and 0.998001 — the same figures the Dec 6 exit-timing
    check pinned. If any of these moves, v2 changed (it must not).
    """
    dates, opens, closes = _exit_80_prices()
    sig = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    assert float(run_backtest_v2(opens, closes, sig, _cfg()).equity_curve.iloc[-1]) == pytest.approx(1.00)
    dates, opens, closes = _exit_120_prices()
    assert float(run_backtest_v2(opens, closes, sig, _cfg()).equity_curve.iloc[-1]) == pytest.approx(1.00)
    dates, opens, closes = _exit_halted_prices()
    assert float(run_backtest_v2(
        opens, closes, _exit_halted_signal(dates), _cfg(cost_bps=10),
        halt_mask=_exit_halted_mask(dates)).equity_curve.iloc[-1]) == pytest.approx(0.998001)


def test_v2_fee_bug_still_drops_first_entry_cost_and_v3_charges_it():
    """The fee bug is pinned in v2 and fixed in v3.

    Flat $100 prices, signal 1.0 every day (held from Mon), cost_bps=10,
    min_hold_days=1, no halt mask. The first entry is on Mon (the
    second day of the panel); the first day's held weight is NaN.
    v2 computes the cost from held_w.diff().fillna(0.0): the diff on
    Mon is NaN (Mon minus the NaN first row) -> 0, so the entry cost
    is dropped and no cost is ever charged (no later weight change).
    Equity = 1.00. v3 fills the NaN held weight to 0 BEFORE diffing,
    so Mon's diff is a change from 0 to 1.0 and the entry cost
    1.0 x 10/10000 = 0.001 is charged. Equity = 1 - 0.001 = 0.999.
    (With min_hold_days > 1 or a halt mask, _enforce_min_hold already
    fills the NaN, so v2 also charges the entry cost there — the bug
    bites only at min_hold_days=1 with no halt mask.)
    """
    dates = _dates(4)  # Fri, Mon, Tue, Wed
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=dates)
    v2 = run_backtest_v2(opens, closes, signal, _cfg(cost_bps=10))
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(1.00)
    v3 = run_backtest_v3(opens, closes, signal, _cfg(cost_bps=10))
    assert float(v3.daily_returns.iloc[1]) == pytest.approx(-0.001)  # Mon entry cost
    assert float(v3.equity_curve.iloc[-1]) == pytest.approx(0.999)


def test_v3_prior_close_reproduces_v2_except_fee():
    """v3(prior_close) reproduces v2's returns except for the fee fix.

    (a) $80 fixture, cost_bps=0: v3(prior_close) == v2 == 1.00 (no fee
        to fix, no overnight return in either mode). The fee isolation
        is exact here.
    (b) Fee fixture, cost_bps=10, flat prices: v3(prior_close) =
        0.999 vs v2 = 1.00 — the ONLY difference is the first entry's
        cost (0.001). No price return in either run (flat prices), so
        the 0.001 gap is the fee fix and nothing else.
    (c) Halted-$70 fixture, cost_bps=10: v3(prior_close) == v2 ==
        0.998001 — the fee was already charged in v2 here (the halt
        mask makes _enforce_min_hold fill the NaN), so the fee fix
        changes nothing and the two engines agree exactly.
    """
    # (a) $80, cost_bps=0.
    dates, opens, closes = _exit_80_prices()
    sig = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    v3pc = run_backtest_v3(opens, closes, sig, _cfg(), exit_valuation="prior_close")
    v2 = run_backtest_v2(opens, closes, sig, _cfg())
    assert float(v3pc.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert float(v3pc.equity_curve.iloc[-1]) == pytest.approx(float(v2.equity_curve.iloc[-1]))
    # (b) Fee fixture, cost_bps=10, flat.
    dates = _dates(4)
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    sig = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=dates)
    v3pc = run_backtest_v3(opens, closes, sig, _cfg(cost_bps=10),
                           exit_valuation="prior_close")
    v2 = run_backtest_v2(opens, closes, sig, _cfg(cost_bps=10))
    assert float(v3pc.equity_curve.iloc[-1]) == pytest.approx(0.999)
    assert float(v2.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert float(v3pc.equity_curve.iloc[-1]) - float(v2.equity_curve.iloc[-1]) == pytest.approx(-0.001)
    # (c) Halted-$70, cost_bps=10.
    dates, opens, closes = _exit_halted_prices()
    v3pc = run_backtest_v3(opens, closes, _exit_halted_signal(dates),
                           _cfg(cost_bps=10),
                           halt_mask=_exit_halted_mask(dates),
                           exit_valuation="prior_close")
    v2 = run_backtest_v2(opens, closes, _exit_halted_signal(dates),
                         _cfg(cost_bps=10),
                         halt_mask=_exit_halted_mask(dates))
    assert float(v3pc.equity_curve.iloc[-1]) == pytest.approx(0.998001)
    assert float(v3pc.equity_curve.iloc[-1]) == pytest.approx(float(v2.equity_curve.iloc[-1]))


def test_v3_rejects_invalid_exit_valuation():
    """exit_valuation must be 'next_open' or 'prior_close'."""
    dates, opens, closes = _exit_80_prices()
    sig = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    with pytest.raises(ValueError, match="exit_valuation"):
        run_backtest_v3(opens, closes, sig, _cfg(), exit_valuation="open")


# ---- All-NaN guard: fail loudly, never return a plausible 0.0000 ----

def test_v3_guard_raises_on_all_nan_closes():
    """All-NaN closes after alignment must RAISE, not return 0.0000.

    This is the Dec 6 silent failure mode: a wall-time vs
    date-normalized index mismatch matched nothing, and the engine's
    fillna(0.0) silently turned it into zero returns (0.0000,
    0 trades). v3 refuses the input instead.
    """
    dates = _dates(4)
    opens = pd.DataFrame({"X": [np.nan, np.nan, np.nan, np.nan]}, index=dates)
    closes = pd.DataFrame({"X": [np.nan, np.nan, np.nan, np.nan]}, index=dates)
    sig = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=dates)
    with pytest.raises(ValueError, match="all-NaN"):
        run_backtest_v3(opens, closes, sig, _cfg())


def test_v3_guard_raises_on_all_nan_signal():
    """All-NaN signal after alignment must RAISE, not return 0.0000.

    A signal that is all-NaN (e.g. reindexed against a mismatched
    price index, matching nothing) carries no information — it is a
    data/alignment failure, not a "never invest" decision. v3 refuses
    it. (An all-ZERO signal is different: it is a valid, if
    uninformative, signal and is NOT refused — see the control test.)
    """
    dates = _dates(4)
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    sig = pd.DataFrame({"X": [np.nan, np.nan, np.nan, np.nan]}, index=dates)
    with pytest.raises(ValueError, match="all-NaN"):
        run_backtest_v3(opens, closes, sig, _cfg())


def test_v3_guard_raises_on_empty_intersection():
    """Signal and closes sharing no dates must RAISE.

    A disjoint date index (e.g. the signal is on one calendar and
    the prices on another) means the alignment produced no usable
    observations. v3 refuses it with a message naming the alignment
    failure.
    """
    dates = _dates(4)
    other = pd.bdate_range("2026-02-02", periods=4)
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    sig = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=other)
    with pytest.raises(ValueError, match="no usable observations"):
        run_backtest_v3(opens, closes, sig, _cfg())


def test_v3_guard_raises_on_empty_panels():
    """Empty closes / signal panels must RAISE."""
    empty_idx = pd.DatetimeIndex([])
    opens = pd.DataFrame({"X": []}, index=empty_idx)
    closes = pd.DataFrame({"X": []}, index=empty_idx)
    sig = pd.DataFrame({"X": []}, index=empty_idx)
    with pytest.raises(ValueError, match="no usable observations"):
        run_backtest_v3(opens, closes, sig, _cfg())


def test_v3_guard_allows_all_zero_signal():
    """Control: an all-ZERO signal is valid and does NOT raise.

    An all-zero signal means "never invest" — a legitimate (if
    uninformative) input, e.g. a regime-blocked stretch. v3 runs it
    and returns equity 1.00 with 0 trades. Only all-NaN (no data) is
    refused.
    """
    dates = _dates(4)
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0]}, index=dates)
    sig = pd.DataFrame({"X": [0.0, 0.0, 0.0, 0.0]}, index=dates)
    res = run_backtest_v3(opens, closes, sig, _cfg())
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
