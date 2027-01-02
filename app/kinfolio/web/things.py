"""Places, events and albums."""
from kinfolio.core import edtf, ids, places, search
from kinfolio.web import CoreError, call, when
from kinfolio.web.people import DATES, YEAR, also, brand_new, bring_back, card, change, data_of, join, named, names_too, page_of, rows, shown, subject, take_away, text_of

KINDS = ("place", "event", "group")
FILTER = {"place": "places", "event": "events", "group": "groups"}
SAYS = {"place": ("name", "note", "address", "position"), "event": ("name", "note", "date", "place"), "group": ("name", "note", "rule")}
AT_ONCE = 1000      # photos with a position that are looked through while the page waits


def _kind(kind) -> str:
    if kind not in KINDS:
        raise CoreError("Choose places, events or albums.")
    return kind


# ---- what the page sent, checked ------------------------------------------------------------------------------------------

def position(value) -> dict | None:
    """{"lat", "lon", "radius"} as numbers, or None when nothing was filled in."""
    if not isinstance(value, dict) or value.get("lat") in (None, "") and value.get("lon") in (None, ""):
        return None
    try:
        lat, lon = float(value["lat"]), float(value["lon"])
        radius = float(value["radius"]) if value.get("radius") not in (None, "") else None
    except (TypeError, ValueError, KeyError):
        raise CoreError("A position needs two numbers, such as 54.5019 and -3.1504.") from None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise CoreError("That position is not on the map.")
    if radius is not None and not 1 <= radius <= 1_000_000:
        raise CoreError("The radius is in metres, from 1 to 1,000,000.")
    return {"lat": lat, "lon": lon, **({"radius": radius} if radius else {})}


def rule_of(k, value, own: str = "") -> dict | None:
    """Filters for an album that fills itself. Wrong ones are refused now, not when somebody opens the album."""
    if not value:
        return None
    if not isinstance(value, dict):
        raise CoreError("KinFolio doesn't understand these filters.")
    value = {n: v for n, v in value.items() if v not in (None, "", [], {}) and n != "items"}
    if value.get("home"):
        raise CoreError("An album can't fill itself with a page of the chronicle. Choose years in Photos and Papers, or save these photos as they are now.")
    if own and own in (value.get("groups") or ()):
        raise CoreError("An album can't fill itself with itself.")
    if not set(value) - {"pairs", "any_person", "sure"}:
        raise CoreError("Choose at least one filter for an album that fills itself.")
    search.find(k.a, value, limit=1)
    return value


def value_of(k, id_: str, kind: str, value):
    """One answer about a place, event or album, ready to be kept. None: take it away."""
    if kind == "position":
        return position(value)
    if kind == "rule":
        return rule_of(k, value, id_)
    if value is None or isinstance(value, str) and not value.strip():
        if kind == "name":
            raise CoreError("Type a name.")
        return None
    if kind in DATES:
        return when(value)
    if not isinstance(value, str):
        raise CoreError("That is not a text.")
    return subject(k, value, "place") if kind == "place" else value.strip() if kind == "note" else " ".join(value.split())


def look_around(k) -> dict:
    """After a place came, moved or went: photos with a position find their place again. With many of them in the background: then there is a job."""
    a = k.a
    if a.db.execute("SELECT count(*) FROM items WHERE lat IS NOT NULL").fetchone()[0] <= AT_ONCE:
        return {"suggested": places.suggest(a), "job": None}

    def work(job):
        job.say("Finding the place of each photo")
        return {"suggested": places.suggest(a)}
    return {"suggested": None, **k.jobs.add("Finding the place of each photo", work, kind="places", doing="finding the place of each photo", once=True)}


# ---- lists and one of them --------------------------------------------------------------------------------------------------

def _covers(k, things: list[dict]) -> dict[str, dict]:
    """{id: a row}: a photo when there is one, the first by date."""
    found = {}
    for t in things:
        if t.get("rule"):
            conditions, values = search.where(k.a, {"groups": [t["id"]]})
            row = k.a.db.execute(f"SELECT i.sha FROM items i WHERE {conditions} ORDER BY i.type<>'photo', i.sort, i.item LIMIT 1", values).fetchone()
        else:
            row = k.a.db.execute("SELECT i.sha FROM links l JOIN items i ON i.item=l.item WHERE l.subject=? AND l.rank>=2 ORDER BY i.type<>'photo', i.sort, i.item LIMIT 1", (t["id"],)).fetchone()
        if row:
            found[t["id"]] = row[0]
    those = {r["sha"]: r for r in rows(k, found.values())}
    return {i: those[s] for i, s in found.items() if s in those}


def _between(k, id_: str) -> tuple:
    return k.a.db.execute(f"SELECT min({YEAR}), max({YEAR}) FROM links l JOIN items i ON i.item=l.item WHERE l.subject=? AND l.rank>=2 AND i.d0 IS NOT NULL", (id_,)).fetchone()


@call("thing/list")
def thing_list(k, ask):
    """sort: name, count or date. Events come by date when nothing is asked. The number of an album that fills itself is what is in it now."""
    kind, (limit, offset) = _kind(ask.need("kind")), page_of(ask, 60)
    sort = ask.get("sort") or ("date" if kind == "event" else "name")
    if sort not in ("name", "count", "date"):
        raise CoreError(f"KinFolio can't sort by {sort}.")
    found = search.entities(k.a, kind, str(ask.get("words") or ""), limit=100_000)
    ruled = lambda t: {**t, "count": search.find(k.a, {"groups": [t["id"]]}, limit=0)["total"]} if t.get("rule") else t  # noqa: E731
    if sort == "count":
        found = sorted(map(ruled, found), key=lambda t: -t["count"])
    elif sort == "date":
        found.sort(key=lambda t: edtf.span(t["date"])[2] if edtf.valid(t["date"]) else 10**15)
    page = found[offset:offset + limit]
    page = page if sort == "count" else [ruled(t) for t in page]
    covers, things = _covers(k, page), []
    for t in page:
        first, last = _between(k, t["id"])
        things.append({**{n: t.get(n) for n in ("id", "name", "count", "when", "date", "also", "lat", "lon", "radius", "rule", "note", "address", "settle")}, "first": first, "last": last, "cover": covers.get(t["id"])})
    return {"things": things, "total": len(found)}


@call("thing/get")
def thing_get(k, ask):
    id_ = subject(k, ask.need("id"), *KINDS)
    kind, data = ids.type_of(id_), data_of(k, id_)
    answers = {n: shown(k.a.answer(id_, n) if data[n]["status"] == "to be settled" else data[n], date=n in DATES) for n in SAYS[kind] if n in data}
    lat, lon, radius = k.a.db.execute("SELECT lat, lon, radius FROM entities WHERE id=?", (id_,)).fetchone()
    at = k.root_of(data.get("place", {}).get("value"))
    inside = search.facets(k.a, {FILTER[kind]: [id_]}, which=("year", "person", "event"), limit=24)
    here = k.a.db.execute("SELECT id, name, date FROM entities WHERE type='event' AND root=id AND data LIKE '%\"place\"%' ORDER BY sort").fetchall() if kind == "place" else ()
    events = {i: (n, d) for i, n, d in here if k.root_of(data_of(k, i).get("place", {}).get("value")) == id_}
    for e in inside["event"]:
        if e["id"] != id_ and e["id"] not in events:
            events[e["id"]] = k.a.db.execute("SELECT name, date FROM entities WHERE id=?", (e["id"],)).fetchone()
    return {"id": id_, "kind": kind, "name": named(k, id_), "also": names_too(k, id_), "note": data.get("note", {}).get("value"), "address": data.get("address", {}).get("value"), "date": answers.get("date"),
            "position": {"lat": lat, "lon": lon, "radius": radius or places.RADIUS} if lat is not None else None, "place": {"id": at, "name": named(k, at)} if at else None,
            "rule": data.get("rule", {}).get("value"), "count": inside["total"], "years": [{"year": y["value"], "count": y["count"]} for y in inside["year"] if y["value"] is not None],
            "undated": sum(y["count"] for y in inside["year"] if y["value"] is None),
            "people": [{**card(k, p["id"]), "here": p["count"]} for p in inside["person"] if p["id"] in k.tree().people],
            "events": [{"id": i, "name": n, "when": edtf.words(d, "")} for i, (n, d) in events.items()], "answers": answers}


# ---- making and correcting --------------------------------------------------------------------------------------------------

@call("thing/new")
def thing_new(k, ask):
    kind, name = _kind(ask.need("kind")), text_of(ask, "name")
    if not name:
        raise CoreError("Type a name.")
    given = {**ask, "position": {n: ask.get(n) for n in ("lat", "lon", "radius")}}
    more = {n: value_of(k, "", n, given.get(n)) for n in SAYS[kind] if n != "name"}
    id_, picks = brand_new(kind, name, **more)
    done = change(k, picks, f"New: {name}")
    return {"id": id_, "batch": done["batch"], **({"job": look_around(k)["job"]} if more.get("position") else {})}


@call("thing/say")
def thing_say(k, ask):
    id_, kind = subject(k, ask.need("id"), *KINDS), ask.need("kind")
    if kind not in SAYS[ids.type_of(id_)]:
        raise CoreError(f"KinFolio can't keep {kind} there.")
    value = value_of(k, id_, kind, ask.get("value"))
    if kind == "position" and (old := k.a.answer(id_, kind)["value"]):
        for (one,) in k.a.db.execute("SELECT id FROM entities WHERE root=? AND id<>root", (id_,)).fetchall():
            if k.a.answer(one, kind)["value"] == old:       # one that was joined with it lay there as well, and moves along
                if value is None:
                    take_away(k, one, kind)
                else:
                    k.a.say(one, kind, value, by=k.by, replace=True)
    if value is None:
        take_away(k, id_, kind)
    else:
        k.a.say(id_, kind, value, by=k.by, replace=bool(ask.get("replace")))
    around = look_around(k) if kind == "position" else {}
    return {"answer": shown(k.a.answer(id_, kind), date=kind in DATES), **({"job": around["job"]} if around else {})}


@call("thing/also")
def thing_also(k, ask):
    return {"also": also(k, subject(k, ask.need("id"), *KINDS), text_of(ask, "name"), bool(ask.get("no")))}


@call("thing/join")
def thing_join(k, ask):
    extra, keep = subject(k, ask.need("extra"), *KINDS), subject(k, ask.need("keep"), *KINDS)
    done = join(k, extra, keep)
    return {"batch": done["batch"], **({"job": look_around(k)["job"]} if ids.type_of(keep) == "place" else {})}


@call("thing/remove")
def thing_remove(k, ask):
    id_ = subject(k, ask.need("id"), *KINDS)
    k.a.remove(id_, by=k.by)
    if ids.type_of(id_) == "place":     # its photos may lie in a larger place too
        look_around(k)


@call("thing/back")
def thing_back(k, ask):
    if ids.type_of(bring_back(k, ask.need("id"), *KINDS)) == "place":
        look_around(k)


# ---- places from the positions in photos --------------------------------------------------------------------------------------

@call("places/unnamed")
def unnamed(k, ask):
    """Spots with photos but no place yet, the busiest first, with the known places near them: maybe that one is only too small."""
    spots, (limit, offset) = places.unnamed(k.a), page_of(ask, 60, 300)
    return {"spots": [{**{n: s[n] for n in ("lat", "lon", "radius", "count")}, "items": s["items"][:12],
                       "near": [{n: p[n] for n in ("id", "name", "metres")} for p in places.near(k.a, s["lat"], s["lon"])[:3]]} for s in spots[offset:offset + limit]], "total": len(spots)}


@call("places/suggest")
def suggest(k, ask):
    return look_around(k)
