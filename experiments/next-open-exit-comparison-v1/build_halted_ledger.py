"""Halted-replacement cash-and-shares ledger after fees (Dec 6, 2026 follow-up).

Question 2: the halted-$70 + replacement test says "B buys with the $700
proceeds — 14 shares x $50 = $700" and asserts v3 equity 0.697302
(v2 0.997002). This script runs the v3 (and v2) engine on the exact fixture
(importing the test's helpers) and builds a literal cash-and-shares ledger
step by step, AFTER fees, to determine:
  (a) the dollars and shares at each step (Tue entry, Wed halt, Thu
      exit+entry, Fri hold), including the $1.00 Tue entry cost and the
      $1.998 Thu cost (weight change 2.0 x 10bps);
  (b) whether "14 shares" is only a gross-notional illustration, and the
      executable B position after fees;
  (c) whether the executable ledger spends more cash than it has
      (a cash shortfall);
  (d) the second-order difference between the engine's equity ($697.302)
      and the literal ledger, and whether it matters.

Development-only. No engine change, no January adoption, no candidate changes.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

from backtest import BacktestConfig  # noqa: E402
from backtest_v2 import run_backtest_v2  # noqa: E402
from backtest_v3 import run_backtest_v3  # noqa: E402
import test_backtest_v3 as t3  # noqa: E402

OUT_DIR = REPO / "experiments" / "next-open-exit-comparison-v1"


def main() -> int:
    dates, opens, closes = t3._exit_halted_replacement_prices()
    signal = t3._exit_halted_replacement_signal(dates)
    mask = t3._exit_halted_replacement_mask(dates)
    cfg = BacktestConfig(cost_bps=10, long_only=True, max_positions=2,
                         rebalance_every=1, min_hold_days=1)
    v3 = run_backtest_v3(opens, closes, signal, cfg, halt_mask=mask)
    v2 = run_backtest_v2(opens, closes, signal, cfg, halt_mask=mask)
    print("engine v3 equity:", round(float(v3.equity_curve.iloc[-1]), 6))
    print("engine v2 equity:", round(float(v2.equity_curve.iloc[-1]), 6))
    print("v3 daily returns:", [round(float(x), 6) for x in v3.daily_returns])
    print("v3 weights A:", [round(float(x), 4) for x in v3.weights["A"]])
    print("v3 weights B:", [round(float(x), 4) for x in v3.weights["B"]])
    print("v2 daily returns:", [round(float(x), 6) for x in v2.daily_returns])

    # ---- Literal cash-and-shares ledger (v3), starting cash $1,000 ----
    # Tue: buy 10 A @ $100 = $1,000; entry cost 1.0 x 10bps = $1.00.
    # Wed: halted, no trade, no return, no cost.
    # Thu: sell 10 A @ $70 open = $700; cost = weight change 2.0 x 10bps
    #   = 0.002 of the $999.00 equity = $1.998; buy B @ $50 with the rest.
    # Fri: B held flat.
    start_cash = 1000.0
    tue_cost = 1.0 * (10 / 10000) * start_cash          # $1.00
    cash_after_tue = start_cash - 1000.0 - tue_cost      # -$1.00
    equity_after_tue = cash_after_tue + 10 * 100.0       # $999.00
    cash_after_wed = cash_after_tue                      # no trade
    thu_proceeds = 10 * 70.0                             # $700
    cash_after_sale = cash_after_wed + thu_proceeds       # $699.00
    thu_cost = 2.0 * (10 / 10000) * equity_after_tue     # $1.998
    cash_for_b = cash_after_sale - thu_cost               # $697.002
    b_frac = cash_for_b / 50.0                           # 13.94004 shares
    b_whole = int(b_frac)                                # 13 shares
    cash_left_whole = cash_for_b - b_whole * 50.0         # $47.002
    ledger_equity = cash_for_b                            # fully invested, fractional
    engine_equity = float(v3.equity_curve.iloc[-1]) * 1000.0
    second_order = engine_equity - ledger_equity          # $0.30
    # What a literal 14-share purchase would cost vs the cash available.
    cost_14 = 14 * 50.0                                   # $700
    shortfall_14 = cost_14 - cash_for_b                   # $2.998
    # Engine's implied B shares (weight 1.0 x equity / $50).
    engine_b_shares = engine_equity / 50.0                # 13.94604
    # v2 ledger (for contrast): exit at $100, so no exit return.
    v2_thu_proceeds = 10 * 100.0                          # $1,000
    v2_cash_after_sale = cash_after_wed + v2_thu_proceeds  # $999.00
    v2_thu_cost = 2.0 * (10 / 10000) * equity_after_tue    # $1.998
    v2_cash_for_b = v2_cash_after_sale - v2_thu_cost       # $997.002
    v2_engine_equity = float(v2.equity_curve.iloc[-1]) * 1000.0
    v2_diff = v2_engine_equity - v2_cash_for_b             # $0.00

    out = {
        "experiment_id": "next-open-exit-comparison-v1",
        "note": "Halted-replacement cash-and-shares ledger after fees.",
        "notional": 1000.0,
        "cost_bps": 10,
        "engine": {
            "v3_equity": round(engine_equity, 3),
            "v2_equity": round(v2_engine_equity, 3),
            "v3_daily_returns": [round(float(x), 6) for x in v3.daily_returns],
            "v3_weights_A": [round(float(x), 4) for x in v3.weights["A"]],
            "v3_weights_B": [round(float(x), 4) for x in v3.weights["B"]],
        },
        "ledger_v3": {
            "tue_entry_cost": round(tue_cost, 3),
            "cash_after_tue": round(cash_after_tue, 3),
            "equity_after_tue": round(equity_after_tue, 3),
            "cash_after_wed_halted": round(cash_after_wed, 3),
            "thu_proceeds_10x70": round(thu_proceeds, 3),
            "cash_after_sale": round(cash_after_sale, 3),
            "thu_cost_2p0_x_10bps": round(thu_cost, 3),
            "cash_available_for_b": round(cash_for_b, 3),
            "b_shares_fractional": round(b_frac, 5),
            "b_shares_whole": b_whole,
            "cash_left_if_whole_shares": round(cash_left_whole, 3),
            "ledger_equity": round(ledger_equity, 3),
        },
        "fourteen_shares": {
            "is_gross_notional": True,
            "gross_proceeds": 700.0,
            "cost_of_14_shares": cost_14,
            "cash_available_after_fees": round(cash_for_b, 3),
            "shortfall_if_buying_14": round(shortfall_14, 3),
            "executable_b_shares_fractional": round(b_frac, 5),
            "engine_implied_b_shares": round(engine_b_shares, 5),
        },
        "cash_shortfall": {
            "engine_overspends": False,
            "engine_b_position_dollars": round(engine_equity, 3),
            "cash_available_after_fees": round(cash_for_b, 3),
            "explanation": (
                "The engine holds B at weight 1.0, i.e. $697.302 of B "
                "(13.946 shares) — exactly the equity, so it is fundable. "
                "A literal 14-share purchase ($700) would overspend by "
                "$2.998, but the engine does not buy 14 shares; '14 shares' "
                "is a gross-notional illustration in the comments, not the "
                "engine's position. No failing test is warranted for the engine."
            ),
        },
        "second_order": {
            "engine_equity": round(engine_equity, 3),
            "ledger_equity": round(ledger_equity, 3),
            "difference": round(second_order, 3),
            "explanation": (
                "The engine applies the -30% exit return to the equity "
                "($999.00, after the $1.00 entry cost), so its exit loss is "
                "$299.70; the literal dollar loss on the gross position is "
                "30% of $1,000 = $300.00. The $0.30 difference is exactly "
                "30% x the $1.00 entry cost. It is 0.03% of the notional and "
                "does not change the engine or the reported numbers: the "
                "fixture's share counts (10 A, 14 B) are gross-notional "
                "illustrations tied to the $1,000 notional, while the engine "
                "is self-consistent in weight space (position = equity x "
                "weight). In v2 the engine and the ledger agree exactly "
                "($997.002) because the exit return is 0, so no return is "
                "applied to the reduced equity base."
            ),
            "v2_engine_equity": round(v2_engine_equity, 3),
            "v2_ledger_equity": round(v2_cash_for_b, 3),
            "v2_difference": round(v2_diff, 3),
        },
        "conclusion": (
            "No engine change, no reported-number change. '14 shares' (and "
            "'10 shares') are gross-notional illustrations in the test's "
            "comments and the report; they are labelled as such. The "
            "executable B position after fees is 13.94 shares (fractional) "
            "or 13 whole shares + $47.00 cash. The engine does not overspend."
        ),
    }
    print(json.dumps(out, indent=1))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "halted-ledger-v1.json").write_text(json.dumps(out, indent=1))
    print(f"Wrote {OUT_DIR / 'halted-ledger-v1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
