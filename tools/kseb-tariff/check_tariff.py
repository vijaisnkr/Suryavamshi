#!/usr/bin/env python3
"""Monthly check of KSEB's LT-1A domestic tariff against js/config.js.

Reads the tariff the website uses (between the KSEB_TARIFF markers in
js/config.js), downloads KSEB's published LT-1 Domestic tariff page, reads
the slab table and compares the rates and fixed charges for the latest
period shown. Run by .github/workflows/kseb-tariff-check.yml once a month.

  python3 tools/kseb-tariff/check_tariff.py            # report only
  python3 tools/kseb-tariff/check_tariff.py --write    # also update js/config.js

Writes `status` (same / changed / failed) and `summary` to $GITHUB_OUTPUT
when run in GitHub Actions. Nothing is changed when the page can't be read
or the figures don't pass the sanity checks: the workflow opens an issue
instead, so a person can look. Standard library only.
"""
import datetime as dt
import html.parser
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "js" / "config.js"
BLOCK_RE = re.compile(r"(// KSEB_TARIFF:START\n\s*ksebTariff: )(\{.*?\n    \})(,\n\s*// KSEB_TARIFF:END)", re.S)

TELESCOPIC = ["0-50", "51-100", "101-150", "151-200", "201-250"]
NON_TELESCOPIC = ["0-300", "0-350", "0-400", "0-500", "above500"]


class Tables(html.parser.HTMLParser):
    """Collects every table row as a list of cell texts."""

    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell, self.text = [], None, None, []

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.row is not None and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if any(self.row):
                self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        self.text.append(data)
        if self.cell is not None:
            self.cell.append(data)


def label_key(cell):
    k = cell.lower().replace("–", "-").replace("—", "-").replace("units", "").replace("kwh", "")
    k = re.sub(r"\s+", "", k)
    return "above500" if k.startswith("above500") else k


def number(cell):
    m = re.fullmatch(r"(?:rs\.?)?\s*(\d+(?:\.\d+)?)", cell.strip().lower().replace(",", ""))
    return float(m.group(1)) if m else None


def read_config():
    s = CONFIG.read_text(encoding="utf-8")
    m = BLOCK_RE.search(s)
    if not m:
        raise SystemExit("js/config.js: KSEB_TARIFF markers not found")
    return s, m, json.loads(m.group(2))


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; suryavamshi.com tariff check; +https://suryavamshi.com)",
        "Accept-Language": "en-IN,en;q=0.8"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")


def parse(page):
    """Return {label: (fixedSingle, fixedThree, rate)} for the latest period, and the period dates."""
    p = Tables()
    p.feed(page)
    found = {}
    for row in p.rows:
        if not row:
            continue
        key = label_key(row[0])
        if key not in TELESCOPIC + NON_TELESCOPIC:
            continue
        nums = [n for n in (number(c) for c in row[1:]) if n is not None]
        # The domestic table gives fixed (single phase), fixed (three phase) and energy charge
        # for each period, oldest first; other tables on the page (BPL and so on) have fewer columns.
        # The first full row wins: the BPL rows further down reuse the 0-50 and 51-100 labels.
        if len(nums) >= 3 and len(nums) % 3 == 0 and len(nums) > len(found.get(key, ())):
            found[key] = tuple(nums)
    latest = {k: v[-3:] for k, v in found.items()}
    text = " ".join(" ".join(p.text).split())
    # Only the domestic (LT-1) part of the page: the tables after it have their own periods
    cut = re.search(r"LT\s*-\s*II\b", text)
    if cut:
        text = text[:cut.start()]
    periods = re.findall(r"(\d{2})\.(\d{2})\.(\d{4})\s*(?:to|-|–)\s*(\d{2})\.(\d{2})\.(\d{4})", text)
    period = None
    if periods:
        d, mth, y, d2, m2, y2 = max(periods, key=lambda x: (x[2], x[1], x[0]))
        period = (f"{y}-{mth}-{d}", f"{y2}-{m2}-{d2}")
    return latest, period


def sane(latest):
    if set(latest) != set(TELESCOPIC + NON_TELESCOPIC):
        return f"found {len(latest)} of 10 slab rows ({', '.join(sorted(latest)) or 'none'})"
    for k, (f1, f3, rate) in latest.items():
        if not (1 <= rate <= 30 and 0 <= f1 <= 2000 and 0 <= f3 <= 2000):
            return f"row {k} looks wrong: fixed {f1}/{f3}, rate {rate}"
    for group in (TELESCOPIC, NON_TELESCOPIC):
        rates = [latest[k][2] for k in group]
        if rates != sorted(rates):
            return f"rates don't rise from slab to slab: {rates}"
    return None


def main():
    write = "--write" in sys.argv
    src, m, cfg = read_config()
    out = {}
    try:
        page = fetch(cfg["sourceUrl"])
        latest, period = parse(page)
        problem = sane(latest)
    except Exception as e:  # network, HTTP or parsing error
        latest, period, problem = {}, None, f"couldn't download or read the page: {e}"

    if problem:
        out["status"] = "failed"
        out["summary"] = f"KSEB tariff page could not be checked: {problem}. Nothing was changed. Source: {cfg['sourceUrl']}"
    else:
        changes = []
        new = json.loads(json.dumps(cfg))
        # Figures where KSEB's web page is known to differ from the official circular (a typo on the page)
        known = {(d["slab"], d["field"], float(d["page"])) for d in cfg.get("knownPageDifferences", [])}
        for group_name, labels in (("telescopic", TELESCOPIC), ("nonTelescopic", NON_TELESCOPIC)):
            for i, k in enumerate(labels):
                f1, f3, rate = latest[k]
                row = new[group_name][i]
                for field, val in (("fixedSingle", f1), ("fixedThree", f3), ("rate", rate)):
                    if abs(float(row[field]) - val) > 1e-6 and (k, field, val) not in known:
                        changes.append(f"{k} units {field}: {row[field]} -> {val:g}")
                        row[field] = round(val, 2) if field == "rate" else int(round(val))
        if period and (period[0] != cfg.get("effectiveFrom") or period[1] != cfg.get("effectiveTo")):
            changes.append(f"period: {cfg.get('effectiveFrom')} to {cfg.get('effectiveTo')} -> {period[0]} to {period[1]}")
            new["effectiveFrom"], new["effectiveTo"] = period
        if changes:
            new["lastChecked"] = dt.date.today().isoformat()
            out["status"] = "changed"
            out["summary"] = "KSEB tariff changed: " + "; ".join(changes)
            if write:
                body = json.dumps(new, ensure_ascii=False, indent=2)
                body = "\n".join(("    " + line if i else line) for i, line in enumerate(body.split("\n")))
                body = re.sub(r'\{\n\s+("upTo".*?)\n\s+\}', lambda mm: "{ " + re.sub(r",\n\s+", ", ", mm.group(1)) + " }", body, flags=re.S)
                CONFIG.write_text(src[:m.start(2)] + body + src[m.end(2):], encoding="utf-8")
        else:
            out["status"] = "same"
            out["summary"] = f"KSEB tariff unchanged ({cfg['effectiveFrom']} to {cfg['effectiveTo']})."

    print(out["summary"])
    for k, (f1, f3, rate) in sorted(latest.items()):
        print(f"  {k:>8}: fixed {f1:g} / {f3:g}, rate {rate:g}")
    gh = os.environ.get("GITHUB_OUTPUT")
    if gh:
        with open(gh, "a", encoding="utf-8") as f:
            for k, v in out.items():
                f.write(f"{k}={v}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
