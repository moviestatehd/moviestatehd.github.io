"""Build the growth pool for MovieStateHD.

The shipped set is 5,000 titles. This script fills data/candidates.json with the next best
titles from TMDB so later phases can grow the site without re-running the whole selection.

Pool rules:
  - release year 2011-2026
  - has a poster, a backdrop and at least one genre (an overview is optional here; pages
    enrich it at build time)
  - not already in data/index-set.json
  - score = vote_average * log10(votes) with a recency nudge, so the best spares come first
"""
import collections
import json
import math
import os
import re
import time
import unicodedata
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
    return re.sub(r'[^a-z0-9]+', '-', s).strip('-') or 'untitled'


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
    return bool(r.get('poster_path') and r.get('backdrop_path') and r.get('genre_ids') and not r.get('adult'))


def main():
    picked = {t['id'] for t in json.load(open('data/index-set.json'))['titles']}
    genres = {g['id']: g['name'] for g in get('/genre/movie/list').get('genres', [])}
    pool = {}

    def absorb(results):
        for r in results:
            if r['id'] in picked or r['id'] in pool or not usable(r):
                continue
            pool[r['id']] = r

    for year in range(2011, 2027):
        for page in range(1, 26):
            d = get('/discover/movie', sort_by='vote_count.desc',
                    **{'primary_release_date.gte': f'{year}-01-01',
                       'primary_release_date.lte': f'{year}-12-31',
                       'vote_count.gte': 40, 'page': page})
            res = d.get('results', [])
            if not res:
                break
            absorb(res)
        print(f'    {year}: {len(pool)}', flush=True)

    for page in range(1, 11):
        d = get('/discover/movie', sort_by='popularity.desc',
                **{'primary_release_date.gte': '2021-01-01',
                   'primary_release_date.lte': '2026-12-31', 'page': page})
        absorb(d.get('results', []))
    print(f'  জনপ্রিয়তা সুইপের পর: {len(pool)}', flush=True)

    cand = []
    for r in sorted(pool.values(), key=score_of, reverse=True):
        year = int((r.get('release_date') or '0000')[:4] or 0)
        cand.append({
            'id': r['id'], 'type': 'movie', 'title': r.get('title'),
            'year': year,
            'slug': (fold(r.get('title') or '') + '-' + str(year)) if year else fold(r.get('title') or ''),
            'poster': r.get('poster_path'), 'backdrop': r.get('backdrop_path'),
            'overview': (r.get('overview') or '').strip(),
            'vote_average': r.get('vote_average'), 'vote_count': r.get('vote_count'),
            'popularity': r.get('popularity'), 'lang': r.get('original_language'),
            'genre_ids': r.get('genre_ids') or [],
            'genres': [genres[g] for g in (r.get('genre_ids') or []) if g in genres],
            'score': score_of(r),
        })

    json.dump({'built_at': time.strftime('%Y-%m-%d'), 'count': len(cand), 'titles': cand},
              open('data/candidates.json', 'w'), ensure_ascii=False, indent=0)
    by_year = collections.Counter(c['year'] for c in cand)
    print(f'  DONE ক্যান্ডিডেট: {len(cand)} | বছর: {min(by_year)}-{max(by_year)} | প্রতি বছর গড় {len(cand)//max(1,len(by_year))}')


if __name__ == '__main__':
    main()
