# Data verification v1 — corporate-action artifacts & adjusted-price cache

**Date:** 2026-12-06 · **Worktree:** `~/workspace/stock-thesis-research` (branch `research-historical`)
**Scope:** development/train window only (2024-01-02..2026-08-17), plus the 12-symbol
wide range 2023-01-03..2026-11-13 explicitly authorised for this verification.
No holdout (Aug 18–Nov 13, 2026), fresh-window, or challenger-window data was read,
rerun, or tuned against. No commits, no Sheet/registry/PROGRESS.md writes.
Raw cache untouched (`.cache/backtest_data/`, 134 CSVs, `market_data_adjustment="raw"`).

**Method.** (1) Each of the 12 flagged drops was checked against a public source
(company IR / SEC EDGAR 8-K / split-history databases / press). (2) Alpaca paper
(IEX feed, `Adjustment.ALL`, `TimeFrame.Day`, batched 25 symbols/call, keys from
`~/workspace/stock-thesis/.env`, never printed) adjusted bars were fetched for the
12 symbols over 2023-01-03..2026-11-13 and for all 134 universe symbols over the
train window, and compared bar-for-bar with the raw cache. No rate-limit failures;
no retries needed.

## 1. Verdict table — the 12 flagged symbols

| Symbol | Raw drop date | Raw close return | Real corporate action (verified) | True effective date + ratio | Source | Verdict | Adjusted-series behaviour |
|---|---|---|---|---|---|---|---|
| NVDA | 2024-06-10 | −89.9% ($1,208.88 → $121.79) | 10:1 forward split | 2024-06-10, 10:1 | https://investor.nvidia.com/files/doc_downloads/2024/06/nvidia-2024-stock-split_faq_investors.pdf | REAL SPLIT | Drop gone: +0.90% that day |
| CMG | 2024-06-26 | −98.0% ($3,283.04 → $65.86) | 50:1 forward split | 2024-06-26, 50:1 | https://www.sec.gov/Archives/edgar/data/1058090/000105809024000024/cmg-20240606.htm | REAL SPLIT | Drop gone: +0.35% |
| WMT | 2024-02-26 | −66.1% ($175.56 → $59.60) | 3:1 forward split | 2024-02-26, 3:1 | https://www.sec.gov/Archives/edgar/data/104169/000010416924000033/wmt-20240223.htm | REAL SPLIT | Drop gone: +1.76% |
| PANW | 2024-12-16 | −48.5% ($393.12 → $202.50) | 2:1 forward split | 2024-12-16, 2:1 | https://www.sec.gov/Archives/edgar/data/1327567/000119312524277082/d817166d8k.htm | REAL SPLIT | Drop gone: +3.08% |
| ORLY | 2025-06-10 | −93.2% ($1,348.10 → $91.71) | 15:1 forward split | 2025-06-10, 15:1 | https://www.fool.com/investing/2025/11/17/wall-street-biggest-stock-split-year-arrived-97000/ (also stocksxray split table: 10 Jun 2025, 15-for-1, $1,348.10 → $91.71) | REAL SPLIT | Drop gone: +2.11% |
| NFLX | 2025-11-17 | −90.1% ($1,112.17 → $110.29) | 10:1 forward split | 2025-11-17, 10:1 | https://www.fool.com/investing/2025/11/17/wall-street-biggest-stock-split-year-arrived-97000/ | REAL SPLIT | Drop gone: −0.81% |
| DD | 2025-11-03 | −57.5% ($81.65 → $34.69) | Qnity Electronics spin-off: 1 Q share per 2 DD shares (record Oct 22, 2025); separation completed Nov 1, 2025; Q began regular-way NYSE trading Nov 3, 2025 | 2025-11-03 (first ex-distribution trading day), distribution 1-for-2 | https://www.dupont.com/news/dupont-completes-separation-of-qnity-electronics.html ; https://www.investors.dupont.com/news-and-media/press-release-details/2025/DuPont-Board-of-Directors-Approves-Qnity-Distribution/default.aspx | SPIN-OFF | Drop gone: +1.71% that day. See §3 — DD also has a second, later action (1:3 reverse split, 2026-06-24) |
| AVGO | 2024-07-15 | −89.9% ($1,700.67 → $171.42) | 10:1 forward split | **2024-07-15, 10:1** — the brief's "Oct 7, 2024" date is wrong; split-adjusted trading began Jul 15, 2024 (split completed Jul 12) | https://www.fool.com/investing/2024/07/23/is-it-too-late-to-buy-broadcom-stock-after-its-10/ ; https://derivatives.juliusbaer.com/Content/DownloadDocument/034e27f2-68ef-4b16-bb85-ced1503e0df0/SIX-2024-07-15-CA-StockSplit-AVGO%20US-32848294-EN.pdf | REAL SPLIT (correctly dated in raw feed — NOT misplaced) | Drop gone: +0.95%. No double-division: adjusted closes Jul 12 $166.42 → Jul 15 $168.00 (see §3) |
| BKNG | 2026-04-06 | −95.8% ($4,194.31 → $176.19) | 25:1 forward split (announced Feb 18, 2026; effective Apr 2, 2026; split-adjusted trading from Mon Apr 6, 2026) | 2026-04-06 (first split-adjusted session), 25:1 | https://www.sec.gov/Archives/edgar/data/1075531/000095015726000465/ex3-1.htm (certificate of amendment, effective 4:01 p.m. ET Apr 2, 2026) ; https://www.stocktitan.net/sec-filings/BKNG/8-k-booking-holdings-inc-reports-material-event-99ea4aaeb42e.html | REAL SPLIT (not a bad bar) | Drop gone: +5.06% |
| CRWD | 2026-07-02 | −74.9% ($772.74 → $193.98) | 4:1 forward split — CrowdStrike's first-ever split (announced Jun 3, 2026; record Jun 25; distributed after close Jul 1) | 2026-07-02, 4:1 | https://www.fool.com/investing/2026/07/02/crowdstrike-just-split-its-stock-4-for-1-does-a-19/ ; https://tradmap.com/stocks/CRWD/splits (8-K-confirmed) | REAL SPLIT (not a bad bar) | Drop gone: +0.30% |
| NOW | 2025-12-18 | −80.4% ($782.39 → $153.38) | 5:1 forward split (shareholders approved Dec 5, 2025; charter effective 4:05 p.m. ET Dec 17) | 2025-12-18, 5:1 | https://www.sec.gov/Archives/edgar/data/1373715/000137371525000321/now-20251205.htm ; https://newsroom.servicenow.com/press-releases/details/2025/ServiceNow-Shareholders-Approve-5-for-1-Stock-Split/default.aspx | REAL SPLIT (not a bad bar) | Drop gone: −2.04% |
| SRE | 2023-08-22 | −49.9% ($142.22 → $71.30) | 2:1 forward split | **2023-08-22, 2:1** — the brief's "Dec 11, 2023" date is wrong; post-split trading began Aug 22, 2023 | https://www.marketbeat.com/stocks/NYSE/SRE/ ; https://stockmarketwatch.com/stock/SRE/dividends (split table: 2023-08-22, 2-for-1) | REAL SPLIT (correctly dated in raw feed — NOT misplaced) | Drop gone: +0.23% |

### Corrections to the brief's hypotheses (all five "suspicious" cases were real, correctly dated splits)

- **AVGO is NOT misplaced.** The real 10:1 split took effect Jul 15, 2024, exactly where
  the raw feed puts the drop (last pre-split close $1,700.67, matching the source's
  "$1,700.67 a share, or $170.07 after adjusting"). There was no Oct 7, 2024 split;
  Oct 7 was an ordinary session (raw close $175.08, adjusted $172.23).
- **SRE is NOT misplaced.** The real 2:1 split took effect Aug 22, 2023, exactly where
  the raw feed puts the drop. There was no Dec 11, 2023 split.
- **BKNG, CRWD, NOW are NOT bad bars.** Each is a genuine forward split (25:1, 4:1, 5:1)
  confirmed by SEC 8-K / company release. The drops persist in the raw series after
  the event date because the post-split price level is the real traded level, not a
  one-day glitch.
- **Net tally for the 12: 11 real splits + 1 spin-off, all correctly dated in the raw
  feed. Zero BAD BAR, zero MISPLACED SPLIT, zero REAL CRASH among the 12.**

## 2. Adjusted-cache inventory

Location: `experiments/backtest-engine-correction-v2-ownership/adjusted_bars/` —
one CSV per symbol, columns `timestamp,open,high,low,close,volume`, timestamp a plain
date (`YYYY-MM-DD`). Raw cache NOT overwritten.

| Group | Symbols | Date range | Rows per file | Total rows |
|---|---|---|---|---|
| 12 verification symbols (wide) | NVDA, CMG, WMT, PANW, ORLY, NFLX, DD, AVGO, BKNG, CRWD, NOW, SRE | 2023-01-03..2026-11-13 | 971 each | 11,652 |
| Remaining universe (train window) | other 122 symbols incl. SPY (benchmark, fetched with the universe) | 2024-01-02..2026-08-17 | 658 each | 80,276 |
| **Total** | **134 files** | | | **91,928** |

Fetch: Alpaca paper, IEX feed, `Adjustment.ALL`, `TimeFrame.Day`, multi-symbol
requests of 25 symbols, 134/134 symbols fetched, 0 failures, 0 missing symbols,
no rate-limit events. Fetch script kept at `/tmp/fetch_adjusted.py` (not committed).

### Alignment check (train window 2024-01-02..2026-08-17)
- **134/134 symbols: adjusted trading-day index exactly equals the raw-cache index
  restricted to the train window.** No missing dates, no extra dates, identical row
  counts (658 per symbol). The 12 wide-range files contain 313 extra rows each
  outside the train window (2023 + post-2026-08-17) by design; restricted to the
  train window they also match exactly.
- OHLC sanity: 0 NaNs, 0 non-positive OHLC values, 0 negative volumes, 0 rows
  violating high ≥ max(open, close) / low ≤ min(open, close) across all 91,928 rows.
  No duplicate dates in any file.

### Single-day close drops ≤ −20% in the ADJUSTED train window: 6 remain
All six are **real crashes**, confirmed against press/company sources; none is a
feed artifact. The adjustment does not (and should not) remove them.

| Symbol | Date | Adjusted return | Raw return | Cause (verified) |
|---|---|---|---|---|
| PANW | 2024-02-21 | −28.52% | −28.44% | Q2 FY24 earnings: guidance cut ("spending fatigue"); https://www.fool.com/investing/2024/02/25/is-palo-alto-networks-a-buy-on-its-post-earnings-p/ |
| INTC | 2024-08-02 | −26.26% | −26.06% | Q2 2024 miss; dividend suspended from Q4 2024; >15% layoffs; https://download.intel.com/newsroom/2024/corporate/2Q-24-earnings-release-89T32a86.pdf |
| IBM | 2026-07-14 | −25.21% | −25.21% | Preliminary Q2 2026 results missed consensus; worst single day in IBM's history; https://www.fool.com/investing/2026/07/19/ibm-stock-q2-preliminary-warning-ai-capex/ |
| UNH | 2025-04-17 | −22.35% | −22.38% | Q1 2025 miss + full-year guidance cut (Medicare Advantage costs); https://www.unitedhealthgroup.com/content/dam/UHG/PDF/investors/2025/UNH-Reports-Q1-2025-Results-Revises-Full-Year-Guidance.pdf |
| VRTX | 2025-08-05 | −20.53% | −20.60% | VX-993 Phase 2 failure / discontinuation; https://www.ainvest.com/news/vertex-20-6-plunge-drives-4-18b-surge-volume-ranking-14th-pipeline-setback-2508/ |
| NKE | 2024-06-28 | −20.04% | −19.96% (just above the −20% screen in raw) | Post-earnings sell-off, FY25 outlook cut (Jun 27 after close). No split/spin-off on the date; raw and adjusted agree within 0.1pp. |

For comparison, the RAW train window has **17** single-day drops ≤ −20%: the 11
corporate-action artifacts (NVDA, CMG, WMT, PANW split, ORLY, AVGO, BKNG, CRWD,
NOW, DD spin-off, GE spin-off — see §4) **plus** the same 6 real crashes above.
The adjustment removes exactly the 11 artifacts and keeps exactly the 6 real
crashes. Largest remaining adjusted single-day drops after the six: CRM −19.79%
(2024-05-30), REGN −19.10% (2025-05-30), SRE −18.97% (2025-02-25) — all ordinary
earnings-driven moves, no action needed.

Note (holdout hygiene): the wide-range >20% screen also surfaced one adjusted drop
for NOW on 2026-10-29 (−26.9%). That date falls in the frozen holdout
(Aug 18–Nov 13, 2026); it was **not investigated further** and no conclusion about
it is drawn here.

## 3. Adjusted-series behaviour at the 12 drop dates (detail)

- **All 11 splits: the drop disappears.** Adjusted close return on the drop date is
  an ordinary daily move (−2.04% … +5.06%; see table §1). No drop moves to a
  different date and none persists.
- **AVGO double-division check: NO double-division.** Hypothesis was that Alpaca's
  adjustment (if keyed to a wrong Oct 7 split date) would show ~$17 for Jul 15–Oct 4,
  2024. Actual adjusted closes: Jul 11 $167.15, Jul 12 $166.42, Jul 15 $168.00,
  Jul 16 $165.96, Oct 4 $173.67, Oct 7 $172.23. Alpaca keys the split to the true
  Jul 15, 2024 date; pre-split prices are divided by 10 once.
- **DD spin-off: handled, but read the level carefully.** Adjusted return Nov 3, 2025
  is +1.71% (drop gone). Alpaca treats the distribution as a price adjustment
  (pre-spin prices × ~0.4248 ≈ $34.69/$81.65, plus dividend factors), so the
  adjusted series is expressed in post-spin share terms: adjusted close Nov 3, 2025
  is $102.00 vs traded $34.69. The 2.94× adj/raw ratio on that date is the
  *later* 1-for-3 reverse split (§4) working backwards, not an error. Returns are
  continuous; **price levels are not traded prices** — any price-level logic
  (SMA, price filters, stop levels) must be built on adjusted levels consistently,
  never mixed with raw levels.
- **DD also has a second action the brief did not list — 1:3 reverse split,
  effective 2026-06-24** (stockholders approved May 21, 2026; board set the 1-for-3
  ratio May 26, 2026). Raw close jumps +195.31% that day ($46.67 → $137.82);
  adjusted return is −1.66%. Source: https://www.sec.gov/Archives/edgar/data/1666700/000166670026000034/dd-20260521.htm ;
  https://www.investors.dupont.com/news-and-media/press-release-details/2026/DuPont-Announces-Reverse-Stock-Split-and-Reaffirms-2026-Financial-Guidance/default.aspx .
  This event sits **inside the train window**, so the raw train series for DD
  contains a +195% single-day jump the replay must not see as a return.
- **Small feed-timing wiggle (not an artifact):** AVGO Dec 23–24, 2024 — raw
  +5.24%/+3.15% vs adjusted +3.37%/+5.03%. The two-day return is identical
  (+8.55% raw vs +8.57% adjusted); the split of the move across the two sessions
  differs by ~1.9pp (dividend ex-date timing between the raw and adjusted
  computations). Immaterial for the replay, noted for completeness.

## 4. Additional corporate-action artifacts found in the raw train window (beyond the 12)

The raw-vs-adjusted >20% comparison surfaced two more real corporate actions
inside the train window that the brief's list did not include. Both are fixed by
the adjustment toggle — no extra cleaning needed.

| Symbol | Date | Raw return | Adjusted return | Action (verified) |
|---|---|---|---|---|
| GE | 2024-04-02 | −22.18% ($175.36 → $136.47) | −2.42% | GE Vernova spin-off: 1 GEV share per 4 GE shares (record Mar 19, 2024); GEV began NYSE trading Apr 2, 2024. Source: https://www.sec.gov/Archives/edgar/data/40545/000004054524000097/ge-20240411.htm |
| DD | 2026-06-24 | **+195.31%** ($46.67 → $137.82) | −1.66% | 1-for-3 reverse stock split (see §3). A positive jump, so it escapes a drop-only screen — worth a note for any future positive-jump screen. |

## 5. Artifacts the adjusted replay will NOT fix

**None among the 12 flagged symbols, and none found in the train-window screen.**
No bad bars and no misplaced splits were found anywhere in the checked data:
every >20% raw move in the train window is either a verified split/spin-off
(handled by `Adjustment.ALL`) or a verified real crash (correctly retained).

Caveats / follow-ups for the replay build (not blockers):

1. **Adjusted volume is not usable as traded volume.** Alpaca's adjusted `volume`
   is on a different, unexplained scale: adj/raw volume ratios run 0.0025–0.19
   across symbols/dates, including never-split names (AAPL 0.022–0.031 in-window,
   MSFT 0.015–0.026, JPM 0.017–0.023; NVDA 0.19 in Jan 2023 → 0.007 on the split
   day → 0.029 by Aug 2026). It is not a simple split rescale. **Do not use
   adjusted volume for liquidity/volume filters; carry raw volume alongside, or
   use dollar volume from raw bars.**
2. **Spin-off total return is incomplete in the adjusted series.** The adjusted DD
   series removes the price drop but does not credit the Qnity shares received
   (0.5 Q per DD share, worth ~$46.50 at distribution). A holder's true return
   across Nov 3, 2025 includes the Q leg; the adjusted series alone understates
   it. Same applies to GE/GEV (0.25 GEV per GE share). If the replay ever does
   attribution across a spin-off, the spun-off leg must be modelled separately.
   For pure price-return backtesting this is out of scope.
3. **Adjusted levels ≠ traded prices.** See §3 (DD $102.00 adjusted vs $34.69
   traded on 2025-11-03). Keep raw and adjusted levels strictly segregated in
   any price-level logic.
4. **AVGO Dec 23–24, 2024 one-day timing wiggle** (~1.9pp, two-day total
   unchanged) — no action.
5. **NOW 2026-10-29 adjusted drop (−26.9%)** — frozen-holdout date, flagged only,
   not investigated (see §2 note).
