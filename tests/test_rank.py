import os, sys, random, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "collector"))
from rank import add_tail, batches, chain, change, merge, to_index
from build import current, rising_rows
from pool import pool, matcher
from catalog import load


def google(true, ids, points=31, places=("US",)):
    """Mimic Google: whole numbers, peak = 100, rescaled for every request."""
    top = max(true[i] for i in ids)
    total = sum(true[i] for i in ids)
    row = [round(100 * true[i] / top) for i in ids]
    return ids, list(range(points)), [row] * points, {p: (p, [round(100 * true[i] / total) for i in ids]) for p in places}


class Rank(unittest.TestCase):
    def test_batches_cover_and_overlap(self):
        for n in (1, 4, 5, 6, 7, 8, 50):
            b = batches(list(range(n)))
            self.assertEqual({x for g in b for x in g}, set(range(n)))
            self.assertTrue(all(len(g) <= 5 for g in b))
            self.assertTrue(all(len(set(p) & set(q)) >= 2 for p, q in zip(b, b[1:])))

    def test_recovers_true_ratios_across_many_batches(self):
        random.seed(4)
        v, true = 1000.0, {}
        for i in range(60):
            true[i] = v
            v *= random.uniform(0.82, 0.97)
        got = merge([google(true, g) for g in batches(list(true))])
        for scores, allow in ((got["world"], 0.08), (got["regions"]["US"], 0.25)):
            for i in true:
                self.assertAlmostEqual(scores[i] / scores[0] / (true[i] / true[0]), 1, delta=allow)

    def test_unplaceable_terms_are_missing_not_zero(self):
        known, f = chain([{"a": 100, "b": 0}, {"b": 50, "c": 50}])
        self.assertNotIn("c", known)
        self.assertIsNone(f[1])

    def test_change(self):
        self.assertEqual(change([10] * 7 + [15] * 7, 7, 7), 50)
        self.assertIsNone(change([0] * 7 + [5] * 7, 7, 7))
        self.assertIsNone(change([1] * 5, 7, 7))

    def test_index(self):
        self.assertEqual(to_index({"a": 4, "b": 1}), {"a": 100, "b": 25})
        self.assertEqual(to_index({}), {})

    def test_every_travis_gta_wording_becomes_one_entry(self):
        said = ["nike air force 1 low travis scott x rockstar games gta 6 black fire pink", "gta 6 shoes travis scott",
                "travis scott air force 1 gta", "gta6 travis scott shoes", "air force one travis scott",
                "travis scott gta 6 shoes release date"]
        got = pool([(q, 100 + n) for n, q in enumerate(said)], load())
        mine = [g for g in got if g.get("id", "").startswith("sku:travis-scott-x-air-force-1")]
        self.assertEqual(len(mine), 1)
        self.assertGreaterEqual(len(mine[0]["q"]), 5)
        self.assertTrue(all(g["id"].endswith("gta-6") or g["id"] == "collab:travis-scott" for g in got))

    def test_space_jam_and_bred_wordings_pool(self):
        find = matcher(load())
        for q in ("space jam jordan 11, 2026", "men's air jordan 11 retro space jam", "jordan 11s space jam", "jordan space jams 2026"):
            self.assertEqual(find(q)["name"], 'Air Jordan 11 "Space Jam"')
        for q in ("jordan 4 bred men", "air jordan 4 bred", "jordan 4 bred 2026"):
            self.assertEqual(find(q)["name"], 'Air Jordan 4 "Bred"')
        self.assertEqual(find("jordan 4 men")["name"], "Air Jordan 4")
        self.assertEqual(find("jordan 11 men")["name"], "Air Jordan 11")

    def test_untracked_wordings_pool_and_clothes_are_dropped(self):
        got = pool([("zoom flyer red", 80), ("nike zoom flyer shoes", None), ("nike tech set", 250), ("nike ankle socks", 70)], [])
        self.assertEqual(len(got), 1)
        self.assertIsNone(got[0]["pct"])

    def test_rising_filter(self):
        got = rising_rows([["best coffee maker", 9, "Breakout", ""], ["nike vomero", 80, "+80%", ""], ["bred 4", 9, "Breakout", "jordan"]])
        self.assertEqual(got, [("nike vomero", 80), ("bred 4", None)])

    def test_catalog_rules(self):
        items = load()
        codes = [c for x in items if x["kind"] == "sku" for c in x["codes"]]
        self.assertEqual(len(codes), len(set(codes)))
        names = " ".join(x["name"] for x in items if x["kind"] == "collab").lower()
        for banned in ("sweeney", "cunningham", "sylvester", "post malone", "rosal"):
            self.assertNotIn(banned, names)

    def test_searches_fit_googles_limit(self):
        from catalog import LIMIT, fit
        self.assertEqual(fit(["jordan 4 bred", "bred jordan 4 2026", "bred 4s"]), "jordan 4 bred + bred 4s")
        for x in load():
            self.assertTrue(0 < len(x["query"]) <= LIMIT, x["id"])

    def test_collaborators_count_only_sneaker_searches(self):
        from catalog import names_shoe
        self.assertFalse(names_shoe("supreme"))
        for x in load():
            if x["kind"] == "collab":
                self.assertTrue(all(names_shoe(w) for w in x["query"].split(" + ")), x["name"])

    def test_models_are_exact_shoes(self):
        names = {x["name"] for x in load() if x["kind"] == "model"}
        for exact in ("Nike Kobe 6 Protro", "Nike Vomero Plus", "Nike Zoom Vomero 5"):
            self.assertIn(exact, names)
        for family in ("Nike Vomero", "Nike Kobe", "Air Jordan 1", "Nike LeBron", "Nike Dunk"):
            self.assertNotIn(family, names)

    def test_adidas_is_lowercase(self):
        for x in load():
            self.assertNotIn("Adidas", x["name"] + x.get("brand", ""))

    def test_screening_finds_hidden_models_and_resumes(self):
        import collect, tempfile
        models = [x for x in load() if x["kind"] == "model"]
        big = {models[2]["query"]: 900, models[500]["query"]: 30, models[1200]["query"]: 12}

        class Fake:
            requests = 0
            def compare(self, terms, *a):
                self.requests += 2
                v = [100 if n == 0 else sum(big.get(p, 0) for p in self.parts(q)) for n, q in enumerate(terms)]
                return [], [[round(100 * x / max(v)) for x in v]] * 30, {}
            def parts(self, q):
                return [b for b in big if (" + " + b + " + ") in " + " + q + " + "]

        old = collect.SCAN
        with tempfile.TemporaryDirectory() as d:
            collect.SCAN = os.path.join(d, "scan.json")
            try:
                t = Fake()
                collect.run_scan(t, models, lambda: None)
                got = collect.read(collect.SCAN)
                used = t.requests
                collect.run_scan(t, models, lambda: None)
                self.assertEqual(t.requests, used)  # nothing left to do
            finally:
                collect.SCAN = old
        self.assertEqual(len(got), len(models))
        self.assertLess(used, 600)
        self.assertEqual({i for i, e in got.items() if e["v"] > 0},
                         {models[n]["id"] for n in (2, 500, 1200)} | {collect.ANCHOR})

    def test_tail_joins_the_same_scale(self):
        self.assertEqual(add_tail({"a": 50, "b": 10}, {"a": 5, "b": 1, "c": 0.5, "d": 0}), {"a": 50, "b": 10, "c": 5})

    def test_reworded_measurements_are_dropped(self):
        both = {"a": 5, "b": 1, "gone": 2}
        r = {"query": {"a": "old", "b": "same", "gone": "x"}, "world": both, "series": both, "regions": {"US": both}}
        got = current(r, {"a": "new", "b": "same"})
        self.assertEqual((got["world"], got["series"], got["regions"]["US"]), ({"b": 1},) * 3)

    def test_dropped_connections_are_retried(self):
        import http.client
        import trends
        class Page:
            def read(self):
                return b')]}\'{"ok": 1}'
        def client(answers):
            t = trends.Trends(gap=0, log=lambda m: None)
            class Opener:
                def open(self, url, timeout):
                    a = answers.pop(0)
                    if isinstance(a, Exception):
                        raise a
                    return a
            t._connect = lambda: setattr(t, "opener", Opener())
            return t
        real, trends.time.sleep = trends.time.sleep, lambda s: None
        try:
            t = client([ConnectionResetError(54, "reset"), http.client.IncompleteRead(b""), Page()])
            self.assertEqual(t._get("x", {}), {"ok": 1})
            with self.assertRaises(trends.Unreachable):
                client([ConnectionResetError(54, "reset")] * 3)._get("x", {})
            t = client([trends.urllib.error.HTTPError("u", 429, "slow down", {}, None), Page()])
            with self.assertRaises(trends.RateLimited):
                t._get("x", {})
            self.assertEqual(t.requests, 1)  # a refusal is never retried
        finally:
            trends.time.sleep = real

    def test_catalog_loads(self):
        self.assertGreater(len(load()), 200)


if __name__ == "__main__":
    unittest.main()
