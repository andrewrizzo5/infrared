"""Small, polite client for the public Google Trends endpoints. Standard library only, no key."""
import http.client, http.cookiejar, json, time, urllib.error, urllib.parse, urllib.request

BASE = "https://trends.google.com/trends/api/"
FOOTWEAR = 697  # Google Trends category: Shopping > Apparel > Footwear


class RateLimited(Exception):
    """Google asked us to slow down. Stop and try again much later."""


class Unreachable(Exception):
    """No usable answer after several tries, usually because the connection is down. Try again soon."""


DROPPED = (OSError, http.client.HTTPException)  # timeouts, resets and half-finished answers


class Trends:
    def __init__(self, gap=20, retries=2, log=print):
        self.gap, self.retries, self.log = gap, retries, log
        self.last, self.requests, self.opener = 0.0, 0, None

    def _connect(self):
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        self.opener.addheaders = [("User-Agent", "Mozilla/5.0"), ("Accept-Language", "en-US")]
        try:  # public RSS feed; sets the ordinary session cookie
            self.opener.open("https://trends.google.com/trending/rss?geo=US", timeout=20).read()
        except DROPPED:
            pass

    def _get(self, path, params):
        url = BASE + path + "?" + urllib.parse.urlencode(params)
        for attempt in range(self.retries + 1):
            if self.opener is None:
                self._connect()
            pause = self.last + self.gap - time.time()
            if pause > 0:
                time.sleep(pause)
            self.last = time.time()
            self.requests += 1
            try:
                body = self.opener.open(url, timeout=30).read().decode("utf-8")
                return json.loads(body[body.index("{"):])
            except urllib.error.HTTPError as e:
                if e.code != 429 and e.code < 500:
                    raise
                why, limited = "HTTP %d" % e.code, e.code == 429
            except DROPPED + (ValueError,) as e:
                why, limited = type(e).__name__, False
            if limited:  # never push back when Google says stop
                raise RateLimited(why)
            if attempt == self.retries:
                raise Unreachable(why)
            wait = 5 * (attempt + 1)
            self.log("  %s from Google, waiting %ds" % (why, wait))
            time.sleep(wait)
            self.opener = None

    def _widgets(self, terms, when, geo):
        req = {"comparisonItem": [{"keyword": t, "geo": geo, "time": when} for t in terms],
               "category": FOOTWEAR, "property": ""}
        d = self._get("explore", {"hl": "en-US", "tz": "0", "req": json.dumps(req)})
        return {w["id"]: w for w in d["widgets"]}

    def _widget(self, path, w):
        return self._get("widgetdata/" + path, {"hl": "en-US", "tz": "0",
                         "req": json.dumps(w["request"]), "token": w["token"]})["default"]

    def compare(self, terms, when, geo="", series=True, maps=("COUNTRY",)):
        """Compare up to 5 terms. Returns (times, rows of values, {place id: (info, shares)}).

        maps: how finely to break down the area: COUNTRY, REGION (states, provinces), DMA (US metros), CITY.
        """
        ws = self._widgets(terms, when, geo)
        times, rows = [], []
        if series:
            for p in self._widget("multiline", ws["TIMESERIES"])["timelineData"]:
                times.append(int(p["time"]))
                rows.append(p["value"])
        places = {}
        for res in maps if "GEO_MAP" in ws else ():
            w = json.loads(json.dumps(ws["GEO_MAP"]))
            w["request"]["resolution"] = res
            try:
                found = self._widget("comparedgeo", w).get("geoMapData", [])
            except urllib.error.HTTPError as e:  # this breakdown is not offered here; keep the others
                self.log("  no %s breakdown for %s (HTTP %d)" % (res, geo or "the world", e.code))
                continue
            for g in found:
                if not any(g["hasData"]):
                    continue
                at = g.get("coordinates") or {}
                info = {"n": g["geoName"], "t": res.lower(), "in": geo}
                if res == "CITY":
                    info.update(lat=round(at.get("lat", 0), 2), lng=round(at.get("lng", 0), 2))
                    code = "%s/%s@%.1f,%.1f" % (geo, g["geoName"], info["lat"], info["lng"])
                else:
                    code = g["geoCode"] if res != "DMA" else "US-" + str(g["geoCode"]).split("-")[-1]
                places[code] = (info, g["value"])
        return times, rows, places

    def related(self, term, when, geo=""):
        """Top and rising searches for a term (or, with an empty term, for all footwear)."""
        w = self._widgets([term], when, geo).get("RELATED_QUERIES")
        if not w:
            return [], []
        lists = self._widget("relatedsearches", w).get("rankedList", [])
        out = [[(k["query"], k["value"], k["formattedValue"]) for k in l["rankedKeyword"]] for l in lists]
        return (out + [[], []])[:2]
