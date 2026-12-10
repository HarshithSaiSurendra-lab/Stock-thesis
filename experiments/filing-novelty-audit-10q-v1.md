# Filing-novelty audit — 10 development-period 10-Qs (v1)

**Finding that changes understanding:** in this sample the 10-Q is
almost never where the headline result or guidance first becomes
public — 16 of 30 audited claims were already public in the earnings
release / 8-K exhibit, and every headline-result claim with a
verifiable earlier timestamp was already public. What the 10-Q adds
is concentrated in financing, legal, capital-return, and
subsequent-event detail (7 claims first found in the filing, 4
materially updated).

**Decision it supports:** timestamp filing-derived features to the
earnings 8-K / release, not the 10-Q filing date, and treat a
10-Q-date score as mostly stale for headline claims; if novelty is
wanted, mine the detail sections rather than MD&A headlines. This is
an audit finding only — no feature, model, or January change is made
here.

## Existing components checked and reused

- Reused the existing EDGAR excerpt dataset
  (`data/edgar_excerpts/`, built by `build_edgar_dataset.py`):
  MD&A + risk text with accession, CIK, filing date, period end, and
  source URL for the 133-name fixed universe. No new dataset built.
- `exp-filing-delta-v1` compared Risk Factors text against the prior
  filing (closed, DROP); it did not compare claims against earnings
  releases/8-K exhibits. No prior claim-novelty audit was found, so
  this audit is not a rebuild of covered work.
- Earnings-release/8-K handling in the repo is limited to the
  excerpt builder (10-K/10-Q only); earlier-source comparison here
  used dated issuer releases and 8-K exhibits located per filing.

## Frozen sampling rule (return-blind, fixed before claim inspection)

Universe: all Form 10-Q records in the existing excerpt inventory
with filing date in the development period 2024-01-02–2026-08-17
(N=1,061). Sort by (filing_date, ticker, accession). Take the records
at zero-based indices floor((2k+1)·N/20) for k=0..9 — i.e. the
midpoint of each decile of the chronologically sorted inventory.
No prices, returns, scores, or outcomes enter the rule; it is
reproducible from the inventory alone.

Sample: CB 2024-04-26, KMB 2024-07-23, MDT 2024-08-27,
UPS 2024-11-06, APD 2025-05-01, AMT 2025-07-29, HON 2025-10-23,
ORCL 2025-12-11, ETN 2026-05-05, AAPL 2026-07-31.

Claim rule (consistent per filing, 3 claims × 10 filings = 30):
(1) headline result, (2) guidance/outlook, (3) one
financing/legal/capital detail claim from MD&A/risk text. Each claim
was compared against the issuer's earnings release / 8-K Exhibit 99.1
and dated issuer announcements found for that quarter.

## Classification counts (30 claims)

| Classification | Count |
|---|---:|
| already public | 16 |
| materially updated | 4 |
| first found in filing | 7 |
| unknown | 3 |

**“First found” is not proof there was no earlier disclosure.** It
means the claim was not located in the earnings release / 8-K exhibit
or dated announcements searched for that quarter. Earlier disclosure
in a call, supplement, prior 8-K, or press item outside the search
would reclassify it.

Full per-claim evidence — claim text, classification, earlier-source
date and URL, accession, and ambiguity note — is in
`experiments/filing-novelty-audit-10q-v1/claims.csv`
(summary: `summary.json`).

## Coverage and ambiguous cases

- Coverage: 10/10 sampled filings located in the excerpt inventory;
  10/10 earnings releases or 8-K exhibits located; 30/30 claims
  classified. AMT's earlier source is a dated secondary report of the
  release (issuer exhibit not retrieved), so its two already-public
  classifications rest on weaker provenance.
- Same-day ordering: KMB, APD, AMT, HON, and ETN released earnings
  the same calendar date as the 10-Q. Release-versus-acceptance
  timestamps were not verified from EDGAR acceptance headers in this
  audit. Morning-release cases (KMB, AMT, HON, ETN) are classified
  already public with that caveat; APD's two headline/guidance claims
  are classified unknown because ordering could not be established.
- AAPL guidance: no formal guidance in the release; call outlook was
  not audited as a dated exhibit, so that claim is unknown, not
  first-found.
- CB guidance: no formal guidance in the release; the interest-
  expense expectation was first located in the 10-Q (first found,
  with the caveat above).
- Detail claims classified materially updated (APD strategic-review
  costs, HON Resideo/environmental items, ORCL senior notes, ETN
  notes/acquisitions) had an earlier public anchor but the 10-Q added
  amounts, tranches, or contingency detail not in the release.
- Excerpt limitation: claims were drawn from MD&A/risk excerpts, not
  full financial-statement notes; note-only novelty is undercounted.
- Fixed-universe limitation: the inventory is the 133-name seed list
  (fixed-universe replay universe); results describe large-cap
  filers in that list, not all 10-Q filers.

## Scope compliance

No prices, returns, training, data purchases, or orders. Reserved
windows were not read (sample ends 2026-07-31, inside the development
period). Closed experiments, Friday's operating review, January's
gate, and order permissions are unchanged. Stop after this
deliverable.
