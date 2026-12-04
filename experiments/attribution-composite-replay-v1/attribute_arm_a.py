#!/usr/bin/env python3
"""Attribution of arm A (composite v2 replay) from the re-measured series.

Reads /tmp/arm_a_repro (daily returns, equity, weights, turnover, signal,
regime, prices). All figures are recomputed from the series; nothing is
asserted from the saved aggregates except as a cross-check.
"""
import numpy as np
import pandas as pd

D = "/tmp/arm_a_repro"

def load(name):
    return pd.read_csv(f"{D}/{name}", index_col=0, parse_dates=True)

ret0 = load("daily_returns_0bps.csv")["ret"]
ret10 = load("daily_returns_10bps.csv")["ret"]
ret20 = load("daily_returns_20bps.csv")["ret"]
turn = load("turnover_0bps.csv")["turnover"]
w = load("weights_0bps.csv")
sig = load("signal_a.csv")
reg = load("regime_eval.csv")["allowed"].astype(bool)
prices = load("prices_eval.csv")

n = len(ret0)
print(f"days: {n}")
# --- invested vs flat (held weights) ---
held_sum = w.fillna(0.0).sum(axis=1)
invested = held_sum > 1e-9
flat = ~invested
print(f"\ninvested days: {invested.sum()} | flat days: {flat.sum()} | "
      f"invested share: {invested.mean():.3f}")
print(f"regime allowed: {reg.sum()} | blocked: {(~reg).sum()}")
# Do flat days line up with regime-blocked days (allowing the 1-bar lag)?
# held_w[t] = target_w[t-1]; target is zero-signal on blocked days, so the
# portfolio is NOT flat the day after a blocked day. Check the alignment.
print(f"flat days that are regime-blocked: {(flat & ~reg).sum()} | "
      f"flat days that are regime-allowed: {(flat & reg).sum()}")
print(f"invested days that are regime-blocked: {(invested & ~reg).sum()} | "
      f"invested days that are regime-allowed: {(invested & reg).sum()}")

# --- zero-signal (alphabetical) entries ---
# target_w[t] comes from signal[t]; held_w[t] = target_w[t-1].
# A target day is all-zero when the signal row is all 0.0.
sig_zero = (sig.fillna(0.0) == 0.0).all(axis=1)
print(f"\nall-zero signal days: {sig_zero.sum()} of {n}")
print(f"  of which regime-blocked: {(sig_zero & ~reg).sum()} | regime-allowed: {(sig_zero & reg).sum()}")
# Which names get picked on all-zero days (first 5 alphabetical)?
first_zero_day = sig_zero.idxmax()
row = sig.loc[first_zero_day].fillna(0.0)
print(f"  example all-zero day {first_zero_day.date()}: top5 = "
      f"{list(row.nlargest(5).index)} (all signal 0.0)")
# Held weights on the day AFTER an all-zero signal day = alphabetical names.
# Identify held positions whose target day was all-zero.
target_zero = sig_zero.shift(1).fillna(False)  # held_w[t] reflects signal[t-1]
alpha_held = invested & target_zero
print(f"days held in alphabetical (zero-signal) names: {alpha_held.sum()}")
# Names held on those days
alpha_names = set()
for d in w.index[alpha_held]:
    alpha_names |= set(w.columns[w.loc[d].fillna(0.0) > 0])
print(f"  alphabetical names ever held: {sorted(alpha_names)}")
# Return earned on alphabetical-held days (0bps gross)
print(f"  gross 0bps return on alphabetical-held days: {ret0[alpha_held].sum():+.4f} "
      f"(sum of daily) | log: {np.log1p(ret0[alpha_held]).sum():+.4f}")
print(f"  gross 0bps return on all invested days: {ret0[invested].sum():+.4f} "
      f"| log: {np.log1p(ret0[invested]).sum():+.4f}")

# --- turnover ---
print(f"\ntotal turnover (sum of daily L1 weight change): {turn.sum():.4f}")
print(f"avg daily turnover: {turn.mean():.4f} (saved 0.8458)")
print(f"entries (new positions): 559 (saved)")
# Average holding period: position-days / entries
pos_days = (w.fillna(0.0) > 0).sum().sum()
print(f"position-days: {pos_days} | avg holding period: {pos_days/559:.2f} days")
print(f"days with any turnover: {(turn > 1e-9).sum()} of {n}")
# Turnover by regime context: days after blocked vs allowed
print(f"avg turnover on days after a blocked day: {turn[target_zero].mean():.4f} | "
      f"on other invested days: {turn[invested & ~target_zero].mean():.4f}")

# --- costs ---
for cost, ret in ((10.0, ret10), (20.0, ret20)):
    paid = (turn * (cost / 1e4)).sum()
    print(f"\ncost {cost:.0f}bps: total cost paid (sum of daily cost) = {paid:.4f} "
          f"({paid*100:.2f}% of initial equity)")
    print(f"  total return 0bps: {(1+ret0).prod()-1:+.4f} | {cost:.0f}bps: "
          f"{(1+ret).prod()-1:+.4f} | drag: {((1+ret).prod()-(1+ret0).prod()):+.4f}")
    print(f"  drag / cost paid: {(((1+ret).prod()-(1+ret0).prod()))/paid:.3f} "
          f"(>1 because costs also reduce the equity that later returns compound on)")

# --- log-space decomposition: selection vs timing vs market ---
# EW universe daily return (equal-weight, all 133, no cost)
ew_ret = prices.pct_change(fill_method=None).mean(axis=1)
ew_ret = ew_ret.reindex(ret0.index).fillna(0.0)
spy = prices  # SPY not in prices_eval (133 only); use saved baseline instead
logA = np.log1p(ret0)
logEW = np.log1p(ew_ret)
print(f"\n--- log-space decomposition (exact, additive) ---")
print(f"log(A 0bps total) = {logA.sum():+.4f}  (total {(1+ret0).prod()-1:+.4f})")
print(f"log(EW all 262 days) = {logEW.sum():+.4f}  (total {(1+ew_ret).prod()-1:+.4f}; saved +26.25%)")
sel = (logA[invested] - logEW[invested]).sum()
timing = logEW[invested].sum() - logEW.sum()  # = -(EW log return on flat days)
print(f"selection (A minus EW, invested days only) = {sel:+.4f}")
print(f"timing (EW on invested days minus EW on all days) = {timing:+.4f}")
print(f"check: logEW + selection + timing = {logEW.sum()+sel+timing:+.4f} (should equal logA {logA.sum():+.4f})")
print(f"EW log return on flat days (what the gate avoided) = {logEW[flat].sum():+.4f}")
print(f"EW log return on invested days = {logEW[invested].sum():+.4f}")
print(f"A log return on invested days = {logA[invested].sum():+.4f}")
# Simple (compounded) versions for intuition
print(f"\n--- compounded equivalents ---")
print(f"EW total on invested days only: {(1+ew_ret[invested]).prod()-1:+.4f}")
print(f"EW total on flat days only: {(1+ew_ret[flat]).prod()-1:+.4f}")
print(f"A total (0bps, invested days only — flat days return 0): {(1+ret0).prod()-1:+.4f}")
print(f"SPY buy-and-hold (saved): +24.28%")

# --- per-name contribution (0bps): which names drove the return ---
fwd = prices.pct_change(fill_method=None).shift(-1)  # return realized next bar
# held_w[t] * fwd_ret[t] = each name's daily gross contribution
contrib = (w.fillna(0.0) * fwd).sum(axis=0).sort_values()
print(f"\n--- per-name gross contribution (0bps, sum of daily, 133 names) ---")
print("top 10 contributors:")
for s, v in contrib.tail(10).items():
    print(f"  {s:6s} {v:+.4f}")
print("bottom 10 contributors:")
for s, v in contrib.head(10).items():
    print(f"  {s:6s} {v:+.4f}")
print(f"names with any position: {(w.fillna(0.0).abs().sum() > 0).sum()} of 133")
print(f"names with positive total contribution: {(contrib > 0).sum()} | negative: {(contrib < 0).sum()}")
# Concentration: share of gross return from top 5 names
tot = contrib.sum()
print(f"total gross (sum of daily contributions): {tot:+.4f}")
print(f"top 5 names' share of gross: {contrib.tail(5).sum()/tot:.2%}")
print(f"top 10 names' share: {contrib.tail(10).sum()/tot:.2%}")
# Zero-signal (alphabetical) names' contribution
alpha_contrib = contrib[list(alpha_names)].sum()
print(f"alphabetical (zero-signal) names' total contribution: {alpha_contrib:+.4f} "
      f"({alpha_contrib/tot:.2%} of gross)")

# --- time concentration: by quarter ---
q = pd.Series(ret0.values, index=ret0.index).groupby(pd.Grouper(freq="QE")).apply(lambda s: (1+s).prod()-1)
print("\n--- A 0bps return by quarter (compounded) ---")
for d, v in q.items():
    print(f"  {d.date()} {v:+.2%}")
qew = pd.Series(ew_ret.values, index=ew_ret.index).groupby(pd.Grouper(freq="QE")).apply(lambda s: (1+s).prod()-1)
print("--- EW by quarter ---")
for d, v in qew.items():
    print(f"  {d.date()} {v:+.2%}")
# Best/worst days
print(f"\nbest A day: {ret0.idxmax().date()} {ret0.max():+.2%} | worst A day: {ret0.idxmin().date()} {ret0.min():+.2%}")
print(f"days with positive A return: {(ret0 > 0).sum()} of {n} (hit rate {(ret0>0).mean():.4f}; saved 0.5267)")
print(f"days with positive EW return: {(ew_ret > 0).sum()} of {n} ({(ew_ret>0).mean():.4f})")
# Drawdown
eq = (1+ret0).cumprod()
dd = (eq/eq.cummax()-1).min()
print(f"max drawdown 0bps: {dd:.4f} (saved -0.1179)")
