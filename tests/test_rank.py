import os, sys, random, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "collector"))
from rank import batches, chain, change, merge, to_index
from build import rising_rows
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

    def test_collaborators_leave_out_clothing(self):
        q = {x["name"]: x["query"] for x in load() if x["kind"] == "collab"}
        self.assertEqual(q["Supreme"], "supreme -socks -hoodie -shirt")
        self.assertEqual(q["Travis Scott"].count("-socks"), 2)  # once per wording
        self.assertNotIn("-", q["Palace"].split(" + ")[0])

    def test_catalog_loads(self):
        self.assertGreater(len(load()), 200)


if __name__ == "__main__":
    unittest.main()
