import os, re, unicodedata

KINDS = ["sku", "model", "collab", "brand"]


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s.replace("'", "")).strip("-")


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
                x.update(query=p[1], proof=p[2], link=p[3])
            else:
                x.update(query=p[1] or p[0].lower(), brand=p[2])
            items.append(x)
    return items
