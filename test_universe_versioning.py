"""Universe versioning — a verifiable candidate list going forward.

Every decision log records the version of the CONFIGURED candidate
list it used, and the list's symbols are preserved in an immutable
snapshot under that version. The version is content-addressed (a hash
of the universe definition), so a changed list always means a changed
version, and the same version always means the same list. Historical
results that used the 2026 seed list are labelled FIXED-UNIVERSE
REPLAYS — they carry no version, because the list was never versioned
then.

Decision-log `universe` block:
  {"version", "source", "configured_count", "snapshot_path",
   "screened_count", "screened_symbols", "screened_note"}
On a regime-blocked day the run stops before screening, so the block
distinguishes the configured list (recorded, 133) from the stocks
actually screened (0). On a normal day it records the survivors of
select_universe as the actually-screened list. The scheduled-preview
receipt carries the same `universe_version` alongside the log path.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from config import TradingConfig  # noqa: E402
from universe import (  # noqa: E402
    ensure_universe_snapshot,
    universe_snapshot_dir,
    universe_version,
)
from test_b13_soak_readiness import (  # noqa: E402
    _frame,
    _guard_timing,
    _latest_decision_log,
    _run_main,
    _sessions,
)
from test_b19_spread_logging import _write_fixture  # noqa: E402


def _cfg(symbols=("AAA", "BBB", "CCC"), tmp_path=None):
    cfg = TradingConfig.from_env()
    cfg.universe.seed_symbols = tuple(symbols)
    cfg.universe.universe_source = "seed"
    if tmp_path is not None:
        cfg.run.decision_log_dir = str(tmp_path / "decision_logs")
    return cfg


# ------------------------------------------------------- version (unit)

def test_universe_version_is_deterministic():
    """The same configured list + thresholds always give the same
    12-char version."""
    cfg = _cfg()
    v1 = universe_version(cfg)
    v2 = universe_version(cfg)
    assert v1 == v2
    assert len(v1) == 12
    assert all(c in "0123456789abcdef" for c in v1)


def test_universe_version_is_order_independent():
    """The version hashes the SORTED list, so the same symbols in a
    different order give the same version."""
    cfg_a = _cfg(("AAA", "BBB", "CCC"))
    cfg_b = _cfg(("CCC", "AAA", "BBB"))
    assert universe_version(cfg_a) == universe_version(cfg_b)


def test_universe_version_changes_when_a_symbol_is_added_or_removed():
    """Adding or removing a symbol changes the version — a changed
    list always means a changed version."""
    base = universe_version(_cfg(("AAA", "BBB", "CCC")))
    added = universe_version(_cfg(("AAA", "BBB", "CCC", "DDD")))
    removed = universe_version(_cfg(("AAA", "BBB")))
    assert added != base
    assert removed != base
    assert added != removed


def test_universe_version_changes_when_a_threshold_changes():
    """Changing a screen threshold changes the version — the version
    identifies the universe DEFINITION, not just the symbol list."""
    cfg = _cfg()
    base = universe_version(cfg)
    cfg.universe.min_price = 10.0
    assert universe_version(cfg) != base
    cfg.universe.min_price = 5.0
    cfg.universe.universe_source = "alpaca"
    assert universe_version(cfg) != base


def test_universe_version_matches_a_manual_sha256():
    """The version is exactly the first 12 chars of the SHA-256 of
    the canonical definition string — no hidden inputs."""
    cfg = _cfg(("AAA", "BBB"))
    payload = "\n".join([
        "source=seed",
        f"min_dollar_volume={cfg.universe.min_dollar_volume}",
        f"min_price={cfg.universe.min_price}",
        f"max_spread_pct={cfg.universe.max_spread_pct}",
        f"max_candidates={cfg.universe.max_candidates}",
        "symbols=AAA,BBB",
    ])
    expected = hashlib.sha256(payload.encode()).hexdigest()[:12]
    assert universe_version(cfg) == expected


# ------------------------------------------------------ snapshot (unit)

def test_ensure_universe_snapshot_writes_and_preserves_symbols(tmp_path):
    """The snapshot is written under its version and carries the full
    sorted symbol list, the source, and the screen thresholds."""
    cfg = _cfg(("CCC", "AAA", "BBB"), tmp_path)
    path = ensure_universe_snapshot(cfg)
    assert path.name == f"{universe_version(cfg)}.json"
    assert path.parent == universe_snapshot_dir(cfg)
    snap = json.loads(path.read_text())
    assert snap["version"] == universe_version(cfg)
    assert snap["source"] == "seed"
    assert snap["symbols"] == ["AAA", "BBB", "CCC"]
    assert snap["count"] == 3
    assert snap["min_dollar_volume"] == cfg.universe.min_dollar_volume
    assert snap["min_price"] == cfg.universe.min_price
    assert snap["max_spread_pct"] == cfg.universe.max_spread_pct
    assert snap["max_candidates"] == cfg.universe.max_candidates
    assert snap["created_at"]


def test_ensure_universe_snapshot_never_overwrites(tmp_path):
    """A second call with the same list does NOT rewrite the snapshot
    — the snapshot is immutable, and the same version always means
    the same list."""
    cfg = _cfg(("AAA", "BBB"), tmp_path)
    path = ensure_universe_snapshot(cfg)
    original = path.read_text()
    mtime = path.stat().st_mtime
    # Corrupt the file's mtime by re-calling after a delay is not
    # needed: a rewrite would change the content (created_at).
    path2 = ensure_universe_snapshot(cfg)
    assert path2 == path
    assert path.read_text() == original
    assert path.stat().st_mtime == mtime


def test_ensure_universe_snapshot_new_version_on_list_change(tmp_path):
    """Changing the list writes a NEW snapshot under the new version
    and leaves the old one untouched."""
    cfg = _cfg(("AAA", "BBB"), tmp_path)
    old_path = ensure_universe_snapshot(cfg)
    old_text = old_path.read_text()
    cfg.universe.seed_symbols = ("AAA", "BBB", "DDD")
    new_path = ensure_universe_snapshot(cfg)
    assert new_path != old_path
    assert new_path.exists()
    assert old_path.read_text() == old_text
    assert json.loads(new_path.read_text())["symbols"] == ["AAA", "BBB", "DDD"]
    assert json.loads(old_path.read_text())["symbols"] == ["AAA", "BBB"]


# ------------------------------------------- decision log (e2e via main.py)

def test_e2e_regime_blocked_log_records_configured_list_and_zero_screened(tmp_path):
    """Regime-blocked day: the run stops before screening, so the
    decision log distinguishes the CONFIGURED list (recorded, 133)
    from the stocks ACTUALLY screened (0). The snapshot preserves the
    133 symbols under the recorded version."""
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    # SPY in a steady -0.8%/day downtrend: below SMA-50/200, negative
    # momentum, deep 63-day drawdown — the regime gate blocks.
    _write_fixture(fixture, spy_cycle=(-0.008,), quoted_spread_bps=10.0)

    rc, out = _run_main(home, fixture,
                        ["--dry-run", "--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["status"] == "regime_blocked", out
    uni = log["universe"]
    # The configured list is the production 133-symbol seed list.
    assert uni["configured_count"] == 133
    assert uni["source"] == "seed"
    assert len(uni["version"]) == 12
    # Nothing was screened: the regime check stopped the run first.
    assert uni["screened_count"] == 0
    assert uni["screened_symbols"] == []
    assert "regime" in uni["screened_note"]
    assert "0 stocks screened" in uni["screened_note"]
    # The snapshot preserves the underlying symbols under the version.
    snap_path = Path(uni["snapshot_path"])
    assert snap_path.exists()
    assert snap_path.name == f"{uni['version']}.json"
    snap = json.loads(snap_path.read_text())
    assert snap["version"] == uni["version"]
    assert snap["count"] == 133
    assert len(snap["symbols"]) == 133
    assert snap["symbols"] == sorted(snap["symbols"])
    # The snapshot lives alongside the decision logs, under .cache.
    assert "universe_snapshots" in str(snap_path)


def test_e2e_dry_run_log_records_the_actually_screened_stocks(tmp_path):
    """Normal (dry-run) day: the decision log records the survivors of
    select_universe as the actually-screened list, against the same
    configured version."""
    _guard_timing()
    home = tmp_path / "home"
    fixture = tmp_path / "fixture"
    home.mkdir(parents=True)
    # SPY in a mild uptrend so the regime gate passes; NVDA/AMD ride
    # the same uptrend cycle and qualify, AAPL/MSFT ride a downtrend
    # and do not qualify as candidates — but the SCREEN is what the
    # universe block records, not the candidates.
    _write_fixture(fixture, spy_cycle=(0.0012,), quoted_spread_bps=10.0)

    rc, out = _run_main(home, fixture,
                        ["--dry-run", "--mode", "regular", "--broker", "fake"])
    assert rc == 0, out
    log = _latest_decision_log(home)
    assert log["status"] == "dry_run", out
    uni = log["universe"]
    assert uni["configured_count"] == 133
    assert uni["source"] == "seed"
    assert len(uni["version"]) == 12
    # The screen ran: the survivors are the fixture symbols that
    # passed dollar-volume / price / spread (a subset of the 133).
    assert uni["screened_count"] > 0
    assert uni["screened_count"] <= 133
    assert uni["screened_count"] == len(uni["screened_symbols"])
    assert set(uni["screened_symbols"]) <= set(
        json.loads(Path(uni["snapshot_path"]).read_text())["symbols"])
    assert "screened by dollar volume" in uni["screened_note"]
    # The version is the same configured list as the regime-blocked
    # run (same seed symbols, source, thresholds) — the version does
    # not change with market data.
    assert uni["version"] == universe_version(
        TradingConfig.from_env())
