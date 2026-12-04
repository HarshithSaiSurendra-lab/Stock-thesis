#!/usr/bin/env python3
"""Re-measurement of the saved arm-A baseline (exp-adaptive-ranker-v1).

Rebuilds the SAME panels and scores A with the SAME engine/settings as
run_adaptive_ranker_comparison.py (v2 panel, eval 2025-08-01..2026-08-17,
max_positions=5, rebalance_every=1, min_hold_days=1, long-only, $1,000,
costs 0/10/20bps per-leg). Writes NOTHING to experiments/results/ — all
output goes to /tmp. Compares the recomputed aggregates to the saved
JSON; only if they match EXACTLY (rounded values) does it dump the
daily series (returns, equity, weights, turnover) for attribution.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path("/home/hatch/workspace/stock-thesis-research")
sys.path.insert(0, str(REPO))
OUT = Path("/tmp/arm_a_repro")

import adaptive_ranker as ar
from backtest import BacktestConfig, run_backtest

SAVED = json.load(open(REPO / "experiments/results/exp-adaptive-ranker-v1.json"))

def main() -> int:
    OUT.mkdir(exist_ok=True)
    raw = ar.load_raw()
    panels = ar.build_panels(raw["bars"], raw["cfg"], raw["filings"], raw["scores"])
    index = panels["index"]
    eval_idx = index[(index >= pd.Timestamp(ar.EVAL_START)) & (index <= pd.Timestamp(ar.DEV_END))]
    print(f"eval sessions: {len(eval_idx)} (saved: 262)")
    prices_eval = panels["prices"].loc[eval_idx]
    regime_eval = panels["regime"].loc[eval_idx]
    sig_a = panels["v2"].loc[eval_idx].fillna(0.0)
    print(f"regime allowed: {int(regime_eval.sum())} of {len(eval_idx)} (saved: 189)")

    ok = True
    series = {}
    for cost in (0.0, 10.0, 20.0):
        cfg = BacktestConfig(cost_bps=cost, long_only=True, max_positions=5,
                             rebalance_every=1, min_hold_days=1)
        res = run_backtest(prices_eval, sig_a, cfg)
        ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
        trades = int(((res.weights.fillna(0.0) > 0)
                      & (res.weights.fillna(0.0).shift(1).fillna(0.0) <= 0)).sum().sum())
        got = {
            "total_return": round(ending - 1.0, 4),
            "ending_equity_1000": round(1000.0 * ending, 2),
            "sharpe": res.stats.get("sharpe"),
            "max_drawdown": res.stats.get("max_drawdown"),
            "hit_rate": res.stats.get("hit_rate"),
            "avg_daily_turnover": res.stats.get("avg_daily_turnover"),
            "n_days": res.stats.get("n_days"),
            "trades": trades,
        }
        saved = SAVED[f"cost_{int(cost)}bps"]["A_composite_v2"]
        print(f"\ncost {cost:.0f}bps:")
        for k in got:
            s = saved[k]
            match = (got[k] == s)
            if not match:
                ok = False
            print(f"  {k:22s} got {got[k]!r:>10}  saved {s!r:>10}  {'OK' if match else 'MISMATCH'}")
        series[cost] = res

    # Baselines (same code as the comparison script).
    spy = panels["full_prices"]["SPY"].loc[eval_idx]
    spy_rets = spy.pct_change().fillna(0.0)
    ew_rets = prices_eval.pct_change().fillna(0.0).mean(axis=1)
    spy_bh = round(float(spy_rets.add(1).prod() - 1), 4)
    ew_bh = round(float(ew_rets.add(1).prod() - 1), 4)
    print(f"\nbaselines: SPY {spy_bh} (saved {SAVED['baselines_no_cost']['spy_buy_and_hold']['total_return']}) | "
          f"EW {ew_bh} (saved {SAVED['baselines_no_cost']['equal_weight_universe']['total_return']})")
    if spy_bh != SAVED["baselines_no_cost"]["spy_buy_and_hold"]["total_return"]:
        ok = False
    if ew_bh != SAVED["baselines_no_cost"]["equal_weight_universe"]["total_return"]:
        ok = False

    print(f"\nREPRODUCTION: {'EXACT' if ok else 'MISMATCH — DO NOT USE THE SERIES'}")
    if not ok:
        return 1
    # Dump the daily series for attribution (only the 0bps and 10bps runs;
    # weights/turnover are cost-independent in this engine).
    for cost in (0.0, 10.0, 20.0):
        res = series[cost]
        res.daily_returns.to_csv(OUT / f"daily_returns_{int(cost)}bps.csv", header=["ret"])
        res.equity_curve.to_csv(OUT / f"equity_{int(cost)}bps.csv", header=["equity"])
        res.turnover.to_csv(OUT / f"turnover_{int(cost)}bps.csv", header=["turnover"])
    series[0.0].weights.to_csv(OUT / "weights_0bps.csv")
    # Also the signal panel + regime + prices (for attribution by date/name).
    sig_a.to_csv(OUT / "signal_a.csv")
    regime_eval.to_csv(OUT / "regime_eval.csv", header=["allowed"])
    prices_eval.to_csv(OUT / "prices_eval.csv")
    print(f"series dumped to {OUT}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
