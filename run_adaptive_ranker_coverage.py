#!/usr/bin/env python3
"""Coverage audit for exp-adaptive-ranker-v1 (Phase 1).

Measures, WITHOUT inspecting returns:
  - current coverage inside the historical development period
    (2024-01-02..2026-08-17, 658 trading days): usable dates, distinct
    issuers, excluded dates, regime-allowed vs regime-blocked dates.
  - the backward extension with TODAY'S list (bars back to 2023-01-03):
    earliest usable decision date given the 126-day momentum lookback
    and the 200-day SMA regime lookback, and the extra dates / cycles.
  - the Haiku-score and C6-delta feature availability in the extension
    window (filings dataset starts 2023-01-05; C6 needs a prior filing).

A date is "usable" for the ranker comparison when the technical
features (rvol_20, ret_63, mom_126_21, drawdown_63, rsi_14) are
non-NaN for at least one symbol AND the regime mask is computable
(SPY SMA-200 formed). A symbol is "eligible" on a date when all five
technical features are non-NaN for it (the Haiku score and C6 delta
default to 0 / no-delta, so they never exclude a symbol).

No returns are read or reported. No portfolio is run.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from config import TradingConfig
from research_runner import _feature_panels, _regime_mask
from run_real_backtest import _load_cached_bars
import run_llm_backtest as p2
from r2_panels import c6_rank_panel

REPO = Path(__file__).parent
DEV_START = "2024-01-02"
DEV_END = "2026-08-17"
TECH_FEATURES = ("rvol_20", "ret_63", "mom_126_21", "drawdown_63", "rsi_14")


def _normalize_index(frame: pd.DataFrame) -> pd.DataFrame:
    """Bar timestamps carry a 05:00 UTC wall time (Alpaca). Normalize to
    date-only (midnight) so comparisons against date strings are exact;
    otherwise a `<= '2026-08-17'` filter silently drops 2026-08-17 05:00
    (the v3 driver worked around this with a +1-day slice end)."""
    out = frame.copy()
    out.index = pd.DatetimeIndex(out.index).normalize()
    return out


def main() -> int:
    data = _load_cached_bars()
    cfg = TradingConfig.from_env()
    prices, features = _feature_panels(data)
    prices = _normalize_index(prices)
    features = {s: _normalize_index(f) for s, f in features.items()}
    symbols = [s for s in prices.columns if s != cfg.regime.benchmark_symbol]
    spy_feats = features[cfg.regime.benchmark_symbol]
    regime = _regime_mask(spy_feats, cfg)

    # Technical-feature completeness per (date, symbol).
    complete = pd.DataFrame(False, index=prices.index, columns=symbols)
    for sym in symbols:
        f = features[sym]
        ok = pd.Series(True, index=prices.index)
        for name in TECH_FEATURES:
            ok &= f[name].notna()
        complete[sym] = ok
    n_eligible = complete.sum(axis=1)

    # Regime mask computability: SMA-200 formed (non-NaN) for SPY.
    sma200_formed = spy_feats["sma_20"].notna() & spy_feats["sma_200"].notna()
    # (sma_20 is the shorter lookback; sma_200 is the binding one.)
    regime_computable = sma200_formed

    dev_idx = prices.index[(prices.index >= DEV_START) & (prices.index <= DEV_END)]
    print(f"development period: {dev_idx.min().date()}..{dev_idx.max().date()} "
          f"({len(dev_idx)} trading days)")
    print(f"distinct issuers (universe, excl SPY): {len(symbols)}")
    print(f"bars per symbol: {len(data.bars[symbols[0]])} "
          f"({data.bars[symbols[0]].index.min().date()}.."
          f"{data.bars[symbols[0]].index.max().date()})")

    usable = dev_idx[(n_eligible.loc[dev_idx] > 0) & regime_computable.loc[dev_idx]]
    excluded = dev_idx.difference(usable)
    print(f"\nusable dates in development period: {len(usable)}")
    print(f"excluded dates in development period: {len(excluded)}")
    if len(excluded):
        print(f"  excluded: {[str(d.date()) for d in excluded[:10]]}"
              + (" ..." if len(excluded) > 10 else ""))
    print(f"min eligible symbols on a usable date: {int(n_eligible.loc[usable].min())}")
    print(f"max eligible symbols on a usable date: {int(n_eligible.loc[usable].max())}")
    print(f"median eligible symbols on a usable date: {float(n_eligible.loc[usable].median()):.0f}")
    print(f"regime-allowed dates in development period: "
          f"{int(regime.loc[dev_idx].sum())} "
          f"({float(regime.loc[dev_idx].mean()) * 100:.1f}%)")
    print(f"regime-blocked dates in development period: "
          f"{int((~regime.loc[dev_idx]).sum())}")

    # ---- Backward extension with today's list ----
    # Earliest date the momentum lookback (126 sessions) is formed.
    mom_formed = features[symbols[0]]["mom_126_21"].notna()
    first_mom = prices.index[mom_formed][0]
    # Earliest date the regime mask is computable (SPY SMA-200 formed).
    first_regime = prices.index[regime_computable][0]
    print(f"\n--- backward extension (TODAY'S 133-symbol list only) ---")
    print(f"earliest date mom_126_21 formed (any symbol): {first_mom.date()}")
    print(f"earliest date regime mask computable (SPY SMA-200): {first_regime.date()}")
    ext_idx = prices.index[(prices.index >= first_regime) & (prices.index < DEV_START)]
    ext_usable = ext_idx[(n_eligible.loc[ext_idx] > 0) & regime_computable.loc[ext_idx]]
    print(f"extension usable dates ({first_regime.date()}..2023-12-29): {len(ext_usable)}")
    print(f"extension regime-allowed dates: {int(regime.loc[ext_usable].sum())}")
    print(f"LIMITATION: today's list only — no company that later delisted "
          f"is in the universe, so this extension is survivorship-biased. "
          f"Keep its results separate from the main comparison.")

    # ---- Haiku score + C6 delta availability in the extension window ----
    filings = p2.load_edgar_filings()
    haiku_train = p2._load_scores(
        REPO / "experiments" / "results" / "exp-technical-plus-llm-v1-scores-haiku.json")
    haiku_fresh = p2._load_scores(
        REPO / "experiments" / "results" / "exp-technical-plus-llm-freshness-v1-scores-haiku.json")
    merged = {**haiku_train, **haiku_fresh}
    scored_acc = set(merged)
    filings["scored"] = filings["accession"].isin(scored_acc)
    pre2024 = filings[filings["filing_date"] < "2024-01-01"]
    print(f"\nfilings before 2024-01-01: {len(pre2024)} "
          f"({pre2024['ticker'].nunique()} tickers), "
          f"scored: {int(pre2024['scored'].sum())}")
    # C6 delta needs a prior filing of the same ticker; the dataset
    # starts 2023-01-05, so a ticker's FIRST filing has no prior.
    filings_sorted = filings.sort_values(["ticker", "filing_date"])
    filings_sorted["has_prior"] = filings_sorted.groupby("ticker").cumcount() > 0
    pre2024_prior = filings_sorted[
        (filings_sorted["filing_date"] < "2024-01-01") & (filings_sorted["has_prior"])]
    print(f"pre-2024 filings WITH a prior same-ticker filing (C6 computable): "
          f"{len(pre2024_prior)} of {len(pre2024)}")
    # How many extension dates have at least one scored filing carried forward?
    # (Carried-forward Haiku score: a symbol's latest scored filing <= day.)
    scored_dates = filings[filings["scored"]].sort_values("filing_date")
    print(f"earliest scored filing: {scored_dates['filing_date'].min().date()}")
    print(f"scored filings in 2023: "
          f"{int((scored_dates['filing_date'] < '2024-01-01').sum())} "
          f"across {scored_dates[scored_dates['filing_date'] < '2024-01-01']['ticker'].nunique()} tickers")

    # ---- Retraining cycles under the proposed split (counts only) ----
    # Proposed split (to be preregistered): initial training signal
    # window 2024-01-02..2025-06-30; first evaluation date 2025-08-01;
    # evaluation 2025-08-01..2026-08-17; updates every 20 sessions.
    eval_start = pd.Timestamp("2025-08-01")
    eval_idx = dev_idx[dev_idx >= eval_start]
    n_cycles = len(eval_idx) // 20
    print(f"\n--- retraining cycles (proposed split, counts only) ---")
    print(f"initial training signal window: 2024-01-02..2025-06-30 "
          f"({len(dev_idx[(dev_idx >= '2024-01-02') & (dev_idx <= '2025-06-30')])} sessions)")
    print(f"first evaluation date: {eval_start.date()}")
    print(f"evaluation sessions: {len(eval_idx)} "
          f"({eval_idx.min().date()}..{eval_idx.max().date()})")
    print(f"full 20-session retraining cycles in evaluation: {n_cycles} "
          f"(+ {len(eval_idx) % 20} leftover sessions)")
    # With the extension (if it were used as extra training only):
    ext_train_extra = len(ext_usable)
    print(f"extension would add {ext_train_extra} usable dates before "
          f"2024-01-02 (today's-list only, survivorship-biased)")

    out = {
        "development_period": [str(dev_idx.min().date()), str(dev_idx.max().date())],
        "development_trading_days": len(dev_idx),
        "distinct_issuers": len(symbols),
        "usable_dates_dev": int(len(usable)),
        "excluded_dates_dev": int(len(excluded)),
        "min_eligible_symbols_usable": int(n_eligible.loc[usable].min()),
        "median_eligible_symbols_usable": float(n_eligible.loc[usable].median()),
        "regime_allowed_dev": int(regime.loc[dev_idx].sum()),
        "regime_blocked_dev": int((~regime.loc[dev_idx]).sum()),
        "extension_first_mom_formed": str(first_mom.date()),
        "extension_first_regime_computable": str(first_regime.date()),
        "extension_usable_dates": int(len(ext_usable)),
        "extension_regime_allowed": int(regime.loc[ext_usable].sum()),
        "extension_limitation": "today's 133-symbol list only; no delisted names; survivorship-biased",
        "filings_pre2024": int(len(pre2024)),
        "filings_pre2024_scored": int(pre2024["scored"].sum()),
        "filings_pre2024_with_prior_c6": int(len(pre2024_prior)),
        "proposed_initial_training_window": ["2024-01-02", "2025-06-30"],
        "proposed_first_evaluation_date": "2025-08-01",
        "proposed_evaluation_sessions": int(len(eval_idx)),
        "proposed_retraining_cycles_full_20": int(n_cycles),
        "proposed_evaluation_leftover_sessions": int(len(eval_idx) % 20),
    }
    out_path = REPO / "experiments" / "results" / "exp-adaptive-ranker-v1-coverage.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(f"\nwrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
