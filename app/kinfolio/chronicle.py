"""The archive as a chronicle: decades, years, months, days, with every item in exactly one place. Where a date lives is decided in homes.py.

    page(a, "1978", {"people": [ida]})    one page: its parts, what fits no smaller part, events, births, weddings and deaths
    ruler(a, filters)                     how many items each year has: sure, about, and by a guess
    events(a)                             every event with its time: its own, or else that of its items

Filters narrow a page as a whole: the chronicle of one person has their births and weddings, not everybody's.
"""
import json
import re

from kinfolio import homes
from kinfolio.core import edtf, family, search

GUESS = "i.date_status='suggested'"
ABOUT = "(i.date LIKE '%~%' OR i.date LIKE '%?%' OR i.date LIKE '%!%%' ESCAPE '!')"
SHOWS = "(i.pair_is IS NULL OR i.pair_is NOT IN ('still','front'))"     # not the back of a scan, nor the few seconds that belong to a phone's photo
SAYS_MOST = "i.stories>0 DESC, i.title IS NOT NULL DESC, i.faces>0 DESC, i.sort, i.nth, i.item"     # which pictures stand for many: with a story or a title first
SORT = search.SORTS["date"]
INSIDE = "SELECT item FROM links WHERE subject=? AND rank>=2"


# ---- a stretch of days, as a date and in words --------------------------------------------------------------------------------

def as_date(first: int, last: int) -> str:
    """A span of days as a date that claims no more than it has to: 19590601 to 19590630 is "1959-06", not two exact days."""
    if first == last:
        return homes.address("day", first)
    whole = ("decade", 100000) if first % 100000 == 101 and last % 100000 == 91231 else ("year", 10000) if first % 10000 == 101 and last % 10000 == 1231 else \
        ("month", 100) if first % 100 == 1 and last == edtf.span(homes.address("month", last // 100))[1] else ("day", 1)
    begin, end = (homes.address(whole[0], d // whole[1]) for d in (first, last))
    return begin if begin == end else f"{first // 10000:04}/{last // 10000:04}" if whole[0] == "decade" else f"{begin}/{end}"


def label(date: str) -> str:
    """What a shelf is called: "summer 1978" also for "about summer 1978"."""
    return edtf.words(re.sub(r"[~?%]", "", date))


def title(at: str) -> str:
    """ "1960s", "1978", "July 1978", "14 July 1978"."""
    return edtf.words(at)[4 if at.endswith("X") else 0:] if at else "The whole chronicle"


# ---- events, births, weddings and deaths -----------------------------------------------------------------------------------------

def events(a) -> list[dict]:
    """Every event with its time, by time, those without one last. `date`: its own, or else from its items, and then own_date is false."""
    found, spots = [], {i: {"id": r, "name": n} for i, r, n in a.db.execute("SELECT e.id, r.id, r.name FROM entities e JOIN entities r ON r.id=e.root WHERE r.type='place'")}
    items = {s: (lo, hi) for s, lo, hi in a.db.execute("""SELECT l.subject, min(CASE WHEN i.d0>0 AND i.d1<99990000 THEN i.d0 END), max(CASE WHEN i.d0>0 AND i.d1<99990000 THEN i.d1 END)
        FROM links l JOIN items i ON i.item=l.item WHERE l.kind='event' AND l.rank>=2 GROUP BY l.subject""")}
    for e in search.entities(a, "event", limit=100_000):
        first, last = items.get(e["id"], (None, None))
        date, own = e["date"], edtf.valid(e["date"])
        if own:
            first, last, _ = edtf.span(date)
        elif first:
            date = as_date(first, last)
        found.append({"id": e["id"], "name": e["name"], "date": date, "when": edtf.words(date), "own_date": own, "home": homes.of(first, last), "first": first, "last": last,
                      "count": e["count"], "place": spots.get(e.get("place")), "note": e.get("note") or ""})
    return sorted(found, key=lambda e: (e["first"] is None, e["first"] or e["last"] or 0, e["last"] or 0, e["name"]))


def milestones(tree: family.Tree) -> list[dict]:
    """Births, weddings and deaths from the family tree, by date."""
    found = []

    def add(kind, date, *people):
        if edtf.valid(date):
            first, last, _ = edtf.span(date)
            found.append({"kind": kind, "people": [{"id": p, "name": tree.people[p]["name"] or "Somebody"} for p in people], "date": date, "when": edtf.words(date),
                          "home": homes.of(first, last), "first": first, "last": last})
    for id_, person in tree.people.items():
        add("born", person.get("born"), id_)
        add("died", person.get("died"), id_)
        for other, how in tree.partners.get(id_, {}).items():
            if id_ < other and other in tree.people and how.get("kind") in ("married", "divorced"):
                add("married", how.get("from"), id_, other)
    return sorted(found, key=lambda m: (m["first"] or m["last"], m["people"][0]["name"]))


def _asked(filters: dict | None, name: str) -> list[str]:
    value = (filters or {}).get(name)
    return [value] if isinstance(value, str) and value else list(value or ())


def narrows(filters: dict | None) -> bool:
    """Whether these filters leave something out."""
    return any(v not in (None, "", [], (), {}) for n, v in (filters or {}).items() if n not in ("pairs", "home", "any_person", "sure"))


def told(a, filters: dict | None, every: list[dict], family_: list[dict]) -> tuple[list[dict], list[dict]]:
    """The events and milestones that belong to a narrowed chronicle: events with one of its items, and what happened to its people."""
    if not narrows(filters):
        return every, family_
    conditions, values = homes.where(a, {**filters, "home": ""})
    there = {s for s, in a.db.execute(f"SELECT DISTINCT subject FROM links WHERE kind='event' AND rank>=2 AND item IN (SELECT i.item FROM items i WHERE {conditions})", values)}
    places, others = set(_asked(filters, "places")), narrows({n: v for n, v in filters.items() if n != "places"})
    people = set(_asked(filters, "people")) if not narrows({n: v for n, v in filters.items() if n != "people"}) else set()
    return ([e for e in every if e["id"] in there or not others and e["place"] and e["place"]["id"] in places],
            [m for m in family_ if people & {p["id"] for p in m["people"]}])


def within(home: str, at: str) -> bool:
    """Whether what lives at `home` is part of the page `at`: the day 1978-07-14 is part of 1978-07, 1978 and 197X."""
    return not at or home == at or home.startswith(at + "-") or at.endswith("X") and home[:3] == at[:3]


# ---- pictures that stand for many ----------------------------------------------------------------------------------------------------

def cover(a, conditions: str, values: list, many: int = 3) -> list[str]:
    """A few pictures that say most, in the order they were taken."""
    return [s for s, in a.db.execute(f"""SELECT sha FROM (SELECT i.* FROM items i WHERE {conditions} AND i.type IN ('photo','video') AND {SHOWS} ORDER BY {SAYS_MOST} LIMIT ?) i ORDER BY {SORT}""", (*values, many))]


def covers(a, ids: list[str], many: int = 3) -> dict[str, list[str]]:
    """The same for each of these events, all at once."""
    found: dict[str, list[str]] = {}
    for one, sha in a.db.execute(f"""SELECT subject, sha FROM (SELECT l.subject, i.sha, i.sort, i.nth, i.item, row_number() OVER (PARTITION BY l.subject ORDER BY {SAYS_MOST}) n
            FROM (SELECT DISTINCT item, subject FROM links WHERE kind='event' AND rank>=2 AND subject IN (SELECT value FROM json_each(?))) l JOIN items i ON i.item=l.item
            WHERE i.type IN ('photo','video') AND {SHOWS}) i WHERE n<=? ORDER BY subject, {SORT}""", (json.dumps(ids), many)):
        found.setdefault(one, []).append(sha)
    return found


# ---- the pages -------------------------------------------------------------------------------------------------------------------------

COUNTS = f"count(*), coalesce(sum({ABOUT} AND NOT {GUESS}),0), coalesce(sum({GUESS}),0)"


def _counted(n: int, about: int, guess: int) -> dict:
    return {"count": n, "sure": n - about - guess, "about": about, "guess": guess}


def page(a, at: str = "", filters: dict | None = None, every: list[dict] | None = None, family_: list[dict] | None = None) -> dict:
    """One page of the chronicle, from the whole down to a day. every: events(a), and family_: milestones(tree), when somebody has them already. `cover` has IDs of items."""
    level, key = homes.place(at)
    filters = {n: v for n, v in (filters or {}).items() if n != "home"}
    db, inside = a.db, lambda home: homes.where(a, {**filters, "home": home})      # noqa: E731
    count = lambda home: db.execute("SELECT count(*) FROM items i WHERE " + inside(home)[0], inside(home)[1]).fetchone()[0]      # noqa: E731
    all_events, all_milestones = told(a, filters, events(a) if every is None else every, milestones(family.Tree(a)) if family_ is None else family_)
    those, moments = [e for e in all_events if within(e["home"], at)], [m for m in all_milestones if within(m["home"], at)]
    found = {"at": at, "level": level, "title": title(at), "total": count(at), "undated": 0, "maybe": 0, "up": None, "before": None, "after": None, "parts": [], "shelves": [],
             "events": those, "milestones": moments}
    if level != "day":
        finer = homes.LEVELS[homes.LEVELS.index(level) + 1]
        conditions, values = inside(at)
        parts = {homes.address(finer, k): _counted(*n) for k, *n in db.execute(f"SELECT {homes.KEY[finer]} k, {COUNTS} FROM items i WHERE {conditions} AND {homes.KEY[finer]} IS NOT NULL GROUP BY k", values)}
        for one in (*those, *moments):      # a wedding without a photo is part of the chronicle too
            if name := _part(one["home"], finer):
                parts.setdefault(name, _counted(0, 0, 0))
        for name in sorted(parts):
            found["parts"].append({"at": name, "title": title(name), **parts[name], "cover": cover(a, *inside(name)) if parts[name]["count"] else [],
                                   "events": [e["id"] for e in those if within(e["home"], name)], "milestones": sum(within(m["home"], name) for m in moments)})
        conditions, values = inside(f"={at}" if at else "wide")
        for d0, d1, date, *n in db.execute(f"SELECT i.d0, i.d1, min(i.date), {COUNTS} FROM items i WHERE {conditions} GROUP BY i.d0, i.d1 ORDER BY i.d0, i.d1", values).fetchall():
            home = f"span:{d0}-{d1:08}"
            found["shelves"].append({"home": home, "title": label(date), **_counted(*n), "cover": cover(a, *inside(home))})
    if level == "all":
        found["undated"] = count("undated")
        return found
    found["maybe"], found["up"] = count(f"?{at}"), {"decade": "", "year": f"{at[:3]}X", "month": at[:4], "day": at[:7]}[level]
    conditions, values = inside("")
    beside = {name for one in (*all_events, *all_milestones) if (name := _part(one["home"], level))}
    for name, least, sign in (("before", max, "<"), ("after", min, ">")):
        near = db.execute(f"SELECT {least.__name__}({homes.KEY[level]}) FROM items i WHERE {conditions} AND {homes.KEY[level]}{sign}?", (*values, key)).fetchone()[0]
        others = {o for o in beside if (o < at if sign == "<" else o > at)} | ({homes.address(level, near)} if near is not None else set())
        found[name] = least(others) if others else None
    return found


def _part(home: str, level: str) -> str | None:
    """The part of this level that something at `home` belongs to: 1978-07-14 to the year 1978. None when its time isn't known so well."""
    if home in ("wide", "undated"):
        return None
    if level == "decade":
        return home[:3] + "X"
    size = {"year": 4, "month": 7, "day": 10}[level]
    return home[:size] if len(home) >= size and not home.endswith("X") else None


def ruler(a, filters: dict | None = None) -> dict:
    """The counts for the ruler of years: {total, undated, wide, decades: [[1960, 5]], years: [[1978, sure, about, guess]], first, last, born}. decades: known no better than that."""
    conditions, values = homes.where(a, filters)
    years, decades, wide, undated = [], [], 0, 0
    for decade, year, dated, n, about, guess in a.db.execute(f"SELECT {homes.DECADE} t, {homes.YEAR} y, i.d0 IS NOT NULL, {COUNTS} FROM items i WHERE {conditions} GROUP BY 1, 2, 3 ORDER BY 1, 2", values):
        if year is not None:
            years.append([year, n - about - guess, about, guess])
        elif decade is not None:
            decades.append([decade * 10, n])
        elif dated:
            wide += n
        else:
            undated += n
    every = [y[0] for y in years] + [y for d, _ in decades for y in (d, d + 9)]
    return {"total": sum(sum(y[1:]) for y in years) + sum(n for _, n in decades) + wide + undated, "undated": undated, "wide": wide, "decades": decades, "years": years,
            "first": min(every, default=None), "last": max(every, default=None),
            "born": a.db.execute("SELECT min(d0)/10000 FROM entities WHERE type='person' AND id=root AND d0>0").fetchone()[0]}
