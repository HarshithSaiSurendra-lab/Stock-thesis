# Historical-universe audit — January 2, 2024

## Verdict

**Partially reproducible from accessible data.**

The original 133-name seed list cannot be reconstructed as a
January 2, 2024 universe. A clearly labeled S&P 500 alternative can
be reconstructed approximately from accessible change records and a
manually maintained historical-components dataset, and individual
membership decisions around the date can be verified from dated
S&P Dow Jones Indices announcements. But I did not find an accessible
official, dated, full constituent snapshot for January 2, 2024 with
stable company/security identifiers. The accessible historical list
is ticker-based and manually curated; Wikipedia's change table is a
selected-changes record, not a complete membership ledger. That is
enough for a one-date audit example, not enough to certify a complete
point-in-time universe for research without further source work.

This audit is separate from the registered 133-name research. It does
not change the preview, Friday's operating review, January's gate, or
trading permissions. No returns analysis, model training, purchases,
or orders were performed.

## Original 133-name seed list

`config.DEFAULT_SEED_SYMBOLS` is a hardcoded tuple of 133 tickers in
the 2026 project configuration. I found no documented membership rule
for it at January 2, 2024 or at project setup: no “largest N by market
cap as of [date]” rule, no point-in-time index-membership rule, and no
dated source list in the repo. The repo's own recorded limitation says
the same: no documented selection criterion, historical membership
not verified per date, and price coverage does not establish that the
names would have been selected then.

Plainly: **its historical membership cannot be reconstructed.** I do
not invent a rule and call it the original strategy. Historical
results using the list remain fixed-universe replays.

## Alternative tested: S&P 500 membership

The alternative is not the original universe and not the full U.S.
market. It is one large-cap index. S&P Dow Jones Indices describes
the S&P 500 size guideline as capturing approximately the 85th
percentile of cumulative total-company market capitalization in the
S&P Total Market Index. That excludes most listed U.S. companies by
count and the entire mid/small-cap segment by design.

Documented membership rule, in brief: U.S. common equities/REITs on
eligible exchanges must clear eligibility criteria for addition —
market-cap guideline, float-adjusted market cap at least half the
threshold, investable weight factor at least 0.10, liquidity tests,
and positive as-reported earnings for the latest quarter and latest
four quarters summed — and the Index Committee makes the final
selection, considering sector representation. Eligibility is for
addition, not continued membership; a constituent that later falls
below an addition threshold is not automatically removed. Effective
January 2, 2024, the S&P 500 unadjusted market-cap guideline for
additions rose from $14.5B to $15.8B. That guideline did not by itself
decide who was a member on January 2.

What was knowable by January 2, 2024 for the boundary example: on
December 1, 2023, S&P DJI announced changes effective before the open
on December 18, 2023 — Uber (UBER), Jabil (JBL), and Builders
FirstSource (BLDR) joined the S&P 500; Sealed Air (SEE), Alaska Air
Group (ALK), and SolarEdge (SEDG) left it. Therefore UBER/JBL/BLDR
were members on January 2, 2024 and SEE/ALK/SEDG were not members,
based only on a pre-date announcement and its effective date.

A member that subsequently left: Whirlpool (WHR) and Zions
Bancorporation (ZION) were still members on January 2, 2024 in the
accessible historical-components record; a later S&P DJI announcement
(March 1, 2024) deleted them effective before the open on March 18,
2024, replaced by Super Micro Computer (SMCI) and Deckers Outdoor
(DECK). The later record is used only to verify what happened
afterward, never to decide January 2 eligibility.

## Identity across ticker changes

Ticker strings are not company identity. The audit key should be a
stable issuer/security identifier — SEC CIK for the filer, plus
CUSIP/FIGI for the security where available — with ticker treated as
a dated attribute.

Examples knowable before January 2, 2024:

- Meta Platforms: FB became META before the open on June 9, 2022;
  the SEC-filed release says the CUSIP remained unchanged. The filer
  is CIK 1326801. A ticker-only history that treats FB and META as
  different companies, or later reuses FB for another issuer, breaks
  identity.
- Revvity: PerkinElmer (PKI) became Revvity (RVTY) effective May 16,
  2023; OCC's corporate-action memo gives CUSIP 714046109, and the
  SEC filer is CIK 31791. On January 2, 2024 the member security is
  RVTY, not PKI.

The accessible historical-components CSV is ticker-based, so it does
not itself carry CIK/CUSIP identity. That is one reason the verdict is
partial rather than reproducible.

## “Not a member” versus “membership unknown”

- **Not a member** requires affirmative dated evidence: for example,
  SEE/ALK/SEDG were deleted effective December 18, 2023, so they were
  not S&P 500 members on January 2, 2024.
- **Membership unknown** is the correct label when the accessible
  evidence is only absence from a selected-changes table or from an
  uncertified list. Absence from Wikipedia's selected changes does
  not prove non-membership, because the dataset maintainer explicitly
  warns that Wikipedia shows selected changes, not all changes, and
  that the past cannot be reconstructed from those changes alone.
  Later addition records can verify afterward that a company joined
  later, but they must not be used as the January 2 eligibility rule.

## Evidence table

| Question | Evidence | Effective / publication date | Source |
|---|---|---:|---|
| Did the 133 seed list have a documented rule? | Hardcoded `DEFAULT_SEED_SYMBOLS`; repo limitation records no documented selection criterion and no per-date historical membership verification. | Project setup in 2026; limitation recorded Dec 1, 2026 | Local repo: `config.py`; research `PROGRESS.md` universe-limitation entry |
| What was the S&P 500 addition size guideline on the audit date? | Unadjusted market-cap guideline rose $14.5B → $15.8B for S&P 500 additions; criteria are for additions, not continued membership. | Effective Jan 2, 2024 | https://www.nasdaq.com/press-release/sp-dow-jones-indices-announces-update-to-sp-composite-1500-market-cap-guidelines-2024 |
| Which boundary names were members / not members on Jan 2, 2024? | UBER/JBL/BLDR added; SEE/ALK/SEDG deleted. | Announced Dec 1, 2023; effective before open Dec 18, 2023 | https://www.prnewswire.com/news-releases/uber-technologies-jabil-and-builders-firstsource-set-to-join-sp-500-others-to-join-sp-midcap-400-and-sp-smallcap-600-302003730.html |
| Did a Jan 2 member subsequently leave? | WHR and ZION deleted; SMCI and DECK added. Later record used only as after-the-fact verification. | Announced Mar 1, 2024; effective before open Mar 18, 2024 | https://www.prnewswire.com/news-releases/super-micro-computer-and-deckers-outdoor-set-to-join-sp-500-others-to-join-sp-100-sp-midcap-400-and-sp-smallcap-600-302077677.html |
| How complete is the accessible historical list? | Historical CSV exists, but post-2019 changes are manually curated; maintainer warns Wikipedia selected changes are incomplete and cannot alone reconstruct the past. | Dataset maintained after 2019; README current at audit | https://github.com/epicycloids/sp500-tickers/blob/HEAD/README.md |
| How is identity preserved across a ticker change? | FB → META before open Jun 9, 2022; CUSIP unchanged; filer CIK 1326801. | Announced May 31, 2022; effective Jun 9, 2022 | https://www.sec.gov/Archives/edgar/data/1326801/000132680122000070/may312022-exhibit991.htm |
| Second identity example | PKI → RVTY effective May 16, 2023; CUSIP 714046109. | Effective May 16, 2023 | https://infomemo.theocc.com/infomemos?number=52414 |

## Recommendation

Stop after this example. Extending it is **not worth the effort for
the registered 133-name research**, because that research is frozen
as fixed-universe replay and this audit must stay separate from it.

Extension would be worth it only if a future, separately registered
research design needs a point-in-time universe. In that case, do not
hand-build membership from Wikipedia selected changes. First obtain
an official or licensed constituent history with announcement and
effective dates plus stable identifiers (CIK/CUSIP/FIGI), or begin
archiving dated constituent/holdings snapshots prospectively. Until
then, label S&P 500 reconstruction from accessible free sources as
partially reproducible and large-cap-index-only.
