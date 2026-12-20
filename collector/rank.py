"""Turn many small 5-way Google Trends comparisons into one ranking. Pure functions, no network.

Google compares at most 5 terms at a time, on a 0-100 scale that is redrawn for every request.
So terms are sorted by popularity and compared in overlapping groups (two terms shared with the
previous group). The shared terms say how to rescale each new group onto the first one's scale.
Comparing neighbours also stops a giant like Nike from rounding small names down to zero.
"""
SIZE, SHARED = 5, 2


def batches(ids):
    if len(ids) <= SIZE:
        return [list(ids)]
    out, i = [], 0
    while True:
        out.append(list(ids[i:i + SIZE]))
        if i + SIZE >= len(ids):
            return out
        i += SIZE - SHARED


def chain(groups):
    """groups: list of {id: value}, each on its own scale. Returns (scaled {id: value}, factors).

    A group sharing no measurable term with what is already known cannot be placed on the scale,
    so it gets factor None and its terms are left out: unknown is never reported as zero.
    """
    known, factors = {}, []
    for g in groups:
        if not known:
            f = 1.0 if any(g.values()) else None
        else:
            both = [i for i in g if known.get(i, 0) > 0 and g[i] > 0]
            f = sum(known[i] for i in both) / sum(g[i] for i in both) if both else None
        factors.append(f)
        if f is not None:
            for i, v in g.items():
                known.setdefault(i, v * f)
    return known, factors


def merge(results):
    """results: [(ids, times, rows, places)] in batch order.

    Returns {"times", "series": {id: [...]}, "world": {id: score}, "regions": {code: {id: score}}, "names"}
    """
    means = [{i: (sum(r[n] for r in rows) / len(rows) if rows else 0.0) for n, i in enumerate(ids)}
             for ids, _, rows, _ in results]
    world, factors = chain(means)
    times = next((t for _, t, rows, _ in results if rows), [])
    series = {}
    for (ids, t, rows, _), f in zip(results, factors):
        if f is None or t != times:
            continue
        for n, i in enumerate(ids):
            series.setdefault(i, [round(r[n] * f, 4) for r in rows])
    names = {c: p[0] for res in results for c, p in res[3].items()}  # place id -> details
    regions = {}
    for c in names:
        groups = [dict(zip(ids, places[c][1])) if c in places else {i: 0 for i in ids}
                  for ids, _, _, places in results]
        scores, _ = chain(groups)
        scores = {i: round(v, 4) for i, v in scores.items() if v > 0}
        if scores:
            regions[c] = scores
    return {"times": times, "series": series, "names": names, "regions": regions,
            "world": {i: round(v, 5) for i, v in world.items() if v > 0}}


def add_tail(exact, rough):
    """Place items that only had a quick screening below (or among) the carefully chained ones, on the same scale."""
    both = [i for i in exact if exact[i] > 0 and rough.get(i, 0) > 0]
    if not both:
        return exact
    ratios = sorted(exact[i] / rough[i] for i in both)
    f = ratios[len(ratios) // 2]
    return {**{i: round(v * f, 5) for i, v in rough.items() if v > 0}, **exact}


def to_index(scores, digits=1):
    """Rescale so the top item is 100."""
    top = max(scores.values(), default=0)
    return {i: max(round(100 * v / top, digits), 10 ** -digits) for i, v in scores.items()} if top else {}


def change(series, recent, before):
    """Percent change between the last `recent` points and the `before` points preceding them.
    None when there is too little data to say anything honest."""
    if len(series) < recent + before:
        return None
    new, old = series[-recent:], series[-recent - before:-recent]
    if sum(1 for v in old if v > 0) < before * 0.6 or sum(1 for v in new if v > 0) < recent * 0.6:
        return None
    a, b = sum(new) / recent, sum(old) / before
    return round(100 * (a - b) / b) if b else None
