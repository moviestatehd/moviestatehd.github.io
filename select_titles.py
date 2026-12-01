import json, os, time, urllib.request, urllib.parse, math, re, unicodedata, random
KEYS = [k for k in (os.environ.get('TMDB_KEY_1'), os.environ.get('TMDB_KEY_2'), os.environ.get('TMDB_KEY_3'), os.environ.get('TMDB_KEY')) if k]
ki = 0
def get(path, **params):
    global ki
    for attempt in range(4):
        k = KEYS[ki % len(KEYS)]; ki += 1
        q = urllib.parse.urlencode({'api_key': k, **params})
        try:
            with urllib.request.urlopen(f'https://api.themoviedb.org/3{path}?{q}', timeout=25) as r:
                return json.load(r)
        except Exception as e:
            if attempt == 3: raise
            time.sleep(1.2)

def slug(t, y):
    s = unicodedata.normalize('NFKD', t).encode('ascii', 'ignore').decode()
    s = s.replace("'", '').replace('’', '')
    s = re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
    return f'{s}-{y}' if y else s

genres = {g['id']: g['name'] for g in get('/genre/movie/list')['genres']}
print(f'  জেনার: {len(genres)}')

pool = {}
def add(results, tag):
    n = 0
    for r in results:
        i = r.get('id')
        if not i: continue
        d = (r.get('release_date') or '')[:4]
        if not d: continue
        y = int(d)
        if y < 2011 or y > 2026: continue
        if not r.get('title'): continue
        if i not in pool:
            pool[i] = r; pool[i]['_tags'] = {tag}; n += 1
        else:
            pool[i]['_tags'].add(tag)
    return n

print('  পুল নামাচ্ছি (বছর ধরে ধরে)...')
# প্রতি বছরে গভীর স্ক্যান: ভোট সংখ্যা অনুযায়ী
for year in range(2011, 2027):
    for p in range(1, 26):
        try:
            res = get('/discover/movie', sort_by='vote_count.desc',
                      **{'primary_release_date.gte': f'{year}-01-01',
                         'primary_release_date.lte': f'{year}-12-31',
                         'vote_count.gte': '40'}, page=p)['results']
        except Exception:
            break
        if not res: break
        add(res, f'y{year}')
    print(f'    {year}: পুল {len(pool)}', flush=True)
# সাম্প্রতিক ৫ বছর: জনপ্রিয়তা অনুযায়ী
for year in range(2021, 2027):
    for p in range(1, 16):
        res = get('/discover/movie', sort_by='popularity.desc',
                  **{'primary_release_date.gte': f'{year}-01-01',
                     'primary_release_date.lte': f'{year}-12-31'}, page=p)['results']
        if not res: break
        add(res, 'hot5')
for p in range(1, 11):
    add(get('/trending/movie/week', page=p)['results'], 'trending')
for p in range(1, 6):
    add(get('/movie/top_rated', page=p)['results'], 'toprated')
print(f'  পুলে মোট: {len(pool)}')

def score(r):
    va = r.get('vote_average') or 0; vc = r.get('vote_count') or 0; pop = r.get('popularity') or 0
    y = int((r.get('release_date') or '0000')[:4])
    s = va * math.log10(vc + 10)
    if y >= 2021: s *= 1.18
    if 'trending' in r['_tags'] or 'hot5' in r['_tags']: s *= 1.08
    s += min(pop, 500) / 100
    return s

for r in pool.values(): r['_score'] = score(r)
ranked = sorted(pool.values(), key=lambda r: r['_score'], reverse=True)

TARGET = 5000
MIN_PER_GENRE = 110
chosen = []
chosen_ids = set()
# ১) জেনার ন্যূনতম
for gid in genres:
    need = MIN_PER_GENRE
    for r in ranked:
        if need <= 0: break
        if r['id'] in chosen_ids: continue
        if gid in (r.get('genre_ids') or []):
            chosen.append(r); chosen_ids.add(r['id']); need -= 1
print(f'  জেনার-ফিলের পর: {len(chosen)}')
# ২) স্কোর অনুযায়ী বাকি
for r in ranked:
    if len(chosen) >= TARGET: break
    if r['id'] in chosen_ids: continue
    chosen.append(r); chosen_ids.add(r['id'])
print(f'  চূড়ান্ত: {len(chosen)}')

out = []
seen_paths = set()
for r in chosen:
    y = int((r.get('release_date') or '0000')[:4])
    p = f"/movie/{slug(r['title'], y)}/"
    if p in seen_paths: p = f"/movie/{slug(r['title'], y)}-{r['id']}/"
    seen_paths.add(p)
    out.append({
        'id': r['id'], 'type': 'movie', 'title': r['title'],
        'original_title': r.get('original_title'),
        'year': y, 'path': p, 'slug': p.strip('/').split('/')[-1],
        'poster': r.get('poster_path'), 'backdrop': r.get('backdrop_path'),
        'overview': (r.get('overview') or '')[:600],
        'vote_average': round(r.get('vote_average') or 0, 1),
        'vote_count': r.get('vote_count') or 0,
        'popularity': round(r.get('popularity') or 0, 1),
        'lang': r.get('original_language'),
        'genres': [genres[g] for g in (r.get('genre_ids') or []) if g in genres],
        'genre_ids': r.get('genre_ids') or [],
        'score': round(r['_score'], 2),
        'tags': sorted(r['_tags']),
    })
out.sort(key=lambda x: x['score'], reverse=True)
for i, t in enumerate(out, 1): t['rank'] = i

os.makedirs('data', exist_ok=True)
json.dump({'built_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'rule': 'best of 2011-2026 + popular/hyped 2021-2026, genre-balanced',
           'count': len(out), 'titles': out},
          open('data/index-set.json','w'), ensure_ascii=False, indent=1)
print(f'  লেখা হয়েছে: data/index-set.json ({len(out)})')
