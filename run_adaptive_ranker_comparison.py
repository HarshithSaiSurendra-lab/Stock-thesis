#!/usr/bin/env python3
"""One preregistered chronological comparison for exp-adaptive-ranker-v1.

Runs AFTER the design doc + registry preregistration (which froze the
dates, features, model, schedule, scoring rule, and costs). Steps:
  1. Load inputs, build panels, build the learning dataset.
  2. Fit B (frozen Ridge on the initial rows). Fit C per update date
     (expanding window, only labels with label_end <= the update date).
  3. SAVE the dated predictions for B and C (with model version and
     latest training-label end date) BEFORE scoring either one.
  4. Score A, B, C on identical dates/candidates/rules via
     backtest.run_backtest at 0/10/20bps (per-leg).
  5. Report: coverage, A/B/C returns, top-five change frequency,
     whether the changes help after costs (attributed to differed vs
     same top-five days, 1-bar lag), concentration by retraining
     block / quarter, and ranking quality (mean per-date Spearman IC).

Writes:
  experiments/results/exp-adaptive-ranker-v1-predictions-b.csv
  experiments/results/exp-adaptive-ranker-v1-predictions-c.csv
  experiments/results/exp-adaptive-ranker-v1.json
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

import adaptive_ranker as ar
from backtest import BacktestConfig, compute_stats, run_backtest

REPO = Path(__file__).parent
RESULTS = REPO / "experiments" / "results"


def _spearman_ic(pred: pd.Series, label: pd.Series) -> float:
    """Per-day Spearman IC between predictions and realized label ranks,
    over symbols with both non-NaN. Spearman = Pearson on the ranks
    (computed manually — pandas' method='spearman' needs scipy, which
    is not installed). Returns NaN if too few symbols."""
    df = pd.DataFrame({"p": pred, "l": label}).dropna()
    if len(df) < 10:
        return np.nan
    return float(df["p"].rank().corr(df["l"].rank(), method="pearson"))


def main() -> int:
    raw = ar.load_raw()
    panels = ar.build_panels(raw["bars"], raw["cfg"], raw["filings"], raw["scores"])
    rows = ar.build_learning_dataset(panels)
    index = panels["index"]
    symbols = panels["symbols"]
    eval_start = pd.Timestamp(ar.EVAL_START)
    eval_end = pd.Timestamp(ar.DEV_END)
    eval_idx = index[(index >= eval_start) & (index <= eval_end)]
    ups = ar.update_dates(index, ar.EVAL_START, ar.DEV_END, step=ar.RETRAIN_STEP)
    print(f"evaluation: {eval_start.date()}..{eval_end.date()} ({len(eval_idx)} sessions)")
    print(f"update dates ({len(ups)}): {[str(d.date()) for d in ups]}")

    # ---- Fit B (frozen) and C (per-update retraining) ----
    train0 = ar.build_training_set(rows, ups[0])
    params_b = ar.ridge_fit(train0[ar.FEATURE_NAMES].to_numpy(dtype=float),
                            train0["label"].to_numpy(dtype=float), lam=ar.LAM)
    print(f"B initial fit: {len(train0):,} rows; latest label_end "
          f"{train0['label_end'].max().date()}")

    # C: one fit per update date; each fit predicts its block.
    pred_c = pd.DataFrame(np.nan, index=eval_idx, columns=symbols)
    c_versions = {}   # update date -> (n_train_rows, latest_label_end)
    for k, u in enumerate(ups):
        train_k = ar.build_training_set(rows, u)
        params_k = ar.ridge_fit(train_k[ar.FEATURE_NAMES].to_numpy(dtype=float),
                                train_k["label"].to_numpy(dtype=float), lam=ar.LAM)
        block_end = ups[k + 1] if k + 1 < len(ups) else eval_end + pd.Timedelta(days=1)
        block = eval_idx[(eval_idx >= u) & (eval_idx < block_end)]
        pred_c.loc[block] = ar.predict_panel(params_k, panels["feature_panels"], block)
        c_versions[str(u.date())] = {
            "n_train_rows": int(len(train_k)),
            "latest_label_end": str(train_k["label_end"].max().date()),
            "block_sessions": int(len(block)),
        }
        print(f"C update {u.date()}: {len(train_k):,} rows, "
              f"latest label_end {train_k['label_end'].max().date()}, "
              f"predicts {len(block)} sessions")

    pred_b = ar.predict_panel(params_b, panels["feature_panels"], eval_idx)

    # ---- SAVE predictions BEFORE scoring ----
    def _save_pred(pred: pd.DataFrame, version: str, train_rows: int,
                   latest_label_end: str, path: Path):
        recs = []
        for d in pred.index:
            for s in pred.columns:
                v = pred.at[d, s]
                if pd.isna(v):
                    continue
                recs.append({
                    "decision_date": str(d.date()),
                    "symbol": s,
                    "prediction": round(float(v), 6),
                    "model_version": version,
                    "latest_training_label_end": latest_label_end,
                    "train_rows": int(train_rows),
                })
        pd.DataFrame(recs).to_csv(path, index=False)
        print(f"saved {len(recs):,} predictions to {path}")

    _save_pred(pred_b, "B-frozen-initial", len(train0),
               str(train0["label_end"].max().date()),
               RESULTS / "exp-adaptive-ranker-v1-predictions-b.csv")
    # C predictions carry the per-block version.
    recs_c = []
    for k, u in enumerate(ups):
        block_end = ups[k + 1] if k + 1 < len(ups) else eval_end + pd.Timedelta(days=1)
        block = eval_idx[(eval_idx >= u) & (eval_idx < block_end)]
        info = c_versions[str(u.date())]
        for d in block:
            for s in symbols:
                v = pred_c.at[d, s]
                if pd.isna(v):
                    continue
                recs_c.append({
                    "decision_date": str(d.date()),
                    "symbol": s,
                    "prediction": round(float(v), 6),
                    "model_version": f"C-update-{k}-{u.date()}",
                    "latest_training_label_end": info["latest_label_end"],
                    "train_rows": info["n_train_rows"],
                })
    pd.DataFrame(recs_c).to_csv(
        RESULTS / "exp-adaptive-ranker-v1-predictions-c.csv", index=False)
    print(f"saved {len(recs_c):,} C predictions to "
          f"{RESULTS / 'exp-adaptive-ranker-v1-predictions-c.csv'}")

    # ---- Signal panels (identical dates/candidates/rules) ----
    prices_eval = panels["prices"].loc[eval_idx]
    regime_eval = panels["regime"].loc[eval_idx]
    sig_a = panels["v2"].loc[eval_idx].fillna(0.0)
    # B/C: predictions where eligible AND regime allowed, else 0.0.
    elig = pd.DataFrame(False, index=eval_idx, columns=symbols)
    for sym in symbols:
        ok = pd.Series(True, index=eval_idx)
        for name in ar.TECH_FEATURES:
            ok &= panels["features"][sym].loc[eval_idx, name].notna()
        elig[sym] = ok
    sig_b = ar.to_signal_panel(pred_b, regime_eval, elig)
    sig_c = ar.to_signal_panel(pred_c, regime_eval, elig)

    # ---- Score A/B/C at 0/10/20bps ----
    signals = {"A_composite_v2": sig_a, "B_frozen_ridge": sig_b, "C_retrained_ridge": sig_c}
    out = {}
    daily = {}
    for cost in (0.0, 10.0, 20.0):
        out[f"cost_{int(cost)}bps"] = {}
        for name, sig in signals.items():
            cfg = BacktestConfig(cost_bps=cost, long_only=True, max_positions=5,
                                 rebalance_every=1, min_hold_days=1)
            res = run_backtest(prices_eval, sig, cfg)
            ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
            out[f"cost_{int(cost)}bps"][name] = {
                "total_return": round(ending - 1.0, 4),
                "ending_equity_1000": round(1000.0 * ending, 2),
                **{k: res.stats.get(k) for k in
                   ("annual_return", "annual_vol", "sharpe", "sortino",
                    "max_drawdown", "hit_rate", "avg_daily_turnover", "n_days")},
                "trades": int(((res.weights.fillna(0.0) > 0)
                               & (res.weights.fillna(0.0).shift(1).fillna(0.0) <= 0)).sum().sum()),
            }
            daily[(name, cost)] = res.daily_returns
            print(f"cost {cost:>4.0f}bps {name:18s} total_return={ending - 1.0:+.4f} "
                  f"sharpe={res.stats.get('sharpe')} maxdd={res.stats.get('max_drawdown')} "
                  f"turnover={res.stats.get('avg_daily_turnover')} trades={out[f'cost_{int(cost)}bps'][name]['trades']}")

    # Baselines (no costs) over the same window.
    spy = panels["full_prices"]["SPY"].loc[eval_idx]
    spy_rets = spy.pct_change().fillna(0.0)
    ew_rets = prices_eval.pct_change().fillna(0.0).mean(axis=1)
    out["baselines_no_cost"] = {
        "spy_buy_and_hold": {"total_return": round(float(spy_rets.add(1).prod() - 1), 4)},
        "equal_weight_universe": {"total_return": round(float(ew_rets.add(1).prod() - 1), 4)},
    }

    # ---- Top-five change frequency (C vs B) ----
    top5 = {}
    for name, sig in (("B", sig_b), ("C", sig_c)):
        top5[name] = {}
        for d in eval_idx:
            if not regime_eval.loc[d]:
                continue
            top5[name][d] = ar._engine_top5(sig.loc[d])
    common_dates = sorted(set(top5["B"]) & set(top5["C"]))
    changed = [d for d in common_dates if top5["B"][d] != top5["C"][d]]
    n_changed_names = [len(top5["B"][d] ^ top5["C"][d]) for d in common_dates]
    out["top5"] = {
        "regime_allowed_eval_dates": int(len(common_dates)),
        "dates_where_C_top5_differs_from_B": int(len(changed)),
        "top5_change_frequency": round(len(changed) / max(len(common_dates), 1), 4),
        "mean_names_changed_when_different": round(
            float(np.mean([n for n, d in zip(n_changed_names, common_dates)
                           if d in set(changed)])) if changed else 0.0, 2),
        "mean_names_changed_all_dates": round(float(np.mean(n_changed_names)), 2) if n_changed_names else 0.0,
    }
    print(f"top5: C differs from B on {len(changed)}/{len(common_dates)} "
          f"regime-allowed dates ({len(changed)/max(len(common_dates),1):.1%})")

    # ---- Does the change help after costs? (attribution, 1-bar lag) ----
    # A top-five change at decision date d affects the return on day d+1
    # (the engine holds weights decided at d on the next session).
    # So attribute the C-B daily return difference on day t to the
    # top-five difference on the PREVIOUS trading day (t-1).
    attribution = {}
    for cost in (0.0, 10.0, 20.0):
        diff = (daily[("C_retrained_ridge", cost)] - daily[("B_frozen_ridge", cost)]).dropna()
        pos = {d: i for i, d in enumerate(eval_idx)}
        differed, same = 0.0, 0.0
        for t, v in diff.items():
            i = pos.get(t)
            if i is None or i == 0:
                continue
            d_prev = eval_idx[i - 1]
            if d_prev in set(changed):
                differed += float(v)
            else:
                same += float(v)
        # Headline: the compounded total-return difference from the engine.
        c_tot = out[f"cost_{int(cost)}bps"]["C_retrained_ridge"]["total_return"]
        b_tot = out[f"cost_{int(cost)}bps"]["B_frozen_ridge"]["total_return"]
        attribution[f"cost_{int(cost)}bps"] = {
            "C_minus_B_total_return": round(c_tot - b_tot, 4),
            "sum_daily_diff": round(float(diff.sum()), 4),
            "attributed_to_top5_differed_days": round(differed, 4),
            "attributed_to_top5_same_days": round(same, 4),
            "n_scored_days": int(len(diff)),
        }
        print(f"cost {cost:>4.0f}bps C-B total={c_tot - b_tot:+.4f} "
              f"(daily-diff sum {float(diff.sum()):+.4f}: differed days {differed:+.4f}, "
              f"same days {same:+.4f})")
    out["attribution_C_minus_B"] = attribution

    # ---- Concentration: C-B daily difference by retraining block / quarter ----
    conc = {}
    for cost in (10.0,):
        diff = (daily[("C_retrained_ridge", cost)] - daily[("B_frozen_ridge", cost)]).dropna()
        blocks = {}
        for k, u in enumerate(ups):
            block_end = ups[k + 1] if k + 1 < len(ups) else eval_end + pd.Timedelta(days=1)
            seg = diff[(diff.index >= u) & (diff.index < block_end)]
            blocks[str(u.date())] = round(float(seg.sum()), 4)
        quarters = {}
        for q, seg in diff.groupby(pd.Grouper(freq="QE")):
            quarters[str(q.date())] = round(float(seg.sum()), 4)
        conc[f"cost_{int(cost)}bps"] = {"by_retraining_block": blocks, "by_quarter": quarters}
        top_block = max(blocks, key=lambda k: abs(blocks[k]))
        total = sum(blocks.values())
        print(f"concentration @10bps: total C-B daily-diff sum {total:+.4f}; "
              f"largest block {top_block} ({blocks[top_block]:+.4f}, "
              f"{abs(blocks[top_block])/max(abs(total),1e-9):.0%} of |total|)")
    out["concentration"] = conc

    # ---- Ranking quality: mean per-date Spearman IC (B and C) ----
    ic = {"B": [], "C": []}
    labels_by_date = {}
    for d in eval_idx:
        labels_by_date[d] = rows[(rows["decision_date"] == d)].set_index("symbol")["label"]
    for d in eval_idx:
        lab = labels_by_date[d]
        ic["B"].append(_spearman_ic(pred_b.loc[d], lab))
        ic["C"].append(_spearman_ic(pred_c.loc[d], lab))
    out["ranking_quality"] = {
        "mean_per_date_spearman_IC_B": round(float(np.nanmean(ic["B"])), 4),
        "mean_per_date_spearman_IC_C": round(float(np.nanmean(ic["C"])), 4),
        "n_dates_scored": int(len(eval_idx)),
    }
    print(f"IC: B {np.nanmean(ic['B']):+.4f}, C {np.nanmean(ic['C']):+.4f} "
          f"(mean per-date Spearman, {len(eval_idx)} dates)")

    # ---- Coverage + versions ----
    out["meta"] = {
        "experiment_id": "exp-adaptive-ranker-v1",
        "status": "EXPLORATORY — chronological replay inside the development period",
        "evaluation_window": [str(eval_start.date()), str(eval_end.date())],
        "evaluation_sessions": int(len(eval_idx)),
        "distinct_issuers": int(len(symbols)),
        "usable_dates_dev_period": 658,
        "excluded_dates_dev_period": 0,
        "initial_training_rows": int(len(train0)),
        "initial_training_decision_range": [
            str(train0["decision_date"].min().date()),
            str(train0["decision_date"].max().date())],
        "update_dates": [str(d.date()) for d in ups],
        "retraining_cycles_adding_new_labels": int(len(ups) - 1),
        "rows_added_per_retraining": 2660,
        "final_training_rows": int(c_versions[str(ups[-1].date())]["n_train_rows"]),
        "c_versions": c_versions,
        "model": "Ridge lam=10.0 (same as H5), 8 features, expanding window",
        "portfolio": "max_positions=5, rebalance_every=1, min_hold_days=1, long-only, $1,000",
        "cost_convention": "per-leg (cost_bps charged on every weight change; @10bps embeds ~20bps per round trip)",
        "reserved_windows_untouched": [
            "frozen holdout Aug 18-Nov 13, 2026",
            "fresh window Nov 16-Dec 31, 2026 (January gate)",
            "Feb 1-Mar 31, 2027 challenger window"],
    }
    out_path = RESULTS / "exp-adaptive-ranker-v1.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
