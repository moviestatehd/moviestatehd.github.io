"""Phase 2 completion: clean the 5,000-title set and leave a growth pool behind.

- rebuilds a spare pool from TMDB (per-year vote sweeps, 2011-2026)
- replaces records with no poster / no backdrop / no genres
- resolves same-title+year duplicates by keeping the higher score
- trims slugs longer than 70 characters without losing the year suffix
- fills overviews shorter than 80 characters from the detail endpoint
- writes data/index-set.json, data/candidates.json and data/selection-report.json
"""
import collections
import json
import math
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

KEYS = [k for k in (
    os.environ.get('TMDB_KEY_1'),
    os.environ.get('TMDB_KEY_2'),
    os.environ.get('TMDB_KEY_3'),
) if k]
if not KEYS:
    raise SystemExit('no TMDB key in env')

_ki = 0


def get(path, **params):
    """One TMDB call with key rotation and a small retry budget."""
    global _ki
    for attempt in range(4):
        params['api_key'] = KEYS[_ki % len(KEYS)]
        url = 'https://api.themoviedb.org/3' + path + '?' + urllib.parse.urlencode(params)
        try:
            with urllib.request.urlopen(url, timeout=25) as r:
                return json.load(r)
        except Exception:
            _ki += 1
            time.sleep(0.4 * (attempt + 1))
    return {}


def fold(s):
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()
    s = re.sub(r"['\u2019\u02bc`\u00b4]", '', s.lower())
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s or 'untitled'


def slug_for(title, year, maxlen=70):
    base = fold(title)
    year = str(year or '')
    if year and len(base) + len(year) + 1 > maxlen:
        base = base[: max(10, maxlen - len(year) - 1)].rsplit('-', 1)[0] or base[:20]
    return (base + '-' + year) if year else base


def score_of(r):
    votes = r.get('vote_count') or 0
    avg = r.get('vote_average') or 0
    pop = r.get('popularity') or 0
    year = int((r.get('release_date') or '0000')[:4] or 0)
    s = avg * math.log10(votes + 10) + min(pop, 200) / 400.0
    if year >= 2021:
        s *= 1.12
    return round(s, 4)


def usable(r):
    return bool(
        r.get('poster_path')
        and r.get('backdrop_path')
        and r.get('genre_ids')
        and len((r.get('overview') or '').strip()) >= 80
        and not r.get('adult')
    )


def main():
    data = json.load(open('data/index-set.json'))
    titles = data['titles']
    have_ids = {t['id'] for t in titles}
    genres = {g['id']: g['name'] for g in get('/genre/movie/list').get('genres', [])}
    print(f'  বর্তমান: {len(titles)} | জেনার: {len(genres)}')

    # 1. spare pool, per year, by vote count
    pool = {}
    years = list(range(2011, 2027))
    for i, year in enumerate(years, 1):
        for page in range(1, 9):
            d = get('/discover/movie',
                    sort_by='vote_count.desc',
                    **{'primary_release_date.gte': f'{year}-01-01',
                       'primary_release_date.lte': f'{year}-12-31',
                       'vote_count.gte': 40, 'page': page})
            res = d.get('results', [])
            if not res:
                break
            for r in res:
                if r['id'] in have_ids or r['id'] in pool:
                    continue
                if usable(r):
                    pool[r['id']] = r
        print(f'    {year}: স্পেয়ার {len(pool)}', flush=True)

    spares = sorted(pool.values(), key=score_of, reverse=True)
    print(f'  মোট স্পেয়ার: {len(spares)}')

    # 2. drop unusable records
    def bad(t):
        return not t.get('poster') or not t.get('backdrop') or not t.get('genres')

    kept, dropped = [], []
    for t in titles:
        (dropped if bad(t) else kept).append(t)
    print(f'  বাদ: {len(dropped)} | থাকল: {len(kept)}')

    # 3. same title+year duplicates: keep the higher score
    seen = {}
    deduped = []
    for t in sorted(kept, key=lambda x: x.get('score') or 0, reverse=True):
        key = (t['title'].lower().strip(), t['year'])
        if key in seen:
            dropped.append(t)
            continue
        seen[key] = True
        deduped.append(t)
    print(f'  ডুপ্লিকেট বাদ: {len(dropped)}')

    # 4. refill from spares
    need = 5000 - len(deduped)
    refill = []
    for r in spares:
        if need <= 0:
            break
        if r['id'] in {t['id'] for t in deduped}:
            continue
        refill.append(r)
        need -= 1
    print(f'  রিফিল: {len(refill)} | বাকি দরকার: {need}')

    for r in refill:
        year = int((r.get('release_date') or '0000')[:4] or 0)
        deduped.append({
            'id': r['id'], 'type': 'movie', 'title': r.get('title') or 'Untitled',
            'original_title': r.get('original_title') or r.get('title') or '',
            'year': year,
            'poster': r.get('poster_path'), 'backdrop': r.get('backdrop_path'),
            'overview': (r.get('overview') or '').strip(),
            'vote_average': r.get('vote_average'), 'vote_count': r.get('vote_count'),
            'popularity': r.get('popularity'), 'lang': r.get('original_language'),
            'genre_ids': r.get('genre_ids') or [],
            'genres': [genres[g] for g in (r.get('genre_ids') or []) if g in genres],
            'score': score_of(r), 'source': 'refill',
        })

    # 5. clean slugs + paths, keep them unique
    used = {}
    for t in deduped:
        slug = slug_for(t['title'], t['year'])
        if slug in used:
            slug = f"{slug}-{t['id']}"
        used[slug] = True
        t['slug'] = slug
        t['path'] = f"/movie/{slug}/"

    # 6. overviews under 80 characters get the detail endpoint
    thin = [t for t in deduped if len((t.get('overview') or '').strip()) < 80]
    print(f'  ছোট ওভারভিউ: {len(thin)}', flush=True)
    fixed = 0
    for t in thin:
        d = get(f"/movie/{t['id']}")
        ov = (d.get('overview') or '').strip()
        if len(ov) > len((t.get('overview') or '').strip()):
            t['overview'] = ov
            fixed += 1
        if d.get('runtime'):
            t['runtime'] = d['runtime']
        if d.get('tagline'):
            t['tagline'] = d['tagline'].strip()
        if not t.get('genres') and d.get('genres'):
            t['genres'] = [g['name'] for g in d['genres']]
            t['genre_ids'] = [g['id'] for g in d['genres']]
    print(f'  ওভারভিউ ঠিক হয়েছে: {fixed}')

    # 7. rank + tags
    deduped.sort(key=lambda x: x.get('score') or 0, reverse=True)
    for i, t in enumerate(deduped, 1):
        t['rank'] = i
        tags = list(t.get('genres') or [])
        if (t.get('vote_count') or 0) >= 5000:
            tags.append('Most voted')
        if t['year'] >= 2021 and (t.get('popularity') or 0) >= 60:
            tags.append('Trending')
        if (t.get('vote_average') or 0) >= 7.8 and (t.get('vote_count') or 0) >= 1000:
            tags.append('Top rated')
        t['tags'] = sorted(set(tags))

    # 8. write
    data['titles'] = deduped
    data['count'] = len(deduped)
    data['built_at'] = time.strftime('%Y-%m-%d')
    json.dump(data, open('data/index-set.json', 'w'), ensure_ascii=False, indent=0)

    picked = {t['id'] for t in deduped}
    cand = []
    for r in spares:
        if r['id'] in picked:
            continue
        year = int((r.get('release_date') or '0000')[:4] or 0)
        cand.append({
            'id': r['id'], 'type': 'movie', 'title': r.get('title'),
            'year': year, 'poster': r.get('poster_path'),
            'backdrop': r.get('backdrop_path'), 'overview': (r.get('overview') or '').strip(),
            'vote_average': r.get('vote_average'), 'vote_count': r.get('vote_count'),
            'popularity': r.get('popularity'), 'lang': r.get('original_language'),
            'genre_ids': r.get('genre_ids') or [],
            'genres': [genres[g] for g in (r.get('genre_ids') or []) if g in genres],
            'score': score_of(r),
        })
    json.dump({'built_at': time.strftime('%Y-%m-%d'), 'count': len(cand), 'titles': cand},
              open('data/candidates.json', 'w'), ensure_ascii=False, indent=0)

    rep = {
        'built_at': data['built_at'],
        'count': len(deduped),
        'dropped': len(dropped),
        'refilled': len(refill),
        'candidates_ready': len(cand),
        'unique_ids': len({t['id'] for t in deduped}),
        'unique_paths': len({t['path'] for t in deduped}),
        'no_poster': sum(1 for t in deduped if not t.get('poster')),
        'no_backdrop': sum(1 for t in deduped if not t.get('backdrop')),
        'no_genres': sum(1 for t in deduped if not t.get('genres')),
        'thin_overview': sum(1 for t in deduped if len((t.get('overview') or '').strip()) < 80),
        'long_paths': sum(1 for t in deduped if len(t['path']) > 70),
        'dupe_title_year': sum(1 for k, v in collections.Counter(
            (t['title'].lower().strip(), t['year']) for t in deduped).items() if v > 1),
        'by_year': dict(sorted(collections.Counter(t['year'] for t in deduped).items())),
        'by_genre': dict(collections.Counter(g for t in deduped for g in t['genres']).most_common()),
        'votes': {
            'min': min(t['vote_count'] for t in deduped),
            'median': sorted(t['vote_count'] for t in deduped)[len(deduped) // 2],
            'max': max(t['vote_count'] for t in deduped),
        },
        'top10': [{'rank': t['rank'], 'title': t['title'], 'year': t['year'],
                   'path': t['path'], 'votes': t['vote_count']} for t in deduped[:10]],
    }
    json.dump(rep, open('data/selection-report.json', 'w'), ensure_ascii=False, indent=1)
    print(f"  DONE {rep['count']} | পোস্টার নেই {rep['no_poster']} | ব্যাকড্রপ নেই {rep['no_backdrop']} | জেনার নেই {rep['no_genres']}")
    print(f"  ছোট ওভারভিউ {rep['thin_overview']} | লম্বা URL {rep['long_paths']} | ডুপ্লিকেট {rep['dupe_title_year']} | স্পেয়ার {rep['candidates_ready']}")


if __name__ == '__main__':
    main()
