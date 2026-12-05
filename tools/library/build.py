#!/usr/bin/env python3
"""Build the Suryavamshi Solar Library (suryavamshi.com/library/).

The library is plain static HTML like the rest of the site. Articles and the
glossary are written in Markdown under tools/library/ and this script turns
them into pages in /library/, reusing the header, menu, footer and settings
panel of an existing guide page so the library always matches the site.

Run from the repository root after editing any article or glossary entry:

    python3 tools/library/build.py

Needs Python 3.9+ with the "markdown" and "PyYAML" packages
(pip install markdown pyyaml). Commit the generated files in /library/.

Link to another page inside an article with [[target]] or [[target|text]]:
  [[net-metering]]        another library article (by file name)
  [[g:inverter|inverters]] a glossary term (by its id in glossary.yml)
  [[guide:pm-surya-ghar]] one of the existing guides (see GUIDES below)
The build stops with an error if a link target does not exist.
"""
import datetime as dt
import html
import json
import math
import re
import sys
from pathlib import Path

import markdown
import yaml

ROOT = Path(__file__).resolve().parents[2]
SRC = Path(__file__).resolve().parent
OUT = ROOT / "library"
SITE = "https://suryavamshi.com"
TEMPLATE = ROOT / "on-grid-vs-hybrid-solar-kerala.html"
CSS_VER = "1.0"
JS_VER = "1.0"

# Existing in-depth guides on the site, so library articles can link to them
# and the library search finds them too.
GUIDES = {
    "pm-surya-ghar": ("pm-surya-ghar-subsidy-kerala.html", "PM Surya Ghar subsidy in Kerala",
                      "How the up to ₹78,000 central subsidy for home solar works: amounts, eligibility and the steps to claim it.", "policy"),
    "kseb-feasibility": ("kseb-solar-feasibility-check.html", "KSEB solar feasibility check",
                         "How KSEB checks whether your local transformer has room for more rooftop solar, and how to look it up on the reCap portal.", "policy"),
    "3kw": ("3kw-solar-system-kerala.html", "3 kW solar system for Kerala homes",
            "Panels, generation and indicative price of a 3 kW home system, the most common size in Kerala.", "design"),
    "5kw": ("5kw-solar-system-kerala.html", "5 kW solar system for Kerala homes",
            "A 5 kW system for bigger bills and homes with air conditioning: panels, generation and indicative price.", "design"),
    "8kw": ("8kw-solar-system-kerala.html", "8 kW three-phase solar system",
            "A three-phase system for large homes and small offices: equipment, generation and indicative price.", "design"),
    "on-grid-vs-hybrid": ("on-grid-vs-hybrid-solar-kerala.html", "On-grid vs hybrid solar",
                          "Side-by-side comparison of on-grid, hybrid and off-grid systems for Kerala homes, and how to choose.", "design"),
    "monsoon": ("solar-panels-monsoon-kerala.html", "Solar panels in Kerala's monsoon",
                "What happens to solar generation from June to September, and why panels keep producing under cloud.", "care"),
    "calculator": ("calculator.html", "Solar calculator",
                   "Estimate the system size for your home from your monthly KSEB bill or units.", "design"),
    "equipment": ("equipment.html", "Equipment we install",
                  "The panels, inverters, structures and protection gear Suryavamshi uses, with specifications.", "equipment"),
    "contact": ("contact.html", "Request a free site assessment",
                "Book a free visit from a Suryavamshi solar specialist to check your roof and size your system.", "design"),
}

LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")


def die(msg):
    print("ERROR:", msg, file=sys.stderr)
    sys.exit(1)


def esc(s):
    return html.escape(str(s), quote=True)


def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s


# ---------------------------------------------------------------------------
# Load content
# ---------------------------------------------------------------------------
def load_frontmatter(path):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        die(f"{path.name}: missing front matter")
    _, fm, body = text.split("---\n", 2)
    meta = yaml.safe_load(fm) or {}
    return meta, body.strip() + "\n"


site_cfg = yaml.safe_load((SRC / "library.yml").read_text(encoding="utf-8"))
CATS = {c["id"]: c for c in site_cfg["categories"]}
REVIEWED = str(site_cfg["reviewed"])

articles = []
for p in sorted((SRC / "articles").glob("*.md")):
    meta, body = load_frontmatter(p)
    meta["slug"] = p.stem
    meta["body"] = body
    for key in ("title", "summary", "category"):
        if not meta.get(key):
            die(f"{p.name}: missing '{key}'")
    if meta["category"] not in CATS:
        die(f"{p.name}: unknown category {meta['category']}")
    articles.append(meta)
ART = {a["slug"]: a for a in articles}

glossary = yaml.safe_load((SRC / "glossary.yml").read_text(encoding="utf-8"))
for g in glossary:
    g.setdefault("id", slugify(g["term"]))
glossary.sort(key=lambda g: g["term"].lower())
GLO = {g["id"]: g for g in glossary}
if len(GLO) != len(glossary):
    die("duplicate glossary ids")


# ---------------------------------------------------------------------------
# Link resolution. `base` is the path prefix from the current page to the
# library folder: "" for pages inside /library/, "library/" from the root.
# ---------------------------------------------------------------------------
def resolve(target, base):
    """Return (href, title, preview text, kind) for a [[target]]."""
    t = target.strip()
    up = "" if base == "library/" else "../"
    if t.startswith("g:"):
        g = GLO.get(t[2:])
        if not g:
            die(f"unknown glossary term [[{t}]]")
        return f"{base}glossary.html#{g['id']}", g["term"], g["def"], "Glossary"
    if t.startswith("guide:"):
        gd = GUIDES.get(t[6:])
        if not gd:
            die(f"unknown guide [[{t}]]")
        return f"{up}{gd[0]}", gd[1], gd[2], "Guide"
    a = ART.get(t)
    if not a:
        die(f"unknown article [[{t}]]")
    return f"{base}{a['slug']}.html", a["title"], a["summary"], CATS[a["category"]]["name"]


def wikilinks(md_text, base, seen=None):
    def rep(m):
        href, title, prev, kind = resolve(m.group(1), base)
        label = m.group(2) or title
        if seen is not None:
            seen.add(m.group(1).strip())
        return (f'<a class="wl" href="{esc(href)}" data-pt="{esc(title)}" '
                f'data-pk="{esc(kind)}" data-pv="{esc(prev)}">{esc(label)}</a>')
    return LINK_RE.sub(rep, md_text)


def inline_md(text, base):
    """Render one line of Markdown (for infobox values, glossary definitions)."""
    out = markdown.markdown(wikilinks(text, base))
    return re.sub(r"^<p>(.*)</p>$", r"\1", out.strip(), flags=re.S)


# ---------------------------------------------------------------------------
# Site chrome from the template guide page
# ---------------------------------------------------------------------------
tpl = TEMPLATE.read_text(encoding="utf-8")
head_end = tpl.index("</head>")
main_start = tpl.index("<main")
main_end = tpl.index("</main>") + len("</main>")
TPL_HEAD = tpl[:head_end]
TPL_PRE = tpl[head_end:main_start]
TPL_POST = tpl[main_end:]

SKIP = ("#", "http:", "https:", "mailto:", "tel:", "data:", "/", "javascript:", "//")


def relink(markup, prefix):
    """Make the template's relative links work from a page `prefix` deep."""
    if not prefix:
        return markup

    def rep(m):
        attr, val = m.group(1), m.group(2)
        if val.startswith(SKIP) or val == "":
            return m.group(0)
        if val == "./":
            val = prefix
        elif val.startswith("./"):
            val = prefix + val[2:]
        else:
            val = prefix + val
        return f'{attr}="{val}"'
    return re.sub(r'\b(href|src)="([^"]*)"', rep, markup)


def build_head(title, desc, path, jsonld):
    h = TPL_HEAD
    url = f"{SITE}/{path}"
    h = re.sub(r"<title>.*?</title>", f"<title>{esc(title)}</title>", h, flags=re.S)
    h = re.sub(r'(<meta name="description" content=")[^"]*(">)', lambda m: m.group(1) + esc(desc) + m.group(2), h)
    h = re.sub(r'(<link rel="canonical" href=")[^"]*(">)', lambda m: m.group(1) + url + m.group(2), h)
    for prop in ("og:url", "twitter:url"):
        h = re.sub(rf'(<meta (?:property|name)="{prop}" content=")[^"]*(">)', lambda m: m.group(1) + url + m.group(2), h)
    for prop in ("og:title", "twitter:title"):
        h = re.sub(rf'(<meta (?:property|name)="{prop}" content=")[^"]*(">)', lambda m: m.group(1) + esc(title) + m.group(2), h)
    for prop in ("og:description", "twitter:description"):
        h = re.sub(rf'(<meta (?:property|name)="{prop}" content=")[^"]*(">)', lambda m: m.group(1) + esc(desc) + m.group(2), h)
    h = h.replace('<meta property="og:type" content="website">', '<meta property="og:type" content="article">' if path.endswith(".html") and "glossary" not in path else '<meta property="og:type" content="website">')
    # Library pages have no photo hero, so the hero image preload is not needed
    h = re.sub(r'\s*<link rel="preload" as="image"[^>]*>', "", h)
    h = re.sub(r'\s*<script type="application/ld\+json">.*?</script>', "", h, flags=re.S)
    h = re.sub(r'(<link rel="stylesheet" href="css/seo-pages.css[^"]*">)',
               r'\1\n  <link rel="stylesheet" href="css/library.css?v=' + CSS_VER + '">', h)
    if "css/library.css" not in h:
        die("template: could not find the seo-pages.css link to add library.css after")
    h += ('  <script type="application/ld+json">\n'
          + json.dumps(jsonld, ensure_ascii=False, indent=2) + "\n  </script>\n")
    return h


def build_pre():
    pre = TPL_PRE
    # mark the Solar Library menu item as the current section
    pre = pre.replace('<a href="library/" class="nav-item-link">', '<a href="library/" class="nav-item-link current" aria-current="page">', 1)
    if 'href="library/"' not in pre:
        die("template: the header has no Solar Library link (run the sitewide nav update first)")
    return pre


def build_post():
    post = TPL_POST
    post = post.replace('<script src="js/app.js', f'<script src="js/library.js?v={JS_VER}"></script>\n  <script src="js/app.js', 1)
    return post


def page(path, title, desc, jsonld, main_html):
    depth = path.count("/")
    prefix = "../" * depth
    out = (relink(build_head(title, desc, path, jsonld), prefix)
           + relink(build_pre(), prefix)
           + main_html
           + relink(build_post(), prefix))
    dest = ROOT / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(out, encoding="utf-8")


ORG = {"@id": f"{SITE}/#organization"}


def crumbs_ld(items):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(items)]}


def fmt_date(d):
    d = dt.date.fromisoformat(d)
    return f"{d.day} {d.strftime('%B %Y')}"


def search_box(action, size="", placeholder="Search the Solar Library"):
    return f'''<form class="lib-search {size}" role="search" action="{action}" method="get">
          <label class="sr-only" for="libq{size}">Search the Solar Library</label>
          <svg class="ic" aria-hidden="true"><use href="#lib-search"/></svg>
          <input id="libq{size}" name="q" type="search" placeholder="{esc(placeholder)}" autocomplete="off" spellcheck="false" data-lib-search>
          <kbd aria-hidden="true">/</kbd>
          <button class="btn btn-sun" type="submit">Search</button>
          <div class="lib-suggest" role="listbox" hidden></div>
        </form>'''


# A magnifier icon is not in the site sprite, so library pages add their own
SPRITE = '''<svg width="0" height="0" style="position:absolute" aria-hidden="true">
    <symbol id="lib-search" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" d="M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15Zm5.3-2.2L21 21"/></symbol>
    <symbol id="lib-book" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15Zm0 15A2.5 2.5 0 0 0 6.5 23H20v-5"/></symbol>
    <symbol id="lib-dice" viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="17" height="17" rx="4" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="8.5" cy="8.5" r="1.4" fill="currentColor"/><circle cx="15.5" cy="15.5" r="1.4" fill="currentColor"/><circle cx="12" cy="12" r="1.4" fill="currentColor"/></symbol>
    <symbol id="lib-bulb" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="M9 18h6m-5 3h4M12 3a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.4 1.1 2.2h5c0-.8.4-1.6 1.1-2.2A6 6 0 0 0 12 3Z"/></symbol>
    <symbol id="lib-list" viewBox="0 0 24 24"><path fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" d="M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01"/></symbol>
  </svg>'''


# ---------------------------------------------------------------------------
# Articles
# ---------------------------------------------------------------------------
MD_EXT = ["tables", "attr_list", "sane_lists", "md_in_html"]


def render_body(a):
    seen = set()
    text = wikilinks(a["body"], "", seen)
    body = markdown.markdown(text, extensions=MD_EXT, output_format="html")
    toc = []

    def h2(m):
        inner = m.group(1)
        plain = re.sub(r"<[^>]+>", "", inner)
        hid = slugify(plain)
        toc.append((hid, plain))
        return f'<h2 id="{hid}">{inner}</h2>'
    body = re.sub(r"<h2>(.*?)</h2>", h2, body)
    body = re.sub(r"<h3>(.*?)</h3>", lambda m: f'<h3 id="{slugify(re.sub(r"<[^>]+>", "", m.group(1)))}">{m.group(1)}</h3>', body)
    # tables scroll sideways on phones instead of widening the page
    body = body.replace("<table>", '<div class="lib-table"><table>').replace("</table>", "</table></div>")
    # notes: a paragraph that starts with "Note:" becomes a callout
    body = re.sub(r"<p><strong>(Note|Kerala|Good to know|Watch out):</strong>(.*?)</p>",
                  lambda m: f'<aside class="lib-note" data-kind="{slugify(m.group(1))}"><strong>{m.group(1)}</strong><p>{m.group(2).strip()}</p></aside>', body, flags=re.S)
    words = len(re.sub(r"<[^>]+>", " ", body).split())
    return body, toc, words, seen


def article_page(a, idx_in_cat, cat_list):
    cat = CATS[a["category"]]
    body, toc, words, seen = render_body(a)
    a["_words"] = words
    mins = max(2, math.ceil(words / 200))
    path = f"library/{a['slug']}.html"
    url = f"{SITE}/{path}"

    facts = "".join(f"<div><dt>{esc(k)}</dt><dd>{inline_md(str(v), '')}</dd></div>" for f in a.get("facts", []) for k, v in f.items())
    infobox = f'''<aside class="lib-infobox card" aria-labelledby="ib-{a['slug']}">
            <div class="ib-head"><span class="ib-ic" aria-hidden="true"><svg class="ic"><use href="#{cat['icon']}"/></svg></span><h2 id="ib-{a['slug']}">{esc(a.get('infobox_title', a['title']))}</h2></div>
            <dl>{facts}</dl>
          </aside>''' if facts else ""

    faqs = a.get("faq", [])
    if faqs:
        toc.append(("faq", "Frequently asked questions"))
    toc_html = "".join(f'<li><a href="#{hid}">{esc(t)}</a></li>' for hid, t in toc)
    answer_html = (f'''<section class="lib-answer" aria-labelledby="quick-answer">
          <span class="eyebrow">Quick answer</span>
          <h2 id="quick-answer">{esc(a["question"])}</h2>
          <p>{esc(a["answer"])}</p>
        </section>''') if a.get("answer") else ""
    faq_html = ""
    if faqs:
        items = "".join(f'<div class="lib-faq-item"><h3>{esc(f["q"])}</h3><p>{esc(f["a"])}</p></div>' for f in faqs)
        faq_html = f'''<section class="lib-faq" aria-labelledby="faq">
          <h2 id="faq">Frequently asked questions</h2>
          {items}
        </section>'''
    reviewer = site_cfg.get("reviewer") or {}
    reviewed_line = f"Reviewed by {esc(reviewer['name'])}, {esc(reviewer['role'])}, on {fmt_date(REVIEWED)}" if reviewer.get("name") else f"Reviewed {fmt_date(REVIEWED)}"
    toc_block = f'''<nav class="lib-toc" aria-label="Contents">
            <details open><summary><svg class="ic" aria-hidden="true"><use href="#lib-list"/></svg>Contents</summary>
              <ol>{toc_html}</ol>
            </details>
          </nav>''' if toc else ""

    see = []
    for t in a.get("see_also", []):
        href, title, prev, kind = resolve(t, "")
        see.append(f'<a class="card lib-card" href="{esc(href)}"><span class="lc-k">{esc(kind)}</span><strong>{esc(title)}</strong><span>{esc(prev)}</span></a>')
    see_html = f'''<section class="lib-see" aria-labelledby="see-also">
            <h2 id="see-also">See also</h2>
            <div class="lib-cards">{"".join(see)}</div>
          </section>''' if see else ""

    refs = a.get("sources", [])
    refs_html = ""
    if refs:
        items = "".join(f'<li><a href="{esc(r["url"])}" target="_blank" rel="noopener">{esc(r["title"])}<svg class="ic" aria-hidden="true"><use href="#i-ext"/></svg></a>{(" — " + esc(r["note"])) if r.get("note") else ""}</li>' for r in refs)
        refs_html = f'''<section class="lib-refs" aria-labelledby="sources">
            <h2 id="sources">Sources</h2>
            <ol>{items}</ol>
          </section>'''

    # previous / next within the category
    pos = cat_list.index(a)
    prev_a = cat_list[pos - 1] if pos > 0 else None
    next_a = cat_list[pos + 1] if pos + 1 < len(cat_list) else None
    pn = '<nav class="lib-pn" aria-label="More in this topic">'
    pn += (f'<a class="card" href="{prev_a["slug"]}.html"><span>Previous in {esc(cat["name"])}</span><strong>{esc(prev_a["title"])}</strong></a>' if prev_a else "<span></span>")
    pn += (f'<a class="card nx" href="{next_a["slug"]}.html"><span>Next in {esc(cat["name"])}</span><strong>{esc(next_a["title"])}</strong></a>' if next_a else "<span></span>")
    pn += "</nav>"

    audience = a.get("audience", "Homes")
    main = f'''<main class="lib lib-article" data-lib-base="">
    {SPRITE}
    <header class="lib-hero lib-hero-sm">
      <div class="lib-hero-sun" aria-hidden="true"></div>
      <div class="wrap">
        <nav class="crumbs" aria-label="Breadcrumb"><a href="../">Home</a><span aria-hidden="true">/</span><a href="./">Solar Library</a><span aria-hidden="true">/</span><a href="./#{cat['id']}">{esc(cat['name'])}</a></nav>
        <h1>{esc(a['title'])}</h1>
        <p class="lede">{esc(a['summary'])}</p>
        <ul class="lib-meta" aria-label="About this article">
          <li><svg class="ic" aria-hidden="true"><use href="#i-clock"/></svg>{mins} min read</li>
          <li><svg class="ic" aria-hidden="true"><use href="#i-home"/></svg>For {esc(audience)}</li>
          <li><svg class="ic" aria-hidden="true"><use href="#i-checkc"/></svg>{reviewed_line}</li>
        </ul>
      </div>
    </header>

    <div class="wrap lib-layout">
      <div class="lib-rail-l">
        {toc_block}
        {search_box("./", "sm", "Search articles and terms")}
      </div>
      {infobox}
      <article class="lib-prose" id="article">
        {answer_html}
        {body}
        {faq_html}
        <aside class="lib-disclaimer">General information from the <a href="about.html">Solar Library</a>, written by Suryavamshi Solar Projects LLP and last reviewed {fmt_date(REVIEWED)}. Rules, subsidies and prices change, and every roof is different. Final system capacity may vary based on location, roof orientation, shading, equipment efficiency, roof area and site conditions.</aside>
        {see_html}
        {refs_html}
        {pn}
      </article>
      <aside class="lib-rail-r" aria-label="Plan your solar">
        <div class="card lib-cta">
          <span class="eyebrow">Planning solar?</span>
          <p class="lib-cta-t">Estimate your solar requirement in a minute.</p>
          <a class="btn btn-sun btn-block" href="../calculator.html"><svg class="ic"><use href="#i-calc"/></svg>Calculate my solar requirement</a>
          <a class="btn btn-line btn-block" href="../contact.html"><svg class="ic"><use href="#i-clip"/></svg>Request free site assessment</a>
          <p class="fine">Or call <a href="tel:+919061626868">+91 9061626868</a></p>
        </div>
      </aside>
    </div>

    <section class="lib-band">
      <div class="wrap">
        <div>
          <span class="eyebrow">Keep exploring</span>
          <p class="lib-band-t">{len(articles)} articles and {len(glossary)} terms on home and business solar.</p>
        </div>
        <div class="lib-band-a">
          <a class="btn btn-sun" href="./"><svg class="ic" aria-hidden="true"><use href="#lib-book"/></svg>Browse the library</a>
          <button class="btn btn-line" type="button" data-lib-random><svg class="ic" aria-hidden="true"><use href="#lib-dice"/></svg>Random article</button>
        </div>
      </div>
    </section>
  </main>'''

    person = ({"@type": "Person", "name": reviewer["name"], "jobTitle": reviewer["role"], "worksFor": ORG}
              if reviewer.get("name") else ORG)
    graph = [
        {"@type": "WebPage", "@id": url + "#webpage", "url": url, "name": a.get("seo_title") or a["title"],
         "description": a.get("description") or a["summary"], "inLanguage": "en-IN",
         "isPartOf": {"@id": f"{SITE}/#website"}, "lastReviewed": REVIEWED, "reviewedBy": person,
         "breadcrumb": {"@id": url + "#breadcrumb"}, "mainEntity": {"@id": url + "#article"},
         "speakable": {"@type": "SpeakableSpecification", "cssSelector": [".lib-answer h2", ".lib-answer p"]}},
        {"@type": "Article", "@id": url + "#article", "headline": a["title"], "description": a.get("answer") or a["summary"],
         "abstract": a["summary"], "url": url, "mainEntityOfPage": {"@id": url + "#webpage"}, "inLanguage": "en-IN",
         "datePublished": REVIEWED, "dateModified": REVIEWED, "wordCount": words,
         "isPartOf": {"@id": f"{SITE}/library/#collection"}, "publisher": ORG, "author": ORG,
         "image": f"{SITE}/assets/images/og-share.jpg", "articleSection": cat["name"],
         "keywords": ", ".join([a["title"]] + a.get("aliases", [])),
         "about": {"@type": "Thing", "name": a["title"]},
         "audience": {"@type": "Audience", "audienceType": audience, "geographicArea": {"@type": "State", "name": "Kerala, India"}},
         **({"citation": [{"@type": "CreativeWork", "name": r["title"], "url": r["url"]} for r in refs]} if refs else {})},
        {**crumbs_ld([("Home", f"{SITE}/"), ("Solar Library", f"{SITE}/library/"), (cat["name"], f"{SITE}/library/#{cat['id']}"), (a["title"], url)]), "@id": url + "#breadcrumb"},
    ]
    qas = ([{"q": a["question"], "a": a["answer"]}] if a.get("answer") else []) + faqs
    if qas:
        graph.append({"@type": "FAQPage", "@id": url + "#faq", "url": url, "isPartOf": {"@id": url + "#webpage"},
                      "mainEntity": [{"@type": "Question", "name": x["q"], "acceptedAnswer": {"@type": "Answer", "text": x["a"]}} for x in qas]})
    ld = {"@context": "https://schema.org", "@graph": graph}
    title = a.get("seo_title") or f"{a['title']} | Solar Library | Suryavamshi"
    page(path, title, a.get("description") or a["summary"], ld, main)


# ---------------------------------------------------------------------------
# Search index (also used for hover previews of search results)
# ---------------------------------------------------------------------------
def build_index():
    idx = []
    for a in articles:
        idx.append({"t": a["title"], "u": f"{a['slug']}.html", "s": a["summary"], "c": CATS[a["category"]]["name"],
                    "k": "Article", "a": " ".join(a.get("aliases", []))})
    for key, (file, title, summ, cat) in GUIDES.items():
        if key == "contact":
            continue
        idx.append({"t": title, "u": f"../{file}", "s": summ, "c": CATS[cat]["name"], "k": "Guide" if key not in ("calculator",) else "Tool", "a": ""})
    for g in glossary:
        idx.append({"t": g["term"], "u": f"glossary.html#{g['id']}", "s": re.sub(r"\[\[([^\]|]+)\|?([^\]]*)\]\]", lambda m: m.group(2) or resolve(m.group(1), "")[1], g["def"]),
                    "c": "Glossary", "k": "Term", "a": " ".join(g.get("aka", []))})
    return idx


# ---------------------------------------------------------------------------
# Hub page /library/
# ---------------------------------------------------------------------------
def hub_page(by_cat, idx):
    today_pick = None  # chosen in the browser so it changes daily without a rebuild
    portals = []
    for c in site_cfg["categories"]:
        items = by_cat.get(c["id"], [])
        guides = [(k, g) for k, g in GUIDES.items() if g[3] == c["id"] and k not in ("contact",)]
        lis = "".join(f'<li><a class="wl" href="{a["slug"]}.html" data-pt="{esc(a["title"])}" data-pk="Article" data-pv="{esc(a["summary"])}">{esc(a["title"])}</a></li>' for a in items)
        lis += "".join(f'<li><a class="wl" href="../{g[0]}" data-pt="{esc(g[1])}" data-pk="Guide" data-pv="{esc(g[2])}">{esc(g[1])}</a><span class="tag">{"Tool" if k == "calculator" else "Guide"}</span></li>' for k, g in guides)
        portals.append(f'''<section class="card lib-portal" id="{c['id']}" aria-labelledby="h-{c['id']}">
          <div class="lp-head"><span class="lp-ic" aria-hidden="true"><svg class="ic"><use href="#{c['icon']}"/></svg></span>
            <div><h3 id="h-{c['id']}">{esc(c['name'])}</h3><p>{esc(c['blurb'])}</p></div></div>
          <ul>{lis}</ul>
        </section>''')

    paths = []
    for pth in site_cfg["paths"]:
        steps = []
        for i, t in enumerate(pth["steps"]):
            href, title, prev, kind = resolve(t, "")
            steps.append(f'<li><a class="wl" href="{esc(href)}" data-pt="{esc(title)}" data-pk="{esc(kind)}" data-pv="{esc(prev)}"><b>{i + 1:02d}</b><span>{esc(title)}</span></a></li>')
        paths.append(f'''<div class="card lib-path">
          <span class="eyebrow">{esc(pth['eyebrow'])}</span>
          <h3>{esc(pth['title'])}</h3>
          <p>{esc(pth['blurb'])}</p>
          <ol>{"".join(steps)}</ol>
        </div>''')

    dyk = [{"t": a["dyk"], "u": f"{a['slug']}.html", "n": a["title"]} for a in articles if a.get("dyk")]
    featured = [{"t": a["title"], "u": f"{a['slug']}.html", "s": a["summary"], "c": CATS[a["category"]]["name"]} for a in articles if a.get("featured")]
    letters = sorted({g["term"][0].upper() for g in glossary})

    main = f'''<main class="lib lib-hub" data-lib-base="">
    {SPRITE}
    <header class="lib-hero">
      <div class="lib-hero-sun" aria-hidden="true"></div>
      <div class="wrap">
        <nav class="crumbs" aria-label="Breadcrumb"><a href="../">Home</a><span aria-hidden="true">/</span><span aria-current="page">Solar Library</span></nav>
        <span class="eyebrow on-dark"><svg class="ic" aria-hidden="true"><use href="#lib-book"/></svg>The Solar Library</span>
        <h1>Everything about solar, <span class="sun">explained plainly.</span></h1>
        <p class="lede">A free encyclopedia of rooftop solar for homes and businesses in India, with a focus on Kerala. How panels work, which system to choose, what the rules say, and what it really costs.</p>
        {search_box("./", "lg", "Search solar topics")}
        <div class="lib-pop-hero"><span>Popular:</span>{"".join(f'<a href="{esc(resolve(t, "")[0])}">{esc(l)}</a>' for t, l in site_cfg["popular"])}</div>
        <ul class="lib-stats" aria-label="In the library">
          <li><b>{len(articles)}</b> articles</li>
          <li><b>{len([k for k in GUIDES if k not in ("contact",)])}</b> in-depth guides and tools</li>
          <li><b>{len(glossary)}</b> glossary terms</li>
          <li><button type="button" class="lib-rand" data-lib-random><svg class="ic" aria-hidden="true"><use href="#lib-dice"/></svg>Random article</button></li>
        </ul>
      </div>
    </header>

    <section class="section lib-results-sec" id="results" hidden aria-live="polite">
      <div class="wrap">
        <div class="lib-results-head"><h2 id="results-title">Results</h2><button class="btn btn-line" type="button" data-lib-clear>Clear search</button></div>
        <div class="lib-results"></div>
      </div>
    </section>

    <section class="section lib-today">
      <div class="wrap lib-today-grid">
        <div class="card lib-aotd" data-lib-aotd>
          <span class="eyebrow">Article of the day</span>
          <a class="lib-aotd-link" href="{featured[0]['u']}"><span class="lc-k">{esc(featured[0]['c'])}</span><strong>{esc(featured[0]['t'])}</strong><span>{esc(featured[0]['s'])}</span></a>
          <a class="btn btn-sun" href="{featured[0]['u']}">Read the article<svg class="ic"><use href="#i-arrow"/></svg></a>
        </div>
        <div class="card lib-dyk">
          <span class="eyebrow"><svg class="ic" aria-hidden="true"><use href="#lib-bulb"/></svg>Did you know…</span>
          <ul data-lib-dyk>{"".join(f'<li>…{esc(d["t"])} <a href="{d["u"]}">Read more</a></li>' for d in dyk[:4])}</ul>
          <button class="btn btn-line" type="button" data-lib-more-dyk>Show me more facts</button>
        </div>
      </div>
    </section>

    <section class="section alt lib-paths-sec">
      <div class="wrap">
        <div class="section-head"><span class="eyebrow">Start here</span><h2>Pick a reading path.</h2><p class="lib-sub">Short, ordered reading lists that take you from zero to a confident decision.</p></div>
        <div class="lib-paths">{"".join(paths)}</div>
      </div>
    </section>

    <section class="section lib-portals-sec" id="topics">
      <div class="wrap">
        <div class="section-head"><span class="eyebrow">Browse by topic</span><h2>The library, by subject.</h2></div>
        <div class="lib-portals">{"".join(portals)}</div>
      </div>
    </section>

    <section class="section alt lib-glo-teaser">
      <div class="wrap">
        <div class="section-head"><span class="eyebrow">A to Z</span><h2>Solar glossary.</h2><p class="lib-sub">{len(glossary)} terms you will meet in a quote, a KSEB form or an inverter app, each explained in a sentence or two.</p></div>
        <nav class="lib-az" aria-label="Glossary letters">{"".join(f'<a href="glossary.html#letter-{l}">{l}</a>' for l in letters)}</nav>
        <a class="btn btn-sun" href="glossary.html">Open the glossary<svg class="ic"><use href="#i-arrow"/></svg></a>
        <a class="btn btn-line" href="about.html">How the library is written</a>
      </div>
    </section>

    <section class="lib-band">
      <div class="wrap">
        <div>
          <span class="eyebrow">Ready to go solar?</span>
          <p class="lib-band-t">Get a recommended system size for your home, then a free site assessment.</p>
        </div>
        <div class="lib-band-a">
          <a class="btn btn-sun" href="../calculator.html"><svg class="ic"><use href="#i-calc"/></svg>Calculate my solar requirement</a>
          <a class="btn btn-line" href="../contact.html"><svg class="ic"><use href="#i-clip"/></svg>Request free site assessment</a>
        </div>
      </div>
    </section>
  </main>'''
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": f"{SITE}/library/#collection", "url": f"{SITE}/library/",
         "name": "Solar Library", "description": site_cfg["description"], "inLanguage": "en-IN",
         "isPartOf": {"@id": f"{SITE}/#website"}, "publisher": ORG,
         "hasPart": [{"@type": "Article", "headline": a["title"], "url": f"{SITE}/library/{a['slug']}.html"} for a in articles]},
        crumbs_ld([("Home", f"{SITE}/"), ("Solar Library", f"{SITE}/library/")]),
        {"@type": "ItemList", "name": "Solar Library articles", "numberOfItems": len(articles),
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{SITE}/library/{x['slug']}.html", "name": x["title"]}
                             for i, x in enumerate(x for c in site_cfg["categories"] for x in by_cat.get(c["id"], []))]},
        {"@type": "WebSite", "@id": f"{SITE}/#website", "url": f"{SITE}/",
         "potentialAction": {"@type": "SearchAction", "target": f"{SITE}/library/?q={{search_term_string}}", "query-input": "required name=search_term_string"}},
    ]}
    page("library/index.html", site_cfg["seo_title"], site_cfg["description"], ld, main)
    # search index, "did you know" facts and featured articles for js/library.js
    (OUT / "search-index.json").write_text(json.dumps({"idx": idx, "dyk": dyk, "feat": featured, "n": len(articles)}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# ---------------------------------------------------------------------------
# Glossary page
# ---------------------------------------------------------------------------
def glossary_page():
    groups = {}
    for g in glossary:
        groups.setdefault(g["term"][0].upper(), []).append(g)
    sections = []
    for letter, items in groups.items():
        dls = []
        for g in items:
            more = ""
            if g.get("see"):
                href, title, _, _ = resolve(g["see"], "")
                more = f' <a class="g-more" href="{esc(href)}">Read: {esc(title)}</a>'
            aka = f'<span class="g-aka">Also: {esc(", ".join(g["aka"]))}</span>' if g.get("aka") else ""
            dls.append(f'<div class="g-item" id="{g["id"]}"><dt><a class="g-anchor" href="#{g["id"]}" aria-label="Link to {esc(g["term"])}">#</a>{esc(g["term"])}{aka}</dt><dd>{inline_md(g["def"], "")}{more}</dd></div>')
        sections.append(f'<section class="g-letter" id="letter-{letter}" aria-labelledby="gl-{letter}"><h2 id="gl-{letter}">{letter}</h2><dl>{"".join(dls)}</dl></section>')
    letters = list(groups)
    main = f'''<main class="lib lib-glossary" data-lib-base="">
    {SPRITE}
    <header class="lib-hero lib-hero-sm">
      <div class="lib-hero-sun" aria-hidden="true"></div>
      <div class="wrap">
        <nav class="crumbs" aria-label="Breadcrumb"><a href="../">Home</a><span aria-hidden="true">/</span><a href="./">Solar Library</a><span aria-hidden="true">/</span><span aria-current="page">Glossary</span></nav>
        <h1>Solar glossary, <span class="sun">A to Z.</span></h1>
        <p class="lede">{len(glossary)} terms from solar quotes, KSEB forms, inverter apps and spec sheets, each explained in plain words.</p>
        <div class="g-filter"><label class="sr-only" for="gfilter">Filter the glossary</label><svg class="ic" aria-hidden="true"><use href="#lib-search"/></svg><input id="gfilter" type="search" placeholder="Filter terms, e.g. “MPPT”" autocomplete="off" data-g-filter></div>
      </div>
    </header>
    <nav class="lib-az lib-az-sticky" aria-label="Glossary letters"><div class="wrap">{"".join(f'<a href="#letter-{l}">{l}</a>' for l in letters)}</div></nav>
    <div class="wrap lib-glo">
      {"".join(sections)}
      <p class="g-empty" hidden>No terms match. Try the <a href="./">library search</a>.</p>
    </div>
    <section class="lib-band">
      <div class="wrap">
        <div><span class="eyebrow">Keep exploring</span><p class="lib-band-t">Go deeper with {len(articles)} full articles.</p></div>
        <div class="lib-band-a"><a class="btn btn-sun" href="./"><svg class="ic" aria-hidden="true"><use href="#lib-book"/></svg>Browse the library</a><a class="btn btn-line" href="../calculator.html"><svg class="ic"><use href="#i-calc"/></svg>Calculate my solar requirement</a></div>
      </div>
    </section>
  </main>'''
    url = f"{SITE}/library/glossary.html"
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "DefinedTermSet", "@id": url + "#terms", "name": "Solar glossary", "url": url, "inLanguage": "en-IN", "publisher": ORG,
         "hasDefinedTerm": [{"@type": "DefinedTerm", "name": g["term"], "url": f"{url}#{g['id']}",
                             "description": re.sub(r"<[^>]+>", "", inline_md(g["def"], ""))} for g in glossary]},
        crumbs_ld([("Home", f"{SITE}/"), ("Solar Library", f"{SITE}/library/"), ("Glossary", url)]),
    ]}
    page("library/glossary.html", "Solar Glossary A to Z | Solar Library | Suryavamshi",
         f"Plain-English definitions of {len(glossary)} solar terms: kWp, MPPT, net metering, DCR, TOPCon, DoD, performance ratio and more.", ld, main)


# ---------------------------------------------------------------------------
# Related-article links on the existing guide pages (SEO internal linking)
# ---------------------------------------------------------------------------
def guide_links():
    for file, slugs in (site_cfg.get("guide_links") or {}).items():
        path = ROOT / file
        s = path.read_text(encoding="utf-8")
        cards = []
        for t in slugs:
            href, title, prev, kind = resolve(t, "library/")
            cards.append(f'<a class="card lib-card" href="{esc(href)}"><span class="lc-k">{esc(kind)}</span><strong>{esc(title)}</strong><span>{esc(prev)}</span></a>')
        block = ("<!-- SOLAR LIBRARY LINKS:START (generated by tools/library/build.py) -->\n"
                 '    <section class="section lib-related" aria-labelledby="lib-related-h">\n'
                 '      <div class="wrap">\n'
                 '        <div class="section-head"><span class="eyebrow">From the Solar Library</span><h2 id="lib-related-h">Learn more about <span class="serif">solar.</span></h2></div>\n'
                 f'        <div class="lib-cards">{"".join(cards)}</div>\n'
                 f'        <p class="lib-related-more"><a href="library/">Browse all {len(articles)} articles</a> · <a href="library/glossary.html">Solar glossary A to Z</a></p>\n'
                 "      </div>\n    </section>\n    <!-- SOLAR LIBRARY LINKS:END -->")
        if "SOLAR LIBRARY LINKS:START" in s:
            s = re.sub(r"<!-- SOLAR LIBRARY LINKS:START.*?<!-- SOLAR LIBRARY LINKS:END -->", lambda m: block, s, flags=re.S)
        else:
            if s.count("</main>") != 1:
                die(f"{file}: expected one </main>")
            s = s.replace("  </main>", "    " + block + "\n  </main>", 1)
        if "css/library.css" not in s:
            s = re.sub(r'(<link rel="stylesheet" href="css/daylight.css[^"]*">)', r'\1\n  <link rel="stylesheet" href="css/library.css?v=' + CSS_VER + '">', s, count=1)
            if "css/library.css" not in s:
                die(f"{file}: could not add library.css")
        path.write_text(s, encoding="utf-8")


# ---------------------------------------------------------------------------
# About / editorial policy page (trust signals for search engines and AI)
# ---------------------------------------------------------------------------
def about_page():
    reviewer = site_cfg.get("reviewer") or {}
    rev = (f"<p>Articles are reviewed by <strong>{esc(reviewer['name'])}</strong>, {esc(reviewer['role'])} at Suryavamshi Solar Projects LLP.</p>"
           if reviewer.get("name") else "")
    srcs = sorted({(r["title"], r["url"]) for a in articles for r in a.get("sources", [])})
    src_html = "".join(f'<li><a href="{esc(u)}" target="_blank" rel="noopener">{esc(t)}</a></li>' for t, u in srcs)
    main = f"""<main class="lib lib-article lib-about" data-lib-base="">
    {SPRITE}
    <header class="lib-hero lib-hero-sm">
      <div class="lib-hero-sun" aria-hidden="true"></div>
      <div class="wrap">
        <nav class="crumbs" aria-label="Breadcrumb"><a href="../">Home</a><span aria-hidden="true">/</span><a href="./">Solar Library</a><span aria-hidden="true">/</span><span aria-current="page">About</span></nav>
        <h1>About the <span class="sun">Solar Library.</span></h1>
        <p class="lede">Who writes the library, where its facts come from, and how it is kept up to date.</p>
      </div>
    </header>
    <div class="wrap lib-glo">
      <article class="lib-prose">
        <section class="lib-answer"><span class="eyebrow">In short</span><h2 id="what">What is the Solar Library?</h2><p>The Solar Library is a free, plain-English encyclopedia of rooftop solar for homes and businesses in India, with a focus on Kerala. It is written and maintained by Suryavamshi Solar Projects LLP, a rooftop solar installer in Cherthala, Kerala. It has {len(articles)} articles and a glossary of {len(glossary)} terms.</p></section>
        <h2 id="who">Who writes it</h2>
        <p>The library is published by <strong>Suryavamshi Solar Projects LLP</strong>, Door No. 414, Chithira, Muttathiparamb P.O, Cherthala, Kerala 688527. We design and install rooftop solar systems and handle KSEB feasibility, net metering and PM Surya Ghar paperwork for our customers, so the articles draw on that day-to-day work.</p>
        {rev}
        <h2 id="how">How articles are written</h2>
        <ul>
          <li><strong>Plain language first.</strong> Each article opens with a short, direct answer, then explains the detail.</li>
          <li><strong>Sources for rules and numbers.</strong> Government schemes, regulations and policy figures are checked against official or published sources such as MNRE, PIB, KSERC and KSEB, and the sources are listed at the end of each article.</li>
          <li><strong>Our own figures are labelled.</strong> Where we quote prices, generation or warranty terms from our own proposals, the article says so. They are indicative, not guaranteed.</li>
          <li><strong>No promises we can't keep.</strong> We avoid guaranteed-savings and zero-bill claims. Final system capacity and savings depend on location, roof orientation, shading, equipment efficiency, roof area and site conditions.</li>
        </ul>
        <h2 id="updates">How it is kept up to date</h2>
        <p>Every article shows the date it was last reviewed. The whole library was last reviewed on <strong>{fmt_date(REVIEWED)}</strong>. Solar rules, subsidies and prices in India change often, so we review the library when KSERC, KSEB or MNRE issue new rules.</p>
        <h2 id="corrections">Corrections and questions</h2>
        <p>If you spot an error or something out of date, please tell us at <a href="mailto:suryavamshisolarprojects@gmail.com">suryavamshisolarprojects@gmail.com</a> or call <a href="tel:+919061626868">+91 9061626868</a>. For advice on your own home or business, <a href="../contact.html">request a free site assessment</a>.</p>
        <h2 id="reuse">Quoting the library</h2>
        <p>You are welcome to quote short passages and link to articles. Please credit the Suryavamshi Solar Library with a link to the article.</p>
        <h2 id="sources-used">Sources used across the library</h2>
        <ul class="lib-src-list">{src_html}</ul>
      </article>
    </div>
  </main>"""
    url = f"{SITE}/library/about.html"
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "AboutPage", "@id": url + "#webpage", "url": url, "name": "About the Solar Library", "inLanguage": "en-IN",
         "isPartOf": {"@id": f"{SITE}/#website"}, "about": {"@id": f"{SITE}/library/#collection"}, "publisher": ORG, "lastReviewed": REVIEWED},
        crumbs_ld([("Home", f"{SITE}/"), ("Solar Library", f"{SITE}/library/"), ("About", url)]),
    ]}
    page("library/about.html", "About the Solar Library: Sources & Review | Suryavamshi",
         "Who writes the Suryavamshi Solar Library, where its facts come from, how articles are reviewed and kept up to date, and how to report a correction.", ld, main)


# ---------------------------------------------------------------------------
# llms.txt section and llms-full.txt (plain-text copies for AI assistants)
# ---------------------------------------------------------------------------
def plain_links(text):
    def rep(m):
        href, title, _, _ = resolve(m.group(1), "library/")
        label = m.group(2) or title
        return f"[{label}]({SITE}/{href})"
    return LINK_RE.sub(rep, text)


def llms_files(by_cat):
    lines = ["## Solar Library (encyclopedia of rooftop solar)",
             f"- [Solar Library]({SITE}/library/): {site_cfg['description']}",
             f"- [Solar glossary A to Z]({SITE}/library/glossary.html): plain-English definitions of {len(glossary)} solar terms",
             f"- [About the Solar Library]({SITE}/library/about.html): who writes it, sources and review policy",
             f"- [Full text of the Solar Library]({SITE}/llms-full.txt): every article as plain text"]
    for c in site_cfg["categories"]:
        lines.append(f"\n### {c['name']}")
        for a in by_cat.get(c["id"], []):
            lines.append(f"- [{a['title']}]({SITE}/library/{a['slug']}.html): {a.get('answer') or a['summary']}")
    block = "<!-- SOLAR LIBRARY:START -->\n" + "\n".join(lines) + "\n<!-- SOLAR LIBRARY:END -->"
    p = ROOT / "llms.txt"
    s = p.read_text(encoding="utf-8")
    s = re.sub(r"\n## Solar Library \(encyclopedia\)\n(?:- .*\n)+", "\n", s)  # the first hand-written version
    if "<!-- SOLAR LIBRARY:START -->" in s:
        s = re.sub(r"<!-- SOLAR LIBRARY:START -->.*?<!-- SOLAR LIBRARY:END -->", lambda m: block, s, flags=re.S)
    else:
        s = s.replace("\n## Service areas", "\n" + block + "\n\n## Service areas", 1)
    p.write_text(s, encoding="utf-8")

    out = ["# Suryavamshi Solar Library: full text",
           f"> {site_cfg['description']}",
           f"> Published by Suryavamshi Solar Projects LLP, Cherthala, Kerala, India. Phone +91 9061626868. Last reviewed {fmt_date(REVIEWED)}.",
           f"> Source: {SITE}/library/. General information; rules, subsidies and prices change. Final system capacity may vary based on location, roof orientation, shading, equipment efficiency, roof area and site conditions.", ""]
    for c in site_cfg["categories"]:
        for a in by_cat.get(c["id"], []):
            out += ["", "---", "", f"## {a['title']}", f"URL: {SITE}/library/{a['slug']}.html", f"Topic: {c['name']}", f"Last reviewed: {REVIEWED}", ""]
            if a.get("answer"):
                out += [f"**{a['question']}** {a['answer']}", ""]
            for f in a.get("facts", []):
                for k, v in f.items():
                    out.append(f"- {k}: {plain_links(str(v))}")
            out += ["", re.sub(r"^## ", "### ", plain_links(a["body"]).strip(), flags=re.M), ""]
            if a.get("faq"):
                out.append("### Frequently asked questions")
                for f in a["faq"]:
                    out += [f"**{f['q']}** {f['a']}", ""]
            if a.get("sources"):
                out.append("Sources: " + "; ".join(f"{r['title']} ({r['url']})" for r in a["sources"]))
    out += ["", "---", "", "## Glossary", ""]
    for g in glossary:
        d = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", plain_links(g["def"]))
        out.append(f"- **{g['term']}**: {d}")
    (ROOT / "llms-full.txt").write_text("\n".join(out) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Home page section, written between the SOLAR LIBRARY markers in index.html
# ---------------------------------------------------------------------------
HOME_CATS = ["basics", "design", "policy", "business"]


def home_section(by_cat):
    cards = []
    for cid in HOME_CATS:
        c = CATS[cid]
        n = len(by_cat.get(cid, []))
        cards.append(f'''<a class="card" href="library/#{cid}"><span class="lp-ic" aria-hidden="true"><svg class="ic"><use href="#{c['icon']}"/></svg></span><strong>{esc(c['name'])}</strong><span class="d">{esc(c['blurb'])}</span><span class="lc-k">{n} articles</span></a>''')
    chips = "".join(f'<a href="{esc(resolve(t, "library/")[0])}">{esc(l)}</a>' for t, l in site_cfg["popular"])
    sec = f'''    <!-- SOLAR LIBRARY:START -->
    <!-- Generated by tools/library/build.py. Edit there, not here. -->
    <section class="section alt home-lib" id="library-section">
      {SPRITE}
      <div class="wrap">
        <div class="section-head" data-reveal>
          <span class="eyebrow">The Solar Library</span>
          <h2>Curious about solar? <span class="serif">Look it up.</span></h2>
          <p>Our free encyclopedia of rooftop solar for homes and businesses: {len(articles)} plain-English articles and {len(glossary)} glossary terms, from how panels work to net metering, subsidies and payback.</p>
        </div>
        {search_box("library/", "", "Search solar topics")}
        <div class="home-lib-pop"><span>Popular:</span>{chips}</div>
        <div class="home-lib-grid" data-reveal>{"".join(cards)}</div>
        <div class="home-lib-foot">
          <a class="btn btn-sun" href="library/"><svg class="ic" aria-hidden="true"><use href="#lib-book"/></svg>Explore the Solar Library</a>
          <a class="btn btn-line" href="library/glossary.html">Solar glossary A to Z</a>
        </div>
      </div>
    </section>
    <!-- SOLAR LIBRARY:END -->'''
    idx_path = ROOT / "index.html"
    s = idx_path.read_text(encoding="utf-8")
    new, n = re.subn(r"    <!-- SOLAR LIBRARY:START -->.*?<!-- SOLAR LIBRARY:END -->", lambda m: sec, s, flags=re.S)
    if n != 1:
        die("index.html: SOLAR LIBRARY markers not found")
    idx_path.write_text(new, encoding="utf-8")


# ---------------------------------------------------------------------------
def main():
    # clean old generated pages so a renamed article does not linger
    if OUT.exists():
        for f in OUT.glob("*.html"):
            f.unlink()
    by_cat = {}
    for a in articles:
        by_cat.setdefault(a["category"], []).append(a)
    for lst in by_cat.values():
        lst.sort(key=lambda a: (a.get("order", 99), a["title"]))
    for c, lst in by_cat.items():
        for i, a in enumerate(lst):
            article_page(a, i, lst)
    idx = build_index()
    hub_page(by_cat, idx)
    glossary_page()
    home_section(by_cat)
    about_page()
    guide_links()
    llms_files(by_cat)
    # glossary "see" links and definitions are checked by resolve() above
    total = sum(a["_words"] for a in articles)
    print(f"Built {len(articles)} articles ({total:,} words), {len(glossary)} glossary terms, hub and glossary pages.")


if __name__ == "__main__":
    main()
