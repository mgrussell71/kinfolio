"""The family: who is whose parent, child and partner, and what any two people are to each other.

    link_parent(a, child, parent, by="Ruth");  link_partner(a, one, two, by="Ruth");  link_sibling(a, one, two, by="Ruth")
    add_person(a, "Kit Marsh", "child", elena, by="Ruth")      # somebody new, never without a place in the family
    doubles(a)                                                  # who may be in it twice, to be asked about and joined
    relationship(a, me, other)  ->  {"word": "great-aunt", "sentence": "Ida Vale is your great-aunt", "path": [...]}
"""
import json
import re
from collections import deque

from kinfolio.core import edtf, ids
from kinfolio.core.index import fold
from kinfolio.core.paths import CoreError


class Tree:
    """All family links at once, for drawing a tree or asking many questions. It is small, also for thousands of people."""

    def __init__(self, a):
        self.people, root, self._ways = {}, {}, (None, {})
        for id_, root_, name, type_, data in a.db.execute("SELECT id, root, name, type, data FROM entities WHERE id>='p-' AND id<'p.'"):
            root[id_] = root_
            if id_ == root_ and type_:
                d = json.loads(data)
                self.people[id_] = {"id": id_, "name": name, **{k: d[k]["value"] for k in ("sex", "born", "died", "family_name", "given", "outside") if k in d}}
        self.parents: dict[str, dict[str, str]] = {}
        self.children: dict[str, dict[str, str]] = {}
        self.partners: dict[str, dict[str, dict]] = {}
        self.sibs: dict[str, set[str]] = {}         # brothers and sisters of whom nobody said who the parents are: linked to each other
        for one, two, link, how, status in a.db.execute("SELECT a, b, link, how, status FROM kin WHERE status<>'suggested'"):
            one, two = root.get(one, one), root.get(two, two)
            if one == two or one not in self.people or two not in self.people:
                continue
            if link == "parent":
                self.parents.setdefault(one, {})[two] = how
                self.children.setdefault(two, {})[one] = how
            elif link == "sibling":
                self.sibs.setdefault(one, set()).add(two)
                self.sibs.setdefault(two, set()).add(one)
            else:
                value = json.loads(how) if how.startswith("{") else {"kind": how}
                self.partners.setdefault(one, {})[two] = self.partners.setdefault(two, {})[one] = value

    def by_birth(self, them) -> list[str]:
        return sorted(them, key=lambda p: (edtf.span(b)[0] if edtf.valid(b := self.people[p].get("born")) else 99999999, self.people[p]["name"]))

    def siblings(self, person: str) -> dict[str, str]:
        """{person: "full" or "half"}: those with a shared parent, and those who are linked as brother or sister."""
        mine, found = set(self.parents.get(person, ())), dict.fromkeys(self.linked(person) - {person}, "full")
        for parent in mine:
            for other in self.children.get(parent, ()):
                if other != person:
                    theirs = set(self.parents.get(other, ()))
                    found[other] = "full" if mine == theirs or len(mine & theirs) > 1 or len(mine) < 2 or len(theirs) < 2 else "half"
        return found

    def linked(self, person: str) -> set[str]:
        """Everybody who is linked with this person as brother or sister, also through another one, with the person: a set of one when nobody is."""
        return set(self._reach(person, self.sibs))

    def alone(self) -> list[str]:
        """Those without any family link, of whom nobody said that they are no family: by name. In a tree of one there is nobody to link to."""
        those = [p for p, about in self.people.items() if not (self.parents.get(p) or self.children.get(p) or self.partners.get(p) or self.sibs.get(p) or about.get("outside"))]
        return sorted(those, key=lambda p: (str(self.people[p]["name"] or "").casefold(), p)) if len(self.people) > 1 else []

    def around(self, person: str) -> dict:
        """The people next to someone, for a page about them: {parents, partners, children, siblings}, each [{id, name, born, died, how}]."""
        def show(them, how):
            return [{**self.people[p], "how": how(p)} for p in self.by_birth(them)]
        if person not in self.people:
            raise CoreError("That person is not in the family.")
        siblings = self.siblings(person)
        return {"parents": show(self.parents.get(person, ()), lambda p: self.parents[person][p]), "partners": show(self.partners.get(person, ()), lambda p: self.partners[person][p]),
                "children": show(self.children.get(person, ()), lambda p: self.children[person][p]), "siblings": show(siblings, siblings.get)}

    def ancestors(self, person: str) -> dict[str, int]:
        """{person: steps up}, with the person at 0."""
        return self._reach(person, self.parents)

    def descendants(self, person: str) -> dict[str, int]:
        return self._reach(person, self.children)

    @staticmethod
    def _reach(person: str, links: dict) -> dict[str, int]:
        found, waiting = {person: 0}, deque([person])
        while waiting:
            at = waiting.popleft()
            for other in links.get(at, ()):
                if other not in found:
                    found[other] = found[at] + 1
                    waiting.append(other)
        return found

    def blood(self, one: str, two: str) -> tuple[int, int] | None:
        """(steps up from one, steps down to two) through the nearest shared ancestor."""
        up, down = self._above(one), self._above(two)
        shared = [(up[p] + down[p], abs(up[p] - down[p]), up[p], down[p]) for p in up.keys() & down.keys()]
        return min(shared)[2:] if shared else None

    def _above(self, person: str) -> dict[str, int]:
        """The ancestors, and above those who are linked as brothers and sisters their parents that nobody knows: so an uncle is an uncle all the same."""
        found = self.ancestors(person)
        for p, steps in list(found.items()):
            if p in self.sibs:
                key = f"above {min(self.linked(p))}"
                found[key] = min(steps + 1, found.get(key, steps + 1))
        return found

    def path(self, one: str, two: str) -> list[str]:
        """The shortest way from one to the other through parents, children and partners."""
        ways = self._ways       # another thread may put others there
        if ways[0] != one:        # all ways from one person at once: a whole family asks for them one by one
            before, waiting = {one: None}, deque([one])
            while waiting:
                at = waiting.popleft()
                for links in (self.parents, self.children, self.partners, self.sibs):
                    for other in links.get(at, ()):
                        if other not in before:
                            before[other] = at
                            waiting.append(other)
            ways = self._ways = (one, before)
        before, way = ways[1], [two]
        if two not in before:
            return []
        while before[way[-1]]:
            way.append(before[way[-1]])
        return way[::-1]

    def everybody(self, person: str) -> dict[str, int]:
        """{person: generation} of all who are linked to this person in any way, the nearest first. Parents are one generation less."""
        found, waiting = {person: 0}, deque([person])
        while waiting:
            at = waiting.popleft()
            for links, step in ((self.partners, 0), (self.sibs, 0), (self.parents, -1), (self.children, 1)):
                for other in self.by_birth(links.get(at, ())):
                    if other not in found:
                        found[other] = found[at] + step
                        waiting.append(other)
        return found


def _pick(sex, she: str, he: str, they: str) -> str:
    return {"F": she, "M": he}.get(sex, they)


def _greats(times: int) -> str:
    """Once it is written out; from two on they are counted, so that it stays short: "2x great-"."""
    return "" if times <= 0 else "great-" if times == 1 else f"{times}x great-"


def _great(steps: int, word: str) -> str:
    """steps 0: the word itself; 1: grand...; 2: great-grand...; 3: 2x great-grand..."""
    return word if steps <= 0 else _greats(steps - 1) + "grand" + word


def _word(tree: Tree, one: str, two: str, up: int, down: int) -> str:
    sex = tree.people[two].get("sex")
    if up == down == 0:
        return "the same person"
    if down == 0:
        how = tree.parents[one].get(two, "birth") if up == 1 else "birth"
        return ("" if how == "birth" else f"{how} ") + _great(up - 1, _pick(sex, "mother", "father", "parent"))
    if up == 0:
        how = tree.children[one].get(two, "birth") if down == 1 else "birth"
        return ("" if how == "birth" else f"{how} ") + _great(down - 1, _pick(sex, "daughter", "son", "child"))
    if up == down == 1:
        return ("half-" if tree.siblings(one).get(two) == "half" else "") + _pick(sex, "sister", "brother", "sibling")
    if down == 1:
        return _greats(up - 2) + _pick(sex, "aunt", "uncle", "aunt or uncle")
    if up == 1:
        return _greats(down - 2) + _pick(sex, "niece", "nephew", "niece or nephew")
    degree, removed = min(up, down) - 1, abs(up - down)
    word = f"{ {1: 'first', 2: 'second', 3: 'third', 4: 'fourth', 5: 'fifth'}.get(degree, f'{degree}th')} cousin"
    return word + ({0: "", 1: " once removed", 2: " twice removed"}.get(removed, f" {removed} times removed"))


def relationship(a, me: str, other: str, tree: Tree | None = None) -> dict:
    """What `other` is to `me`: {word, sentence, path: [{id, name}], blood}. word is None when nothing connects them."""
    tree = tree or Tree(a)
    root = dict(a.db.execute("SELECT id, root FROM entities WHERE id IN (?,?)", (me, other)))
    me, other = root.get(me, me), root.get(other, other)
    if me not in tree.people or other not in tree.people:
        raise CoreError("That person is not in the family.")
    word, blood = None, tree.blood(me, other)
    sex = tree.people[other].get("sex")
    if blood:
        word = _word(tree, me, other, *blood)
    elif other in tree.partners.get(me, ()):
        link = tree.partners[me][other]
        word = _pick(sex, "wife", "husband", "partner") if link.get("kind") == "married" else "partner"
        word = f"former {word}" if link.get("ended") or link.get("kind") == "divorced" else word
    else:
        mine = [(b, p) for p in tree.partners.get(me, ()) if (b := tree.blood(p, other))]      # my partner's family
        theirs = [(b, p) for p in tree.partners.get(other, ()) if (b := tree.blood(me, p))]    # who married into mine
        mine.sort(key=lambda x: sum(x[0]))
        theirs.sort(key=lambda x: sum(x[0]))
        if theirs and (not mine or sum(theirs[0][0]) <= sum(mine[0][0])):
            (up, down), partner = theirs[0]
            if (up, down) == (1, 1):
                word = _pick(sex, "sister", "brother", "sibling") + "-in-law"
            elif (up, down) == (0, 1):
                word = _pick(sex, "daughter", "son", "child") + "-in-law"
            elif down == 0 and up == 1:
                word = "step" + _pick(sex, "mother", "father", "parent")
            elif down == 1 and up >= 2:
                word = _word(tree, me, other, up, down) + " by marriage"
            else:
                word = f"{_pick(sex, 'wife', 'husband', 'partner')} of your {_word(tree, me, partner, up, down)}"
        elif mine:
            (up, down), partner = mine[0]
            if (up, down) == (1, 0):
                word = _pick(sex, "mother", "father", "parent") + "-in-law"
            elif (up, down) == (1, 1):
                word = _pick(sex, "sister", "brother", "sibling") + "-in-law"
            elif (up, down) == (0, 1):
                word = "step" + _pick(sex, "daughter", "son", "child")
            else:
                word = f"{_word(tree, partner, other, up, down)} of your {_pick(tree.people[partner].get('sex'), 'wife', 'husband', 'partner')}"
    path = tree.path(me, other)
    name = tree.people[other]["name"] or "This person"
    if word == "the same person":
        sentence = f"{name} is you"
    elif word:
        sentence = f"{name} is " + (word if " of your " in word and word.split(" ")[0] in ("wife", "husband", "partner") else f"your {word}" if " of your " not in word else f"the {word}")
        sentence = sentence.replace(" is wife", " is the wife").replace(" is husband", " is the husband").replace(" is partner of", " is the partner of")
    elif path:
        sentence = f"{name} is family through {', '.join(tree.people[p]['name'] or '?' for p in path[1:-1])}"
    else:
        sentence = f"KinFolio doesn't know yet how {name} is related to you"
    return {"word": word, "sentence": sentence, "blood": bool(blood), "path": [{"id": p, "name": tree.people[p]["name"]} for p in path]}


def link_parent(a, child: str, parent: str, *, by: str, how: str = "birth") -> None:
    """how: birth, adopted, step or foster."""
    if child == parent or child in Tree(a).ancestors(parent):
        raise CoreError("Someone can't be their own ancestor.")
    a.say(child, "parent", how, key=parent, by=by)


def link_partner(a, one: str, two: str, *, by: str, kind: str = "married", start: str | None = None, end: str | None = None, ended: str | None = None) -> None:
    """kind: married or partners. start and end are EDTF dates. ended: divorced, or another word."""
    if one == two:
        raise CoreError("Choose two people.")
    low, high = sorted((one, two))
    a.say(low, "partner", {k: v for k, v in {"kind": kind, "from": start, "to": end, "ended": ended}.items() if v}, key=high, by=by)


def link_sibling(a, one: str, two: str, *, by: str) -> dict:
    """These two are brother or sister. When the parents of one are known, the other gets the same ones; or else the two are linked to each other. {"batch"}"""
    return relate(a, one, "sibling", two, by=by)


AS = {"child": "a child", "parent": "a parent", "partner": "the partner", "sibling": "a brother or sister"}


def links(a, tree: Tree, person: str, as_: str, to: str, other: str | None, how: str, kind: str) -> list[tuple]:
    """What has to be said to make `person` this of `to`: [(about, kind, key, value)]. Everything is checked before anything is written."""
    if as_ not in AS:
        raise CoreError("Choose child, parent, partner, or brother or sister.")
    if how not in ("birth", "adopted", "step", "foster"):
        raise CoreError("Choose by birth, adopted, step or foster.")
    if kind not in ("married", "partners", "divorced"):
        raise CoreError("Choose married or partners.")
    if person in (to, other) or to == other:
        raise CoreError("Choose two people.")

    def parent(child, of):
        if child in tree.people and of in tree.people and child in tree.ancestors(of):
            raise CoreError("Someone can't be their own ancestor.")
        return child, "parent", of, how
    if as_ == "child":
        return [parent(person, to), *([parent(person, other)] if other else [])]
    if as_ == "parent":
        return [parent(to, person)]
    low, high = sorted((person, to))
    if as_ == "partner":
        return [(low, "partner", high, {"kind": kind})]
    mine, theirs = tree.parents.get(person, {}), tree.parents.get(to, {})
    if mine and theirs:
        if set(mine) & set(theirs):
            return []       # they are already
        return [(low, "sibling", high, "sibling")]     # which parents they share, nobody said
    if theirs or mine:
        child, those = (person, theirs) if theirs else (to, mine)
        return [parent(child, p) for p in those]
    return [(low, "sibling", high, "sibling")]


def _whom(a, tree: Tree, id_: str) -> str:
    row = a.db.execute("SELECT root FROM entities WHERE id=?", (id_,)).fetchone()
    if not row or row[0] not in tree.people:
        raise CoreError("That person is not in the family.")
    return row[0]


def relate(a, person: str, as_: str, to: str, *, by: str, other: str | None = None, how: str = "birth", kind: str = "married") -> dict:
    """`person` is the child, parent, partner or sibling (as_) of `to`. Both are there already. One step with one undo: {"batch"}, None when it was known.
    other: the second parent of a child. how: birth, adopted, step, foster. kind: married or partners."""
    with a.index.lock:
        tree = Tree(a)
        person, to, other = _whom(a, tree, person), _whom(a, tree, to), _whom(a, tree, other) if other else None
        new = []
        for about, link, key, value in links(a, tree, person, as_, to, other, how, kind):
            if fact := a.person_fact(a._standing(about).get((link, key), []), about, link, key, value, by):
                new.append(fact)
        return {"batch": _together(a, new, f"{tree.people[person]['name'] or 'Someone'}, {AS[as_]} of {tree.people[to]['name'] or 'someone'}", by)}


def add_person(a, name: str, as_: str | None = None, to: str | None = None, *, by: str, other: str | None = None, how: str = "birth", kind: str = "married", **more) -> dict:
    """Somebody new, with their place in the family: the child, parent, partner or sibling (as_) of `to`. Returns {"person", "batch"}.

    The person and the link are one step with one undo, so nobody is left floating. Only the very first person needs no relation.
    more: born, sex, given, family_name, note... The facts are a person's: no family tree file can take them away, and when a later one has this person too,
    doubles() finds the two and a.join(extra, keep) makes them one."""
    name = " ".join(str(name or "").split())
    if not name:
        raise CoreError("Type a name.")
    with a.index.lock:
        tree = Tree(a)
        if tree.people and not (as_ and to):
            raise CoreError("Choose whose child, parent, partner, brother or sister this is, so that everybody has a place in the family.")
        person = ids.new("person")
        said = [(person, k, "", v) for k, v in {"name": name, **more}.items() if v not in (None, "")]
        text = name
        if as_ and to:
            to, other = _whom(a, tree, to), _whom(a, tree, other) if other else None
            said += links(a, tree, person, as_, to, other, how, kind)
            text = f"{name}, {AS[as_]} of {tree.people[to]['name'] or 'someone'}"
        said.append((person, "is", "", "person"))       # last: what makes somebody exist comes after what is known about them
        new = [a.person_fact([], about, k, key, value, by) for about, k, key, value in said]
        return {"person": person, "batch": _together(a, new, text, by)}


def _together(a, new: list[dict], label: str, by: str) -> str | None:
    if not new:
        return None
    batch = ids.new("batch")
    a.write([*({**f, "batch": batch} for f in new), {"about": batch, "kind": "batch", "value": {"count": len(new), "label": label}, "by": by.strip()}])
    return batch


# ---- the same person twice --------------------------------------------------------------------------------------------------

def _words(name) -> frozenset:
    return frozenset(re.findall(r"\w+", fold(name)))


def doubles(a, person: str | None = None) -> list[dict]:
    """Who may be in the family twice: added by hand on two drives, or by hand and later by a family tree file. [{keep, extra, name, other, why, sure}], the surest first.

    It only offers; a person decides, with a.join(extra, keep, by=...) or not_the_same(a, extra, keep, by=...). keep: the one from a family tree file, or with the most around them.
    A name alone is enough only when nothing speaks against it. person: only the offers about this one.
    """
    tree, cards = Tree(a), {}
    names: dict[frozenset, set[str]] = {}
    for id_, name, data in a.db.execute("SELECT id, name, data FROM entities WHERE type='person' AND root=id"):
        d = json.loads(data)
        value = lambda k: d.get(k, {}).get("value")  # noqa: B023,E731
        given = str(value("given") or "").split()
        called = {name, *(k[5:] for k in d if k.startswith("also:")), *([f"{given[0]} {value('family_name')}"] if given and value("family_name") else [])}
        if len(parts := name.split()) > 2:          # without the middle names
            called.add(f"{parts[0]} {parts[-1]}")
        for p in tree.partners.get(id_, ()):        # a married name, when only the other one is written down
            if (family := str(tree.people[p].get("family_name") or (tree.people[p]["name"].split() or [""])[-1])) and _words(name):
                called.add(f"{(given or name.split())[0]} {family}")
        cards[id_] = {"name": name, "names": {w for c in called if (w := _words(c))}, "born": edtf.span(value("born")) if edtf.valid(value("born")) else None, "sex": value("sex"),
                      "trees": {k for k in d if k.startswith("gedcom:")}, "near": {*tree.parents.get(id_, ()), *tree.children.get(id_, ()), *tree.partners.get(id_, ())}}
        for words in cards[id_]["names"]:
            names.setdefault(words, set()).add(id_)
    count = lambda p: a.db.execute("SELECT count(*) FROM links WHERE subject=?", (p,)).fetchone()[0]  # noqa: E731
    only = a.db.execute("SELECT root FROM entities WHERE id=?", (person,)).fetchone() if person else None
    pairs = {tuple(sorted((x, y))) for those in names.values() if 1 < len(those) <= 40 for x in those for y in those if x != y}
    found = []
    for x, y in sorted(pairs):
        one, two = cards[x], cards[y]
        if person and (not only or only[0] not in (x, y)):
            continue
        if y in one["near"] or one["trees"] & two["trees"]:     # a father and a son with one name, or two people in one family tree file
            continue
        if one["sex"] and two["sex"] and one["sex"] != two["sex"] and {one["sex"], two["sex"]} <= {"F", "M"}:
            continue
        born, fits = (one["born"], two["born"]), None
        if all(born):
            gap = max(born[0][0], born[1][0]) // 10000 - min(born[0][1], born[1][1]) // 10000       # years between the two, when they don't overlap
            if gap > 2:
                continue
            fits = gap <= 0
        around = lambda c: {w for p in c["near"] for w in cards[p]["names"] if len(w) > 1}  # noqa: E731
        shared = one["near"] & two["near"] or around(one) & around(two)
        whole = any(len(w) > 1 for w in one["names"] & two["names"])
        if not whole and not shared:      # one word, such as Ida, says too little
            continue
        if one["trees"] and two["trees"] and not (fits or shared):     # two files are full of people with one name
            continue
        if _refused(a, x, y):
            continue
        keep, extra = sorted((x, y), key=lambda p: (not cards[p]["trees"], -len(cards[p]["near"]), -count(p), p))
        why = [w for w in ("the same name", "the years of birth fit" if fits else "", "with the same family" if shared else "") if w]
        found.append({"keep": keep, "extra": extra, "name": cards[extra]["name"], "other": cards[keep]["name"], "why": ", ".join(why), "sure": round(.5 + .2 * bool(fits) + .25 * bool(shared), 2)})
    return sorted(found, key=lambda d: (-d["sure"], fold(d["name"]), d["keep"]))


def _refused(a, x: str, y: str) -> bool:
    """Whether somebody said that these two are not the same, also under the ID of somebody who was joined with them."""
    same = lambda p: [i for i, in a.db.execute("SELECT id FROM entities WHERE root=?", (p,))]  # noqa: E731
    mine, theirs = same(x), same(y)
    return any(f.get("no") and f["value"] in there for here, there in ((mine, theirs), (theirs, mine)) for i in here for f in a._standing(i).get(("same", ""), ()))


def not_the_same(a, extra: str, keep: str, *, by: str) -> None:
    """These two only look the same: doubles() doesn't offer them again."""
    if ids.type_of(extra) != "person" or ids.type_of(keep) != "person" or extra == keep:
        raise CoreError("Choose two people.")
    a.say(extra, "same", keep, by=by, no=True)


def unlink(a, one: str, two: str, *, by: str) -> None:
    """These two are not parent and child, nor partners, nor linked as brother and sister, after all."""
    same = lambda x: [i for i, in a.db.execute("SELECT id FROM entities WHERE root=(SELECT root FROM entities WHERE id=?)", (x,))] or [x]  # noqa: E731  also under the ID of someone they were joined with
    for x, y in [p for q in same(one) for r in same(two) for p in ((q, r), (r, q))]:
        for kind in ("parent", "partner", "sibling"):
            now = a.answer(x, kind, y)
            if now["value"] is not None:
                a.say(x, kind, now["value"], key=y, by=by, no=True, replace=True)
