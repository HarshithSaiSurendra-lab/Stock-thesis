"""H7 (C1c reversion-RSI) and anchor v3 rebuild from corporate-action-
consistent inputs (split/dividend-adjusted prices).

Development-only, TRAIN window only (2024-01-02..2026-08-17). The frozen
holdout (Aug 18-Nov 13, 2026), the fresh window (Nov 16-Dec 31, 2026),
and the Feb-Mar 2027 challenger window are NOT read, rerun, or retuned.

This is the follow-up to the Dec 6 ownership report
(experiments/backtest-engine-correction-v2-ownership.md), whose §6
(feature contamination) flagged that split artifacts poison the
momentum/RSI features for weeks after the split, and whose saved-weight
replay corrected the RETURNS given the selection but did NOT re-select.
This driver re-selects: it rebuilds the FEATURES (RSI, momentum,
drawdown, etc.) from adjusted prices and reruns H7 and its comparison
baseline (anchor v3) on those features.

Parameters FROZEN (from the registered design / Dec 4 report):
  H7:  c1c_panel signal (z(rvol_20) - z(ret_63) - z(drawdown_63)
       - z(mom_126_21) - z(rsi_14), cross-sectional z per day),
       rebal 5 / min-hold 10 / max-pos 5, long-only, costs 0/10/20,
       4 walk-forward folds.
  Anchor v3: r2.v3_selection(score, composite) = v2 selection AND
       v1_composite > 0, max-pos 60, rebal 5 / min-hold 10, long-only,
       costs 0/10/20. The anchor's composite (v1_composite) DOES use
       volume-based features (obv_slope_20, kvo_hist, mfi_14) — see
       trade_signal.py. Volume handling (see the report §4):
         * H7: no volume used (the five C1c features are all
           close-derived). Adjusted prices only.
         * Anchor PRIMARY: adjusted prices + RAW volume (carried from
           the raw cache). The adjusted volume is on a drifting,
           unexplained scale (adj/raw ratio 0.0025-0.28, not constant,
           even for never-split names; NVDA adjusted volume DROPS
           0.28x across its 10:1 split) and cannot be used for the
           volume features. Raw volume is the actual traded shares; its
           split step distorts the volume features for ~14-55 days
           after each split, a bounded, explainable distortion.
         * Anchor SENSITIVITY: adjusted prices + ADJUSTED volume
           (both from the same Adjustment.ALL feed), to show whether
           the volume source changes the anchor materially.
       The price and volume inputs for the anchor primary are therefore
       from DIFFERENT adjustments — flagged explicitly in the report.

Reproduction gates (the driver STOPS with exit 1 if any fails):
  1. Legacy run_backtest on raw prices + raw signals reproduces the
     registered train numbers (H7 +64.06% @10bps, 198 trades;
     anchor +85.48% @10bps, 444 trades).
  2. run_backtest_v2 on raw opens/closes + raw signals reproduces the
     Dec 4 corrected figures (H7 +65.37% @10bps, 198 trades;
     anchor +57.93% @10bps, 444 trades).
  3. run_backtest_v2 on ADJUSTED opens/closes + RAW signals (saved
     weights) reproduces the Dec 6 replay figures (H7 +95.96% @10bps;
     anchor +66.29% @10bps). This verifies the adjusted price panels
     and the date alignment before any adjusted-feature figure is used.

Usage: .venv/bin/python experiments/h7-adjusted-rebuild-v1/run_h7_adjusted_rebuild.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig, run_backtest, signal_to_weights, walk_forward_splits  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402
from config import TradingConfig  # noqa: E402
from research_runner import (  # noqa: E402
    ResearchData, _feature_panels, _trade_count, build_signal_variants,
)
import r2_panels as r2  # noqa: E402

OUT_DIR = REPO / "experiments" / "h7-adjusted-rebuild-v1"
ADJ_DIR = REPO / "experiments" / "backtest-engine-correction-v2-ownership" / "adjusted_bars"
CAL_PATH = REPO / "experiments" / "results" / "sprint-r2-calibration.json"
REPLAY_PATH = (
    REPO / "experiments" / "backtest-engine-correction-v2-ownership"
    / "ownership-replay-v1.json"
)

COSTS = (0.0, 10.0, 20.0)

# Registered / Dec 4 / Dec 6 figures to reproduce before any adjusted
# figure is used. (H7 legacy + v2-raw from sprint-r2-calibration.json
# and exp-r2-h3-h7-train-v2engine.json; anchor legacy + v2-raw from
# the anchor_v3_corrected block; v2-adj saved-weights from the Dec 6
# ownership replay.)
EXPECTED = {
    "h7-c1c-reversion-rsi": {
        "legacy": {0.0: 0.7722, 10.0: 0.6406, 20.0: 0.5187},
        "v2_raw": {0.0: 0.7874, 10.0: 0.6537, 20.0: 0.5299},
        "v2_adj_saved_weights": {10.0: 0.9596},
        "trades": 198,
    },
    "anchor-v3": {
        "legacy": {0.0: 1.102, 10.0: 0.8548, 20.0: 0.6364},
        "v2_raw": {0.0: 0.7516, 10.0: 0.5793, 20.0: 0.4238},
        "v2_adj_saved_weights": {10.0: 0.6629},
        "trades": 444,
    },
}


def _norm_index(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Normalize an index to tz-naive, date-only (midnight)."""
    idx = pd.DatetimeIndex(idx)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_convert(None)
    return idx.normalize()


def _load_adjusted_bars() -> ResearchData:
    """Load the already-fetched adjusted bars (Alpaca Adjustment.ALL)
    into a ResearchData, with a date-normalized index."""
    bars = {}
    for path in sorted(ADJ_DIR.glob("*.csv")):
        frame = pd.read_csv(path, index_col=0, parse_dates=True)
        frame.index = _norm_index(frame.index)
        frame = frame.sort_index()
        bars[path.stem] = frame[["open", "high", "low", "close", "volume"]]
    return ResearchData(bars, "alpaca-adjusted-ALL")


def _mixed_bars(adj: ResearchData, raw: ResearchData) -> ResearchData:
    """Adjusted OHLC + RAW volume, per symbol, on the normalized date
    index. The price and volume come from different adjustments — see
    the module docstring. This is the anchor PRIMARY volume source."""
    bars = {}
    for sym, frame in adj.bars.items():
        mixed = frame.copy()
        if sym in raw.bars:
            raw_vol = raw.bars[sym]["volume"].copy()
            raw_vol.index = _norm_index(raw_vol.index)
            mixed["volume"] = raw_vol.reindex(mixed.index)
        bars[sym] = mixed
    return ResearchData(bars, "alpaca-adjusted-OHLC-plus-raw-volume")


def _top_picks(signal: pd.DataFrame, cfg: BacktestConfig) -> pd.DataFrame:
    """The engine's per-day picks: signal_to_weights (max_positions,
    the positive guard, and the rebalance ffill), as a boolean panel
    (True where the symbol has a positive target weight that day)."""
    w = signal_to_weights(signal, cfg)
    return w > 0


def _selection_changes(raw_picks: pd.DataFrame, adj_picks: pd.DataFrame) -> dict:
    """Compare two boolean pick panels day by day.

    dates_differ: number of days where the picked SET differs.
    names_changed: on differing days, the number of names in one set
      but not the other (symmetric difference), averaged.
    Also reports the overall average names changed per day (all days).
    """
    common = raw_picks.index.intersection(adj_picks.index)
    n_dates = len(common)
    diffs = []
    for day in common:
        r = set(raw_picks.columns[raw_picks.loc[day]])
        a = set(adj_picks.columns[adj_picks.loc[day]])
        diffs.append(len(r ^ a))
    diffs = np.array(diffs, dtype=float)
    differing = diffs > 0
    return {
        "n_days": int(n_dates),
        "n_dates_differ": int(differing.sum()),
        "pct_dates_differ": round(float(differing.mean() * 100), 1) if n_dates else None,
        "avg_names_changed_on_differing_days": (
            round(float(diffs[differing].mean()), 2) if differing.any() else 0.0
        ),
        "avg_names_changed_all_days": round(float(diffs.mean()), 2) if n_dates else None,
        "max_names_changed_one_day": int(diffs.max()) if n_dates else None,
    }


def _row_from_result(res) -> dict:
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    return {
        "total_return": round(ending - 1.0, 4),
        "sharpe": (
            round(float(res.stats["sharpe"]), 3)
            if res.stats.get("sharpe") is not None else None
        ),
        # "trades" is set by the caller via research_runner._trade_count
        # (the same counter the Dec 4 driver used).
        "max_drawdown": (
            round(float(res.stats["max_drawdown"]), 4)
            if res.stats.get("max_drawdown") is not None else None
        ),
        "capital_check": res.stats.get("capital_check"),
        "open_fallback_count": res.stats.get("open_fallback_count"),
    }


def _wf_v2(opens, closes, signal, cfg) -> dict:
    """Walk-forward folds under v2, mirroring evaluate_variants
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
    row["trades"] = _trade_count(res.weights)
    row.update(_wf_v2(opens, closes, signal, cfg))
    return row


def main() -> int:
    calib = json.loads(CAL_PATH.read_text())
    replay = json.loads(REPLAY_PATH.read_text())

    # --- Raw data (registered) ---
    d = r2.load_r2_data()
    train_days_raw = d["train_days"]
    train_days = _norm_index(train_days_raw)
    symbols = sorted(d["score"].columns)
    print(f"train={train_days.min().date()}..{train_days.max().date()} ({len(train_days)} days)")

    # Normalize ALL raw panels to the date-only index FIRST. The raw
    # cache carries a 04:00/05:00 UTC wall time; the adjusted bars are
    # midnight. If the raw signal (normalized) is reindexed against a
    # wall-time prices index, reindex_like matches nothing and the
    # signal is destroyed (all-NaN -> zero weights -> 0 trades).
    # Every alignment below therefore happens on the normalized index.
    prices_raw = d["prices"].loc[train_days_raw]
    prices_raw.index = train_days
    score = d["score"].loc[train_days_raw]
    score.index = train_days
    composite_raw = d["composite"].loc[train_days_raw]
    composite_raw.index = train_days

    # Raw signals, exactly as the Dec 4 driver builds them (then the
    # index is normalized — same 658 dates, same order).
    h7_raw_signal = r2.c1c_panel(d["features"], train_days_raw, symbols)
    h7_raw_signal.index = train_days
    anchor_raw_signal = r2.v3_selection(score, composite_raw)
    opens_raw_full = pd.DataFrame(
        {s: f["open"] for s, f in d["data"].bars.items()}
    ).sort_index()
    opens_raw_full.index = _norm_index(opens_raw_full.index)

    # --- Adjusted data ---
    adj_data = _load_adjusted_bars()
    mixed_data = _mixed_bars(adj_data, d["data"])
    cfg_env = TradingConfig.from_env()

    # Features from adjusted prices (full bar range, then slice to train).
    _, adj_features = _feature_panels(adj_data)
    _, mixed_features = _feature_panels(mixed_data)
    _, adj_variants = build_signal_variants(adj_data, cfg_env)
    _, mixed_variants = build_signal_variants(mixed_data, cfg_env)

    # Adjusted closes / opens panels, date-normalized.
    adj_prices_full = pd.DataFrame(
        {s: f["close"] for s, f in adj_data.bars.items()}
    ).sort_index()
    adj_opens_full = pd.DataFrame(
        {s: f["open"] for s, f in adj_data.bars.items()}
    ).sort_index()
    adj_prices = adj_prices_full.loc[train_days]
    adj_opens = adj_opens_full.loc[train_days]

    # Adjusted signals. The Haiku score panel is NOT price-derived,
    # so the anchor reuses the same score on both runs. (score already
    # carries the normalized train_days index from above.)
    h7_adj_signal = r2.c1c_panel(adj_features, train_days, symbols)
    anchor_adj_signal = r2.v3_selection(
        score, mixed_variants["v1_composite"].loc[train_days]
    )
    anchor_adj_signal_sens = r2.v3_selection(
        score, adj_variants["v1_composite"].loc[train_days]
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
            "adj_signal_sensitivity": anchor_adj_signal_sens,
        },
    }

    output = {
        "experiment_id": "h7-adjusted-rebuild-v1",
        "run_date": "2026-12-06",
        "note": "TRAIN ONLY. H7 and anchor v3 rebuilt from corporate-action-"
                "consistent inputs (split/dividend-adjusted prices for the "
                "FEATURES and the returns). Parameters frozen. The frozen "
                "holdout, fresh window, and challenger window were NOT read, "
                "rerun, or retuned. This is a development-only rebuild; it "
                "does NOT promote H7 or change the January base.",
        "window": {
            "train_start": str(train_days.min().date()),
            "train_end": str(train_days.max().date()),
            "train_trading_days": len(train_days),
        },
        "volume": {
            "h7_uses_volume": False,
            "anchor_uses_volume": True,
            "anchor_primary_volume": "raw volume (carried from the raw cache) "
                "with adjusted OHLC — see the module docstring; the price and "
                "volume come from different adjustments, flagged in the report.",
            "anchor_sensitivity_volume": "adjusted volume (both from the same "
                "Adjustment.ALL feed).",
        },
        "designs": {},
        "reproduction": {},
    }

    all_repro = True
    for name, spec in designs.items():
        max_pos = spec["max_positions"]
        raw_signal = spec["raw_signal"]
        adj_signal = spec["adj_signal"]
        print(f"\n== {name} (max_positions={max_pos}) ==")

        # Align exactly as the Dec 4 driver does (signal.reindex_like(prices)).
        # All indices are date-normalized by now, so the alignment matches.
        raw_sig_al = raw_signal.reindex_like(prices_raw)
        adj_sig_al = adj_signal.reindex_like(adj_prices)
        opens_raw = opens_raw_full.reindex(index=prices_raw.index, columns=raw_sig_al.columns)
        closes_raw = prices_raw[raw_sig_al.columns]
        opens_adj = adj_opens.reindex(index=adj_prices.index, columns=adj_sig_al.columns)
        closes_adj = adj_prices[adj_sig_al.columns]

        entry = {
            "max_positions": max_pos,
            "legacy": {}, "v2_raw": {}, "v2_adj_saved_weights": {},
            "adjusted_feature": {}, "selection_changes": {},
            "reproduction": {},
        }

        # --- Gate 1: LEGACY reproduction (raw prices + raw signals) ---
        for cost in COSTS:
            cfg = BacktestConfig(
                cost_bps=float(cost), long_only=True, max_positions=max_pos,
                rebalance_every=5, min_hold_days=10,
            )
            res = run_backtest(closes_raw, raw_sig_al, cfg)
            ret = round(float(res.equity_curve.iloc[-1]) - 1.0, 4)
            trades = _trade_count(res.weights)
            entry["legacy"][f"cost_{int(cost)}bps"] = {
                "total_return": ret, "trades": trades,
            }
            exp = EXPECTED[name]["legacy"][cost]
            ok = (ret == exp and trades == EXPECTED[name]["trades"])
            entry["reproduction"][f"legacy_cost_{int(cost)}bps"] = bool(ok)
            all_repro &= ok
            print(f"  legacy @{int(cost)}bps: ret {ret:+.4f} (exp {exp:+.4f}) "
                  f"trades {trades} repro={'OK' if ok else 'FAIL'}")

        # --- Gate 2: v2 on RAW opens/closes + raw signals (Dec 4 figures) ---
        for cost in COSTS:
            row = _run_v2(opens_raw, closes_raw, raw_sig_al, max_pos, cost)
            entry["v2_raw"][f"cost_{int(cost)}bps"] = row
            exp = EXPECTED[name]["v2_raw"][cost]
            ok = (row["total_return"] == exp and row["trades"] == EXPECTED[name]["trades"])
            entry["reproduction"][f"v2_raw_cost_{int(cost)}bps"] = bool(ok)
            all_repro &= ok
            print(f"  v2-raw @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"(exp {exp:+.4f}) trades {row['trades']} "
                  f"wf {row['wf_positive_folds']}/{row['wf_folds']} repro={'OK' if ok else 'FAIL'}")

        # --- Gate 3: v2 on ADJUSTED opens/closes + RAW signals (Dec 6 replay) ---
        for cost in (10.0,):
            row = _run_v2(opens_adj, closes_adj, raw_sig_al, max_pos, cost)
            entry["v2_adj_saved_weights"][f"cost_{int(cost)}bps"] = row
            exp = EXPECTED[name]["v2_adj_saved_weights"][cost]
            ok = (row["total_return"] == exp)
            entry["reproduction"][f"v2_adj_saved_weights_cost_{int(cost)}bps"] = bool(ok)
            all_repro &= ok
            print(f"  v2-adj-saved-weights @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"(exp {exp:+.4f}) repro={'OK' if ok else 'FAIL'}")

        # --- Adjusted-feature rebuild (the new result) ---
        for cost in COSTS:
            row = _run_v2(opens_adj, closes_adj, adj_sig_al, max_pos, cost)
            entry["adjusted_feature"][f"cost_{int(cost)}bps"] = row
            print(f"  ADJ-FEATURE @{int(cost)}bps: ret {row['total_return']:+.4f} "
                  f"sharpe {row['sharpe']} trades {row['trades']} "
                  f"wf {row['wf_positive_folds']}/{row['wf_folds']} "
                  f"(median {row['wf_median_sharpe']}) "
                  f"over_budget {row['capital_check']['n_days_over_budget']} "
                  f"open_fallbacks {row['open_fallback_count']}")

        # --- Selection changes (signal_to_weights picks, raw vs adjusted) ---
        cfg_sel = BacktestConfig(
            cost_bps=10.0, long_only=True, max_positions=max_pos,
            rebalance_every=5, min_hold_days=10,
        )
        raw_picks = _top_picks(raw_sig_al, cfg_sel)
        adj_picks = _top_picks(adj_sig_al, cfg_sel)
        entry["selection_changes"] = _selection_changes(raw_picks, adj_picks)
        print(f"  selection changes: {entry['selection_changes']}")

        # Anchor sensitivity: adjusted prices + ADJUSTED volume.
        if "adj_signal_sensitivity" in spec:
            sens_sig = spec["adj_signal_sensitivity"]
            sens_sig_al = sens_sig.reindex_like(adj_prices)
            sens = {}
            for cost in COSTS:
                row = _run_v2(opens_adj, closes_adj, sens_sig_al, max_pos, cost)
                sens[f"cost_{int(cost)}bps"] = row
            entry["adjusted_feature_sensitivity_adjusted_volume"] = sens
            sens_picks = _top_picks(sens_sig_al, cfg_sel)
            entry["selection_changes_sensitivity"] = _selection_changes(raw_picks, sens_picks)
            print(f"  SENSITIVITY (adjusted volume) @10bps: "
                  f"ret {sens['cost_10bps']['total_return']:+.4f} "
                  f"trades {sens['cost_10bps']['trades']}")
            print(f"  sensitivity selection changes: {entry['selection_changes_sensitivity']}")

        output["designs"][name] = entry

    output["reproduction_all"] = bool(all_repro)
    print(f"\nReproduction (all gates): {all_repro}")
    if not all_repro:
        print("REPRODUCTION FAILED — stopping before writing output.")
        return 1

    # --- H7 bar check on the adjusted-feature rebuild ---
    h7 = output["designs"]["h7-c1c-reversion-rsi"]["adjusted_feature"]["cost_10bps"]
    h7_bar = (h7["total_return"] > 0.40) and (h7["wf_positive_folds"] >= 3)
    output["h7_bar_adjusted_feature"] = {
        "net10": h7["total_return"],
        "wf_positive_folds": h7["wf_positive_folds"],
        "wf_folds": h7["wf_folds"],
        "bar": "net10 > 40% AND WF >= 3/4",
        "passes": bool(h7_bar),
    }
    print(f"\nH7 adjusted-feature bar: net10 {h7['total_return']*100:+.2f}% "
          f"WF {h7['wf_positive_folds']}/{h7['wf_folds']} -> "
          f"{'PASSES' if h7_bar else 'FAILS'}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "h7-adjusted-rebuild-v1.json").write_text(json.dumps(output, indent=1))
    print(f"\nWrote {OUT_DIR / 'h7-adjusted-rebuild-v1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
