"""One person: their life in chapters, their stories and places, and correcting what is known about them."""
import json
import threading

from kinfolio.core import edtf, facts, faces, family, ids, search
from kinfolio.web import CoreError, call, when

OPENEND = 9999
GOES_ALONG = ("sex", "given", "family_name", "born", "born_place", "died", "died_place", "position", "date", "place", "rule", "note")     # when two are joined
DATES = ("date", "born", "died")
ITEM_LINKS = ("person", "place", "event", "group")
CALLED = {"person": "person", "place": "place", "event": "event", "group": "album"}


# ---- shared by the calls about people, items and faces: finding what is meant, and changing it --------------------------------------------

def subject(k, id_, *kinds: str) -> str:
    """The ID that is shown for this person, place, event or album. The core only looks at how an ID is written; this looks whether it is there."""
    kinds = kinds or tuple(CALLED)
    kind = ids.type_of(id_) if isinstance(id_, str) else ""
    if kind not in kinds:
        raise CoreError(f"That is not {'an' if kinds[0] in ('event', 'group') else 'a'} {CALLED[kinds[0]]}." if len(kinds) == 1 else "KinFolio doesn't know what that is.")
    root = k.root_of(id_)
    if not root:
        raise CoreError(f"That {CALLED[kind]} is not in this archive any more.")
    return root


def named(k, id_: str) -> str:
    row = k.a.db.execute("SELECT name FROM entities WHERE id=?", (id_,)).fetchone()
    return row[0] if row else ""


def data_of(k, id_: str) -> dict:
    """Its answers as the index has them: {"born": {"value", "status", "by"...}, "also:The cabin": {...}}."""
    row = k.a.db.execute("SELECT data FROM entities WHERE id=?", (id_,)).fetchone()
    return json.loads(row[0]) if row else {}


def shown(answer: dict | None, date: bool = False) -> dict | None:
    """An answer without the parts that the page has no use for."""
    if not answer or answer["status"] in ("no", "none"):
        return None
    found = {n: answer.get(n) for n in ("value", "status", "by", "tool", "sure", "at", "note")}
    found["choices"] = [{n: c.get(n) for n in ("value", "by", "at", "no")} for c in answer.get("choices") or ()] if answer["status"] == "to be settled" else []
    if date:
        found["when"] = edtf.words(answer["value"])
        for c in found["choices"]:
            c["when"] = edtf.words(c["value"])
    return found


def rows(k, shas) -> list[dict]:
    """These items as rows for a list, in the order given. Those that aren't there are left out."""
    shas = list(dict.fromkeys(shas))
    those = {r["sha"]: r for r in search.find(k.a, {"items": shas}, limit=len(shas), count=False)["items"]} if shas else {}
    return [those[s] for s in shas if s in those]


def page_of(ask, limit: int, most: int = 500) -> tuple[int, int]:
    """(limit, offset) as asked, within reason."""
    try:
        return max(0, min(int(ask.get("limit") or limit), most)), max(0, int(ask.get("offset") or 0))
    except (TypeError, ValueError):
        raise CoreError("That is not a number.") from None


def text_of(ask, name: str, most: int = 200) -> str:
    """A name or another short text, without the spaces around it."""
    value = ask.get(name)
    if value is None:
        return ""
    if not isinstance(value, str):
        raise CoreError(f"KinFolio can't use that as {name}.")
    return " ".join(value.split())[:most]


def change(k, picks: list[dict], label: str) -> dict:
    """Several answers of one person as one step, with one undo. A pick is {about, kind, key, value, no, replace, note}; without a value: the one shown now."""
    by, a, new, batch, done = k.by, k.a, [], ids.new("batch"), set()
    with a.index.lock:
        for p in picks:
            about, kind, key, no, replace = p["about"], p["kind"], p.get("key", ""), bool(p.get("no")), bool(p.get("replace"))
            slots = a._standing(about)
            for one in (key, *(a.twins(slots, kind, key) if no else ())):       # a link may stand under the ID of someone who was joined with this one
                if (about, kind, one) in done:
                    continue
                done.add((about, kind, one))
                slot = slots.get((kind, one), [])
                value = p["value"] if "value" in p and one == key else facts.answer(slot)["value"]
                if value is None:
                    if one != key:
                        continue
                    value = True
                if fact := a.person_fact(slot, about, kind, one, value, by, no, replace, p.get("note", "")):
                    new.append({**fact, "batch": batch})
        if not new:
            return {"batch": None, "changed": 0, "left": 0}
        a.write([*new, {"about": batch, "kind": "batch", "value": {"count": len(new), "label": label}, "by": by.strip()}])
    return {"batch": batch, "changed": len(new), "left": 0}


def brand_new(kind: str, name: str, **more) -> tuple[str, list[dict]]:
    """(ID, picks for change) of a new person, place, event or album. What makes it exist comes last."""
    id_ = ids.new(kind)
    return id_, [{"about": id_, "kind": n, "value": v} for n, v in {"name": name, **more, "is": kind}.items() if v not in (None, "")]


def take_away(k, about: str, kind: str, key: str = "") -> None:
    """None of what is known here is right. Behind a person's answer there can be another one, from the family tree file for example: that goes too."""
    for _ in range(12):
        now = k.a.answer(about, kind, key)
        if now["value"] is None or now["status"] in (facts.NO, facts.NONE):
            return
        k.a.say(about, kind, now["value"], by=k.by, key=key, no=True, replace=True)


def tell(k, about: str, kind: str, value, replace: bool = False, note: str = "") -> dict | None:
    """Say one thing about something, or take it away with nothing. Returns the answer as it is now, for the page."""
    if value is None or isinstance(value, str) and not value.strip():
        take_away(k, about, kind)
    else:
        k.a.say(about, kind, value.strip() if isinstance(value, str) else value, by=k.by, replace=replace, note=note)
    return shown(k.a.answer(about, kind), date=kind in DATES)


def names_too(k, id_: str) -> list[str]:
    """Its other names, with those of everybody who was joined with it."""
    found, own = [], named(k, id_)
    for one, name, data in k.a.db.execute("SELECT id, name, data FROM entities WHERE root=? ORDER BY id<>root, id", (id_,)):
        found += [n[5:] for n in json.loads(data) if n.startswith("also:")] + ([name] if one != id_ else [])
    return [n for n in dict.fromkeys(found) if n and n != own]


def also(k, id_: str, name: str, no: bool) -> list[str]:
    """One more name, or one less."""
    if not name:
        raise CoreError("Type a name.")
    if no:
        those = [i for i, in k.a.db.execute("SELECT id FROM entities WHERE root=?", (id_,))]
        picks = [{"about": i, "kind": "also", "key": name, "no": True, "replace": True, "value": name} for i in those if k.a.answer(i, "also", name)["value"] is not None]
        if not picks and name in names_too(k, id_):
            raise CoreError(f"{name} is the name of someone who was joined with this one, so it stays.")
        change(k, picks, f"Not called {name}")
    elif name != named(k, id_):
        change(k, [{"about": id_, "kind": "also", "key": name, "value": name}], f"Also called {name}")
    return names_too(k, id_)


def join(k, extra: str, keep: str) -> dict:
    """These two are the same. One step, with an undo."""
    if extra == keep:
        raise CoreError("These two are already the same.")
    if ids.type_of(extra) != ids.type_of(keep):
        raise CoreError("Only two of the same kind can be joined.")
    # what only the other one knows (when somebody was born, where a place lies) goes along: nothing that was known disappears from view
    picks = [{"about": keep, "kind": kind, "value": theirs["value"], "note": f"said of {named(k, extra) or 'the other one'}, who is the same" if ids.type_of(keep) == "person" else f"said of {named(k, extra) or 'the other one'}, which is the same"}
             for kind in GOES_ALONG if (theirs := k.a.answer(extra, kind))["value"] is not None and theirs["status"] in (facts.CONFIRMED, facts.STATED) and k.a.answer(keep, kind)["value"] is None and k.a.answer(keep, kind)["status"] != facts.NO]
    return change(k, [{"about": extra, "kind": "same", "value": keep, "replace": True}, *picks], f"{named(k, extra) or 'Someone'} is the same as {named(k, keep) or 'someone'}")


def bring_back(k, id_, *kinds: str) -> str:
    if not isinstance(id_, str) or ids.type_of(id_) not in kinds or not k.a.db.execute("SELECT 1 FROM entities WHERE id=?", (id_,)).fetchone():
        raise CoreError("KinFolio never knew that one.")
    if not k.root_of(id_):
        k.a.bring_back(id_, by=k.by)
    return subject(k, id_, *kinds)


_kept: dict = {}
_making = threading.Lock()


def slowly(k, name, make):
    """As k.keep, for what can take seconds in a large archive. It has a lock of its own: with k.keep every other question would wait as long."""
    with _making:
        now = (str(k.data), id(k), k.version)
        if _kept.get("now") != now:
            _kept.clear()
            _kept["now"] = now
        if name not in _kept:
            _kept[name] = make()
        return _kept[name]


def learn(k) -> dict:
    """After a name was given or refused: compare the other faces again, in the background."""
    a = k.a

    def work(job):
        changed = faces.suggest(a, job)
        faces.groups(a)     # so that the page with faces doesn't have to wait for it
        return changed
    return k.jobs.add("Comparing faces with the people you named", work, kind="names", doing="comparing faces", once=True)


# ---- small cards, used by the tree, the pickers and the pages ------------------------------------------------------

def portraits(k) -> set[str]:
    """Everybody who has a picture to show."""
    return k.keep("portraits", lambda: {w for w, in k.a.db.execute("SELECT DISTINCT who FROM faces WHERE who IS NOT NULL AND status IN ('confirmed','probably')")}
                  | {i for i, in k.a.db.execute("SELECT id FROM entities WHERE type='person' AND data LIKE '%\"portrait\"%'")})


def portrait(k, person: str):
    """The picture a person chose for somebody (their fact "portrait": {"item", "face"}), or else the clearest face."""
    row = k.a.db.execute("SELECT data FROM entities WHERE id=?", (person,)).fetchone()
    chosen = json.loads(row[0]).get("portrait", {}).get("value") if row else None
    if isinstance(chosen, dict) and (path := faces.cut_out(k.a, chosen.get("item", ""), chosen.get("face", ""))):
        return path
    return faces.portrait(k.a, person)


def counted(k) -> dict[str, int]:
    """How many items each person has."""
    return k.keep("people counted", lambda: dict(k.a.db.execute("SELECT subject, count(DISTINCT item) FROM links WHERE kind='person' AND rank>=2 GROUP BY subject")))


def years(p: dict) -> str:
    born, died = edtf.year(p.get("born")), edtf.year(p.get("died"))
    mark = lambda date, y: f"{'about ' if '~' in str(date) else 'before ' if str(date).startswith('../') else 'after ' if str(date).endswith('/..') else ''}{y}"  # noqa: E731
    return f"{mark(p['born'], born)} to {mark(p['died'], died)}" if born and died else f"born {mark(p['born'], born)}" if born else f"died {mark(p['died'], died)}" if died else ""


def card(k, person: str) -> dict:
    p = k.tree().people.get(person)
    if not p:
        raise CoreError("That person is not in the family.")
    relation = k.relation(person)
    return {"id": person, "name": p["name"], "years": years(p), "born": p.get("born"), "died": p.get("died"), "sex": p.get("sex"), "count": counted(k).get(person, 0),
            "portrait": person in portraits(k), "word": "you" if person == k.me else relation["word"] if relation else None, "me": person == k.me}


# ---- the life ---------------------------------------------------------------------------------------------------------

def year_counts(k, person: str) -> dict:
    return {y["value"]: y["count"] for y in search.facets(k.a, {"people": [person], "pairs": False}, which=("year",))["year"]}


def life_events(k, person: str) -> list[dict]:
    """What the tree and the events say about a life, in order: [{kind, date, when, year, title, id}]. title is a sentence about the person."""
    tree, found = k.tree(), []

    def add(kind, date, title, id_=None):
        if edtf.valid(date):
            found.append({"kind": kind, "date": date, "when": edtf.words(date), "year": edtf.year(date), "title": title, "id": id_, "sort": edtf.span(date)[2]})

    row = k.a.db.execute("SELECT data FROM entities WHERE id=?", (person,)).fetchone()
    known = {n: v.get("value") for n, v in json.loads(row[0]).items()}
    at = lambda place: f" in {place}" if place else ""  # noqa: E731
    add("birth", known.get("born"), f"Born{at(known.get('born_place'))}")
    add("death", known.get("died"), f"Died{at(known.get('died_place'))}")
    name = lambda p: tree.people[p]["name"] or "someone"  # noqa: E731
    for other, link in tree.partners.get(person, {}).items():
        add("partner", link.get("from"), f"{'Married' if link.get('kind') != 'partners' else 'Together with'} {name(other)}{at(link.get('place'))}", other)
        add("partner", link.get("to"), f"{str(link.get('ended') or 'parted').capitalize()} from {name(other)}" if link.get("ended") else f"No longer with {name(other)}", other)
        if link.get("ended") != "divorced" and link.get("kind") != "divorced":
            add("loss", tree.people[other].get("died"), f"{name(other)} died", other)
    for other in tree.children.get(person, {}):
        add("child", tree.people[other].get("born"), f"{name(other)} was born", other)
    for other in tree.parents.get(person, {}):
        add("loss", tree.people[other].get("died"), f"{name(other)} died", other)
    for id_, title, date in k.a.db.execute("""SELECT DISTINCT e.id, e.name, coalesce(e.date, (SELECT i.date FROM links o JOIN items i ON i.item=o.item WHERE o.subject=e.id AND o.kind='event' AND o.rank>=2 AND i.date IS NOT NULL ORDER BY i.sort LIMIT 1))
                                              FROM links p JOIN links v ON v.item=p.item AND v.kind='event' AND v.rank>=2 JOIN entities e ON e.id=v.subject
                                              WHERE p.kind='person' AND p.subject=? AND p.rank>=2""", (person,)):
        add("event", date, title, id_)
    return sorted(found, key=lambda e: e["sort"])


def _from_to(a: int, b: int) -> str:
    return f"{a} to {b}" if a != b else str(a)


def chapters(born: int | None, died: int | None, counts: dict, events: list[dict]) -> list[dict]:
    """A life cut into parts by age, or by decade when nobody knows the year of birth. Only parts with something in them."""
    those = [y for y in counts if y is not None] + [e["year"] for e in events if e["year"] is not None]
    if not those:
        return []
    first, last = min(those), max(those)
    if born:
        parts = [("Before", -OPENEND, born - 1, ""), ("Childhood", born, born + 12, "up to 12"), ("Growing up", born + 13, born + 19, "13 to 19")]
        words = {20: "Twenties", 30: "Thirties", 40: "Forties", 50: "Fifties", 60: "Sixties", 70: "Seventies", 80: "Eighties", 90: "Nineties"}
        parts += [(words.get(age, f"{age} and older"), born + age, born + age + 9, f"{age} to {age + 9}") for age in range(20, 110, 10) if born + age <= last]
        if died:
            parts = [(t, a, min(b, died), ages) for t, a, b, ages in parts if a <= died] + [("Remembered", died + 1, OPENEND, "")]
        elif last > parts[-1][2]:           # nobody wrote down when they died
            parts.append(("Later", parts[-1][2] + 1, OPENEND, ""))
    else:
        parts = [(f"The {y}s", y, y + 9, "") for y in range(first // 10 * 10, last + 1, 10)]
    found = []
    for title, a, b, ages in parts:
        count, inside = sum(n for y, n in counts.items() if y is not None and a <= y <= b), [e for e in events if e["year"] is not None and a <= e["year"] <= b]
        if count or inside:
            found.append({"title": title, "from": a, "to": b, "ages": ages, "years": _from_to(max(a, first), b if born and b < OPENEND else min(b, last)), "count": count, "events": inside})
    return found


@call("person/life")
def life(k, ask):
    """The head of a person's page and the chapters. The items of a chapter come with person/chapter."""
    person = k.root_of(ask.need("person"))
    if not person or person not in k.tree().people:
        raise CoreError("That person is not in the family.")
    row = k.a.db.execute("SELECT data FROM entities WHERE id=?", (person,)).fetchone()
    data = json.loads(row[0])
    about = {}
    for n in SAYS:
        if n in data:       # the index has everything but the choices
            answer = k.a.answer(person, n) if data[n]["status"] == facts.SETTLE else data[n]
            about[n] = {"when": None, **(shown(answer, date=n in DATES) or {})}
    around, counts, events = k.tree().around(person), year_counts(k, person), life_events(k, person)
    roles = dict(k.a.db.execute("SELECT role, count(DISTINCT item) FROM links WHERE kind='person' AND subject=? AND rank>=2 GROUP BY role", (person,)))
    stories = k.a.db.execute("SELECT coalesce(sum(stories),0) FROM items WHERE item IN (SELECT item FROM links WHERE kind='person' AND subject=? AND rank>=2)", (person,)).fetchone()[0]
    relation = k.relation(person)
    outside = bool(k.tree().people[person].get("outside")) and not any(around.values())
    return {"person": card(k, person), "outside": outside, "alone": person in k.keep("alone", lambda: set(k.tree().alone())), "about": about, "also": names_too(k, person), "sentence": relation["sentence"] if relation else None,
            "path": relation["path"] if relation else [],
            "family": {kind: [{**card(k, p["id"]), "how": p["how"]} for p in those] for kind, those in around.items()},
            "counts": {"in": roles.get("in", 0), "wrote": roles.get("wrote", 0), "about": roles.get("about", 0), "stories": stories},
            "years": [{"year": y, "count": n} for y, n in sorted((y, n) for y, n in counts.items() if y is not None)], "undated": counts.get(None, 0),
            "chapters": chapters(edtf.year(about.get("born", {}).get("value")), edtf.year(about.get("died", {}).get("value")), counts, events)}


@call("person/chapter")
def chapter(k, ask):
    """The items of a part of a life, by date. An uncertain date counts in its first year, as in the chapter's number. undated=True: those without a date."""
    person = k.root_of(ask.need("person"))
    filters = {"people": [person], "pairs": False, **({"role": ask["role"]} if ask.get("role") else {})}
    conditions, values = search.where(k.a, filters)
    if ask.get("undated"):
        conditions += " AND i.d0 IS NULL"
    else:
        conditions += " AND i.d0 IS NOT NULL AND (CASE WHEN i.d0=0 THEN i.d1/10000 ELSE i.d0/10000 END) BETWEEN ? AND ?"
        values = [*values, int(ask.need("from")), int(ask.need("to"))]
    limit, offset = min(int(ask.get("limit") or 12), 200), int(ask.get("offset") or 0)
    total = k.a.db.execute(f"SELECT count(*) FROM items i WHERE {conditions}", values).fetchone()[0]
    shas = [s for s, in k.a.db.execute(f"SELECT i.sha FROM items i WHERE {conditions} ORDER BY i.sort, i.item LIMIT ? OFFSET ?", (*values, limit, offset))]
    items = search.find(k.a, {"items": shas}, limit=limit, count=False)["items"] if shas else []
    born = edtf.year(k.tree().people.get(person, {}).get("born"))
    for item in items:
        item["roles"] = [r for r, in k.a.db.execute("SELECT role FROM links WHERE item=? AND kind='person' AND subject=? AND rank>=2", (item["item"], person))]
        item["age"] = item["year"] - born if born and item["year"] and item["year"] >= born else None
    return {"items": items, "total": total}


# ---- correcting --------------------------------------------------------------------------------------------------------

SAYS = ("name", "given", "family_name", "sex", "born", "born_place", "died", "died_place", "note")


def fact_value(kind: str, value):
    """What the page sent for a fact about a person, as it is kept. None: take it away."""
    if value is None or isinstance(value, str) and not value.strip():
        if kind == "name":
            raise CoreError("Type a name.")
        return None
    if kind in DATES:
        return when(value)
    if not isinstance(value, str):
        raise CoreError("That is not a text.")
    if kind == "sex":
        value = value.strip().upper()[:1]
        if value not in ("F", "M"):
            raise CoreError("Choose female or male, or leave it open.")
    return value.strip() if kind == "note" else " ".join(value.split())


def new_person(ask) -> tuple[str, list[dict]]:
    """(ID, picks) of a person that the page describes with name, sex, born, died. Everything is checked first, so nothing half made stays."""
    name = text_of(ask, "name")
    if not name:
        raise CoreError("Type a name.")
    return brand_new("person", name, **{n: fact_value(n, ask.get(n)) for n in ("sex", "born", "died")})


def newcomer(k, ask) -> tuple[str, list[dict]]:
    """A new person with their place: `as` child, parent, partner or sibling, `to` whom, `how` or `tie` (married, partners); or `outside`: a friend or neighbour, no family.
    Without any of these they wait under "To Answer"."""
    person, picks = new_person(ask)
    if ask.get("as"):
        to = subject(k, ask.need("to"), "person")
        links = family.links(k.a, k.tree(), person, ask["as"], to, None, ask.get("how") or "birth", ask.get("tie") or "married")
        picks[-1:-1] = [{"about": about, "kind": kind, "key": key, "value": value} for about, kind, key, value in links]
    elif ask.get("outside"):
        picks.insert(-1, {"about": person, "kind": "outside", "value": "friend"})
    return person, picks


@call("person/new")
def person_new(k, ask):
    person, picks = newcomer(k, ask)
    done = change(k, picks, f"New: {text_of(ask, 'name')}")
    return {"person": card(k, person), "batch": done["batch"]}


@call("person/say")
def person_say(k, ask):
    person, kind = subject(k, ask.need("person"), "person"), ask.need("kind")
    if kind not in SAYS:
        raise CoreError(f"KinFolio can't keep {kind} about a person.")
    return {"kind": kind, "answer": tell(k, person, kind, fact_value(kind, ask.get("value")), replace=bool(ask.get("replace")))}


@call("person/outside")
def person_outside(k, ask):
    """A friend or neighbour, no family: nobody asks any more where they belong in the tree."""
    person = subject(k, ask.need("person"), "person")
    return change(k, [{"about": person, "kind": "outside", "value": "friend", "no": bool(ask.get("no")), "replace": True}], f"{named(k, person)} {'may be' if ask.get('no') else 'is not'} family")


@call("person/also")
def person_also(k, ask):
    return {"also": also(k, subject(k, ask.need("person"), "person"), text_of(ask, "name"), bool(ask.get("no")))}


@call("person/join")
def person_join(k, ask):
    extra, keep = subject(k, ask.need("extra"), "person"), subject(k, ask.need("keep"), "person")
    if extra != keep and (extra in k.tree().ancestors(keep) or keep in k.tree().ancestors(extra)):
        raise CoreError("One of these two is the other's parent or grandparent, so they can't be the same person.")
    done = join(k, extra, keep)
    learn(k)
    return {"person": card(k, keep), "batch": done["batch"]}


@call("person/remove")
def person_remove(k, ask):
    k.a.remove(subject(k, ask.need("person"), "person"), by=k.by)


@call("person/back")
def person_back(k, ask):
    return {"person": card(k, bring_back(k, ask.need("person"), "person"))}


@call("person/portrait")
def person_portrait(k, ask):
    """The picture to show for somebody. Without an item: the clearest face again."""
    person = subject(k, ask.need("person"), "person")
    if not ask.get("sha"):
        return take_away(k, person, "portrait")
    sha, face = ask["sha"], ask.need("face")
    if not any(f["face"] == face for f in faces.of(k.a, sha)):
        raise CoreError("There is no such face in this picture.")
    k.a.say(person, "portrait", {"item": sha, "face": face}, by=k.by, replace=True)     # a choice, not a question: two choices need no settling


# ---- what somebody has -------------------------------------------------------------------------------------------------

YEAR = "(CASE WHEN i.d0=0 THEN i.d1/10000 ELSE i.d0/10000 END)"
WHOLE = "(i.pair_is IS NULL OR i.pair_is NOT IN ('still','front'))"     # without the backs of photos and a phone's few seconds
WRITING = """(EXISTS (SELECT 1 FROM links w WHERE w.item=i.item AND w.kind='person' AND w.role='wrote' AND w.rank>=2)
              OR i.text=1 AND i.type IN ('document','photo') AND EXISTS (SELECT 1 FROM facts f WHERE f.about=i.sha AND f.kind='text')) AND i.name NOT LIKE '%.ged' AND i.name NOT LIKE '%.gedcom' AND i.name NOT LIKE '%.rmtree'"""


@call("person/stories")
def stories(k, ask):
    """Stories and writings, by date. The index knows how many each item has, so only the items on this page are read."""
    a, (limit, offset), kind = k.a, page_of(ask, 20, 100), ask.get("kind") or ""
    if kind not in ("", "story", "writing"):
        raise CoreError("Choose stories or writings.")
    conditions, values = "1", []
    if ask.get("person"):
        conditions, values = search.where(a, {"people": [subject(k, ask["person"], "person")]})
    for match, plain in search._match(str(ask.get("words") or "")):        # in what is written, or the name of somebody it is about: not in file names
        conditions += """ AND (i.item IN (SELECT rowid FROM words WHERE words MATCH ?) OR i.item IN (SELECT item FROM links WHERE rank>=2 AND subject IN
                         (SELECT root FROM entities WHERE type IN ('person','place','event') AND search LIKE ?)))"""
        values += [f"{{title story text}} : {match}", f"% {plain}%"]
    told, wrote = "0" if kind == "writing" else "i.stories", "0" if kind == "story" else f"({WRITING})"
    where = f"FROM items i WHERE ({'0' if kind == 'writing' else 'i.stories>0'} OR {wrote}) AND {conditions}"
    entries, at = [], 0
    for sha, n, written in a.db.execute(f"SELECT i.sha, {told}, {wrote} {where} ORDER BY i.sort, i.item", values).fetchall():
        for number in range(n + (1 if written else 0)):
            if offset <= at < offset + limit:
                entries.append((sha, number if number < n else None))
            at += 1
    about = {sha: a.about(sha) for sha in dict.fromkeys(sha for sha, _ in entries)}
    items, linked = {r["sha"]: r for r in rows(k, about)}, {}
    for sha in about:
        linked[sha] = [{"id": l["id"], "name": l["name"], "role": l["role"], "word": card(k, l["id"])["word"], "portrait": l["id"] in portraits(k)}
                       for l in search.links(a, sha) if l["kind"] == "person" and l["status"] != facts.SUGGESTED and l["id"] in k.tree().people]
    found = []
    for sha, number in entries:
        if number is None:
            key, said = None, about[sha].get("text", {}).get("") or {}
        else:
            told_here = sorted(((key, s) for key, s in about[sha].get("story", {}).items() if s["value"]), key=lambda s: (s[1].get("at") or "", s[0]))
            if number >= len(told_here):      # changed while this was being read
                continue
            key, said = told_here[number]
        text = str(said.get("value") or "")
        found.append({"sha": sha, "key": key, "kind": "writing" if key is None else "story", "text": text[:1200], "more": len(text) > 1200, "by": said.get("by"), "at": said.get("at"),
                      "status": said.get("status"), "note": said.get("note"), "item": items.get(sha), "people": linked[sha]})
    return {"stories": found, "total": at}


@call("person/places")
def places(k, ask):
    """Where somebody was, by the first year. The cover is a photo of them there."""
    person = subject(k, ask.need("person"), "person")
    found = k.a.db.execute(f"""WITH here AS (SELECT DISTINCT p.subject place, i.item, i.sha, i.sort, i.type, CASE WHEN i.d0 IS NULL THEN NULL ELSE {YEAR} END y
        FROM links m JOIN items i ON i.item=m.item JOIN links p ON p.item=m.item AND p.kind='place' AND p.rank>=2
        WHERE m.kind='person' AND m.subject=? AND m.rank>=2 AND {WHOLE})
        SELECT e.id, e.name, e.lat, e.lon, count(*), min(y), max(y),
        (SELECT sha FROM here h WHERE h.place=e.id ORDER BY h.type<>'photo', h.sort, h.item LIMIT 1) FROM here JOIN entities e ON e.id=here.place
        GROUP BY e.id ORDER BY min(y) IS NULL, min(y), e.name""", (person,)).fetchall()
    covers = {r["sha"]: r for r in rows(k, [f[7] for f in found])}
    return {"places": [{"id": i, "name": n, "lat": lat, "lon": lon, "count": c, "first": first, "last": last, "cover": covers.get(cover)} for i, n, lat, lon, c, first, last, cover in found]}


@call("person/together")
def together(k, ask):
    """Who is most often in the same photo."""
    person, (limit, _) = subject(k, ask.need("person"), "person"), page_of(ask, 12, 200)
    found = k.a.db.execute(f"""SELECT o.subject, count(*) n, min(CASE WHEN i.d0 IS NULL THEN NULL ELSE {YEAR} END), max(CASE WHEN i.d0 IS NULL THEN NULL ELSE {YEAR} END)
        FROM links m JOIN items i ON i.item=m.item JOIN links o ON o.item=m.item AND o.kind='person' AND o.role='in' AND o.rank>=2 AND o.subject<>m.subject
        WHERE m.kind='person' AND m.role='in' AND m.subject=? AND m.rank>=2 AND {WHOLE} GROUP BY o.subject ORDER BY n DESC, o.subject LIMIT ?""", (person, limit)).fetchall()
    return {"people": [{**card(k, p), "together": n, "first": first, "last": last} for p, n, first, last in found if p in k.tree().people]}
