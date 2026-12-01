"""One-time enrichment: pull the detail fields a premium page needs, and cache them.

The index set is deliberately lean (it is the search index too), so runtime, crew, budget,
revenue and providers are fetched once per title and stored in data/enrich.json. The build
reads that cache and never calls TMDB, which keeps the static build fast and offline-safe.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = [k for k in (os.environ.get("TMDB_KEY_1"), os.environ.get("TMDB_KEY_2"), os.environ.get("TMDB_KEY_3")) if k]
STATE = {"i": 0}


def get(path: str, **params):
    params["api_key"] = KEYS[STATE["i"] % len(KEYS)]
    url = "https://api.themoviedb.org/3" + path + "?" + urllib.parse.urlencode(params)
    for _ in range(3):
        try:
            with urllib.request.urlopen(url, timeout=25) as r:
                return json.load(r)
        except Exception:
            STATE["i"] += 1
            time.sleep(0.4)
    return {}


def pick_providers(payload: dict) -> list[str]:
    """Flatrate providers from the first region that has any, so the page can list real names."""
    results = (payload or {}).get("results") or {}
    for region in ("US", "GB", "IN", "CA", "AU", "BD"):
        block = results.get(region) or {}
        names = [p.get("provider_name") for p in (block.get("flatrate") or []) if p.get("provider_name")]
        if names:
            return names[:6]
    for region, block in results.items():
        names = [p.get("provider_name") for p in ((block or {}).get("flatrate") or []) if p.get("provider_name")]
        if names:
            return names[:6]
    return []


def enrich_one(mid: int) -> dict:
    raw = get(f"/movie/{mid}", append_to_response="credits,watch/providers")
    if not raw:
        return {}
    crew = (raw.get("credits") or {}).get("crew") or []
    cast = (raw.get("credits") or {}).get("cast") or []
    directors = [c.get("name") for c in crew if c.get("job") == "Director" and c.get("name")][:2]
    writers = [c.get("name") for c in crew if c.get("job") in ("Screenplay", "Writer") and c.get("name")][:2]
    return {
        "runtime": raw.get("runtime") or None,
        "status": raw.get("status") or "",
        "tagline": (raw.get("tagline") or "").strip(),
        "budget": raw.get("budget") or 0,
        "revenue": raw.get("revenue") or 0,
        "release_date": raw.get("release_date") or "",
        "original_language": raw.get("original_language") or "",
        "countries": [c.get("name") for c in (raw.get("production_countries") or []) if c.get("name")][:3],
        "spoken": [c.get("english_name") or c.get("name") for c in (raw.get("spoken_languages") or [])][:3],
        "directors": directors,
        "writers": writers,
        "cast": [{"name": c.get("name"), "role": c.get("character") or ""} for c in cast[:8]],
        "providers": pick_providers(raw.get("watch/providers") or {}),
        "homepage": raw.get("homepage") or "",
    }


def main() -> None:
    """Fill the cache in parallel. Eight workers keep us well inside TMDB's rate limit while
    turning a half-hour job into a few minutes; progress is written every 200 titles so an
    interrupted run never loses work."""
    from concurrent.futures import ThreadPoolExecutor, as_completed

    limit = int(next((a.split("=")[1] for a in sys.argv if a.startswith("--limit=")), "0"))
    titles = json.load(open(os.path.join(ROOT, "data", "index-set.json")))["titles"]
    if limit:
        titles = titles[:limit]
    cache_path = os.path.join(ROOT, "data", "enrich.json")
    cache = {}
    if os.path.exists(cache_path):
        cache = json.load(open(cache_path))

    todo = [t for t in titles if not cache.get(str(t["id"]))]
    print(f"  todo {len(todo)} of {len(titles)}", flush=True)
    done = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(enrich_one, t["id"]): t["id"] for t in todo}
        for fut in as_completed(futures):
            tid = futures[fut]
            try:
                data = fut.result()
            except Exception:
                data = None
            if data:
                cache[str(tid)] = data
            done += 1
            if done % 200 == 0:
                json.dump(cache, open(cache_path, "w"), ensure_ascii=False)
                print(f"  {done}/{len(todo)} | cache {len(cache)}", flush=True)
    json.dump(cache, open(cache_path, "w"), ensure_ascii=False)
    print(f"  DONE enriched {done} | cache total {len(cache)} | {round(os.path.getsize(cache_path)/1024)} KB", flush=True)


if __name__ == "__main__":
    main()
