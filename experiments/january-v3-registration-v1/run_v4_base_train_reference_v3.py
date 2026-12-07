"""V4-panel construction-(a) base train reference under v3, on adjusted prices.

Development-only, TRAIN window only (2024-01-02..2026-08-17, 658 days).
The frozen holdout (Aug 18-Nov 13, 2026), the fresh window
(Nov 16-Dec 31, 2026), and the Feb-Mar 2027 challenger window are NOT
read, rerun, or retuned.

This is the Dec 4 §7.5 step 3 that was not yet computed (the v2/v3
construction-(a) rerun in the Dec 4 engine-correction report used the
v2 signal, not the v4 panel), now computed under v3 (not v2) per the
user's Dec 7, 2026 adoption decision, and on ADJUSTED prices per the
Dec 6 ownership correction (adjusted prices, Alpaca Adjustment.ALL,
are the data contract).

Base construction (a) — the January base: the `v4_regime_quality_risk`
panel (risk-adjusted scores, regime-masked; `research_runner.py`
`build_signal_variants`), `rebalance_every=1`, `min_hold_days=1`,
`max_positions=5`, long-only, $1,000 initial capital, costs 0/10/20bps
per leg.

Price-data convention (ownership-corrected, Dec 6): adjusted OHLC
(Alpaca Adjustment.ALL, total-return) + RAW volume carried from the
raw cache. Adjusted volume is on an unexplained, drifting scale and
cannot be used for the volume features (obv_slope_20, kvo_hist,
mfi_14) that `composite_score` / `composite_signal` use — the same
anchor-PRIMARY convention the Dec 6 H7 rebuild used for a
composite-based design. The price and volume inputs are therefore
from DIFFERENT adjustments — flagged explicitly here and in the
registration note.

Reproduction gate (the driver STOPS with exit 1 if it fails): the
legacy engine on RAW prices + the RAW v4 panel must reproduce the
registered train figures from the archived rounds 1/2 output
(`experiments/results/exp-technical-only-v1.json`, train section):
v4 @10bps total_return -0.2586, @20bps -0.5135, 1057 trades, 658
days. This verifies the panel construction and the date alignment
before any v3 figure is used. (The archived run recorded no @0bps
level for the variants, so the gate checks 10/20bps only.)

The v3 train reference is then computed on the ADJUSTED v4 panel
(features rebuilt from adjusted prices) with adjusted opens/closes,
under `run_backtest_v3` (EXECUTION_VERSION "v3", next-open exit
valuation, fee fix, all-NaN guard). It is a REFERENCE ONLY (a
sanity check on the development window), not a gate input — the
January gate compares candidates against the v4 base recomputed
fresh on the FRESH window (runbook Step 4), not against this train
reference.

No January effect is forecast here. The train-window figures below
are development results for the v4 base on the train window; they
are NOT an estimate for January. The January effect of the v3
convention could be smaller, larger, or negative.

Usage: .venv/bin/python experiments/january-v3-registration-v1/run_v4_base_train_reference_v3.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig, run_backtest  # noqa: E402
from backtest_v3 import EXECUTION_VERSION, run_backtest_v3  # noqa: E402
from config import TradingConfig  # noqa: E402
from research_runner import (  # noqa: E402
    ResearchData, _trade_count, build_signal_variants,
)
import r2_panels as r2  # noqa: E402

OUT_DIR = REPO / "experiments" / "january-v3-registration-v1"
ADJ_DIR = REPO / "experiments" / "backtest-engine-correction-v2-ownership" / "adjusted_bars"
ARCHIVED_PATH = REPO / "experiments" / "results" / "exp-technical-only-v1.json"

COSTS = (0.0, 10.0, 20.0)

# Registered train figures for the v4 panel (legacy engine, raw
# prices, construction (a)) from the archived rounds 1/2 output.
EXPECTED_LEGACY = {
    10.0: {"total_return": -0.2586, "trades": 1057},
    20.0: {"total_return": -0.5135, "trades": 1057},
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
    the module docstring (the anchor-PRIMARY convention)."""
    bars = {}
    for sym, frame in adj.bars.items():
        mixed = frame.copy()
        if sym in raw.bars:
            raw_vol = raw.bars[sym]["volume"].copy()
            raw_vol.index = _norm_index(raw_vol.index)
            mixed["volume"] = raw_vol.reindex(mixed.index)
        bars[sym] = mixed
    return ResearchData(bars, "alpaca-adjusted-OHLC-plus-raw-volume")


def _row_from_result(res, trades: int) -> dict:
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    return {
        "total_return": round(ending - 1.0, 4),
        "sharpe": (
            round(float(res.stats["sharpe"]), 3)
            if res.stats.get("sharpe") is not None else None
        ),
        "max_drawdown": (
            round(float(res.stats["max_drawdown"]), 4)
            if res.stats.get("max_drawdown") is not None else None
        ),
        "trades": int(trades),
        "capital_check": res.stats.get("capital_check"),
        "open_fallback_count": res.stats.get("open_fallback_count"),
        "halted_symbol_days": res.stats.get("halted_symbol_days"),
        "dividends_credited": res.stats.get("dividends_credited"),
        "exit_valuation": res.stats.get("exit_valuation"),
        "execution_version": res.stats.get("execution_version"),
    }


def main() -> int:
    # --- Raw data (registered): v4 panel + train days ---
    d = r2.load_r2_data()
    train_days_raw = d["train_days"]
    train_days = _norm_index(train_days_raw)
    print(f"train={train_days.min().date()}..{train_days.max().date()} ({len(train_days)} days)")

    # Normalize ALL raw panels to the date-only index FIRST (the raw
    # cache carries a 04:00/05:00 UTC wall time; the adjusted bars are
    # midnight). Every alignment below happens on the normalized index.
    prices_raw = d["prices"].loc[train_days_raw]
    prices_raw.index = train_days
    v4_raw = d["variants"]["v4_regime_quality_risk"].loc[train_days_raw]
    v4_raw.index = train_days

    # --- Reproduction gate: legacy engine on raw v4 panel ---
    legacy = {}
    for cost in (10.0, 20.0):
        cfg = BacktestConfig(
            cost_bps=float(cost), long_only=True, max_positions=5,
            rebalance_every=1, min_hold_days=1,
        )
        res = run_backtest(prices_raw, v4_raw, cfg)
        tr = _trade_count(res.weights)
        ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
        legacy[cost] = {"total_return": round(ending - 1.0, 4), "trades": int(tr)}
    print("legacy reproduction:", json.dumps(legacy))
    gate_ok = True
    for cost, exp in EXPECTED_LEGACY.items():
        got = legacy[cost]
        if abs(got["total_return"] - exp["total_return"]) > 0.00005 or got["trades"] != exp["trades"]:
            print(f"GATE FAIL legacy @{cost}bps: got {got}, expected {exp}")
            gate_ok = False
    if not gate_ok:
        print("reproduction gate FAILED — refusing to compute the v3 reference")
        return 1
    print("legacy reproduction gate PASSED (v4 panel + date alignment verified)")

    # --- Adjusted v4 panel (features rebuilt from adjusted prices) ---
    cfg_trading = TradingConfig.from_env()
    adj_data = _load_adjusted_bars()
    mixed_data = _mixed_bars(adj_data, d["data"])
    _, variants_adj = build_signal_variants(mixed_data, cfg_trading)
    v4_adj = variants_adj["v4_regime_quality_risk"]
    v4_adj.index = _norm_index(v4_adj.index)
    v4_adj = v4_adj.loc[train_days]

    # Adjusted opens/closes, date-normalized, train window only.
    opens_adj = pd.DataFrame(
        {s: f["open"] for s, f in mixed_data.bars.items()}
    ).sort_index()
    opens_adj.index = _norm_index(opens_adj.index)
    closes_adj = pd.DataFrame(
        {s: f["close"] for s, f in mixed_data.bars.items()}
    ).sort_index()
    closes_adj.index = _norm_index(closes_adj.index)
    # Drop the benchmark (SPY) from the price panels — the signal has
    # only the 133 universe symbols.
    symbols = sorted(v4_adj.columns)
    opens_adj = opens_adj.loc[train_days, symbols]
    closes_adj = closes_adj.loc[train_days, symbols]
    assert list(opens_adj.index) == list(train_days), "opens index != train days"
    assert list(closes_adj.index) == list(train_days), "closes index != train days"
    assert list(v4_adj.index) == list(train_days), "signal index != train days"
    assert not opens_adj.isna().all().all(), "opens are all-NaN after alignment"
    assert not closes_adj.isna().all().all(), "closes are all-NaN after alignment"

    # --- v3 train reference ---
    reference = {}
    for cost in COSTS:
        cfg = BacktestConfig(
            cost_bps=float(cost), long_only=True, max_positions=5,
            rebalance_every=1, min_hold_days=1,
        )
        res = run_backtest_v3(opens_adj, closes_adj, v4_adj, cfg)
        reference[float(cost)] = _row_from_result(res, _trade_count(res.weights))
    print("v3 train reference:")
    for cost in COSTS:
        r = reference[float(cost)]
        print(f"  @{cost:.0f}bps: total_return {r['total_return']:+.2%}, "
              f"trades {r['trades']}, capital_check {r['capital_check']}, "
              f"open_fallbacks {r['open_fallback_count']}")
    # Capital check: 0 days over budget at every cost, else invalid.
    for cost in COSTS:
        cc = reference[float(cost)]["capital_check"]
        if cc is None or cc.get("n_days_over_budget", -1) != 0:
            print(f"CAPITAL CHECK FAIL @{cost}bps: {cc}")
            return 1
    if EXECUTION_VERSION != "v3":
        print(f"EXECUTION_VERSION is {EXECUTION_VERSION!r}, not 'v3'")
        return 1

    out = {
        "experiment_id": "january-v3-registration-v1",
        "note": "V4-panel construction-(a) base train reference under v3, on adjusted prices. Development window only. REFERENCE ONLY, not a gate input.",
        "window": {
            "start": str(train_days.min().date()),
            "end": str(train_days.max().date()),
            "n_days": int(len(train_days)),
        },
        "construction": {
            "panel": "v4_regime_quality_risk",
            "rebalance_every": 1,
            "min_hold_days": 1,
            "max_positions": 5,
            "long_only": True,
            "initial_capital": 1000.0,
            "engine": "backtest_v3.py",
            "execution_version": "v3",
            "exit_valuation": "next_open",
            "price_adjustment": "ALL",
            "price_data": "adjusted OHLC (Alpaca Adjustment.ALL, total-return) + RAW volume (carried from the raw cache; adjusted volume is on an unexplained scale and is not used for the volume features)",
            "costs_per_leg_bps": [0.0, 10.0, 20.0],
        },
        "reproduction_gate": {
            "legacy_on_raw_v4_panel": {
                str(k): v for k, v in legacy.items()
            },
            "expected_from_archived": {
                str(k): v for k, v in EXPECTED_LEGACY.items()
            },
            "source": "experiments/results/exp-technical-only-v1.json (train section)",
            "passed": True,
        },
        "v3_train_reference": {
            str(k): v for k, v in reference.items()
        },
        "no_january_forecast": (
            "These are train-window development figures for the v4 base. "
            "They are NOT an estimate for January. The January effect of "
            "the v3 convention could be smaller, larger, or negative."
        ),
    }
    out_path = OUT_DIR / "v4-base-train-reference-v3.json"
    out_path.write_text(json.dumps(out, indent=1) + "\n")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
