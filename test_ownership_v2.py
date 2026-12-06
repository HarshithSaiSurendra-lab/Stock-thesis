"""Hand-calculated ownership tests for the versioned corrected engine (backtest_v2).

Each test is a small hand-built fixture whose expected equity is computed
BY HAND as a literal number in the test, with the arithmetic shown in a
comment. Nothing here is computed by the engine and then asserted against
itself. See experiments/ownership-spec-v1.md for the spec, the flagged
ambiguities, and the accounting-correction vs strategy-change
classification.

Covered:
  (a) new buyer vs existing holder across the same overnight gap;
  (b) a split that preserves equity (adjusted prices) + the proof that
      the current raw-data behaviour is wrong (equity drops ~50%);
  (c) a dividend credited once to the entitled holder (ex-date), not to
      an ex-date buyer and not twice to a seller on the ex-date;
  (d) a halt where an intended exit cannot fill (weight frozen, valued
      at the last close, exit on the next tradable day);
  (e) the locked-A / no-cash-for-B capital fixture WITH fees
      (cost_bps=10), hand-calculated including the transaction cost.
"""
import numpy as np
import pandas as pd
import pytest

from backtest import BacktestConfig, run_backtest
from backtest_v2 import run_backtest_v2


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


# ---- (a) New buyer vs existing holder across the same overnight gap ----

def _gap_prices():
    """Mon close $100; Tue open $120 (overnight gap), Tue close $132.

    The gap is +20% (120/100 - 1); the Tue intraday move is +10%
    (132/120 - 1); the Tue close-to-close move is +32% (132/100 - 1).
    """
    dates = _dates(4)  # Fri, Mon, Tue, Wed
    opens = pd.DataFrame({"X": [100.0, 100.0, 120.0, 132.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 132.0, 132.0]}, index=dates)
    return dates, opens, closes


def test_ownership_gap_holder_earns_gap_plus_intraday():
    """The holder (held before the gap) earns +32% on Tue.

    Holder signal Fri..Wed = 1: enters Mon open at $100, holds through
    Tue. Tue is a CONTINUING day, so the return is close-to-close:
    (132 - 100) / 100 = +0.32. Mon entry day intraday is 0 (flat).
    Equity = 1.00 * 1.00 * 1.32 * 1.00 = 1.32.
    """
    dates, opens, closes = _gap_prices()
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.daily_returns.iloc[1]) == pytest.approx(0.0)   # Mon entry, flat
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.32)  # Tue, close-to-close
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.32)


def test_ownership_gap_new_buyer_earns_intraday_only():
    """The new buyer (enters Tue open) earns +10% on Tue, not +32%.

    Buyer signal Mon only: enters Tue open at $120. Tue is the ENTRY
    day, so the return is intraday only: (132 - 120) / 120 = +0.10.
    The +20% overnight gap (100 -> 120) belongs to the prior holder,
    not the new buyer. Equity = 1.00 * 1.00 * 1.10 * 1.00 = 1.10.
    """
    dates, opens, closes = _gap_prices()
    signal = pd.DataFrame({"X": [np.nan, 1.0, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.10)  # Tue, intraday only
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.10)


def test_ownership_gap_partial_increase_splits_continuing_and_new():
    """A weight increase on the gap day splits: old money +32%, new money +10%.

    Two symbols X, Y with the same price path. Fri signal picks both
    (0.5 each); Mon signal picks X only (X -> 1.0, Y -> 0). Held Mon:
    X 0.5, Y 0.5. Held Tue: X 1.0, Y 0. Tue return for X:
      continuing 0.5 * (132-100)/100 = 0.5 * 0.32 = 0.16
      new        0.5 * (132-120)/120 = 0.5 * 0.10 = 0.05
    Y contributes 0 on Tue. Total Tue return = 0.16 + 0.05 = 0.21.
    Equity = 1.00 * 1.00 * 1.21 * 1.00 = 1.21.
    """
    dates, opens1, closes1 = _gap_prices()
    opens = pd.DataFrame({"X": opens1["X"], "Y": opens1["X"]}, index=dates)
    closes = pd.DataFrame({"X": closes1["X"], "Y": closes1["X"]}, index=dates)
    signal = pd.DataFrame({
        "X": [1.0, 1.0, 1.0, 1.0],
        "Y": [1.0, np.nan, np.nan, np.nan],
    }, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg(max_positions=2))
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.21)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.21)


# ---- (b) A split that preserves equity ----

def _split_raw_prices():
    """2:1 split on Tue: price halves overnight, shares double.

    Raw prices: Fri/Mon $100; Tue open $50, Tue close $50; Wed $50.
    The holder's equity is UNCHANGED by the split (half the price,
    twice the shares) — but the engine has no share count, only
    weights x prices, so on raw prices it reports the split as a loss.
    """
    dates = _dates(4)  # Fri, Mon, Tue, Wed
    opens = pd.DataFrame({"X": [100.0, 100.0, 50.0, 50.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 50.0, 50.0]}, index=dates)
    return dates, opens, closes


def _split_adjusted_prices():
    """Same split, split-adjusted prices: pre-split prices halved.

    Adjusted: Fri/Mon $50 (the $100 pre-split price / 2); Tue/Wed $50.
    The split is invisible in the adjusted series; only real moves
    show. Flat after the split, so the holder's equity is unchanged.
    """
    dates = _dates(4)
    opens = pd.DataFrame({"X": [50.0, 50.0, 50.0, 50.0]}, index=dates)
    closes = pd.DataFrame({"X": [50.0, 50.0, 50.0, 50.0]}, index=dates)
    return dates, opens, closes


def test_ownership_split_raw_reports_fake_50pct_loss():
    """DOCUMENTED FAILURE: on raw prices the engine reports the split as a -50% loss.

    Holder (signal Fri..Wed = 1, enters Mon open at $100): Tue is a
    continuing day, close-to-close (50 - 100) / 100 = -0.50.
    Equity = 1.00 * 1.00 * 0.50 * 1.00 = 0.50. The holder lost nothing
    (shares doubled) — the -50% is a DATA failure, not an engine-logic
    failure. This test pins the failure the adjusted-data contract
    fixes; it must NOT be "fixed" by changing the engine (there is no
    split-factor input, by design — see the spec).
    """
    dates, opens, closes = _split_raw_prices()
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.daily_returns.iloc[2]) == pytest.approx(-0.50)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(0.50)


def test_ownership_split_adjusted_preserves_equity():
    """On split-adjusted prices the split is invisible: equity 1.00.

    Same signal, adjusted prices (flat $50 throughout): every daily
    return is 0. Equity = 1.00. This locks in the adjusted-data input
    contract: the split is handled by the data, not the engine.
    """
    dates, opens, closes = _split_adjusted_prices()
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert all(float(r) == pytest.approx(0.0) for r in res.daily_returns)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)


def test_ownership_split_adjusted_credits_only_the_real_move():
    """After the split, a +10% real move credits +10% (adjusted) and -45% (raw).

    Adjusted: Tue close $55 (post-split $50 + 10% real move). Tue
    continuing return (55 - 50) / 50 = +0.10. Equity = 1.10.
    Raw: Tue close $55 on a $100 pre-split base. Tue continuing
    return (55 - 100) / 100 = -0.45 (the -50% split x the +10% move:
    0.50 * 1.10 = 0.55). Equity = 0.55. The adjusted series credits
    only the real move; the raw series mixes the split into it.
    """
    dates = _dates(4)
    adj_opens = pd.DataFrame({"X": [50.0, 50.0, 50.0, 55.0]}, index=dates)
    adj_closes = pd.DataFrame({"X": [50.0, 50.0, 55.0, 55.0]}, index=dates)
    raw_opens = pd.DataFrame({"X": [100.0, 100.0, 50.0, 55.0]}, index=dates)
    raw_closes = pd.DataFrame({"X": [100.0, 100.0, 55.0, 55.0]}, index=dates)
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0]}, index=dates)
    adj = run_backtest_v2(adj_opens, adj_closes, signal, _cfg())
    assert float(adj.daily_returns.iloc[2]) == pytest.approx(0.10)
    assert float(adj.equity_curve.iloc[-1]) == pytest.approx(1.10)
    raw = run_backtest_v2(raw_opens, raw_closes, signal, _cfg())
    assert float(raw.daily_returns.iloc[2]) == pytest.approx(-0.45)
    assert float(raw.equity_curve.iloc[-1]) == pytest.approx(0.55)


# ---- (c) A dividend credited once to the entitled holder ----

def _dividend_fixture():
    """$2 dividend on a $100 stock, ex-date Tue.

    Raw prices: Fri/Mon $100; Tue open $98 (price drops by the $2
    dividend at the open), Tue close $98 (flat session); Wed/Thu $98.
    Dividends input: Tue = $2.00 per share, 0 elsewhere.
    The holder's wealth on Tue: stock $100 -> $98 (-2%) + $2 cash
    (+2%) = $100, a 0% total return. The dividend yield is
    2 / 100 = 0.02 on the close before the ex-date.
    """
    dates = _dates(5)  # Fri, Mon, Tue, Wed, Thu
    opens = pd.DataFrame({"X": [100.0, 100.0, 98.0, 98.0, 98.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 98.0, 98.0, 98.0]}, index=dates)
    div = _zeros(dates, ["X"])
    div.iloc[2, 0] = 2.0  # ex-date Tue
    return dates, opens, closes, div


def test_ownership_dividend_holder_gets_price_drop_plus_dividend_once():
    """The entitled holder's Tue return is 0%: -2% price + 2% dividend, once.

    Holder (signal Fri..Thu = 1, enters Mon open): Tue is continuing.
    Price return (98 - 100) / 100 = -0.02. Dividend credit
    w_cont(1.0) * 2 / 100 = +0.02. Net Tue = 0.00. Wed/Thu are 0
    (flat prices, no further dividend). Equity = 1.00.
    dividends_credited = 0.02 (exactly once, on the ex-date).
    Control: without the dividends input the same run gives Tue -0.02
    and equity 0.98 — the raw price drop with no dividend to offset it.
    """
    dates, opens, closes, div = _dividend_fixture()
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0, 1.0]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg(), dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.00)
    assert float(res.daily_returns.iloc[4]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.02)
    # Control: no dividends input -> the holder eats the -2% price drop.
    ctrl = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(ctrl.daily_returns.iloc[2]) == pytest.approx(-0.02)
    assert float(ctrl.equity_curve.iloc[-1]) == pytest.approx(0.98)
    assert ctrl.stats["dividends_credited"] == pytest.approx(0.0)


def test_ownership_dividend_ex_date_buyer_gets_nothing():
    """A buyer who enters ON the ex-date (at the open) gets NO dividend.

    Buyer signal Mon only: enters Tue open at $98 (ex-dividend). Tue
    is the entry day: intraday (98 - 98) / 98 = 0. The dividend credit
    is on the CONTINUING portion w_cont = min(1, 0) = 0, so it is 0.
    Equity = 1.00, dividends_credited = 0.0. If the credit were (wrongly)
    based on the weight held ON the ex-date, the buyer would get +0.02
    and equity 1.02 — this test pins the entitlement rule.
    """
    dates, opens, closes, div = _dividend_fixture()
    signal = pd.DataFrame({"X": [np.nan, 1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg(), dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.0)


def test_ownership_dividend_seller_on_ex_date_gets_nothing():
    """A seller ON the ex-date gets NO dividend credit (no double-count).

    Seller signal Fri only: held Mon only, exits Tue (the ex-date).
    The exit is valued at the Mon close ($100, cum-dividend) — the
    seller already realised the dividend value in the sale price, so
    crediting the dividend as well would double-count it (+0.02 and
    equity 1.02). The credit is on w_cont = min(0, 1) = 0, so it is 0.
    Tue return = 0 (holds nothing), equity = 1.00,
    dividends_credited = 0.0. This is the sharpest test of the w_cont
    rule: a credit based on w_prev (weight held the day before) would
    wrongly give this seller +0.02.
    """
    dates, opens, closes, div = _dividend_fixture()
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg(), dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.0)


def test_ownership_dividend_partial_increase_credits_continuing_only():
    """A buyer who ADDS on the ex-date gets the dividend only on the old money.

    X and Y, same prices. Fri signal picks both (0.5 each); Mon signal
    picks X only (X -> 1.0, Y -> 0). Held Tue: X 1.0 (0.5 continuing,
    0.5 new). Tue dividend credit = w_cont(0.5) * 2 / 100 = +0.01.
    Tue price return for X: continuing 0.5 * (98-100)/100 = -0.01,
    new 0.5 * intraday 0 = 0. Net Tue = -0.01 + 0.01 = 0.00.
    Equity = 1.00, dividends_credited = 0.01 (not 0.02: the new 0.5
    bought ex-dividend gets nothing).
    """
    dates, opens1, closes1, div1 = _dividend_fixture()
    opens = pd.DataFrame({"X": opens1["X"], "Y": opens1["X"]}, index=dates)
    closes = pd.DataFrame({"X": closes1["X"], "Y": closes1["X"]}, index=dates)
    div = pd.DataFrame({"X": div1["X"], "Y": div1["X"]}, index=dates)
    signal = pd.DataFrame({
        "X": [1.0, 1.0, 1.0, 1.0, 1.0],
        "Y": [1.0, np.nan, np.nan, np.nan, np.nan],
    }, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg(max_positions=2),
                          dividends=div)
    assert float(res.daily_returns.iloc[2]) == pytest.approx(0.00)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["dividends_credited"] == pytest.approx(0.01)


def test_ownership_dividend_inputs_validated():
    """Negative dividends and shape mismatches are refused, not silently used."""
    dates, opens, closes, div = _dividend_fixture()
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0, 1.0]}, index=dates)
    bad = div.copy()
    bad.iloc[2, 0] = -2.0
    with pytest.raises(ValueError, match="non-negative"):
        run_backtest_v2(opens, closes, signal, _cfg(), dividends=bad)
    wrong_index = div.copy()
    wrong_index.index = pd.bdate_range("2026-02-02", periods=5)
    with pytest.raises(ValueError, match="share the closes index"):
        run_backtest_v2(opens, closes, signal, _cfg(), dividends=wrong_index)


# ---- (d) A halt where an intended exit cannot fill ----

def _halt_fixture():
    """Holder of X; the signal says exit, but Wed is halted.

    Dates Fri, Mon, Tue, Wed, Thu. Prices flat $100 except Wed, whose
    bar prints $110 (a stale/erroneous print on the halted day).
    Signal Fri=1, Mon=1, Tue=nan (exit), Wed=nan, Thu=nan.
    Target: Fri 1, Mon 1, Tue 0, Wed 0, Thu 0.
    Held (no halt): Fri 0, Mon 1, Tue 1, Wed 0, Thu 0 — the intended
    exit is Wed. Halt mask: Wed = True for X.
    With the halt, Wed's weight is frozen at Tue's 1.0 and the exit
    executes Thu (the next tradable day).
    """
    dates = _dates(5)  # Fri, Mon, Tue, Wed, Thu
    opens = pd.DataFrame({"X": [100.0, 100.0, 100.0, 100.0, 110.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 100.0, 100.0, 110.0, 110.0]}, index=dates)
    halt = pd.DataFrame(False, index=dates, columns=["X"])
    halt.iloc[3, 0] = True  # Wed halted
    signal = pd.DataFrame({"X": [1.0, 1.0, np.nan, np.nan, np.nan]}, index=dates)
    return dates, opens, closes, halt, signal


def test_ownership_halt_exit_deferred_weight_frozen_valued_at_last_close():
    """The intended exit cannot fill on the halted day: weight stays 1.0, return 0.

    With the halt on Wed: held Wed = 1.0 (frozen at Tue's weight),
    held Thu = 0.0 (exit on the next tradable day). Wed's daily return
    is 0.00 — the position is valued at the last close ($100), and the
    $110 print in the bar is IGNORED (the halt masks the price return).
    No cost is charged on Wed (no trade happened); the exit's cost is
    charged on Thu, when the weight actually changes (here cost_bps=0,
    so the cost is 0 either way — see the fee test in (e)). Equity 1.00.
    halted_symbol_days = 1.
    """
    dates, opens, closes, halt, signal = _halt_fixture()
    res = run_backtest_v2(opens, closes, signal, _cfg(), halt_mask=halt)
    w = res.weights.fillna(0.0)
    assert float(w.iloc[2]["X"]) == pytest.approx(1.0)  # Tue held
    assert float(w.iloc[3]["X"]) == pytest.approx(1.0)  # Wed FROZEN (halted)
    assert float(w.iloc[4]["X"]) == pytest.approx(0.0)  # Thu exit (next tradable day)
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.00)  # Wed, masked to 0
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.00)
    assert res.stats["halted_symbol_days"] == 1
    assert res.stats["capital_check"]["n_days_over_budget"] == 0


def test_ownership_halt_control_print_would_move_without_mask():
    """Control: without the halt, the same $110 print IS a +10% return.

    Same prices, no exit signal (hold through Wed) and no halt mask:
    Wed is a continuing day, close-to-close (110 - 100) / 100 = +0.10.
    Equity = 1.10. This proves the 0.00 in the halt test comes from the
    mask, not from the prices being flat.
    """
    dates, opens, closes, halt, _ = _halt_fixture()
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, 1.0, 1.0]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.daily_returns.iloc[3]) == pytest.approx(0.10)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.10)


def test_ownership_halt_control_exit_without_halt_executes_wed():
    """Control: without the halt mask, the intended exit executes on Wed."""
    dates, opens, closes, halt, signal = _halt_fixture()
    res = run_backtest_v2(opens, closes, signal, _cfg())
    w = res.weights.fillna(0.0)
    assert float(w.iloc[3]["X"]) == pytest.approx(0.0)  # Wed exit, no halt
    assert float(w.iloc[4]["X"]) == pytest.approx(0.0)


def test_ownership_halt_halted_day_counts_toward_min_hold_clock():
    """A halted day COUNTS toward the min-hold clock (the position is still held).

    min_hold_days=3. Entry Mon (index 1). Halts on Tue (2) and Wed (3).
    Intended exit Thu (index 4): signal Wed says exit (target 0 Wed,
    held Thu 0). Under the "counts" rule, on Thu i - entry_day =
    4 - 1 = 3, not < 3, so the lock has elapsed and the exit executes
    Thu. Under a "pause the clock on halted days" rule, only 1
    tradable session would have elapsed by Thu and the exit would be
    blocked until the following Monday. Asserting the Thu exit pins
    the "counts" choice.
    """
    dates = _dates(6)  # Fri, Mon, Tue, Wed, Thu, Fri
    opens = pd.DataFrame({"X": [100.0] * 6}, index=dates)
    closes = pd.DataFrame({"X": [100.0] * 6}, index=dates)
    halt = pd.DataFrame(False, index=dates, columns=["X"])
    halt.iloc[2, 0] = True  # Tue halted
    halt.iloc[3, 0] = True  # Wed halted
    signal = pd.DataFrame({"X": [1.0, 1.0, 1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg(min_hold_days=3),
                          halt_mask=halt)
    w = res.weights.fillna(0.0)
    assert float(w.iloc[2]["X"]) == pytest.approx(1.0)  # Tue frozen (halted)
    assert float(w.iloc[3]["X"]) == pytest.approx(1.0)  # Wed frozen (halted)
    assert float(w.iloc[4]["X"]) == pytest.approx(0.0)  # Thu exit: clock elapsed
    assert res.stats["halted_symbol_days"] == 2


def test_ownership_halt_mask_validated():
    """A halt mask with a mismatched index is refused."""
    dates, opens, closes, halt, signal = _halt_fixture()
    wrong = halt.copy()
    wrong.index = pd.bdate_range("2026-02-02", periods=5)
    with pytest.raises(ValueError, match="share the closes index"):
        run_backtest_v2(opens, closes, signal, _cfg(), halt_mask=wrong)


# ---- (e) Locked-A / no-cash-for-B WITH fees ----

def _capital_fixture():
    """$100 fully invested in A; target switches to B while A is locked.

    Same fixture as test_backtest_v2.py (7 days, A and B flat $100,
    min_hold_days=5; signal A on days 0-1, B on days 2-6). Held
    weights: day 0: 0/0; days 1-5: A 1.0, B 0; day 6: A 0, B 1.0.
    """
    dates = _dates(7, start="2026-01-05")  # Mon..next Tue (7 business days)
    opens = pd.DataFrame({"A": [100.0] * 7, "B": [100.0] * 7}, index=dates)
    closes = pd.DataFrame({"A": [100.0] * 7, "B": [100.0] * 7}, index=dates)
    signal = pd.DataFrame({
        "A": [1.0, 1.0, np.nan, np.nan, np.nan, np.nan, np.nan],
        "B": [np.nan, np.nan, 1.0, 1.0, 1.0, 1.0, 1.0],
    }, index=dates)
    return dates, opens, closes, signal


def test_ownership_capital_with_fees_locked_a_no_cash_for_b():
    """The locked-A fixture WITH cost_bps=10: equity 0.997002, hand-calculated.

    Weight changes (sum of |delta| across symbols):
      day 1: A enters 0 -> 1.0, change 1.0. Cost 1.0 * 10/10000 = 0.001.
      days 2-5: no change, no cost (A stays 1.0, B stays 0).
      day 6: A exits 1.0 -> 0 and B enters 0 -> 1.0, change 2.0.
        Cost 2.0 * 10/10000 = 0.002 (BOTH legs pay: the per-leg
        convention — a round trip at cost_bps=10 embeds ~20bps).
    Price returns are all 0 (both symbols flat at $100).
    Net daily returns: day 1 = -0.001, day 6 = -0.002, others 0.
    Equity = 1.00 * (1 - 0.001) * (1 - 0.002) = 0.999 * 0.998
           = 0.997002.
    The zero-fee variant (test_backtest_v2.py) is NOT removed — this
    test is the with-fees addition.
    """
    dates, opens, closes, signal = _capital_fixture()
    res = run_backtest_v2(opens, closes, signal, _cfg(cost_bps=10, min_hold_days=5))
    w = res.weights.fillna(0.0)
    for i in (1, 2, 3, 4, 5):
        assert float(w.iloc[i]["A"]) == pytest.approx(1.0), f"day {i} A"
        assert float(w.iloc[i]["B"]) == pytest.approx(0.0), f"day {i} B"
    assert float(w.iloc[6]["A"]) == pytest.approx(0.0)
    assert float(w.iloc[6]["B"]) == pytest.approx(1.0)
    assert float(res.daily_returns.iloc[1]) == pytest.approx(-0.001)
    assert float(res.daily_returns.iloc[6]) == pytest.approx(-0.002)
    assert float(res.turnover.iloc[1]) == pytest.approx(1.0)
    assert float(res.turnover.iloc[6]) == pytest.approx(2.0)
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(0.997002)
    assert res.stats["capital_check"]["n_days_over_budget"] == 0
    assert res.stats["capital_check"]["max_row_sum"] == pytest.approx(1.0)


def test_ownership_capital_with_fees_legacy_still_over_budget():
    """Legacy on the same fixture with fees still produces 200% exposure.

    The fee does not change the legacy capital bug: days 3-5 still
    hold A=1.0 AND B=1.0 (row-sum 2.0). The legacy equity is lower
    than the zero-fee legacy run by the same cost terms, but the
    exposure violation is the pinned behaviour.
    """
    dates, opens, closes, signal = _capital_fixture()
    res = run_backtest(closes, signal, _cfg(cost_bps=10, min_hold_days=5))
    w = res.weights.fillna(0.0)
    row_sum = w.sum(axis=1)
    for i in (3, 4, 5):
        assert float(row_sum.iloc[i]) == pytest.approx(2.0), f"day {i}"
    assert float(row_sum.max()) == pytest.approx(2.0)


# ---- Default behaviour: no ownership inputs -> existing v2 results unchanged ----

def test_ownership_defaults_reproduce_existing_v2():
    """A call with no halt mask and no dividends reproduces v2 exactly.

    Timing fixture A (case A from test_backtest_v2.py): equity 1.20,
    and the new stats keys report zero (no halted days, no dividends).
    """
    dates = _dates(4, start="2026-01-05")
    opens = pd.DataFrame({"X": [100.0, 100.0, 120.0, 120.0]}, index=dates)
    closes = pd.DataFrame({"X": [100.0, 120.0, 120.0, 120.0]}, index=dates)
    signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
    res = run_backtest_v2(opens, closes, signal, _cfg())
    assert float(res.equity_curve.iloc[-1]) == pytest.approx(1.20)
    assert res.stats["halted_symbol_days"] == 0
    assert res.stats["dividends_credited"] == pytest.approx(0.0)
    assert res.stats["open_fallback_count"] == 0
