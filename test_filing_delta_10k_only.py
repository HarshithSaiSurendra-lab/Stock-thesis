"""Tests for exp-filing-delta-10k-only-v1 runner helpers.

Covers only the NEW logic (minimum-sentence rule, decision rule);
the feature, cohort, and IC machinery is the parent's, already
tested in test_filing_delta.py. No data, no LLM, no network.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))

from run_filing_delta_10k_only import apply_decision_rule, apply_sentence_rule


def _row(delta, n_sent, n_prior, reason=None):
    return {"ticker": "AAA", "filing_date": pd.Timestamp("2024-02-01"),
            "form": "10-K", "accession": "a1", "prior_accession": "a0",
            "prior_filing_date": pd.Timestamp("2023-02-01"),
            "delta": delta, "n_sentences": n_sent, "n_new": 1,
            "n_prior_sentences": n_prior,
            "strongest_passage": "", "strongest_jaccard": 0.0,
            "closest_prior_match": "", "closest_match_jaccard": 0.0,
            "exclusion_reason": reason}


def test_sentence_rule_pass_both_sides():
    t = pd.DataFrame([_row(0.3, 50, 60), _row(0.1, 10, 10)])
    ruled, s = apply_sentence_rule(t)
    assert ruled["delta"].notna().all()
    assert s["n_pass_both_sides"] == 2
    assert s["n_known_after_rule"] == 2


def test_sentence_rule_fail_current_only():
    t = pd.DataFrame([_row(0.3, 9, 60), _row(0.3, 50, 60)])
    ruled, s = apply_sentence_rule(t)
    assert pd.isna(ruled.loc[0, "delta"])
    assert ruled.loc[0, "exclusion_reason"] == "below_min_sentences_current"
    assert ruled.loc[1, "delta"] == 0.3
    assert s["n_fail_current_only"] == 1


def test_sentence_rule_fail_prior_only():
    t = pd.DataFrame([_row(0.3, 50, 5)])
    ruled, s = apply_sentence_rule(t)
    assert pd.isna(ruled.loc[0, "delta"])
    assert ruled.loc[0, "exclusion_reason"] == "below_min_sentences_prior"
    assert s["n_fail_prior_only"] == 1


def test_sentence_rule_fail_both():
    t = pd.DataFrame([_row(0.3, 3, 2)])
    ruled, s = apply_sentence_rule(t)
    assert ruled.loc[0, "exclusion_reason"] == "below_min_sentences_both"
    assert s["n_fail_both"] == 1


def test_sentence_rule_keeps_original_unknown_reason():
    t = pd.DataFrame([_row(None, 0, np.nan, reason="current_risk_missing")])
    ruled, s = apply_sentence_rule(t)
    assert ruled.loc[0, "exclusion_reason"] == "current_risk_missing"
    assert s["n_known_before_rule"] == 0


def _dec(**kw):
    base = {"ic_change": 0.01, "ic_ci_95": [0.001, 0.02],
            "net10_diff_pp": 2.0, "loo_ic_change": 0.008,
            "loo_net10_diff_pp": 1.5, "delay_net10_diff_pp": 1.0,
            "n_known": 250}
    base.update(kw)
    return apply_decision_rule(**base)


def test_decision_register():
    assert _dec()["verdict"] == "REGISTER_FOR_PROSPECTIVE_TEST"


def test_decision_drop_ic_change_nonpositive():
    assert _dec(ic_change=0.0)["verdict"] == "DROP"
    assert _dec(ic_change=-0.005)["verdict"] == "DROP"


def test_decision_drop_net_diff_nonpositive():
    assert _dec(net10_diff_pp=0.0)["verdict"] == "DROP"
    assert _dec(net10_diff_pp=-1.0)["verdict"] == "DROP"


def test_decision_inconclusive_ci_includes_zero():
    assert _dec(ic_ci_95=[-0.005, 0.02])["verdict"] == "INCONCLUSIVE"


def test_decision_inconclusive_sensitivity_flips():
    assert _dec(loo_ic_change=-0.001)["verdict"] == "INCONCLUSIVE"
    assert _dec(loo_net10_diff_pp=-0.5)["verdict"] == "INCONCLUSIVE"
    assert _dec(delay_net10_diff_pp=-0.5)["verdict"] == "INCONCLUSIVE"


def test_decision_inconclusive_thin_coverage_not_drop():
    # Coverage floor: < 10 known filings is not evidence against the
    # signal, even when the point estimates are negative.
    d = _dec(n_known=5, ic_change=-0.01, net10_diff_pp=-2.0)
    assert d["verdict"] == "INCONCLUSIVE"
