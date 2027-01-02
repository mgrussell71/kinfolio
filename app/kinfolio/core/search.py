"""Finding items: any filters together, quickly, also with 100,000 items.

    find(a, {"people": [ida], "years": [1960, 1969], "words": "lake"}, limit=60)  ->  {"total": 12, "items": [...]}
    facets(a, {...})   how many of those there are for each year, type, person, place, event and group
"""
import difflib
import json
import re

from kinfolio.core import edtf, facts
from kinfolio.core.index import NOWHERE, RANK, fold
from kinfolio.core.paths import CoreError

KNOWN = {"people", "any_person", "role", "together", "years", "from", "to", "places", "events", "groups", "types", "words", "import", "folder", "missing",
         "status", "items", "sure", "dated", "alike", "near", "pairs"}
SORTS = {"date": "i.sort, i.nth, i.item", "newest": "i.sort DESC, i.nth DESC, i.item DESC", "added": "i.added DESC, i.item DESC", "name": "i.name COLLATE NOCASE, i.item"}
MISSING = {"date": "(i.date IS NULL)", "exact date": "(i.date IS NULL OR i.d0<>i.d1)", "title": "i.title IS NULL", "story": "i.stories=0",
           "people": "NOT EXISTS (SELECT 1 FROM links m WHERE m.item=i.item AND m.kind='person' AND m.rank>=2)",
           "place": "NOT EXISTS (SELECT 1 FROM links m WHERE m.item=i.item AND m.kind='place' AND m.rank>=2)",
           "event": "NOT EXISTS (SELECT 1 FROM links m WHERE m.item=i.item AND m.kind='event' AND m.rank>=2)",
           "group": "NOT EXISTS (SELECT 1 FROM links m WHERE m.item=i.item AND m.kind='group' AND m.rank>=2)",
           "text": "(i.type='document' AND i.text=0)", "position": "i.lat IS NULL"}
FIELDS = "i.item, i.sha, i.type, i.name, i.folder, i.date, i.date_status, i.title, i.title_status, i.width, i.height, i.seconds, i.pages, i.turn, i.stories, i.faces, i.settle, i.review, i.added, i.pair, i.pair_is"


def _day(value, last: bool) -> int:
    """A day number from 1987, "1987", "1987-06" or any EDTF date."""
    try:
        return edtf.span(f"{value:04}" if type(value) is int else value)[1 if last else 0]
    except (ValueError, TypeError) as problem:
        raise CoreError(str(problem) if isinstance(problem, ValueError) else "KinFolio doesn't understand that date.") from None


def _match(words: str) -> list[tuple[str, str]]:
    """What a person types as [(FTS5 question, plain text)]. "Quoted words" stay together; the start of a word is enough."""
    found = []
    for phrase, word in re.findall(r'"([^"]+)"|(\S+)', words):
        parts = re.findall(r"\w+", phrase or word)
        if parts:
            found.append(('"' + " ".join(parts) + '"' + ("" if phrase else "*"), fold(" ".join(parts))))
    return found[:12]


def where(a, filters: dict | None, _inside: tuple = ()) -> tuple[str, list]:
    """The filters as SQL: (conditions, values). `i` is the items table."""
    f = {k: v for k, v in (filters or {}).items() if v not in (None, "", [], (), {}, False) or k in ("dated", "pairs") or k == "items" and v is not None}
    if wrong := set(f) - KNOWN:
        raise CoreError(f"KinFolio doesn't know the filter {', '.join(sorted(wrong))}.")
    parts, values = [], []
    least = {"confirmed": RANK[facts.STATED], "suggested": 1}.get(f.get("sure"), 2)  # usually: what shows while browsing

    def linked(ids, role=""):
        ids = [i for x in ids for i, in [a.db.execute("SELECT root FROM entities WHERE id=?", (x,)).fetchone() or (x,)]]  # joined with another since
        marks = ",".join("?" * len(ids))
        values.extend([*ids, least, *([role] if role else [])])
        return f"SELECT item FROM links WHERE subject IN ({marks}) AND rank>=?" + (" AND role=?" if role else "")
    people, role = _list(f.get("people")), f.get("role", "")
    if people and (f.get("any_person") or len(people) == 1):
        parts.append(f"i.item IN ({linked(people, role)})")
    else:
        parts += [f"i.item IN ({linked([p], role)})" for p in people]
    for kind in ("places", "events", "groups"):
        if f.get(kind):
            chosen = _list(f[kind])
            rules = [(g, r) for g in chosen if kind == "groups" and g not in _inside and (r := group_rule(a, g))]
            part = f"i.item IN ({linked(chosen)})"
            for group, rule in rules:  # a saved search is a group that fills itself. One that names itself, also in a roundabout way, adds nothing more
                try:
                    more, theirs = where(a, rule, (*_inside, group))
                except CoreError:  # a rule of a newer KinFolio, or a damaged one, must not spoil the page
                    continue
                part += f" OR (i.item IN (SELECT i.item FROM items i WHERE {more}))"
                values.extend(theirs)
            parts.append(f"({part})")
    if f.get("years"):
        first, last = (_list(f["years"]) * 2)[0], _list(f["years"])[-1]
        if first not in (None, "") and last not in (None, "") and _day(first, False) > _day(last, True):
            first, last = last, first
        f.setdefault("from", first)
        f.setdefault("to", last)
    if f.get("from"):
        parts.append("i.d1>=?")
        values.append(_day(f["from"], False))
    if f.get("to"):
        parts.append("i.d0<=?")
        values.append(_day(f["to"], True))
    if f.get("from") or f.get("to"):
        parts.append("i.d0 IS NOT NULL")
        if f.get("sure") == "confirmed":
            parts.append("i.date_status IN ('confirmed','stated')")
    if "dated" in f and f["dated"] is not None:
        parts.append("i.d0 IS NOT NULL" if f["dated"] else "i.d0 IS NULL")
    if f.get("types"):
        types = _list(f["types"])
        parts.append(f"i.type IN ({','.join('?' * len(types))})")
        values.extend(types)
    for match, plain in _match(str(f.get("words", ""))):
        year = int(plain) if re.fullmatch(r"1[5-9]\d\d|20\d\d", plain) else None  # "elena 2006": also what was taken in that year (not "the 1960s")
        parts.append("(i.item IN (SELECT rowid FROM words WHERE words MATCH ?) OR i.item IN (SELECT item FROM links WHERE rank>=? AND subject IN "
                     "(SELECT root FROM entities WHERE type<>'' AND type IN ('person','place','event','group') AND search LIKE ?))"
                     + (" OR i.item IN (SELECT item FROM items WHERE d0<=? AND d1>=? AND d1-d0<30000))" if year else ")"))
        values.extend([match, least, f"% {plain}%", *((year * 10000 + 1231, year * 10000 + 101) if year else ())])
    if f.get("import"):
        parts.append("i.import=?")
        values.append(f["import"])
    if f.get("folder"):
        parts.append("(i.folder=? OR i.folder LIKE ? ESCAPE '!')")
        values.extend([f["folder"], re.sub(r"([%_!])", r"!\1", f["folder"]) + "/%"])
    for one in _list(f.get("missing")):
        if one not in MISSING:
            raise CoreError(f"KinFolio can't look for items without {one}.")
        parts.append(MISSING[one])
    if f.get("status") == "to be settled":
        parts.append("i.settle>0")
    elif f.get("status") == "to review":
        parts.append("i.review>0")
    if f.get("alike"):
        parts.append("(i.sha=? OR i.item IN (SELECT CASE WHEN p.a=x.item THEN p.b ELSE p.a END FROM items x JOIN alike p ON x.item IN (p.a,p.b) WHERE x.sha=?))")
        values.extend([f["alike"]] * 2)
    if f.get("near"):
        from kinfolio.core import places
        spot = f["near"]
        parts.append("i.item IN (SELECT item FROM items WHERE sha IN (SELECT value FROM json_each(?)))")
        values.append(json.dumps(places.items_near(a, spot["lat"], spot["lon"], spot.get("radius", 500))))
    if "items" in f:
        parts.append("i.sha IN (SELECT value FROM json_each(?))")
        values.append(json.dumps(list(f["items"])))
    if f.get("pairs") is False:  # leave out the backs of photos and the few seconds that belong to a phone's photo
        parts.append("(i.pair_is IS NULL OR i.pair_is NOT IN ('still','front'))")
    return " AND ".join(parts) or "1", values


def _list(value) -> list:
    return [] if value in (None, "") else list(value) if isinstance(value, (list, tuple, set)) else [value]


def find(a, filters: dict | None = None, *, sort: str = "date", limit: int = 100, offset: int = 0, count: bool = True, snippets: bool = False) -> dict:
    """One page of items and the total. sort: date (undated last), newest, added, name."""
    conditions, values = where(a, filters)
    order = SORTS.get(sort)
    if not order:
        raise CoreError(f"KinFolio can't sort by {sort}.")
    if sort == "newest":
        order = f"i.sort={NOWHERE * 10**6}, " + order
    cursor = a.db.execute(f"SELECT {FIELDS} FROM items i WHERE {conditions} ORDER BY {order} LIMIT ? OFFSET ?", (*values, limit, offset))
    names = [c[0] for c in cursor.description]
    items = [dict(zip(names, row)) for row in cursor]
    for item in items:
        item["year"] = edtf.year(item["date"])
        item["when"] = edtf.words(item["date"])
    match = _match(str((filters or {}).get("words", "")))
    if snippets and match and items:
        numbers = {i["item"]: i for i in items}
        question = " OR ".join(m for m, _ in match)
        places = (("story", 2), ("text", 3), ("title", 1), ("name", 0))      # what somebody told says more than the name of a file
        cuts = ", ".join(f"snippet(words, {n}, '\x02', '\x03', ' … ', 16)" for _, n in places)
        for number, *texts in a.db.execute(f"SELECT rowid, {cuts} FROM words WHERE words MATCH ? AND rowid IN ({','.join(map(str, numbers))})", (question,)):
            numbers[number]["snippet_in"], numbers[number]["snippet"] = next(((place, t) for (place, _), t in zip(places, texts) if t and "\x02" in t), ("name", texts[3]))
    answer = {"items": items}
    if count:
        answer["total"] = a.db.execute(f"SELECT count(*) FROM items i WHERE {conditions}", values).fetchone()[0]
    return answer


def shas(a, filters: dict | None = None, limit: int = 200_000) -> list[str]:
    """Every item's ID that fits, by date: for a bulk change."""
    conditions, values = where(a, filters)
    return [s for s, in a.db.execute(f"SELECT i.sha FROM items i WHERE {conditions} ORDER BY i.sort, i.nth, i.item LIMIT ?", (*values, limit))]


def facets(a, filters: dict | None = None, which=("year", "type", "person", "place", "event", "group"), limit: int = 50) -> dict:
    """{"total": n, "year": [{"value": 1987, "count": 12}], "person": [{"id", "name", "count"}], ...}. An uncertain date counts in its first year."""
    conditions, values = where(a, filters)
    chosen, answer = f"SELECT i.item FROM items i WHERE {conditions}", {}
    least = {"confirmed": RANK[facts.STATED], "suggested": 1}.get((filters or {}).get("sure"), 2)
    answer["total"] = a.db.execute(f"SELECT count(*) FROM items i WHERE {conditions}", values).fetchone()[0]
    if "year" in which:
        rows = a.db.execute(f"SELECT CASE WHEN i.d0 IS NULL THEN NULL WHEN i.d0=0 THEN i.d1/10000 ELSE i.d0/10000 END y, count(*) FROM items i WHERE {conditions} GROUP BY y ORDER BY y IS NULL, y", values)
        answer["year"] = [{"value": y, "count": n} for y, n in rows]
    if "type" in which:
        answer["type"] = [{"value": t, "count": n} for t, n in a.db.execute(f"SELECT i.type, count(*) n FROM items i WHERE {conditions} GROUP BY i.type ORDER BY n DESC", values)]
    for kind in which:
        if kind in ("person", "place", "event", "group"):
            whole = "" if conditions == "1" else f"l.item IN ({chosen}) AND "
            rows = a.db.execute(f"SELECT l.subject, e.name, count(DISTINCT l.item) n FROM links l JOIN entities e ON e.id=l.subject WHERE {whole}l.kind=? AND l.rank>=? "
                                "GROUP BY l.subject ORDER BY n DESC, e.name LIMIT ?", (*(values if whole else ()), kind, least, limit))
            answer[kind] = [{"id": i, "name": n, "count": c} for i, n, c in rows]
    return answer


def _called(kind: str, words: str) -> tuple[str, list]:
    conditions, values = "e.type=? AND e.root=e.id", [kind]
    for part in fold(words).split():
        conditions += " AND e.id IN (SELECT root FROM entities WHERE search LIKE ?)"
        values.append(f"% {part}%")
    return conditions, values


def near(a, kind: str, words: str, limit: int = 3) -> list[dict]:
    """Names that are almost what was typed, for "Did you mean?": [{id, name, ...}] as in entities(), the likest first. "Elena March" and "Helena Marsh" find Elena Marsh.
    Of two words or more the given name is enough, for a maiden or married name; and so is the family name with a given name that begins the same (Ellie, Elena)."""
    parts = [p for p in re.findall(r"\w+", fold(words)) if len(p) > 1]
    if not parts or max(map(len, parts)) < 3:
        return []
    people: dict[str, tuple[str, set]] = {}
    for id_, name, called in a.db.execute("SELECT r.id, r.name, e.search FROM entities e JOIN entities r ON r.id=e.root WHERE r.type=? AND r.root=r.id", (kind,)):
        people.setdefault(id_, (name, set()))[1].update(re.findall(r"\w+", called or ""))
    like: list[dict[str, float]] = []
    for part in parts:          # every word that is in a name is compared once, also when it is the name of many
        match, close = difflib.SequenceMatcher(b=part, autojunk=False), {}
        for word in set().union(*(w for _, w in people.values())):
            match.set_seq1(word)
            if match.real_quick_ratio() >= .74 and match.quick_ratio() >= .74 and (r := match.ratio()) >= .74:
                close[word] = r
        like.append(close)
    found = []
    for id_, (name, has) in people.items():
        best, first = [max((r for w, r in close.items() if w in has), default=0) for close in like], (re.findall(r"\w+", fold(name)) or [""])[0]
        whole = all(best)
        some = len(parts) > 1 and kind == "person" and (like[0].get(first, 0) >= .85 or best[-1] >= .9 and parts[0][:2] == first[:2])
        if whole or some or len(parts) > 2 and sum(map(bool, best)) > 1:
            found.append((not whole, -sum(best) / len(best), name, id_))
    return [one for *_, id_ in sorted(found)[:limit] if (one := entity(a, id_))]


def entity_count(a, kind: str, words: str = "") -> int:
    conditions, values = _called(kind, words)
    return a.db.execute(f"SELECT count(*) FROM entities e WHERE {conditions}", values).fetchone()[0]


def entities(a, kind: str, words: str = "", limit: int = 1000, offset: int = 0, best: bool = False) -> list[dict]:
    """People, places, events or groups by name (any of their names), each with how many items it has: [{id, name, count, ...}].
    best: names that begin with these words come first ("mar": Marcus before every Marsh), for choosing one while typing."""
    conditions, values = _called(kind, words)
    first = ""
    if best and (start := " ".join(fold(words).split())):
        first = "e.search LIKE ? DESC, "
        values.append(f" {start}%")
    return _entities(a, f"{conditions} ORDER BY {first}e.name COLLATE NOCASE LIMIT ? OFFSET ?", (*values, limit, offset))


def entity(a, about: str) -> dict | None:
    """One of them by its ID, also when it was removed."""
    return next(iter(_entities(a, "e.id=?", (about,))), None)


def _entities(a, conditions: str, values) -> list[dict]:
    rows = a.db.execute(f"""SELECT e.id, e.name, e.date, e.data, e.settle, e.lat, e.lon, e.radius,
        (SELECT count(DISTINCT l.item) FROM links l WHERE l.subject=e.id AND l.rank>=2) FROM entities e WHERE {conditions}""", values)
    found = []
    for id_, name, date, data, settle, lat, lon, radius, count in rows:
        d = json.loads(data)
        found.append({"id": id_, "name": name, "date": date, "when": edtf.words(date, ""), "count": count, "settle": settle,
                      "also": [k[5:] for k in d if k.startswith("also:")], "lat": lat, "lon": lon, "radius": radius,
                      **{k: d[k]["value"] for k in ("born", "died", "sex", "family_name", "born_place", "died_place", "note", "place", "rule", "address") if k in d}})
    return found


def links(a, sha: str) -> list[dict]:
    """Who and what an item is linked to: [{kind, id, name, role, status, sure}]."""
    rows = a.db.execute("""SELECT l.kind, l.subject, e.name, l.role, l.status, l.sure FROM items i JOIN links l ON l.item=i.item JOIN entities e ON e.id=l.subject
                           WHERE i.sha=? ORDER BY l.kind, l.rank DESC, e.name""", (sha,))
    return [{"kind": k, "id": s, "name": n, "role": r, "status": st, "sure": q} for k, s, n, r, st, q in rows]


def group_rule(a, group: str) -> dict | None:
    row = a.db.execute("SELECT data FROM entities WHERE id=?", (group,)).fetchone()
    rule = json.loads(row[0]).get("rule", {}).get("value") if row else None
    return rule if isinstance(rule, dict) else None


def counts(a) -> dict:
    """The numbers for a home page. Descriptions by a tool aren't in `review`: every photo may have one, and they are of use as they are."""
    db = a.db
    one = lambda q: db.execute(q).fetchone()[0]  # noqa: E731
    return {"items": one("SELECT count(*) FROM items"), "types": dict(db.execute("SELECT type, count(*) FROM items GROUP BY type")), "bytes": one("SELECT coalesce(sum(size),0) FROM items"),
            **{k: one(f"SELECT count(*) FROM entities WHERE type='{t}' AND root=id") for k, t in (("people", "person"), ("places", "place"), ("events", "event"), ("groups", "group"))},
            "undated": one("SELECT count(*) FROM items WHERE d0 IS NULL"), "settle": one("SELECT count(*) FROM review WHERE status='to be settled'"),
            "review": one("SELECT count(*) FROM review WHERE status='suggested' AND kind<>'describe'"), "first": one("SELECT min(d0)/10000 FROM items WHERE d0>0"), "last": one("SELECT max(d1)/10000 FROM items WHERE d1<99990000")}


# ---- the review page ----------------------------------------------------------------------------------------------------------------------

def review_counts(a) -> dict:
    """{"suggested": {"who": 12, "date": 3}, "to be settled": {...}}"""
    found = {facts.SUGGESTED: {}, facts.SETTLE: {}}
    for status, kind, n in a.db.execute("SELECT status, kind, count(*) FROM review GROUP BY status, kind"):
        found.setdefault(status, {})[kind] = n
    return found


def _waiting(a, status: str, kind: str, value, sure) -> tuple[str, list]:
    conditions, values = "r.status=?", [status]
    if kind:
        conditions += " AND r.kind=?"
        values.append(kind)
    if value is not None and kind in ("person", "place", "event", "group"):  # what is suggested stands in the key; the value only says yes. "p-..." means every role, "p-.../in" one
        subject, dash, role = str(value).partition("/")
        conditions += " AND r.key IN (SELECT value FROM json_each(?))"
        values.append(json.dumps([i + r for i in _same(a, subject) for r in ([dash + role] if dash or kind != "person" else ["/in", "/wrote", "/about"])]))
    elif value is not None:
        conditions += " AND r.value IN (SELECT value FROM json_each(?))"
        values.append(json.dumps([facts.plain(v) for v in (_same(a, value) if kind == "who" else [value])]))
    if sure:
        conditions += " AND r.sure>=?"
        values.append(sure)
    return conditions, values


def _same(a, about: str) -> list[str]:
    """The IDs of everyone who was joined with this one, and its own."""
    return sorted({about, *(i for i, in a.db.execute("SELECT id FROM entities WHERE root=(SELECT root FROM entities WHERE id=?)", (about,)))})


def review_total(a, status: str = facts.SUGGESTED, kind: str = "", *, value=None, sure: float = 0) -> int:
    conditions, values = _waiting(a, status, kind, value, sure)
    return a.db.execute(f"SELECT count(*) FROM review r WHERE {conditions}", values).fetchone()[0]


def review(a, status: str = facts.SUGGESTED, kind: str = "", *, value=None, sure: float = 0, limit: int = 100, offset: int = 0) -> list[dict]:
    """What waits for a person, the surest first: [{about, kind, key, value, name, sure, tool, item...}]. Confirm with bulk.confirm().
    value: only this answer; for a person, place, event or group its ID. sure: only what a tool is at least this sure of."""
    conditions, values = _waiting(a, status, kind, value, sure)
    return _review(a, conditions, values, limit, offset)


def review_first(a, kind: str, most: int = 8) -> list[dict]:
    """The surest few suggestions for each answer, in one walk: for the bundles on the review page."""
    field = "key" if kind in ("person", "place", "event", "group") else "value"
    rows = a.db.execute(f"""SELECT about, key FROM (SELECT about, key, ROW_NUMBER() OVER (PARTITION BY {field} ORDER BY sure DESC, about, key) n FROM review WHERE status=? AND kind=?) WHERE n<=?""",
                        (facts.SUGGESTED, kind, most)).fetchall()
    return _review(a, "r.status=? AND r.kind=? AND (r.about, r.key) IN (SELECT json_extract(value,'$[0]'), json_extract(value,'$[1]') FROM json_each(?))", [facts.SUGGESTED, kind, json.dumps(rows)], len(rows), 0)


def _review(a, conditions: str, values: list, limit: int, offset: int) -> list[dict]:
    rows = a.db.execute(f"""SELECT r.about, r.kind, r.key, r.value, r.sure, r.tool, r.status, i.name, i.type, i.title, i.date FROM review r LEFT JOIN items i ON i.item=r.item
                            WHERE {conditions} ORDER BY r.kind, r.sure DESC, r.about, r.key LIMIT ? OFFSET ?""", (*values, limit, offset)).fetchall()
    found = []
    for about, k, key, v, sure, tool, st, file, type_, title, date in rows:
        v = json.loads(v)
        target = v if k in ("who", "same") else key.split("/")[0] if k in ("person", "place", "event", "group") else ""
        named = a.db.execute("SELECT name FROM entities WHERE id=?", (target,)).fetchone() if target else None
        one = {"about": about, "kind": k, "key": key, "value": v, "sure": sure, "tool": tool, "status": st, "name": named[0] if named else None, "file": file, "type": type_, "title": title, "date": date}
        if st == facts.SETTLE:
            one["choices"] = a.answer(about, k, key)["choices"]
        found.append(one)
    return found
