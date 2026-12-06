"""
DASC 690 - build the policy analysis panel (50 states x year) for the three-strikes event study.



"""
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from build_crime_panel import STATES, read_table  # same folder
except ImportError:
    raise SystemExit("Put build_policy_panel.py in the same folder as build_crime_panel.py.")

DATA, OUT = Path("data"), Path("output")
CDE_FILE = DATA / "cde_state_estimated_crimes.csv"
POLICY_FILE = DATA / "three_strikes_enactment.csv"
VERA_FILE = DATA / "policy_sources" / "drug_war" / "vera_incarceration_trends_state.csv"
CONTROL_FILES = {"unemployment_rate": DATA / "controls" / "unemployment.csv",
                 "income_per_capita": DATA / "controls" / "income.csv"}

# Treatment timing choice. False = the year the law took effect per the NIJ review.
# True = use the first FULL year of exposure for the states listed below
# (Washington's law took effect in December 1993).
USE_FIRST_FULL_YEAR = False
FIRST_FULL_YEAR = {"WA": 1994}

# Census regions (used for region-by-year fixed effects in event_study.py)
REGION = {}
for _r, _codes in {"Northeast": "CT ME MA NH RI VT NJ NY PA", "Midwest": "IL IN MI OH WI IA KS MN MO NE ND SD",
                   "South": "DE FL GA MD NC SC VA WV AL KY MS TN AR LA OK TX", "West": "AZ CO ID MT NV NM UT WY AK CA HI OR WA"}.items():
    REGION.update({c: _r for c in _codes.split()})


def load_crime():
    raw = read_table(CDE_FILE)
    # State names in the FBI file carry spaces and footnote digits ("Florida3") and at least one
    # row has a wrong code (North Dakota 2022 is coded NC), so derive the code from the NAME.
    name = raw["state_name"].astype(str).str.strip().str.replace(r"\d+$", "", regex=True)
    df = raw.assign(state=name.map(STATES))
    df = df[df["state"].notna() & (df["state"] != "DC")].copy()  # drops national rows and DC
    if df.duplicated(["state", "year"]).any():
        raise SystemExit("Duplicate state-years in the FBI file; check the state_name column.")
    per = lambda num: num / df["population"] * 100_000
    df["murder_rate"] = per(df["homicide"])
    df["robbery_rate"] = per(df["robbery"])
    df["aggravated_assault_rate"] = per(df["aggravated_assault"])
    df["property_rate"] = per(df["property_crime"])
    df["violent_reported_rate"] = per(df["violent_crime"])
    df["violent_ex_rape_rate"] = per(df["homicide"] + df["robbery"] + df["aggravated_assault"])
    legacy = per(df["homicide"] + df["robbery"] + df["aggravated_assault"] + df["rape_legacy"])
    df["violent_legacy_rate"] = legacy.where(df["year"] <= 2016)
    keep = ["state", "year", "population", "murder_rate", "robbery_rate", "aggravated_assault_rate",
            "violent_ex_rape_rate", "violent_legacy_rate", "violent_reported_rate", "property_rate"]
    return df[keep].sort_values(["state", "year"]).reset_index(drop=True)


def add_policy(df):
    if not POLICY_FILE.exists():
        raise SystemExit(f"Missing {POLICY_FILE}")
    pol = pd.read_csv(POLICY_FILE)
    cols = [c for c in ("state", "strike_year", "three_strikes_type") if c in pol.columns]
    df = df.merge(pol[cols], on="state", how="left")
    df["treat_year"] = df["strike_year"]
    if USE_FIRST_FULL_YEAR:
        for st, yr in FIRST_FULL_YEAR.items():
            df.loc[df["state"] == st, "treat_year"] = yr
    df["treated_ever"] = df["treat_year"].notna().astype(int)
    df["post"] = (df["year"] >= df["treat_year"]).astype(int)  # 0 for never-treated (NaN compares False)
    df["event_time"] = df["year"] - df["treat_year"]            # NaN for never-treated states
    df["cohort"] = df["treat_year"]
    df["region"] = df["state"].map(REGION)
    return df


def add_vera(df):
    if not VERA_FILE.exists():
        print("  (no Vera file; skipping prison_rate_vera)")
        return df
    v = pd.read_csv(VERA_FILE, low_memory=False)[["year", "state_abbr", "total_prison_pop_rate"]]
    v = v.rename(columns={"state_abbr": "state", "total_prison_pop_rate": "prison_rate_vera"})
    return df.merge(v, on=["state", "year"], how="left")


def read_control(path, value):
    if not path.exists():
        print(f"  (no {path}; skipping {value})")
        return None
    d = read_table(path)
    d.columns = [str(c).strip().lower() for c in d.columns]
    if {"state", "year"} <= set(d.columns):  # tidy layout
        col = [c for c in d.columns if c not in ("state", "year")][0]
        d = d.rename(columns={col: value})[["state", "year", value]]
    else:                                     # wide layout: first column = state, others = years
        d = d.rename(columns={d.columns[0]: "state"}).melt(id_vars="state", var_name="year", value_name=value)
    d["state"] = d["state"].astype(str).str.strip().map(lambda s: STATES.get(s, s))  # names -> codes
    d["year"] = pd.to_numeric(d["year"], errors="coerce")
    d[value] = pd.to_numeric(d[value], errors="coerce")
    return d.dropna(subset=["year"]).astype({"year": int})[["state", "year", value]]


def main():
    OUT.mkdir(exist_ok=True)
    df = add_vera(add_policy(load_crime()))
    for name, path in CONTROL_FILES.items():
        c = read_control(path, name)
        if c is not None:
            df = df.merge(c, on=["state", "year"], how="left")
    df.to_csv(OUT / "policy_panel.csv", index=False)

    print(f"\nPolicy panel: {len(df):,} rows | {df['state'].nunique()} states | years {df['year'].min()}-{df['year'].max()}")
    t = df.drop_duplicates("state")
    print(f"Treated states: {int(t['treated_ever'].sum())}  | comparison states: {int((1 - t['treated_ever']).sum())}")
    print("Treated states by enactment year:", t["treat_year"].value_counts().sort_index().astype(int).to_dict())
    win = df[df["year"].between(1983, 2005)]
    miss = win.isna().sum()
    miss = miss[(miss > 0) & ~miss.index.isin(["strike_year", "treat_year", "event_time", "cohort", "three_strikes_type"])]
    print("Missing values in 1983-2005 (excluding policy timing columns):", miss.to_dict() or "none")
    print(f"Saved {OUT / 'policy_panel.csv'}")


if __name__ == "__main__":
    main()
