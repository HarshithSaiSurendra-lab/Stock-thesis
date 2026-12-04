"""Reproduce Astra's two backtest checks (Dec 4, 2026 relay).
Fixture 1: entry timing. Fixture 2: capital limits (min-hold).
Read-only reproduction — no repo files changed, no results overwritten."""
import numpy as np
import pandas as pd
from backtest import BacktestConfig, run_backtest

print("=" * 70)
print("FIXTURE 1 — ENTRY TIMING")
print("Signal known Monday at the $100 close. Tue opens $100, closes $120,")
print("then flat. Zero fees. A next-open buyer earns 20%.")
print("=" * 70)
dates = pd.bdate_range("2026-01-05", periods=4)  # Mon..Thu
prices = pd.DataFrame({"X": [100.0, 120.0, 120.0, 120.0]}, index=dates)
signal = pd.DataFrame({"X": [1.0, np.nan, np.nan, np.nan]}, index=dates)
cfg = BacktestConfig(cost_bps=0, long_only=True, max_positions=1,
                     rebalance_every=1, min_hold_days=1)
res = run_backtest(prices, signal, cfg)
print("\nprices (closes):", list(prices["X"]))
print("signal:", [None if np.isnan(v) else v for v in signal["X"]])
print("\nheld weights (post-lag):")
print(res.weights)
print("\ndaily returns (net, 0bps):", [f"{v:+.4%}" for v in res.daily_returns])
print(f"TOTAL RETURN: {res.daily_returns.sum():+.4%}  (sum of daily) | "
      f"equity end: {res.equity_curve.iloc[-1]:.4f}")
# Which interval does the engine credit?
fwd = prices.pct_change(fill_method=None).shift(-1)
print("\nfwd_ret (return from t to t+1, indexed at t):")
print(fwd)
print("\nThe 20% Mon->Tue move sits in fwd_ret[Mon] = +20.00%.")
print("It is multiplied by held_w[Mon] =", float(res.weights.iloc[0]["X"]),
      "(no prior signal), so it is LOST.")
print("The signal's weights (held Tue) are multiplied by fwd_ret[Tue] =",
      f"{float(fwd['X'].iloc[1]):+.2%} (Tue->Wed, flat).")
print("=> Engine credits the interval [Tue close, Wed close], NOT")
print("   [Mon close, Tue close] and NOT [Tue open, Tue close].")
print("=> Engine return 0.00% vs next-open buyer +20.00%.")

print("\n" + "=" * 70)
print("FIXTURE 2 — CAPITAL LIMITS (min-hold)")
print("Start $100 fully invested in A. While A is locked (min_hold=5),")
print("switch the target to B. Show cash and exposure before/after.")
print("=" * 70)
dates2 = pd.bdate_range("2026-01-05", periods=7)  # 7 days, day 0..6
prices2 = pd.DataFrame({"A": [100.0] * 7, "B": [100.0] * 7}, index=dates2)
# A is the pick on days 0-1; B is the pick on days 2-6 (A not eligible then).
signal2 = pd.DataFrame({
    "A": [1.0, 1.0, np.nan, np.nan, np.nan, np.nan, np.nan],
    "B": [np.nan, np.nan, 1.0, 1.0, 1.0, 1.0, 1.0],
}, index=dates2)
cfg2 = BacktestConfig(cost_bps=0, long_only=True, max_positions=1,
                      rebalance_every=1, min_hold_days=5)
res2 = run_backtest(prices2, signal2, cfg2)
print("\nheld weights (post-lag + min-hold), row sums = exposure:")
w = res2.weights.copy()
w["TOTAL_EXPOSURE"] = w.sum(axis=1)
print(w)
print("\nDay-by-day (equity $100, prices flat so equity is unchanged):")
for i, d in enumerate(dates2):
    a = float(res2.weights.iloc[i]["A"])
    b = float(res2.weights.iloc[i]["B"])
    tot = a + b
    cash = 100.0 * (1.0 - tot)
    print(f"  {d.date()}  A=${100*a:6.2f}  B=${100*b:6.2f}  "
          f"holdings=${100*tot:6.2f}  cash=${cash:7.2f}  exposure={tot:.0%}")
print("\nOn the switch days the portfolio holds A=$100 AND B=$100 = $200")
print("of holdings on $100 of capital (cash = -$100). The min-hold restore")
print("puts A back without reducing B — there is no normalization.")
