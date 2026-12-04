"""Rerun the v3 base at H3's settings (rebalance 5 / min-hold 10 / max_pos 60)
under BOTH engines, to make the H3 train-bar comparison apples-to-apples.
Train window only (2024-01-02..2026-08-17). No holdout."""
import json
import sys
from datetime import date as _date
from datetime import timedelta as _timedelta
from pathlib import Path

import pandas as pd

REPO = Path("/home/hatch/workspace/stock-thesis-research")
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig, run_backtest
from backtest_v2 import run_backtest_v2
from config import TradingConfig
from research_runner import build_v2_signal, evaluate_variants, slice_research_window
from run_real_backtest import _load_cached_bars

cfg = TradingConfig.from_env()
data = _load_cached_bars()
holdout_dates = json.loads((REPO / "experiments" / "holdout_dates.json").read_text())
train_start, train_end = holdout_dates["train_start"], holdout_dates["train_end"]
holdout_start, holdout_end = holdout_dates["holdout_start"], holdout_dates["holdout_end"]
prices, v2_signal = build_v2_signal(data, cfg)
slice_end = str(_date.fromisoformat(holdout_end) + _timedelta(days=1))
prices, v2_signal = slice_research_window(prices, {"v2": v2_signal}, train_start, slice_end)
v2_signal = v2_signal["v2"]
train_prices = prices.loc[prices.index < holdout_start]
train_signal = v2_signal.loc[train_prices.index]
opens_full = pd.DataFrame({s: f["open"] for s, f in data.bars.items()}).sort_index()
train_opens = opens_full.reindex(index=train_prices.index, columns=train_signal.columns)
train_closes = train_prices[train_signal.columns]


def trade_count(w):
    held = w.fillna(0.0)
    return int(((held > 0) & (held.shift(1).fillna(0.0) <= 0)).sum().sum())


for cost in (0.0, 10.0, 20.0):
    row = evaluate_variants(
        train_prices, {"v2": train_signal}, cost_bps=cost,
        max_positions=60, rebalance_every=5, n_splits=4, initial_capital=1000.0,
        min_hold_days=10, positive_only=True).iloc[0]
    print("LEGACY v3-base @H3-settings @{}bps: total_return={:+.4f} trades={}".format(
        int(cost), float(row["total_return"]), int(row["trades"])))
    cfgv2 = BacktestConfig(cost_bps=cost, long_only=True, max_positions=60,
                           rebalance_every=5, min_hold_days=10, positive_only=True)
    res = run_backtest_v2(train_opens, train_closes, train_signal, cfgv2)
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    w = res.weights.fillna(0.0)
    over = int((w.sum(axis=1) > 1.0 + 1e-9).sum())
    print("  CORRECTED v3-base @H3-settings @{}bps: total_return={:+.4f} trades={} over_budget={} max_row={:.2f}".format(
        int(cost), ending - 1.0, trade_count(w), over, float(w.sum(axis=1).max())))

res_leg = run_backtest(
    train_prices, train_signal,
    BacktestConfig(cost_bps=10.0, long_only=True, max_positions=60,
                   rebalance_every=5, min_hold_days=10, positive_only=True))
wleg = res_leg.weights.fillna(0.0)
print("LEGACY v3-base @10bps days over budget: {} / 658, max row-sum {:.2f}".format(
    int((wleg.sum(axis=1) > 1.0 + 1e-9).sum()), float(wleg.sum(axis=1).max())))
