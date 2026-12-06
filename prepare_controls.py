"""
DASC 690 - convert downloaded control data into data/controls/income.csv and unemployment.csv.

  
"""
import argparse
import re
from pathlib import Path

import pandas as pd

try:
    from build_crime_panel import STATES, read_table
except ImportError:
    raise SystemExit("Put prepare_controls.py in the same folder as build_crime_panel.py.")

OUT = Path("data/controls")
FIPS = dict(zip("01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56".split(),
                "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()))
NAMES = sorted(STATES, key=len, reverse=True)  # longest first so "West Virginia" beats "Virginia"


def to_code(label):
    s = re.sub(r"[\*\d\(\)]+$", "", str(label).strip()).strip()  # BEA marks some names with " *"
    return STATES.get(s) or (s if s in STATES.values() else None)


def check(df, col, path):
    df = df[df["state"].isin(set(STATES.values()) - {"DC"})].drop_duplicates(["state", "year"])
    win = df[df["year"].between(1983, 2005)]
    full = win.groupby("state")["year"].nunique()
    ok = int((full == 23).sum())
    OUT.mkdir(parents=True, exist_ok=True)
    df[["state", "year", col]].to_csv(path, index=False)
    print(f"Saved {path}: {len(df):,} rows | states with complete 1983-2005 data: {ok} of 50"
          + ("" if ok == 50 else "  <-- INCOMPLETE; the 'controls' specification will be skipped"))


def convert_bea(src):
    raw = pd.read_csv(src, encoding="latin-1", low_memory=False, on_bad_lines="skip")
    raw.columns = [str(c).strip() for c in raw.columns]
    # Per capita personal income is line 3 in SAINC1 but a different line in other SAINC tables (e.g. SAINC4),
    # so find it by its description instead of a fixed line number.
    desc = raw["Description"].astype(str).str.lower()
    keep = desc.str.contains("per capita personal income") & ~desc.str.contains("percent")
    if not keep.any():
        print("No 'per capita personal income' row found. Row descriptions in this file include:")
        print(raw["Description"].astype(str).str.strip().drop_duplicates().head(15).to_string(index=False))
        raise SystemExit("Use the SAINC1 file from the same zip, or send me the list above.")
    raw = raw[keep].sort_values("LineCode")
    years = [c for c in raw.columns if re.fullmatch(r"\d{4}", c)]
    d = raw.melt(id_vars="GeoName", value_vars=years, var_name="year", value_name="income_per_capita")
    d = d.drop_duplicates(["GeoName", "year"])  # keep the first matching line per state-year
    d["state"] = d["GeoName"].map(to_code)
    d["year"] = d["year"].astype(int)
    d["income_per_capita"] = pd.to_numeric(d["income_per_capita"], errors="coerce")
    check(d.dropna(subset=["state", "income_per_capita"]), "income_per_capita", OUT / "income.csv")


def read_bls_excel(src):
    """BLS sheets have title rows and two-line headers, so find the columns by looking at the VALUES:
    year = integers 1970-2035 with few distinct values; state = state names (or FIPS codes);
    rate = the column headed 'unemployment ... rate' (else the last numeric column)."""
    def code(v):
        if isinstance(v, str):
            return to_code(v) or (FIPS.get(v.strip().zfill(2)) if v.strip().isdigit() else None)
        return FIPS.get(f"{int(v):02d}") if pd.notna(v) and v == int(v) and 1 <= v <= 56 else None
    out = []
    for _, raw in pd.read_excel(src, sheet_name=None, header=None).items():
        num = raw.apply(pd.to_numeric, errors="coerce")
        ycol = next((j for j in raw.columns if len(num[j][num[j].between(1970, 2035) & (num[j] % 1 == 0)]) >= 200
                     and num[j][num[j].between(1970, 2035) & (num[j] % 1 == 0)].nunique() <= 70), None)
        if ycol is None:
            continue
        years = num[ycol].where(num[ycol].between(1970, 2035) & (num[ycol] % 1 == 0))
        first = years.first_valid_index()
        counts = {j: raw[j].map(lambda v: isinstance(v, str) and to_code(v) is not None).sum() for j in raw.columns}
        scol = max(counts, key=counts.get)
        if counts[scol] < 200:  # no state-name column; try a FIPS-code column
            fcols = {j: raw[j].map(lambda v: code(v) is not None).sum() for j in raw.columns if j != ycol}
            scol = max(fcols, key=fcols.get)
        head = {j: " ".join(str(raw.at[r, j]) for r in range(max(0, first - 4), first) if pd.notna(raw.at[r, j])).lower() for j in raw.columns}
        cands = [j for j in raw.columns if "unemploy" in head[j] and "rate" in head[j]]
        rcol = cands[0] if cands else raw.columns[-1]
        for i in raw.index[first:]:
            st, y, r = code(raw.at[i, scol]), years[i], num.at[i, rcol]
            if st and pd.notna(y) and pd.notna(r) and 0 <= r <= 40:
                out.append({"state": st, "year": int(y), "unemployment_rate": float(r)})
        if out:
            break
    return out


def convert_bls(src):
    src = Path(src)
    rows = []
    if src.suffix.lower() in (".xlsx", ".xls"):
        rows = read_bls_excel(src)
    elif src.suffix.lower() == ".csv":
        d = read_table(src)
        low = {c: str(c).lower() for c in d.columns}
        sc = next((c for c, l in low.items() if "state" in l or "area" in l or l == "name"), d.columns[0])
        yc = next((c for c, l in low.items() if "year" in l), None)
        rc = next((c for c, l in low.items() if "rate" in l), None)
        if yc and rc:
            d = d.rename(columns={sc: "state_raw", yc: "year", rc: "unemployment_rate"})
            d["state"] = d["state_raw"].map(lambda v: to_code(v) or FIPS.get(str(v).zfill(2)[:2]))
            d["year"] = pd.to_numeric(d["year"], errors="coerce")
            rows = d[["state", "year", "unemployment_rate"]].dropna().to_dict("records")
    else:  # text: find a state (name or 2-digit FIPS), a 4-digit year, and take the last number as the rate
        for line in src.read_text(encoding="latin-1", errors="ignore").splitlines():
            ym = re.search(r"\b(19[789]\d|20[0-3]\d)\b", line)
            if not ym:
                continue
            st = next((STATES[n] for n in NAMES if n.lower() in line.lower()), None)
            if st is None:
                fm = re.match(r"\s*0*(\d{1,2})\b", line)
                st = FIPS.get(fm.group(1).zfill(2)) if fm else None
            nums = re.findall(r"-?\d+\.\d+", line)
            if st and nums:
                rows.append({"state": st, "year": int(ym.group(1)), "unemployment_rate": float(nums[-1])})
    if not rows:
        print("Could not read states, years, and rates. First rows of the file:")
        if src.suffix.lower() in (".xlsx", ".xls"):
            print(pd.read_excel(src, header=None).head(15).to_string())
        else:
            print("\n".join(src.read_text(encoding="latin-1", errors="ignore").splitlines()[:12]))
        raise SystemExit("Send me those lines and I will adapt the reader.")
    d = pd.DataFrame(rows)
    d["year"] = d["year"].astype(int)
    check(d, "unemployment_rate", OUT / "unemployment.csv")
    print("Spot check (first rows):\n", d.sort_values(["state", "year"]).head(4).to_string(index=False))


RAW = Path("data/controls_raw")


def find_raw():
    """No flags given: look for the downloads in a few likely folders (newest match wins)."""
    where = [RAW, Path("data"), Path("."), Path.home() / "Downloads"]
    def pick(patterns, exts):
        hits = [p for d in where if d.exists() for pat in patterns for p in d.glob(pat) if p.suffix.lower() in exts]
        return str(max(hits, key=lambda p: p.stat().st_mtime)) if hits else None
    return pick(["SAINC1*", "SAINC*"], (".csv",)), pick(["staadata*"], (".txt", ".csv", ".xlsx", ".xls"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--bea", help="BEA SAINC1 CSV from the zipped regional tables")
    ap.add_argument("--bls", help="BLS state annual-average file (txt, csv, or xlsx)")
    a = ap.parse_args()
    bea, bls = a.bea, a.bls
    if not (bea or bls):
        RAW.mkdir(parents=True, exist_ok=True)
        bea, bls = find_raw()
        print(f"Working folder: {Path.cwd()}")
        print(f"Searched {RAW.resolve()}, data/, this folder, and ~/Downloads")
        print(f"BEA file: {bea or 'not found'}  |  BLS file: {bls or 'not found'}")
    if not (bea or bls):
        print("Files currently in controls_raw:", sorted(p.name for p in RAW.glob("*")) or "(empty)")
        raise SystemExit(f"Nothing to convert. Put the unzipped files in {RAW.resolve()} :\n"
                         "  the BEA file named like SAINC1__ALL_AREAS_1929_2024.csv\n"
                         "  the BLS file named like staadata.txt (or .csv/.xlsx), then run this script again.")
    if bea:
        convert_bea(bea)
    if bls:
        convert_bls(bls)
