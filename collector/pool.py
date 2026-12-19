"""Pool the many ways people type the same thing, so each shoe appears once."""
import re
import unicodedata

NOISE = set("""men man mens women woman womens kid kids boy girl toddler youth adult unisex shoe shoes sneaker sneakers
trainer trainers tenis nike adidas air retro og the a an of for and x by in new release date releases price buy where to
restock sale outlet store near me size review 2024 2025 2026 2027 official collab""".split())
NOT_SHOES = re.compile(r"\b(socks?|tech|hoodies?|pants|shorts|shirts?|jackets?|joggers?|sweat\w*|tracksuits?|backpacks?|"
                       r"bags?|hats?|caps?|jers\w+|leggings|bras?|howlett|sunglasses|gloves|set|outfits?|makeup|perfume)\b", re.I)


def words(text):
    text = unicodedata.normalize("NFKD", text.lower())
    text = re.sub(r"[\u0300-\u036f'’]", "", text)
    out = set()
    for w in re.findall(r"[^\W_]+", text):
        if re.fullmatch(r"\d+s", w) or (len(w) > 3 and w.endswith("s") and not w.endswith("ss")):
            w = w[:-1]
        out.add(w)
    return frozenset(out)


NOISE = {next(iter(words(w))) for w in NOISE}


def matcher(items):
    """Returns f(query) -> the most specific tracked SKU, else model, else collaborator."""
    phrases = {k: [] for k in ("sku", "collab", "model")}
    for x in items:
        if x["kind"] in phrases:
            for p in x["query"].split("+"):
                if words(p):
                    phrases[x["kind"]].append((words(p), x))

    def find(query):
        q = words(query)
        for kind in ("sku", "collab", "model"):
            hits = [(len(p), x) for p, x in phrases[kind] if p <= q]
            if hits:
                return max(hits, key=lambda h: h[0])[1]
        return None
    return find


def pool(rows, items, limit=30):
    """rows: [(query, percent or None for Breakout)]. One entry per thing, strongest first."""
    find, groups = matcher(items), {}
    loose = []
    for q, pct in rows:
        if NOT_SHOES.search(q):
            continue
        x = find(q)
        if x:
            groups.setdefault(x["id"], []).append((q, pct))
        else:
            key = words(q) - NOISE
            if key:
                loose.append((key, q, pct))
    # Untracked: "evo sl 2" also takes in "evo sl 2 nardo", but one shared word is not enough.
    for key, q, pct in sorted(loose, key=lambda r: len(r[0])):
        home = next((g for g in groups if isinstance(g, frozenset) and (g == key or (len(g) > 1 and g <= key))), key)
        groups.setdefault(home, []).append((q, pct))
    names = {x["id"]: x["name"] for x in items}
    out = []
    for g, qs in groups.items():
        strength = lambda r: float("inf") if r[1] is None else r[1]
        qs = sorted({q: (q, p) for q, p in qs}.values(), key=strength, reverse=True)
        e = {"name": names.get(g) or min((q for q, _ in qs), key=len), "pct": qs[0][1], "q": [q for q, _ in qs]}
        if g in names:
            e["id"] = g
        out.append((strength(qs[0]), len(qs), e))
    return [e for _, _, e in sorted(out, key=lambda r: (-r[0], -r[1]))[:limit]]
