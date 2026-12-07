"""
backtest_v3.py — Versioned corrected backtest engine (execution version 3).

v3 is a NEW versioned engine, copied from `backtest_v2.py` (v2 stays
frozen and reproducible — its Dec 4/Dec 6 figures must keep reproducing
exactly; this file does not import from v2, so no later change to v2
can move v3). The legacy engine (`backtest.run_backtest`, v1) is
likewise UNCHANGED.

v3 changes FOUR things relative to v2 (everything else is identical):
the exit valuation, the dividend credit base, the first-entry fee, and
a loud failure on unusable inputs. Each is a behaviour change vs v2 —
that is why it lives in v3, not v2.

  1. NEXT-OPEN EXIT VALUATION (registered behaviour). v2 values an
     exit at the CLOSE of the last day held (the prior close): the
     exiting portion earns 0 on the exit day, so the overnight move
     from close[d-1] to open[d] is NOT captured by the seller. v3
     credits the exiting portion with the OVERNIGHT return
     (open[d] - close[d-1]) / close[d-1] on the exit day. The exit is
     therefore valued at the next open — the earliest price the seller
     can actually realise, given the exit decision is known only after
     the prior close (see experiments/exit-decision-timing-v1.md).
     With this change every share earns exactly the return for the
     period it was held: the continuing portion earns close-to-close
     (including the overnight gap), the newly-entered portion earns
     intraday only, and the exiting portion earns the overnight leg
     only. The decomposition is exact: (1 + r_overnight) x
     (1 + r_intra) = 1 + r_close. This is a STRATEGY CHANGE
     (an execution change), not an accounting correction: it alters
     the return of every exit and therefore every existing v2 result.
     It is NOT adopted for January — the engine-adoption decision is
     HELD. v3 accepts an `exit_valuation` parameter ("next_open" |
     "prior_close", default "next_open"). The "prior_close" mode
     exists ONLY to isolate the fee effect in the comparison (v3
     prior-close vs v2 = fee fix only); it is a comparison harness,
     not a registered execution.
  2. DIVIDEND CREDIT BASE (coupled change). v2 credits the dividend
     to the CONTINUING portion only (w_cont = min(w, w_prev)), because
     under v2's prior-close exit valuation a seller on the ex-date
     already realised the dividend value in the sale price, so
     crediting it again would double-count. Under v3's next-open exit
     valuation the seller on the ex-date realises the overnight move
     to the ex-dividend open — they BEAR the price drop — so they are
     entitled to the dividend. v3 therefore credits the dividend to
     w_prev (the weight held the day before), at the same yield
     div / close[day before ex-date], exactly once on the ex-date.
     A buyer entering ON the ex-date has w_prev = 0 and gets nothing
     (bought ex-dividend). A holder gets the full credit. The total
     dividend credited on the ex-date is exactly the yield times the
     total weight held the day before — counted once per share held.
     The explicit dividends input is for RAW prices only — NEVER
     combine with dividend-adjusted prices (that would double-count).
  3. FIRST-ENTRY FEE FIX. v2's cost computation,
     held_w.diff().fillna(0.0) (backtest_v2.py:452), drops the first
     entry's cost: the first day's held weight is NaN (the 1-bar lag
     has no prior signal), so the diff on the entry day is NaN -> 0.
     v3 fills the NaN held weight to 0 BEFORE diffing, so the first
     day's diff is a change from 0 and the entry cost is charged.
     This only changes behaviour when the min-hold enforcement does
     not already fill the NaN (min_hold_days <= 1 and no halt mask);
     with min_hold_days > 1 (or a halt mask) _enforce_min_hold
     already fills it, so the first entry's cost was already charged
     there. The fee fix is reported SEPARATELY from the exit-timing
     effect in the comparison (see experiments/next-open-exit-
     comparison-v1.md).
  4. ALL-NaN GUARD. v3 FAILS LOUDLY (raises a clear error) when the
     aligned price/signal inputs yield NO usable observations: an
     empty intersection of the signal and price dates, all-NaN closes
     after alignment, or an all-NaN signal after alignment. This is
     the silent failure mode found twice (Dec 6 ownership driver +
     Dec 6 H7 driver): a wall-time vs date-normalized index mismatch
     matched nothing, and _open_close_returns' fillna(0.0) silently
     turned it into zero returns (0.0000, 0 trades). The guard RAISES;
     it never returns a plausible-looking 0.0000.

HALTED EXITS (v3). A halted position is carried through to its FIRST
TRADABLE exit, at that day's OPEN, per the Dec 6 halt rule (explicit
boolean mask; exit deferred to the next tradable day; halted day
COUNTS toward the min-hold clock; the bar's print is ignored, the
position is valued at the last close on the halted day). The
overnight return for the exit is measured from the LAST TRADEABLE
close (the close before the halt), not from the halted day's printed
close — the printed close is ignored, so it cannot be the reference.
The same "last tradeable close" is the reference for the continuing
portion's close-to-close return on the first tradable day after a
halt (on non-halted days it is simply close[d-1], so nothing changes
there). On the halted day itself the price return is forced to 0, as
in v2, and no cost is charged (no trade happened); the exit's cost is
charged on the first tradable day, when the weight actually changes.

What v3 does NOT change (identical to v2):
  - Entry: a signal known at day t's close enters at day t+1's OPEN;
    the entry day credits only the intraday move.
  - Capital: locked holdings are reserved first; new positions are
    funded only from available cash (proportional scale-down); cash
    and exposure are checked on EVERY session (a violation raises).
  - Costs: per-leg on weight changes (cost_bps on every weight
    change; "@10bps" embeds ~20bps per round trip).
  - Min-hold: reserve-first with proportional scale-down; the
    entry-day clock starts only when actually held at positive weight
    after scaling.
  - It does not support the path-dependent throttle/halt drawdown
    controls or vol_target (raises NotImplementedError).
  - It does not change the signal, the selection, the rebalance
    grid, or the min-hold durations.

Edge cases (documented choices, same as v2 unless noted):
  - First day of the series: there is no prior day, so any weight on
    the first day is treated as newly entered. In practice the first
    day's held weights are 0 (the 1-bar lag leaves the first row
    empty), so the first day's return is 0. (The fee fix means the
    first ENTRY's cost is now charged, where v2 dropped it.)
  - Missing or non-positive open: the open is not usable, so the last
    tradeable close is used as the entry price (the intraday return
    becomes the close-to-close return, and the overnight return
    becomes 0). Each such (symbol, day) is counted and reported in
    the result stats as `open_fallback_count`.
  - Missing close: a symbol with no close on a day earns no return
    that day (its return is treated as 0, matching legacy's NaN-skip
    behaviour in the sum).
  - A weight increase on a continuing symbol: only the increment is
    "new" (it earns the intraday return); the portion already held
    earns the close-to-close return. A weight decrease is a sale and
    earns the overnight return on the sold portion (next_open mode)
    or nothing (prior_close mode).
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

EXECUTION_VERSION = "v3"

# Tolerance for the capital check (floating-point rounding in the
# proportional scaling can leave a row-sum a hair above gross_leverage).
_CAPITAL_TOL = 1e-9


def _enforce_min_hold_v3(
    held_w: pd.DataFrame,
    min_hold_days: int,
    gross_leverage: float,
    halt_mask: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Minimum holding period with a capital constraint (v3).

    Identical logic to v2's `_enforce_min_hold_v2` (reserve locked
    holdings first, fund new positions only from available cash with
    proportional scale-down, entry-day clock starting only when
    actually held at positive weight after scaling; halted symbols
    frozen at the previous day's weight and counted as locked, and a
    halted day counts toward the min-hold clock). Renamed for the
    version; the behaviour is unchanged.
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
            f"v3 capital violation: {len(violating)} day(s) exceed "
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
    exit_valuation: str = "next_open",
) -> tuple[pd.Series, int, dict]:
    """Per-day portfolio gross return under the v3 execution convention.

    A signal known at day t's close enters at day t+1's OPEN.
    Each day's weight per symbol is decomposed into:
      - continuing: min(weight today, weight yesterday) — earns the
        close-to-close return (close[d] - ref_close) / ref_close,
        where ref_close is the LAST TRADEABLE close (see below);
      - newly entered: max(0, weight today - weight yesterday) —
        earns the intraday return (close[d] - open[d]) / open[d] on
        the entry day only;
      - exiting: max(0, weight yesterday - weight today) — earns the
        OVERNIGHT return (open[d] - ref_close) / ref_close on the
        exit day in "next_open" mode, or 0 in "prior_close" mode.

    The decomposition is exact: (1 + r_overnight) x (1 + r_intra)
    = 1 + r_close, so a continuing position earns the full
    close-to-close move, an entering position earns only the intraday
    leg, and an exiting position earns only the overnight leg.

    Last tradeable close (`ref_close`): the close of the most recent
    day before d on which the symbol was not halted. On non-halted
    days this is simply close[d-1], so nothing changes there. After a
    halt it is the pre-halt close — the halted day's printed close is
    ignored (it is not a tradeable price), so it cannot be the
    reference for the exit's overnight return or for the continuing
    portion's close-to-close return on the first tradable day.

    Halt (`halt_mask`, same shape as `closes`, True = cannot trade):
    the price return for a halted (symbol, day) is forced to 0 — the
    position is valued at the last close, whatever the bar prints.
    (The weight freeze itself happens in `_enforce_min_hold_v3`; this
    masking is what makes the valuation "last close" even if the bar
    carries a stale or erroneous print.) No cost is charged on a
    halted day (no trade happened); the exit's cost is charged on the
    first tradable day, when the weight actually changes.

    Dividend (`dividends`, per-share amounts on the EX-DATE row, same
    shape as `closes`): credited to w_prev (the weight held the day
    before), at the yield div / ref_close, on the ex-date, exactly
    once. A buyer entering on the ex-date (w_prev = 0) gets nothing
    (bought ex-dividend). A seller on the ex-date (w_prev = 1) gets
    the dividend AND realises the overnight move to the ex-dividend
    open — the price drop (-2%) and the dividend credit (+2%) net to
    0, so the seller's total is correct and the dividend is counted
    exactly once. The dividend term is for RAW prices only (see the
    module docstring: do not combine with dividend-adjusted prices).
    Where the reference close is missing or non-positive the credit
    is 0 for that pair.

    Returns (gross_return_series, open_fallback_count, info) where
    info carries `halted_symbol_days` and `dividends_credited`
    (the sum of the dividend return credited, as a fraction of
    equity). A missing or non-positive open falls back to the last
    tradeable close as the entry price (the intraday return then
    equals the close-to-close return and the overnight return is 0);
    each such (symbol, day) is counted.
    """
    if exit_valuation not in ("next_open", "prior_close"):
        raise ValueError(
            f"exit_valuation must be 'next_open' or 'prior_close', got {exit_valuation!r}"
        )
    w = held_w.fillna(0.0)
    w_prev = w.shift(1).fillna(0.0)
    w_cont = np.minimum(w, w_prev)
    w_new = np.maximum(0.0, w - w_prev)
    w_exit = np.maximum(0.0, w_prev - w)

    # Last tradeable close: the close of the most recent day before d
    # on which the symbol was not halted. Forward-fill the close
    # through halted days, then shift by one.
    if halt_mask is not None:
        halted = halt_mask.reindex(index=w.index, columns=w.columns).fillna(False).astype(bool)
        close_tradeable = closes.where(~halted)
        ref_close = close_tradeable.ffill().shift(1)
    else:
        halted = None
        ref_close = closes.shift(1)

    # Effective open: where the open is missing/non-positive, use the
    # last tradeable close (the intraday return then equals the
    # close-to-close return and the overnight return is 0). Count
    # every fallback.
    open_bad = opens.isna() | (opens <= 0)
    eff_open = opens.where(~open_bad, ref_close)
    open_fallback_count = int(open_bad.sum().sum())

    r_close = (closes - ref_close) / ref_close
    r_overnight = (eff_open - ref_close) / ref_close
    r_intra = (closes - eff_open) / eff_open

    if exit_valuation == "next_open":
        contrib = (
            w_cont * r_close.fillna(0.0)
            + w_new * r_intra.fillna(0.0)
            + w_exit * r_overnight.fillna(0.0)
        )
    else:  # "prior_close": the exiting portion earns 0 (as in v2).
        contrib = w_cont * r_close.fillna(0.0) + w_new * r_intra.fillna(0.0)

    halted_symbol_days = 0
    if halt_mask is not None:
        halted_symbol_days = int(halted.sum().sum())
        # A halted position is valued at the last close: no price
        # return that day, whatever the bar prints.
        contrib = contrib.where(~halted, 0.0)

    dividends_credited = 0.0
    div_credit = pd.Series(0.0, index=w.index)
    if dividends is not None:
        div = dividends.reindex(index=w.index, columns=w.columns).fillna(0.0)
        # Yield on the holder's wealth before the ex-date: div per
        # share / last tradeable close before the ex-date. Where that
        # reference close is missing/non-positive, no credit.
        ref = ref_close.where((ref_close.notna()) & (ref_close > 0))
        div_yield = div / ref
        div_credit = (w_prev * div_yield.fillna(0.0)).sum(axis=1)
        dividends_credited = float(div_credit.sum())

    gross = (contrib.sum(axis=1) + div_credit).fillna(0.0)
    info = {
        "halted_symbol_days": halted_symbol_days,
        "dividends_credited": round(dividends_credited, 6),
    }
    return gross, open_fallback_count, info


def run_backtest_v3(
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    signal: pd.DataFrame,
    cfg: BacktestConfig = BacktestConfig(),
    halt_mask: pd.DataFrame | None = None,
    dividends: pd.DataFrame | None = None,
    exit_valuation: str = "next_open",
) -> BacktestResult:
    """Corrected backtest engine (execution version 3).

    opens, closes, signal : DataFrames with the SAME index (dates) and
    columns (symbols). `opens` and `closes` are the open and close
    prices; `signal` is the cross-sectional signal, computed using only
    data up to and including each date (same contract as legacy and v2).

    The signal at day t's close enters at day t+1's OPEN (see the
    module docstring for the exact return rule). Capital is enforced:
    locked holdings are reserved first and new positions are funded
    only from available cash, and every session's row-sum is verified
    against gross_leverage. Costs are per-leg on weight changes, the
    same convention as legacy and v2 — EXCEPT the first entry's cost
    is now charged (v2 dropped it; see the module docstring).

    `exit_valuation` ("next_open" | "prior_close", default
    "next_open"): the registered v3 behaviour is "next_open" — the
    exiting portion earns the overnight return on the exit day, so
    the exit is valued at the next open. "prior_close" reproduces
    v2's exit valuation (the exiting portion earns 0) and exists ONLY
    to isolate the fee effect in the comparison (v3 prior-close vs
    v2 = fee fix only); it is a comparison harness, not a registered
    execution.

    Optional ownership inputs (both default to absent, so a call
    without them behaves as v3 without halts or dividends):
      halt_mask : boolean DataFrame, same index/columns as `closes`.
        True where the symbol cannot trade that day. On a halted day
        the held weight is frozen at the previous day's weight, the
        price return is forced to 0 (valued at the last close), no
        cost is charged, and the exit executes on the next tradable
        day at that day's OPEN. A missing bar is NOT a halt.
      dividends : numeric DataFrame of per-share dividend amounts on
        the EX-DATE row, same index/columns as `closes`. Credited to
        w_prev (the weight held the day before), exactly once on the
        ex-date (see the module docstring). For RAW prices only — do
        NOT combine with dividend-adjusted prices (that would
        double-count the dividend).

    ALL-NaN GUARD: raises ValueError (never returns a plausible-
    looking 0.0000) when the aligned price/signal inputs yield NO
    usable observations — an empty intersection of the signal and
    price dates, all-NaN closes after alignment, or an all-NaN
    signal after alignment. This is the silent failure mode found
    twice (Dec 6 ownership driver + Dec 6 H7 driver).

    Raises NotImplementedError if the path-dependent throttle/halt
    controls or vol_target are set (they are not supported in v3 and
    must not silently fall back to another path).
    """
    if exit_valuation not in ("next_open", "prior_close"):
        raise ValueError(
            f"exit_valuation must be 'next_open' or 'prior_close', got {exit_valuation!r}"
        )
    if cfg.throttle_drawdown_pct is not None or cfg.halt_drawdown_pct is not None:
        raise NotImplementedError(
            "run_backtest_v3 does not support throttle/halt drawdown controls; "
            "none of the experiments rerun under v3 uses them"
        )
    if cfg.vol_target is not None:
        raise NotImplementedError(
            "run_backtest_v3 does not support vol_target"
        )
    # ALL-NaN GUARD (before the index-equality validation, so the
    # error names the alignment failure, not the shape mismatch):
    # fail loudly when the aligned inputs yield NO usable
    # observations. An empty date intersection means the signal and
    # price panels share no dates (a wall-time vs date-normalized
    # index mismatch matches nothing). All-NaN closes or signal
    # means the alignment destroyed the data.
    common_idx = signal.index.intersection(closes.index)
    if len(common_idx) == 0:
        raise ValueError(
            "v3: no usable observations — signal and closes share no dates "
            "(empty intersection; check the date alignment — a wall-time "
            "vs date-normalized index mismatch matches nothing)"
        )
    if closes.isna().all().all():
        raise ValueError(
            "v3: no usable observations — closes are all-NaN after alignment"
        )
    if signal.isna().all().all():
        raise ValueError(
            "v3: no usable observations — signal is all-NaN after alignment"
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
    held_w = _enforce_min_hold_v3(held_w, cfg.min_hold_days, cfg.gross_leverage,
                                  halt_mask=halt_mask)

    # Capital check on EVERY session (raises on any violation).
    capital = _verify_capital(held_w, cfg.gross_leverage)

    gross_ret, open_fallback_count, own_info = _open_close_returns(
        opens, closes, held_w, halt_mask=halt_mask, dividends=dividends,
        exit_valuation=exit_valuation)

    # Transaction costs: pay on the change in weights at each rebalance
    # (same per-leg convention as legacy and v2), with the v3 FEE FIX:
    # fill the NaN first held weight to 0 BEFORE diffing, so the first
    # entry's cost is charged. (v2's held_w.diff().fillna(0.0) drops it
    # — the diff against the NaN first row is NaN -> 0.)
    weight_change = held_w.fillna(0.0).diff().abs().sum(axis=1).fillna(0.0)
    cost = weight_change * (cfg.cost_bps / 1e4)
    net_ret = (gross_ret - cost).dropna()

    equity = (1 + net_ret).cumprod()
    stats = compute_stats(net_ret, weight_change)
    stats["execution_version"] = EXECUTION_VERSION
    stats["exit_valuation"] = exit_valuation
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
