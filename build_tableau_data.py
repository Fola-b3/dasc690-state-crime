"""
DASC 690 - build the Tableau-ready data files (50 states + DC, 1960-2025).

"""
from pathlib import Path
import numpy as np, pandas as pd
from build_crime_panel import STATES, read_table

D, OUT = Path("data"), Path("output/tableau"); OUT.mkdir(parents=True, exist_ok=True)
NAME = {v: k for k, v in STATES.items()}
REGION = {}
for r, codes in {"Northeast": "CT ME MA NH RI VT NJ NY PA", "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
                 "South": "DE DC FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX", "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items():
    REGION.update({c: r for c in codes.split()})
clean = lambda s: s.astype(str).str.strip().str.replace(r"\d+$", "", regex=True)

# ---- 1. crime: CORGIS before 1979, CDE from 1979 --------------------------------------------------------
cg = read_table(D / "state_crime.csv")
cg = pd.DataFrame({"state": clean(cg["State"]).map(STATES), "year": pd.to_numeric(cg["Year"]), "population": cg["Data.Population"],
                   "violent_count": cg["Data.Totals.Violent.All"], "murder_count": cg["Data.Totals.Violent.Murder"],
                   "rape_legacy_count": cg["Data.Totals.Violent.Rape"], "rape_revised_count": np.nan,
                   "robbery_count": cg["Data.Totals.Violent.Robbery"], "assault_count": cg["Data.Totals.Violent.Assault"],
                   "property_count": cg["Data.Totals.Property.All"], "source": "CORGIS"})
cg = cg[cg.state.notna() & (cg.year < 1979)]
cd = read_table(D / "cde_state_estimated_crimes.csv")
cd = pd.DataFrame({"state": clean(cd["state_name"]).map(STATES), "year": cd["year"], "population": cd["population"],
                   "violent_count": cd["violent_crime"], "murder_count": cd["homicide"], "rape_legacy_count": cd["rape_legacy"],
                   "rape_revised_count": cd["rape_revised"], "robbery_count": cd["robbery"], "assault_count": cd["aggravated_assault"],
                   "property_count": cd["property_crime"], "source": "FBI CDE"})
cd = cd[cd.state.notna()]
c = pd.concat([cg, cd], ignore_index=True).sort_values(["state", "year"])
assert not c.duplicated(["state", "year"]).any(), "duplicate state-years"
per = lambda n: n / c["population"] * 1e5
c["murder_rate"], c["robbery_rate"], c["aggravated_assault_rate"] = per(c.murder_count), per(c.robbery_count), per(c.assault_count)
c["property_rate"], c["violent_reported_rate"] = per(c.property_count), per(c.violent_count)
c["violent_ex_rape_rate"] = per(c.murder_count + c.robbery_count + c.assault_count)
c["rape_rate_legacy"] = per(c.rape_legacy_count).where(c.year <= 2016)
c["rape_rate_revised"] = per(c.rape_revised_count)
c["violent_legacy_rate"] = (c.violent_ex_rape_rate + c.rape_rate_legacy)
c["rape_definition_in_reported_total"] = np.where(c.year <= 2012, "Legacy", "Revised")
c["flag_nibrs_2021_on"] = (c.year >= 2021).astype(int); c["flag_covid_2020_21"] = c.year.isin([2020, 2021]).astype(int)
c["flag_limited_data_2025"] = ((c.year == 2025) & c.state.isin(["FL", "ND"])).astype(int)

# ---- 2. policy columns ----------------------------------------------------------------------------------
pol = pd.read_csv(D / "three_strikes_enactment.csv")
c = c.merge(pol[["state", "strike_year", "three_strikes_type"]], on="state", how="left")
c["is_dc"] = (c.state == "DC").astype(int)
c["treat_year"] = c.strike_year; c["treated_ever"] = c.treat_year.notna().astype(int)
c["post"] = (c.year >= c.treat_year).astype(int); c["event_time"] = c.year - c.treat_year; c["cohort"] = c.treat_year
c["group_label"] = np.where(c.is_dc == 1, "DC (not in design)", np.where(c.treated_ever == 1, "Three-strikes state", "Never adopted"))
c["state_name"] = c.state.map(NAME); c["region"] = c.state.map(REGION)
c["analysis_set"] = np.where(c.is_dc == 1, "DC", "50 states")
vp = D / "policy_sources/drug_war/vera_incarceration_trends_state.csv"
if vp.exists():
    v = pd.read_csv(vp, low_memory=False)[["year", "state_abbr", "total_prison_pop_rate"]].rename(columns={"state_abbr": "state", "total_prison_pop_rate": "prison_rate_vera"})
    c = c.merge(v, on=["state", "year"], how="left")
for col, f in (("unemployment_rate", "unemployment.csv"), ("income_per_capita", "income.csv")):
    p = D / "controls" / f
    if p.exists():
        x = read_table(p); x.columns = [str(k).strip().lower() for k in x.columns]; x = x[["state", "year", x.columns[2]]]; x.columns = ["state", "year", col]
        c = c.merge(x, on=["state", "year"], how="left")
lead = ["state", "state_name", "region", "analysis_set", "is_dc", "year", "population", "source", "group_label", "treated_ever", "treat_year", "cohort",
        "post", "event_time", "three_strikes_type", "murder_rate", "robbery_rate", "aggravated_assault_rate", "violent_ex_rape_rate", "rape_rate_legacy",
        "rape_rate_revised", "violent_legacy_rate", "violent_reported_rate", "rape_definition_in_reported_total", "property_rate", "prison_rate_vera",
        "unemployment_rate", "income_per_capita", "flag_nibrs_2021_on", "flag_covid_2020_21", "flag_limited_data_2025"]
panel = c[[k for k in lead if k in c.columns]].sort_values(["state", "year"])
panel.to_csv(OUT / "tableau_panel.csv", index=False)

# ---- 3. state lookup ------------------------------------------------------------------------------------
st = panel.drop_duplicates("state")[["state", "state_name", "region", "analysis_set", "is_dc", "group_label", "treated_ever", "treat_year", "three_strikes_type"]]
st.to_csv(OUT / "tableau_states.csv", index=False)

# ---- 4. national trend (50 states, population-weighted) + DC + group means --------------------------------
s50 = c[c.is_dc == 0]
def pw(d, num): g = d.groupby("year")[[num, "population"]].sum(); return g[num] / g["population"] * 1e5
nat = pd.DataFrame({"violent_reported_rate": pw(s50, "violent_count"), "murder_rate": pw(s50, "murder_count"),
                    "robbery_rate": pw(s50, "robbery_count"), "aggravated_assault_rate": pw(s50, "assault_count"),
                    "property_rate": pw(s50, "property_count")})
nat["violent_ex_rape_rate"] = nat.murder_rate + nat.robbery_rate + nat.aggravated_assault_rate
nat["rape_rate_legacy"] = pw(s50, "rape_legacy_count").where(nat.index <= 2016); nat["rape_rate_revised"] = pw(s50, "rape_revised_count").where(nat.index >= 2013)
dc = c[c.is_dc == 1].set_index("year")
nat["dc_violent_reported_rate"] = dc.violent_reported_rate; nat["dc_violent_ex_rape_rate"] = dc.violent_ex_rape_rate; nat["dc_murder_rate"] = dc.murder_rate
gm = s50[s50.year >= 1979].groupby(["year", "treated_ever"]).violent_ex_rape_rate.mean().unstack()
nat["treated_states_mean_ex_rape"], nat["comparison_states_mean_ex_rape"] = gm[1], gm[0]
nat = nat.reset_index()
lab = {1991: "1991 peak", 2013: "2013 FBI rape definition change", 2021: "2021 NIBRS transition", 1993: "Three-strikes enactments begin (1993-95)"}
nat["event_label"] = nat.year.map(lab).fillna("")
nat["in_enactment_window"] = nat.year.between(1993, 1995).astype(int)
nat.round(3).to_csv(OUT / "tableau_national_trend.csv", index=False)

# ---- 5. rankings ----------------------------------------------------------------------------------------
rows = []
for name, (a, b) in {"Long run (1965-2025)": (1965, 2025), "Recent decade (2015-2024)": (2015, 2024)}.items():
    g = c[c.year.between(a, b)].groupby("state").agg(mean_violent_reported_rate=("violent_reported_rate", "mean"),
                                                    mean_violent_ex_rape_rate=("violent_ex_rape_rate", "mean"), years=("year", "nunique")).reset_index()
    g["window"] = name; g["is_dc"] = (g.state == "DC").astype(int)
    r = g[g.is_dc == 0].mean_violent_reported_rate.rank(ascending=False, method="min"); g["rank_highest"] = r.reindex(g.index)
    g["rank_safest"] = g[g.is_dc == 0].mean_violent_reported_rate.rank(ascending=True, method="min").reindex(g.index)
    g["bucket"] = np.where(g.is_dc == 1, "DC (reference)", np.where(g.rank_highest <= 5, "Highest five", np.where(g.rank_safest <= 5, "Safest five", "Other")))
    rows.append(g)
rk = pd.concat(rows); rk["state_name"] = rk.state.map(NAME)
rk.round(2).to_csv(OUT / "tableau_rankings.csv", index=False)

# ---- 6. event-study coefficients --------------------------------------------------------------------------
parts = []
LAB = {"violent_ex_rape_rate": "Violent crime excl. rape", "murder_rate": "Murder", "robbery_rate": "Robbery", "aggravated_assault_rate": "Aggravated assault"}
p = Path("output/event_study/event_study_coefficients.csv")
if p.exists():
    e = pd.read_csv(p); e["outcome_label"] = e.outcome.map(LAB); parts.append(e)
p = Path("output/prison/prison_event_study_coefficients.csv")
if p.exists():
    e = pd.read_csv(p); e["outcome"] = "prison_rate_vera"; e["outcome_label"] = "Prison rate (Vera)"; parts.append(e)
if parts:
    ev = pd.concat(parts)[["outcome", "outcome_label", "spec", "k", "coef_norm", "se_norm", "ci_low", "ci_high"]]
    ev[["coef_norm", "se_norm", "ci_low", "ci_high"]] *= 100   # percent
    ev = ev.rename(columns={"coef_norm": "pct_diff", "se_norm": "se_pct"}); ev["ci_low"], ev["ci_high"] = ev.ci_low.round(2), ev.ci_high.round(2)
    ev["post_law"] = (ev.k >= 0).astype(int); ev.round(3).to_csv(OUT / "tableau_event_study.csv", index=False)
else:
    print("  (no event-study coefficients found; run event_study.py and prison_check.py, then rerun this script)")

# ---- 7. results table (pooled before/after estimates) --------------------------------------------------------
res = []
p = Path("output/event_study/event_study_summary.csv")
if p.exists():
    e = pd.read_csv(p); e["outcome_label"] = e.outcome.map(LAB); res.append(e)
p = Path("output/prison/prison_summary.csv")
if p.exists():
    e = pd.read_csv(p); e["outcome"] = "prison_rate_vera"; e["outcome_label"] = "Prison rate (Vera)"; res.append(e)
if res:
    r = pd.concat(res); r["pretrend_check"] = np.where(r.pretrend_p < 0.05, "Fails (p<0.05)", "Passes")
    keep = ["outcome_label", "spec", "pooled_pct", "pooled_se", "avg_k0_4_pct", "se_k0_4", "avg_k5_10_pct", "se_k5_10", "pretrend_p", "pretrend_check", "n_obs"]
    r[[k for k in keep if k in r.columns]].to_csv(OUT / "tableau_results_table.csv", index=False)

print(f"Panel: {len(panel):,} rows | {panel.state.nunique()} states+DC | years {panel.year.min()}-{panel.year.max()}")
print("Treated:", int(st.treated_ever.sum()), "| comparison:", int(((st.treated_ever == 0) & (st.is_dc == 0)).sum()), "| DC rows:", int(panel.is_dc.sum()))
print("Files written to", OUT.resolve(), ":", sorted(f.name for f in OUT.glob("*.csv")))
