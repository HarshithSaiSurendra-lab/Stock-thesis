# Portfolio risk report — synthetic inputs v1

## Lead finding and decision

**Finding that changes understanding:** identical capital, identical
$20,000 position sizes, identical sector weights, and identical
individual volatilities do not imply identical portfolio risk. Raising
every pairwise correlation from 0.10 to 0.80 raises estimated
portfolio volatility from **11.38% to 19.28%** ($11,384 to $19,282 on
$100,000), a 69% increase, while the two deterministic shock losses
below are unchanged. Position-size and sector-weight views alone
cannot see that difference.

**Decision it supports:** add a read-only correlation/risk-contribution
view to preview review before discussing any sizing rule or veto. This
synthetic example supports measuring the exposure; it does not support
adopting a new rule.

## Existing-component check (reuse evidence)

Searched `~/workspace/stock-thesis` and `~/workspace/stock-thesis-research`
for covariance, correlation matrix, risk contribution, sector
concentration, stress/shock, and portfolio-risk reporting.

- `guardian.py` has a post-trade single-position concentration cap
  (`max_position_pct`); it does not compute portfolio volatility,
  correlations, sector concentration, or risk contributions.
- `sector_map.py` maps real symbols to sector benchmarks; not used
  here because the inputs are synthetic labels, not real symbols.
- Decision-attribution "concentration" is a return decomposition
  (top-5 versus top-20), not a forward risk report.
- No existing covariance / component-risk / shock-loss report was
  found, so this small stdlib-only driver was built rather than
  duplicating a covered component. No production code was edited.

## Synthetic inputs (explicit, reproducible)

Capital $100,000. Five positions of $20,000 (20%) each in both
portfolios. Same positions, sectors, and assumed annual volatilities;
only the common pairwise correlation differs.

| Position | Sector | Weight | Dollars | Assumed volatility |
|---|---|---:|---:|---:|
| T1 | Technology | 20% | $20,000 | 30% |
| T2 | Technology | 20% | $20,000 | 25% |
| T3 | Technology | 20% | $20,000 | 20% |
| H1 | Health Care | 20% | $20,000 | 15% |
| F1 | Financials | 20% | $20,000 | 15% |

- High-correlation portfolio: every pairwise correlation = 0.80.
- Low-correlation portfolio: every pairwise correlation = 0.10.
- No real prices, returns, or estimated market data are used.

## Estimated risk (from the assumed volatilities/correlations)

With `a_i = weight_i × volatility_i = [0.06, 0.05, 0.04, 0.03, 0.03]`,
equicorrelation variance is
`(1−ρ)·Σa_i² + ρ·(Σa_i)²`, where `Σa_i = 0.21` and `Σa_i² = 0.0095`.

| Portfolio | ρ | Variance | Est. volatility | Est. dollar volatility |
|---|---:|---:|---:|---:|
| High correlation | 0.80 | 0.03718 | 19.28% | $19,282 |
| Low correlation | 0.10 | 0.01296 | 11.38% | $11,384 |

Sector concentration is identical in both: Technology 60%, Health
Care 20%, Financials 20%; sector HHI 0.44; effective sectors 2.27.

Largest contributor to estimated risk is **T1** in both portfolios,
but its share moves opposite to total risk:

| Portfolio | Largest contributor | Risk share | Component dollar volatility |
|---|---|---:|---:|
| High correlation | T1 | 29.05% | $5,601 |
| Low correlation | T1 | 34.72% | $3,953 |

Lower correlation reduces total risk, so T1's own volatility accounts
for a larger share of a smaller total. Component volatilities sum to
portfolio volatility and risk shares sum to 100% (asserted in driver).

## Hypothetical shocks (assumptions, not estimates)

These are deterministic what-if losses. No probability, likelihood, or
forecast is attached, and they are kept separate from estimated
volatility above. Correlation does not enter either calculation.

| Assumed shock | High-correlation loss | Low-correlation loss |
|---|---:|---:|
| Broad market: every position −10% | $10,000 | $10,000 |
| Sector: Technology −20%, others flat | $12,000 | $12,000 |

The sector shock loses more than the broad shock here only because
60% of capital sits in Technology and the assumed sector move is
twice as large. That is arithmetic from the assumptions, not evidence
about which shock is more likely.

## Scope and verification

Read-only synthetic report only: no new sizing rule, no veto, no
broker call, no real prices/returns. Friday's review, reserved
windows, closed experiments, January's gate, and order permissions are
unchanged.

Driver: `experiments/portfolio-risk-report-synthetic-v1/run_report.py`
Output: `experiments/portfolio-risk-report-synthetic-v1/portfolio-risk-report-synthetic-v1.json`

Verification: driver run twice with identical headline output;
hand-check assertions for both variances, T1 risk shares, risk-share
and component-volatility sums, sector HHI, and both shock losses all
pass (`assertions_passed: true`).
