# exp-ml-ranker-fundamentals-v1 — Step 0 point-in-time coverage audit

Audit date: 2026-11-29. Auditor: Milo. Status: COMPLETE.
Design: `experiments/exp-ml-ranker-fundamentals-v1-design.md` (registered
2026-11-29, before any training). No training has been done. Nothing in
this audit changes the January ranker, the January base, or the January
gate.

## Method

For each of the five features the audit establishes: the source, the
as-of rule (the value knowable ON the signal date), the coverage that
can be measured from data on disk, the missing-value rule, and the
negative-earnings rule — all decided BEFORE training, per the design
doc. Where the data does not exist on disk, the audit says so and
identifies the build that would create it, rather than approximating
a value.

Sources checked (all read directly, Nov 29, 2026):
- Repo data inventory: `data/edgar_excerpts/` and
  `data/edgar_excerpts_v2/` (risk-factor text excerpts + Haiku scores
  only — no financial statements, no estimates). Grep for
  free_cash_flow / balance_sheet / income_statement / analyst
  estimates / IBES / Zacks across the repo (excluding .venv/.cache)
  returns only incidental hits (Equibles speaker files, LLM score
  JSONs, PROGRESS.md) — no financials dataset, no estimates dataset,
  no XBRL parsing machinery exists.
- Filing inventory: the parent filing-delta delta table
  (`experiments/results/exp-filing-delta-v1-delta-table.json`) —
  1,166 filings (888 10-Q, 278 10-K), 133 tickers, filing dates
  2023-09-27..2026-08-12. This is the inventory of filings the v2
  excerpts builder successfully processed.
- Price bars: `.cache/backtest_data/` (134 CSVs — 133 issuers + SPY).
  Train window 2024-01-02..2026-08-17 = 658 sessions.
- Sector map: `sector_map.py` (`SECTOR_BENCHMARKS_BY_SYMBOL`) —
  symbol -> sector ETF; XLF (Financials) = 18 of 133 symbols.
- Analyst estimates: web search, Nov 29, 2026 (FMP docs/SDK
  references; IBES access via LSEG/WRDS libguide).
- SEC EDGAR APIs: SEC's own API documentation (sec.gov) — verified
  Nov 29, 2026.

## Coverage proxy (filing inventory — the ceiling for trailing features)

Measured from the delta-table inventory, 133 issuers x 658 train
days = 87,514 issuer-days. For each (issuer, signal date): the most
recent 10-K/10-Q filed on or before that date.

- No prior filing: 2,444 issuer-days (2.79%) — concentrated at the
  window start (the inventory begins 2023-09-27).
- Filing age (days since the most recent filing): median 59, p90
  185, max 734.
- Share with a filing <= 365 days old: **95.87%**. This is the
  CEILING for any trailing fundamental: a TTM value needs filings
  covering the last four quarters, so a filing within the last year
  is necessary but not sufficient.
- Share with a filing <= 120 days old: 79.62%; <= 90 days: 71.90%.
  The as-of fundamental is typically 1–2 quarters stale — that is
  inherent (fundamentals refresh quarterly) and is the same
  staleness the market faces. It is not "fixed".
- Filings per issuer: min 3, median 9, max 12; 2 issuers with <4
  filings (CMCSA, NKE). 10-K present for 131 of 133 issuers
  (missing: CMCSA, UNH).
- Inter-filing gap: median 91 days (quarterly cadence), p90 182,
  max 735.

The inventory has HOLES — it is the set of filings the excerpts
builder processed, not the complete EDGAR record. Longest gaps:
CMG 735 days (2024-04-25 -> 2026-04-30), OXY 652 days, BA 467,
MRK 459, HAL 457. CMG files quarterly; a 735-day gap means ~7
quarters of CMG filings are absent from the inventory (extraction
failure or builder gap, not CMG failing to file). Consequence for
the build: the PIT financials dataset must NOT reuse this
inventory as its filing list — it must go to EDGAR directly
(submissions API) for completeness. The 95.87% is therefore a
ceiling measured on a holey inventory; the true filing coverage
from EDGAR directly is higher, and the real per-feature coverage
is measured by the build, not by this audit.

## Per-feature verdicts

### 1. Trailing P/E — CONDITIONAL (testable after the PIT build)

- Source: SEC EDGAR companyfacts API (verified: no authentication
  or API key; declare a User-Agent with contact; <= 10 req/s) —
  TTM net income / diluted EPS, plus price from the bars. Ticker ->
  CIK map from sec.gov/files/company_tickers.json.
- As-of rule: for each (tag, period), take the fact instance with
  the latest FILING date on or before the signal date. A restated
  value counts only from the date its restatement was filed — never
  a later restatement applied to an earlier signal date. (A 10-K
  repeats the prior two years, so the same period appears in
  several filings; the as-of selection, not the latest filing,
  is what makes this point-in-time.) TTM = the four most recent
  quarterly periods as filed on or before the signal date.
  Price = the signal date's close.
- Coverage: ceiling 95.87% of issuer-days (filing within 365d),
  before line-item gaps and before the negative-earnings
  exclusion (count unknown until the build; the build reports it).
  Real coverage is measured by the build.
- Negative earnings: TTM EPS <= 0 -> the (issuer, date) pair is
  EXCLUDED from the comparison in both arms (see the missing-value
  rule). A negative P/E is not a value signal — it would rank the
  deepest losers as "cheapest" — and capping or transforming it
  would inject an arbitrary scale.
- Verdict: CONDITIONAL on the PIT financials build (below). No
  training until the build exists and coverage is measured.

### 2. Forward P/E — EXCLUDED (audit outcome, not a training result)

- The requirement (design doc): DATED HISTORICAL ANALYST
  ESTIMATES. Today's estimates cannot reconstruct what the model
  knew then.
- What exists: I/B/E/S is the standard source (Summary History =
  monthly consensus snapshots; Detail History = daily
  analyst-level forecasts). Access is via LSEG Workspace / WRDS —
  an institutional subscription. This project has no subscription,
  no API key, and no authorised data purchase. It is not available
  to us.
- What was checked and rejected: Financial Modeling Prep's
  analyst-estimates endpoint returns forward consensus BY FISCAL
  PERIOD — parameters (symbol, period, limit), rows shaped
  {date, estimated revenue, estimated EBITDA, estimated net
  income, estimated EPS} where `date` is the fiscal period the
  estimate is FOR. There is no as-of parameter and no dated
  revision history: it cannot answer "what was the consensus EPS
  estimate on 2024-06-15?" It returns the current consensus for
  upcoming periods. That is not point-in-time data.
- Also considered and rejected: the earnings-calendar surprise
  history (dated, but it is the estimate for the just-reported
  quarter — backward-looking once reported, not a forward
  consensus on arbitrary signal dates). Using it for forward P/E
  would be an approximation; the design doc forbids approximating.
- Verdict: EXCLUDED. Documented, not approximated. If a dated
  estimates source ever becomes available (subscription or a
  verified point-in-time archive), this is re-audited — it is not
  re-litigated from today's estimates.

### 3. PEG — EXCLUDED (same reason)

- PEG needs forward EPS growth, which needs the same dated
  historical analyst estimates as forward P/E. No source exists
  (see above). EXCLUDED.
- For completeness, had estimates existed: the negative-earnings
  rule would be the same as trailing P/E (TTM EPS <= 0 -> pair
  excluded), and a PEG on negative growth is meaningless. Moot
  while estimates are unavailable.

### 4. FCF yield — CONDITIONAL (testable after the PIT build)

- Source: SEC EDGAR companyfacts API — TTM operating cash flow
  minus TTM capex (us-gaap NetCashProvidedByOperatingActivities
  less PaymentsToAcquirePropertyPlantAndEquipment), divided by
  market cap (price x latest filed shares outstanding,
  dei EntityCommonStockSharesOutstanding).
- As-of rule: same filing-date rule as trailing P/E.
- Coverage: ceiling ~82.9% of issuer-days — 95.87% filing
  coverage x 86.5% non-financial share — before line-item gaps.
  The financials exclusion: 18 of 133 issuers are XLF
  (Financials). For banks and insurers, operating cash flow
  includes deposit and loan flows and "net cash" is meaningless
  (debt is raw material), so FCF yield is NOT DEFINED for them
  the same way. Those pairs are missing (see the rule below),
  not zero-filled and not computed from a bank's cash-flow
  statement as if it were an industrial's.
- Negative values: KEPT as-is. A negative FCF yield (cash-burning)
  is meaningful information, unlike a negative P/E.
- Verdict: CONDITIONAL on the PIT financials build.

### 5. Net cash / market cap — CONDITIONAL (testable after the PIT build)

- Source: SEC EDGAR companyfacts API — latest filed balance
  sheet: cash + marketable securities - total debt (us-gaap
  CashAndCashEquivalentsAtCarryingValue + MarketableSecurities /
  ShortTermInvestments - DebtCurrent - LongTermDebt), divided by
  market cap (as above).
- As-of rule: same filing-date rule (latest filed balance sheet
  on or before the signal date).
- Coverage: ceiling ~82.9% of issuer-days (same financials
  exclusion as FCF yield), before line-item gaps.
- Negative values: KEPT as-is. Negative net cash = net debt,
  which is meaningful.
- Verdict: CONDITIONAL on the PIT financials build.

## Rules decided now (before training)

- Missing values: a missing fundamental means the (issuer, date)
  pair is EXCLUDED from the comparison in BOTH arms. The frozen
  ranker is re-evaluated on the covered subset for the head-to-
  head, so the comparison is on identical rows. No imputation:
  imputing a fundamental fabricates information. The excluded
  share is reported as the cost of the features. (Stale values
  are NOT missing — the as-of value is the latest filed value,
  carried forward until the next filing.)
- Negative earnings: TTM EPS <= 0 -> pair excluded from the
  comparison in both arms (applies to trailing P/E; moot for PEG
  while estimates are unavailable). FCF yield and net cash keep
  negative values as-is.
- Financials (XLF, 18 issuers): FCF yield and net cash / market
  cap are missing for them (not defined the same way) -> those
  pairs drop from the comparison under the missing-value rule.
  Trailing P/E still applies to financials (earnings are defined
  for banks).
- Restatements: a restated fact counts only from its filing date.
  The build must select fact instances by filing date, never by
  period alone.

## The build needed (NOT done here — separate task, needs a go-ahead)

A point-in-time financials dataset from SEC EDGAR companyfacts
(free, no key) for the 133-issuer universe:

- In: ticker -> CIK map; per-issuer companyfacts fetch (<= 10
  req/s, declared User-Agent); line items — NetIncomeLoss,
  EarningsPerShareDiluted (or NetIncomeLoss / weighted-average
  diluted shares), NetCashProvidedByOperatingActivities,
  PaymentsToAcquirePropertyPlantAndEquipment,
  CashAndCashEquivalentsAtCarryingValue,
  MarketableSecuritiesCurrent / ShortTermInvestments, DebtCurrent,
  LongTermDebt, EntityCommonStockSharesOutstanding — each with
  its filing date, form, and accession; the as-of selection
  (latest filing date <= signal date, per tag and period); TTM
  construction from the four most recent quarterly periods;
  market cap from price x latest filed shares; the filing record
  from EDGAR's submissions API (NOT the holey excerpts
  inventory); per-feature coverage measured on the train window
  and on the designated evaluation window.
- Out: any training, any window use, any estimate data.
- Verification: reproduce a known reported value (e.g. AAPL's
  TTM net income / FCF for a known quarter) against the 10-K;
  verify the as-of selection on a restatement case (a period
  whose value changed between filings must show the old value
  before the restatement's filing date and the new value after);
  report coverage per feature and the negative-earnings exclusion
  count.
- Cost: $0 (SEC API is free). The fiddly part is XBRL tag
  mapping — companies use different tags for the same concept —
  and the build must report unmapped issuers rather than silently
  dropping them.

## Evaluation window (PROPOSED — needs the user's confirmation before training)

2027-02-01..2027-03-31 (~42 trading days). Rationale: cleanly
after the January fresh-validation window (ends Dec 31, 2026,
extensions to ~Jan 29, 2027) and after the January gate read;
leaves January for the PIT financials build; genuinely unseen
(no overlap with the frozen holdout or the January window). The
challenger (frozen ranker features + the audited trailing
features that survive the build) is compared against the frozen
ranker on this window, same execution, same costs (0/10/20bps,
per-leg units), target 20-day forward excess return, under
SG1–SG3-style gates. The window is designated before training;
if the user picks different dates, the audit's verdicts stand
and only the window changes.

## Summary

- EXCLUDED by this audit: forward P/E, PEG (no dated historical
  analyst-estimates source available to the project; IBES is
  subscription-only; FMP's endpoint is forward consensus by
  period, not point-in-time).
- CONDITIONAL on the PIT financials build: trailing P/E (ceiling
  95.87% of issuer-days), FCF yield (ceiling ~82.9%), net cash /
  market cap (ceiling ~82.9%). The build is scoped above and
  needs a go-ahead; no training until it exists and coverage is
  measured from it.
- Rules decided now: missing -> pair excluded from both arms
  (no imputation); TTM EPS <= 0 -> pair excluded; financials
  excluded from FCF yield and net cash; restatements count only
  from their filing date.
- The challenger that can actually be trained is therefore the
  frozen ranker + three trailing features (trailing P/E, FCF
  yield, net cash / market cap) — not five. That is the audit
  doing its job: two features were never testable here, and the
  remaining three need a dataset that does not exist yet.
