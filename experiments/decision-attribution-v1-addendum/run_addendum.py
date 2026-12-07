"""Decision-attribution addendum v1 — genuine-pick selection after costs,
fallback vs cash, and modeled vs observed execution costs.

Development-only, TRAIN window only (H7/anchor 2024-01-02..2026-08-17;
arm A 2025-08-01..2026-08-17, saved series only). No reserved window is
read. No trading rule is changed, no parameter is retuned, no new design
is registered, exp-top5-anchor-selection-v1 is NOT started.

Builds on experiments/decision-attribution-v1 (report + JSON + series).
Reuses its helpers by importing run_decision_attribution as a module
(no side effects at import: only constants and function definitions).

Lead question: on dates when ATS made genuine picks, did those picks
beat sector- and exposure-matched alternatives AFTER COSTS?

  * Genuine picks = arm A on its 189 real-pick days (not the 73
    alphabetical-fallback days); H7 on all its days (its signal is
    never all-zero, so all its days are genuine picks).
  * Sector-matched alternative = the report's sector-matched basket
    (portfolio sector weights x equal-weight sector averages, picks
    included — the conservative choice).
  * Exposure-matched alternative = STATED BEFORE COMPUTING: for each
    held symbol on each day, the equal-weight average of same-sector
    symbols (excluding the pick itself) whose trailing-60-day market
    beta (vs the EW basket) is within +/-0.3 of the pick's beta AND
    whose trailing-60-day realized volatility is within +/-50%
    (relative) of the pick's volatility. If no such symbol exists, the
    sector average is used and the day is counted as a fallback
    (fallback rate reported). Beta/vol use data up to day d-1 only
    (no lookahead); trailing 60 trading days, minimum 40 observations.
  * After costs = the genuine-pick selection effect NET of the costs
    incurred on those genuine-pick dates. COST ATTRIBUTION METHOD
    (stated before computing): costs are charged on weight changes
    (cost_bps per unit of |weight change|). Each symbol-day's |dw| is
    attributed to the FALLBACK if the symbol is one of the
    alphabetical five (AAPL, ABBV, ABT, ADBE, AEP) AND the change is
    part of a fallback holding — i.e. the day is an alpha day, or the
    previous day was an alpha day and the symbol's weight is being
    reduced (exiting the fallback). Every other |dw| is attributed to
    GENUINE picks (including an alphabetical-five symbol held as a
    genuine pick on a real day). The day's log cost is split between
    fallback and genuine in proportion to their simple-cost shares
    (the split is exact in simple terms; the log split is the same
    proportion). Genuine-pick net selection = (selection on genuine
    days) + (genuine-attributed log cost). The day-attributed variant
    (all costs charged on real-pick days, including transition-day
    fallback exits) is reported as a sensitivity.
  * Uncertainty = cluster-robust standard error, clusters = rebalance
    decision dates (every 5th session). Each day's (net) selection is
    assigned to the decision that selected the picks held that day:
    the most recent rebalance date at or before d-1 whose signal was
    genuine (for real days) — min-hold can carry picks across a
    zero-signal rebalance, so the governing decision is the most
    recent GENUINE rebalance, not merely the most recent rebalance.
    SE(total) = sqrt(n_clusters) * sd(cluster sums); 95% CI = total
    +/- 1.96*SE. A 10-day-block SE (two rebalance cycles = the
    min-hold horizon, so a pick cannot span two blocks) is reported
    as a sensitivity: it is the more conservative uncertainty because
    picks span two rebalance cycles under min-hold 10. Per-block
    (fold / quarter) variation is also reported.
  * Decision-date counts = distinct rebalance dates on which genuine
    picks were made (signal non-zero on that rebalance date and the
    decision set genuine holdings).

Separate section: alphabetical fallback vs cash on the 73 blocked
days. Cash is a DEVELOPMENT DIAGNOSTIC, not a replacement January
base — this section does NOT propose changing the January base (which
holds the alphabetical five on blocked days).

Separate section: turnover costs modeled by the backtest vs execution
costs actually observed (one paper fill; two fresh IEX spread
observations; zero B19 decision-time spreads in production).

Usage: .venv/bin/python experiments/decision-attribution-v1-addendum/run_addendum.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "experiments" / "decision-attribution-v1"))

import run_decision_attribution as da  # noqa: E402

OUT_DIR = REPO / "experiments" / "decision-attribution-v1-addendum"
MAIN_DIR = REPO / "experiments" / "decision-attribution-v1"
ARM_A_DIR = REPO / "experiments" / "attribution-composite-replay-v1"
ADJ_DIR = REPO / "experiments" / "backtest-engine-correction-v2-ownership" / "adjusted_bars"

ALPHA_FIVE = ["AAPL", "ABBV", "ABT", "ADBE", "AEP"]
BETA_WINDOW = 60
BETA_MIN_OBS = 40
BETA_TOL = 0.3
VOL_TOL = 0.5

# Main-report figures the addendum must reproduce (gates).
EXPECTED = {
    "h7": {"selection": 0.2609, "allocation": 0.2760, "market": 0.5068,
           "r_cc": 1.0437, "exec": 0.0007, "cost_10bps_log": -0.0836,
           "v3_0bps": 1.8416, "v3_10bps": 1.6138, "v3_20bps": 1.4040,
           "trades": 210},
    "anchor": {"selection": 0.3549, "allocation": -0.1360, "market": 0.5068,
               "r_cc": 0.7256, "exec": -0.0114, "cost_10bps_log": -0.1030,
               "v3_0bps": 1.0426, "v3_10bps": 0.8426, "v3_20bps": 0.6620,
               "trades": 603},
    "arm_a": {"selection": -0.1095, "selection_real": 0.0633,
              "selection_alpha": -0.1728, "allocation_real": -0.0988,
              "allocation_alpha": 0.0417, "r_cc_real": 0.1434,
              "r_cc_alpha": -0.0379, "n_alpha": 73, "n_real": 189},
}


def _trailing_beta_vol(simple: pd.DataFrame):
    """Trailing-60d market beta (vs the EW basket) and trailing-60d
    realized volatility (std of daily simple returns), per symbol/day.
    Uses data up to day d-1 only. Minimum 40 observations."""
    ew = simple.mean(axis=1)
    beta = pd.DataFrame(np.nan, index=simple.index, columns=simple.columns)
    vol = pd.DataFrame(np.nan, index=simple.index, columns=simple.columns)
    for i in range(len(simple)):
        if i < BETA_MIN_OBS:
            continue
        w = simple.iloc[max(0, i - BETA_WINDOW):i]
        m = ew.iloc[max(0, i - BETA_WINDOW):i]
        ok = w.notna().sum() >= BETA_MIN_OBS
        mc = m - m.mean()
        var = float((mc ** 2).sum())
        if var <= 0:
            continue
        cov = ((w.sub(w.mean())).mul(mc, axis=0)).sum()
        beta.iloc[i] = (cov / var).where(ok)
        vol.iloc[i] = w.std()
    return beta, vol


def _exposure_matched_returns(simple: pd.DataFrame, beta: pd.DataFrame,
                              vol: pd.DataFrame):
    """Per-symbol-per-day exposure-matched simple return: the equal-weight
    average of same-sector symbols (excluding the pick) whose trailing
    beta is within +/-BETA_TOL and whose trailing vol is within
    +/-VOL_TOL (relative). Falls back to the sector average when no
    symbol matches; falls back to the EW basket when the symbol has no
    sector (UNMAPPED). Returns (R_exp, fallback_mask) where
    fallback_mask is True where the sector average (or EW) was used."""
    sectors: dict[str, list[str]] = {}
    for s in simple.columns:
        sectors.setdefault(da._sector_of(s), []).append(s)
    sec_ret = da._sector_simple_returns(simple)
    ew_ret = simple.mean(axis=1)
    r_exp = pd.DataFrame(np.nan, index=simple.index, columns=simple.columns)
    fb = pd.DataFrame(False, index=simple.index, columns=simple.columns)
    for day in simple.index:
        for s in simple.columns:
            sec = da._sector_of(s)
            b, v = beta.loc[day, s], vol.loc[day, s]
            cands = [c for c in sectors.get(sec, []) if c != s]
            matched = []
            if pd.notna(b) and pd.notna(v) and v > 0 and cands:
                for c in cands:
                    bc, vc = beta.loc[day, c], vol.loc[day, c]
                    if pd.isna(bc) or pd.isna(vc) or vc <= 0:
                        continue
                    if abs(bc - b) <= BETA_TOL and abs(vc / v - 1.0) <= VOL_TOL:
                        matched.append(c)
            if matched:
                r_exp.loc[day, s] = simple.loc[day, matched].mean()
            elif sec in sec_ret.columns:
                r_exp.loc[day, s] = sec_ret.loc[day, sec]
                fb.loc[day, s] = True
            else:
                r_exp.loc[day, s] = ew_ret.loc[day]
                fb.loc[day, s] = True
    return r_exp, fb


def _exposure_selection(weights: pd.DataFrame, simple: pd.DataFrame,
                        r_exp: pd.DataFrame) -> pd.Series:
    """Daily exposure-matched selection (log): R_cc - E, where E is the
    log of the portfolio-weighted exposure-matched basket."""
    w = weights.reindex(index=simple.index, columns=simple.columns).fillna(0.0)
    tot = w.sum(axis=1)
    w = w.div(tot, axis=0).fillna(0.0)
    r_cc_simple = (w * simple).sum(axis=1)
    e_simple = (w * r_exp.reindex(index=simple.index,
                                   columns=simple.columns)).sum(axis=1)
    return np.log1p(r_cc_simple.fillna(0.0)) - np.log1p(e_simple.fillna(0.0))


def _governing_decision(n_days: int, genuine_at_rebalance: np.ndarray):
    """For each day position pos, the rebalance position that selected
    the picks held that day: the most recent rebalance position
    (pos%5==0) at or before pos-1 whose signal was genuine. Returns an
    array of rebalance positions (or -1 for day 0 / no genuine
    rebalance yet). `genuine_at_rebalance` is a boolean array over
    positions (only rebalance positions are consulted)."""
    gov = np.full(n_days, -1, dtype=int)
    reb_positions = list(range(0, n_days, 5))
    genuine_set = {p for p in reb_positions if genuine_at_rebalance[p]}
    for pos in range(1, n_days):
        g = [p for p in reb_positions if p <= pos - 1 and p in genuine_set]
        if g:
            gov[pos] = g[-1]
    return gov


def _forward_selection(w: pd.DataFrame, simple: pd.DataFrame,
                       sector_ret: pd.DataFrame) -> pd.Series:
    """Engine-aligned daily selection: w[t] . ret(t->t+1) minus the
    sector basket's ret(t->t+1). The Brinson pairs w[t] with the
    return ON day t (t-1->t); the engine credits the weights held on
    day t with the return from t to t+1. The two agree over a full
    window up to boundary days, but differ on subsets (real vs alpha
    days) because the boundary days move between the subsets. This
    is a sensitivity check on the Brinson-based lead figures."""
    from sector_map import SECTOR_BENCHMARKS_BY_SYMBOL
    sr = simple.reindex(w.index)
    sec_ret = pd.DataFrame(
        {s: sector_ret[SECTOR_BENCHMARKS_BY_SYMBOL.get(s.upper(), "UNMAPPED")]
         for s in w.columns}, index=simple.index).reindex(w.index)
    out = []
    for i in range(len(w)):
        if i + 1 >= len(w):
            out.append(0.0)
            continue
        r = float((w.iloc[i] * sr.iloc[i + 1]).sum())
        s = float((w.iloc[i] * sec_ret.iloc[i + 1]).sum())
        out.append(float(np.log1p(r) - np.log1p(s)))
    return pd.Series(out, index=w.index)


def _cluster_se(daily: pd.Series, clusters: np.ndarray):
    """Cluster-robust SE of the total: clusters are decision dates.
    Returns (total, se, ci_lo, ci_hi, t_stat, n_clusters)."""
    df = pd.DataFrame({"v": daily.values, "c": clusters})
    df = df[df["c"] >= 0]
    sums = df.groupby("c")["v"].sum()
    n = len(sums)
    total = float(sums.sum())
    if n < 2:
        return total, float("nan"), float("nan"), float("nan"), float("nan"), n
    se = float(np.sqrt(n) * sums.std(ddof=1))
    return total, se, total - 1.96 * se, total + 1.96 * se, total / se if se > 0 else float("nan"), n


def _block_se(daily: pd.Series, block_len: int = 10):
    """Block SE with consecutive blocks of `block_len` days (sensitivity
    for the min-hold dependence: a pick cannot span two 10-day blocks
    under min-hold 10). Blocks aligned to the window start."""
    vals = daily.values
    n_blocks = int(np.ceil(len(vals) / block_len))
    sums = np.array([vals[i * block_len:(i + 1) * block_len].sum()
                     for i in range(n_blocks)])
    total = float(sums.sum())
    if n_blocks < 2:
        return total, float("nan"), float("nan"), float("nan"), float("nan"), n_blocks
    se = float(np.sqrt(n_blocks) * sums.std(ddof=1))
    return total, se, total - 1.96 * se, total + 1.96 * se, total / se if se > 0 else float("nan"), n_blocks


def _simple_from_log(log_total: float) -> float:
    return float(np.expm1(log_total))


def main() -> int:
    out: dict = {
        "experiment_id": "decision-attribution-v1-addendum",
        "note": "Development-only, train window only. Builds on "
                "decision-attribution-v1. No reserved window read. No "
                "trading rule changed, no parameter retuned, no new "
                "design registered, exp-top5-anchor-selection-v1 NOT started.",
        "gates": {},
    }
    all_ok = True

    # ---------- Load adjusted bars, simple returns, beta/vol ----------
    adj = da._load_adjusted_bars()
    closes = pd.DataFrame({s: f["close"] for s, f in adj.bars.items()}).sort_index()
    train_days = closes.loc["2024-01-02":"2026-08-17"].index
    simple = da._simple_returns(closes.loc[train_days])
    sector_ret = da._sector_simple_returns(simple)
    print(f"train window {train_days.min().date()}..{train_days.max().date()} "
          f"({len(train_days)} days, {len(simple.columns)} symbols)")
    beta, vol = _trailing_beta_vol(simple)
    r_exp, fb = _exposure_matched_returns(simple, beta, vol)
    print("beta/vol + exposure-matched returns built; "
          f"fallback rate (all symbol-days): "
          f"{float(fb.values.mean()) * 100:.1f}%")

    # ---------- H7 + anchor (saved series from the main report) ----------
    main_json = json.loads((MAIN_DIR / "decision-attribution-v1.json").read_text())
    h7_anchor: dict = {}
    sel_exp_series: dict = {}
    for tag, name in (("h7", "h7-c1c-reversion-rsi"),
                      ("anchor", "anchor-v3")):
        w = pd.read_csv(MAIN_DIR / "series" / f"{tag}_weights_v3.csv",
                        index_col=0, parse_dates=True)
        w.index = da._norm_index(w.index)
        daily = pd.read_csv(MAIN_DIR / "series" / f"{tag}_daily_attribution.csv",
                            index_col=0, parse_dates=True)
        daily.index = da._norm_index(daily.index)
        # Gate: recompute the Brinson from the saved weights and check
        # the totals against the main report.
        br = da._brinson(w, simple, sector_ret)
        exp = EXPECTED[tag]
        gate = {
            "selection": abs(br["totals_log"]["selection"] - exp["selection"]) < 0.0005,
            "allocation": abs(br["totals_log"]["allocation"] - exp["allocation"]) < 0.0005,
            "market": abs(br["totals_log"]["market"] - exp["market"]) < 0.0005,
            "r_cc": abs(br["totals_log"]["r_cc"] - exp["r_cc"]) < 0.0005,
        }
        all_ok &= all(gate.values())
        out["gates"][f"{tag}_brinson_repro"] = {k: bool(v) for k, v in gate.items()}
        print(f"{tag}: Brinson repro {gate} (selection "
              f"{br['totals_log']['selection']:+.4f} vs {exp['selection']:+.4f})")

        sel = br["selection"]
        # Daily log cost @10bps from the saved daily series.
        cost_log = (np.log1p(daily["v3_10bps"]) - np.log1p(daily["v3_0bps"]))
        cost_log.index = daily.index
        cost_log = cost_log.reindex(sel.index).fillna(0.0)
        # All H7/anchor days are genuine picks (signal never all-zero
        # for H7; the anchor's signal is all-zero on 56 days but its
        # min-hold keeps it invested in genuine picks — it never holds
        # the alphabetical fallback, which is an arm-A-only construct).
        sel_net = sel + cost_log
        # Exposure-matched selection (gross and net).
        sel_exp = _exposure_selection(w, simple, r_exp)
        sel_exp = sel_exp.reindex(sel.index).fillna(0.0)
        sel_exp_series[tag] = sel_exp
        sel_exp_net = sel_exp + cost_log
        # Fallback rate of the exposure match on held symbol-days.
        held = (w > 0)
        fb_rate = float(fb.where(held).stack().mean()) if held.values.any() else float("nan")
        # Clusters: governing genuine rebalance date per day.
        n = len(sel)
        genuine_reb = np.ones(n, dtype=bool)  # every rebalance is genuine here
        gov = _governing_decision(n, genuine_reb)
        decision_dates = sorted(set(gov[gov >= 0]))
        tot, se, lo, hi, t, nc = _cluster_se(sel_net, gov)
        tot10, se10, lo10, hi10, t10, nc10 = _block_se(sel_net, 10)
        # Cluster/block SE for the exposure-matched net as well.
        tote, see, loe, hie, te, nce = _cluster_se(sel_exp_net, gov)
        tot10e, se10e, lo10e, hi10e, t10e, nc10e = _block_se(sel_exp_net, 10)
        # Per-fold net selection.
        folds = [("fold0", "2024-07-11", "2025-01-16"),
                 ("fold1", "2025-01-17", "2025-07-28"),
                 ("fold2", "2025-07-29", "2026-02-03"),
                 ("fold3", "2026-02-04", "2026-08-12")]
        per_fold = {}
        for fname, fs, fe in folds:
            m = (sel_net.index >= fs) & (sel_net.index <= fe)
            per_fold[fname] = round(float(sel_net.loc[m].sum()), 4)
        # Simple-pp versions: the simple return of the selection effect
        # itself, exp(log) - 1, so the simple and log versions are the
        # same quantity in different units (the benchmark is the
        # sector-matched basket; the net version is net of the same
        # costs as the log net). Do NOT use the engine's @10bps return
        # here: it carries the engine's exit valuation and (for arm A)
        # a different price basis, so it would not match the log net.
        cost_log_total = float(cost_log.sum())
        sel_simple_gross = float(np.expm1(float(sel.sum())))
        sel_simple_net = float(np.expm1(float(sel_net.sum())))
        e_total = float((br["r_cc"] - sel_exp).sum())
        sel_exp_simple_gross = float(np.expm1(float(sel_exp.sum())))
        sel_exp_simple_net = float(np.expm1(float(sel_exp_net.sum())))
        entry = {
            "n_days": n,
            "n_decision_dates_genuine": len(decision_dates),
            "decision_dates": [str(sel.index[p].date()) for p in decision_dates[:3]]
            + ["..."] + [str(sel.index[p].date()) for p in decision_dates[-2:]],
            "selection_gross_log": round(float(sel.sum()), 4),
            "cost_log_10bps": round(float(cost_log.sum()), 4),
            "selection_net_log_10bps": round(float(sel_net.sum()), 4),
            "selection_simple_gross_pp": round(100 * sel_simple_gross, 2),
            "selection_simple_net_pp_10bps": round(100 * sel_simple_net, 2),
            "selection_exposure_gross_log": round(float(sel_exp.sum()), 4),
            "selection_exposure_net_log_10bps": round(float(sel_exp_net.sum()), 4),
            "selection_exposure_simple_gross_pp": round(100 * sel_exp_simple_gross, 2),
            "selection_exposure_simple_net_pp_10bps": round(100 * sel_exp_simple_net, 2),
            "exposure_cluster_se": {"total_log": round(tote, 4),
                                    "se_log": round(see, 4),
                                    "ci95_lo": round(loe, 4),
                                    "ci95_hi": round(hie, 4),
                                    "t_stat": round(te, 2),
                                    "n_clusters": nce,
                                    "method": "cluster-robust by governing "
                                              "rebalance decision date; "
                                              "same clusters as the "
                                              "sector-matched SE"},
            "exposure_block10_se": {"total_log": round(tot10e, 4),
                                    "se_log": round(se10e, 4),
                                    "ci95_lo": round(lo10e, 4),
                                    "ci95_hi": round(hi10e, 4),
                                    "t_stat": round(t10e, 2),
                                    "n_blocks": nc10e},
            "exposure_match_fallback_rate_held_pct": round(100 * fb_rate, 1),
            "cluster_se": {"total_log": round(tot, 4), "se_log": round(se, 4),
                           "ci95_lo": round(lo, 4), "ci95_hi": round(hi, 4),
                           "t_stat": round(t, 2), "n_clusters": nc,
                           "method": "cluster-robust by governing rebalance "
                                     "decision date (every 5th session); "
                                     "SE = sqrt(n)*sd(cluster sums)"},
            "block10_se": {"total_log": round(tot10, 4), "se_log": round(se10, 4),
                           "ci95_lo": round(lo10, 4), "ci95_hi": round(hi10, 4),
                           "t_stat": round(t10, 2), "n_blocks": nc10,
                           "method": "10-day consecutive blocks (two "
                                     "rebalance cycles = the min-hold "
                                     "horizon); sensitivity for the "
                                     "min-hold dependence across rebalance "
                                     "clusters"},
            "per_fold_net_log_10bps": per_fold,
        }
        h7_anchor[tag] = entry
        print(f"{tag}: genuine-pick selection gross "
              f"{entry['selection_gross_log']:+.4f} log, net @10bps "
              f"{entry['selection_net_log_10bps']:+.4f} log "
              f"({entry['selection_simple_net_pp_10bps']:+.2f} pp simple); "
              f"exposure net {entry['selection_exposure_net_log_10bps']:+.4f} log; "
              f"cluster SE {se:.4f}, t={t:.2f}, n_clusters={nc}; "
              f"decision dates={len(decision_dates)}")
    out["h7_anchor"] = h7_anchor

    # H7 restricted to the arm-A window (same-dates comparison).
    w7 = pd.read_csv(MAIN_DIR / "series" / "h7_weights_v3.csv",
                     index_col=0, parse_dates=True)
    w7.index = da._norm_index(w7.index)
    d7 = pd.read_csv(MAIN_DIR / "series" / "h7_daily_attribution.csv",
                     index_col=0, parse_dates=True)
    d7.index = da._norm_index(d7.index)
    win = (d7.index >= "2025-08-01") & (d7.index <= "2026-08-17")
    sel7w = d7.loc[win, "selection"]
    cost7w = (np.log1p(d7.loc[win, "v3_10bps"])
              - np.log1p(d7.loc[win, "v3_0bps"]))
    net7w = sel7w + cost7w
    # Governing rebalance dates inside the window (positions in the full window).
    full_pos = np.arange(len(d7))
    reb_full = (full_pos % 5 == 0)
    gov7 = _governing_decision(len(d7), np.ones(len(d7), dtype=bool))
    gov7w = gov7[win]
    totw, sew, low, hiw, tw, ncw = _cluster_se(net7w, gov7w)
    sel_exp7w = _exposure_selection(
        w7.loc[win], simple.loc[win], r_exp.loc[win])
    sel_exp7w = sel_exp7w.reindex(sel7w.index).fillna(0.0)
    out["h7_on_arm_a_window"] = {
        "window": "2025-08-01..2026-08-17",
        "n_days": int(win.sum()),
        "n_decision_dates_genuine": int(ncw),
        "selection_gross_log": round(float(sel7w.sum()), 4),
        "cost_log_10bps": round(float(cost7w.sum()), 4),
        "selection_net_log_10bps": round(float(net7w.sum()), 4),
        "selection_exposure_gross_log": round(float(sel_exp7w.sum()), 4),
        "selection_exposure_net_log_10bps": round(float((sel_exp7w + cost7w).sum()), 4),
        "cluster_se": {"total_log": round(totw, 4), "se_log": round(sew, 4),
                       "ci95_lo": round(low, 4), "ci95_hi": round(hiw, 4),
                       "t_stat": round(tw, 2), "n_clusters": ncw},
    }
    print(f"H7 on arm-A window: selection gross {float(sel7w.sum()):+.4f}, "
          f"net {float(net7w.sum()):+.4f}, exposure net "
          f"{float((sel_exp7w + cost7w).sum()):+.4f}, t={tw:.2f}, "
          f"n_clusters={ncw}")

    # ---------- Arm A (saved series, adjusted-price Brinson) ----------
    w_a = pd.read_csv(ARM_A_DIR / "weights_0bps.csv", index_col=0, parse_dates=True)
    w_a.index = da._norm_index(w_a.index)
    sig_a = pd.read_csv(ARM_A_DIR / "signal_a.csv", index_col=0, parse_dates=True)
    sig_a.index = da._norm_index(sig_a.index)
    ret0 = pd.read_csv(ARM_A_DIR / "daily_returns_0bps.csv", index_col=0, parse_dates=True)
    ret10 = pd.read_csv(ARM_A_DIR / "daily_returns_10bps.csv", index_col=0, parse_dates=True)
    ret0.index = da._norm_index(ret0.index)
    ret10.index = da._norm_index(ret10.index)
    adj_eval = closes.loc[w_a.index, w_a.columns]
    simple_a = da._simple_returns(adj_eval)
    sec_ret_a = da._sector_simple_returns(simple_a)
    br_a = da._brinson(w_a, simple_a, sec_ret_a)
    exp_a = EXPECTED["arm_a"]
    gate_a = {
        "selection": abs(br_a["totals_log"]["selection"] - exp_a["selection"]) < 0.0005,
    }
    all_ok &= all(gate_a.values())
    out["gates"]["arm_a_brinson_repro"] = {k: bool(v) for k, v in gate_a.items()}
    print(f"arm A: Brinson repro {gate_a} (selection "
          f"{br_a['totals_log']['selection']:+.4f} vs {exp_a['selection']:+.4f})")

    sig_zero = (sig_a.fillna(0.0).abs().sum(axis=1) == 0)
    alpha = sig_zero.shift(1).fillna(False).infer_objects(copy=False)
    alpha = alpha.reindex(br_a["selection"].index).fillna(False)
    real = ~alpha
    sel_a = br_a["selection"]
    # Daily log cost @10bps (legacy engine, saved series).
    cost_a = (np.log1p(ret10.iloc[:, 0]) - np.log1p(ret0.iloc[:, 0]))
    cost_a.index = da._norm_index(cost_a.index)
    cost_a = cost_a.reindex(sel_a.index).fillna(0.0)
    # Weights-based simple cost cross-check: 0.001 * sum |dw|.
    dw = w_a.diff().abs().sum(axis=1).fillna(0.0)
    cost_simple_w = 0.001 * dw
    # Symbol-level attribution: fallback |dw| vs genuine |dw|.
    prev_alpha = alpha.shift(1).fillna(False)
    fb_dw = pd.Series(0.0, index=w_a.index)
    for day in w_a.index:
        d = w_a.loc[day]
        p = w_a.shift(1).loc[day]
        fb_part = 0.0
        if alpha.loc[day]:
            # Alpha day: the alphabetical five being ENTERED (weight
            # rising toward 0.2) is fallback entry cost. Closing any
            # genuine holding — including reducing a five symbol from
            # a genuine overweight toward 0.2 — is genuine cost.
            for s in ALPHA_FIVE:
                if d.get(s, 0.0) > p.get(s, 0.0):
                    fb_part += float(d.get(s, 0.0) - p.get(s, 0.0))
        else:
            # Real day: reducing a five symbol that was a fallback
            # holding yesterday is the fallback exit; everything else
            # is genuine (including a five symbol held as a genuine
            # pick being rebalanced).
            if prev_alpha.loc[day]:
                for s in ALPHA_FIVE:
                    if d.get(s, 0.0) < p.get(s, 0.0):
                        fb_part += float(p.get(s, 0.0) - d.get(s, 0.0))
        fb_dw.loc[day] = fb_part
    gen_dw = (dw - fb_dw).clip(lower=0.0)
    tot_simple = float(cost_simple_w.sum())
    fb_simple = float(0.001 * fb_dw.sum())
    gen_simple = float(0.001 * gen_dw.sum())
    # Split the day's log cost by the simple-cost shares.
    with np.errstate(divide="ignore", invalid="ignore"):
        fb_share = np.where(dw.values > 0, fb_dw.values / dw.values, 0.0)
    cost_fb_log = pd.Series(cost_a.values * fb_share, index=cost_a.index)
    cost_gen_log = cost_a - cost_fb_log
    print(f"arm A cost cross-check: weights-based simple total "
          f"{tot_simple:.4f} (fallback {fb_simple:.4f}, genuine "
          f"{gen_simple:.4f}); log-cost total {float(cost_a.sum()):+.4f}, "
          f"fallback log {float(cost_fb_log.sum()):+.4f}, genuine log "
          f"{float(cost_gen_log.sum()):+.4f}")
    # Genuine-pick selection, gross and net (real days only).
    sel_real = sel_a.loc[real]
    sel_real_gross = float(sel_real.sum())
    # Genuine-attributed cost: costs on real days (genuine share) +
    # genuine entry costs on transition days (already in cost_gen_log,
    # which is defined for every day by the symbol split).
    cost_gen_total = float(cost_gen_log.sum())
    cost_gen_on_real = float(cost_gen_log.loc[real].sum())
    cost_gen_on_alpha = float(cost_gen_log.loc[alpha].sum())
    sel_real_net = sel_real_gross + cost_gen_total
    sel_real_net_dayattr = sel_real_gross + float(cost_a.loc[real].sum())
    # Exposure-matched selection on real days.
    sel_exp_a = _exposure_selection(w_a, simple_a, r_exp.loc[simple_a.index])
    sel_exp_a = sel_exp_a.reindex(sel_a.index).fillna(0.0)
    sel_exp_real = sel_exp_a.loc[real]
    sel_exp_real_net = float(sel_exp_real.sum()) + cost_gen_total
    # Fallback rate of the exposure match on held real-day symbol-days.
    held_a = (w_a.loc[real] > 0)
    fb_a = fb.loc[simple_a.index].reindex(index=w_a.index)
    fb_rate_a = float(fb_a.where(held_a).stack().mean())
    # Clusters: governing GENUINE rebalance date per real day.
    n_a = len(sel_a)
    genuine_reb_a = np.zeros(n_a, dtype=bool)
    for p in range(0, n_a, 5):
        genuine_reb_a[p] = not bool(sig_zero.iloc[p])
    gov_a = _governing_decision(n_a, genuine_reb_a)
    real_idx = np.where(real.values)[0]
    gov_real = gov_a[real_idx]
    # Cluster SE on the FULL genuine-net series (all days): on alpha
    # days the selection is 0 but the genuine cost of closing the
    # picks is real, so it belongs in the clusters of the decisions
    # that selected those picks. This makes the cluster total equal
    # the headline net (-0.1401), not the real-days-only subtotal.
    sel_a_full = sel_a.copy()
    sel_a_full.loc[alpha] = 0.0
    net_a_full = sel_a_full + cost_gen_log
    gov_a_full = _governing_decision(n_a, genuine_reb_a)
    tot_r, se_r, lo_r, hi_r, t_r, nc_r = _cluster_se(net_a_full, gov_a_full)
    tot_r10, se_r10, lo_r10, hi_r10, t_r10, nc_r10 = _block_se(net_a_full, 10)
    # Cluster/block SE for the exposure-matched net (same full
    # genuine-net construction: exposure selection 0 on alpha days,
    # genuine costs on all days).
    sel_exp_a_full = sel_exp_a.copy()
    sel_exp_a_full.loc[alpha] = 0.0
    net_exp_a_full = sel_exp_a_full + cost_gen_log
    tote_r, see_r, loe_r, hie_r, te_r, nce_r = _cluster_se(
        net_exp_a_full, gov_a_full)
    tot10e_r, se10e_r, lo10e_r, hi10e_r, t10e_r, nc10e_r = _block_se(
        net_exp_a_full, 10)
    decision_dates_a = sorted(set(gov_real[gov_real >= 0]))
    # Per-quarter net selection (full genuine-net series, so the
    # quarters sum to the headline net).
    q_blocks = [("Q3-2025-partial", "2025-08-01", "2025-09-30"),
                ("Q4-2025", "2025-10-01", "2025-12-31"),
                ("Q1-2026", "2026-01-01", "2026-03-31"),
                ("Q2-2026", "2026-04-01", "2026-06-30"),
                ("Q3-2026-partial", "2026-07-01", "2026-08-17")]
    per_q = {}
    for qname, qs, qe in q_blocks:
        m = (net_a_full.index >= qs) & (net_a_full.index <= qe)
        per_q[qname] = round(float(net_a_full.loc[m].sum()), 4)
    # Simple-pp versions: exp(log) - 1, the same quantity as the log
    # net in different units. (The legacy engine's @10bps return on
    # real days is on a different basis — raw prices + the off-by-one
    # exit valuation — so it is NOT used here; it would not match the
    # log net. See the fallback-vs-cash cross-check for that basis.)
    sel_simple_gross_a = float(np.expm1(sel_real_gross))
    sel_simple_net_a = float(np.expm1(sel_real_net))
    sel_exp_simple_gross_a = float(np.expm1(float(sel_exp_real.sum())))
    sel_exp_simple_net_a = float(np.expm1(sel_exp_real_net))
    arm_out = {
        "n_days": n_a,
        "n_real_days": int(real.sum()),
        "n_alpha_days": int(alpha.sum()),
        "n_decision_dates_genuine": len(decision_dates_a),
        "n_decision_dates_fallback": int(16),
        "selection_real_gross_log": round(sel_real_gross, 4),
        "cost_log_10bps_total": round(float(cost_a.sum()), 4),
        "cost_log_genuine_total": round(cost_gen_total, 4),
        "cost_log_genuine_on_real_days": round(cost_gen_on_real, 4),
        "cost_log_genuine_on_alpha_days": round(cost_gen_on_alpha, 4),
        "cost_log_fallback_total": round(float(cost_fb_log.sum()), 4),
        "cost_simple_total": round(tot_simple, 4),
        "cost_simple_genuine": round(gen_simple, 4),
        "cost_simple_fallback": round(fb_simple, 4),
        "selection_real_net_log_10bps": round(sel_real_net, 4),
        "selection_real_net_dayattributed_log_10bps": round(sel_real_net_dayattr, 4),
        "selection_simple_gross_pp": round(100 * sel_simple_gross_a, 2),
        "selection_simple_net_pp_10bps": round(100 * sel_simple_net_a, 2),
        "selection_exposure_real_gross_log": round(float(sel_exp_real.sum()), 4),
        "selection_exposure_real_net_log_10bps": round(sel_exp_real_net, 4),
        "selection_exposure_simple_gross_pp": round(100 * sel_exp_simple_gross_a, 2),
        "selection_exposure_simple_net_pp_10bps": round(100 * sel_exp_simple_net_a, 2),
        "exposure_cluster_se": {"total_log": round(tote_r, 4),
                                "se_log": round(see_r, 4),
                                "ci95_lo": round(loe_r, 4),
                                "ci95_hi": round(hie_r, 4),
                                "t_stat": round(te_r, 2),
                                "n_clusters": nce_r,
                                "method": "cluster-robust by governing "
                                          "genuine rebalance decision "
                                          "date; same clusters as the "
                                          "sector-matched SE"},
        "exposure_block10_se": {"total_log": round(tot10e_r, 4),
                                "se_log": round(se10e_r, 4),
                                "ci95_lo": round(lo10e_r, 4),
                                "ci95_hi": round(hi10e_r, 4),
                                "t_stat": round(t10e_r, 2),
                                "n_blocks": nc10e_r},
        "exposure_match_fallback_rate_held_pct": round(100 * fb_rate_a, 1),
        "cluster_se": {"total_log": round(tot_r, 4), "se_log": round(se_r, 4),
                       "ci95_lo": round(lo_r, 4), "ci95_hi": round(hi_r, 4),
                       "t_stat": round(t_r, 2), "n_clusters": nc_r,
                       "method": "cluster-robust by governing genuine "
                                 "rebalance decision date; SE = sqrt(n)*"
                                 "sd(cluster sums)"},
        "block10_se": {"total_log": round(tot_r10, 4), "se_log": round(se_r10, 4),
                       "ci95_lo": round(lo_r10, 4), "ci95_hi": round(hi_r10, 4),
                       "t_stat": round(t_r10, 2), "n_blocks": nc_r10,
                       "method": "10-day consecutive blocks; sensitivity "
                                 "for the min-hold dependence"},
        "per_quarter_net_log_10bps": per_q,
    }
    out["arm_a"] = arm_out
    print(f"arm A real picks: selection gross {sel_real_gross:+.4f} log, "
          f"genuine cost {cost_gen_total:+.4f} log, net "
          f"{sel_real_net:+.4f} log ({100 * sel_simple_net_a:+.2f} pp simple); "
          f"exposure net {sel_exp_real_net:+.4f} log; cluster SE {se_r:.4f}, "
          f"t={t_r:.2f}, n_clusters={nc_r}; decision dates={len(decision_dates_a)}")

    # ---------- Fallback vs cash (73 alpha days) ----------
    rcc_alpha = float(br_a["r_cc"].loc[alpha].sum())
    # Fallback entry cost (on alpha days) and exit cost (on transition days).
    cost_fb_entry = float(cost_fb_log.loc[alpha].sum())
    cost_fb_exit = float(cost_fb_log.loc[real].sum())
    cost_fb_total = float(cost_fb_log.sum())
    # Legacy engine's @10bps daily return summed over alpha days (cross-check).
    eng_alpha_10 = float(np.log1p(ret10.iloc[:, 0]).loc[alpha].sum())
    eng_alpha_0 = float(np.log1p(ret0.iloc[:, 0]).loc[alpha].sum())
    fb_alpha_subtotal = rcc_alpha + cost_fb_entry
    fb_roundtrip = rcc_alpha + cost_fb_total
    out["fallback_vs_cash"] = {
        "n_alpha_days": int(alpha.sum()),
        "n_fallback_episodes": 10,
        "r_cc_alpha_log": round(rcc_alpha, 4),
        "cost_fallback_entry_log_10bps": round(cost_fb_entry, 4),
        "cost_fallback_exit_log_10bps": round(cost_fb_exit, 4),
        "cost_fallback_total_log_10bps": round(cost_fb_total, 4),
        "fallback_alpha_day_subtotal_log_10bps": round(fb_alpha_subtotal, 4),
        "fallback_roundtrip_log_10bps": round(fb_roundtrip, 4),
        "fallback_roundtrip_simple_pp_10bps": round(100 * float(np.expm1(fb_roundtrip)), 2),
        "fallback_alpha_day_subtotal_simple_pp_10bps": round(
            100 * float(np.expm1(fb_alpha_subtotal)), 2),
        "cash_log": 0.0,
        "cash_simple_pp": 0.0,
        "legacy_engine_alpha_return_log_10bps": round(eng_alpha_10, 4),
        "legacy_engine_alpha_return_log_0bps": round(eng_alpha_0, 4),
        "label": "Cash is a DEVELOPMENT DIAGNOSTIC, not a replacement "
                 "January base. This comparison does NOT propose changing "
                 "the January base (which holds the alphabetical five on "
                 "blocked days).",
    }
    print(f"fallback vs cash: R_cc(alpha) {rcc_alpha:+.4f}, entry cost "
          f"{cost_fb_entry:+.4f}, exit cost {cost_fb_exit:+.4f}, "
          f"round-trip {fb_roundtrip:+.4f} log "
          f"({100 * float(np.expm1(fb_roundtrip)):+.2f} pp simple) vs cash 0; "
          f"legacy engine alpha return @10bps {eng_alpha_10:+.4f} log")

    # ---------- Sensitivity: engine-aligned (forward) returns ----------
    # The Brinson pairs w[t] with the return ON day t; the engine
    # credits w[t] with the return from t to t+1. Over a full window
    # the two agree up to boundary days; on subsets (real vs alpha)
    # the boundary days move between subsets, so the subset figures
    # differ. This block recomputes the headline selections under
    # the forward alignment. The fallback's forward gross is the
    # holding-period return actually earned while holding the five
    # (the engine's alpha-day sum); its round-trip adds the same
    # entry/exit costs as the Brinson-based figure.
    fwd: dict = {}
    for tag in ("h7", "anchor"):
        wf = pd.read_csv(MAIN_DIR / "series" / f"{tag}_weights_v3.csv",
                         index_col=0, parse_dates=True)
        wf.index = da._norm_index(wf.index)
        fsel = _forward_selection(wf, simple, sector_ret)
        fwd_gross = float(fsel.sum())
        fwd_net = fwd_gross + float(
            h7_anchor[tag]["cost_log_10bps"])
        fwd[tag] = {"selection_gross_log": round(fwd_gross, 4),
                    "selection_net_log_10bps": round(fwd_net, 4),
                    "selection_simple_net_pp_10bps": round(
                        100 * float(np.expm1(fwd_net)), 2)}
    fsel_a = _forward_selection(w_a, simple, sector_ret)
    fwd_a_gross = float(fsel_a.loc[real].sum())
    fwd_a_net = fwd_a_gross + float(cost_gen_total)
    # Forward portfolio return on alpha days (holding-period gross).
    sr_a = simple.reindex(w_a.index)
    fwd_ret_a = pd.Series(
        [float((w_a.iloc[i] * sr_a.iloc[i + 1]).sum())
         if i + 1 < len(w_a) else 0.0 for i in range(len(w_a))],
        index=w_a.index)
    fwd_alpha_gross = float(np.log1p(fwd_ret_a.loc[alpha]).sum())
    fwd_alpha_roundtrip = fwd_alpha_gross + cost_fb_total
    fwd["arm_a_real"] = {"selection_gross_log": round(fwd_a_gross, 4),
                         "selection_net_log_10bps": round(fwd_a_net, 4),
                         "selection_simple_net_pp_10bps": round(
                             100 * float(np.expm1(fwd_a_net)), 2)}
    fwd["fallback_holding_period"] = {
        "gross_log_10bps": round(fwd_alpha_gross, 4),
        "roundtrip_log_10bps": round(fwd_alpha_roundtrip, 4),
        "roundtrip_simple_pp_10bps": round(
            100 * float(np.expm1(fwd_alpha_roundtrip)), 2),
        "note": "Holding-period return actually earned while holding "
                "the alphabetical five (engine-aligned); the "
                "Brinson-based calendar figure understates the loss "
                "because it pairs each alpha day's weights with the "
                "previous day's return, moving the boundary days."}
    out["sensitivity_forward_alignment"] = fwd
    print(f"forward-alignment sensitivity: H7 net {fwd['h7']['selection_net_log_10bps']:+.4f}, "
          f"anchor net {fwd['anchor']['selection_net_log_10bps']:+.4f}, "
          f"arm A real net {fwd['arm_a_real']['selection_net_log_10bps']:+.4f}, "
          f"fallback round-trip {fwd_alpha_roundtrip:+.4f} log")

    # ---------- Modeled vs observed execution costs ----------
    h7_daily = pd.read_csv(MAIN_DIR / "series" / "h7_daily_attribution.csv",
                           index_col=0, parse_dates=True)
    h7_cost_log = float((np.log1p(h7_daily["v3_10bps"])
                         - np.log1p(h7_daily["v3_0bps"])).sum())
    out["costs_modeled_vs_observed"] = {
        "modeled": {
            "definition": "cost_bps charged on every weight change "
                          "(per-leg; at 10bps, ~20bps per round trip). "
                          "A model input, not a measurement.",
            "h7_total_log_10bps": round(h7_cost_log, 4),
            "arm_a_total_log_10bps": round(float(cost_a.sum()), 4),
        },
        "observed": {
            "one_shot_fill": {
                "symbol": "F", "date": "2026-12-02", "side": "buy", "qty": 1,
                "order_type": "limit", "limit_price": 11.79,
                "submission_midpoint": 12.035,
                "fill_price": 11.79,
                "fill_vs_midpoint_bps": -203.6,
                "note": "A limit buy at 0.98x the submission midpoint "
                        "that filled at its limit. The fill was 203.6 bps "
                        "BELOW the submission midpoint — a limit discount, "
                        "not a market-order execution cost. n=1.",
            },
            "fresh_iex_spreads_F_bps": [8.21, 8.31],
            "fresh_iex_spreads_note": "Dec 1, 2026 09:35 ET open (bid "
                "12.18 / ask 12.19, midpoint 12.185, fresh) and Dec 2, "
                "2026 10:19 ET one-shot decision time (bid 12.03 / ask "
                "12.04, midpoint 12.035, fresh). n=2, one symbol (F), "
                "same week. Not a universe spread estimate.",
            "b19_decision_time_spreads_in_production": 0,
            "b19_note": "B19 logs quoted_spread_bps at decision time, "
                "but the regime gate stops every production daily run "
                "before any quote is requested (verified in the Dec 4, "
                "2026 decision log: quote_snapshot status "
                "'quote_not_requested'). Zero decision-time spreads have "
                "ever been logged in production.",
            "stale_or_invalid_quotes": "Nov 30, 2026 16:11 ET: SPY "
                "~601 bps and NVDA ~1184 bps — both stale (16:00 close "
                "stamp, age ~674s), unusable as spread estimates. F at "
                "16:10 ET: ask $0.00, invalid, no spread. Dec 1 07:59 ET "
                "pre-market: same stale F quote (age ~16h). Stale and "
                "invalid quotes are not spread observations.",
            "verdict": "The observed sample (n=1 fill, n=2 fresh "
                       "spreads on one symbol, zero production "
                       "decision-time spreads) is far too small to "
                       "estimate an execution cost. The modeled cost is "
                       "NOT an observed cost and must not be presented "
                       "as one.",
        },
    }

    out["reproduction_all"] = bool(all_ok)
    print(f"\nReproduction (all gates): {all_ok}")
    if not all_ok:
        print("REPRODUCTION FAILED — stopping before writing output.")
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "decision-attribution-v1-addendum.json").write_text(
        json.dumps(out, indent=1, default=str))
    # Save the daily series used (audit trail).
    ser_dir = OUT_DIR / "series"
    ser_dir.mkdir(parents=True, exist_ok=True)
    for tag in ("h7", "anchor"):
        d = pd.read_csv(MAIN_DIR / "series" / f"{tag}_daily_attribution.csv",
                        index_col=0, parse_dates=True)
        d.index = da._norm_index(d.index)
        cost = np.log1p(d["v3_10bps"]) - np.log1p(d["v3_0bps"])
        pd.DataFrame({"selection": d["selection"],
                      "cost_log_10bps": cost,
                      "selection_net_10bps": d["selection"] + cost,
                      "selection_exposure": sel_exp_series[tag],
                      "selection_exposure_net_10bps":
                          sel_exp_series[tag] + cost}
                     ).to_csv(ser_dir / f"{tag}_genuine_daily.csv")
    pd.DataFrame({"selection": sel_a,
                  "selection_exposure": sel_exp_a,
                  "cost_log_10bps": cost_a,
                  "cost_log_genuine": cost_gen_log,
                  "cost_log_fallback": cost_fb_log,
                  "is_alpha_day": alpha.astype(int),
                  "is_real_day": real.astype(int)}
                 ).to_csv(ser_dir / "arm_a_daily.csv")
    print(f"Wrote {OUT_DIR / 'decision-attribution-v1-addendum.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
