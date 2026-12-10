"""Build the static site: data/guide.json + site/templates -> dist/

Usage: python site/build.py

Writes a search page (index.html), one page per supplier, one per category,
a category index and sitemap.xml. Every page is plain HTML that crawlers can
read without JavaScript; site/static/search.js only filters the search page.
"""
import html
import json
import pathlib
import re
import shutil
import sys
from string import Template

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "site" / "templates"
STATIC = ROOT / "site" / "static"
OUT = ROOT / "dist"
DATA_FILE = ROOT / "data" / "guide.json"
SYNONYMS_FILE = ROOT / "data" / "synonyms.json"
NOTES_DIR = ROOT / "data" / "notes"   # one guidance note per category: <category-slug>.md

BASE = "https://resources.deangroupsolutions.com"   # [placeholder subdomain]
UPDATED = "December 2026"
# Outside Dean Group's scope: no category page, tag or filter. The suppliers themselves stay listed.
HIDDEN_CATEGORIES = {"MEAT, FISH, SEAFOOD, POULTRY"}
LOGO = "https://images.squarespace-cdn.com/content/v1/6875757e30c38343c095bf33/4bc051cf-784a-49d8-b77b-a302ed1fb162/Logo.png?format=500w"
UP = "../"  # supplier and category pages sit one folder below the site root
POPULAR = ["FLAVORS, CONCENTRATES, NATURAL", "SWEETENERS (nutritive/non-nutritive)",
           "PROTEINS, PROTEIN INGREDIENTS & CONCENTRATES", "CO-PACKERS"]  # quick links on the search page
STATE_LABELS = {"Intl": "International"}

e = html.escape


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def title(s):
    """Category names are ALL CAPS in the data; turn them into Title Case labels."""
    t = re.sub(r"(^|[\s,&-])(\w)", lambda m: m.group(1) + m.group(2).upper(), s.lower())
    t = t.replace("Co-packers", "Co-Packers").replace("Ph Control", "pH Control").replace("(nutritive/non-Nutritive)", "(Nutritive/Non-Nutritive)")
    return t.replace("Hemp (cbd)", "Hemp (CBD)").replace("(certified/Natural)", "(Certified/Natural)")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def template(name):
    return Template((TEMPLATES / name).read_text(encoding="utf-8").rstrip("\n"))


def load_data():
    data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    data["categories"] = {k: v for k, v in data["categories"].items() if k not in HIDDEN_CATEGORIES}
    companies = data["companies"]
    by_name = {norm(c["company"]): c for c in companies}
    for c in companies:
        c["cats"] = []
        c["slug"] = slug(c["company"])
    for cat, names in data["categories"].items():
        for n in names:
            if norm(n) in by_name:
                by_name[norm(n)]["cats"].append(cat)
    return data


def load_notes(data):
    """Read data/notes/<category-slug>.md -> {category: {"status", "intro": [paragraphs], "questions": [...]}}.

    File format:  status: draft | approved
                  (blank line) one or more intro paragraphs
                  ## What to ask a supplier
                  - one question per line
    Only notes with status "approved" appear without a DRAFT label."""
    by_slug = {slug(c): c for c in data["categories"]}
    notes = {}
    for f in sorted(NOTES_DIR.glob("*.md")):
        if f.stem not in by_slug:
            sys.exit(f"data/notes/{f.name}: no category with this name. Expected one of the category page names in dist/categories/.")
        lines = f.read_text(encoding="utf-8").splitlines()
        status = lines[0].partition(":")[2].strip().lower() if lines and lines[0].lower().startswith("status:") else ""
        if status not in ("draft", "approved"):
            sys.exit(f'data/notes/{f.name}: first line must be "status: draft" or "status: approved"')
        intro, questions, in_questions = [], [], False
        for line in (l.strip() for l in lines[1:]):
            if line.startswith("##"):
                in_questions = True
            elif line.startswith("- "):
                questions.append(line[2:].strip())
            elif line and not in_questions:
                intro.append(line)
        notes[by_slug[f.stem]] = {"status": status, "intro": intro, "questions": questions}
    return notes


def load_synonyms(data):
    """Search synonyms for the search page: [{"terms": [...], "cats": [category slugs]}]."""
    groups = []
    for g in json.loads(SYNONYMS_FILE.read_text(encoding="utf-8"))["groups"]:
        unknown = [c for c in g["categories"] if c not in data["categories"] and c not in HIDDEN_CATEGORIES]
        if unknown:
            sys.exit(f"data/synonyms.json: unknown category name(s) {unknown} for terms {g['terms']}. "
                     "Names must match data/guide.json exactly.")
        cats = [slug(c) for c in g["categories"] if c not in HIDDEN_CATEGORIES]
        terms = [t.strip().lower() for t in g["terms"] if t.strip()]
        if cats and terms:
            groups.append({"terms": terms, "cats": cats})
    return groups


def write_page(path, page_title, description, ld, body):
    """Wrap a page body in the shared base template and write it to dist/."""
    up = "../" * path.count("/")
    out = OUT / path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(template("base.html").substitute(
        title=e(page_title), description=e(description), url=f"{BASE}/{page_url(path)}",
        up=up, logo=LOGO, ld=json.dumps(ld), ld_pretty=e(json.dumps(ld, indent=2)),
        updated=UPDATED, body=body), encoding="utf-8")


def page_url(path):
    """suppliers/x.html -> suppliers/x ; categories/index.html -> categories/ ; index.html -> ''"""
    return re.sub(r"(^|/)index$", r"\1", path.replace(".html", ""))


def cta(heading="Need help sourcing for your product?"):
    return template("cta.html").substitute(heading=heading)


def category_tag(cat, up=UP):
    return f"<a class='tag' href='{up}categories/{slug(cat)}.html'>{e(title(cat))}</a>"


def supplier_card(c):
    loc = e(c["city_state_zip"]) or "Location not listed"
    return f"""<a class="mini" href="{UP}suppliers/{c['slug']}.html"><b>{e(c['company'])}</b><span>{loc}</span></a>"""


def full_url(website):
    return website if website.startswith("http") else "https://" + website


# ---------- supplier pages ----------
def build_supplier(c, companies):
    cats = c["cats"]
    city = c["city_state_zip"]
    description = (f"{c['company']}" + (f", {city}" if city else "") +
                   (f". Ingredient supplier for {', '.join(title(x).lower() for x in cats)}." if cats else ". Ingredient supplier.") +
                   " Contact details and similar suppliers in the Dean Group Supplier Directory.")
    ld = {"@context": "https://schema.org", "@type": "Organization", "name": c["company"],
          **({"url": full_url(c["website"])} if c["website"] else {}),
          **({"email": c["email"]} if c["email"] else {}),
          **({"address": {"@type": "PostalAddress", "streetAddress": c["street"], "addressLocality": city}} if city else {}),
          **({"knowsAbout": [title(x) for x in cats]} if cats else {})}

    rows = ""
    if c["website"]:
        shown = re.sub(r"^https?://|/$", "", c["website"])
        rows += f"<tr><th>Website</th><td><a href='{e(full_url(c['website']))}' rel='nofollow noopener' target='_blank'>{e(shown)}</a></td></tr>"
    if c["contact"]:
        rows += f"<tr><th>Contact</th><td>{e(c['contact'])}</td></tr>"
    if c["emails"]:
        rows += "<tr><th>Email</th><td>" + "<br>".join(f"<a href='mailto:{e(m)}'>{e(m)}</a>" for m in c["emails"]) + "</td></tr>"
    if c["street"] or city:
        rows += f"<tr><th>Address</th><td>{e(c['street'])}<br>{e(city)}</td></tr>"
    if not rows:
        rows = "<tr><td colspan=2><i>Contact details were not provided.</i></td></tr>"

    # similar = shares the most categories; same state first on ties
    similar = sorted([o for o in companies if o is not c and set(o["cats"]) & set(cats)],
                     key=lambda o: (-len(set(o["cats"]) & set(cats)), o["state"] != c["state"], o["company"].lower()))[:6]
    if not similar and c["state"]:
        similar = [o for o in companies if o is not c and o["state"] == c["state"]][:6]

    body = template("supplier.html").substitute(
        up=UP,
        name=e(c["company"]),
        crumb_category=f"<a href='{UP}categories/{slug(cats[0])}.html'>{e(title(cats[0]))}</a> › " if cats else "",
        location=e(city) or "Location not listed",
        tags="".join(category_tag(x) for x in cats) or "<span class='muted'>No categories listed yet</span>",
        rows=rows,
        similar="<h2>Similar suppliers</h2><div class='minis'>" + "".join(supplier_card(o) for o in similar) + "</div>" if similar else "",
        cta=cta(f"Considering {e(c['company'])}?"))
    write_page(f"suppliers/{c['slug']}.html",
               f"{c['company']}: Ingredient Supplier{' | ' + city if city else ''} | Dean Group", description, ld, body)


# ---------- category pages ----------
def build_category(cat, data, cat_list, notes):
    companies = data["companies"]
    listed = data["categories"][cat]
    members = sorted([c for c in companies if cat in c["cats"]], key=lambda c: c["company"].lower())
    name = title(cat)
    ld = {"@context": "https://schema.org", "@type": "ItemList", "name": f"{name} suppliers",
          "numberOfItems": len(listed),
          "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": c["company"],
                               "url": f"{BASE}/suppliers/{c['slug']}"} for i, c in enumerate(members)]}
    note = notes.get(cat)
    guide = ""  # categories without a note simply have no guidance box
    if note:
        guide = template("guide.html").substitute(
            byline="Dean Group guide" if note["status"] == "approved" else "Dean Group guide · DRAFT, not yet reviewed",
            intro="".join(f"<p>{e(p)}</p>" for p in note["intro"]),
            questions="".join(f"<li>{e(q)}</li>" for q in note["questions"]))
    rows = "".join(
        f"""<tr><td><a href="{UP}suppliers/{c['slug']}.html"><b>{e(c['company'])}</b></a></td><td>{e(c['city_state_zip'])}</td><td>{'<a href="mailto:' + e(c['email']) + '">Email</a>' if c['email'] else ''}</td></tr>"""
        for c in members)
    body = template("category.html").substitute(
        up=UP, name=e(name), listed_count=len(listed), member_count=len(members), updated=UPDATED,
        guide=guide, rows=rows,
        cta=cta(f"Sourcing {name.lower()}?"),
        related="".join(category_tag(x) for x in cat_list if x != cat))
    if note:
        page_title = f"{name} Suppliers: Directory & Sourcing Guide | Dean Group"
        description = f"Find {name.lower()} suppliers, with contact details and a food scientist's guide to what to ask before you buy."
    else:
        page_title = f"{name} Suppliers | Dean Group"
        description = f"Find {name.lower()} suppliers, with contact details, in the Dean Group Supplier Directory."
    write_page(f"categories/{slug(cat)}.html", page_title, description, ld, body)


def build_category_index(data, cat_list):
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Ingredient supplier categories"}
    cards = "".join(
        f"<a class='mini' href='{UP}categories/{slug(c)}.html'><b>{e(title(c))}</b><span>{len(data['categories'][c])} suppliers</span></a>"
        for c in cat_list)
    body = template("categories.html").substitute(up=UP, cards=cards)
    write_page("categories/index.html", "Ingredient Supplier Categories | Dean Group",
               "Browse ingredient suppliers by category.", ld, body)


# ---------- search page ----------
def search_card(c):
    """One supplier card. All details are in the HTML; search.js adds the star and copy buttons."""
    rows = ""
    if c["website"]:
        shown = re.sub(r"^https?://|/$", "", c["website"])
        rows += f'<div class="row"><span class="lbl">Website</span><a data-f="website" href="{e(full_url(c["website"]))}" rel="nofollow noopener" target="_blank">{e(shown)}</a></div>\n'
    if c["contact"]:
        rows += f'<div class="row"><span class="lbl">Contact</span><span class="s" data-f="contact">{e(c["contact"])}</span></div>\n'
    if c["email"]:
        rows += f'<div class="row"><span class="lbl">Email</span><a data-f="email" href="mailto:{e(c["email"])}">{e(c["email"])}</a></div>\n'
    if c["street"]:
        rows += f'<div class="row"><span class="lbl">Address</span><span class="s" data-f="street">{e(c["street"])}</span></div>\n'
    if not c["email"] and not c["website"]:
        rows += '<div class="incomplete">Contact details were not provided.</div>\n'
    city = c["city_state_zip"]
    tags = f'<div class="tags">{"".join(category_tag(x, up="") for x in c["cats"])}</div>\n' if c["cats"] else ""
    return (f'<article class="card" data-state="{e(c["state"])}" data-cats="{" ".join(slug(x) for x in c["cats"])}"{"" if city else " data-noloc=1"}>\n'
            f'<h3><a href="suppliers/{c["slug"]}.html">{e(c["company"])}</a></h3>\n'
            f'<div class="loc">{e(city) or "Location not listed"}</div>\n'
            f'{tags}{rows}</article>')


def build_search(data, cat_list):
    companies = sorted(data["companies"], key=lambda c: c["company"].lower())
    states = sorted({c["state"] for c in companies if c["state"]})
    ld = {"@context": "https://schema.org", "@type": "WebSite",
          "name": "Dean Group Ingredient Supplier Directory", "url": f"{BASE}/"}
    body = template("search.html").substitute(
        total=len(companies),
        state_options="".join(f'<option value="{e(s)}">{e(STATE_LABELS.get(s, s))}</option>' for s in states),
        popular=" ".join(f'<a class="chip" href="categories/{slug(c)}.html" data-cat="{slug(c)}">{e(title(c))}</a>' for c in POPULAR),
        category_filters="".join(
            f'<label class="cat"><span><input type="checkbox" value="{slug(c)}" data-label="{e(title(c))}"> {e(title(c))}</span>'
            f'<span class="n">{sum(1 for x in companies if c in x["cats"])}</span></label>' for c in cat_list),
        cta=cta("Need help sourcing?"),
        synonyms=json.dumps(load_synonyms(data), ensure_ascii=False).replace("</", "<\\/"),
        cards="\n".join(search_card(c) for c in companies))
    write_page("index.html", "Ingredient Supplier Directory | Dean Group",
               "Search ingredient suppliers, distributors and co-packers by name, category or location.", ld, body)


def build_sitemap(data, cat_list):
    urls = ["", "categories/"] + [f"categories/{slug(c)}" for c in cat_list] + [f"suppliers/{c['slug']}" for c in data["companies"]]
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{BASE}/{u}</loc></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")


def main():
    data = load_data()
    cat_list = sorted(data["categories"])
    if OUT.exists():
        shutil.rmtree(OUT)  # dist/ is generated only; start clean so removed listings don't linger
    OUT.mkdir()
    for c in data["companies"]:
        build_supplier(c, data["companies"])
    notes = load_notes(data)
    for cat in cat_list:
        build_category(cat, data, cat_list, notes)
    build_category_index(data, cat_list)
    build_search(data, cat_list)
    build_sitemap(data, cat_list)
    for f in STATIC.iterdir():
        shutil.copy(f, OUT / f.name)
    print("pages:", len(list(OUT.rglob("*.html"))), "| guidance notes:",
          sum(n["status"] == "approved" for n in notes.values()), "approved,",
          sum(n["status"] == "draft" for n in notes.values()), "draft")


if __name__ == "__main__":
    main()
