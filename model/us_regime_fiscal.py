#!/usr/bin/env python3
"""
us_regime_fiscal.py -- United States: the rate regime and the budget, separated.

The US repression case carries a large fiscal adjustment (primary balance to zero by 2030), so how much of its result is the rate regime
and how much is the budget?  This script runs today's Treasury stock through each combination of

  rate regime : market forwards | repression (front end capped at 1.9-2.2%, 10Y/30Y at the bear's levels, bills 80% of issuance)
                | coordinated consolidation (the Fed eases to the 1990s terminal curve as the budget closes) | monetary dominance (the
                Volcker template: restrictive to 2030, then the same terminal curve)
  budget      : primary deficit held at today's level | primary balance zero by 2030 and held | (monetary dominance only: 1.5 pt wider
                by 2030, a 1% surplus by 2036)

with the nominal-growth path that belongs to each regime (run_scenarios: base, repression, coordinated, monetary), plus two DECOMPOSITION
cells that swap the inflation paths (the repression curve with the coordinated case's 2% inflation; the coordinated curve with the
repression case's 4%) to separate the negative real rate from the shape of the curve, and reports for each
cell the interest bill and debt ratio in 2030 and 2036, the peak, the average cost of the stock, cumulative interest over 2027-36, the
average real return on the stock (average cost less inflation) and the Reinhart-Sbrancia 'liquidation effect': the transfer from
bondholders in the years the average cost of the stock is below inflation (negative real rate x previous year's debt ratio), summed
over 2027-36 in per cent of GDP.  Inflation is the case's GDP-deflator path from run_scenarios.growth_split.

Outputs: outputs/2026/US_REGIME_FISCAL.csv (one row per cell), outputs/2026/US_REGIME_FISCAL_paths.csv (every year of every cell)
         and outputs/figures/us_regime_fiscal.png
"""
from __future__ import annotations
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import polars as pl
import debt_model as dm
import run_scenarios as rs

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "data"
OUT = ROOT / "outputs" / "2026"
FIG = ROOT / "outputs" / "figures"

REGIME_COL = {"market": "#2a78d6", "repression": "#8e5bd0", "coordinated": "#0e9aa7", "monetary": "#c48a1a"}
COMBOS = [   # id, regime key, regime label, budget label, growth path, deficit path, issuance mix, curve role, drawn in the chart
    ("market_held", "market", "Market forwards", "held", "base", "holds", "current", "base", True),
    ("market_zero", "market", "Market forwards", "zero", "base", "zero", "current", "base", True),
    ("repression_held", "repression", "Repression (front end capped, 80% bills)", "held", "repression", "holds", "more_bills", "repression", True),
    ("repression_zero", "repression", "Repression (front end capped, 80% bills)", "zero", "repression", "zero", "more_bills", "repression", True),
    ("coordinated_zero", "coordinated", "Coordinated consolidation (Fed eases as the budget closes)", "zero", "coordinated", "zero", "current", "coordinated", True),
    ("monetary", "monetary", "Monetary dominance (Volcker template)", "monetary", "monetary", "monetary", "current", "monetary", True),
    # decomposition cells: swap the inflation path between the two regimes, budget zero by 2030 in both.  They isolate the negative real
    # rate from the shape of the curve: the capped curve with 2% inflation buys nothing beyond austerity, the easing curve with 4% does
    # what repression does.  Not drawn in the chart.
    ("repression_zero_2pct", "repression", "Repression curve and bills, inflation at 2% (decomposition)", "zero", "coordinated", "zero", "more_bills", "repression", False),
    ("coordinated_zero_4pct", "coordinated", "Coordinated curve, inflation at 4% (decomposition)", "zero", "repression", "zero", "current", "coordinated", False),
]


def main() -> None:
    inp = dm.load_inputs(DATA / "inputs" / "2026" / "US_debt_inputs.csv")
    st = rs.settings_for(inp, 2026)
    scen = dm.resolve_scenarios(inp, st["growth"], st["deficit"], st["mix"], st["rates"])
    roles = rs.curve_roles(inp)
    split = rs.growth_split(inp, 2026, scen.growth)
    pd0 = inp.primary_deficit_current
    budget_label = {"held": f"primary deficit held at {pd0:.1f}% of GDP", "zero": "primary balance zero by 2030, held",
                    "monetary": "deficit 1.5 pt wider by 2030, 1% surplus by 2036"}
    rows, paths = [], []
    for cid, rkey, rlab, bkey, gname, dname, mname, role, _ in COMBOS:
        mat = scen.rates[roles[role]]
        g, d, m = scen.growth[gname], scen.deficit[dname], scen.issuance[mname]
        sov = dm.project(inp, mat, g, d, m)
        infl = {y: split[gname][y][1] for y in inp.years}
        real = {}
        liq, prev_debt = 0.0, sov[0]["debt_pct_gdp"]
        for r in sov[1:]:
            y = r["year"]
            real[y] = r["avg_cost_pct"] - infl[y]
            liq += max(0.0, -real[y]) / 100 * prev_debt
            prev_debt = r["debt_pct_gdp"]
            paths.append(dict(id=cid, regime=rkey, budget=bkey, year=y, interest_pct_gdp=r["interest_pct_gdp"], debt_pct_gdp=r["debt_pct_gdp"],
                              avg_cost_pct=r["avg_cost_pct"], inflation_pct=infl[y], real_return_on_stock_pp=real[y],
                              ngdp_growth_pct=g[y], primary_deficit_pct_gdp=d[y]))
        by = {r["year"]: r for r in sov}
        pk = max(sov, key=lambda r: r["interest_pct_gdp"])
        rows.append(dict(id=cid, regime=rkey, regime_label=rlab, budget=bkey, budget_label=budget_label[bkey], curve=roles[role],
                         growth_path=gname, deficit_path=dname, issuance=mname, bills_share_of_issuance=m[("Bills", inp.years[0])],
                         ngdp_growth_2027=g[inp.years[0]], ngdp_growth_2036=g[inp.years[-1]], inflation_2027=infl[inp.years[0]], inflation_2036=infl[inp.years[-1]],
                         primary_deficit_2030=d[2030], primary_deficit_2036=d[inp.years[-1]],
                         rate_1Y_2028=mat[("1Y", 2028)], rate_10Y_2028=mat[("10Y", 2028)], rate_1Y_2036=mat[("1Y", 2036)], rate_10Y_2036=mat[("10Y", 2036)],
                         interest_2026=by[2026]["interest_pct_gdp"], interest_2030=by[2030]["interest_pct_gdp"], interest_2036=by[2036]["interest_pct_gdp"],
                         peak_interest=pk["interest_pct_gdp"], peak_year=pk["year"],
                         debt_2026=by[2026]["debt_pct_gdp"], debt_2030=by[2030]["debt_pct_gdp"], debt_2036=by[2036]["debt_pct_gdp"],
                         avg_cost_2026=by[2026]["avg_cost_pct"], avg_cost_2036=by[2036]["avg_cost_pct"],
                         cum_interest_2027_36_pct_gdp=sum(r["interest_pct_gdp"] for r in sov[1:]),
                         avg_real_return_on_stock_pp=sum(real.values()) / len(real), liquidation_2027_36_pct_gdp=liq))
    summ, long = pl.DataFrame(rows), pl.DataFrame(paths)
    summ.write_csv(OUT / "US_REGIME_FISCAL.csv"); long.write_csv(OUT / "US_REGIME_FISCAL_paths.csv")

    # ---- figure: interest / GDP and debt / GDP paths, one colour per regime, dashed where the deficit is held --------------------
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#e8e7e3", "axes.labelcolor": "#52514e", "xtick.color": "#52514e",
                         "ytick.color": "#52514e", "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": "#e8e7e3",
                         "grid.linewidth": 0.6, "axes.axisbelow": True, "legend.frameon": False, "figure.dpi": 110, "savefig.dpi": 200, "savefig.bbox": "tight"})
    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0))
    yrs = [2026] + inp.years
    for (ax, col, ttl) in ((axes[0], "interest_pct_gdp", "Interest expense, % of GDP"), (axes[1], "debt_pct_gdp", "Debt held by the public, % of GDP")):
        for cid, rkey, rlab, bkey, *_, drawn in COMBOS:
            if not drawn:
                continue
            sub = long.filter(pl.col("id") == cid).sort("year")
            y0 = summ.filter(pl.col("id") == cid)[f"{'interest' if col == 'interest_pct_gdp' else 'debt'}_2026"][0]
            ys = [y0] + sub[col].to_list()
            ls = "--" if bkey == "held" else (":" if bkey == "monetary" else "-")
            lab = f"{rlab.split(' (')[0]}, {'deficit held' if bkey == 'held' else ('wider, then surplus' if bkey == 'monetary' else 'zero by 2030')}"
            ax.plot(yrs, ys, color=REGIME_COL[rkey], ls=ls, lw=2.4 if bkey != "held" else 1.8, label=lab)
            ax.text(2036.15, ys[-1], f"{ys[-1]:.1f}" if col == "interest_pct_gdp" else f"{ys[-1]:.0f}", fontsize=8, va="center", color="#0b0b0b")
        ax.set_xlim(2026, 2037.2); ax.set_xticks([2026, 2028, 2030, 2032, 2034, 2036]); ax.grid(axis="x", visible=False)
        ax.set_title(ttl, loc="left", fontsize=10, color="#0b0b0b")
    axes[0].legend(fontsize=8, loc="upper center", bbox_to_anchor=(1.05, -0.1), ncol=3)
    fig.suptitle("United States: the rate regime and the budget separated, 2026–2036 (dashed = primary deficit held; solid = primary balance zero by 2030)",
                 x=0.01, ha="left", fontsize=10.5, color="#0b0b0b")
    fig.savefig(FIG / "us_regime_fiscal.png", facecolor="white"); plt.close(fig)

    with pl.Config(float_precision=2, tbl_hide_dataframe_shape=True, tbl_hide_column_data_types=True, tbl_cols=20, tbl_width_chars=200):
        print(summ.select("id", "interest_2030", "interest_2036", "peak_interest", "peak_year", "debt_2036", "avg_cost_2036", "cum_interest_2027_36_pct_gdp",
                          "avg_real_return_on_stock_pp", "liquidation_2027_36_pct_gdp", "ngdp_growth_2027", "ngdp_growth_2036", "inflation_2036"))
    print("wrote", OUT / "US_REGIME_FISCAL.csv", "and", FIG / "us_regime_fiscal.png")


if __name__ == "__main__":
    main()
