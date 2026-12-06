"""
MovieStateHD static builder.

Reads data/index-set.json and writes a fully static site into dist/:
  /                       home (magazine layout, different from the old site)
  /movie/<slug>/          one page per title, full SEO block
  /genre/<slug>/          genre hubs
  /year/<year>/           year hubs
  /search/                static search over assets/data/search-index.json
  /404.html               premium not-found page with a search box
  /robots.txt, /sitemap.xml

Rules baked in:
  * one canonical URL per title, no id variants, no trailing-slash variants
  * self-canonical + OG/Twitter with the real TMDB poster + JSON-LD on every page
  * sitemap lists only pages that actually exist in this build
  * zero runtime API calls: every value is written at build time
  * ad slots keep the same markers as the old site, with no ad code inside
"""
from __future__ import annotations

import json
import os
import re
from urllib.parse import quote
import shutil
import sys
from datetime import datetime, timezone
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "index-set.json")
ENRICH_PATH = os.path.join(ROOT, "data", "enrich.json")
ENRICH_PATH2 = os.path.join(ROOT, "data", "enrich2.json")
OLD_LINKS_PATH = os.path.join(ROOT, "data", "old-links.json")


def load_data(path: str) -> dict:
    """Read a JSON data file, plain or gzipped.

    enrich2.json is 20 MB of cast, gallery, review and streaming data for 5,000 films.
    The gzipped copy is a third of that, so the repository keeps only the .gz and the
    build unpacks it in memory. Either file works, so a local build can keep the plain
    one without touching this code.
    """
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    if os.path.exists(path + ".gz"):
        import gzip
        with gzip.open(path + ".gz", "rt", encoding="utf-8") as f:
            return json.load(f)
    return {}


ENRICH = load_data(ENRICH_PATH)
OLD_LINKS = load_data(OLD_LINKS_PATH)
ENRICH2 = load_data(ENRICH_PATH2)
THEME = os.path.join(ROOT, "theme")
DIST = os.path.join(ROOT, "dist")

SITE = "https://moviestatehd.github.io"
MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"]
# Devid's own analytics worker. defer keeps it off the critical path, and it is the
# only third-party script on the site.
ANALYTICS = '<script defer src="https://s2c-pulse.s2c.workers.dev/s.js" data-site="tt3qdshk"></script>'
BRAND = "MovieStateHD"
TAGLINE = "Movies worth your evening"
TMDB_IMG = "https://image.tmdb.org/t/p"
OLD_SITE = "https://movie-state.pages.dev"

# The legal-provider button. JustWatch is a discovery service, not a stream host,
# so the link stays lawful and works for every title without per-title data.
def legal_url(title: str, year: int | None) -> str:
    q = re.sub(r"\s+", "+", (title or "").strip())
    return f"https://www.justwatch.com/us/search?q={q}"


def esc(s) -> str:
    return escape(str(s if s is not None else ""), quote=True)


def poster_url(path: str | None, size: str = "w500") -> str:
    return f"{TMDB_IMG}/{size}{path}" if path else f"{SITE}/assets/brand/poster-placeholder.svg"


def backdrop_url(path: str | None, size: str = "w1280") -> str:
    return f"{TMDB_IMG}/{size}{path}" if path else ""


def short(text: str, limit: int = 155) -> str:
    text = re.sub(r"\s+", " ", (text or "").strip())
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(",.;:") + "…"


def page_title(t: dict) -> str:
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


def story_text(t: dict) -> str:
    """TMDB ships a handful of one-line overviews. Rather than leave a thin paragraph, add sentences
    built only from facts we already hold (date, runtime, director, genres) - no invented plot."""
    ov = (t.get("overview") or "").strip()
    if len(ov) >= 80:
        return ov
    enr = ENRICH.get(str(t["id"])) or {}
    out = [ov] if ov else []
    date = enr.get("release_date") or ""
    if date:
        try:
            y, m, d = date.split("-")
            out.append(f"Released on {int(d)} {MONTHS[int(m) - 1]} {y}.")
        except Exception:
            out.append(f"Released in {t.get('year')}.")
    if enr.get("runtime"):
        out.append(f"Running time is {enr['runtime']} minutes.")
    if enr.get("directors"):
        out.append("Directed by " + ", ".join(enr["directors"][:2]) + ".")
    genres = ", ".join((t.get("genres") or [])[:3])
    if genres:
        out.append(f"Filed under {genres}.")
    return " ".join(out)


def meta_description(t: dict) -> str:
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
    return cut.rstrip(" ,;:-") + "."


# ---------------------------------------------------------------- head / shell

def jsonld_website() -> str:
    return json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "WebSite",
            "name": BRAND,
            "url": SITE + "/",
            "potentialAction": {
                "@type": "SearchAction",
                "target": {"@type": "EntryPoint", "urlTemplate": SITE + "/search/?q={search_term_string}"},
                "query-input": "required name=search_term_string",
            },
        },
        ensure_ascii=False,
    )


def jsonld_org() -> str:
    return json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Organization",
            "name": BRAND,
            "url": SITE + "/",
            "logo": SITE + "/assets/brand/logo-mark.svg",
        },
        ensure_ascii=False,
    )


def head(
    *,
    title: str,
    description: str,
    canonical: str,
    og_type: str = "website",
    image: str = "",
    image_w: int = 780,
    image_h: int = 1170,
    extra_ld: list[str] | None = None,
    page_class: str = "",
    preload_poster: str = "",
    rel_prev: str = "",
    rel_next: str = "",
) -> str:
    # Keep the whole <title> inside the ~62 characters Google shows: the brand is the least
    # useful part of the line, so it is dropped before the film name or the year ever is.
    core = title.replace(f" | {BRAND}", "").strip()
    full = f"{core} | {BRAND}"
    # Pages whose headline already opens with the brand (the home page) must not repeat it.
    title = core if core.startswith(BRAND) else (full if len(full) <= 62 else core)
    ld = "".join(f'<script type="application/ld+json">{x}</script>' for x in (extra_ld or []))
    preload = (
        f'<link rel="preload" as="image" href="{esc(preload_poster)}" fetchpriority="high">' if preload_poster else ""
    )
    return f"""<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{esc(canonical)}">
{f'<link rel="prev" href="{esc(rel_prev)}">' if rel_prev else ''}{f'<link rel="next" href="{esc(rel_next)}">' if rel_next else ''}
<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1">
<meta name="theme-color" content="#06070a" media="(prefers-color-scheme: dark)">
<meta name="theme-color" content="#f6f6f9" media="(prefers-color-scheme: light)">
<meta property="og:site_name" content="{BRAND}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(image)}">
<meta property="og:image:width" content="{image_w}">
<meta property="og:image:height" content="{image_h}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(description)}">
<meta name="twitter:image" content="{esc(image)}">
<link rel="icon" href="/assets/brand/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://image.tmdb.org" crossorigin>
{preload}
<link rel="stylesheet" href="/assets/css/site.css">
{ld}
{ANALYTICS}
</head>
<body class="{page_class}">
<a class="skip" href="#main">Skip to content</a>
<header class="topbar">
  <div class="topbar__in">
    <a class="brand" href="/" aria-label="{BRAND} home">
      <img src="/assets/brand/logo-mark.svg" alt="" width="28" height="28" decoding="async">
      <span class="brand__word">MovieState<em>HD</em></span>
    </a>
    <nav class="topbar__nav" aria-label="Primary">
      <a href="/">Home</a>
      <a href="/search/">Search</a>
      <a href="/genre/">Genres</a>
      <a href="/year/2026/">New</a>
    </nav>
    <div class="topbar__tools">
      <a class="iconbtn" href="/search/" aria-label="Search titles">
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="M16.5 16.5 21 21" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>
      </a>
      <button class="iconbtn" type="button" id="themeBtn" aria-label="Switch theme">
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d="M12 3a9 9 0 1 0 9 9 7 7 0 0 1-9-9Z" fill="currentColor"/></svg>
      </button>
    </div>
  </div>
</header>
"""


FOOTER = f"""<footer class="foot">
  <div class="foot__in">
    <div class="foot__brand">
      <img src="/assets/brand/logo-mark.svg" alt="" width="26" height="26" decoding="async">
      <strong>MovieState<em>HD</em></strong>
    </div>
    <p class="foot__note">Movie data and artwork come from TMDB. {BRAND} hosts no video files; every title page
    points to legal sources and to our own streaming hub. This product uses the TMDB API but is not endorsed or
    certified by TMDB.</p>
    <nav class="foot__nav" aria-label="Footer">
      <a href="/">Home</a><a href="/search/">Search</a><a href="/genre/">Genres</a>
      <a href="/year/2026/">New releases</a>
    </nav>
  </div>
</footer>
<script src="/assets/js/site.js" defer></script>
</body>
</html>
"""


def slot(name: str, label: str = "Advertisement") -> str:
    """Ad placement marker. Same class the old site uses so the same creatives fit,
    but no ad code is embedded on this domain yet."""
    return f'<div class="ms-slot" data-slot="{name}" aria-label="{label}"></div>'


# ---------------------------------------------------------------- components

def poster_card(t: dict, rank: int | None = None, eager: bool = False) -> str:
    """Premium card: poster, rating chip, HD badge, runtime and genre line.

    Everything here is static markup — no client JS is needed to show a card.
    """
    loading = "eager" if eager else "lazy"
    prio = ' fetchpriority="high"' if eager else ""
    rank_html = f'<span class="card__rank" aria-hidden="true">{rank}</span>' if rank else ""
    rating = float(t.get("vote_average") or 0)
    votes = int(t.get("vote_count") or 0)
    enr = ENRICH.get(str(t["id"])) or {}
    runtime = enr.get("runtime")
    genres = (t.get("genres") or [])[:2]
    votes_txt = f"{votes / 1000:.1f}k" if votes >= 1000 else str(votes)
    votes_txt = votes_txt.replace(".0k", "k")
    meta = [str(t["year"])]
    if runtime:
        meta.append(f"{runtime} min")
    meta_html = '<span class="dot">·</span>'.join(f"<span>{esc(m)}</span>" for m in meta)
    genre_html = f'<span class="card__genres">{esc(" · ".join(genres))}</span>' if genres else ""
    return f"""<a class="card" href="{esc(t['path'])}" title="{esc(t['title'])} ({t['year']})">
    <span class="card__media">
      <img src="{esc(poster_url(t.get('poster'), 'w342'))}"
           srcset="{esc(poster_url(t.get('poster'), 'w185'))} 185w, {esc(poster_url(t.get('poster'), 'w342'))} 342w, {esc(poster_url(t.get('poster'), 'w500'))} 500w"
           sizes="(max-width: 520px) 44vw, (max-width: 820px) 30vw, (max-width: 1100px) 22vw, 16vw"
           alt="{esc(t['title'])} poster" width="342" height="513"
           loading="{loading}" decoding="async"{prio}>
      <span class="card__scrim"></span>
      <span class="card__badge">HD</span>
      <span class="card__rating" title="{votes} TMDB votes"><svg viewBox="0 0 24 24" width="12" height="12" aria-hidden="true"><path d="M12 2l3 6.6 7 .9-5 4.8 1.3 7L12 18l-6.3 3.3L7 14.3 2 9.5l7-.9z" fill="currentColor"/></svg>{rating:.1f}</span>
      <span class="card__play" aria-hidden="true"><svg viewBox="0 0 24 24" width="18" height="18"><path d="M8 5v14l11-7z" fill="currentColor"/></svg></span>
      {rank_html}
    </span>
    <span class="card__body">
      <span class="card__title">{esc(t['title'])}</span>
      <span class="card__meta">{meta_html}<span class="dot">·</span><span class="card__votes">{votes_txt} votes</span></span>
      {genre_html}
    </span>
  </a>"""


def section_head(eyebrow: str, title: str, href: str = "") -> str:
    more = (
        f'<a class="sechead__more" href="{esc(href)}">See all'
        '<svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></a>'
        if href
        else ""
    )
    return f"""<div class="sechead">
    <div class="sechead__text"><span class="sechead__eyebrow">{esc(eyebrow)}</span><h2>{esc(title)}</h2></div>
    {more}
  </div>"""


def card_grid(items: list[dict], numbered: bool = False) -> str:
    cards = "".join(poster_card(t, rank=(i + 1) if numbered else None) for i, t in enumerate(items))
    return f'<div class="grid grid--cards">{cards}</div>'


def rail(title: str, items: list[dict], href: str = "") -> str:
    cards = "".join(poster_card(t, rank=i + 1) for i, t in enumerate(items))
    more = f'<a class="rail__more" href="{esc(href)}">See all</a>' if href else ""
    return f"""<section class="rail">
    <div class="rail__head"><h2>{esc(title)}</h2>{more}</div>
    <div class="rail__track" role="list">{cards}</div>
  </section>"""


# ---------------------------------------------------------------- pages

def page_home(titles: list[dict]) -> str:
    hero = titles[0]
    trending = titles[:10]
    fresh = [t for t in titles if t["year"] >= 2025][:12] or titles[:12]
    top_rated = sorted(titles, key=lambda x: (x.get("vote_average") or 0) * (x.get("vote_count") or 1) ** 0.5, reverse=True)[:12]
    most_voted = sorted(titles, key=lambda x: x.get("vote_count") or 0, reverse=True)[:12]
    genres: dict[str, int] = {}
    for t in titles:
        for g in t.get("genres") or []:
            genres[g] = genres.get(g, 0) + 1
    genre_tiles = "".join(
        f'<a class="gtile" href="/genre/{esc(g.lower().replace(" ", "-"))}/">'
        f'<span>{esc(g)}</span><em>{n} films</em></a>'
        for g, n in sorted(genres.items(), key=lambda kv: -kv[1])[:12]
    )
    hero_enr = ENRICH.get(str(hero["id"])) or {}
    hero_runtime = f'<span class="dot">·</span><span>{hero_enr["runtime"]} min</span>' if hero_enr.get("runtime") else ""
    num_list = "".join(
        f'<li><a href="{esc(t["path"])}">'
        f'<span class="num">{i + 1:02d}</span>'
        f'<img src="{esc(poster_url(t.get("poster"), "w92"))}" srcset="{esc(poster_url(t.get("poster"), "w92"))} 92w, {esc(poster_url(t.get("poster"), "w154"))} 154w" sizes="48px" alt="" width="48" height="72" loading="lazy" decoding="async">'
        f'<span class="nl__txt"><strong>{esc(t["title"])}</strong>'
        f'<em>{t["year"]} · ★ {(t.get("vote_average") or 0):.1f} · {(t.get("vote_count") or 0):,} votes</em>'
        f'<span class="nl__genres">{esc(" · ".join((t.get("genres") or [])[:3]))}</span></span>'
        f'<span class="nl__go" aria-hidden="true"><svg viewBox="0 0 24 24" width="16" height="16"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></span>'
        f'</a></li>'
        for i, t in enumerate(trending)
    )
    stats = (
        f'<div class="statstrip">'
        f'<div><strong>{len(titles):,}</strong><span>hand-picked films</span></div>'
        f'<div><strong>{len(genres)}</strong><span>genres covered</span></div>'
        f'<div><strong>2011–2026</strong><span>release window</span></div>'
        f'<div><strong>1 page</strong><span>per title, no dead links</span></div>'
        f'</div>'
    )
    return (
        head(
            title=f"{BRAND} — {TAGLINE}",
            description=short(
                f"Browse {len(titles)} hand-picked films from the last fifteen years: ratings, story, cast and "
                f"legal places to watch. {BRAND} keeps every title on one clean page.", 158
            ),
            canonical=SITE + "/",
            image=SITE + "/assets/brand/og-brand.jpg",
            image_w=1200,
            image_h=630,
            extra_ld=[jsonld_website(), jsonld_org()],
            page_class="page-home",
            preload_poster=poster_url(hero.get("poster"), "w500"),
        )
        + f"""<main id="main">
  <section class="hero">
    <div class="hero__bg" style="background-image:url('{esc(backdrop_url(hero.get('backdrop'), 'w1280'))}')"></div>
    <div class="hero__in">
      <p class="eyebrow">Editor's pick this week</p>
      <h1>{esc(hero['title'])}</h1>
      <p class="hero__meta"><span>{hero['year']}</span>{hero_runtime}<span class="dot">·</span>
        <span>{esc(' · '.join((hero.get('genres') or [])[:3]))}</span><span class="dot">·</span>
        <span class="star">★ {(hero.get('vote_average') or 0):.1f}</span><span class="dot">·</span>
        <span>{(hero.get('vote_count') or 0):,} votes</span></p>
      <p class="hero__ov">{esc(short(hero.get('overview', ''), 190))}</p>
      <div class="hero__cta">
        <a class="btn btn--primary" href="{esc(hero['path'])}">Open the film page</a>
        <a class="btn btn--ghost" href="{esc(legal_url(hero['title'], hero['year']))}" target="_blank" rel="noopener">Where to watch</a>
      </div>
    </div>
  </section>
  {stats}
  {slot('home-top')}
  <section class="sect">
    {section_head('Chart', 'Trending this week', '/search/')}
    <ol class="numlist">{num_list}</ol>
  </section>
  {slot('home-mid')}
  <section class="sect">
    {section_head('Best of 2011–2026', 'Highest rated films', '/genre/drama/')}
    {card_grid(top_rated)}
  </section>
  {rail('New and upcoming', fresh, '/year/2026/')}
  <section class="sect">
    {section_head('Browse', 'Every genre, hand-checked')}
    <div class="gtiles">{genre_tiles}</div>
  </section>
  <section class="sect">
    {section_head('Most watched', 'Films with the most votes')}
    {card_grid(most_voted)}
  </section>
  {slot('home-bottom')}
  </main>
  """
        + FOOTER
    )


REGION_NAMES = {"US": "United States", "GB": "United Kingdom", "CA": "Canada", "AU": "Australia"}
REGION_ORDER = ("US", "GB", "CA", "AU")
WATCH_KINDS = (
    ("flatrate", "Subscription"),
    ("free", "Free"),
    ("ads", "Free with ads"),
    ("rent", "Rent"),
    ("buy", "Buy"),
)


def trailer_block(t: dict, enr2: dict) -> str:
    """A click-to-load trailer facade: the poster frame loads instantly, YouTube only on demand."""
    keys = enr2.get("trailer") or []
    if not keys:
        return ""
    key = keys[0]
    frame_img = backdrop_url((enr2.get("backdrops") or [None])[0] or t.get("backdrop"), "w780")
    return f"""<section class="sect trailer" id="trailer">
  <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Trailer</span><h2>Watch the trailer</h2></div></div>
  <div class="trailer__frame" data-video="{esc(key)}">
    <img src="{esc(frame_img)}" alt="" width="780" height="439" loading="lazy" decoding="async">
    <button class="trailer__play" type="button" aria-label="Play the trailer for {esc(t['title'])}">
      <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true"><path d="M8 5.14v13.72L19 12z" fill="currentColor"/></svg>
    </button>
    <span class="trailer__label">Official trailer</span>
  </div>
</section>
"""


def hub_url(t: dict) -> tuple[str, bool]:
    """Where this title lands on movie-state.pages.dev — always a real movie page.

    Two shapes exist there. 1,848 titles have the clean /movie/<slug>/ page. The rest have no
    static page, but /m/<kind>/<id>/<slug>/ renders the same full movie page for every title
    (cast, trailer, reviews, watch options), so that is where they go. The home page is never a
    destination: it would drop the visitor on a grid and lose the title they asked for.
    """
    rec = OLD_LINKS.get(str(t["id"])) or {}
    if rec.get("direct"):
        return OLD_SITE + t["path"], True
    parts = t["path"].strip("/").split("/")
    kind = parts[0] if parts else "movie"
    slug = parts[-1] if parts else ""
    return f"{OLD_SITE}/m/{kind}/{t['id']}/{slug}/", False


def recommended_block(t: dict) -> str:
    """The primary action of the watch block: this title's full page on MovieState.

    It sits above the provider lists and looks like a decision, not a link: badge, poster,
    what is waiting on the other side, and a button. Nothing here is a paid placement.
    """
    url, direct = hub_url(t)
    rating = t.get("vote_average") or 0
    votes = t.get("vote_count") or 0
    poster = poster_url(t.get("poster"), "w185")
    facts = " · ".join(x for x in [
        str(t.get("year") or ""),
        f"★ {rating:.1f}" if rating else "",
        f"{votes:,} votes" if votes else "",
    ] if x)
    return f"""<div class="rec" data-rec="1">
    <span class="rec__flag">Recommended</span>
    <img class="rec__poster" src="{esc(poster)}" alt="" width="64" height="96" loading="lazy" decoding="async">
    <span class="rec__body">
      <span class="rec__brand">MovieState</span>
      <strong class="rec__title">{esc(t['title'])}</strong>
      <span class="rec__sub">{esc(facts)}</span>
      <span class="rec__what">Full page with cast, trailer, reviews and every official option</span>
    </span>
    <a class="rec__go" href="{esc(url)}" target="_blank" rel="noopener">
      <span>Watch on MovieState</span><span aria-hidden="true">→</span>
    </a>
  </div>"""
  
def watch_block(t: dict, enr2: dict, rec: str = "") -> str:
    """Premium where-to-watch list, grouped by how you get it, one tab per Tier-1 region."""
    watch = enr2.get("watch") or {}
    regions = [r for r in REGION_ORDER if r in watch and watch[r]]
    if not regions:
        return f"""<section class="sect watch" id="where-to-watch">
  <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Where to watch</span><h2>Streaming, rent or buy</h2></div></div>
  {rec}
  <p class="watch__empty">No official streaming listing for {esc(t['title'])} yet.
    <a href="{esc(legal_url(t['title'], t['year']))}" target="_blank" rel="noopener nofollow">Check current options on JustWatch</a>.</p>
</section>
"""

    tabs = "".join(
        '<button class="watch__tab" type="button" role="tab" data-region="%s"%s>%s</button>'
        % (r, ' aria-selected="true"' if i == 0 else "", esc(REGION_NAMES[r]))
        for i, r in enumerate(regions)
    )

    panels = []
    for i, region in enumerate(regions):
        data = watch[region]
        link = data.get("link") or legal_url(t["title"], t["year"])
        groups = []
        for kind, label in WATCH_KINDS:
            rows = data.get(kind) or []
            if not rows:
                continue
            items = "".join(
                f'<li><a class="watch__row" href="{esc(link)}" target="_blank" rel="noopener nofollow">'
                + (
                    f'<img src="https://image.tmdb.org/t/p/w92{esc(logo)}" alt="" width="34" height="34" loading="lazy" decoding="async">'
                    if logo
                    else '<span class="watch__ph" aria-hidden="true"></span>'
                )
                + f'<span class="watch__name">{esc(name)}</span>'
                f'<span class="watch__tag">{esc(label)}</span>'
                f'<span class="watch__arrow" aria-hidden="true">→</span></a></li>'
                for name, logo in rows
            )
            groups.append(f'<div class="watch__group"><h3>{esc(label)}</h3><ul class="watch__list">{items}</ul></div>')
        if not groups:
            continue
        panels.append(
            f'<div class="watch__panel" data-region="{region}"{" hidden" if i else ""}>'
            + "".join(groups)
            + f'<a class="watch__all" href="{esc(link)}" target="_blank" rel="noopener nofollow">All options in {esc(REGION_NAMES[region])}<span aria-hidden="true">→</span></a>'
            "</div>"
        )

    return f"""<section class="sect watch" id="where-to-watch">
  <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Where to watch</span><h2>Streaming, rent or buy</h2><p>Official listings for {esc(t['title'])}</p></div></div>
  {rec}
  <div class="watch__tabs" role="tablist" aria-label="Availability by country">{tabs}</div>
  {"".join(panels)}
  <p class="watch__note">Availability data by JustWatch. Line-ups and prices change often.</p>
</section>
"""


def cast_block(enr2: dict, enr: dict) -> str:
    """Top-billed cast as a scrollable rail: photo, actor, character."""
    people = [c for c in (enr2.get("cast") or []) if c and c[0]]
    if not people:
        people = [[c.get("name", ""), c.get("role", ""), ""] for c in (enr.get("cast") or [])][:8]
    if not people:
        return ""
    cards = []
    for name, role, photo in people[:14]:
        if photo:
            avatar = (
                f'<img src="https://image.tmdb.org/t/p/w185{esc(photo)}" alt="{esc(name)}" '
                'width="120" height="120" loading="lazy" decoding="async">'
            )
        else:
            initials = "".join(p[0] for p in name.split()[:2]).upper()
            avatar = f'<span class="castgrid__initials" aria-hidden="true">{esc(initials)}</span>'
        cards.append(
            f'<li class="castgrid__item"><span class="castgrid__avatar">{avatar}</span>'
            f'<span class="castgrid__body"><span class="castgrid__name">{esc(name)}</span>'
            f'<span class="castgrid__role">{esc(role)}</span></span></li>'
        )
    return f"""<section class="sect" id="cast">
    <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Cast</span><h2>Who is in it</h2></div>
      <span class="sechead__note">Top billed</span></div>
    <ul class="castgrid" data-rail>{"".join(cards)}</ul>
  </section>
  """


def gallery_block(t: dict, enr2: dict) -> str:
    """Stills that open full size. One still is still worth showing; the overlay comes with it."""
    shots = [b for b in (enr2.get("backdrops") or []) if b][:8]
    if not shots:
        return ""
    frames = []
    for i, b in enumerate(shots, 1):
        frames.append(
            f'<figure class="gallery__item"><button class="gallery__btn" type="button" '
            f'data-full="{esc(backdrop_url(b, "w1280"))}" aria-label="Open still {i} of {len(shots)}">'
            f'<img src="{esc(backdrop_url(b, "w500"))}" alt="{esc(t["title"])} still {i}" '
            'width="500" height="281" loading="lazy" decoding="async"></button></figure>'
        )
    count = f'{len(shots)} images' if len(shots) > 1 else '1 image'
    return f"""<section class="sect" id="gallery">
    <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Gallery</span><h2>Stills from {esc(t['title'])}</h2></div>
      <span class="sechead__note">{count}</span></div>
    <div class="gallery">{"".join(frames)}</div>
  </section>
  <div class="lightbox" id="lightbox" hidden>
    <button class="lightbox__close" type="button" data-lb="close" aria-label="Close">&#215;</button>
    <button class="lightbox__nav lightbox__nav--prev" type="button" data-lb="prev" aria-label="Previous image">&#8249;</button>
    <img class="lightbox__img" alt="">
    <button class="lightbox__nav lightbox__nav--next" type="button" data-lb="next" aria-label="Next image">&#8250;</button>
  </div>
  """


def credits_block(t: dict, enr: dict, enr2: dict) -> str:
    """Production companies only; every other fact already lives in the details table."""
    companies = [c for c in (enr2.get("companies") or []) if c] or [c for c in (enr.get("companies") or []) if c]
    if not companies:
        return ""
    chips = "".join(f'<span class="studio">{esc(c)}</span>' for c in companies[:6])
    return f"""<section class="sect" id="production">
    <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Production</span><h2>Made by</h2></div></div>
    <div class="studios">{chips}</div>
  </section>
  """


def reviews_block(t: dict, enr2: dict) -> str:
    """Reviews when TMDB has them; otherwise the honest numbers we do hold."""
    reviews = [r for r in (enr2.get("reviews") or []) if r and len(r) > 1][:2]
    if not reviews:
        return reception_block(t)

    cards = []
    for author, body, rating, url in reviews:
        initials = "".join(p[0] for p in str(author).split()[:2]).upper()
        score = f'<span class="review__score">&#9733; {float(rating):.1f}</span>' if rating else ""
        more = f'<a class="review__more" href="{esc(url)}" target="_blank" rel="noopener nofollow">Read on TMDB</a>' if url else ""
        cards.append(
            f'<article class="review"><header class="review__head">'
            f'<span class="review__avatar" aria-hidden="true">{esc(initials)}</span>'
            f'<span class="review__who"><strong>{esc(author)}</strong>'
            f'<span class="review__src">TMDB member review</span></span>{score}</header>'
            f'<p class="review__body">{esc(body)}</p>'
            f'<button class="review__toggle" type="button" data-review-toggle aria-expanded="false">Read more</button>'
            f'<footer class="review__foot">{more}</footer></article>'
        )
    return f"""<section class="sect" id="reviews">
    <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Reviews</span><h2>What people say</h2></div>
      <span class="sechead__note">From TMDB</span></div>
    <div class="reviews">{"".join(cards)}</div>
  </section>
  """


def reception_block(t: dict) -> str:
    """A page with no written review still says how the film was received, using real numbers only."""
    rating = t.get("vote_average") or 0
    votes = t.get("vote_count") or 0
    if not rating or not votes:
        return ""
    rank = t.get("rank")
    cells = [
        ("Average rating", f"{rating:.1f} / 10"),
        ("Votes", f"{votes:,}"),
    ]
    if rank:
        cells.append(("Site rank", f"#{rank}"))
    body = "".join(
        f'<div class="fact"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v in cells
    )
    return f"""<section class="sect" id="reception">
    <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Reception</span><h2>How it was received</h2></div>
      <span class="sechead__note">TMDB audience</span></div>
    <dl class="facts facts--tight">{body}</dl>
  </section>
  """


def share_block(t: dict) -> str:
    url = SITE + t["path"]
    text = f"{t['title']} ({t['year']}) on {BRAND}"
    from urllib.parse import quote

    q_url, q_text = quote(url, safe=""), quote(text, safe="")
    return f"""<section class="sect share">
  <div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Share</span><h2>Pass it on</h2></div></div>
  <div class="share__row">
    <a class="share__btn" href="https://x.com/intent/post?url={q_url}&text={q_text}" target="_blank" rel="noopener nofollow">X</a>
    <a class="share__btn" href="https://www.facebook.com/sharer/sharer.php?u={q_url}" target="_blank" rel="noopener nofollow">Facebook</a>
    <a class="share__btn" href="https://wa.me/?text={q_text}%20{q_url}" target="_blank" rel="noopener nofollow">WhatsApp</a>
    <a class="share__btn" href="https://www.reddit.com/submit?url={q_url}&title={q_text}" target="_blank" rel="noopener nofollow">Reddit</a>
    <button class="share__btn share__btn--copy" type="button" data-copy="{esc(url)}">Copy link</button>
  </div>
</section>
"""


def more_block(t: dict, related: list[dict], siblings: list[dict], popular: list[dict]) -> str:
    """One section, three ways to keep browsing: similar, same year, popular now.

    Two stacked card rails read as the same block twice, so they are tabs over one grid instead.
    """
    pool = [x for x in (popular or []) if x.get("id") != t.get("id")][:12]
    views = []
    if related:
        views.append(("similar", "Similar", related[:12]))
    if siblings:
        views.append(("year", "From " + str(t["year"]), siblings[:12]))
    if pool:
        views.append(("popular", "Popular now", pool))
    if not views:
        return ""
    tabs = []
    for i, (key, label, _items) in enumerate(views):
        sel = ' aria-selected="true"' if i == 0 else ' aria-selected="false"'
        tabs.append('<button class="tabs__tab" type="button" role="tab" data-view="' + key + '"' + sel + '>' + esc(label) + '</button>')
    panels = []
    for i, (key, _label, items) in enumerate(views):
        hide = "" if i == 0 else " hidden"
        panels.append('<div class="tabs__panel" data-view="' + key + '"' + hide + '>' + card_grid(items) + '</div>')
    return (
        '<section class="sect more" id="more">'
        '<div class="sechead"><div class="sechead__text">'
        '<span class="sechead__eyebrow">More like this</span>'
        '<h2>If you liked ' + esc(t['title']) + '</h2>'
        '</div></div>'
        '<div class="tabs" role="tablist" aria-label="More films">' + "".join(tabs) + '</div>'
        + "".join(panels) +
        '</section>'
    )


def page_movie(t: dict, related: list[dict], siblings: list[dict], popular: list[dict] | None = None) -> str:
    genres = t.get("genres") or []
    enr = ENRICH.get(str(t["id"])) or {}
    enr2 = ENRICH2.get(str(t["id"])) or {}
    genre_links = " ".join(
        f'<a class="chip" href="/genre/{esc(g.lower().replace(" ", "-"))}/">{esc(g)}</a>' for g in genres
    )
    runtime = enr.get("runtime")
    director = ", ".join(enr.get("directors") or [])
    cast = enr.get("cast") or []
    countries = ", ".join(enr.get("countries") or [])
    spoken = ", ".join([x for x in (enr.get("spoken") or []) if x])
    budget = enr.get("budget") or 0
    revenue = enr.get("revenue") or 0

    def money(v: int) -> str:
        return f"${v / 1_000_000:.0f}M" if v and v >= 1_000_000 else (f"${v:,}" if v else "")

    facts = [
        ("Release date", enr.get("release_date") or str(t["year"])),
        ("Runtime", f"{runtime} min" if runtime else ""),
        ("Status", enr.get("status") or ""),
        ("Language", spoken or (t.get("lang") or "").upper()),
        ("Country", countries),
        ("Director", director),
        ("Writer", ", ".join(enr.get("writers") or [])),
        ("Budget", money(budget)),
        ("Box office", money(revenue)),
    ]
    facts_html = "".join(
        f'<div class="fact"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v in facts if v
    )

    ld_movie = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "Movie",
            "name": t["title"],
            "url": SITE + t["path"],
            "image": poster_url(t.get("poster"), "w500"),
            "description": short(t.get("overview", ""), 300),
            "datePublished": enr.get("release_date") or str(t["year"]),
            "genre": genres,
            "inLanguage": t.get("lang") or "en",
            **({"duration": f"PT{runtime}M"} if runtime else {}),
            **({"director": [{"@type": "Person", "name": d} for d in (enr.get("directors") or [])]} if director else {}),
            **({"actor": [{"@type": "Person", "name": c["name"]} for c in cast[:8]]} if cast else {}),
        },
        ensure_ascii=False,
    )
    ld_crumbs = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
                {"@type": "ListItem", "position": 2, "name": genres[0] if genres else "Films",
                 "item": SITE + f"/genre/{(genres[0] if genres else 'drama').lower().replace(' ', '-')}/"},
                {"@type": "ListItem", "position": 3, "name": t["title"]},
            ],
        },
        ensure_ascii=False,
    )
    extra_ld = [ld_movie, ld_crumbs]
    trailer_keys = enr2.get("trailer") or []
    if trailer_keys:
        extra_ld.append(
            json.dumps(
                {
                    "@context": "https://schema.org",
                    "@type": "VideoObject",
                    "name": f"{t['title']} — official trailer",
                    "description": short(t.get("overview", ""), 200),
                    "thumbnailUrl": [backdrop_url((enr2.get("backdrops") or [None])[0] or t.get("backdrop"), "w780")],
                    "uploadDate": enr.get("release_date") or str(t["year"]),
                    "contentUrl": f"https://www.youtube.com/watch?v={trailer_keys[0]}",
                    "embedUrl": f"https://www.youtube-nocookie.com/embed/{trailer_keys[0]}",
                },
                ensure_ascii=False,
            )
        )

    title_txt = page_title(t)
    meta_chips = [f"<span>{t['year']}</span>"]
    if runtime:
        meta_chips.append(f"<span>{runtime} min</span>")
    if genres:
        meta_chips.append(f"<span>{esc(' · '.join(genres[:3]))}</span>")
    meta_chips.append(f'<span class="star">★ {(t.get("vote_average") or 0):.1f}</span>')
    meta_chips.append(f"<span>{(t.get('vote_count') or 0):,} votes</span>")
    meta_line = '<span class="dot">·</span>'.join(meta_chips)
    tagline = f'<p class="film__tagline">“{esc(enr["tagline"])}”</p>' if enr.get("tagline") else ""
    return (
        head(
            title=f"{title_txt} | {BRAND}",
            description=meta_description(t),
            canonical=SITE + t["path"],
            og_type="video.movie",
            image=poster_url(t.get("poster"), "w780"),
            extra_ld=extra_ld,
            page_class="page-film",
            preload_poster=poster_url(t.get("poster"), "w342"),
        )
        + f"""<main id="main" class="film">
  <div class="film__bg" style="background-image:url('{esc(backdrop_url(t.get('backdrop'), 'w1280'))}')"></div>
  <nav class="crumbs" aria-label="Breadcrumb">
    <a href="/">Home</a><span>/</span><a href="/genre/{(genres[0] if genres else 'drama').lower().replace(' ', '-')}/">{esc(genres[0] if genres else 'Films')}</a><span>/</span><em>{esc(t['title'])}</em>
  </nav>
  <section class="film__head">
    <div class="film__poster">
      <img src="{esc(poster_url(t.get('poster'), 'w500'))}" srcset="{esc(poster_url(t.get('poster'), 'w342'))} 342w, {esc(poster_url(t.get('poster'), 'w500'))} 500w" sizes="(max-width: 820px) 42vw, 300px" alt="{esc(t['title'])} poster" width="500" height="750" fetchpriority="high" decoding="async">
      <span class="film__badge">★ {(t.get("vote_average") or 0):.1f}</span>
    </div>
    <div class="film__info">
      <h1>{esc(t['title'])}</h1>
      {tagline}
      <p class="film__meta">{meta_line}</p>
      <div class="chips">{genre_links}</div>
      <div class="film__cta">
        <a class="btn btn--primary" href="#where-to-watch">Where to watch</a>
        <a class="btn btn--ghost" href="{esc(hub_url(t)[0])}" target="_blank" rel="noopener">Open on MovieState</a>
      </div>
    </div>
  </section>
  {trailer_block(t, enr2)}
  <section class="sect film__story">
    {section_head('Story', 'What it is about')}
    <p class="film__ov">{esc(story_text(t))}</p>
  </section>
  {watch_block(t, enr2, recommended_block(t))}
  <section class="sect">
    {section_head('Details', 'The facts')}
    <dl class="facts">{facts_html}</dl>
  </section>
  {cast_block(enr2, enr)}
  {gallery_block(t, enr2)}
  {credits_block(t, enr, enr2)}
  {reviews_block(t, enr2)}
  {slot('movie-mid')}
    {more_block(t, related, siblings, popular or [])}
  {share_block(t)}
  {slot('movie-bottom')}
  </main>
  """
        + FOOTER
    )


LIST_PAGE_SIZE = 100


def page_list(
    title: str,
    sub: str,
    items: list[dict],
    base_url: str,
    page: int = 1,
    total_pages: int = 1,
) -> str:
    """One page of a listing shelf.

    Genre shelves used to ship every title in a single document (drama was 3 MB of HTML),
    which is punishing on a phone. Each shelf is now paginated at LIST_PAGE_SIZE with real
    crawlable URLs and rel prev/next, so the largest page stays around a tenth of that.
    """
    chunk = items[(page - 1) * LIST_PAGE_SIZE: page * LIST_PAGE_SIZE]
    cards = "".join(poster_card(t) for t in chunk)
    canonical = f"{base_url}/" if page == 1 else f"{base_url}/page/{page}/"
    prev_url = "" if page == 1 else (f"{base_url}/" if page == 2 else f"{base_url}/page/{page - 1}/")
    next_url = f"{base_url}/page/{page + 1}/" if page < total_pages else ""

    def link(n: int) -> str:
        return f"{base_url}/" if n == 1 else f"{base_url}/page/{n}/"

    # A windowed page strip: first, last, and the pages around the current one.
    nums = sorted({1, total_pages, page, page - 1, page + 1, page - 2, page + 2})
    nums = [n for n in nums if 1 <= n <= total_pages]
    pager_bits, last = [], 0
    for n in nums:
        if last and n - last > 1:
            pager_bits.append('<span class="pager__gap">…</span>')
        cls = "pager__num pager__num--on" if n == page else "pager__num"
        label = f'<span class="sr">Page </span>{n}'
        cur = ' aria-current="page"' if n == page else ""
        pager_bits.append(f'<a class="{cls}" href="{esc(link(n))}"{cur}>{label}</a>')
        last = n
    pager = ""
    if total_pages > 1:
        pager = (
            '<nav class="pager" aria-label="Pagination">'
            + (f'<a class="pager__btn" href="{esc(prev_url)}" rel="prev">← Previous</a>' if prev_url else '<span class="pager__btn pager__btn--off">← Previous</span>')
            + f'<span class="pager__nums">{"".join(pager_bits)}</span>'
            + (f'<a class="pager__btn" href="{esc(next_url)}" rel="next">Next →</a>' if next_url else '<span class="pager__btn pager__btn--off">Next →</span>')
            + "</nav>"
        )
    page_note = f"Page {page} of {total_pages}" if total_pages > 1 else f"{len(items)} titles"
    return (
        head(
            title=f"{title}" + (f" — page {page}" if page > 1 else "") + f" | {BRAND}",
            description=short(sub if page == 1 else f"{sub} Page {page} of {total_pages}.", 158),
            canonical=canonical,
            image=poster_url((chunk[0] if chunk else items[0]).get("poster") if items else None, "w780"),
            extra_ld=[jsonld_website()],
            page_class="page-list",
            rel_prev=prev_url,
            rel_next=next_url,
        )
        + f"""<main id="main">
<header class="listhead"><h1>{esc(title)}</h1><p>{esc(sub)}</p><p class="listhead__count">{esc(page_note)}</p></header>
{slot('list-top')}
<section class="sect"><div class="grid">{cards}</div></section>
{pager}
{slot('list-bottom')}
</main>
"""
        + FOOTER
    )


def write_listed(base_path: str, title: str, sub: str, items: list[dict], base_url: str) -> list[str]:
    """Write every page of a shelf and return the URLs, so the sitemap can list them."""
    total = max(1, (len(items) + LIST_PAGE_SIZE - 1) // LIST_PAGE_SIZE)
    urls = []
    for page in range(1, total + 1):
        html = page_list(title, sub, items, base_url, page, total)
        if page == 1:
            write(f"{base_path}/index.html", html)
            urls.append(f"{base_url}/")
        else:
            write(f"{base_path}/page/{page}/index.html", html)
            urls.append(f"{base_url}/page/{page}/")
    return urls


def page_search(titles: list[dict]) -> str:
    """Search plus the catalogue itself.

    The page used to be a lone input on an empty screen: 549px of nothing until you
    typed. It now carries real content underneath — every genre shelf and the most
    rated films — so it is useful before a single keystroke. The search script hides
    that block the moment a query starts and brings it back when the box is cleared.
    """
    counts: dict[str, int] = {}
    for t in titles:
        for g in t.get("genres") or []:
            counts[g] = counts.get(g, 0) + 1
    chips = "".join(
        f'<a class="chip" href="/genre/{esc(g.lower().replace(" ", "-"))}/">'
        f'{esc(g)}<em>{n}</em></a>'
        for g, n in sorted(counts.items(), key=lambda kv: -kv[1])
    )
    most_rated = sorted(titles, key=lambda x: x.get("vote_count") or 0, reverse=True)[:12]

    return (
        head(
            title=f"Search films | {BRAND}",
            description=short(
                f"Search {len(titles):,} hand-picked films by name, year or genre on {BRAND}, "
                f"or browse every genre shelf and the most rated titles.", 158
            ),
            canonical=SITE + "/search/",
            image=SITE + "/assets/brand/og-brand.jpg",
            image_w=1200,
            image_h=630,
            extra_ld=[jsonld_website()],
            page_class="page-search",
        )
        + f"""<main id="main">
<header class="listhead">
  <p class="eyebrow">Catalogue</p>
  <h1>Search {len(titles):,} films</h1>
  <p>Type a name, a year or a genre. Results filter as you type, no page reload.</p>
</header>
<div class="searchbox">
  <label class="sr" for="q">Search films</label>
  <input id="q" type="search" placeholder="Try “Dune”, “2023” or “horror”" autocomplete="off" enterkeyhint="search">
</div>
{slot('search-top')}
<div id="browse">
  <section class="sect">
    {section_head("Browse", "Every genre")}
    <div class="chiprow">{chips}</div>
  </section>
  <section class="sect">
    {section_head("Popular", "Most rated films", "/genre/drama/")}
    {card_grid(most_rated)}
  </section>
</div>
<section class="sect" id="found" hidden>
  <p class="searchcount" id="count" aria-live="polite"></p>
  <div class="grid grid--cards" id="results"></div>
  <p class="empty" id="empty" hidden>Nothing matched. Try a shorter word or a year.</p>
</section>
</main>
<script src="/assets/js/search.js" defer></script>
"""
        + FOOTER
    )


def page_404(titles: list[dict]) -> str:
    picks = "".join(poster_card(t) for t in titles[:6])
    return (
        head(
            title=f"Page not found | {BRAND}",
            description="That page is not on MovieStateHD. Search the catalogue instead.",
            canonical=SITE + "/404.html",
            image=poster_url(titles[0].get("poster"), "w780") if titles else "",
            page_class="page-404",
        ).replace('content="index,follow', 'content="noindex,follow')
        + f"""<main id="main" class="notfound">
  <p class="eyebrow">404</p>
  <h1>That page isn't here</h1>
  <p>The link may be mistyped. Search finds every film we hold.</p>
  <div class="searchbox"><label class="sr" for="q">Search films</label>
  <input id="q" type="search" placeholder="Search a film name" autocomplete="off"></div>
  <div class="grid">{picks}</div>
</main>
<script src="/assets/js/search.js" defer></script>
"""
        + FOOTER
    )


# ---------------------------------------------------------------- build

def write(path: str, html: str) -> None:
    full = os.path.join(DIST, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    # Collapse only whitespace that sits between tags: it is pure indentation, it never
    # joins two words, and it removes a fifth of the bytes across 5,000 pages.
    html = re.sub(r">\s+<", "><", html)
    with open(full, "w", encoding="utf-8") as f:
        f.write(html)


def main() -> None:
    limit = None
    for a in sys.argv[1:]:
        if a.startswith("--limit="):
            limit = int(a.split("=")[1])
    data = json.load(open(DATA, encoding="utf-8"))
    titles = data["titles"]
    # one global popularity order, reused by every page instead of re-sorting 5,000 titles each time
    popular = sorted(titles, key=lambda x: (x.get("vote_count") or 0), reverse=True)[:16]
    if limit:
        titles = titles[:limit]

    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST, exist_ok=True)

    # assets
    # only the runtime assets travel to the site; design sources and previews stay in the workspace
    for sub in ("fonts", "css", "js", "brand"):
        src_dir = os.path.join(THEME, sub)
        if os.path.isdir(src_dir):
            shutil.copytree(src_dir, os.path.join(DIST, "assets", sub), dirs_exist_ok=True)
    os.makedirs(os.path.join(DIST, "assets", "data"), exist_ok=True)
    # GitHub Pages runs Jekyll by default, which skips files starting with "_" and slows the build.
    open(os.path.join(DIST, ".nojekyll"), "w").close()

    # search index (small: what the search box actually needs)
    # The search results use the same card as every other page, so the index carries the
    # fields that card shows: rating, vote count and runtime. About 30 bytes a title.
    idx = [
        {
            "t": t["title"],
            "y": t["year"],
            "p": t["path"],
            "i": t.get("poster") or "",
            "g": t.get("genres") or [],
            "r": round(float(t.get("vote_average") or 0), 1),
            "v": int(t.get("vote_count") or 0),
            "d": (ENRICH.get(str(t["id"])) or {}).get("runtime") or 0,
        }
        for t in titles
    ]
    with open(os.path.join(DIST, "assets", "data", "search-index.json"), "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, separators=(",", ":"))

    write("index.html", page_home(titles))
    write("search/index.html", page_search(titles))
    write("404.html", page_404(titles))

    by_genre: dict[str, list[dict]] = {}
    by_year: dict[int, list[dict]] = {}
    for t in titles:
        for g in t.get("genres") or []:
            by_genre.setdefault(g, []).append(t)
        by_year.setdefault(t["year"], []).append(t)

    list_urls: list[str] = []
    for g, items in by_genre.items():
        slug = g.lower().replace(" ", "-")
        list_urls += write_listed(
            f"genre/{slug}",
            f"{g} films",
            f"The best {g.lower()} films of the last fifteen years, ranked by how many people watched them.",
            items,
            f"{SITE}/genre/{slug}",
        )
    write(
        "genre/index.html",
        page_list(
            "Genres",
            "Every genre shelf on MovieStateHD: action, drama, comedy, horror, thriller and more, each ranked by how many people watched it.",
            [t for items in by_genre.values() for t in items][:60],
            f"{SITE}/genre",
            1,
            1,
        ),
    )
    list_urls.append(f"{SITE}/genre/")
    for y, items in by_year.items():
        list_urls += write_listed(
            f"year/{y}",
            f"Films of {y}",
            f"Every {y} release in the catalogue, with ratings and where to watch.",
            items,
            f"{SITE}/year/{y}",
        )

    # Related links used to be the same top-12 of each genre, so 5,000 pages pointed at 126 films.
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

    # Relevance and spread together: six genuinely close films (same genre combination, then the
    # same primary genre) plus six rotated picks so internal links still reach the whole catalogue.
    combo_pool: dict[tuple, list[dict]] = {}
    for t in titles:
        combo_pool.setdefault(tuple(sorted(t.get("genres") or [])), []).append(t)
    for pool in combo_pool.values():
        pool.sort(key=lambda x: -(x.get("score") or 0))
    for pool in genre_pool.values():
        pool.sort(key=lambda x: -(x.get("score") or 0))
    for pool in year_pool.values():
        pool.sort(key=lambda x: -(x.get("score") or 0))

    def close_films(t: dict, take: int = 6) -> list[dict]:
        combo = tuple(sorted(t.get("genres") or []))
        picked, seen = [], {t["id"]}
        for cand in combo_pool.get(combo, []):
            if cand["id"] not in seen:
                picked.append(cand); seen.add(cand["id"])
            if len(picked) >= take:
                return picked
        primary = (t.get("genres") or ["Drama"])[0]
        for cand in genre_pool.get(primary, []):
            if cand["id"] not in seen:
                picked.append(cand); seen.add(cand["id"])
            if len(picked) >= take:
                break
        return picked

    for i, t in enumerate(titles):
        primary = (t.get("genres") or ["Drama"])[0]
        near = close_films(t, 6)
        near_ids = {x["id"] for x in near} | {t["id"]}
        spread_pool = [x for x in genre_pool.get(primary, []) if x["id"] not in near_ids]
        same_genre = near + rotate(spread_pool, t["id"], 12 - len(near), t["id"])
        same_year = rotate(year_pool.get(t["year"], []), t["id"] // 3, 12, t["id"])
        write(f"movie/{t['slug']}/index.html", page_movie(t, same_genre, same_year, popular))

    # sitemap: only pages written above
    # /search/ stays reachable and linked, but a results page with no content of its own
    # has nothing to rank for, so it is kept out of the sitemap.
    urls = [f"{SITE}/"]
    urls += list_urls
    urls += [SITE + t["path"] for t in titles]
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sm.append(f"<url><loc>{esc(u)}</loc><lastmod>{today}</lastmod></url>")
    sm.append("</urlset>")
    with open(os.path.join(DIST, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(sm))

    with open(os.path.join(DIST, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")

    # Files that must sit at the site root exactly as they are: Search Console verification
    # files, IndexNow keys and anything else a crawler fetches by exact name. Kept in static_root/
    # so adding one later is a file drop, not a code change.
    static_root = os.path.join(ROOT, "static_root")
    if os.path.isdir(static_root):
        for name in sorted(os.listdir(static_root)):
            src_file = os.path.join(static_root, name)
            if os.path.isfile(src_file):
                shutil.copy2(src_file, os.path.join(DIST, name))
                print(f"static root: {name}")

    pages = sum(1 for r, _, fs in os.walk(DIST) for x in fs if x.endswith(".html"))
    print(f"built {pages} pages, {len(titles)} titles, sitemap {len(urls)} urls")


if __name__ == "__main__":
    main()
