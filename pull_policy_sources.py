"""
DASC 690 - pull the reports and datasets for the three policies.


"""
import argparse
import hashlib
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urljoin

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

OUT = Path("data/policy_sources")
DELAY_SECONDS = 1.5  # be polite to government servers
TIMEOUT_SECONDS = 120  # slow sites (e.g. Inquiries Journal) timed out at 60
USER_AGENT = "DASC690-student-research/1.0 (academic use; contact: your-email@example.com)"

VERA = "https://raw.githubusercontent.com/vera-institute/incarceration-trends/main/"

# kind: "file"  = direct download
#       "page"  = save the HTML landing page and also download any PDFs it links to
RESOURCES = {
    "three_strikes": [
        {"name": "nij_state_legislation_review", "kind": "page",
         "url": "https://www.ojp.gov/index.php/node/911381",
         "note": "NIJ review of state three-strikes legislation (hand-code enactment years from this)"},
        {"name": "nij_three_strikes_review_pdf", "kind": "file",
         "url": "https://www.ojp.gov/pdffiles/165369.pdf",
         "fallback_urls": ["https://www.ncjrs.gov/pdffiles/165369.pdf",
                           "https://ojp.gov/txtfiles/165369.txt"],  # plain-text copy of the same report
         "note": "NIJ Research in Brief NCJ 165369 (1997). Exhibit 10 lists the year each state's law took effect"},
        {"name": "nij_three_strikes_final_report", "kind": "file",
         "url": "https://ojp.gov/annualreport/fy00pdf.pdf",
         "note": "Austin, Clark, Hardyman, Henry: Implementation and Impact of Strike Laws. Lists state strike laws and "
                 "1990-1996 state crime rates. The file name looks odd, so open it and confirm the title"},
        {"name": "ncjrs_three_strikes_crime_trends", "kind": "page",
         "url": "https://ojp.gov/ncjrs/virtual-library/abstracts/impacts-three-strikes-and-youre-out-crime-trends-california-and",
         "note": "Abstract of a state-level three-strikes crime-trend study (research precedent)"},
        {"name": "nij_1997_press_release", "kind": "page",
         "url": "https://www.ojp.gov/archives/pressreleases/1997/3strk3.htm",
         "note": "1997 NIJ release on three strikes"},
        {"name": "jpi_decade_later_most_states_barely_use", "kind": "page",
         "url": "https://www.iprt.ie/international-news/a-decade-later-most-states-barely-use-3-strikes/",
         "note": "Coverage of the Justice Policy Institute report on how rarely most states use the laws"},
        {"name": "inquiries_journal_ca_wa", "kind": "page",
         "url": "https://inquiriesjournal.com/articles/696/assessing-the-impact-of-three-strikes-laws-on-crime-rates-and-prison-populations-in-california-and-washington",
         "note": "California and Washington comparison"},
    ],
    "drug_war": [
        {"name": "vera_incarceration_trends_state", "kind": "file",
         "url": VERA + "incarceration_trends_state.csv",
         "note": "State prison (1983-2022) and jail (1970-2026) data"},
        {"name": "vera_year_end_prison_2021", "kind": "file",
         "url": VERA + "year-end-prison-2021.csv", "note": "Year-end prison counts"},
        {"name": "vera_codebook_03_2026", "kind": "file",
         "url": VERA + quote("Incarceration Trends Codebook 03-2026.pdf"),
         "note": "Variable definitions for the Vera files"},
        {"name": "vera_people_in_jail_and_prison_2024", "kind": "file",
         "url": VERA + "People-in-Jail-and-Prison-in-2024-Data.xlsx", "note": "Latest counts workbook"},
        {"name": "fbi_crime_in_the_us_catalog", "kind": "page",
         "url": "https://catalog.data.gov/dataset/crime-in-the-united-states",
         "note": "Catalog entry for FBI Crime in the United States (drug arrest tables by year)"},
    ],
    "safe_streets": [
        {"name": "leaa_first_annual_report_fy1969", "kind": "file",
         "url": "https://www.ojp.gov/pdffiles1/nij/146881.pdf",
         "fallback_urls": ["https://www.ncjrs.gov/pdffiles1/nij/146881.pdf"],
         "note": "LEAA 1st annual report (FY1969): state-by-state planning and action grants"},
        {"name": "leaa_second_annual_report_fy1970", "kind": "file",
         "url": "https://www.ojp.gov/pdffiles1/Digitization/45280NCJRS.pdf",
         "note": "LEAA 2nd annual report (FY1970): grants listed by state (tables must be digitized)"},
        {"name": "leaa_third_annual_report_fy1971", "kind": "file",
         "url": "https://ojp.gov/pdffiles1/Digitization/2306NCJRS.pdf",
         "note": "LEAA 3rd annual report (FY1971). Check it for state tables before relying on it"},
        {"name": "leaa_fourth_annual_report_fy1972", "kind": "file",
         "url": "https://www.ojp.gov/pdffiles1/Digitization/148302NCJRS.pdf",
         "note": "LEAA 4th annual report (FY1972): contents list Part C action funds and grants by state"},
        {"name": "leaa_eleventh_annual_report_fy1979", "kind": "file",
         "url": "https://www.ojp.gov/pdffiles1/Digitization/69077NCJRS.pdf",
         "note": "LEAA 11th and last annual report (FY1979). Reports for FY1973-78 not yet located"},
        {"name": "bjs_jee_2017_report", "kind": "file",
         "url": "https://bjs.ojp.gov/sites/g/files/xyckuh236/files/media/document/jeeus17.pdf",
         "note": "Justice Expenditure and Employment, 2017"},
        {"name": "bjs_jee_1982_87_state_text", "kind": "file",
         "url": "https://bjs.ojp.gov/content/pub/ascii/jee8207st.txt",
         "note": "Early state-level justice expenditure tables (text)"},
        {"name": "bjs_jee_2001_text", "kind": "file",
         "url": "https://bjs.ojp.gov/document/jeeus01.txt", "note": "JEE 2001 tables (text)"},
        {"name": "bjs_jee_2017_landing", "kind": "page",
         "url": "https://bjs.ojp.gov/library/publications/justice-expenditures-and-employment-united-states-2017",
         "note": "BJS landing page; check for newer editions and extract data files"},
    ],
}

MANUAL_STEPS = """# Manual steps (cannot be automated)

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
"""

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT
session.mount("https://", HTTPAdapter(max_retries=Retry(
    total=3, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))))


def guess_ext(url, content_type):
    path = url.split("?")[0].lower()
    for ext in (".csv", ".xlsx", ".pdf", ".txt", ".zip"):
        if path.endswith(ext):
            return ext
    if "pdf" in content_type:
        return ".pdf"
    if "html" in content_type:
        return ".html"
    return ".bin"


def looks_valid(content, ext):
    head = content[:512].lstrip().lower()
    if ext == ".pdf":
        return content.startswith(b"%PDF")
    if ext in (".csv", ".txt", ".xlsx"):
        return not head.startswith((b"<!doctype html", b"<html"))
    return len(content) > 0


def fetch(url, dest_stem, folder, force):
    """Download one URL. Returns a manifest row dict."""
    row = {"url": url, "status": "", "local_path": "", "bytes": 0, "sha256": "",
           "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    existing = list(folder.glob(dest_stem + ".*"))
    if existing and not force:
        p = existing[0]
        row.update(status="skipped (exists)", local_path=str(p), bytes=p.stat().st_size)
        return row, None
    try:
        r = session.get(url, timeout=TIMEOUT_SECONDS)
        time.sleep(DELAY_SECONDS)
        if r.status_code != 200:
            row["status"] = f"failed (HTTP {r.status_code})"
            return row, None
        ext = guess_ext(url, r.headers.get("Content-Type", "").lower())
        if not looks_valid(r.content, ext):
            row["status"] = "failed (content did not look like the expected file type)"
            return row, None
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (dest_stem + ext)
        path.write_bytes(r.content)
        row.update(status="ok", local_path=str(path), bytes=len(r.content),
                   sha256=hashlib.sha256(r.content).hexdigest())
        return row, r.content if ext == ".html" else None
    except requests.RequestException as e:
        row["status"] = f"failed ({type(e).__name__})"
        return row, None


def pdf_links(html_bytes, base_url):
    html = html_bytes.decode("utf-8", errors="ignore")
    links = re.findall(r'href=["\']([^"\']+?\.pdf[^"\']*)["\']', html, flags=re.I)
    return sorted({urljoin(base_url, l) for l in links})


def pull(policies, force, dry_run):
    rows = []
    for policy in policies:
        folder = OUT / policy
        print(f"\n=== {policy} ===")
        for res in RESOURCES[policy]:
            if dry_run:
                print(f"  [{res['kind']}] {res['name']}: {res['url']}")
                continue
            row, html = fetch(res["url"], res["name"], folder, force)
            for fb in res.get("fallback_urls", []):
                if not row["status"].startswith("failed"):
                    break
                print(f"    {res['name']}: trying fallback {fb}")
                row, html = fetch(fb, res["name"], folder, force)
            row.update(policy=policy, name=res["name"], note=res["note"])
            rows.append(row)
            print(f"  {res['name']}: {row['status']}")
            if res["kind"] == "page" and html:
                for i, link in enumerate(pdf_links(html, res["url"]), 1):
                    prow, _ = fetch(link, f"{res['name']}_linked_pdf_{i}", folder, force)
                    prow.update(policy=policy, name=f"{res['name']}_linked_pdf_{i}",
                                note="PDF linked from landing page")
                    rows.append(prow)
                    print(f"    linked PDF {i}: {prow['status']}")
    return rows


def write_manifest(rows):
    import csv
    OUT.mkdir(parents=True, exist_ok=True)
    cols = ["policy", "name", "url", "status", "local_path", "bytes", "sha256",
            "retrieved_at", "note"]
    path = OUT / "manifest.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    (OUT / "MANUAL_STEPS.md").write_text(MANUAL_STEPS, encoding="utf-8")
    ok = sum(r["status"] == "ok" for r in rows)
    skipped = sum(r["status"].startswith("skipped") for r in rows)
    failed = [r for r in rows if r["status"].startswith("failed")]
    print(f"\nDone: {ok} downloaded, {skipped} already present, {len(failed)} failed.")
    for r in failed:
        print(f"  FAILED {r['name']}: {r['status']}  ({r['url']})")
    print(f"Manifest: {path}\nManual steps: {OUT / 'MANUAL_STEPS.md'}")


def preview_vera():
    path = OUT / "drug_war" / "vera_incarceration_trends_state.csv"
    if not path.exists():
        return
    try:
        import pandas as pd
        df = pd.read_csv(path, low_memory=False)
        print(f"\nVera state file: {df.shape[0]:,} rows x {df.shape[1]} cols; "
              f"years {df['year'].min()}-{df['year'].max()}" if "year" in df else
              f"\nVera state file columns: {list(df.columns)[:10]}")
    except Exception as e:  # preview only; never block the run
        print(f"(Vera preview skipped: {e})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--policy", choices=["all", *RESOURCES], default="all")
    ap.add_argument("--force", action="store_true", help="re-download existing files")
    ap.add_argument("--dry-run", action="store_true", help="list sources without downloading")
    a = ap.parse_args()
    policies = list(RESOURCES) if a.policy == "all" else [a.policy]
    rows = pull(policies, a.force, a.dry_run)
    if not a.dry_run:
        write_manifest(rows)
        preview_vera()


if __name__ == "__main__":
    main()
