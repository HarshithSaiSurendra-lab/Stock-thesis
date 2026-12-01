"""Guardian limit_price validation (the limit-key fix).

The Guardian's price-sanity check used to read the "limit" key, but
strategy-shaped orders carry the limit under "limit_price" — so the
check fell back to last_price and passed trivially. The fix validates
the EXACT limit_price the broker adapter will receive
(broker_alpaca._rest_order_payload sends str(order["limit_price"])).

Every blocked case asserts ZERO broker submission attempts, using a
counting fake broker and the real call path (validate_order, then
guardian.submit only when validate passes). The 5% cap is unchanged
and is a strict `>` comparison: a deviation of exactly 5.00% passes.

The one-shot 0.95x-midpoint rule (rounded down to the cent) is also
checked against the fixed Guardian: the rounded price usually lands
just over the 5% cap, so it blocks — that is the correct outcome,
and the user decides whether to reschedule the paper attempt.
"""

import sys
import time
from decimal import Decimal
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

from guardian import Guardian, GuardianConfig
from run_one_shot_execution_test import compute_limit_price

EQUITY = 100_000.0
CAP = 0.05  # GuardianConfig.max_price_deviation_pct (unchanged)


class _CountingBroker:
    """Fake broker that counts every submission attempt."""

    def __init__(self):
        self.calls = []

    def place(self, order):
        self.calls.append(dict(order))
        return {"id": "fake-0001", "status": "submitted"}


@pytest.fixture
def _guardian(tmp_path):
    """A fresh Guardian with all state paths in tmp_path."""
    cfg = GuardianConfig(
        state_path=str(tmp_path / "guardian_state.json"),
        kill_switch_path=str(tmp_path / "KILL_SWITCH"),
        alert_log_path=str(tmp_path / "alerts.log"),
    )
    g = Guardian(
        cfg,
        get_account=lambda: {"equity": EQUITY},
        last_data_ts=lambda: time.time(),
    )
    g.start_day()
    return g


def _attempt(g, broker, order, last_price, equity=EQUITY, positions=None):
    """Mirror the real call path: validate, then submit ONLY when
    validate passes. Returns (ok, reason, result)."""
    ok, reason = g.validate_order(
        order, last_price, equity, positions or {})
    if not ok:
        return False, reason, None
    result = g.submit(order, broker.place)
    return True, reason, result


def _limit_order(limit_price, symbol="F", side="buy", qty=1):
    return {
        "symbol": symbol,
        "side": side,
        "qty": qty,
        "order_type": "limit",
        "limit_price": limit_price,
    }


def test_limit_price_in_range_passes_and_submits_once(_guardian):
    """In-range: limit 11.50 vs last 12.00 (dev 4.167% < 5%) passes
    and the order proceeds to the broker exactly once."""
    broker = _CountingBroker()
    order = _limit_order(11.50)
    ok, reason, result = _attempt(_guardian, broker, order, 12.00)
    assert ok, reason
    assert result is not None
    assert len(broker.calls) == 1
    # The broker receives the EXACT limit_price from the order dict.
    assert broker.calls[0]["limit_price"] == 11.50


def test_limit_price_beyond_cap_blocks_zero_submissions(_guardian):
    """Beyond the cap: limit 11.04 vs last 12.00 (dev 8.0% > 5%)
    is BLOCKED and the fake broker receives ZERO submissions."""
    broker = _CountingBroker()
    order = _limit_order(11.04)
    ok, reason, result = _attempt(_guardian, broker, order, 12.00)
    assert not ok, reason
    assert "8.0%" in reason, reason
    assert result is None
    assert broker.calls == []
    # The check is direction-agnostic (absolute deviation): a sell
    # limit 8% above last also blocks with zero submissions.
    sell = _limit_order(12.96, side="sell")
    ok, reason, result = _attempt(_guardian, broker, sell, 12.00)
    assert not ok, reason
    assert "8.0%" in reason, reason
    assert result is None
    assert broker.calls == []


def test_rounding_boundary_blocks_rounded_price(_guardian):
    """Rounding boundary: M = $12.10. The unrounded limit
    (0.95 x 12.10 = $11.495) has an exact decimal deviation of
    5.00%, but the ROUNDED-DOWN limit the broker adapter would
    receive is $11.49 (deviation 5.041% > 5%) and must BLOCK.
    The Guardian validates the exact value in the order dict
    (it has no midpoint input, so it cannot recompute the price) —
    the block reason names the rounded price $11.49.
    """
    broker = _CountingBroker()
    # Exact-cap boundary: limit 11.40 vs last 12.00 is a deviation
    # of exactly 5.00% (float: 0.04999999999999997). The cap is a
    # strict `>` comparison, so exactly 5.00% PASSES.
    ok, reason = _guardian.validate_order(
        _limit_order(11.40), 12.00, EQUITY, {})
    assert ok, reason
    # The rounded price: limit 11.49 vs last 12.10 is 5.041% — BLOCK.
    ok, reason = _guardian.validate_order(
        _limit_order(11.49), 12.10, EQUITY, {})
    assert not ok, reason
    assert "11.49" in reason, reason  # the exact dict value was used
    # The exact decimal deviation of the UNROUNDED 11.495 is 5.00%
    # (so the rounding is what pushes it over the cap).
    unrounded_dev = float((Decimal("12.10") - Decimal("11.495"))
                          / Decimal("12.10"))
    assert unrounded_dev == 0.05
    rounded_dev = abs(11.49 - 12.10) / 12.10
    assert rounded_dev > 0.05
    # Attempting to submit the rounded order: zero broker submissions.
    ok, reason, result = _attempt(_guardian, broker, _limit_order(11.49), 12.10)
    assert not ok, reason
    assert result is None
    assert broker.calls == []


def test_missing_limit_blocks_zero_submissions(_guardian):
    """A limit order with NO limit price (neither key) BLOCKS, and a
    limit order with limit_price=None BLOCKS. Zero submissions."""
    broker = _CountingBroker()
    # No limit_price key and no limit key.
    order = {"symbol": "F", "side": "buy", "qty": 1, "order_type": "limit"}
    ok, reason, result = _attempt(_guardian, broker, order, 12.00)
    assert not ok, reason
    assert "missing limit_price" in reason, reason
    assert result is None
    assert broker.calls == []
    # limit_price explicitly None.
    order = _limit_order(None)
    ok, reason, result = _attempt(_guardian, broker, order, 12.00)
    assert not ok, reason
    assert "missing limit_price" in reason, reason
    assert result is None
    assert broker.calls == []


@pytest.mark.parametrize("bad", [
    0, 0.0, -11.40, "abc", float("nan"), float("inf"), True,
])
def test_invalid_limit_blocks_zero_submissions(_guardian, bad):
    """A limit order with an invalid limit (0, negative, non-numeric,
    NaN, inf, bool) BLOCKS. Zero broker submissions for each case."""
    broker = _CountingBroker()
    order = _limit_order(bad)
    ok, reason, result = _attempt(_guardian, broker, order, 12.00)
    assert not ok, reason
    assert result is None
    assert broker.calls == [], broker.calls


def test_legacy_limit_key_still_validated(_guardian):
    """Backward compatibility: an order using the legacy "limit" key
    (no limit_price, no order_type — the Guardian's own demo/tests
    shape) is still validated. A 30%-off limit blocks; an in-range
    limit passes and submits once."""
    broker = _CountingBroker()
    # The Guardian demo's case 3: limit 260 vs last 200 (30%) blocks.
    bad = {"symbol": "AAPL", "side": "buy", "qty": 1, "limit": 260.0}
    ok, reason, result = _attempt(_guardian, broker, bad, 200.0)
    assert not ok, reason
    assert result is None
    assert broker.calls == []
    # The Guardian demo's case 1: limit 200 vs last 199 (0.5%) passes.
    good = {"symbol": "AAPL", "side": "buy", "qty": 5, "limit": 200.0}
    ok, reason, result = _attempt(_guardian, broker, good, 199.0)
    assert ok, reason
    assert result is not None
    assert len(broker.calls) == 1
    assert broker.calls[0]["limit"] == 200.0


def test_market_order_needs_no_limit(_guardian):
    """A market order (no limit keys) passes validation (px =
    last_price, deviation 0) and submits once."""
    broker = _CountingBroker()
    order = {"symbol": "F", "side": "buy", "qty": 1, "order_type": "market"}
    ok, reason, result = _attempt(_guardian, broker, order, 12.00)
    assert ok, reason
    assert result is not None
    assert len(broker.calls) == 1


def test_one_shot_rule_verdicts(_guardian):
    """The one-shot 0.98x-midpoint rule (rounded down to the cent)
    against the FIXED Guardian. The rounded price lands ~2.00-2.08%
    below the midpoint, comfortably inside the UNCHANGED 5% cap, so
    it PASSES. The 0.95x rule (retired Dec 1, 2026 — Monday's
    one-shot closed as "Guardian block verified; broker submission
    untested") usually landed just over the cap and BLOCKED. The
    0.98x rule was user-approved Dec 1, 2026 for the Wednesday Dec 2
    test. The cap was NOT changed to make it pass."""
    cases = [
        # (midpoint, expected rounded limit, expected verdict)
        (12.00, 11.76, True),    # dev 2.000000% -> PASS
        (12.10, 11.85, True),    # dev 2.066116% -> PASS
        (11.91, 11.67, True),    # dev 2.015113% -> PASS
        (11.99, 11.75, True),    # dev 2.001668% -> PASS
        (12.20, 11.95, True),    # dev 2.049180% -> PASS (worked example)
    ]
    for midpoint, expected_limit, expected_ok in cases:
        limit = compute_limit_price(midpoint)
        assert limit == expected_limit, (midpoint, limit)
        dev = abs(limit - midpoint) / midpoint
        ok, reason = _guardian.validate_order(
            _limit_order(limit), midpoint, EQUITY, {})
        assert ok == expected_ok, (
            f"midpoint ${midpoint:.2f} -> limit ${limit:.2f}, "
            f"dev {dev:.6%}, expected {'PASS' if expected_ok else 'BLOCK'}, "
            f"got {'PASS' if ok else 'BLOCK'} ({reason})"
        )
        # Record the verdict in the test output for the user's report.
        print(f"midpoint ${midpoint:.2f} -> limit ${limit:.2f}, "
              f"dev {dev:.6%}, Guardian: {'PASS' if ok else 'BLOCK'}")
