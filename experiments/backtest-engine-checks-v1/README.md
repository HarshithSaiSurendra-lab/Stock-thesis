# Backtest engine checks (Astra relay, Dec 4, 2026) — REPRODUCTION ONLY

Two fixtures relayed from ChatGPT (Astra) by the user on Dec 4, 2026.
The user clarified the message is fully Astra's, not his instruction.
Both fixtures were reproduced by running the actual engine
(`backtest.run_backtest`); see `reproduce_astra_checks.py`.

- Fixture 1 (entry timing): REPRODUCED. Signal Mon close $100; Tue
  closes $120, then flat; zero fees. Engine returns 0.00%; a next-open
  buyer earns 20.00%. The engine credits [Tue close, Wed close]
  (fwd_ret[Tue] = 0%), not [Mon close, Tue close] (fwd_ret[Mon] = +20%,
  multiplied by held_w[Mon] = NaN, so it is lost). The lag means the
  weights decided at t earn the return from t+1 to t+2, skipping the
  t to t+1 move.
- Fixture 2 (capital limits): REPRODUCED. $100 fully invested in A;
  while A is locked (min_hold_days=5) the target switches to B.
  On the switch days the portfolio holds A=$100 AND B=$100 = $200
  (cash -$100, exposure 200%). `_enforce_min_hold` restores A's
  weight without reducing B's — no normalization / no capital
  constraint. The lock expires and exposure returns to 100% once
  `i - entry_day >= min_hold_days`.

Impact (preliminary, from the code — not yet quantified by re-running):
- Timing path (the 1-bar lag) is in the core engine: EVERY backtest
  via `run_backtest` uses it (v2, v3, H3, H7, adaptive ranker,
  filing-delta, Form 4, fundamentals challenger). How much each
  result would change under a corrected lag is unknown until the
  corrected engine is run.
- Min-hold path: only experiments with min_hold_days > 1 use it.
  The v2/v3 train REGISTERED execution (rebalance 5 / min-hold 5)
  uses it. Construction (a), the adaptive ranker, and the January
  fresh-validation base all use min_hold_days=1 (no-op) — verified
  on the A arm weights: max row-sum exactly 1.0, zero days over
  100%. Whether the min-hold restore actually fires in the
  rebalance-5/min-hold-5 runs is UNVERIFIED (the lock may expire
  exactly on the next rebalance day).

NO FIX HAS BEEN IMPLEMENTED. The regression tests + versioned
correction Astra asked for need the user's explicit authorization,
because a timing correction would change every backtest result and
the January base. The original results and frozen evaluation windows
are preserved as-is.
