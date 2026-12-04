# Candidate features for the January ML-ranker run: fundamentals

Status: CANDIDATE NOTE ONLY. Not a signal, not registered, changes
nothing in any live design. Filed Nov 28, 2026 — exported from the main
chat, where the user shared a fundamentals reel and asked for my
thoughts.

## Source

- Reel: @thebigdaddymax (Max Anthony, verified, 625K followers,
  options/futures trader), posted Sep 22, 2026 —
  https://www.instagram.com/reel/DdluoKRlC1-/ — caption "Do
  Fundamentals actually matter in 2026?"
- The explainer is credited in the comments to @lukedavis.ig.

## What the reel says

Price alone tells you nothing. Use P/E, forward P/E, and PEG
(under 1 = growth at a discount, 1–2 = fair value, above 2 = premium).
Example: NVIDIA $209, P/E ~31, forward ~23, PEG 0.5 vs AMD $507, P/E
165, forward 60, PEG 1.2. Max adds cash on hand as another screen and
tells a Coinbase anecdote (cash on hand > stock worth, long swing
+$40 in ~3 weeks).

## Assessment (for the record)

- The core is sound textbook: valuation ratios beat price alone as a
  screen.
- The example has aged badly: NVDA at $209 in September is ~$150 by
  late November, down ~30% despite the 0.5 PEG. Valuation is not
  timing — a cheap stock can keep falling, and a PEG cannot tell you
  when.
- PEG misleads on cyclical names: memory at peak earnings looks cheap
  exactly when to be careful (earnings are about to fall, so the
  "cheap" P/E is an artifact). It also says nothing about debt or cash
  flow.
- The Coinbase anecdote is one unverified trade, not evidence — though
  the underlying balance-sheet point (net cash vs market cap) is a
  real screen.
- FCF yield (raised by a commenter) is arguably the better single
  number for a quant feature set: it is a cash number, not an earnings
  number, so it is harder to flatter and it prices the business
  directly against its market cap.

## Candidate features — January ranker run ONLY

- Trailing P/E, forward P/E, PEG, FCF yield, plus net cash / market cap.
- Test them like everything else: train on earlier data, evaluate on
  later data, compare vs a simple baseline after trading costs, on the
  fresh window — and only adopt if they pass the same gates (the
  user's standing statistical rule).
- To test them, the ranker design doc (`exp-ml-ranker-v1-design.md`)
  needs a REGISTERED AMENDMENT before the January run — this note is
  NOT that amendment. The registered ranker features today are Haiku
  score level, textual deltas, realized vol, reversion/RSI.
- Do NOT add them to any live design now. The live loop is the trend
  engine (`live-trend`), not the ranker, and nothing about it changes
  on the strength of this note.

## Related

- `exp-ml-ranker-v1-design.md` — the registered ranker (fifth design
  in the January runbook, Steps 5–6; no training run yet).
- `hypothesis-situational-awareness-rotation-v1.md` — the other
  hypothesis note on the same shelf (sector rotation, not features).
