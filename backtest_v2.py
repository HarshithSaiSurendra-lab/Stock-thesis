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

OWNERSHIP (added Dec 6, 2026; see experiments/ownership-spec-v1.md for
the full spec, the flagged ambiguities, and the accounting-correction vs
strategy-change classification). The registered holding convention is:

  - ENTRY: a signal known at day t's close enters at day t+1's OPEN.
    The entry day credits only the intraday move. A position that
    enters ON a day is a "new" position that day, even if the same
    symbol was held earlier and exited (a re-entry is a new entry).
  - EXIT: a position that exits on day d is valued at the CLOSE of day
    d-1, the last day it was held. The overnight move from close[d-1]
    to open[d] is NOT captured by the seller (the cash sits idle from
    the close of the last held day). This exit valuation is IMPLICIT in
    the v2 weight/return decomposition, not stated in the legacy
    docstring — it is flagged as an ambiguity in the spec, and the
    dividend rule below is built to be consistent with it.
  - VALUATION BETWEEN ENTRY AND EXIT: marked to the CLOSE each day.
    Only open and close are used (no high/low); the open is used only
    for the entry-day intraday return. A continuing day's return is
    close-to-close, so the holder earns the overnight gap.
  - SPLITS: handled by the INPUT CONTRACT, not by the engine. The
    engine takes prices as given; a split is invisible only if the
    input prices are split-adjusted (Alpaca Adjustment.ALL, the same
    contract the pilot already uses). With raw prices and no split
    handling the engine reports the split as a ~-50% to ~-98% return,
    which is a DATA failure, not an engine-logic failure — there is no
    split-factor input, by design (see the spec: a split factor would
    fix the returns but not the momentum/RSI features computed from
    the same prices, so adjusting the data upstream is the one place
    that fixes both).
  - DIVIDENDS (optional `dividends` input): a per-share amount on the
    EX-DATE row (the day the price drops and entitlement is decided;
    NOT the pay date). The credit is applied to the CONTINUING
    portion only — w_cont = min(weight today, weight yesterday) — at
    the yield div / close[day before ex-date]. Rationale: the
    continuing portion is exactly the part held both before and on
    the ex-date. A buyer who enters ON the ex-date (w_cont = 0) gets
    nothing (bought ex-dividend). A seller ON the ex-date (w_cont = 0)
    gets nothing either — the exit is valued at the prior close,
    cum-dividend, so the seller already realised the dividend value
    in the sale price; crediting it again would double-count. The
    dividend is credited exactly once, on the ex-date row. Explicit
    dividends are for RAW prices only: do NOT combine them with
    dividend-adjusted prices (Adjustment.ALL already embeds the
    dividend in the price return; adding an explicit credit would
    double-count). The engine cannot detect this — it is an input
    contract rule, stated here and in the spec.
  - HALTS (optional `halt_mask` input): an explicit boolean mask, same
    shape as closes; True where the symbol cannot trade that day. A
    missing bar is NOT a halt (it may be a data gap, a delisting, or
    a feed error). On a halted day the held weight is frozen at the
    previous day's weight (the intended exit cannot fill), the price
    return for that symbol-day is forced to 0 (valued at the last
    close, whatever the bar prints), no cost is charged (no trade
    happened), and the exit executes on the next tradable day per the
    normal rule. A halted day COUNTS toward the min-hold clock (the
    position is still held; time passes). Halt handling is an
    EXECUTION-model correction, not a pure accounting correction: it
    changes WHEN an exit executes, so it is registered as such. Entry
    halts are out of scope (the freeze mechanism also holds an entry
    at 0 on a halted day, but that behaviour is incidental and NOT a
    registered claim). Halt + dividend on the same day: the dividend
    is still credited on the ex-date (cash is received even if the
    stock is halted) while the price return is masked to 0; when the
    halt lifts, the price drop to ex-dividend levels produces a
    return on the (dividend-inflated) base, leaving a second-order
    residual of approximately -(dividend yield)^2. This is a known
    approximation of return-based accounting; it is NOT covered by a
    registered test.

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
    held_w: pd.DataFrame,
    min_hold_days: int,
    gross_leverage: float,
    halt_mask: pd.DataFrame | None = None,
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

    Halt handling (optional `halt_mask`, same shape as `held_w`):
    a halted (symbol, day) is restored to its previous day's weight
    FIRST — before the min-hold branch — and counts as locked for the
    funding pass (its weight is reserved, it is never scaled down).
    The halt check runs before the min-hold branch, so a halted exit
    does NOT delete the symbol's entry day: the position is still
    held, the clock keeps counting, and the exit executes on the next
    tradable day. A halt on the first day, or for a symbol never held,
    restores a weight of 0 (no-op). With `halt_mask=None` this function
    behaves exactly as before (no halt handling).
    """
    if halt_mask is None and (min_hold_days <= 1 or held_w.empty):
        return held_w
    w = held_w.fillna(0.0).copy()
    halted = (
        halt_mask.reindex(index=w.index, columns=w.columns).fillna(False).astype(bool)
        if halt_mask is not None
        else pd.DataFrame(False, index=w.index, columns=w.columns)
    )
    entry_day: dict[str, int] = {}
    for i in range(len(w)):
        # Pass 1: restore locked symbols (target says exit, lock not elapsed)
        # AND halted symbols (the intended exit cannot fill).
        locked: set[str] = set()
        locked_weight = 0.0
        for j, symbol in enumerate(w.columns):
            current = float(w.iat[i, j])
            if bool(halted.iat[i, j]):
                # Halted: freeze at the previous day's weight. This runs
                # before the min-hold branch, so the entry day is kept
                # (the position is still held; the clock keeps counting).
                prev = float(w.iat[i - 1, j]) if i > 0 else 0.0
                w.iat[i, j] = prev
                locked.add(symbol)
                locked_weight += prev
            elif current == 0.0 and symbol in entry_day:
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
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    held_w: pd.DataFrame,
    halt_mask: pd.DataFrame | None = None,
    dividends: pd.DataFrame | None = None,
) -> tuple[pd.Series, int, dict]:
    """Per-day portfolio gross return under the v2 execution convention.

    A signal known at day t's close enters at day t+1's OPEN.
    Each day's weight per symbol is decomposed into:
      - continuing: min(weight today, weight yesterday) — earns the
        close-to-close return (close[d] - close[d-1]) / close[d-1],
        including the overnight gap the holder earns;
      - newly entered: max(0, weight today - weight yesterday) — earns
        the intraday return (close[d] - open[d]) / open[d] on the entry
        day only.

    Halt (`halt_mask`, same shape as `closes`, True = cannot trade):
    the price return for a halted (symbol, day) is forced to 0 — the
    position is valued at the last close, whatever the bar prints.
    (The weight freeze itself happens in `_enforce_min_hold_v2`; this
    masking is what makes the valuation "last close" even if the bar
    carries a stale or erroneous print.)

    Dividend (`dividends`, per-share amounts on the EX-DATE row, same
    shape as `closes`): credited to the CONTINUING portion only,
    w_cont * div / close[day before ex-date], on the ex-date, exactly
    once. A buyer entering on the ex-date (w_cont = 0) gets nothing;
    a seller on the ex-date (w_cont = 0) gets nothing either — the
    exit is valued at the prior close, cum-dividend, so the seller
    already realised the dividend value in the sale price. The
    dividend term is for RAW prices only (see the module docstring:
    do not combine with dividend-adjusted prices). Where the prior
    close is missing or non-positive the credit is 0 for that pair.

    Returns (gross_return_series, open_fallback_count, info) where
    info carries `halted_symbol_days` and `dividends_credited`
    (the sum of the dividend return credited, as a fraction of
    equity). A missing or non-positive open falls back to the prior
    close as the entry price (the intraday return becomes the
    close-to-close return); each such (symbol, day) is counted.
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

    contrib = w_cont * r_close.fillna(0.0) + w_new * r_intra.fillna(0.0)

    halted_symbol_days = 0
    if halt_mask is not None:
        halted = halt_mask.reindex(index=w.index, columns=w.columns).fillna(False).astype(bool)
        halted_symbol_days = int(halted.sum().sum())
        # A halted position is valued at the last close: no price
        # return that day, whatever the bar prints.
        contrib = contrib.where(~halted, 0.0)

    dividends_credited = 0.0
    div_credit = pd.Series(0.0, index=w.index)
    if dividends is not None:
        div = dividends.reindex(index=w.index, columns=w.columns).fillna(0.0)
        # Yield on the holder's wealth before the ex-date: div per
        # share / close of the day before the ex-date. Where that
        # reference close is missing/non-positive, no credit.
        ref = prev_close.where((prev_close.notna()) & (prev_close > 0))
        div_yield = div / ref
        div_credit = (w_cont * div_yield.fillna(0.0)).sum(axis=1)
        dividends_credited = float(div_credit.sum())

    gross = (contrib.sum(axis=1) + div_credit).fillna(0.0)
    info = {
        "halted_symbol_days": halted_symbol_days,
        "dividends_credited": round(dividends_credited, 6),
    }
    return gross, open_fallback_count, info


def run_backtest_v2(
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    signal: pd.DataFrame,
    cfg: BacktestConfig = BacktestConfig(),
    halt_mask: pd.DataFrame | None = None,
    dividends: pd.DataFrame | None = None,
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

    Optional ownership inputs (both default to absent, so a call
    without them reproduces every existing v2 result exactly):
      halt_mask : boolean DataFrame, same index/columns as `closes`.
        True where the symbol cannot trade that day. On a halted day
        the held weight is frozen at the previous day's weight, the
        price return is forced to 0 (valued at the last close), no
        cost is charged, and the exit executes on the next tradable
        day. A missing bar is NOT a halt.
      dividends : numeric DataFrame of per-share dividend amounts on
        the EX-DATE row, same index/columns as `closes`. Credited to
        the continuing portion only (see the module docstring). For
        RAW prices only — do NOT combine with dividend-adjusted
        prices (that would double-count the dividend).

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
    if halt_mask is not None:
        if not halt_mask.index.equals(closes.index):
            raise ValueError("halt_mask must share the closes index")
        if not set(halt_mask.columns).issubset(set(closes.columns)):
            raise ValueError("halt_mask columns must be a subset of the closes columns")
    if dividends is not None:
        if not dividends.index.equals(closes.index):
            raise ValueError("dividends must share the closes index")
        if not set(dividends.columns).issubset(set(closes.columns)):
            raise ValueError("dividends columns must be a subset of the closes columns")
        if (dividends.fillna(0.0) < 0).any().any():
            raise ValueError("dividends must be non-negative (per-share amounts)")

    target_w = signal_to_weights(signal, cfg)
    held_w = _lag_weights(target_w)  # signal at t's close is held from day t+1
    held_w = _enforce_min_hold_v2(held_w, cfg.min_hold_days, cfg.gross_leverage,
                                  halt_mask=halt_mask)

    # Capital check on EVERY session (raises on any violation).
    capital = _verify_capital(held_w, cfg.gross_leverage)

    gross_ret, open_fallback_count, own_info = _open_close_returns(
        opens, closes, held_w, halt_mask=halt_mask, dividends=dividends)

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
    stats["halted_symbol_days"] = own_info["halted_symbol_days"]
    stats["dividends_credited"] = own_info["dividends_credited"]

    return BacktestResult(
        equity_curve=equity,
        daily_returns=net_ret,
        weights=held_w,
        turnover=weight_change,
        stats=stats,
    )
