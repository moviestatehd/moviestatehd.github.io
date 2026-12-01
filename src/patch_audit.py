"""Expert audit fixes.

1. Page titles were 70-100 chars, so Google cut the end off in results.
2. Meta descriptions drifted past 160 chars or fell under 120.
3. "More like this" linked the same 12 films from thousands of pages (126 distinct targets).
4. Posters shipped one fixed size, so phones downloaded 342px art for 110px slots.
5. aggregateRating was fed from TMDB votes, which Google's structured-data policy does not allow.
"""
import re

PATH = "src/build.py"
src = open(PATH, encoding="utf-8").read()
applied = []


def sub(old: str, new: str, label: str, count: int = 1) -> None:
    global src
    assert src.count(old) >= count, f"pattern missing: {label}"
    src = src.replace(old, new, count)
    applied.append(label)


# ---------------------------------------------------------------- 1. titles
page_title_helper = '''def page_title(t: dict) -> str:
    """Google shows about 60 characters of a title. Take the longest suffix that still fits, and
    when a film name is very long drop the suffix rather than the year."""
    name, year = t["title"], t["year"]
    for suffix in (" - Cast, Story & Where to Watch", " - Where to Watch", ""):
        cand = f"{name} ({year}){suffix}"
        if len(cand) <= 62:
            return cand
    room = 62 - len(f" ({year})")
    cut = name[:max(12, room)].rstrip(" :-,.")
    return f"{cut} ({year})"


'''
sub("def story_text(t: dict) -> str:", page_title_helper + "def story_text(t: dict) -> str:", "page_title helper")

old_title = '''title_txt = f"{t['title']} ({t['year']}) \u2014 Story, Cast, Rating & Where to Watch"'''
assert src.count(old_title) == 2, f"title lines found: {src.count(old_title)}"
src = src.replace(old_title, 'title_txt = page_title(t)')
applied.append("page_title used on movie pages (2 sites)")

# ---------------------------------------------------------------- 2. descriptions
old_desc = '''def meta_description(t: dict) -> str:
    """Long enough for a real snippet, honest about what the page holds."""
    ov = (t.get("overview") or "").strip()
    year = t.get("year")
    genres = ", ".join(t.get("genres") or [])
    if len(ov) >= 80:
        return short(f"{t['title']} ({year}): {ov}", 158)
    # TMDB ships a few very short overviews; say what the page actually offers instead of padding.
    return short(
        f"{t['title']} ({year}) \u2014 {genres or 'film'} details, cast, ratings and where to watch it legally, "
        f"on {BRAND}.",
        158,
    )'''

new_desc = '''def meta_description(t: dict) -> str:
    """A snippet Google will not cut and will not consider thin: 120-158 characters.

    Built from the overview when it is long enough, then topped up with real facts (runtime,
    director, genres) so short TMDB blurbs still produce a useful line.
    """
    ov = (t.get("overview") or "").strip()
    year = t.get("year")
    enr = ENRICH.get(str(t["id"])) or {}
    genres = ", ".join((t.get("genres") or [])[:3])
    head = f"{t['title']} ({year})"
    base = f"{head}: {ov}" if ov else f"{head} - {genres or 'film'} details, cast and where to watch."
    facts = []
    if enr.get("runtime"):
        facts.append(f"runs {enr['runtime']} min")
    if enr.get("directors"):
        facts.append("directed by " + enr["directors"][0])
    if genres:
        facts.append(genres)
    tail = (" " + ", ".join(facts) + ".") if facts else ""
    text = base if len(base) >= 120 else base + tail
    if len(text) < 120:
        text += " Ratings, cast and legal streaming options on MovieStateHD."
    if len(text) <= 158:
        return text
    cut = text[:158]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:-") + "."'''

sub(old_desc, new_desc, "meta_description rewritten")

# ---------------------------------------------------------------- 3. related links
old_rel = '''    for i, t in enumerate(titles):
        same_genre = [x for x in titles if x["id"] != t["id"] and set(x.get("genres") or []) & set(t.get("genres") or [])][:12]
        same_year = [x for x in titles if x["id"] != t["id"] and x["year"] == t["year"]][:12]
        write(f"movie/{t['slug']}/index.html", page_movie(t, same_genre, same_year))'''

new_rel = '''    # Related links used to be the same top-12 of each genre, so 5,000 pages pointed at 126 films.
    # Each page now starts at its own offset in a ranked genre pool and wraps, which spreads link
    # equity across the whole catalogue while staying deterministic (same build, same output).
    genre_pool: dict[str, list[dict]] = {}
    for t in titles:
        for g in t.get("genres") or []:
            genre_pool.setdefault(g, []).append(t)
    year_pool: dict[int, list[dict]] = {}
    for t in titles:
        year_pool.setdefault(t["year"], []).append(t)

    def rotate(pool: list[dict], seed: int, take: int, skip_id: int) -> list[dict]:
        if not pool:
            return []
        start = seed % len(pool)
        out, i = [], 0
        while len(out) < take and i < len(pool):
            cand = pool[(start + i) % len(pool)]
            if cand["id"] != skip_id:
                out.append(cand)
            i += 1
        return out

    for i, t in enumerate(titles):
        primary = (t.get("genres") or ["Drama"])[0]
        same_genre = rotate(genre_pool.get(primary, []), t["id"], 12, t["id"])
        same_year = rotate(year_pool.get(t["year"], []), t["id"] // 3, 12, t["id"])
        write(f"movie/{t['slug']}/index.html", page_movie(t, same_genre, same_year))'''

sub(old_rel, new_rel, "related links rotated")

# ---------------------------------------------------------------- 4. responsive posters
old_img = '''<img src="{esc(poster_url(t.get('poster'), 'w342'))}" alt="{esc(t['title'])} poster" width="342" height="513"
           loading="{loading}" decoding="async"{prio}>'''
new_img = '''<img src="{esc(poster_url(t.get('poster'), 'w342'))}"
           srcset="{esc(poster_url(t.get('poster'), 'w185'))} 185w, {esc(poster_url(t.get('poster'), 'w342'))} 342w, {esc(poster_url(t.get('poster'), 'w500'))} 500w"
           sizes="(max-width: 520px) 44vw, (max-width: 820px) 30vw, (max-width: 1100px) 22vw, 16vw"
           alt="{esc(t['title'])} poster" width="342" height="513"
           loading="{loading}" decoding="async"{prio}>'''
sub(old_img, new_img, "poster srcset")

# ---------------------------------------------------------------- 5. aggregateRating
rating_block = '''            "aggregateRating": {
                "@type": "AggregateRating",
                "ratingValue": round(float(t.get("vote_average") or 0), 1),
                "ratingCount": int(t.get("vote_count") or 0),
                "bestRating": 10,
                "worstRating": 1,
            },
'''
n = src.count(rating_block)
src = src.replace(rating_block, "")
applied.append(f"aggregateRating removed from JSON-LD ({n} builders)")

open(PATH, "w", encoding="utf-8").write(src)
print("applied:")
for a in applied:
    print("  -", a)
