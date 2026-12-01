# MovieStateHD

A static movie guide for **moviestatehd.github.io**. Every page is generated at build time from
TMDB data that is cached in this repository, so the live site makes **zero API calls** and needs
**no server, no database and no admin panel**.

## What lives here

```
data/index-set.json      the catalogue: 5,000 films, one canonical path each
data/enrich.json         runtime, crew, cast, budget, providers per title (cached from TMDB)
data/candidates.json     spare titles ready to be promoted into the catalogue
src/build.py             generates the whole static site into dist/
src/enrich.py            fills data/enrich.json from TMDB (needs keys, run rarely)
src/verify.py            audits every generated page; exits 1 if anything is broken
theme/                   design tokens, site CSS, JS, brand SVGs, fonts
.github/workflows/       Pages deploy (key-free) and manual enrichment
```

`dist/` is generated and is **not** committed.

## Build

```bash
python3 src/build.py     # ~17s for 5,039 pages
python3 src/verify.py    # 0 problems expected
```

## Adding titles later

1. Pick titles from `data/candidates.json` (3,087 ready, zero overlap) or fetch new ones.
2. Append them to `data/index-set.json` keeping `id`, `path`, `slug`, `year`, `genres`, `poster`.
3. Run the **Enrich titles** workflow once so `data/enrich.json` covers the new ids.
4. Push: the deploy workflow rebuilds and republishes.

Never edit `data/enrich.json` by hand; it is machine-written.

## Design rules

| Token | Dark | Bright |
|---|---|---|
| Brand accent | `#ff0055` | `#5500ff` |
| Button fill (white label) | `#e60049` | `#5500ff` |

The button fill is deeper than the brand accent on purpose: white text on `#ff0055` measures
3.9:1 and fails WCAG AA, while `#e60049` measures 4.71:1. The brand colour stays on glows,
borders, links and focus rings.

Every interactive control is at least 44px tall on phones and tablets, 32px or more on desktop.

## SEO rules

- One canonical path per film: `/movie/<slug>-<year>/`. No id variants, no duplicate slugs.
- Self-referencing canonical, OG/Twitter tags with the real TMDB poster, JSON-LD
  (`Movie` + `BreadcrumbList` on titles, `WebSite` + `Organization` on the home page).
- `sitemap.xml` is generated from the pages that were actually written, so it can never
  point at a 404.
- The 404 page is `noindex,follow`.

## What this site deliberately does not have

- No watch or download pages: the film page links to `movie-state.pages.dev` for streaming and
  to a legal provider search.
- No admin panel: content changes are commits.
- Ad slots exist as empty `.ms-slot` markers; the ad code is added per domain when needed.
