"""The chronicle and its ruler: decades, years, months, days. The rule of time is in kinfolio/homes.py, the work in kinfolio/chronicle.py."""
import json

from kinfolio import chronicle, homes
from kinfolio.core import edtf, facts, search
from kinfolio.web import CoreError, call, when
from kinfolio.web.people import card, page_of, portraits, rows

FACES = 6       # so many faces beside an event
MOST = {"all": 4, "decade": 12}     # events and, of each kind, births, weddings and deaths that are sent for each part of such a page; the part itself says how many there are


ONCE = {"pairs": False}      # a photo and the back of it count once, as in every list of photos. Stories are told of both


# ---- shared with events.py, slides.py and dating.py -------------------------------------------------------------------------------

def filters_of(ask) -> dict:
    given = ask.get("filters") or {}
    if not isinstance(given, dict):
        raise CoreError("KinFolio doesn't understand these filters.")
    return given


def all_events(k) -> list[dict]:
    return k.keep("events by time", lambda: chronicle.events(k.a))


def all_milestones(k) -> list[dict]:
    tree = k.tree()
    return k.keep("milestones", lambda: chronicle.milestones(tree))


def dressed(k, those: list[dict]) -> list[dict]:
    """These events with their pictures, and `faces`: who was there most."""
    ids, faces = [e["id"] for e in those], {}
    covers = chronicle.covers(k.a, ids) if ids else {}
    people = k.tree().people
    for event, person, n in k.a.db.execute("""SELECT event, person, n FROM (SELECT e.subject event, p.subject person, count(DISTINCT p.item) n, row_number() OVER (PARTITION BY e.subject ORDER BY count(DISTINCT p.item) DESC, p.subject) nr
            FROM links e JOIN links p ON p.item=e.item AND p.kind='person' AND p.role='in' AND p.rank>=2 WHERE e.kind='event' AND e.rank>=2 AND e.subject IN (SELECT value FROM json_each(?))
            GROUP BY e.subject, p.subject) WHERE nr<=? ORDER BY event, nr""", (json.dumps(ids), FACES)) if ids else ():
        if person in people:
            faces.setdefault(event, []).append({**card(k, person), "here": n})
    return covered(k, [{**e, "cover": covers.get(e["id"], []), "faces": faces.get(e["id"], [])} for e in those])


def covered(k, those: list[dict]) -> list[dict]:
    """The IDs in each one's `cover` become rows, all in one question."""
    every = {r["sha"]: r for r in rows(k, [s for one in those for s in one["cover"]])}
    return [{**one, "cover": [every[s] for s in one["cover"] if s in every]} for one in those]


def told(k, shas: list[str]) -> list[dict]:
    """What people told about these items, in the shape of person/stories, with `home`: where its item lives in time."""
    known = {sha: k.a.about(sha).get("story", {}) for sha in shas}
    row, people, seen = {r["sha"]: r for r in rows(k, shas)}, k.tree().people, portraits(k)
    homes_ = {s: homes.of(d0, d1) for s, d0, d1 in k.a.db.execute("SELECT sha, d0, d1 FROM items WHERE sha IN (SELECT value FROM json_each(?))", (json.dumps(shas),))}
    found = []
    for sha in shas:
        said = sorted(((key, s) for key, s in known[sha].items() if s["value"]), key=lambda s: (s[1].get("at") or "", s[0]))
        if not said or sha not in row:
            continue
        linked = [{"id": l["id"], "name": l["name"], "role": l["role"], "word": card(k, l["id"])["word"], "portrait": l["id"] in seen}
                  for l in search.links(k.a, sha) if l["kind"] == "person" and l["status"] != facts.SUGGESTED and l["id"] in people]
        for key, s in said:
            text = str(s["value"])
            found.append({"sha": sha, "key": key, "kind": "story", "text": text[:1200], "more": len(text) > 1200, "by": s.get("by"), "at": s.get("at"), "status": s.get("status"),
                          "note": s.get("note"), "item": row[sha], "people": linked, "home": homes_[sha]})
    return found


def among(k, conditions: str, values: list, limit: int = 14) -> dict:
    """Who is in these items most, and where they were: {"people": [card + {"here"}], "places": [{"id", "name", "count"}]}."""
    ask = lambda kind, more: k.a.db.execute(f"""SELECT l.subject, e.name, count(DISTINCT l.item) n FROM links l JOIN entities e ON e.id=l.subject WHERE l.kind=? AND l.rank>=2 {more}
        AND l.item IN ({conditions}) GROUP BY l.subject ORDER BY n DESC, e.name LIMIT ?""", (kind, *values, limit)).fetchall()       # noqa: E731
    return {"people": [{**card(k, i), "here": n} for i, _, n in ask("person", "AND l.role='in'") if i in k.tree().people],
            "places": [{"id": i, "name": name, "count": n} for i, name, n in ask("place", "")]}


def with_faces(k, moments: list[dict]) -> list[dict]:
    """Milestones whose people have {"portrait", "word"}: "your mother"."""
    seen, tree = portraits(k), k.tree().people
    return [{**m, "people": [{**p, "portrait": p["id"] in seen, "word": card(k, p["id"])["word"] if len(moments) <= 300 and p["id"] in tree else None} for p in m["people"]]} for m in moments]


def _some(found: dict) -> None:
    """The whole chronicle of a large family has thousands of births: only the first of each part go to the page."""
    most = MOST.get(found["level"])
    if not most:
        return
    events, moments = {e["id"] for e in found["events"] if e["home"] == found["at"] or e["home"] in ("wide", "undated")}, []
    counts: dict[tuple, int] = {}
    for part in found["parts"]:
        events |= set(part["events"][:most])
    for m in found["milestones"]:
        key = (m["home"][:3] if found["level"] == "all" else m["home"][:4], m["kind"])
        counts[key] = counts.get(key, 0) + 1
        if counts[key] <= most + 1:
            moments.append(m)
    found["events"], found["milestones"] = [e for e in found["events"] if e["id"] in events], moments


# ---- the calls --------------------------------------------------------------------------------------------------------------------------

@call("time/page")
def time_page(k, ask):
    """One page. Besides: `people` and `places` of a decade, year, month or day. A wide page has only the first events and milestones of each part; `events` of a part names them all.
    newest: back through time. Parts, events and milestones come the other way round, so the first ones are the latest. A day always runs from morning to evening."""
    at, filters = ask.get("at") or "", {**ONCE, **{n: v for n, v in filters_of(ask).items() if n != "home"}}
    found = chronicle.page(k.a, at, filters, all_events(k), all_milestones(k))
    if ask.get("newest") and found["level"] != "day":
        for those in (found["parts"], found["shelves"], found["events"], found["milestones"], *(p["events"] for p in found["parts"])):
            those.reverse()
    _some(found)
    found["milestones"] = with_faces(k, found["milestones"])
    found["events"], found["parts"], found["shelves"] = dressed(k, found["events"]), covered(k, found["parts"]), covered(k, found["shelves"])
    if not at:
        return {**found, "people": [], "places": []}
    conditions, values = homes.where(k.a, {**filters, "home": at})
    there = among(k, f"SELECT i.item FROM items i WHERE {conditions}", values)
    for e in found["events"]:       # where an event was, is a place of its time too
        if e["place"] and e["place"]["id"] not in {p["id"] for p in there["places"]}:
            there["places"].append({**e["place"], "count": e["count"]})
    return {**found, **there}


@call("time/ruler")
def time_ruler(k, ask):
    return chronicle.ruler(k.a, {**ONCE, **filters_of(ask)})


@call("time/stories")
def time_stories(k, ask):
    """`total`, `limit` and `offset` count items that have a story; `stories` may be a few more.
    each: so many items of each part of the page `home`, with `counts`: how many of them each part has."""
    if ask.get("each"):
        return _each(k, {n: v for n, v in filters_of(ask).items() if n != "home"}, filters_of(ask).get("home") or "", page_of({"limit": ask["each"]}, 2, 10)[0])
    (conditions, values), (limit, offset) = homes.where(k.a, filters_of(ask)), page_of(ask, 60)
    shas = [s for s, in k.a.db.execute(f"SELECT i.sha FROM items i WHERE {conditions} AND i.stories>0 ORDER BY {chronicle.SORT} LIMIT ? OFFSET ?", (*values, limit, offset))]
    return {"stories": told(k, shas), "total": k.a.db.execute(f"SELECT count(*) FROM items i WHERE {conditions} AND i.stories>0", values).fetchone()[0]}


def _each(k, filters: dict, at: str, most: int) -> dict:
    level = homes.place(at)[0]
    finer = homes.LEVELS[min(homes.LEVELS.index(level) + 1, len(homes.LEVELS) - 1)]
    conditions, values = homes.where(k.a, {**filters, "home": at})
    found = k.a.db.execute(f"""SELECT sha, part, n, many FROM (SELECT i.sha, i.sort, i.nth, i.item, {homes.KEY[finer]} part, row_number() OVER w n, count(*) OVER (PARTITION BY {homes.KEY[finer]}, {_SHELF[finer]}) many
        FROM items i WHERE {conditions} AND i.stories>0 WINDOW w AS (PARTITION BY {homes.KEY[finer]}, {_SHELF[finer]} ORDER BY {chronicle.SORT})) i WHERE n<=? ORDER BY {chronicle.SORT}""", (*values, most)).fetchall()
    return {"stories": told(k, [f[0] for f in found]), "total": sum(f[3] for f in found if f[2] == 1), "counts": {homes.address(finer, f[1]): f[3] for f in found if f[1] is not None}}


_SHELF = {level: f"CASE WHEN {key} IS NULL THEN i.d0 || '-' || i.d1 END" for level, key in homes.KEY.items()}      # what fits no smaller part is told shelf by shelf


@call("time/read")
def time_read(k, ask):
    """A date as somebody types it, or chose it on the ruler."""
    if ask.get("text"):
        date = when(ask["text"])
    else:
        try:
            first, last = int(ask.need("first")), int(ask.need("last"))
            for d in (first, last):
                if d not in (edtf.FIRST, edtf.LAST):
                    edtf.span(homes.address("day", d))
            if first > last or (first, last) == (edtf.FIRST, edtf.LAST):
                raise ValueError
        except (TypeError, ValueError, OverflowError):
            raise CoreError("Those are not two days, one after the other.") from None
        date = f"../{last // 10000:04}" if first == edtf.FIRST else f"{first // 10000:04}/.." if last == edtf.LAST else chronicle.as_date(first, last)
    first, last, _ = edtf.span(date)
    return {"date": date, "when": edtf.words(date), "first": first, "last": last, "home": homes.of(first, last)}
