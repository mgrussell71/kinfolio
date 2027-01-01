"""Events by time, and one event as a page of the chronicle. Correcting, joining and removing are in things.py."""
import json

from kinfolio import chronicle, homes
from kinfolio.core import bulk, search
from kinfolio.core.index import fold
from kinfolio.web import CoreError, call
from kinfolio.web.many import AT_ONCE, _later, chosen
from kinfolio.web.people import brand_new, change, page_of, rows, subject, text_of
from kinfolio.web.things import value_of
from kinfolio.web.timeline import all_events, all_milestones, among, dressed, told, with_faces

SHORT = 100     # days as numbers: an event within a month or so. What happened to anybody in the family then belongs beside it


@call("event/list")
def event_list(k, ask):
    """limit and offset: a part of them, when there are very many."""
    a, found, (limit, offset) = k.a, all_events(k), page_of(ask, 200, 1000)
    for name, kind in (("person", "people"), ("place", "places")):
        if ask.get(name):
            found = chronicle.told(a, {kind: [subject(k, ask[name], name)]}, found, [])[0]
    if words := str(ask.get("words") or "").strip():
        named, parts = {e["id"] for e in search.entities(a, "event", words, limit=100_000)}, fold(words).split()
        found = [e for e in found if e["id"] in named or all(f" {p}" in fold(f" {e['name']} {e['note']} {e['place']['name'] if e['place'] else ''} {e['when'] if e['date'] else ''}") for p in parts)]
    return {"events": dressed(k, found[offset:offset + limit]), "total": len(found)}


def day_of(d0: int | None, d1: int | None) -> str:
    """Under which heading of its page an item of an event stands: its day, or exactly what is known of its time."""
    return "undated" if d0 is None else homes.address("day", d0) if d0 == d1 else f"span:{d0}-{d1:08}"


@call("event/get")
def event_get(k, ask):
    """Each story also has `day`: the heading it belongs under."""
    a, id_ = k.a, subject(k, ask.need("id"), "event")
    every, inside = all_events(k), chronicle.INSIDE
    this, dated = next(e for e in every if e["id"] == id_), [e for e in every if e["first"] is not None]
    days = [{"home": day_of(d0, d1), "title": "Without a date" if d0 is None else chronicle.label(date[:10] if d0 == d1 else date), "count": n}
            for d0, d1, date, n in a.db.execute(f"SELECT d0, d1, min(date), count(*) FROM items WHERE item IN ({inside}) GROUP BY d0, d1 ORDER BY min(sort), d1", (id_,))]
    shas = [s for s, in a.db.execute(f"SELECT i.sha FROM items i WHERE i.stories>0 AND i.item IN ({inside}) ORDER BY {chronicle.SORT} LIMIT 200", (id_,))]
    day = {s: day_of(d0, d1) for s, d0, d1 in a.db.execute("SELECT sha, d0, d1 FROM items WHERE sha IN (SELECT value FROM json_each(?))", (json.dumps(shas),))}
    papers = [s for s, in a.db.execute(f"SELECT i.sha FROM items i WHERE (i.type='document' OR i.text>0) AND i.item IN ({inside}) ORDER BY {chronicle.SORT} LIMIT 200", (id_,))]
    here, near = among(k, inside, [id_], 50), {"before": None, "after": None}
    if this in dated:
        at = dated.index(this)
        for name, i in (("before", at - 1), ("after", at + 1)):
            if 0 <= i < len(dated):
                near[name] = {n: dated[i][n] for n in ("id", "name", "when")}
    there = {p["id"] for p in here["people"]}
    moments = [m for m in all_milestones(k) if this["first"] and m["first"] >= this["first"] and m["last"] <= this["last"] and (this["last"] - this["first"] <= SHORT or there & {p["id"] for p in m["people"]})]
    return {"event": dressed(k, [this])[0], "people": here["people"], "places": here["places"], "days": days, "stories": [{**s, "day": day[s["sha"]]} for s in told(k, shas)],
            "papers": rows(k, papers), "milestones": with_faces(k, moments), **near}


@call("event/new")
def event_new(k, ask):
    """The event and its items in one step with one undo. `place`: an ID, or {"name"} for a new one, which comes and goes with it. With very many items there is a `job`."""
    name, by = text_of(ask, "name"), k.by
    if not name:
        raise CoreError("Type a name.")
    shas = chosen(k, ask) if ask.get("items") is not None or ask.get("filters") is not None else []       # before anything is made: a wrong choice leaves nothing behind
    place, made = ask.get("place"), []
    if isinstance(place, dict):
        if not (called := text_of(place, "name")):
            raise CoreError("Type a name for the place.")
        place, made = brand_new("place", called)
    else:
        place = value_of(k, "", "place", place)
    id_, picks = brand_new("event", name, date=value_of(k, "", "date", ask.get("date")), place=place, note=value_of(k, "", "note", ask.get("note")))
    made, tag, title = [*made, *picks], {"kind": "event", "key": id_, "value": True}, f"New event: {name}"
    if not shas:
        return {"id": id_, "batch": change(k, made, title)["batch"], "changed": 0}
    if len(shas) > AT_ONCE:
        return {"id": id_, "batch": None, "changed": 0, **_later(k, title, lambda: bulk.apply(k.a, shas, tag, by=by, label=title, made=made))}
    done = bulk.apply(k.a, shas, tag, by=by, label=title, made=made)
    return {"id": id_, "batch": done["batch"], "changed": done["changed"]}
