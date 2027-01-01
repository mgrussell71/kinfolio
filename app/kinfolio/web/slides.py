"""The slideshow, part by part."""
import json
import weakref

from kinfolio import chronicle, homes
from kinfolio.web import CoreError, call
from kinfolio.web.media import row_broken
from kinfolio.web.people import page_of, rows
from kinfolio.web.timeline import all_events, all_milestones, filters_of, told

SAID = {"born": "{} was born", "married": "{} married", "died": "{} died"}
_latest: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()


def _chapter(d0: int | None, d1: int | None, date: str | None) -> tuple[str, str]:
    """The card an item belongs under, (home, title). By its home in time, so "the 1960s" is not 1960."""
    home = homes.of(d0, d1)
    if home == "undated":
        return home, "Without a date"
    if home == "wide":
        words = chronicle.label(date)
        return f"{d0}-{d1}", words[:1].upper() + words[1:]
    return (home, f"The {chronicle.title(home)}") if home.endswith("X") else (home[:4], home[:4])


def _of_year(milestones: list[dict], year: str) -> str:
    """What the family tree says about a year, for its card."""
    said = [SAID[m["kind"]].format(" and ".join(p["name"] for p in m["people"])) for m in milestones if m["home"][:4] == year]
    return ". ".join(said[:4]) + "." if said else ""


def _shown(k, ask) -> list[str]:
    """What a slideshow shows, by date. The latest one is remembered until something changes: the page asks for it part by part."""
    items = ask.get("items")
    if items is not None and (not isinstance(items, list) or not all(isinstance(s, str) for s in items)):
        raise CoreError("Choose one or more items.")
    chosen = {"items": items} if items is not None else filters_of(ask)
    now = (k.version, k.a.index.path, json.dumps(chosen, sort_keys=True))
    held = _latest.get(k)
    if not held or held[0] != now:
        conditions, values = homes.where(k.a, chosen)
        held = _latest[k] = (now, [s for s, in k.a.db.execute(f"SELECT i.sha FROM items i WHERE {conditions} AND i.type<>'document' AND {chronicle.SHOWS} ORDER BY {chronicle.SORT}", values)])
    return held[1]


@call("show/slides")
def slides(k, ask):
    """A slide also has `home`, for the ruler, and `broken` when only its small sheet can be shown. With `from` (an item) in place of `offset`: the part that begins with it. With `year`: the first of that year or later."""
    a, those, (limit, offset) = k.a, _shown(k, ask), page_of(ask, 100, 300)
    if ask.get("from"):
        offset = those.index(ask["from"]) if ask["from"] in those else 0
    elif isinstance(ask.get("year"), int):
        offset = _first_of(a, those, ask["year"])
    begin = max(0, offset - 1)      # the one before this part decides whether it begins with a card
    part = rows(k, those[begin:offset + limit])
    every, moments = {e["id"]: e for e in all_events(k)}, chronicle.told(a, filters_of(ask) if ask.get("items") is None else {}, [], all_milestones(k))[1]
    order, numbers = {id_: n for n, id_ in enumerate(every)}, json.dumps([r["item"] for r in part])
    links: dict[int, list] = {}
    for item, kind, about, role, name in a.db.execute("""SELECT l.item, l.kind, l.subject, l.role, e.name FROM links l JOIN entities e ON e.id=l.subject
            WHERE l.rank>=2 AND l.kind IN ('person','place','event') AND l.item IN (SELECT value FROM json_each(?)) ORDER BY l.rank DESC, e.name""", (numbers,)):
        links.setdefault(item, []).append((kind, about, role, name))
    span = {i: (d0, d1) for i, d0, d1 in a.db.execute("SELECT item, d0, d1 FROM items WHERE item IN (SELECT value FROM json_each(?))", (numbers,))}
    stories: dict[str, list] = {}
    for s in told(k, [r["sha"] for r in part if r["stories"]]):
        stories.setdefault(s["sha"], []).append({"text": s["text"], "by": s["by"]})
    found, before = [], (None, None)
    for n, row in enumerate(part, begin):
        mine, (home, title) = links.get(row["item"], []), _chapter(*span[row["item"]], row["date"])
        event = min((s for kind, s, _, _ in mine if kind == "event" and s in every), key=order.get, default=None)
        if n >= offset:
            if home != before[0]:
                text = _of_year(moments, home) if len(home) == 4 and home.isdigit() else ""
                if text or not (event and event != before[1] and every[event]["date"] and title in every[event]["when"]):       # "July 1978, Summer at the lake" says the year already: no two cards for that
                    found.append({"card": "year", "title": title, "text": text, "home": home})
            if event and event != before[1]:
                e = every[event]
                found.append({"card": "event", "id": event, "title": e["name"], "when": e["when"] if e["date"] else "", "text": e["note"], "home": home})
            found.append({"row": row, "broken": row["type"] != "sound" and row_broken(k, row["sha"]), "people": list(dict.fromkeys(name for kind, _, role, name in mine if kind == "person" and role == "in" and name)),
                          "place": next((name for kind, _, _, name in mine if kind == "place"), None) or (((every[event]["place"] or {}).get("name")) if event else None), "stories": stories.get(row["sha"], []), "home": home})
        before = (home, event)
    return {"total": len(those), "offset": offset, "slides": found}


def _first_of(a, those: list[str], year: int) -> int:
    """Where the first item of a year, or else the next one after it, stands in this list."""
    first = a.db.execute("SELECT i.sha FROM items i WHERE i.sha IN (SELECT value FROM json_each(?)) AND i.d0 IS NOT NULL AND i.d1>=? ORDER BY (i.d0<?), " + chronicle.SORT + " LIMIT 1",
                         (json.dumps(those), year * 10000 + 101, year * 10000 + 101)).fetchone()
    return those.index(first[0]) if first else max(0, len(those) - 1)
