"""Research-to-preview comparison trace (synthetic only).

Traces BOTH paths on the SAME deterministic synthetic inputs:
  Path A = the daily preview (trend engine: composite_signal /
           composite_score / trend_quality_score, from the agentic-p0
           repo, imported read-only).
  Path B = H7 (h7-c1c, the January candidate) as a comparison of
           convenience, NOT an equivalent design. H7's signal is the
           c1c_panel z-score composite; selection is signal_to_weights
           (top-5 by c1c, positive-only guard).

No real data is read. No reserved window is opened. No broker calls,
no orders, no strategy changes. Fictional dates in 2030.

Scenarios (all on the same trace day, 2030-01-03):
  (1) Regime-pass day with genuine candidates (SPY passes the regime
      gate; several symbols qualify for Path A; H7 has positive c1c).
  (2) Tie near the cutoff: C and D have IDENTICAL features, so an
      exact tie in decision_score (Path A) and in c1c (Path B),
      straddling Path A's 5th/6th cutoff.
  (3) Existing holding: E was entered on Day 0 (2030-01-02) and is
      held entering the trace day (in state.open_entries for Path A;
      locked by min-hold for Path B).

Config values are the production defaults for --mode regular
(config.py): target_n_positions=5, min_trend_quality=3.0,
min_momentum=0.0, min_relative_strength_63=0.0,
min_decision_score=10.25, max_entry_rvol=0.55,
max_quote_spread_pct=0.005, min_dollar_volume=5,000,000,
regime: SPY above SMA-50/200, SMA-20 above SMA-50, positive
momentum, drawdown >= -10%, rvol <= 25%.
H7 config: max_positions=5, rebalance_every=5, min_hold_days=10,
positive_only=False (default).
"""

import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# Read-only imports: the preview's engine from the agentic-p0 repo,
# the research engine from this repo. Nothing is copied or modified.
sys.path.insert(0, "/home/hatch/workspace/stock-thesis")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from trade_signal import (  # noqa: E402
    composite_score,
    composite_signal,
    trend_quality_score,
)
from backtest import BacktestConfig, signal_to_weights  # noqa: E402
from r2_panels import c1c_panel  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent
TRACE_DAY = "2030-01-03"  # fictional Friday; Day 0 = 2030-01-02

# ----------------------------------------------------------------------
# Synthetic features (trace day, 2030-01-03).
# Each symbol: the feature values the preview's build_feature_frame
# would produce, plus ret_63 / drawdown_63 (needed for H7's c1c and
# for the preview's relative-strength checks) and volume.
# C and D are IDENTICAL in every feature (the tie).
# E was entered on Day 0 and is held entering the trace day.
# H is a mean-reversion name: negative momentum / negative 63d return /
# low RSI / deep drawdown / high rvol — rejected by the preview,
# favoured by H7.
# ----------------------------------------------------------------------
FEATURES = {
    # symbol: dict(close, sma_20, sma_50, mom_126_21, obv_slope_20,
    #   kvo_hist, rsi_14, mfi_14, rvol_20, ret_63, drawdown_63, volume)
    "A": dict(close=100.0, sma_20=98.0, sma_50=95.0, mom_126_21=0.15,
              obv_slope_20=1.0, kvo_hist=1.0, rsi_14=55.0, mfi_14=60.0,
              rvol_20=0.20, ret_63=0.12, drawdown_63=-0.03, volume=2_000_000),
    "F": dict(close=120.0, sma_20=115.0, sma_50=110.0, mom_126_21=0.12,
              obv_slope_20=1.0, kvo_hist=1.0, rsi_14=58.0, mfi_14=62.0,
              rvol_20=0.22, ret_63=0.11, drawdown_63=-0.03, volume=1_800_000),
    "G": dict(close=90.0, sma_20=88.0, sma_50=85.0, mom_126_21=0.11,
              obv_slope_20=1.0, kvo_hist=1.0, rsi_14=57.0, mfi_14=61.0,
              rvol_20=0.24, ret_63=0.10, drawdown_63=-0.04, volume=1_600_000),
    "E": dict(close=70.0, sma_20=68.0, sma_50=66.0, mom_126_21=0.12,
              obv_slope_20=1.0, kvo_hist=1.0, rsi_14=52.0, mfi_14=58.0,
              rvol_20=0.22, ret_63=0.11, drawdown_63=-0.04, volume=1_400_000),
    "D": dict(close=80.0, sma_20=78.0, sma_50=76.0, mom_126_21=0.06,
              obv_slope_20=1.0, kvo_hist=1.0, rsi_14=52.0, mfi_14=60.0,
              rvol_20=0.30, ret_63=0.07, drawdown_63=-0.04, volume=1_200_000),
    "C": dict(close=80.0, sma_20=78.0, sma_50=76.0, mom_126_21=0.06,
              obv_slope_20=1.0, kvo_hist=1.0, rsi_14=52.0, mfi_14=60.0,
              rvol_20=0.30, ret_63=0.07, drawdown_63=-0.04, volume=1_200_000),
    "B": dict(close=50.0, sma_20=49.0, sma_50=48.0, mom_126_21=0.05,
              obv_slope_20=1.0, kvo_hist=-1.0, rsi_14=50.0, mfi_14=55.0,
              rvol_20=0.25, ret_63=0.08, drawdown_63=-0.05, volume=1_500_000),
    "H": dict(close=30.0, sma_20=32.0, sma_50=35.0, mom_126_21=-0.05,
              obv_slope_20=-1.0, kvo_hist=-1.0, rsi_14=32.0, mfi_14=30.0,
              rvol_20=0.40, ret_63=-0.08, drawdown_63=-0.15, volume=3_000_000),
}
# Candidate (seed) order for the universe screen. D is listed BEFORE C,
# so the stable sort breaks the C/D tie in D's favour for Path A.
# (The universe is sorted by dollar volume desc, ties by candidate order;
# C and D have identical dollar volume, so candidate order decides.)
CANDIDATE_ORDER = ["A", "F", "G", "E", "D", "C", "B", "H"]
# SPY (benchmark) features for the regime gate.
SPY = dict(close=600.0, sma_20=590.0, sma_50=580.0, sma_200=550.0,
           mom_126_21=0.08, drawdown_63=-0.02, rvol_20=0.15, ret_63=0.06)
# Sector benchmark 63d return (all symbols in one sector).
SECTOR_RET_63 = 0.05
# E's entry: selected on Day 0 (2030-01-02), held entering the trace day.
HELD_ENTERING_DAY = {"E": {"entry_day": "2030-01-02", "entry_price": 68.0}}

# Production defaults (--mode regular, config.py).
CFG = dict(
    target_n_positions=5,
    min_trend_quality=3.0,
    min_momentum=0.0,
    min_relative_strength_63=0.0,
    min_sector_relative_strength_63=0.0,
    min_decision_score=10.25,
    max_entry_rvol=0.55,
    max_quote_spread_pct=0.005,
    min_dollar_volume=5_000_000.0,
    target_position_rvol=0.12,
    min_vol_scale=0.25,
    max_vol_scale=1.00,
    regime_max_drawdown_63=0.10,
    regime_max_rvol_20=0.25,
)
# H7 config (registered): max_positions=5, rebalance_every=5,
# min_hold_days=10, positive_only=False (default).
H7_CFG = BacktestConfig(
    long_only=True, max_positions=5, rebalance_every=5, min_hold_days=10,
)


def _clamp(x, low=0.0, high=1.0):
    return max(low, min(high, x))


def _decision_rank(row, spread_pct, score, quality, rel_strength,
                   sector_rel_strength):
    """Faithful reimplementation of strategy_runner._decision_rank
    (strategy_runner.py ~2228). decision_score = sum of components."""
    momentum = float(row.get("mom_126_21", 0.0))
    rvol = float(row.get("rvol_20", CFG["max_entry_rvol"]))
    dollar_volume = float(row.get("close", 0.0)) * float(row.get("volume", 0.0))
    rel = None if rel_strength is None or pd.isna(rel_strength) else float(rel_strength)
    srel = None if sector_rel_strength is None or pd.isna(sector_rel_strength) else float(sector_rel_strength)
    rel_component = 0.0 if rel is None else _clamp((rel + 0.05) / 0.20) * 1.5
    sector_rel_component = 0.0 if srel is None else _clamp((srel + 0.03) / 0.15) * 1.0
    components = {
        "signal": float(score),
        "trend": float(quality) * 0.8,
        "momentum": _clamp(momentum / 0.30) * 2.0,
        "relative_strength": rel_component,
        "sector_relative_strength": sector_rel_component,
        "volatility": _clamp(1.0 - (rvol / max(CFG["max_entry_rvol"], 0.01))) * 1.25,
        "spread": _clamp(1.0 - (spread_pct / max(CFG["max_quote_spread_pct"], 0.0001))),
        "liquidity": _clamp(math.log10(max(dollar_volume, 1.0) / max(CFG["min_dollar_volume"], 1.0)) / 2.0),
    }
    return {"decision_score": sum(components.values()), "components": components,
            "dollar_volume": dollar_volume, "spread_pct": spread_pct}


def _regime_check(spy):
    """Faithful reimplementation of filters.market_regime's checks."""
    checks = {
        "above_sma_50": spy["close"] > spy["sma_50"],
        "above_sma_200": spy["close"] > spy["sma_200"],
        "sma_20_above_sma_50": spy["sma_20"] > spy["sma_50"],
        "positive_momentum": spy["mom_126_21"] > 0,
        "drawdown_ok": spy["drawdown_63"] >= -CFG["regime_max_drawdown_63"],
        "volatility_ok": spy["rvol_20"] <= CFG["regime_max_rvol_20"],
    }
    failures = []
    if not checks["above_sma_50"]:
        failures.append("benchmark below 50-day average")
    if not checks["above_sma_200"]:
        failures.append("benchmark below 200-day average")
    if not checks["sma_20_above_sma_50"]:
        failures.append("short trend below medium trend")
    if not checks["positive_momentum"]:
        failures.append("benchmark momentum negative")
    if not checks["drawdown_ok"]:
        failures.append("benchmark 63-day drawdown below cap")
    if not checks["volatility_ok"]:
        failures.append("benchmark realized volatility above cap")
    return {"ok": not failures, "reason": "ok" if not failures else "; ".join(failures),
            "checks": checks}


def _feature_frame(symbol):
    """One-row feature frame for a symbol (the trace day)."""
    f = FEATURES[symbol]
    cols = ["close", "sma_20", "sma_50", "mom_126_21", "obv_slope_20",
            "kvo_hist", "rsi_14", "mfi_14", "rvol_20"]
    return pd.DataFrame([{c: f[c] for c in cols}],
                        index=pd.DatetimeIndex([TRACE_DAY]))


def trace_path_a():
    """Path A: the daily preview (trend engine), reimplemented from
    strategy_runner.run_daily's selection loop, in order."""
    stages = {}
    # --- Input timestamp ---
    # The run is at 16:15 ET on the trace day; bars end on the latest
    # completed session (the trace day itself, close 16:00 ET).
    stages["input_timestamp"] = {
        "decision_time": "2030-01-03 16:15 ET",
        "bars_through": "2030-01-03 close (latest completed session)",
        "note": "Real-time decision at 16:15 ET; features use bars "
                "through the trace day's close.",
    }
    # --- Regime gate ---
    regime = _regime_check(SPY)
    stages["regime_gate"] = regime
    # --- Universe screen (dollar volume, price, spread) ---
    # All 8 symbols pass: dollar_volume = close * volume >= $5M.
    universe = []
    for sym in CANDIDATE_ORDER:
        f = FEATURES[sym]
        dv = f["close"] * f["volume"]
        universe.append({"symbol": sym, "dollar_volume": dv,
                         "screen_pass": dv >= CFG["min_dollar_volume"]})
    # Sorted by dollar volume desc, ties by candidate order.
    universe.sort(key=lambda u: (-u["dollar_volume"], CANDIDATE_ORDER.index(u["symbol"])))
    stages["universe_screen"] = {
        "configured": len(CANDIDATE_ORDER),
        "screened": [u["symbol"] for u in universe],
        "order": [u["symbol"] for u in universe],
    }
    # --- Per-symbol eligibility + ranking ---
    per_symbol = {}
    candidates = []
    for u in universe:
        sym = u["symbol"]
        f = FEATURES[sym]
        frame = _feature_frame(sym)
        direction = composite_signal(frame).iloc[-1]
        score = float(composite_score(frame).iloc[-1])
        quality = float(trend_quality_score(frame).iloc[-1])
        rel_strength = f["ret_63"] - SPY["ret_63"]
        sector_rs = f["ret_63"] - SECTOR_RET_63
        # Filters, in the order run_daily applies them.
        skip = None
        if pd.isna(f["rsi_14"]) or pd.isna(f["mfi_14"]) or pd.isna(f["mom_126_21"]):
            skip = ("indicators", "required indicators unavailable")
        elif f["mom_126_21"] < CFG["min_momentum"]:
            skip = ("signal", "momentum below minimum")
        elif rel_strength < CFG["min_relative_strength_63"]:
            skip = ("signal", f"63-day relative strength {rel_strength:.2%} below 0.00%")
        elif sector_rs < CFG["min_sector_relative_strength_63"]:
            skip = ("signal", f"63-day sector relative strength {sector_rs:.2%} below 0.00%")
        elif quality < CFG["min_trend_quality"]:
            skip = ("signal", "trend quality below minimum")
        elif f["rvol_20"] > CFG["max_entry_rvol"]:
            skip = ("risk", "realized volatility above cap")
        elif direction == "no_trade":
            skip = ("signal", "no trade signal")
        rank = None
        if skip is None:
            # Quote is valid for every symbol here (spread 0.10% < 0.50%
            # cap, fresh); downside_ok passes (rvol <= cap, no gap).
            rank = _decision_rank(f, 0.001, score, quality, rel_strength, sector_rs)
            if rank["decision_score"] < CFG["min_decision_score"]:
                skip = ("signal", f"decision score {rank['decision_score']:.2f} "
                                   f"below minimum {CFG['min_decision_score']:.2f}")
        per_symbol[sym] = {
            "direction": direction, "composite_score": round(score, 4),
            "trend_quality": round(quality, 4),
            "decision_score": round(rank["decision_score"], 4) if rank else None,
            "decision_components": ({k: round(v, 4) for k, v in rank["components"].items()}
                                    if rank else None),
            "relative_strength_63": round(rel_strength, 4),
            "sector_relative_strength_63": round(sector_rs, 4),
            "skip": skip,
        }
        if skip is None:
            candidates.append({"symbol": sym, "direction": direction,
                               "score": score, "trend_quality": quality,
                               "decision_score": rank["decision_score"]})
    # Rank by (decision_score, composite_score, trend_quality) desc.
    # Python's sort is stable, so an exact tie keeps candidate order
    # (universe order = dollar volume desc, then seed order).
    candidates.sort(key=lambda c: (c["decision_score"], c["score"], c["trend_quality"]),
                    reverse=True)
    stages["per_symbol"] = per_symbol
    stages["ranking"] = [{"symbol": c["symbol"],
                          "decision_score": round(c["decision_score"], 4),
                          "composite_score": round(c["score"], 4),
                          "trend_quality": round(c["trend_quality"], 4)}
                         for c in candidates]
    selected = candidates[:CFG["target_n_positions"]]
    stages["selected_top5"] = [c["symbol"] for c in selected]
    # --- Sizing skips: already-open / untracked existing position ---
    # E is in state.open_entries (entered Day 0). No new order for E.
    sizing = []
    new_orders = []
    for c in selected:
        sym = c["symbol"]
        if sym in HELD_ENTERING_DAY:
            sizing.append({"symbol": sym, "stage": "sizing", "reason": "already open"})
        else:
            new_orders.append(sym)
    stages["sizing"] = sizing
    stages["new_orders"] = new_orders
    stages["held_unchanged"] = sorted(HELD_ENTERING_DAY)
    return stages


def trace_path_b():
    """Path B: H7 (h7-c1c) as a comparison of convenience.
    Signal = c1c_panel (real function); selection = signal_to_weights
    (real function) with H7's registered config."""
    stages = {}
    # --- Input timestamp ---
    # The backtest is date-indexed: the signal at day t's close is
    # computed from data up to and including day t; it enters at
    # day t+1's open (v3). No wall-clock decision time exists.
    stages["input_timestamp"] = {
        "signal_date": TRACE_DAY,
        "bars_through": "2030-01-03 close",
        "entry": "2030-01-06 open (next open after the trace day; "
                 "2030-01-04/05 are the weekend)",
        "note": "Date-indexed replay; the signal at the trace day's "
                "close enters at the next open. No 16:15 ET decision.",
    }
    # --- Regime gate: NONE for H7 ---
    # H7's panel carries no regime mask (the mask lives in the v4 BASE
    # panel only). H7 is evaluated on every day.
    stages["regime_gate"] = {
        "ok": True, "reason": "no regime gate in H7",
        "note": "H7's c1c panel has no regime mask; the regime gate "
                "exists only in the v4 base panel.",
    }
    # --- Eligibility: none beyond a non-NaN signal ---
    # c1c_panel fills NaN with 0.0, so every symbol is eligible.
    stages["eligibility"] = {
        "rule": "every symbol with a (non-NaN) c1c score is eligible",
        "eligible": sorted(FEATURES),
        "note": "No momentum floor, no relative-strength floor, no "
                "quote, downside, or memory check.",
    }
    # --- Signal: the real c1c_panel on synthetic features ---
    days = pd.DatetimeIndex([TRACE_DAY])
    feats = {}
    for sym, f in FEATURES.items():
        cols = ["rvol_20", "ret_63", "mom_126_21", "drawdown_63", "rsi_14"]
        feats[sym] = pd.DataFrame([{c: f[c] for c in cols}], index=days)
    panel = c1c_panel(feats, days, sorted(FEATURES))
    c1c = {sym: round(float(panel.loc[TRACE_DAY, sym]), 4) for sym in sorted(FEATURES)}
    stages["c1c_scores"] = c1c
    stages["c1c_ranking"] = sorted(c1c, key=lambda s: (-c1c[s], s))
    # --- Selection: the real signal_to_weights ---
    weights = signal_to_weights(panel, H7_CFG)
    wrow = weights.loc[TRACE_DAY]
    selected = [s for s in wrow.index if wrow[s] > 0]
    stages["selected"] = selected
    stages["weights"] = {s: round(float(wrow[s]), 4) for s in selected}
    stages["selection_rule"] = (
        "top-5 by c1c; if any of the top-5 is positive, drop the "
        "non-positive ones (positive-only guard, default off but the "
        "guard applies when a positive exists)")
    # --- Existing holding: min-hold locking ---
    # E was entered on Day 0; min-hold is 10 days, so E is locked and
    # kept regardless of today's c1c rank. The engine reserves locked
    # holdings first and funds new positions from remaining capital.
    stages["existing_holding"] = {
        "held": sorted(HELD_ENTERING_DAY),
        "treatment": "kept via min-hold locking (10 days from Day 0 "
                     "entry); locked holdings are reserved first, new "
                     "positions are funded only from remaining capital",
        "e_in_top5": "E" in selected,
    }
    return stages


def main():
    a = trace_path_a()
    b = trace_path_b()
    # --- First point of divergence ---
    # Stage-by-stage agreement.
    stages = []
    # Input timestamp: same bars, different timing semantics.
    stages.append({
        "stage": "input timestamp",
        "path_a": "16:15 ET decision; bars through 2030-01-03 close",
        "path_b": "signal at 2030-01-03 close; enters 2030-01-06 open",
        "agree": "partial",
        "classification": "not comparable",
        "note": "Same synthetic bars through the trace day's close, "
                "but a wall-clock 16:15 ET decision and a date-indexed "
                "replay do not share a timestamp semantics.",
    })
    # Regime gate.
    stages.append({
        "stage": "regime gate",
        "path_a": f"passes ({a['regime_gate']['reason']})",
        "path_b": "no regime gate in H7 (always evaluated)",
        "agree": "no",
        "classification": "intentional",
        "note": "The regime gate is a live-loop risk control. H7 has "
                "none; the mask lives only in the v4 base panel.",
    })
    # Eligibility.
    a_cands = [c["symbol"] for c in a["ranking"]]
    a_rejected = {s: a["per_symbol"][s]["skip"] for s in FEATURES
                  if a["per_symbol"][s]["skip"] is not None}
    stages.append({
        "stage": "eligibility",
        "path_a": f"{len(a_cands)} candidates; rejects H "
                  f"({a_rejected['H'][1]})",
        "path_b": f"all {len(FEATURES)} symbols eligible; H ranked 1st "
                  f"(c1c {b['c1c_scores']['H']})",
        "agree": "no",
        "classification": "intentional",
        "note": "FIRST DIVERGENCE. Path A excludes H (negative "
                "momentum / negative relative strength); Path B ranks "
                "H first (most oversold). Opposite criteria by design: "
                "trend-following vs mean-reversion.",
    })
    # Ranking.
    a_rank = [c["symbol"] for c in a["ranking"]]
    b_rank = b["c1c_ranking"]
    stages.append({
        "stage": "ranking",
        "path_a": "by decision_score desc: " + ", ".join(a_rank),
        "path_b": "by c1c desc: " + ", ".join(b_rank),
        "agree": "no",
        "classification": "intentional",
        "note": "The rankings are near-reversed: Path A's top pick (A) "
                "is Path B's last; Path B's top pick (H) is rejected by "
                "Path A. Trend vs reversion, by design.",
    })
    # Tie near the cutoff.
    a_top5 = a["selected_top5"]
    tie_a = "D 5th, C 6th (exact tie in decision_score 13.385; stable "
    tie_a += "sort keeps candidate order: D listed before C)"
    b_tie = (f"C and D tied in c1c ({b['c1c_scores']['C']}); "
             "nlargest breaks the tie alphabetically (C before D)")
    stages.append({
        "stage": "tie near the cutoff",
        "path_a": tie_a,
        "path_b": b_tie,
        "agree": "no",
        "classification": "intentional",
        "note": "Same tied pair, opposite tie-breaks: Path A uses "
                "candidate (dollar-volume / seed) order; Path B uses "
                "alphabetical order via nlargest.",
    })
    # Final selections.
    stages.append({
        "stage": "final selections",
        "path_a": f"top-5 {a_top5}; E skipped at sizing ('already "
                  f"open'); new orders {a['new_orders']}",
        "path_b": f"selected {b['selected']} (weights {b['weights']}); "
                  f"E kept via min-hold locking",
        "agree": "no",
        "classification": "intentional",
        "note": "Path A places no new order for an already-held name "
                "(it occupies a top-5 slot); Path B keeps the holding "
                "via min-hold and funds new names from remaining "
                "capital.",
    })
    # --- Assertions (the trace's checks) ---
    # 1. Regime passes on the synthetic day.
    assert a["regime_gate"]["ok"], "regime should pass on the synthetic day"
    # 2. C and D are exactly tied in decision_score (Path A).
    assert (a["per_symbol"]["C"]["decision_score"]
            == a["per_symbol"]["D"]["decision_score"]), "C/D decision tie"
    # 3. C and D are exactly tied in c1c (Path B).
    assert b["c1c_scores"]["C"] == b["c1c_scores"]["D"], "C/D c1c tie"
    # 4. H is rejected by Path A and ranked 1st by Path B.
    assert a["per_symbol"]["H"]["skip"] is not None, "H must be rejected by A"
    assert b["c1c_ranking"][0] == "H", "H must rank 1st for B"
    # 5. E is in Path A's top-5 and skipped at sizing.
    assert "E" in a["selected_top5"], "E must be in A's top-5"
    assert any(s["symbol"] == "E" for s in a["sizing"]), "E must be skipped at sizing"
    # 6. Path A's top pick is Path B's last pick (near-reversed ranking).
    assert a_rank[0] == "A" and b_rank[-1] == "A", "A must be A's top and B's last"
    # 7. The two selected sets differ.
    assert set(a["new_orders"]) != set(b["selected"]), "selections must differ"
    out = {
        "check": "research-to-preview-comparison-v1",
        "synthetic": True,
        "trace_day": TRACE_DAY,
        "path_a": a,
        "path_b": b,
        "stage_table": stages,
        "first_divergence": {
            "stage": "eligibility",
            "classification": "intentional",
            "summary": "Path A rejects H (momentum below minimum / "
                       "negative relative strength); Path B ranks H "
                       "1st by c1c (most oversold). The engines select "
                       "on opposite criteria.",
        },
        "assertions_passed": True,
    }
    (OUT_DIR / "research-to-preview-comparison-v1.json").write_text(
        json.dumps(out, indent=2, default=str))
    print(json.dumps({
        "path_a_ranking": a_rank,
        "path_a_top5": a_top5,
        "path_a_new_orders": a["new_orders"],
        "path_a_rejected": {s: a_rejected[s][1] for s in a_rejected},
        "path_b_c1c": b["c1c_scores"],
        "path_b_ranking": b_rank,
        "path_b_selected": b["selected"],
        "path_b_weights": b["weights"],
        "first_divergence": "eligibility (intentional)",
        "assertions_passed": True,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
