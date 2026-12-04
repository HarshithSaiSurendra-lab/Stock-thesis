"""Corrected anchor v3 (the H3 train-bar base) at R2 settings.

The H3 train bar is "beats base by >= 2pp, WF >= 3/4", where the base is
the ANCHOR v3 (+85.48% @10bps, from sprint-r2-calibration.json). The
anchor v3 is NOT the v2 signal at H3's settings — it is
`r2.v3_selection(score, composite)` evaluated at max_positions=60,
rebalance 5, min-hold 10 (r2_calibrate.py::eval_panel). This script
reproduces the legacy anchor v3 first, then runs it under the corrected
engine, so the H3 train-bar comparison is apples-to-apples.

Train window only (2024-01-02..2026-08-17). No holdout.
"""
import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path("/home/hatch/workspace/stock-thesis-research")
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig, run_backtest
from backtest_v2 import run_backtest_v2
from research_runner import evaluate_variants
import r2_panels as r2
from run_real_backtest import _load_cached_bars


def trade_count(w):
    held = w.fillna(0.0)
    return int(((held > 0) & (held.shift(1).fillna(0.0) <= 0)).sum().sum())


d = r2.load_r2_data()
train_days = d["train_days"]
prices = d["prices"].loc[train_days]
score = d["score"].loc[train_days]
composite = d["composite"].loc[train_days]
v3_sel = r2.v3_selection(score, composite)
print("train days:", len(train_days), str(train_days[0].date()), "..", str(train_days[-1].date()))
print("v3_sel shape:", v3_sel.shape)

# Opens panel from the same cached bars.
data = _load_cached_bars()
opens_full = pd.DataFrame({s: f["open"] for s, f in data.bars.items()}).sort_index()
train_opens = opens_full.reindex(index=prices.index, columns=v3_sel.columns)
train_closes = prices[v3_sel.columns]
assert train_opens.isna().sum().sum() == 0, "opens have missing values"

for cost in (0.0, 10.0, 20.0):
    # Legacy (same as eval_panel).
    row = evaluate_variants(
        prices, {"x": v3_sel}, cost_bps=float(cost),
        max_positions=60, rebalance_every=5, n_splits=4,
        initial_capital=1000.0, min_hold_days=10).iloc[0]
    print("LEGACY anchor v3 @{}bps: total_return={:+.4f} trades={} turnover={}".format(
        int(cost), float(row["total_return"]), int(row["trades"]),
        float(row["avg_daily_turnover"])))
    # Corrected.
    cfgv2 = BacktestConfig(cost_bps=cost, long_only=True, max_positions=60,
                           rebalance_every=5, min_hold_days=10)
    res = run_backtest_v2(train_opens, train_closes, v3_sel, cfgv2)
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    w = res.weights.fillna(0.0)
    over = int((w.sum(axis=1) > 1.0 + 1e-9).sum())
    print("  CORRECTED anchor v3 @{}bps: total_return={:+.4f} trades={} over_budget={} max_row={:.2f} sharpe={}".format(
        int(cost), ending - 1.0, trade_count(w), over,
        float(w.sum(axis=1).max()), res.stats.get("sharpe")))

# Legacy days over budget for the anchor v3.
res_leg = run_backtest(
    prices, v3_sel,
    BacktestConfig(cost_bps=10.0, long_only=True, max_positions=60,
                   rebalance_every=5, min_hold_days=10))
wleg = res_leg.weights.fillna(0.0)
print("LEGACY anchor v3 @10bps days over budget: {} / {}, max row-sum {:.2f}".format(
    int((wleg.sum(axis=1) > 1.0 + 1e-9).sum()), len(wleg),
    float(wleg.sum(axis=1).max())))

# The H3 comparison (corrected H3 net10 = +52.52% from the H3/H7 rerun).
print()
print("H3 corrected net10: +52.52%")
print("H3 bar: beats the (corrected) anchor v3 by >= 2pp, WF >= 3/4")
