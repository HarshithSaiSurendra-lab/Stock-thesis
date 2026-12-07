"""H7 held weights around SRE's Mar 20, 2024 ex-date (Dec 6, 2026 follow-up).

Question 1(b): the report chose SRE because H7 had a TARGET weight of 0.2 on
the ex-date (Mar 20). But the engine's held weight on day d is the LAGGED
target from day d-1, and the v3 dividend credit on the ex-date goes to w_prev
(the weight held the day BEFORE the ex-date). So a target weight ON the
ex-date does NOT by itself mean the dividend was earned. This script
regenerates the Check 2 H7 adjusted-feature signal, computes target weights
(signal_to_weights, rebal 5 / min-hold 10) AND held weights (the same 1-bar
lag the engine uses), and reports SRE's target and held weights on the
trading days around Mar 19-20, 2024, plus whether the dividend was earned.

Development-only, train window only. No January adoption, no candidate changes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "h7-adjusted-rebuild-v1"))

from backtest import BacktestConfig, _lag_weights, signal_to_weights  # noqa: E402
from config import TradingConfig  # noqa: E402
from research_runner import _feature_panels, build_signal_variants  # noqa: E402
import r2_panels as r2  # noqa: E402
import run_h7_adjusted_rebuild as h7drv  # noqa: E402

OUT_DIR = REPO / "experiments" / "next-open-exit-comparison-v1"


def main() -> int:
    d = r2.load_r2_data()
    train_days_raw = d["train_days"]
    train_days = h7drv._norm_index(train_days_raw)
    symbols = sorted(d["score"].columns)

    adj_data = h7drv._load_adjusted_bars()
    mixed_data = h7drv._mixed_bars(adj_data, d["data"])
    cfg_env = TradingConfig.from_env()
    _, adj_features = _feature_panels(adj_data)
    _, mixed_features = _feature_panels(mixed_data)
    _, adj_variants = build_signal_variants(adj_data, cfg_env)
    _, mixed_variants = build_signal_variants(mixed_data, cfg_env)
    h7_adj_signal = r2.c1c_panel(adj_features, train_days, symbols)
    h7_cfg = BacktestConfig(cost_bps=0.0, long_only=True, max_positions=5,
                            rebalance_every=5, min_hold_days=10)
    h7_target = signal_to_weights(h7_adj_signal, h7_cfg)
    h7_held = _lag_weights(h7_target)
    # w_prev on a date = held weight the day before (the v3 dividend base).
    h7_w_prev = h7_held.shift(1).fillna(0.0)

    sym = "SRE"
    # Trading days around the ex-date.
    ex = pd.Timestamp("2024-03-20")
    idx = train_days.get_loc(ex)
    window = train_days[max(0, idx - 6): idx + 4]
    rows = []
    for dt in window:
        t = float(h7_target.loc[dt, sym]) if sym in h7_target.columns else 0.0
        h = float(h7_held.loc[dt, sym]) if sym in h7_held.columns else 0.0
        wp = float(h7_w_prev.loc[dt, sym]) if sym in h7_w_prev.columns else 0.0
        rows.append({
            "date": str(dt.date()),
            "target_weight": round(t, 4),
            "held_weight": round(h, 4),
            "w_prev": round(wp, 4),
        })
    print("SRE target / held / w_prev around the ex-date:")
    for r in rows:
        mark = "  <-- ex-date" if r["date"] == "2024-03-20" else ""
        print(f"  {r['date']}: target {r['target_weight']:.4f}  held {r['held_weight']:.4f}  "
              f"w_prev {r['w_prev']:.4f}{mark}")

    # The dividend is credited on the ex-date to w_prev (held the day before).
    ex_row = [r for r in rows if r["date"] == "2024-03-20"][0]
    prev_row = [r for r in rows if r["date"] == "2024-03-19"][0]
    held_before = prev_row["held_weight"]  # held on Mar 19 (day before ex-date)
    held_on_ex = ex_row["held_weight"]     # held on Mar 20 (the ex-date)
    div_earned = ex_row["w_prev"] > 0
    # How much of the dividend (per $1 of portfolio) would v3 credit?
    div_yield = 0.62 / 71.09
    div_credit = ex_row["w_prev"] * div_yield
    out = {
        "experiment_id": "next-open-exit-comparison-v1",
        "note": "H7 target vs held weights around SRE Mar 20, 2024 ex-date.",
        "symbol": sym,
        "ex_date": "2024-03-20",
        "prev_date": "2024-03-19",
        "window": rows,
        "held_on_mar_19": held_before,
        "held_on_mar_20": held_on_ex,
        "target_on_mar_20": ex_row["target_weight"],
        "w_prev_on_ex_date": ex_row["w_prev"],
        "dividend_earned_by_h7": div_earned,
        "div_credit_per_dollar_of_portfolio": round(div_credit, 6),
        "conclusion": (
            "SRE was HELD before the ex-date; the dividend was earned by H7."
            if div_earned else
            "SRE was NOT held before the ex-date; the dividend was NOT earned "
            "by H7 (the price reconciliation still stands, but the example "
            "does not demonstrate an earned dividend)."
        ),
    }
    print(json.dumps(out, indent=1))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "sre-held-weights-v1.json").write_text(json.dumps(out, indent=1))
    print(f"Wrote {OUT_DIR / 'sre-held-weights-v1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
