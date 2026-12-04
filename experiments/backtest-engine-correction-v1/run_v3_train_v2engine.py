"""exp-technical-v3 train rerun under the CORRECTED engine (v2).

Replicates run_v3_train_comparison.py exactly (same panels, same train
window 2024-01-02..2026-08-17, same executions, same designs, same
costs) but scores with backtest_v2.run_backtest_v2 (opens + closes)
instead of the legacy run_backtest (closes only).

TRAIN ONLY. The frozen holdout (Aug 18-Nov 13, 2026) is NOT run here.
The original results file (experiments/results/exp-technical-v3-train.json)
is NOT overwritten; this writes a new file under
experiments/backtest-engine-correction-v1/.

Steps:
  1. Build the v2 panel and slice to the train window (identical to the
     original driver). Build the opens panel from the same cached bars.
  2. LEGACY reproduction check: run the legacy engine and verify it
     still reproduces the registered v2 train numbers (the setup is
     identical before the correction is applied).
  3. Count the legacy days over budget (held row-sum > 1.0) per
     execution/design — the min-hold capital bug, measured on the
     original run.
  4. Run the corrected engine (v2) for both executions x both designs
     (v2/v3) x costs 0/10/20. Record total_return, trades, max_drawdown,
     and the v2 capital check (days over budget should be 0).
  5. Report the v3-vs-v2 diff under v2 and whether the prior conclusion
     (v3 beats v2 on train by +1.53pp @10bps registered execution)
     changes.

Usage: .venv/bin/python experiments/backtest-engine-correction-v1/run_v3_train_v2engine.py
"""
from __future__ import annotations

import json
import sys
from datetime import date as _date
from datetime import timedelta as _timedelta
from pathlib import Path

import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig, run_backtest  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402
from config import TradingConfig  # noqa: E402
from research_runner import (  # noqa: E402
    build_v2_signal,
    slice_research_window,
)
from run_real_backtest import _load_cached_bars  # noqa: E402

OUT_DIR = REPO / "experiments" / "backtest-engine-correction-v1"

REGISTERED = {
    "total_return_0bps": -0.0061,
    "total_return_10bps": -0.1401,
    "total_return_20bps": -0.2562,
    "trades": 364,
}

EXECUTIONS = {
    "registered_v2": {"rebalance_every": 5, "min_hold_days": 5,
                      "label": "v3 train, registered execution (rebalance 5 / min-hold 5)"},
    "construction_a": {"rebalance_every": 1, "min_hold_days": 1,
                       "label": "v3 train, construction (a) sensitivity (rebalance 1 / min-hold 1)"},
}


def _trade_count(weights: pd.DataFrame) -> int:
    held = weights.fillna(0.0)
    entries = (held > 0) & (held.shift(1).fillna(0.0) <= 0)
    return int(entries.sum().sum())


def _days_over_budget(weights: pd.DataFrame, gross_leverage: float = 1.0) -> dict:
    row_sum = weights.fillna(0.0).sum(axis=1)
    over = row_sum[row_sum > gross_leverage + 1e-9]
    return {
        "n_days_over_budget": int(len(over)),
        "max_row_sum": round(float(row_sum.max()), 4) if len(row_sum) else None,
        "over_budget_dates": [str(d.date()) for d in over.index[:10]],
    }


def _count_no_position_days(v2_weights, v3_weights):
    v2_flat = (v2_weights.fillna(0.0).abs().sum(axis=1) == 0)
    v3_flat = (v3_weights.fillna(0.0).abs().sum(axis=1) == 0)
    both = v2_flat.index.intersection(v3_weights.index)
    return {
        "v3_flat_days": int(v3_flat.loc[both].sum()),
        "v3_flat_while_v2_invested_days": int((v3_flat.loc[both] & ~v2_flat.loc[both]).sum()),
    }


def _run_one(opens, closes, signal, exec_cfg, positive_only, cost, engine):
    cfg = BacktestConfig(
        cost_bps=cost, long_only=True, max_positions=5,
        rebalance_every=exec_cfg["rebalance_every"],
        min_hold_days=exec_cfg["min_hold_days"],
        positive_only=positive_only,
    )
    if engine == "v1":
        res = run_backtest(closes, signal, cfg)
    else:
        res = run_backtest_v2(opens, closes, signal, cfg)
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    return {
        "total_return": round(ending - 1.0, 4),
        "trades": _trade_count(res.weights),
        "max_drawdown": round(float(res.stats.get("max_drawdown")), 4)
        if res.stats.get("max_drawdown") is not None else None,
        "sharpe": res.stats.get("sharpe"),
        "days_over_budget": _days_over_budget(res.weights),
        "capital_check": res.stats.get("capital_check"),
        "open_fallback_count": res.stats.get("open_fallback_count"),
    }, res


def main() -> int:
    cfg = TradingConfig.from_env()
    data = _load_cached_bars()
    assert data is not None, "no cached bars; run run_real_backtest.py first"

    holdout_dates = json.loads((REPO / "experiments" / "holdout_dates.json").read_text())
    train_start, train_end = holdout_dates["train_start"], holdout_dates["train_end"]
    holdout_start, holdout_end = holdout_dates["holdout_start"], holdout_dates["holdout_end"]

    prices, v2_signal = build_v2_signal(data, cfg)
    slice_end = str(_date.fromisoformat(holdout_end) + _timedelta(days=1))
    prices, v2_signal = slice_research_window(prices, {"v2": v2_signal}, train_start, slice_end)
    v2_signal = v2_signal["v2"]
    train_prices = prices.loc[prices.index < holdout_start]
    train_signal = v2_signal.loc[train_prices.index]
    assert str(train_prices.index.min().date()) == train_start
    assert str(train_prices.index.max().date()) == train_end
    print(f"train={train_start}..{train_end} ({len(train_prices)} days)")

    # Opens panel from the same cached bars (mirror _feature_panels, which
    # builds closes as {symbol: frame['close']}). Align exactly to the
    # closes panel's index and to the signal's columns.
    opens_full = pd.DataFrame(
        {symbol: frame["open"] for symbol, frame in data.bars.items()}
    ).sort_index()
    train_opens = opens_full.reindex(index=train_prices.index,
                                     columns=train_signal.columns)
    train_closes = train_prices[train_signal.columns]
    assert train_opens.index.equals(train_prices.index)
    assert train_opens.isna().sum().sum() == 0, "opens have missing values"
    print(f"opens panel: {train_opens.shape}, missing={int(train_opens.isna().sum().sum())}")

    output = {
        "experiment_id": "exp-technical-v3-train-v2engine",
        "run_date": "2026-12-04",
        "note": "TRAIN ONLY, corrected engine (v2). The frozen holdout is NOT run. "
                "Original results (exp-technical-v3-train.json) are NOT overwritten.",
        "panel": "v2 (build_v2_signal: strong_up only, trend-quality >= 4.0, regime mask same as v2_regime)",
        "window": {"train_start": train_start, "train_end": train_end,
                   "train_trading_days": len(train_prices)},
        "registered_v2_train": REGISTERED,
        "executions": {},
    }

    for exec_name, exec_cfg in EXECUTIONS.items():
        print(f"\n== {exec_cfg['label']} ==")
        ex = {"execution": exec_cfg["label"],
              "rebalance_every": exec_cfg["rebalance_every"],
              "min_hold_days": exec_cfg["min_hold_days"]}
        for cost in (0.0, 10.0, 20.0):
            # Legacy first (reproduction + days-over-budget measurement).
            leg = {}
            for flag, key in ((False, "v2"), (True, "v3")):
                row, res = _run_one(train_opens, train_closes, train_signal,
                                    exec_cfg, flag, cost, "v1")
                leg[key] = row
            # Corrected engine.
            cor = {}
            for flag, key in ((False, "v2"), (True, "v3")):
                row, res = _run_one(train_opens, train_closes, train_signal,
                                    exec_cfg, flag, cost, "v2")
                cor[key] = row
            ex[f"legacy_cost_{int(cost)}bps"] = leg
            ex[f"corrected_cost_{int(cost)}bps"] = cor
            ex[f"v3_minus_v2_pp_legacy_cost_{int(cost)}bps"] = round(
                (leg["v3"]["total_return"] - leg["v2"]["total_return"]) * 100, 2)
            ex[f"v3_minus_v2_pp_corrected_cost_{int(cost)}bps"] = round(
                (cor["v3"]["total_return"] - cor["v2"]["total_return"]) * 100, 2)
            ex[f"v2_corrected_minus_legacy_pp_cost_{int(cost)}bps"] = round(
                (cor["v2"]["total_return"] - leg["v2"]["total_return"]) * 100, 2)
            ex[f"v3_corrected_minus_legacy_pp_cost_{int(cost)}bps"] = round(
                (cor["v3"]["total_return"] - leg["v3"]["total_return"]) * 100, 2)
            print(f"  @{int(cost)}bps legacy:    v2={leg['v2']['total_return']:+.4f} "
                  f"v3={leg['v3']['total_return']:+.4f} "
                  f"(v3-v2 {ex[f'v3_minus_v2_pp_legacy_cost_{int(cost)}bps']:+.2f}pp) "
                  f"over_budget v2={leg['v2']['days_over_budget']['n_days_over_budget']} "
                  f"v3={leg['v3']['days_over_budget']['n_days_over_budget']}")
            print(f"  @{int(cost)}bps corrected: v2={cor['v2']['total_return']:+.4f} "
                  f"v3={cor['v3']['total_return']:+.4f} "
                  f"(v3-v2 {ex[f'v3_minus_v2_pp_corrected_cost_{int(cost)}bps']:+.2f}pp) "
                  f"over_budget v2={cor['v2']['days_over_budget']['n_days_over_budget']} "
                  f"v3={cor['v3']['days_over_budget']['n_days_over_budget']}")
        # No-position days under the corrected engine (weights at 10bps).
        _, v2_res = _run_one(train_opens, train_closes, train_signal,
                             exec_cfg, False, 10.0, "v2")
        _, v3_res = _run_one(train_opens, train_closes, train_signal,
                             exec_cfg, True, 10.0, "v2")
        ex["no_position_days_corrected"] = _count_no_position_days(
            v2_res.weights, v3_res.weights)
        print(f"  no-position days (corrected): {ex['no_position_days_corrected']}")
        output["executions"][exec_name] = ex

    # Legacy reproduction check (registered execution only).
    reg = output["executions"]["registered_v2"]
    leg10 = reg["legacy_cost_10bps"]
    repro = {
        "v2_0bps": reg["legacy_cost_0bps"]["v2"]["total_return"] == REGISTERED["total_return_0bps"],
        "v2_10bps": leg10["v2"]["total_return"] == REGISTERED["total_return_10bps"],
        "v2_20bps": reg["legacy_cost_20bps"]["v2"]["total_return"] == REGISTERED["total_return_20bps"],
        "v2_trades": leg10["v2"]["trades"] == REGISTERED["trades"],
    }
    repro["all"] = all(repro.values())
    output["legacy_reproduction"] = repro
    print(f"\nLegacy reproduction (registered execution): {repro}")
    if not repro["all"]:
        print("WARNING: legacy reproduction FAILED — the setup differs from the original run; "
              "corrected numbers are not comparable. Stopping before writing output.")
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "exp-technical-v3-train-v2engine.json"
    out_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
