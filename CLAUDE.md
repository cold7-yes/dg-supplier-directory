# Dean Group Ingredient Supplier Directory

## What this is
A public, static website that lets food brands search ingredient suppliers by name,
category and location. Data comes from the SCIFTS (Southern California IFT) Suppliers'
Night Buyers' Guide PDF. Goal: credibility and leads for Dean Group (food product
development). Co-manufacturer directory may be added later as a separate section.

## How it works
- parser/parse_guide.py: source/*.pdf -> data/guide.json (+ data/review.csv of incomplete entries).
  Page type is detected by font size (8pt = directory, 9pt = category index).
- site/build.py: data/guide.json + site/templates/ + site/static/ -> dist/ (generated,
  git-ignored): search page (index.html), one page per supplier, one per category,
  category index, sitemap.xml.
- data/overrides.csv: hand corrections (company, field, value, note), applied by the parser on
  top of the PDF. Every row needs a note saying where the correction came from.
- data/notes/<category-slug>.md: category guidance notes. First line is "status: draft" or
  "status: approved"; only Denise changes a note to approved. No note = no guidance box.
- data/synonyms.json: hand-edited search synonyms (term -> categories), used by the search page.
- Run with .venv/bin/python parser/parse_guide.py, then .venv/bin/python site/build.py.
- Re-run both each year when SCIFTS publishes a new guide.

## Decisions (do not change without asking)
- Static HTML pages that crawlers can read without JavaScript. No database, no AI search, no MCP server in v1.
- Permission to use the listing data is settled (owner, 2026-12-09). Do NOT mention SCIFTS
  or IFT anywhere in the site, templates, generated pages or data files. No source credit
  and no "permission pending" wording. (This file may name the source; the product may not.)
- Every page keeps <meta name="robots" content="noindex"> while the site is a demo.
  Remove it only when the owner says to launch.
- Every page has a "request a correction" link.
- Listing data is shown as provided. Never invent suppliers, certifications or details.
  Supplier pages state that listing is not an endorsement by Dean Group.
- The MEAT, FISH, SEAFOOD, POULTRY category is hidden (outside Dean Group's scope): no
  category page, tag or filter (HIDDEN_CATEGORIES in site/build.py). Its suppliers stay
  listed under their other categories. Decided by owner 2026-12-09.
- Category guidance notes are written or approved by Denise. Anything you draft is marked DRAFT.
- Style: Marcellus headings, PT Serif body, background #EAF6F2, text #17362B,
  accent #1F4E3D, mint #CFE3D8, black buttons with border-radius 0 45px 45px.
  Logo: Dean Group Squarespace CDN URL already used in the templates.
- Calls to action say "our team", not a person's name.

## v1 to-do
1. Clean project structure; templates out of Python strings if it helps readability.
2. Search synonyms (e.g. vanilla -> flavors, gums -> hydrocolloids).
3. Handle the 36 incomplete listings (see parser/review.csv).
4. Slot in Denise's category guidance notes (start with 5–10 categories).
5. Hosting on a deangroupsolutions.com subdomain (static host).

## Working rules
- Propose a plan and wait for approval before changing code. Keep changes small.
- Ask before adding any dependency (pdfplumber is the only one so far).
- Never run git commit or git push; I do that.
