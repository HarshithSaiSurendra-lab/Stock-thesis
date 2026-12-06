"""Ownership replay: v2-on-raw vs v2-on-adjusted (split/dividend-adjusted prices).

Replays every development design that used the affected code (the v2 engine
+ the raw price cache) with the SAME signal but split/dividend-adjusted
opens/closes (Alpaca Adjustment.ALL, fetched Dec 6, 2026 into
experiments/backtest-engine-correction-v2-ownership/adjusted_bars/).

The replay is a PURE RETURN recomputation, not a re-selection: the held
weights are a deterministic function of the signal only (signal_to_weights
+ lag + min-hold never touch prices), so the adjusted run must produce
IDENTICAL weights to the raw run. That identity is asserted for every
design/cost — if it ever fails, the replay is not a pure return correction
and the output is not written.

For each design:
  1. LEGACY reproduction: run the legacy engine on raw closes; must match
     the saved results JSON exactly (same as the Dec 4 report). STOP if not.
  2. V2-RAW reproduction: run run_backtest_v2 on raw opens/closes; must
     match the Dec 4 v2engine JSON exactly. STOP if not.
  3. V2-ADJUSTED replay: run run_backtest_v2 on adjusted opens/closes
     (same signal, same cfg). Assert weights identical to step 2.
  4. Artifact exposure: for each of the 13 in-window corporate actions,
     the weight held that day (affected symbol) and that symbol's exact
     contribution to the day's portfolio-return difference
     (raw minus adjusted), computed from the continuing/new decomposition.

TRAIN ONLY (2024-01-02..2026-08-17; adaptive ranker 2025-08-01..2026-08-17).
The frozen holdout, fresh window, and Feb-Mar 2027 challenger window are
NOT run. No results file is overwritten; this writes
experiments/backtest-engine-correction-v2-ownership/ownership-replay-v1.json.

The 13 in-window corporate actions (verified, see
experiments/backtest-engine-correction-v2-ownership/data-verification-v1.md):
all 11 are real, correctly dated splits/spin-offs; the adjusted series
removes every one. SRE 2023-08-22 (2:1) is pre-train and listed only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "backtest-engine-correction-v1"))

from backtest import BacktestConfig, run_backtest  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402

OUT_DIR = REPO / "experiments" / "backtest-engine-correction-v2-ownership"
RESULTS = REPO / "experiments" / "results"
V1_DIR = REPO / "experiments" / "backtest-engine-correction-v1"
ADJ_DIR = OUT_DIR / "adjusted_bars"

COSTS = (0.0, 10.0, 20.0)

# symbol, date, kind, ratio, raw close return that day, adjusted close return
ARTIFACTS = [
    ("WMT", "2024-02-26", "split 3:1", -0.661, +0.0176),
    ("GE", "2024-04-02", "spin-off GEV 1:4", -0.2218, -0.0242),
    ("NVDA", "2024-06-10", "split 10:1", -0.899, +0.0090),
    ("CMG", "2024-06-26", "split 50:1", -0.980, +0.0035),
    ("AVGO", "2024-07-15", "split 10:1", -0.899, +0.0095),
    ("PANW", "2024-12-16", "split 2:1", -0.485, +0.0308),
    ("ORLY", "2025-06-10", "split 15:1", -0.932, +0.0211),
    ("DD", "2025-11-03", "spin-off Qnity 1:2", -0.575, +0.0171),
    ("NFLX", "2025-11-17", "split 10:1", -0.901, -0.0081),
    ("NOW", "2025-12-18", "split 5:1", -0.804, -0.0204),
    ("BKNG", "2026-04-06", "split 25:1", -0.958, +0.0506),
    ("DD", "2026-06-24", "REVERSE split 1:3", +1.9531, -0.0166),
    ("CRWD", "2026-07-02", "split 4:1", -0.749, +0.0030),
]


def _load_adjusted(index, columns):
    """Adjusted opens/closes aligned exactly to (index, columns).

    Reads the per-symbol adjusted CSVs (plain-date index), reindexes to
    the panel index (tz-naive dates) and columns. Falls back to the raw
    cached bars for any symbol missing from the adjusted cache and
    reports it (a fallback means that symbol's artifact, if any, is NOT
    corrected in the replay — it must be named, not silently kept).
    Returns (adj_opens, adj_closes, fallback_symbols).

    INDEX ALIGNMENT (load-bearing): the raw-cache panel index carries a
    04:00/05:00 wall time (the date-boundary bug — see the v3 design
    doc), while the adjusted CSVs are plain midnight dates. Reindexing
    the adjusted series straight to the panel index matches NOTHING and
    returns all-NaN, which the engine's ``fillna(0.0)`` in
    ``_open_close_returns`` then silently turns into zero returns
    (0.0000 at 0bps, cost-drag only at 10/20bps). So the lookup is done
    on the NORMALIZED index and the result is re-labelled with the
    original panel index, so it aligns exactly with the signal in
    ``run_backtest_v2`` (which requires identical indices).
    """
    from run_real_backtest import _load_cached_bars

    raw_data = _load_cached_bars()
    idx = pd.DatetimeIndex(index)
    norm = idx.normalize()
    assert norm.is_unique, "panel index has duplicate dates after normalize()"
    adj_opens = pd.DataFrame(index=idx, columns=columns, dtype=float)
    adj_closes = pd.DataFrame(index=idx, columns=columns, dtype=float)
    fallback = []
    for sym in columns:
        path = ADJ_DIR / f"{sym}.csv"
        if path.exists():
            df = pd.read_csv(path, parse_dates=["timestamp"])
            df["date"] = pd.to_datetime(df["timestamp"]).dt.normalize()
            df = df.set_index("date").sort_index()
            o = df["open"].reindex(norm)
            c = df["close"].reindex(norm)
            if o.isna().any() or c.isna().any():
                # Genuine data gap on a panel date: fall back to raw
                # for this symbol and NAME it (do not silently keep a
                # NaN, which the engine would read as a zero return).
                fallback.append(sym)
                frame = raw_data.bars[sym]
                adj_opens[sym] = frame["open"].reindex(idx)
                adj_closes[sym] = frame["close"].reindex(idx)
            else:
                o.index = idx
                c.index = idx
                adj_opens[sym] = o
                adj_closes[sym] = c
        else:
            fallback.append(sym)
            frame = raw_data.bars[sym]
            adj_opens[sym] = frame["open"].reindex(idx)
            adj_closes[sym] = frame["close"].reindex(idx)
    assert not adj_opens.isna().any().any(), "adjusted opens still contain NaN"
    assert not adj_closes.isna().any().any(), "adjusted closes still contain NaN"
    return adj_opens, adj_closes, fallback


def _trade_count(weights: pd.DataFrame) -> int:
    held = weights.fillna(0.0)
    return int(((held > 0) & (held.shift(1).fillna(0.0) <= 0)).sum().sum())


def _total_return(res) -> float:
    ending = float(res.equity_curve.iloc[-1]) if not res.equity_curve.empty else 1.0
    return round(ending - 1.0, 4)


def _weights_identical(w1: pd.DataFrame, w2: pd.DataFrame) -> dict:
    a = w1.fillna(0.0)
    b = w2.fillna(0.0)
    if not a.index.equals(b.index) or not list(a.columns) == list(b.columns):
        return {"identical": False, "reason": "shape/index mismatch"}
    diff = float(np.abs(a.values - b.values).max()) if a.size else 0.0
    return {"identical": diff < 1e-12, "max_abs_diff": diff}


def _artifact_day_contribution(held_w, opens_raw, closes_raw, opens_adj, closes_adj,
                               symbol, date):
    """Exact contribution of one symbol to the day's raw-minus-adjusted return.

    The portfolio's daily return is sum over symbols of
    w_cont * r_close + w_new * r_intra. The difference between the raw
    and adjusted runs on date d for symbol s is
      w_cont[s,d] * (r_close_raw - r_close_adj)
      + w_new[s,d] * (r_intra_raw - r_intra_adj).
    The cost term is identical in both runs, so it cancels. Returns the
    contribution in fractional units (e.g. -0.18 = -18pp on that day).
    """
    w = held_w.fillna(0.0)
    # The panel index carries a 04:00/05:00 wall time (the date-boundary
    # bug); the artifact date is a plain midnight date. Match on the
    # NORMALIZED date, then use the positional row — all four price
    # frames share the same index as w, so positional access is exact.
    d = pd.Timestamp(date).normalize()
    norm_idx = pd.DatetimeIndex(w.index).normalize()
    if d not in norm_idx or symbol not in w.columns:
        return None
    i = int(norm_idx.get_loc(d))
    if i == 0:
        return None
    w_today = float(w.iloc[i][symbol])
    w_prev = float(w.iloc[i - 1][symbol])
    w_cont = min(w_today, w_prev)
    w_new = max(0.0, w_today - w_prev)
    if w_cont == 0.0 and w_new == 0.0:
        return {"weight_held": 0.0, "w_cont": 0.0, "w_new": 0.0,
                "contribution": 0.0, "held": False}
    def _ret(opens, closes):
        r_close = (float(closes.iloc[i][symbol]) / float(closes.iloc[i - 1][symbol]) - 1.0
                   if pd.notna(closes.iloc[i][symbol]) and pd.notna(closes.iloc[i - 1][symbol])
                   and float(closes.iloc[i - 1][symbol]) != 0 else 0.0)
        o = float(opens.iloc[i][symbol])
        c = float(closes.iloc[i][symbol])
        r_intra = (c / o - 1.0) if pd.notna(o) and o > 0 and pd.notna(c) else 0.0
        return r_close, r_intra
    rc_raw, ri_raw = _ret(opens_raw, closes_raw)
    rc_adj, ri_adj = _ret(opens_adj, closes_adj)
    contrib = w_cont * (rc_raw - rc_adj) + w_new * (ri_raw - ri_adj)
    return {"weight_held": round(w_today, 4), "w_cont": round(w_cont, 4),
            "w_new": round(w_new, 4), "contribution": round(float(contrib), 6),
            "held": True,
            "raw_close_ret": round(rc_raw, 4), "adj_close_ret": round(rc_adj, 4)}


def _replay(opens_raw, closes_raw, opens_adj, closes_adj, signal, cfg):
    """Legacy (raw) + v2-raw + v2-adjusted for one design/cost.

    Returns a dict with the three total returns, the trades, the v2-raw
    and v2-adjusted daily returns and weights, and the weight-identity
    check. Raises if the legacy or v2-raw run fails.
    """
    leg = run_backtest(closes_raw, signal, cfg)
    raw = run_backtest_v2(opens_raw, closes_raw, signal, cfg)
    adj = run_backtest_v2(opens_adj, closes_adj, signal, cfg)
    return {
        "legacy_total_return": _total_return(leg),
        "legacy_trades": _trade_count(leg.weights),
        "v2_raw_total_return": _total_return(raw),
        "v2_raw_trades": _trade_count(raw.weights),
        "v2_raw_daily": raw.daily_returns,
        "v2_raw_weights": raw.weights,
        "v2_raw_capital_check": raw.stats.get("capital_check"),
        "v2_raw_open_fallbacks": raw.stats.get("open_fallback_count"),
        "v2_adj_total_return": _total_return(adj),
        "v2_adj_trades": _trade_count(adj.weights),
        "v2_adj_daily": adj.daily_returns,
        "v2_adj_weights": adj.weights,
        "v2_adj_capital_check": adj.stats.get("capital_check"),
        "v2_adj_open_fallbacks": adj.stats.get("open_fallback_count"),
        "weights_identical": _weights_identical(raw.weights, adj.weights),
    }


def _artifact_exposure(held_w, opens_raw, closes_raw, opens_adj, closes_adj):
    """Per-artifact-date exposure for one design (weights from the v2-raw run)."""
    out = []
    for sym, date, kind, raw_ret, adj_ret in ARTIFACTS:
        d = pd.Timestamp(date)
        row = {"symbol": sym, "date": date, "kind": kind,
               "raw_close_ret": raw_ret, "adj_close_ret": adj_ret}
        c = _artifact_day_contribution(held_w, opens_raw, closes_raw,
                                       opens_adj, closes_adj, sym, d)
        if c is None:
            row["in_window"] = False
        else:
            row["in_window"] = True
            row.update(c)
        out.append(row)
    return out


def _summarise(replay, opens_raw, closes_raw, opens_adj, closes_adj):
    """Compact JSON-able summary of one design/cost replay."""
    return {
        "legacy_total_return": replay["legacy_total_return"],
        "legacy_trades": replay["legacy_trades"],
        "v2_raw_total_return": replay["v2_raw_total_return"],
        "v2_raw_trades": replay["v2_raw_trades"],
        "v2_adj_total_return": replay["v2_adj_total_return"],
        "v2_adj_trades": replay["v2_adj_trades"],
        "v2_adj_minus_v2_raw_pp": round(
            (replay["v2_adj_total_return"] - replay["v2_raw_total_return"]) * 100, 2),
        "weights_identical": replay["weights_identical"],
        "v2_raw_capital_check": replay["v2_raw_capital_check"],
        "v2_adj_capital_check": replay["v2_adj_capital_check"],
        "v2_raw_open_fallbacks": replay["v2_raw_open_fallbacks"],
        "v2_adj_open_fallbacks": replay["v2_adj_open_fallbacks"],
        "artifact_exposure": _artifact_exposure(
            replay["v2_raw_weights"], opens_raw, closes_raw, opens_adj, closes_adj),
    }


# ---------------------------------------------------------------------------
# Section 1: v2/v3 train (registered + construction (a))
# ---------------------------------------------------------------------------

def section_v2v3_train(output, failures):
    from config import TradingConfig
    from research_runner import build_v2_signal, slice_research_window
    from run_real_backtest import _load_cached_bars

    saved = json.loads((RESULTS / "exp-technical-v3-train.json").read_text())
    v2saved = json.loads((V1_DIR / "exp-technical-v3-train-v2engine.json").read_text())
    cfg_env = TradingConfig.from_env()
    data = _load_cached_bars()
    assert data is not None
    holdout_dates = json.loads((REPO / "experiments" / "holdout_dates.json").read_text())
    train_start, train_end = holdout_dates["train_start"], holdout_dates["train_end"]
    holdout_start, holdout_end = holdout_dates["holdout_start"], holdout_dates["holdout_end"]
    from datetime import date as _date, timedelta as _timedelta
    prices, v2_signal = build_v2_signal(data, cfg_env)
    slice_end = str(_date.fromisoformat(holdout_end) + _timedelta(days=1))
    prices, v2_signal = slice_research_window(prices, {"v2": v2_signal}, train_start, slice_end)
    v2_signal = v2_signal["v2"]
    train_prices = prices.loc[prices.index < holdout_start]
    train_signal = v2_signal.loc[train_prices.index]
    opens_full = pd.DataFrame(
        {s: f["open"] for s, f in data.bars.items()}).sort_index()
    train_opens_raw = opens_full.reindex(index=train_prices.index,
                                         columns=train_signal.columns)
    train_closes_raw = train_prices[train_signal.columns]
    train_opens_adj, train_closes_adj, fallback = _load_adjusted(
        train_prices.index, train_signal.columns)
    print(f"[v2/v3 train] adjusted fallback symbols (raw used): {fallback}")
    if fallback:
        failures.append(f"v2/v3 train: adjusted fallback for {fallback}")

    sec = {"executions": {}}
    for exec_name, exec_cfg in (
        ("registered_v2", {"rebalance_every": 5, "min_hold_days": 5}),
        ("construction_a", {"rebalance_every": 1, "min_hold_days": 1}),
    ):
        ex = {"rebalance_every": exec_cfg["rebalance_every"],
              "min_hold_days": exec_cfg["min_hold_days"], "costs": {}}
        for cost in COSTS:
            for flag, key in ((False, "v2"), (True, "v3")):
                cfg = BacktestConfig(cost_bps=cost, long_only=True, max_positions=5,
                                     rebalance_every=exec_cfg["rebalance_every"],
                                     min_hold_days=exec_cfg["min_hold_days"],
                                     positive_only=flag)
                rep = _replay(train_opens_raw, train_closes_raw,
                              train_opens_adj, train_closes_adj,
                              train_signal, cfg)
                # Legacy reproduction vs the saved train JSON
                # (executions.<exec>.<v2|v3>_cost_<c>bps.total_return).
                saved_ref = saved["executions"][exec_name][
                    f"{key}_cost_{int(cost)}bps"]["total_return"]
                if rep["legacy_total_return"] != saved_ref:
                    failures.append(
                        f"v2/v3 train {exec_name} {key} @{int(cost)}bps legacy "
                        f"{rep['legacy_total_return']} != saved {saved_ref}")
                # v2-raw reproduction vs the Dec 4 v2engine JSON.
                v2ref = v2saved["executions"][exec_name][f"corrected_cost_{int(cost)}bps"][key]
                if rep["v2_raw_total_return"] != v2ref["total_return"]:
                    failures.append(
                        f"v2/v3 train {exec_name} {key} @{int(cost)}bps v2-raw "
                        f"{rep['v2_raw_total_return']} != Dec4 {v2ref['total_return']}")
                if not rep["weights_identical"]["identical"]:
                    failures.append(
                        f"v2/v3 train {exec_name} {key} @{int(cost)}bps weights differ "
                        f"(max {rep['weights_identical'].get('max_abs_diff')})")
                ex["costs"].setdefault(f"cost_{int(cost)}bps", {})[key] = _summarise(
                    rep, train_opens_raw, train_closes_raw,
                    train_opens_adj, train_closes_adj)
                print(f"  [v2/v3 {exec_name} {key} @{int(cost):.0f}bps] legacy "
                      f"{rep['legacy_total_return']:+.4f} v2-raw "
                      f"{rep['v2_raw_total_return']:+.4f} v2-adj "
                      f"{rep['v2_adj_total_return']:+.4f} "
                      f"({(rep['v2_adj_total_return']-rep['v2_raw_total_return'])*100:+.2f}pp) "
                      f"weights_identical={rep['weights_identical']['identical']}")
        sec["executions"][exec_name] = ex
    output["v2_v3_train"] = sec


# ---------------------------------------------------------------------------
# Section 2: adaptive ranker A/B/C
# ---------------------------------------------------------------------------

def section_adaptive_ranker(output, failures):
    import adaptive_ranker as ar

    saved = json.loads((RESULTS / "exp-adaptive-ranker-v1.json").read_text())
    v2saved = json.loads((V1_DIR / "exp-adaptive-ranker-v1-v2engine.json").read_text())
    raw = ar.load_raw()
    panels = ar.build_panels(raw["bars"], raw["cfg"], raw["filings"], raw["scores"])
    rows = ar.build_learning_dataset(panels)
    index = panels["index"]
    symbols = panels["symbols"]
    eval_start = pd.Timestamp(ar.EVAL_START)
    eval_end = pd.Timestamp(ar.DEV_END)
    eval_idx = index[(index >= eval_start) & (index <= eval_end)]
    assert len(eval_idx) == 262
    prices_eval = panels["prices"].loc[eval_idx]
    regime_eval = panels["regime"].loc[eval_idx]
    sig_a = panels["v2"].loc[eval_idx].fillna(0.0)

    def _load_saved_predictions(path, eval_idx, symbols):
        df = pd.read_csv(path, parse_dates=["decision_date"])
        panel = df.pivot(index="decision_date", columns="symbol", values="prediction")
        panel.index = pd.to_datetime(panel.index)
        return panel.reindex(index=eval_idx, columns=symbols)

    pred_b = _load_saved_predictions(
        RESULTS / "exp-adaptive-ranker-v1-predictions-b.csv", eval_idx, symbols)
    pred_c = _load_saved_predictions(
        RESULTS / "exp-adaptive-ranker-v1-predictions-c.csv", eval_idx, symbols)
    elig = pd.DataFrame(False, index=eval_idx, columns=symbols)
    for sym in symbols:
        ok = pd.Series(True, index=eval_idx)
        for name in ar.TECH_FEATURES:
            ok &= panels["features"][sym].loc[eval_idx, name].notna()
        elig[sym] = ok
    sig_b = ar.to_signal_panel(pred_b, regime_eval, elig)
    sig_c = ar.to_signal_panel(pred_c, regime_eval, elig)
    opens_full = pd.DataFrame(
        {s: f["open"] for s, f in raw["bars"].items()}).sort_index()
    opens_full.index = pd.to_datetime(opens_full.index).normalize()
    opens_eval_raw = opens_full.reindex(index=prices_eval.index,
                                        columns=sig_a.columns)
    opens_eval_adj, closes_eval_adj, fallback = _load_adjusted(
        prices_eval.index, sig_a.columns)
    print(f"[adaptive ranker] adjusted fallback symbols (raw used): {fallback}")
    if fallback:
        failures.append(f"adaptive ranker: adjusted fallback for {fallback}")

    signals = {"A_composite_v2": sig_a, "B_frozen_ridge": sig_b,
               "C_retrained_ridge": sig_c}
    sec = {"arms": {}}
    for name, sig in signals.items():
        arm = {"costs": {}}
        for cost in COSTS:
            cfg = BacktestConfig(cost_bps=cost, long_only=True, max_positions=5,
                                 rebalance_every=1, min_hold_days=1)
            rep = _replay(opens_eval_raw, prices_eval,
                          opens_eval_adj, closes_eval_adj, sig, cfg)
            ref = saved[f"cost_{int(cost)}bps"][name]
            if rep["legacy_total_return"] != ref["total_return"]:
                failures.append(
                    f"adaptive {name} @{int(cost)}bps legacy "
                    f"{rep['legacy_total_return']} != saved {ref['total_return']}")
            v2ref = v2saved["corrected"][f"cost_{int(cost)}bps"][name]
            if rep["v2_raw_total_return"] != v2ref["total_return"]:
                failures.append(
                    f"adaptive {name} @{int(cost)}bps v2-raw "
                    f"{rep['v2_raw_total_return']} != Dec4 {v2ref['total_return']}")
            if not rep["weights_identical"]["identical"]:
                failures.append(
                    f"adaptive {name} @{int(cost)}bps weights differ")
            arm["costs"][f"cost_{int(cost)}bps"] = _summarise(
                rep, opens_eval_raw, prices_eval, opens_eval_adj, closes_eval_adj)
            print(f"  [adaptive {name} @{int(cost):.0f}bps] legacy "
                  f"{rep['legacy_total_return']:+.4f} v2-raw "
                  f"{rep['v2_raw_total_return']:+.4f} v2-adj "
                  f"{rep['v2_adj_total_return']:+.4f} "
                  f"({(rep['v2_adj_total_return']-rep['v2_raw_total_return'])*100:+.2f}pp)")
        sec["arms"][name] = arm
    output["adaptive_ranker"] = sec


# ---------------------------------------------------------------------------
# Section 3: H3 / H7 / anchor v3
# ---------------------------------------------------------------------------

def section_h3_h7_anchor(output, failures):
    import r2_panels as r2
    from research_runner import _trade_count as _tc, evaluate_variants
    from run_real_backtest import _load_cached_bars

    calib = json.loads((RESULTS / "sprint-r2-calibration.json").read_text())
    v2saved = json.loads((V1_DIR / "exp-r2-h3-h7-train-v2engine.json").read_text())
    d = r2.load_r2_data()
    train_days = d["train_days"]
    prices = d["prices"].loc[train_days]
    score = d["score"].loc[train_days]
    composite = d["composite"].loc[train_days]
    v3_sel = r2.v3_selection(score, composite)
    sim = r2.lazy_prices_similarity(d["filings"])
    _, changer = r2.lazy_changer_panel(sim, train_days, sorted(d["score"].columns))
    panels = {
        "h3-lazy-veto-v3": r2.lazy_veto_selection(v3_sel, changer),
        "h7-c1c-reversion-rsi": r2.c1c_panel(d["features"], train_days,
                                            sorted(d["score"].columns)),
        "anchor-v3": v3_sel,
    }
    data = _load_cached_bars()
    opens_full = pd.DataFrame(
        {s: f["open"] for s, f in data.bars.items()}).sort_index()
    sec = {"designs": {}}
    for name, signal in panels.items():
        max_pos = 60 if name in ("h3-lazy-veto-v3", "anchor-v3") else 5
        signal = signal.reindex_like(prices)
        opens_raw = opens_full.reindex(index=prices.index, columns=signal.columns)
        closes_raw = prices[signal.columns]
        opens_adj, closes_adj, fallback = _load_adjusted(prices.index, signal.columns)
        print(f"[{name}] adjusted fallback symbols (raw used): {fallback}")
        if fallback:
            failures.append(f"{name}: adjusted fallback for {fallback}")
        entry = {"max_positions": max_pos, "costs": {}}
        for cost in COSTS:
            cfg = BacktestConfig(cost_bps=float(cost), long_only=True,
                                 max_positions=max_pos, rebalance_every=5,
                                 min_hold_days=10)
            rep = _replay(opens_raw, closes_raw, opens_adj, closes_adj, signal, cfg)
            if name == "anchor-v3":
                # Legacy anchor: +110.20%/+85.48%/+63.64% (Dec 4 report §5.3);
                # corrected anchor: +75.16%/+57.93%/+42.38%.
                leg_ref = {0.0: 1.1020, 10.0: 0.8548, 20.0: 0.6364}[cost]
                cor_ref = {0.0: 0.7516, 10.0: 0.5793, 20.0: 0.4238}[cost]
                if abs(rep["legacy_total_return"] - leg_ref) > 1e-4:
                    failures.append(
                        f"anchor @{int(cost)}bps legacy {rep['legacy_total_return']} "
                        f"!= Dec4 {leg_ref}")
                if abs(rep["v2_raw_total_return"] - cor_ref) > 1e-4:
                    failures.append(
                        f"anchor @{int(cost)}bps v2-raw {rep['v2_raw_total_return']} "
                        f"!= Dec4 {cor_ref}")
            else:
                reg = calib["designs"][name]["results"][f"cost_{int(cost)}bps"]
                if rep["legacy_total_return"] != reg["total_return"]:
                    failures.append(
                        f"{name} @{int(cost)}bps legacy {rep['legacy_total_return']} "
                        f"!= registered {reg['total_return']}")
                v2ref = v2saved["designs"][name]["corrected"][f"cost_{int(cost)}bps"]
                if rep["v2_raw_total_return"] != v2ref["total_return"]:
                    failures.append(
                        f"{name} @{int(cost)}bps v2-raw {rep['v2_raw_total_return']} "
                        f"!= Dec4 {v2ref['total_return']}")
            if not rep["weights_identical"]["identical"]:
                failures.append(f"{name} @{int(cost)}bps weights differ")
            entry["costs"][f"cost_{int(cost)}bps"] = _summarise(
                rep, opens_raw, closes_raw, opens_adj, closes_adj)
            print(f"  [{name} @{int(cost):.0f}bps] legacy "
                  f"{rep['legacy_total_return']:+.4f} v2-raw "
                  f"{rep['v2_raw_total_return']:+.4f} v2-adj "
                  f"{rep['v2_adj_total_return']:+.4f} "
                  f"({(rep['v2_adj_total_return']-rep['v2_raw_total_return'])*100:+.2f}pp)")
        sec["designs"][name] = entry
    output["h3_h7_anchor"] = sec


# ---------------------------------------------------------------------------
# Section 4: filing-delta v1 + 10k-only (cohort mirror)
# ---------------------------------------------------------------------------

def section_filing_delta(output, failures):
    import filing_delta as fd
    import r2_panels as r2
    from run_event_studies_v2engine import cohort_run, arm_stats, HORIZON, \
        MIN_HOLD_DAYS, MAX_POSITIONS, TILT

    d = r2.load_r2_data()
    train_days = d["train_days"]
    prices_train = d["prices"].loc[train_days]
    score = d["score"].loc[train_days]
    opens_full = pd.DataFrame(
        {s: f["open"] for s, f in d["data"].bars.items()}).sort_index()
    opens_raw = opens_full.reindex(index=prices_train.index,
                                   columns=prices_train.columns)
    opens_adj, closes_adj, fallback = _load_adjusted(
        prices_train.index, prices_train.columns)
    print(f"[filing-delta] adjusted fallback symbols (raw used): {fallback}")
    if fallback:
        failures.append(f"filing-delta: adjusted fallback for {fallback}")

    sec = {"studies": {}}
    for study_id, delta_file in (
        ("exp-filing-delta-v1", "exp-filing-delta-v1-delta-table.json"),
        ("exp-filing-delta-10k-only-v1", "exp-filing-delta-10k-only-v1-delta-table.json"),
    ):
        saved = json.loads((RESULTS / f"{study_id}.json").read_text())
        v2saved = json.loads((V1_DIR / "event-studies-v2engine.json").read_text())
        table = pd.read_json(RESULTS / delta_file)
        table["filing_date"] = pd.to_datetime(table["filing_date"])
        delta_panel = fd.carry_forward_delta(table, train_days, list(score.columns))
        score_adj = fd.tilted_score_panel(score, delta_panel, tilt=TILT)
        base_sel = r2.v2_selection(score)
        exp_sel = r2.v2_selection(score_adj)
        entry = {"arms": {}}
        for arm_name, sel in (("baseline", base_sel), ("experiment", exp_sel)):
            arm = {"costs": {}}
            for cost in COSTS:
                # Legacy via the registered function (exact original path).
                ref_blended, ref_turn, ref_trades = r2.cohort_daily_returns(
                    prices_train, sel, HORIZON, cost,
                    min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
                ref_stats = r2._series_stats(ref_blended)
                saved_arm = saved["portfolio"][arm_name][f"cost_{int(cost)}bps"]
                if abs(ref_stats["total_return"] - saved_arm["total_return"]) > 1e-9 \
                        or ref_trades != saved_arm["trades"]:
                    failures.append(
                        f"{study_id} {arm_name} @{int(cost)}bps legacy "
                        f"{ref_stats['total_return']} != saved {saved_arm['total_return']}")
                # v2-raw via the mirror (must match the Dec 4 v2engine JSON).
                mirror_raw = cohort_run(opens_raw, prices_train, sel, HORIZON, cost, "v2")
                cor_raw = arm_stats(mirror_raw)
                v2ref = v2saved["studies"][study_id]["portfolio_corrected"][arm_name][
                    f"cost_{int(cost)}bps"]
                if abs(cor_raw["total_return"] - v2ref["total_return"]) > 1e-9:
                    failures.append(
                        f"{study_id} {arm_name} @{int(cost)}bps v2-raw "
                        f"{cor_raw['total_return']} != Dec4 {v2ref['total_return']}")
                # v2-adjusted replay (same selections; weights must be identical).
                mirror_adj = cohort_run(opens_adj, closes_adj, sel, HORIZON, cost, "v2")
                cor_adj = arm_stats(mirror_adj)
                w_raw = mirror_raw["weights"].fillna(0.0)
                w_adj = mirror_adj["weights"].fillna(0.0)
                wid = _weights_identical(w_raw, w_adj)
                if not wid["identical"]:
                    failures.append(
                        f"{study_id} {arm_name} @{int(cost)}bps blended weights differ "
                        f"(max {wid.get('max_abs_diff')})")
                # Artifact exposure on the BLENDED weights (mean of cohorts).
                exposure = _artifact_exposure(
                    mirror_raw["weights"], opens_raw, prices_train,
                    opens_adj, closes_adj)
                arm["costs"][f"cost_{int(cost)}bps"] = {
                    "legacy_total_return": round(ref_stats["total_return"], 4),
                    "legacy_trades": ref_trades,
                    "v2_raw_total_return": round(cor_raw["total_return"], 4),
                    "v2_raw_trades": cor_raw["trades"],
                    "v2_adj_total_return": round(cor_adj["total_return"], 4),
                    "v2_adj_trades": cor_adj["trades"],
                    "v2_adj_minus_v2_raw_pp": round(
                        (cor_adj["total_return"] - cor_raw["total_return"]) * 100, 2),
                    "weights_identical": wid,
                    "artifact_exposure": exposure,
                }
                print(f"  [{study_id} {arm_name} @{int(cost):.0f}bps] legacy "
                      f"{ref_stats['total_return']:+.4f} v2-raw "
                      f"{cor_raw['total_return']:+.4f} v2-adj "
                      f"{cor_adj['total_return']:+.4f} "
                      f"({(cor_adj['total_return']-cor_raw['total_return'])*100:+.2f}pp)")
            entry["arms"][arm_name] = arm
        # Net diffs (experiment minus baseline) under each engine.
        for label, src in (("legacy", "legacy_total_return"),
                           ("v2_raw", "v2_raw_total_return"),
                           ("v2_adj", "v2_adj_total_return")):
            entry[f"net_diff_pp_{label}"] = {
                f"cost_{int(c)}bps": round(
                    (entry["arms"]["experiment"]["costs"][f"cost_{int(c)}bps"][src]
                     - entry["arms"]["baseline"]["costs"][f"cost_{int(c)}bps"][src]) * 100, 2)
                for c in COSTS}
        sec["studies"][study_id] = entry
    output["filing_delta"] = sec


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main() -> int:
    output = {
        "experiment_id": "ownership-replay-v1",
        "run_date": "2026-12-06",
        "note": "TRAIN ONLY. Replays the saved-weights (same signal, same cfg) "
                "against split/dividend-adjusted prices (Alpaca Adjustment.ALL). "
                "The frozen holdout, fresh window, and Feb-Mar 2027 challenger "
                "window are NOT run. No results file is overwritten.",
        "adjusted_cache": "experiments/backtest-engine-correction-v2-ownership/"
                          "adjusted_bars/ (134 symbols, Alignment 134/134 exact; "
                          "see data-verification-v1.md)",
        "artifacts": [
            {"symbol": s, "date": dt, "kind": k, "raw_close_ret": r, "adj_close_ret": a}
            for s, dt, k, r, a in ARTIFACTS],
    }
    failures = []
    print("== Section 1: v2/v3 train ==", flush=True)
    section_v2v3_train(output, failures)
    print("== Section 2: adaptive ranker ==", flush=True)
    section_adaptive_ranker(output, failures)
    print("== Section 3: H3 / H7 / anchor v3 ==", flush=True)
    section_h3_h7_anchor(output, failures)
    print("== Section 4: filing-delta v1 + 10k-only ==", flush=True)
    section_filing_delta(output, failures)
    output["reproduction_failures"] = failures
    output["all_reproductions_exact"] = not failures
    print(f"\nReproduction failures: {len(failures)}")
    for f in failures:
        print(f"  - {f}")
    if failures:
        print("STOPPING without writing output: a reproduction failed, so the "
              "corrected numbers are not comparable.")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "ownership-replay-v1.json"
    out_path.write_text(json.dumps(output, indent=2, default=str))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
