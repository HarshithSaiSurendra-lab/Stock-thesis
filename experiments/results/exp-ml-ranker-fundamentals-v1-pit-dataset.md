# PIT financials dataset — audit report
## exp-ml-ranker-fundamentals-v1, Step 1 (dataset build)

**Date:** 2026-11-30 (rebuilt under the next-trading-session convention;
see §1). **Builder:** `scripts/build_pit_financials.py`.
**Dataset:** `data/pit_financials_v1/` — `panel.csv.gz` (9.1 MB, **95,893 rows**,
133 tickers, 2024-01-02..2026-11-13), `manifest.json` (158 KB),
`coverage.json` (82 KB). **Tests:** `test_pit_financials.py` — **23 passed**.
**Source:** SEC EDGAR companyfacts + submissions APIs (free, no key),
User-Agent `ATS-research Harshithsai.surendra@gmail.com`, ≤10 req/s.
Raw cache `.cache/pit_financials/` (582 MB, 270 files: 133 companyfacts +
133 submissions + company_tickers.json + 3 re-fetched), gitignored, not committed.
Prices: raw (unadjusted) closes from `.cache/backtest_data`.

**Verdict:** the dataset is usable for the fundamentals challenger, with the
coverage and gaps documented below. Trailing P/E is well covered (93.55%);
FCF yield (74.18%) and net cash / market cap (80.80%) are thinner, driven
mostly by the 18 financials (not defined by rule) and 10 issuers with no
usable share count. Forward P/E and PEG remain **excluded** — the verification
attempt below confirms no point-in-time analyst-estimate source is available
without a paid subscription or a new API key.

---

## 1. Restatement worked example — THE ACCEPTANCE TEST (passes)

**Company:** Tesla, Inc. (TSLA).
**Restated line items:** Q1 2024 net income and diluted EPS.
**Reason (from Tesla's own 10-Q):** adoption of FASB ASU 2023-08 (crypto
assets at fair value); "previously reported periods in 2024 have been
recast"; $236M prior-period adjustment, net of tax.

| | Original | Amended | Change |
|---|---|---|---|
| Q1 2024 net income | $1,129M | $1,390M | +$261M (+23.1%) |
| Q1 2024 diluted EPS | $0.34 | $0.41 | +$0.07 (+20.6%) |

**Filings (acceptance timestamps verified from EDGAR's submissions API,
CIK 1318605, 2026-11-30):**
- Original: Q1 2024 10-Q, filed **2024-04-24**, accepted
  2024-04-24T00:27:48.000Z, accn `0001628280-24-017503`.
- FY2024 10-K, filed **2025-01-30**, accepted 2025-01-30T01:42:33.000Z,
  accn `0001628280-25-003063` — still carried the ORIGINAL $1,129M /
  $0.34 (as a comparative).
- Restatement: Q1 2025 10-Q, filed **2025-04-23**, accepted
  2025-04-23T01:02:10.000Z (= 21:02 ET Tue Apr 22, 2025 — BEFORE the
  Apr 23 open), accn `0001628280-25-018911` — restates Q1 2024 as a
  comparative column.

**Two decision dates (same 12-month window, ending 2024-12-31):**

| Decision date | Q1 2024 EPS used | Quarterly EPS [Q1,Q2,Q3,Q4] | Same-window TTM EPS | TTM net income |
|---|---|---|---|---|
| **2025-04-23** (before amendment is eligible) | $0.34 | [0.34, 0.42, 0.62, 0.66] | **2.04** | $7,091M |
| **2025-04-24** (after amendment is eligible) | $0.41 | [0.41, 0.42, 0.62, 0.66] | **2.11** | $7,352M |

Only Q1 changed; Q2–Q4 are identical on both dates. (A decision on
2025-04-22 also gives 2.04 / $7,091M.) Reproduced from the raw
companyfacts + the filings; locked in as tests
(`test_tsla_restatement_q1_eps_asof`,
`test_tsla_restatement_same_window_ttm_eps`,
`test_tsla_restatement_q1_net_income_asof`,
`test_tsla_restatement_ttm_net_income`, plus the panel-level
`test_tsla_panel_next_session_convention`).

**Next-trading-session convention (applied 2026-11-30; the panel was
rebuilt under it).** The panel only knows the FILING DATE, not the
acceptance timestamp. A filing dated D could have been accepted after
the 16:15 ET decision on D, which would be lookahead. So a filing
dated D is eligible only from the NEXT TRADING SESSION after D. In
the builder this is implemented as a strict fact cutoff (facts filed
strictly before the signal date) plus knowledge dates at each filing's
effective date (the first trading day strictly after the filing date)
— see `build_pit_financials.py` (`_next_session`, `_state_at`, and the
knowledge-date construction in `build_issuer`). Splits are NOT
delayed: a split dated S takes effect on S itself (the price on S is
already split-adjusted), so split dates stay as knowledge dates and
the split cutoff stays inclusive (`sdate <= D` in `split_adjust` and
the shares loop). The NVDA split check still passes exactly after the
rebuild (§3).

For TSLA: the restated value (filed Apr 23) is first usable on Thu
Apr 24, 2025. The panel row for Apr 23 shows TTM EPS **2.04**
(method `annual`, eps_filed 2025-01-30 — the filing is not used on its
own date) and the row for Apr 24 shows **1.82** (method `sum4`,
eps_filed 2025-04-23). Note Apr 24 is 1.82, NOT 2.11: on Apr 24 the
Q1 2025 10-Q also arrives and the TTM window shifts to ending
2025-03-31, so the restated Q1 2024 value (which only affects the
window ending 2024-12-31) never appears as the panel's TTM EPS. The
2.04 → 2.11 comparison above is the same-window demonstration, not a
panel value. The convention is still doing its job: the Apr 23 row
matches the old Apr 22 row exactly (no lookahead into the Apr 23
filing).

**Conservative by one session (TSLA).** The restatement was actually
accepted at 21:02 ET on Tue Apr 22 — before the Apr 23 open — so a
decision on Apr 23 COULD have used the restated $0.41. The date-only
convention delays it to Apr 24 anyway. That one-session delay is the
price of a date-only rule, and it is in the safe direction (never
lookahead). If acceptance timestamps were ever carried into the panel,
Apr 23 could use the restated value; the panel does not carry them.

**Rebuild coverage (train window, 87,514 rows):** trailing P/E 93.55%
(81,872, was 81,873), FCF yield 74.18% (64,917, was 64,922), net cash
/ market cap 80.80% (70,707, was 70,708). The convention shifts
eligibility by one session, so coverage barely moves (7 rows total
across the three features). The panel still has 95,893 rows, 133
tickers, 2024-01-02..2026-11-13.

**Note on /A amendments:** a scan of all 10-K/A and 10-Q/A filings in the
universe found only immaterial restatements (DE rounding; LMT Q1 2016 NI
$794M→$898M, first published in the FY2016 10-K filed 2017-02-09 — the
10-K/A filed 2018-02-16 changed nothing; OCF −0.52%). Material restatements
in this universe are published via regular filings restating comparative
columns (as TSLA did), not via /A amendments. The as-of rule handles both:
a value counts only from the date its restatement was filed.

**Known limitation (annual-branch staleness):** `ttm_value` prefers the
annual 10-K fact when it covers the same 12 months. If a quarterly fact
were restated after the 10-K but before the next 10-Q, the annual fact
would be used until the next quarter arrives. In practice restatements
arrive with the next 10-Q (as TSLA's did), so the TTM window shifts on
the next trading session after the restatement is published and the
staleness never bites. Recorded here; no fix needed for this dataset.

---

## 2. Known-value reproduction — AAPL (passes)

Signal date **2024-11-04** (FY2024 10-K filed 2024-11-01,
accn `0000320193-24-000123`):

| Quantity | Panel value | 10-K value | Match |
|---|---|---|---|
| TTM diluted EPS | 6.08 | 6.08 | exact |
| TTM net income | $93,736M | $93,736M | exact |
| TTM operating cash flow | $118,254M | $118,254M | exact |
| TTM capex | $9,447M | $9,447M | exact |
| Trailing P/E | 36.51 | — | (close 222.01 / 6.08) |

Locked in as `test_aapl_known_values_2024_11_04`.

---

## 3. NVDA 10:1 split verification (passes)

Split **2024-06-10**. Price bars are raw closes; shares are as-reported;
EPS facts filed pre-split are divided by 10 when the signal date is
on/after the split; share counts with an end date before the split are
multiplied by 10. (Trigger differs by design: EPS uses the FILING date —
a filing after the split restates comparative EPS post-split; shares use
the END date — the count is as of the end date.)

| Date | Close | TTM EPS | Trailing P/E | Shares | Market cap |
|---|---|---|---|---|---|
| 2024-06-07 (pre-split) | 1208.88 | 17.09 | 70.74 | 2.46B | $2,973.8B |
| 2024-06-10 (split day) | 121.79 | 1.709 | 71.26 | 24.60B | $2,996.0B |
| 2024-06-11 | 120.91 | 1.709 | 70.75 | 24.60B | $2,974.4B |

No 10x jump in EPS or P/E, no 10x drop in market cap. A naive unadjusted
EPS would give P/E ≈ 7.13 on the split day. NVDA quarterly EPS was
restated post-split ~1 year later in comparatives (Q2 FY2024 2.48 → 0.25,
filed 2024-08-28; FY2024 annual 11.93 → 1.19, filed 2025-02-26) — the
as-of rule picks up each restatement from its filing date. Twelve tickers
had splits in/near the window (AVGO 10:1 2024-07-15, BKNG ~24:1 2026-04-06,
CMG 50:1 2024-06-26, CRWD ~4:1 2026-07-02, DD 1:3 reverse 2026-06-24,
NFLX 10:1 2025-11-17, NOW ~5:1 2025-12-18, NVDA 10:1 2024-06-10,
ORLY 15:1 2025-06-10, PANW 2:1 2024-12-16, SRE 2:1 2023-08-22,
WMT 3:1 2024-02-26). DD's Nov 2025 spin-off (ratio 0.4249) is NOT a split.
Locked in as `test_nvda_split_eps_no_jump`,
`test_nvda_split_market_cap_continuous`.

---

## 4. Coverage report (train window 2024-01-02..2026-08-17, 87,514 rows)

### By feature

| Feature | Covered | Share | Main missing reasons (rows) |
|---|---|---|---|
| Trailing P/E | 81,872 | **93.55%** | ttm_eps_nonpositive 4,067; ttm_incomplete 1,360; no_filing_as_of 215 |
| FCF yield | 64,917 | **74.18%** | financials_fcf_not_defined 11,844; ttm_incomplete 5,790; shares_not_reported 4,606; no_shares_as_of 357 |
| Net cash / market cap | 70,707 | **80.80%** | financials_netcash_not_defined 11,844; shares_not_reported 4,606; no_shares_as_of 357 |

Improvements over the Step 0 audit ceilings (P/E 95.87%, FCF/NC ~82.9%):
the P/E ceiling was not reached because 6 issuers are at 0–50% (see below)
and BLK is sparse; FCF/NC are below ceiling because of the 10 no-shares
issuers (the audit assumed shares would resolve for all but it did not
assume the dei-tag abandonment). The fixes in this build recovered
+2.6pp P/E, +3.4pp FCF, +0.7pp NC vs the first build (90.93% / 70.74% /
80.06%): XOM CIK correction, APD OCF merge, EOG capex merge, derived EPS.

### By issuer — worst covered

**Trailing P/E < 50% (6 issuers):**

| Ticker | P/E cov | Reason |
|---|---|---|
| SNOW | 0.00 | TTM EPS negative all 658 days (genuinely unprofitable) |
| V | 0.00 | No `EarningsPerShareDiluted` tag — Visa reports EPS per share class with dimensions; the plain tag is absent (see §6) |
| BA | 0.21 | TTM EPS negative 521/658 days (losses) |
| INTC | 0.37 | TTM EPS negative 412/658 days |
| CRWD | 0.38 | TTM EPS negative 407/658 days |
| BLK | 0.47 | EPS facts in the SEC API begin with filings dated 2024-11-06 (no_filing_as_of 214 days + ttm_incomplete 135) — a companyfacts coverage gap, not a builder bug |

Next worst: DD 0.52, DOW 0.59, VRTX 0.62, BMY 0.62. 110 issuers have P/E = 1.00.

**FCF yield < 50% (34 issuers) and net cash < 50% (26):** these are
dominated by the 18 financials (FCF/NC = 0.00 by rule — not defined for
banks/insurers) and the 10 no-shares issuers (FCF/NC = 0.00 — no market
cap). 92 issuers have FCF = 1.00; 107 have net cash = 1.00. The only
non-financial, non-no-shares issuer with FCF < 1.00 is driven by
ttm_incomplete (a capex/OCF gap in part of the window).

### By date — is there a collapse date?

**No.** The worst date for every feature is the window start (a ramp, not
a collapse): 2024-01-02 — P/E 0.92, FCF 0.71, NC 0.80. Coverage rises
from there and is flat afterwards: P/E min 0.9098 (2025-07-28), max 0.9549
(2025-02-26); FCF min 0.7143 (2024-01-02), max 0.7594 (2026-02-13).
No single date drops below the start-of-window level. Full per-date
table is in `coverage.json` (`by_date`, 658 entries). (The min/max
dates moved by 1–3 days vs the pre-convention build; the values are
unchanged.)

---

## 5. Forward P/E / PEG verification attempt — EXCLUDED (confirmed)

The audit expected no point-in-time analyst-estimate source; the attempt
below confirms it. Forward P/E and PEG are **not** in the dataset.

| Source checked | What it offers | Why it fails "estimates available on each historical date" |
|---|---|---|
| I/B/E/S (LSEG/Refinitiv) | Dated consensus estimates (the gold standard) | Requires an LSEG/WRDS subscription the project does not have. No free or trial access. Cannot verify without one. |
| FMP analyst-estimates endpoint | `analyst-estimates` by ticker | Rows are keyed by the fiscal period estimated FOR, with no as-of parameter — there is no way to ask "what was the consensus on 2024-06-03". Also requires an API key the project does not have, and the task forbids new keys/subscriptions. Endpoint NOT called (a key would be needed to call it). |
| Earnings-calendar / surprise history | Dated actual-vs-estimate for the just-reported quarter | Covers only the quarter just reported, not a forward consensus for the next 12 months. Cannot construct a forward P/E from it. Rejected as an approximation. |
| Archived consensus (news, press, data vendors) | Occasional dated snapshots | No continuous daily archive of consensus estimates for 133 issuers over 2023–2026. Not a dataset. |

**Outcome:** forward P/E and PEG stay excluded, as the audit decided.
Do not re-attempt without an LSEG/WRDS subscription or a dated
estimates archive with an as-of parameter.

---

## 6. Unmapped issuers and tag gaps

| Concept | Mapped | Unmapped | Unmapped issuers |
|---|---|---|---|
| EPS | 132 | 1 | **V** — no plain `EarningsPerShareDiluted` tag (multi-class EPS, dimensioned). PE = 0.00 for all 658 train days. |
| Net income | 132 | 1 | SPG |
| OCF | 133 | 0 | — |
| Capex | 120 | 13 | BAC, CB, JPM, MS, NEE, O, PLD, PNC, PSA, PSX, USB, WELL, WFC (7 are financials, where FCF is not defined anyway; the 6 non-financials — NEE, O, PLD, PSA, PSX, WELL — lose FCF yield) |
| Cash | 130 | 3 | COF, PNC, WFC (all financials) |
| Marketable securities | 86 | 47 | No short-term-investments line — treated as zero (`zero_assumed`), NOT a gap |
| Debt current | 122 | 11 | BLK, CMG, CRWD, F, GM, ISRG, PANW, PLD, SNOW, SPG, WELL (treated as zero where absent) |
| Debt long | 126 | 7 | CMCSA, CME, GM, ISRG, SNOW, SO, SRE |
| Shares outstanding | 123 | 10 | **CMCSA, CME, F, MA, META, NKE, REGN, SPG, UPS, V** — dei tag abandoned (latest filed 2010–2015) or absent; GOOGL recovered via us-gaap `CommonStockSharesOutstanding`. These 10 lose FCF yield + net cash (no market cap) but keep trailing P/E. |

**Tag-variant handling (all recorded per-issuer in `manifest.json`
`tag_resolution[].resolved`):**
- **OCF merge:** the plain and ContinuingOperations variants are merged
  (union) because they cover complementary periods. APD reports quarterly
  OCF under the plain tag and the annual OCF only under
  ContinuingOperations (the plain tag's annual fact is filed ~2 years
  late, as a comparative). Neither variant alone is complete; the merge
  recovers APD's FCF (0.00 → 1.00). Where the variants disagree on a
  value for the same (end, start) — i.e. discontinued operations — the
  variant that filed that period earliest wins. A blanket merge was
  rejected: 45/133 issuers have value conflicts between OCF variants,
  and 85/133 (debt current) and 76/133 (debt long) have conflicts between
  their variants, so merging is only safe for OCF with the
  earliest-filed conflict rule.
- **Variant selection (other concepts):** by timely coverage — the
  number of distinct period ends ≥ 2023-01-01 with a fact filed within
  120 days — not by latest period end (the old rule picked APD's stale
  plain OCF variant because its latest end was a late-filed comparative).
- **Capex merge (EOG only):** EOG reports capex across two additive tags
  (`PaymentsToAcquireOilAndGasPropertyAndEquipment` +
  `PaymentsToAcquireOtherPropertyPlantAndEquipment`, no standard tag);
  they are summed. EOG's FCF recovered (0.00 → 1.00). Other multi-tag
  capex issuers (CVX, D, VLO, CRM, EQIX, GILD, LLY, SO) use the single
  best standard tag; capex may be understated there (summing risks
  double-counting) — recorded, not fixed.
- **XOM CIK override:** SEC's `company_tickers.json` maps XOM → CIK
  2115436 ("ExxonMobil Holdings Corp", 98 tags, facts only
  2024-12-31..2026-09-30). The operating company is CIK 34088
  ("EXXON MOBIL CORP", 438 tags). XOM is the only such outlier (all other
  tickers ≥ 288 tags, earliest end ≤ 2021). `CIK_OVERRIDES = {"XOM":
  34088}` is in the builder and the manifest. XOM recovered to
  1.00 / 1.00 / 1.00. Note: CIK 34088 facts end 2026-03-31 (the Q2/Q3
  2026 filings appear under the holding CIK), so XOM's TTM carries
  forward the Q1 2026 values for the last ~3 months of the train window
  (stale, not missing, per the audit rule).

---

## 7. Derived annual EPS (FCX, HAL, EXC) — verified, flagged

FCX, HAL (and EXC, found by the same rule) never tag the annual diluted
EPS fact for recent fiscal years, so TTM EPS was `ttm_incomplete`
throughout. The fallback computes annual EPS = annual net income
attributable to common stockholders / annual weighted-average diluted
shares, from the SAME 10-K (paired by accession), only for fiscal years
with NO reported annual EPS fact. Flagged per-row by
`ttm_eps_derived=1` (1,912 panel rows: FCX 721, HAL 595, EXC 596).

**Verification against the 10-Ks (reported diluted EPS):**

| Issuer | Fiscal year | Derived | Reported | Diff |
|---|---|---|---|---|
| HAL | FY2024 | 2501/883 = 2.8324 | $2.83 | exact |
| HAL | FY2023 | 2638/902 = 2.9246 | $2.92 | exact |
| FCX | FY2024 | 1889/1445 = 1.3073 | $1.30 | $0.007 |
| FCX | FY2023 | 1848/1443 = 1.2806 | $1.28 | $0.001 |
| EXC | FY2024 | 2460/1003 = 2.4526 | $2.45 | $0.003 |
| EXC | FY2023 | 2.3350 | $2.34 | $0.005 |
| EXC | FY2022 | 2.1986 | $2.20 | $0.001 |

HAL verified against the 10-K document itself (accn
`0000045012-25-000010`, filed 2025-02-12: "Diluted net income per share
$2.83", "Diluted weighted average common shares outstanding 883"). FCX
and EXC verified against the 10-K figures as reported by multiple
independent sources. FCX's $0.007 gap is because the 10-K's EPS numerator
is $1,883M after a $6M adjustment, not the $1,889M attributable figure —
within the $0.02 tolerance set for this fallback. Result: FCX P/E
0.00 → 1.00; HAL P/E 0.00 → 0.81 (the remaining 0.19 is the HAL scale
error below, not the derived EPS); EXC P/E recovered likewise.

**EPS scale guard (HAL, ICE, TMO):** HAL's 2021–2024 10-Qs tag quarterly
EPS 1e6x too large (680,000 vs 0.68; corrected in 2025 comparatives).
An unfiltered fact poisons the TTM — Q4 = annual − 9M YTD goes deeply
negative (HAL TTM EPS −1,479,996 at 2025-09-02 before the guard).
Per-share facts with |val| > 1000 are dropped as XBRL scale errors (max
legitimate EPS in this universe is BKNG ~$173; ICE 2012 and TMO 2008–2009
have the same defect). Filtered facts are treated as unreported, so HAL's
TTM at 2025-09-02 is now missing (`ttm_incomplete`) — correct, since the
corrected comparatives were not filed until 2025-10-24 — rather than
wrong. The guard is in the builder and locked in as
`test_eps_scale_guard_hal`. LIN's 2018 EPS facts (−375.88) are also
suspect but pre-window and do not affect the panel.

---

## 8. What is usable vs not

**Usable now (for the Feb–Mar 2027 fundamentals evaluation window,
pending the user's confirmation of that window):**
- Trailing P/E for 127 of 133 issuers at ≥ 0.50 coverage (110 at 1.00).
  Missing only where earnings are negative (SNOW, BA, INTC, CRWD — by
  rule), V (tag gap), and BLK (sparse API facts, 0.47).
- FCF yield and net cash / market cap for the 115 non-financial issuers
  with a share count (92 at FCF = 1.00, 107 at NC = 1.00). Financials
  are excluded by rule; the 10 no-shares issuers are excluded by data.
- The as-of discipline is verified end-to-end by the TSLA restatement
  (acceptance test) and the AAPL/NVDA reproductions, with 23 unit tests.
  The panel was rebuilt 2026-11-30 under the next-trading-session
  convention (§1); coverage is unchanged to two decimals.

**Not usable / excluded:**
- Forward P/E and PEG — no point-in-time estimate source (§5).
- V (all three features — no EPS tag, no shares tag).
- The 10 no-shares issuers for FCF yield and net cash (CMCSA, CME, F,
  MA, META, NKE, REGN, SPG, UPS, V).
- The 6 non-financial no-capex issuers for FCF yield (NEE, O, PLD, PSA,
  PSX, WELL).
- HAL's P/E for the quarters whose TTM needs the 1e6-scaled 2024
  quarterly EPS facts (missing until the corrected comparatives were
  filed 2025-10-24).
- BLK's P/E for 2024-01-02..2024-11-05 (no EPS fact filed yet in the
  SEC API).
- XOM's TTM for ~Jun–Aug 2026 is carried forward from Q1 2026 (stale).

**Rules applied (from the audit, unchanged):** missing → exclude the
(issuer, date) pair from BOTH arms, no imputation; TTM EPS ≤ 0 → P/E
missing (`ttm_eps_nonpositive`); FCF yield and net cash keep negative
values as-is; financials excluded from FCF yield + net cash; stale values
carried forward; restatements count only from filing date.

**Reason codes used** (in `pe_reason` / `fcf_reason` / `netcash_reason`):
`no_filing_as_of`, `line_item_not_reported`, `tag_unmapped`,
`ttm_eps_nonpositive`, `financials_fcf_not_defined`,
`financials_netcash_not_defined`, `ttm_incomplete`, `no_price`,
`no_shares_as_of`, `shares_not_reported`.

---

## 9. Reproducibility

```bash
cd ~/workspace/stock-thesis-research   # branch research-historical
.venv/bin/python scripts/build_pit_financials.py --fetch   # SEC API, free
.venv/bin/python scripts/build_pit_financials.py --build   # panel + manifest + coverage
.venv/bin/python -m pytest test_pit_financials.py -v       # 23 passed
```

Re-running `--build` is deterministic from the cache (no network).
Re-running `--fetch` only fetches tickers whose cache files are missing.
The dataset is point-in-time as of the cache: facts are selected by
filing date strictly before the signal date (next-trading-session
convention), so the panel does not change if the cache is re-fetched
later — except that a re-fetch would add newly filed facts
(comparatives/restatements) for later signal dates, which is correct
PIT behaviour for those dates.
