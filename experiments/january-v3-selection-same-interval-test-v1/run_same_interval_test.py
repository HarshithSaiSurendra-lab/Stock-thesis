"""Synthetic test: same-interval stock-selection figure (v3 holding intervals).

January v3 selection same-interval test v1 — DEVELOPMENT ONLY.

This driver builds a SYNTHETIC dataset (invented prices and signals, fictional
year 2030 — no real data, no price cache, no fresh window, no holdout, no
challenger window), runs the v3 engine (`backtest_v3.py`, next-open exit), and
computes the stock-selection figure the SAME-INTERVAL way: picks and sector
peers are compared over the SAME entry, holding, and exit intervals (the
intervals the portfolio actually held, including the next-open entry and the
next-open exit), with an explicit halt convention and costs shown separately.

DESIGN (the point of the test): EVERY symbol — the picks AND the sector peers
— follows the SAME price path (identical open/close returns on every day).
ATS enters after a COMMON overnight gap (+3% on D1, every symbol), so the
portfolio enters at the open and misses that gap. Because picks and peers
earn IDENTICAL returns over IDENTICAL intervals, the gross stock selection
must be ZERO. The missed gap must appear in the TIMING component (Exec),
NOT in Selection.

The driver asserts the computed values match HAND-CALCULATED expected values
(literals below, arithmetic in the note) to 4 decimals, and that the
decomposition (Market + Allocation + Selection + Timing + Costs) CLOSES
exactly against the v3 engine's net log return (gap 0.0000).

Usage:
    python experiments/january-v3-selection-same-interval-test-v1/run_same_interval_test.py

Output: experiments/january-v3-selection-same-interval-test-v1/selection_same_interval_test_v1.json
"""

import json
import sys
from math import log
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backtest_v3 import BacktestConfig, run_backtest_v3

# --------------------------------------------------------------------------
# 1. SYNTHETIC DATA (invented; fictional year 2030; NOT real data)
# --------------------------------------------------------------------------
SYMS = ["A", "B", "C", "D", "E", "F"]
SECTORS = {"TECH": ["A", "B", "C"], "BANK": ["D", "E", "F"]}
SECTOR_OF = {s: sec for sec, syms in SECTORS.items() for s in syms}
DATES = pd.bdate_range("2030-01-02", periods=20)
N = len(DATES)

# COMMON price path — EVERY symbol follows it (identical open/close returns).
# Close-to-close returns r_close[d] (day 0 has no prior close -> NaN).
# Overnight gaps r_overnight[d] (open vs previous close).
# Intraday is implied: (1 + r_close) / (1 + r_overnight) - 1.
#   D1:  overnight +3% (THE COMMON GAP), intraday +1%  -> r_close +4.03%.
#   D2-D8: overnight +1%, intraday 0%                  -> r_close +1%.
#   D9:  overnight 0%, intraday 0%                     -> r_close 0%.
#        D is HALTED on D9 (see below); its printed close is +4% (untradeable).
#   D10-D19: overnight +1%, intraday 0%                -> r_close +1%.
R_CLOSE_COMMON = {
    1: 0.0403,
    2: 0.01, 3: 0.01, 4: 0.01, 5: 0.01, 6: 0.01, 7: 0.01, 8: 0.01,
    9: 0.0,
    10: 0.01, 11: 0.01, 12: 0.01, 13: 0.01, 14: 0.01, 15: 0.01,
    16: 0.01, 17: 0.01, 18: 0.01, 19: 0.01,
}
R_OVERNIGHT_COMMON = {
    1: 0.03,
    2: 0.01, 3: 0.01, 4: 0.01, 5: 0.01, 6: 0.01, 7: 0.01, 8: 0.01,
    9: 0.0,
    10: 0.01, 11: 0.01, 12: 0.01, 13: 0.01, 14: 0.01, 15: 0.01,
    16: 0.01, 17: 0.01, 18: 0.01, 19: 0.01,
}

# Signal (NaN = not selected). Signal known at day t's close is held from
# day t+1 (the engine lags weights by one session; entry at day t+1's open).
# Rotations on D5 and D10 give next-open entries AND next-open exits.
SIGNAL = {}
for d in range(N):
    if d in (0, 1, 2, 3):
        SIGNAL[d] = {"A": 3.0, "B": 2.0}
    elif d in (4, 5, 6, 7, 8):
        SIGNAL[d] = {"C": 3.0, "D": 2.0}
    else:
        SIGNAL[d] = {"E": 3.0, "F": 2.0}

# Halt: D halted on D9 only (index 9, 2030-01-15).
HALT_DAY = 9
HALT_SYMBOL = "D"

CFG = BacktestConfig(
    cost_bps=10.0, long_only=True, max_positions=2, gross_leverage=1.0,
    rebalance_every=1, min_hold_days=1,
)

# Expected held weights (verified from the engine in the prototype run).
EXPECTED_WEIGHTS = {
    0: {}, 1: {"A": 0.5, "B": 0.5}, 2: {"A": 0.5, "B": 0.5},
    3: {"A": 0.5, "B": 0.5}, 4: {"A": 0.5, "B": 0.5},
    5: {"C": 0.5, "D": 0.5}, 6: {"C": 0.5, "D": 0.5},
    7: {"C": 0.5, "D": 0.5}, 8: {"C": 0.5, "D": 0.5},
    9: {"C": 0.5, "D": 0.5},  # D halted on D9; weight unchanged (no rotation)
    10: {"E": 0.5, "F": 0.5}, 11: {"E": 0.5, "F": 0.5},
    12: {"E": 0.5, "F": 0.5}, 13: {"E": 0.5, "F": 0.5},
    14: {"E": 0.5, "F": 0.5}, 15: {"E": 0.5, "F": 0.5},
    16: {"E": 0.5, "F": 0.5}, 17: {"E": 0.5, "F": 0.5},
    18: {"E": 0.5, "F": 0.5}, 19: {"E": 0.5, "F": 0.5},
}
# Expected engine gross returns at 0 bps (hand-derived from the leg structure;
# verified against the engine in the prototype run).
# D1: A/B enter at the open, intraday only (+1% each) -> +1%.
# D5: A/B exit (overnight +1% each), C/D enter (intraday 0%) -> +1%.
# D9: C continues (0%), D halted (0%) -> 0%.
# D10: C exits (overnight +1%), D exits (reopen +1% from C[D8]),
#      E/F enter (intraday 0%) -> +1%.
# Every other held day: all continuing, all +1% -> +1%. D0 = 0.
EXPECTED_GROSS = [0.0, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.0,
                  0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01, 0.01]

# Holding intervals (entry day open -> exit day open, or window-end close).
# Derived from EXPECTED_WEIGHTS; the driver verifies the engine's weights
# match before using them.
#   (entry_day, exit_day, exit_is_open, {symbol: weight})
INTERVALS = [
    (1, 5, True, {"A": 0.5, "B": 0.5}),
    (5, 10, True, {"C": 0.5, "D": 0.5}),
    (10, 19, False, {"E": 0.5, "F": 0.5}),  # held through the window end
]

# --------------------------------------------------------------------------
# 2. HAND-CALCULATED EXPECTED TOTALS (log space; arithmetic in the note)
#    Rounded to 4 decimals; the driver asserts to 4 decimals.
# --------------------------------------------------------------------------
EXPECTED = {
    "market": 0.2087,
    "allocation": 0.0,
    "selection_same_interval_gross": 0.0,
    "timing": -0.0296,
    "missed_gap": -0.0296,  # -ln(1.03), the +3% common overnight gap on D1
    "costs": -0.0050,
    "net_log_return": 0.1742,
    "gross_log_return": 0.1791,
    # The EXISTING figure: portfolio gross return MINUS the close-to-close
    # sector benchmark. It is Timing + Selection (here: Timing only).
    "existing_figure_gross": -0.0296,
    "selection_net": -0.0050,  # gross selection (0) + costs (-0.0050)
}
TOL = 5e-5  # 4-decimal agreement


def build_prices():
    """Build opens/closes from the COMMON return tables. All levels start
    at 100. Every symbol follows the common path — then D's D9 close is
    overridden to the PRINTED (+4%) value, which is untradeable and must be
    excluded by the engine (halt mask) and by every benchmark (halt
    convention). D's D10 open/close stay on the common path (the reopen
    open, from the last tradeable close C[D8])."""
    closes = pd.DataFrame(index=DATES, columns=SYMS, dtype=float)
    opens = pd.DataFrame(index=DATES, columns=SYMS, dtype=float)
    for s in SYMS:
        closes.iat[0, closes.columns.get_loc(s)] = 100.0
        opens.iat[0, opens.columns.get_loc(s)] = 100.0
    for d in range(1, N):
        for s in SYMS:
            prev_close = closes.iat[d - 1, closes.columns.get_loc(s)]
            opens.iat[d, opens.columns.get_loc(s)] = (
                prev_close * (1.0 + R_OVERNIGHT_COMMON[d]))
            closes.iat[d, closes.columns.get_loc(s)] = (
                prev_close * (1.0 + R_CLOSE_COMMON[d]))
    # HALT OVERRIDE: D's printed close on D9 is +4% from C[D8] (untradeable).
    # Everything else about D stays on the common path, so D's D10 open is
    # the common (reopen) open = 1.01 x C[D8], and D's D10 close is common.
    closes.iat[HALT_DAY, closes.columns.get_loc(HALT_SYMBOL)] = (
        closes.iat[HALT_DAY - 1, closes.columns.get_loc(HALT_SYMBOL)] * 1.04)
    return opens, closes


def build_signal():
    sig = pd.DataFrame(index=DATES, columns=SYMS, dtype=float)
    for d in range(N):
        for s, v in SIGNAL[d].items():
            sig.iat[d, sig.columns.get_loc(s)] = v
    return sig


def build_halt_mask():
    halt = pd.DataFrame(False, index=DATES, columns=SYMS)
    halt.iat[HALT_DAY, halt.columns.get_loc(HALT_SYMBOL)] = True
    return halt


def benchmark_returns(closes):
    """Close-to-close benchmark returns WITH the halt convention applied.

    A halted day's printed close is untradeable and excluded: the halted
    symbol is dropped from the benchmark averages on the halted day (D9)
    AND on the reopen day (D10), because D's D10 close-to-close return in
    the price frame spans the printed close (-2.88%) and is an artifact, not
    a tradeable return. Every other symbol/day uses the price frame.
    Returns (ew_log, sector_log, s_log): per-day log Market, per-sector log
    returns, and the sector-matched log benchmark S."""
    simple = closes / closes.shift(1) - 1.0
    # Exclude the halted symbol on the halted day and the reopen day.
    simple.loc[DATES[HALT_DAY], HALT_SYMBOL] = np.nan
    simple.loc[DATES[HALT_DAY + 1], HALT_SYMBOL] = np.nan
    ew_simple = simple.mean(axis=1)
    sec_simple = {sec: simple[syms].mean(axis=1)
                  for sec, syms in SECTORS.items()}
    return np.log1p(ew_simple.fillna(0.0)), sec_simple


def same_interval_selection(opens, closes):
    """Same-interval stock selection, computed at the HOLDING-INTERVAL level.

    For each holding interval (entry open -> exit open, or window-end close):
    pick return = log(exit price / entry price) for each held symbol;
    peer return = the same log ratio averaged over the OTHER symbols in the
    pick's sector. Selection for the interval = sum over picks of
    weight x (pick return - peer return). All prices are TRADEABLE prices:
    D's exit open on D10 is the reopen open (common open), never the halted
    print. Returns per-interval selection and the total."""
    per_interval = []
    total = 0.0
    for (entry_day, exit_day, exit_is_open, weights) in INTERVALS:
        sel = 0.0
        detail = {}
        for s, w in weights.items():
            entry_px = float(opens.iat[entry_day, opens.columns.get_loc(s)])
            if exit_is_open:
                exit_px = float(opens.iat[exit_day, opens.columns.get_loc(s)])
            else:
                exit_px = float(closes.iat[exit_day, closes.columns.get_loc(s)])
            pick_ret = log(exit_px / entry_px)
            peers = [p for p in SECTORS[SECTOR_OF[s]] if p != s]
            peer_rets = []
            for p in peers:
                p_entry = float(opens.iat[entry_day, opens.columns.get_loc(p)])
                if exit_is_open:
                    p_exit = float(opens.iat[exit_day, opens.columns.get_loc(p)])
                else:
                    p_exit = float(closes.iat[exit_day, closes.columns.get_loc(p)])
                peer_rets.append(log(p_exit / p_entry))
            peer_ret = float(np.mean(peer_rets))
            sel += w * (pick_ret - peer_ret)
            detail[s] = {
                "weight": w, "pick_log_return": round(pick_ret, 6),
                "peer_log_return": round(peer_ret, 6),
                "contribution": round(w * (pick_ret - peer_ret), 9),
            }
        per_interval.append({
            "entry_day": entry_day, "exit_day": exit_day,
            "exit_is_open": exit_is_open,
            "symbols": detail, "selection": round(sel, 9),
        })
        total += sel
    return per_interval, total


def main():
    opens, closes = build_prices()
    sig = build_signal()
    halt = build_halt_mask()

    res_net = run_backtest_v3(opens, closes, sig, CFG, halt_mask=halt)
    cfg0 = BacktestConfig(
        cost_bps=0.0, long_only=True, max_positions=2, gross_leverage=1.0,
        rebalance_every=1, min_hold_days=1)
    res_gross = run_backtest_v3(opens, closes, sig, cfg0, halt_mask=halt)

    # --- engine identity / safety checks --------------------------------
    assert res_net.stats["execution_version"] == "v3"
    assert res_net.stats["exit_valuation"] == "next_open"
    assert res_net.stats["halted_symbol_days"] == 1
    assert res_net.stats["open_fallback_count"] == 0
    assert res_net.stats["capital_check"]["n_days_over_budget"] == 0
    assert float(res_net.weights.fillna(0.0).sum(axis=1).max()) <= 1.0 + 1e-12

    # --- held weights match the expected (hand-derived) table ------------
    w = res_net.weights.fillna(0.0)
    for d in range(N):
        for s in SYMS:
            got = float(w.iat[d, w.columns.get_loc(s)])
            exp = EXPECTED_WEIGHTS[d].get(s, 0.0)
            assert abs(got - exp) < 1e-12, (
                f"weight mismatch D{d} {s}: got {got}, expected {exp}")

    # --- engine gross returns match the hand-derived leg structure --------
    gross = res_gross.daily_returns.fillna(0.0)
    for d in range(N):
        assert abs(float(gross.iloc[d]) - EXPECTED_GROSS[d]) < 1e-12, (
            f"gross mismatch D{d}: got {float(gross.iloc[d])}, "
            f"expected {EXPECTED_GROSS[d]}")

    # --- halt behaviour: the engine excludes D's phantom +4% on D9 -------
    # D9 gross is 0.0 = 0.5x(0% C) + 0.5x(0 D halted). If D's +4% print were
    # credited, gross would be 0.5x0.04 = 0.02.
    assert abs(float(gross.iloc[9]) - 0.0) < 1e-12
    # D10 gross is 0.01 = 0.5x(+1% C exit) + 0.5x(+1% D exit from C[D8]).
    # If the exit were valued from the halted print C[D9], D's leg would be
    # (1.01/1.04)-1 = -2.88% and gross would be 0.5x0.01 + 0.5x(-0.0288) = -0.0094.
    assert abs(float(gross.iloc[10]) - 0.01) < 1e-12

    net = res_net.daily_returns.fillna(0.0)
    net_log = float(np.log(res_net.equity_curve.iloc[-1]))
    gross_log = float(np.log(res_gross.equity_curve.iloc[-1]))

    # --- close-to-close sector benchmark S (halt convention applied) -------
    ew_log, sec_simple = benchmark_returns(closes)
    # Sector-matched simple benchmark: same sector weights, sector average.
    # (Recompute S in simple space, then take the log — the sector average is
    # a simple mean, and the portfolio's sector weights are simple weights.)
    s_simple = pd.Series(0.0, index=DATES)
    for sec, syms in SECTORS.items():
        w_sec = w[syms].sum(axis=1)
        s_simple = s_simple + w_sec * sec_simple[sec].fillna(0.0)
    s_log = np.log1p(s_simple.fillna(0.0))
    market_total = float(ew_log.sum())
    s_total = float(s_log.sum())
    allocation_total = s_total - market_total

    # --- same-interval selection (interval level) -------------------------
    per_interval, selection_total = same_interval_selection(opens, closes)

    # --- timing = portfolio forward return - benchmark - selection ---------
    timing_total = gross_log - s_total - selection_total
    costs_total = net_log - gross_log
    missed_gap = -log(1.03)  # the +3% common overnight gap on D1

    # --- existing figure: portfolio gross - close-to-close benchmark -------
    existing_figure = gross_log - s_total  # = Timing + Selection

    # --- decomposition closes exactly ------------------------------------
    decomp_total = (market_total + allocation_total + selection_total
                    + timing_total + costs_total)
    gap = decomp_total - net_log

    # --- assert against the hand-calculated literals (4 decimals) ---------
    def chk(name, got, exp):
        assert abs(got - exp) < TOL, (
            f"{name}: computed {got:.6f} != hand-calculated {exp} "
            f"(diff {got - exp:.6f})")

    chk("market", market_total, EXPECTED["market"])
    chk("allocation", allocation_total, EXPECTED["allocation"])
    chk("selection_same_interval_gross", selection_total,
        EXPECTED["selection_same_interval_gross"])
    chk("timing", timing_total, EXPECTED["timing"])
    chk("missed_gap", missed_gap, EXPECTED["missed_gap"])
    chk("costs", costs_total, EXPECTED["costs"])
    chk("net_log_return", net_log, EXPECTED["net_log_return"])
    chk("gross_log_return", gross_log, EXPECTED["gross_log_return"])
    chk("existing_figure_gross", existing_figure,
        EXPECTED["existing_figure_gross"])
    chk("selection_net", selection_total + costs_total,
        EXPECTED["selection_net"])
    # THE assertions: Selection is zero; Timing IS the missed gap.
    assert abs(selection_total) < 1e-9, (
        f"same-interval selection is not zero: {selection_total}")
    assert abs(timing_total - missed_gap) < 1e-9, (
        f"timing {timing_total:.6f} != missed gap {missed_gap:.6f}")
    # The existing figure is entirely timing (Selection = 0).
    assert abs(existing_figure - timing_total) < 1e-9
    # The decomposition closes exactly.
    assert abs(gap) < 1e-9, f"decomposition gap {gap}"
    # Every interval's selection is individually zero.
    for iv in per_interval:
        assert abs(iv["selection"]) < 1e-9, (
            f"interval {iv['entry_day']}->{iv['exit_day']} selection "
            f"is not zero: {iv['selection']}")

    out = {
        "check": "january-v3-selection-same-interval-test-v1",
        "synthetic": True,
        "universe": SYMS,
        "sectors": SECTORS,
        "n_sessions": N,
        "dates": [str(d.date()) for d in DATES],
        "engine": {
            "execution_version": res_net.stats["execution_version"],
            "exit_valuation": res_net.stats["exit_valuation"],
            "cost_bps": 10.0,
            "max_positions": 2,
            "rebalance_every": 1,
            "min_hold_days": 1,
        },
        "halt": {
            "symbol": HALT_SYMBOL,
            "date": str(DATES[HALT_DAY].date()),
            "halted_symbol_days": int(res_net.stats["halted_symbol_days"]),
            "convention": (
                "A halted day's printed close is untradeable and excluded "
                "from the portfolio return, the peer returns, and all "
                "benchmarks. A position entered or exited at a reopen uses "
                "the reopen open (from the last tradeable close), not the "
                "halted print. The halted symbol is excluded from benchmark "
                "averages on the halted day and on the reopen day (its "
                "close-to-close return then spans the print and is an "
                "artifact)."
            ),
        },
        "common_gap": {
            "day": 1,
            "date": str(DATES[1].date()),
            "overnight_gap": 0.03,
            "missed_gap_log": round(missed_gap, 6),
        },
        "capital_check": res_net.stats["capital_check"],
        "open_fallback_count": int(res_net.stats["open_fallback_count"]),
        "gross_log_return": round(gross_log, 6),
        "net_log_return": round(net_log, 6),
        "decomposition": {
            "market": round(market_total, 6),
            "allocation": round(allocation_total, 6),
            "selection_same_interval_gross": round(selection_total, 6),
            "timing": round(timing_total, 6),
            "costs": round(costs_total, 6),
            "total": round(decomp_total, 6),
            "gap_vs_engine_net_log": round(gap, 9),
        },
        "selection_figure": {
            "gross": round(selection_total, 6),
            "costs": round(costs_total, 6),
            "net": round(selection_total + costs_total, 6),
        },
        "existing_figure": {
            "label": "portfolio return versus close-to-close sector benchmark",
            "gross_log": round(existing_figure, 6),
            "equals_timing_plus_selection": True,
            "is_isolated_stock_picking_skill": False,
        },
        "intervals": per_interval,
        "hand_calculated": EXPECTED,
        "assertions_passed": True,
    }
    out_path = Path(__file__).resolve().parent / "selection_same_interval_test_v1.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(json.dumps({
        "decomposition": out["decomposition"],
        "selection_figure": out["selection_figure"],
        "existing_figure": out["existing_figure"],
        "net_log_return": out["net_log_return"],
        "assertions_passed": True,
    }, indent=2))
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
