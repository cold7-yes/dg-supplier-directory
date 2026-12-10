"""Parse the Buyers' Guide PDF into structured JSON.

Usage: python parser/parse_guide.py                      (source/*.pdf -> data/guide.json + data/review.csv)
       python parser/parse_guide.py <guide.pdf> <out.json> <review.csv>

Page types are detected by font:
  - directory pages: mostly ArialMT 8pt, company names in Arial-Bold 9pt
  - category index pages: mostly ArialMT 9pt, category headings in Arial-Bold 9pt
Each page has two text columns. Entries and categories can continue across
columns and pages, so the "current" entry/category carries over.

Hand corrections live in data/overrides.csv (company, field, value, note) and are
applied on top of what the PDF says, so they survive a re-run.
"""
import csv
import json
import pathlib
import re
import sys
from collections import Counter

import pdfplumber

EMAIL = re.compile(r"^[\w.+'-]+@[\w-]+(\.[\w-]+)+$")
URL = re.compile(r"^(https?://|www\.)|\.(com|net|org|edu|coop|co|ca|us|io|mx)(/\S*)?$", re.I)
CSZ = re.compile(r",?\s*[A-Z]{2}\s+\d{4,5}(-\d{4})?$")  # 4 digits: some ZIPs are printed without their leading 0
PAGE_NUMBER = re.compile(r"^\d(\s?\d){0,2}$")  # the PDF sometimes spaces the digits: "8 6"
CONTACT_X = 143  # on directory pages the contact/email column starts this far right of the column's left edge
OVERRIDES = pathlib.Path(__file__).resolve().parent.parent / "data" / "overrides.csv"
OVERRIDE_FIELDS = {"contact", "email", "website", "street", "city_state_zip", "state"}
ALIASES = {"Cal Poly San Luis Obispo": "California Polytechnic State University, San Luis Obispo"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def page_kind(page):
    sizes = Counter(round(c["size"]) for c in page.chars if "Arial" in c["fontname"])
    if sizes.get(8, 0) > 1000:
        return "directory"
    if sizes.get(9, 0) > 1000:
        return "index"
    return "other"


def column_lines(page, split_at=None):
    """Return lines per column: [[{top, runs:[(x0, text, bold)]}...], [...]]
    split_at: always start a new run at this offset from the column's left edge (the contact
    column), even when a long address runs right up to it."""
    mid = page.width / 2
    words = page.extract_words(extra_attrs=["fontname"], x_tolerance=2, y_tolerance=2)
    cols = [[], []]
    for w in words:
        cols[0 if w["x0"] < mid else 1].append(w)
    out = []
    for ws in cols:
        rows = {}
        left = min((w["x0"] for w in ws), default=0)
        for w in ws:
            key = next((r for r in rows if abs(r - w["top"]) <= 2), w["top"])
            rows.setdefault(key, []).append(w)
        lines = []
        for top in sorted(rows):
            row = sorted(rows[top], key=lambda w: w["x0"])
            runs, cur = [], [row[0]]
            for a, b in zip(row, row[1:]):
                same_font = ("Bold" in a["fontname"]) == ("Bold" in b["fontname"])
                # (bold = company name, which may legitimately run across the contact column)
                at_split = (split_at is not None and "Bold" not in b["fontname"]
                            and abs(b["x0"] - (left + split_at)) < 2)
                if b["x0"] - a["x1"] > 10 or not same_font or at_split:
                    runs.append(cur)
                    cur = [b]
                else:
                    cur.append(b)
            runs.append(cur)
            lines.append({"top": top, "runs": [
                (r[0]["x0"], " ".join(w["text"] for w in r), "Bold" in r[0]["fontname"])
                for r in runs]})
        out.append(lines)
    return out


def parse_directory_pages(pages):
    companies, cur = [], None
    for pno, page in pages:
        for lines in column_lines(page, split_at=CONTACT_X):
            if not lines:
                continue
            left = min(r[0] for ln in lines for r in ln["runs"])
            for ln in lines:
                runs = [r for r in ln["runs"] if not PAGE_NUMBER.match(r[1])]
                if not runs:
                    continue
                if runs[0][2]:  # bold run at start -> new company
                    cur = {"company": runs[0][1], "page": pno, "lines": [], "contacts": [],
                           "emails": [], "websites": []}
                    companies.append(cur)
                    runs = runs[1:]
                if cur is None:
                    continue
                for x, text, _ in runs:
                    # a run may hold "website email" if the gap was small: split on spaces when all parts look like urls/emails
                    parts = text.split()
                    if len(parts) > 1 and all(EMAIL.match(p) or URL.search(p) for p in parts):
                        pieces = parts
                    else:
                        pieces = [text]
                    for piece in pieces:
                        if EMAIL.match(piece):
                            cur["emails"].append(piece)
                        elif URL.search(piece) and " " not in piece:
                            cur["websites"].append(piece)
                        elif x > left + 120:
                            cur["contacts"].append(piece)
                        else:
                            cur["lines"].append(piece)
    for c in companies:
        csz = next((l for l in reversed(c["lines"]) if CSZ.search(l) or "Canada" in l), "")
        if not csz and c["lines"] and re.search(r",\s*[A-Z]{2}\b|Japan|Mexico|México|Israel|Colombia|Bogot", c["lines"][-1]):
            csz = c["lines"][-1]
        if not csz and c["lines"]:  # international: last address line is the city/region
            csz = c["lines"][-1]
        m = re.search(r",?\s*([A-Z]{2})\s+\d{4,5}", csz)
        c["city_state_zip"] = csz
        c["state"] = m.group(1) if m else ("Canada" if "Canada" in csz else ("Intl" if csz else ""))
        c["street"] = ", ".join(l for l in c["lines"] if l != csz)
        c["contact"] = ", ".join(dict.fromkeys(c.pop("contacts")))
        c["emails"] = list(dict.fromkeys(c["emails"]))      # drop exact repeats
        c["websites"] = list(dict.fromkeys(c["websites"]))
        c["email"] = (c["emails"] or [""])[0]
        c["website"] = (c["websites"] or [""])[0]
        del c["lines"]
    return companies


def apply_overrides(companies):
    """Apply hand corrections from data/overrides.csv. Returns how many were applied."""
    if not OVERRIDES.exists():
        return 0
    by_name = {c["company"]: c for c in companies}
    n = 0
    with open(OVERRIDES, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            name, field, value = row["company"].strip(), row["field"].strip(), row["value"].strip()
            if not name:
                continue
            if name not in by_name:
                sys.exit(f"data/overrides.csv: no company named {name!r} in the guide")
            if field not in OVERRIDE_FIELDS:
                sys.exit(f"data/overrides.csv: field {field!r} for {name!r} must be one of {sorted(OVERRIDE_FIELDS)}")
            c = by_name[name]
            c[field] = value
            if field == "email":      # several addresses can be given separated by ;
                c["emails"] = [v.strip() for v in value.split(";") if v.strip()]
                c["email"] = (c["emails"] or [""])[0]
            if field == "website":
                c["websites"] = [value] if value else []
            c.setdefault("overridden", []).append(field)
            n += 1
    return n


def flag(companies):
    """Mark listings that are incomplete (after overrides)."""
    for c in companies:
        flags = []
        if not c["email"] and not c["website"]:
            flags.append("no email or website")
        if not c["city_state_zip"]:
            flags.append("no city/state found")
        c["flags"] = flags


def parse_index_pages(pages):
    cats, cur, pending_heading = {}, None, []
    for pno, page in pages:
        for lines in column_lines(page):
            for ln in lines:
                runs = [r for r in ln["runs"] if not PAGE_NUMBER.match(r[1])]
                # source typo: first letter of a heading not bolded ("F" + "ATS AND OILS")
                if len(runs) > 1 and not runs[0][2] and len(runs[0][1]) == 1 and runs[1][2]:
                    runs = [(runs[0][0], runs[0][1] + runs[1][1], True)] + runs[2:]
                for x, text, bold in runs:
                    if bold:
                        text = text.replace("(cont’d)", "").replace("(cont'd)", "").strip()
                        if not text:
                            continue
                        # headings can wrap onto 2 lines: join consecutive bold lines
                        if pending_heading:
                            pending_heading.append(text)
                        else:
                            pending_heading = [text]
                        continue
                    if pending_heading:
                        cur = " ".join(pending_heading)
                        pending_heading = []
                        cats.setdefault(cur, [])
                    if cur:
                        if text not in cats[cur]:
                            cats[cur].append(text)
    return cats


def main(pdf_path, out_json, review_csv):
    with pdfplumber.open(pdf_path) as pdf:
        kinds = [(i + 1, p, page_kind(p)) for i, p in enumerate(pdf.pages)]
        directory = parse_directory_pages([(n, p) for n, p, k in kinds if k == "directory"])
        categories = parse_index_pages([(n, p) for n, p, k in kinds if k == "index"])
    overrides = apply_overrides(directory)
    flag(directory)
    known = {norm(c["company"]): c["company"] for c in directory}
    # link each index name to its directory entry (exact, alias, or unique prefix match)
    links, unmatched = {}, set()
    for names in categories.values():
        for n in names:
            k = ALIASES.get(n, n)
            hit = known.get(norm(k))
            if not hit:
                cands = [v for kk, v in known.items() if kk.startswith(norm(k)) or norm(k).startswith(kk)]
                hit = cands[0] if len(cands) == 1 else None
            if hit:
                links[n] = hit
            else:
                unmatched.add(n)
    categories = {cat: list(dict.fromkeys(links.get(n, n) for n in names)) for cat, names in categories.items()}
    unmatched = sorted(unmatched)
    json.dump({"companies": directory,
               "categories": categories, "unmatched_index_names": unmatched},
              open(out_json, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    with open(review_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["company", "contact", "email", "website", "street", "city_state_zip", "state", "page", "flags"])
        for c in directory:
            w.writerow([c["company"], c["contact"], c["email"], c["website"], c["street"],
                        c["city_state_zip"], c["state"], c["page"], "; ".join(c["flags"])])
    print("pages by type:", Counter(k for _, _, k in kinds))
    print("companies:", len(directory), "| flagged:", sum(1 for c in directory if c["flags"]),
          "| hand corrections applied:", overrides)
    print("categories:", len(categories), "| listings:", sum(len(v) for v in categories.values()))
    print("index names not matched to a directory entry:", len(unmatched))


if __name__ == "__main__":
    if len(sys.argv) == 4:
        main(*sys.argv[1:4])
    else:  # defaults: the PDF in source/ -> data/
        root = pathlib.Path(__file__).resolve().parent.parent
        pdfs = sorted((root / "source").glob("*.pdf"))
        if len(pdfs) != 1:
            sys.exit(f"Expected exactly one PDF in source/, found {len(pdfs)}. Pass paths explicitly (see Usage).")
        main(pdfs[0], root / "data" / "guide.json", root / "data" / "review.csv")
