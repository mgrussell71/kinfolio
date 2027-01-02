"""The family tree: the people around someone, the list of everybody, and family tree files."""
import hashlib
import os
from pathlib import Path

from kinfolio.core import edtf, family, gedcom, importer, rootsmagic, safe, search
from kinfolio.web import CoreError, call
from kinfolio.web.importing import ALL, QUICK, a_folder, follow
from kinfolio.web.people import DATES, card, change, fact_value, learn, named, new_person, page_of, subject, text_of

MOST = 160   # people drawn at once
WHOLE = 5000   # and with the whole family
OPENED = 600   # and with relatives who were asked for one by one


def start(k) -> str | None:
    """Where the tree opens: at the one who is speaking, or else at whoever has the most family and photos around them."""
    if k.me in k.tree().people:
        return k.me
    from kinfolio.web.people import counted
    tree, n = k.tree(), counted(k)
    near = lambda p: len(tree.parents.get(p, ())) + len(tree.children.get(p, ())) + len(tree.partners.get(p, ()))  # noqa: E731
    return max(tree.people, key=lambda p: (near(p) > 1, n.get(p, 0), near(p), p), default=None)


def beside(tree, shown) -> list[tuple]:
    """Brothers and sisters in the drawing who have no parent in it to hang from: those nobody named the parents of, and those whose parents stand above the top row."""
    pairs = {(a, b) for a in shown for b in tree.sibs.get(a, ()) if b in shown and a < b}
    for parent in sorted({q for p in shown for q in tree.parents.get(p, ()) if q not in shown}):
        row = [c for c in tree.by_birth(tree.children[parent]) if c in shown]
        for a, b in zip(row, row[1:]):          # each with the next one: together one bar over all of them
            if not any(q in shown for q in set(tree.parents[a]) & set(tree.parents[b])):
                pairs.add((min(a, b), max(a, b)))
    return sorted(pairs)


@call("tree/around")
def around(k, ask):
    """The people around one person: `up` generations before, `down` after, with partners, brothers and sisters. The page draws it.
    whole: everybody who is linked to this person in any way. open: [[person, "up" | "down" | "beside"], ...], whose parents, children,
    or brothers, sisters and partners are wanted as well."""
    tree = k.tree()
    focus = k.root_of(ask["person"]) if ask.get("person") else start(k)
    if not focus and not ask.get("person"):
        return {"focus": None, "people": [], "parents": [], "partners": [], "siblings": [], "cut": False, "total": 0}
    if focus not in tree.people:
        raise CoreError("That person is not in the family.")
    up, down = min(int(ask.get("up", 2)), 8), min(int(ask.get("down", 2)), 8)
    level, waiting, cut = {focus: 0}, [], False

    def take(those, at, most=MOST) -> list[str]:
        nonlocal cut
        new = [p for p in tree.by_birth(those) if p not in level]
        cut = cut or len(level) + len(new) > most
        new = new[:max(0, most - len(level))]
        level.update(dict.fromkeys(new, at))
        return new

    whole = bool(ask.get("whole"))
    if whole:
        level = tree.everybody(focus)
        cut, level, up, down = len(level) > WHOLE, dict(list(level.items())[:WHOLE]), 0, 0
    else:
        take(tree.partners.get(focus, ()), 0)
    waiting = [focus]
    for step in range(1, up + 1):
        waiting = take([q for p in waiting for q in tree.parents.get(p, ())], -step)
    waiting = [focus]
    for step in range(1, down + 1):
        waiting = take([q for p in waiting for q in tree.children.get(p, ())], step)
        take([q for p in waiting for q in tree.partners.get(p, ())], step)
    if up:
        take(tree.siblings(focus), 0)
    if ask.get("wide") and not whole:     # the brothers and sisters of parents and grandparents too
        for p in [p for p, at in level.items() if at < 0]:
            take(tree.siblings(p), level[p])
    for person, what in [] if whole else ask.get("open") or []:       # in the order they were opened: one can stand on another
        if (p := k.root_of(person)) in level:
            if what == "up":
                take(tree.parents.get(p, ()), level[p] - 1, OPENED)
            elif what == "down":
                take(tree.children.get(p, ()), level[p] + 1, OPENED)
            else:
                take({**tree.siblings(p), **tree.partners.get(p, {})}, level[p], OPENED)
    hidden = lambda those: sum(1 for p in those if p not in level)  # noqa: E731
    people = [{**card(k, p), "level": at, "more": {"parents": hidden(tree.parents.get(p, ())), "children": hidden(tree.children.get(p, ())),
               "partners": hidden(tree.partners.get(p, ())), "siblings": hidden(tree.siblings(p))}} for p, at in level.items()]
    return {"focus": focus, "people": people, "parents": [{"child": c, "parent": p, "how": how} for c in level for p, how in tree.parents.get(c, {}).items() if p in level],
            "partners": [{"a": a, "b": b, **{n: link.get(n) for n in ("kind", "from", "to", "ended")}} for a in level for b, link in tree.partners.get(a, {}).items() if b in level and a < b],
            "siblings": [{"a": a, "b": b} for a, b in beside(tree, level)],
            "cut": cut, "whole": whole, "total": len(tree.people)}


@call("tree/alone")
def alone(k, ask):
    """Everybody who isn't linked to the family yet, 60 at a time."""
    those, (limit, offset) = k.tree().alone(), page_of(ask, 60, 300)
    return {"people": [card(k, p) for p in those[offset:offset + limit]], "total": len(those)}


@call("tree/list")
def everybody(k, ask):
    """People by name, 60 at a time, or those with the most photos first (sort: "count"). Words find any of their names."""
    limit, offset = min(int(ask.get("limit") or 60), 500), int(ask.get("offset") or 0)
    there = [p["id"] for p in search.entities(k.a, "person", str(ask.get("words") or ""), limit=100_000)] if ask.get("words") else list(k.tree().people)
    cards = k.tree().people
    if ask.get("sort") == "count":
        from kinfolio.web.people import counted
        n = counted(k)
        there.sort(key=lambda p: (-n.get(p, 0), cards[p]["name"].casefold()))
    else:
        there.sort(key=lambda p: cards[p]["name"].casefold())
    return {"people": [card(k, p) for p in there[offset:offset + limit]], "total": len(there)}


@call("tree/relation")
def relation(k, ask):
    """What two people are to each other. Without `to`: to the one who is speaking."""
    one, two = k.root_of(ask.get("to")) if ask.get("to") else k.me, k.root_of(ask.need("person"))
    if not one:
        raise CoreError("Say who you are first: then KinFolio knows what everybody is to you.")
    if not two:
        raise CoreError("That person is not in the family.")
    return family.relationship(k.a, one, two, k.tree())


# ---- family tree files -------------------------------------------------------------------------------------------------

_read: dict[str, dict] = {}     # what is in a file: it never changes, and a large one takes a second to read


def _inside(a, sha: str) -> dict:
    if sha not in _read:
        original = a.original(sha)
        if not original:
            return {"people": None, "families": None, "problem": "The file is missing on this drive."}
        try:
            with open(safe.long(original), "rb") as file:
                tree = gedcom.read(file.read())
            _read[sha] = {"people": len(tree["people"]), "families": len(tree["families"]), "problem": None}
        except CoreError as problem:       # said beside the file, so that the others are still listed
            _read[sha] = {"people": None, "families": None, "problem": str(problem)}
        except OSError as problem:
            return {"people": None, "families": None, "problem": f"The file can't be read: {problem.strerror or problem}."}
    return _read[sha]


@call("tree/files")
def tree_files(k, ask):
    """The family tree files among the items, the newest first, and when each was brought in."""
    found = k.a.db.execute("SELECT sha, name, added FROM items WHERE type='document' AND (name LIKE '%.ged' OR name LIKE '%.gedcom' OR name LIKE '%.rmtree') ORDER BY added DESC, item DESC").fetchall()
    trees = []
    for sha, name, added in found:
        brought = k.a.answer(sha, "searched", gedcom.TOOL)
        trees.append({"sha": sha, "name": name, "added": added, "brought": brought.get("at") if brought["value"] is not None else None, **_inside(k.a, sha)})
    return {"trees": trees}


@call("tree/bring")
def tree_bring(k, ask):
    a, sha, by = k.a, ask.need("sha"), k.by
    if not a.item(sha) or not a.original(sha):
        raise CoreError("That file is not in the archive.")

    me, into = k.me, ask.get("into") or None

    def bring(job):
        job.say("Reading the family tree")
        return gedcom.bring_in(a, sha, by=by, me=me, into=into, media=_here(a, sha))
    return k.jobs.add("Bringing in the family tree", bring, kind="tree", page="#tree", doing="bringing in a family tree")


@call("tree/look")
def tree_look(k, ask):
    """What tree/bring would do with this file. Nothing is changed."""
    found = gedcom.bring_in(k.a, ask.need("sha"), by=k.by, me=k.me, into=ask.get("into") or None, look=True)
    return {**found, "before": _had(k.a, found["tree"])}


def _had(a, tree: str) -> int:
    return a.db.execute("SELECT count(*) FROM entities WHERE type='person' AND data LIKE ?", (f'%"gedcom:{tree}"%',)).fetchone()[0]


def _here(a, sha: str) -> list | None:
    """The pictures of a RootsMagic file that was added with its whole folder: they are in the archive already."""
    if not a.item(sha)["name"].lower().endswith(rootsmagic.SUFFIX):
        return None
    with open(safe.long(a.original(sha)), "rb") as file:
        found = gedcom.here(a, gedcom.read(file.read())["media"])
    return found if any(found) else None


def _from_pc(ask) -> tuple[Path, bytes, dict, list]:
    """A family tree file on this PC: (where, what is in it, the tree, where each of its pictures is)."""
    path = Path(str(ask.need("path")).strip().strip('"').strip())
    if not path.is_absolute() or path.suffix.lower() not in importer.TREES:
        raise CoreError("Choose a family tree file: its name ends with .ged, .gedcom or .rmtree.")
    if not os.path.isfile(safe.long(path)):
        raise CoreError(f"There is no file {path}. Is the drive connected?")
    if rootsmagic.busy(path):
        raise CoreError("RootsMagic still has this tree open. Close RootsMagic first, then choose the file again.")
    try:
        with open(safe.long(path), "rb") as file:
            data = file.read()
    except OSError as problem:
        raise CoreError(f"KinFolio can't read that file: {problem.strerror or problem}.") from None
    tree, folder = gedcom.read(data), a_folder(ask.get("media")) if ask.get("media") else None
    return path, data, tree, rootsmagic.where(path, tree.get("media", []), folder)


@call("tree/open")
def tree_open(k, ask):
    """What tree/take would do with a family tree file on this PC. Nothing is changed, and nothing is copied yet."""
    path, data, tree, at = _from_pc(ask)
    found = gedcom.bring_in(k.a, hashlib.sha256(data).hexdigest(), by=k.by, me=k.me, into=ask.get("into") or None, look=True, data=data)
    there = {p for p in at if p}
    media = {"files": len(at), "found": sum(p is not None for p in at), "people": len({x for m in tree["media"] for x in m["people"]}), "bytes": sum(os.path.getsize(safe.long(p)) for p in there),
             "missing": [m["file"] for m, p in zip(tree["media"], at) if not p][:300]} if at else None
    return {**found, "before": _had(k.a, found["tree"]), "path": str(path), "name": path.name, "media": media}


@call("tree/take")
def tree_take(k, ask):
    """Bring in a family tree file from this PC, with the pictures and papers it names. The files come first; the tree and who they are about are written together, in one step."""
    path, _, tree, at = _from_pc(ask)
    a, by, me, into, media = k.a, k.by, k.me, ask.get("into") or None, tree.get("media", [])

    def take(job):
        report, ids_ = None, {}
        if any(at):
            try:
                ids_, report = importer.add_files(job, a, [p for p in at if p], by=by, name=f"Pictures and papers of {path.stem}", coded={p for m, p in zip(media, at) if p and m["coded"]})
            except InterruptedError:
                follow(k, QUICK)        # what was copied stays. Choosing the same file again goes on
                raise
        job.say("Bringing in the family tree")
        sha = importer.add_file(a, path, by=by)
        done = gedcom.bring_in(a, sha, by=by, me=me, into=into, media=[ids_.get(p) for p in at] if at else None)
        if report:
            follow(k, ALL)
        return {**done, "media": {"files": len(at), "added": report["added"] if report else 0, "linked": done["linked"], "missing": [m["file"] for m, p in zip(media, at) if not p][:300],
                                  "problems": report["problems"] if report else []} if at else None}
    return k.jobs.add("Bringing in the family tree", take, kind="tree", page="#add", doing="bringing in a family tree")


SAYS = {"name": "Name", "given": "First names", "family_name": "Family name", "sex": "Sex", "born": "Born", "born_place": "Born in", "died": "Died", "died_place": "Died in", "note": "Note"}


@call("tree/asks")
def tree_asks(k, ask):
    """What newer family tree files left to answer: people who aren't in the file any more, and answers that differ from a person's."""
    limit, offset = page_of(ask, 60, 300)
    found = gedcom.waiting(k.a)
    left, changed = found["left_out"], found["changed"]
    say = lambda c, v: edtf.words(v) if c["kind"] in DATES else ({"F": "woman", "M": "man"}.get(v, v) if c["kind"] == "sex" else str(v))  # noqa: E731
    return {"left_out": [{**card(k, x["id"]), "work": gedcom.own_work(k.a, x["id"]), "maybe": card(k, x["maybe"]) if x["maybe"] in k.tree().people else None} for x in left[offset:offset + limit]],
            "changed": [{"person": card(k, k.root_of(c["person"])), "about": c["person"], "kind": c["kind"], "label": SAYS[c["kind"]], "value": c["value"], "file": say(c, c["value"]), "mine": say(c, c["mine"])} for c in changed[offset:offset + limit]],
            "total": {"left_out": len(left), "sure": sum(x["sure"] for x in left), "changed": len(changed)}}


@call("tree/answer")
def tree_answer(k, ask):
    """do: join, keep or drop for somebody who was left out (`person`); mine or file for a different answer (`person` and `kind`). `all`: for everybody who waits (join: who has a match with the same close relative)."""
    do, every, found, picks = ask.need("do"), bool(ask.get("all")), gedcom.waiting(k.a), []
    if do in ("join", "keep", "drop"):
        those = [x for x in found["left_out"] if every or x["id"] == ask.need("person")]
        if do == "join":
            tree = k.tree()
            fits = lambda x, y: y and y != x and x not in tree.ancestors(y) and y not in tree.ancestors(x)  # noqa: E731
            pairs = [(x["id"], (x["maybe"] if x["sure"] else None) if every else k.root_of(ask.get("with")) or x["maybe"]) for x in those]
            pairs = [(x, y) for x, y in pairs if fits(x, y)]
            if not pairs:
                raise CoreError("These two can't be joined.")
            done = gedcom.joined(k.a, pairs, by=k.by)
            learn(k)
            return {**done, "answered": len(pairs)}
        else:
            picks = [{"about": x["id"], "kind": "is", "value": "person", "no": do == "drop", "replace": True} for x in those]
            words, count = "stay in the tree" if do == "keep" else "dropped from the tree", len(those)
    elif do in ("mine", "file"):
        those = [c for c in found["changed"] if every or (c["person"], c["kind"]) == (ask.need("person"), ask.need("kind"))]
        picks = [{"about": c["person"], "kind": c["kind"], "value": c["value"], "no": do == "mine", "replace": do == "file"} for c in those]
        words, count = "answers kept" if do == "mine" else "answers from the family tree file", len(those)
    else:
        raise CoreError("Choose join, keep, drop, mine or file.")
    if not picks:
        raise CoreError("That was answered already. Look at the page again.")
    return {**change(k, picks, f"{count} {words}"), "answered": count}


# ---- drawing links by hand ---------------------------------------------------------------------------------------------

HOWS, PARTNERS = ("birth", "adopted", "step", "foster"), ("married", "partners", "divorced")


@call("tree/link")
def tree_link(k, ask):
    """Someone who is there already, or a new person, becomes a parent, child, partner, brother or sister. Everything is checked before anything is written,
    and it is one step with one undo. `with`: the other parent, for a child of two people."""
    tree, person, as_ = k.tree(), subject(k, ask.need("person"), "person"), ask.need("as")
    if as_ not in ("parent", "child", "partner", "sibling"):
        raise CoreError("Choose parent, partner, child, or brother or sister.")
    how = ask.get("how")        # when it isn't said, what is known already stays
    if how and how not in HOWS:
        raise CoreError("Choose by birth, adopted, step or foster.")
    other, picks = (subject(k, ask["other"], "person"), []) if ask.get("other") else new_person(ask)
    if other == person:
        raise CoreError("Choose two people.")

    def parent(child: str, of: str) -> None:
        if child in tree.people and of in tree.people and child in tree.ancestors(of):
            raise CoreError("Someone can't be their own ancestor.")
        picks.append({"about": child, "kind": "parent", "key": of, "value": how or tree.parents.get(child, {}).get(of) or "birth", "replace": True})
    if as_ == "parent":
        parent(person, other)
    elif as_ == "child":
        parent(other, person)
        if ask.get("with"):
            second = subject(k, ask["with"], "person")
            if second in (person, other):
                raise CoreError("Choose somebody else as the other parent.")
            parent(other, second)
    elif as_ == "sibling":
        if parents := tree.parents.get(person):
            for one in parents:
                parent(other, one)
        else:       # nobody said who the parents are
            picks += [{"about": about, "kind": kind, "key": key, "value": value} for about, kind, key, value in family.links(k.a, tree, other, "sibling", person, None, "birth", "married")]
    else:
        known = tree.partners.get(person, {}).get(other, {})
        kind = ask.get("kind") or known.get("kind") or "married"
        if kind not in PARTNERS:
            raise CoreError("Choose married or partners.")
        said = {"kind": kind, **{n: fact_value("date", ask[n]) for n in ("from", "to") if n in ask}, **({"ended": text_of(ask, "ended", 60)} if "ended" in ask else {})}
        value = {n: v for n, v in {**known, **said}.items() if v}     # what was known, such as where they married, stays
        low, high = _written_as(k, person, other)
        picks.append({"about": low, "kind": "partner", "key": high, "value": value, "replace": True})
    name = named(k, other) or text_of(ask, "name")
    word = {"parent": "a parent", "child": "a child", "partner": "the partner", "sibling": "a brother or sister"}[as_]
    done = change(k, picks, f"{name or 'Someone'}, {word} of {named(k, person) or 'someone'}")
    return {"other": card(k, other), "batch": done["batch"]}


def _written_as(k, one: str, two: str) -> tuple[str, str]:
    """A couple is written once, about the ID that sorts first. When somebody was joined with another, it may stand under that one's ID: then it is corrected there."""
    row = k.a.db.execute("""SELECT n.a, n.b FROM kin n JOIN entities x ON x.id=n.a JOIN entities y ON y.id=n.b
                            WHERE n.link='partner' AND (x.root=? AND y.root=? OR x.root=? AND y.root=?) LIMIT 1""", (one, two, two, one)).fetchone()
    return row or tuple(sorted((one, two)))


@call("tree/unlink")
def tree_unlink(k, ask):
    person, other = subject(k, ask.need("person"), "person"), subject(k, ask.need("other"), "person")
    if other not in k.tree().parents.get(person, {}) and other not in k.tree().children.get(person, {}) and other not in k.tree().partners.get(person, {}):
        raise CoreError("These two are not parent and child, nor partners. For brothers and sisters, change their parents.")
    picks = [{"about": x, "kind": link, "key": y, "no": True, "replace": True} for x, y, link in k.a.db.execute("""SELECT n.a, n.b, n.link FROM kin n JOIN entities x ON x.id=n.a JOIN entities y ON y.id=n.b
             WHERE x.root=? AND y.root=? OR x.root=? AND y.root=?""", (person, other, other, person)).fetchall()]
    return {"batch": change(k, picks, f"{named(k, person)} and {named(k, other)} are not linked")["batch"]}
