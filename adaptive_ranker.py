#!/usr/bin/env python3
"""exp-adaptive-ranker-v1 (Phase 1) — learning dataset, model, and replay.

Simulation only, research-historical. No broker access, no live money.

Three versions, same eligible stocks and dates:
  A = the current composite stock ranking (v2 panel, build_v2_signal).
  B = a Ridge (lam=10, same as H5) trained ONCE on the initial training
      rows, then FROZEN.
  C = the SAME Ridge, retrained every 20 trading sessions using ONLY
      outcomes known by that decision time.

Point-in-time discipline (the load-bearing rule):
  - Features for decision date d use only data dated <= d.
  - A row's label is the 20-session excess return vs SPY from
    close[d+1] to close[d+21] (engine-aligned: the backtest engine
    earns returns from the close AFTER the decision, because of its
    1-bar lag; H5 used close[d] -> close[d+20], one day earlier).
    label_end = d+21. A row is available for training at update date U
    iff label_end <= U (per-row enforcement on the actual label-end
    date, same pattern as the fundamentals challenger).
  - The target is the cross-sectional percentile rank (0..1) of that
    excess return among symbols with a complete label on day d.
  - Recorded decisions exist only from Nov 17, 2026; every Phase 1
    decision date is before that, so every row is a RECONSTRUCTED
    replay (source='reconstructed_replay'), never a recorded log.

Features (all point-in-time, per (decision date, symbol)):
  haiku        Haiku score (0-1), carried forward from the latest scored
               filing with filing_date <= d; 0.0 if none.
  c6           C6 textual-delta rank panel (r2_panels.c6_rank_panel).
  z_rvol_20    cross-sectional z-score of rvol_20 on day d.
  z_ret_63     cross-sectional z-score of ret_63.
  z_mom_126_21 cross-sectional z-score of mom_126_21.
  z_drawdown_63 cross-sectional z-score of drawdown_63.
  z_rsi_14     cross-sectional z-score of rsi_14.
  sim1a        Item 1A similarity (Jaccard, carried forward); 1.0 = no
               change / no comparison yet.
Eligibility: all five technical features non-NaN. (haiku/c6/sim1a
default to 0/0/1.0, so they never exclude a symbol.) The regime mask
is NOT a feature; it is applied at the signal-panel stage, identically
to all three versions, so it cannot confound the ranking comparison.

Cost convention (per-leg, load-bearing): the backtest charges cost_bps
on EVERY weight change, so "@10bps" embeds ~20bps per round trip.
Reported at 0/10/20bps.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from config import TradingConfig
from research_runner import _feature_panels, _regime_mask, build_v2_signal, ResearchData
from run_real_backtest import _load_cached_bars
import run_llm_backtest as p2
from r2_panels import c6_rank_panel, lazy_changer_panel, lazy_prices_similarity, zscore_xsec
from trade_signal import composite_signal, trend_quality_score

REPO = Path(__file__).parent

FEATURE_NAMES = ["haiku", "c6", "z_rvol_20", "z_ret_63", "z_mom_126_21",
                 "z_drawdown_63", "z_rsi_14", "sim1a"]
TECH_FEATURES = ("rvol_20", "ret_63", "mom_126_21", "drawdown_63", "rsi_14")
LAM = 10.0          # Ridge penalty, same as H5 (r2_panels.ridge_fit_predict)
HORIZON = 20        # label horizon, sessions
LABEL_LAG = 1       # label starts at the NEXT session's close (engine-aligned)
DEV_START = "2024-01-02"
DEV_END = "2026-08-17"
EVAL_START = "2025-08-01"
RETRAIN_STEP = 20   # trading sessions between retrainings


def _normalize(frame: pd.DataFrame) -> pd.DataFrame:
    """Bar timestamps carry a 05:00 UTC wall time (Alpaca). Normalize to
    date-only so comparisons against date strings are exact."""
    out = frame.copy()
    out.index = pd.DatetimeIndex(out.index).normalize()
    return out


def load_raw() -> dict:
    """Load the raw inputs (cached bars, config, filings, Haiku scores).
    No returns are inspected here."""
    data = _load_cached_bars()
    if data is None:
        raise RuntimeError("no cached bars; .cache/backtest_data is empty")
    cfg = TradingConfig.from_env()
    filings = p2.load_edgar_filings()
    haiku_train = p2._load_scores(
        REPO / "experiments" / "results" / "exp-technical-plus-llm-v1-scores-haiku.json")
    haiku_fresh = p2._load_scores(
        REPO / "experiments" / "results" / "exp-technical-plus-llm-freshness-v1-scores-haiku.json")
    scores = {**haiku_train, **haiku_fresh}
    return {"bars": data.bars, "cfg": cfg, "filings": filings, "scores": scores}


def _haiku_score_panel(filings: pd.DataFrame, scores: dict,
                       days: pd.DatetimeIndex, symbols: list[str]) -> pd.DataFrame:
    """Haiku score (0-1) carried forward from the latest scored filing
    with filing_date <= day; 0.0 if no scored filing yet. Same
    construction as r2_panels.load_r2_data (filing_date <= day)."""
    panel = pd.DataFrame(0.0, index=days, columns=symbols)
    f = filings.sort_values(["ticker", "filing_date"])
    for sym in symbols:
        g = f[f["ticker"] == sym]
        if g.empty:
            continue
        dates = pd.DatetimeIndex(g["filing_date"]).normalize()
        # Only scored, error-free filings carry a score; unscored or
        # error filings leave the carried value unchanged (they are not
        # a new score). Matches r2_panels.load_r2_data.
        def _score_of(acc):
            h = scores.get(acc)
            if not isinstance(h, dict) or "score" not in h or "error" in h:
                return None
            return float(h["score"])
        scored_vals = [_score_of(acc) for acc in g["accession"]]
        scored = np.array([v is not None for v in scored_vals])
        if not scored.any():
            continue
        s_dates = dates[scored]
        s_vals = np.array([v for v in scored_vals if v is not None], dtype=float)
        pos = np.searchsorted(s_dates.to_numpy(), days.to_numpy(), side="right") - 1
        panel[sym] = np.where(pos >= 0, s_vals[np.maximum(pos, 0)], 0.0)
    return panel


def build_panels(bars: dict, cfg: TradingConfig, filings: pd.DataFrame,
                 scores: dict) -> dict:
    """Build every panel from the given bars (so the timing test can pass
    perturbed bars). All panels are point-in-time; all indices are
    normalized to date-only. Returns a dict with prices (universe
    closes), full_prices (incl. SPY), features (dict sym->frame),
    score (Haiku), c6, sim1a, regime (bool Series), v2 (panel),
    label_panel, tq_panel, index, symbols."""
    data = ResearchData(bars, "adaptive-ranker")
    prices_full, features = _feature_panels(data)
    prices_full = _normalize(prices_full)
    features = {s: _normalize(f) for s, f in features.items()}
    index = prices_full.index
    symbols = [s for s in prices_full.columns if s != cfg.regime.benchmark_symbol]
    prices = prices_full[symbols]

    regime = _regime_mask(features[cfg.regime.benchmark_symbol], cfg)
    regime.index = pd.DatetimeIndex(regime.index).normalize()

    _, v2 = build_v2_signal(data, cfg)
    v2 = _normalize(v2).reindex(index)

    score = _haiku_score_panel(filings, scores, index, symbols)
    c6 = c6_rank_panel(filings, index).reindex(columns=symbols).fillna(0.0)
    c6.index = pd.DatetimeIndex(c6.index).normalize()
    sim = lazy_prices_similarity(filings)
    sim_panel, _ = lazy_changer_panel(sim, index, symbols)
    sim_panel = sim_panel.reindex(columns=symbols).fillna(1.0)
    sim_panel.index = pd.DatetimeIndex(sim_panel.index).normalize()

    # Per-symbol composite label + trend quality (for replayed reasons).
    label_panel = pd.DataFrame(index=index, columns=symbols, dtype=object)
    tq_panel = pd.DataFrame(index=index, columns=symbols, dtype=float)
    for sym in symbols:
        label_panel[sym] = composite_signal(features[sym])
        tq_panel[sym] = trend_quality_score(features[sym])

    # Cross-sectional z-scores of the technical features, per day.
    zpanels = {}
    for name in TECH_FEATURES:
        raw = pd.DataFrame({s: features[s][name] for s in symbols}, index=index)
        zpanels["z_" + name] = zscore_xsec(raw)

    feature_panels = {
        "haiku": score,
        "c6": c6,
        "z_rvol_20": zpanels["z_rvol_20"],
        "z_ret_63": zpanels["z_ret_63"],
        "z_mom_126_21": zpanels["z_mom_126_21"],
        "z_drawdown_63": zpanels["z_drawdown_63"],
        "z_rsi_14": zpanels["z_rsi_14"],
        "sim1a": sim_panel,
    }
    return {
        "prices": prices,
        "full_prices": prices_full,
        "features": features,
        "feature_panels": feature_panels,
        "score": score,
        "c6": c6,
        "sim1a": sim_panel,
        "regime": regime,
        "v2": v2,
        "label_panel": label_panel,
        "tq_panel": tq_panel,
        "index": index,
        "symbols": symbols,
    }


def _engine_top5(baseline_row: pd.Series, max_positions: int = 5) -> set:
    """Replicate backtest.signal_to_weights' top-5 selection on one
    day's baseline-score row (the v2 panel row). Includes the
    all-zero fallback (top 5 by value even when all are 0), exactly as
    the engine does — the zero-signal finding, not hidden."""
    valid = baseline_row.dropna()
    if valid.empty:
        return set()
    top = valid.nlargest(min(max_positions, len(valid)))
    if (top > 0).any():
        top = top[top > 0]
    return set(top.index)


def build_learning_dataset(panels: dict, start: str = DEV_START,
                           end: str = DEV_END) -> pd.DataFrame:
    """One row per (decision date, symbol) in [start, end]. Features,
    baseline score, eligibility, regime, the 20-session excess-return
    rank label (NaN where the outcome is not yet known inside the
    price data), label_end, and the REPLAYED pick/skip reason."""
    index = panels["index"]
    symbols = panels["symbols"]
    prices = panels["prices"]
    full = panels["full_prices"]
    spy = full["SPY"]
    fp = panels["feature_panels"]
    v2 = panels["v2"]
    regime = panels["regime"]
    label_panel = panels["label_panel"]
    tq_panel = panels["tq_panel"]

    days = index[(index >= pd.Timestamp(start)) & (index <= pd.Timestamp(end))]
    pos = {d: i for i, d in enumerate(index)}
    n = len(index)

    # Raw 20-session excess return vs SPY, close[d+1] -> close[d+21].
    # Computed for every day in the full index (vectorized per symbol),
    # then rank-transformed per decision date.
    raw_excess = {}
    for sym in symbols:
        c = prices[sym].to_numpy(dtype=float)
        s = spy.to_numpy(dtype=float)
        # fwd[d] = close[d+21]/close[d+1] - 1, NaN where either is missing.
        with np.errstate(invalid="ignore", divide="ignore"):
            fwd_sym = np.full(n, np.nan)
            fwd_spy = np.full(n, np.nan)
            fwd_sym[: n - 21] = c[21:] / c[1: n - 20] - 1.0
            fwd_spy[: n - 21] = s[21:] / s[1: n - 20] - 1.0
        raw_excess[sym] = fwd_sym - fwd_spy
    raw_df = pd.DataFrame(raw_excess, index=index)
    # Percentile rank per day over symbols with a complete label.
    label_rank = raw_df.rank(axis=1, pct=True)

    rows = []
    for d in days:
        i = pos[d]
        label_end = index[i + 21] if i + 21 < n else pd.NaT
        reg = bool(regime.loc[d])
        brow = v2.loc[d]
        selected = _engine_top5(brow) if reg else set()
        for sym in symbols:
            feats = {name: float(fp[name].at[d, sym]) for name in FEATURE_NAMES}
            baseline = float(brow[sym])
            eligible = all(
                not pd.isna(panels["features"][sym].at[d, name])
                for name in TECH_FEATURES
            )
            lab = float(label_rank.at[d, sym]) if not np.isnan(label_rank.at[d, sym]) else np.nan
            if not reg:
                reason = "skipped_regime_blocked"
            elif sym in selected:
                reason = "selected_top5" if baseline > 0 else "selected_top5_zero_signal"
            elif not eligible:
                reason = "skipped_no_features"
            elif label_panel.at[d, sym] != "strong_up":
                reason = "skipped_not_strong_up"
            elif not (isinstance(tq_panel.at[d, sym], float) and tq_panel.at[d, sym] >= 4.0):
                reason = "skipped_trend_quality_below_4"
            elif baseline == 0:
                reason = "skipped_zero_score"
            else:
                reason = "skipped_not_top5"
            rows.append({
                "decision_date": d,
                "symbol": sym,
                **feats,
                "baseline_score": baseline,
                "eligible": bool(eligible),
                "regime_allowed": reg,
                "label": lab,
                "label_end": label_end,
                "pick_reason": reason,
                "source": "reconstructed_replay",
            })
    out = pd.DataFrame(rows)
    out["decision_date"] = pd.to_datetime(out["decision_date"])
    out["label_end"] = pd.to_datetime(out["label_end"])
    return out


def ridge_fit(X: np.ndarray, y: np.ndarray, lam: float = LAM) -> dict:
    """Closed-form Ridge on standardized features (intercept
    unpenalized). Same math as r2_panels.ridge_fit_predict, split into
    fit + predict so fits can be compared by the timing test."""
    X = np.asarray(X, dtype=float)
    y = np.asarray(y, dtype=float)
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd = np.where(sd == 0, 1.0, sd)
    xt = (X - mu) / sd
    ym = float(y.mean())
    yc = y - ym
    d = xt.shape[1]
    beta = np.linalg.solve(xt.T @ xt + lam * np.eye(d), xt.T @ yc)
    return {"mu": mu, "sd": sd, "ym": ym, "beta": beta, "lam": float(lam)}


def ridge_predict(params: dict, X: np.ndarray) -> np.ndarray:
    """Apply a fitted Ridge."""
    X = np.asarray(X, dtype=float)
    xp = (X - params["mu"]) / params["sd"]
    return params["ym"] + xp @ params["beta"]


def build_training_set(rows: pd.DataFrame, update_date: pd.Timestamp) -> pd.DataFrame:
    """Rows whose 20-session outcome is fully known by update_date
    (label_end <= update_date, label not NaN), deduplicated by
    (decision_date, symbol) so a restart cannot double-count a label.
    Idempotent: rebuilding from the same inputs gives the same set."""
    upd = pd.Timestamp(update_date)
    t = rows[(rows["label"].notna()) & (rows["label_end"] <= upd)].copy()
    t = t.drop_duplicates(subset=["decision_date", "symbol"], keep="first")
    return t.sort_values(["decision_date", "symbol"]).reset_index(drop=True)


def update_dates(index: pd.DatetimeIndex, eval_start: str, eval_end: str,
                 step: int = RETRAIN_STEP) -> list:
    """Update dates: every `step`-th trading session starting at the
    first evaluation date, through the last evaluation date. The first
    update IS the first evaluation date."""
    idx = pd.DatetimeIndex(index)
    start = pd.Timestamp(eval_start)
    end = pd.Timestamp(eval_end)
    pos = {d: i for i, d in enumerate(idx)}
    if start not in pos:
        raise ValueError(f"evaluation start {eval_start} is not a trading day")
    out = []
    i = pos[start]
    while True:
        d = idx[i]
        if d > end:
            break
        out.append(d)
        i += step
        if i >= len(idx):
            break
    return out


def predict_panel(params: dict, feature_panels: dict,
                  dates) -> pd.DataFrame:
    """Model predictions (predicted label rank) per (date, symbol).
    Only eligible rows are predicted (all five technical features
    non-NaN); others are NaN. Dates are the decision dates to predict
    for (must be in the feature panels' index)."""
    dates = pd.DatetimeIndex(dates)
    symbols = list(feature_panels["haiku"].columns)
    out = pd.DataFrame(np.nan, index=dates, columns=symbols)
    for d in dates:
        elig = pd.Series(True, index=symbols)
        for name in ("z_rvol_20", "z_ret_63", "z_mom_126_21", "z_drawdown_63", "z_rsi_14"):
            elig &= feature_panels[name].loc[d].notna()
        if not elig.any():
            continue
        syms = list(elig[elig].index)
        X = np.column_stack([feature_panels[name].loc[d, syms].to_numpy(dtype=float)
                             for name in FEATURE_NAMES])
        out.loc[d, syms] = ridge_predict(params, X)
    return out


def to_signal_panel(pred_panel: pd.DataFrame, regime: pd.Series,
                    eligible_mask: pd.DataFrame | None = None) -> pd.DataFrame:
    """Signal panel for the engine: predictions where the symbol is
    eligible AND the regime allows, else 0.0. (The engine's
    signal_to_weights then rank-selects the top 5.)"""
    sig = pred_panel.copy()
    # Regime mask: a blocked day yields no positions for any symbol.
    reg = regime.reindex(sig.index).fillna(False)
    sig = sig.where(reg, 0.0)
    if eligible_mask is not None:
        sig = sig.where(eligible_mask.reindex_like(sig).fillna(False), 0.0)
    return sig.fillna(0.0)


def perturb_bars_after(bars: dict, cutoff: pd.Timestamp, seed: int = 123) -> dict:
    """Return a copy of the bars with post-cutoff log-returns carrying
    added noise (seeded). Pre-cutoff bars are byte-identical. Open /
    high / low track the perturbed close (intraday ratios preserved);
    volume is unchanged. Used ONLY by the timing test."""
    rng = np.random.default_rng(seed)
    cutoff = pd.Timestamp(cutoff)
    out = {}
    for sym, frame in bars.items():
        f = frame.copy()
        idx = pd.DatetimeIndex(f.index).normalize()
        after = np.asarray(idx > cutoff)
        if not after.any():
            out[sym] = f
            continue
        close = f["close"].to_numpy(dtype=float)
        logc = np.log(close)
        noise = np.zeros(len(f))
        noise[after] = rng.normal(0.0, 0.02, size=int(after.sum()))
        # Cumulative noise from the cutoff onward (a level shift that
        # grows after the cutoff, so post-cutoff returns change).
        logc_p = logc + np.cumsum(noise)
        ratio = np.exp(logc_p) / close
        # EXACT identity before the cutoff: the log/exp round-trip is
        # not bit-identical (1.0 +/- 1e-16), which would inject
        # floating-point noise into pre-cutoff features. Force 1.0.
        ratio[~after] = 1.0
        f["close"] = close * ratio
        for col in ("open", "high", "low"):
            f[col] = f[col].to_numpy(dtype=float) * ratio
        out[sym] = f
    return out
