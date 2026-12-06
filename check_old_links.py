#!/usr/bin/env python3
"""Which old-site URL shape actually lands for each of our 5,000 titles?

/movie/<slug>/ is the clean canonical URL but only exists for titles the old site
built statically; everything else must go through /m/movie/<id>/. Resumable, so it
can be driven in short batches.
"""
import json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait

OUT = "data/old-links.json"
BUDGET = int(sys.argv[1]) if len(sys.argv) > 1 else 260
titles = json.load(open("data/index-set.json"))["titles"]
done = json.load(open(OUT)) if os.path.exists(OUT) else {}
todo = [t for t in titles if str(t["id"]) not in done]
print(f"  বাকি: {len(todo)} / {len(titles)}", flush=True)


def probe(t):
    url = "https://movie-state.pages.dev" + t["path"]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return str(t["id"]), {"direct": r.status == 200, "status": r.status}
    except urllib.error.HTTPError as e:
        return str(t["id"]), {"direct": False, "status": e.code}
    except Exception:
        return str(t["id"]), {"direct": False, "status": 0}


started = time.time()
idx = 0
inflight = {}
batch = []
with ThreadPoolExecutor(max_workers=16) as pool:
    while True:
        while len(inflight) < 48 and idx < len(todo) and time.time() - started < BUDGET:
            inflight[pool.submit(probe, todo[idx])] = 1
            idx += 1
        if not inflight:
            break
        fin, _ = wait(inflight.keys(), timeout=30, return_when=FIRST_COMPLETED)
        if not fin:
            if time.time() - started > BUDGET + 30:
                break
            continue
        for f in fin:
            inflight.pop(f, None)
            try:
                k, v = f.result(); batch.append((k, v))
            except Exception:
                pass
        if len(batch) >= 200:
            done.update(dict(batch)); json.dump(done, open(OUT, "w")); batch.clear()
        if time.time() - started > BUDGET and not inflight:
            break
done.update(dict(batch))
json.dump(done, open(OUT, "w"))
ok = sum(1 for v in done.values() if v["direct"])
print(f"  সম্পন্ন: {len(done)} | সরাসরি ২০০: {ok} | বাকি: {len(titles)-len(done)} | {time.time()-started:.0f}s", flush=True)
