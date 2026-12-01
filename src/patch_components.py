"""Patch build.py: richer cards, real grids, and informative page sections.

Kept as a separate, repeatable script so the generator source stays readable and the change is
auditable — every replacement is anchored on an exact function signature and must match once.
"""
import re

P = "src/build.py"
s = open(P).read()

# ---------------------------------------------------------------- 1. enrichment cache
if "ENRICH_PATH" not in s:
    s = s.replace(
        'DATA = os.path.join(ROOT, "data", "index-set.json")',
        'DATA = os.path.join(ROOT, "data", "index-set.json")\n'
        'ENRICH_PATH = os.path.join(ROOT, "data", "enrich.json")\n'
        'ENRICH = json.load(open(ENRICH_PATH)) if os.path.exists(ENRICH_PATH) else {}',
        1,
    )

# ---------------------------------------------------------------- 2. card + grid helpers
NEW_COMPONENTS = '''def poster_card(t: dict, rank: int | None = None, eager: bool = False) -> str:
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
      <img src="{esc(poster_url(t.get('poster'), 'w342'))}" alt="{esc(t['title'])} poster" width="342" height="513"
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


'''

start = s.index("def poster_card(")
end = s.index("# ---------------------------------------------------------------- pages")
s = s[:start] + NEW_COMPONENTS + s[end:]

open(P, "w").write(s)
print("  components replaced:", s.count("def section_head"), "section_head,", s.count("def card_grid"), "card_grid")
