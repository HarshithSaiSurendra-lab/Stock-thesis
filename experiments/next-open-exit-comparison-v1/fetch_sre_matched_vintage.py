"""Matched-vintage SRE re-fetch (Dec 6, 2026) for the v3 comparison follow-up.

Question 1(a): the report's SRE overnight reconciliation disagrees by ~+19.5 bps
(raw+div -0.127% vs adjusted -0.322%) while the full day agrees to +1.21 bps.
The raw cache and the adjusted CSVs are DIFFERENT vintages, so the residual
may be a vintage artifact. This script re-fetches SRE daily bars for Mar 2024
from Alpaca NOW, both Adjustment.RAW and Adjustment.ALL, in the SAME session
(same vintage), and computes the overnight move on both.

Keys are read from the main repo's .env (ALPACA_PAPER_KEY / ALPACA_PAPER_SECRET)
— read only, never printed. No orders, no writes to any account.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO = Path(__file__).parent.parent.parent
sys.path.insert(0, str(REPO))

from alpaca.data.enums import Adjustment  # noqa: E402
from alpaca.data.historical import StockHistoricalDataClient  # noqa: E402
from alpaca.data.requests import StockBarsRequest  # noqa: E402
from alpaca.data.timeframe import TimeFrame  # noqa: E402

OUT_DIR = REPO / "experiments" / "next-open-exit-comparison-v1"


def _load_env(path: Path) -> dict:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _fetch(client, symbol, adjustment, start, end):
    req = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=start,
        end=end,
        adjustment=adjustment,
    )
    resp = client.get_stock_bars(req)
    frame = resp.df
    if frame.empty:
        return frame
    frame = frame.reset_index()
    frame["timestamp"] = pd.to_datetime(frame["timestamp"]).dt.tz_convert(None)
    frame = frame.set_index("timestamp").sort_index()
    # Normalize to date-only (the bars carry a 04:00 wall time; exact
    # midnight lookups would miss). Same convention as the Check 2 driver.
    frame.index = frame.index.normalize()
    return frame


def main() -> int:
    env = _load_env(Path.home() / "workspace" / "stock-thesis" / ".env")
    key = env.get("ALPACA_PAPER_KEY")
    secret = env.get("ALPACA_PAPER_SECRET")
    if not key or not secret:
        print("missing Alpaca keys")
        return 1
    client = StockHistoricalDataClient(key, secret)
    start = datetime(2024, 3, 1, tzinfo=timezone.utc)
    end = datetime(2024, 4, 2, tzinfo=timezone.utc)
    fetched_at = datetime.now(timezone.utc).isoformat()

    raw = _fetch(client, "SRE", Adjustment.RAW, start, end)
    adj = _fetch(client, "SRE", Adjustment.ALL, start, end)
    print(f"fetched_at (UTC): {fetched_at}")
    print(f"raw rows: {len(raw)}, adj rows: {len(adj)}")
    print("RAW SRE Mar 18-21 2024:")
    print(raw.loc["2024-03-18":"2024-03-21", ["open", "close"]])
    print("ADJ SRE Mar 18-21 2024:")
    print(adj.loc["2024-03-18":"2024-03-21", ["open", "close"]])

    # Overnight move, prior close (Mar 19) -> ex-date open (Mar 20).
    prev = pd.Timestamp("2024-03-19")
    ex = pd.Timestamp("2024-03-20")
    div_declared = 0.62
    raw_overnight = float(raw.loc[ex, "open"]) / float(raw.loc[prev, "close"]) - 1.0
    raw_yield = div_declared / float(raw.loc[prev, "close"])
    raw_plus_div = raw_overnight + raw_yield
    adj_overnight = float(adj.loc[ex, "open"]) / float(adj.loc[prev, "close"]) - 1.0
    raw_full = float(raw.loc[ex, "close"]) / float(raw.loc[prev, "close"]) - 1.0
    adj_full = float(adj.loc[ex, "close"]) / float(adj.loc[prev, "close"]) - 1.0
    raw_full_plus_div = raw_full + raw_yield
    out = {
        "experiment_id": "next-open-exit-comparison-v1",
        "note": "Matched-vintage SRE re-fetch (both adjustments, same session).",
        "fetched_at_utc": fetched_at,
        "symbol": "SRE",
        "ex_date": "2024-03-20",
        "prev_date": "2024-03-19",
        "declared_div_per_share": div_declared,
        "prices": {
            "raw_close_prev": round(float(raw.loc[prev, "close"]), 4),
            "raw_open_ex": round(float(raw.loc[ex, "open"]), 4),
            "raw_close_ex": round(float(raw.loc[ex, "close"]), 4),
            "adj_close_prev": round(float(adj.loc[prev, "close"]), 4),
            "adj_open_ex": round(float(adj.loc[ex, "open"]), 4),
            "adj_close_ex": round(float(adj.loc[ex, "close"]), 4),
        },
        "overnight": {
            "raw_overnight_return": round(raw_overnight, 6),
            "declared_div_yield_vs_raw_close_prev": round(raw_yield, 6),
            "raw_plus_div_overnight": round(raw_plus_div, 6),
            "adj_overnight_return": round(adj_overnight, 6),
            "residual_pp_raw_plus_div_minus_adj": round((raw_plus_div - adj_overnight) * 100, 4),
            "residual_bps": round((raw_plus_div - adj_overnight) * 10000, 2),
        },
        "full_day": {
            "raw_price_return": round(raw_full, 6),
            "raw_plus_div": round(raw_full_plus_div, 6),
            "adj_total_return": round(adj_full, 6),
            "residual_pp_adj_minus_raw_plus_div": round((adj_full - raw_full_plus_div) * 100, 4),
        },
    }
    print(json.dumps(out, indent=1))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "sre-matched-vintage-refetch-v1.json").write_text(json.dumps(out, indent=1))
    print(f"Wrote {OUT_DIR / 'sre-matched-vintage-refetch-v1.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
