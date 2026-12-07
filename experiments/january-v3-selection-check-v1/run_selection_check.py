"""Synthetic check: selection decomposition on v3's actual holding intervals.

January v3 selection check v1 — DEVELOPMENT ONLY.

This driver builds a SYNTHETIC dataset (invented prices and signals, fictional
year 2030 — no real data, no price cache, no fresh window, no holdout, no
challenger window), runs the v3 engine (`backtest_v3.py`, next-open exit), and
computes the Brinson decomposition (Market, Allocation, Selection) TWO ways:

  (A) FORWARD-ALIGNED — on v3's actual holding intervals. Weights held on day
      t are credited with the return the engine actually credits:
      continuing portion = close-to-close, newly-entered portion = intraday
      only, exiting portion = overnight return to the exit day's open.
      This is the method the January read will use.
  (B) CLOSE-TO-CLOSE (Brinson calendar) — weights held on day t are paired
      with the full close-to-close return of day t. This is the approximation
      that must be explicitly LABELED as such if it is ever used instead.

The driver asserts the computed values match HAND-CALCULATED expected values
(literals below, arithmetic in the note) to 4 decimals, and that the
forward-aligned decomposition CLOSES exactly (gap 0.0000).

Usage:
    python experiments/january-v3-selection-check-v1/run_selection_check.py

Output: experiments/january-v3-selection-check-v1/selection_check_v1.json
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

# Close-to-close returns r_close[s, d] (day 0 has no prior close -> NaN).
# Overnight gaps r_overnight[s, d] (open vs previous close).
# Intraday is implied: (1 + r_close) / (1 + r_overnight) - 1.
R_CLOSE = {
    1: {"A": 0.0506, "B": 0.0302, "C": 0.02, "D": 0.02, "E": 0.02, "F": 0.02},
    2: {s: 0.01 for s in SYMS}, 3: {s: 0.01 for s in SYMS},
    4: {"A": -0.01, "B": -0.01, "C": 0.0494, "D": -0.01, "E": -0.01, "F": -0.01},
    5: {s: 0.01 for s in SYMS}, 6: {s: 0.01 for s in SYMS},
    7: {s: 0.01 for s in SYMS}, 8: {s: 0.01 for s in SYMS},
    # D9: D is HALTED. Its printed close moves +4% (untradeable); the engine
    # must exclude that move (contribution forced to 0). E enters +4% intraday.
    9: {"A": 0.01, "B": 0.01, "C": 0.01, "D": 0.04, "E": 0.0504, "F": 0.01},
    # D10: D exits at the open, valued from the LAST TRADEABLE close C[D8]
    # (+2%), NOT from the halted print C[D9] (which would give -1.92%).
    10: {"A": 0.0, "B": 0.0, "C": 0.0, "D": 0.01, "E": 0.02, "F": 0.0},
    11: {s: 0.01 for s in SYMS}, 12: {s: 0.01 for s in SYMS},
    13: {s: 0.01 for s in SYMS}, 14: {s: 0.01 for s in SYMS},
    15: {s: 0.01 for s in SYMS},
    16: {"A": 0.0302, "B": 0.01, "C": 0.0302, "D": 0.01, "E": 0.01, "F": 0.01},
    17: {s: 0.01 for s in SYMS}, 18: {s: 0.01 for s in SYMS},
    19: {s: 0.01 for s in SYMS},
}
R_OVERNIGHT = {
    1: {s: 0.02 for s in SYMS},
    2: {s: 0.0 for s in SYMS}, 3: {s: 0.0 for s in SYMS},
    4: {s: -0.01 for s in SYMS},
    5: {s: 0.0 for s in SYMS}, 6: {s: 0.0 for s in SYMS},
    7: {s: 0.0 for s in SYMS}, 8: {s: 0.0 for s in SYMS},
    9: {"A": 0.01, "B": 0.01, "C": 0.01, "D": 0.0, "E": 0.01, "F": 0.01},
    10: {"A": 0.0, "B": 0.0, "C": 0.0, "D": 0.02, "E": 0.0, "F": 0.0},
    11: {s: 0.0 for s in SYMS}, 12: {s: 0.0 for s in SYMS},
    13: {s: 0.0 for s in SYMS}, 14: {s: 0.0 for s in SYMS},
    15: {s: 0.0 for s in SYMS},
    16: {s: 0.01 for s in SYMS},
    17: {s: 0.0 for s in SYMS}, 18: {s: 0.0 for s in SYMS},
    19: {s: 0.0 for s in SYMS},
}

# Signal (NaN = not selected). Signal known at day t's close is held from
# day t+1 (the engine lags weights by one session; entry at day t+1's open).
SIGNAL = {}
for d in range(N):
    if d in (0, 1, 2):
        SIGNAL[d] = {"A": 3.0, "B": 2.0}
    elif d in (3, 4, 5, 6, 7):
        SIGNAL[d] = {"C": 3.0, "D": 2.0}
    elif d in (8, 9, 10, 11, 12, 13, 14):
        SIGNAL[d] = {"E": 3.0, "F": 2.0}
    else:
        SIGNAL[d] = {"A": 3.0, "C": 2.0}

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
    3: {"A": 0.5, "B": 0.5},
    4: {"C": 0.5, "D": 0.5}, 5: {"C": 0.5, "D": 0.5},
    6: {"C": 0.5, "D": 0.5}, 7: {"C": 0.5, "D": 0.5},
    8: {"C": 0.5, "D": 0.5},
    9: {"D": 0.5, "E": 0.25, "F": 0.25},  # D frozen by the halt; E/F scaled down
    10: {"E": 0.5, "F": 0.5}, 11: {"E": 0.5, "F": 0.5},
    12: {"E": 0.5, "F": 0.5}, 13: {"E": 0.5, "F": 0.5},
    14: {"E": 0.5, "F": 0.5}, 15: {"E": 0.5, "F": 0.5},
    16: {"A": 0.5, "C": 0.5}, 17: {"A": 0.5, "C": 0.5},
    18: {"A": 0.5, "C": 0.5}, 19: {"A": 0.5, "C": 0.5},
}
# Expected engine gross returns at 0 bps (hand-derived from the leg structure;
# verified against the engine in the prototype run).
EXPECTED_GROSS = [0.0, 0.02, 0.01, 0.01, 0.02, 0.01, 0.01, 0.01, 0.01, 0.015,
                  0.02, 0.01, 0.01, 0.01, 0.01, 0.01, 0.03, 0.01, 0.01, 0.01]

# --------------------------------------------------------------------------
# 2. HAND-CALCULATED EXPECTED TOTALS (log space; arithmetic in the note)
#    Computed independently from the return tables + weight table (see note
#    section 4). Rounded to 4 decimals; the driver asserts to 4 decimals.
# --------------------------------------------------------------------------
EXPECTED = {
    "market": 0.2087,
    "allocation": 0.0296,
    "selection_forward": 0.0048,
    "selection_close_to_close": 0.0343,
    "exec": -0.0295,
    "costs": -0.0069,
    "net_log_return": 0.2363,
    "gross_log_return": 0.2432,
    # Boundary-day effect: forward Selection MINUS close-to-close Selection.
    "boundary_day_effect_log": -0.0295,
    "boundary_day_effect_simple_pp": -2.90,
}
TOL = 5e-5  # 4-decimal agreement


def build_prices():
    """Build opens/closes from the return tables. All levels start at 100."""
    closes = pd.DataFrame(index=DATES, columns=SYMS, dtype=float)
    opens = pd.DataFrame(index=DATES, columns=SYMS, dtype=float)
    for s in SYMS:
        closes.iat[0, closes.columns.get_loc(s)] = 100.0
        opens.iat[0, opens.columns.get_loc(s)] = 100.0
    for d in range(1, N):
        for s in SYMS:
            prev_close = closes.iat[d - 1, closes.columns.get_loc(s)]
            opens.iat[d, opens.columns.get_loc(s)] = (
                prev_close * (1.0 + R_OVERNIGHT[d][s]))
            closes.iat[d, closes.columns.get_loc(s)] = (
                prev_close * (1.0 + R_CLOSE[d][s]))
    # HALT OVERRIDE: D's D10 open is the exit price, measured from the LAST
    # TRADEABLE close (C[D8]), not from the halted day's printed close (C[D9]).
    opens.iat[10, opens.columns.get_loc("D")] = (
        closes.iat[8, closes.columns.get_loc("D")] * 1.02)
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


def brinson(closes, weights, gross, net):
    """Brinson decomposition in log space (log of simple means).

    ALIGNMENT RULE (stated before computing):
      Forward alignment — weights held on day t are credited with the return
      the v3 engine actually credits on day t: the engine's gross return
      (0 bps) for Selection, and the engine's net return (10 bps) for Costs.
      Market and Allocation use the day-t close-to-close returns (the market
      basket and the sector-matched basket are calendar-day returns).
      Close-to-close alignment — weights held on day t are paired with the
      FULL close-to-close return of day t (R_cc), including the overnight leg
      a next-open entrant never earns and the halted symbol's untradeable
      printed move. The difference between the two Selections is the Exec
      term, i.e. the boundary-day effect.
    """
    simple = closes / closes.shift(1) - 1.0  # close-to-close simple returns
    ew_ret = simple.mean(axis=1)             # market basket simple return
    sec_ret = {sec: simple[syms].mean(axis=1)
               for sec, syms in SECTORS.items()}

    w = weights.fillna(0.0)
    # Sector-matched simple return: same sector weights, sector average inside.
    s_simple = pd.Series(0.0, index=DATES)
    for sec, syms in SECTORS.items():
        w_sec = w[syms].sum(axis=1)
        s_simple = s_simple + w_sec * sec_ret[sec]
    # Close-to-close portfolio simple return (weights x day-t returns).
    r_cc_simple = (w * simple).sum(axis=1)

    g = gross.fillna(0.0)
    n = net.fillna(0.0)
    m = np.log1p(ew_ret.fillna(0.0))
    s_log = np.log1p(s_simple.fillna(0.0))
    rcc_log = np.log1p(r_cc_simple.fillna(0.0))
    g_log = np.log1p(g)
    n_log = np.log1p(n)

    market = m
    allocation = s_log - m
    selection_fwd = g_log - s_log
    selection_cc = rcc_log - s_log
    exec_term = g_log - rcc_log
    costs = n_log - g_log

    per_day = pd.DataFrame({
        "market": market, "allocation": allocation,
        "selection_forward": selection_fwd,
        "selection_close_to_close": selection_cc,
        "exec": exec_term, "costs": costs,
        "gross": g, "net": n, "r_cc_simple": r_cc_simple.fillna(0.0),
        "s_simple": s_simple.fillna(0.0),
    }, index=DATES)
    totals = {
        "market": float(market.sum()),
        "allocation": float(allocation.sum()),
        "selection_forward": float(selection_fwd.sum()),
        "selection_close_to_close": float(selection_cc.sum()),
        "exec": float(exec_term.sum()),
        "costs": float(costs.sum()),
    }
    return per_day, totals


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
    # D9 gross 0.015 = 0.5x(+1% C exit) + 0 (D halted) + 0.25x(+4% E entry).
    # If D's +4% print were credited, gross would be 0.015 + 0.5x0.04 = 0.035.
    assert abs(float(gross.iloc[9]) - 0.015) < 1e-12
    # D10 gross 0.02 = 0.5x(+2% D exit from C[D8]) + 0.25x(+2% E) + 0.25x(+2% E).
    # If the exit were valued from the halted print C[D9], D's leg would be
    # (1.02/1.04)-1 = -1.92% and gross would be 0.0004, not 0.02.
    assert abs(float(gross.iloc[10]) - 0.02) < 1e-12

    net = res_net.daily_returns.fillna(0.0)
    per_day, totals = brinson(closes, res_net.weights, gross, net)

    net_log = float(np.log(res_net.equity_curve.iloc[-1]))
    gross_log = float(np.log(res_gross.equity_curve.iloc[-1]))

    # --- forward decomposition closes exactly ----------------------------
    fwd_total = (totals["market"] + totals["allocation"]
                 + totals["selection_forward"] + totals["costs"])
    fwd_gap = fwd_total - net_log
    # --- close-to-close decomposition closes exactly ---------------------
    cc_total = (totals["market"] + totals["allocation"]
                + totals["selection_close_to_close"] + totals["exec"]
                + totals["costs"])
    cc_gap = cc_total - net_log

    boundary_log = totals["selection_forward"] - totals["selection_close_to_close"]
    boundary_pp = 100.0 * (np.exp(boundary_log) - 1.0)

    # --- assert against the hand-calculated literals (4 decimals) ---------
    def chk(name, got, exp):
        assert abs(got - exp) < TOL, (
            f"{name}: computed {got:.6f} != hand-calculated {exp} "
            f"(diff {got - exp:.6f})")

    chk("market", totals["market"], EXPECTED["market"])
    chk("allocation", totals["allocation"], EXPECTED["allocation"])
    chk("selection_forward", totals["selection_forward"],
        EXPECTED["selection_forward"])
    chk("selection_close_to_close", totals["selection_close_to_close"],
        EXPECTED["selection_close_to_close"])
    chk("exec", totals["exec"], EXPECTED["exec"])
    chk("costs", totals["costs"], EXPECTED["costs"])
    chk("net_log_return", net_log, EXPECTED["net_log_return"])
    chk("gross_log_return", gross_log, EXPECTED["gross_log_return"])
    chk("boundary_day_effect_log", boundary_log,
        EXPECTED["boundary_day_effect_log"])
    assert abs(boundary_pp - EXPECTED["boundary_day_effect_simple_pp"]) < 0.05, (
        f"boundary pp: {boundary_pp:.2f} != "
        f"{EXPECTED['boundary_day_effect_simple_pp']}")
    # Exec IS the boundary-day effect (forward Selection - cc Selection).
    assert abs(boundary_log - totals["exec"]) < 1e-12
    # Both decompositions close exactly.
    assert abs(fwd_gap) < 1e-9, f"forward gap {fwd_gap}"
    assert abs(cc_gap) < 1e-9, f"close-to-close gap {cc_gap}"

    out = {
        "check": "january-v3-selection-check-v1",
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
        },
        "capital_check": res_net.stats["capital_check"],
        "open_fallback_count": int(res_net.stats["open_fallback_count"]),
        "gross_log_return": round(gross_log, 6),
        "net_log_return": round(net_log, 6),
        "forward": {
            "market": round(totals["market"], 6),
            "allocation": round(totals["allocation"], 6),
            "selection": round(totals["selection_forward"], 6),
            "costs": round(totals["costs"], 6),
            "total": round(fwd_total, 6),
            "gap_vs_engine_net_log": round(fwd_gap, 9),
        },
        "close_to_close": {
            "market": round(totals["market"], 6),
            "allocation": round(totals["allocation"], 6),
            "selection": round(totals["selection_close_to_close"], 6),
            "exec": round(totals["exec"], 6),
            "costs": round(totals["costs"], 6),
            "total": round(cc_total, 6),
            "gap_vs_engine_net_log": round(cc_gap, 9),
        },
        "boundary_day_effect": {
            "selection_forward_minus_close_to_close_log": round(boundary_log, 6),
            "selection_forward_minus_close_to_close_simple_pp": round(boundary_pp, 2),
            "equals_exec_log": True,
        },
        "hand_calculated": EXPECTED,
        "assertions_passed": True,
        "per_day": [
            {
                "day": d,
                "date": str(DATES[d].date()),
                "market": round(float(per_day["market"].iloc[d]), 6),
                "allocation": round(float(per_day["allocation"].iloc[d]), 6),
                "selection_forward": round(float(per_day["selection_forward"].iloc[d]), 6),
                "selection_close_to_close": round(float(per_day["selection_close_to_close"].iloc[d]), 6),
                "exec": round(float(per_day["exec"].iloc[d]), 6),
                "costs": round(float(per_day["costs"].iloc[d]), 6),
                "gross": round(float(per_day["gross"].iloc[d]), 6),
                "net": round(float(per_day["net"].iloc[d]), 6),
                "weights": {s: float(w.iat[d, w.columns.get_loc(s)])
                            for s in SYMS if w.iat[d, w.columns.get_loc(s)] > 0},
            }
            for d in range(N)
        ],
    }
    out_path = Path(__file__).resolve().parent / "selection_check_v1.json"
    out_path.write_text(json.dumps(out, indent=2))
    print(json.dumps({
        "forward": out["forward"], "close_to_close": out["close_to_close"],
        "boundary_day_effect": out["boundary_day_effect"],
        "net_log_return": out["net_log_return"],
        "assertions_passed": True,
    }, indent=2))
    print(f"Wrote {out_path}")


if __name__ == "__main__":
    main()
