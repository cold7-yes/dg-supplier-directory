# Dean Group Ingredient Supplier Directory

A static website for searching ingredient suppliers by name, category and location.

## Setup (once)
```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Build
```
.venv/bin/python parser/parse_guide.py   # source/*.pdf -> data/guide.json + data/review.csv
.venv/bin/python site/build.py           # data + templates -> dist/
```
Open `dist/index.html` in a browser to view the result.

## Layout
| Folder | What it holds |
|---|---|
| `source/` | The guide PDF the listings are read from |
| `parser/` | `parse_guide.py`, which turns the PDF into data |
| `data/` | `guide.json` (all listings) and `review.csv` (same listings as a spreadsheet, with flags): generated, do not edit by hand. `synonyms.json` (search synonyms) and `notes/` (one guidance note per category, each marked draft or approved), `overrides.csv` (hand corrections to listings, one per row with a note saying where the correction came from): edited by hand |
| `site/` | `build.py`, the page templates (`templates/`), and the stylesheet and search script (`static/`) |
| `dist/` | The generated website. Not kept in git; rebuild it any time |
