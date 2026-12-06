# Manual steps (cannot be automated)

## War on Drugs & mandatory minimums
1. **BJS National Prisoner Statistics, 1978-2023 (ICPSR 39657)**
   https://www.icpsr.umich.edu/web/NACJD/studies/39657/versions/V1
   Needs a free ICPSR account; many universities are members. Download the delimited
   (CSV/TSV) version and the codebook, then check the codebook for offense-type breakdowns.
2. **FBI UCR arrests (drug abuse violations), ICPSR**
   https://www.icpsr.umich.edu/web/NACJD/studies/38780/versions/V1  (2019)
   Earlier years are separate studies in the same ICPSR series. Aggregate agency-level
   drug arrests to state-year.
3. **FBI Crime Data Explorer, arrests**  https://cde.ucr.cjis.gov/  (Downloads / arrest tables)
   Use for years after 2019.
4. **Mandatory minimums**: federal data comes from the U.S. Sentencing Commission
   (search ussc.gov for its public-use datafiles / Interactive Data Analyzer). Federal cases
   only; there is no single state-level mandatory-minimum dataset, so proxy with drug
   admissions to prison (NPS/NCRP) and drug arrest rates.

## Three strikes
5. **Enactment table**: no ready-made download exists. Build `data/three_strikes_enactment.csv`
   (columns: state, strike_year, notes) by hand from the NIJ legislation review saved in
   data/policy_sources/three_strikes/. Sources disagree on the state count, so write down your
   coding rule (e.g., "enacted law with a mandatory life/25-to-life third-strike provision").
   Confirmed so far: Washington 1993, California 1994.

## Safe Streets Act
6. **LEAA grant tables** are PDFs. Digitize the state-by-state grant tables by hand or with
   OCR/table extraction, and keep a note of the report year and table number for each value.
