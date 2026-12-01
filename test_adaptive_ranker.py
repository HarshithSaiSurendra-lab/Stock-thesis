"""Tests for exp-adaptive-ranker-v1 (Phase 1).

The TIMING TEST is the load-bearing test for this experiment. It must
pass before any comparison result is trusted: changing FUTURE prices
must leave earlier features, eligibility, model fits, and rankings
unchanged. A failure here means lookahead leakage in the dataset
builder, and the comparison is void.

Also covered: restart reproducibility (no double-counted labels),
Ridge consistency with r2_panels, the per-row label-end rule, and the
update-date schedule.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent))

import adaptive_ranker as ar
from r2_panels import ridge_fit_predict

CUTOFF = pd.Timestamp("2025-06-30")  # end of the initial training window


@pytest.fixture(scope="module")
def raw():
    return ar.load_raw()


@pytest.fixture(scope="module")
def panels(raw):
    return ar.build_panels(raw["bars"], raw["cfg"], raw["filings"], raw["scores"])


@pytest.fixture(scope="module")
def rows(panels):
    return ar.build_learning_dataset(panels)


def _perturb_panels(raw, cutoff=CUTOFF, seed=123):
    """Rebuild every price-derived panel from bars whose post-cutoff
    log-returns carry added noise. Filing-derived panels (Haiku, C6,
    Item 1A similarity) do not depend on prices and are unchanged."""
    bars_p = ar.perturb_bars_after(raw["bars"], cutoff, seed=seed)
    return ar.build_panels(bars_p, raw["cfg"], raw["filings"], raw["scores"])


def test_future_price_change_leaves_earlier_features_eligibility_fits_rankings_unchanged(raw, panels, rows):
    """TIMING TEST. Perturb all prices after CUTOFF and rebuild. For
    every decision date <= CUTOFF the features, eligibility, baseline
    score, and (where the label is fully known by CUTOFF) the label
    must be byte-identical; a Ridge fit on rows available by CUTOFF
    must be identical; predictions for dates <= CUTOFF must be
    identical. Sanity: at least one feature AFTER the cutoff DOES
    change, so the test has power."""
    panels_p = _perturb_panels(raw)
    rows_p = ar.build_learning_dataset(panels_p)

    pre = rows[rows["decision_date"] <= CUTOFF].copy()
    pre_p = rows_p[rows_p["decision_date"] <= CUTOFF].copy()
    assert len(pre) == len(pre_p) and len(pre) > 0
    key = ["decision_date", "symbol"]
    pre = pre.sort_values(key).reset_index(drop=True)
    pre_p = pre_p.sort_values(key).reset_index(drop=True)
    assert (pre["decision_date"] == pre_p["decision_date"]).all()
    assert (pre["symbol"] == pre_p["symbol"]).all()

    # Features, eligibility, baseline score: identical for dates <= cutoff.
    # Tolerance 1e-12 / 1e-9: far below any real leak (the perturbation
    # moves post-cutoff returns by ~2% a day), far above float noise.
    for col in ar.FEATURE_NAMES + ["baseline_score"]:
        assert np.allclose(pre[col].to_numpy(dtype=float),
                           pre_p[col].to_numpy(dtype=float),
                           rtol=1e-9, atol=1e-12), f"feature {col} changed for a pre-cutoff date"
    assert (pre["eligible"] == pre_p["eligible"]).all()
    assert (pre["regime_allowed"] == pre_p["regime_allowed"]).all()
    assert (pre["pick_reason"] == pre_p["pick_reason"]).all()

    # Labels: identical where the label is fully known by the cutoff.
    known = pre[pre["label_end"] <= CUTOFF]
    known_p = pre_p[pre_p["label_end"] <= CUTOFF]
    assert len(known) == len(known_p) and len(known) > 0
    assert np.allclose(known["label"].to_numpy(dtype=float),
                       known_p["label"].to_numpy(dtype=float),
                       rtol=1e-9, atol=1e-12), "label changed for a row whose outcome predates the cutoff"

    # Model fit on rows available by the cutoff: identical.
    train = ar.build_training_set(rows, CUTOFF)
    train_p = ar.build_training_set(rows_p, CUTOFF)
    assert len(train) == len(train_p) and len(train) > 0
    params = ar.ridge_fit(train[ar.FEATURE_NAMES].to_numpy(dtype=float),
                          train["label"].to_numpy(dtype=float), lam=ar.LAM)
    params_p = ar.ridge_fit(train_p[ar.FEATURE_NAMES].to_numpy(dtype=float),
                            train_p["label"].to_numpy(dtype=float), lam=ar.LAM)
    for k in ("mu", "sd", "ym", "beta"):
        assert np.allclose(params[k], params_p[k], rtol=1e-8, atol=1e-10), f"fit {k} changed"

    # Rankings (predictions) for dates <= cutoff: identical.
    dates_pre = sorted(pre["decision_date"].unique())
    pred = ar.predict_panel(params, panels["feature_panels"], dates_pre)
    pred_p = ar.predict_panel(params_p, panels_p["feature_panels"], dates_pre)
    assert np.allclose(pred.to_numpy(dtype=float), pred_p.to_numpy(dtype=float),
                       rtol=1e-9, atol=1e-12, equal_nan=True), "predictions changed for pre-cutoff dates"

    # Sanity: the perturbation DID change something after the cutoff.
    post = rows[rows["decision_date"] > CUTOFF]
    post_p = rows_p[rows_p["decision_date"] > CUTOFF]
    changed = False
    for col in ("z_rvol_20", "z_ret_63", "z_mom_126_21", "baseline_score"):
        if not np.allclose(post[col].to_numpy(dtype=float),
                           post_p[col].to_numpy(dtype=float), rtol=0, atol=0):
            changed = True
    assert changed, "perturbation changed nothing after the cutoff — test has no power"


def test_training_set_restart_is_idempotent_no_double_count(rows):
    """Restart reproducibility: rebuilding the training set from the
    same inputs gives the same rows, and merging two builds cannot
    double-count a label. The training set is keyed by
    (decision_date, symbol) and deduplicated."""
    upd = pd.Timestamp("2025-08-01")
    t1 = ar.build_training_set(rows, upd)
    t2 = ar.build_training_set(rows, upd)  # simulated restart
    assert len(t1) == len(t2) and len(t1) > 0
    assert t1.reset_index(drop=True).equals(t2.reset_index(drop=True))
    # No duplicate (decision_date, symbol) keys in one build.
    assert not t1.duplicated(subset=["decision_date", "symbol"]).any()
    # Merging two builds and deduplicating yields the same set.
    merged = pd.concat([t1, t2]).drop_duplicates(subset=["decision_date", "symbol"])
    assert len(merged) == len(t1)
    # Every row's label is fully known by the update date.
    assert (t1["label_end"] <= upd).all()
    assert t1["label"].notna().all()


def test_label_end_rule_excludes_unmatured_rows(rows):
    """A row whose 20-session outcome ends AFTER the update date is
    not available for training at that date; a row whose outcome ends
    ON or BEFORE it is. Enforced per row on the actual label-end date."""
    upd = pd.Timestamp("2025-08-01")
    train = ar.build_training_set(rows, upd)
    # The latest decision date in the training set must satisfy
    # decision + 21 sessions <= update date.
    latest_decision = train["decision_date"].max()
    assert train.loc[train["decision_date"] == latest_decision, "label_end"].max() <= upd
    # A row with label_end one session after the update is excluded.
    late = rows[rows["label_end"] > upd]
    assert len(late) > 0
    assert not set(map(tuple, late[["decision_date", "symbol"]].values)) & set(
        map(tuple, train[["decision_date", "symbol"]].values))


def test_ridge_matches_r2_panels(rows):
    """My ridge_fit / ridge_predict reproduce r2_panels.ridge_fit_predict
    on the same training rows (same math, split into fit + predict so
    the timing test can compare fits)."""
    train = ar.build_training_set(rows, CUTOFF)
    X = train[ar.FEATURE_NAMES].to_numpy(dtype=float)
    y = train["label"].to_numpy(dtype=float)
    params = ar.ridge_fit(X, y, lam=ar.LAM)
    mine = ar.ridge_predict(params, X)
    ref = ridge_fit_predict(X, y, X, lam=ar.LAM)
    assert np.allclose(mine, ref, rtol=1e-10, atol=1e-12)


def test_update_dates_every_20_sessions(panels):
    """Update dates are every 20th trading session starting at the
    first evaluation date; the first update IS the first evaluation
    date (the frozen model B is fit on rows available by then)."""
    idx = panels["index"]
    ups = ar.update_dates(idx, pd.Timestamp("2025-08-01"),
                          pd.Timestamp("2026-08-17"), step=20)
    assert ups[0] == pd.Timestamp("2025-08-01")
    assert ups[-1] <= pd.Timestamp("2026-08-17")
    pos = {d: i for i, d in enumerate(idx)}
    gaps = [pos[ups[i + 1]] - pos[ups[i]] for i in range(len(ups) - 1)]
    assert all(g == 20 for g in gaps), f"update gaps not all 20: {gaps}"
    assert len(ups) == 14  # 13 full cycles + the final update at the last block


def test_dataset_marks_all_phase1_decisions_reconstructed(rows):
    """Recorded decisions exist only from Nov 17, 2026; every Phase 1
    decision date is before that, so every row is a RECONSTRUCTED
    replay, never a recorded log. The source column must say so."""
    assert (rows["decision_date"] <= pd.Timestamp("2026-08-17")).all()
    assert set(rows["source"].unique()) == {"reconstructed_replay"}
    # Every row carries a pick/skip reason from the replayed v2 logic.
    assert rows["pick_reason"].notna().all()
    assert set(rows["pick_reason"].unique()) <= {
        "selected_top5", "selected_top5_zero_signal", "skipped_not_top5",
        "skipped_zero_score", "skipped_not_strong_up",
        "skipped_trend_quality_below_4", "skipped_regime_blocked",
        "skipped_no_features"}
