# How markets actually work — a primer for ATS

Status: LEARNING NOTE ONLY. Not a signal, not registered, changes
nothing in any live design. Filed Nov 28, 2026 — written because the
user asked, in the main chat, for a deeper insight into how markets
work and how they are structured, after sharing the Aschenbrenner
Letter 5 reel. Milo had said in the ATS chat that the reel itself
teaches none of this, and offered to put a proper note together.
This is that note.

## Why this note exists

The Letter 5 reel is a sector thesis (AI infrastructure: chips,
energy, data centres, memory) plus a fund letter. It contains nothing
about exchanges, market makers, order flow, or liquidity. A thesis
about *what* to own is not an understanding of *how* a trade happens.
This note covers the how, in plain language, and ties each piece back
to a decision ATS already makes — so the structure explains the
system, not just the theory.

Sources for the mechanics below: the trade-execution walkthrough at
https://www.gridoasis.com/guides/stock-market/how-trades-execute/
(16 registered exchanges, ~30 ATS/dark pools, wholesalers; NBBO;
NSCC clearing; T+1 settlement via DTC) and the market-structure
explainer at https://www.finlitsimplified.org/trading-and-orders/what-is-the-stock-market
(exchanges vs ATSs under Regulation ATS; order-protection rule;
payment for order flow; broker best-execution duty and Rule 606
venue reports). The Aschenbrenner essay itself is at
https://situational-awareness.ai/wp-content/uploads/2024/06/situationalawareness.pdf

## 1. Primary vs secondary market — where money actually goes

- Primary market: a company sells *new* shares (IPO, follow-on
  offering) and receives the money. Underwriters price and allocate
  it, mostly to institutions.
- Secondary market: everything ATS trades in. Shares already exist
  and change hands between investors. Your buy is another investor's
  sell; the company gets nothing from the trade. A liquid secondary
  market still matters to the company — it makes later raises,
  employee stock pay, and acquisitions with shares easier — but the
  trade itself is investor-to-investor.

ATS consequence: ATS is a secondary-market system. Its edge, if any,
has to come from predicting *other investors'* behaviour (price,
volume, filing language), not from anything the company does with
the trade proceeds.

## 2. The market is not one place — it is fragmented

There is no single "stock market". In the US there are 16 registered
exchanges (NYSE, Nasdaq, NYSE Arca, Cboe BZX, IEX, and others),
roughly 30 alternative trading systems (ATSs — note the name
collision: in market-structure language "ATS" means Alternative
Trading System, a broker-dealer venue, *not* this trading system),
and several wholesale market makers that fill orders internally.
One stock can trade on a dozen venues in the same second.

The price on your screen is a composite: the National Best Bid and
Offer (NBBO) — the highest bid and lowest ask across all venues.
Under SEC Regulation NMS, a broker must fill you at the NBBO or
better, whichever venue it routes to. That is the order-protection
rule; note it was *proposed for repeal* by the SEC in June 2026 and
remains a proposal, not a done change — do not build ATS assumptions
on its repeal.

ATS consequence: ATS's daily bars are a composite too. A "close"
price is not a price at one venue; it is the last composite print.
That is one reason the freshness rule exists — "latest complete bar
IS the latest completed NYSE session" — and why a stale bar or a
stale quote is rejected rather than traded on.

## 3. The order book, the spread, and who is on the other side

- The order book is the live list of bids (what buyers will pay) and
  asks (what sellers will accept) at each price, with quantities.
- The bid-ask spread is the gap between the best bid and best ask.
  It is the most basic cost of trading: a market buy pays the ask, a
  market sell takes the bid, so you start every round trip down by
  roughly the spread.
- Market makers post both a bid and an ask all day and earn the
  spread. On Nasdaq they are firms like Citadel Securities, Virtu,
  and Jane Street; on the NYSE, Designated Market Makers (DMMs) have
  extra obligations to keep trading fair and orderly in their
  assigned stocks. They are not betting on direction; they are paid
  to be there when you want to trade.
- Most retail orders never reach an exchange book. Brokers route
  them to wholesalers, who fill them from their own inventory,
  often at a price slightly *better* than the NBBO (price
  improvement), and pay the broker for the flow — payment for order
  flow (PFOF). That is part of how zero-commission trading is funded.
  Brokers still owe a duty of best execution (best terms reasonably
  available, weighing price, speed, and likelihood of filling), and
  under SEC Rule 606 they publish quarterly reports naming where
  their orders went and what each venue paid them.

ATS consequence: ATS's 10bps cost assumption is not a guess about
commissions — it is a stand-in for spread + market impact + slippage.
A signal that looks good before costs and dies at 10bps is telling
you the edge was smaller than the spread. Qualification (Nov 29,
2026): the quoted spread the daily run logs is an ENTRY spread. If
both entry and exit cross the spread, the round-trip spread cost
relative to midpoint is roughly half the entry spread plus half the
exit spread. A single 10 bps IEX quote therefore estimates the
round-trip spread cost only under an assumption about the exit
spread — it cannot by itself establish that the trade consumed its
entire round-trip budget. That is exactly what the
cost-sensitivity check (10 vs 20bps) in the Brevan/BlackRock prep
is testing. And it is why "cheap on PEG" is not a timing signal:
valuation says nothing about the spread, the book, or who is
standing on the other side today.

## 4. Order types — what you are actually instructing

- Market order: buy at the current ask / sell at the current bid,
  whatever it is. Certainty of filling, no certainty of price.
  Dangerous in fast markets and thin names.
- Limit order: buy/sell only at your price or better. Certainty of
  price, no certainty of filling.
- Stop order: becomes a market order when a trigger price is hit.
  It does not guarantee the trigger price — in a gap down, the fill
  can be far below it. This is the exact failure mode ATS's stop
  work (B16–B18) is built around: confirm a stop's final state by
  order ID, reading status and cumulative fill quantity, never infer
  it from the stop disappearing from the open-orders list.
- Auctions: the open and the close are not continuous trading —
  they are auctions that set the opening and closing prices from
  accumulated orders. ATS decides at 16:15 ET, after the close, on
  completed bars; it does not chase the closing auction.

ATS consequence: ATS's exact-once order lifecycle (one logical
order produces at most one broker order, deterministic order id,
poll-then-resubmit on timeout, fill deduplication) exists because
in this structure an order can be accepted, partially filled, or
lost in transit without a clean answer — a timeout or repeated 404
alone never proves an order was never accepted.

## 5. Clearing and settlement — the trade is not done at the fill

After the match: the NSCC (clearinghouse) steps in as buyer to
every seller and seller to every buyer, nets each firm's trades
into one position per stock, and the DTC moves shares and cash the
next business day — T+1 settlement (in force since May 2024; it was
T+2 before that). If a firm fails, the clearinghouse is the
backstop; that is also why margin exists — it is the clearinghouse's
collateral against a member not settling.

ATS consequence: paper trading on Alpaca simulates fills, not
clearing. A paper fill is a broker's word, not a settled transfer.
That is one more reason the soak is paper-only and the daily job
stays in preview until the exposure fixes are proven in simulation.

## 6. Halts, circuit breakers, and why prices jump

- Single-stock halts: trading pauses on news, volatility, or a
  pending announcement; orders queue and the reopen is an auction.
- Market-wide circuit breakers: the whole market pauses at set
  S&P 500 drops (7%, 13%, 20%).
- Gaps: a stock can open far from yesterday's close on overnight
  news — a stop set at yesterday's price does not protect you from
  a gap. ATS's reversion designs (H7) live in this world: a
  mean-reverting window can look like an edge and still be a
  regime effect, which is why H7's 9.22 holdout Sharpe against a
  1.178 walk-forward is treated as a warning, not proof.

## 7. Where the data comes from — SIP vs direct feeds

- The SIP (Securities Information Processor) consolidates quotes
  and trades from all venues into the NBBO and the tape everyone
  sees. It is slower than direct exchange feeds by microseconds to
  milliseconds — irrelevant to a daily system, decisive to a
  high-frequency one.
- ATS does not compete on speed. It competes, if at all, on a
  20-day horizon (the ranker's target: 20-day forward excess return
  vs SPY). At that horizon, the consolidated SIP feed would be fine —
  but ATS does not use it: its bars and quotes come from the IEX feed
  (quote_feed: iex). So what ATS logs is a quoted spread, not the
  NBBO, which is reserved for a confirmed consolidated quote. What
  matters is that the bar is complete and the quote is current — hence
  the data-freshness block in every decision log and the StaleBarsError
  on a stale frame.

## 8. What Letter 5 does and does not teach

- Does teach (as thesis, not fact): inference demand growing fast;
  supply bottlenecks in chips/memory/power; whoever wins still
  needs the infrastructure. Filed as hypothesis-only material in
  `experiments/hypothesis-situational-awareness-rotation-v1.md`.
- Does not teach: any of sections 1–7 above. No exchanges, no
  market makers, no order flow, no liquidity, no clearing.
- The standing caution filed with it matters more than the picks:
  the fund lost 65% in Q3 2026 on leveraged bets in exactly the
  infrastructure/memory complex it is bullish on — up 439% through
  June, nearly collapsed in July, margin calls forced sale of most
  of the public book to Citadel. A thesis can be right about the
  decade and the position can still blow up in a month on leverage
  and concentration. ATS stays paper-only with no leverage; that
  loss is the case study in why.

## 9. What to read next (in order)

1. This note, re-read after the January fresh-validation gate —
   the gate result will say which parts of the structure actually
   bit (costs? gaps? stale data?) and which did not.
2. Larry Harris, *Trading and Exchanges* (Oxford, 2003) — the
   standard textbook on market microstructure: order types, venues,
   liquidity, and why markets are designed the way they are. The
   one book if you read one.
3. SEC investor education (investor.gov) on order types, best
   execution, and PFOF — the regulator's own plain-language version
   of sections 3–4.
4. The two walkthroughs linked at the top of this note, for the
   click-to-settlement chain with current venue counts.

## Open questions for ATS (not decisions)

- Does the January ranker need a liquidity filter (spread /
  volume) as a feature, or is the 10bps cost assumption enough?
  Register it as an amendment if tested — do not add it silently.
- Should the daily run log the quoted spread (quote_feed: iex) at
  decision time, so a future gate can tell a cost failure from a
  signal failure? That is a data question, not a signal change.
  (Terminology, Nov 29: NBBO is reserved for a confirmed
  consolidated quote — ATS's IEX quote is logged as
  quoted_spread_bps, not as an NBBO spread.)
- Nothing in this note changes any registered design, the January
  runbook, or the paper-only / no-leverage rules.
