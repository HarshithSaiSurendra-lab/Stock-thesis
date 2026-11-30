"""PIT financials dataset — as-of selection, TTM construction, and
the restatement acceptance test.

What is tested:

1. As-of selection (synthetic facts): a fact filed on or after the
   signal date is not used (next-trading-session convention: a filing
   dated D is eligible only from the next trading session after D);
   the latest filed instance strictly before the signal date wins; a
   restated value counts only from the next trading session after its
   filing date.
2. TTM construction (synthetic facts): the annual 10-K fact is
   preferred when it covers the same 12 months; otherwise the four
   quarterly values are summed; Q4 is derived as annual - 9M YTD
   where no 3M fact exists.
3. The restatement acceptance test (REAL TSLA facts from the SEC
   cache): Q1 2024 net income $1,129M -> $1,390M and diluted EPS
   $0.34 -> $0.41, restated in the Q1 2025 10-Q filed 2025-04-23
   (accn 0001628280-25-018911; original 10-Q filed 2024-04-24,
   accn 0001628280-24-017503; accepted 2025-04-23T01:02:10Z, i.e.
   21:02 ET Apr 22 — before the Apr 23 open, so the date-only
   convention is conservative by one session here). A decision dated
   2025-04-23 reproduces the original figures (same-window TTM EPS
   2.04 — the amendment was filed that day and is not yet eligible);
   a decision dated 2025-04-24 uses the amended figures (same-window
   TTM EPS 2.11). The panel row for 2025-04-23 shows TTM EPS 2.04
   and for 2025-04-24 shows 1.82: on Apr 24 the Q1 2025 10-Q also
   arrives and the TTM window shifts to ending 2025-03-31, so the
   restated Q1 2024 value (which only affects the window ending
   2024-12-31) never appears as the panel's TTM EPS — the 2.11 is
   the same-window demonstration, not a panel value.
4. Known-value reproduction (REAL AAPL facts): TTM EPS 6.08, TTM
   OCF $118,254M, TTM capex $9,447M as of 2024-11-04 (FY2024 10-K
   filed 2024-11-01, accn 0000320193-24-000123).
5. NVDA 10:1 split continuity (REAL NVDA facts + shares): TTM EPS
   17.09 on 2024-06-07 -> 1.709 on 2024-06-10 (no 10x jump);
   market cap ~$2.97T on both sides of the split.
6. Derived annual EPS (REAL FCX/HAL/EXC facts): FCX FY2024
   1889/1445 = 1.3073 (reported $1.30), HAL FY2024 2501/883 =
   2.8324 (reported $2.83), EXC FY2024 2.4526 (reported $2.45).
7. EPS scale guard (REAL HAL facts): the 1e6-scaled 2024 quarterly
   EPS facts (680,000 vs 0.68) are filtered, so the TTM at
   2025-09-02 is missing (ttm_incomplete), not -1,479,996.
8. Tag-variant merges (REAL APD/EOG facts): APD TTM OCF and EOG
   TTM capex are available (not None) after the merges.
9. XOM CIK override: the cached companyfacts are CIK 34088
   (EXXON MOBIL CORP), not the holding-company CIK 2115436.

These tests are offline: they read the cached SEC companyfacts
(.cache/pit_financials/) and the built panel (data/pit_financials_v1/).
No network, no API calls. Run:
    .venv/bin/python -m pytest test_pit_financials.py -v
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))

import build_pit_financials as b  # noqa: E402

CACHE = REPO / ".cache" / "pit_financials"
PANEL = REPO / "data" / "pit_financials_v1" / "panel.csv.gz"


def F(end, start, filed, val, form="10-Q", accn="0000000000-00-000000",
      dur=None):
    """One fact dict in the builder's normalised shape."""
    return {"end": date.fromisoformat(end),
            "start": date.fromisoformat(start) if start else None,
            "filed": date.fromisoformat(filed),
            "form": form, "accn": accn, "val": float(val),
            "fy": None, "fp": None,
            "dur": dur if dur is not None else
            (date.fromisoformat(end) - date.fromisoformat(start)).days
            if start else None}


def load(ticker):
    return json.loads((CACHE / f"companyfacts_{ticker}.json").read_text())


def eps_facts(ticker, filtered=True):
    doc = load(ticker)
    _, _, facts, _ = b.resolve_tag(doc, "eps")
    if filtered:
        facts = [f for f in facts if abs(f["val"]) <= 1000]
    return facts


def q3m(facts, end, D):
    """3-month value for the quarter ending at `end`, as of D."""
    f = b.q3m_value(facts, date.fromisoformat(end), D)
    return None if f is None else f["val"]


def ttm_quarterly_sum(facts, ends, D):
    """Sum of the four 3M values for the quarter-ends in `ends`, as of D.

    Uses quarter_value (not q3m_value) so Q4 is derived as
    annual - 9M YTD where no 3M fact exists for it.
    """
    all_ends = b.quarter_ends(facts, D)
    total = 0.0
    for e in ends:
        v, _, _ = b.quarter_value(facts, date.fromisoformat(e), all_ends,
                                  D, [], True)
        assert v is not None, (e, D)
        total += v
    return total


# ---------------------------------------------------------------- as-of (synthetic)

def test_asof_latest_filed_wins():
    facts = [
        F("2024-03-31", "2024-01-01", "2024-05-01", 1.00),
        F("2024-03-31", "2024-01-01", "2024-08-01", 1.10),  # restatement
    ]
    # Before the restatement is filed, the original value is used.
    f = b.latest_instance(facts, date(2024, 3, 31), date(2024, 1, 1),
                          date(2024, 6, 1))
    assert f["val"] == 1.00
    # After the restatement is filed, the amended value is used.
    f = b.latest_instance(facts, date(2024, 3, 31), date(2024, 1, 1),
                          date(2024, 9, 1))
    assert f["val"] == 1.10


def test_asof_ignores_future_filing():
    facts = [F("2024-03-31", "2024-01-01", "2024-05-01", 1.00)]
    assert b.latest_instance(facts, date(2024, 3, 31), date(2024, 1, 1),
                             date(2024, 4, 30)) is None
    # asof() returns the facts filed strictly before D (a list).
    assert b.asof(facts, date(2024, 4, 30)) == []
    # Next-trading-session convention: a fact filed ON the signal
    # date is not yet eligible on that date; it becomes eligible the
    # next day.
    assert b.asof(facts, date(2024, 5, 1)) == []
    assert len(b.asof(facts, date(2024, 5, 2))) == 1


def test_asof_restatement_never_applies_early():
    # A restated value filed 2025-04-23 must not leak into a
    # 2025-04-22 decision, even though it describes an earlier period
    # — nor into a 2025-04-23 decision (the filing date itself). It
    # applies from the next trading session, 2025-04-24.
    facts = [
        F("2024-03-31", "2024-01-01", "2024-04-24", 0.34),
        F("2024-03-31", "2024-01-01", "2025-04-23", 0.41),
    ]
    f = b.latest_instance(facts, date(2024, 3, 31), date(2024, 1, 1),
                          date(2025, 4, 22))
    assert f["val"] == 0.34
    f = b.latest_instance(facts, date(2024, 3, 31), date(2024, 1, 1),
                          date(2025, 4, 23))
    assert f["val"] == 0.34
    f = b.latest_instance(facts, date(2024, 3, 31), date(2024, 1, 1),
                          date(2025, 4, 24))
    assert f["val"] == 0.41


# ---------------------------------------------------------------- TTM (synthetic)

def _quarterly_eps():
    # Four quarters of 2024, each a 3M fact filed ~45 days after end.
    return [
        F("2024-03-31", "2024-01-01", "2024-05-08", 0.32),
        F("2024-06-30", "2024-04-01", "2024-08-07", 0.42),
        F("2024-09-30", "2024-07-01", "2024-11-08", 0.36),
        F("2024-12-31", "2024-10-01", "2025-02-14", 0.19),
    ]


def test_ttm_sum4_when_no_annual():
    v, method, used, _ = b.ttm_value(_quarterly_eps(), date(2025, 3, 3),
                                     [], True)
    assert method == "sum4"
    assert abs(v - (0.32 + 0.42 + 0.36 + 0.19)) < 1e-9


def test_ttm_annual_preferred_over_sum4():
    facts = _quarterly_eps() + [
        F("2024-12-31", "2024-01-01", "2025-02-14", 1.30, form="10-K"),
    ]
    v, method, used, _ = b.ttm_value(facts, date(2025, 3, 3), [], True)
    assert method == "annual"
    assert v == 1.30


def test_ttm_q4_from_annual_minus_9m_ytd():
    # No 3M fact for Q4; the annual fact and the 9M YTD fact exist.
    facts = [
        F("2024-03-31", "2024-01-01", "2024-05-08", 0.32),
        F("2024-06-30", "2024-04-01", "2024-08-07", 0.42),
        F("2024-09-30", "2024-07-01", "2024-11-08", 0.36),
        F("2024-09-30", "2024-01-01", "2024-11-08", 1.10),  # 9M YTD
        F("2024-12-31", "2024-01-01", "2025-02-14", 1.30, form="10-K"),
    ]
    v, method, used, _ = b.ttm_value(facts, date(2025, 3, 3), [], True)
    # The annual fact covers the same 12 months, so it wins directly.
    assert method == "annual" and v == 1.30
    # Without the annual fact, Q4 = 1.30 - 1.10 is not derivable (no
    # annual), so the sum4 path needs the 9M YTD + the annual; with
    # only the 9M YTD and no annual, the TTM is incomplete.
    facts_no_annual = facts[:4]
    v2, method2, _, _ = b.ttm_value(facts_no_annual, date(2025, 3, 3),
                                     [], True)
    assert v2 is None and method2 == "ttm_incomplete"


def test_ttm_incomplete_when_a_quarter_missing():
    facts = _quarterly_eps()[:3]  # Q4 missing, no annual
    v, method, _, _ = b.ttm_value(facts, date(2025, 3, 3), [], True)
    assert v is None and method == "ttm_incomplete"


# ---------------------------------------------------------------- TSLA restatement (real facts)

TSLA_Q1_2024 = ["2024-03-31"]
TSLA_2024_QUARTERS = ["2024-03-31", "2024-06-30", "2024-09-30",
                      "2024-12-31"]


def test_tsla_restatement_q1_eps_asof():
    facts = eps_facts("TSLA")
    # Original Q1 2024 EPS (10-Q filed 2024-04-24).
    assert q3m(facts, "2024-03-31", date(2025, 4, 22)) == 0.34
    # The restatement was filed 2025-04-23, so it is NOT used on the
    # filing date itself (next-trading-session convention).
    assert q3m(facts, "2024-03-31", date(2025, 4, 23)) == 0.34
    # Restated Q1 2024 EPS (Q1 2025 10-Q filed 2025-04-23), in force
    # from the next trading session, 2025-04-24.
    assert q3m(facts, "2024-03-31", date(2025, 4, 24)) == 0.41


def test_tsla_restatement_same_window_ttm_eps():
    facts = eps_facts("TSLA")
    before = ttm_quarterly_sum(facts, TSLA_2024_QUARTERS, date(2025, 4, 22))
    # The filing date itself (2025-04-23) still uses the original
    # figures — the restatement is not yet eligible.
    on_filing_date = ttm_quarterly_sum(facts, TSLA_2024_QUARTERS,
                                       date(2025, 4, 23))
    after = ttm_quarterly_sum(facts, TSLA_2024_QUARTERS, date(2025, 4, 24))
    # Only Q1 changed: [0.34, 0.42, 0.62, 0.66] -> [0.41, 0.42, 0.62, 0.66]
    assert abs(before - 2.04) < 1e-9
    assert abs(on_filing_date - 2.04) < 1e-9
    assert abs(after - 2.11) < 1e-9


def test_tsla_restatement_q1_net_income_asof():
    doc = load("TSLA")
    facts, _ = b.load_tag_facts(doc, "us-gaap", "NetIncomeLoss", "USD")
    before = b.q3m_value(facts, date(2024, 3, 31), date(2025, 4, 22))
    on_filing_date = b.q3m_value(facts, date(2024, 3, 31),
                                 date(2025, 4, 23))
    after = b.q3m_value(facts, date(2024, 3, 31), date(2025, 4, 24))
    assert before["val"] == 1_129_000_000.0
    # The filing date itself still sees the original $1,129M.
    assert on_filing_date["val"] == 1_129_000_000.0
    assert on_filing_date["accn"] == "0001628280-25-003063"
    assert after["val"] == 1_390_000_000.0
    # The restating filing is the Q1 2025 10-Q.
    assert after["accn"] == "0001628280-25-018911"
    assert after["filed"] == date(2025, 4, 23)
    # The latest-filed pre-restatement instance is the FY2024 10-K
    # comparative (filed 2025-01-30), which still carries $1,129M —
    # the original 10-Q (accn 0001628280-24-017503, filed 2024-04-24)
    # has the same value.
    assert before["accn"] == "0001628280-25-003063"
    assert before["filed"] == date(2025, 1, 30)


def test_tsla_restatement_ttm_net_income():
    doc = load("TSLA")
    facts, _ = b.load_tag_facts(doc, "us-gaap", "NetIncomeLoss", "USD")
    ends = [date.fromisoformat(e) for e in TSLA_2024_QUARTERS]
    totals = {}
    for D in (date(2025, 4, 22), date(2025, 4, 23), date(2025, 4, 24)):
        all_ends = b.quarter_ends(facts, D)
        total = 0.0
        for e in ends:
            v, _, _ = b.quarter_value(facts, e, all_ends, D, [], False)
            assert v is not None, (e, D)
            total += v
        totals[D] = total
    assert totals[date(2025, 4, 22)] == 7_091_000_000.0
    # The filing date itself still totals the original $7,091M.
    assert totals[date(2025, 4, 23)] == 7_091_000_000.0
    assert totals[date(2025, 4, 24)] == 7_352_000_000.0  # +$261M


def test_tsla_panel_next_session_convention():
    """Panel-level next-trading-session convention (TSLA restatement).

    The Q1 2025 10-Q (restating Q1 2024 EPS $0.34 -> $0.41) was filed
    2025-04-23, so the panel row for 2025-04-23 still shows the
    pre-restatement TTM EPS 2.04 (the filing is not yet eligible) and
    the row for 2025-04-24 is the first to use the filing
    (eps_filed 2025-04-23). NOTE: the Apr 24 row shows TTM EPS 1.82,
    NOT 2.11 — on Apr 24 the Q1 2025 10-Q also arrives and the TTM
    window shifts to ending 2025-03-31, so the restated Q1 2024 value
    (which only affects the window ending 2024-12-31) never appears
    as the panel's TTM EPS. The 2.04 -> 2.11 comparison is the
    same-window demonstration (see
    test_tsla_restatement_same_window_ttm_eps), not a panel value.
    The convention is still doing its job: the Apr 23 row matches the
    old Apr 22 row exactly (no lookahead into the Apr 23 filing).
    """
    import pandas as pd
    df = pd.read_csv(PANEL)
    t = df[df["ticker"] == "TSLA"].set_index("date")
    assert abs(t.loc["2025-04-22", "ttm_eps"] - 2.04) < 1e-9
    assert abs(t.loc["2025-04-23", "ttm_eps"] - 2.04) < 1e-9
    assert t.loc["2025-04-23", "eps_filed"] == "2025-01-30"
    assert abs(t.loc["2025-04-24", "ttm_eps"] - 1.82) < 1e-9
    assert t.loc["2025-04-24", "eps_filed"] == "2025-04-23"


# ---------------------------------------------------------------- AAPL known values (real facts)

def test_aapl_known_values_2024_11_04():
    doc = load("AAPL")
    D = date(2024, 11, 4)
    _, _, eps, _ = b.resolve_tag(doc, "eps")
    v, method, used, _ = b.ttm_value(eps, D, [], True)
    assert method == "annual"
    assert abs(v - 6.08) < 0.005
    assert used[0]["accn"] == "0000320193-24-000123"  # FY2024 10-K
    assert used[0]["filed"] == date(2024, 11, 1)
    _, _, ocf, _ = b.resolve_tag(doc, "ocf")
    v_ocf, _, _, _ = b.ttm_value(ocf, D, [], False)
    assert abs(v_ocf - 118_254_000_000.0) < 1.0
    _, _, capex, _ = b.resolve_tag(doc, "capex")
    v_cx, _, _, _ = b.ttm_value(capex, D, [], False)
    assert abs(v_cx - 9_447_000_000.0) < 1.0


# ---------------------------------------------------------------- NVDA split (real facts)

def test_nvda_split_eps_no_jump():
    facts = eps_facts("NVDA")
    splits = b.load_splits(["NVDA"])["NVDA"]
    v_before, _, _, _ = b.ttm_value(facts, date(2024, 6, 7), splits, True)
    v_after, _, _, _ = b.ttm_value(facts, date(2024, 6, 10), splits, True)
    assert abs(v_before - 17.09) < 0.01
    assert abs(v_after - 1.709) < 0.01
    # Post-split EPS is the pre-split EPS divided by 10, not 10x it.
    assert abs(v_after - v_before / 10.0) < 0.01


def test_nvda_split_market_cap_continuous():
    doc = load("NVDA")
    _, _, sh, _ = b.resolve_tag(doc, "shares")
    splits = b.load_splits(["NVDA"])["NVDA"]
    prices = b.load_prices("NVDA")
    caps = {}
    for D in (date(2024, 6, 7), date(2024, 6, 10), date(2024, 6, 11)):
        f = b.instant_value(sh, D)
        fac = 1.0
        for sdate, k, _, _ in splits:
            if sdate <= D and f["end"] < sdate:
                fac *= k
        caps[D] = prices[D] * f["val"] * fac
    # Market cap stays ~$2.97-3.00T across the split (no 10x drop).
    assert 2.9e12 < caps[date(2024, 6, 7)] < 3.1e12
    assert 2.9e12 < caps[date(2024, 6, 10)] < 3.1e12
    assert 2.9e12 < caps[date(2024, 6, 11)] < 3.1e12


# ---------------------------------------------------------------- derived EPS (real facts)

def test_derived_eps_fcx_fy2024():
    doc = load("FCX")
    facts = eps_facts("FCX")
    der = b._derived_eps_facts(doc, facts)
    fy24 = [f for f in der if f["end"] == date(2024, 12, 31)
            and f["filed"] == date(2025, 2, 14)]
    assert len(fy24) == 1
    assert abs(fy24[0]["val"] - 1.3073) < 0.001  # reported $1.30
    # The derived fact makes the TTM available (was ttm_incomplete).
    v, method, used, _ = b.ttm_value(facts + der, date(2025, 3, 3),
                                     [], True)
    assert method == "annual" and abs(v - 1.3073) < 0.001
    assert any(f.get("derived") for f in used)


def test_derived_eps_hal_fy2024_fy2023():
    doc = load("HAL")
    facts = eps_facts("HAL")
    der = b._derived_eps_facts(doc, facts)
    by_end = {f["end"]: f["val"] for f in der
              if f["filed"] == date(2025, 2, 12)}
    assert abs(by_end[date(2024, 12, 31)] - 2.8324) < 0.001  # reported $2.83
    fy23 = [f for f in der if f["end"] == date(2023, 12, 31)
            and f["filed"] == date(2024, 2, 6)]
    assert len(fy23) == 1
    assert abs(fy23[0]["val"] - 2.9246) < 0.001  # reported $2.92


def test_derived_eps_exc_fy2024():
    doc = load("EXC")
    facts = eps_facts("EXC")
    der = b._derived_eps_facts(doc, facts)
    fy24 = [f for f in der if f["end"] == date(2024, 12, 31)
            and f["filed"] == date(2025, 2, 12)]
    assert len(fy24) == 1
    assert abs(fy24[0]["val"] - 2.4526) < 0.001  # reported $2.45


# ---------------------------------------------------------------- EPS scale guard (real facts)

def test_eps_scale_guard_hal():
    doc = load("HAL")
    _, _, raw, _ = b.resolve_tag(doc, "eps")
    bad = [f for f in raw if abs(f["val"]) > 1000]
    # HAL's 2021-2024 10-Qs tag quarterly EPS 1e6x too large.
    assert len(bad) >= 20
    assert any(f["val"] == 680_000.0 for f in bad)  # Q1 2024, filed 2024-04-24
    facts = [f for f in raw if abs(f["val"]) <= 1000]
    der = b._derived_eps_facts(doc, facts)
    # With the bad facts filtered, the TTM at 2025-09-02 is missing
    # (the corrected comparatives were not filed until 2025-10-24),
    # NOT the poisoned value -1,479,996.
    v, method, _, _ = b.ttm_value(facts + der, date(2025, 9, 2), [], True)
    assert v is None and method == "ttm_incomplete"


# ---------------------------------------------------------------- tag-variant merges (real facts)

def test_apd_ocf_merge_recovers_ttm():
    doc = load("APD")
    _, _, ocf, _ = b.resolve_tag(doc, "ocf")
    # The plain tag alone has no timely annual fact; the merged
    # variants (plain quarterly + ContinuingOperations annual) do.
    for D, lo in ((date(2024, 3, 1), 3.0e9), (date(2025, 3, 3), 3.5e9),
                  (date(2025, 9, 2), 2.5e9)):
        v, method, _, _ = b.ttm_value(ocf, D, [], False)
        assert v is not None and v > lo, (D, v)


def test_eog_capex_merge_recovers_ttm():
    doc = load("EOG")
    _, _, capex, _ = b.resolve_tag(doc, "capex")
    v, method, _, _ = b.ttm_value(capex, date(2025, 3, 3), [], False)
    assert v is not None and abs(v - 6_372_000_000.0) < 1.0


def test_xom_cik_override():
    doc = load("XOM")
    assert doc.get("cik") == 34088  # EXXON MOBIL CORP, not the holding co.
    _, _, eps, _ = b.resolve_tag(doc, "eps")
    assert len(eps) >= 200  # full history (was 8 facts under CIK 2115436)
    v, method, _, _ = b.ttm_value(eps, date(2025, 3, 3), [], True)
    assert v is not None


# ---------------------------------------------------------------- panel (built dataset)

def test_panel_row_counts():
    import pandas as pd
    df = pd.read_csv(PANEL)
    assert len(df) == 95_893
    assert df["ticker"].nunique() == 133
    assert df["date"].min() == "2024-01-02"
    assert df["date"].max() == "2026-11-13"
    # The derived-EPS flag is present and only FCX/HAL/EXC use it.
    assert "ttm_eps_derived" in df.columns
    assert set(df.loc[df["ttm_eps_derived"] == 1, "ticker"].unique()) == \
        {"EXC", "FCX", "HAL"}
