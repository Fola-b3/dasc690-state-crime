"""
DASC 690 - build a state-by-year CRIME DATA panel (1960-2025). Data only; no policy variables.


"""
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path("data")
OUT = Path("output")
CORGIS_FILE = DATA / "state_crime.csv"
CDE_FILE = DATA / "cde_state_estimated_crimes.csv"

SPLICE_YEAR = 1979  # first year taken from CDE; earlier years come from CORGIS
LAST_YEAR = 2025

# source column name -> standard name. VERIFY against df.columns on first run.
CORGIS_MAP = {
    "State": "state_name",
    "Year": "year",
    "Data.Population": "population",
    "Data.Totals.Violent.All": "violent_count",
    "Data.Totals.Violent.Murder": "murder_count",
    "Data.Totals.Violent.Robbery": "robbery_count",
}
CDE_MAP = {
    "state_abbr": "state",
    "year": "year",
    "population": "population",
    "violent_crime": "violent_count",
    "homicide": "murder_count",
    "robbery": "robbery_count",
}

STATES = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR", "California": "CA",
    "Colorado": "CO", "Connecticut": "CT", "Delaware": "DE", "District of Columbia": "DC",
    "Florida": "FL", "Georgia": "GA", "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS", "Kentucky": "KY", "Louisiana": "LA",
    "Maine": "ME", "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI",
    "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO", "Montana": "MT",
    "Nebraska": "NE", "Nevada": "NV", "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY", "North Carolina": "NC", "North Dakota": "ND",
    "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR", "Pennsylvania": "PA",
    "Rhode Island": "RI", "South Carolina": "SC", "South Dakota": "SD", "Tennessee": "TN",
    "Texas": "TX", "Utah": "UT", "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY",
}
VALID_ABBR = set(STATES.values())


def read_table(path):
    """Read a CSV, or an Excel workbook that was saved with a .csv name (zip files start with 'PK')."""
    with open(path, "rb") as f:
        is_excel = f.read(2) == b"PK"
    return pd.read_excel(path) if is_excel else pd.read_csv(path)


def _read_and_rename(path, col_map, label):
    if not path.exists():
        raise SystemExit(f"{label}: file not found at {path}. See SETUP in the script header.")
    df = read_table(path)
    missing = [c for c in col_map if c not in df.columns]
    if missing:
        raise SystemExit(
            f"{label}: missing columns {missing}.\n"
            f"Columns in file: {list(df.columns)}\n"
            f"Edit the column map at the top of this script."
        )
    return df[list(col_map)].rename(columns=col_map)


def add_rates(df):
    """Rates per 100,000 residents, computed the same way for every source."""
    for crime in ("violent", "murder", "robbery"):
        df[f"{crime}_rate"] = df[f"{crime}_count"] / df["population"] * 100_000
    return df


def load_corgis():
    df = _read_and_rename(CORGIS_FILE, CORGIS_MAP, "CORGIS")
    df["state"] = df["state_name"].map(STATES)
    df = df.dropna(subset=["state"]).drop(columns="state_name")  # drops the "United States" row
    df["source"] = "CORGIS"
    return add_rates(df)


def load_cde():
    df = _read_and_rename(CDE_FILE, CDE_MAP, "CDE")
    raw = read_table(CDE_FILE)  # same row order as df
    if "state_name" in raw.columns:
        # The FBI file has at least one mislabeled code (North Dakota 2022 is coded "NC").
        # The state NAME is reliable, so repair the code from it and say so.
        # Names in the FBI file carry leading spaces and footnote digits ("Florida3"), so clean them first.
        clean = raw["state_name"].astype(str).str.strip().str.replace(r"\d+$", "", regex=True)
        from_name = clean.map(STATES)
        bad = from_name.notna() & (from_name != df["state"])
        for i in df.index[bad]:
            print(f"FIXED state code: {df.at[i, 'year']} row says {df.at[i, 'state']} "
                  f"but state_name is {clean[i]} -> {from_name[i]}")
        df.loc[bad, "state"] = from_name[bad]
    if "caveats" in raw.columns:
        df["cde_caveat"] = raw["caveats"]  # FBI comparability notes, kept for your methods section
    df = df[df["state"].isin(VALID_ABBR)].copy()
    df["source"] = "CDE"
    return add_rates(df)


def validate_overlap(corgis, cde):
    """Compare the two sources on shared years. Look at this output before trusting the splice."""
    m = corgis.merge(cde, on=["state", "year"], suffixes=("_corgis", "_cde"))
    if m.empty:
        print("WARNING: CORGIS and CDE share no state-years, so the splice is unvalidated.")
        return m
    for col in ("violent_count", "murder_count", "population"):
        m[f"{col}_pct_diff"] = (m[f"{col}_cde"] - m[f"{col}_corgis"]) / m[f"{col}_corgis"] * 100
    print("\n=== Overlap validation (CDE vs CORGIS) ===")
    print(f"Shared state-years: {len(m):,}  ({m['year'].min()}-{m['year'].max()})")
    for col in ("violent_count", "murder_count", "population"):
        d = m[f"{col}_pct_diff"].abs()
        print(f"{col:15s} median |diff| = {d.median():.2f}%   rows >5% off = {(d > 5).mean():.1%}")
    OUT.mkdir(exist_ok=True)
    m.to_csv(OUT / "overlap_validation.csv", index=False)
    return m


def build_panel(corgis, cde):
    old = corgis[corgis["year"] < SPLICE_YEAR]
    new = cde[(cde["year"] >= SPLICE_YEAR) & (cde["year"] <= LAST_YEAR)]
    panel = pd.concat([old, new], ignore_index=True)
    panel = panel.sort_values(["state", "year"]).reset_index(drop=True)

    # Series-break flags: use them as controls or for with/without robustness checks.
    panel["flag_rape_def_2013"] = (panel["year"] >= 2013).astype(int)  # affects violent totals only
    panel["flag_nibrs_2021plus"] = (panel["year"] >= 2021).astype(int)  # reporting transition
    panel["flag_covid_2020_21"] = panel["year"].isin([2020, 2021]).astype(int)
    # FBI caveat: limited 2025 data were available for Florida and North Dakota.
    panel["flag_limited_data_2025"] = ((panel["year"] == 2025) & panel["state"].isin(["FL", "ND"])).astype(int)
    return panel



def main():
    OUT.mkdir(exist_ok=True)
    corgis, cde = load_corgis(), load_cde()
    validate_overlap(corgis, cde)
    panel = build_panel(corgis, cde)

    # Basic integrity checks
    dupes = panel.duplicated(["state", "year"]).sum()
    counts = panel.groupby("state")["year"].nunique()
    print(f"\nPanel rows: {len(panel):,}  states: {panel['state'].nunique()}  "
          f"years: {panel['year'].min()}-{panel['year'].max()}")
    print(f"Duplicate state-years: {dupes}")
    short = counts[counts < counts.max()]
    if not short.empty:
        print("States with missing years:", dict(short))

    panel.to_csv(OUT / "state_crime_panel.csv", index=False)
    print(f"\nSaved {OUT / 'state_crime_panel.csv'}  (load this into Tableau)")


if __name__ == "__main__":
    main()
