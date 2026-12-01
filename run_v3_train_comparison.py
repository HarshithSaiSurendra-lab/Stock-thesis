"""exp-technical-v3 train-only comparison (research-only, NOT imported by the order path).

Runs the v2 panel (build_v2_signal: strong_up only, trend-quality >= 4.0,
regime mask same as v2_regime) under two executions, train window only
(2024-01-02..2026-08-17, from experiments/holdout_dates.json):

  - REGISTERED v2 execution: rebalance_every=5, min_hold_days=5,
    max_positions=5. This is the execution that produced the registered
    v2 train numbers (exp-technical-v2.json: -0.61% @0bps, -14.01%
    @10bps, -25.62% @20bps, 364 trades). The baseline MUST reproduce
    these numbers before the v3 comparison is read. NOTE: the v3 design
    doc labels the execution "construction (a)" (rebalance_every=1,
    min_hold_days=1), but the registered v2 that produced -14.01%
    actually used rebalance_every=5, min_hold_days=5 — so the
    construction-(a) label does not match the registered execution.
    The registered execution is the primary comparison (it is the only
    one under which the diagnostic -14.01% -> -12.48% can be checked).
  - CONSTRUCTION (a) as labeled: rebalance_every=1, min_hold_days=1,
    max_positions=5. Reported as a secondary comparison. The baseline
    under this execution does NOT reproduce the registered -14.01%
    (it is a different execution), and that gap is reported, not hidden.

For each execution, v2 (positive_only=False, the original guard) vs v3
(positive_only=True, `top = top[top > 0]` unconditionally) at costs
0/10/20bps. Also counts the days v3 holds no positions while v2 is
invested (the portfolio-level effect of the positive-only rule).

TRAIN ONLY. The frozen holdout (Aug 18–Nov 13, 2026) is NOT run here
and is NOT reported as a v3 result; the holdout observation is already
recorded as a diagnostic in the design doc (-0.43pp). No claim of
improvement is made — this is train-only development; any adopt/keep
decision needs genuinely unseen data and is the user's call.

Uses --use-cache only (the verified .cache/backtest_data/ cache, which
fully covers the train window + the SMA-200 lookback; no refresh was
needed). The baseline cache is never written.

Outputs: experiments/results/exp-technical-v3-train.json.
Usage: .venv/bin/python run_v3_train_comparison.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from backtest import BacktestConfig, run_backtest  # noqa: E402
from config import TradingConfig  # noqa: E402
from research_runner import (  # noqa: E402
    build_v2_signal,
    evaluate_variants,
    slice_research_window,
)
from run_real_backtest import _load_cached_bars  # noqa: E402

REPO = Path(__file__).parent
RESULTS_DIR = REPO / "experiments" / "results"

# Registered v2 train numbers (exp-technical-v2.json, run 2026-11-18).
REGISTERED = {
    "total_return_0bps": -0.0061,
    "total_return_10bps": -0.1401,
    "total_return_20bps": -0.2562,
    "trades": 364,
    "max_drawdown_10bps": -0.4979,
    "max_drawdown_20bps": -0.5521,
}

# Executions to compare. The registered execution is PRIMARY (it is the
# only one under which the registered numbers reproduce and the
# diagnostic can be checked). Construction (a) as labeled is SECONDARY.
# Labels carry the settings (rebalance interval + minimum hold) so the
# two executions are distinguishable at a glance; each result also
# states its panel, cost convention, and output file.
EXECUTIONS = {
    "registered_v2": {"rebalance_every": 5, "min_hold_days": 5,
                      "label": "v3 train, registered execution (rebalance 5 / min-hold 5)"},
    "construction_a": {"rebalance_every": 1, "min_hold_days": 1,
                       "label": "v3 train, construction (a) sensitivity (rebalance 1 / min-hold 1)"},
}


def _count_no_position_days(v2_weights: pd.DataFrame,
                            v3_weights: pd.DataFrame) -> dict:
    """Days v3 holds no positions while v2 is invested.

    Uses the HELD weights (after the 1-bar lag + min-hold enforcement),
    i.e. the weights that actually generate returns. A day counts when
    v3's held weights are all zero and v2's are not.
    """
    v2_flat = (v2_weights.fillna(0.0).abs().sum(axis=1) == 0)
    v3_flat = (v3_weights.fillna(0.0).abs().sum(axis=1) == 0)
    both = v2_flat.index.intersection(v3_weights.index)
    v3_flat_days = int(v3_flat.loc[both].sum())
    v3_flat_while_v2_invested = int((v3_flat.loc[both] & ~v2_flat.loc[both]).sum())
    return {
        "v3_flat_days": v3_flat_days,
        "v3_flat_while_v2_invested_days": v3_flat_while_v2_invested,
    }


def _run_execution(train_prices, train_signal, exec_name, exec_cfg):
    """v2 vs v3 under one execution, costs 0/10/20bps (train only)."""
    out = {"execution": exec_cfg["label"], **{k: v for k, v in exec_cfg.items() if k != "label"}}
    for cost in (0.0, 10.0, 20.0):
        for flag, key in ((False, "v2"), (True, "v3")):
            result = evaluate_variants(
                train_prices, {"v2": train_signal}, cost_bps=cost,
                max_positions=5,
                rebalance_every=exec_cfg["rebalance_every"],
                n_splits=4, initial_capital=1000.0,
                min_hold_days=exec_cfg["min_hold_days"],
                positive_only=flag,
            )
            row = result.iloc[0]
            out[f"{key}_cost_{int(cost)}bps"] = {
                "total_return": round(float(row["total_return"]), 4),
                "trades": int(row["trades"]),
                "max_drawdown": round(float(row["max_drawdown"]), 4) if pd.notna(row.get("max_drawdown")) else None,
            }
        diff = (out[f"v3_cost_{int(cost)}bps"]["total_return"]
                - out[f"v2_cost_{int(cost)}bps"]["total_return"])
        out[f"diff_pp_cost_{int(cost)}bps"] = round(diff * 100, 2)
    # No-position days (weights do not depend on cost_bps, so use 10bps).
    v2_w = run_backtest(train_prices, train_signal, BacktestConfig(
        cost_bps=10.0, long_only=True, max_positions=5,
        rebalance_every=exec_cfg["rebalance_every"],
        min_hold_days=exec_cfg["min_hold_days"], positive_only=False)).weights
    v3_w = run_backtest(train_prices, train_signal, BacktestConfig(
        cost_bps=10.0, long_only=True, max_positions=5,
        rebalance_every=exec_cfg["rebalance_every"],
        min_hold_days=exec_cfg["min_hold_days"], positive_only=True)).weights
    out["no_position_days"] = _count_no_position_days(v2_w, v3_w)
    return out


def main() -> int:
    cfg = TradingConfig.from_env()
    data = _load_cached_bars()
    assert data is not None, "no cached bars; run run_real_backtest.py first"

    holdout_dates = json.loads((REPO / "experiments" / "holdout_dates.json").read_text())
    train_start, train_end = holdout_dates["train_start"], holdout_dates["train_end"]
    holdout_start, holdout_end = holdout_dates["holdout_start"], holdout_dates["holdout_end"]

    prices, v2_signal = build_v2_signal(data, cfg)
    from datetime import date as _date, timedelta as _timedelta
    slice_end = str(_date.fromisoformat(holdout_end) + _timedelta(days=1))
    prices, v2_signal = slice_research_window(prices, {"v2": v2_signal}, train_start, slice_end)
    v2_signal = v2_signal["v2"]
    assert str(prices.index.min().date()) == train_start
    assert str(prices.index.max().date()) == holdout_end
    train_prices = prices.loc[prices.index < holdout_start]
    train_signal = v2_signal.loc[train_prices.index]
    assert str(train_prices.index.min().date()) == train_start
    assert str(train_prices.index.max().date()) == train_end
    print(f"train={train_start}..{train_end} ({len(train_prices)} days)")

    output = {
        "experiment_id": "exp-technical-v3",
        "run_date": "2026-12-01",
        "note": "TRAIN ONLY. The frozen holdout is NOT run here and is NOT reported as a v3 result.",
        "panel": "v2 (build_v2_signal: strong_up only, trend-quality >= 4.0, regime mask same as v2_regime)",
        "window": {"train_start": train_start, "train_end": train_end,
                   "train_trading_days": len(train_prices)},
        "registered_v2_train": REGISTERED,
        "construction_note": (
            "The v3 design doc labels the execution 'construction (a)' "
            "(rebalance_every=1, min_hold_days=1), but the registered v2 "
            "that produced -14.01% @10bps actually used rebalance_every=5, "
            "min_hold_days=5 (run_v2_backtest.py V2_CFG). The registered "
            "execution is therefore the PRIMARY comparison (the only one "
            "under which the registered numbers reproduce and the "
            "diagnostic -14.01% -> -12.48% can be checked). Construction "
            "(a) as labeled is reported as a SECONDARY comparison."
        ),
        "executions": {},
    }

    for exec_name, exec_cfg in EXECUTIONS.items():
        res = _run_execution(train_prices, train_signal, exec_name, exec_cfg)
        output["executions"][exec_name] = res
        print(f"\n== {exec_cfg['label']} ==")
        for cost in (0, 10, 20):
            v2 = res[f"v2_cost_{cost}bps"]["total_return"]
            v3 = res[f"v3_cost_{cost}bps"]["total_return"]
            print(f"  @{cost}bps: v2={v2:+.4f} v3={v3:+.4f} diff={res[f'diff_pp_cost_{cost}bps']:+.2f}pp "
                  f"(trades v2={res[f'v2_cost_{cost}bps']['trades']} v3={res[f'v3_cost_{cost}bps']['trades']})")
        print(f"  no-position days: {res['no_position_days']}")

    # Baseline reproduction check (registered execution only).
    reg = output["executions"]["registered_v2"]
    repro = {
        "v2_0bps": reg["v2_cost_0bps"]["total_return"] == REGISTERED["total_return_0bps"],
        "v2_10bps": reg["v2_cost_10bps"]["total_return"] == REGISTERED["total_return_10bps"],
        "v2_20bps": reg["v2_cost_20bps"]["total_return"] == REGISTERED["total_return_20bps"],
        "v2_trades": reg["v2_cost_10bps"]["trades"] == REGISTERED["trades"],
    }
    repro["all"] = all(repro.values())
    output["baseline_reproduction"] = repro
    print(f"\nBaseline reproduction (registered execution): {repro}")

    # Diagnostic check: design doc says v2 train suppressed -14.01% -> -12.48% @10bps (+1.53pp).
    diag = reg["v3_cost_10bps"]["total_return"]
    output["diagnostic_check"] = {
        "design_doc_suppressed_10bps": -0.1248,
        "rerun_v3_10bps": diag,
        "reproduces": diag == -0.1248,
        "implied_diff_pp": round((diag - REGISTERED["total_return_10bps"]) * 100, 2),
    }
    print(f"Diagnostic check: design doc suppressed -12.48% @10bps; re-run v3 = {diag:+.4f}; "
          f"reproduces={diag == -0.1248}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS_DIR / "exp-technical-v3-train.json"
    out_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
