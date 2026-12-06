"""
DASC 690 - extract state-by-state tables from the LEAA annual-report PDFs (Safe Streets Act).


"""
import argparse
import difflib
import re
from pathlib import Path

import pandas as pd
import pdfplumber

DEFAULT_PDF_DIR = Path("data/policy_sources/safe_streets")
MAX_VALUES = 12

STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI",
    "minnesota": "MN", "mississippi": "MS", "missouri": "MO", "montana": "MT",
    "nebraska": "NE", "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ",
    "new mexico": "NM", "new york": "NY", "north carolina": "NC", "north dakota": "ND",
    "ohio": "OH", "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA",
    "rhode island": "RI", "south carolina": "SC", "south dakota": "SD", "tennessee": "TN",
    "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    # territories that appear in LEAA tables
    "puerto rico": "PR", "guam": "GU", "virgin islands": "VI", "american samoa": "AS",
}
CORE = {v for k, v in STATES.items()} - {"PR", "GU", "VI", "AS"}  # 50 states + DC
ALIASES = {"dist of columbia": "DC", "dist columbia": "DC", "d c": "DC",
           "washington d c": "DC", "washington dc": "DC"}
TABLE_TITLE = re.compile(r"^\s*Table\s+(\d+)[\.,:]?\s*(.*)$", re.I)
TOTAL_LINE = re.compile(r"^\s*(grand\s+)?totals?\b", re.I)


# ---------------------------------------------------------------- parsing helpers
def looks_numeric(tok):
    return bool(re.search(r"\d", tok)) or tok.startswith("$")


def clean_name(name):
    name = re.sub(r"[\._\-~,'\"|]+", " ", name)
    return re.sub(r"\s+", " ", name).strip().lower()


def match_state(raw):
    """Return (abbr, method) or (None, None). Tries exact, alias, then fuzzy."""
    n = clean_name(raw)
    if not n:
        return None, None
    if n in STATES:
        return STATES[n], "exact"
    if n in ALIASES:
        return ALIASES[n], "alias"
    # Fuzzy match for OCR slips ("Califomia"). Accept only a clear, unambiguous best match.
    scored = sorted(((difflib.SequenceMatcher(None, n, k).ratio(), k) for k in STATES), reverse=True)
    best, second = scored[0], scored[1]
    if best[0] >= 0.82 and best[0] - second[0] >= 0.05:
        return STATES[best[1]], "fuzzy"
    return None, None


def parse_number(tok):
    """Return (value, flags). Handles $ , ( ) and OCR slips (O/o->0, l/I/|->1)."""
    flags = []
    t = tok.strip().replace("$", "").replace(" ", "")
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    fixed = re.sub(r"[Oo]", "0", t)
    fixed = re.sub(r"[lI|]", "1", fixed)
    if fixed != t and re.search(r"\d", t):  # only repair tokens that already contain digits
        flags.append("ocr_letter_fixed")
        t = fixed
    # After repair, a comma-grouped number must look like 1,234,567 (a dropped digit shows up here)
    if "," in t and not re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", t):
        if re.fullmatch(r"[\d,\.]+", t):
            flags.append("odd_comma_grouping")
    t = t.replace(",", "").rstrip(".-")
    if re.fullmatch(r"\d+(\.\d+)?", t):
        v = float(t)
        return (-v if neg else v), flags
    return None, flags + ["unparseable_number"]


def split_line(line):
    """Split 'Alabama ...... $300,000 1,000,000' into (name_text, [numeric tokens])."""
    line = re.sub(r"\$\s+(?=\d)", "$", line)  # '$ 1,200' -> '$1,200'
    toks = line.split()
    for i, tok in enumerate(toks):
        if looks_numeric(tok):
            return " ".join(toks[:i]), toks[i:]
    return " ".join(toks), []


def parse_state_row(line):
    name_txt, nums = split_line(line)
    if len(nums) < 2 or not re.match(r"^[A-Za-z]", name_txt.strip() or " "):
        return None
    abbr, method = match_state(name_txt)
    if not abbr:
        return None
    flags = []
    if method == "fuzzy":
        flags.append("fuzzy_state_name")
    values = []
    for tok in nums:
        v, f = parse_number(tok)
        values.append(v)
        flags += f
    if len(values) > MAX_VALUES:
        flags.append(f"more_than_{MAX_VALUES}_values")
        values = values[:MAX_VALUES]
    return {"state_raw": name_txt, "state": abbr, "values": values, "flags": flags}


# ---------------------------------------------------------------- page handling
def page_texts(pdf_path, page_range, use_ocr):
    out = []
    with pdfplumber.open(pdf_path) as pdf:
        total = len(pdf.pages)
        lo, hi = page_range if page_range else (1, total)
        for i in range(max(1, lo), min(total, hi) + 1):
            page = pdf.pages[i - 1]
            text = page.extract_text() or ""
            if len(text.strip()) < 40 and use_ocr:
                text = ocr_page(pdf_path, i) or text
            out.append((i, text))
    return out


def ocr_page(pdf_path, page_no):
    try:
        import pytesseract
        from pdf2image import convert_from_path
        img = convert_from_path(str(pdf_path), dpi=300, first_page=page_no, last_page=page_no)[0]
        return pytesseract.image_to_string(img, config="--psm 6")
    except Exception as e:  # OCR is optional; never block the run
        print(f"  (OCR failed on page {page_no}: {e})")
        return ""


def find_table_title(lines):
    for ln in lines:
        m = TABLE_TITLE.match(ln)
        if m:
            return f"Table {m.group(1)}", m.group(2).strip()
    return None, ""


def process_pdf(pdf_path, out_dir, min_rows, page_range, use_ocr):
    report = pdf_path.stem
    rows, headers, groups = [], [], {}
    group_id, last_table_page, current_label = 0, None, None
    text_dir = out_dir / "page_text"
    text_dir.mkdir(parents=True, exist_ok=True)

    for page_no, text in page_texts(pdf_path, page_range, use_ocr):
        (text_dir / f"{report}_p{page_no:03d}.txt").write_text(text, encoding="utf-8")
        lines = [l for l in text.splitlines() if l.strip()]
        parsed = [(idx, parse_state_row(l)) for idx, l in enumerate(lines)]
        state_rows = [(idx, p) for idx, p in parsed if p]
        if len(state_rows) < min_rows:
            continue  # not a state table page

        label, title = find_table_title(lines)
        continuing = last_table_page == page_no - 1
        if label or not continuing:
            group_id += 1
            current_label = label or f"unlabeled_p{page_no}"
            first = state_rows[0][0]
            headers.append({"report": report, "group_id": group_id, "pdf_page": page_no,
                            "table_label": current_label, "title": title,
                            "header_text": " | ".join(lines[max(0, first - 12):first])})
        last_table_page = page_no
        g = groups.setdefault(group_id, {"report": report, "label": current_label,
                                         "pages": [], "totals": []})
        g["pages"].append(page_no)

        for idx, line in enumerate(lines):
            if TOTAL_LINE.match(line):
                _, nums = split_line(line)
                vals = [parse_number(t)[0] for t in nums][:MAX_VALUES]
                if len(vals) >= 2:
                    g["totals"].append((page_no, vals))
        for idx, p in state_rows:
            rec = {"report": report, "pdf_page": page_no, "group_id": group_id,
                   "table_label": current_label, "state_raw": p["state_raw"],
                   "state": p["state"], "n_values": len(p["values"]),
                   "flags": ";".join(p["flags"]), "raw_line": lines[idx]}
            for k in range(MAX_VALUES):
                rec[f"v{k + 1}"] = p["values"][k] if k < len(p["values"]) else None
            rows.append(rec)
    return rows, headers, groups


# ---------------------------------------------------------------- validation
def validate(df, groups):
    checks = []
    for gid, g in groups.items():
        sub = df[df["group_id"] == gid]
        found = set(sub["state"])
        dupes = sub[sub.duplicated("state", keep=False)]["state"].unique().tolist()
        row = {"report": g["report"], "group_id": gid, "table_label": g["label"],
               "pdf_pages": f"{min(g['pages'])}-{max(g['pages'])}",
               "rows": len(sub), "core_states_found": len(found & CORE),
               "missing_core_states": " ".join(sorted(CORE - found)),
               "duplicate_states": " ".join(dupes)}
        if g["totals"]:
            tot = g["totals"][-1][1]  # last 'Total' line on the table's last page
            sums = sub.drop_duplicates("state")[[f"v{k + 1}" for k in range(len(tot))]].sum()
            diffs = []
            for k, tv in enumerate(tot):
                if tv:
                    d = (sums.iloc[k] - tv) / tv * 100
                    diffs.append(f"v{k + 1}:{d:+.2f}%")
            row["sum_vs_total_row"] = " ".join(diffs)
        else:
            row["sum_vs_total_row"] = "no Total row found"
        checks.append(row)
    return pd.DataFrame(checks)


def parse_range(s):
    if not s:
        return None
    a, _, b = s.partition("-")
    return int(a), int(b or a)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("pdfs", nargs="*", help="PDF files (default: all in data/policy_sources/safe_streets/)")
    ap.add_argument("--out", default="output/leaa")
    ap.add_argument("--pages", help="restrict to a page range, e.g. 120-140")
    ap.add_argument("--min-state-rows", type=int, default=8,
                    help="state-looking rows needed for a page to count as a table (default 8)")
    ap.add_argument("--ocr", action="store_true", help="OCR pages that have no text layer")
    a = ap.parse_args()

    pdfs = [Path(p) for p in a.pdfs] or sorted(DEFAULT_PDF_DIR.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No PDFs found. Run pull_policy_sources.py first, or pass a PDF path.")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    all_rows, all_headers, all_checks = [], [], []
    for pdf in pdfs:
        print(f"\n{pdf.name}")
        rows, headers, groups = process_pdf(pdf, out, a.min_state_rows, parse_range(a.pages), a.ocr)
        if not rows:
            print("  no state tables detected (try --ocr, a lower --min-state-rows, or check the PDF)")
            continue
        df = pd.DataFrame(rows)
        checks = validate(df, groups)
        print(f"  {len(df)} state rows across {len(groups)} table(s)")
        all_rows.append(df)
        all_headers += headers
        all_checks.append(checks)

    if not all_rows:
        raise SystemExit("Nothing extracted.")
    df = pd.concat(all_rows, ignore_index=True)
    checks = pd.concat(all_checks, ignore_index=True)
    df.to_csv(out / "leaa_state_rows.csv", index=False)
    df[df["flags"] != ""].to_csv(out / "leaa_review_needed.csv", index=False)
    checks.to_csv(out / "leaa_table_checks.csv", index=False)
    pd.DataFrame(all_headers).to_csv(out / "leaa_table_headers.csv", index=False)

    print("\n=== Table checks ===")
    print(checks[["report", "table_label", "pdf_pages", "rows", "core_states_found",
                  "sum_vs_total_row"]].to_string(index=False))
    print(f"\nRows needing review: {(df['flags'] != '').sum()} of {len(df)}  "
          f"-> {out / 'leaa_review_needed.csv'}")
    print("Next: open leaa_table_headers.csv + the PDF pages, then name the v1..vN columns.")


if __name__ == "__main__":
    main()
