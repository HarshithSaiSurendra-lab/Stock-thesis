# Attribution re-measurement (scratch, Dec 4, 2026)

Scratch scripts + re-measured series behind
`experiments/attribution-composite-replay-v1.md`. These reproduce the saved
arm-A baseline exactly (A +10.18% / −11.72% / −29.28%, 559 trades,
turnover 0.8458) and extract the daily series the saved JSON does not
carry. They are a re-measurement of the saved baseline, not a variant —
identical design, settings, and window (2025-08-01..2026-08-17).

- `reproduce_arm_a.py` — re-runs arm A, verifies every saved aggregate.
- `attribute_arm_a.py`, `attribute_arm_a2.py` — the log-space decomposition
  (market / selection / timing) and the per-name + per-quarter concentration.
- `daily_returns_*.csv`, `equity_*.csv` — the re-measured daily series
  (0/10/20bps). `prices_eval.csv` — the price panel over the window.
- `weights_eval.csv` / `signal_eval.csv` / `regime_eval.csv` — the held
  weights, signal panel, and regime mask (if present in the copied set).

Do not treat these as a variant or a new design. The January window,
frozen holdout, and fresh-validation criteria are untouched.
