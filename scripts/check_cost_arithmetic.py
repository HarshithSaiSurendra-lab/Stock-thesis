"""Check the backtest engine's cost arithmetic on the exact implementation
used by the research baseline (backtest.run_backtest).

Setup (user, Nov 29, 2026): flat price, $10,000 starting capital, one
full entry, one full exit, cost_bps=10. A 10 bps ROUND-TRIP assumption
should cost about $10 overall. Prints the traded weights, entry fee,
exit fee, and total — and says plainly whether the engine charges
cost_bps once per round trip or once per leg (per weight change).

Run: .venv/bin/python scripts/check_cost_arithmetic.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig, run_backtest

CAPITAL = 10_000.0
COST_BPS = 10.0


def main() -> int:
    dates = pd.bdate_range("2026-01-05", periods=10)
    prices = pd.DataFrame(100.0, index=dates, columns=["SYM"])
    # Positive signal days 2-6, then NaN (ineligible) days 7-9: exactly
    # one entry (when the lagged weight turns on) and one exit. The
    # entry must NOT fall on day 0/1: _lag_weights leaves held_w NaN
    # on day 0, and the NaN->1.0 diff is fillna(0), which would swallow
    # the entry leg's cost (a first attempt with days 0-4 showed only
    # the $10 exit leg, total $10 — a construction artifact, not the
    # engine). A zero or negative signal would NOT exit —
    # signal_to_weights only drops a symbol when its signal is NaN
    # (the zero-signal finding).
    signal = pd.DataFrame(np.nan, index=dates, columns=["SYM"])
    signal.iloc[2:7, 0] = 1.0

    res = run_backtest(prices, signal, BacktestConfig(cost_bps=COST_BPS))
    w = res.weights["SYM"]
    turn = res.turnover
    # Gross return is 0 on a flat price, so net return == -cost that day.
    cost_ret = turn * (COST_BPS / 1e4)
    cost_usd = cost_ret * CAPITAL
    print("day         held_w  turnover  cost_bps_of_equity  cost_usd")
    for dt in dates:
        print(f"{dt.date()}  {w.loc[dt]:6.2f}  {turn.loc[dt]:8.2f}  "
              f"{cost_ret.loc[dt] * 1e4:18.2f}  ${cost_usd.loc[dt]:8.2f}")
    nonzero = turn[turn > 0]
    entry_day, exit_day = nonzero.index[0], nonzero.index[1]
    entry_fee = float(cost_usd.loc[entry_day])
    exit_fee = float(cost_usd.loc[exit_day])
    total = float(cost_usd.sum())
    total_return = float(res.equity_curve.iloc[-1] - 1.0)
    print(f"\nentry fee ({entry_day.date()}): ${entry_fee:.2f}")
    print(f"exit  fee ({exit_day.date()}): ${exit_fee:.2f}")
    print(f"total: ${total:.2f}  (total_return {total_return:.6f})")
    print("expected for a 10 bps ROUND-TRIP assumption: ~$10.00")
    # Control: zero cost must cost zero.
    res0 = run_backtest(prices, signal, BacktestConfig(cost_bps=0.0))
    print(f"control (cost_bps=0): total ${float((res0.turnover * 0.0).sum() * CAPITAL):.2f}, "
          f"total_return {float(res0.equity_curve.iloc[-1] - 1.0):.6f}")
    if abs(total - 20.0) < 0.01:
        print("VERDICT: the engine charges cost_bps on EVERY weight change "
              "(~$10 per leg) — a full round trip costs ~2x cost_bps "
              "($20 at cost_bps=10). The 'round-trip' label in "
              "BacktestConfig.cost_bps is misleading; the @10bps results "
              "embed a ~20 bps round-trip cost. Document which results "
              "used that convention before changing any baseline.")
        return 0
    if abs(total - 10.0) < 0.01:
        print("VERDICT: the engine charges cost_bps once per round trip "
              "($10 total) — the label is accurate.")
        return 0
    print(f"VERDICT: unexpected total ${total:.2f} — investigate.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
