"""H3 (lazy-veto v3) and H7 (C1c reversion+RSI) TRAIN rerun under the
CORRECTED engine (v2).

Replicates r2_calibrate.py::eval_panel exactly (same panels, same train
window 2024-01-02..2026-08-17, same BacktestConfig: rebalance_every=5,
min_hold_days=10, long_only, max_positions 60 for H3 / 5 for H7, costs
0/10/20, 4 walk-forward folds) but scores with
backtest_v2.run_backtest_v2 (opens + closes) instead of the legacy
run_backtest (closes only).

TRAIN ONLY. The frozen holdout (Aug 18-Nov 13, 2026) is NOT run here.
The original results files are NOT overwritten; this writes a new file
under experiments/backtest-engine-correction-v1/.

Steps:
  1. Build the H3/H7 panels exactly as r2_calibrate.py does (train-only
     construction) and the opens panel from the same cached bars.
  2. LEGACY reproduction check: run the original evaluate_variants
     path and verify it still reproduces the registered train numbers
     from sprint-r2-calibration.json (copied verbatim into the
     confirmation JSONs).
  3. Count the LEGACY days over budget (held row-sum > 1.0) per design
     -- the min-hold capital bug, measured on the original run.
  4. Run the corrected engine (v2) for both designs x costs 0/10/20,
     including the 4 walk-forward folds under v2. Record total_return,
     trades, max_drawdown, sharpe, wf metrics, and the v2 capital
     check (days over budget should be 0).
  5. Report old-vs-corrected per design per cost and whether the prior
     conclusion changes. The H3 train bar was "beats v3 base (+85.48%)
     by >= 2pp, WF >= 3/4"; the H7 bar was "picked by highest train
     net10; confirm if net10 > +40% and WF >= 3/4" (H7 was the pick
     over H7-C6). Holdout numbers are NOT rerun or re-reported as
     corrected -- the holdout is frozen and unread.

Usage: .venv/bin/python experiments/backtest-engine-correction-v1/run_h3_h7_train_v2engine.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig, run_backtest, walk_forward_splits  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402
from research_runner import _trade_count, evaluate_variants  # noqa: E402
import r2_panels as r2  # noqa: E402

OUT_DIR = REPO / "experiments" / "backtest-engine-correction-v1"
CAL_PATH = REPO / "experiments" / "results" / "sprint-r2-calibration.json"

DESIGNS = {
    "h3-lazy-veto-v3": {"max_positions": 60},
    "h7-c1c-reversion-rsi": {"max_positions": 5},
}
COSTS = (0.0, 10.0, 20.0)


def _days_over_budget(weights: pd.DataFrame, gross_leverage: float = 1.0) -> dict:
    row_sum = weights.fillna(0.0).sum(axis=1)
    over = row_sum[row_sum > gross_leverage + 1e-9]
    return {
        "n_days_over_budget": int(len(over)),
        "max_row_sum": round(float(row_sum.max()), 4) if len(row_sum) else None,
        "over_budget_dates": [str(d.date()) for d in over.index[:10]],
    }


def _row_from_result(res) -> dict:
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    return {
        "total_return": round(ending - 1.0, 4),
        "sharpe": res.stats.get("sharpe"),
        "trades": _trade_count(res.weights),
        "avg_daily_turnover": (
            float(res.stats.get("avg_daily_turnover"))
            if res.stats.get("avg_daily_turnover") is not None else None
        ),
        "max_drawdown": (
            float(res.stats.get("max_drawdown"))
            if res.stats.get("max_drawdown") is not None else None
        ),
        "days_over_budget": _days_over_budget(res.weights),
        "capital_check": res.stats.get("capital_check"),
        "open_fallback_count": res.stats.get("open_fallback_count"),
    }


def _wf_v2(opens, closes, signal, cfg) -> dict:
    """Walk-forward folds under v2, mirroring evaluate_variants exactly
    (n_splits=4, skip folds with < 80 test days)."""
    fold_sharpes = []
    for _, test_idx in walk_forward_splits(closes.index, n_splits=4):
        if len(test_idx) < 80:
            continue
        fold_result = run_backtest_v2(
            opens.loc[test_idx], closes.loc[test_idx], signal.loc[test_idx], cfg
        )
        if "sharpe" in fold_result.stats:
            fold_sharpes.append(fold_result.stats["sharpe"])
    return {
        "wf_median_sharpe": round(float(np.median(fold_sharpes)), 3) if fold_sharpes else None,
        "wf_positive_folds": int(sum(s > 0 for s in fold_sharpes)),
        "wf_folds": len(fold_sharpes),
    }


def _run_v2(opens, closes, signal, max_positions, cost):
    cfg = BacktestConfig(
        cost_bps=float(cost), long_only=True, max_positions=max_positions,
        rebalance_every=5, min_hold_days=10,
    )
    res = run_backtest_v2(opens, closes, signal, cfg)
    row = _row_from_result(res)
    row.update(_wf_v2(opens, closes, signal, cfg))
    return row


def _legacy_row(df_row) -> dict:
    return {
        "total_return": float(df_row["total_return"]),
        "sharpe": float(df_row["sharpe"]) if pd.notna(df_row["sharpe"]) else None,
        "trades": int(df_row["trades"]),
        "avg_daily_turnover": float(df_row["avg_daily_turnover"]),
        "max_drawdown": float(df_row["max_drawdown"]) if pd.notna(df_row["max_drawdown"]) else None,
        "wf_median_sharpe": float(df_row["wf_median_sharpe"]) if pd.notna(df_row["wf_median_sharpe"]) else None,
        "wf_positive_folds": int(df_row["wf_positive_folds"]) if df_row["wf_positive_folds"] is not None else None,
        "wf_folds": int(df_row["wf_folds"]) if df_row["wf_folds"] is not None else None,
    }


def main() -> int:
    calib = json.loads(CAL_PATH.read_text())
    d = r2.load_r2_data()
    train_days = d["train_days"]
    prices = d["prices"].loc[train_days]
    score = d["score"].loc[train_days]
    composite = d["composite"].loc[train_days]
    train_start, train_end = str(train_days.min().date()), str(train_days.max().date())
    print(f"train={train_start}..{train_end} ({len(train_days)} days)")

    # --- Panels, exactly as r2_calibrate.py builds them (train-only) ---
    v3_sel = r2.v3_selection(score, composite)
    sim = r2.lazy_prices_similarity(d["filings"])
    _, changer = r2.lazy_changer_panel(sim, train_days, sorted(d["score"].columns))
    panels = {
        "h3-lazy-veto-v3": r2.lazy_veto_selection(v3_sel, changer),
        "h7-c1c-reversion-rsi": r2.c1c_panel(d["features"], train_days, sorted(d["score"].columns)),
    }

    # Opens panel from the same cached bars (mirror _feature_panels, which
    # builds closes as {symbol: frame['close']}).
    opens_full = pd.DataFrame(
        {symbol: frame["open"] for symbol, frame in d["data"].bars.items()}
    ).sort_index()

    output = {
        "experiment_id": "exp-r2-h3-h7-train-v2engine",
        "run_date": "2026-12-04",
        "note": "TRAIN ONLY, corrected engine (v2). The frozen holdout is NOT "
                "run and its numbers are NOT re-reported as corrected. Original "
                "results files are NOT overwritten.",
        "driver_traced": "r2_calibrate.py::eval_panel -> "
                         "research_runner.evaluate_variants (rebalance_every=5, "
                         "min_hold_days=10, long_only, n_splits=4, initial_capital=1000). "
                         "r2_confirm.py only copies train from sprint-r2-calibration.json.",
        "window": {"train_start": train_start, "train_end": train_end,
                   "train_trading_days": len(train_days)},
        "designs": {},
    }

    all_repro = True
    for name, spec in DESIGNS.items():
        max_pos = spec["max_positions"]
        signal = panels[name]
        # Align exactly as evaluate_variants does (signal.reindex_like(prices)).
        signal = signal.reindex_like(prices)
        opens = opens_full.reindex(index=prices.index, columns=signal.columns)
        closes = prices[signal.columns]
        assert opens.index.equals(prices.index)
        assert int(opens.isna().sum().sum()) == 0, f"{name}: opens have missing values"
        print(f"\n== {name} (max_positions={max_pos}) "
              f"panel {signal.shape}, opens {opens.shape} ==")

        registered = calib["designs"][name]["results"]
        entry = {"max_positions": max_pos, "rebalance_every": 5,
                 "min_hold_days": 10, "long_only": True,
                 "registered_train": registered,
                 "legacy": {}, "corrected": {}, "legacy_reproduction": {},
                 "corrected_minus_legacy_pp": {}}

        # --- 1. LEGACY reproduction via the original evaluate_variants path ---
        for cost in COSTS:
            df = evaluate_variants(
                prices, {"x": signal}, cost_bps=float(cost),
                max_positions=max_pos, rebalance_every=5,
                n_splits=4, initial_capital=1000.0, min_hold_days=10)
            row = _legacy_row(df.iloc[0])
            # Days over budget needs the weights: direct legacy run, same cfg.
            cfg = BacktestConfig(cost_bps=float(cost), long_only=True,
                                 max_positions=max_pos, rebalance_every=5,
                                 min_hold_days=10)
            res = run_backtest(prices, signal, cfg)
            row["days_over_budget"] = _days_over_budget(res.weights)
            entry["legacy"][f"cost_{int(cost)}bps"] = row
            reg = registered[f"cost_{int(cost)}bps"]
            checks = {
                "total_return": row["total_return"] == reg["total_return"],
                "sharpe": row["sharpe"] == reg["sharpe"],
                "trades": row["trades"] == reg["trades"],
                "avg_daily_turnover": row["avg_daily_turnover"] == reg["avg_daily_turnover"],
                "max_drawdown": row["max_drawdown"] == reg["max_drawdown"],
                "wf_median_sharpe": row["wf_median_sharpe"] == reg["wf_median_sharpe"],
                "wf_positive_folds": row["wf_positive_folds"] == reg["wf_positive_folds"],
            }
            entry["legacy_reproduction"][f"cost_{int(cost)}bps"] = checks
            ok = all(checks.values())
            all_repro &= ok
            print(f"  legacy @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"(reg {reg['total_return']:+.4f}) trades {row['trades']} "
                  f"over_budget {row['days_over_budget']['n_days_over_budget']} "
                  f"max_rowsum {row['days_over_budget']['max_row_sum']} "
                  f"repro={'OK' if ok else 'FAIL ' + str(checks)}")

        # --- 2. CORRECTED engine (v2), same panels/window/settings ---
        for cost in COSTS:
            row = _run_v2(opens, closes, signal, max_pos, cost)
            entry["corrected"][f"cost_{int(cost)}bps"] = row
            leg = entry["legacy"][f"cost_{int(cost)}bps"]
            entry["corrected_minus_legacy_pp"][f"cost_{int(cost)}bps"] = round(
                (row["total_return"] - leg["total_return"]) * 100, 2)
            print(f"  corrected @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"sharpe {row['sharpe']} trades {row['trades']} "
                  f"dd {row['max_drawdown']} wf {row['wf_positive_folds']}/4 "
                  f"(median {row['wf_median_sharpe']}) "
                  f"over_budget {row['days_over_budget']['n_days_over_budget']} "
                  f"open_fallbacks {row['open_fallback_count']} "
                  f"delta {entry['corrected_minus_legacy_pp'][f'cost_{int(cost)}bps']:+.2f}pp")

        output["designs"][name] = entry

    output["legacy_reproduction_all"] = bool(all_repro)
    print(f"\nLegacy reproduction (all designs, all costs): {all_repro}")
    if not all_repro:
        print("WARNING: legacy reproduction FAILED -- the setup differs from the "
              "original run; corrected numbers are not comparable. "
              "Stopping before writing output.")
        return 1

    # --- 3. Conclusion assessment (train bars from r2_calibrate.py) ---
    h3 = output["designs"]["h3-lazy-veto-v3"]
    h3_c10 = h3["corrected"]["cost_10bps"]
    h3_conclusion = (
        "UNCHANGED (PASS stands): corrected train net10 "
        f"{h3_c10['total_return']*100:+.2f}% still beats the v3 base (+85.48%) "
        f"by {(h3_c10['total_return'] - 0.8548)*100:+.2f}pp (bar: >= +2pp) "
        f"and WF {h3_c10['wf_positive_folds']}/4 (bar: >= 3/4)."
        if h3_c10["total_return"] >= 0.8548 + 0.02 and h3_c10["wf_positive_folds"] >= 3
        else "CHANGED: corrected train no longer clears the H3 bar "
             f"(net10 {h3_c10['total_return']*100:+.2f}%, WF {h3_c10['wf_positive_folds']}/4)."
    )
    h7 = output["designs"]["h7-c1c-reversion-rsi"]
    h7_c10 = h7["corrected"]["cost_10bps"]
    h7_conclusion = (
        "UNCHANGED (pick stands): corrected train net10 "
        f"{h7_c10['total_return']*100:+.2f}% still clears +40% "
        f"(bar: net10 > +40%) and WF {h7_c10['wf_positive_folds']}/4 "
        f"(bar: >= 3/4)."
        if h7_c10["total_return"] > 0.40 and h7_c10["wf_positive_folds"] >= 3
        else "CHANGED: corrected train no longer clears the H7 bar "
             f"(net10 {h7_c10['total_return']*100:+.2f}%, WF {h7_c10['wf_positive_folds']}/4)."
    )
    output["conclusion_change"] = {
        "h3-lazy-veto-v3": h3_conclusion,
        "h7-c1c-reversion-rsi": h7_conclusion,
        "holdout_note": "Holdout numbers (+4.25% H3, +42.54% H7 @10bps) were NOT "
                        "rerun: the holdout window is frozen and was not read. "
                        "No holdout conclusion is restated as corrected.",
    }
    print(f"\nH3: {h3_conclusion}")
    print(f"H7: {h7_conclusion}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "exp-r2-h3-h7-train-v2engine.json"
    out_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
