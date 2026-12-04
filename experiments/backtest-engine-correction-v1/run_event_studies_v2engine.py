"""Event studies rerun under the CORRECTED engine (v2) — portfolio component only.

Studies: exp-filing-delta-v1 and exp-filing-delta-10k-only-v1.
Both call the legacy engine via r2_panels.cohort_daily_returns (H=5
cohorts, rebalance_every=1, min_hold_days=10, max_positions=60,
costs 0/10/20bps) on the TRAIN window only. Their PRIMARY verdicts are
IC-based (computed directly from forward returns, never from the
engine), so the ICs are recomputed here only as a confirmation that
they are engine-independent.

exp-form4-insider-exit-v1 and exp-sma50-timing-v1 do NOT call
run_backtest at all (they use sma_timing.simulate / form4_exit.
simulate_form4, own open-fill cash-constrained simulators), so they
are NOT rerun here — they are recorded as UNAFFECTED in the output
JSON from the trace evidence.

TRAIN ONLY. The frozen holdout (Aug 18-Nov 13, 2026), the fresh window
(Nov 16-Dec 31, 2026) and the Feb-Mar 2027 challenger window are NOT
run. The original results files are NOT overwritten; this writes
event-studies-v2engine.json in this directory.

Method per filing-delta study:
  1. Rebuild the panels exactly as the original driver did, but from
     the SAVED delta-table JSON (the driver wrote it; deterministic
     text arithmetic, no recompute) via filing_delta.carry_forward_delta
     + tilted_score_panel + r2.v2_selection.
  2. LEGACY reproduction: r2.cohort_daily_returns for both arms x
     costs; must match the saved JSON (atol 1e-9 on returns, exact on
     trades). If it does not reproduce, STOP for that study.
  3. Legacy days-over-budget: per-cohort held-weight row-sum > 1.0,
     measured with a mirror cohort loop (verified to reproduce
     cohort_daily_returns to 1e-12 before use).
  4. CORRECTED: the same mirror cohort loop with
     backtest_v2.run_backtest_v2 (opens from the cached bars, aligned
     to the closes/signal index and columns).
  5. Sensitivities that also call the engine (leave-one-out at 10bps,
     delayed entry 1d at 0/10/20bps) are reproduced under legacy and
     rerun under v2 as well — they are part of the portfolio component
     and feed the decision rules.
  6. IC confirmation: daily ICs recomputed from the rebuilt panels
     and forward returns (rd.daily_ics); must match the saved IC
     change, confirming the primary verdict does not touch the engine.

Usage: .venv/bin/python experiments/backtest-engine-correction-v1/run_event_studies_v2engine.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import filing_delta as fd  # noqa: E402
import r2_panels as r2  # noqa: E402
import run_filing_delta as rd  # noqa: E402
from analyze_sprint_patterns import fwd_returns  # noqa: E402
from backtest import BacktestConfig, run_backtest  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402

OUT_DIR = REPO / "experiments" / "backtest-engine-correction-v1"
RESULTS_DIR = REPO / "experiments" / "results"

HORIZON = 5
MIN_HOLD_DAYS = 10
MAX_POSITIONS = 60
COSTS = (0, 10, 20)
IC_HORIZON = 20
TILT = 0.25
NW_LAG = 19


def max_drawdown(returns: pd.Series) -> float:
    eq = (1 + returns).cumprod()
    return float((eq / eq.cummax() - 1).min()) if len(eq) else 0.0


def _trade_count(weights: pd.DataFrame) -> int:
    held = weights.fillna(0.0)
    entries = (held > 0) & (held.shift(1).fillna(0.0) <= 0)
    return int(entries.sum().sum())


def cohort_run(opens, closes, selection, horizon, cost, engine):
    """Mirror of r2.cohort_daily_returns / rd.cohort_run_with_weights.

    engine='legacy' calls run_backtest (closes only); engine='v2' calls
    run_backtest_v2 (opens + closes). Returns blended daily returns,
    mean turnover, trade count, blended weights, and per-cohort
    days-over-budget (held row-sum > 1.0) with max row-sum.
    """
    n = len(closes)
    cohort_rets, turnovers, trades = [], [], 0
    weight_sum = pd.DataFrame(0.0, index=closes.index, columns=closes.columns)
    per_cohort = []
    for o in range(horizon):
        grid_idx = [i for i in range(n) if i % horizon == o]
        keep = pd.Series(False, index=selection.index)
        keep.iloc[grid_idx] = True
        cohort_panel = selection.copy().where(keep, np.nan).ffill().fillna(0.0)
        cfg = BacktestConfig(cost_bps=float(cost), long_only=True,
                             max_positions=MAX_POSITIONS, rebalance_every=1,
                             min_hold_days=MIN_HOLD_DAYS)
        if engine == "legacy":
            res = run_backtest(closes, cohort_panel, cfg)
        else:
            res = run_backtest_v2(opens, closes, cohort_panel, cfg)
        cohort_rets.append(res.daily_returns)
        turnovers.append(float(res.stats.get("avg_daily_turnover") or 0.0))
        w = res.weights.fillna(0.0)
        row_sum = w.sum(axis=1)
        per_cohort.append({
            "cohort": o,
            "n_days_over_budget": int((row_sum > 1.0 + 1e-9).sum()),
            "max_row_sum": round(float(row_sum.max()), 4) if len(row_sum) else None,
            "open_fallback_count": res.stats.get("open_fallback_count"),
            "capital_check": res.stats.get("capital_check"),
        })
        weight_sum = weight_sum.add(w, fill_value=0.0)
        trades += _trade_count(w)
    blended = pd.concat(cohort_rets, axis=1).mean(axis=1)
    blended_w = weight_sum / horizon
    brow = blended_w.sum(axis=1)
    return {
        "daily_returns": blended,
        "turnover": float(np.mean(turnovers)) if turnovers else None,
        "trades": trades,
        "weights": blended_w,
        "per_cohort_over_budget": per_cohort,
        "total_days_over_budget": sum(c["n_days_over_budget"] for c in per_cohort),
        "max_row_sum_any_cohort": max(c["max_row_sum"] for c in per_cohort),
        "blended_max_row_sum": round(float(brow.max()), 4) if len(brow) else None,
    }


def arm_stats(run):
    stats = r2._series_stats(run["daily_returns"])
    return {
        "total_return": stats["total_return"],
        "sharpe": stats["sharpe"],
        "wf_median_sharpe": stats["wf_median_sharpe"],
        "wf_positive_folds": stats["wf_positive_folds"],
        "avg_daily_turnover": run["turnover"],
        "trades": run["trades"],
        "max_drawdown": max_drawdown(run["daily_returns"]),
    }


def run_study(study_id, delta_table_file, saved, opens, prices_train, score,
              train_days, days, prices_full):
    """Reproduce legacy + rerun corrected for one filing-delta study."""
    print(f"\n===== {study_id} =====", flush=True)
    out = {"experiment_id": study_id, "uses_engine": True}

    # --- rebuild panels from the saved delta table --------------------
    table = pd.read_json(RESULTS_DIR / delta_table_file)
    table["filing_date"] = pd.to_datetime(table["filing_date"])
    delta_panel = fd.carry_forward_delta(table, train_days, list(score.columns))
    score_adj = fd.tilted_score_panel(score, delta_panel, tilt=TILT)
    base_sel = r2.v2_selection(score)
    exp_sel = r2.v2_selection(score_adj)
    sel_diff = int((base_sel != exp_sel).any(axis=1).sum())
    out["panel_rebuild"] = {
        "delta_table_file": delta_table_file,
        "selection_differs_days": sel_diff,
        "saved_selection_differs_days": saved["coverage"]["selection_differs_days"],
        "selection_differs_matches_saved": sel_diff == saved["coverage"]["selection_differs_days"],
    }
    print(f"selection differs on {sel_diff} days "
          f"(saved {saved['coverage']['selection_differs_days']})", flush=True)

    # --- IC confirmation (engine-independent) --------------------------
    fwd20 = fwd_returns(prices_full, IC_HORIZON)
    fwd20_rel = rd.sector_relative_fwd(fwd20)
    last_train_pos = int(days.get_indexer([train_days[-1]])[0])
    usable = pd.Series(True, index=days)
    usable.iloc[last_train_pos - IC_HORIZON:] = False
    fwd20_rel = fwd20_rel.where(usable, np.nan)
    fwd_train = fwd20_rel.loc[train_days]
    ic_repro = {}
    for label, panel in (("haiku", score), ("score_adj", score_adj)):
        s = rd.daily_ics(panel, fwd_train)
        ic_repro[label] = float(s.mean()) if len(s) else None
    ic_change = ic_repro["score_adj"] - ic_repro["haiku"]
    saved_change = saved["ic"]["change_score_adj_minus_haiku"]
    out["ic_confirmation"] = {
        "method": "rd.daily_ics on rebuilt panels vs 20d sector-relative "
                  "forward returns (analyze_sprint_patterns.fwd_returns); "
                  "no engine call",
        "haiku_mean_ic": ic_repro["haiku"],
        "score_adj_mean_ic": ic_repro["score_adj"],
        "ic_change_recomputed": ic_change,
        "ic_change_saved": saved_change,
        "matches_saved": abs(ic_change - saved_change) < 1e-9,
        "primary_verdict_uses_engine": False,
    }
    print(f"IC change recomputed {ic_change:.6f} (saved {saved_change:.6f})", flush=True)

    # --- legacy reproduction + corrected rerun, main arms --------------
    legacy_ok = True
    repro_detail = {}
    corrected = {}
    over_budget = {}
    for name, sel in (("baseline", base_sel), ("experiment", exp_sel)):
        corrected[name] = {}
        over_budget[name] = {}
        for cost in COSTS:
            # Legacy via the registered function (the exact original path).
            ref_blended, ref_turn, ref_trades = r2.cohort_daily_returns(
                prices_train, sel, HORIZON, cost,
                min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
            ref_stats = r2._series_stats(ref_blended)
            ref = {"total_return": ref_stats["total_return"],
                   "sharpe": ref_stats["sharpe"],
                   "avg_daily_turnover": ref_turn, "trades": ref_trades,
                   "max_drawdown": max_drawdown(ref_blended)}
            saved_arm = saved["portfolio"][name][f"cost_{cost}bps"]
            diffs = {k: abs(ref[k] - saved_arm[k])
                     for k in ("total_return", "sharpe",
                               "avg_daily_turnover", "max_drawdown")}
            trades_ok = ref_trades == saved_arm["trades"]
            ok = all(v < 1e-9 for v in diffs.values()) and trades_ok
            legacy_ok &= ok
            repro_detail[f"{name}_cost_{cost}bps"] = {
                "max_abs_diff_vs_saved": max(diffs.values()),
                "trades_match": trades_ok, "reproduces": bool(ok)}
            # Mirror loop must agree with the registered function first.
            mirror = cohort_run(opens, prices_train, sel, HORIZON, cost, "legacy")
            assert np.allclose(mirror["daily_returns"].reindex(ref_blended.index).fillna(0.0),
                               ref_blended.fillna(0.0), atol=1e-12), \
                f"mirror loop mismatch ({name}, {cost}bps)"
            over_budget[name][f"cost_{cost}bps"] = {
                "total_days_over_budget": mirror["total_days_over_budget"],
                "max_row_sum_any_cohort": mirror["max_row_sum_any_cohort"],
                "blended_max_row_sum": mirror["blended_max_row_sum"],
                "per_cohort": mirror["per_cohort_over_budget"],
            }
            # Corrected engine on the identical setup.
            cor = cohort_run(opens, prices_train, sel, HORIZON, cost, "v2")
            cs = arm_stats(cor)
            cs["days_over_budget_corrected"] = cor["total_days_over_budget"]
            cs["max_row_sum_any_cohort_corrected"] = cor["max_row_sum_any_cohort"]
            cs["open_fallback_count_total"] = sum(
                (c.get("open_fallback_count") or 0)
                for c in cor["per_cohort_over_budget"])
            cs["capital_check_all_pass"] = all(
                (c.get("capital_check") or {}).get("n_days_over_budget", 0) == 0
                for c in cor["per_cohort_over_budget"])
            corrected[name][f"cost_{cost}bps"] = cs
            print(f"  {name} @{cost}bps legacy TR "
                  f"{ref['total_return']*100:+.2f}% (saved "
                  f"{saved_arm['total_return']*100:+.2f}%) | corrected "
                  f"{cs['total_return']*100:+.2f}% | over-budget days "
                  f"(legacy) {mirror['total_days_over_budget']}", flush=True)
    out["legacy_reproduction"] = {"all_match": bool(legacy_ok), "detail": repro_detail}
    out["legacy_days_over_budget"] = over_budget
    out["portfolio_corrected"] = corrected
    out["portfolio_legacy"] = {
        name: {f"cost_{c}bps": saved["portfolio"][name][f"cost_{c}bps"]
               for c in COSTS} for name in ("baseline", "experiment")}
    diff_legacy = {f"cost_{c}bps": saved["portfolio"]["net_return_diff_pp"][f"cost_{c}bps"]
                   for c in COSTS}
    diff_corrected = {
        f"cost_{c}bps": round(
            (corrected["experiment"][f"cost_{c}bps"]["total_return"]
             - corrected["baseline"][f"cost_{c}bps"]["total_return"]) * 100, 4)
        for c in COSTS}
    out["net_return_diff_pp"] = {"legacy": diff_legacy, "corrected": diff_corrected}
    print(f"  net diff pp legacy {diff_legacy} corrected {diff_corrected}", flush=True)
    if not legacy_ok:
        print("  STOP: legacy did NOT reproduce — corrected numbers not "
              "comparable for this study.", flush=True)
        out["status"] = "STOPPED: legacy reproduction failed"
        return out

    # --- sensitivities (engine calls in the originals) -----------------
    loo_saved = saved["sensitivity_leave_one_out"]
    top_issuer = loo_saved["removed_issuer"]
    sens = {}
    for arm_name, sel in (("baseline", base_sel), ("experiment", exp_sel)):
        sel_loo = sel.copy()
        sel_loo[top_issuer] = 0.0
        leg_tr = None
        blended, turn, trades = r2.cohort_daily_returns(
            prices_train, sel_loo, HORIZON, 10,
            min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
        leg_tr = r2._series_stats(blended)["total_return"]
        cor = cohort_run(opens, prices_train, sel_loo, HORIZON, 10, "v2")
        cor_tr = arm_stats(cor)["total_return"]
        sens[arm_name] = {"legacy_net10": leg_tr, "corrected_net10": cor_tr}
    sens["removed_issuer"] = top_issuer
    sens["net10_diff_pp"] = {
        "legacy": round((sens["experiment"]["legacy_net10"]
                         - sens["baseline"]["legacy_net10"]) * 100, 4),
        "corrected": round((sens["experiment"]["corrected_net10"]
                            - sens["baseline"]["corrected_net10"]) * 100, 4),
        "saved_legacy": loo_saved["net10_diff_pp"],
    }
    sens["legacy_reproduces_saved"] = abs(
        sens["net10_diff_pp"]["legacy"] - loo_saved["net10_diff_pp"]) < 1e-6
    # Delayed entry: experiment selection shifted 1 session.
    exp_sel_delayed = exp_sel.shift(1).fillna(0.0)
    delay = {}
    for cost in COSTS:
        blended, turn, trades = r2.cohort_daily_returns(
            prices_train, exp_sel_delayed, HORIZON, cost,
            min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
        leg_tr = r2._series_stats(blended)["total_return"]
        cor = cohort_run(opens, prices_train, exp_sel_delayed, HORIZON, cost, "v2")
        cor_tr = arm_stats(cor)["total_return"]
        delay[f"cost_{cost}bps"] = {
            "legacy_total_return": leg_tr,
            "corrected_total_return": cor_tr,
            "saved_legacy_total_return":
                saved["sensitivity_delay_entry_1d"][f"cost_{cost}bps"]["total_return"],
            "legacy_reproduces_saved":
                abs(leg_tr - saved["sensitivity_delay_entry_1d"][f"cost_{cost}bps"]["total_return"]) < 1e-9,
        }
    sens["delay_entry_1d"] = delay
    out["sensitivities_v2engine"] = sens
    print(f"  LOO ({top_issuer}) net10 diff pp legacy "
          f"{sens['net10_diff_pp']['legacy']:+.2f} (saved "
          f"{loo_saved['net10_diff_pp']:+.2f}) corrected "
          f"{sens['net10_diff_pp']['corrected']:+.2f}", flush=True)
    print(f"  delayed-entry net10 legacy "
          f"{delay['cost_10bps']['legacy_total_return']*100:+.2f}% corrected "
          f"{delay['cost_10bps']['corrected_total_return']*100:+.2f}%", flush=True)
    out["status"] = "complete"
    return out


def main() -> int:
    print("loading r2 data (cached bars + scores) ...", flush=True)
    d = r2.load_r2_data()
    train_days = d["train_days"]
    days = d["days"]
    prices_full = d["prices"]
    prices_train = prices_full.loc[train_days]
    score = d["score"].loc[train_days]
    print(f"train days {train_days[0].date()}..{train_days[-1].date()} "
          f"({len(train_days)}); prices {prices_train.shape}", flush=True)

    # Opens panel from the same cached bars as the closes.
    opens_full = pd.DataFrame(
        {symbol: frame["open"] for symbol, frame in d["data"].bars.items()}
    ).sort_index()
    opens = opens_full.reindex(index=prices_train.index,
                               columns=prices_train.columns)
    # Consistency: closes must equal the bars' closes on the same frame.
    closes_check = pd.DataFrame(
        {symbol: frame["close"] for symbol, frame in d["data"].bars.items()}
    ).sort_index().reindex(index=prices_train.index, columns=prices_train.columns)
    assert prices_train.shape == closes_check.shape
    mismatch = (prices_train.fillna(-999) != closes_check.fillna(-999))
    print(f"opens panel {opens.shape}; closes-vs-bars mismatches: "
          f"{int(mismatch.sum().sum())}; opens NaN: "
          f"{int(opens.isna().sum().sum())} (closes NaN: "
          f"{int(prices_train.isna().sum().sum())})", flush=True)
    assert int(mismatch.sum().sum()) == 0, "closes differ from cached bars"
    assert int(opens.isna().sum().sum()) == int(prices_train.isna().sum().sum()), \
        "opens/closes NaN patterns differ"

    studies = {}
    for study_id, delta_file in (
        ("exp-filing-delta-v1", "exp-filing-delta-v1-delta-table.json"),
        ("exp-filing-delta-10k-only-v1", "exp-filing-delta-10k-only-v1-delta-table.json"),
    ):
        saved = json.loads((RESULTS_DIR / f"{study_id}.json").read_text())
        studies[study_id] = run_study(
            study_id, delta_file, saved, opens, prices_train, score,
            train_days, days, prices_full)

    output = {
        "experiment_id": "event-studies-v2engine",
        "run_date": "2026-12-04",
        "note": "TRAIN ONLY, corrected engine (v2), portfolio component "
                "only. The frozen holdout, fresh window and Feb-Mar 2027 "
                "challenger window are NOT run. Original results files are "
                "NOT overwritten. Event studies are reported separately "
                "from portfolio-design results; they are not merged.",
        "window": {"train_start": str(train_days[0].date()),
                   "train_end": str(train_days[-1].date()),
                   "n_train_days": int(len(train_days))},
        "engine_settings": {
            "cohort_horizon": HORIZON, "rebalance_every": 1,
            "min_hold_days": MIN_HOLD_DAYS, "max_positions": MAX_POSITIONS,
            "costs_bps": list(COSTS), "tilt": TILT, "ic_horizon": IC_HORIZON,
        },
        "studies": studies,
        "unaffected": {
            "exp-form4-insider-exit-v1": {
                "uses_engine": False,
                "evidence": "scripts/run_form4_exit.py calls sma.simulate "
                            "(baseline) and form4_exit.simulate_form4 "
                            "(variant); neither file calls run_backtest "
                            "(grep: no run_backtest in sma_timing.py, "
                            "form4_exit.py or run_form4_exit.py). Both "
                            "simulators are own open-fill, cash-constrained "
                            "position replays: entries execute at the open "
                            "and _enter() sizes to available cash, so both "
                            "corrected-engine behaviours (next-open entry, "
                            "capital limit) are already embodied. The "
                            "primary verdict (DROP) rests on the trigger IC "
                            "(-0.0423, NW t -0.57), computed by "
                            "form4_exit.trigger_daily_ics from 20d "
                            "sector-relative forward returns — no engine "
                            "call. Portfolio figures (+3.25pp @10bps) come "
                            "from the same simulators. NOT rerun.",
                "verdict": "DROP (unchanged — nothing to rerun)",
                "verdict_changes": False,
            },
            "exp-sma50-timing-v1": {
                "uses_engine": False,
                "evidence": "sma_timing.run_experiment calls "
                            "sma.simulate (baseline + exit_timing variants); "
                            "no run_backtest call anywhere in sma_timing.py "
                            "(it imports only signal_to_weights, "
                            "_lag_weights, _enforce_min_hold from backtest "
                            "— the weight-trajectory helpers, used by "
                            "engine_weights() to build the held trajectory "
                            "that simulate() then replays with open fills "
                            "and cash-constrained sizing). The entry-timing "
                            "and capital-limit bugs live in run_backtest's "
                            "return computation, not in those helpers, and "
                            "simulate() already enters at the open and caps "
                            "entries at available cash. The verdict "
                            "(NEITHER: net timing effect +1.71pp but net "
                            "price effect -$5.12 on the $1,000 book and the "
                            "exposure-matched SPY benchmark beats both arms) "
                            "is a comparison of two simulate() runs. NOT "
                            "rerun.",
                "verdict": "NEITHER (unchanged — nothing to rerun)",
                "verdict_changes": False,
            },
        },
        "fundamentals_challenger": {
            "experiment_id": "exp-ml-ranker-fundamentals-v1",
            "status": "design doc only — NOT yet run; no results to rerun",
            "evidence": "experiments/exp-ml-ranker-fundamentals-v1-design.md "
                        "exists; no exp-ml-ranker-fundamentals-v1.json in "
                        "experiments/results/. Evaluation window Feb 1–Mar "
                        "31, 2027 (reserved, not run here). Design: "
                        "challenger vs frozen ranker on the same window, "
                        "same execution, same costs (0/10/20bps, per-leg). "
                        "When it is run, the portfolio comparison must use "
                        "the CORRECTED engine (run_backtest_v2), not the "
                        "legacy engine, so the after-costs comparison is "
                        "not distorted by the entry-timing and min-hold "
                        "capital bugs.",
            "verdict_changes": None,
        },
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "event-studies-v2engine.json"
    out_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
