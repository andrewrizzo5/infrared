"""Build what the website reads: site/data/latest.json, plus one file per country for its states and metro areas."""
import json, os, re, time
from datetime import datetime, timezone

from catalog import KINDS, load
from pool import pool
from rank import add_tail, change, to_index

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
MIN_ITEMS = 3  # fewer than this is not a ranking
BLOCK = re.compile(r"\b(feet|foot fetish|porn|sex|sexy|nude|naked|xxx|onlyfans|xnxx|xvideos)\b", re.I)
SHOE = re.compile(r"\b(shoes?|sneakers?|trainers?|tenis|tênis|zapatillas|scarpe|schuhe|chaussures?|jordans?|nike|adidas|"
                  r"yeezy|dunks?|samba|air max|air force|asics|new balance|puma|vans|converse|salomon|hoka|reebok|"
                  r"speedcat|gel|crocs|ugg|uggs|timberland|スニーカー)\b", re.I)


def _read(*p):
    try:
        with open(os.path.join(RAW, *p), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def _bin(values, size):
    """Average down to fewer points, aligned to the newest one."""
    return [sum(values[i:i + size]) / size for i in range(len(values) % size, len(values), size)]


def rising_rows(rows):
    """Drop what is not about shoes. Returns [(query, percent, or None for Breakout)]."""
    return [(q, value if "%" in label else None) for q, value, label, seed in rows
            if not BLOCK.search(q) and (seed != "" or SHOE.search(q))]


def current(r, wording):
    """Keep only what is still tracked and was measured with the wording used today."""
    asked = r.get("query", {})
    keep = lambda s: {i: v for i, v in s.items() if i in wording and asked.get(i, wording[i]) == wording[i]}
    return {**r, "world": keep(r["world"]), "series": keep(r["series"]),
            "regions": {c: keep(s) for c, s in r["regions"].items()}}


def build(site=os.path.join(ROOT, "site", "data")):
    items = load()
    wording = {x["id"]: x["query"] for x in items}

    def ranking(name):
        r = _read(name)
        return r and current(r, wording)

    with open(os.path.join(ROOT, "collector", "places.json"), encoding="utf-8") as f:
        places = json.load(f)  # every country, state, province and US metro Google recognizes
    data = {"items": items, "places": places, "updated": {}, "scores": {}, "series": {}, "times": {},
            "change": {}, "months": {}, "rising": {}, "asof": {}}

    for job in ("7d", "30d", "12m"):
        for kind in KINDS:
            r = ranking("%s-%s.json" % (job, kind))
            if not r:
                continue
            if job == "30d" and kind == "model":  # every other model, from the quick screening pass
                r["world"] = add_tail(r["world"], {i: e["v"] for i, e in (_read("scan.json") or {}).items()
                                                  if e["q"] == wording.get(i)})
            data["asof"].setdefault(job, {})[kind] = r["updated"]
            data["updated"][job] = min(data["updated"].get(job, 1 << 60), r["updated"])
            for c, s in [("WW", r["world"])] + list(r["regions"].items()):
                if len(s) >= (1 if c == "WW" else MIN_ITEMS):
                    data["scores"].setdefault(job, {}).setdefault(c, {})[kind] = to_index(s)
                    if c != "WW":
                        data["places"].setdefault(c, {"n": r["names"][c]["n"], "t": "country"})
            # One shared scale per kind, so lines can be compared with each other.
            series, t = r["series"], r["times"]
            size = 4 if job == "7d" else 1
            binned = {i: _bin(v, size) for i, v in series.items()}
            top = max((max(v) for v in binned.values() if v), default=0) or 1
            data["series"].setdefault(job, {}).update(
                {i: [round(100 * x / top, 2) for x in v] for i, v in binned.items() if any(v)})
            data["times"].setdefault(job, {})[kind] = t[len(t) % size::size]

            if job == "7d":
                now = {i: sum(v[-24:]) / 24 for i, v in series.items() if len(v) >= 24 and sum(v[-24:]) > 0}
                data["scores"].setdefault("24h", {}).setdefault("WW", {})[kind] = to_index(now)
                data["change"].setdefault("24h", {}).update({i: change(v, 24, 144) for i, v in series.items()})
            elif job == "30d":
                data["change"].setdefault("7d", {}).update({i: change(v, 7, 7) for i, v in series.items()})
            else:
                data["change"].setdefault("30d", {}).update({i: change(v, 4, 4) for i, v in series.items()})
                data["change"].setdefault("12m", {}).update({i: change(v, 13, 13) for i, v in series.items()})
                months = {}
                for n, ts in enumerate(t):  # a week belongs to the month holding its middle day
                    months.setdefault(datetime.fromtimestamp(ts + 3 * 86400, timezone.utc).strftime("%Y-%m"), []).append(n)
                for m, idx in months.items():
                    if len(idx) < 3:
                        continue
                    s = {i: sum(v[n] for n in idx) / len(idx) for i, v in series.items()}
                    s = to_index({i: v for i, v in s.items() if v > 0})
                    data["months"].setdefault(m, {})[kind] = dict(sorted(s.items(), key=lambda x: -x[1])[:25])
    data["change"] = {r: {i: p for i, p in c.items() if p is not None} for r, c in data["change"].items()}

    # States, provinces and US metro areas: names go in the main file, rankings in one file per country.
    for f in sorted(os.listdir(RAW)) if os.path.isdir(RAW) else []:
        m = re.fullmatch(r"([A-Z]{2})-(%s)\.json" % "|".join(KINDS), f)
        if not m or m[2] != KINDS[0] and os.path.exists(os.path.join(RAW, "%s-%s.json" % (m[1], KINDS[0]))):
            continue
        local = {}
        for kind in KINDS:
            r = ranking("%s-%s.json" % (m[1], kind))
            if r:
                data["asof"].setdefault(m[1], {})[kind] = r["updated"]
            for c, s in (r or {"regions": {}})["regions"].items():
                if len(s) >= MIN_ITEMS:
                    local.setdefault(c, {})[kind] = to_index(s)
                    data["places"].setdefault(c, r["names"][c])
        _write(os.path.join(site, "places", m[1] + ".json"), local)

    folder = os.path.join(RAW, "rising")
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if f.endswith(".json"):
            r = _read("rising", f)
            data["rising"][f[:-5]] = {
                "updated": r["updated"], "window": r["window"], "rising": pool(rising_rows(r["rising"]), items),
                "top": [{"q": q, "v": v} for q, v, _ in r["top"] if not BLOCK.search(q)][:25]}
    data["built"] = int(time.time())
    _write(os.path.join(site, "latest.json"), data)
    # One small dated copy per day: over time this becomes a record Google itself does not offer.
    week = {c: {k: dict(sorted(s.items(), key=lambda x: -x[1])[:25]) for k, s in kinds.items()}
            for c, kinds in data["scores"].get("7d", {}).items()}
    if week:
        _write(os.path.join(os.path.dirname(os.path.dirname(site)), "data", "history",
                            datetime.now(timezone.utc).strftime("%Y-%m-%d") + ".json"), week)
    return data


if __name__ == "__main__":
    build()
