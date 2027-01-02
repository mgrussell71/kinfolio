"""Groups: the ones KinFolio offers, and the ones people save.

offers() proposes sets of items that probably belong together. Each has a key; items(a, key) lists what is in it now, so that a page can show
them all, let someone untick a few, and then use bulk.apply(). Nothing is stored until a person does that.
"""
from datetime import date

from kinfolio.core import clues, edtf, lookalike, places, scenes
from kinfolio.core.paths import CoreError

KINDS = {"folder": "Probably together: they lay in one folder", "day": "Same day", "event": "Likely the same event", "place": "Same place", "people": "The same people", "alike": "Look-alikes", "scene": "Looks like the same place"}


def _days(number: int) -> int:
    return date(number // 10000, number // 100 % 100, number % 100).toordinal()


def _runs(a, gap: int = 1, far: float = 40_000) -> list[list[tuple]]:
    """Photos and videos with a whole date, cut where nothing was taken for more than `gap` days or the place jumps."""
    rows = a.db.execute("SELECT item, sha, d0, lat, lon FROM items WHERE d0=d1 AND type IN ('photo','video') ORDER BY sort, nth, item")
    runs, last, spot = [], None, None
    for row in rows:
        day, here = _days(row[2]), (row[3], row[4]) if row[3] is not None else None
        if last is None or day - last > gap or here and spot and day != last and places.metres(*here, *spot) > far:
            runs.append([])
            spot = None
        runs[-1].append(row)
        last, spot = day, here or spot
    return runs


def _span(first: int, last: int) -> str:
    text = lambda d: f"{d // 10000:04}-{d // 100 % 100:02}-{d % 100:02}"  # noqa: E731
    return text(first) if first == last else f"{text(first)}/{text(last)}"


def offers(a, kinds=("event", "folder", "day", "place", "people", "alike"), limit: int = 60, least: int = 3) -> list[dict]:
    """[{key, kind, title, why, count, bare, date, cover}]: bare is how many have no event, person or place yet; those with most to do come first."""
    db, found = a.db, []
    bare = "NOT EXISTS (SELECT 1 FROM links l WHERE l.item=i.item AND l.rank>=4 AND l.kind IN ('event','person','place'))"

    def add(kind, key, title, count, bare_, when=None, cover=()):
        found.append({"key": f"{kind}|{key}", "kind": kind, "why": KINDS[kind], "title": title, "count": count, "bare": bare_, "date": when, "cover": list(cover)[:4]})
    if "folder" in kinds:
        for folder, n, b in db.execute(f"SELECT i.folder, count(*) n, sum({bare}) FROM items i GROUP BY i.folder HAVING n>=? ORDER BY 3 DESC", (least,)).fetchall():
            if clues.says_nothing(folder):
                continue
            if sum(o["kind"] == "folder" for o in found) >= limit:
                break
            add("folder", folder, folder.split("/")[-1], n, b, cover=[s for s, in db.execute("SELECT sha FROM items WHERE folder=? LIMIT 4", (folder,))])
    if "day" in kinds:
        for day, n, b in db.execute(f"SELECT i.d0, count(*) n, sum({bare}) FROM items i WHERE i.d0=i.d1 GROUP BY i.d0 HAVING n>=? ORDER BY 3 DESC LIMIT ?", (least, limit)).fetchall():
            add("day", day, edtf.words(_span(day, day)), n, b, _span(day, day), [s for s, in db.execute("SELECT sha FROM items WHERE d0=? AND d1=? LIMIT 4", (day, day))])
    if "event" in kinds:
        named = {i for i, in db.execute("SELECT item FROM links WHERE rank>=4 AND kind IN ('event','person','place')")}
        for run in _runs(a):
            if len(run) >= max(least, 4):
                when = _span(run[0][2], run[-1][2])
                add("event", f"{run[0][2]}-{run[-1][2]}", edtf.words(when), len(run), sum(r[0] not in named for r in run), when, [r[1] for r in run[::max(1, len(run) // 4)]])
    if "place" in kinds:
        for spot in places.unnamed(a):
            if spot["count"] >= least:
                add("place", f"{spot['lat']},{spot['lon']},{spot['radius']}", f"A spot at {spot['lat']:.3f}, {spot['lon']:.3f}", spot["count"], spot["count"], cover=spot["items"])
    if "people" in kinds:
        sets: dict[tuple, list] = {}
        for item, who in db.execute("SELECT item, group_concat(subject) FROM (SELECT DISTINCT item, subject FROM links WHERE kind='person' AND role='in' AND rank>=2 ORDER BY item, subject) GROUP BY item HAVING count(*) BETWEEN 2 AND 8"):
            sets.setdefault(who, []).append(item)
        names = dict(db.execute("SELECT id, name FROM entities WHERE type='person'"))
        for who, those in sets.items():
            if len(those) >= least:
                add("people", who, " and ".join(names.get(p, "?") for p in who.split(",")), len(those), 0, cover=[s for s, in db.execute(f"SELECT sha FROM items WHERE item IN ({','.join(map(str, those[:4]))})")])
    if "alike" in kinds:
        for those in lookalike.groups(a):
            add("alike", those[0], db.execute("SELECT coalesce(title, name) FROM items WHERE sha=?", (those[0],)).fetchone()[0], len(those), 0, cover=those)
    if "scene" in kinds:
        for those in scenes.groups(a):
            if len(those) >= least:
                add("scene", those[0], "Like " + db.execute("SELECT coalesce(title, name) FROM items WHERE sha=?", (those[0],)).fetchone()[0], len(those), 0, cover=those)
    found.sort(key=lambda o: (-o["bare"], -o["count"], o["key"]))
    each: dict[str, int] = {}
    return [o for o in found if (each.update({o["kind"]: each.get(o["kind"], 0) + 1}) or each[o["kind"]] <= limit)]


def items(a, key: str) -> list[str]:
    """What an offered group holds now, by date."""
    kind, _, what = key.partition("|")
    db, by_date = a.db, "ORDER BY sort, nth, item"
    if kind == "folder":
        return [s for s, in db.execute(f"SELECT sha FROM items WHERE folder=? {by_date}", (what,))]
    if kind == "day":
        return [s for s, in db.execute(f"SELECT sha FROM items WHERE d0=? AND d1=? {by_date}", (int(what), int(what)))]
    if kind == "event":
        first, last = map(int, what.split("-"))
        return next(([r[1] for r in run] for run in _runs(a) if run[0][2] <= last and run[-1][2] >= first), [])
    if kind == "place":
        lat, lon, radius = map(float, what.split(","))
        spot = next((s for s in places.unnamed(a) if (s["lat"], s["lon"]) == (lat, lon)), None)  # those that were counted: near it, and without a place
        if spot:
            return spot["items"]
        placed = {s for s, in db.execute("SELECT i.sha FROM items i JOIN links l ON l.item=i.item WHERE l.kind='place' AND i.lat IS NOT NULL")}
        return [s for s in places.items_near(a, lat, lon, radius) if s not in placed]
    if kind == "people":
        who = what.split(",")
        marks = ",".join("?" * len(who))
        return [s for s, in db.execute(f"SELECT sha FROM items WHERE item IN (SELECT item FROM links WHERE kind='person' AND role='in' AND rank>=2 AND item IN (SELECT item FROM links WHERE subject=? AND role='in' AND rank>=2) GROUP BY item HAVING count(*)=? AND sum(subject IN ({marks}))=?) {by_date}", (who[0], len(who), *who, len(who)))]
    if kind in ("alike", "scene"):
        return next((g for g in (lookalike if kind == "alike" else scenes).groups(a) if what in g), [])
    raise CoreError("KinFolio doesn't know that group.")


def around(a, sha: str, hours: float = 3) -> list[str]:
    """Items taken shortly before and after this one."""
    row = a.db.execute("SELECT sort, d0, d1 FROM items WHERE sha=?", (sha,)).fetchone()
    if not row or row[1] is None or row[1] != row[2]:
        return []
    from datetime import datetime, timedelta
    at = datetime.strptime(f"{row[0]:014}", "%Y%m%d%H%M%S")
    try:
        low, high = (int(f"{t.year:04}" + t.strftime("%m%d%H%M%S")) for t in (at + timedelta(hours=h) for h in (-hours, hours)))
    except OverflowError:
        low = high = row[0]
    return [s for s, in a.db.execute("SELECT sha FROM items WHERE sort BETWEEN ? AND ? AND d0=d1 ORDER BY sort, nth, item", (low, high))]


# ---- saved groups --------------------------------------------------------------------------------------------------------------------

def save(a, name: str, shas=(), *, by: str, rule: dict | None = None, note: str = "") -> dict:
    """Save a group, such as an album. With a rule (filters for search.find) it fills itself. Returns {group, batch}."""
    from kinfolio.core import bulk, search
    if rule:
        search.where(a, rule)  # a wrong filter is refused now
    group = a.new("group", name, by=by, note=note, rule=rule)
    done = bulk.apply(a, shas, {"kind": "group", "key": group}, by=by, label=f"Added to {name}") if shas else {"batch": None}
    return {"group": group, "batch": done["batch"]}


def saved(a) -> list[dict]:
    """[{id, name, count, rule, note}]"""
    from kinfolio.core import search
    found = search.entities(a, "group")
    for g in found:
        if g.get("rule"):
            g["count"] = search.find(a, {"groups": [g["id"]]}, limit=0)["total"]
    return found

