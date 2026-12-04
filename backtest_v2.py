"""
backtest_v2.py — Versioned corrected backtest engine (execution version 2).

The legacy engine (`backtest.run_backtest`, v1) is UNCHANGED. Every original
result stays reproducible by calling it. This module is the corrected
engine, built Dec 4, 2026 after two fixtures reproduced against the legacy
engine (see experiments/backtest-engine-checks-v1/):

  1. ENTRY TIMING. The legacy engine credits the return from t+1's close to
     t+2's close for a signal known at t's close — it skips the t to t+1
     move entirely. In the fixture (signal Mon close $100; Tue closes $120,
     then flat; zero fees) it returns 0.00% where a next-open buyer earns
     +20.00%. Note the legacy docstring already promises "positions are
     entered at the NEXT bar's open (t+1)" — the code does not do that.
     The v2 rule: a signal known at day t's close enters at day t+1's OPEN.
     The return credited on the entry day is the intraday move
     (close[t+1] - open[t+1]) / open[t+1]. On subsequent (continuing) days
     the return is the close-to-close return (close[d] - close[d-1]) /
     close[d-1], which includes the overnight gap the holder earns because
     they held overnight. This is implemented by decomposing each day's
     weight per symbol into a continuing portion (min of today and
     yesterday) and a newly-entered portion (the increment), and crediting
     each portion with its own return. It does NOT just remove a shift:
     removing the shift would credit a new buyer with the overnight gain
     (close[t+1] - close[t]) / close[t] before they owned the stock.

  2. CAPITAL LIMITS. The legacy `_enforce_min_hold` restores a locked
     symbol to its previous day's weight without reducing the new symbol,
     so the portfolio can exceed its capital. In the fixture ($100 fully
     invested in A; while A is locked by min_hold_days=5 the target
     switches to B) it produces A=$100 AND B=$100 = $200 (cash -$100,
     200% exposure) for 3 days. The v2 rule: reserve the locked holding
     FIRST, then fund new (non-locked) target positions only from the
     available cash (gross_leverage - sum of locked weights), scaling them
     down proportionally if their total target exceeds it; if available
     cash is <= 0, new positions get 0. In the $100 fixture this yields
     A=$100, B=$0 until the lock releases. Cash and exposure are checked
     on EVERY session (see `_verify_capital`): if any day's row-sum
     exceeds gross_leverage (beyond a 1e-9 tolerance) the run raises
     rather than proceeding silently.

Costs stay per-leg on weight changes (the same convention as legacy:
cost_bps charged on every weight change).

What v2 does NOT do (by design):
  - It does not support the path-dependent throttle/halt drawdown
    controls or vol_target. If any of those is set, `run_backtest_v2`
    raises NotImplementedError rather than silently using the wrong
    path. None of the experiments rerun under v2 uses them.
  - It does not change the signal, the selection, the rebalance grid,
    or the min-hold durations. Only the execution (timing + capital)
    changes. The same signal panel scored under v1 and v2 differs only
    in execution.

Edge cases (documented choices):
  - First day of the series: there is no prior day, so any weight on
    the first day is treated as newly entered. In practice the first
    day's held weights are 0 (the 1-bar lag leaves the first row empty),
    so the first day's return is 0.
  - Missing or non-positive open: the open is not usable, so the prior
    close is used as the entry price (the intraday return becomes the
    close-to-close return). Each such (symbol, day) is counted and
    reported in the result stats as `open_fallback_count`; the price
    data is expected to have opens for every day, so a nonzero count
    is a data-quality signal, not a normal event.
  - Missing close: a symbol with no close on a day earns no return
    that day (its return is treated as 0, matching legacy's NaN-skip
    behaviour in the sum).
  - A weight increase on a continuing symbol: only the increment is
    "new" (it earns the intraday return); the portion already held
    earns the close-to-close return. A weight decrease is a sale and
    earns no return on the sold portion.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backtest import (
    BacktestConfig,
    BacktestResult,
    _lag_weights,
    compute_stats,
    signal_to_weights,
)

EXECUTION_VERSION = "v2"

# Tolerance for the capital check (floating-point rounding in the
# proportional scaling can leave a row-sum a hair above gross_leverage).
_CAPITAL_TOL = 1e-9


def _enforce_min_hold_v2(
    held_w: pd.DataFrame, min_hold_days: int, gross_leverage: float
) -> pd.DataFrame:
    """Minimum holding period with a capital constraint (v2).

    Same lock semantics as the legacy `_enforce_min_hold` (a symbol that
    enters may not exit until it has been held for at least
    min_hold_days), plus the capital fix:

      (a) Locked symbols are restored to their previous day's weight
          FIRST (they are reserved).
      (b) Available cash = gross_leverage - sum(locked weights).
      (c) Non-locked target positions are funded only from available
          cash, scaled down proportionally if their total target
          exceeds it.
      (d) If available cash <= 0, non-locked target positions get 0.

    min_hold_days <= 1 is a no-op (same as legacy) and preserves all
    existing behaviour. The entry-day clock starts on the first day a
    symbol is actually held at a positive weight AFTER scaling (a
    symbol scaled to 0 never enters, so it does not start a lock).
    """
    if min_hold_days <= 1 or held_w.empty:
        return held_w
    w = held_w.fillna(0.0).copy()
    entry_day: dict[str, int] = {}
    for i in range(len(w)):
        # Pass 1: restore locked symbols (target says exit, lock not elapsed).
        locked: set[str] = set()
        locked_weight = 0.0
        for j, symbol in enumerate(w.columns):
            current = float(w.iat[i, j])
            if current == 0.0 and symbol in entry_day:
                if i - entry_day[symbol] < min_hold_days:
                    prev = float(w.iat[i - 1, j]) if i > 0 else 0.0
                    w.iat[i, j] = prev
                    locked.add(symbol)
                    locked_weight += prev
                else:
                    del entry_day[symbol]
        # Pass 2: fund non-locked targets from available cash.
        available = gross_leverage - locked_weight
        non_locked_total = sum(
            float(w.iat[i, j]) for j, s in enumerate(w.columns) if s not in locked
        )
        if available <= 0:
            for j, symbol in enumerate(w.columns):
                if symbol not in locked:
                    w.iat[i, j] = 0.0
        elif non_locked_total > available:
            scale = available / non_locked_total
            for j, symbol in enumerate(w.columns):
                if symbol not in locked:
                    w.iat[i, j] = float(w.iat[i, j]) * scale
        # Pass 3: record entry days for symbols actually held after scaling.
        for j, symbol in enumerate(w.columns):
            if float(w.iat[i, j]) > 0:
                entry_day.setdefault(symbol, i)
            elif symbol in entry_day and symbol not in locked:
                # Weight is 0 and not locked: it exited, or it was scaled
                # to 0 (never entered). A later re-entry starts a fresh lock.
                del entry_day[symbol]
    return w


def _verify_capital(held_w: pd.DataFrame, gross_leverage: float) -> dict:
    """Check cash and exposure on EVERY session.

    Returns a dict with the max row-sum, the number of violating days,
    and the violating dates. Raises AssertionError if any day's row-sum
    exceeds gross_leverage (beyond tolerance) — a capital violation is
    a correctness bug and must not proceed silently.
    """
    row_sum = held_w.fillna(0.0).sum(axis=1)
    max_sum = float(row_sum.max()) if len(row_sum) else 0.0
    violating = row_sum[row_sum > gross_leverage + _CAPITAL_TOL]
    result = {
        "max_row_sum": round(max_sum, 6),
        "gross_leverage": gross_leverage,
        "n_days_over_budget": int(len(violating)),
        "over_budget_dates": [str(d.date()) for d in violating.index],
    }
    if len(violating):
        raise AssertionError(
            f"v2 capital violation: {len(violating)} day(s) exceed "
            f"gross_leverage {gross_leverage} (max row-sum {max_sum:.6f}): "
            f"{result['over_budget_dates'][:5]}"
        )
    return result


def _open_close_returns(
    opens: pd.DataFrame, closes: pd.DataFrame, held_w: pd.DataFrame
) -> tuple[pd.Series, int]:
    """Per-day portfolio gross return under the v2 execution convention.

    A signal known at day t's close enters at day t+1's OPEN.
    Each day's weight per symbol is decomposed into:
      - continuing: min(weight today, weight yesterday) — earns the
        close-to-close return (close[d] - close[d-1]) / close[d-1],
        including the overnight gap the holder earns;
      - newly entered: max(0, weight today - weight yesterday) — earns
        the intraday return (close[d] - open[d]) / open[d] on the entry
        day only.

    Returns (gross_return_series, open_fallback_count). A missing or
    non-positive open falls back to the prior close as the entry price
    (the intraday return becomes the close-to-close return); each such
    (symbol, day) is counted.
    """
    w = held_w.fillna(0.0)
    w_prev = w.shift(1).fillna(0.0)
    w_cont = np.minimum(w, w_prev)
    w_new = np.maximum(0.0, w - w_prev)

    r_close = closes.pct_change(fill_method=None)
    # Effective open: where the open is missing/non-positive, use the
    # prior close (the intraday return then equals the close-to-close
    # return). Count every fallback.
    prev_close = closes.shift(1)
    open_bad = opens.isna() | (opens <= 0)
    eff_open = opens.where(~open_bad, prev_close)
    open_fallback_count = int(open_bad.sum().sum())
    r_intra = (closes - eff_open) / eff_open

    gross = (w_cont * r_close.fillna(0.0) + w_new * r_intra.fillna(0.0)).sum(axis=1)
    return gross.fillna(0.0), open_fallback_count


def run_backtest_v2(
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    signal: pd.DataFrame,
    cfg: BacktestConfig = BacktestConfig(),
) -> BacktestResult:
    """Corrected backtest engine (execution version 2).

    opens, closes, signal : DataFrames with the SAME index (dates) and
    columns (symbols). `opens` and `closes` are the open and close
    prices; `signal` is the cross-sectional signal, computed using only
    data up to and including each date (same contract as legacy).

    The signal at day t's close enters at day t+1's OPEN (see the
    module docstring for the exact return rule). Capital is enforced:
    locked holdings are reserved first and new positions are funded
    only from available cash, and every session's row-sum is verified
    against gross_leverage. Costs are per-leg on weight changes, the
    same convention as legacy.

    Raises NotImplementedError if the path-dependent throttle/halt
    controls or vol_target are set (they are not supported in v2 and
    must not silently fall back to the legacy path).
    """
    if cfg.throttle_drawdown_pct is not None or cfg.halt_drawdown_pct is not None:
        raise NotImplementedError(
            "run_backtest_v2 does not support throttle/halt drawdown controls; "
            "none of the experiments rerun under v2 uses them"
        )
    if cfg.vol_target is not None:
        raise NotImplementedError(
            "run_backtest_v2 does not support vol_target"
        )
    if not (opens.index.equals(closes.index) and closes.index.equals(signal.index)):
        raise ValueError("opens, closes and signal must share the same index")
    if not list(opens.columns) == list(closes.columns):
        raise ValueError("opens and closes must share the same columns")
    if not set(signal.columns).issubset(set(opens.columns)):
        raise ValueError("signal columns must be a subset of the price columns")

    target_w = signal_to_weights(signal, cfg)
    held_w = _lag_weights(target_w)  # signal at t's close is held from day t+1
    held_w = _enforce_min_hold_v2(held_w, cfg.min_hold_days, cfg.gross_leverage)

    # Capital check on EVERY session (raises on any violation).
    capital = _verify_capital(held_w, cfg.gross_leverage)

    gross_ret, open_fallback_count = _open_close_returns(opens, closes, held_w)

    # Transaction costs: pay on the change in weights at each rebalance
    # (same per-leg convention as legacy).
    weight_change = held_w.diff().abs().sum(axis=1).fillna(0.0)
    cost = weight_change * (cfg.cost_bps / 1e4)
    net_ret = (gross_ret - cost).dropna()

    equity = (1 + net_ret).cumprod()
    stats = compute_stats(net_ret, weight_change)
    stats["execution_version"] = EXECUTION_VERSION
    stats["capital_check"] = capital
    stats["open_fallback_count"] = open_fallback_count

    return BacktestResult(
        equity_curve=equity,
        daily_returns=net_ret,
        weights=held_w,
        turnover=weight_change,
        stats=stats,
    )
