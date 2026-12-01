import base64, json, os, urllib.request, html
K = os.environ.get('TMDB_KEY_1') or os.environ.get('TMDB_KEY')
tokens = open('theme/tokens.css').read()
comps  = open('theme/components.css').read()
def b64(p): return base64.b64encode(open(p,'rb').read()).decode()
man, inter = b64('theme/fonts/manrope-var.woff2'), b64('theme/fonts/inter-var.woff2')

d = json.load(urllib.request.urlopen(f"https://api.themoviedb.org/3/movie/popular?api_key={K}&page=1", timeout=25))
items = [r for r in d['results'] if r.get('poster_path')][:8]
hero = items[0]
def img(p, size='w342'): return f"https://image.tmdb.org/t/p/{size}{p}"

def card(m, i):
    title = html.escape(m['title']); year = (m.get('release_date') or '')[:4]
    vote = f"{m.get('vote_average',0):.1f}"
    return f"""<a class="ms-card" href="#">
  <div class="ms-card__art">
    <span class="ms-card__badge">HD</span>
    <img src="{img(m['poster_path'])}" alt="{title} poster" loading="lazy" decoding="async">
    <span class="ms-card__play" aria-hidden="true"><svg width="16" height="16" viewBox="0 0 24 24" fill="#fff"><path d="M8 5v14l11-7z"/></svg></span>
    <span class="ms-card__rank">{i+1}</span>
  </div>
  <div class="ms-card__body">
    <h3 class="ms-card__title">{title}</h3>
    <div class="ms-card__meta"><span>{year}</span><span>·</span><span>★ {vote}</span></div>
  </div>
</a>"""

def panel(theme, label, accent_name, accent_hex):
    cards = "".join(card(m, i) for i, m in enumerate(items))
    return f"""<section class="panel" data-theme="{theme}">
  <div class="panel__label">{label} · accent <b style="color:var(--accent-btn)">{accent_hex}</b></div>
  <header class="hdr">
    <div class="brand">
      <span class="brand__mark"></span>
      <span class="brand__word">MovieState<b>HD</b></span>
    </div>
    <nav class="hdr__nav"><a href="#">Films</a><a href="#">TV</a><a href="#">Genres</a></nav>
    <button class="ms-btn ms-btn--ghost hdr__theme" aria-label="Theme">◐</button>
  </header>

  <div class="hero ms-hero">
    <img class="ms-hero__img" src="{img(hero['backdrop_path'],'w780')}" alt="">
    <div class="ms-hero__veil"></div>
    <div class="ms-hero__in">
      <span class="ms-hero__kicker">Now trending</span>
      <h1 class="ms-hero__title">{html.escape(hero['title'])}</h1>
      <div class="ms-hero__meta"><span>{(hero.get('release_date') or '')[:4]}</span><span>·</span><span>★ {hero.get('vote_average',0):.1f}</span><span>·</span><span>2h 12m</span></div>
      <div class="ms-hero__cta">
        <a class="ms-btn" href="#">Watch options</a>
        <a class="ms-btn ms-btn--ghost" href="#">Details</a>
      </div>
    </div>
  </div>

  <div class="ms-slot">ad slot · banner</div>

  <div class="ms-sec">
    <div class="ms-sec__head"><h2 class="ms-sec__title">Most hyped this week</h2><a class="ms-sec__more" href="#">See all</a></div>
    <div class="ms-rail">{cards}</div>
  </div>
</section>"""

doc = f"""<!doctype html><html lang="en" data-theme="dark"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>MovieStateHD — Phase 1 preview</title>
<style>
@font-face{{font-family:"Manrope";src:url(data:font/woff2;base64,{man}) format("woff2");font-weight:200 800;font-display:swap}}
@font-face{{font-family:"Inter";src:url(data:font/woff2;base64,{inter}) format("woff2");font-weight:100 900;font-display:swap}}
{tokens}
{comps}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--txt);font-family:var(--font-ui);-webkit-font-smoothing:antialiased}}
.wrap{{max-width:1180px;margin:0 auto;padding:18px 16px 40px}}
.page-h{{display:flex;align-items:center;gap:10px;margin:0 0 14px;font-size:13px;color:var(--txt-3)}}
.page-h b{{color:var(--txt);font-weight:700}}
.panel{{background:var(--bg);color:var(--txt);border-radius:22px;padding:16px;margin-bottom:22px;border:1px solid var(--line);position:relative}}
.panel__label{{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--txt-3);margin-bottom:12px}}
.hdr{{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 0 14px}}
.brand{{display:flex;align-items:center;gap:9px}}
.brand__mark{{width:30px;height:30px;border-radius:9px;background:linear-gradient(145deg,var(--accent),var(--accent-btn-hover));box-shadow:0 6px 18px rgba(255,0,85,.35);position:relative}}
.brand__mark::after{{content:"";position:absolute;inset:0;margin:auto;width:0;height:0;border-left:9px solid #fff;border-top:6px solid transparent;border-bottom:6px solid transparent;margin-left:11px}}
.brand__word{{font-family:var(--font-display);font-weight:800;font-size:17px;letter-spacing:-.03em}}
.brand__word b{{color:var(--accent-text);font-weight:800}}
.hdr__nav{{display:none;gap:18px;font-size:14px}}
.hdr__nav a{{color:var(--txt-2);text-decoration:none}}
.hdr__theme{{width:var(--tap);min-height:var(--tap);padding:0;font-size:15px}}
@media(min-width:700px){{.hdr__nav{{display:flex}}}}
.ms-sec{{margin-top:22px}}
</style></head>
<body><div class="wrap">
<div class="page-h"><b>MovieStateHD</b> · ফেজ ১ প্রিভিউ — বাটনে সাদা লেখা, নতুন পোস্টার কার্ড</div>
{panel('dark','ডার্ক মোড','brand','#ff0055')}
{panel('light','ব্রাইট মোড','brand','#5500ff')}
</div></body></html>"""
open('theme/preview.html','w').write(doc)
print('  preview.html:', round(len(doc)/1024), 'KB | পোস্টার:', len(items))
