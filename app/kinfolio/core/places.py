"""Places: known by several names, with a position and a radius. Photos with GPS find their place by themselves."""
import json
import math

from kinfolio.core import facts, ids

RADIUS = 150  # metres, when a place has a position but no radius of its own
TOOL = "gps"


def metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    a = math.radians
    h = math.sin(a(lat2 - lat1) / 2) ** 2 + math.cos(a(lat1)) * math.cos(a(lat2)) * math.sin(a(lon2 - lon1) / 2) ** 2
    return 12742000 * math.asin(min(1.0, math.sqrt(h)))


def _box(lat: float, lon: float, radius: float) -> tuple[float, float, float, float]:
    high = radius / 111000
    wide = min(180.0, high / max(0.01, math.cos(math.radians(lat))))
    return lat - high, lat + high, lon - wide, lon + wide


def all_places(a) -> list[dict]:
    """Every place with a position: [{id, name, lat, lon, radius}]. A place that was joined with another still counts where it lies, under the other's ID and name."""
    rows = a.db.execute("SELECT r.id, r.name, e.lat, e.lon, e.radius FROM entities e JOIN entities r ON r.id=e.root WHERE e.type='place' AND r.type='place' AND e.lat IS NOT NULL ORDER BY e.id<>r.id, e.id")
    return [{"id": i, "name": n, "lat": la, "lon": lo, "radius": r or RADIUS} for i, n, la, lo, r in rows]


def near(a, lat: float, lon: float, within: float = 5000) -> list[dict]:
    """Known places around a position, the nearest first, each with metres."""
    found = [{**p, "metres": round(metres(lat, lon, p["lat"], p["lon"]))} for p in all_places(a)]
    close = sorted((p for p in found if p["metres"] <= within), key=lambda p: p["metres"])
    return list({p["id"]: p for p in reversed(close)}.values())[::-1]       # each place once, with its nearest spot


def items_near(a, lat: float, lon: float, radius: float) -> list[str]:
    """Items whose own position lies within the radius."""
    box = _box(lat, lon, radius)
    rows = a.db.execute("SELECT sha, lat, lon FROM items WHERE lat BETWEEN ? AND ? AND lon BETWEEN ? AND ? ORDER BY sort", box)
    return [s for s, la, lo in rows if metres(lat, lon, la, lo) <= radius]


def suggest(a) -> int:
    """Offer each item with GPS the smallest known place it lies in. Returns how many offers are new.

    Run it after an import, and after a place got a position or another radius: offers that no longer fit are withdrawn.
    """
    best: dict[str, tuple[float, str]] = {}
    for p in all_places(a):
        for sha in items_near(a, p["lat"], p["lon"], p["radius"]):
            if sha not in best or p["radius"] < best[sha][0]:
                best[sha] = (p["radius"], p["id"])
    wrong: dict[str, list[str]] = {}
    current, gone = set(), {f for t, in a.db.execute("SELECT takes_back FROM facts WHERE kind='take-back' AND tool=?", (TOOL,)) for f in json.loads(t or "[]")}
    for about, key, fact in a.db.execute("SELECT about, key, id FROM facts WHERE kind='place' AND key>='l-' AND key<'l.' AND tool=?", (TOOL,)):
        if fact in gone:  # withdrawn when the place moved or was removed: it can be offered again
            continue
        if best.get(about, (0, ""))[1] == key:
            current.add(about)
        else:
            wrong.setdefault(about, []).append(fact)
    offers = [{"about": s, "kind": "place", "key": p, "sure": 0.95, "note": "from the position in the file"} for s, (_, p) in best.items() if s not in current]
    withdrawn = []
    for about, those in wrong.items():
        live = {f["id"] for f in facts.standing(a.index.facts_of(about), a.index.dropped())}
        if ended := [f for f in those if f in live]:
            withdrawn.append({"about": about, "kind": "take-back", "value": True, "takes_back": ended, "tool": TOOL})
    a.write(withdrawn)
    return a.suggest_many(offers, tool=TOOL)


def unnamed(a, radius: float = 300) -> list[dict]:
    """Spots where photos were taken that belong to no place yet: [{lat, lon, radius, count, items}], the busiest first."""
    rows = a.db.execute("""SELECT sha, lat, lon FROM items i WHERE lat IS NOT NULL AND NOT EXISTS
                           (SELECT 1 FROM links l WHERE l.item=i.item AND l.kind='place') ORDER BY sort""").fetchall()
    grid: dict[tuple[int, int], list[dict]] = {}
    spots, step = [], radius / 111000
    for sha, lat, lon in rows:
        wide = step / max(0.01, math.cos(math.radians(round(lat, 1))))
        y, x = int(lat // step), int(lon // wide)
        spot = next((s for dy in (-1, 0, 1) for dx in (-1, 0, 1) for s in grid.get((y + dy, x + dx), ()) if metres(lat, lon, s["lat"], s["lon"]) <= radius), None)
        if not spot:
            spot = {"lat": lat, "lon": lon, "radius": radius, "count": 0, "items": []}
            spots.append(spot)
            grid.setdefault((y, x), []).append(spot)
        spot["count"] += 1
        spot["items"].append(sha)
    return sorted(spots, key=lambda s: -s["count"])


def create(a, name: str, *, by: str, lat: float | None = None, lon: float | None = None, radius: float | None = None, also=()) -> str:
    """Make a place. also: other names it has, or had."""
    spot = None if lat is None else {"lat": lat, "lon": lon, **({"radius": radius} if radius else {})}
    place = a.new("place", name, by=by, position=spot)
    for other in also:
        a.say(place, "also", other, key=other, by=by)
    if spot:
        suggest(a)
    return place


def find(a, name: str) -> list[dict]:
    """Places by any of their names."""
    from kinfolio.core.search import entities
    return [e for e in entities(a, "place", name)]


def of_item(a, sha: str) -> list[dict]:
    rows = a.db.execute("SELECT e.id, e.name, l.status, l.sure FROM items i JOIN links l ON l.item=i.item JOIN entities e ON e.id=l.subject WHERE i.sha=? AND l.kind='place'", (sha,))
    return [{"id": i, "name": n, "status": s, "sure": q} for i, n, s, q in rows]


def details(a, place: str) -> dict:
    row = a.db.execute("SELECT data FROM entities WHERE id=?", (place,)).fetchone()
    return json.loads(row[0]) if row and ids.type_of(place) == "place" else {}
