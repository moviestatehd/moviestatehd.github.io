#!/usr/bin/env python3
"""Second enrichment pass for MovieStateHD.

Adds what the premium movie page needs but data/enrich.json does not carry:
YouTube trailer keys, backdrop gallery, cast portraits, TMDB reviews, production
companies and per-region watch providers (Tier 1: US/GB/CA/AU).

Two TMDB calls per title, resumable, key rotation on 429/401, and a time budget so
it can be driven in short batches from the shell.

    python3 src/enrich2.py --budget 280
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = DATA / "enrich2.json"
OUT_GZ = DATA / "enrich2.json.gz"

KEYS = [os.environ.get(f"TMDB_KEY_{i}") for i in (1, 2, 3)]
KEYS = [k for k in KEYS if k]
if not KEYS:
    sys.exit("no TMDB keys in the environment")

REGIONS = ("US", "GB", "CA", "AU")
API = "https://api.themoviedb.org/3"

_lock = threading.Lock()
_state = {"i": 0, "errors": 0, "saved": 0}


def key() -> str:
    with _lock:
        k = KEYS[_state["i"] % len(KEYS)]
        _state["i"] += 1
        return k


def call(path: str, tries: int = 4) -> dict:
    """GET a TMDB path, rotating keys and backing off on rate limits."""
    last: Exception | None = None
    for attempt in range(tries):
        url = f"{API}{path}{'&' if '?' in path else '?'}api_key={key()}&language=en-US"
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 401, 403):
                time.sleep(1.2 * (attempt + 1))
                continue
            if 400 <= e.code < 500:
                return {}
            time.sleep(0.8 * (attempt + 1))
        except Exception as e:  # noqa: BLE001 - network flake, retry
            last = e
            time.sleep(0.8 * (attempt + 1))
    raise last if last else RuntimeError("tmdb call failed")


def trim(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0]
    return cut + "…"


def best_videos(payload: dict) -> list[str]:
    """YouTube trailers first, then teasers, then any YouTube clip."""
    vids = [v for v in payload.get("videos", {}).get("results", []) if v.get("site") == "YouTube"]
    order = {"Trailer": 0, "Teaser": 1, "Clip": 2, "Featurette": 3}
    vids.sort(key=lambda v: (order.get(v.get("type"), 9), not v.get("official"), -(v.get("size") or 0)))
    out: list[str] = []
    for v in vids:
        k = v.get("key")
        if k and k not in out and v.get("type") in ("Trailer", "Teaser"):
            out.append(k)
        if len(out) >= 3:
            break
    return out


def pick_providers(payload: dict) -> dict:
    """Per region: subscription / rent / buy entries with logo paths and the watch link."""
    results = payload.get("results", {}) or {}
    out: dict[str, dict] = {}
    for region in REGIONS:
        r = results.get(region)
        if not r:
            continue
        bucket: dict[str, list] = {}
        for kind in ("flatrate", "free", "ads", "rent", "buy"):
            items = r.get(kind) or []
            if not items:
                continue
            seen, rows = set(), []
            for p in items:
                name = p.get("provider_name")
                if not name or name in seen:
                    continue
                seen.add(name)
                rows.append([name, p.get("logo_path") or ""])
            if rows:
                bucket[kind] = rows[:8]
        if bucket:
            out[region] = {"link": r.get("link") or "", **bucket}
    return out


def enrich_one(t: dict) -> tuple[str, dict]:
    mid = t["id"]
    d = call(
        f"/movie/{mid}?append_to_response=videos,images,credits,reviews,production_companies"
    )
    wp = call(f"/movie/{mid}/watch/providers")

    cast = []
    for c in (d.get("credits", {}).get("cast") or [])[:14]:
        cast.append([c.get("name") or "", c.get("character") or "", c.get("profile_path") or ""])

    backdrops = [i.get("file_path") for i in (d.get("images", {}).get("backdrops") or [])[:8] if i.get("file_path")]

    reviews = []
    for r in (d.get("reviews", {}).get("results") or [])[:3]:
        body = trim(r.get("content") or "", 700)
        if len(body) < 80:
            continue
        reviews.append([r.get("author") or "", body, r.get("author_details", {}).get("rating"), r.get("url") or ""])

    companies = [c.get("name") for c in (d.get("production_companies") or [])[:4] if c.get("name")]

    return str(mid), {
        "trailer": best_videos(d),
        "backdrops": backdrops,
        "cast": cast,
        "reviews": reviews,
        "companies": companies,
        "watch": pick_providers(wp),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=int, default=280, help="seconds to work before saving and exiting")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    titles = json.load(open(DATA / "index-set.json"))["titles"]
    done: dict[str, dict] = {}
    if OUT.exists():
        done = json.load(open(OUT))
    todo = [t for t in titles if str(t["id"]) not in done]
    print(f"  বাকি: {len(todo)} / {len(titles)}", flush=True)

    started = time.time()
    errors = 0
    batch: list[tuple[str, dict]] = []

    # Keep a small window in flight and stop as soon as the budget is spent, so a batch
    # always returns inside the shell timeout instead of waiting on thousands of futures.
    window = args.workers * 3
    inflight: dict = {}
    idx = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        while True:
            while (
                len(inflight) < window
                and idx < len(todo)
                and time.time() - started < args.budget
            ):
                inflight[pool.submit(enrich_one, todo[idx])] = todo[idx]
                idx += 1
            if not inflight:
                break
            finished, _ = wait(inflight.keys(), timeout=30, return_when=FIRST_COMPLETED)
            if not finished:
                if time.time() - started > args.budget + 30:
                    break
                continue
            for fut in finished:
                inflight.pop(fut, None)
                try:
                    batch.append(fut.result())
                except Exception:  # noqa: BLE001 - counted, retried on the next run
                    errors += 1
            if len(batch) >= 200:
                done.update(dict(batch))
                json.dump(done, open(OUT, "w"), separators=(",", ":"))
                batch.clear()
            if time.time() - started > args.budget and not inflight:
                break

    done.update(dict(batch))
    json.dump(done, open(OUT, "w"), separators=(",", ":"))
    remaining = len(titles) - len(done)
    print(f"  সম্পন্ন: {len(done)} / {len(titles)} | বাকি: {remaining} | এরর: {errors} | {time.time()-started:.0f}s", flush=True)

    if remaining == 0:
        raw = json.dumps(done, separators=(",", ":")).encode()
        with gzip.open(OUT_GZ, "wb", compresslevel=9) as f:
            f.write(raw)
        print(f"  gzip: {len(raw)/1048576:.1f}MB → {OUT_GZ.stat().st_size/1048576:.1f}MB", flush=True)
    return 0 if remaining == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
