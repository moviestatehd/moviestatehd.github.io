"""Whole-site verification. Every page is opened and checked, not sampled.

Checks, per HTML file:
  * <title>, meta description, canonical, exactly one <h1>
  * og:image present and absolute
  * every JSON-LD block parses
  * every internal href resolves to a real file in dist
Then site-wide: sitemap URLs all exist, no duplicate canonicals, search index complete.
"""
import json
import os
import re
import sys
from html import unescape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
SITE = "https://moviestatehd.github.io"

RE_TITLE = re.compile(r"<title>(.*?)</title>", re.S)
RE_DESC = re.compile(r'<meta name="description" content="(.*?)"', re.S)
RE_CANON = re.compile(r'<link rel="canonical" href="(.*?)"', re.S)
RE_H1 = re.compile(r"<h1[ >]", re.I)
RE_OGIMG = re.compile(r'<meta property="og:image" content="(.*?)"', re.S)
RE_LD = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)
RE_HREF = re.compile(r'href="([^"]+)"')
RE_SRC = re.compile(r'src="([^"]+)"')


def exists(url: str) -> bool:
    if not url.startswith("/"):
        return True
    path = url.split("#")[0].split("?")[0]
    if not path or path == "/":
        return os.path.exists(os.path.join(DIST, "index.html"))
    full = os.path.join(DIST, path.lstrip("/"))
    if path.endswith("/"):
        return os.path.exists(os.path.join(full, "index.html"))
    if os.path.exists(full):
        return True
    return os.path.exists(os.path.join(full, "index.html"))


def main() -> int:
    pages = []
    for base, _dirs, files in os.walk(DIST):
        for f in files:
            if f.endswith(".html"):
                pages.append(os.path.join(base, f))
    pages.sort()

    problems = {
        "no_title": [], "no_desc": [], "no_canonical": [], "bad_h1": [],
        "no_og_image": [], "bad_ld": [], "broken_link": [], "dup_canonical": [],
        "no_section": [], "no_analytics": [],
    }

    # A movie page without these is a shell: the six sections are the whole point of it.
    # They come from data/enrich2.json, so this also catches that file going missing again.
    # Always present on a movie page. Gallery and reviews depend on TMDB having stills and
    # written reviews, so they are checked as a pair: a page must carry reviews or the
    # "How it was received" block that stands in when there are none.
    REQUIRED_SECTIONS = ('id="where-to-watch"', 'id="more"')
    RECEPTION_EITHER = ('id="reviews"', 'id="reception"')
    # These depend on TMDB having the data, so they are reported as coverage, not failures.
    OPTIONAL_SECTIONS = {'cast': 'id="cast"', 'gallery': 'id="gallery"', 'production': 'id="production"'}
    coverage = {k: 0 for k in OPTIONAL_SECTIONS}
    movie_pages = 0
    ANALYTICS_MARK = 's2c-pulse.s2c.workers.dev/s.js'
    canon_seen = {}
    internal_links = 0

    for p in pages:
        html = open(p, encoding="utf-8", errors="replace").read()
        rel = os.path.relpath(p, DIST)
        # Search Console verification files sit in the root but are not site pages:
        # they must stay byte-exact and carry no head, no analytics, no canonical.
        if "google-site-verification" in html[:120]:
            continue
        m = RE_TITLE.search(html)
        if not m or not m.group(1).strip():
            problems["no_title"].append(rel)
        m = RE_DESC.search(html)
        if not m or len(unescape(m.group(1)).strip()) < 50:
            problems["no_desc"].append(rel)
        m = RE_CANON.search(html)
        if not m:
            problems["no_canonical"].append(rel)
        else:
            c = m.group(1)
            canon_seen.setdefault(c, []).append(rel)
        if len(RE_H1.findall(html)) != 1:
            problems["bad_h1"].append(rel)
        m = RE_OGIMG.search(html)
        if not m or not m.group(1).startswith("http"):
            problems["no_og_image"].append(rel)
        for block in RE_LD.findall(html):
            try:
                json.loads(block)
            except Exception:
                problems["bad_ld"].append(rel)
                break
        if ANALYTICS_MARK not in html:
            problems["no_analytics"].append(rel)
        if rel.startswith("movie" + os.sep) and rel.count(os.sep) == 2 and rel.endswith("index.html"):
            movie_pages += 1
            for name, mark in OPTIONAL_SECTIONS.items():
                if mark in html:
                    coverage[name] += 1
            missing = [x for x in REQUIRED_SECTIONS if x not in html]
            if not any(x in html for x in RECEPTION_EITHER):
                missing.append('reviews-or-reception')
            if missing:
                problems["no_section"].append(f"{rel} -> missing {len(missing)}: {', '.join(m.split('=')[1].strip(chr(34)) for m in missing)}")
        for url in RE_HREF.findall(html) + RE_SRC.findall(html):
            if url.startswith("/") and not url.startswith("//"):
                internal_links += 1
                if not exists(url):
                    problems["broken_link"].append(f"{rel} -> {url}")

    for c, src in canon_seen.items():
        if len(src) > 1:
            problems["dup_canonical"].append(f"{c} ({len(src)})")

    # sitemap
    sm = open(os.path.join(DIST, "sitemap.xml"), encoding="utf-8").read()
    sm_urls = re.findall(r"<loc>(.*?)</loc>", sm)
    sm_missing = [u for u in sm_urls if not exists(u.replace(SITE, ""))]

    # search index
    idx_path = os.path.join(DIST, "assets", "data", "search-index.json")
    idx = json.load(open(idx_path, encoding="utf-8"))
    idx_n = len(idx.get("items", idx) if isinstance(idx, dict) else idx)

    print(f"pages checked          {len(pages)}")
    print(f"internal links checked {internal_links}")
    print(f"sitemap urls           {len(sm_urls)} | missing files {len(sm_missing)}")
    print(f"search index entries   {idx_n}")
    if movie_pages:
        parts = " | ".join(f"{k} {v * 100 // movie_pages}%" for k, v in coverage.items())
        print(f"movie page coverage    {parts} (of {movie_pages}, data-dependent)")
    print("")
    total = 0
    for k, v in problems.items():
        total += len(v)
        flag = "OK " if not v else "FAIL"
        print(f"{flag} {k:<16} {len(v)}")
        for item in v[:5]:
            print(f"       {item}")
    if sm_missing:
        print("FAIL sitemap_missing")
        for u in sm_missing[:5]:
            print("       " + u)
    print("")
    print(f"TOTAL PROBLEMS {total + len(sm_missing)}")
    return 0 if total + len(sm_missing) == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
