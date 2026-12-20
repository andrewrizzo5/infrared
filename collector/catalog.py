import os, re, unicodedata

KINDS = ["sku", "model", "collab", "brand"]


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s.replace("'", "")).strip("-")


LIMIT = 100  # Google refuses a search phrase longer than this


# A collaborator's wording must name a shoe or a shoe brand: "supreme nike" counts, "supreme" alone does not.
SHOE_WORDS = set("""nike adidas jordan new-balance asics converse vans puma reebok salomon crocs clarks timberland saucony mizuno
shoes sneakers af1 air dunk force max waffle vaporwaffle cortez shox mule rift samba sambas superstar gazelle campus nmd sl
ballerina jellyfish badbo speedcat creeper avanti moon humara on cloudtilt cloudmonster hot cryoshot glide flea jabbar lobster
goadome penny kobe 95 zoom jumpman gta evo""".split())


def plain(wording):
    return " ".join(w for w in wording.split() if not w.startswith("-"))


def names_shoe(wording):
    return bool(SHOE_WORDS & set(plain(wording).replace("new balance", "new-balance").split()))


def fit(wordings):
    """Join wordings into one pooled search, most important first, within Google's length limit.

    Google counts "jordan 4 bred 2026" under "jordan 4 bred" already, so the longer one adds nothing.
    """
    sets = [frozenset(plain(w).split()) for w in wordings]
    out = ""
    for i, w in enumerate(wordings):
        if any(s < sets[i] or (s == sets[i] and j < i) for j, s in enumerate(sets)):
            continue
        longer = out + " + " + w if out else w
        if len(longer) <= LIMIT:
            out = longer
    return out


def load(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "catalog.txt")):
    items, kind, seen = [], None, set()
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("["):
                kind = line.strip("[]")
                if kind not in KINDS:
                    raise ValueError("catalog.txt line %d: unknown section %s" % (n, line))
                continue
            p = [x.strip() for x in line.split("|")] + ["", "", ""]
            x = {"id": kind + ":" + slug(p[0]), "kind": kind, "name": p[0]}
            if x["id"] in seen:
                raise ValueError("catalog.txt line %d: %s is listed twice" % (n, p[0]))
            seen.add(x["id"])
            if kind == "sku":
                x["codes"] = [c.strip() for c in p[1].split(",") if c.strip()]
                if not x["codes"] or not p[2]:
                    raise ValueError("catalog.txt line %d: a SKU needs a style code and search wordings" % n)
                # A bare number such as 10061 is too ambiguous to search for.
                x["query"] = " + ".join([p[2]] + [c.lower() for c in x["codes"] if not c.isdigit()])
                x["brand"] = p[3]
            elif kind == "collab":
                if not p[3].startswith("https://"):
                    raise ValueError("catalog.txt line %d: a collaborator needs a link proving a released shoe" % n)
                loose = [w for w in p[1].split(" + ") if not names_shoe(w)]
                if loose:
                    raise ValueError("catalog.txt line %d: name a shoe or shoe brand in %s" % (n, loose))
                x.update(query=p[1], proof=p[2], link=p[3])
            else:
                x.update(query=p[1] or p[0].lower(), brand=p[2])
            ways = x["query"].split(" + ")
            x["ways"] = [plain(w) for w in ways]  # every wording, for pooling rising searches
            x["query"] = fit(ways)  # what Google is asked
            items.append(x)
    return items
