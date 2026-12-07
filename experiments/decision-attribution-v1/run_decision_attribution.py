"""Decision attribution v1 — does ATS pick better stocks than comparable
alternatives, or do its returns mostly reflect when it trades and which
sectors it holds?

Development-only, TRAIN window only (2024-01-02..2026-08-17 for H7/anchor;
2025-08-01..2026-08-17 for arm A). No reserved window is read. No trading
rule is changed, no parameter is retuned, no new design is registered.

Primary: H7 (C1c) + anchor v3, 658-day train window, adjusted-feature,
under v3 (the registered January engine). Secondary: arm A (composite v2),
262-day eval window, from the SAVED series in
experiments/attribution-composite-replay-v1/ (weights, signal, regime,
prices) — the prior Dec 4 attribution report's data.

Method (log space, each component the true log return of an actual
basket — NOT the mean of log returns, which understates a basket's
return by the cross-sectional variance drag; e.g. for arm A the
mean-of-logs EW is +14.5% while the true EW basket is +26.25%).
For a portfolio with held weights w_s(d) and simple close-to-close
returns r_s(d) on day d:
    R_cc(d)  = log(1 + sum_s w_s(d) * r_s(d))   (close-to-close portfolio)
    M(d)     = log(1 + mean_s r_s(d))           (EW eligible basket, 133)
    Rbar_sec(d) = mean of r_s(d) over s in sector
    S(d)     = log(1 + sum_sector w_sector(d) * Rbar_sector(d))
                                          (sector-matched basket: the
                                          portfolio's sector weights, the
                                          average stock within each sector)
    Allocation(d) = S(d) - M(d)  (sector effect: which sectors it holds)
    Selection(d)  = R_cc(d) - S(d)  (within-sector stock picking)
    Exec(d)  = log(1 + engine_ret_0bps(d)) - R_cc(d)
                                          (v3 exit/intraday decomposition
                                          vs close-to-close; zero when
                                          weights do not change)
    Costs(d) = log(1 + engine_ret_cost(d)) - log(1 + engine_ret_0bps(d))
  Summed over days (log space):
    log equity (v3, cost) = M + Allocation + Selection + Exec + Costs.
  Concentration: R_cc(top-5) - R_cc(top-20) on the same C1c signal
  (a RECONSTRUCTION diagnostic, not a registered design — the top-20
  is not a candidate; it exists only to isolate the breadth effect).
  Regime timing: H7 and the anchor use NO regime gate (verified from
  the signal construction: c1c_panel has no regime mask; v1_composite
  is the unmasked base). Timing = 0 by construction; verified
  empirically by counting flat days and splitting returns by the
  regime mask (computed from raw SPY features, same definition as the
  prior report).

Sector matching rule (stated BEFORE computing): a symbol's sector is
its GICS sector from sector_map.py (11 sectors, mapped to sector
ETFs). The sector-matched basket for a portfolio on day d holds, in
each sector, the EQUAL-WEIGHT average of the names in that sector on
that day (the portfolio's own picks are included in the sector
average — the leave-the-picks-out variant, which excludes the picks
from their sector averages, is reported alongside). The sector weight
is the portfolio's held weight in that sector that day. No
forward-looking information: sectors are fixed per symbol, returns
are that day's closes.

Leave-one-issuer-out (exact): recompute the whole decomposition with
the issuer removed from the portfolio (remaining weights renormalized
to sum to 1 each day) AND removed from its sector's average. The
reported "selection without X" is that recomputation, not a
subtraction. Cumulative exclusion (top 1 / top 3 / top 5) is the same
recomputation with the set removed.

Reproduction gates (driver stops with exit 1 if any fails):
  G1. v2 on adjusted opens/closes + adjusted signals reproduces the
      Check 2 figures (H7 +160.25/+139.37/+120.15, anchor
      +81.33/+63.54/+47.49 @0/10/20bps; trades 210/603).
  G2. v3 on adjusted opens/closes + adjusted signals reproduces the
      v3 comparison figures (H7 +184.16/+161.38/+140.40, anchor
      +104.26/+84.26/+66.20 @0/10/20bps).
  G3. Saved arm A series reproduce the prior report's aggregates
      (A @0bps +10.18%, EW +26.25% (log 0.2331), 559 trades,
      189 allowed / 73 blocked).

Usage: .venv/bin/python experiments/decision-attribution-v1/run_decision_attribution.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402
from backtest_v3 import run_backtest_v3  # noqa: E402
from config import TradingConfig  # noqa: E402
from research_runner import _feature_panels, _regime_mask, _trade_count, build_signal_variants  # noqa: E402
import r2_panels as r2  # noqa: E402
from sector_map import SECTOR_BENCHMARKS_BY_SYMBOL  # noqa: E402

OUT_DIR = REPO / "experiments" / "decision-attribution-v1"
ADJ_DIR = REPO / "experiments" / "backtest-engine-correction-v2-ownership" / "adjusted_bars"
ARM_A_DIR = REPO / "experiments" / "attribution-composite-replay-v1"

COSTS = (0.0, 10.0, 20.0)

EXPECTED_V2 = {
    "h7-c1c-reversion-rsi": {0.0: 1.6025, 10.0: 1.3937, 20.0: 1.2015, "trades": 210},
    "anchor-v3": {0.0: 0.8133, 10.0: 0.6354, 20.0: 0.4749, "trades": 603},
}
EXPECTED_V3 = {
    "h7-c1c-reversion-rsi": {0.0: 1.8416, 10.0: 1.6138, 20.0: 1.4040, "trades": 210},
    "anchor-v3": {0.0: 1.0426, 10.0: 0.8426, 20.0: 0.6620, "trades": 603},
}
EXPECTED_ARMA = {"ret_0bps": 0.1018, "ew_log": 0.2331, "trades": 559,
                 "allowed": 189, "blocked": 73}

FOLDS = [
    ("fold0", "2024-07-11", "2025-01-16"),
    ("fold1", "2025-01-17", "2025-07-28"),
    ("fold2", "2025-07-29", "2026-02-03"),
    ("fold3", "2026-02-04", "2026-08-12"),
]


def _norm_index(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    idx = pd.DatetimeIndex(idx)
    if getattr(idx, "tz", None) is not None:
        idx = idx.tz_convert(None)
    return idx.normalize()


def _load_adjusted_bars():
    from research_runner import ResearchData
    bars = {}
    for path in sorted(ADJ_DIR.glob("*.csv")):
        frame = pd.read_csv(path, index_col=0, parse_dates=True)
        frame.index = _norm_index(frame.index)
        frame = frame.sort_index()
        bars[path.stem] = frame[["open", "high", "low", "close", "volume"]]
    return ResearchData(bars, "alpaca-adjusted-ALL")


def _mixed_bars(adj, raw):
    bars = {}
    for sym, frame in adj.bars.items():
        mixed = frame.copy()
        if sym in raw.bars:
            raw_vol = raw.bars[sym]["volume"].copy()
            raw_vol.index = _norm_index(raw_vol.index)
            mixed["volume"] = raw_vol.reindex(mixed.index)
        bars[sym] = mixed
    return type(adj)(bars, "alpaca-adjusted-OHLC-plus-raw-volume")


def _run_engine(engine, opens, closes, signal, max_positions, cost):
    cfg = BacktestConfig(cost_bps=float(cost), long_only=True,
                         max_positions=max_positions, rebalance_every=5,
                         min_hold_days=10)
    return engine(opens, closes, signal, cfg)


def _simple_returns(closes: pd.DataFrame) -> pd.DataFrame:
    """Close-to-close SIMPLE returns (NaN on the first row)."""
    return closes / closes.shift(1) - 1.0


def _sector_of(symbol: str) -> str:
    return SECTOR_BENCHMARKS_BY_SYMBOL.get(symbol.upper(), "UNMAPPED")


def _sector_simple_returns(simple: pd.DataFrame,
                           exclude: frozenset = frozenset()) -> pd.DataFrame:
    """Per-sector equal-weight SIMPLE return per day (columns = sector).
    `exclude` removes issuers from their sector average."""
    sectors: dict[str, list[str]] = {}
    for sym in simple.columns:
        if sym in exclude:
            continue
        sectors.setdefault(_sector_of(sym), []).append(sym)
    out = {}
    for sec, syms in sectors.items():
        out[sec] = simple[syms].mean(axis=1)
    return pd.DataFrame(out, index=simple.index)


def _brinson(weights: pd.DataFrame, simple: pd.DataFrame,
             sector_ret: pd.DataFrame, exclude: frozenset = frozenset()) -> dict:
    """Daily Brinson decomposition in log space (log of simple means).

    R_cc = log(1 + sum_s w_s * r_s);  M = log(1 + mean_s r_s);
    S = log(1 + sum_sector w_sector * Rbar_sector).
    Allocation = S - M; Selection = R_cc - S. Exact per day (log space).
    `exclude` removes issuers from the portfolio (remaining weights
    renormalized to sum to 1 each day) AND from their sector average
    (sector_ret must already be computed with the same exclusion).
    """
    w = weights.copy()
    if exclude:
        w = w.drop(columns=[c for c in w.columns if c in exclude], errors="ignore")
    # Renormalize per day (days that go flat stay flat -> return 0).
    tot = w.sum(axis=1)
    w = w.div(tot, axis=0).fillna(0.0)
    sec_of_col = {s: _sector_of(s) for s in w.columns}
    w_sector = pd.DataFrame(index=w.index)
    for sec in sector_ret.columns:
        cols = [s for s in w.columns if sec_of_col[s] == sec]
        w_sector[sec] = w[cols].sum(axis=1) if cols else 0.0
    w_sector = w_sector.reindex(columns=sector_ret.columns, fill_value=0.0)
    r_cc_simple = (w * simple[w.columns]).sum(axis=1)
    m_simple = simple[w.columns].mean(axis=1) if not exclude else \
        simple[[c for c in simple.columns if c not in exclude]].mean(axis=1)
    s_simple = (w_sector * sector_ret).sum(axis=1)
    r_cc = np.log1p(r_cc_simple.fillna(0.0))
    m = np.log1p(m_simple.fillna(0.0))
    s = np.log1p(s_simple.fillna(0.0))
    alloc = s - m
    sel = r_cc - s
    return {
        "r_cc": r_cc, "market": m, "sector_matched": s,
        "allocation": alloc, "selection": sel,
        "totals_log": {
            "r_cc": float(r_cc.sum()), "market": float(m.sum()),
            "sector_matched": float(s.sum()),
            "allocation": float(alloc.sum()), "selection": float(sel.sum()),
        },
        "n_days": int(len(r_cc)),
    }


def _loo_issuer_selection(weights: pd.DataFrame, simple: pd.DataFrame,
                          exclude: frozenset) -> float:
    """Exact leave-one-issuer-out (or set-out) selection effect: the
    portfolio and the sector averages both exclude `exclude`."""
    sec_ret = _sector_simple_returns(simple, exclude=exclude)
    br = _brinson(weights, simple, sec_ret, exclude=exclude)
    return float(br["totals_log"]["selection"])


def _sector_matched_loo_picks(weights: pd.DataFrame, simple: pd.DataFrame,
                              sector_ret: pd.DataFrame) -> pd.Series:
    """Sector-matched basket EXCLUDING the portfolio's own picks from
    each sector average (leave-the-picks-out), in log space."""
    sec_of_col = {s: _sector_of(s) for s in weights.columns}
    sectors: dict[str, list[str]] = {}
    for s in weights.columns:
        sectors.setdefault(sec_of_col[s], []).append(s)
    s_loo = pd.Series(0.0, index=weights.index, dtype=float)
    fallback_days = 0
    for day in weights.index:
        held = set(weights.columns[weights.loc[day] > 0])
        total = 0.0
        for sec, syms in sectors.items():
            w_sec = float(weights.loc[day, syms].sum())
            if w_sec == 0:
                continue
            others = [s for s in syms if s not in held]
            if others:
                r_sec = float(simple.loc[day, others].mean())
            else:
                r_sec = float(simple.loc[day, syms].mean())
                fallback_days += 1
            total += w_sec * r_sec
        s_loo.loc[day] = np.log1p(total)
    s_loo.attrs["fallback_days"] = fallback_days
    return s_loo


def main() -> int:
    output: dict = {
        "experiment_id": "decision-attribution-v1",
        "note": "Development-only, train window only. H7 + anchor (658d, "
                "adjusted-feature, v3) primary; arm A (262d, saved series) "
                "secondary. No reserved window read. No trading rule "
                "changed, no parameter retuned, no new design registered.",
        "window_h7_anchor": {"start": "2024-01-02", "end": "2026-08-17",
                             "n_days": 658},
        "window_arm_a": {"start": "2025-08-01", "end": "2026-08-17",
                         "n_days": 262},
        "reproduction": {},
        "h7_anchor": {},
        "arm_a": {},
    }
    all_repro = True

    # ============ Build signals (same as the Check 2 driver) ============
    d = r2.load_r2_data()
    train_days_raw = d["train_days"]
    train_days = _norm_index(train_days_raw)
    symbols = sorted(d["score"].columns)
    score = d["score"].loc[train_days_raw]
    score.index = train_days
    composite_raw = d["composite"].loc[train_days_raw]
    composite_raw.index = train_days

    adj_data = _load_adjusted_bars()
    mixed_data = _mixed_bars(adj_data, d["data"])
    cfg_env = TradingConfig.from_env()
    _, adj_features = _feature_panels(adj_data)
    _, mixed_features = _feature_panels(mixed_data)
    _, adj_variants = build_signal_variants(adj_data, cfg_env)
    _, mixed_variants = build_signal_variants(mixed_data, cfg_env)
    adj_prices_full = pd.DataFrame(
        {s: f["close"] for s, f in adj_data.bars.items()}).sort_index()
    adj_opens_full = pd.DataFrame(
        {s: f["open"] for s, f in adj_data.bars.items()}).sort_index()
    adj_prices = adj_prices_full.loc[train_days]
    adj_opens = adj_opens_full.loc[train_days]
    h7_adj_signal = r2.c1c_panel(adj_features, train_days, symbols)
    anchor_adj_signal = r2.v3_selection(
        score, mixed_variants["v1_composite"].loc[train_days])

    # Regime mask (raw SPY features, same definition as the prior report)
    # — descriptive split only; neither H7 nor the anchor uses the gate.
    _, raw_features = _feature_panels(d["data"])
    regime = _regime_mask(raw_features["SPY"], cfg_env)
    regime.index = _norm_index(regime.index)
    regime = regime.reindex(train_days)
    output["regime"] = {
        "allowed_days": int(regime.sum()),
        "blocked_days": int((~regime).sum()),
        "source": "raw SPY features via research_runner._regime_mask "
                  "(same definition as the prior attribution report)",
    }
    print(f"train={train_days.min().date()}..{train_days.max().date()} "
          f"({len(train_days)} days); regime allowed "
          f"{int(regime.sum())} / blocked {int((~regime).sum())}")

    designs = {
        "h7-c1c-reversion-rsi": {"max_positions": 5, "signal": h7_adj_signal},
        "anchor-v3": {"max_positions": 60, "signal": anchor_adj_signal},
    }
    simple_adj = _simple_returns(adj_prices)
    sector_ret = _sector_simple_returns(simple_adj)
    br_by_name: dict = {}
    print(f"sectors: {list(sector_ret.columns)}; "
          f"unmapped symbols: "
          f"{sum(1 for s in adj_prices.columns if _sector_of(s) == 'UNMAPPED')}")

    for name, spec in designs.items():
        max_pos = spec["max_positions"]
        sig = spec["signal"].reindex_like(adj_prices)
        opens = adj_opens.reindex(index=adj_prices.index,
                                  columns=sig.columns)
        closes = adj_prices[sig.columns]
        entry: dict = {"max_positions": max_pos, "reproduction": {}}

        # ---- Gate G1: v2 reproduces the Check 2 figures ----
        v2_res = {}
        for cost in COSTS:
            res = _run_engine(run_backtest_v2, opens, closes, sig, max_pos, cost)
            ret = round(float(res.equity_curve.iloc[-1]) - 1.0, 4)
            tr = _trade_count(res.weights)
            v2_res[cost] = {"total_return": ret, "trades": tr}
            ok = (ret == EXPECTED_V2[name][cost]
                  and tr == EXPECTED_V2[name]["trades"])
            entry["reproduction"][f"v2_cost_{int(cost)}bps"] = bool(ok)
            all_repro &= ok
            print(f"  {name} v2 @{int(cost)}bps: {ret:+.4f} "
                  f"(exp {EXPECTED_V2[name][cost]:+.4f}) trades {tr} "
                  f"{'OK' if ok else 'FAIL'}")
        # ---- Gate G2: v3 reproduces the v3-comparison figures ----
        v3_res = {}
        for cost in COSTS:
            res = _run_engine(run_backtest_v3, opens, closes, sig, max_pos, cost)
            ret = round(float(res.equity_curve.iloc[-1]) - 1.0, 4)
            tr = _trade_count(res.weights)
            v3_res[cost] = {
                "total_return": ret, "trades": tr,
                "daily_returns": res.daily_returns,
                "weights": res.weights, "turnover": res.turnover,
            }
            ok = (ret == EXPECTED_V3[name][cost]
                  and tr == EXPECTED_V3[name]["trades"])
            entry["reproduction"][f"v3_cost_{int(cost)}bps"] = bool(ok)
            all_repro &= ok
            print(f"  {name} v3 @{int(cost)}bps: {ret:+.4f} "
                  f"(exp {EXPECTED_V3[name][cost]:+.4f}) trades {tr} "
                  f"{'OK' if ok else 'FAIL'}")
        entry["v2"] = {f"cost_{int(c)}bps": {"total_return": v2_res[c]["total_return"],
                                             "trades": v2_res[c]["trades"]}
                       for c in COSTS}
        entry["v3"] = {f"cost_{int(c)}bps": {"total_return": v3_res[c]["total_return"],
                                             "trades": v3_res[c]["trades"]}
                       for c in COSTS}

        # ---- Attribution (log space, log of simple means) ----
        w = v3_res[0.0]["weights"]
        held_count = (w > 0).sum(axis=1)
        entry["held_days"] = {
            "n_days": int(len(w)),
            "flat_days": int((held_count == 0).sum()),
            "days_with_5_names": int((held_count == 5).sum()) if max_pos == 5 else None,
            "max_names_held_one_day": int(held_count.max()),
            "mean_names_held": round(float(held_count.mean()), 2),
        }
        sig_zero = (sig.fillna(0.0).abs().sum(axis=1) == 0).sum()
        entry["signal_all_zero_days"] = int(sig_zero)

        br = _brinson(w, simple_adj, sector_ret)
        br_by_name[name] = br["totals_log"]
        entry["brinson_log"] = {
            k: round(v, 4) for k, v in br["totals_log"].items()}
        v3_log0 = np.log1p(v3_res[0.0]["daily_returns"]).reindex(br["r_cc"].index)
        exec_series = v3_log0 - br["r_cc"]
        cost_log = {}
        for cost in (10.0, 20.0):
            c_log = np.log1p(v3_res[cost]["daily_returns"]).reindex(br["r_cc"].index)
            cost_log[cost] = c_log - v3_log0
        entry["exec_log"] = round(float(exec_series.sum()), 4)
        entry["exec_nonzero_days"] = int((exec_series.abs() > 1e-9).sum())
        entry["cost_log"] = {f"cost_{int(c)}bps": round(float(cost_log[c].sum()), 4)
                             for c in (10.0, 20.0)}
        for cost in COSTS:
            tot_log = float(np.log1p(v3_res[cost]["daily_returns"]).sum())
            parts = (br["totals_log"]["market"] + br["totals_log"]["allocation"]
                     + br["totals_log"]["selection"] + float(exec_series.sum())
                     + (0.0 if cost == 0.0 else float(cost_log[cost].sum())))
            entry.setdefault("closure", {})[f"cost_{int(cost)}bps"] = {
                "log_equity": round(tot_log, 4),
                "sum_of_parts": round(parts, 4),
                "gap": round(tot_log - parts, 6),
            }
        entry["blocks"] = {}
        for bname, bstart, bend in FOLDS:
            mask = (br["r_cc"].index >= bstart) & (br["r_cc"].index <= bend)
            entry["blocks"][bname] = {
                "window": f"{bstart}..{bend}",
                "n_days": int(mask.sum()),
                "market_log": round(float(br["market"].loc[mask].sum()), 4),
                "allocation_log": round(float(br["allocation"].loc[mask].sum()), 4),
                "selection_log": round(float(br["selection"].loc[mask].sum()), 4),
                "exec_log": round(float(exec_series.loc[mask].sum()), 4),
                "r_cc_log": round(float(br["r_cc"].loc[mask].sum()), 4),
                "v3_0bps_log": round(float(v3_log0.loc[mask].sum()), 4),
            }
        s_loo = _sector_matched_loo_picks(w, simple_adj, sector_ret)
        sel_loo = br["r_cc"] - s_loo
        entry["selection_loo_picks"] = {
            "selection_log": round(float(br["selection"].sum()), 4),
            "selection_excl_picks_log": round(float(sel_loo.sum()), 4),
            "fallback_days": int(s_loo.attrs.get("fallback_days", 0)),
        }
        # ---- Exact leave-one-issuer-out (all issuers ever held) ----
        tot_sel = float(br["selection"].sum())
        ever_held = [s for s in w.columns if float(w[s].sum()) > 0]
        loo_sel = {}
        for sym in ever_held:
            loo_sel[sym] = _loo_issuer_selection(w, simple_adj, frozenset([sym]))
        contrib = pd.Series({s: tot_sel - loo_sel[s] for s in ever_held})
        contrib = contrib.sort_values(ascending=False)
        top = contrib.head(5)
        entry["per_issuer_selection_log"] = {
            s: round(float(v), 4) for s, v in contrib.items() if abs(v) > 1e-4}
        # Cumulative exclusion of the top contributors (exact recompute).
        cum = {}
        for k in (1, 3, 5):
            topk = frozenset(top.index[:k])
            cum[f"excl_top{k}"] = round(
                _loo_issuer_selection(w, simple_adj, topk), 4)
        entry["loo_issuer"] = {
            "total_selection_log": round(tot_sel, 4),
            "top_contributors": {s: round(float(v), 4) for s, v in top.items()},
            "selection_excl_top1_log": cum["excl_top1"],
            "selection_excl_top3_log": cum["excl_top3"],
            "selection_excl_top5_log": cum["excl_top5"],
            "n_issuers_positive": int((contrib > 0).sum()),
            "n_issuers_negative": int((contrib < 0).sum()),
            "n_issuers_ever_held": len(ever_held),
        }
        loo_period = {}
        for bname, bstart, bend in FOLDS:
            mask = (br["selection"].index >= bstart) & (br["selection"].index <= bend)
            loo_period[bname] = round(
                tot_sel - float(br["selection"].loc[mask].sum()), 4)
        entry["loo_period"] = loo_period
        reg_al = regime.reindex(br["r_cc"].index).fillna(False)
        entry["regime_split"] = {
            "allowed_days": int(reg_al.sum()),
            "blocked_days": int((~reg_al).sum()),
            "selection_allowed_log": round(float(br["selection"].loc[reg_al].sum()), 4),
            "selection_blocked_log": round(float(br["selection"].loc[~reg_al].sum()), 4),
            "r_cc_allowed_log": round(float(br["r_cc"].loc[reg_al].sum()), 4),
            "r_cc_blocked_log": round(float(br["r_cc"].loc[~reg_al].sum()), 4),
            "market_allowed_log": round(float(br["market"].loc[reg_al].sum()), 4),
            "market_blocked_log": round(float(br["market"].loc[~reg_al].sum()), 4),
        }
        out_sub = OUT_DIR / "series"
        out_sub.mkdir(parents=True, exist_ok=True)
        tag = "h7" if max_pos == 5 else "anchor"
        w.to_csv(out_sub / f"{tag}_weights_v3.csv")
        pd.DataFrame({
            "v3_0bps": v3_res[0.0]["daily_returns"],
            "v3_10bps": v3_res[10.0]["daily_returns"],
            "v3_20bps": v3_res[20.0]["daily_returns"],
            "r_cc": br["r_cc"], "market": br["market"],
            "sector_matched": br["sector_matched"],
            "allocation": br["allocation"], "selection": br["selection"],
            "exec": exec_series,
        }).to_csv(out_sub / f"{tag}_daily_attribution.csv")
        output["h7_anchor"][name] = entry
        print(f"  {name}: R_cc log {br['totals_log']['r_cc']:+.4f} | M "
              f"{br['totals_log']['market']:+.4f} | Alloc "
              f"{br['totals_log']['allocation']:+.4f} | Sel "
              f"{br['totals_log']['selection']:+.4f} | Exec "
              f"{entry['exec_log']:+.4f} | flat days "
              f"{entry['held_days']['flat_days']}")

    # ============ Concentration: H7 top-5 vs top-20 (RECONSTRUCTION) ====
    h7_sig = designs["h7-c1c-reversion-rsi"]["signal"].reindex_like(adj_prices)
    opens = adj_opens.reindex(index=adj_prices.index, columns=h7_sig.columns)
    closes = adj_prices[h7_sig.columns]
    top20 = _run_engine(run_backtest_v3, opens, closes, h7_sig, 20, 0.0)
    w20 = top20.weights
    br20 = _brinson(w20, simple_adj, sector_ret)
    w5 = pd.read_csv(OUT_DIR / "series" / "h7_weights_v3.csv",
                     index_col=0, parse_dates=True)
    br5 = _brinson(w5, simple_adj, sector_ret)
    # Verify the saved-series recomputation matches the loop's brinson
    # (unrounded values; the CSV round-trip is exact at float64 repr).
    loop_br5 = br_by_name["h7-c1c-reversion-rsi"]
    assert abs(br5["totals_log"]["r_cc"] - loop_br5["r_cc"]) < 1e-9, \
        "saved-series R_cc mismatch"
    assert abs(br5["totals_log"]["selection"] - loop_br5["selection"]) < 1e-9, \
        "saved-series selection mismatch"
    output["concentration"] = {
        "method": "RECONSTRUCTION diagnostic (not a registered design): "
                  "the same C1c signal run with max_positions=20 "
                  "(rebal 5 / min-hold 10) under v3, 0bps; compared to "
                  "the registered top-5 on identical dates and prices.",
        "top5_r_cc_log": round(float(br5["totals_log"]["r_cc"]), 4),
        "top20_r_cc_log": round(float(br20["totals_log"]["r_cc"]), 4),
        "concentration_log": round(
            float(br5["totals_log"]["r_cc"] - br20["totals_log"]["r_cc"]), 4),
        "top5_selection_log": round(float(br5["totals_log"]["selection"]), 4),
        "top20_selection_log": round(float(br20["totals_log"]["selection"]), 4),
        "top5_allocation_log": round(float(br5["totals_log"]["allocation"]), 4),
        "top20_allocation_log": round(float(br20["totals_log"]["allocation"]), 4),
        "top20_trades": _trade_count(w20),
        "top20_mean_names_held": round(float((w20 > 0).sum(axis=1).mean()), 2),
        "top20_market_log": round(float(br20["totals_log"]["market"]), 4),
    }
    print(f"concentration (top5-top20 R_cc log): "
          f"{output['concentration']['concentration_log']:+.4f}")

    # ============ Arm A (secondary): saved series + adjusted replay ====
    w_a = pd.read_csv(ARM_A_DIR / "weights_0bps.csv", index_col=0,
                      parse_dates=True)
    p_a_raw = pd.read_csv(ARM_A_DIR / "prices_eval.csv", index_col=0,
                          parse_dates=True)
    sig_a = pd.read_csv(ARM_A_DIR / "signal_a.csv", index_col=0,
                        parse_dates=True)
    reg_a = pd.read_csv(ARM_A_DIR / "regime_eval.csv", index_col=0,
                        parse_dates=True)
    eq_a = pd.read_csv(ARM_A_DIR / "equity_0bps.csv", index_col=0,
                       parse_dates=True)
    arm: dict = {"reproduction": {}}
    ret_a0 = float(eq_a.iloc[-1, 0] - 1.0)
    simple_a_raw = _simple_returns(p_a_raw)
    ew_log = float(np.log1p(simple_a_raw.mean(axis=1).fillna(0.0)).sum())
    entries_a = _trade_count(w_a)
    allowed_a = int(reg_a.iloc[:, 0].sum())
    blocked_a = int((~reg_a.iloc[:, 0]).sum())
    g3 = {
        "ret_0bps": abs(ret_a0 - EXPECTED_ARMA["ret_0bps"]) < 0.0005,
        "ew_log": abs(ew_log - EXPECTED_ARMA["ew_log"]) < 0.0005,
        "trades": entries_a == EXPECTED_ARMA["trades"],
        "allowed": allowed_a == EXPECTED_ARMA["allowed"],
        "blocked": blocked_a == EXPECTED_ARMA["blocked"],
    }
    arm["reproduction"] = {k: bool(v) for k, v in g3.items()}
    arm["reproduction"]["values"] = {
        "ret_0bps": round(ret_a0, 4), "ew_log": round(ew_log, 4),
        "entries": entries_a, "allowed": allowed_a, "blocked": blocked_a}
    all_repro &= all(g3.values())
    print(f"arm A G3: ret0 {ret_a0:+.4f} (exp {EXPECTED_ARMA['ret_0bps']:+.4f}) "
          f"EW log {ew_log:+.4f} (exp {EXPECTED_ARMA['ew_log']:+.4f}) entries "
          f"{entries_a} (exp {EXPECTED_ARMA['trades']}) allowed "
          f"{allowed_a}/{blocked_a} repro={all(g3.values())}")

    # Sector-matched decomposition on ADJUSTED prices (RECONSTRUCTION:
    # saved arm-A weights applied to adjusted closes for the eval
    # window; the weights are from the legacy engine on the raw signal,
    # the returns are recomputed on adjusted prices — the same method
    # as the Dec 6 ownership saved-weight replay).
    adj_eval = adj_prices_full.loc[w_a.index]
    adj_eval = adj_eval[w_a.columns]
    simple_adj_a = _simple_returns(adj_eval)
    sec_ret_a = _sector_simple_returns(simple_adj_a)
    br_a = _brinson(w_a, simple_adj_a, sec_ret_a)
    arm["brinson_log_adjusted"] = {
        k: round(v, 4) for k, v in br_a["totals_log"].items()}
    sec_ret_a_raw = _sector_simple_returns(simple_a_raw)
    br_a_raw = _brinson(w_a, simple_a_raw, sec_ret_a_raw)
    arm["brinson_log_raw"] = {
        k: round(v, 4) for k, v in br_a_raw["totals_log"].items()}
    s_loo_a = _sector_matched_loo_picks(w_a, simple_adj_a, sec_ret_a)
    arm["selection_loo_picks_adjusted"] = {
        "selection_log": round(float(br_a["selection"].sum()), 4),
        "selection_excl_picks_log": round(
            float((br_a["r_cc"] - s_loo_a).sum()), 4),
        "fallback_days": int(s_loo_a.attrs.get("fallback_days", 0)),
    }
    tot_sel_a = float(br_a["selection"].sum())
    ever_held_a = [s for s in w_a.columns if float(w_a[s].sum()) > 0]
    loo_sel_a = {}
    for sym in ever_held_a:
        loo_sel_a[sym] = _loo_issuer_selection(w_a, simple_adj_a,
                                               frozenset([sym]))
    contrib_a = pd.Series({s: tot_sel_a - loo_sel_a[s] for s in ever_held_a})
    contrib_a = contrib_a.sort_values(ascending=False)
    top_a = contrib_a.head(5)
    arm["per_issuer_selection_log_adjusted"] = {
        s: round(float(v), 4) for s, v in contrib_a.items() if abs(v) > 1e-4}
    cum_a = {}
    for k in (1, 3, 5):
        topk = frozenset(top_a.index[:k])
        cum_a[f"excl_top{k}"] = round(
            _loo_issuer_selection(w_a, simple_adj_a, topk), 4)
    arm["loo_issuer_adjusted"] = {
        "total_selection_log": round(tot_sel_a, 4),
        "top_contributors": {s: round(float(v), 4) for s, v in top_a.items()},
        "selection_excl_top1_log": cum_a["excl_top1"],
        "selection_excl_top3_log": cum_a["excl_top3"],
        "selection_excl_top5_log": cum_a["excl_top5"],
        "n_issuers_positive": int((contrib_a > 0).sum()),
        "n_issuers_negative": int((contrib_a < 0).sum()),
        "n_issuers_ever_held": len(ever_held_a),
    }
    q_blocks = [
        ("Q3-2025-partial", "2025-08-01", "2025-09-30"),
        ("Q4-2025", "2025-10-01", "2025-12-31"),
        ("Q1-2026", "2026-01-01", "2026-03-31"),
        ("Q2-2026", "2026-04-01", "2026-06-30"),
        ("Q3-2026-partial", "2026-07-01", "2026-08-17"),
    ]
    arm["blocks_adjusted"] = {}
    for bname, bstart, bend in q_blocks:
        mask = (br_a["r_cc"].index >= bstart) & (br_a["r_cc"].index <= bend)
        arm["blocks_adjusted"][bname] = {
            "n_days": int(mask.sum()),
            "market_log": round(float(br_a["market"].loc[mask].sum()), 4),
            "allocation_log": round(float(br_a["allocation"].loc[mask].sum()), 4),
            "selection_log": round(float(br_a["selection"].loc[mask].sum()), 4),
            "r_cc_log": round(float(br_a["r_cc"].loc[mask].sum()), 4),
        }
    arm["loo_period_adjusted"] = {}
    for bname, bstart, bend in q_blocks:
        mask = (br_a["selection"].index >= bstart) & (br_a["selection"].index <= bend)
        arm["loo_period_adjusted"][bname] = round(
            tot_sel_a - float(br_a["selection"].loc[mask].sum()), 4)
    reg_a_idx = reg_a.iloc[:, 0].reindex(br_a["r_cc"].index)
    arm["regime_split_adjusted"] = {
        "selection_allowed_log": round(
            float(br_a["selection"].loc[reg_a_idx].sum()), 4),
        "selection_blocked_log": round(
            float(br_a["selection"].loc[~reg_a_idx].sum()), 4),
        "allocation_allowed_log": round(
            float(br_a["allocation"].loc[reg_a_idx].sum()), 4),
        "allocation_blocked_log": round(
            float(br_a["allocation"].loc[~reg_a_idx].sum()), 4),
        "r_cc_allowed_log": round(float(br_a["r_cc"].loc[reg_a_idx].sum()), 4),
        "r_cc_blocked_log": round(float(br_a["r_cc"].loc[~reg_a_idx].sum()), 4),
    }
    sig_zero_a = (sig_a.fillna(0.0).abs().sum(axis=1) == 0)
    alpha_days = sig_zero_a.shift(1).fillna(False).infer_objects(copy=False)
    arm["alphabetical_split_adjusted"] = {
        "n_alpha_days": int(alpha_days.sum()),
        "selection_alpha_log": round(
            float(br_a["selection"].loc[alpha_days].sum()), 4),
        "selection_real_log": round(
            float(br_a["selection"].loc[~alpha_days].sum()), 4),
        "allocation_alpha_log": round(
            float(br_a["allocation"].loc[alpha_days].sum()), 4),
        "allocation_real_log": round(
            float(br_a["allocation"].loc[~alpha_days].sum()), 4),
        "r_cc_alpha_log": round(float(br_a["r_cc"].loc[alpha_days].sum()), 4),
        "r_cc_real_log": round(float(br_a["r_cc"].loc[~alpha_days].sum()), 4),
    }
    output["arm_a"] = arm
    print(f"arm A (adjusted): R_cc {br_a['totals_log']['r_cc']:+.4f} | M "
          f"{br_a['totals_log']['market']:+.4f} | Alloc "
          f"{br_a['totals_log']['allocation']:+.4f} | Sel "
          f"{br_a['totals_log']['selection']:+.4f}")

    output["reproduction_all"] = bool(all_repro)
    print(f"\nReproduction (all gates): {all_repro}")
    if not all_repro:
        print("REPRODUCTION FAILED — stopping before writing output.")
        return 1
    (OUT_DIR / "decision-attribution-v1.json").write_text(
        json.dumps(output, indent=1, default=str))
    print(f"Wrote {OUT_DIR / 'decision-attribution-v1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
