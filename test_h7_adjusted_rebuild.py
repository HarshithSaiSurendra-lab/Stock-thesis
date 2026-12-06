"""Tests for the H7 adjusted-feature rebuild (experiments/h7-adjusted-rebuild-v1).

Verification (c): a split alone cannot create an RSI or momentum signal
on ADJUSTED prices — and the same split DOES create a fake signal on RAW
prices (proving the test has power). The fake raw signal is exactly H7's
oversold trigger (RSI < 30).

Verification (d): H7's five C1c features do not use volume (they are
invariant to a volume step), while the anchor's composite DOES depend on
volume (a volume step changes it) — so the anchor's volume feed matters
and the adjusted volume's unexplained scale is a real incompatibility.

These are small-fixture tests, not full backtests. They use the actual
indicator functions (indicators.rsi, indicators.momentum,
indicators.build_feature_frame) and the actual composite functions
(trade_signal.composite_score / composite_signal).
"""
import numpy as np
import pandas as pd
import pytest

from indicators import build_feature_frame, momentum, rsi
from trade_signal import composite_score, composite_signal


def _split_series(n: int = 300, split_day: int = 150):
    """A 2:1 split on `split_day`, flat $100 before, $50 after (raw);
    adjusted is flat $50 throughout (the split is invisible).

    Returns (raw_close, adj_close, dates). Flat prices, so on adjusted
    prices there is no gain and no loss anywhere.
    """
    dates = pd.bdate_range("2024-01-02", periods=n)
    raw = pd.Series(100.0, index=dates)
    raw.iloc[split_day:] = 50.0
    adj = pd.Series(50.0, index=dates)
    return raw, adj, dates


def test_split_creates_no_rsi_or_momentum_signal_on_adjusted_prices():
    """(c) On ADJUSTED prices a split is invisible: RSI stays 50 (no
    gains, no losses) and momentum stays 0 (no price change). No signal.
    """
    _, adj, _ = _split_series()
    r = rsi(adj, 14)
    m = momentum(adj, 126, 21)
    # After the warmup (14 days for RSI, 126 for momentum) the values
    # are exactly the flat-series values.
    r_warm = r.iloc[14:]
    m_warm = m.iloc[126:]
    assert (r_warm == 50.0).all(), f"adjusted RSI not 50: {r_warm.unique()[:5]}"
    assert (m_warm == 0.0).all(), f"adjusted momentum not 0: {m_warm.unique()[:5]}"


def test_split_creates_fake_rsi_and_momentum_signal_on_raw_prices():
    """(c) The SAME split on RAW prices DOES create a fake signal (the
    test has power). RSI crashes below 30 — exactly H7's oversold
    trigger (H7_RSI_MAX = 30) — and momentum falls to about -0.5.
    """
    raw, _, dates = _split_series()
    r = rsi(raw, 14)
    m = momentum(raw, 126, 21)
    split_day = 150
    # RSI: the -50 loss on the split day drives avg_loss up; RSI falls
    # below 30 within a few days and stays there while the loss is in
    # the 14-day Wilder window.
    post = r.iloc[split_day:split_day + 14]
    assert post.min() < 30.0, f"raw RSI never fell below 30: min {post.min():.1f}"
    assert post.iloc[0] < 50.0, "raw RSI did not drop on the split day"
    # Momentum: close[d-21]/close[d-126] - 1. Once the 21-day lag is
    # post-split and the 126-day lag is pre-split, the ratio is 50/100.
    # That window is days [split+21, split+126) = [171, 276).
    mom_window = m.iloc[split_day + 21:split_day + 126]
    assert mom_window.min() < -0.4, f"raw momentum never fell below -0.4: {mom_window.min():.3f}"
    assert abs(mom_window.iloc[10] - (-0.5)) < 1e-9, (
        f"raw momentum in the window is not -0.5: {mom_window.iloc[10]:.6f}"
    )
    # Before the split there is no signal either (flat prices).
    assert (r.iloc[14:split_day] == 50.0).all()
    assert (m.iloc[126:split_day] == 0.0).all()


def _ohlcv_frame(n: int = 200, seed: int = 7, volume_step: bool = False):
    """Synthetic OHLCV frame: a gentle random-walk close (so the
    features are non-degenerate), high/low straddling the close, and
    volume either flat (1M) or stepped (1M then 10M at day 100)."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2024-01-02", periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    high = close * (1 + rng.uniform(0, 0.005, n))
    low = close * (1 - rng.uniform(0, 0.005, n))
    open_ = close * (1 + rng.normal(0, 0.002, n))
    if volume_step:
        volume = np.where(np.arange(n) < 100, 1_000_000.0, 10_000_000.0)
    else:
        volume = np.full(n, 1_000_000.0)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=dates,
    )


def _features(df: pd.DataFrame) -> pd.DataFrame:
    """Mirror research_runner._feature_panels: build_feature_frame
    plus the close and volume columns the composite functions require
    (trade_signal.REQUIRED_COLUMNS includes 'close')."""
    return build_feature_frame(df).assign(close=df["close"], volume=df["volume"])


C1C_FEATURES = ("rvol_20", "ret_63", "mom_126_21", "drawdown_63", "rsi_14")


def test_h7_c1c_features_do_not_use_volume():
    """(d) H7's five C1c features are invariant to a 10x volume step.
    A volume step DOES change the volume-based features (checked in
    the next test), so this invariance proves the five C1c features
    are close-derived only. Code reference: c1c_panel reads only
    rvol_20, ret_63, mom_126_21, drawdown_63, rsi_14, and each of
    those is computed from `close` only (indicators.realized_vol,
    trailing_return, momentum, rolling_drawdown, rsi).
    """
    flat = _features(_ohlcv_frame(volume_step=False))
    stepped = _features(_ohlcv_frame(volume_step=True))
    for name in C1C_FEATURES:
        pd.testing.assert_series_equal(
            flat[name], stepped[name],
            check_names=False,
            obj=f"C1c feature {name} changed when volume stepped — it uses volume",
        )


def test_volume_step_changes_the_volume_based_features():
    """(d) Power check for the invariance test above: the same 10x
    volume step DOES change obv_slope_20, mfi_14, and kvo_hist.
    (obv_slope_20 is a ratio so a CONSTANT scale cancels, but a STEP
    changes the relative weighting and moves it.)"""
    flat = _features(_ohlcv_frame(volume_step=False))
    stepped = _features(_ohlcv_frame(volume_step=True))
    changed = []
    for name in ("obv_slope_20", "mfi_14", "kvo_hist"):
        if not flat[name].equals(stepped[name]):
            changed.append(name)
    assert changed, (
        "volume step changed NONE of obv_slope_20/mfi_14/kvo_hist — "
        "the invariance test above would have no power"
    )


def _directional_volume_frame(concentrate_on: str, n: int = 200, seed: int = 7):
    """Same close series as _ohlcv_frame, but volume concentrated on
    either the UP days or the DOWN days (10M on the concentrated days,
    1M otherwise). A plain level step does NOT flip the composite's
    binary volume conditions (obv_slope_20 > 0, kvo_hist > 0,
    mfi_14 < 80 are sign/threshold tests, and a constant scale cancels
    in obv_slope and mfi) — but concentrating volume on up vs down days
    flips the money-flow direction and the OBV slope, which is exactly
    what the volume features measure."""
    df = _ohlcv_frame(n=n, seed=seed, volume_step=False)
    up = df["close"].diff() > 0
    if concentrate_on == "up":
        vol = np.where(up, 10_000_000.0, 1_000_000.0)
    elif concentrate_on == "down":
        vol = np.where(up, 1_000_000.0, 10_000_000.0)
    else:
        raise ValueError(concentrate_on)
    df = df.copy()
    df["volume"] = vol
    return df


def test_anchor_composite_depends_on_volume():
    """(d) The anchor v3's composite (v1_composite) depends on volume:
    concentrating volume on UP days vs DOWN days changes
    composite_score and/or composite_signal on at least some days.
    The volume features enter through trade_signal.composite_score /
    composite_signal (obv_slope_20, kvo_hist, mfi_14). So the anchor's
    volume feed matters — and the adjusted volume's unexplained,
    drifting scale is a real incompatibility for the anchor rebuild
    (see the report §4). A plain volume LEVEL step does not flip the
    composite (the conditions are sign/threshold tests and a constant
    scale cancels in obv_slope/mfi) — the direction of the volume is
    what the features measure, so that is what this test varies."""
    up = _features(_directional_volume_frame("up"))
    down = _features(_directional_volume_frame("down"))
    score_up = composite_score(up)
    score_down = composite_score(down)
    sig_up = composite_signal(up)
    sig_down = composite_signal(down)
    score_diff = (score_up.fillna(-1) != score_down.fillna(-1)).sum()
    sig_diff = (sig_up != sig_down).sum()
    assert score_diff + sig_diff > 0, (
        "volume concentrated on up vs down days changed NEITHER "
        "composite_score NOR composite_signal — the anchor would not "
        "depend on volume after all"
    )
