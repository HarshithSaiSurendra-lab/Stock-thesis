"""Read-only IEX quote freshness check at the scheduled decision time.

Fetches the latest IEX quote for one or more symbols through the paper
leg's market-data path (the same `AlpacaLeg.latest_quote` the daily
runner uses) and records, per symbol: bid, ask, feed, quote timestamp,
decision timestamp, age in seconds, and the freshness verdict under
the runner's rule (stale when age > cfg.risk.max_quote_age_seconds,
default 120s — the same rule `downside_ok` uses).

READ-ONLY: no orders, no intent store, no guardian, no state files.
The leg is constructed with an in-memory state dict, never the real
broker_state.json. A stale verdict is a FINDING, not a failure.

Usage:
  .venv/bin/python scripts/check_iex_quote_freshness.py [--symbols SPY,NVDA]
      [--out-dir .cache/quote_freshness]

Exit codes: 0 = the check ran and verdicts were recorded (even if every
quote is stale); 1 = the check itself could not run (e.g. the paper leg
is disabled because the Alpaca keys are missing).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from broker_alpaca import AlpacaLeg, BrokerConfig  # noqa: E402
from config import TradingConfig, load_dotenv  # noqa: E402


def _parse_quote_timestamp(raw):
    """Parse an Alpaca quote timestamp (datetime, or RFC3339 string with
    up to nanosecond precision) to an aware UTC datetime, or None."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        ts = raw
    elif isinstance(raw, str):
        text = raw.strip()
        if not text:
            return None
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        if "." in text:
            head, frac = text.split(".", 1)
            digits = "".join(c for c in frac if c.isdigit())
            rest = frac[len(digits):]
            text = f"{head}.{digits[:6]}{rest}"
        try:
            ts = datetime.fromisoformat(text)
        except ValueError:
            return None
    else:
        return None
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    return ts.astimezone(timezone.utc)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", default="SPY,NVDA",
                        help="comma-separated symbols to quote (default SPY,NVDA)")
    parser.add_argument("--out-dir", default=".cache/quote_freshness",
                        help="directory for the dated JSON record")
    args = parser.parse_args(argv)

    load_dotenv(str(REPO / ".env"))
    trading_cfg = TradingConfig.from_env()
    max_age = trading_cfg.risk.max_quote_age_seconds
    feed = trading_cfg.run.market_data_feed

    broker_cfg = BrokerConfig()
    leg = AlpacaLeg(broker_cfg.paper, broker_cfg.max_position_pct, {})
    if not leg.cfg.enabled:
        print("ERROR: paper leg is disabled (Alpaca paper keys missing); "
              "cannot measure quote freshness.")
        return 1

    symbols = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    now = datetime.now(timezone.utc)
    entries = []
    for symbol in symbols:
        quote = leg.latest_quote(symbol)
        entry = {
            "symbol": symbol,
            "bid": None,
            "ask": None,
            "quote_feed": feed,
            "quote_timestamp": None,
            "decision_timestamp": now.isoformat(),
            "age_seconds": None,
            "verdict": None,
            "reason": None,
            "runner_would": None,
        }
        if quote is None:
            entry["verdict"] = "quote_unavailable"
            entry["reason"] = "quote_unavailable"
            entry["runner_would"] = "skip"
        else:
            entry["bid"] = quote.get("bid")
            entry["ask"] = quote.get("ask")
            bid, ask = entry["bid"], entry["ask"]
            # Structural validity first (B19 reason precedence), then freshness.
            # The verdict is the AGE verdict; the reason carries the structural
            # problem when one exists. The runner skips on either.
            structural = None
            if bid is None or ask is None:
                structural = "missing_bid_ask"
            elif bid <= 0 or ask <= 0:
                structural = "non_positive_bid_ask"
            elif ask < bid:
                structural = "crossed"
            ts = _parse_quote_timestamp(quote.get("timestamp"))
            if ts is None:
                entry["verdict"] = "quote_timestamp_unavailable"
                entry["reason"] = structural or "quote_timestamp_unavailable"
                entry["runner_would"] = "skip"
            else:
                entry["quote_timestamp"] = ts.isoformat()
                age = (now - ts).total_seconds()
                entry["age_seconds"] = round(age, 3)
                if age < 0:
                    entry["verdict"] = "future_timestamp"
                    entry["reason"] = structural or "clock_skew"
                    entry["runner_would"] = "skip" if structural else "accept"
                elif age > max_age:
                    entry["verdict"] = "stale"
                    entry["reason"] = structural or "quote_stale"
                    entry["runner_would"] = "skip"
                else:
                    entry["verdict"] = "fresh"
                    entry["reason"] = structural
                    entry["runner_would"] = "skip" if structural else "accept"
        entries.append(entry)

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = REPO / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "check": "iex_quote_freshness",
        "check_date": now.astimezone(timezone.utc).date().isoformat(),
        "decision_timestamp_utc": now.isoformat(),
        "quote_feed": feed,
        "max_quote_age_seconds": max_age,
        "symbols": entries,
    }
    out_path = out_dir / f"{record['check_date']}.json"
    out_path.write_text(json.dumps(record, indent=2))
    for e in entries:
        print(f"{e['symbol']}: verdict={e['verdict']} age_seconds={e['age_seconds']} "
              f"quote_timestamp={e['quote_timestamp']} bid={e['bid']} ask={e['ask']} "
              f"runner_would={e['runner_would']}")
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
