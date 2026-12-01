"""Patch build.py: richer home and film pages.

Both pages gain real sections (stat strip, numbered chart, fact table, cast, providers, related
grid) so a title page is genuinely informative instead of a poster and a paragraph.
"""
P = "src/build.py"
s = open(P).read()

HOME = '''def page_home(titles: list[dict]) -> str:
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
        f'<img src="{esc(poster_url(t.get("poster"), "w92"))}" alt="" width="48" height="72" loading="lazy" decoding="async">'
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
            image=poster_url(hero.get("poster"), "w780"),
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


'''

MOVIE = '''def page_movie(t: dict, related: list[dict], siblings: list[dict]) -> str:
    genres = t.get("genres") or []
    enr = ENRICH.get(str(t["id"])) or {}
    genre_links = " ".join(
        f'<a class="chip" href="/genre/{esc(g.lower().replace(" ", "-"))}/">{esc(g)}</a>' for g in genres
    )
    runtime = enr.get("runtime")
    director = ", ".join(enr.get("directors") or [])
    writers = ", ".join(enr.get("writers") or [])
    cast = enr.get("cast") or []
    providers = enr.get("providers") or []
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
        ("Writer", writers),
        ("Budget", money(budget)),
        ("Box office", money(revenue)),
    ]
    facts_html = "".join(
        f'<div class="fact"><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v in facts if v
    )
    cast_html = "".join(
        f'<li><strong>{esc(c["name"])}</strong><span>{esc(c["role"])}</span></li>' for c in cast[:8]
    )
    providers_html = "".join(f'<span class="prov">{esc(p)}</span>' for p in providers)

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
            "aggregateRating": {
                "@type": "AggregateRating",
                "ratingValue": round(float(t.get("vote_average") or 0), 1),
                "ratingCount": int(t.get("vote_count") or 0),
                "bestRating": 10,
                "worstRating": 1,
            },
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
    title_txt = f"{t['title']} ({t['year']}) — Story, Cast, Rating & Where to Watch"
    meta_chips = [f"<span>{t['year']}</span>"]
    if runtime:
        meta_chips.append(f"<span>{runtime} min</span>")
    if genres:
        meta_chips.append(f"<span>{esc(' · '.join(genres[:3]))}</span>")
    meta_chips.append(f'<span class="star">★ {(t.get("vote_average") or 0):.1f}</span>')
    meta_chips.append(f'<span>{(t.get("vote_count") or 0):,} votes</span>')
    meta_line = '<span class="dot">·</span>'.join(meta_chips)
    tagline = f'<p class="film__tagline">“{esc(enr["tagline"])}”</p>' if enr.get("tagline") else ""
    return (
        head(
            title=f"{title_txt} | {BRAND}",
            description=meta_description(t),
            canonical=SITE + t["path"],
            og_type="video.movie",
            image=poster_url(t.get("poster"), "w780"),
            extra_ld=[ld_movie, ld_crumbs],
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
      <img src="{esc(poster_url(t.get('poster'), 'w500'))}" alt="{esc(t['title'])} poster" width="500" height="750" fetchpriority="high" decoding="async">
      <span class="film__badge">HD</span>
    </div>
    <div class="film__info">
      <h1>{esc(t['title'])}</h1>
      {tagline}
      <p class="film__meta">{meta_line}</p>
      <div class="chips">{genre_links}</div>
      <div class="film__cta">
        <a class="btn btn--primary" href="https://movie-state.pages.dev/m/movie/{t['id']}/" target="_blank" rel="noopener">Watch options</a>
        <a class="btn btn--ghost" href="{esc(legal_url(t['title'], t['year']))}" target="_blank" rel="noopener">Legal streaming</a>
      </div>
      {f'<div class="film__providers"><span class="film__provlabel">Streaming on</span>{providers_html}</div>' if providers_html else ''}
    </div>
  </section>
  <section class="sect film__story">
    {section_head('Story', 'What it is about')}
    <p class="film__ov">{esc(t.get('overview') or '')}</p>
  </section>
  <section class="sect">
    {section_head('Details', 'The facts')}
    <dl class="facts">{facts_html}</dl>
  </section>
  {f'<section class="sect"><div class="sechead"><div class="sechead__text"><span class="sechead__eyebrow">Cast</span><h2>Who is in it</h2></div></div><ul class="castlist">{cast_html}</ul></section>' if cast_html else ''}
  {slot('movie-mid')}
  <section class="sect">
    {section_head('More like this', f'Films close to {t["title"]}')}
    {card_grid(related)}
  </section>
  {slot('movie-bottom')}
  </main>
  """
        + FOOTER
    )


'''

a = s.index("def page_home(")
b = s.index("def page_movie(")
c = s.index("def page_list(")
s = s[:a] + HOME + s[b:c] + MOVIE + s[c:]
open(P, "w").write(s)
print("  page_home + page_movie replaced")
