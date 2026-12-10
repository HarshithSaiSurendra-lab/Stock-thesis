"""Read-only synthetic portfolio-risk report. Stdlib only; no broker/data calls."""
import json, math
from pathlib import Path

CAPITAL = 100_000.0
POSITIONS = [
    {"id": "T1", "sector": "Technology", "weight": 0.20, "volatility": 0.30},
    {"id": "T2", "sector": "Technology", "weight": 0.20, "volatility": 0.25},
    {"id": "T3", "sector": "Technology", "weight": 0.20, "volatility": 0.20},
    {"id": "H1", "sector": "Health Care", "weight": 0.20, "volatility": 0.15},
    {"id": "F1", "sector": "Financials", "weight": 0.20, "volatility": 0.15},
]
PORTFOLIOS = {
    "high_correlation": {"pairwise_correlation": 0.80},
    "low_correlation": {"pairwise_correlation": 0.10},
}
# Hypothetical assumed shocks only. No probability is attached to either.
SHOCKS = {
    "broad_market_minus_10pct_all_positions": {p["id"]: -0.10 for p in POSITIONS},
    "technology_minus_20pct_others_flat": {
        p["id"]: (-0.20 if p["sector"] == "Technology" else 0.0) for p in POSITIONS
    },
}

def analyze(rho):
    a = [p["weight"] * p["volatility"] for p in POSITIONS]  # w_i * sigma_i
    # Equicorrelation variance: (1-rho)*sum(a_i^2) + rho*(sum a_i)^2
    variance = (1 - rho) * sum(x * x for x in a) + rho * sum(a) ** 2
    vol = math.sqrt(variance)
    rows = []
    for p, ai in zip(POSITIONS, a):
        # Component variance contribution: a_i * ((1-rho)*a_i + rho*sum(a))
        comp_var = ai * ((1 - rho) * ai + rho * sum(a))
        rows.append({
            **p,
            "dollars": CAPITAL * p["weight"],
            "component_volatility": comp_var / vol,
            "risk_share": comp_var / variance,
            "component_dollar_volatility": CAPITAL * comp_var / vol,
        })
    sectors = {}
    for p in POSITIONS:
        sectors[p["sector"]] = sectors.get(p["sector"], 0.0) + p["weight"]
    shocks = {}
    for name, returns in SHOCKS.items():
        pnl = sum(CAPITAL * p["weight"] * returns[p["id"]] for p in POSITIONS)
        shocks[name] = {"assumed_returns": returns, "pnl_dollars": pnl, "loss_dollars": -pnl}
    return {
        "pairwise_correlation": rho,
        "capital": CAPITAL,
        "estimated_portfolio_volatility": vol,
        "estimated_dollar_volatility": CAPITAL * vol,
        "sector_weights": sectors,
        "sector_hhi": sum(v * v for v in sectors.values()),
        "effective_sectors": 1.0 / sum(v * v for v in sectors.values()),
        "positions": rows,
        "largest_risk_contributor": max(rows, key=lambda r: r["risk_share"])["id"],
        "hypothetical_shocks": shocks,
    }

out = {
    "inputs": {"capital": CAPITAL, "positions": POSITIONS,
               "note": "Synthetic volatilities/correlations; no real prices or returns."},
    "portfolios": {k: analyze(v["pairwise_correlation"]) for k, v in PORTFOLIOS.items()},
    "scope": {"broker_call": False, "sizing_rule": False, "veto": False,
              "shocks_are_assumptions_not_estimates": True},
}
hi, lo = out["portfolios"]["high_correlation"], out["portfolios"]["low_correlation"]
# Hand checks: a=[.06,.05,.04,.03,.03], sum=.21, sum squares=.0095
assert abs(hi["estimated_portfolio_volatility"] - math.sqrt(0.03718)) < 1e-12
assert abs(lo["estimated_portfolio_volatility"] - math.sqrt(0.01296)) < 1e-12
assert abs(hi["positions"][0]["risk_share"] - 0.0108 / 0.03718) < 1e-12
assert abs(lo["positions"][0]["risk_share"] - 0.0045 / 0.01296) < 1e-12
for pf in (hi, lo):
    assert abs(sum(r["risk_share"] for r in pf["positions"]) - 1.0) < 1e-12
    assert abs(sum(r["component_volatility"] for r in pf["positions"])
               - pf["estimated_portfolio_volatility"]) < 1e-12
    assert pf["hypothetical_shocks"]["broad_market_minus_10pct_all_positions"]["loss_dollars"] == 10_000.0
    assert pf["hypothetical_shocks"]["technology_minus_20pct_others_flat"]["loss_dollars"] == 12_000.0
    assert abs(pf["sector_hhi"] - 0.44) < 1e-12
out["assertions_passed"] = True
path = Path(__file__).with_name("portfolio-risk-report-synthetic-v1.json")
path.write_text(json.dumps(out, indent=2) + "\n")
for name, pf in out["portfolios"].items():
    top = max(pf["positions"], key=lambda r: r["risk_share"])
    print(name, f"vol={pf['estimated_portfolio_volatility']:.4%}",
          f"dollar_vol=${pf['estimated_dollar_volatility']:,.2f}",
          f"largest={top['id']} share={top['risk_share']:.2%}")
print("assertions_passed: true")
