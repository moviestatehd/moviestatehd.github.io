"""Deep audit: looks for the systemic problems a link check cannot see.

Checks: meta length bands, duplicate or near-duplicate titles/descriptions, thin pages,
related-link concentration, image attributes, JSON-LD risk fields, heading order.
Prints counts and a few samples per finding so the fix can be targeted.
"""
import collections
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
TITLES = {t["path"]: t for t in json.load(open(os.path.join(ROOT, "data", "index-set.json")))["titles"]}

findings = collections.defaultdict(list)


def pages():
    return sorted(glob.glob(os.path.join(DIST, "**", "*.html"), recursive=True))


def text_of(html, pattern, group=1):
    m = re.search(pattern, html, re.S)
    return (m.group(group).strip() if m else "")


def main() -> int:
    files = pages()
    print(f"pages {len(files)}")

    titles_seen = collections.defaultdict(list)
    descs_seen = collections.defaultdict(list)
    linked_to = collections.Counter()
    thin = []
    img_no_size = 0
    img_no_srcset = 0
    h2_before_h1 = 0
    ld_rating = 0
    empty_facts = 0
    empty_story = 0

    for path in files:
        rel = "/" + os.path.relpath(path, DIST).replace(os.sep, "/")
        rel = rel.replace("/index.html", "/")
        html = open(path, encoding="utf-8", errors="replace").read()

        title = text_of(html, r"<title>(.*?)</title>")
        desc = text_of(html, r'<meta name="description" content="(.*?)"')
        titles_seen[title].append(rel)
        descs_seen[desc].append(rel)

        # related-link concentration (movie pages only)
        if rel in TITLES:
            for href in re.findall(r'href="(/movie/[^"]+)"', html):
                if href != rel:
                    linked_to[href] += 1

        body = html.split("</head>", 1)[-1]
        h1 = body.find("<h1")
        h2 = body.find("<h2")
        if h2 != -1 and h1 != -1 and h2 < h1:
            h2_before_h1 += 1

        img_no_size += len(re.findall(r"<img (?![^>]*width=)[^>]*>", body))
        img_no_srcset += len(re.findall(r"<img (?![^>]*srcset=)[^>]*>", body))

        if "aggregateRating" in html:
            ld_rating += 1

        if rel in TITLES:
            story = text_of(body, r'<p class="film__ov">(.*?)</p>')
            if len(story) < 40:
                empty_story += 1
            facts = re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", body)
            if facts and sum(1 for _, v in facts if v.strip()) <= 2:
                empty_facts += 1
            # thin = short story and few facts
            if len(story) < 120 and sum(1 for _, v in facts if v.strip()) <= 4:
                thin.append(rel)

    # meta bands
    t_len = collections.Counter()
    d_len = collections.Counter()
    for t, paths in titles_seen.items():
        n = len(t)
        band = "<=50" if n <= 50 else "51-60" if n <= 60 else "61-70" if n <= 70 else ">70"
        t_len[band] += len(paths)
    for d, paths in descs_seen.items():
        n = len(d)
        band = "<100" if n < 100 else "100-120" if n < 120 else "121-160" if n <= 160 else ">160"
        d_len[band] += len(paths)

    dup_titles = {t: p for t, p in titles_seen.items() if len(p) > 1}
    dup_descs = {d: p for d, p in descs_seen.items() if len(p) > 1}

    print("\n-- title length bands (pages) --")
    for k in ("<=50", "51-60", "61-70", ">70"):
        print(f"   {k:>6}: {t_len[k]}")
    print("-- description length bands --")
    for k in ("<100", "100-120", "121-160", ">160"):
        print(f"   {k:>8}: {d_len[k]}")

    print(f"\nduplicate <title> across pages : {len(dup_titles)}")
    for t, p in list(dup_titles.items())[:3]:
        print(f"   {t[:70]!r} -> {len(p)} pages {p[:2]}")
    print(f"duplicate meta description    : {len(dup_descs)}")
    for d, p in list(dup_descs.items())[:3]:
        print(f"   {d[:70]!r} -> {len(p)} pages {p[:2]}")

    print(f"\nthin title pages (short story + few facts): {len(thin)}")
    for p in thin[:5]:
        print("   ", p)
    print(f"empty/short story paragraphs : {empty_story}")
    print(f"pages with <=2 filled facts  : {empty_facts}")

    print(f"\nrelated-link concentration (top 6 most linked targets):")
    for href, n in linked_to.most_common(6):
        print(f"   {n:>4}x {href}")
    print(f"distinct targets linked      : {len(linked_to)}")

    print(f"\nimg without width/height     : {img_no_size}")
    print(f"img without srcset           : {img_no_srcset}")
    print(f"pages with aggregateRating   : {ld_rating}")
    print(f"pages where h2 precedes h1   : {h2_before_h1}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
