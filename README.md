# Analyzing Multi-Decade State Crime Trends and Policy Impact

DASC 690 final project, Old Dominion University. Olamide Afolabi.
Technical advisor: Michelle Egbujor, MPH, CRC, ACRP-CP.

This repository rebuilds every number, table and chart in the final report: the 1960–2025 state
crime panel, the three-strikes policy panel, the event-study results under six specifications,
and the data files behind the Tableau dashboards.

- Final report: [`docs/DASC690_Final_Report.pdf`](docs/DASC690_Final_Report.pdf)
- Dashboards (Tableau Public):
  [National trend](https://public.tableau.com/views/Book1_17954972850450/Dashboard1Nationaltrend) ·
  [State rankings](https://public.tableau.com/views/Book1_17954972850450/Dashboard2) ·
  [Policy](https://public.tableau.com/views/Book1_17954972850450/Dashboard3-Policy) ·
  [Washington, DC](https://public.tableau.com/views/Book1_17954972850450/Dashboard4DC)

## Contents

1. [Requirements](#1-requirements)
2. [Setup](#2-setup)
3. [Run the pipeline](#3-run-the-pipeline)
4. [Check the results](#4-check-the-results)
5. [What each script produces](#5-what-each-script-produces)
6. [Data sources](#6-data-sources)
7. [Method summary](#7-method-summary)
8. [Troubleshooting](#8-troubleshooting)
9. [Repository layout](#9-repository-layout)
10. [Contributions](#10-contributions)

## 1. Requirements

- Python 3.11 or later (tested on Python 3.13)
- The packages in `requirements.txt`:

| Package | Used for | Tested version |
|---|---|---|
| pandas | loading, cleaning and joining the data | 3.1.2 |
| numpy | rates and transformations | 2.5.5 |
| statsmodels | event-study regressions and pre-trend tests | 0.15.0 |
| matplotlib | charts | 3.11.2 |
| openpyxl | reading the BLS Excel file and FBI downloads saved as Excel | 3.1.5 |

`requirements.txt` sets these as minimum versions. No internet connection is needed to run the
pipeline: every input file is in `data/`.

## 2. Setup

1. Clone the repository:
   ```
   git clone https://github.com/Fola-b3/dasc690-state-crime.git
   cd dasc690-state-crime
   ```
2. Create and activate a virtual environment (recommended):
   ```
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   ```
3. Install the packages:
   ```
   pip install -r requirements.txt
   ```

## 3. Run the pipeline

Run these from the repository root, in this order. Each script reads the files written by the one
before it, and all paths are relative to the root.

1. `python build_crime_panel.py`
2. `python prepare_controls.py`
3. `python build_policy_panel.py`
4. `python event_study.py`, then `python prison_check.py`
5. `python build_tableau_data.py`

The full run takes under a minute. There are no random steps, so the same input files give the
same results every time. The scripts create the `output/` folder; it is not committed.

## 4. Check the results

The pipeline was verified by cloning this repository into a new folder, installing the packages
in a fresh environment and running every script; all outputs matched the report. Compare your
run with these values:

| Check | Expected | Where |
|---|---|---|
| Crime panel | 3,361 rows; 50 states + DC; 1960–2025 | console, step 1 |
| Overlap check, 1979–2019 | population 0.0% of rows >5% off; violent crime 1.1% (98.9% agree); murder 3.5% (96.5% agree) | console, step 1; `output/overlap_validation.csv` |
| Controls | income and unemployment complete for 50 of 50 states, 1983–2005 | console, step 2 |
| Policy panel | 2,350 rows; 24 adopting states (1 in 1993, 11 in 1994, 12 in 1995); 26 comparison states | console, step 3 |
| Violent crime excl. rape, baseline | pooled +3.2% (SE 6.0), pre-trend p = 0.253 | `output/event_study/event_study_summary.csv` |
| Murder, baseline | pooled +12.0% (SE 5.2), pre-trend p = 0.135 | same file |
| Murder, same-region | pooled +14.3% (SE 5.0), pre-trend p = 0.038 | same file |
| Prison rate, baseline | pooled −2.4% (SE 4.8), pre-trend p = 0.850 | `output/prison/prison_summary.csv` |
| Tableau files | 6 CSV files | `output/tableau/` |

## 5. What each script produces

| Step | Script | Reads | Writes |
|---|---|---|---|
| 1 | `build_crime_panel.py` | `data/state_crime.csv`, `data/cde_state_estimated_crimes.csv` | `output/state_crime_panel.csv`, `output/overlap_validation.csv` |
| 2 | `prepare_controls.py` | `data/controls_raw/` (BEA, BLS) | `data/controls/income.csv`, `data/controls/unemployment.csv` |
| 3 | `build_policy_panel.py` | crime panel, `data/three_strikes_enactment.csv`, controls, Vera prison file | `output/policy_panel.csv` |
| 4 | `event_study.py` | policy panel | `output/event_study/` (coefficients, summary, charts) |
| 4 | `prison_check.py` | policy panel | `output/prison/` (coefficients, summary, charts) |
| 5 | `build_tableau_data.py` | panels and results above | `output/tableau/` (6 CSV files) |

Two optional scripts are not part of the main run: `pull_policy_sources.py` downloads the policy
source documents, and `extract_leaa_tables.py` is the LEAA table extraction that failed
validation and is not used in any result.

## 6. Data sources

All inputs are in `data/`. Every row is a state-year total; there is no personal information.

| File | Source | Notes |
|---|---|---|
| `state_crime.csv` | CORGIS state_crime v3.0.0 (FBI UCR), https://corgis-edu.github.io/corgis/csv/state_crime/ | Used for 1960–1978 |
| `cde_state_estimated_crimes.csv` | FBI Crime Data Explorer, SRS state estimates 1979–2025, https://cde.ucr.cjis.gov/ | Downloaded October 18, 2026. 2025 is the FBI's first, preliminary release |
| `three_strikes_enactment.csv` | Hand-coded from NIJ Research in Brief NCJ 165369 (Clark, Austin & Henry, 1997) | One row per state: enactment year, law type, note, source |
| `controls_raw/SAINC4__ALL_AREAS_1929_2025.csv.csv` | BEA SAINC4, per capita personal income, https://apps.bea.gov/regional/ | Raw download |
| `controls_raw/staadata.xlsx` | BLS LAUS state annual unemployment, https://www.bls.gov/lau/ | Raw download |
| `controls/income.csv`, `controls/unemployment.csv` | Written by `prepare_controls.py` | Rebuilt on every run |
| `policy_sources/drug_war/vera_incarceration_trends_state.csv` | Vera Institute Incarceration Trends, https://github.com/vera-institute/incarceration-trends | State prison rates |
| `policy_sources/manifest.csv`, `MANUAL_STEPS.md` | List of policy sources and manual steps | The large LEAA and NIJ PDFs are not committed |

FBI, BEA and BLS data are U.S. government works. CORGIS and Vera data are released under open
licenses; see each source for terms.

**Data issues handled in the code:** the 2013 FBI rape definition change (the main measure is
violent crime excluding rape); New York missing 1960–1964 in CORGIS; North Dakota 2022 coded as
"NC" and stray characters in state names; CORGIS property crime for 2013–2015 about ten times too
low; FBI downloads saved as Excel with a .csv name; Washington, DC excluded from all 50-state
statistics and the policy analysis and reported separately.

## 7. Method summary

`event_study.py` estimates, for 1983–2005,

```
log(Y_st) = a_s + l_t + sum over k != -1 of b_k * D_st^k + e_st
```

where `a_s` are state fixed effects, `l_t` year fixed effects, and `D_st^k` = 1 when state s is k
years from its law (k = −8 to 10). The year before the law (k = −1) is the reference; charts show
each `b_k` relative to the average of the eight pre-law years. 100 × `b_k` is approximately a
percent difference. Standard errors are clustered by state. The pooled estimate replaces the
yearly terms with one after-law indicator. The pre-trend test is a joint Wald test that all
pre-law coefficients are zero; each specification has its own test.

Specifications: `baseline`, `region_year` (comparison within Census region), `weighted`
(population weights), `controls` (unemployment and income), `drop_CA`, `drop_CA_WA`.
`prison_check.py` runs the same model on prison rates for every specification except `controls`.

## 8. Troubleshooting

- **`ModuleNotFoundError`**: run `pip install -r requirements.txt` in the same environment you
  run the scripts from.
- **"Run build_policy_panel.py first"** or a missing `output/...` file: the scripts must run in
  the order in section 3.
- **`FileNotFoundError` for `data/...`**: run the scripts from the repository root, not from
  inside a subfolder.
- **`prepare_controls.py` cannot find the BEA or BLS file**: it looks in `data/controls_raw/`;
  check that both files are there with the names in section 6.

## 9. Repository layout

```
build_crime_panel.py        step 1
prepare_controls.py         step 2
build_policy_panel.py       step 3
event_study.py              step 4
prison_check.py             step 4
build_tableau_data.py       step 5
pull_policy_sources.py      optional
extract_leaa_tables.py      optional, not used in results
data/                       all inputs
docs/                       final report, data-quality report, presentation
tableau/Book1.twb           Tableau workbook
requirements.txt
.gitignore
```

## 10. Contributions

Individual project. Olamide Afolabi chose the question, collected and validated the data, wrote
all code, coded the enactment table, built the dashboards and wrote the report, with guidance
from the technical advisor.
