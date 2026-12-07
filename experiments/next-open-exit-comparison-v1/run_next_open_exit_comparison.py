"""Next-open exit comparison v1: v2 (prior-close) vs v3 (next-open) on identical saved trades/inputs.

Development-only, TRAIN window only (2024-01-02..2026-08-17, 658 days).
The frozen holdout (Aug 18-Nov 13, 2026), the fresh window
(Nov 16-Dec 31, 2026), and the Feb-Mar 2027 challenger window are NOT
read, rerun, or retuned. This is a COMPARISON, not an adoption: it does
NOT change the January runbook, gate reader, or base registration, and
it does NOT adopt v3 for January. The engine-adoption decision is HELD.

The user authorized this Dec 6, 2026 ~19:52 EST, with the decisions:
H7 stays in its existing January candidate slot; H3 stays unpromoted;
Ridge stays closed; January engine adoption stays HELD.

Method (identical saved trades and inputs):
  - The Check 2 adjusted-feature signal panels are regenerated
    DETERMINISTICALLY via the Check 2 driver's own helpers
    (run_h7_adjusted_rebuild._load_adjusted_bars / _mixed_bars /
    _norm_index) and the same panel builders (r2.c1c_panel,
    r2.v3_selection, _feature_panels, build_signal_variants), on the
    same adjusted bars (Alpaca Adjustment.ALL). The H7 and anchor
    signals are the SAME selections that produced the Dec 6
    adjusted-feature figures (H7 +139.37% @10bps, anchor +63.54%
    @10bps).
  - Three legs on the IDENTICAL inputs (same opens/closes/signal,
    same config rebal 5 / min-hold 10, same costs):
      (i)   v2 (prior-close, fee bug) — the baseline;
      (ii)  v3(prior_close) (prior-close, fee fixed) — isolates the
            FEE effect: (ii) - (i);
      (iii) v3(next_open) (next-open, fee fixed) — the full change.
            The EXIT effect is (iii) - (ii); the TOTAL change is
            (iii) - (i); fee + exit = total (verified).
  - The trades (weights, trade count) must be IDENTICAL between the
    v2 and v3 runs — verified and reported (max abs weight
    difference, trade counts). The only change is the exit accounting
    + the fee fix, neither of which changes the weights.
  - H7/anchor use min_hold_days=10, so _enforce_min_hold already
    fills the NaN first held weight in v2 and the first entry's cost
    IS charged there — the fee effect for H7/anchor is therefore
    expected to be ~0; it is VERIFIED empirically and reported with
    the reason, not assumed.
  - The fee fix is ALSO quantified on construction (a) v2 (the v2
    design under the January-base execution rebal 1 / min-hold 1 /
    max-pos 5, development window only, raw prices as in the Dec 4
    driver) — to show where the fee fix actually bites.

Reproduction gates (the driver STOPS with exit 1 if any fails):
  1. v2 on adjusted opens/closes + adjusted-feature signals
     reproduces the Check 2 figures EXACTLY (H7 +160.25/+139.37/
     +120.15% @0/10/20bps, 210 trades, WF 4/4; anchor +81.33/+63.54/
     +47.49%, 603 trades, WF 4/4).
  2. v2 on raw opens/closes + raw signals reproduces the Dec 4
     corrected figures (H7 +78.74/+65.37/+52.99%, 198 trades;
     anchor +75.16/+57.93/+42.38%, 444 trades).
  3. v2 on adjusted opens/closes + RAW signals (saved weights)
     reproduces the Dec 6 replay (H7 +95.96%, anchor +66.29% @10bps).
  4. v2 on raw opens/closes + v2 signal under construction (a)
     execution reproduces the Dec 4 corrected figures (v2 design
     +13.63/-29.87/-56.74% @0/10/20bps, 1202 trades).

Usage: .venv/bin/python experiments/next-open-exit-comparison-v1/run_next_open_exit_comparison.py
"""
from __future__ import annotations

import json
import sys
from datetime import date as _date
from datetime import timedelta as _timedelta
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "h7-adjusted-rebuild-v1"))

from backtest import BacktestConfig, walk_forward_splits  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402
from backtest_v3 import run_backtest_v3  # noqa: E402
from config import TradingConfig  # noqa: E402
from research_runner import (  # noqa: E402
    _feature_panels,
    _trade_count,
    build_signal_variants,
    build_v2_signal,
    slice_research_window,
)
from run_real_backtest import _load_cached_bars  # noqa: E402
import r2_panels as r2  # noqa: E402
import run_h7_adjusted_rebuild as h7drv  # noqa: E402  (Check 2 driver helpers)

OUT_DIR = REPO / "experiments" / "next-open-exit-comparison-v1"
REPLAY_PATH = (
    REPO / "experiments" / "backtest-engine-correction-v2-ownership"
    / "ownership-replay-v1.json"
)
H7_JSON_PATH = REPO / "experiments" / "h7-adjusted-rebuild-v1" / "h7-adjusted-rebuild-v1.json"

COSTS = (0.0, 10.0, 20.0)

# Check 2 adjusted-feature figures to reproduce before any v3 figure is used.
EXPECTED = {
    "h7-c1c-reversion-rsi": {
        "adjusted_feature": {0.0: 1.6025, 10.0: 1.3937, 20.0: 1.2015},
        "v2_raw": {0.0: 0.7874, 10.0: 0.6537, 20.0: 0.5299},
        "v2_adj_saved_weights": {10.0: 0.9596},
        "trades_adjusted_feature": 210,
        "trades_v2_raw": 198,
        "wf_adjusted_feature": 4,
    },
    "anchor-v3": {
        "adjusted_feature": {0.0: 0.8133, 10.0: 0.6354, 20.0: 0.4749},
        "v2_raw": {0.0: 0.7516, 10.0: 0.5793, 20.0: 0.4238},
        "v2_adj_saved_weights": {10.0: 0.6629},
        "trades_adjusted_feature": 603,
        "trades_v2_raw": 444,
        "wf_adjusted_feature": 4,
    },
}

# Dec 4 corrected construction (a) figures (v2 design, raw prices).
EXPECTED_CONSTRUCTION_A_V2 = {0.0: 0.1363, 10.0: -0.2987, 20.0: -0.5674}
EXPECTED_CONSTRUCTION_A_V2_TRADES = 1202


def _wf(opens, closes, signal, cfg, engine, exit_valuation=None) -> dict:
    """Walk-forward folds, mirroring the Check 2 driver's _wf_v2
    (n_splits=4, skip folds with < 80 test days). `engine` is
    run_backtest_v2 or run_backtest_v3; exit_valuation is passed
    only to v3. Returns the median sharpe, the positive-fold count,
    and the PER-FOLD detail (fold index, test window, sharpe, total
    return) so H7 can be compared with the anchor fold by fold."""
    fold_sharpes = []
    fold_detail = []
    for i, (_, test_idx) in enumerate(walk_forward_splits(closes.index, n_splits=4)):
        if len(test_idx) < 80:
            continue
        if engine is run_backtest_v3:
            fold_result = engine(
                opens.loc[test_idx], closes.loc[test_idx], signal.loc[test_idx],
                cfg, exit_valuation=exit_valuation,
            )
        else:
            fold_result = engine(
                opens.loc[test_idx], closes.loc[test_idx], signal.loc[test_idx], cfg
            )
        if "sharpe" in fold_result.stats:
            fold_sharpes.append(fold_result.stats["sharpe"])
            fold_detail.append({
                "fold": i,
                "test_start": str(test_idx.min().date()),
                "test_end": str(test_idx.max().date()),
                "test_days": len(test_idx),
                "sharpe": round(float(fold_result.stats["sharpe"]), 3),
                "total_return": round(float(fold_result.equity_curve.iloc[-1]) - 1.0, 4),
            })
    return {
        "wf_median_sharpe": round(float(np.median(fold_sharpes)), 3) if fold_sharpes else None,
        "wf_positive_folds": int(sum(s > 0 for s in fold_sharpes)),
        "wf_folds": len(fold_sharpes),
        "wf_fold_detail": fold_detail,
    }


def _run_leg(opens, closes, signal, max_positions, cost, engine, exit_valuation=None):
    """One leg of the comparison. Returns (row, result). `engine` is
    run_backtest_v2 or run_backtest_v3; exit_valuation is passed only
    to v3. Config is the H7/anchor config: rebal 5 / min-hold 10."""
    cfg = BacktestConfig(
        cost_bps=float(cost), long_only=True, max_positions=max_positions,
        rebalance_every=5, min_hold_days=10,
    )
    if engine is run_backtest_v3:
        res = engine(opens, closes, signal, cfg, exit_valuation=exit_valuation)
    else:
        res = engine(opens, closes, signal, cfg)
    row = h7drv._row_from_result(res)
    row["trades"] = _trade_count(res.weights)
    row.update(_wf(opens, closes, signal, cfg, engine, exit_valuation))
    row["dividends_credited"] = res.stats.get("dividends_credited")
    return row, res


def _weights_identical(res_a, res_b) -> dict:
    """Verify two runs produced identical weights (same trades).

    The weights are determined by signal_to_weights + _lag_weights +
    _enforce_min_hold, all identical between v2 and v3 — so the
    weights must match exactly. Reports the max abs difference and
    whether the trade counts match.
    """
    wa = res_a.weights.fillna(0.0)
    wb = res_b.weights.fillna(0.0)
    common_idx = wa.index.intersection(wb.index)
    common_cols = wa.columns.intersection(wb.columns)
    diff = (wa.loc[common_idx, common_cols] - wb.loc[common_idx, common_cols]).abs()
    return {
        "max_abs_weight_diff": float(diff.max().max()) if diff.size else 0.0,
        "identical": bool(diff.size == 0 or float(diff.max().max()) == 0.0),
        "trades_a": _trade_count(res_a.weights),
        "trades_b": _trade_count(res_b.weights),
        "trades_match": _trade_count(res_a.weights) == _trade_count(res_b.weights),
    }


def _fill_days(weights) -> set:
    """The set of (symbol, date) on which a position's held weight
    changes — i.e. the FILLS (entries and exits). The order decisions
    (signal -> target weights) are frozen between v2 and v3, so the
    fills must happen on the same days. The exit PRICE (prior close
    vs next open) is NOT a fill difference — it is the exit effect
    itself, and it happens on the same day. A fill difference would
    be a trade that executes on a different day (or a delayed entry
    because the proceeds were not available yet); it is reported as
    its own line, separate from any pick change. The picks are
    zero-change by construction (identical signals); the fills are
    verified here."""
    w = weights.fillna(0.0)
    change = w.diff()
    out = set()
    for col in w.columns:
        for dt, val in change[col].items():
            if pd.notna(val) and abs(float(val)) > 1e-12:
                out.add((str(col), str(pd.Timestamp(dt).date())))
    return out


def _effects(v2_row, v3pc_row, v3no_row) -> dict:
    """Fee / exit / total effects in percentage points, per cost.

    fee   = v3(prior_close) - v2            (fee fix only)
    exit  = v3(next_open) - v3(prior_close) (exit valuation only)
    total = v3(next_open) - v2              (fee + exit)
    """
    out = {}
    for cost in COSTS:
        key = f"cost_{int(cost)}bps"
        fee = (v3pc_row[key]["total_return"] - v2_row[key]["total_return"]) * 100
        exit_eff = (v3no_row[key]["total_return"] - v3pc_row[key]["total_return"]) * 100
        total = (v3no_row[key]["total_return"] - v2_row[key]["total_return"]) * 100
        out[key] = {
            "fee_pp": round(fee, 2),
            "exit_pp": round(exit_eff, 2),
            "total_pp": round(total, 2),
            # fee + exit must equal total (to rounding).
            "fee_plus_exit_minus_total_pp": round(fee + exit_eff - total, 4),
        }
    return out


def main() -> int:
    h7_json = json.loads(H7_JSON_PATH.read_text())

    # --- Raw data (registered) ---
    d = r2.load_r2_data()
    train_days_raw = d["train_days"]
    train_days = h7drv._norm_index(train_days_raw)
    symbols = sorted(d["score"].columns)
    print(f"train={train_days.min().date()}..{train_days.max().date()} ({len(train_days)} days)")

    prices_raw = d["prices"].loc[train_days_raw]
    prices_raw.index = train_days
    score = d["score"].loc[train_days_raw]
    score.index = train_days
    composite_raw = d["composite"].loc[train_days_raw]
    composite_raw.index = train_days

    h7_raw_signal = r2.c1c_panel(d["features"], train_days_raw, symbols)
    h7_raw_signal.index = train_days
    anchor_raw_signal = r2.v3_selection(score, composite_raw)
    opens_raw_full = pd.DataFrame(
        {s: f["open"] for s, f in d["data"].bars.items()}
    ).sort_index()
    opens_raw_full.index = h7drv._norm_index(opens_raw_full.index)

    # --- Adjusted data (Check 2 inputs, regenerated deterministically) ---
    adj_data = h7drv._load_adjusted_bars()
    mixed_data = h7drv._mixed_bars(adj_data, d["data"])
    cfg_env = TradingConfig.from_env()
    _, adj_features = _feature_panels(adj_data)
    _, mixed_features = _feature_panels(mixed_data)
    _, adj_variants = build_signal_variants(adj_data, cfg_env)
    _, mixed_variants = build_signal_variants(mixed_data, cfg_env)

    adj_prices_full = pd.DataFrame(
        {s: f["close"] for s, f in adj_data.bars.items()}
    ).sort_index()
    adj_opens_full = pd.DataFrame(
        {s: f["open"] for s, f in adj_data.bars.items()}
    ).sort_index()
    adj_prices = adj_prices_full.loc[train_days]
    adj_opens = adj_opens_full.loc[train_days]

    h7_adj_signal = r2.c1c_panel(adj_features, train_days, symbols)
    anchor_adj_signal = r2.v3_selection(
        score, mixed_variants["v1_composite"].loc[train_days]
    )

    designs = {
        "h7-c1c-reversion-rsi": {
            "max_positions": 5,
            "raw_signal": h7_raw_signal,
            "adj_signal": h7_adj_signal,
        },
        "anchor-v3": {
            "max_positions": 60,
            "raw_signal": anchor_raw_signal,
            "adj_signal": anchor_adj_signal,
        },
    }

    output = {
        "experiment_id": "next-open-exit-comparison-v1",
        "run_date": "2026-12-06",
        "note": "TRAIN ONLY. v2 (prior-close) vs v3 (next-open) on IDENTICAL "
                "saved trades/inputs (the Check 2 adjusted-feature signal "
                "panels, regenerated deterministically). Three legs: v2 "
                "(prior-close, fee bug); v3(prior_close) (fee fixed, exit "
                "unchanged); v3(next_open) (fee fixed, exit at next open). "
                "Fee effect = v3(prior_close) - v2; exit effect = "
                "v3(next_open) - v3(prior_close); total = v3(next_open) - "
                "v2. The frozen holdout, fresh window, and challenger "
                "window were NOT read, rerun, or retuned. This is a "
                "comparison, NOT an adoption: it does not change the "
                "January runbook, gate reader, or base registration.",
        "window": {
            "train_start": str(train_days.min().date()),
            "train_end": str(train_days.max().date()),
            "train_trading_days": len(train_days),
        },
        "designs": {},
        "reproduction": {},
        "construction_a_fee": {},
    }

    all_repro = True
    for name, spec in designs.items():
        max_pos = spec["max_positions"]
        raw_signal = spec["raw_signal"]
        adj_signal = spec["adj_signal"]
        print(f"\n== {name} (max_positions={max_pos}) ==")

        raw_sig_al = raw_signal.reindex_like(prices_raw)
        adj_sig_al = adj_signal.reindex_like(adj_prices)
        opens_raw = opens_raw_full.reindex(index=prices_raw.index, columns=raw_sig_al.columns)
        closes_raw = prices_raw[raw_sig_al.columns]
        opens_adj = adj_opens.reindex(index=adj_prices.index, columns=adj_sig_al.columns)
        closes_adj = adj_prices[adj_sig_al.columns]

        entry = {
            "max_positions": max_pos,
            "legs": {}, "effects_pp": {}, "weights_identity": {},
            "reproduction": {},
        }

        # --- Gate 1: v2 adjusted-feature reproduces the Check 2 figures ---
        leg_v2 = {}
        res_v2_by_cost = {}
        for cost in COSTS:
            row, res = _run_leg(opens_adj, closes_adj, adj_sig_al, max_pos, cost,
                                run_backtest_v2)
            leg_v2[f"cost_{int(cost)}bps"] = row
            res_v2_by_cost[cost] = res
            exp = EXPECTED[name]["adjusted_feature"][cost]
            ok = (row["total_return"] == exp
                  and row["trades"] == EXPECTED[name]["trades_adjusted_feature"]
                  and row["wf_positive_folds"] == EXPECTED[name]["wf_adjusted_feature"])
            entry["reproduction"][f"v2_adjusted_feature_cost_{int(cost)}bps"] = bool(ok)
            all_repro &= ok
            print(f"  GATE v2 adj-feature @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"(exp {exp:+.4f}) trades {row['trades']} "
                  f"wf {row['wf_positive_folds']}/{row['wf_folds']} "
                  f"repro={'OK' if ok else 'FAIL'}")

        # --- Gate 2: v2 raw reproduces the Dec 4 corrected figures ---
        for cost in COSTS:
            row, _ = _run_leg(opens_raw, closes_raw, raw_sig_al, max_pos, cost,
                              run_backtest_v2)
            exp = EXPECTED[name]["v2_raw"][cost]
            ok = (row["total_return"] == exp
                  and row["trades"] == EXPECTED[name]["trades_v2_raw"])
            entry["reproduction"][f"v2_raw_cost_{int(cost)}bps"] = bool(ok)
            all_repro &= ok
            print(f"  GATE v2-raw @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"(exp {exp:+.4f}) trades {row['trades']} repro={'OK' if ok else 'FAIL'}")

        # --- Gate 3: v2 saved-weights reproduces the Dec 6 replay (@10bps) ---
        row, _ = _run_leg(opens_adj, closes_adj, raw_sig_al, max_pos, 10.0,
                          run_backtest_v2)
        exp = EXPECTED[name]["v2_adj_saved_weights"][10.0]
        ok = row["total_return"] == exp
        entry["reproduction"]["v2_adj_saved_weights_cost_10bps"] = bool(ok)
        all_repro &= ok
        print(f"  GATE v2-adj-saved-weights @10bps: ret {row['total_return']:+.4f} "
              f"(exp {exp:+.4f}) repro={'OK' if ok else 'FAIL'}")

        # --- Leg (ii): v3(prior_close) — fee fixed, exit unchanged ---
        leg_v3pc = {}
        res_v3pc_by_cost = {}
        for cost in COSTS:
            row, res = _run_leg(opens_adj, closes_adj, adj_sig_al, max_pos, cost,
                                run_backtest_v3, exit_valuation="prior_close")
            leg_v3pc[f"cost_{int(cost)}bps"] = row
            res_v3pc_by_cost[cost] = res
            print(f"  v3(prior_close) @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"trades {row['trades']} wf {row['wf_positive_folds']}/{row['wf_folds']}")

        # --- Leg (iii): v3(next_open) — fee fixed, exit at next open ---
        leg_v3no = {}
        res_v3no_by_cost = {}
        for cost in COSTS:
            row, res = _run_leg(opens_adj, closes_adj, adj_sig_al, max_pos, cost,
                                run_backtest_v3, exit_valuation="next_open")
            leg_v3no[f"cost_{int(cost)}bps"] = row
            res_v3no_by_cost[cost] = res
            print(f"  v3(next_open) @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"sharpe {row['sharpe']} trades {row['trades']} "
                  f"wf {row['wf_positive_folds']}/{row['wf_folds']} "
                  f"over_budget {row['capital_check']['n_days_over_budget']} "
                  f"open_fallbacks {row['open_fallback_count']}")

        # --- Weights identity: v2 vs v3 runs must have identical trades ---
        ident = {}
        for cost in COSTS:
            ident[f"cost_{int(cost)}bps"] = {
                "v2_vs_v3_prior_close": _weights_identical(
                    res_v2_by_cost[cost], res_v3pc_by_cost[cost]),
                "v2_vs_v3_next_open": _weights_identical(
                    res_v2_by_cost[cost], res_v3no_by_cost[cost]),
            }
            print(f"  weights identity @{int(cost)}bps: "
                  f"v2-vs-v3pc max_diff "
                  f"{ident[f'cost_{int(cost)}bps']['v2_vs_v3_prior_close']['max_abs_weight_diff']:.2e} "
                  f"trades_match "
                  f"{ident[f'cost_{int(cost)}bps']['v2_vs_v3_prior_close']['trades_match']}; "
                  f"v2-vs-v3no max_diff "
                  f"{ident[f'cost_{int(cost)}bps']['v2_vs_v3_next_open']['max_abs_weight_diff']:.2e} "
                  f"trades_match "
                  f"{ident[f'cost_{int(cost)}bps']['v2_vs_v3_next_open']['trades_match']}")
        entry["weights_identity"] = ident

        # --- Fill difference: same order decisions, do the fills differ? ---
        # The picks (signal -> target weights) are frozen, so the weight
        # changes (fills) must happen on the same days. The exit PRICE
        # (prior close vs next open) is the exit effect itself, not a
        # fill difference. If a fill moved to a different day (or a
        # delayed entry because proceeds were not available), it is
        # reported here as its own line, separate from any pick change.
        fills = {}
        for cost in COSTS:
            key = f"cost_{int(cost)}bps"
            f_v2 = _fill_days(res_v2_by_cost[cost].weights)
            f_v3pc = _fill_days(res_v3pc_by_cost[cost].weights)
            f_v3no = _fill_days(res_v3no_by_cost[cost].weights)
            fills[key] = {
                "n_fills_v2": len(f_v2),
                "n_fills_v3_prior_close": len(f_v3pc),
                "n_fills_v3_next_open": len(f_v3no),
                "v2_vs_v3_prior_close_differing_fills": sorted(f_v2.symmetric_difference(f_v3pc)),
                "v2_vs_v3_next_open_differing_fills": sorted(f_v2.symmetric_difference(f_v3no)),
                "n_differing_fills_v2_vs_v3_next_open": len(f_v2.symmetric_difference(f_v3no)),
            }
            print(f"  fills @{int(cost)}bps: v2 {len(f_v2)} v3pc {len(f_v3pc)} "
                  f"v3no {len(f_v3no)} differing v2-vs-v3no "
                  f"{len(f_v2.symmetric_difference(f_v3no))}")
        entry["fill_difference"] = fills

        entry["legs"] = {
            "v2_prior_close_fee_bug": leg_v2,
            "v3_prior_close_fee_fixed": leg_v3pc,
            "v3_next_open_fee_fixed": leg_v3no,
        }
        entry["effects_pp"] = _effects(leg_v2, leg_v3pc, leg_v3no)
        for cost in COSTS:
            e = entry["effects_pp"][f"cost_{int(cost)}bps"]
            print(f"  EFFECTS @{int(cost)}bps: fee {e['fee_pp']:+.2f}pp, "
                  f"exit {e['exit_pp']:+.2f}pp, total {e['total_pp']:+.2f}pp "
                  f"(fee+exit-total {e['fee_plus_exit_minus_total_pp']:+.4f}pp)")
        output["designs"][name] = entry

    # --- Construction (a) fee quantification (v2 design, raw prices) ---
    print("\n== construction (a) v2 — fee quantification ==")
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
    opens_full = pd.DataFrame(
        {symbol: frame["open"] for symbol, frame in data.bars.items()}
    ).sort_index()
    train_opens = opens_full.reindex(index=train_prices.index,
                                     columns=train_signal.columns)
    train_closes = train_prices[train_signal.columns]

    ca = {"legs": {}, "effects_pp": {}, "reproduction": {}}
    for cost in COSTS:
        cfg_a = BacktestConfig(
            cost_bps=float(cost), long_only=True, max_positions=5,
            rebalance_every=1, min_hold_days=1,
        )
        r_v2 = run_backtest_v2(train_opens, train_closes, train_signal, cfg_a)
        r_v3pc = run_backtest_v3(train_opens, train_closes, train_signal, cfg_a,
                                 exit_valuation="prior_close")
        r_v3no = run_backtest_v3(train_opens, train_closes, train_signal, cfg_a,
                                 exit_valuation="next_open")
        ret_v2 = round(float(r_v2.equity_curve.iloc[-1]) - 1.0, 4)
        ret_v3pc = round(float(r_v3pc.equity_curve.iloc[-1]) - 1.0, 4)
        ret_v3no = round(float(r_v3no.equity_curve.iloc[-1]) - 1.0, 4)
        ca["legs"][f"cost_{int(cost)}bps"] = {
            "v2": {"total_return": ret_v2, "trades": _trade_count(r_v2.weights)},
            "v3_prior_close": {"total_return": ret_v3pc, "trades": _trade_count(r_v3pc.weights)},
            "v3_next_open": {"total_return": ret_v3no, "trades": _trade_count(r_v3no.weights)},
        }
        ok = (ret_v2 == EXPECTED_CONSTRUCTION_A_V2[cost]
              and _trade_count(r_v2.weights) == EXPECTED_CONSTRUCTION_A_V2_TRADES)
        ca["reproduction"][f"v2_cost_{int(cost)}bps"] = bool(ok)
        all_repro &= ok
        fee = (ret_v3pc - ret_v2) * 100
        exit_eff = (ret_v3no - ret_v3pc) * 100
        total = (ret_v3no - ret_v2) * 100
        ca["effects_pp"][f"cost_{int(cost)}bps"] = {
            "fee_pp": round(fee, 2),
            "exit_pp": round(exit_eff, 2),
            "total_pp": round(total, 2),
            "fee_plus_exit_minus_total_pp": round(fee + exit_eff - total, 4),
        }
        print(f"  construction (a) v2 @{int(cost)}bps: v2 {ret_v2:+.4f} "
              f"(exp {EXPECTED_CONSTRUCTION_A_V2[cost]:+.4f}) "
              f"v3pc {ret_v3pc:+.4f} v3no {ret_v3no:+.4f} "
              f"fee {fee:+.2f}pp exit {exit_eff:+.2f}pp total {total:+.2f}pp "
              f"repro={'OK' if ok else 'FAIL'}")
    output["construction_a_fee"] = ca

    # --- Per-fold H7 vs anchor (walk-forward, fold by fold) ---
    # The folds are identical for H7 and the anchor (same train index,
    # same n_splits=4, same skip rule). For each cost and each fold,
    # compare H7's sharpe and total return against the anchor's, under
    # v2 and under v3(next_open). The question is whether H7 still
    # beats the anchor in EACH fold, not just the overall WF count.
    wf_per_fold = {}
    for cost in COSTS:
        key = f"cost_{int(cost)}bps"
        h7_v2 = output["designs"]["h7-c1c-reversion-rsi"]["legs"]["v2_prior_close_fee_bug"][key]["wf_fold_detail"]
        h7_v3 = output["designs"]["h7-c1c-reversion-rsi"]["legs"]["v3_next_open_fee_fixed"][key]["wf_fold_detail"]
        anc_v2 = output["designs"]["anchor-v3"]["legs"]["v2_prior_close_fee_bug"][key]["wf_fold_detail"]
        anc_v3 = output["designs"]["anchor-v3"]["legs"]["v3_next_open_fee_fixed"][key]["wf_fold_detail"]
        # Fold windows must match between the two designs.
        assert [f["fold"] for f in h7_v2] == [f["fold"] for f in anc_v2]
        assert [f["test_start"] for f in h7_v2] == [f["test_start"] for f in anc_v2]
        assert [f["test_end"] for f in h7_v2] == [f["test_end"] for f in anc_v2]
        folds = []
        for a, b, c, d in zip(h7_v2, h7_v3, anc_v2, anc_v3):
            folds.append({
                "fold": a["fold"],
                "test_start": a["test_start"],
                "test_end": a["test_end"],
                "test_days": a["test_days"],
                "v2": {
                    "h7_sharpe": a["sharpe"], "anchor_sharpe": c["sharpe"],
                    "h7_total_return": a["total_return"], "anchor_total_return": c["total_return"],
                    "h7_beats_anchor_sharpe": bool(a["sharpe"] > c["sharpe"]),
                    "h7_beats_anchor_return": bool(a["total_return"] > c["total_return"]),
                },
                "v3_next_open": {
                    "h7_sharpe": b["sharpe"], "anchor_sharpe": d["sharpe"],
                    "h7_total_return": b["total_return"], "anchor_total_return": d["total_return"],
                    "h7_beats_anchor_sharpe": bool(b["sharpe"] > d["sharpe"]),
                    "h7_beats_anchor_return": bool(b["total_return"] > d["total_return"]),
                },
            })
        wf_per_fold[key] = {
            "folds": folds,
            "h7_beats_anchor_all_folds_v2_sharpe": bool(all(f["v2"]["h7_beats_anchor_sharpe"] for f in folds)),
            "h7_beats_anchor_all_folds_v3_sharpe": bool(all(f["v3_next_open"]["h7_beats_anchor_sharpe"] for f in folds)),
            "h7_beats_anchor_all_folds_v2_return": bool(all(f["v2"]["h7_beats_anchor_return"] for f in folds)),
            "h7_beats_anchor_all_folds_v3_return": bool(all(f["v3_next_open"]["h7_beats_anchor_return"] for f in folds)),
        }
        print(f"  WF per-fold @{int(cost)}bps: H7 beats anchor (sharpe) v2 "
              f"{sum(f['v2']['h7_beats_anchor_sharpe'] for f in folds)}/{len(folds)} "
              f"v3 {sum(f['v3_next_open']['h7_beats_anchor_sharpe'] for f in folds)}/{len(folds)}; "
              f"(return) v2 {sum(f['v2']['h7_beats_anchor_return'] for f in folds)}/{len(folds)} "
              f"v3 {sum(f['v3_next_open']['h7_beats_anchor_return'] for f in folds)}/{len(folds)}")
    output["walk_forward_per_fold"] = wf_per_fold

    output["reproduction_all"] = bool(all_repro)
    print(f"\nReproduction (all gates): {all_repro}")
    if not all_repro:
        print("REPRODUCTION FAILED — stopping before writing output.")
        return 1

    # --- Lead numbers at 10bps per leg + WF conclusion ---
    h7 = output["designs"]["h7-c1c-reversion-rsi"]["effects_pp"]["cost_10bps"]
    anc = output["designs"]["anchor-v3"]["effects_pp"]["cost_10bps"]
    h7_v2_10 = output["designs"]["h7-c1c-reversion-rsi"]["legs"]["v2_prior_close_fee_bug"]["cost_10bps"]["total_return"]
    h7_v3_10 = output["designs"]["h7-c1c-reversion-rsi"]["legs"]["v3_next_open_fee_fixed"]["cost_10bps"]["total_return"]
    anc_v2_10 = output["designs"]["anchor-v3"]["legs"]["v2_prior_close_fee_bug"]["cost_10bps"]["total_return"]
    anc_v3_10 = output["designs"]["anchor-v3"]["legs"]["v3_next_open_fee_fixed"]["cost_10bps"]["total_return"]
    gap_v2_10 = (h7_v2_10 - anc_v2_10) * 100
    gap_v3_10 = (h7_v3_10 - anc_v3_10) * 100
    output["lead_10bps"] = {
        "h7_total_change_pp": h7["total_pp"],
        "h7_fee_pp": h7["fee_pp"],
        "h7_exit_pp": h7["exit_pp"],
        "anchor_total_change_pp": anc["total_pp"],
        "anchor_fee_pp": anc["fee_pp"],
        "anchor_exit_pp": anc["exit_pp"],
        "gap_v2_pp": round(gap_v2_10, 2),
        "gap_v3_next_open_pp": round(gap_v3_10, 2),
        "gap_change_pp": round(gap_v3_10 - gap_v2_10, 2),
    }
    h7_wf_v2 = output["designs"]["h7-c1c-reversion-rsi"]["legs"]["v2_prior_close_fee_bug"]["cost_10bps"]["wf_positive_folds"]
    h7_wf_v3 = output["designs"]["h7-c1c-reversion-rsi"]["legs"]["v3_next_open_fee_fixed"]["cost_10bps"]["wf_positive_folds"]
    anc_wf_v2 = output["designs"]["anchor-v3"]["legs"]["v2_prior_close_fee_bug"]["cost_10bps"]["wf_positive_folds"]
    anc_wf_v3 = output["designs"]["anchor-v3"]["legs"]["v3_next_open_fee_fixed"]["cost_10bps"]["wf_positive_folds"]
    h7_bar_v3 = (h7_v3_10 > 0.40) and (h7_wf_v3 >= 3)
    output["walk_forward_conclusion"] = {
        "h7_wf_v2": h7_wf_v2,
        "h7_wf_v3_next_open": h7_wf_v3,
        "anchor_wf_v2": anc_wf_v2,
        "anchor_wf_v3_next_open": anc_wf_v3,
        "h7_bar_v3_next_open": {
            "net10": h7_v3_10,
            "wf_positive_folds": h7_wf_v3,
            "bar": "net10 > 40% AND WF >= 3/4",
            "passes": bool(h7_bar_v3),
        },
        "wf_conclusion_survives": bool(h7_wf_v3 >= 3 and h7_bar_v3),
    }
    print(f"\nLEAD @10bps: H7 total {h7['total_pp']:+.2f}pp "
          f"(fee {h7['fee_pp']:+.2f}, exit {h7['exit_pp']:+.2f}); "
          f"anchor total {anc['total_pp']:+.2f}pp "
          f"(fee {anc['fee_pp']:+.2f}, exit {anc['exit_pp']:+.2f}); "
          f"gap {gap_v2_10:+.2f}pp -> {gap_v3_10:+.2f}pp "
          f"(change {gap_v3_10 - gap_v2_10:+.2f}pp)")
    print(f"WF: H7 v2 {h7_wf_v2}/4 -> v3 {h7_wf_v3}/4; "
          f"anchor v2 {anc_wf_v2}/4 -> v3 {anc_wf_v3}/4; "
          f"H7 bar v3: net10 {h7_v3_10*100:+.2f}% WF {h7_wf_v3}/4 -> "
          f"{'PASSES' if h7_bar_v3 else 'FAILS'}; "
          f"WF conclusion survives: {output['walk_forward_conclusion']['wf_conclusion_survives']}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "next-open-exit-comparison-v1.json").write_text(json.dumps(output, indent=1))
    print(f"\nWrote {OUT_DIR / 'next-open-exit-comparison-v1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
