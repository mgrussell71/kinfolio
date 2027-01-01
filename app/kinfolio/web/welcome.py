"""The welcome page: the author's words, and who you are in the family.

The words are the family's: kept by core/welcome.py as a fact about the archive itself, merged like any other answer, and shown by START HERE.html too.
"""
from kinfolio.chronicle import SHOWS
from kinfolio.core import facts, family, welcome
from kinfolio.web import Ask, CoreError, call
from kinfolio.web.basics import who_set
from kinfolio.web.people import card, fact_value, subject, text_of


def words(k) -> dict | None:
    """The author's words as an Answer of docs/DESIGN.md. None: nobody wrote any yet."""
    now = welcome.words(k.a)
    if now["starter"]:
        return None
    return {"value": now["text"], "status": now["status"], "by": now["by"], "tool": None, "sure": None, "at": now["at"], "note": "",
            "choices": [{"value": c["text"], "by": c["by"], "at": c["at"]} for c in now["choices"]]}


@call("welcome/get")
def get(k, ask):
    visit = "known" if k.who.get("by") else "looking" if k.who.get("looking") else "first"
    items = k.a.db.execute(f"SELECT count(*) FROM items i WHERE {SHOWS}").fetchone()[0]
    return {"words": words(k), "starter": welcome.STARTER, "visit": visit, "people": len(k.tree().people), "items": items}


@call("welcome/say")
def say(k, ask):
    """text: write the words. value: one of the texts that people don't agree on; that settles it, and the other stays in the history."""
    if "value" in ask:
        if ask["value"] not in [c["value"] for c in (words(k) or {}).get("choices", ())]:
            raise CoreError("That text isn't one of the choices any more. Look at the page again.")
        welcome.write(k.a, ask["value"], by=k.by, replace=True)
    else:
        if not isinstance(ask.get("text"), str):
            raise CoreError("Write something first.")
        welcome.write(k.a, ask["text"], by=k.by, replace=ask.get("replace") is True)
    return {"words": words(k)}


@call("who/add")
def add(k, ask):
    """Somebody who isn't in the tree adds themselves: the person and their place in the family are one step with one undo, and from now on it is them who speaks."""
    name = text_of(ask, "name", 60)
    if not name:
        raise CoreError("Type your name.")
    more = {n: fact_value(n, ask.get(n)) for n in ("sex", "born")}
    other = subject(k, ask["other"], "person") if ask.get("other") else None
    if other and not ask.get("as"):
        raise CoreError("Choose how you are related: child, partner, parent, or brother or sister.")
    done = family.add_person(k.a, name, ask.get("as") if other else None, other, by=name, **more)
    now = who_set(k, Ask(by=name, me=done["person"]))
    return {"by": now["by"], "me": now["me"], "person": card(k, done["person"]), "batch": done["batch"]}


@call("who/same")
def same(k, ask):
    """Others in the tree who may be the one who is speaking, such as after a family tree file came in. Nothing is joined without a yes."""
    me = k.me
    if not me:
        return {"same": []}
    found = k.keep(("same", me), lambda: family.doubles(k.a, me) or _alone(k, me))
    return {"same": [{**card(k, d["extra"] if d["keep"] == me else d["keep"]), "why": d["why"], "keep": d["keep"], "extra": d["extra"]} for d in found]}


def _alone(k, me) -> list[dict]:
    """Whoever began an empty archive as "Elena" has nobody around them. When the family tree comes in later, an Elena in it may be them; doubles() wants more than one word."""
    tree = k.tree()
    if me not in tree.people or tree.parents.get(me) or tree.children.get(me) or tree.partners.get(me) or tree.linked(me) - {me} or len(tree.people[me]["name"].split()) > 1:
        return []
    first = lambda p: (str(tree.people[p].get("given") or tree.people[p]["name"]).split() or [""])[0].casefold()  # noqa: E731
    those = [p for p in tree.by_birth(tree.people) if p != me and first(p) == first(me) and not tree.people[p].get("died") and not family._refused(k.a, me, p)]
    return [{"keep": p, "extra": me, "why": "the same first name, and nobody is linked to you yet"} for p in those[-6:]]


@call("who/different")
def different(k, ask):
    """That is somebody else: it isn't offered again."""
    if not (me := k.me):
        raise CoreError("Say who you are first.")
    family.not_the_same(k.a, me, subject(k, ask.need("person"), "person"), by=k.by)
