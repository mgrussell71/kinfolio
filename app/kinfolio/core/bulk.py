"""One change for many items, with one undo.

    plan = bulk.plan(a, shas, {"kind": "event", "key": event}, by="Ruth")   # nothing is changed yet
    done = bulk.apply(a, shas, {"kind": "event", "key": event}, by="Ruth", label="Lake holiday")
    bulk.undo(a, done["batch"], by="Ruth")

A change is {kind, key, value, no}. Several can be given as a list. Items whose answer is already different are left alone
unless the person was asked: different="leave" (the default), "replace", or "both" (kept beside it, to be settled).
A cut-off bulk change counts as not done at all: its closing line is written last.
"""
from kinfolio.core import facts, ids
from kinfolio.core.paths import CoreError


LINKS = ("person", "place", "event", "group")


def _others(slot, by: str, same: str | None = None) -> bool:
    """Whether somebody else's word would be overruled: a person's answer that still counts, and isn't by the one who speaks now."""
    dead = {r for f in slot if not facts.is_tool(f) for r in f.get("replaces") or ()}
    return any(not facts.is_tool(f) and f["id"] not in dead and f["by"] != by and not f.get("no") and same in (None, facts.same(f)) for f in slot)


def _by_face(a, slots, key: str, shown: bool = True) -> list[tuple]:
    """The faces that put this person in the picture: [(face, its facts, who)]. Somebody can be in it without a person fact. shown: without weak suggestions."""
    subject, _, role = key.partition("/")
    if role != "in" or not any(kind == "who" for kind, _ in slots):
        return []
    row = a.db.execute("SELECT root FROM entities WHERE id=?", (subject,)).fetchone()
    mine = {i for i, in a.db.execute("SELECT id FROM entities WHERE root=?", row or (subject,))} | {subject}
    those = [(face, slot, facts.answer(slot)) for (kind, face), slot in slots.items() if kind == "who"]
    return [(face, slot, now["value"]) for face, slot, now in those if now["value"] in mine and (not shown or now["status"] in facts.SHOWN)]


def _off(a, slots, slot, now, kind, key, value, by) -> str:
    """What taking away would do here: "same" (it isn't there), "new", or "different" when another person said it."""
    if kind in LINKS:
        faces = _by_face(a, slots, key) if kind == "person" and now["status"] != facts.NO else []
        if now["status"] in (facts.NO, facts.NONE) and not faces:
            return "same"
        return "different" if _others(slot, by) or any(_others(those, by) for _, those, _ in faces) else "new"
    if now["status"] in (facts.NO, facts.NONE):
        return "same"
    same = facts.plain(value)
    if same not in {facts.plain(c["value"]) for c in (now, *now["choices"], *now["suggestions"])}:
        return "same"
    return "different" if _others(slot, by, same) else "new"


def _each(a, abouts, changes, by: str = ""):
    """Yield (about, change, the facts it answers, the answer now, state, all facts of that item) for everything asked. state: "same", "new" or "different"."""
    by = facts.tidy(by.strip())
    changes = [changes] if isinstance(changes, dict) else changes
    with a.index.lock:
        db, dropped = a.index.db(), a.index.dropped()
        for about in dict.fromkeys(abouts):
            slots = facts.slots(facts.standing(a.index.facts_of(about, db), dropped))
            for c in changes:
                kind, key, value, no = c["kind"], c.get("key", ""), c.get("value", True), bool(c.get("no"))
                slot = slots.get((kind, key), [])
                now = facts.answer(slot)
                if no:
                    if "value" not in c and kind not in LINKS:  # take away whatever is shown
                        c = {**c, "value": now["value"]}
                    state = _off(a, slots, slot, now, kind, key, c.get("value", True), by)
                    for twin in a.twins(slots, kind, key):  # the same link under the ID of someone who was joined with this one goes too
                        there = facts.answer(slots[(kind, twin)])
                        if there["value"] is not None:
                            yield about, {**c, "key": twin}, slots[(kind, twin)], there, "different" if _others(slots[(kind, twin)], by) else "new", slots
                            if now["status"] in (facts.NO, facts.NONE):
                                state = ""  # counted already
                    if state:
                        yield about, c, slot, now, state, slots
                    continue
                same = facts.plain(now["value"]) == facts.plain(value)
                if now["status"] == facts.NO:  # a "no" to 1987 says nothing against 1978, and who said no may think again. Somebody else's "no" to this very answer is asked about
                    dead = {r for f in slot for r in f.get("replaces") or ()}
                    state = "different" if any(f.get("no") and not facts.is_tool(f) and f["by"] != by and f["id"] not in dead and facts.same(f) == facts.plain(value) for f in slot) else "new"
                elif now["status"] == facts.CONFIRMED:
                    state = "same" if same else "different"
                elif now["status"] == facts.STATED and not same and kind not in LINKS:  # the camera's clock, or the date in a file, is an answer
                    state = "different"
                else:  # a tool's offer is not an answer yet
                    state = "different" if now["status"] == facts.SETTLE and any(not facts.is_tool(f) for f in slot) else "new"
                yield about, c, slot, now, state, slots


def plan(a, abouts, changes, *, by: str = "") -> dict:
    """What the change would do: {new: count, same: count, different: [{about, kind, key, status, value, by}]}.
    by: who asks. Without it their own answers count as somebody else's."""
    found = {"new": 0, "same": 0, "different": []}
    for about, c, _, now, state, _ in _each(a, abouts, changes, by):
        if state == "different":
            found["different"].append({"about": about, "kind": c["kind"], "key": c.get("key", ""), "status": now["status"],
                                       "value": now["value"], "by": now.get("by")})
        else:
            found[state] += 1
    return found


def apply(a, abouts, changes, *, by: str, label: str = "", different: str = "leave", made=()) -> dict:
    """Do it. Returns {batch, changed, items, left}: batch is what undo() needs, or None when nothing had to change. `changed` counts answers, `items` what they are about.
    made: facts [{about, kind, value}] of new people, places or events that these changes name. They come, and go with an undo, in the same step.
    Whoever is taken off a picture also loses the name on the face there: it isn't theirs, and nothing may be learned from it."""
    if different not in ("leave", "replace", "both"):
        raise CoreError("different must be leave, replace or both.")
    with a.index.lock:
        batch, new, more, left = ids.new("batch"), [], [], 0
        for about, c, slot, _, state, slots in _each(a, abouts, changes, by):
            if state == "same":
                continue
            if state == "different" and different == "leave":
                left += 1
                continue
            fact = a.person_fact(slot, about, c["kind"], c.get("key", ""), c.get("value", True), by, bool(c.get("no")), different == "replace", c.get("note", ""))
            if fact:
                new.append({**fact, "batch": batch})
            for face, those, who in _by_face(a, slots, c["key"], shown=False) if fact and c.get("no") and c["kind"] == "person" else ():
                if fact := a.person_fact(those, about, "who", face, who, by, True, different == "replace"):
                    more.append({**fact, "batch": batch})
        if not new:
            return {"batch": None, "changed": 0, "items": 0, "left": left}
        first = [{**fact, "batch": batch} for m in made if (fact := a.person_fact([], m["about"], m["kind"], "", m["value"], by))]
        a.write([*first, *new, *more, {"about": batch, "kind": "batch", "value": {"count": len(new), "label": label}, "by": by}])
        return {"batch": batch, "changed": len(new), "items": len({f["about"] for f in new}), "left": left}


def confirm(a, picks: list[dict], *, by: str, label: str = "Confirmed suggestions") -> dict:
    """Say yes (or no, with "no": true) to many suggestions, each {about, kind, key, value}: one step to undo.
    "replace": true settles it, whatever other people said."""
    with a.index.lock:
        batch, new = ids.new("batch"), []
        for p in picks:
            slot = a._standing(p["about"]).get((p["kind"], p.get("key", "")), [])
            value = p["value"] if "value" in p else facts.answer(slot)["value"]
            fact = a.person_fact(slot, p["about"], p["kind"], p.get("key", ""), value, by, bool(p.get("no")), bool(p.get("replace")))
            if fact:
                new.append({**fact, "batch": batch})
        if not new:
            return {"batch": None, "changed": 0}
        a.write([*new, {"about": batch, "kind": "batch", "value": {"count": len(new), "label": label}, "by": by}])
        return {"batch": batch, "changed": len(new)}


def undo(a, batch: str, *, by: str) -> None:
    """The whole bulk change in one step. Later answers about the same items stay."""
    if not a.db.execute("SELECT 1 FROM batches WHERE id=? AND counts=1", (batch,)).fetchone():
        raise CoreError("That change was already undone.")
    a.write([{"about": batch, "kind": "undo", "value": True, "by": by}])


def redo(a, batch: str, *, by: str) -> None:
    undone = [f["id"] for f in facts.standing(a.index.facts_of(batch)) if f["kind"] == "undo"]
    if not undone:
        raise CoreError("That change isn't undone.")
    a.take_back(batch, undone, by=by)


def recent(a, limit: int = 20) -> list[dict]:
    """The latest bulk changes: [{batch, label, by, at, count, items, undone}]. `count` answers about `items` different photos, people and so on."""
    rows = a.db.execute("""SELECT id, label, by, at, size, counts, (SELECT coalesce(nullif(count(DISTINCT CASE WHEN length(about)=64 THEN about END), 0), count(DISTINCT about))
                           FROM facts WHERE batch=b.id AND about<>b.id) FROM batches b ORDER BY n DESC LIMIT ?""", (limit,))
    return [{"batch": b, "label": l, "by": by, "at": at, "count": size, "items": items, "undone": not counts} for b, l, by, at, size, counts, items in rows]
