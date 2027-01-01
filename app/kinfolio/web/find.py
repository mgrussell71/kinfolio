"""Finding: items with filters, the counts beside them, where one of them is in the list, and names of anything.

The number beside a choice is what pressing it gives. So a list of which one is enough (places, events, albums, types, years) is counted without its own filter: its other
choices stay in sight. People who are looked for *together* narrow each other, so the others are counted among what is found: "Marcus 12" beside Ida is the two of them.
"""
import json
from concurrent.futures import ThreadPoolExecutor

from kinfolio import homes
from kinfolio.core import facts, search
from kinfolio.core.index import NOWHERE, RANK, fold
from kinfolio.web import CoreError, call

WHICH = ("year", "type", "person", "place", "event", "group")
OWN = {"year": ("years", "from", "to", "dated"), "type": ("types",), "person": ("people", "role", "any_person"), "place": ("places",), "event": ("events",), "group": ("groups",)}
GAPS = {"year": "date", "person": "people", "place": "place", "event": "event", "group": "group", "title": "title", "story": "story", "text": "text", "exact date": "exact date"}     # what `missing` calls them
RULES = 40          # albums that fill themselves are counted one by one: so many at most
_pool = ThreadPoolExecutor(4, "kinfolio counts")
_kept: dict = {}    # the last counts, until something changes
_lists: dict = {}   # and the last lists that somebody walks through


@call("find/names")
def names(k, ask):
    """People, places, events and albums by any of their names, for the pickers and "Go to someone". The ones with the most items first.
    near: when there are none, names that are almost the same, each with "near"."""
    from kinfolio.web.people import card
    words, limit, found = str(ask.get("words") or ""), min(int(ask.get("limit") or 8), 50), []
    for kind in ask.get("kinds") or ("person", "place", "event", "group"):
        those = sorted(search.entities(k.a, kind, words, limit=5000), key=lambda e: -e["count"])[:limit]
        show = lambda e: {"kind": kind, **(card(k, e["id"]) if kind == "person" else {n: e[n] for n in ("id", "name", "count", "when")})}  # noqa: B023,E731
        found += map(show, those)
        if ask.get("near") and not those:       # nobody by that name: before somebody is added twice
            found += [{**show(e), "near": True} for e in search.near(k.a, kind, words)]
    return {"names": found}


@call("find/items")
def items(k, ask):
    return homes.find(k.a, ask.get("filters") or {}, sort=ask.get("sort") or "date", limit=min(int(ask.get("limit") or 60), 500), offset=max(0, int(ask.get("offset") or 0)),
                      count=ask.get("count") is not False, snippets=bool((ask.get("filters") or {}).get("words")))


# ---- the counts -------------------------------------------------------------------------------------------------------------

def _list(value) -> list:
    return [] if value in (None, "") else list(value) if isinstance(value, (list, tuple)) else [value]


def _less(filters: dict, *names: str, gap: str = "") -> dict:
    """The filters without these, and without "nothing of that kind"."""
    left = {n: v for n, v in filters.items() if n not in names}
    if gap in _list(left.get("missing")):
        left["missing"] = [m for m in _list(left["missing"]) if m != gap]
    return left


def _total(a, filters: dict, more: str = "") -> int:
    conditions, values = homes.where(a, filters)
    return a.db.execute(f"SELECT count(*) FROM items i WHERE {conditions}" + (f" AND {more}" if more else ""), values).fetchone()[0]


def _years(a, filters: dict) -> dict:
    """A year counts what could be from it, as the filter does: summer 1978 once, "the 1960s" in each year of them. Only years that something is nearer to than a century are shown."""
    conditions, values = homes.where(a, _less(filters, *OWN["year"], gap="date"))
    if filters.get("sure") == "confirmed":
        conditions += " AND (i.d0 IS NULL OR i.date_status IN ('confirmed','stated'))"
    spans = a.db.execute(f"SELECT i.d0/10000 y, i.d1/10000 z, count(*) FROM items i WHERE {conditions} GROUP BY y, z", values).fetchall()
    dated = [s for s in spans if s[0] is not None]
    near = [s for s in dated if s[0] and s[1] < 9999 and s[1] - s[0] < 10] or [(y or z, y or z, n) for y, z, n in dated]
    found = {}
    for name, step in (("year", 1), ("decade", 10)):
        shown, counts = {b for y, z, _ in near for b in range(y // step, z // step + 1)}, {}
        if not shown:
            found[name] = []
            continue
        low, high = min(shown), max(shown)
        for y, z, n in dated:
            for b in range(max(low, y // step), min(high, z // step) + 1):
                counts[b] = counts.get(b, 0) + n
        found[name] = [{"value": b * step, "count": counts[b]} for b in sorted(shown)]
    if none := sum(n for y, _, n in spans if y is None):
        found["year"].append({"value": None, "count": none})
    return found


def _linked(a, filters: dict, kind: str, words: str, limit: int) -> list[dict]:
    """People, places, events or albums of these items, with how many. words: only those with such a name."""
    together = kind == "person" and not filters.get("any_person")
    chosen = _list(filters.get({"person": "people"}.get(kind, kind + "s")))
    base = _less(filters, *(("people", "role", "any_person") if kind == "person" else OWN[kind]), gap=GAPS.get(kind, ""))
    if together:
        base = {**base, **{n: filters[n] for n in ("people", "role") if n in filters}}
    least = {"confirmed": RANK[facts.STATED], "suggested": 1}.get(filters.get("sure"), 2)
    role = filters.get("role") if kind == "person" else None
    conditions, values = homes.where(a, base)
    inside, values = ("", []) if conditions == "(1) AND 1" else (f"l.item IN (SELECT i.item FROM items i WHERE {conditions}) AND ", values)
    more, extra = " AND l.role=?" if role else "", [role] if role else []
    for part in fold(words).split():
        more += " AND l.subject IN (SELECT root FROM entities WHERE search LIKE ?)"
        extra.append(f"% {part}%")
    found = [{"id": i, "name": n, "count": c} for i, n, c in a.db.execute(
        f"SELECT l.subject, e.name, count(DISTINCT l.item) n FROM links l JOIN entities e ON e.id=l.subject WHERE {inside}l.kind=? AND l.rank>=?{more} GROUP BY l.subject ORDER BY n DESC, e.name LIMIT ?",
        (*values, kind, least, *extra, limit))]
    one = lambda id_: _total(a, base if together and id_ in roots else {**base, "people": [*_list(base.get("people")), id_], **({"role": role} if role else {})} if kind == "person" else {**base, kind + "s": [id_]})  # noqa: E731
    roots = [(a.db.execute("SELECT root FROM entities WHERE id=?", (c,)).fetchone() or (c,))[0] for c in chosen]
    if kind == "group":     # an album that fills itself has no links for that
        ruled = a.db.execute("SELECT id, name, search FROM entities WHERE type='group' AND root=id AND data LIKE '%\"rule\"%' ORDER BY name").fetchall()
        ruled = [(i, n) for i, n, s in ruled if all(f" {p}" in s for p in fold(words).split())][:RULES]
        found = [f for f in found if f["id"] not in dict(ruled)] + [{"id": i, "name": n, "count": c} for i, n in ruled if (c := one(i))]
        found.sort(key=lambda f: -f["count"])
    there = {f["id"] for f in found}
    if not words:           # what is chosen is always there, to be let go
        for id_ in dict.fromkeys(roots):
            if id_ not in there and (row := a.db.execute("SELECT name FROM entities WHERE id=?", (id_,)).fetchone()):
                found.append({"id": id_, "name": row[0], "count": one(id_)})
    return found


def _missing(a, filters: dict) -> dict:
    """How many have none: {"person": 40, "place": 12, ...}. As in the lists, a kind's own filter doesn't count: "no place" takes the place of a place."""
    asked: dict[str, tuple[dict, dict]] = {}
    for kind, gap in GAPS.items():
        base = _less(filters, *OWN.get(kind, ()), gap=gap)
        asked.setdefault(json.dumps(base, sort_keys=True), (base, {}))[1][kind] = search.MISSING[gap]
    found = {}
    for base, tests in asked.values():      # one walk for all that have the same filters
        conditions, values = homes.where(a, base)
        sums = ", ".join(f"coalesce(sum({test}), 0)" for test in tests.values())
        found.update(zip(tests, a.db.execute(f"SELECT {sums} FROM items i WHERE {conditions}", values).fetchone()))
    return {n: found[n] for n in GAPS}


@call("find/facets")
def facets(k, ask):
    """words: only names like these, for one long list."""
    filters, which, words = ask.get("filters") or {}, tuple(ask.get("which") or (*WHICH, "missing")), str(ask.get("words") or "")
    if wrong := set(which) - {*WHICH, "missing"}:
        raise CoreError(f"There are no counts for {', '.join(sorted(map(str, wrong)))}.")
    limit, now = min(int(ask.get("limit") or 50), 500), (id(k), k.version, str(k.a.index.path))
    if _kept.get("now") != now:
        _kept.clear()
        _kept["now"] = now
    base = json.dumps(filters, sort_keys=True)

    def keep(name, make):
        found = _kept.get((base, name))
        if found is None:
            found = make()
            if _kept.get("now") == now and len(_kept) < 300:      # another question may have come in between
                _kept[(base, name)] = found
        return found
    a = k.a

    def types():
        conditions, values = homes.where(a, _less(filters, "types"))
        return [{"value": t, "count": n} for t, n in a.db.execute(f"SELECT i.type, count(*) n FROM items i WHERE {conditions} GROUP BY i.type ORDER BY n DESC", values)]
    work = {"total": ("total", lambda: _total(a, filters))}
    for name in which:
        work[name] = {"year": ("year", lambda: _years(a, filters)), "type": ("type", types), "missing": ("missing", lambda: _missing(a, filters))}.get(name) \
            or ((name, words, limit), lambda name=name: _linked(a, filters, name, words, limit))
    homes.where(a, filters)     # wrong filters are refused here, once
    answer = dict(zip(work, _pool.map(lambda w: keep(*w), work.values())))      # at the same time: SQLite works outside Python's lock
    answer.update(answer.pop("year", {}))
    return answer


# ---- where in the list --------------------------------------------------------------------------------------------------------

def _order(sort: str) -> str:
    """The order of find/items."""
    if sort not in search.SORTS:
        raise CoreError(f"KinFolio can't sort by {sort}.")
    return (f"i.sort={NOWHERE * 10**6}, " if sort == "newest" else "") + search.SORTS[sort]


@call("find/position")
def position(k, ask):
    """Where one item is in a list, and its neighbours. null: it isn't in this list, or not any more."""
    a, filters, sort = k.a, ask.get("filters") or {}, ask.get("sort") or "date"
    order, now = _order(sort), (id(k), k.version, str(a.index.path))
    name = json.dumps([filters, sort], sort_keys=True)
    kept = _lists.get(name)
    if not kept or kept[0] != now:      # the whole list as numbers: walking through 20,000 photos asks for it at every step
        conditions, values = homes.where(a, filters)
        kept = (now, [n for n, in a.db.execute(f"SELECT i.item FROM items i WHERE {conditions} ORDER BY {order}", values)])
        if len(_lists) > 3:
            _lists.clear()
        _lists[name] = kept
    those, one = kept[1], a.db.execute("SELECT item FROM items WHERE sha=?", (str(ask.need("sha")),)).fetchone()
    if not one or one[0] not in those:
        return {"position": None, "total": len(those), "before": None, "after": None}
    at = those.index(one[0])
    sha = lambda n: a.db.execute("SELECT sha FROM items WHERE item=?", (those[n],)).fetchone()[0] if 0 <= n < len(those) else None  # noqa: E731
    return {"position": at, "total": len(those), "before": sha(at - 1), "after": sha(at + 1)}


@call("find/marks")
def marks(k, ask):
    """Where each year begins in the list, to jump to it. Only a list by date has years."""
    sort, filters = ask.get("sort") or "date", ask.get("filters") or {}
    _order(sort)
    if sort not in ("date", "newest"):
        return {"total": _total(k.a, filters), "marks": []}
    conditions, values = homes.where(k.a, filters)
    years = k.a.db.execute(f"SELECT CASE WHEN i.sort={NOWHERE * 10**6} THEN NULL ELSE i.sort/10000000000 END y, count(*) FROM items i WHERE {conditions} GROUP BY y ORDER BY y IS NULL, y{' DESC' if sort == 'newest' else ''}", values)
    found, at = [], 0
    for year, count in years:
        found.append({"year": year, "label": "No date" if year is None else str(year), "offset": at, "count": count})
        at += count
    return {"total": at, "marks": found}


@call("find/all")
def everything(k, ask):
    """The IDs of all that fit, by date: what is ticked stays ticked when a tag takes it out of the list."""
    return {"items": homes.shas(k.a, ask.get("filters") or {})}
