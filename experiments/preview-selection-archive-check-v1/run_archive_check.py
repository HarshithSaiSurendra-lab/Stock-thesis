"""Preview-selection archive check v1 — one archive-only check.

USER DECISIONS (already made — recorded here, not re-litigated):
  - Phase 1 of the replay (preview-selection-replay-v1) is ACCEPTED as a
    pass on the two synthetic scenarios.
  - The historical baseline is CLOSED as not measurable from the
    available archives. No spreads are estimated. No returns are
    reported.
  - Friday's operating review, January's gate, and trading permissions
    are UNCHANGED.

THIS CHECK. After the actual dry-run preview finishes on the existing
synthetic pass-day fixture, start a FRESH replay using ONLY what a
normal run actually preserves. Do not re-run the preview for the
replay, and do not reuse the replay's own intermediate state. The
fresh replay's inputs must be only the artifacts a normal production
run leaves behind:

  - The decision log (.cache/decision_logs/): status, regime,
    quote_snapshot (when populated), universe version/block, budget
    info, timestamps. The logged candidate list, skip reasons, and
    proposed orders are the EXPECTED ANSWERS, not replay inputs — the
    fresh replay must derive them and be checked against them. This
    driver enforces that by extracting an explicit ALLOWED subset of
    the log and passing ONLY that subset (plus bars and state) to the
    fresh replay; the full log is used only by the comparison step.
  - The bar cache (.cache/bars/): OHLCV bars (raw). In this synthetic
    setup the fixture's bars.json stands in for the bar cache: the
    production default is bar_cache_enabled=True, so a normal
    production run preserves its bars there. (The preview in this
    check runs with BAR_CACHE_ENABLED=0, as in replay-v1, so its temp
    home writes no .cache/bars/ of its own — verified in the archive
    inventory below. The fixture bars.json is the preserved bar
    record for this check.)
  - strategy_state.json: the current state file (open_entries,
    submitted_today, trading_day) — single file, overwritten each
    run. For a DRY-RUN preview the file is NOT saved after the run
    (the dry-run branch returns without state.save()), so the
    preserved file IS the at-decision-time state. Verified by hash
    before/after the preview in this driver.
  - Scheduled-preview receipts: a direct main.py run writes none
    (run_daily.py writes them). A receipt carries only status/date/
    decision_log_name/universe version — no selection inputs — so
    its absence does not affect the three verdicts.
  - Production code and config defaults (fixed inputs, not archive).

NOT archive inputs (and therefore NOT used by the fresh replay):
  - The fixture's quotes.json (the live quote feed — in production
    the live IEX quotes are not preserved; only the decision log's
    quote_snapshot is).
  - The fixture's broker_config.json paper_equity (the live broker
    account — in production the only preserved record of it is the
    decision log's budget.account_equity, which IS used).
  - The broker's positions and open orders at decision time: no
    broker_state.json is written by a dry run, and no decision-log
    block records the broker's positions as raw data. This is the
    gap behind verdict (3) — see the note.
  - The replay-v1 replay's intermediate state, and the log's
    candidates / skipped / orders / selected (the expected answers).

THREE VERDICTS (reported separately, with produced vs expected):
  (1) Candidate order and the cutoff tie.
  (2) The already-open skip (E).
  (3) Proposed quantities (F 2, A 3, G 3, D 3).

The spread component of decision_score (0-1.0 of ~13 points) is
recovered from the decision log's quote_snapshot (bid/ask per
symbol); the driver also reports the ordering with the spread
component removed, to show whether the order is robust to it.

No reserved data (frozen holdout Aug 18-Nov 13, 2026; fresh window
Nov 16-Dec 31, 2026) is read. No broker calls, no orders, no
strategy/gate changes, no tuning, no logging changes are made.
"""

import hashlib
import json
import math
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

MAIN_REPO = Path("/home/hatch/workspace/stock-thesis")
RESEARCH_ROOT = Path(__file__).resolve().parent.parent.parent
REPLAY_DIR = RESEARCH_ROOT / "experiments" / "preview-selection-replay-v1"
OUT_DIR = Path(__file__).resolve().parent
# Production (agentic-p0) modules take precedence over the research
# worktree's copies (same order as run_replay.py).
sys.path.insert(0, str(REPLAY_DIR))
sys.path.insert(0, str(RESEARCH_ROOT))
sys.path.insert(0, str(MAIN_REPO))

import run_replay as rr  # noqa: E402  (fixture + actual preview, reused)

from config import TradingConfig  # noqa: E402
from filters import downside_ok, volatility_scale  # noqa: E402
from guardian import Guardian, GuardianConfig  # noqa: E402
from indicators import build_feature_frame  # noqa: E402
from memory import TradeMemory  # noqa: E402
from sector_map import sector_benchmark_for, sector_benchmarks_for  # noqa: E402
from strategy_runner import (  # noqa: E402
    StrategyState,
    _build_order,
    _decision_rank,
    _decision_snapshot,
    _latest_row,
    _quote_with_spread_pct,
    _relative_strength_63,
    _side_for_signal,
    _strategy_equity,
    _strategy_owned_symbols,
    _trail_percent_for_row,
)
from trade_signal import composite_score, composite_signal, trend_quality_score  # noqa: E402
from universe import check_frame_freshness  # noqa: E402

MAIN_VENV_PY = MAIN_REPO / ".venv" / "bin" / "python"

# Expected answers, from the already-verified replay (Phase 1 accepted
# as a pass). The driver ALSO reads them from the re-run preview's own
# log and asserts the two agree, so the expected answers are the
# preview's logged outputs, not a hardcoded copy.
EXPECTED_ORDER = ["F", "A", "E", "G", "D", "C", "B"]
EXPECTED_SCORES = {"F": 14.011, "A": 13.705, "E": 13.231, "G": 13.127,
                   "D": 12.696, "C": 12.696, "B": 11.014}
EXPECTED_SELECTED = ["F", "A", "E", "G", "D"]
EXPECTED_ORDERS = [("F", "buy", 2), ("A", "buy", 3),
                   ("G", "buy", 3), ("D", "buy", 3)]
EXPECTED_SKIPS = {"H": ("signal", "momentum below minimum"),
                  "E": ("sizing", "already open")}
EXPECTED_SCREENED = ["F", "A", "G", "B", "H", "E", "D", "C"]


# ----------------------------------------------------------------------
# Archive assembly
# ----------------------------------------------------------------------
def load_bar_cache(fixture_dir):
    """bars.json -> {symbol: DataFrame}. The bar-cache stand-in: the
    fixture bars are the bars the run consumed, and the production
    default (bar_cache_enabled=True) preserves a normal run's bars in
    .cache/bars/. The preview here runs with BAR_CACHE_ENABLED=0, so
    its temp home writes no .cache/bars/ of its own (verified in the
    inventory); bars.json is the preserved bar record for this check.
    """
    frames = json.loads((Path(fixture_dir) / "bars.json").read_text())
    out = {}
    for sym, d in frames.items():
        df = pd.DataFrame(
            {"open": d["open"], "high": d["high"], "low": d["low"],
             "close": d["close"], "volume": d["volume"]},
            index=pd.DatetimeIndex(d["index"]),
        )
        out[sym] = df.sort_index()
    return out


def archive_inventory(home):
    """What the preview's temp home actually contains after the run."""
    home = Path(home)
    state_path = home / "strategy_state.json"
    mem = home / "memory.db"
    mem_counts = {}
    if mem.exists():
        con = sqlite3.connect(mem)
        for (t,) in con.execute(
                "select name from sqlite_master where type='table'"):
            if t.startswith("sqlite_"):
                continue
            mem_counts[t] = con.execute(
                f'select count(*) from "{t}"').fetchone()[0]
        con.close()
    bar_dir = home / ".cache" / "bars"
    return {
        "files": sorted(str(p.relative_to(home)) for p in home.rglob("*")
                        if p.is_file()),
        "state_file_present": state_path.exists(),
        "state_sha256_12": (hashlib.sha256(state_path.read_bytes())
                            .hexdigest()[:12] if state_path.exists() else None),
        "memory_db_counts": mem_counts,
        "broker_state_present": (home / "broker_state.json").exists(),
        "bar_cache_dir_present": bar_dir.exists(),
        "bar_cache_files": (len(list(bar_dir.glob("*")))
                            if bar_dir.exists() else 0),
        "receipts_dir_present": (
            home / ".cache" / "decision_logs"
            / "scheduled_preview_receipts").exists(),
    }


def extract_allowed(log):
    """The ONLY decision-log fields the fresh replay may read. The
    expected answers (candidates, skipped, orders, selected,
    decision_report, decision_table, skip_summary, and the universe
    block's screened_symbols) are deliberately EXCLUDED — the fresh
    replay must derive them. The budget block IS allowed: it is a
    preserved artifact, and account_equity is the raw equity input.
    Its derived intermediates (existing_notional, open_buy_reservations,
    max_deployed, remaining_budget) are flagged as derived, not raw.
    """
    return {
        "date": log.get("date"),
        "status": log.get("status"),
        "regime": log.get("regime", {}),
        "quote_snapshot": log.get("quote_snapshot", {}),
        "universe_version": (log.get("universe", {}) or {}).get("version"),
        "universe_snapshot_path": (log.get("universe", {}) or {}).get(
            "snapshot_path"),
        "budget": log.get("budget", {}),
        "data_freshness": log.get("data_freshness", {}),
    }


def expected_from_log(log):
    """The expected answers, read from the preview's own decision log."""
    cands = [{"symbol": c["symbol"],
              "decision_score": round(float(c["decision_score"]), 3)}
             for c in log.get("candidates", [])]
    orders = []
    for o in log.get("orders", []):
        order = o.get("order", {})
        orders.append({"symbol": o["symbol"], "side": order.get("side"),
                       "qty": order.get("qty"),
                       "order_type": order.get("order_type"),
                       "limit_price": order.get("limit_price")})
    skips = {s["symbol"]: {"stage": s.get("stage"), "reason": s.get("reason")}
             for s in log.get("skipped", [])}
    return {
        "ordered_candidates": cands,
        "selected": log.get("selected", []),
        "new_orders": orders,
        "skip_reasons": skips,
        "screened_symbols": (log.get("universe", {}) or {}).get(
            "screened_symbols", []),
    }


# ----------------------------------------------------------------------
# The FRESH replay — archive inputs only
# ----------------------------------------------------------------------
def _archive_cfg(home):
    cfg = TradingConfig()
    cfg.universe.seed_symbols = tuple(rr.SEED_SYMBOLS)
    cfg.run.bar_cache_enabled = False
    cfg.run.bar_cache_dir = str(Path(home) / ".cache" / "bars")
    cfg.run.decision_log_dir = str(Path(home) / ".cache" / "decision_logs")
    cfg.paths.strategy_state_path = str(Path(home) / "strategy_state.json")
    cfg.paths.guardian_state_path = str(Path(home) / "guardian_state.json")
    cfg.paths.memory_db_path = str(Path(home) / "memory.db")
    cfg.paths.execution_journal_db_path = str(
        Path(home) / "execution_journal.db")
    cfg.paths.order_store_path = str(Path(home) / "order_intents.db")
    cfg.paths.alert_log_path = str(Path(home) / "alerts.log")
    cfg.paths.kill_switch_path = str(Path(home) / "kill_switch")
    cfg.paths.broker_state_path = str(Path(home) / "broker_state.json")
    return cfg


def run_archive_replay(archive, home_fresh):
    """Reproduce the preview's selection from the preserved artifacts
    ONLY. Inputs: bars (bar-cache stand-in), the ALLOWED decision-log
    subset, the preserved strategy_state.json, production code/config.
    It never reads the log's candidates/skipped/orders/selected, never
    calls the broker for bars or quotes, and never reuses the replay-v1
    replay's intermediate state."""
    home_fresh = Path(home_fresh)
    home_fresh.mkdir(parents=True, exist_ok=True)
    bars = archive["bars"]
    allowed = archive["log_allowed"]
    state_dict = archive["state"]
    cfg = _archive_cfg(home_fresh)
    cfg.ensure_paths()
    decision_time = datetime.fromisoformat(
        allowed["data_freshness"]["evaluated_at"])
    if decision_time.tzinfo is None:
        decision_time = decision_time.replace(tzinfo=timezone.utc)

    # State: the preserved strategy_state.json, as the preview left it.
    # For a dry run this IS the at-decision-time state (the dry-run
    # branch never calls state.save()). start_day is pinned to the
    # log's date (the decision day), not the wall clock.
    state = StrategyState(**{
        k: v for k, v in state_dict.items()
        if k in StrategyState.__dataclass_fields__})
    state.start_day(allowed["date"])
    diag = {"state_open_entries_at_decision": sorted(state.open_entries),
            "state_submitted_today_at_decision": list(state.submitted_today)}

    # --- Regime precondition, verified from the bar-cache SPY frame
    # (the real build_feature_frame + the same six checks
    # market_regime computes; market_regime itself needs a broker, so
    # the checks are computed here from the cache — the log's regime
    # block is the recorded precondition, this is the independent
    # verification of it).
    spy_frame = bars["SPY"].sort_index().tail(
        cfg.run.data_lookback_days)
    spy_features = build_feature_frame(spy_frame).assign(
        close=spy_frame["close"])
    spy_row = _latest_row(spy_features)
    fresh = check_frame_freshness(spy_frame, cfg, decision_time)
    regime_checks = {
        "above_sma_50": bool(spy_row["close"] > spy_row["sma_50"]),
        "above_sma_200": bool(spy_row["close"] > spy_row["sma_200"]),
        "sma_20_above_sma_50": bool(spy_row["sma_20"] > spy_row["sma_50"]),
        "positive_momentum": bool(spy_row["mom_126_21"] > 0),
        "drawdown_ok": bool(spy_row["drawdown_63"]
                            >= -cfg.regime.max_benchmark_drawdown_63),
        "volatility_ok": bool(spy_row["rvol_20"]
                              <= cfg.regime.max_benchmark_rvol_20),
    }
    log_details = (allowed.get("regime") or {}).get("details", {})
    regime_verified = (
        fresh.fresh
        and all(regime_checks[k] == bool(log_details.get(k))
                for k in regime_checks)
        and fresh.observed_latest_bar is not None
        and fresh.observed_latest_bar.isoformat()
        == log_details.get("observed_latest_bar"))
    diag["regime_verified_from_cache"] = regime_verified
    diag["regime_checks"] = regime_checks
    diag["regime_frame_fresh"] = fresh.fresh
    if not (allowed.get("regime") or {}).get("ok", False):
        return {"status": "regime_blocked", "diag": diag}

    benchmark_row = spy_row

    # --- Quotes, from the decision log's quote_snapshot ONLY.
    # The snapshot is the one preserved quote record; the live feed
    # (fixture quotes.json) is NOT read. A symbol with no snapshot
    # entry never reached the selection loop's quote step in the
    # preview (it was rejected earlier), so the fresh replay never
    # needs its quote either.
    snap_by_symbol = {}
    for e in (allowed.get("quote_snapshot") or {}).get("symbols", []):
        snap_by_symbol[e["symbol"]] = e
    diag["quote_snapshot_symbols"] = sorted(snap_by_symbol)
    diag["quote_snapshot_status"] = (allowed.get("quote_snapshot") or {}
                                     ).get("status")

    def quote_for(symbol):
        e = snap_by_symbol.get(symbol)
        if e is None:
            return None
        bid = float(e["bid"]) if e.get("bid") is not None else None
        ask = float(e["ask"]) if e.get("ask") is not None else None
        if bid is None or ask is None:
            return None
        return {"bid": bid, "ask": ask, "spread": ask - bid,
                "timestamp": e.get("quote_timestamp")}

    # --- Screened order, from the bar cache + config + snapshot
    # spreads. Mirrors _screen_symbol: 60-session frame, >=20 bars,
    # price floor, dollar volume = mean((close*volume).tail(20)),
    # spread check (fail-open when the quote is unknown, exactly as
    # _screen_symbol does: spread_pct None passes).
    screened = []
    screen_spread_unknown = []
    for idx, symbol in enumerate(cfg.universe.seed_symbols):
        frame60 = bars[symbol].sort_index().tail(
            cfg.universe.lookback_days)
        frame60 = frame60.dropna(subset=["close", "volume"])
        if len(frame60) < 20:
            continue
        last = frame60.iloc[-1]
        if float(last["close"]) < cfg.universe.min_price:
            continue
        dollar_volume = float(
            (frame60["close"] * frame60["volume"]).tail(20).mean())
        e = snap_by_symbol.get(symbol)
        if e is None or e.get("quoted_spread_bps") is None:
            # No preserved spread for this symbol: the screen's rule
            # passes it (spread_pct None). Recorded, not hidden.
            screen_spread_unknown.append(symbol)
            spread_ok = True
        else:
            spread_ok = (float(e["quoted_spread_bps"]) / 10000.0
                         <= cfg.universe.max_spread_pct)
        if dollar_volume >= cfg.universe.min_dollar_volume and spread_ok:
            screened.append((idx, symbol, dollar_volume))
    screened.sort(key=lambda item: (-item[2], item[0]))
    universe = [s for _, s, _ in screened[:cfg.universe.max_candidates]]
    diag["screened_order"] = universe
    diag["screen_spread_unknown_fail_open"] = screen_spread_unknown

    # --- Sector rows, from the bar cache (sector bars are in the
    # fixture bars.json; in production the sector ETFs are in
    # .cache/bars/ at 320-day lookback).
    sector_rows = {}
    for sector_symbol in sector_benchmarks_for(tuple(universe)):
        frame = bars[sector_symbol].sort_index().tail(
            cfg.run.data_lookback_days)
        sf = build_feature_frame(frame).assign(close=frame["close"])
        row = _latest_row(sf)
        if row is not None:
            sector_rows[sector_symbol] = row

    # --- Per-symbol loop (mirror of run_daily's loop, archive inputs).
    memory = TradeMemory(cfg.paths.memory_db_path)
    account_equity = float(allowed["budget"]["account_equity"])
    guardian = Guardian(
        GuardianConfig(
            kill_switch_path=cfg.paths.kill_switch_path,
            state_path=cfg.paths.guardian_state_path,
            alert_log_path=cfg.paths.alert_log_path,
            max_position_pct=cfg.sizing.max_position_pct,
        ),
        get_account=lambda: {"equity": _strategy_equity(
            cfg, account_equity)},
        last_data_ts=lambda: decision_time.timestamp(),
        alerter=None,
    )
    candidates, skipped = [], []
    for symbol in universe:
        if symbol in state.submitted_today:
            skipped.append({"symbol": symbol, "stage": "dedupe",
                            "reason": "already submitted today"})
            continue
        frame = bars[symbol].sort_index().tail(cfg.run.data_lookback_days)
        if frame is None or frame.empty:
            skipped.append({"symbol": symbol, "stage": "data",
                            "reason": "market data unavailable"})
            continue
        features = build_feature_frame(frame)
        features = features.assign(close=frame["close"],
                                   volume=frame["volume"])
        row = _latest_row(features)
        if row is None or pd.isna(row.get("close", float("nan"))):
            skipped.append({"symbol": symbol, "stage": "indicators",
                            "reason": "latest indicators unavailable"})
            continue
        direction_series = composite_signal(features).dropna()
        score_series = composite_score(features).dropna()
        quality_series = trend_quality_score(features).dropna()
        if (direction_series.empty or score_series.empty
                or quality_series.empty):
            skipped.append({"symbol": symbol, "stage": "signal",
                            "reason": "signal unavailable"})
            continue
        direction = direction_series.iloc[-1]
        score = score_series.iloc[-1]
        quality = quality_series.iloc[-1]
        if (pd.isna(row.get("rsi_14", float("nan")))
                or pd.isna(row.get("mfi_14", float("nan")))
                or pd.isna(row.get("mom_126_21", float("nan")))):
            skipped.append({"symbol": symbol, "stage": "indicators",
                            "reason": "required indicators unavailable"})
            continue
        if float(row.get("mom_126_21", 0.0)) < cfg.signals.min_momentum:
            skipped.append({"symbol": symbol, "stage": "signal",
                            "reason": "momentum below minimum"})
            continue
        relative_strength = _relative_strength_63(row, benchmark_row)
        if cfg.signals.min_relative_strength_63 > -9:
            if (pd.isna(relative_strength)
                    or relative_strength < cfg.signals.min_relative_strength_63):
                reason = (
                    f"63-day relative strength "
                    f"{relative_strength * 100 if not pd.isna(relative_strength) else float('nan'):.2f}% "
                    f"below {cfg.signals.min_relative_strength_63 * 100:.2f}%"
                )
                skipped.append({"symbol": symbol, "stage": "signal",
                                "reason": reason})
                continue
        sector_benchmark = (sector_benchmark_for(symbol)
                            if cfg.sector.enabled else None)
        sector_relative_strength = _relative_strength_63(
            row, sector_rows.get(sector_benchmark))
        if sector_benchmark and cfg.sector.min_relative_strength_63 > -9:
            if (pd.isna(sector_relative_strength)
                    or sector_relative_strength
                    < cfg.sector.min_relative_strength_63):
                reason = (
                    f"63-day sector relative strength "
                    f"{sector_relative_strength * 100 if not pd.isna(sector_relative_strength) else float('nan'):.2f}% "
                    f"vs {sector_benchmark} below "
                    f"{cfg.sector.min_relative_strength_63 * 100:.2f}%"
                )
                skipped.append({"symbol": symbol, "stage": "signal",
                                "reason": reason})
                continue
        if float(quality) < cfg.signals.min_trend_quality:
            skipped.append({"symbol": symbol, "stage": "signal",
                            "reason": "trend quality below minimum"})
            continue
        raw_quote = quote_for(symbol)
        quote = _quote_with_spread_pct(raw_quote)
        if quote is None:
            skipped.append({"symbol": symbol, "stage": "risk",
                            "reason": "valid quote unavailable"})
            continue
        snap = _decision_snapshot(symbol, direction, row, quote)
        # downside_ok is evaluated with now = the decision time
        # recorded in the log (data_freshness.evaluated_at), NOT the
        # replay's wall clock: the quote age is judged as of the
        # decision, which is the only age the archive can support.
        ok_downside, downside_reason = downside_ok(
            row, quote, cfg, now=decision_time)
        if not ok_downside:
            skipped.append({"symbol": symbol, "stage": "risk",
                            "reason": downside_reason, "quote": quote})
            continue
        warning = memory.flag_if_repeating_loss(snap)
        if warning:
            skipped.append({"symbol": symbol, "stage": "memory",
                            "reason": warning})
            continue
        if direction == "no_trade":
            skipped.append({"symbol": symbol, "stage": "signal",
                            "reason": "no trade signal"})
            continue
        last_price = float(quote.get("ask", 0.0) or 0.0) or float(row["close"])
        rank = _decision_rank(row, quote, float(score), float(quality),
                              relative_strength, sector_relative_strength, cfg)
        if rank["decision_score"] < cfg.signals.min_decision_score:
            reason = (f"decision score {rank['decision_score']:.2f} "
                      f"below minimum {cfg.signals.min_decision_score:.2f}")
            skipped.append({"symbol": symbol, "stage": "signal",
                            "reason": reason})
            continue
        candidates.append({
            "symbol": symbol, "direction": direction,
            "score": float(score), "trend_quality": float(quality),
            "decision_score": rank["decision_score"], "rank": rank,
            "relative_strength_63": relative_strength,
            "sector_benchmark": sector_benchmark,
            "sector_relative_strength_63": sector_relative_strength,
            "row": row, "quote": quote, "last_price": last_price,
            "snapshot": snap,
        })

    candidates.sort(key=lambda item: (item["decision_score"], item["score"],
                                      item["trend_quality"]), reverse=True)
    selected = candidates[:cfg.sizing.target_n_positions]

    # Spread sensitivity (verdict 1): the ordering with the spread
    # component removed from every decision_score. The snapshot
    # spread is 10 bps for every candidate here, so the component is
    # uniform — the question is whether the ORDER (and the tie) is
    # robust to it, and whether the 10.25 cutoff is.
    no_spread_order = sorted(
        candidates,
        key=lambda item: (item["decision_score"]
                          - item["rank"]["components"]["spread"],
                          item["score"], item["trend_quality"]),
        reverse=True)
    diag["spread_component_values"] = {
        c["symbol"]: round(c["rank"]["components"]["spread"], 4)
        for c in candidates}
    diag["no_spread_order"] = [c["symbol"] for c in no_spread_order]
    diag["no_spread_below_cutoff"] = [
        c["symbol"] for c in no_spread_order
        if (c["decision_score"] - c["rank"]["components"]["spread"])
        < cfg.signals.min_decision_score]

    # --- Sizing (mirror of run_daily's sizing loop, dry-run branch).
    # Sizing inputs and where each came from (all preserved artifacts):
    #   account_equity: the log's budget.account_equity (the raw
    #     equity input; the only preserved record of the broker's
    #     equity at decision time).
    #   existing_notional / open_buy_reservations: the log's budget
    #     block (DERIVED intermediates the preview computed — flagged
    #     as derived, not raw; see the independence note in the JSON).
    #   paper_positions (broker positions): NOT in the archive. The
    #     sizing loop needs them for the blocked-symbols check
    #     (untracked broker position) and for existing_notional. The
    #     fresh replay ASSUMES no broker positions in the selected
    #     symbols — that assumption is NOT in the archive and is the
    #     gap behind verdict (3). It is recorded, not hidden.
    #   last_price: the snapshot quote's ask (or the close).
    #   rvol_20 / vol_scale: the bar cache.
    #   caps (max_deployed_pct, max_position_pct): config defaults.
    budget = allowed["budget"]
    equity = _strategy_equity(cfg, account_equity)
    existing_notional = float(budget["existing_notional"])
    reservation_total = float(budget["open_buy_reservations"])
    max_deployed = equity * cfg.sizing.max_deployed_pct
    remaining_budget = max(0.0, max_deployed - existing_notional)
    sizing_inputs = {
        "account_equity": {"value": account_equity,
                           "source": "decision log budget.account_equity"},
        "sizing_equity": {"value": equity,
                          "source": "min(strategy_capital=2500, account_equity)"},
        "existing_notional": {"value": existing_notional,
                              "source": "decision log budget.existing_notional "
                                        "(DERIVED intermediate, not raw)"},
        "open_buy_reservations": {"value": reservation_total,
                                  "source": "decision log budget.open_buy_reservations "
                                            "(DERIVED intermediate, not raw)"},
        "max_deployed": {"value": round(max_deployed, 2),
                         "source": "equity * max_deployed_pct (config 1.00); "
                                   "log budget.max_deployed = "
                                   f"{budget.get('max_deployed')}"},
        "remaining_budget": {"value": round(remaining_budget, 2),
                             "source": "max_deployed - existing_notional; "
                                       "log budget.remaining_budget = "
                                       f"{budget.get('remaining_budget')}"},
        "paper_positions": {"value": "ASSUMED EMPTY — not in the archive",
                            "source": "NO preserved record: no broker_state.json "
                                      "is written by a dry run, and no decision-log "
                                      "block records the broker's positions as raw data"},
        "max_position_pct": {"value": cfg.sizing.max_position_pct,
                             "source": "config default"},
    }
    strategy_symbols = _strategy_owned_symbols(state)
    blocked_symbols = set(state.open_entries)  # + paper_positions (assumed empty)
    eligible_new_count = len([i for i in selected
                              if i["symbol"] not in blocked_symbols])
    target_notional = remaining_budget / max(eligible_new_count, 1)
    sizing_inputs["eligible_new_count"] = {
        "value": eligible_new_count,
        "source": "selected symbols not in open_entries (state file) "
                  "and not in paper_positions (ASSUMED empty)"}
    sizing_inputs["target_notional"] = {
        "value": round(target_notional, 2),
        "source": "remaining_budget / eligible_new_count"}

    orders_preview = []
    for item in selected:
        symbol = item["symbol"]
        if symbol in state.open_entries:
            skipped.append({"symbol": symbol, "stage": "sizing",
                            "reason": "already open"})
            continue
        # No paper_positions record exists in the archive, so the
        # "untracked existing broker position" check cannot be
        # evaluated from preserved artifacts — it is assumed to pass
        # (no broker position in this symbol). See verdict (3).
        price_for_sizing = item["last_price"] or float(item["row"]["close"])
        capped_notional = min(target_notional,
                              equity * cfg.sizing.max_position_pct)
        vol_scale = volatility_scale(float(item["row"].get("rvol_20", float("nan"))), cfg)
        capped_notional *= vol_scale
        qty = max(0, math.floor(capped_notional / max(price_for_sizing, 0.01)))
        if qty <= 0:
            skipped.append({
                "symbol": symbol, "stage": "sizing",
                "reason": "calculated whole-share quantity is zero",
                "price": round(price_for_sizing, 2),
                "target_notional": round(capped_notional, 2)})
            continue
        order = _build_order(symbol, _side_for_signal(item["direction"]),
                             qty, item["quote"], item["direction"], cfg)
        paper_ok, paper_reason = guardian.validate_order(
            order, last_price=price_for_sizing, equity=equity,
            positions={s: {"notional": 0.0} for s in strategy_symbols | {symbol}},
        )
        if not paper_ok:
            skipped.append({"symbol": symbol, "stage": "guardian",
                            "reason": f"paper={paper_reason}",
                            "intended_notional": round(qty * price_for_sizing, 2)})
            continue
        orders_preview.append({
            "symbol": symbol, "direction": item["direction"],
            "decision_score": item["decision_score"],
            "score": item["score"], "trend_quality": item["trend_quality"],
            "last_price": round(price_for_sizing, 2),
            "target_notional": round(capped_notional, 2),
            "intended_notional": round(qty * price_for_sizing, 2),
            "volatility_scale": vol_scale,
            "trail_percent": _trail_percent_for_row(item["row"], cfg),
            "order": order, "dry_run": True,
        })

    return {
        "status": "dry_run",
        "candidates": [{
            "symbol": c["symbol"], "direction": c["direction"],
            "decision_score": round(c["decision_score"], 3),
            "signal_score": round(c["score"], 3),
            "trend_quality": round(c["trend_quality"], 3),
            "relative_strength_63": (None if pd.isna(c["relative_strength_63"])
                                     else round(float(c["relative_strength_63"]), 4)),
            "sector_relative_strength_63": (
                None if pd.isna(c["sector_relative_strength_63"])
                else round(float(c["sector_relative_strength_63"]), 4)),
            "rvol_20": round(float(c["rank"]["rvol_20"]), 4),
            "spread_pct": round(float(c["rank"]["spread_pct"]), 5),
        } for c in candidates],
        "selected": [c["symbol"] for c in selected],
        "orders": orders_preview,
        "skipped": skipped,
        "sizing_inputs": sizing_inputs,
        "diag": diag,
    }


def _orders_simple(orders):
    out = []
    for o in orders:
        order = o.get("order", {})
        out.append({"symbol": o["symbol"], "side": order.get("side"),
                    "qty": order.get("qty"),
                    "order_type": order.get("order_type"),
                    "limit_price": order.get("limit_price")})
    return out


def _skips_simple(skipped):
    return {s["symbol"]: {"stage": s.get("stage"), "reason": s.get("reason")}
            for s in skipped}


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main():
    sess = rr.nyse_sessions()
    trace_day = sess[-1].date().isoformat()
    print(f"trace day (latest completed session): {trace_day}")
    out = {
        "check": "preview-selection-archive-check-v1",
        "synthetic": True,
        "trace_day": trace_day,
        "trace_day_note": (
            "The existing synthetic pass-day fixture from "
            "preview-selection-replay-v1 (8 symbols A-H + SPY, regime "
            "passes, C/D tie, E already open), re-dated to the latest "
            "completed NYSE session. Bars are synthetic; no real data, "
            "no reserved data."),
        "verdicts": {},
        "assertions_passed": False,
    }

    import tempfile
    with tempfile.TemporaryDirectory(prefix="preview-archive-check-") as tmp:
        tmp = Path(tmp)
        fixture_dir = tmp / "fixture"
        rr.write_fixture(fixture_dir, sess, None)
        home_preview = tmp / "home-preview"
        home_preview.mkdir()
        # Seed the state, hash it, then run the preview: the hash
        # proves whether the dry run persisted any state change.
        rr.seed_state(home_preview, sess)
        state_before = hashlib.sha256(
            (home_preview / "strategy_state.json").read_bytes()
        ).hexdigest()
        preview_run = rr.run_actual_preview(fixture_dir, home_preview, sess)
        state_after_bytes = (home_preview / "strategy_state.json").read_bytes()
        state_after_hash = hashlib.sha256(state_after_bytes).hexdigest()
        log = preview_run["decision_log"]
        expected = expected_from_log(log)

        # Sanity: the re-run preview must match the already-verified
        # replay-v1 expected answers.
        assert [c["symbol"] for c in expected["ordered_candidates"]] == EXPECTED_ORDER, (
            f"preview order changed: {expected['ordered_candidates']}")
        assert {c["symbol"]: c["decision_score"]
                for c in expected["ordered_candidates"]} == EXPECTED_SCORES, (
            f"preview scores changed: {expected['ordered_candidates']}")
        assert expected["selected"] == EXPECTED_SELECTED
        assert [(o["symbol"], o["side"], o["qty"])
                for o in expected["new_orders"]] == EXPECTED_ORDERS
        assert expected["skip_reasons"] == {
            k: {"stage": v[0], "reason": v[1]}
            for k, v in EXPECTED_SKIPS.items()}
        assert expected["screened_symbols"] == EXPECTED_SCREENED

        # --- Assemble the archive: ONLY what a normal run preserves.
        bars = load_bar_cache(fixture_dir)
        inventory = archive_inventory(home_preview)
        inventory["state_file_unchanged_by_dry_run"] = (
            state_before == state_after_hash)
        inventory["state_sha256_before"] = state_before[:12]
        inventory["state_sha256_after"] = state_after_hash[:12]
        state_dict = json.loads(state_after_bytes)
        allowed = extract_allowed(log)
        archive = {"bars": bars, "log_allowed": allowed, "state": state_dict}

        # --- The FRESH replay, from the archive only.
        home_fresh = tmp / "home-fresh"
        home_fresh.mkdir()
        fresh = run_archive_replay(archive, home_fresh)

        # --- Compare produced vs expected (outside the fresh replay).
        produced_cands = [{"symbol": c["symbol"],
                           "decision_score": c["decision_score"]}
                          for c in fresh["candidates"]]
        produced_orders = _orders_simple(fresh["orders"])
        produced_skips = _skips_simple(fresh["skipped"])
        produced_scores = {c["symbol"]: c["decision_score"]
                           for c in produced_cands}
        expected_scores = {c["symbol"]: c["decision_score"]
                           for c in expected["ordered_candidates"]}

        v1_order = [c["symbol"] for c in produced_cands] == EXPECTED_ORDER
        v1_scores = produced_scores == expected_scores
        order_list = [c["symbol"] for c in produced_cands]
        v1_tie = (produced_scores.get("D") == produced_scores.get("C")
                  and order_list.index("D") == 4
                  and order_list.index("C") == 5)
        v1_screened = fresh["diag"]["screened_order"] == EXPECTED_SCREENED
        verdict1 = bool(v1_order and v1_scores and v1_tie and v1_screened)

        v2 = produced_skips.get("E") == {"stage": "sizing",
                                         "reason": "already open"}
        verdict2 = bool(v2)

        produced_qty = [(o["symbol"], o["side"], o["qty"])
                        for o in produced_orders]
        expected_qty = [(s, side, q) for (s, side, q) in EXPECTED_ORDERS]
        qty_match_under_assumption = produced_qty == expected_qty
        # Verdict (3) is about derivation from the preserved artifacts
        # ALONE. The quantities match only because the fresh replay
        # assumed the broker held no positions in the selected symbols
        # — an assumption with no preserved record behind it (no
        # broker_state.json is written by a dry run; no decision-log
        # block records the broker's positions as raw data). The
        # assumption is load-bearing: a broker position in a selected
        # symbol would skip it ("untracked existing broker position")
        # and change eligible_new_count, hence target_notional and
        # every quantity. So the quantities are NOT derivable from the
        # preserved artifacts alone.
        verdict3 = False

        out["preview_expected"] = expected
        out["archive_inventory"] = inventory
        out["archive_inputs_used"] = {
            "bars": "fixture bars.json (bar-cache stand-in; "
                    f"{len(bars)} symbols, "
                    f"{len(next(iter(bars.values())))} sessions each)",
            "decision_log_allowed_fields": sorted(allowed.keys()),
            "decision_log_excluded_fields": [
                "candidates", "skipped", "orders", "selected",
                "decision_report", "decision_table", "skip_summary",
                "universe.screened_symbols"],
            "state": "strategy_state.json as the preview left it "
                     "(open_entries, submitted_today, trading_day)",
            "not_used": ["fixture quotes.json (live feed)",
                         "fixture broker_config.json (live broker account)",
                         "replay-v1 intermediate state",
                         "broker positions (not preserved anywhere)"],
        }
        out["fresh_replay"] = {
            "ordered_candidates": produced_cands,
            "selected": fresh["selected"],
            "new_orders": produced_orders,
            "skip_reasons": produced_skips,
            "screened_order": fresh["diag"]["screened_order"],
            "sizing_inputs": fresh["sizing_inputs"],
            "diag": {k: v for k, v in fresh["diag"].items()},
        }
        out["verdicts"] = {
            "1_candidate_order_and_tie": {
                "reproduced": verdict1,
                "produced_order": [c["symbol"] for c in produced_cands],
                "produced_scores": produced_scores,
                "expected_order": EXPECTED_ORDER,
                "expected_scores": EXPECTED_SCORES,
                "tie_D_5th_C_6th": v1_tie,
                "screened_order_matches": v1_screened,
                "spread_component_values": fresh["diag"]["spread_component_values"],
                "no_spread_order": fresh["diag"]["no_spread_order"],
                "no_spread_below_cutoff": fresh["diag"]["no_spread_below_cutoff"],
                "spread_note": (
                    "The spread component is recovered from the decision "
                    "log's quote_snapshot (bid/ask per symbol, 10 bps "
                    "each, component 0.8 for every candidate). With the "
                    "spread component removed the ORDER is unchanged "
                    "(uniform 0.8 shift) and the D/C tie still holds — "
                    "the ordering is robust to the spread component in "
                    "this fixture — but B (11.014 - 0.8 = 10.214) falls "
                    "below the 10.25 cutoff, so the cutoff is NOT robust "
                    "to it."),
            },
            "2_already_open_skip": {
                "reproduced": verdict2,
                "produced": produced_skips.get("E"),
                "expected": {"stage": "sizing", "reason": "already open"},
                "state_open_entries_at_decision": fresh["diag"][
                    "state_open_entries_at_decision"],
                "state_file_unchanged_by_dry_run": inventory[
                    "state_file_unchanged_by_dry_run"],
                "note": (
                    "The preserved strategy_state.json IS the "
                    "at-decision-time state, because the dry-run branch "
                    "returns without state.save() (verified: identical "
                    "SHA-256 before and after the preview). E is in "
                    "open_entries with opened_at on Day 0, so the "
                    "sizing loop's 'already open' skip is derivable "
                    "from the preserved state alone. Caveat: this holds "
                    "for a DRY-RUN preview (the daily preview). A live "
                    "run saves state AFTER the run, so its file would "
                    "be the post-run state, not the decision-time state."),
            },
            "3_proposed_quantities": {
                "reproduced": verdict3,
                "produced_quantities": produced_qty,
                "expected_quantities": expected_qty,
                "match_under_assumption": qty_match_under_assumption,
                "assumption": (
                    "The fresh replay assumed the broker held no "
                    "positions in the selected symbols (F, A, G, D) "
                    "and no open buy orders beyond the budget block's "
                    "derived intermediates. That assumption is NOT in "
                    "the archive: no broker_state.json is written by a "
                    "dry run, and no decision-log block records the "
                    "broker's positions as raw data."),
                "why_load_bearing": (
                    "A broker position in a selected symbol would skip "
                    "it at sizing ('untracked existing broker "
                    "position') and change eligible_new_count, hence "
                    "target_notional and every quantity. The budget "
                    "block's existing_notional covers only strategy "
                    "symbols (open_entries), so it says nothing about "
                    "F/A/G/D as broker positions."),
                "smallest_missing_input": (
                    "The broker's positions at decision time — symbol, "
                    "qty, market notional — for every position held in "
                    "the paper account at the 16:15 decision time."),
                "proposed_recording_location": (
                    "The decision log's budget block: add a "
                    "`broker_positions` list (symbol, qty, market "
                    "notional) alongside existing_notional, recorded "
                    "at decision time before the sizing loop. No new "
                    "file, store, or job: the block already carries "
                    "the budget; this adds the raw positions behind "
                    "it. (Open buy orders are already covered: the "
                    "budget block's open_buy_reservations / "
                    "buy_reservations record them.)"),
            },
        }
        out["new_logging_needed"] = True
        out["recommended_action"] = (
            "Before the next regime-pass day, record the broker's "
            "positions at decision time (symbol, qty, market notional) "
            "in the decision log's budget block as a `broker_positions` "
            "list, alongside existing_notional. That is the one missing "
            "input that blocks reproducing the proposed quantities from "
            "the archive alone. Do not change any logging without the "
            "user's go-ahead.")
        out["assertions_passed"] = True
        (OUT_DIR / "preview-selection-archive-check-v1.json").write_text(
            json.dumps(out, indent=2, default=str))
        print(json.dumps({
            "trace_day": trace_day,
            "verdict_1_candidate_order_and_tie": verdict1,
            "verdict_2_already_open_skip": verdict2,
            "verdict_3_proposed_quantities": verdict3,
            "new_logging_needed": True,
            "assertions_passed": True,
        }, indent=2))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
