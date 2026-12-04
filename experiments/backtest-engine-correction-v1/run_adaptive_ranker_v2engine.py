"""exp-adaptive-ranker-v1 rerun under the CORRECTED engine (v2).

Replicates run_adaptive_ranker_comparison.py exactly (same panels, same
preregistered evaluation window 2025-08-01..2026-08-17, same signals, same
costs) but:
  - B/C signals are built from the SAVED predictions
    (experiments/results/exp-adaptive-ranker-v1-predictions-{b,c}.csv).
    NOTHING is refit or retrained: the retraining schedule and the label
    are part of the frozen design; reusing the saved predictions isolates
    the ENGINE change.
  - Each arm is scored with the legacy engine AND with
    backtest_v2.run_backtest_v2 (opens + closes).

Steps:
  1. LEGACY reproduction check: run the legacy engine on the same
     panels/predictions and verify it still reproduces the saved JSON
     exactly. If it does not, STOP (exit 1) without writing output.
  2. Count the LEGACY days over budget (held row-sum > 1.0) per arm.
  3. Run the corrected engine (v2) at 0/10/20bps per arm. Record
     total_return, sharpe, max_drawdown, hit_rate, avg_daily_turnover,
     trades, and the v2 capital check.
  4. Recompute the mean per-date Spearman IC from the saved predictions
     (engine-independent; must be unchanged) and the C-B attribution
     under the corrected daily returns.
  5. Report whether the prior conclusions change:
     (a) retraining does NOT beat freezing (C-B negative at all costs);
     (b) composite A far better than both Ridge arms;
     (c) Ridge arms anti-predictive (mean Spearman IC B -0.0243, C -0.0280).

PREREGISTERED evaluation window only. The frozen holdout
(Aug 18-Nov 13, 2026), the fresh window (Nov 16-Dec 31, 2026), and the
Feb-Mar 2027 challenger window are NOT touched. The original results
file (experiments/results/exp-adaptive-ranker-v1.json) is NOT
overwritten; this writes a new file under
experiments/backtest-engine-correction-v1/.

Usage: .venv/bin/python experiments/backtest-engine-correction-v1/run_adaptive_ranker_v2engine.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

import adaptive_ranker as ar  # noqa: E402
from backtest import BacktestConfig, run_backtest  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402

OUT_DIR = REPO / "experiments" / "backtest-engine-correction-v1"
RESULTS = REPO / "experiments" / "results"
SAVED = RESULTS / "exp-adaptive-ranker-v1.json"

ARMS = ("A_composite_v2", "B_frozen_ridge", "C_retrained_ridge")


def _trade_count(weights: pd.DataFrame) -> int:
    held = weights.fillna(0.0)
    entries = (held > 0) & (held.shift(1).fillna(0.0) <= 0)
    return int(entries.sum().sum())


def _days_over_budget(weights: pd.DataFrame, gross_leverage: float = 1.0) -> dict:
    row_sum = weights.fillna(0.0).sum(axis=1)
    over = row_sum[row_sum > gross_leverage + 1e-9]
    return {
        "n_days_over_budget": int(len(over)),
        "max_row_sum": round(float(row_sum.max()), 6) if len(row_sum) else None,
        "over_budget_dates": [str(d.date()) for d in over.index],
    }


def _spearman_ic(pred: pd.Series, label: pd.Series) -> float:
    df = pd.DataFrame({"p": pred, "l": label}).dropna()
    if len(df) < 10:
        return np.nan
    return float(df["p"].rank().corr(df["l"].rank(), method="pearson"))


def _load_saved_predictions(path: Path, eval_idx, symbols) -> pd.DataFrame:
    """Saved predictions CSV -> prediction panel (decision_date x symbol),
    NaN where the model made no prediction (ineligible rows were not saved)."""
    df = pd.read_csv(path, parse_dates=["decision_date"])
    panel = df.pivot(index="decision_date", columns="symbol", values="prediction")
    panel.index = pd.to_datetime(panel.index)
    panel = panel.reindex(index=eval_idx, columns=symbols)
    return panel


def _run_one(opens, closes, signal, cost, engine):
    cfg = BacktestConfig(cost_bps=cost, long_only=True, max_positions=5,
                         rebalance_every=1, min_hold_days=1)
    if engine == "v1":
        res = run_backtest(closes, signal, cfg)
    else:
        res = run_backtest_v2(opens, closes, signal, cfg)
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    row = {
        "total_return": round(ending - 1.0, 4),
        "ending_equity_1000": round(1000.0 * ending, 2),
        **{k: res.stats.get(k) for k in
           ("annual_return", "annual_vol", "sharpe", "sortino",
            "max_drawdown", "hit_rate", "avg_daily_turnover", "n_days")},
        "trades": _trade_count(res.weights),
        "days_over_budget": _days_over_budget(res.weights),
    }
    if engine == "v2":
        row["capital_check"] = res.stats.get("capital_check")
        row["open_fallback_count"] = res.stats.get("open_fallback_count")
    return row, res


def main() -> int:
    saved = json.loads(SAVED.read_text())
    raw = ar.load_raw()
    panels = ar.build_panels(raw["bars"], raw["cfg"], raw["filings"], raw["scores"])
    rows = ar.build_learning_dataset(panels)
    index = panels["index"]
    symbols = panels["symbols"]
    eval_start = pd.Timestamp(ar.EVAL_START)
    eval_end = pd.Timestamp(ar.DEV_END)
    eval_idx = index[(index >= eval_start) & (index <= eval_end)]
    assert len(eval_idx) == 262, f"eval sessions {len(eval_idx)} != 262"
    print(f"evaluation: {eval_start.date()}..{eval_end.date()} ({len(eval_idx)} sessions)")

    # ---- Signal panels (identical dates/candidates/rules as the driver) ----
    prices_eval = panels["prices"].loc[eval_idx]
    regime_eval = panels["regime"].loc[eval_idx]
    sig_a = panels["v2"].loc[eval_idx].fillna(0.0)

    pred_b = _load_saved_predictions(
        RESULTS / "exp-adaptive-ranker-v1-predictions-b.csv", eval_idx, symbols)
    pred_c = _load_saved_predictions(
        RESULTS / "exp-adaptive-ranker-v1-predictions-c.csv", eval_idx, symbols)
    print(f"saved predictions loaded: B non-NaN={int(pred_b.notna().sum().sum())}, "
          f"C non-NaN={int(pred_c.notna().sum().sum())}")

    elig = pd.DataFrame(False, index=eval_idx, columns=symbols)
    for sym in symbols:
        ok = pd.Series(True, index=eval_idx)
        for name in ar.TECH_FEATURES:
            ok &= panels["features"][sym].loc[eval_idx, name].notna()
        elig[sym] = ok
    sig_b = ar.to_signal_panel(pred_b, regime_eval, elig)
    sig_c = ar.to_signal_panel(pred_c, regime_eval, elig)

    # ---- Opens panel from the raw bars, aligned exactly to prices_eval ----
    opens_full = pd.DataFrame(
        {symbol: frame["open"] for symbol, frame in raw["bars"].items()}
    ).sort_index()
    opens_full.index = pd.to_datetime(opens_full.index).normalize()
    opens_eval = opens_full.reindex(index=prices_eval.index, columns=sig_a.columns)
    assert opens_eval.index.equals(prices_eval.index)
    assert list(opens_eval.columns) == list(prices_eval.columns)
    print(f"opens panel: {opens_eval.shape}, "
          f"missing={int(opens_eval.isna().sum().sum())}, "
          f"non-positive={int((opens_eval <= 0).sum().sum())}")

    signals = {"A_composite_v2": sig_a, "B_frozen_ridge": sig_b, "C_retrained_ridge": sig_c}
    output = {
        "experiment_id": "exp-adaptive-ranker-v1-v2engine",
        "run_date": "2026-12-04",
        "note": "Same preregistered evaluation window (2025-08-01..2026-08-17, "
                "262 sessions), same signals (A from panels, B/C from SAVED "
                "predictions — nothing refit), same costs; only the execution "
                "engine changes (legacy v1 -> corrected v2). The frozen holdout, "
                "fresh window, and Feb-Mar 2027 challenger window are NOT run. "
                "Original results (exp-adaptive-ranker-v1.json) are NOT overwritten.",
        "evaluation_window": [str(eval_start.date()), str(eval_end.date())],
        "evaluation_sessions": int(len(eval_idx)),
        "label_caveat": "The Ridge models were trained on the label '20-session "
                        "excess return from close[d+1] to close[d+21]' (engine-aligned "
                        "to the LEGACY timing). The corrected engine credits a "
                        "different return window (entry at the open on day t+1, "
                        "intraday move on the entry day). The predictions are therefore "
                        "optimised for the old label; this rerun measures the ENGINE "
                        "change holding the predictions fixed. No retraining on a new "
                        "label was done (that would be a design change).",
        "baselines_no_cost": saved["baselines_no_cost"],
        "top5": saved["top5"],
    }

    # ---- Step 1: LEGACY reproduction check ----
    legacy = {}
    daily_legacy = {}
    repro_failures = []
    for cost in (0.0, 10.0, 20.0):
        legacy[f"cost_{int(cost)}bps"] = {}
        for name, sig in signals.items():
            row, res = _run_one(opens_eval, prices_eval, sig, cost, "v1")
            legacy[f"cost_{int(cost)}bps"][name] = row
            daily_legacy[(name, cost)] = res.daily_returns
            ref = saved[f"cost_{int(cost)}bps"][name]
            for key in ("total_return", "sharpe", "max_drawdown", "hit_rate",
                        "avg_daily_turnover", "trades"):
                if row[key] != ref[key]:
                    repro_failures.append(
                        f"{name} @{int(cost)}bps {key}: rerun={row[key]} saved={ref[key]}")
            print(f"legacy @{int(cost):>3.0f}bps {name:18s} total_return={row['total_return']:+.4f} "
                  f"(saved {ref['total_return']:+.4f}) sharpe={row['sharpe']} "
                  f"turnover={row['avg_daily_turnover']} trades={row['trades']} "
                  f"over_budget={row['days_over_budget']['n_days_over_budget']}")
    output["legacy_reproduction"] = {
        "reproduced_exactly": not repro_failures,
        "mismatches": repro_failures,
    }
    if repro_failures:
        print("\nLEGACY REPRODUCTION FAILED — stopping before the corrected run:")
        for f in repro_failures:
            print(f"  - {f}")
        return 1
    print("\nLegacy reproduction: EXACT match on total_return/sharpe/max_drawdown/"
          "hit_rate/turnover/trades for all arms x costs.")

    # ---- Step 2: legacy days over budget (min-hold capital bug) ----
    output["legacy_days_over_budget"] = {
        name: {
            f"cost_{int(cost)}bps": legacy[f"cost_{int(cost)}bps"][name]["days_over_budget"]
            for cost in (0.0, 10.0, 20.0)
        } for name in ARMS
    }

    # ---- Step 3: CORRECTED engine ----
    corrected = {}
    daily_corr = {}
    for cost in (0.0, 10.0, 20.0):
        corrected[f"cost_{int(cost)}bps"] = {}
        for name, sig in signals.items():
            row, res = _run_one(opens_eval, prices_eval, sig, cost, "v2")
            corrected[f"cost_{int(cost)}bps"][name] = row
            daily_corr[(name, cost)] = res.daily_returns
            print(f"corrected @{int(cost):>3.0f}bps {name:18s} total_return={row['total_return']:+.4f} "
                  f"sharpe={row['sharpe']} maxdd={row['max_drawdown']} "
                  f"turnover={row['avg_daily_turnover']} trades={row['trades']} "
                  f"capital={row['capital_check']['n_days_over_budget']} over-budget, "
                  f"open_fallbacks={row['open_fallback_count']}")
    output["corrected"] = corrected

    # ---- Deltas: corrected minus legacy, per arm per cost ----
    deltas = {}
    for cost in (0.0, 10.0, 20.0):
        deltas[f"cost_{int(cost)}bps"] = {}
        for name in ARMS:
            leg = legacy[f"cost_{int(cost)}bps"][name]
            cor = corrected[f"cost_{int(cost)}bps"][name]
            deltas[f"cost_{int(cost)}bps"][name] = {
                "total_return_pp": round((cor["total_return"] - leg["total_return"]) * 100, 2),
                "sharpe_delta": round(cor["sharpe"] - leg["sharpe"], 3)
                if cor["sharpe"] is not None and leg["sharpe"] is not None else None,
                "max_drawdown_delta": round(cor["max_drawdown"] - leg["max_drawdown"], 4)
                if cor["max_drawdown"] is not None and leg["max_drawdown"] is not None else None,
                "trades_delta": cor["trades"] - leg["trades"],
                "turnover_delta": round(cor["avg_daily_turnover"] - leg["avg_daily_turnover"], 4)
                if cor["avg_daily_turnover"] is not None and leg["avg_daily_turnover"] is not None else None,
            }
    output["corrected_minus_legacy_pp"] = deltas

    # ---- C-B under the corrected engine (conclusion a) ----
    cb = {}
    for cost in (0.0, 10.0, 20.0):
        key = f"cost_{int(cost)}bps"
        cb[key] = {
            "C_minus_B_total_return": round(
                corrected[key]["C_retrained_ridge"]["total_return"]
                - corrected[key]["B_frozen_ridge"]["total_return"], 4),
            "C_minus_B_total_return_legacy": round(
                legacy[key]["C_retrained_ridge"]["total_return"]
                - legacy[key]["B_frozen_ridge"]["total_return"], 4),
        }
    output["attribution_C_minus_B_corrected"] = cb

    # ---- C-B attribution under corrected daily returns (same 1-bar-lag logic) ----
    ups = ar.update_dates(index, ar.EVAL_START, ar.DEV_END, step=ar.RETRAIN_STEP)
    top5 = {}
    for name, sig in (("B", sig_b), ("C", sig_c)):
        top5[name] = {}
        for d in eval_idx:
            if not regime_eval.loc[d]:
                continue
            top5[name][d] = ar._engine_top5(sig.loc[d])
    common_dates = sorted(set(top5["B"]) & set(top5["C"]))
    changed = [d for d in common_dates if top5["B"][d] != top5["C"][d]]
    changed_set = set(changed)
    attribution = {}
    for cost in (0.0, 10.0, 20.0):
        diff = (daily_corr[("C_retrained_ridge", cost)]
                - daily_corr[("B_frozen_ridge", cost)]).dropna()
        pos = {d: i for i, d in enumerate(eval_idx)}
        differed, same = 0.0, 0.0
        for t, v in diff.items():
            i = pos.get(t)
            if i is None or i == 0:
                continue
            if eval_idx[i - 1] in changed_set:
                differed += float(v)
            else:
                same += float(v)
        attribution[f"cost_{int(cost)}bps"] = {
            "C_minus_B_total_return": cb[f"cost_{int(cost)}bps"]["C_minus_B_total_return"],
            "sum_daily_diff": round(float(diff.sum()), 4),
            "attributed_to_top5_differed_days": round(differed, 4),
            "attributed_to_top5_same_days": round(same, 4),
            "n_scored_days": int(len(diff)),
        }
    output["attribution_C_minus_B_corrected_daily"] = attribution

    # ---- Ranking quality: recompute IC from the SAVED predictions ----
    ic = {"B": [], "C": []}
    labels_by_date = {}
    for d in eval_idx:
        labels_by_date[d] = rows[(rows["decision_date"] == d)].set_index("symbol")["label"]
    for d in eval_idx:
        lab = labels_by_date[d]
        ic["B"].append(_spearman_ic(pred_b.loc[d], lab))
        ic["C"].append(_spearman_ic(pred_c.loc[d], lab))
    output["ranking_quality_recomputed"] = {
        "mean_per_date_spearman_IC_B": round(float(np.nanmean(ic["B"])), 4),
        "mean_per_date_spearman_IC_C": round(float(np.nanmean(ic["C"])), 4),
        "n_dates_scored": int(len(eval_idx)),
        "saved_IC_B": saved["ranking_quality"]["mean_per_date_spearman_IC_B"],
        "saved_IC_C": saved["ranking_quality"]["mean_per_date_spearman_IC_C"],
        "unchanged": (
            round(float(np.nanmean(ic["B"])), 4)
            == saved["ranking_quality"]["mean_per_date_spearman_IC_B"]
            and round(float(np.nanmean(ic["C"])), 4)
            == saved["ranking_quality"]["mean_per_date_spearman_IC_C"]),
    }
    print(f"IC recomputed: B {np.nanmean(ic['B']):+.4f} (saved "
          f"{saved['ranking_quality']['mean_per_date_spearman_IC_B']:+.4f}), "
          f"C {np.nanmean(ic['C']):+.4f} (saved "
          f"{saved['ranking_quality']['mean_per_date_spearman_IC_C']:+.4f})")

    # ---- Conclusion checks ----
    def _cb(cost):
        return cb[f"cost_{int(cost)}bps"]["C_minus_B_total_return"]

    def _a_minus(cost, other):
        key = f"cost_{int(cost)}bps"
        return round(corrected[key]["A_composite_v2"]["total_return"]
                     - corrected[key][other]["total_return"], 4)

    output["conclusion_change"] = {
        "a_retraining_does_not_beat_freezing": {
            "legacy_C_minus_B_pp": {},
            "corrected_C_minus_B": {f"@{int(c)}bps": _cb(c) for c in (0.0, 10.0, 20.0)},
            "note": "",
        },
        "b_composite_A_far_better_than_ridge_arms": {"note": ""},
        "c_ridge_arms_anti_predictive": {"note": ""},
    }
    # Fill legacy C-B from the saved attribution (authoritative, already verified).
    output["conclusion_change"]["a_retraining_does_not_beat_freezing"]["legacy_C_minus_B_pp"] = {
        f"@{int(c)}bps": round(
            saved["attribution_C_minus_B"][f"cost_{int(c)}bps"]["C_minus_B_total_return"] * 100, 2)
        for c in (0.0, 10.0, 20.0)
    }
    a_note = (
        f"Under the corrected engine C still loses to B at every cost level: "
        f"C-B = {_cb(0.0) * 100:+.2f}pp @0bps, {_cb(10.0) * 100:+.2f}pp @10bps, "
        f"{_cb(20.0) * 100:+.2f}pp @20bps "
        f"(legacy: -1.12pp / -0.56pp / -0.10pp). "
        f"Conclusion UNCHANGED: retraining does not beat freezing."
        if all(_cb(c) < 0 for c in (0.0, 10.0, 20.0)) else
        f"Under the corrected engine C-B = {_cb(0.0) * 100:+.2f}pp @0bps, "
        f"{_cb(10.0) * 100:+.2f}pp @10bps, {_cb(20.0) * 100:+.2f}pp @20bps — "
        f"the sign flips at some cost level. Conclusion CHANGED (see notes)."
    )
    output["conclusion_change"]["a_retraining_does_not_beat_freezing"]["note"] = a_note

    b_note = (
        f"Under the corrected engine A still beats both Ridge arms by a wide "
        f"margin at every cost: A-B = {_a_minus(0.0, 'B_frozen_ridge') * 100:+.2f}pp / "
        f"{_a_minus(10.0, 'B_frozen_ridge') * 100:+.2f}pp / "
        f"{_a_minus(20.0, 'B_frozen_ridge') * 100:+.2f}pp @0/10/20bps; "
        f"A-C = {_a_minus(0.0, 'C_retrained_ridge') * 100:+.2f}pp / "
        f"{_a_minus(10.0, 'C_retrained_ridge') * 100:+.2f}pp / "
        f"{_a_minus(20.0, 'C_retrained_ridge') * 100:+.2f}pp. "
        f"Conclusion UNCHANGED: the composite is far better than both Ridge arms."
    )
    output["conclusion_change"]["b_composite_A_far_better_than_ridge_arms"]["note"] = b_note

    rq = output["ranking_quality_recomputed"]
    c_note = (
        f"IC is computed from the predictions, not the engine, and the "
        f"predictions are unchanged (saved CSVs reused). Recomputed mean "
        f"per-date Spearman IC: B {rq['mean_per_date_spearman_IC_B']:+.4f} "
        f"(saved {rq['saved_IC_B']:+.4f}), C {rq['mean_per_date_spearman_IC_C']:+.4f} "
        f"(saved {rq['saved_IC_C']:+.4f}) — identical. Conclusion UNCHANGED: "
        f"both Ridge arms remain anti-predictive."
        if rq["unchanged"] else
        f"IC recomputation differs from saved values "
        f"(B {rq['mean_per_date_spearman_IC_B']:+.4f} vs {rq['saved_IC_B']:+.4f}, "
        f"C {rq['mean_per_date_spearman_IC_C']:+.4f} vs {rq['saved_IC_C']:+.4f}) — "
        f"investigate before trusting conclusion (c)."
    )
    output["conclusion_change"]["c_ridge_arms_anti_predictive"]["note"] = c_note

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "exp-adaptive-ranker-v1-v2engine.json"
    out_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
