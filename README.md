# Analyzing Multi-Decade State Crime Trends and Policy Impact

DASC 690 final project, Old Dominion University. Olamide Afolabi.
Technical advisor: Michelle Egbujor, MPH, CRC, ACRP-CP.

This repository rebuilds the 1960–2025 state crime panel, the three-strikes policy panel, the
event-study results and the Tableau data files used in the final report. Running the six
scripts below on the files in `data/` reproduces every number in the report.

- Final report: [`docs/DASC690_Final_Report.pdf`](docs/DASC690_Final_Report.pdf)
- Dashboards (Tableau Public):
  [National trend](https://public.tableau.com/views/Book1_17954972850450/Dashboard1Nationaltrend) ·
  [State rankings](https://public.tableau.com/views/Book1_17954972850450/Dashboard2) ·
  [Policy](https://public.tableau.com/views/Book1_17954972850450/Dashboard3-Policy) ·
  [Washington, DC](https://public.tableau.com/views/Book1_17954972850450/Dashboard4DC)

## Repository layout

```
build_crime_panel.py       1. join CORGIS + FBI, overlap check, crime panel
prepare_controls.py        2. BEA income + BLS unemployment -> data/controls/
build_policy_panel.py      3. enactment years, prison rates, controls, regions
event_study.py             4. event study, all specifications
prison_check.py            5. prison-rate event study
build_tableau_data.py      6. six Tableau-ready CSV files
pull_policy_sources.py     optional: downloads the policy source documents
extract_leaa_tables.py     optional: LEAA table extraction (failed validation; not used in results)
data/                      all inputs (see "Data")
docs/                      final report, data-quality report, presentation
tableau/Book1.twb          Tableau workbook
requirements.txt
```

The scripts write to `output/`, which is not committed: run the pipeline to create it.

## Setup

Python 3.11 or later.

```
git clone https://github.com/Fola-b3/dasc690-state-crime.git
cd dasc690-state-crime
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Reproduce the results

Run from the repository root, in this order. Each script reads paths relative to the root.

```
python build_crime_panel.py
python prepare_controls.py
python build_policy_panel.py
python event_study.py
python prison_check.py
python build_tableau_data.py
```

The whole run takes under a minute. There are no random steps, so the same inputs give the
same numbers every time.

## Expected results

Check these against the console output and the files in `output/`:

| Check | Expected | Where |
|---|---|---|
| Crime panel | 3,361 rows, 50 states + DC, 1960–2025 | `build_crime_panel.py` output |
| Overlap check, 1979–2019 | population 0.0% of rows >5% off; violent crime 1.1% (98.9% agree); murder 3.5% (96.5% agree) | `output/overlap_validation.csv` |
| Policy panel | 2,350 rows; 24 treated (1 in 1993, 11 in 1994, 12 in 1995), 26 comparison | `output/policy_panel.csv` |
| Violent crime excl. rape, baseline | pooled +3.2% (SE 6.0), pre-trend p = 0.253 | `output/event_study/event_study_summary.csv` |
| Murder, baseline | pooled +12.0% (SE 5.2), pre-trend p = 0.135 | same |
| Prison rate, baseline | pooled −2.4% (SE 4.8), pre-trend p = 0.850 | `output/prison/prison_summary.csv` |
| Tableau files | 6 CSV files | `output/tableau/` |

## Data

All inputs are in `data/`. Every row is a state-year total; there is no personal information.

| File | Source | Notes |
|---|---|---|
| `state_crime.csv` | CORGIS state_crime v3.0.0 (FBI UCR), https://corgis-edu.github.io/corgis/csv/state_crime/ | Used for 1960–1978 |
| `cde_state_estimated_crimes.csv` | FBI Crime Data Explorer, SRS state estimates 1979–2025, https://cde.ucr.cjis.gov/ | Downloaded October 18, 2026. Some FBI downloads are Excel files with a .csv name; the loader checks the file type |
| `three_strikes_enactment.csv` | Hand-coded from NIJ Research in Brief NCJ 165369 (Clark, Austin & Henry, 1997) | One row per state: enactment year, law type, note, source |
| `controls_raw/SAINC4__ALL_AREAS_1929_2025.csv.csv` | BEA SAINC4, per capita personal income, https://apps.bea.gov/regional/ | Raw download |
| `controls_raw/staadata.xlsx` | BLS LAUS state annual unemployment, https://www.bls.gov/lau/ | Raw download |
| `controls/income.csv`, `controls/unemployment.csv` | Written by `prepare_controls.py` | Included for convenience; rebuilt on each run |
| `policy_sources/drug_war/vera_incarceration_trends_state.csv` | Vera Institute Incarceration Trends, https://github.com/vera-institute/incarceration-trends | State prison rates |
| `policy_sources/manifest.csv`, `MANUAL_STEPS.md` | Source list and manual steps for the policy documents | The large LEAA and NIJ PDFs are not committed; `pull_policy_sources.py` downloads them |

FBI, BEA and BLS data are U.S. government works. CORGIS and Vera data are released under open
licenses; see each source for terms.

## Known data issues handled in the code

- 2013 FBI rape definition change: the main measure is violent crime excluding rape.
- New York is missing 1960–1964 in CORGIS.
- North Dakota 2022 coded as "NC" in the FBI file; state names cleaned before matching.
- CORGIS property crime for 2013–2015 is about ten times too low; property crime comes from the FBI file.
- Washington, DC is excluded from all state statistics and reported separately.

## Contributions

Individual project. Olamide Afolabi chose the question, collected and validated the data, wrote
all code, coded the enactment table, built the dashboards and wrote the report, with guidance
from the technical advisor.
