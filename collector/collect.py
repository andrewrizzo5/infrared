#!/usr/bin/env python3
"""Collect sneaker search data from Google Trends. No API key, no packages to install.

  python3 collector/collect.py                 refresh whatever is due
  python3 collector/collect.py --only 7d,rising
  python3 collector/collect.py --force         refresh even if it is recent
  python3 collector/collect.py --minutes 20    stop cleanly after 20 minutes

Every finished piece is saved at once, so a stopped run picks up where it left off, and a failed
run never damages what the site is already showing.
"""
import argparse, json, os, re, sys, time, urllib.error
from datetime import datetime, timezone

from build import build
from catalog import KINDS, LIMIT, load
from rank import batches, merge
from trends import RateLimited, Trends, Unreachable

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
SCAN = os.path.join(RAW, "scan.json")
HOUR = 3600
# Countries broken down into states or provinces (and metro areas in the US), most useful first.
# Google lists cities too, but returns them blank, even for "nike" across the whole UK.
DEEP = ["US", "CA", "GB", "AU", "FR", "DE", "IT", "ES", "JP", "BR", "MX", "PH", "IN", "NL", "ZA"]
# Refresh times sit half a day under 1, 3 and so on, so a nightly run always finds them due.
# name: (Google time window, geography, include the time series?, refresh after this many hours, breakdowns)
JOBS = {
    "7d": ("now 7-d", "", True, 14, ("COUNTRY",)),
    "30d": ("today 1-m", "", True, 24 * 3 - 12, ("COUNTRY",)),
    "12m": ("today 12-m", "", True, 24 * 14, ("COUNTRY",)),
}
for _c in DEEP:
    JOBS[_c] = ("today 1-m", _c, False, 24 * 30, ("REGION", "DMA") if _c == "US" else ("REGION",))
RISING_HOURS = 24 * 3 - 12
# There are far too many exact models to compare them all carefully, so each gets one quick look next to a steady
# seller, and only the most searched go on to the careful, chained ranking.
ANCHOR = "model:adidas-stan-smith"
SCAN_DAYS = 30
SINGLES = 400        # the most written-about models are screened one by one, the rest in small bundles first
TOO_SMALL = 0.04     # a bundle below this share of the anchor holds nothing worth splitting up
TOP = {"30d": 120, "7d": 60, "12m": 60}
TOP_PLACE = 45
SEEDS = ["", "nike", "jordan", "adidas", "new balance", "asics", "travis scott"]
COUNTRIES = [c for c in DEEP if c != "US"]


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def popularity_order(kind, items):
    """Best known ranking first; anything never measured keeps its place in the catalog file."""
    seen = {}
    for job in ("30d", "7d", "12m"):
        for i, v in ((read(os.path.join(RAW, "%s-%s.json" % (job, kind))) or {}).get("world") or {}).items():
            seen.setdefault(i, v)
    if kind == "model":
        seen = {i: e["v"] for i, e in (read(SCAN) or {}).items()}
    ids = [x["id"] for x in items]
    if not seen:
        return ids
    position = {i: n for n, i in enumerate(ids)}
    return sorted(ids, key=lambda i: (-seen.get(i, 0), position[i]))


def due(path, hours, force):
    old = read(path)
    return force or not old or time.time() - old.get("updated", 0) > hours * HOUR


def bundles(items):
    """Pool neighbouring obscure models into one search of at most LIMIT characters."""
    out = []
    for x in items:
        if out and len(" + ".join([y["query"] for y in out[-1]] + [x["query"]])) <= LIMIT:
            out[-1].append(x)
        else:
            out.append([x])
    return out


def run_scan(t, models, stop):
    """One quick look at every exact model. Saved after each request, so it can stop anywhere."""
    by_id = {x["id"]: x for x in models}
    anchor, seen = by_id[ANCHOR], read(SCAN) or {}
    seen = {i: e for i, e in seen.items() if i in by_id and e["q"] == by_id[i]["query"]}

    def stale(x):
        e = seen.get(x["id"])
        return not e or time.time() - e["at"] > SCAN_DAYS * 24 * HOUR

    def look(groups):
        stop()
        try:
            _, rows, _ = t.compare([anchor["query"]] + [" + ".join(x["query"] for x in g) for g in groups],
                                   "today 1-m", "", True, ())
        except urllib.error.HTTPError as e:  # Google disliked a wording: ask one by one, and never record a guess
            if len(groups) == 1 and len(groups[0]) == 1:
                print("  skipped %s (HTTP %d)" % (groups[0][0]["name"], e.code), flush=True)
            else:
                for g in groups:
                    for x in g:
                        look([[x]])
            return []
        sums = [sum(c) for c in zip(*rows)] or [0] * (len(groups) + 1)
        split = []
        for g, v in zip(groups, sums[1:]):
            # If the anchor itself rounds to nothing, the others are giants: count the anchor as half a point a day.
            v = v / (sums[0] or max(len(rows), 1) / 2)
            if len(g) > 1 and v >= TOO_SMALL:
                split += g
                continue
            for x in g:
                seen[x["id"]] = {"v": round(v, 5) if len(g) == 1 else 0, "q": x["query"], "at": int(time.time())}
        write(SCAN, seen)
        return split

    todo = [x for x in models if x["id"] != ANCHOR and stale(x)]
    seen[ANCHOR] = {"v": 1, "q": anchor["query"], "at": int(time.time())}
    early = {x["id"] for x in models[:SINGLES]} | {i for i, e in seen.items() if e["v"] > 0}
    queue = [[x] for x in todo if x["id"] in early] + bundles([x for x in todo if x["id"] not in early])
    while queue:
        batch, queue = queue[:4], queue[4:]
        queue = [[x] for x in look(batch)] + queue
        print("screened %d of %d models (%d requests)" % (len(seen), len(models), t.requests), flush=True)


def run_ranking(t, job, kind, items, stop):
    when, geo, series, _, maps = JOBS[job]
    if kind == "model":
        seen = {i: e["v"] for i, e in (read(SCAN) or {}).items() if e["v"] > 0}
        best = sorted(seen, key=seen.get, reverse=True)[:TOP.get(job, TOP_PLACE)]
        items = [x for x in items if x["id"] in best]
    month = read(os.path.join(RAW, "30d-%s.json" % kind))
    if job != "30d" and month:  # spend requests only on items Google showed some interest in this month
        seen = month["regions"].get(geo, {}) if geo else month["world"]
        tracked = set(month.get("asked") or [])
        items = [x for x in items if x["id"] in seen or x["id"] not in tracked]
    if len(items) < 3:
        return
    query = {x["id"]: x["query"] for x in items}
    path = os.path.join(RAW, "partial", "%s-%s.json" % (job, kind))
    part = read(path)
    # Reuse half-finished work only while it is fresh enough to be comparable.
    if not part or time.time() - part["started"] > 12 * HOUR or part["query"] != query:
        part = {"started": time.time(), "query": query, "groups": batches(popularity_order(kind, items)), "done": []}
    for n, ids in enumerate(part["groups"]):
        if n < len(part["done"]):
            continue
        stop()
        times, rows, places = t.compare([query[i] for i in ids], when, geo, series, maps)
        part["done"].append([ids, times, rows, places])
        write(path, part)
    out = merge([tuple(d) for d in part["done"]])
    out["updated"], out["asked"], out["query"] = int(time.time()), sorted(query), query
    write(os.path.join(RAW, "%s-%s.json" % (job, kind)), out)
    os.remove(path)


def run_rising(t, geo, stop):
    when = "now 7-d" if not geo else "today 1-m"
    top, rising = [], []
    for seed in SEEDS if geo in ("", "US") else SEEDS[:4]:
        stop()
        a, b = t.related(seed, when, geo)
        if seed == "":
            top = a
        rising += [[q, v, label, seed] for q, v, label in b]
    write(os.path.join(RAW, "rising", (geo or "WW") + ".json"),
          {"updated": int(time.time()), "window": "7d" if not geo else "30d", "top": top, "rising": rising})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=",".join(["scan", "30d", "rising", "7d", "US", "12m"] + DEEP[1:]),
                    help="comma-separated: scan, 7d, 30d, 12m, rising, or a country code such as US; 30d:collab limits it to one chart")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--minutes", type=float, default=0)
    ap.add_argument("--gap", type=float, default=20, help="seconds between requests")
    a = ap.parse_args()
    began = time.time()

    class OutOfTime(Exception):
        pass

    def stop():
        if a.minutes and time.time() - began > a.minutes * 60:
            raise OutOfTime()

    items = load()
    t = Trends(gap=a.gap, log=lambda m: print(m, flush=True))
    code = 0
    try:
        for job in a.only.split(","):
            job, _, one = job.partition(":")
            if job == "scan":
                run_scan(t, [x for x in items if x["kind"] == "model"], stop)
                continue
            if job == "rising":
                for geo in ["", "US"] + COUNTRIES:
                    if due(os.path.join(RAW, "rising", (geo or "WW") + ".json"), RISING_HOURS, a.force):
                        run_rising(t, geo, stop)
                        print("rising %s done (%d requests)" % (geo or "WW", t.requests), flush=True)
                continue
            for kind in [one] if one else KINDS:
                if due(os.path.join(RAW, "%s-%s.json" % (job, kind)), JOBS[job][3], a.force):
                    run_ranking(t, job, kind, [x for x in items if x["kind"] == kind], stop)
                    build()
                    print("%s %s done (%d requests)" % (job, kind, t.requests), flush=True)
    except OutOfTime:
        print("Time limit reached. The next run continues from here.")
    except RateLimited as e:
        print("Google is limiting requests (%s). Progress is saved; try again in a few hours." % e)
        code = 3
    except Unreachable as e:
        print("Could not reach Google (%s). Progress is saved; try again soon." % e)
        code = 4
    build()
    print("Finished: %d requests in %.0f min" % (t.requests, (time.time() - began) / 60))
    return code


if __name__ == "__main__":
    sys.exit(main())
