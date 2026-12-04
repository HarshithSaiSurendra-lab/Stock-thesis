#!/usr/bin/env python3
"""Follow-up checks on the arm-A attribution.

1. Confirm WHICH day is flat, and inspect held weights on a blocked day.
2. Split the selection effect between alphabetical-held days and real-pick days
   (EW-matched, log space).
3. Cost-per-round-trip in portfolio terms.
4. How the alphabetical artifact interacts with the regime gate.
"""
import numpy as np
import pandas as pd

D = "/tmp/arm_a_repro"

def load(name):
    return pd.read_csv(f"{D}/{name}", index_col=0, parse_dates=True)

ret0 = load("daily_returns_0bps.csv")["ret"]
turn = load("turnover_0bps.csv")["turnover"]
w = load("weights_0bps.csv")
sig = load("signal_a.csv")
reg = load("regime_eval.csv")["allowed"].astype(bool)
prices = load("prices_eval.csv")
ew_ret = prices.pct_change(fill_method=None).mean(axis=1).reindex(ret0.index).fillna(0.0)

held_sum = w.fillna(0.0).sum(axis=1)
flat_days = held_sum[held_sum <= 1e-9]
print("flat days (held weights sum to 0):")
for d in flat_days.index:
    print(f"  {d.date()} regime_allowed={bool(reg.loc[d])}")

# Inspect held weights on a blocked day and on the day after a blocked day.
blocked = reg[~reg].index
print(f"\nblocked days: {len(blocked)}; first three: {[str(d.date()) for d in blocked[:3]]}")
d0 = blocked[0]
print(f"\nheld weights on first blocked day {d0.date()} (regime blocked):")
print(" ", {s: round(float(v), 2) for s, v in w.loc[d0].fillna(0.0).items() if v > 0})
print(f"  signal on {d0.date()} (all zero?): {(sig.loc[d0].fillna(0.0) == 0.0).all()}")
print(f"  signal on the day BEFORE {d0.date()}:")
prev = sig.index[sig.index.get_loc(d0) - 1]
print(f"  {prev.date()} regime_allowed={bool(reg.loc[prev])}, top5 = "
      f"{list(sig.loc[prev].nlargest(5).index)}")
print(f"  held weights on {(d0 + pd.Timedelta(days=1)).date()} (day after blocked):")
nxt = w.index[w.index.get_loc(d0) + 1]
print(" ", {s: round(float(v), 2) for s, v in w.loc[nxt].fillna(0.0).items() if v > 0})

# Split selection: alphabetical-held days vs real-pick days (EW-matched, log).
sig_zero = (sig.fillna(0.0) == 0.0).all(axis=1)
target_zero = sig_zero.shift(1).fillna(False).infer_objects(copy=False).astype(bool)
alpha_days = target_zero & (held_sum > 1e-9)
real_days = (held_sum > 1e-9) & ~target_zero
logA = np.log1p(ret0)
logEW = np.log1p(ew_ret)
print(f"\nalpha-held days: {alpha_days.sum()} | real-pick days: {real_days.sum()}")
print(f"A log on alpha days: {logA[alpha_days].sum():+.4f} | EW log on alpha days: {logEW[alpha_days].sum():+.4f} "
      f"| selection on alpha days: {logA[alpha_days].sum()-logEW[alpha_days].sum():+.4f}")
print(f"A log on real days: {logA[real_days].sum():+.4f} | EW log on real days: {logEW[real_days].sum():+.4f} "
      f"| selection on real days: {logA[real_days].sum()-logEW[real_days].sum():+.4f}")
print(f"EW log on alpha days (compounded): {(1+ew_ret[alpha_days]).prod()-1:+.4f}")
print(f"A log on alpha days (compounded): {(1+ret0[alpha_days]).prod()-1:+.4f}")
# What fraction of the 73 alpha days follow a blocked day vs are inside a blocked stretch?
print(f"\nalpha days whose signal day was blocked: {(alpha_days & ~reg.shift(1).fillna(False).astype(bool)).sum()} "
      f"(should be all 73 — the signal day is the blocked day)")
# Consecutive blocked stretches: how long does the alphabetical position persist?
blocked_idx = np.where(~reg.values)[0]
stretches, cur = [], 1
for i in range(1, len(blocked_idx)):
    if blocked_idx[i] == blocked_idx[i-1] + 1:
        cur += 1
    else:
        stretches.append(cur); cur = 1
stretches.append(cur)
print(f"blocked stretches: {len(stretches)} | lengths: {sorted(stretches, reverse=True)[:10]} | "
      f"max {max(stretches)} | mean {np.mean(stretches):.1f}")

# Cost per round trip in portfolio terms.
print(f"\ntotal turnover {turn.sum():.2f}; entries 559; exits = entries (each entry eventually exits)")
print(f"cost paid @10bps = {turn.sum()*0.001:.4f} (22.16% of initial equity)")
print(f"  per round trip (one 20% position in+out): 2 x 0.20 x 10bps = 4bps of portfolio value")
print(f"  per unit of traded notional: 10bps in + 10bps out = 20bps per round trip (the per-leg convention)")
print(f"  number of round trips ~= 559 entries; avg cost per entry @10bps = "
      f"{turn.sum()*0.001/559*1e4:.1f}bps of portfolio value")
# Turnover decomposition: how much turnover is the alphabetical churn?
print(f"\nturnover on alpha days: {turn[alpha_days].sum():.2f} ({turn[alpha_days].sum()/turn.sum():.1%} of total)")
print(f"turnover on real days: {turn[real_days].sum():.2f}")
print(f"turnover on the 1 flat day: {turn[held_sum <= 1e-9].sum():.2f}")
# The alphabetical position is entered the day after a blocked day and exited
# the day after the next allowed day's signal arrives — that's 2 weight changes
# per blocked stretch (in + out) plus the intra-stretch holds (no change).
