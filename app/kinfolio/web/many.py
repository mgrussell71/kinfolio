"""Many items at once, with one undo, and the groups that KinFolio offers."""
from kinfolio import homes
from kinfolio.core import bulk, edtf, groups, scenes, search
from kinfolio.web import CoreError, call, when
from kinfolio.web.items import ROLES
from kinfolio.web.people import CALLED, DATES, ITEM_LINKS, brand_new, change, learn, named, page_of, rows, slowly, subject, text_of
from kinfolio.web.things import look_around, rule_of

AT_ONCE = 1500      # more items than this are changed in the background
LOOK = 5000         # and more than this are looked through there
TEXTS = ("title", "note", "describe", "date")


def chosen(k, ask) -> list[str]:
    """The items that are meant: `items`, or everything that fits `filters` except `without`. Nothing at all is refused: it never means everything."""
    if ask.get("items") is not None:
        given = ask["items"]
        if not isinstance(given, list) or not all(isinstance(s, str) for s in given):
            raise CoreError("Choose one or more items.")
        there, given = set(), list(dict.fromkeys(given))
        for start in range(0, len(given), 5000):
            part = given[start:start + 5000]
            there |= {s for s, in k.a.db.execute(f"SELECT sha FROM items WHERE sha IN ({','.join('?' * len(part))})", part)}
        if len(there) < len(given):
            raise CoreError("Some of these items are not in this archive any more. Look at the page again.")
        found = given
    elif isinstance(ask.get("filters"), dict):
        without = set(ask.get("without") or ())
        found = [s for s in homes.shas(k.a, ask["filters"]) if s not in without]
    else:
        raise CoreError("Choose one or more items.")
    if not found:
        raise CoreError("There are no items to change.")
    return found


def changes_of(k, ask) -> list[dict]:
    """What to say about them, checked: people, places, events and albums must be there, and dates are as people type them."""
    given = ask.need("changes")
    given = [given] if isinstance(given, dict) else given
    if not isinstance(given, list) or not all(isinstance(c, dict) for c in given):
        raise CoreError("Choose what to say about these items.")
    found = []
    for c in given:
        kind, no = c.get("kind"), bool(c.get("no"))
        if kind in ITEM_LINKS and isinstance(c.get("make"), dict):
            name, role = " ".join(str(c["make"].get("name") or "").split()), c["make"].get("role") or "in"
            if not name or role not in ROLES:
                raise CoreError(f"Type a name for the new {CALLED[kind]}.")
            found.append({"kind": kind, "make": {**c["make"], "name": name, "role": role}})
        elif kind in ITEM_LINKS:
            id_, _, role = str(c.get("key") or "").partition("/")
            if not id_:
                raise CoreError(f"Choose the {CALLED[kind]} first.")
            id_, role = subject(k, id_, kind), role or "in"
            if kind == "person" and role not in ROLES:
                raise CoreError("Choose in it, wrote it, or about them.")
            found.append({"kind": kind, "key": f"{id_}/{role}" if kind == "person" else id_, "value": True, "no": no})
        elif kind in TEXTS:
            value = c.get("value")
            if not isinstance(value, str) or not value.strip():
                raise CoreError("Type a date first." if kind == "date" else "Type a text first.")
            found.append({"kind": kind, "key": "", "value": when(value) if kind == "date" else value.strip(), "no": no})
        else:
            raise CoreError(f"KinFolio can't change {kind or 'that'} for many items.")
    if not found:
        raise CoreError("Choose what to say about these items.")
    return found


def newcomers(k, changes: list[dict]) -> tuple[list[dict], list[dict]]:
    """The changes with an ID for everybody and everything that is new, and what makes those exist. They are made in the same step, so an undo takes them back too."""
    done, made, place = [], [], next((c["key"] for c in changes if c["kind"] == "place" and "make" not in c), "")
    for c in sorted(changes, key=lambda c: c["kind"] == "event"):       # an event may be at a place that is new as well
        if "make" in c:
            kind, new = c["kind"], c["make"]
            more = {"date": when(new["date"]) if new.get("date") else "", "place": place} if kind == "event" else {}
            id_, facts = brand_new(kind, new["name"], **more)
            made += facts
            place = place or (id_ if kind == "place" else "")
            c = {"kind": kind, "key": f"{id_}/{new['role']}" if kind == "person" else id_, "value": True, "no": False}
        done.append(c)
    return done, made


def label_of(k, changes: list[dict]) -> str:
    """How it is called in the list of changes, when the page gives no name."""
    says = []
    for c in changes:
        text = c["make"]["name"] if "make" in c else named(k, c["key"].partition("/")[0]) if c["key"] else edtf.words(c["value"]) if c["kind"] in DATES else c["value"][:60]
        says.append(("Not " if c.get("no") else "") + text)
    return ", ".join(says)


def _plan(k, shas: list[str], changes: list[dict]) -> dict:
    new = [c for c in changes if "make" in c]
    found = bulk.plan(k.a, shas, [c for c in changes if "make" not in c], by=k.who.get("by") or "")       # one's own answers are not somebody else's
    found["new"] += len(new) * len(shas)
    those = found["different"][:200]
    items = {r["sha"]: r for r in rows(k, [d["about"] for d in those])}
    for d in those:
        d["row"] = items.get(d["about"])
        d["when"] = edtf.words(d["value"]) if d["kind"] in DATES and d["value"] else None
    return {"items": len(shas), "new": found["new"], "same": found["same"], "different": those, "different_count": len(found["different"])}


@call("many/plan")
def plan(k, ask):
    """What would happen, before anything does."""
    shas, changes = chosen(k, ask), changes_of(k, ask)
    if len(shas) <= LOOK:
        return _plan(k, shas, changes)

    def look(job):
        job.say("Looking at what is known already")
        return _plan(k, shas, changes)
    return k.jobs.add("Looking what would change", look, kind="plan", doing="looking what would change")


@call("many/apply")
def apply(k, ask):
    shas, changes, different = chosen(k, ask), changes_of(k, ask), ask.get("different") or "leave"
    if different not in ("leave", "replace", "both"):
        raise CoreError("Choose leave, replace or both.")
    a, by, label = k.a, k.by, text_of(ask, "label") or label_of(k, changes)
    changes, made = newcomers(k, changes)
    if len(shas) <= AT_ONCE:
        return bulk.apply(a, shas, changes, by=by, label=label, different=different, made=made)
    return _later(k, label, lambda: bulk.apply(a, shas, changes, by=by, label=label, different=different, made=made))


def _later(k, label: str, work) -> dict:
    def do(job):
        job.say(label)
        return work()
    return k.jobs.add("Tagging many items", do, kind="many", doing="tagging many items")


def _follow(k, batch: str) -> None:
    """What tools worked out from a change has to be looked at again when it goes or comes back: suggested names, and the place of each photo."""
    has = lambda what: k.a.db.execute(f"SELECT 1 FROM facts WHERE batch=? AND {what} LIMIT 1", (batch,)).fetchone()  # noqa: E731
    if has("kind IN ('who','face')"):
        learn(k)
    if has("about>='l-' AND about<'l.'"):
        look_around(k)


def _there(k, batch) -> str:
    if not isinstance(batch, str) or not k.a.db.execute("SELECT 1 FROM batches WHERE id=?", (batch,)).fetchone():
        raise CoreError("KinFolio doesn't know that change.")
    return batch


def _back(k, ask, work, says: str) -> dict | None:
    batch, by = _there(k, ask.need("batch")), k.by
    size, label = k.a.db.execute("SELECT size, label FROM batches WHERE id=?", (batch,)).fetchone()

    def do():
        work(k.a, batch, by=by)
        _follow(k, batch)
    return _later(k, f"{says}: {label}" if label else says, do) if (size or 0) > AT_ONCE else do()


@call("many/undo")
def undo(k, ask):
    """A large one goes on in the background: {"job"}."""
    return _back(k, ask, bulk.undo, "Undoing")


@call("many/redo")
def redo(k, ask):
    return _back(k, ask, bulk.redo, "Doing it again")


@call("many/recent")
def recent(k, ask):
    return {"changes": bulk.recent(k.a, page_of(ask, 20, 200)[0])}


# ---- the groups that KinFolio offers ----------------------------------------------------------------------------------------------

@call("groups/offers")
def offers(k, ask):
    kinds = tuple(ask.get("kinds") or [n for n in groups.KINDS if n != "scene" or scenes.quick(k.a)])
    if wrong := set(kinds) - set(groups.KINDS):
        raise CoreError(f"KinFolio doesn't offer groups of the kind {', '.join(sorted(map(str, wrong)))}.")
    limit = page_of(ask, 20, 60)[0]
    found = slowly(k, ("offers", kinds, limit), lambda: groups.offers(k.a, kinds, limit=limit))
    covers = {r["sha"]: r for r in rows(k, [s for g in found for s in g["cover"]])}
    return {"groups": [{**{n: g[n] for n in ("key", "kind", "title", "why", "count", "bare", "date")}, "when": edtf.words(g["date"], "") or None, "cover": [covers[s] for s in g["cover"] if s in covers]} for g in found]}


@call("groups/items")
def group_items(k, ask):
    try:
        found = groups.items(k.a, str(ask.need("key")))
    except ValueError:
        raise CoreError("KinFolio doesn't know that group.") from None
    return {"items": found, "rows": rows(k, found[:200])}


@call("groups/scenes")
def group_scenes(k, ask):
    def work(job):
        n = scenes.prepare(job, k.a)
        job.say("Putting them together")
        scenes.groups(k.a)      # kept, so that the page has them at once
        return n
    return k.jobs.add("Looking for similar scenes", work, kind="scenes", page="#groups", doing="looking for similar scenes", once=True)


@call("groups/save")
def save(k, ask):
    """An album: of chosen items, or one that fills itself by its filters. Both in one step, with one undo."""
    name, a, by = text_of(ask, "name"), k.a, k.by
    if not name:
        raise CoreError("Type a name for the album.")
    rule = rule_of(k, ask.get("rule"))
    shas = chosen(k, ask) if ask.get("items") or not rule else []
    group, picks = brand_new("group", name, note=str(ask.get("note") or "").strip(), rule=rule)
    if len(shas) <= AT_ONCE:
        return {"group": group, "batch": change(k, [*[{"about": s, "kind": "group", "key": group, "value": True} for s in shas], *picks], f"Album: {name}")["batch"]}
    change(k, picks, f"Album: {name}")
    return {"group": group, "batch": None, **_later(k, f"Added to {name}", lambda: bulk.apply(a, shas, {"kind": "group", "key": group}, by=by, label=f"Added to {name}"))}
