# Equibles Pilot Returns Test — Re-run dec2026

Generated 2026-12-03. Machine-readable: `exp-equibles-pilot-returns-dec2026.md`. Design (registered BEFORE the November run): `exp-equibles-pilot-returns-design.md`. Wrapper: `scripts/run_equibles_rerun.py`. Prices: `experiments/equibles-pilot-raw/prices-adjusted-2026-12-03-*.csv` (Alpaca daily bars, adjustment = all, split + dividend).

## Verdict: NO EVIDENCE

Drop-rule outcome: **DROP** — bar not cleared and every score IC is within one standard error of zero (SE ~= 0.24 at n=21; max |IC| = 0.14) — the signal is still ~0

## What was tested

21 of the 21 scored calls (0 excluded — see below). Returns are adjusted-close returns from the call date T to T+20 (20th trading day after T); excess returns are vs SPY over the same window. T is the call date even when the call was after market close, per the registered design.

## Headline ICs

| Signal | vs raw return | vs excess return |
|---|---|---|
| score (n = 21) | Pearson +0.14 (t +0.64, p = 0.53); Spearman +0.07 (t +0.29, p = 0.77) | Pearson +0.13 (t +0.57, p = 0.58); Spearman -0.06 (t -0.25, p = 0.80) |
| qoq_score_delta (n = 15) | Pearson +0.14 (t +0.50, p = 0.62); Spearman +0.18 (t +0.66, p = 0.52) | Pearson -0.07 (t -0.25, p = 0.80); Spearman -0.15 (t -0.53, p = 0.61) |
| evasion (n = 21) | Pearson -0.20 (t -0.89, p = 0.38); Spearman -0.07 (t -0.30, p = 0.77) | Pearson -0.13 (t -0.59, p = 0.56); Spearman +0.02 (t +0.10, p = 0.92) |
| analyst_tone (n = 21) | Pearson -0.17 (t -0.76, p = 0.46); Spearman -0.06 (t -0.25, p = 0.80) | Pearson -0.11 (t -0.48, p = 0.64); Spearman -0.05 (t -0.21, p = 0.83) |

## Median split (score)

Median score 0.20. Above-median (n = 10): +6.61% raw, +5.65% excess. Below-median (n = 6): +0.58% raw, -0.73% excess. Spread **+6.03pp raw / +6.38pp excess**. 5 calls sit exactly at the median and are dropped from the split per the design.

## Excluded calls (0 of 21)

None — every scored call had a complete T+20 window.

## Per-call returns

| Ticker | Call date | T+20 | Score | 20d raw | 20d excess |
|---|---|---|---|---|---|
| ABBV | 2026-04-29 | 2026-05-28 | +0.45 | +7.23% | +1.18% |
| ABBV | 2026-07-31 | 2026-08-28 | +0.30 | +1.81% | -1.18% |
| ABBV | 2026-10-30 | 2026-11-30 | +0.45 | -1.29% | +1.73% |
| ABT | 2026-01-22 | 2026-02-20 | +0.20 | +3.31% | +3.25% |
| ABT | 2026-04-16 | 2026-05-14 | -0.35 | -11.07% | -17.70% |
| ABT | 2026-07-16 | 2026-08-13 | +0.20 | +12.58% | +8.97% |
| ABT | 2026-10-21 | 2026-11-18 | -0.35 | +3.95% | +9.50% |
| AMD | 2026-05-05 | 2026-06-03 | +0.45 | +52.71% | +48.50% |
| AMD | 2026-08-04 | 2026-09-01 | +0.60 | -11.37% | -10.13% |
| AMD | 2026-11-03 | 2026-12-02 | +0.45 | -5.40% | -3.35% |
| AMGN | 2025-11-04 | 2025-12-03 | +0.20 | +17.25% | +15.97% |
| AMGN | 2026-02-03 | 2026-03-04 | -0.30 | +12.79% | +13.43% |
| AMGN | 2026-04-08 | 2026-05-06 | +0.05 | -5.35% | -13.90% |
| AMGN | 2026-11-03 | 2026-12-02 | +0.30 | +5.19% | +7.24% |
| AMT | 2026-04-28 | 2026-05-27 | -0.10 | +3.69% | -1.76% |
| AMT | 2026-07-28 | 2026-08-25 | +0.20 | +4.12% | +0.74% |
| AMT | 2026-10-27 | 2026-11-24 | -0.10 | -0.54% | +6.07% |
| AMZN | 2026-02-05 | 2026-03-06 | +0.20 | -4.26% | -3.48% |
| AMZN | 2026-04-29 | 2026-05-28 | +0.50 | +4.17% | -1.88% |
| AMZN | 2026-07-30 | 2026-08-27 | +0.45 | +8.82% | +4.85% |
| AMZN | 2026-10-29 | 2026-11-27 | +0.45 | +4.24% | +9.57% |

## Spend

$0.00. No LLM calls (scores are frozen). Prices from the existing Alpaca paper account (data reads only). No orders, no live trading.

## Honest caveats

- n is tiny; a single call can move any IC by ~0.2.
- 16 ICs on one small sample with no multiple-testing correction; the pre-registered bar (|IC| >= 0.3, p < 0.10) was read against that multiplicity.
- Single-model, single-pass scores; Haiku 5.5 may know these calls' outcomes (knowledge-cutoff contamination).
- This test does not touch the frozen holdout and says nothing about v2/v3/H3/C1c.

