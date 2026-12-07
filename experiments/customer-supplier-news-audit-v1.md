# Customer–Supplier News Experiment — Coverage & Provenance Audit v1

**Date:** 2026-12-07
**Scope:** Development-only feasibility audit. No returns inspected, no data bought, no model trained, no neural-network or media model started. January, the reserved windows (frozen holdout Aug 18–Nov 13, 2026; fresh window Nov 16–Dec 31, 2026; Feb–Mar 2027 challenger window), closed experiments, and order permissions untouched.
**Branch:** `~/workspace/stock-thesis-research` (research-historical). No commit, no Sheet/registry/PROGRESS.md write (parent logs after verifying).

## Verdict (up front)

**Narrowly testable as a pilot, not testable as a full experiment.**

The relationship data exists and is free, and the news data exists and is free — but both are thin in exactly the dimension the experiment needs. The relationship graph is a **single snapshot** (one 10-K per filer, mostly filed Feb 2026), so there is no documented history of when each relationship began, and the pre-event documentation rule can only be satisfied for events after Feb 2026. The free news history starts even later (Alpaca, ~Apr 29, 2026). The usable event window inside the ATS development window is therefore only **~Apr 29 – Aug 17, 2026 (~3.5 months)**, over **37 within-universe pairs** — and 41.5% of those rows involve a single hub (WMT). A broader graph exists for predicting universe stocks from news about *any* linked public company (1,205 distinct directed edges), but news coverage for the non-universe subjects in it is **unverified**.

**Single biggest gap: provenance.** The relationship data has no history. One 10-K per filer, one snapshot date, LLM-extracted. Without prior-year 10-Ks (free on EDGAR, but requiring a built extractor), the experiment cannot be run over a multi-year window and cannot establish when a relationship first appeared. Coverage is second (WMT-dominated within-universe graph; news coverage unverified for non-universe subjects). Access is third (Alpaca is single-source, headline + short summary only, no full text; GDELT is throttled and only covers the last 3 months).

---

## 1. Relationship source: Sampoq 10-K Supply-Chain Graph

**What it is.** A free, openly licensed dataset of the customer and supplier relationships that US-listed companies name in their own SEC 10-K filings. One row per disclosed counterparty, each attributed to the filing it was read from.

**Link opened and checked (2026-12-07):** https://www.sampoq.com/datasets/supply-chain — the page shows 16,213 rows, 2,678 filers, 3,513 resolved to a ticker, filings through 2026-11-30, snapshot `2026-11-30`. License CC BY 4.0, DOI 10.5281/zenodo.22945081. "No key, no account, no rate limit."

**CSV downloaded and checked:** https://api.sampoq.com/datasets/supply-chain.csv — 2.17 MB, 16,213 rows, saved at `experiments/customer-supplier-news-audit-v1/supply-chain.csv`. Columns: `source_ticker`, `source_cik`, `source_name`, `relation_type` (customer/supplier, from the filer's point of view), `related_name`, `related_ticker`, `filing_date`, `filing_accession`, `collected_at`.

**What the page itself warns (quoted):**
- "It records disclosure, not the real supply chain. A row exists because a filer chose to name a counterparty in its 10-K — largely driven by the SEC rule requiring disclosure of customers above 10% of revenue. A missing edge means nobody wrote it down, not that the relationship doesn't exist. Absence is not evidence here."
- "Direction is the filer's point of view. … The same pair can appear twice, from both sides, and the two filings do not always agree."
- "Extraction is automated. Relationships are read out of filing text by a language model, not by a human analyst. Every row carries its filing accession so any single claim can be checked against the source document on EDGAR — the dataset is auditable, not audited."
- "US annual filings only. The source is the 10-K. Foreign private issuers filing 20-F, and anything disclosed only in a 10-Q or an 8-K, are out of scope."
- "The free file is cut at a month boundary on the filing date, so relationships disclosed in this month's filings aren't in it — the freshest disclosures are the part we sell." (December 2026 filings are not in the free snapshot.)
- Prior snapshots are kept on Hugging Face and Kaggle ("refreshed weekly and keep every snapshot") — a free route to a relationship history by diffing snapshots, not yet attempted.

**Snapshot structure (verified from the CSV).**
- **Exactly one filing per filer:** 0 of 2,678 filers has more than one distinct `filing_accession`. Each filer contributes a single 10-K.
- **2 accessions are shared by 2 filers each** (parent/subsidiary co-filings): `0001032208-26-000010` → SOCGM + SRE; `0001628280-26-008461` → ES + NSARO.
- **Filing dates span 2004-03-29 to 2026-11-30** (298 distinct dates), but the bulk is Feb–Mar 2026 (5,665 + 6,458 rows, ~75%). The 318 rows filed before 2025 belong to 65 filers, **none of them in the ATS universe** — these are presumably delisted/small filers whose most recent 10-K in the dataset is old.
- **Only 3,513 of 16,213 rows (21.7%) resolve to a ticker.** 12,700 rows (78.3%) have an empty `related_ticker` — private and foreign counterparties with no ticker. Those rows are named text only; no symbol-tagged news exists for them.
- **For the universe specifically, all 313 universe-source rows are filed Dec 2025 – Nov 2026** (range 2025-12-18 to 2026-11-19), 241/313 (77.0%) in Feb 2026.

---

## 2. Coverage of the 133-issuer ATS universe

Universe: `config.DEFAULT_SEED_SYMBOLS` (133 issuers). Full per-issuer table: `experiments/customer-supplier-news-audit-v1/coverage-133.csv`.

| Position | Covered | Share |
|---|---|---|
| As a **source** (filer names a counterparty) | 48 / 133 | 36.1% |
| As a **related** (named by another filer) | 96 / 133 | 72.2% |
| On **either side** | **111 / 133** | **83.5%** |
| On **neither side** | 22 / 133 | 16.5% |

**Issuers with no documented relationship on either side (22):** AMAT, BAC, CME, COF, COST, DHR, ECL, EMR, ISRG, MCD, MMM, ORLY, OXY, PEG, PNC, SCHW, SPG, TJX, UNH, USB, VRTX, WFC.

**What the coverage means.** 83.5% "either side" sounds good, but it is mostly *incoming* coverage: 96 issuers are named as a counterparty by someone else, while only 48 issuers themselves disclose a relationship as a filer. The asymmetry matters because the experiment's direction determines which side is usable (see §3). A filer that never names a counterparty contributes no outgoing edge; a counterparty that is never a filer contributes no documentation date of its own.

**Universe-source rows (313 total) — how many are usable for a news test?**
- 120 (38.3%) have a **resolved** `related_ticker` (a public company with a symbol — news can be found for it).
- 41 of those 120 have the counterparty **inside** the universe.
- 79 have the counterparty **outside** the universe (public, with a ticker).
- 193 (61.7%) have an **unresolved** counterparty (private/foreign, no ticker) — no symbol-tagged news exists for these, so they cannot be used with Alpaca news.

---

## 3. Within-universe pairs and the WMT concentration

Full table: `experiments/customer-supplier-news-audit-v1/within-universe-pairs.csv`.

- **37 distinct unordered pairs, 41 rows** (28 customer, 13 supplier) with both ends in the 133-issuer universe.
- **17 of 41 rows (41.5%) involve WMT.** The within-universe graph is a WMT hub plus spokes: WMT is the counterparty in 17 rows and the filer in 0 (WMT itself files no relationship row in this snapshot — it is named, never the namer, among universe pairs).
- The non-WMT within-universe pairs are few: COP↔CVX, COP↔HAL, PSX↔CVX, PSX↔COP, PSX↔DD, CCI↔T, AMT↔T, IBM↔INTC, IBM↔AAPL, IBM↔MU, IBM↔CSCO, NVDA↔MU, SRE↔COP, SRE↔MPC, PLD↔TSLA, PLD↔HD, PSA↔CAT, PSA↔HD, KMB↔AMZN, O↔HD, QCOM↔AAPL, QCOM↔MU, DIS↔PEP, DIS↔MSFT, DE↔WMT, PEP↔WMT, MDLZ↔WMT, FCX↔WMT, PG↔WMT (plus the 4 bidirectional WMT pairs below).

**The broader graph (predicting universe stocks from news about any linked public company).** The experiment does not require both ends to be in the universe — only the *predicted* stock does. Counting directed edges where the predicted stock is in the universe and the news subject is any linked public company:
- Universe stock as filer, news about its resolved counterparty: **120 rows** (70 distinct counterparties; 17 in-universe, 53 outside).
- Universe stock as counterparty, news about the filer that names it: **1,187 rows, 688 distinct filers, 1,094 distinct (filer, universe-issuer) pairs**.
- Total: **1,205 distinct directed edges** (111 distinct universe-as-filer pairs + 1,094 distinct universe-as-counterparty pairs; the 120 rows collapse to 111 pairs because 9 pairs appear with both relation types). This is the realistic usable graph — *if* news coverage holds for the non-universe subjects. **That coverage is unverified** (Alpaca was checked only for 6 large-cap universe symbols; small-cap filers may have sparse or no news). Verifying Alpaca coverage for the 688 filers + 53 outside counterparties is a required step before building on the expanded graph.

---

## 4. Provenance: timestamped source passages (manually verified)

Three relationships were verified by opening the primary 10-K document on SEC EDGAR and locating the passage. All three are in the primary document.

### 4a. QCOM → AAPL (customer) — VERIFIED
- **Source:** QUALCOMM Incorporated, Form 10-K, fiscal year ended September 27, 2026, filed **2026-11-04**.
- **URL opened and checked:** https://www.sec.gov/Archives/edgar/data/804328/000080432826000128/qcom-20260927.htm (5,843 lines; opened 2026-12-07).
- **Passage (filing date 2026-11-04):** "A small number of customers/licensees historically have accounted for a significant portion of our consolidated revenues. In fiscal 2026, revenues from Apple and Samsung each comprised 10% or more of our consolidated revenues."
- **Second passage (same filing):** "Apple has historically purchased our modem products for use in its devices and has historically been one of our largest customers, but we expect that Apple will primarily use its own internally developed modem products, rather than our products, in its devices going forward."
- **Usable for events after 2026-11-04 only.** Note the second passage is itself a relationship-ending disclosure — a candidate news event in its own right, but documented Nov 4, 2026, inside the frozen holdout window, so it cannot be used for a development-window event study.

### 4b. NVDA → MU (supplier) — VERIFIED
- **Source:** NVIDIA Corporation, Form 10-K, fiscal year ended January 25, 2026, filed **2026-02-25**.
- **URL opened and checked:** https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm (5,681 lines; opened 2026-12-07).
- **Passage (filing date 2026-02-25):** "We purchase memory from SK Hynix Inc., Micron Technology, Inc., and Samsung."
- **Usable for events after 2026-02-25.**

### 4c. QCOM → MU (supplier) — VERIFIED
- **Source:** QUALCOMM Incorporated, Form 10-K, fiscal year ended September 27, 2026, filed **2026-11-04** (same filing as 4a).
- **URL opened and checked:** same QCOM 10-K URL as 4a.
- **Passage (filing date 2026-11-04):** "We primarily purchase memory components for certain of our products (including automotive) from Micron Technology and Samsung Electronics."
- **Usable for events after 2026-11-04 only** — documented after the development window ends, so excluded from a development-window event study.

### 4d. IBM → AAPL (customer) — NOT FOUND in the primary document (verification gap)
- **Sampoq row:** IBM names Apple as a customer, filing date 2026-02-24, accession `000005114326000010`.
- **URL opened and checked:** https://www.sec.gov/Archives/edgar/data/51143/000005114326000010/ibm-20251231.htm (1,667 lines; opened 2026-12-07). A find for "Apple" returned **zero matches**.
- **Reason:** IBM's 10-K incorporates its Annual Report to Stockholders by reference ("Portions of IBM's Annual Report to Stockholders for the year ended December 31, 2025 are incorporated by reference into Parts I, II and IV of this Form 10-K"). The Apple passage lives in the incorporated exhibit, not the primary 10-K document. The Sampoq extraction evidently reads the full filing package including exhibits, so a row's `filing_accession` does not always locate the passage in the primary document.
- **Implication:** verifying a Sampoq row requires checking the filing *package* (including exhibits), not just the primary document. The IBM→AAPL relationship is **not rejected** — it is **unverified from the primary document** and would need the Annual Report exhibit to confirm. Do not use it as a verified example until the exhibit is checked.

---

## 5. Duplicates and de-duplication

| Duplicate type | Count | Handling |
|---|---|---|
| Exact duplicates, resolved rows — same (source, related, type) appearing twice | **0** of 3,513 | None needed. Each (source, related, type) appears exactly once. |
| Exact duplicates, unresolved rows — same (source, related_name, type) appearing twice | **0** of 12,700 | None needed. Each named counterparty appears once per filer. |
| Same pair, **both directions** (filer names counterparty as both customer and supplier) — full graph | **237 pairs** | Directionally ambiguous. The pair is one relationship with two stated directions; a news event cannot be assigned a single direction from these rows alone. |
| Same pair, both directions — **within-universe** | **4 pairs** | **BKNG↔WMT, CMG↔WMT, DD↔WMT, MDT↔WMT** (all involve WMT). 8 rows. Exclude from a directional test, or treat as "related, direction unknown". |
| Same unordered pair named **from both sides** (A names B and B names A) — full graph | **19 pairs** | Two independent documentations of one pair. Count the pair once; keep both filing dates (the earlier one governs pre-event documentation). |
| Same unordered pair named from both sides — **within-universe** | **0** | None in the universe. No within-universe pair has mutual naming. |
| Same `related_ticker` with **>1 name spelling** (e.g. AAPL as "Apple", "Apple Inc.", "Apple, Inc.") | **303 tickers** (incl. AAPL, MU, NVDA, WMT, MSFT, AMZN) | Join on `related_ticker`, never on `related_name`. The ticker resolves the variants. |
| **Anonymous** counterparties ("Customer A", "Supplier B", …) | **67 rows**; 0 from universe sources | Not usable as a named relationship. No ticker, no name to match news against. Excluded. |

**Correction note:** an early count reported 11,684 "exact-duplicate" rows. That was an artifact of `pandas.duplicated()` treating NaN `related_ticker` values as equal to each other. Recomputed properly (resolved and unresolved separated), the exact-duplicate count is **0**. The 11,684 figure is withdrawn.

---

## 6. Lookahead: documentation dates and the usable event window

**Rule applied:** a relationship may only be used for a news event dated strictly after its `filing_date`. A relationship documented on or after the event date is excluded as lookahead.

**Filing-date distribution, within-universe rows (41):** Dec 2025: 1 (DE→WMT); Feb 2026: 33 (80.5%); Jun 2026: 2 (MDT→WMT, both directions); Aug 2026: 1 (PG→WMT); Nov 2026: 4 (QCOM→AAPL, QCOM→MU, DIS→PEP, DIS→MSFT).

**Excluded cases (documentation date on or after the event window).** For a development-window event study (events ≤ Aug 17, 2026, the end of the ATS development window):
- **QCOM→AAPL and QCOM→MU (filed 2026-11-04): EXCLUDED.** Documented after the development window ends (and inside the frozen holdout Aug 18–Nov 13, 2026). Usable only for events after Nov 4, 2026 — which fall in reserved windows.
- **DIS→PEP and DIS→MSFT (filed 2026-11-17): EXCLUDED.** Documented after the development window ends (and inside the fresh window Nov 16–Dec 31, 2026, which is reserved). Usable only for events after Nov 17, 2026.
- **MDT→WMT, both directions (filed 2026-06-18): usable only for events after Jun 18, 2026** (a ~2-month window to Aug 17).
- **PG→WMT (filed 2026-08-04): usable only for events after Aug 4, 2026** (a ~13-day window to Aug 17).
- **DE→WMT (filed 2025-12-18): usable for events after Dec 18, 2025.**
- **The 33 Feb-2026 rows: usable for events after their February filing dates.**

**Resulting usable event window.** Intersecting (a) relationships documented Feb 2026 (the bulk), (b) free news history starting ~Apr 29, 2026 (Alpaca, §7), and (c) the development window ending Aug 17, 2026: **~Apr 29 – Aug 17, 2026, about 3.5 months**, for the 33 Feb-documented within-universe pairs (plus the short Jun/Aug windows above). Events before a pair's filing date are lookahead and excluded; events after Aug 17, 2026 fall in reserved windows and are not to be read.

---

## 7. News access: what we can actually get (free, no purchase)

### 7a. Alpaca News API — ACCESSIBLE, but thin
- **Endpoint tested (2026-12-07, HTTP 200):** `https://data.alpaca.markets/v1beta1/news` with the paper keys in `~/workspace/stock-thesis/.env` (`ALPACA_PAPER_KEY` / `ALPACA_PAPER_SECRET`). No purchase, no extra key.
- **History starts ~2026-04-29.** Earliest article returned: 2026-04-29T10:31:15Z. Queries for Mar 1–22, 2026 and all of 2025 returned 0 articles. So the free news history is ~7 months (Apr 29 – Dec 7, 2026), not multi-year.
- **Single source: `fiscal.ai`.** In every sample (NVDA, AAPL, MU, WMT, QCOM, IBM; May 2026), 100% of articles carry `source: fiscal.ai`. It is an aggregator; the original outlet is only in the `url` field.
- **Fields returned:** `author, content, created_at, headline, id, images, source, summary, symbols, updated_at, url`.
- **No full text.** The `content` field is empty (0 chars) in all sampled articles (0/50 for NVDA, 0/50 AAPL, 0/35 MU, 0/50 WMT, 0/50 QCOM, 0/32 IBM in May 2026). What you get is a headline plus a ~170-character summary. Example (NVDA, 2026-05-01T12:00:51Z): headline "NVIDIA CEO Jensen Huang Says AI Adoption Drives Job Creation"; summary "NVIDIA CEO Jensen Huang stated that AI adoption is a net positive for the economy, noting that companies utilizing AI tools are growing faster and hiring more employees."; url points to the original outlet (Times of India). Full text would require fetching each outlet's page separately (many are paywalled).
- **Volume (May 2026, limit 50):** NVDA 50+ (hit the limit), AAPL 50+ (hit the limit), MU 35, WMT 50+ (hit the limit), QCOM 50+ (hit the limit), IBM 32. Large caps have ample headline volume; small-cap coverage is unverified.
- **Usable for:** a headline/summary-based event study (headline + ~170-char summary + timestamp + tagged symbols). **Not usable for:** full-text analysis, or any event before ~Apr 29, 2026.

### 7b. GDELT DOC API — NOT RELIABLY ACCESSIBLE (throttled, short window)
- **Endpoint tested (2026-12-07):** `https://api.gdeltproject.org/api/v2/doc/doc` — free and keyless by design, but returned **HTTP 429 on two attempts 20 seconds apart**. Throttled at the time of testing; retry behaviour untested.
- **Article lists cover only the last 3 months** (~Sep 2026 onwards at the time of testing) — which overlaps the reserved windows, so GDELT's recent window is not usable for a clean development-window evaluation.
- **No snippet or body** in the DOC API response — title/URL/timestamp only. Full text would require fetching each article URL.
- **Verdict for this experiment:** do not rely on GDELT DOC API. The 429 may be transient, but the 3-month window is a hard limit for the DOC endpoint regardless.

### 7c. SEC 8-K — FREE, but unstructured for this purpose
- EDGAR 8-K filings are free and keyless, and they are the natural source for "news events" that are themselves disclosures (e.g., a customer loss, a supply agreement). But there is no free structured 8-K event feed in this audit's scope; using 8-Ks would require building a filing monitor/extractor. Noted as a possible route, not accessed as a news feed here.
- Prior-year 10-Ks on EDGAR are likewise free and keyless — the route to a multi-year relationship history — but require building an extractor (the Sampoq approach uses an LLM over filing text). Not built in this audit.

---

## 8. What historical data we can actually access (free, no purchase)

| Data | Source | Access method | Date range | Limit |
|---|---|---|---|---|
| Customer–supplier relationships (one 10-K per filer) | Sampoq 10-K Supply-Chain Graph, snapshot 2026-11-30, CC BY 4.0 | Direct CSV download, no key/account/rate limit: https://api.sampoq.com/datasets/supply-chain.csv | One filing per filer; universe rows Dec 2025–Nov 2026 (77% Feb 2026); full file 2004–2026 | Single snapshot, no history. 78.3% of counterparties unresolved (no ticker). 10-K only (no 10-Q/8-K/20-F). LLM-extracted, auditable not audited. Free file lags by up to a month (Dec 2026 filings excluded; freshest disclosures are paid). |
| News headlines + short summaries, tagged by symbol | Alpaca News API (paper keys already held) | `https://data.alpaca.markets/v1beta1/news`, keyed, HTTP 200 | ~2026-04-29 onwards | Single source (`fiscal.ai`). Headline + ~170-char summary only; `content` empty. No full text. No history before Apr 29, 2026. |
| News article lists (title/URL/timestamp) | GDELT DOC API | `https://api.gdeltproject.org/api/v2/doc/doc`, keyless | Last 3 months only | HTTP 429 on Dec 7, 2026 (throttled). No snippet/body. 3-month window overlaps reserved windows. |
| Prior-year 10-Ks (for a relationship history) | SEC EDGAR | Free, keyless download of filing documents | All years (filings since 1993) | Requires building an extractor. Not built in this audit. |
| 8-K event disclosures | SEC EDGAR | Free, keyless | All years | No structured feed; requires building a monitor/extractor. |

---

## 9. NOT ACCESSIBLE (requires payment, a key we do not have, or a subscription)

| Source | Why not accessible | What it would add |
|---|---|---|
| **SecFeed Customer Concentration API** (https://secfeedapi.com/products/customer-concentration-api/ — page opened and checked 2026-12-07) | Key-gated: `Authorization: Bearer <SECFEED_KEY>`. A free key is offered, but the free allowance is small (25 calls without a card, 125 with a card, one time, per SecFeed's pricing page) — far below the ~133+ calls needed for one universe pass. Full use needs the Developer plan ($19/month, 20,000 calls/month). No key held; do not use. | XBRL-tagged customer concentrations (10-K, 10-Q, 20-F, 40-F) since 2019, with concentration percentages and exact-name links, plus a reverse lookup (filers naming a given customer). Covers 10-Qs, which Sampoq does not. |
| **Sampoq data API (paid tier)** | The free CSV is used here; the paid API sells the freshest month's disclosures and the non-graph fields (risk factors, guidance, CapEx plans). Not purchased. | December 2026 filings; fields beyond the relationship graph. |
| **Vala-Fi Company Relationship API** (https://www.valafi.dev/ — found via search, **not opened**) | Requires free sign-up (email) for access; 50 requests/day during beta. No account held; not accessed. Listed as a candidate only. | SEC-filing-sourced relationships for 11,500+ companies with per-result filing citations and a change feed. Would need a sign-up and a verification pass before use. |
| **EvidInvest SEC EDGAR API** (https://evidinvest.com/lp/sec-filings — found via search, **not opened**) | Key-gated, metered on prepaid credits from $10 (small free allowance to start). No key held; not accessed. | Cited passages from 10-K/10-Q/8-K and a structured supply-chain profile with verbatim filing quotes. |
| **Vendor supply-chain data** (e.g. Bloomberg supply-chain, FactSet Revere, S&P Capital IQ) | Subscription, not held. Not used. | Multi-year, curated relationship histories with revenue-exposure percentages. |

---

## 10. Feasibility verdict and what would be needed

**Verdict: narrowly testable as a pilot, not testable as a full experiment.**

- **What is testable now, with accessible data:** a headline/summary event study over **~Apr 29 – Aug 17, 2026 (~3.5 months)**, on the **33 within-universe pairs documented in Feb 2026** (or the 1,205-edge expanded graph, pending news-coverage verification for its non-universe subjects), using Sampoq relationships documented before each event and Alpaca headlines/summaries as the event feed. That is a small, WMT-concentrated, short-window pilot — enough to check whether the pipeline works, not enough to estimate an effect with confidence.
- **Single biggest gap: provenance.** The relationship data is a single snapshot — one 10-K per filer, no history. There is no way, from the free snapshot alone, to know when a relationship first appeared, whether it was already documented in an earlier 10-K, or whether it has since ended. The pre-event documentation rule can only be satisfied for events after Feb 2026, which collapses the usable window to ~3.5 months. Coverage is second (37 within-universe pairs, 41.5% WMT; news coverage unverified for the expanded graph's non-universe subjects). Access is third (Alpaca single-source, no full text, history from Apr 2026; GDELT throttled and 3-month only).
- **What would be needed for a full test:**
  1. A multi-year relationship history — build an extractor over prior-year 10-Ks on EDGAR (free data; engineering effort), or diff the weekly Sampoq snapshots on Hugging Face/Kaggle (free; not yet attempted) to bracket when each relationship first appeared.
  2. News-coverage verification for the expanded graph's non-universe subjects (688 filers + 53 outside counterparties) on Alpaca, or a news source with multi-year full-text history.
  3. A designated evaluation window that does not touch the reserved windows (frozen holdout Aug 18–Nov 13, 2026; fresh window Nov 16–Dec 31, 2026; Feb–Mar 2027 challenger window).
- **What is NOT needed:** no data purchase is required for the pilot. The Sampoq CSV and Alpaca News are both free and already in hand. SecFeed's paid tier and the vendor datasets would add 10-Q coverage and multi-year history, but the free EDGAR route covers the history gap without payment.

**No returns were inspected, no IC or backtest computed, no model trained.** This audit establishes testability only.

---

## Appendix A. Links opened and checked (2026-12-07)

| URL | What it showed |
|---|---|
| https://www.sampoq.com/datasets/supply-chain | Dataset page: 16,213 rows, 2,678 filers, 3,513 resolved, snapshot 2026-11-30, CC BY 4.0, DOI 10.5281/zenodo.22945081, "No key, no account, no rate limit", plus the caveats quoted in §1. |
| https://api.sampoq.com/datasets/supply-chain.csv | CSV download: 2.17 MB, 16,213 rows. Saved locally. |
| https://www.sec.gov/Archives/edgar/data/804328/000080432826000128/qcom-20260927.htm | QCOM 10-K, FY ended Sep 27, 2026, filed 2026-11-04. Apple and Micron passages found (§4a, §4c). |
| https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm | NVDA 10-K, FY ended Jan 25, 2026, filed 2026-02-25. Micron passage found (§4b). |
| https://www.sec.gov/Archives/edgar/data/51143/000005114326000010/ibm-20251231.htm | IBM 10-K, FY ended Dec 31, 2025, filed 2026-02-24. "Apple" returns zero matches in the primary document (§4d). |
| https://secfeedapi.com/products/customer-concentration-api/ | SecFeed Customer Concentration API page: Bearer-key auth, XBRL concentrations since 2019, exact-name links only, reverse lookup. |
| https://data.alpaca.markets/v1beta1/news | Alpaca News API: HTTP 200 with paper keys; history from ~2026-04-29; `fiscal.ai` only; headline + summary; `content` empty. |
| https://api.gdeltproject.org/api/v2/doc/doc | GDELT DOC API: HTTP 429 on two attempts 20 s apart (2026-12-07). Throttled. |
| https://www.valafi.dev/ and https://evidinvest.com/lp/sec-filings | Found via search; **not opened**. Listed as candidates only (§9). |

## Appendix B. Methods and reproducibility

- Universe: `config.DEFAULT_SEED_SYMBOLS` (133 issuers) from `~/workspace/stock-thesis-research`.
- Coverage computed from the downloaded Sampoq CSV by exact ticker match on `source_ticker` / `related_ticker`. Name variants were never joined on `related_name` (see §5).
- Duplicates computed separately for resolved (`related_ticker` present) and unresolved rows, because `pandas.duplicated()` treats NaN as equal and inflates the count (see the correction note in §5).
- Filing dates are the CSV's `filing_date` (the 10-K filing date), which is the documentation date used for the lookahead rule.
- Alpaca News tested with the paper keys in `~/workspace/stock-thesis/.env`; no key values are recorded in this report.
- GDELT tested twice, 20 s apart, on 2026-12-07; both attempts returned HTTP 429.

## Appendix C. Files delivered

- `experiments/customer-supplier-news-audit-v1.md` — this report.
- `experiments/customer-supplier-news-audit-v1/supply-chain.csv` — the downloaded Sampoq snapshot (2.17 MB, 16,213 rows).
- `experiments/customer-supplier-news-audit-v1/coverage-133.csv` — per-issuer coverage for all 133 universe issuers (as source / as related / either side / within-universe pair count).
- `experiments/customer-supplier-news-audit-v1/within-universe-pairs.csv` — the 41 within-universe rows with filing dates and accessions.
