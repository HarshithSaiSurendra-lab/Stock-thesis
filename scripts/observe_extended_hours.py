#!/usr/bin/env python3
"""Read-only extended-hours observation for one symbol (F).

Records, for a given observation session, the IEX quote and whether
the safeguards WOULD allow an order — without submitting anything.
This is research only: it evaluates pre-market and after-hours as
separate paper-research sessions, starting with read-only
observations. Extended-hours submissions are NOT enabled by this
script, and no part of it can submit an order.

Sessions (the same frozen signal, three times):
  1615      Mon Nov 30, 2026 16:15 ET — the 4:15 p.m. decision time
            (the frozen signal).
  premarket Tue Dec 1, 2026 ~08:00 ET — pre-market.
  open      Tue Dec 1, 2026 ~09:35 ET — just after the 09:30 open.

Per observation it records, for F: bid, ask, feed (IEX), quote age
(seconds, from the quote timestamp to now), spread
(quoted_spread_bps = 10,000 x (ask-bid)/midpoint), and whether the
safeguards WOULD allow an order. The safeguards evaluation is:
  (a) paper endpoint reachable (ALLOW_LIVE=0, paper URL, equity read);
  (b) fresh quote (<=120s, valid bid/ask, not crossed);
  (c) buying-power limits for 1 share at the would-be limit price
      (0.95 x the midpoint, rounded down — the same rule as the
      one-shot test, computed for reference only, never submitted);
  (d) kill switch NOT engaged;
  (e) the price-deviation check on the would-be limit price (5% cap,
      using the limit_price value — the rounded price — as the
      Guardian will validate it after the separate Guardian fix).
      The deviation is computed here from the recorded midpoint and
      the rounded limit (dev = |limit - midpoint| / midpoint); the
      Guardian's rule is block when dev > 0.05. This script does NOT
      call guardian.validate_order (it is being fixed in parallel).
Each check's pass/block + reason is recorded, as are the would-be
limit price, its deviation, and the Guardian verdict for that
would-be price.

Trailing-stop protection gap: the trailing stop is only active
during regular session (09:30-16:00 ET), so a position entered
outside regular session lacks active trailing-stop protection until
the next regular open. The gap is recorded in minutes from the
observation time to the next NYSE regular-session open (09:30 ET),
computed from the NYSE calendar; it is 0 when the observation is
inside regular session.

TRULY READ-ONLY: no order submission, no intent-store writes, no
flag-file writes, no OrderManager creation. It reads the paper
account (equity/buying power) and the IEX quote only, and writes
one observation JSON per run under
.cache/extended_hours_observations/.

Usage:
  .venv/bin/python scripts/observe_extended_hours.py --session 1615
  .venv/bin/python scripts/observe_extended_hours.py --session premarket
  .venv/bin/python scripts/observe_extended_hours.py --session open
  # Test-only: use a fixture quote instead of the live leg (never
  # used by the scheduled runs; the observation records its source):
  .venv/bin/python scripts/observe_extended_hours.py --session open \\
      --quote-fixture /tmp/fresh_quote.json

Exit codes:
  0 = the observation ran and was recorded (even if the safeguards
      would block — a block is a FINDING, not a failure).
  1 = the observation itself could not run (e.g. the paper leg is
      disabled because the Alpaca keys are missing).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from broker_alpaca import AlpacaLeg, BrokerConfig  # noqa: E402
from config import TradingConfig, load_dotenv  # noqa: E402
from run_one_shot_execution_test import (  # noqa: E402
    check_buying_power,
    check_fresh_quote,
    check_kill_switch,
    check_paper_endpoint,
    compute_limit_price,
)

SYMBOL = "F"
QTY = 1
LIMIT_FACTOR = "0.95"
# The Guardian's price-sanity cap (guardian.py: GuardianConfig,
# max_price_deviation_pct = 0.05). The Guardian blocks when the
# deviation is STRICTLY greater than the cap (dev > 0.05); a
# deviation of exactly 0.05 passes. This script mirrors that rule
# (it computes the deviation itself; it does not call validate_order).
MAX_PRICE_DEVIATION_PCT = 0.05
ET = ZoneInfo("America/New_York")
REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)
RECORD_DIR = REPO / ".cache" / "extended_hours_observations"

EXIT_OK = 0
EXIT_ERROR = 1


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _trailing_stop_gap_minutes(obs_et: datetime) -> tuple[int | None, str]:
    """Minutes from the observation time to the next NYSE regular open.

    0 when the observation is inside regular session (09:30-16:00 ET
    on a trading day). Otherwise the minutes until the next trading
    day's 09:30 ET open, from the NYSE calendar. Returns
    (None, reason) when the calendar cannot be read — the observation
    still records; the gap is just unavailable.
    """
    try:
        import pandas_market_calendars as mcal
    except Exception as exc:  # noqa: BLE001 - the gap is derived, not load-bearing
        return None, f"NYSE calendar unavailable ({exc})"
    try:
        nyse = mcal.get_calendar("NYSE")
        # A window wide enough to cover the next open after the
        # observation (a weekend or holiday needs several days).
        start = (obs_et - timedelta(days=1)).date()
        end = (obs_et + timedelta(days=7)).date()
        schedule = nyse.schedule(start_date=start, end_date=end)
    except Exception as exc:  # noqa: BLE001 - same as above
        return None, f"NYSE schedule lookup failed ({exc})"
    if schedule.empty:
        return None, "NYSE schedule empty for the window"
    # The schedule index is pandas Timestamps; compare their dates.
    for date, row in schedule.iterrows():
        open_et = row["market_open"].tz_convert(ET)
        close_et = row["market_close"].tz_convert(ET)
        if date.date() == obs_et.date():
            if open_et <= obs_et < close_et:
                return 0, "inside regular session (09:30-16:00 ET)"
            if obs_et < open_et:
                gap = (open_et - obs_et).total_seconds() / 60.0
                return int(round(gap)), (
                    f"pre-market: next regular open {open_et.strftime('%H:%M')} ET "
                    f"on {open_et.date().isoformat()}"
                )
            # After this day's close: fall through to the next row.
            continue
        if date.date() > obs_et.date():
            gap = (open_et - obs_et).total_seconds() / 60.0
            return int(round(gap)), (
                f"after-hours: next regular open {open_et.strftime('%H:%M')} ET "
                f"on {open_et.date().isoformat()}"
            )
    return None, "no next regular open found in the window"


def _guardian_verdict(midpoint: float | None,
                      limit_price: float | None) -> tuple[str, float | None, str]:
    """The Guardian's price-deviation verdict for the would-be limit.

    dev = |limit - midpoint| / midpoint. Pass when dev <= 0.05,
    block when dev > 0.05 (the Guardian's strict rule). Returns
    (verdict, deviation_fraction, reason). "cannot_evaluate" when
    there is no valid midpoint or limit price.
    """
    if midpoint is None or limit_price is None or midpoint <= 0:
        return "cannot_evaluate", None, "no valid midpoint or limit price"
    dev = abs(limit_price - midpoint) / midpoint
    if dev > MAX_PRICE_DEVIATION_PCT:
        return (
            "block",
            dev,
            f"deviation {dev:.2%} > {MAX_PRICE_DEVIATION_PCT:.0%} cap "
            f"(limit ${limit_price:.2f} vs midpoint ${midpoint:.4f})",
        )
    return (
        "pass",
        dev,
        f"deviation {dev:.2%} <= {MAX_PRICE_DEVIATION_PCT:.0%} cap "
        f"(limit ${limit_price:.2f} vs midpoint ${midpoint:.4f})",
    )


def observe(cfg: TradingConfig, session: str, symbol: str,
            quote_fixture: dict | None = None) -> dict:
    """Run one read-only observation. Returns the observation record.

    `quote_fixture` (test-only) is a dict with bid/ask/timestamp
    used instead of the live leg's quote; the record notes its
    source. When it is None the live IEX quote is fetched.
    """
    now = _utc_now()
    now_et = now.astimezone(ET)
    trading_day = now_et.date().isoformat()
    record: dict = {
        "observation": "extended_hours_observation_v1",
        "session": session,
        "symbol": symbol,
        "observed_at_utc": now.isoformat(),
        "observed_at_et": now_et.isoformat(),
        "trading_day": trading_day,
        "read_only": True,
        "submitted": False,
        "quote_source": "live" if quote_fixture is None else "fixture",
        "quote": None,
        "spread_bps": None,
        "midpoint": None,
        "would_be_limit_price": None,
        "limit_deviation": None,
        "limit_deviation_bps": None,
        "guardian_verdict": None,
        "guardian_reason": None,
        "checks": {},
        "safeguards_would_allow": False,
        "blocked_reasons": [],
        "trailing_stop_protection_gap_minutes": None,
        "protection_gap_note": None,
        "outcome": None,
    }

    # The paper leg, constructed with an in-memory state dict (never
    # the real broker_state.json) — the read-only pattern from
    # scripts/check_iex_quote_freshness.py. No OrderManager, no
    # intent store, no flag file, no guardian.submit anywhere here.
    broker_cfg = BrokerConfig()
    leg = AlpacaLeg(broker_cfg.paper, broker_cfg.max_position_pct, {})
    if not leg.cfg.enabled:
        record["outcome"] = "error"
        record["blocked_reasons"] = [
            "paper leg is disabled (Alpaca paper keys missing)"
        ]
        return record

    # ---- Check (a): paper endpoint reachable.
    ok, detail = check_paper_endpoint(cfg, leg)
    record["checks"]["paper_endpoint"] = {"ok": ok, "detail": detail}
    if not ok:
        record["blocked_reasons"].append(f"paper endpoint: {detail}")

    # ---- Check (b): fresh IEX quote.
    if quote_fixture is not None:
        # Test-only fixture: build the same quote_info shape the
        # live check returns, from the fixture's bid/ask/timestamp.
        from run_one_shot_execution_test import _parse_quote_timestamp
        ts = _parse_quote_timestamp(quote_fixture.get("timestamp"))
        bid = quote_fixture.get("bid")
        ask = quote_fixture.get("ask")
        quote_info = {
            "symbol": symbol,
            "bid": bid,
            "ask": ask,
            "midpoint": None,
            "quote_timestamp": ts.isoformat() if ts is not None else None,
            "age_seconds": None,
            "verdict": None,
        }
        if ts is None:
            quote_info["verdict"] = "quote_timestamp_unavailable"
            ok, reason = False, "quote_timestamp_unavailable"
        else:
            age = (now - ts).total_seconds()
            quote_info["age_seconds"] = round(age, 3)
            structural = None
            if bid is None or ask is None:
                structural = "missing_bid_ask"
            elif bid <= 0 or ask <= 0:
                structural = "non_positive_bid_ask"
            elif ask < bid:
                structural = "crossed"
            if structural:
                quote_info["verdict"] = "invalid"
                ok, reason = False, structural
            elif age > cfg.risk.max_quote_age_seconds:
                quote_info["verdict"] = "stale"
                ok, reason = False, "quote_stale"
            else:
                quote_info["midpoint"] = round((float(bid) + float(ask)) / 2.0, 6)
                quote_info["verdict"] = "fresh"
                ok, reason = True, ""
        record["quote"] = quote_info
        record["checks"]["fresh_quote"] = {
            "ok": ok,
            "detail": reason or f"fresh (age {quote_info.get('age_seconds')}s)",
        }
        if not ok:
            record["blocked_reasons"].append(f"fresh quote: {reason}")
    else:
        ok, quote_info, reason = check_fresh_quote(
            leg, symbol, cfg.risk.max_quote_age_seconds, now=now)
        record["quote"] = quote_info
        record["checks"]["fresh_quote"] = {
            "ok": ok,
            "detail": reason or f"fresh (age {quote_info.get('age_seconds')}s)",
        }
        if not ok:
            record["blocked_reasons"].append(f"fresh quote: {reason}")

    quote_info = record["quote"] or {}
    bid, ask = quote_info.get("bid"), quote_info.get("ask")
    midpoint = quote_info.get("midpoint")
    # check_fresh_quote only sets the midpoint on a FRESH quote; a
    # stale-but-structurally-valid quote still has a usable bid/ask,
    # so compute the midpoint here for reference (the price is still
    # informative — the spread, the would-be limit, and the Guardian
    # verdict are recorded — even though the overall verdict stays
    # blocked on the stale quote). Never overrides a midpoint the
    # check already set.
    if midpoint is None and bid is not None and ask is not None:
        try:
            if float(bid) > 0 and float(ask) > 0 and float(ask) >= float(bid):
                midpoint = round((float(bid) + float(ask)) / 2.0, 6)
                quote_info["midpoint"] = midpoint
        except (TypeError, ValueError):
            midpoint = None
    record["midpoint"] = midpoint

    # ---- Spread (quoted_spread_bps), whenever bid/ask are valid.
    if bid is not None and ask is not None and midpoint:
        try:
            record["spread_bps"] = round(
                10_000 * (float(ask) - float(bid)) / float(midpoint), 2
            )
        except (TypeError, ValueError, ZeroDivisionError):
            record["spread_bps"] = None

    # ---- Would-be limit price (reference only, never submitted).
    # Computed whenever the quote is structurally valid (positive
    # bid/ask, not crossed), even when it is stale — the price is
    # still informative; the overall verdict stays blocked on the
    # stale quote. It is NOT computed when bid/ask are missing or
    # invalid.
    limit_price = None
    if (
        bid is not None and ask is not None
        and bid > 0 and ask > 0 and ask >= bid and midpoint
    ):
        limit_price = compute_limit_price(midpoint)
        record["would_be_limit_price"] = limit_price

    # ---- Check (e): Guardian price-deviation verdict on the
    # would-be limit (computed here, not via validate_order).
    verdict, dev, reason = _guardian_verdict(midpoint, limit_price)
    record["guardian_verdict"] = verdict
    record["guardian_reason"] = reason
    if dev is not None:
        record["limit_deviation"] = round(dev, 6)
        record["limit_deviation_bps"] = round(dev * 10_000, 2)
    record["checks"]["guardian_price_deviation"] = {
        "ok": verdict == "pass",
        "detail": reason,
    }
    if verdict == "block":
        record["blocked_reasons"].append(f"guardian price deviation: {reason}")
    elif verdict == "cannot_evaluate":
        record["blocked_reasons"].append(
            "guardian price deviation: cannot evaluate (no valid midpoint/limit)"
        )

    # ---- Check (c): buying-power limits for 1 share at the
    # would-be limit price (reference only).
    if limit_price is not None:
        ok, detail = check_buying_power(leg, QTY, limit_price)
        record["checks"]["buying_power"] = {"ok": ok, "detail": detail}
        if not ok:
            record["blocked_reasons"].append(f"buying power: {detail}")
    else:
        record["checks"]["buying_power"] = {
            "ok": False,
            "detail": "cannot evaluate (no would-be limit price)",
        }
        record["blocked_reasons"].append(
            "buying power: cannot evaluate (no would-be limit price)"
        )

    # ---- Check (d): kill switch NOT engaged.
    ok, detail = check_kill_switch(cfg)
    record["checks"]["kill_switch"] = {"ok": ok, "detail": detail}
    if not ok:
        record["blocked_reasons"].append(f"kill switch: {detail}")

    # ---- Overall safeguards verdict.
    record["safeguards_would_allow"] = not record["blocked_reasons"]
    record["outcome"] = (
        "would_allow" if record["safeguards_would_allow"] else "would_block"
    )

    # ---- Trailing-stop protection gap (minutes to the next regular open).
    gap, gap_note = _trailing_stop_gap_minutes(now_et)
    record["trailing_stop_protection_gap_minutes"] = gap
    record["protection_gap_note"] = gap_note

    return record


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", required=True,
                        choices=("1615", "premarket", "open"),
                        help="observation session label")
    parser.add_argument("--symbol", default=SYMBOL,
                        help="symbol to observe (default F)")
    parser.add_argument("--out-dir", default=".cache/extended_hours_observations",
                        help="directory for the observation JSON")
    parser.add_argument("--quote-fixture", default=None,
                        help="TEST-ONLY: JSON file with bid/ask/timestamp "
                             "used instead of the live quote; never used by "
                             "the scheduled runs")
    args = parser.parse_args(argv)

    load_dotenv(str(REPO / ".env"))
    cfg = TradingConfig.from_env()
    cfg.ensure_paths()

    fixture = None
    if args.quote_fixture:
        fixture = json.loads(Path(args.quote_fixture).read_text())

    record = observe(cfg, args.session, args.symbol, quote_fixture=fixture)

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = REPO / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_path = out_dir / f"{record['trading_day']}_{args.session}_{stamp}.json"
    out_path.write_text(json.dumps(record, indent=2, default=str))
    record["record_path"] = str(out_path)

    q = record["quote"] or {}
    print(
        f"session={record['session']} symbol={record['symbol']} "
        f"outcome={record['outcome']} safeguards_would_allow={record['safeguards_would_allow']}"
    )
    print(
        f"  quote: bid={q.get('bid')} ask={q.get('ask')} "
        f"midpoint={record['midpoint']} feed={cfg.run.market_data_feed} "
        f"age_seconds={q.get('age_seconds')} verdict={q.get('verdict')} "
        f"spread_bps={record['spread_bps']}"
    )
    print(
        f"  would-be limit: ${record['would_be_limit_price']} "
        f"deviation={record['limit_deviation']} "
        f"({record['limit_deviation_bps']} bps) "
        f"guardian_verdict={record['guardian_verdict']}"
    )
    print(
        f"  protection gap: {record['trailing_stop_protection_gap_minutes']} min "
        f"({record['protection_gap_note']})"
    )
    for name, check in record["checks"].items():
        print(f"  check {name}: {'pass' if check['ok'] else 'BLOCK'} — {check['detail']}")
    if record["blocked_reasons"]:
        print(f"  blocked_reasons: {record['blocked_reasons']}")
    print(f"wrote {out_path}")
    if record["outcome"] == "error":
        return EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
