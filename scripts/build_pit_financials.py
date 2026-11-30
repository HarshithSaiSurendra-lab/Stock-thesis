"""Build the point-in-time (PIT) financials dataset for
exp-ml-ranker-fundamentals-v1 (the fundamentals challenger).

Sources: SEC EDGAR companyfacts API + submissions API (free, no key).
User-Agent declared per SEC fair-access rules; <= 10 req/s (we use ~3/s).

As-of rule (from the audit, exact; NEXT-TRADING-SESSION convention
added 2026-11-30): for each (tag, period), take the fact instance
with the latest FILING date strictly BEFORE the signal date. A filing
dated D is eligible only from the next trading session after D — a
filing dated D could have been accepted after the 16:15 ET decision
on D, so using it on D would be lookahead. A restated value counts
only from the next trading session after its restatement was filed.
Splits are NOT delayed: a split dated S takes effect on S itself
(the price on S is already split-adjusted, so per-share values must
be split-adjusted on S too). TTM = the four most recent quarterly
periods as filed strictly before the signal date (annual 10-K fact
where it covers the same 12 months, else the sum of the four
quarterly facts, with Q4 derived as annual minus 9M where no
3-month fact exists).

Split basis: price bars are RAW (unadjusted) closes, so market cap =
raw close x as-reported shares outstanding is on one basis. EPS is
per-share, so pre-split EPS facts are divided by the split factor for
signal dates on/after the split (only facts FILED before the split;
facts filed after the split already restate comparative per-share
figures post-split). Splits are detected from the bars (overnight
close ratio) and confirmed by the shares-outstanding jump.

Features: trailing P/E, FCF yield, net cash / market cap. Forward P/E
and PEG are NOT built (no dated estimates source; see the audit).

Usage:
  .venv/bin/python scripts/build_pit_financials.py --fetch-only
      Fetch + cache raw companyfacts/submissions under
      .cache/pit_financials/ (gitignored). No dataset written.
  .venv/bin/python scripts/build_pit_financials.py --build
      Build data/pit_financials_v1/ from the cache (no network).
  .venv/bin/python scripts/build_pit_financials.py --fetch --build
      Both steps.

$0 spend (SEC API is free). No LLM calls. No training.
"""

from __future__ import annotations

import argparse
import bisect
import json
import math
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests

REPO = Path(__file__).resolve().parent.parent
CACHE = REPO / ".cache" / "pit_financials"
OUT = REPO / "data" / "pit_financials_v1"
BARS = REPO / ".cache" / "backtest_data"

UA = {"User-Agent": "ATS-research Harshithsai.surendra@gmail.com",
      "Accept-Encoding": "gzip, deflate"}
SEC = "https://data.sec.gov"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"

# CIK overrides: the SEC's company_tickers.json maps some tickers to a
# CIK whose companyfacts does not carry the operating company's
# history. XOM -> 2115436 ("ExxonMobil Holdings Corp", 98 tags, facts
# only from 2024-12-31) instead of 34088 ("EXXON MOBIL CORP", the
# operating company with the full filing history). The override is
# used by fetch_all; it is recorded in the dataset manifest.
CIK_OVERRIDES = {"XOM": 34088}

HISTORY_START = date(2023, 1, 1)
PANEL_START = date(2024, 1, 2)
PANEL_END = date(2026, 11, 29)
TRAIN_START = date(2024, 1, 2)
TRAIN_END = date(2026, 8, 17)

# ---------------------------------------------------------------- tags
# Preferred tag first; fallbacks after. A tag is used for an issuer
# only if that issuer actually reports it (checked per issuer).
TAG_SETS = {
    "eps": ["EarningsPerShareDiluted"],
    "net_income": ["NetIncomeLoss"],
    "ocf": [
        "NetCashProvidedByOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByOperatingActivitiesContinuingOperations",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "capex": ["PaymentsToAcquireProductiveAssets",
              "PaymentsToAcquirePropertyPlantAndEquipment"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue"],
    "mkt_secs": ["MarketableSecuritiesCurrent", "ShortTermInvestments",
                 "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
    "debt_current": ["DebtCurrent", "LongTermDebtCurrent",
                     "ShortTermBorrowings", "OtherShortTermBorrowings",
                     "ShortTermDebt", "CommercialPaper"],
    "debt_long": ["LongTermDebt", "LongTermDebtNoncurrent"],
    "shares": [("dei", "EntityCommonStockSharesOutstanding"),
               ("us-gaap", "CommonStockSharesOutstanding")],
}
# The concepts resolved per issuer (the keys of TAG_SETS, in order).
CONCEPTS = list(TAG_SETS)
# Standard split factors (forward) and their reciprocals (reverse).
# A detected overnight price ratio is rounded to the nearest of these.
STANDARD_SPLIT_FACTORS = [2, 3, 4, 5, 6, 8, 10, 15, 20, 24, 25, 50, 100]


def _d(s):
    return date.fromisoformat(s) if isinstance(s, str) else s


def _dur(f):
    if f.get("start"):
        return (_d(f["end"]) - _d(f["start"])).days
    return None


def _fact(f):
    """Normalise one companyfacts fact to a plain dict."""
    return {
        "end": _d(f["end"]),
        "start": _d(f["start"]) if f.get("start") else None,
        "filed": _d(f["filed"]),
        "form": f.get("form", ""),
        "accn": f.get("accn", ""),
        "val": float(f["val"]),
        "fy": f.get("fy"),
        "fp": f.get("fp"),
        "dur": _dur(f),
    }


def load_tag_facts(doc, taxonomy, tag, prefer_unit):
    """All facts for one tag, in the preferred unit if present.

    Returns [] when the tag is absent. When several units exist, the
    preferred unit wins; otherwise the unit with the most facts wins
    (and is reported by the caller via the returned unit name).
    """
    try:
        units = doc["facts"][taxonomy][tag]["units"]
    except KeyError:
        return [], None
    if prefer_unit in units:
        unit = prefer_unit
    else:
        unit = max(units, key=lambda u: len(units[u]))
    return [_fact(f) for f in units[unit]], unit


def _timely_ends(facts):
    """Distinct period ends >= HISTORY_START with at least one fact
    filed within 120 days of the period end (a timely filing).

    Used to pick between tag variants: the variant the issuer
    currently uses is the one whose facts are filed promptly. The
    plain OCF variant for APD has its FY2024 annual fact filed
    2026-11-19 (780 days late, as a comparative in the FY2025 10-K),
    while the ContinuingOperations variant has it filed 2024-11-21
    (52 days) — timely coverage picks the latter. The NVDA capex
    rename is also decided this way (PP&E has 0 timely ends >= 2023;
    ProductiveAssets has ~15).
    """
    ends = {}
    for f in facts:
        if f["end"] >= HISTORY_START:
            ends.setdefault(f["end"], []).append(f)
    n = 0
    for end, fs in ends.items():
        if any((f["filed"] - end).days <= 120 for f in fs):
            n += 1
    return n


def _merge_additive_facts(fa, fb):
    """Sum two additive component tags into one facts list.

    Used for capex when an issuer reports it as two separate lines
    (EOG: oil & gas property capex + other PP&E capex) with no
    standard PP&E/ProductiveAssets tag. For each (end, start), the
    merged value as of a filed date F is the sum of each tag's latest
    instance with filed <= F (each component carried forward per the
    as-of rule). The merged fact's filed date is the later of the two
    components' filed dates (the total is not known until both are
    filed); its accession records both source accessions.
    """
    by_key = {}
    for f in fa:
        by_key.setdefault((f["end"], f["start"]), {"a": [], "b": []})["a"].append(f)
    for f in fb:
        by_key.setdefault((f["end"], f["start"]), {"a": [], "b": []})["b"].append(f)
    merged = []
    for (end, start), d in by_key.items():
        a_list = sorted(d["a"], key=lambda x: (x["filed"], x["accn"]))
        b_list = sorted(d["b"], key=lambda x: (x["filed"], x["accn"]))
        filed_dates = sorted({f["filed"] for f in a_list + b_list})
        for F in filed_dates:
            a = [f for f in a_list if f["filed"] <= F]
            b_ = [f for f in b_list if f["filed"] <= F]
            if not a or not b_:
                continue
            fa_, fb_ = a[-1], b_[-1]
            later = fa_ if fa_["filed"] >= fb_["filed"] else fb_
            merged.append({
                "end": end, "start": start,
                "filed": max(fa_["filed"], fb_["filed"]),
                "form": later["form"],
                "accn": fa_["accn"] + ";" + fb_["accn"],
                "val": fa_["val"] + fb_["val"],
                "fy": fa_["fy"], "fp": fa_["fp"], "dur": fa_["dur"],
            })
    return merged


def _resolve_capex(doc):
    """Capex tag resolution.

    Standard case: pick the best of ProductiveAssets / PP&E by
    timely coverage (see _timely_ends). Additive case (EOG only in
    this universe): the issuer reports capex as two lines — oil &
    gas property capex + other PP&E capex — with no standard tag;
    the two lines are summed (see _merge_additive_facts). When a
    standard tag IS present alongside the oil & gas / other tags
    (CVX, D, VLO, CRM, ...), only the best standard tag is used —
    whether the other tags are additive components or a detail of
    the same line cannot be determined from the facts alone, so
    summing them risks double-counting; those issuers' capex may be
    understated and the limitation is recorded in the audit report.
    """
    og_tag = "PaymentsToAcquireOilAndGasPropertyAndEquipment"
    other_tag = "PaymentsToAcquireOtherPropertyPlantAndEquipment"
    og_facts, _ = load_tag_facts(doc, "us-gaap", og_tag, "USD")
    other_facts, _ = load_tag_facts(doc, "us-gaap", other_tag, "USD")
    std = []
    for tag in ("PaymentsToAcquireProductiveAssets",
                "PaymentsToAcquirePropertyPlantAndEquipment"):
        facts, unit = load_tag_facts(doc, "us-gaap", tag, "USD")
        if facts:
            std.append((tag, facts, unit))
    if og_facts and other_facts and not std:
        merged = _merge_additive_facts(og_facts, other_facts)
        return og_tag + "+" + other_tag, merged, "USD"
    if not std:
        return None, [], None
    best = max(std, key=lambda c: (_timely_ends(c[1]),
                                   max(f["end"] for f in c[1])))
    return best[0], best[1], best[2]


def _resolve_ocf(doc):
    """OCF tag resolution: merge the plain and ContinuingOperations
    variants (union), because they cover complementary periods.

    APD reports quarterly OCF under the plain tag and the annual OCF
    only under the ContinuingOperations tag (the plain tag's annual
    fact is filed ~2 years late, as a comparative in a later 10-K).
    Neither variant alone is complete. The union gives the full
    series. Where the variants disagree on a value for the same
    (end, start) — i.e. the issuer has discontinued operations
    affecting OCF — keep the facts from the variant that filed that
    period's fact earliest (the timely reporter for that period).
    """
    cands = []
    for tag in TAG_SETS["ocf"]:
        facts, unit = load_tag_facts(doc, "us-gaap", tag, "USD")
        if facts:
            cands.append((tag, facts, unit))
    if not cands:
        return None, [], None
    if len(cands) == 1:
        return cands[0][0], cands[0][1], cands[0][2]
    by_key = {}
    for tag, facts, unit in cands:
        for f in facts:
            by_key.setdefault((f["end"], f["start"]), []).append((tag, f))
    merged = []
    for key, items in by_key.items():
        vals = {f["val"] for _, f in items}
        if len(vals) == 1:
            merged.extend(f for _, f in items)
        else:
            # Value conflict (discontinued operations): keep the
            # variant that filed this period's fact earliest.
            by_tag = {}
            for tag, f in items:
                by_tag.setdefault(tag, []).append(f)
            best_tag = min(by_tag,
                           key=lambda tg: min(f["filed"]
                                              for f in by_tag[tg]))
            merged.extend(f for tag, f in items if tag == best_tag)
    seen = set()
    out = []
    for f in merged:
        k = (f["end"], f["start"], f["filed"], f["val"], f["accn"])
        if k not in seen:
            seen.add(k)
            out.append(f)
    label = "+".join(tag for tag, _, _ in cands)
    return label, out, cands[0][2]


def _resolve_shares(doc):
    """Shares outstanding: the one concept that needs a dedicated
    resolver, because the dei cover-page tag is unreliable.

    The dei tag (EntityCommonStockSharesOutstanding) is abandoned by
    10 of the 133 issuers (latest fact 2010-2015, or absent entirely
    for GOOGL/META) and one issuer's latest dei fact is 0.0 (SPG,
    2010). The us-gaap tag (CommonStockSharesOutstanding) is the same
    concept under the other taxonomy and is current for GOOGL
    (single fact per period end — a total across share classes, not
    per-class segments). Resolution: try both tags; keep only facts
    with val > 0 (a 0 share count is invalid data, never a real
    outstanding count); pick the tag whose most recent fact was filed
    latest. If the winning tag's most recent fact predates the
    history window (2023-01-01) the tag is treated as abandoned and
    the issuer has no usable share count (unmapped) — the FCF yield
    and net cash features are then missing for that issuer (trailing
    P/E does not need shares). Weighted-average shares are NOT used
    as a fallback: they are a period average, not the outstanding
    count as of a date, and substituting them would silently change
    the market-cap definition.
    """
    cands = []
    for tax, tag in TAG_SETS["shares"]:
        facts, unit = load_tag_facts(doc, tax, tag, "shares")
        facts = [f for f in facts if f["val"] > 0]
        if facts:
            cands.append((max(f["filed"] for f in facts), tax, tag,
                          facts, unit))
    if not cands:
        return "dei", None, [], None
    latest, tax, tag, facts, unit = max(cands, key=lambda c: c[0])
    if latest < HISTORY_START:
        return tax, None, [], None
    return tax, tag, facts, unit


def _derived_eps_facts(doc, eps_facts):
    """Synthetic annual diluted-EPS facts for fiscal years where the
    issuer does not tag the annual EPS (FCX, HAL) but does tag the
    annual net income attributable to common stockholders and the
    annual weighted-average diluted share count in the 10-K.

    Derived EPS = annual NI (attributable) / annual diluted shares.
    Verified against the 10-Ks: HAL FY2024 2501/883 = 2.8324
    (reported $2.83) and FY2023 2638/902 = 2.9246 (reported $2.92)
    — exact to the cent; FCX FY2024 1889/1445 = 1.3073 (reported
    $1.30) and FY2023 1848/1443 = 1.2806 (reported $1.28) — within
    $0.01 (the 10-K's EPS numerator is $1,883M after a $6M
    adjustment, not the $1,889M attributable figure). Only fills
    fiscal years with NO reported annual EPS fact at all. Synthetic
    facts carry derived=True and are flagged in the panel
    (ttm_eps_derived) and provenance.
    """
    ni_facts = []
    for tag in ("NetIncomeLossAvailableToCommonStockholdersBasic",
                "NetIncomeLoss"):
        facts, _unit = load_tag_facts(doc, "us-gaap", tag, "USD")
        if facts:
            ni_facts = facts
            break
    sh_facts, _unit = load_tag_facts(
        doc, "us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding",
        "shares")
    if not ni_facts or not sh_facts:
        return []
    have_annual = {f["end"] for f in eps_facts
                   if f["dur"] is not None and 350 <= f["dur"] <= 370}
    # Annual NI + shares facts (10-K, ~12M duration), grouped by
    # (fiscal year-end, accession): the numerator and denominator of
    # one derived fact must come from the SAME filing, so a
    # restatement of NI in a later 10-K's comparatives produces a
    # new derived fact filed on that later 10-K's date (not a single
    # fact stamped with the latest comparative's date — that would
    # delay availability by years).
    ni_by = {}
    for f in ni_facts:
        if (f["form"] == "10-K" and f["dur"] is not None
                and 350 <= f["dur"] <= 370):
            ni_by.setdefault((f["end"], f["accn"]), f)
    sh_by = {}
    for f in sh_facts:
        if (f["form"] == "10-K" and f["dur"] is not None
                and 350 <= f["dur"] <= 370):
            sh_by.setdefault((f["end"], f["accn"]), f)
    out = []
    for (end, accn), ni in sorted(ni_by.items()):
        if end in have_annual:
            continue
        sh = sh_by.get((end, accn))
        if sh is None or not sh["val"]:
            continue
        out.append({
            "end": end, "start": ni["start"],
            "filed": ni["filed"],
            "form": "10-K", "accn": accn,
            "val": ni["val"] / sh["val"],
            "fy": ni.get("fy"), "fp": "FY",
            "dur": ni["dur"], "derived": True,
        })
    return out


def resolve_tag(doc, concept):
    """First usable tag variant for a concept, or (None, None, [], None).

    Returns (taxonomy, tag, facts, unit). A tag counts as usable only
    if the issuer reports at least one fact for it. When an issuer
    reports the same concept under more than one tag (a tag rename
    mid-history — e.g. NVDA's capex moved from
    PaymentsToAcquirePropertyPlantAndEquipment, last fact 2020-07-26,
    to PaymentsToAcquireProductiveAssets, current), the variant with
    the most timely period ends wins (see _timely_ends): that is the
    tag the issuer currently uses. Ties break toward the earlier
    entry in TAG_SETS[concept]. The shares and capex concepts have
    dedicated resolvers (_resolve_shares, _resolve_capex).
    """
    if concept == "shares":
        return _resolve_shares(doc)
    if concept == "capex":
        tag, facts, unit = _resolve_capex(doc)
        return ("us-gaap", tag, facts, unit) if tag else ("us-gaap", None, [], None)
    if concept == "ocf":
        tag, facts, unit = _resolve_ocf(doc)
        return ("us-gaap", tag, facts, unit) if tag else ("us-gaap", None, [], None)
    tax = "us-gaap"
    prefer = {"eps": "USD/shares"}.get(concept, "USD")
    best = None
    for tag in TAG_SETS[concept]:
        facts, unit = load_tag_facts(doc, tax, tag, prefer)
        if not facts:
            continue
        # Timely coverage first (the variant the issuer currently
        # uses files promptly); latest period end as the tie-break.
        score = (_timely_ends(facts), max(f["end"] for f in facts))
        if best is None or score > best[0]:
            best = (score, tax, tag, facts, unit)
    if best is None:
        return tax, None, [], None
    return best[1], best[2], best[3], best[4]


def asof(facts, D):
    """Facts filed strictly before D (see the module as-of rule)."""
    return [f for f in facts if f["filed"] < D]


def latest_instance(facts, end, start, D):
    """Latest-filed fact for one (end, start) with filed < D (strictly
    before the signal date; a filing dated D is eligible only from the
    next trading session)."""
    cands = [f for f in facts
             if f["end"] == end and f["start"] == start and f["filed"] < D]
    if not cands:
        return None
    return max(cands, key=lambda f: (f["filed"], f["accn"]))


def ytd_value(facts, end, D):
    """Cumulative (YTD/annual) value through `end`, as of D.

    Among facts ending at `end` filed < D, the one with the longest
    duration is the cumulative figure (3M for Q1, 6M for Q2, 9M for
    Q3, 12M/annual for Q4).
    """
    cands = [f for f in facts if f["end"] == end and f["filed"] < D]
    if not cands:
        return None
    return max(cands, key=lambda f: ((f["dur"] or 0), f["filed"], f["accn"]))


def q3m_value(facts, end, D):
    """3-month value ending at `end`, as of D (None when not reported).
    Facts filed on D itself are not yet eligible (strict cutoff)."""
    cands = [f for f in facts
             if f["end"] == end and f["dur"] is not None
             and 80 <= f["dur"] <= 100 and f["filed"] < D]
    if not cands:
        return None
    return max(cands, key=lambda f: (f["filed"], f["accn"]))


def quarter_ends(facts, D):
    """Distinct period ends of facts filed < D (strictly before D),
    sorted."""
    return sorted({f["end"] for f in facts if f["filed"] < D})


def split_adjust(val, filed, D, splits):
    """Divide a per-share value by each split factor whose split date
    is on/before D and whose filing predates the split.

    A fact filed AFTER a split already restates comparative per-share
    figures post-split, so it is not adjusted again. Returns
    (adjusted_value, applied_factor).
    """
    factor = 1.0
    for sdate, k, _, _ in splits:
        if sdate <= D and filed < sdate:
            factor *= k
    return (val / factor) if factor != 1.0 else val, factor


def quarter_value(facts, E, ends, D, splits, per_share):
    """3-month flow value for the quarter ending at E, as of D.

    Prefers the reported 3-month fact; else derives it as
    YTD(E) - YTD(prior quarter-end). Returns (value, [facts used],
    applied_split_factor) or (None, [], 1.0) when unresolvable.
    """
    q3 = q3m_value(facts, E, D)
    if q3 is not None:
        v, fac = split_adjust(q3["val"], q3["filed"], D, splits) \
            if per_share else (q3["val"], 1.0)
        return v, [q3], fac
    ytd_e = ytd_value(facts, E, D)
    prev = [e for e in ends if e < E]
    if ytd_e is None or not prev:
        return None, [], 1.0
    ytd_p = ytd_value(facts, prev[-1], D)
    if ytd_p is None:
        return None, [], 1.0
    if per_share:
        ve, fe = split_adjust(ytd_e["val"], ytd_e["filed"], D, splits)
        vp, fp = split_adjust(ytd_p["val"], ytd_p["filed"], D, splits)
        return ve - vp, [ytd_e, ytd_p], max(fe, fp)
    return ytd_e["val"] - ytd_p["val"], [ytd_e, ytd_p], 1.0


def ttm_value(facts, D, splits, per_share):
    """TTM flow value for the 12 months ending at the most recent
    quarter-end as of D.

    Prefers the 10-K annual fact when it covers exactly the same 12
    months (the four most recent quarters are one fiscal year);
    otherwise sums the four quarterly values. Returns
    (value, method, [facts used], split_factor) or
    (None, reason, [], 1.0).
    """
    ends = quarter_ends(facts, D)
    if len(ends) < 4:
        return None, "ttm_incomplete", [], 1.0
    last4 = ends[-4:]
    e4 = last4[-1]
    # Annual 10-K fact FIRST: it covers the 12 months ending at e4 by
    # construction (duration 350-370d), so it is the correct TTM even
    # when the quarterly facts are not yet all filed under this tag
    # (e.g. NVDA capex: the tag changed mid-history, so the Q1/Q2
    # FY2024 quarterly facts were only filed later as comparatives,
    # leaving a 273-day gap in the ends list as of Mar 2024 — but the
    # FY2024 annual fact was already filed and covers the same 12
    # months). The consecutive-quarters check below is only needed
    # for the sum-of-four-quarters path.
    annual = [f for f in facts
              if f["end"] == e4 and f["dur"] is not None
              and 350 <= f["dur"] <= 370 and f["filed"] < D]
    if annual:
        f = max(annual, key=lambda x: (x["filed"], x["accn"]))
        v, fac = split_adjust(f["val"], f["filed"], D, splits) \
            if per_share else (f["val"], 1.0)
        return v, "annual", [f], fac
    for a, b in zip(last4, last4[1:]):
        if not (70 <= (b - a).days <= 115):
            return None, "ttm_incomplete", [], 1.0
    total = 0.0
    used, fac_max = [], 1.0
    for E in last4:
        v, uf, fac = quarter_value(facts, E, ends, D, splits, per_share)
        if v is None:
            return None, "ttm_incomplete", [], 1.0
        total += v
        used.extend(uf)
        fac_max = max(fac_max, fac)
    return total, "sum4", used, fac_max


def instant_value(facts, D):
    """Latest-filed snapshot value as of D (balance sheet / shares).
    Facts filed on D itself are not yet eligible (strict cutoff)."""
    cands = [f for f in facts if f["filed"] < D]
    if not cands:
        return None
    return max(cands, key=lambda f: (f["filed"], f["accn"]))


# ---------------------------------------------------------------- splits
def detect_splits(ticker):
    """Detect splits from the raw bars: overnight close ratio far from 1.

    Returns [(split_date, factor, ratio, confirmed)] where factor is
    the forward factor (e.g. 10.0 for 10:1; 1/3 for a 1:3 reverse).
    A ratio that does not round to a standard factor (within 15%)
    is not a split (e.g. a spin-off). Confirmation via the
    shares-outstanding jump is done by confirm_splits().
    """
    b = pd.read_csv(BARS / f"{ticker}.csv", parse_dates=["timestamp"])
    b["d"] = pd.to_datetime(b["timestamp"]).dt.tz_convert(None).dt.normalize()
    b = b.sort_values("d").reset_index(drop=True)
    b["ratio"] = b["close"] / b["close"].shift(1)
    out = []
    for _, row in b.iterrows():
        r = row["ratio"]
        if pd.isna(r) or (0.7 <= r <= 1.4):
            continue
        d = row["d"].date()
        if r < 0.7:
            k = 1.0 / r
            near = min(STANDARD_SPLIT_FACTORS, key=lambda x: abs(x - k) / x)
            if abs(near - k) / near <= 0.15:
                out.append((d, float(near), round(float(r), 4), False))
        else:
            near = min(STANDARD_SPLIT_FACTORS, key=lambda x: abs(x - r) / x)
            if abs(near - r) / near <= 0.15:
                out.append((d, 1.0 / float(near), round(float(r), 4), False))
    return out


def confirm_splits(ticker, splits, shares_facts):
    """Confirm each detected split by the shares-outstanding jump.

    Compares the latest shares fact filed before the split date with
    the earliest shares fact filed on/after it; the ratio should be
    within 25% of the split factor (buybacks/issuance move it a
    little). Returns the splits list with confirmed flags set.
    """
    if not shares_facts:
        return splits
    out = []
    for sdate, factor, ratio, _ in splits:
        before = [f for f in shares_facts if f["filed"] < sdate]
        after = [f for f in shares_facts if f["filed"] >= sdate]
        confirmed = False
        jump = None
        if before and after:
            b = max(before, key=lambda f: (f["filed"], f["accn"]))
            a = min(after, key=lambda f: (f["filed"], f["accn"]))
            if b["val"] > 0:
                jump = a["val"] / b["val"]
                if abs(jump - factor) / factor <= 0.25:
                    confirmed = True
        out.append((sdate, factor, ratio, confirmed))
    return out

# Tags whose facts are per-share (split-adjusted when filed pre-split).
PER_SHARE_TAGS = {"eps"}
# Balance-sheet (instant) tags.
INSTANT_TAGS = {"cash", "mkt_secs", "debt_current", "debt_long", "shares"}
# Flow (duration) tags.
FLOW_TAGS = {"eps", "net_income", "ocf", "capex"}

FINANCIALS_SECTOR_ETF = "XLF"  # sector_map.py: XLF = Financials

REASON_CODES = {
    "no_filing_as_of": "no 10-K/10-Q filed on or before the signal date",
    "line_item_not_reported": "tag not reported by this issuer",
    "tag_unmapped": "no usable tag variant found for this issuer",
    "ttm_eps_nonpositive": "TTM diluted EPS <= 0 (trailing P/E undefined)",
    "financials_fcf_not_defined": "financials: FCF yield not defined",
    "financials_netcash_not_defined": "financials: net cash not defined",
    "ttm_incomplete": "fewer than 4 quarterly periods as of the signal date",
    "no_price": "no price bar for the signal date",
    "no_shares_as_of": "no shares-outstanding fact filed on or before the signal date",
    "shares_not_reported": "no usable shares-outstanding fact (tag absent or abandoned before 2023)",
}


def load_splits(tickers=None):
    """Confirmed splits per ticker, as {ticker: [(date, factor, ratio,
    confirmed)]}. Reads the cached scan (.cache/pit_financials/splits.json)
    when present; otherwise detects + confirms from the bars and shares
    facts (slow) and writes the cache."""
    cache = CACHE / "splits.json"
    if cache.exists():
        raw = json.loads(cache.read_text())
        return {t: [(date.fromisoformat(d), k, r, c) for d, k, r, c in lst]
                for t, lst in raw.items()}
    tickers = tickers or load_universe()
    out = {}
    for t in tickers:
        det = detect_splits(t)
        if not det:
            continue
        doc = json.load(open(CACHE / f"companyfacts_{t}.json"))
        sh = resolve_tag(doc, "shares")[2]
        out[t] = confirm_splits(t, det, sh)
    cache.write_text(json.dumps(
        {t: [(str(d), k, r, c) for d, k, r, c in v]
         for t, v in out.items()}, indent=1))
    return out


# ---------------------------------------------------------------- fetch
def _get(session, url, timeout=120):
    for attempt in range(3):
        r = session.get(url, headers=UA, timeout=timeout)
        if r.status_code == 200:
            return r
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(2.0 * (attempt + 1))
            continue
        r.raise_for_status()
    raise RuntimeError(f"GET failed after 3 attempts: {url}")


def fetch_all(tickers, delay=0.35, force=False):
    """Fetch companyfacts + submissions for every ticker; cache raw JSON."""
    CACHE.mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    tmap_path = CACHE / "company_tickers.json"
    if force or not tmap_path.exists():
        tmap = _get(session, TICKERS_URL).json()
        tmap_path.write_text(json.dumps(tmap))
    else:
        tmap = json.loads(tmap_path.read_text())
    by_ticker = {v["ticker"]: v for v in tmap.values()}
    missing = [t for t in tickers if t not in by_ticker]
    if missing:
        print("WARN tickers with no CIK in company_tickers.json:", missing)
    n_cf = n_sub = 0
    for t in tickers:
        if t not in by_ticker:
            continue
        cik = CIK_OVERRIDES.get(t, int(by_ticker[t]["cik_str"]))
        cik10 = f"{cik:010d}"
        cf_path = CACHE / f"companyfacts_{t}.json"
        if force or not cf_path.exists():
            r = _get(session, f"{SEC}/api/xbrl/companyfacts/CIK{cik10}.json")
            cf_path.write_bytes(r.content)
            n_cf += 1
            time.sleep(delay)
        sub_path = CACHE / f"submissions_{t}.json"
        if force or not sub_path.exists():
            r = _get(session, f"{SEC}/submissions/CIK{cik10}.json")
            sub_path.write_bytes(r.content)
            n_sub += 1
            time.sleep(delay)
    print(f"fetched companyfacts: {n_cf} new, submissions: {n_sub} new; "
          f"cache dir: {CACHE}")


def load_universe():
    """133 issuers from the bars cache (excludes SPY)."""
    tickers = sorted(p.stem for p in BARS.glob("*.csv") if p.stem != "SPY")
    return tickers


def load_trading_days(start="2024-01-02", end="2026-11-29"):
    """Trading days from the SPY bars (session dates, tz-naive)."""
    spy = pd.read_csv(BARS / "SPY.csv", parse_dates=["timestamp"])
    d = pd.to_datetime(spy["timestamp"]).dt.tz_convert(None).dt.normalize()
    days = sorted(d[(d >= start) & (d <= end)])
    return [x.date() for x in days]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--fetch", action="store_true")
    ap.add_argument("--fetch-only", action="store_true")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--force-fetch", action="store_true")
    args = ap.parse_args(argv)
    if args.fetch_only:
        args.fetch = True
    if args.fetch:
        fetch_all(load_universe(), force=args.force_fetch)
    if args.build:
        panel, cov, tag_report = build_panel()
        outdir = REPO / "data" / "pit_financials_v1"
        outdir.mkdir(parents=True, exist_ok=True)
        # flatten rows; list-valued provenance columns become ';'-joined
        rows = []
        for t in sorted(panel):
            for r in panel[t]:
                flat = {}
                for k, v in r.items():
                    if isinstance(v, list):
                        flat[k] = ";".join(str(x) for x in v)
                    else:
                        flat[k] = v
                rows.append(flat)
        df = pd.DataFrame(rows)
        # stable column order: identifiers, features, provenance
        first = ["date", "ticker", "close", "price_date", "market_cap_usd",
                 "shares_outstanding", "shares_date", "shares_accn",
                 "shares_form", "shares_filed", "shares_split_factor",
                 "trailing_pe", "pe_reason",
                 "ttm_eps", "ttm_eps_method", "ttm_eps_split_factor",
                 "eps_accns", "eps_filed", "fcf_yield",
                 "fcf_reason", "ttm_ocf", "ttm_capex", "ttm_fcf",
                 "fcf_accns", "fcf_filed", "net_cash_to_mktcap",
                 "netcash_reason", "net_cash_usd", "cash_usd",
                 "mkt_secs_usd", "debt_current_usd", "debt_long_usd",
                 "netcash_accns", "netcash_filed", "zero_assumed"]
        cols = [c for c in first if c in df.columns] + \
               [c for c in df.columns if c not in first]
        df = df[cols].sort_values(["date", "ticker"]).reset_index(drop=True)
        df.to_csv(outdir / "panel.csv.gz", index=False, compression="gzip")
        # manifest
        manifest = {
            "dataset": "pit_financials_v1",
            "universe": load_universe(),
            "n_tickers": len(panel),
            "window": {"panel_start": str(PANEL_START),
                       "panel_end": str(PANEL_END),
                       "history_start": str(HISTORY_START),
                       "train_window": [str(TRAIN_START), str(TRAIN_END)]},
            "features": {
                "trailing_pe": ("signal-date close / TTM diluted EPS; "
                                "TTM EPS = annual 10-K fact where it "
                                "covers the same 12 months, else sum of "
                                "the 4 most recent quarterly facts, "
                                "all as filed strictly before the signal "
                                "date; pre-split-filed EPS facts are "
                                "divided by the split factor when the "
                                "signal date is on/after the split"),
                "fcf_yield": ("(TTM operating cash flow - TTM capex) / "
                              "market cap; TTM built the same way as EPS"),
                "net_cash_to_mktcap": ("(cash + marketable securities - "
                                       "total debt) / market cap, from the "
                                       "latest filed balance sheet as of "
                                       "the start of the signal date "
                                       "(snapshot, not TTM)"),
                "market_cap": ("signal-date close (RAW, unadjusted) x "
                               "latest filed shares outstanding "
                               "(dei EntityCommonStockSharesOutstanding)"),
            },
            "as_of_rule": ("for each (tag, period), the fact instance "
                           "with the latest filing date strictly before "
                           "the signal date; a filing dated D is eligible "
                           "only from the next trading session after D "
                           "(a filing dated D could have been accepted "
                           "after the 16:15 ET decision on D); a restated "
                           "value counts only from the next trading "
                           "session after its restatement was filed; "
                           "splits are NOT delayed — a split dated S "
                           "takes effect on S itself"),
            "tag_mapping": {c: TAG_SETS[c] for c in TAG_SETS},
            "cik_overrides": CIK_OVERRIDES,
            "derived_eps": {
                "rule": ("annual diluted EPS = annual net income "
                         "attributable to common stockholders / annual "
                         "weighted-average diluted shares, computed only "
                         "for fiscal years with NO reported annual EPS "
                         "fact; numerator and denominator from the SAME "
                         "10-K (paired by accession); flagged per-row by "
                         "ttm_eps_derived=1"),
                "issuers": ["EXC", "FCX", "HAL"],
                "verification": {
                    "HAL FY2024": "2501/883 = 2.8324 vs reported $2.83 (exact)",
                    "HAL FY2023": "2638/902 = 2.9246 vs reported $2.92 (exact)",
                    "FCX FY2024": "1889/1445 = 1.3073 vs reported $1.30 (within $0.01)",
                    "FCX FY2023": "1848/1443 = 1.2806 vs reported $1.28 (within $0.01)",
                    "EXC FY2024": "2460/1003 = 2.4526 vs reported $2.45 (within $0.01)",
                    "EXC FY2023": "2.3350 vs reported $2.34 (within $0.01)",
                    "EXC FY2022": "2.1986 vs reported $2.20 (within $0.01)",
                },
            },
            "data_quality_guards": {
                "eps_scale": ("per-share facts with |val| > 1000 are "
                              "dropped as XBRL scale errors (HAL 2021-2024 "
                              "10-Qs tag quarterly EPS 1e6x too large, e.g. "
                              "680,000 vs 0.68; ICE 2012; TMO 2008-2009); "
                              "max legitimate EPS in this universe is BKNG "
                              "~$173; an unfiltered 1e6-scaled fact poisons "
                              "the TTM via Q4 = annual - 9M YTD"),
                "ocf_merge": ("plain + ContinuingOperations OCF variants "
                              "are merged (union); they cover complementary "
                              "periods (APD: quarterly under plain, annual "
                              "only under ContinuingOperations); value "
                              "conflicts for the same (end, start) resolve "
                              "to the variant that filed that period "
                              "earliest"),
                "capex_merge": ("EOG merges the additive pair "
                                "PaymentsToAcquireOilAndGasPropertyAndEquipment "
                                "+ PaymentsToAcquireOtherPropertyPlantAndEquipment; "
                                "other issuers use the single best standard "
                                "tag by timely coverage"),
            },
            "tag_resolution": tag_report,
            "splits": {t: [(str(d), k, r, c) for d, k, r, c in v]
                       for t, v in load_splits().items()},
            "reason_codes": sorted({r for col in cov["reason_counts"]
                                    for r in cov["reason_counts"][col]}),
            "coverage_train_window": cov,
            "source": ("SEC EDGAR companyfacts + submissions APIs; "
                       "prices: .cache/backtest_data (raw closes)"),
            "built_at": datetime.now(timezone.utc).isoformat(),
            "build_script": "scripts/build_pit_financials.py",
        }
        (outdir / "manifest.json").write_text(json.dumps(manifest, indent=1))
        (outdir / "coverage.json").write_text(json.dumps(cov, indent=1))
        print(f"panel: {len(df)} rows, {df['ticker'].nunique()} tickers, "
              f"{df['date'].min()}..{df['date'].max()}")
        for c in ("trailing_pe", "fcf_yield", "net_cash_to_mktcap"):
            bf = cov["by_feature"][c]
            print(f"  {c}: covered {bf['share'] * 100:.2f}% "
                  f"({bf['covered']}/{bf['total']}) in train window")
        print(f"wrote {outdir / 'panel.csv.gz'}")
        print(f"wrote {outdir / 'manifest.json'}")
        print(f"wrote {outdir / 'coverage.json'}")
    if not args.fetch and not args.build:
        ap.print_help()
    return 0


# ---------------------------------------------------------------- panel
def load_prices(ticker):
    """Raw closes from the bars cache: {date: close}."""
    b = pd.read_csv(BARS / f"{ticker}.csv", parse_dates=["timestamp"])
    d = pd.to_datetime(b["timestamp"]).dt.tz_convert(None).dt.normalize()
    return {x.date(): float(c) for x, c in zip(d, b["close"])}


def financial_tickers():
    """XLF (Financials) issuers from the repo's sector map."""
    sys.path.insert(0, str(REPO))
    from sector_map import SECTOR_BENCHMARKS_BY_SYMBOL
    return {s for s, v in SECTOR_BENCHMARKS_BY_SYMBOL.items()
            if v == FINANCIALS_SECTOR_ETF}


def _accns(facts):
    return ";".join(sorted({f["accn"] for f in facts}))


def _forms(facts):
    return ";".join(sorted({f["form"] for f in facts}))


def _filed_max(facts):
    return max(f["filed"] for f in facts).isoformat() if facts else ""


def _next_session(F, days):
    """First trading day in `days` strictly after date F, or None if
    there is none within the panel (the filing never becomes eligible
    inside the panel). This is the EFFECTIVE date of a filing dated F
    under the next-trading-session convention."""
    i = bisect.bisect_right(days, F)
    return days[i] if i < len(days) else None


def build_issuer(ticker, days, doc, prices, splits, is_financial):
    """Per-issuer panel rows + tag mapping + provenance states.

    The as-of state changes only at filing dates (and split dates),
    so the state is computed at each knowledge date and forward-filled
    to trading days. Prices are daily.
    Returns (rows, tag_report, prov_states).
    """
    resolved, tag_report = {}, {}
    for concept in TAG_SETS:
        tax, tag, facts, unit = resolve_tag(doc, concept)
        resolved[concept] = (tag, facts)
        tag_report[concept] = {"tag": tag, "unit": unit,
                               "n_facts": len(facts)}
    # EPS scale guard: drop per-share facts with |val| > 1000. No
    # issuer in this universe reports diluted EPS above ~$200 (max
    # legitimate is BKNG ~$173); the facts above $1000 are XBRL
    # scale errors (HAL's 2021-2024 10-Qs tag quarterly EPS 1e6x too
    # large — 680,000 vs 0.68, corrected in 2025 comparatives; ICE
    # 2012 and TMO 2008-2009 have the same defect). An unfiltered
    # 1e6-scaled fact poisons the TTM: Q4 = annual - 9M YTD goes
    # deeply negative (HAL TTM EPS -1,479,996 at 2025-09-02 before
    # this guard). Filtered facts are treated as unreported.
    eps_tag, eps_facts = resolved["eps"]
    n_before = len(eps_facts)
    eps_facts = [f for f in eps_facts if abs(f["val"]) <= 1000]
    if len(eps_facts) != n_before:
        resolved["eps"] = (eps_tag, eps_facts)
        tag_report["eps"]["n_eps_scale_filtered"] = n_before - len(eps_facts)
    # Derived annual EPS: fills fiscal years where the issuer never
    # tags the annual EPS fact (FCX, HAL) — see _derived_eps_facts.
    # Appended before the knowledge dates are computed, so the
    # derived facts' filing dates (the 10-K dates) are included.
    eps_tag, eps_facts = resolved["eps"]
    derived = _derived_eps_facts(doc, eps_facts)
    if derived:
        resolved["eps"] = (eps_tag, eps_facts + derived)
        tag_report["eps"]["n_derived_annual"] = len(derived)
    # Knowledge dates: the dates the as-of state can CHANGE.
    # Next-trading-session convention (2026-11-30): a filing dated F
    # is eligible only from the next trading session after F, so a
    # filing creates a knowledge date at its EFFECTIVE date (the first
    # trading day in `days` strictly after F), not at F itself.
    # Splits are NOT delayed: a split dated S takes effect on S
    # itself, so split dates are knowledge dates as before. The state
    # at a knowledge date K is computed with facts filed strictly
    # before K (see _state_at) and splits effective on/before K (see
    # split_adjust and the shares loop), so the panel loop's "latest
    # knowledge date <= D" lookup gives the correct state for trading
    # day D: facts filed < D, splits with sdate <= D. WARNING: do not
    # "simplify" this to bisect_left in the panel loop (that would
    # delay splits too) or to filed < D in the fact selectors alone
    # (that would delay a filing until the NEXT knowledge date, which
    # can be months later, not the next trading session).
    kdates = set()
    for concept in ("eps", "ocf", "capex", "cash", "shares"):
        _, facts = resolved[concept]
        for f in facts:
            if f["filed"] >= date(2022, 1, 1):
                eff = _next_session(f["filed"], days)
                if eff is not None:
                    kdates.add(eff)
    for sdate, _, _, _ in splits:
        kdates.add(sdate)
    kdates.add(days[0])
    kdates = sorted(k for k in kdates if k <= days[-1])
    # state at each knowledge date
    states = {}  # knowledge date -> state dict
    for K in kdates:
        st = _state_at(ticker, K, resolved, splits, is_financial)
        states[K] = st
    kd = sorted(states)
    rows, prov_states = [], {}
    for D in days:
        # latest knowledge date <= D
        i = bisect.bisect_right(kd, D) - 1
        if i < 0:
            st = None
        else:
            st = states[kd[i]]
        price = prices.get(D)
        rows.append(_row_for_day(ticker, D, price, st,
                                 kd[i] if i >= 0 else None, is_financial))
        if i >= 0 and kd[i] not in prov_states:
            prov_states[kd[i].isoformat()] = st["provenance"]
    return rows, tag_report, prov_states


def _state_at(ticker, K, resolved, splits, is_financial):
    """As-of feature components at knowledge date K.

    Facts are selected with filed < K (strictly before K): a filing
    dated K is eligible only from the next trading session after K
    (see the module as-of rule). Splits use sdate <= K — a split
    dated K takes effect on K itself, so the split cutoff is inclusive
    while the fact cutoff is strict. The two cutoffs differ by design.
    """
    eps_tag, eps_facts = resolved["eps"]
    ocf_tag, ocf_facts = resolved["ocf"]
    capex_tag, capex_facts = resolved["capex"]
    cash_tag, cash_facts = resolved["cash"]
    mkt_tag, mkt_facts = resolved["mkt_secs"]
    dc_tag, dc_facts = resolved["debt_current"]
    dl_tag, dl_facts = resolved["debt_long"]
    sh_tag, sh_facts = resolved["shares"]
    any_filed = any(f["filed"] < K for _, facts in resolved.values()
                    for f in facts)
    prov = {"knowledge_date": K.isoformat()}
    st = {"ttm_eps": None, "ttm_eps_method": "", "ttm_eps_facts": [],
          "ttm_eps_split": 1.0, "ttm_eps_reason": "",
          "ttm_eps_derived": False,
          "ttm_ocf": None, "ttm_ocf_facts": [], "ttm_ocf_reason": "",
          "ttm_capex": None, "ttm_capex_facts": [], "ttm_capex_reason": "",
          "cash": None, "cash_fact": None, "cash_reason": "",
          "mkt_secs": None, "mkt_secs_fact": None, "mkt_secs_zero": False,
          "debt_current": None, "debt_current_fact": None,
          "debt_current_zero": False,
          "debt_long": None, "debt_long_fact": None, "debt_long_zero": False,
          "shares": None, "shares_fact": None, "shares_reason": "",
          "shares_split_factor": 1.0}
    if not any_filed:
        for key in ("ttm_eps_reason", "ttm_ocf_reason", "ttm_capex_reason",
                    "cash_reason", "shares_reason"):
            st[key] = "no_filing_as_of"
        # Keep the provenance shape complete: _row_for_day reads
        # provenance["zero_assumed"] unconditionally.
        prov.update({"ttm_eps": None, "ttm_ocf": None, "ttm_capex": None,
                     "cash": None, "mkt_secs": None, "debt_current": None,
                     "debt_long": None, "shares": None,
                     "zero_assumed": []})
        st["provenance"] = prov
        return st
    # --- TTM flows
    v, method, used, fac = ttm_value(eps_facts, K, splits, True)
    if v is None:
        st["ttm_eps_reason"] = method  # 'ttm_incomplete'
    else:
        st["ttm_eps"], st["ttm_eps_method"] = v, method
        st["ttm_eps_facts"], st["ttm_eps_split"] = used, fac
        st["ttm_eps_derived"] = any(f.get("derived") for f in used)
    v, method, used, _ = ttm_value(ocf_facts, K, splits, False)
    if v is None:
        st["ttm_ocf_reason"] = method
    else:
        st["ttm_ocf"], st["ttm_ocf_facts"] = v, used
    v, method, used, _ = ttm_value(capex_facts, K, splits, False)
    if v is None:
        st["ttm_capex_reason"] = method
    else:
        st["ttm_capex"], st["ttm_capex_facts"] = v, used
    # --- balance sheet (instant)
    f = instant_value(cash_facts, K)
    if f is None:
        st["cash_reason"] = ("line_item_not_reported" if cash_tag is None
                             else "no_filing_as_of")
    else:
        st["cash"], st["cash_fact"] = f["val"], f
    f = instant_value(mkt_facts, K)
    if f is None:
        # no short-term investments line: genuinely zero for this issuer
        st["mkt_secs"], st["mkt_secs_zero"] = 0.0, True
    else:
        st["mkt_secs"], st["mkt_secs_fact"] = f["val"], f
    f = instant_value(dc_facts, K)
    if f is None:
        st["debt_current"], st["debt_current_zero"] = 0.0, True
    else:
        st["debt_current"], st["debt_current_fact"] = f["val"], f
    f = instant_value(dl_facts, K)
    if f is None:
        st["debt_long"], st["debt_long_zero"] = 0.0, True
    else:
        st["debt_long"], st["debt_long_fact"] = f["val"], f
    if sh_tag is None:
        # No usable shares-outstanding tag (absent, or abandoned
        # before the history window): the share count is not
        # reported, so market cap — and the two features that divide
        # by it — are missing for this issuer. Trailing P/E does not
        # need shares and is unaffected.
        st["shares_reason"] = "shares_not_reported"
    else:
        f = instant_value(sh_facts, K)
        if f is None:
            st["shares_reason"] = "no_shares_as_of"
        else:
            # Split-basis: the share count is a snapshot as of the
            # fact's END date. A count measured before a split is
            # pre-split; for a signal date on/after the split it must
            # be MULTIPLIED by the split factor, or market cap (raw
            # close x shares) drops by the factor at the split (NVDA:
            # $2,974B -> $300B). A fact whose end date is on/after
            # the split already counts post-split shares and is NOT
            # adjusted. (The trigger is the END date, not the filing
            # date: the count is as of the end date. Contrast EPS,
            # where the trigger is the filing date because a filing
            # after the split restates the EPS.)
            fac = 1.0
            for sdate, k, _, _ in splits:
                if sdate <= K and f["end"] < sdate:
                    fac *= k
            st["shares"], st["shares_fact"] = f["val"] * fac, f
            st["shares_split_factor"] = fac
    # --- provenance (component-level, keyed by knowledge date)
    def _pf(facts):
        return [{"accn": f["accn"], "form": f["form"],
                 "filed": f["filed"].isoformat(),
                 "end": f["end"].isoformat(), "val": f["val"]}
                for f in facts]
    prov["ttm_eps"] = {"method": st["ttm_eps_method"],
                       "split_factor": st["ttm_eps_split"],
                       "derived": st["ttm_eps_derived"],
                       "facts": _pf(st["ttm_eps_facts"]),
                       "reason": st["ttm_eps_reason"]}
    prov["ttm_ocf"] = {"facts": _pf(st["ttm_ocf_facts"]),
                       "reason": st["ttm_ocf_reason"]}
    prov["ttm_capex"] = {"facts": _pf(st["ttm_capex_facts"]),
                         "reason": st["ttm_capex_reason"]}
    for key, fk in (("cash", "cash_fact"), ("mkt_secs", "mkt_secs_fact"),
                    ("debt_current", "debt_current_fact"),
                    ("debt_long", "debt_long_fact"),
                    ("shares", "shares_fact")):
        f = st[fk]
        prov[key] = (_pf([f])[0] if f is not None else None)
    if prov["shares"] is not None:
        prov["shares"]["split_factor"] = st["shares_split_factor"]
    prov["zero_assumed"] = [c for c, z in
                            (("mkt_secs", st["mkt_secs_zero"]),
                             ("debt_current", st["debt_current_zero"]),
                             ("debt_long", st["debt_long_zero"])) if z]
    st["provenance"] = prov
    return st


def _row_for_day(ticker, D, price, st, state_date, is_financial=False):
    """One panel row: features + provenance columns + reason codes."""
    r = {"ticker": ticker, "date": D.isoformat(),
         "close": price, "price_date": D.isoformat(),
         "state_date": state_date.isoformat() if state_date else "",
         "market_cap_usd": None, "shares_outstanding": None,
         "shares_date": "", "shares_accn": "", "shares_form": "",
         "shares_filed": "",
         "ttm_eps": None, "ttm_eps_method": "", "ttm_eps_split_factor": 1.0,
         "ttm_eps_derived": 0,
         "eps_accns": "", "eps_filed": "",
         "trailing_pe": None, "pe_reason": "",
         "ttm_ocf": None, "ttm_capex": None, "ttm_fcf": None,
         "fcf_accns": "", "fcf_filed": "",
         "fcf_yield": None, "fcf_reason": "",
         "cash_usd": None, "mkt_secs_usd": None, "debt_current_usd": None,
         "debt_long_usd": None, "net_cash_usd": None,
         "netcash_accns": "", "netcash_filed": "",
         "net_cash_to_mktcap": None, "netcash_reason": "",
         "zero_assumed": ""}
    if st is None:
        for k in ("pe_reason", "fcf_reason", "netcash_reason"):
            r[k] = "no_filing_as_of"
        return r
    if price is None:
        for k in ("pe_reason", "fcf_reason", "netcash_reason"):
            r[k] = "no_price"
        return r
    # shares / market cap. Trailing P/E does NOT need shares, so a
    # missing share count only blocks the two market-cap features
    # (FCF yield, net cash / market cap); the P/E is still computed
    # below from price and TTM EPS.
    mc = None
    if st["shares"] is not None and st["shares_fact"] is not None:
        r["shares_outstanding"] = st["shares"]
        r["shares_date"] = st["shares_fact"]["end"].isoformat()
        r["shares_accn"] = st["shares_fact"]["accn"]
        r["shares_form"] = st["shares_fact"]["form"]
        r["shares_filed"] = st["shares_fact"]["filed"].isoformat()
        r["shares_split_factor"] = st["shares_split_factor"]
        r["market_cap_usd"] = price * st["shares"]
        mc = r["market_cap_usd"]
    else:
        r["fcf_reason"] = r["netcash_reason"] = (
            st["shares_reason"] or "no_shares_as_of")
    # trailing P/E
    if st["ttm_eps"] is not None:
        r["ttm_eps"] = round(st["ttm_eps"], 6)
        r["ttm_eps_method"] = st["ttm_eps_method"]
        r["ttm_eps_split_factor"] = st["ttm_eps_split"]
        r["ttm_eps_derived"] = 1 if st["ttm_eps_derived"] else 0
        r["eps_accns"] = _accns(st["ttm_eps_facts"])
        r["eps_filed"] = _filed_max(st["ttm_eps_facts"])
        if st["ttm_eps"] <= 0:
            r["pe_reason"] = "ttm_eps_nonpositive"
        else:
            r["trailing_pe"] = round(price / st["ttm_eps"], 4)
    else:
        r["pe_reason"] = st["ttm_eps_reason"] or "ttm_incomplete"
    # FCF yield (not defined for financials)
    if is_financial:
        r["fcf_yield"] = None
        r["fcf_reason"] = "financials_fcf_not_defined"
    elif mc is None:
        pass  # reason already set above (no usable share count)
    elif st["ttm_ocf"] is not None and st["ttm_capex"] is not None:
        r["ttm_ocf"], r["ttm_capex"] = st["ttm_ocf"], st["ttm_capex"]
        r["ttm_fcf"] = st["ttm_ocf"] - st["ttm_capex"]
        r["fcf_accns"] = _accns(st["ttm_ocf_facts"] + st["ttm_capex_facts"])
        r["fcf_filed"] = _filed_max(st["ttm_ocf_facts"] +
                                    st["ttm_capex_facts"])
        r["fcf_yield"] = round(r["ttm_fcf"] / mc, 6)
    else:
        r["fcf_reason"] = (st["ttm_ocf_reason"] or st["ttm_capex_reason"]
                           or "ttm_incomplete")
    # net cash (not defined for financials)
    if is_financial:
        r["net_cash_to_mktcap"] = None
        r["netcash_reason"] = "financials_netcash_not_defined"
    elif mc is None:
        pass  # reason already set above (no usable share count)
    elif st["cash"] is not None:
        r["cash_usd"] = st["cash"]
        r["mkt_secs_usd"] = st["mkt_secs"]
        r["debt_current_usd"] = st["debt_current"]
        r["debt_long_usd"] = st["debt_long"]
        r["net_cash_usd"] = (st["cash"] + st["mkt_secs"]
                             - st["debt_current"] - st["debt_long"])
        ncf = [f for f in (st["cash_fact"], st["mkt_secs_fact"],
                           st["debt_current_fact"], st["debt_long_fact"])
               if f is not None]
        r["netcash_accns"] = _accns(ncf)
        r["netcash_filed"] = _filed_max(ncf)
        r["net_cash_to_mktcap"] = round(r["net_cash_usd"] / mc, 6)
    else:
        r["netcash_reason"] = st["cash_reason"] or "line_item_not_reported"
    r["zero_assumed"] = ";".join(st["provenance"]["zero_assumed"])
    return r


def build_panel(tickers=None, verbose=True):
    """Build the full panel: {ticker: [row, ...]} plus the train-window
    coverage report and the per-concept tag-resolution report."""
    tickers = tickers or load_universe()
    days = load_trading_days()
    fin = financial_tickers()
    splits = load_splits(tickers)
    panel = {}
    tag_report = {}
    for t in tickers:
        doc = json.load(open(CACHE / f"companyfacts_{t}.json"))
        resolved = {}
        for concept in CONCEPTS:
            tax, tag, facts, unit = resolve_tag(doc, concept)
            resolved[concept] = facts
            tag_report.setdefault(concept, {"mapped": [], "unmapped": [],
                                            "resolved": {}})
            (tag_report[concept]["mapped"] if tag else
             tag_report[concept]["unmapped"]).append(t)
            if tag:
                tag_report[concept]["resolved"][t] = tag
        prices = load_prices(t)
        rows, tag_rep, prov = build_issuer(t, days, doc, prices,
                                           splits.get(t, []),
                                           t in fin)
        panel[t] = rows
        if verbose:
            print(f"  {t}: {len(rows)} rows "
                  f"(state changes: {len(set(r['eps_filed'] for r in rows))} "
                  f"distinct PE filing dates)")
    df = pd.DataFrame([r for rows in panel.values() for r in rows])
    cov = coverage_report(df)
    return panel, cov, tag_report


# ---------------------------------------------------------------- coverage
def coverage_report(panel, train_start="2024-01-02", train_end="2026-08-17"):
    """Coverage by feature, by issuer, by date (train window)."""
    p = panel[(panel["date"] >= train_start) & (panel["date"] <= train_end)]
    total = len(p)
    out = {"train_window": [train_start, train_end], "train_rows": total,
           "by_feature": {}, "by_issuer": {}, "by_date": {},
           "reason_counts": {}}
    feats = [("trailing_pe", "pe_reason"),
             ("fcf_yield", "fcf_reason"),
             ("net_cash_to_mktcap", "netcash_reason")]
    for col, rcol in feats:
        covered = p[col].notna().sum()
        out["by_feature"][col] = {
            "covered": int(covered), "total": total,
            "share": round(float(covered) / total, 4) if total else None}
        out["reason_counts"][col] = (
            p.loc[p[col].isna(), rcol].value_counts().to_dict())
    by_iss = {}
    for t, g in p.groupby("ticker"):
        by_iss[t] = {col: round(float(g[col].notna().mean()), 4)
                     for col, _ in feats}
    out["by_issuer"] = by_iss
    by_date = {}
    for d, g in p.groupby("date"):
        by_date[d] = {col: round(float(g[col].notna().mean()), 4)
                      for col, _ in feats}
    out["by_date"] = by_date
    return out


# ---------------------------------------------------------------- amendments
def scan_amendments(tickers):
    """Find restatement cases: /A filings whose facts differ from the
    original filing's facts for the same (tag, end, start).

    Returns a list of dicts: ticker, amendment form/accession/filed,
    original accession/filed, tag, period end, original value,
    amended value. Only feature-relevant tags are compared.
    """
    tags = {"NetIncomeLoss", "EarningsPerShareDiluted",
            "NetCashProvidedByOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivities",
            "PaymentsToAcquirePropertyPlantAndEquipment",
            "CashAndCashEquivalentsAtCarryingValue",
            "MarketableSecuritiesCurrent", "LongTermDebt", "LongTermDebtCurrent"}
    results = []
    for t in tickers:
        sp = CACHE / f"submissions_{t}.json"
        cf = CACHE / f"companyfacts_{t}.json"
        if not sp.exists() or not cf.exists():
            continue
        subs = json.loads(sp.read_text())
        recent = subs.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        accns = recent.get("accessionNumber", [])
        fdates = recent.get("filingDate", [])
        amends = [(a, f, d) for a, f, d in zip(accns, forms, fdates)
                  if f.endswith("/A") and f in ("10-K/A", "10-Q/A")]
        if not amends:
            continue
        doc = json.loads(cf.read_text())
        # index facts by (tag, end, start)
        by_key = {}
        for tax in ("us-gaap", "dei"):
            for tag, tdoc in doc["facts"].get(tax, {}).items():
                if tag not in tags:
                    continue
                for unit, facts in tdoc["units"].items():
                    for f in facts:
                        key = (tag, f["end"], f.get("start"))
                        by_key.setdefault(key, []).append(
                            (f["accn"], f["filed"], f["form"], f["val"]))
        for accn, form, fdate in amends:
            for (tag, end, start), insts in by_key.items():
                amd = [x for x in insts if x[0] == accn]
                orig = [x for x in insts if x[0] != accn]
                for a in amd:
                    for o in orig:
                        if o[1] < a[1] and o[3] != a[3]:
                            results.append({
                                "ticker": t, "tag": tag, "end": end,
                                "start": start,
                                "original_val": o[3], "original_accn": o[0],
                                "original_filed": o[1], "original_form": o[2],
                                "amended_val": a[3], "amended_accn": accn,
                                "amended_filed": a[1],
                                "amended_form": form})
                            break
                    else:
                        continue
                    break
    return results


if __name__ == "__main__":
    raise SystemExit(main())
