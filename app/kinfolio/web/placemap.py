"""The map: places, spots without a name, and the outlines behind them."""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from kinfolio.core import paths, places
from kinfolio.outlines import LEVELS
from kinfolio.web import CoreError, File, call, files
from kinfolio.web.people import YEAR

SPOTS = 1000        # the busiest spots without a name; more dots than this say nothing
LOOKUP = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"        # free, without an account; the United States only


def about() -> dict | None:
    """What outlines are on this drive. Looked up each time: they can arrive while KinFolio runs."""
    folder = paths.tool("outlines")
    levels = [n for n in LEVELS if (folder / f"{n}.json").is_file()]
    if not levels:
        return None
    try:
        found = json.loads((folder / "about.json").read_text("utf-8"))
        found = found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        found = {}
    return {"levels": levels, "credit": str(found.get("credit") or "Natural Earth"), "version": str(found.get("version") or "")}


def offered() -> bool:
    """Whether KinFolio can fetch the outlines: somebody has checked where they come from."""
    try:
        listed = json.loads((Path(__file__).resolve().parents[2] / "parts.json").read_text("utf-8"))["parts"]
        return any(p["name"] == "outlines" and p["checked"] and all(f.get("sha256") for f in p["files"]) for p in listed)
    except (OSError, ValueError, KeyError):
        return False


@call("places/map")
def places_map(k, ask):
    """nowhere: the places without a position, for the list beside the map."""
    def look():
        rows = k.a.db.execute(f"""SELECT e.id, e.name, e.lat, e.lon, e.radius, count(DISTINCT l.item), min({YEAR}), max({YEAR}), json_extract(e.data, '$.address.value') FROM entities e
            LEFT JOIN links l ON l.subject=e.id AND l.rank>=2 LEFT JOIN items i ON i.item=l.item WHERE e.type='place' AND e.root=e.id GROUP BY e.id ORDER BY e.name COLLATE NOCASE""").fetchall()
        those = [dict(zip(("id", "name", "lat", "lon", "radius", "count", "first", "last", "address"), r)) for r in rows]
        there, nowhere = [{**p, "radius": p["radius"] or places.RADIUS} for p in those if p["lat"] is not None], [p for p in those if p["lat"] is None]
        spots = [{n: s[n] for n in ("lat", "lon", "radius", "count")} for s in places.unnamed(k.a)]
        return {"places": there, "spots": spots[:SPOTS], "more_spots": max(0, len(spots) - SPOTS), "without": len(nowhere), "nowhere": [{n: p[n] for n in ("id", "name", "count", "first", "last", "address")} for p in nowhere]}
    return {**k.keep("map", look), "outlines": about(), "offered": offered()}


# ---- an address on the map ---------------------------------------------------------------------------------------------------------------

@call("places/lookup")
def lookup(k, ask):
    """Where an address is, from the US Census Bureau. Only when somebody presses the button, and only the address goes there: no name, no photo, nothing about this PC."""
    address = " ".join(str(ask.need("address")).split())[:300]
    if len(address) < 5:
        raise CoreError("Type the whole address first: number, street, town and state.")
    where = os.environ.get("KINFOLIO_LOOKUP") or LOOKUP          # the tests have one of their own
    request = urllib.request.Request(f"{where}?{urllib.parse.urlencode({'address': address, 'benchmark': 'Public_AR_Current', 'format': 'json'})}", headers={"User-Agent": "KinFolio"})
    try:
        with urllib.request.urlopen(request, timeout=20) as answer:
            those = json.loads(answer.read(1_000_000))["result"]["addressMatches"]
        found = [{"address": str(m["matchedAddress"])[:200], "lat": round(float(m["coordinates"]["y"]), 6), "lon": round(float(m["coordinates"]["x"]), 6)} for m in those[:8]]
    except OSError:
        raise CoreError("The address service can't be reached. Is this PC on the internet? You can also save the address now and look it up later.") from None
    except (ValueError, KeyError, TypeError):
        raise CoreError("The address service gave an answer that KinFolio can't read.") from None
    return {"found": [m for m in found if -90 <= m["lat"] <= 90 and -180 <= m["lon"] <= 180], "credit": "US Census Bureau"}


@files("outlines")
def outlines(k, level, version=""):
    """One level of the outlines. Any other name is not there."""
    return File(path=paths.tool("outlines", f"{level}.json"), type="application/json") if level in LEVELS else None
