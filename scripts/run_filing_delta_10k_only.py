#!/usr/bin/env python3
"""Run exp-filing-delta-10k-only-v1: Haiku ranking vs Haiku + 10-K-only filing-delta tilt.

TRAIN PERIOD ONLY (decision days 2024-01-02..2026-08-17). $0 LLM.
Reuses the parent experiment exp-filing-delta-v1's exact machinery:
scripts/run_filing_delta.py helpers (cohort loop, daily ICs, Newey-West,
bootstraps, sensitivities), r2_panels cohort machinery, filing_delta.py
feature code, and the registered v2 baseline. Only differences vs the
parent, per the frozen design doc
(experiments/exp-filing-delta-10k-only-v1-design.md):

  (1) FORM RESTRICTION: the delta table is built from 10-K filings
      only, each compared YoY with its most recent prior 10-K
      (same-form prior, via filing_delta.find_prior_filing).
  (2) MINIMUM-SENTENCE RULE: a filing is `known` only if BOTH the
      current and the prior 10-K risk sections have >= 10 ELIGIBLE
      sentences (>= 4 word tokens, the feature's own eligibility
      rule). Anything else is `unknown` and gets tilt 0.

Sanity checks run BEFORE the headline (hard stops if they fail):
  (a) DIAGNOSTIC REPRODUCTION: the parent's post-hoc diagnostic
      reported a 10-K-only delta IC of -0.0219 (NW t -1.59, n=269
      known filings, n=611 days) on the PRE-RULE panel. This run
      recomputes it from the same machinery; a mismatch stops the
      run. It is a cross-check only, NOT the result.
  (b) BASELINE REPRODUCTION: the baseline arm is the parent's
      baseline unchanged, so its IC (+0.0350) and net return @10bps
      (+53.86%) must reproduce. A mismatch stops the run.

Decision rule (frozen design doc + user's instruction): DROP if the
IC change <= 0 or the net return difference <= 0 at 10bps; REGISTER
FOR A FUTURE PROSPECTIVE TEST only if the IC change is positive
with the issuer-cluster bootstrap CI excluding 0 AND the net return
difference is positive at 10bps AND both sensitivities keep the sign
AND >= 10 known filings; anything between DROP and promotion is
recorded as INCONCLUSIVE (the design doc's COLLECT conditions map
to INCONCLUSIVE per the user's instruction). The parent's DROP stands.

Outputs (experiments/results/):
  exp-filing-delta-10k-only-v1.json        — full results
  exp-filing-delta-10k-only-v1.md          — human-readable results
  exp-filing-delta-10k-only-v1-delta-table.json — per-filing delta + evidence
  exp-filing-delta-10k-only-v1-events.json  — per-event IC table

Usage:
    .venv/bin/python scripts/run_filing_delta_10k_only.py [--out-dir DIR]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import filing_delta as fd
import r2_panels as r2
import run_filing_delta as rd
import run_llm_backtest as p2
from analyze_sprint_patterns import fwd_returns
from sector_map import sector_benchmark_for

# Frozen (design doc): identical to the parent experiment.
HORIZON = rd.HORIZON            # 5, cohort rebalance cycle (weekly)
MIN_HOLD_DAYS = rd.MIN_HOLD_DAYS  # 10
MAX_POSITIONS = rd.MAX_POSITIONS  # 60
COSTS = rd.COSTS                # (0, 10, 20) bps
IC_HORIZON = rd.IC_HORIZON      # 20 trading days
TILT = rd.TILT                  # 0.25
MIN_DAY_EVENTS = rd.MIN_DAY_EVENTS  # 20
NW_LAG = rd.NW_LAG              # 19
N_BOOT = rd.N_BOOT              # 500
BLOCK_LEN = rd.BLOCK_LEN        # 20
MIN_SENTENCES = 10              # frozen: >= 10 eligible sentences BOTH sides

# Diagnostic reproduction tolerances (sanity check (a)).
DIAG_IC = -0.0219
DIAG_NW_T = -1.59
DIAG_N_KNOWN = 269
DIAG_N_DAYS = 611
DIAG_TOL_IC = 0.002
DIAG_TOL_T = 0.25
DIAG_TOL_DAYS = 2

# Baseline reproduction tolerances (sanity check (b)).
BASE_IC = 0.0350
BASE_NET10 = 0.5386
BASE_TOL = 0.0015


# ----------------------------------------------------------------------
# Minimum-sentence rule
# ----------------------------------------------------------------------
def prior_sentence_counts(filings: pd.DataFrame, delta_table: pd.DataFrame) -> pd.Series:
    """Eligible-sentence count of each row's prior filing risk section.

    Prior looked up by prior_accession in the full v1 excerpt set.
    NaN where there is no prior filing (or the prior risk text is
    missing/empty). Uses filing_delta.eligible_sentences exactly.
    """
    risk_by_accession = {}
    for acc, risk in zip(filings["accession"], filings["risk_text"]):
        risk_by_accession.setdefault(acc, risk or "")
    out = []
    for _, row in delta_table.iterrows():
        prior_acc = row.get("prior_accession")
        if prior_acc is None or pd.isna(prior_acc):
            out.append(np.nan)
            continue
        prior_risk = risk_by_accession.get(prior_acc, "")
        if not str(prior_risk).strip():
            out.append(0)
            continue
        out.append(len(fd.eligible_sentences(prior_risk)))
    return pd.Series(out, index=delta_table.index, dtype=float)


def current_sentence_counts(delta_table: pd.DataFrame, filings: pd.DataFrame) -> pd.Series:
    """Eligible-sentence count of each row's own risk section.

    Computed directly from the filing's risk_text (same function the
    feature uses), so it is defined even for rows the parent's table
    marks unknown. Must equal the table's n_sentences wherever the
    table says the delta is known (checked in main()).
    """
    risk_by_accession = {}
    for acc, risk in zip(filings["accession"], filings["risk_text"]):
        risk_by_accession.setdefault(acc, risk or "")
    out = []
    for _, row in delta_table.iterrows():
        risk = risk_by_accession.get(row["accession"], "")
        if not str(risk).strip():
            out.append(0)
            continue
        out.append(len(fd.eligible_sentences(risk)))
    return pd.Series(out, index=delta_table.index, dtype=float)


def apply_sentence_rule(delta_table: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Apply the frozen >= 10-sentences-both-sides rule.

    `delta_table` must already carry n_sentences (current side) and
    n_prior_sentences (prior side). Rows that were known and fail the
    rule become unknown (delta None) with a reason naming the failing
    side. Rows already unknown keep their original reason. Returns
    the ruled table and a sentence-check summary dict.
    """
    ruled = delta_table.copy()
    known_before = ruled["delta"].notna()
    cur = ruled["n_sentences"]
    pri = ruled["n_prior_sentences"]
    fail_cur = known_before & (cur < MIN_SENTENCES)
    fail_pri = known_before & (pri < MIN_SENTENCES)
    fail_both = fail_cur & fail_pri
    fail_cur_only = fail_cur & ~fail_pri
    fail_pri_only = fail_pri & ~fail_cur
    ruled.loc[fail_both, "exclusion_reason"] = "below_min_sentences_both"
    ruled.loc[fail_cur_only, "exclusion_reason"] = "below_min_sentences_current"
    ruled.loc[fail_pri_only, "exclusion_reason"] = "below_min_sentences_prior"
    ruled.loc[fail_cur | fail_pri, "delta"] = None
    summary = {
        "n_in_scope_10k": int(len(ruled)),
        "n_known_before_rule": int(known_before.sum()),
        "n_pass_both_sides": int((known_before & (cur >= MIN_SENTENCES) & (pri >= MIN_SENTENCES)).sum()),
        "n_fail_current_only": int(fail_cur_only.sum()),
        "n_fail_prior_only": int(fail_pri_only.sum()),
        "n_fail_both": int(fail_both.sum()),
        "n_fail_total": int((fail_cur | fail_pri).sum()),
        "n_known_after_rule": int(ruled["delta"].notna().sum()),
        "n_unknown_after_rule": int(ruled["delta"].isna().sum()),
        "unknown_by_reason_after_rule": ruled.loc[ruled["delta"].isna(), "exclusion_reason"].value_counts().to_dict(),
        # Sentence-count distributions over ALL in-scope 10-K filings.
        "current_n_sentences_median": float(cur.median()),
        "current_n_sentences_mean": float(cur.mean()),
        "current_n_lt_10": int((cur < MIN_SENTENCES).sum()),
        "prior_n_sentences_median": float(pri.median()),
        "prior_n_sentences_mean": float(pri.mean()),
        "prior_n_lt_10": int((pri < MIN_SENTENCES).sum()),
        "prior_n_missing": int(pri.isna().sum()),
    }
    return ruled, summary


# ----------------------------------------------------------------------
# Decision rule (frozen design doc + user's INCONCLUSIVE instruction)
# ----------------------------------------------------------------------
def apply_decision_rule(ic_change: float, ic_ci_95: list,
                        net10_diff_pp: float, loo_ic_change: float,
                        loo_net10_diff_pp: float, delay_net10_diff_pp: float,
                        n_known: int) -> dict:
    """Exactly one verdict: DROP / INCONCLUSIVE / REGISTER_FOR_PROSPECTIVE_TEST.

    Coverage floor first (design doc): fewer than 10 known filings
      cannot support a judgment — INCONCLUSIVE, not DROP (a thin
      sample is not evidence against the signal).
    DROP: IC change <= 0, or net return difference <= 0 at 10bps.
    REGISTER: IC change > 0 with the issuer-cluster bootstrap CI
      excluding 0, AND net diff > 0 @10bps, AND both sensitivities
      keep the sign (LOO IC change > 0, LOO net diff > 0, delayed
      net diff > 0), AND >= 10 known filings.
    INCONCLUSIVE: everything between DROP and promotion (the design
      doc's COLLECT conditions, per the user's instruction).
    """
    if n_known < 10:
        return {"verdict": "INCONCLUSIVE",
                "reasons": [f"coverage too thin: {n_known} known filings (< 10) — "
                            "not evidence against the signal"]}
    reasons = []
    if ic_change <= 0:
        reasons.append(f"IC change {ic_change:.4f} <= 0")
    if net10_diff_pp <= 0:
        reasons.append(f"net return difference {net10_diff_pp:.2f}pp <= 0 at 10bps")
    if reasons:
        return {"verdict": "DROP", "reasons": reasons}
    ci_excludes_zero = ic_ci_95[0] > 0
    sens_ok = (loo_ic_change > 0 and loo_net10_diff_pp > 0
               and delay_net10_diff_pp > 0)
    if ci_excludes_zero and sens_ok:
        return {"verdict": "REGISTER_FOR_PROSPECTIVE_TEST",
                "reasons": ["IC change positive with bootstrap CI excluding 0",
                            "net return difference positive at 10bps",
                            "both sensitivities keep the sign",
                            f"{n_known} known filings (>= 10)"]}
    if not ci_excludes_zero:
        reasons.append(f"bootstrap 95% CI [{ic_ci_95[0]:.4f}, {ic_ci_95[1]:.4f}] includes 0")
    if loo_ic_change <= 0:
        reasons.append(f"leave-one-out IC change {loo_ic_change:.4f} flips sign")
    if loo_net10_diff_pp <= 0:
        reasons.append(f"leave-one-out net10 difference {loo_net10_diff_pp:.2f}pp flips sign")
    if delay_net10_diff_pp <= 0:
        reasons.append(f"delayed-entry net10 difference {delay_net10_diff_pp:.2f}pp flips sign")
    return {"verdict": "INCONCLUSIVE", "reasons": reasons}


def _mean_daily_ic(df, col, min_n=MIN_DAY_EVENTS):
    """Mean daily cross-sectional Spearman IC on an event frame."""
    ics = []
    for _, g in df.groupby("day"):
        if len(g) < min_n:
            continue
        ic = float(g[col].rank().corr(g["fwd_rel"].rank(), method="pearson"))
        if not np.isnan(ic):
            ics.append(ic)
    return float(np.mean(ics)) if ics else float("nan")


def _delta_ic_on_panel(panel, fwd_train, label):
    """Daily ICs of a carried-forward delta panel vs fwd sector-relative returns."""
    s = rd.daily_ics(panel, fwd_train)
    nw_se = rd.newey_west_se(s, NW_LAG)
    return {
        "n_days": int(len(s)),
        "mean_ic": float(s.mean()) if len(s) else None,
        "nw_se": float(nw_se) if nw_se == nw_se else None,
        "nw_tstat": float(s.mean() / nw_se) if len(s) and nw_se and nw_se > 0 else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Run exp-filing-delta-10k-only-v1 (train only).")
    ap.add_argument("--out-dir", default=str(REPO / "experiments" / "results"))
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    print("loading r2 data (cached bars + scores, $0) ...", flush=True)
    d = r2.load_r2_data()
    train_days = d["train_days"]
    days = d["days"]
    prices = d["prices"]
    prices_train = prices.loc[train_days]
    score = d["score"].loc[train_days]
    variants = d["variants"]
    filings = d["filings"]
    print(f"train days {train_days[0].date()}..{train_days[-1].date()} "
          f"({len(train_days)}); window {days[0].date()}..{days[-1].date()}",
          flush=True)

    # --- in-scope 10-K filings + delta table (parent machinery) --------
    print("scoping in-scope filings ...", flush=True)
    in_scope = p2.in_scope_filings(filings, variants, train_days)
    in_scope_10k = in_scope[in_scope["form"] == "10-K"].copy()
    print(f"in-scope filings: {len(in_scope)} (10-K: {len(in_scope_10k)})", flush=True)
    print("computing filing deltas (deterministic, $0) ...", flush=True)
    delta_table = fd.build_delta_table(filings, in_scope_10k)
    known_pre = delta_table["delta"].notna()
    print(f"10-K known delta (pre-rule): {int(known_pre.sum())}/{len(delta_table)}; "
          f"unknown by reason: "
          f"{delta_table.loc[~known_pre, 'exclusion_reason'].value_counts().to_dict()}",
          flush=True)

    # --- sentence counts, both sides ------------------------------------
    print("counting eligible sentences on both sides ...", flush=True)
    delta_table["n_prior_sentences"] = prior_sentence_counts(filings, delta_table)
    cur_counts = current_sentence_counts(delta_table, filings)
    # Consistency: where the parent's table says known, the directly
    # computed current-side count must equal its n_sentences.
    mismatch = (known_pre & (cur_counts != delta_table["n_sentences"])).sum()
    assert int(mismatch) == 0, f"current sentence counts disagree with delta table on {mismatch} rows"
    delta_table["n_sentences"] = cur_counts  # defined for every row now
    print(f"current-side sentences: median {cur_counts.median():.0f}, "
          f"<10: {int((cur_counts < MIN_SENTENCES).sum())}; prior-side: median "
          f"{delta_table['n_prior_sentences'].median():.0f}, "
          f"<10: {int((delta_table['n_prior_sentences'] < MIN_SENTENCES).sum())}, "
          f"missing: {int(delta_table['n_prior_sentences'].isna().sum())}", flush=True)

    # --- forward returns + boundary mask (parent, verbatim) -------------
    fwd20 = fwd_returns(prices, IC_HORIZON)
    fwd20_rel = rd.sector_relative_fwd(fwd20)
    last_train_pos = int(days.get_indexer([train_days[-1]])[0])
    usable = pd.Series(True, index=days)
    usable.iloc[last_train_pos - IC_HORIZON:] = False
    fwd20_rel = fwd20_rel.where(usable, np.nan)
    fwd_train = fwd20_rel.loc[train_days]

    # --- sanity check (a): reproduce the parent's 10-K-only diagnostic -
    print("sanity check (a): reproducing the parent's 10-K-only diagnostic ...", flush=True)
    panel_pre_rule = fd.carry_forward_delta(delta_table, train_days, list(score.columns))
    diag = _delta_ic_on_panel(panel_pre_rule, fwd_train, "delta")
    diag_record = {
        "reported": {"mean_ic": DIAG_IC, "nw_tstat": DIAG_NW_T,
                     "n_known_filings": DIAG_N_KNOWN, "n_days": DIAG_N_DAYS},
        "reproduced": {"mean_ic": diag["mean_ic"], "nw_tstat": diag["nw_tstat"],
                       "n_known_filings": int(known_pre.sum()), "n_days": diag["n_days"]},
    }
    print(f"  diagnostic reproduced: mean IC {diag['mean_ic']:.4f} "
          f"(reported {DIAG_IC}), NW t {diag['nw_tstat']:.2f} "
          f"(reported {DIAG_NW_T}), n_days {diag['n_days']} "
          f"(reported {DIAG_N_DAYS}), n_known {int(known_pre.sum())} "
          f"(reported {DIAG_N_KNOWN})", flush=True)
    diag_ok = (abs(diag["mean_ic"] - DIAG_IC) <= DIAG_TOL_IC
               and abs(diag["nw_tstat"] - DIAG_NW_T) <= DIAG_TOL_T
               and abs(diag["n_days"] - DIAG_N_DAYS) <= DIAG_TOL_DAYS
               and int(known_pre.sum()) == DIAG_N_KNOWN)
    if not diag_ok:
        print("STOP: diagnostic did NOT reproduce within tolerance. "
              "The setup differs from the parent's diagnostic construction; "
              "not proceeding to the headline.", flush=True)
        print(json.dumps(diag_record, indent=1, default=str), flush=True)
        return 2
    print("  diagnostic reproduces within tolerance — proceeding.", flush=True)

    # Secondary diagnostic (context only, not a stop condition): the
    # parent's second cut (+0.0351, t +1.78, n=497 days) was "filings
    # with >= 10 sentences on BOTH sides". Its construction (10-K-only
    # vs all forms) is not recorded, so compute both and see which
    # matches. The 10-K-only version is this run's ruled panel.
    ruled_table, sentence_check = apply_sentence_rule(delta_table)
    panel_ruled = fd.carry_forward_delta(ruled_table, train_days, list(score.columns))
    diag_10k_both = _delta_ic_on_panel(panel_ruled, fwd_train, "delta")
    diag_both_record = {"ten_k_only_both_sides": diag_10k_both}
    try:
        parent_table = pd.read_json(
            REPO / "experiments" / "results" / "exp-filing-delta-v1-delta-table.json")
        # read_json leaves filing_date as strings (object dtype); the
        # carried-forward panel needs real datetimes (searchsorted).
        parent_table["filing_date"] = pd.to_datetime(parent_table["filing_date"])
        parent_table["prior_filing_date"] = pd.to_datetime(parent_table["prior_filing_date"])
        parent_table["n_prior_sentences"] = prior_sentence_counts(filings, parent_table)
        parent_known = parent_table["delta"].notna()
        parent_both = parent_table[
            parent_known
            & (parent_table["n_sentences"] >= MIN_SENTENCES)
            & (parent_table["n_prior_sentences"] >= MIN_SENTENCES)].copy()
        parent_both.loc[:, "delta"] = parent_both["delta"]
        panel_all_both = fd.carry_forward_delta(parent_both, train_days, list(score.columns))
        diag_all_both = _delta_ic_on_panel(panel_all_both, fwd_train, "delta")
        diag_both_record["all_forms_both_sides"] = {
            **diag_all_both, "n_known_filings": int(len(parent_both))}
    except Exception as exc:  # secondary diagnostic only; never blocks
        diag_both_record["all_forms_both_sides"] = {"error": str(exc)}
    print(f"  second-cut diagnostic: 10-K-only both-sides mean IC "
          f"{diag_10k_both['mean_ic']:.4f}, t {diag_10k_both['nw_tstat']:.2f}, "
          f"n_days {diag_10k_both['n_days']}; all-forms both-sides "
          f"{diag_both_record['all_forms_both_sides']}", flush=True)

    n_known = int(ruled_table["delta"].notna().sum())
    print(f"sentence rule: {sentence_check['n_pass_both_sides']} pass both sides, "
          f"fail current-only {sentence_check['n_fail_current_only']}, "
          f"fail prior-only {sentence_check['n_fail_prior_only']}, "
          f"fail both {sentence_check['n_fail_both']} -> known {n_known}", flush=True)
    delta_table_path = out_dir / "exp-filing-delta-10k-only-v1-delta-table.json"
    ruled_table.to_json(delta_table_path, orient="records", date_format="iso", indent=1)
    print(f"wrote {delta_table_path}", flush=True)

    # --- panels + selections ------------------------------------------
    delta_panel = panel_ruled
    score_adj = fd.tilted_score_panel(score, delta_panel, tilt=TILT)
    base_sel = r2.v2_selection(score)
    exp_sel = r2.v2_selection(score_adj)
    sel_diff_days = int((base_sel != exp_sel).any(axis=1).sum())
    print(f"selection differs on {sel_diff_days}/{len(train_days)} train days", flush=True)

    # --- portfolio backtests (both arms, identical machinery) ---------
    arms = {}
    for name, sel in (("baseline", base_sel), ("experiment", exp_sel)):
        arms[name] = {}
        for cost in COSTS:
            ref_blended, ref_turn, ref_trades = r2.cohort_daily_returns(
                prices_train, sel, HORIZON, cost,
                min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
            run = rd.cohort_run_with_weights(
                prices_train, sel, HORIZON, cost,
                min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
            if not np.allclose(run["daily_returns"].reindex(ref_blended.index).fillna(0.0),
                               ref_blended.fillna(0.0), atol=1e-12):
                raise RuntimeError(f"cohort loop mismatch vs cohort_daily_returns ({name}, {cost}bps)")
            stats = r2._series_stats(ref_blended)
            arms[name][f"cost_{cost}bps"] = {
                "total_return": stats["total_return"],
                "sharpe": stats["sharpe"],
                "wf_median_sharpe": stats["wf_median_sharpe"],
                "wf_positive_folds": stats["wf_positive_folds"],
                "avg_daily_turnover": ref_turn,
                "trades": ref_trades,
                "max_drawdown": rd.max_drawdown(ref_blended),
            }
            arms[name][f"cost_{cost}bps"]["daily_returns"] = run["daily_returns"]
            arms[name][f"cost_{cost}bps"]["weights"] = run["weights"]
        print(f"{name}: net10 {arms[name]['cost_10bps']['total_return']*100:.2f}% "
              f"turnover {arms[name]['cost_10bps']['avg_daily_turnover']:.4f} "
              f"trades {arms[name]['cost_10bps']['trades']}", flush=True)

    # --- IC: 20d sector-relative --------------------------------------
    ic = {}
    daily = {}
    for label, panel in (("haiku", score), ("score_adj", score_adj),
                         ("delta", delta_panel)):
        s = rd.daily_ics(panel, fwd_train)
        daily[label] = s
        nw_se = rd.newey_west_se(s, NW_LAG)
        ic[label] = {
            "n_days": int(len(s)),
            "mean_ic": float(s.mean()) if len(s) else None,
            "ic_tstat_naive": (float(s.mean() / (s.std(ddof=1) / np.sqrt(len(s))))
                               if len(s) > 1 else None),
            "nw_se": nw_se,
            "nw_tstat": float(s.mean() / nw_se) if len(s) and nw_se and nw_se > 0 else None,
            "mean_symbols_per_day": None,
        }
        counts = []
        for day in s.index:
            f = panel.loc[day].dropna()
            r = fwd_train.loc[day].dropna()
            counts.append(len(f.index.intersection(r.index)))
        ic[label]["mean_symbols_per_day"] = float(np.mean(counts)) if counts else None
        print(f"IC {label}: n_days={len(s)} mean={ic[label]['mean_ic']} "
              f"nw_t={ic[label]['nw_tstat']}", flush=True)
    ic_change = ic["score_adj"]["mean_ic"] - ic["haiku"]["mean_ic"]
    from analyze_sprint_patterns import rank_ic_and_spread as _est_ic
    _est = _est_ic(score, fwd_train)
    assert _est["mean_ic"] is not None and abs(_est["mean_ic"] - ic["haiku"]["mean_ic"]) < 1e-3, \
        f"daily_ics disagrees with rank_ic_and_spread: {_est['mean_ic']} vs {ic['haiku']['mean_ic']}"
    print(f"verified daily_ics vs rank_ic_and_spread: {_est['mean_ic']} "
          f"(n_days={_est['n_days']})", flush=True)
    common_days = daily["score_adj"].index.intersection(daily["haiku"].index)
    diff_daily = daily["score_adj"].loc[common_days] - daily["haiku"].loc[common_days]
    diff_nw_se = rd.newey_west_se(diff_daily, NW_LAG)

    # --- sanity check (b): baseline reproduces the parent -------------
    base_net10 = arms["baseline"]["cost_10bps"]["total_return"]
    base_ok = (abs(ic["haiku"]["mean_ic"] - BASE_IC) <= BASE_TOL
               and abs(base_net10 - BASE_NET10) <= BASE_TOL)
    print(f"sanity check (b): baseline IC {ic['haiku']['mean_ic']:.4f} "
          f"(parent {BASE_IC}), net10 {base_net10*100:.2f}% "
          f"(parent {BASE_NET10*100:.2f}%)", flush=True)
    if not base_ok:
        print("STOP: baseline did NOT reproduce the parent's baseline. "
              "The machinery differs; not proceeding.", flush=True)
        return 2
    print("  baseline reproduces within tolerance — proceeding.", flush=True)

    # --- issuer-cluster bootstrap for the IC change --------------------
    events = []
    fwd_stack = fwd_train.stack()
    for (day, sym), fval in fwd_stack.items():
        h = score.at[day, sym] if sym in score.columns else np.nan
        a = score_adj.at[day, sym] if sym in score_adj.columns else np.nan
        dl = delta_panel.at[day, sym] if sym in delta_panel.columns else np.nan
        if pd.isna(h) or pd.isna(a) or pd.isna(fval):
            continue
        events.append({"day": day, "symbol": sym, "haiku": float(h),
                       "score_adj": float(a), "delta": (None if pd.isna(dl) else float(dl)),
                       "fwd_rel": float(fval)})
    events_df = pd.DataFrame(events)
    print(f"IC event set: {len(events_df)} (day, symbol) pairs, "
          f"{events_df['symbol'].nunique()} issuers, "
          f"{events_df['day'].nunique()} days", flush=True)

    rng = np.random.default_rng(20261126)
    tickers = sorted(events_df["symbol"].unique())
    by_ticker = {t: events_df[events_df["symbol"] == t] for t in tickers}
    boot_diffs = []
    for _ in range(N_BOOT):
        sampled = rng.choice(tickers, size=len(tickers), replace=True)
        parts = [by_ticker[t] for t in sampled]
        boot = pd.concat(parts, ignore_index=True)
        boot_diffs.append(_mean_daily_ic(boot, "score_adj")
                          - _mean_daily_ic(boot, "haiku"))
    boot_diffs = np.array(boot_diffs)
    ic_boot = {
        "n_draws": N_BOOT,
        "mean_diff": float(np.nanmean(boot_diffs)),
        "ci_95": [float(np.nanpercentile(boot_diffs, 2.5)),
                  float(np.nanpercentile(boot_diffs, 97.5))],
        "frac_positive": float(np.nanmean(boot_diffs > 0)),
    }
    print(f"issuer-cluster bootstrap IC change: mean {ic_boot['mean_diff']:.4f} "
          f"95% CI [{ic_boot['ci_95'][0]:.4f}, {ic_boot['ci_95'][1]:.4f}]",
          flush=True)

    # --- time-block bootstrap for the portfolio return difference -----
    r_base = arms["baseline"]["cost_10bps"]["daily_returns"]
    r_exp = arms["experiment"]["cost_10bps"]["daily_returns"]
    paired = pd.DataFrame({"base": r_base, "exp": r_exp}).dropna()
    n = len(paired)
    boot_port = []
    for _ in range(N_BOOT):
        idx = []
        while len(idx) < n:
            start = int(rng.integers(0, n - BLOCK_LEN + 1))
            idx.extend(range(start, start + BLOCK_LEN))
        idx = idx[:n]
        sample = paired.iloc[idx]
        boot_port.append(rd.total_return(sample["exp"]) - rd.total_return(sample["base"]))
    boot_port = np.array(boot_port)
    port_boot = {
        "n_draws": N_BOOT, "block_len": BLOCK_LEN,
        "mean_diff": float(np.mean(boot_port)),
        "ci_95": [float(np.percentile(boot_port, 2.5)),
                  float(np.percentile(boot_port, 97.5))],
        "frac_positive": float(np.mean(boot_port > 0)),
    }
    net10_diff = (arms["experiment"]["cost_10bps"]["total_return"]
                  - arms["baseline"]["cost_10bps"]["total_return"])
    print(f"portfolio net10 diff: {net10_diff*100:.2f}pp; block bootstrap "
          f"95% CI [{port_boot['ci_95'][0]*100:.2f}pp, {port_boot['ci_95'][1]*100:.2f}pp]",
          flush=True)

    # --- sensitivity 1: remove the largest contributor -----------------
    fwd_ret_daily = prices_train.pct_change(fill_method=None).shift(-1)
    w_exp = arms["experiment"]["cost_10bps"]["weights"]
    w_base = arms["baseline"]["cost_10bps"]["weights"]
    attr = ((w_exp - w_base) * fwd_ret_daily).sum(axis=0).fillna(0.0)
    top_issuer = str(attr.abs().idxmax())
    print(f"largest contributor: {top_issuer} "
          f"(attribution {attr[top_issuer]*100:.2f}pp)", flush=True)
    loo = {}
    for arm_name, sel in (("baseline", base_sel), ("experiment", exp_sel)):
        sel_loo = sel.copy()
        sel_loo[top_issuer] = 0.0
        loo[arm_name] = {}
        for cost in (10,):
            blended, turn, trades = r2.cohort_daily_returns(
                prices_train, sel_loo, HORIZON, cost,
                min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
            stats = r2._series_stats(blended)
            loo[arm_name][f"cost_{cost}bps"] = {
                "total_return": stats["total_return"],
                "avg_daily_turnover": turn, "trades": trades,
                "max_drawdown": rd.max_drawdown(blended),
            }
    loo_ic = {}
    for label, panel in (("haiku", score), ("score_adj", score_adj)):
        p = panel.drop(columns=[top_issuer])
        s = rd.daily_ics(p, fwd_train)
        loo_ic[label] = {"n_days": int(len(s)),
                         "mean_ic": float(s.mean()) if len(s) else None}
    loo_ic_change = loo_ic["score_adj"]["mean_ic"] - loo_ic["haiku"]["mean_ic"]
    loo_net10_diff_pp = (loo["experiment"]["cost_10bps"]["total_return"]
                         - loo["baseline"]["cost_10bps"]["total_return"]) * 100

    # --- sensitivity 2: delay experiment entry one extra session -------
    exp_sel_delayed = exp_sel.shift(1).fillna(0.0)
    delayed = {}
    for cost in COSTS:
        blended, turn, trades = r2.cohort_daily_returns(
            prices_train, exp_sel_delayed, HORIZON, cost,
            min_hold_days=MIN_HOLD_DAYS, max_positions=MAX_POSITIONS)
        stats = r2._series_stats(blended)
        delayed[f"cost_{cost}bps"] = {
            "total_return": stats["total_return"], "sharpe": stats["sharpe"],
            "avg_daily_turnover": turn, "trades": trades,
            "max_drawdown": rd.max_drawdown(blended),
        }
    delay_net10_diff_pp = (delayed["cost_10bps"]["total_return"]
                           - arms["baseline"]["cost_10bps"]["total_return"]) * 100
    print(f"delayed entry net10: {delayed['cost_10bps']['total_return']*100:.2f}% "
          f"(vs experiment {arms['experiment']['cost_10bps']['total_return']*100:.2f}%; "
          f"diff vs baseline {delay_net10_diff_pp:.2f}pp)", flush=True)

    # --- coverage ------------------------------------------------------
    delta_known_days = int((delta_panel.notna().any(axis=1)).sum())
    sel_known_days = int(((base_sel > 0) & delta_panel.notna()).any(axis=1).sum())
    n_sent = ruled_table.loc[ruled_table["delta"].notna(), "n_sentences"]
    n_prior = ruled_table.loc[ruled_table["delta"].notna(), "n_prior_sentences"]
    coverage = {
        "input_dates": f"{train_days[0].date()}..{train_days[-1].date()}",
        "n_in_scope_filings": int(len(ruled_table)),
        "n_in_scope_10k_filings": int(len(ruled_table)),
        "n_known_delta": int(n_known),
        "n_unknown": int((~ruled_table["delta"].notna()).sum()),
        "unknown_by_reason": ruled_table.loc[ruled_table["delta"].isna(), "exclusion_reason"].value_counts().to_dict(),
        "distinct_issuers_known_delta": int(ruled_table.loc[ruled_table["delta"].notna(), "ticker"].nunique()),
        "distinct_event_dates_known_delta": int(ruled_table.loc[ruled_table["delta"].notna(), "filing_date"].nunique()),
        "distinct_issuers_in_scope": int(ruled_table["ticker"].nunique()),
        "n_ic_events": int(len(events_df)),
        "n_ic_issuers": int(events_df["symbol"].nunique()),
        "n_ic_days": int(events_df["day"].nunique()),
        "n_ic_excluded_boundary": None,
        "n_ic_excluded_no_sector": None,
        "train_days_with_known_delta": delta_known_days,
        "train_days_with_known_delta_in_selection": sel_known_days,
        "n_sentences_median": float(n_sent.median()) if len(n_sent) else None,
        "n_sentences_mean": float(n_sent.mean()) if len(n_sent) else None,
        "n_prior_sentences_median": float(n_prior.median()) if len(n_prior) else None,
        "n_prior_sentences_mean": float(n_prior.mean()) if len(n_prior) else None,
        "frac_known_delta_lt_10_sentences": 0.0,
        "selection_differs_days": sel_diff_days,
    }
    boundary_cutoff_pos = last_train_pos - IC_HORIZON
    n_boundary = 0
    n_no_sector = 0
    for _, row in ruled_table.loc[ruled_table["delta"].notna()].iterrows():
        if pd.isna(row["filing_date"]):
            continue
        pos = int(days.get_indexer([pd.Timestamp(row["filing_date"])], method="bfill")[0])
        if pos + IC_HORIZON + 1 > last_train_pos:
            n_boundary += 1
        elif sector_benchmark_for(row["ticker"]) is None:
            n_no_sector += 1
    coverage["n_ic_excluded_boundary"] = int(n_boundary)
    coverage["n_ic_excluded_no_sector"] = int(n_no_sector)

    # --- passage pairs: top-5 highest-delta filings --------------------
    known_rows = ruled_table.loc[ruled_table["delta"].notna()]
    top5 = (known_rows.sort_values(["delta", "filing_date"], ascending=[False, True]).head(5))
    passages = []
    for _, row in top5.iterrows():
        passages.append({
            "ticker": row["ticker"], "filing_date": str(row["filing_date"].date()),
            "form": row["form"], "accession": row["accession"],
            "prior_accession": row["prior_accession"],
            "delta": float(row["delta"]), "n_sentences": int(row["n_sentences"]),
            "n_prior_sentences": (int(row["n_prior_sentences"])
                                  if pd.notna(row["n_prior_sentences"]) else None),
            "n_new": int(row["n_new"]),
            "strongest_passage": row["strongest_passage"],
            "strongest_jaccard": float(row["strongest_jaccard"]),
            "closest_prior_match": row["closest_prior_match"],
            "closest_match_jaccard": float(row["closest_match_jaccard"]),
        })

    # --- decision ------------------------------------------------------
    decision = apply_decision_rule(
        ic_change=float(ic_change), ic_ci_95=ic_boot["ci_95"],
        net10_diff_pp=float(net10_diff * 100),
        loo_ic_change=float(loo_ic_change),
        loo_net10_diff_pp=float(loo_net10_diff_pp),
        delay_net10_diff_pp=float(delay_net10_diff_pp),
        n_known=n_known)
    print(f"DECISION: {decision['verdict']} — {decision['reasons']}", flush=True)

    # --- assemble results ----------------------------------------------
    def arm_table(arm):
        return {k: {kk: vv for kk, vv in v.items()
                    if kk not in ("daily_returns", "weights")}
                for k, v in arm.items()}

    results = {
        "experiment_id": "exp-filing-delta-10k-only-v1",
        "registered_design": "experiments/exp-filing-delta-10k-only-v1-design.md",
        "parent_experiment": "exp-filing-delta-v1 (verdict DROP, Nov 26, 2026; left in place)",
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "spend_usd": 0.0,
        "window": {"train_start": str(train_days[0].date()),
                   "train_end": str(train_days[-1].date()),
                   "n_train_days": int(len(train_days))},
        "frozen": {"tilt": TILT, "new_jaccard_threshold": fd.NEW_JACCARD_THRESHOLD,
                   "ic_horizon": IC_HORIZON, "cohort_horizon": HORIZON,
                   "min_hold_days": MIN_HOLD_DAYS, "max_positions": MAX_POSITIONS,
                   "costs_bps": list(COSTS), "min_sentences_both_sides": MIN_SENTENCES,
                   "form_restriction": "10-K only, YoY vs most recent prior 10-K"},
        "coverage": coverage,
        "sentence_check": sentence_check,
        "diagnostic_reproduction": {
            "note": "Cross-check only, NOT the result. The parent's post-hoc "
                    "diagnostic (10-K-only delta IC -0.0219, NW t -1.59, "
                    "269 known filings, 611 days) recomputed from the same "
                    "machinery on the PRE-RULE panel.",
            **diag_record,
            "reproduced_within_tolerance": bool(diag_ok),
            "second_cut_both_sides_ge_10": {
                "reported": {"mean_ic": 0.0351, "nw_tstat": 1.78, "n_days": 497},
                **diag_both_record,
                "note": "The parent's second diagnostic did not record "
                        "whether its construction was 10-K-only or all "
                        "forms; both constructions are reported here.",
            },
        },
        "ic": {**ic, "change_score_adj_minus_haiku": float(ic_change),
               "diff_daily_nw_se": float(diff_nw_se),
               "diff_daily_nw_tstat": float(diff_daily.mean() / diff_nw_se)
               if diff_nw_se and diff_nw_se > 0 else None,
               "issuer_cluster_bootstrap": ic_boot},
        "portfolio": {"baseline": arm_table(arms["baseline"]),
                      "experiment": arm_table(arms["experiment"]),
                      "net_return_diff_pp": {f"cost_{c}bps":
                          (arms["experiment"][f"cost_{c}bps"]["total_return"]
                           - arms["baseline"][f"cost_{c}bps"]["total_return"]) * 100
                          for c in COSTS},
                      "time_block_bootstrap_10bps": port_boot},
        "sensitivity_leave_one_out": {
            "removed_issuer": top_issuer,
            "attribution_pp": float(attr[top_issuer] * 100),
            "baseline_net10": loo["baseline"]["cost_10bps"]["total_return"],
            "experiment_net10": loo["experiment"]["cost_10bps"]["total_return"],
            "net10_diff_pp": float(loo_net10_diff_pp),
            "ic_haiku": loo_ic["haiku"], "ic_score_adj": loo_ic["score_adj"],
            "ic_change": float(loo_ic_change),
        },
        "sensitivity_delay_entry_1d": {
            f"cost_{c}bps": delayed[f"cost_{c}bps"] for c in COSTS},
        "sensitivity_delay_entry_1d_net10_diff_vs_baseline_pp": float(delay_net10_diff_pp),
        "passages_top5_delta": passages,
        "decision": decision,
        "multiple_comparison_note": "This is a second look at train data "
            "whose post-hoc diagnostic already pointed this way (10-K-only "
            "delta IC -0.0219). A train-only pass carries a "
            "multiple-comparison discount: it is candidacy for a prospective "
            "test, not proof. The frozen hypothesis and the minimum-sentence "
            "rule were fixed BEFORE this run, which is what makes the test "
            "meaningful at all.",
        "runtime_seconds": round(time.time() - t0, 1),
    }
    json_path = out_dir / "exp-filing-delta-10k-only-v1.json"
    json_path.write_text(json.dumps(results, indent=1, default=str))
    print(f"wrote {json_path} ({time.time() - t0:.0f}s)", flush=True)

    events_path = out_dir / "exp-filing-delta-10k-only-v1-events.json"
    events_df.to_json(events_path, orient="records", date_format="iso", indent=1)
    print(f"wrote {events_path} ({len(events_df)} events)", flush=True)
    write_markdown(results, out_dir / "exp-filing-delta-10k-only-v1.md")
    print(f"wrote {out_dir / 'exp-filing-delta-10k-only-v1.md'}", flush=True)
    return 0


def write_markdown(res: dict, path: Path) -> None:
    ic = res["ic"]
    port = res["portfolio"]
    cov = res["coverage"]
    sc = res["sentence_check"]
    loo = res["sensitivity_leave_one_out"]
    delay = res["sensitivity_delay_entry_1d"]
    lines = []
    lines.append("# exp-filing-delta-10k-only-v1 — results (TRAIN ONLY)")
    lines.append("")
    lines.append(f"Run at {res['run_at_utc']} UTC; $0 new spend; "
                 f"runtime {res['runtime_seconds']}s. Window "
                 f"{res['window']['train_start']}..{res['window']['train_end']} "
                 f"({res['window']['n_train_days']} train days). Frozen tilt "
                 f"{res['frozen']['tilt']}, new-Jaccard threshold "
                 f"{res['frozen']['new_jaccard_threshold']}, IC horizon "
                 f"{res['frozen']['ic_horizon']}d, cohort H="
                 f"{res['frozen']['cohort_horizon']}, min hold "
                 f"{res['frozen']['min_hold_days']}d, max positions "
                 f"{res['frozen']['max_positions']}, min sentences both sides "
                 f"{res['frozen']['min_sentences_both_sides']}, 10-K only YoY.")
    lines.append("")
    lines.append(f"## Decision: {res['decision']['verdict']}")
    lines.append("")
    for r in res["decision"]["reasons"]:
        lines.append(f"- {r}")
    lines.append("")
    lines.append("Parent exp-filing-delta-v1's DROP stands; nothing here "
                 "changes it. " + res["multiple_comparison_note"])
    lines.append("")
    lines.append("## Coverage")
    lines.append("")
    lines.append(f"- In-scope 10-K filings: {cov['n_in_scope_10k_filings']}; known delta "
                 f"(after sentence rule): {cov['n_known_delta']}; unknown: "
                 f"{cov['n_unknown']} ({cov['unknown_by_reason']}).")
    lines.append(f"- Known-delta issuers: {cov['distinct_issuers_known_delta']} "
                 f"(in scope: {cov['distinct_issuers_in_scope']}); "
                 f"event dates: {cov['distinct_event_dates_known_delta']}.")
    lines.append(f"- IC events: {cov['n_ic_events']} pairs, "
                 f"{cov['n_ic_issuers']} issuers, {cov['n_ic_days']} days; "
                 f"excluded by boundary rule: {cov['n_ic_excluded_boundary']}; "
                 f"excluded (no sector mapping): {cov['n_ic_excluded_no_sector']}.")
    lines.append(f"- Train days with a known delta: "
                 f"{cov['train_days_with_known_delta']}/{res['window']['n_train_days']}; "
                 f"with a known delta in the selection: "
                 f"{cov['train_days_with_known_delta_in_selection']}.")
    lines.append(f"- Risk sentences per known-delta filing: median "
                 f"{cov['n_sentences_median']:.0f}, mean {cov['n_sentences_mean']:.1f} "
                 f"(current); median {cov['n_prior_sentences_median']:.0f}, mean "
                 f"{cov['n_prior_sentences_mean']:.1f} (prior).")
    lines.append(f"- Selection differs between arms on "
                 f"{cov['selection_differs_days']} train days.")
    lines.append("")
    lines.append("## Minimum-sentence check (>= 10 eligible sentences, both sides)")
    lines.append("")
    lines.append(f"- Known before the rule: {sc['n_known_before_rule']}; pass both sides: "
                 f"{sc['n_pass_both_sides']}; fail current-only: "
                 f"{sc['n_fail_current_only']}; fail prior-only: "
                 f"{sc['n_fail_prior_only']}; fail both: {sc['n_fail_both']}; "
                 f"known after the rule: {sc['n_known_after_rule']}.")
    lines.append("- Failures become `unknown` (tilt 0, excluded from the "
                 "known counts) with a reason naming the failing side; "
                 "rows already unknown keep their original reason.")
    lines.append(f"- Current-side sentences over all in-scope 10-K filings: median "
                 f"{sc['current_n_sentences_median']:.0f}, mean "
                 f"{sc['current_n_sentences_mean']:.1f}, <10: {sc['current_n_lt_10']}; "
                 f"prior-side: median {sc['prior_n_sentences_median']:.0f}, mean "
                 f"{sc['prior_n_sentences_mean']:.1f}, <10: {sc['prior_n_lt_10']}, "
                 f"missing: {sc['prior_n_missing']}.")
    lines.append("")
    lines.append("## Diagnostic reproduction (cross-check, NOT the result)")
    lines.append("")
    dr = res["diagnostic_reproduction"]
    lines.append(f"- Parent's 10-K-only diagnostic, pre-rule panel: reported mean IC "
                 f"{dr['reported']['mean_ic']}, NW t {dr['reported']['nw_tstat']}, "
                 f"n_days {dr['reported']['n_days']}, n_known "
                 f"{dr['reported']['n_known_filings']}; reproduced mean IC "
                 f"{dr['reproduced']['mean_ic']:.4f}, NW t "
                 f"{dr['reproduced']['nw_tstat']:.2f}, n_days "
                 f"{dr['reproduced']['n_days']}, n_known "
                 f"{dr['reproduced']['n_known_filings']} — within tolerance: "
                 f"{dr['reproduced_within_tolerance']}.")
    sc2 = dr["second_cut_both_sides_ge_10"]
    lines.append(f"- Second cut (>= 10 sentences both sides), reported +0.0351, "
                 f"t +1.78, n=497 days; 10-K-only construction: mean IC "
                 f"{sc2['ten_k_only_both_sides']['mean_ic']:.4f}, t "
                 f"{sc2['ten_k_only_both_sides']['nw_tstat']:.2f}, n_days "
                 f"{sc2['ten_k_only_both_sides']['n_days']}; all-forms construction: "
                 f"{sc2['all_forms_both_sides']}.")
    lines.append("")
    lines.append("## Rank correlation (primary): 20d sector-relative IC")
    lines.append("")
    lines.append("| series | n days | mean IC | NW t (lag 19) | mean symbols/day |")
    lines.append("|---|---|---|---|---|")
    for label in ("haiku", "score_adj", "delta"):
        r = ic[label]
        lines.append(f"| {label} | {r['n_days']} | {r['mean_ic']:.4f} | "
                     f"{r['nw_tstat'] if r['nw_tstat'] is not None else 'n/a'} | "
                     f"{r['mean_symbols_per_day']:.1f} |")
    lines.append("")
    lines.append(f"IC change (score_adj − Haiku): {ic['change_score_adj_minus_haiku']:.4f} "
                 f"(paired daily NW SE {ic['diff_daily_nw_se']:.4f}, "
                 f"t {ic['diff_daily_nw_tstat']}).")
    boot = ic["issuer_cluster_bootstrap"]
    lines.append(f"Issuer-cluster bootstrap (500 draws): mean change "
                 f"{boot['mean_diff']:.4f}, 95% CI [{boot['ci_95'][0]:.4f}, "
                 f"{boot['ci_95'][1]:.4f}], fraction positive "
                 f"{boot['frac_positive']:.2f}.")
    lines.append("")
    lines.append("## Portfolio: baseline (v2 Haiku) vs experiment (Haiku + 10-K delta tilt)")
    lines.append("")
    lines.append("| cost | arm | net return | Sharpe | max DD | turnover/day | trades |")
    lines.append("|---|---|---|---|---|---|---|")
    for cost in (0, 10, 20):
        for arm in ("baseline", "experiment"):
            s = port[arm][f"cost_{cost}bps"]
            lines.append(f"| {cost}bps | {arm} | {s['total_return']*100:.2f}% | "
                         f"{s['sharpe'] if s['sharpe'] is not None else 'n/a'} | "
                         f"{s['max_drawdown']*100:.2f}% | {s['avg_daily_turnover']:.4f} | "
                         f"{s['trades']} |")
    lines.append("")
    d10 = port["net_return_diff_pp"]["cost_10bps"]
    pb = port["time_block_bootstrap_10bps"]
    lines.append(f"Net-return difference at 10bps: {d10:.2f}pp. Time-block "
                 f"bootstrap (20-session blocks, 500 draws): mean "
                 f"{pb['mean_diff']*100:.2f}pp, 95% CI "
                 f"[{pb['ci_95'][0]*100:.2f}pp, {pb['ci_95'][1]*100:.2f}pp], "
                 f"fraction positive {pb['frac_positive']:.2f}.")
    lines.append("")
    lines.append("## Sensitivities")
    lines.append("")
    lines.append(f"1. Remove the largest contributor ({loo['removed_issuer']}, "
                 f"attribution {loo['attribution_pp']:.2f}pp): net10 "
                 f"baseline {loo['baseline_net10']*100:.2f}% vs experiment "
                 f"{loo['experiment_net10']*100:.2f}% (diff "
                 f"{loo['net10_diff_pp']:.2f}pp); IC change "
                 f"{loo['ic_change']:.4f} (Haiku {loo['ic_haiku']['mean_ic']:.4f} "
                 f"vs score_adj {loo['ic_score_adj']['mean_ic']:.4f}).")
    lines.append(f"2. Delay experiment entry one extra session: net10 "
                 f"{delay['cost_10bps']['total_return']*100:.2f}% (vs experiment "
                 f"{port['experiment']['cost_10bps']['total_return']*100:.2f}%), "
                 f"diff vs baseline "
                 f"{res['sensitivity_delay_entry_1d_net10_diff_vs_baseline_pp']:.2f}pp, "
                 f"max DD {delay['cost_10bps']['max_drawdown']*100:.2f}%, "
                 f"turnover {delay['cost_10bps']['avg_daily_turnover']:.4f}, "
                 f"trades {delay['cost_10bps']['trades']}.")
    lines.append("")
    lines.append("## Passage pairs (top-5 highest-delta 10-K filings)")
    lines.append("")
    lines.append("Judge whether the feature detects meaningful change or "
                 "formatting noise.")
    lines.append("")
    for p in res["passages_top5_delta"]:
        lines.append(f"### {p['ticker']} {p['form']} {p['filing_date']} "
                     f"(delta {p['delta']:.2f}, {p['n_new']}/{p['n_sentences']} sentences, "
                     f"prior {p['n_prior_sentences']} sentences)")
        lines.append("")
        lines.append(f"Accession {p['accession']} (prior {p['prior_accession']}).")
        lines.append("")
        lines.append(f"**Strongest changed passage** (Jaccard "
                     f"{p['strongest_jaccard']:.2f}):")
        lines.append("")
        lines.append(f"> {p['strongest_passage']}")
        lines.append("")
        lines.append(f"**Closest prior match** (Jaccard "
                     f"{p['closest_match_jaccard']:.2f}):")
        lines.append("")
        lines.append(f"> {p['closest_prior_match']}")
        lines.append("")
    path.write_text("\n".join(lines))


if __name__ == "__main__":
    raise SystemExit(main())
