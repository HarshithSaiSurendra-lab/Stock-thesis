# exp-filing-delta-10k-only-v1 — results (TRAIN ONLY)

Run at 2026-11-29T23:40:17.173247+00:00 UTC; $0 new spend; runtime 395.9s. Window 2024-01-02..2026-08-17 (658 train days). Frozen tilt 0.25, new-Jaccard threshold 0.5, IC horizon 20d, cohort H=5, min hold 10d, max positions 60, min sentences both sides 10, 10-K only YoY.

## Decision: DROP

- net return difference -28.33pp <= 0 at 10bps

Parent exp-filing-delta-v1's DROP stands; nothing here changes it. This is a second look at train data whose post-hoc diagnostic already pointed this way (10-K-only delta IC -0.0219). A train-only pass carries a multiple-comparison discount: it is candidacy for a prospective test, not proof. The frozen hypothesis and the minimum-sentence rule were fixed BEFORE this run, which is what makes the test meaningful at all.

## Coverage

- In-scope 10-K filings: 278; known delta (after sentence rule): 265; unknown: 13 ({'no_prior_same_form': 7, 'below_min_sentences_both': 4, 'current_risk_missing': 1, 'prior_risk_missing': 1}).
- Known-delta issuers: 128 (in scope: 131); event dates: 103.
- IC events: 84721 pairs, 133 issuers, 637 days; excluded by boundary rule: 0; excluded (no sector mapping): 0.
- Train days with a known delta: 648/658; with a known delta in the selection: 648.
- Risk sentences per known-delta filing: median 249, mean 242.0 (current); median 249, mean 239.9 (prior).
- Selection differs between arms on 648 train days.

## Minimum-sentence check (>= 10 eligible sentences, both sides)

- Known before the rule: 269; pass both sides: 265; fail current-only: 0; fail prior-only: 0; fail both: 4; known after the rule: 265.
- Failures become `unknown` (tilt 0, excluded from the known counts) with a reason naming the failing side; rows already unknown keep their original reason.
- Current-side sentences over all in-scope 10-K filings: median 248, mean 237.5, <10: 5; prior-side: median 248, mean 235.4, <10: 5, missing: 8.

## Diagnostic reproduction (cross-check, NOT the result)

- Parent's 10-K-only diagnostic, pre-rule panel: reported mean IC -0.0219, NW t -1.59, n_days 611, n_known 269; reproduced mean IC -0.0219, NW t -1.59, n_days 611, n_known 269 — within tolerance: True.
- Second cut (>= 10 sentences both sides), reported +0.0351, t +1.78, n=497 days, 260 known filings; 10-K-only construction: mean IC -0.0238, t -1.74, n_days 611 (265 known); all-forms construction: mean IC -0.0074, t -0.56, n_days 637 (481 known). Neither construction reproduces the reported +0.0351, so the second diagnostic's exact construction is not determinable from the record (its first version errored on read_json leaving filing_date as strings; corrected after the run by parsing dates explicitly). It was post-hoc motivation, not the frozen test, and does not affect the verdict.

## Rank correlation (primary): 20d sector-relative IC

| series | n days | mean IC | NW t (lag 19) | mean symbols/day |
|---|---|---|---|---|
| haiku | 637 | 0.0350 | 2.0261565096535223 | 133.0 |
| score_adj | 637 | 0.0434 | 2.760852750832675 | 133.0 |
| delta | 611 | -0.0238 | -1.74101443179741 | 114.3 |

IC change (score_adj − Haiku): 0.0084 (paired daily NW SE 0.0061, t 1.36791776810388).
Issuer-cluster bootstrap (500 draws): mean change 0.0087, 95% CI [-0.0054, 0.0241], fraction positive 0.88.

## Portfolio: baseline (v2 Haiku) vs experiment (Haiku + 10-K delta tilt)

| cost | arm | net return | Sharpe | max DD | turnover/day | trades |
|---|---|---|---|---|---|---|
| 0bps | baseline | 55.73% | 0.9319580352240308 | -23.55% | 0.0184 | 798 |
| 0bps | experiment | 27.80% | 0.521734957526514 | -25.01% | 0.0273 | 522 |
| 10bps | baseline | 53.86% | 0.9094656241339992 | -23.65% | 0.0184 | 798 |
| 10bps | experiment | 25.53% | 0.49258631167474026 | -25.13% | 0.0273 | 522 |
| 20bps | baseline | 52.01% | 0.8869540824753142 | -23.75% | 0.0184 | 798 |
| 20bps | experiment | 23.30% | 0.46342185119781615 | -25.25% | 0.0273 | 522 |

Net-return difference at 10bps: -28.33pp. Time-block bootstrap (20-session blocks, 500 draws): mean -22.50pp, 95% CI [-96.55pp, 63.76pp], fraction positive 0.25.

## Sensitivities

1. Remove the largest contributor (NVDA, attribution 11.10pp): net10 baseline 76.36% vs experiment 23.85% (diff -52.50pp); IC change 0.0090 (Haiku 0.0338 vs score_adj 0.0428).
2. Delay experiment entry one extra session: net10 23.18% (vs experiment 25.53%), diff vs baseline -30.68pp, max DD -24.97%, turnover 0.0277, trades 572.

## Passage pairs (top-5 highest-delta 10-K filings)

Judge whether the feature detects meaningful change or formatting noise.

### VRTX 10-K 2026-02-13 (delta 0.90, 262/291 sentences, prior 292 sentences)

Accession 0000875320-26-000056 (prior 0000875320-25-000053).

**Strongest changed passage** (Jaccard 0.06):

> member countries of a global minimum tax.

**Closest prior match** (Jaccard 0.06):

> As a result, certain countries have declined to reimburse, or delayed their reimbursement of, some of our products.

### SBUX 10-K 2025-11-14 (delta 0.72, 225/313 sentences, prior 250 sentences)

Accession 0000829224-25-000114 (prior 0000829224-24-000057).

**Strongest changed passage** (Jaccard 0.07):

> Some such laws include private rights of action.

**Closest prior match** (Jaccard 0.07):

> Unions have secured representation rights at hundreds of our more than 10,000 U.S.

### OXY 10-K 2026-02-18 (delta 0.61, 118/193 sentences, prior 231 sentences)

Accession 0001628280-26-009059 (prior 0000797468-25-000029).

**Strongest changed passage** (Jaccard 0.08):

> These include well blowouts, fires, explosions, pipeline ruptures, spills, emissions or releases of regulated materials into the soil, surface water, ground water or the marine environment, material or mechanical failures, power outages, industrial accidents, abnormally pressured or structured formations, severe weather events (such as hurricanes, floods, freezes, heat waves or droughts), land deformations (such as earthquakes, landslides or subsidence), other acts of nature, pandemics, physical or cyber-attacks, terrorist attacks, piracy and other events that cause operations to be curtailed or cease.

**Closest prior match** (Jaccard 0.08):

> These factors include, among others: ■Worldwide and domestic supplies of, and demand for, oil, NGL, natural gas and refined products; ■The cost of exploring for, developing, producing, refining and marketing oil, NGL, natural gas and refined products; ■Operational impacts such as production disruptions, technological advances and regional market conditions, including available transportation capacity and infrastructure constraints in producing areas; ■Changes in weather patterns and climate; ■The impacts of the members of OPEC and non-OPEC member-producing nations that may agree to and maintain production levels; ■The ongoing global impact of the Russia-Ukraine war and conflicts in the Middle East; ■The worldwide military and political environment, including uncertainty or instability resulting from an escalation or outbreak of armed hostilities or acts of terrorism in the United States or elsewhere; ■The price and availability of and demand for alternative and competing fuels and emissions reducing technology; ■Technological advances affecting energy consumption and supply; ■Government policies and support and market demand for low-carbon technologies; ■Domestic and international government regulations, tariffs and taxes, including those that restrict the import or export of hydrocarbons and other products and goods; ■Shareholder activism or activities by non-governmental organizations (NGOs) to restrict the exploration, development and production of oil, NGL and natural gas; ■Additional or increased nationalization and expropriation activities by international governments; ■The impact and uncertainty of world health events, including pandemics and epidemics; ■The effect of releases from or replenishment of the U.S.

### ETN 10-K 2026-02-26 (delta 0.52, 67/130 sentences, prior 83 sentences)

Accession 0001551182-26-000007 (prior 0001551182-25-000006).

**Strongest changed passage** (Jaccard 0.07):

> We also maintain single-source supplier relationships because either alternative sources are not available, or the relationship is advantageous due to certain considerations, such as performance, quality, support, delivery, capacity, or price.

**Closest prior match** (Jaccard 0.07):

> Any such disruption could cause delays in production and shipment of products and the loss of sales and customers, and insurance proceeds may not adequately compensate for losses.

### ADBE 10-K 2024-01-17 (delta 0.49, 123/251 sentences, prior 258 sentences)

Accession 0000796343-24-000006 (prior 0000796343-23-000007).

**Strongest changed passage** (Jaccard 0.08):

> Subsequent to December 1, 2023, the delayed draw term loan agreement was terminated.

**Closest prior match** (Jaccard 0.08):

> If sales to any of our customers outside of the Americas are reduced, delayed or canceled because of any of the above factors, our revenue may decline.
