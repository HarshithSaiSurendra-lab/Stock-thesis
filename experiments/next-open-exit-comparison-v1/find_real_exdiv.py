"""Find a REAL ex-dividend date for a stock held by H7 or the anchor (train window).

Addition 2 to the v3 next-open exit comparison (Dec 6, 2026 ~20:03 EST).

Method:
  - Raw prices: the research cache (r2.load_r2_data, unadjusted).
  - Adjusted prices: experiments/backtest-engine-correction-v2-ownership/
    adjusted_bars/ (Alpaca Adjustment.ALL — total-return, which already
    includes dividends).
  - The ratio adj_close / raw_close is the cumulative adjustment factor.
    On a dividend ex-date the factor steps UP by 1 / (1 - div_yield)
    (the adjusted price does NOT drop by the dividend, the raw price
    does), so a small upward step (0.2%-5%) in the ratio is an ex-date.
    A split is a LARGE step (2x, 3x, 10x, ...) and is excluded.
    Implied div_yield = 1 - ratio[d-1] / ratio[d]; div per share =
    div_yield x raw_close[d-1].
  - "Held" means the symbol has a positive target weight on the
    ex-date in the Check 2 adjusted-feature signal panels (the same
    panels the comparison driver regenerates), i.e. the engine's
    signal_to_weights (rebal 5 / min-hold 10 config) is > 0 there.
    The weight held ON the ex-date is set by the signal the day
    before, so a positive target weight on the ex-date means the
    stock is held across the ex-date.

Reconciliation (for the chosen ex-date):
  - Adjusted path: total return = adj_close[d] / adj_close[d-1] - 1
    (the dividend is already included in the adjusted prices; NO
    separate dividend credit is added).
  - Raw path: total return = raw price return + dividend yield
    = (raw_close[d] / raw_close[d-1] - 1) + div / raw_close[d-1]
    (the dividend is credited exactly once, on the ex-date).
  - The two must agree (to within a few bps — the adjustment's
    second-order term). If they agree, the adjusted-price path does
    NOT double-count the dividend.

Development-only, train window only (2024-01-02..2026-08-17). The
frozen holdout, fresh window, and challenger window are NOT read.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "h7-adjusted-rebuild-v1"))

from backtest import BacktestConfig, signal_to_weights  # noqa: E402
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
    print(f"train={train_days.min().date()}..{train_days.max().date()} ({len(train_days)} days)")

    # --- Price panels (raw + adjusted) on the train window ---
    adj_data = h7drv._load_adjusted_bars()
    adj_close_full = pd.DataFrame(
        {s: f["close"] for s, f in adj_data.bars.items()}
    ).sort_index()
    adj_open_full = pd.DataFrame(
        {s: f["open"] for s, f in adj_data.bars.items()}
    ).sort_index()
    raw_close_full = pd.DataFrame(
        {s: f["close"] for s, f in d["data"].bars.items()}
    ).sort_index()
    raw_close_full.index = h7drv._norm_index(raw_close_full.index)
    raw_open_full = pd.DataFrame(
        {s: f["open"] for s, f in d["data"].bars.items()}
    ).sort_index()
    raw_open_full.index = h7drv._norm_index(raw_open_full.index)

    adj_close = adj_close_full.loc[train_days]
    adj_open = adj_open_full.loc[train_days]
    raw_close = raw_close_full.loc[train_days]
    raw_open = raw_open_full.loc[train_days]

    # --- Scan for ex-date candidates (small upward ratio steps) ---
    common_syms = sorted(set(adj_close.columns) & set(raw_close.columns))
    print(f"symbols in both raw and adjusted: {len(common_syms)}")
    candidates = []
    for sym in common_syms:
        ac = adj_close[sym]
        rc = raw_close[sym]
        both = pd.DataFrame({"adj": ac, "raw": rc}).dropna()
        if len(both) < 10:
            continue
        ratio = both["adj"] / both["raw"]
        step = ratio / ratio.shift(1)
        # Small upward step (0.2%-5%) = a dividend ex-date. Large
        # steps (splits) and downward steps (reverse splits) excluded.
        for dt, s in step.items():
            if pd.notna(s) and 1.002 < float(s) < 1.05:
                prev = ratio.shift(1).loc[dt]
                div_yield = 1.0 - float(prev) / float(ratio.loc[dt])
                div_per_share = div_yield * float(both["raw"].shift(1).loc[dt])
                candidates.append({
                    "symbol": sym,
                    "ex_date": str(pd.Timestamp(dt).date()),
                    "ratio_step": round(float(s), 6),
                    "div_yield": round(div_yield, 6),
                    "div_per_share": round(div_per_share, 4),
                    "raw_close_prev": round(float(both["raw"].shift(1).loc[dt]), 4),
                    "raw_close_ex": round(float(both["raw"].loc[dt]), 4),
                })
    print(f"ex-date candidates (0.2%-5% ratio step): {len(candidates)}")

    # --- Held symbols: regenerate the Check 2 adjusted-feature panels ---
    mixed_data = h7drv._mixed_bars(adj_data, d["data"])
    cfg_env = TradingConfig.from_env()
    _, adj_features = _feature_panels(adj_data)
    _, mixed_features = _feature_panels(mixed_data)
    _, adj_variants = build_signal_variants(adj_data, cfg_env)
    _, mixed_variants = build_signal_variants(mixed_data, cfg_env)
    score = d["score"].loc[train_days_raw]
    score.index = train_days
    composite_raw = d["composite"].loc[train_days_raw]
    composite_raw.index = train_days
    h7_adj_signal = r2.c1c_panel(adj_features, train_days, symbols)
    anchor_adj_signal = r2.v3_selection(
        score, mixed_variants["v1_composite"].loc[train_days]
    )
    h7_cfg = BacktestConfig(cost_bps=0.0, long_only=True, max_positions=5,
                            rebalance_every=5, min_hold_days=10)
    anc_cfg = BacktestConfig(cost_bps=0.0, long_only=True, max_positions=60,
                             rebalance_every=5, min_hold_days=10)
    h7_w = signal_to_weights(h7_adj_signal, h7_cfg)
    anc_w = signal_to_weights(anchor_adj_signal, anc_cfg)
    # Held on a date = positive target weight that date (the target
    # weight on the ex-date reflects the signal the day before, i.e.
    # the weight held across the ex-date).
    held = {}
    for sym in common_syms:
        h7_days = set()
        anc_days = set()
        if sym in h7_w.columns:
            h7_days = set(h7_w.index[h7_w[sym] > 0])
        if sym in anc_w.columns:
            anc_days = set(anc_w.index[anc_w[sym] > 0])
        held[sym] = {"h7": h7_days, "anchor": anc_days}

    # --- Filter candidates to ones held across the ex-date ---
    held_candidates = []
    for c in candidates:
        ex = pd.Timestamp(c["ex_date"])
        by = []
        if ex in held[c["symbol"]]["h7"]:
            by.append("h7")
        if ex in held[c["symbol"]]["anchor"]:
            by.append("anchor")
        if by:
            c2 = dict(c)
            c2["held_by"] = by
            # The target weight on the ex-date (the weight held across it).
            w = {}
            if "h7" in by:
                w["h7"] = round(float(h7_w.loc[ex, c["symbol"]]), 4)
            if "anchor" in by:
                w["anchor"] = round(float(anc_w.loc[ex, c["symbol"]]), 4)
            c2["target_weight_on_ex_date"] = w
            held_candidates.append(c2)
    print(f"candidates held by H7 or anchor on the ex-date: {len(held_candidates)}")
    for c in held_candidates:
        print(f"  {c['symbol']} {c['ex_date']} div ${c['div_per_share']:.4f} "
              f"(yield {c['div_yield']*100:.3f}%) held_by={c['held_by']} "
              f"w={c['target_weight_on_ex_date']}")

    if not held_candidates:
        print("NO held ex-date candidate found.")
        return 1

    # --- Pick the clearest one: prefer a clean, isolated ex-date ---
    # (no other ratio step within +-5 trading days, yield 0.3%-3%,
    #  and a well-known payer). Prefer H7-held over anchor-only.
    def _score(c):
        ex = pd.Timestamp(c["ex_date"])
        near = [x for x in candidates
                if x["symbol"] == c["symbol"]
                and abs((pd.Timestamp(x["ex_date"]) - ex).days) <= 7
                and x["ex_date"] != c["ex_date"]]
        isolated = 0 if near else 1
        h7_bonus = 1 if "h7" in c["held_by"] else 0
        y = c["div_yield"]
        yield_ok = 1 if 0.003 <= y <= 0.03 else 0
        return (isolated, h7_bonus, yield_ok, -abs(y - 0.01))
    held_candidates.sort(key=_score, reverse=True)
    chosen = held_candidates[0]
    print(f"\nCHOSEN: {chosen['symbol']} ex-date {chosen['ex_date']} "
          f"div ${chosen['div_per_share']:.4f} held_by={chosen['held_by']}")

    # --- Reconcile the two paths on the chosen ex-date ---
    sym = chosen["symbol"]
    ex = pd.Timestamp(chosen["ex_date"])
    idx = train_days.get_loc(ex)
    prev = train_days[idx - 1]
    adj_ret = float(adj_close.loc[ex, sym]) / float(adj_close.loc[prev, sym]) - 1.0
    raw_ret = float(raw_close.loc[ex, sym]) / float(raw_close.loc[prev, sym]) - 1.0
    div_yield = chosen["div_yield"]
    div = chosen["div_per_share"]
    raw_plus_div = raw_ret + div_yield
    # Overnight moves (open vs prior close).
    raw_overnight = float(raw_open.loc[ex, sym]) / float(raw_close.loc[prev, sym]) - 1.0
    adj_overnight = float(adj_open.loc[ex, sym]) / float(adj_close.loc[prev, sym]) - 1.0
    # Intraday moves.
    raw_intraday = float(raw_close.loc[ex, sym]) / float(raw_open.loc[ex, sym]) - 1.0
    adj_intraday = float(adj_close.loc[ex, sym]) / float(adj_open.loc[ex, sym]) - 1.0
    reconciliation = {
        "symbol": sym,
        "ex_date": chosen["ex_date"],
        "prev_date": str(prev.date()),
        "div_per_share": div,
        "div_yield": div_yield,
        "held_by": chosen["held_by"],
        "target_weight_on_ex_date": chosen["target_weight_on_ex_date"],
        "prices": {
            "raw_close_prev": round(float(raw_close.loc[prev, sym]), 4),
            "raw_open_ex": round(float(raw_open.loc[ex, sym]), 4),
            "raw_close_ex": round(float(raw_close.loc[ex, sym]), 4),
            "adj_close_prev": round(float(adj_close.loc[prev, sym]), 4),
            "adj_open_ex": round(float(adj_open.loc[ex, sym]), 4),
            "adj_close_ex": round(float(adj_close.loc[ex, sym]), 4),
        },
        "adjusted_path_total_return": round(adj_ret, 6),
        "raw_price_return": round(raw_ret, 6),
        "raw_price_return_plus_dividend": round(raw_plus_div, 6),
        "paths_agree_pp": round((adj_ret - raw_plus_div) * 100, 4),
        "overnight": {
            "raw_overnight_return": round(raw_overnight, 6),
            "adj_overnight_return": round(adj_overnight, 6),
        },
        "intraday": {
            "raw_intraday_return": round(raw_intraday, 6),
            "adj_intraday_return": round(adj_intraday, 6),
        },
    }
    print(json.dumps(reconciliation, indent=1))

    out = {
        "experiment_id": "next-open-exit-comparison-v1",
        "note": "Real ex-dividend example (Addition 2). Adjusted prices are "
                "Alpaca Adjustment.ALL (total-return, dividend already "
                "included). Raw prices are unadjusted. The dividend is "
                "inferred from the adj/raw ratio step on the ex-date and "
                "must be verified against the issuer's dividend history.",
        "n_candidates": len(candidates),
        "n_held_candidates": len(held_candidates),
        "held_candidates": held_candidates,
        "chosen": chosen,
        "reconciliation": reconciliation,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "real-exdiv-example-v1.json").write_text(json.dumps(out, indent=1))
    print(f"\nWrote {OUT_DIR / 'real-exdiv-example-v1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
