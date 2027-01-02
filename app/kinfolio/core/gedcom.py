"""Family trees from GEDCOM files and from RootsMagic: bringing one in, and a newer export later.

The file itself is kept as an original. What it says is recorded as stated by the tool "gedcom", so what a person said in KinFolio always counts
above it. People get the same IDs on every copy that brings in the same file. A newer export finds everyone again by the program's own ID, by the
number in the file together with the name, or by name and year of birth; nobody loses a photo.
A file from Ancestry, or from RootsMagic with a tree that came from Ancestry, has Ancestry's own number for everybody: then that number alone counts.
Whoever a newer export leaves out is dropped, unless somebody worked on them in KinFolio: those wait for an answer, see waiting().
"""
import difflib
import json
import re
import unicodedata
from collections import Counter

from kinfolio.core import documents, edtf, facts, family, ids, rootsmagic, safe
from kinfolio.core.index import fold
from kinfolio.core.paths import CoreError

TOOL = "gedcom"
MEDIA = "rootsmagic"          # what such a file says about a picture: kept apart, so that a file without pictures leaves it alone
_ANCESTRY = re.compile(r"@I\d{9,}@")      # such long numbers are only given by Ancestry: no two people in the world have the same one
_LINE = re.compile(r"^\s*(\d+)\s+(?:(@[^@]+@)\s+)?([A-Za-z0-9_]+)(?: (.*))?$")
_MONTH = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
_MARKS = {0xE0: "\u0309", 0xE1: "\u0300", 0xE2: "\u0301", 0xE3: "\u0302", 0xE4: "\u0303", 0xE5: "\u0304", 0xE6: "\u0306", 0xE7: "\u0307", 0xE8: "\u0308", 0xE9: "\u030c",
          0xEA: "\u030a", 0xED: "\u0315", 0xEE: "\u030b", 0xEF: "\u0310", 0xF0: "\u0327", 0xF1: "\u0328", 0xF2: "\u0323"}
_LETTERS = {0xA1: "Ł", 0xA2: "Ø", 0xA3: "Đ", 0xA4: "Þ", 0xA5: "Æ", 0xA6: "Œ", 0xB1: "ł", 0xB2: "ø", 0xB3: "đ", 0xB4: "þ", 0xB5: "æ", 0xB6: "œ", 0xB8: "ı", 0xCF: "ß"}


def decode(data: bytes) -> str:
    """The text, whatever lettering the program used, also the old ANSEL."""
    if re.search(rb"1 CHAR ANSEL", data[:3000]):
        out, marks = [], ""
        for b in data:
            if b in _MARKS:
                marks += _MARKS[b]
            else:
                out.append((_LETTERS.get(b) or chr(b)) + marks)
                marks = ""
        return unicodedata.normalize("NFC", "".join(out))
    return documents.decode(data)


def records(text: str) -> list[dict]:
    """The file as nested {tag, xref, value, sub}. Lines that don't fit are left out."""
    top: list[dict] = []
    stack: list[dict] = []
    for line in re.split(r"\r\n|\r|\n", text.lstrip("\ufeff")):
        m = _LINE.match(line)
        if not m:
            continue
        level, tag, value = int(m[1]), m[3].upper(), m[4] or ""
        if tag in ("CONC", "CONT") and stack:
            del stack[level:]
            if stack:
                stack[-1]["value"] += ("\n" if tag == "CONT" else "") + value
                stack.append({"tag": tag, "xref": None, "value": "", "sub": []})
            continue
        node = {"tag": tag, "xref": m[2], "value": value.replace("@@", "@"), "sub": []}
        del stack[level:]
        (stack[-1]["sub"] if stack else top).append(node)
        stack.append(node)
    return top


def _get(node: dict | None, *path: str) -> dict | None:
    for tag in path:
        node = next((n for n in node["sub"] if n["tag"] == tag), None) if node else None
    return node


def _text(node: dict | None, *path: str) -> str:
    found = _get(node, *path)
    return " ".join(found["value"].split()) if found else ""


def _day(text: str) -> str | None:
    text = re.sub(r"^@#D(GREGORIAN|JULIAN)@ ?|\(.*?\)", "", text.strip(), flags=re.I).strip()
    m = re.fullmatch(r"(?:(?:(\d{1,2}) )?([A-Z]{3})[A-Z]* )?(\d{3,4})(?:/\d\d)?", text.upper())
    if not m or m[2] and m[2] not in _MONTH:
        return None
    value = f"{int(m[3]):04}" + (f"-{_MONTH[m[2]]:02}" if m[2] else "") + (f"-{int(m[1]):02}" if m[1] else "")
    return value if edtf.valid(value) else None


def date(text: str) -> str | None:
    """A GEDCOM date as EDTF: ABT 1902 is 1902~, BET 1900 AND 1905 is 1900/1905, BEF 1950 is ../1950. None when it can't be read."""
    text = " ".join(text.split())
    if m := re.fullmatch(r"(?:BET|FROM) (.+?) (?:AND|TO) (.+)", text, re.I):
        a, b = _day(m[1]), _day(m[2])
        return f"{a}/{b}" if a and b and edtf.valid(f"{a}/{b}") else a or b
    if m := re.fullmatch(r"(ABT|CAL|EST|INT|BEF|AFT|TO|FROM)\.? (.+)", text, re.I):
        day = _day(m[2])
        return day and {"BEF": f"../{day}", "TO": f"../{day}", "AFT": f"{day}/..", "FROM": f"{day}/..", "INT": day}.get(m[1].upper(), day + "~")
    return _day(text)


def _name(node: dict) -> dict:
    raw = " ".join(node["value"].split())
    m = re.search(r"/([^/]*)/?", raw)
    family = " ".join((_text(node, "SURN") or (m[1] if m else "")).split())
    given = _text(node, "GIVN") or " ".join(re.sub(r"/[^/]*/?", " ", raw).split())
    return {"name": " ".join(raw.replace("/", " ").split()) or " ".join(filter(None, (given, family))), "given": given, "family_name": family}


def read(data: bytes) -> dict:
    """What the file says: {people: {xref: {...}}, families: [...], source}, and from RootsMagic also media."""
    if data.startswith(rootsmagic.MARK):
        return rootsmagic.read(data)
    top = records(decode(data))
    if not top or top[0]["tag"] != "HEAD":
        raise CoreError("This doesn't look like a family tree file (GEDCOM).")
    people, families = {}, []
    for r in top:
        if r["tag"] == "INDI":
            names = [_name(n) for n in r["sub"] if n["tag"] == "NAME"] or [{"name": "", "given": "", "family_name": ""}]
            also = [n["name"] for n in names[1:]] + [_text(n, "NICK") for n in r["sub"] if n["tag"] == "NAME"]
            for n in r["sub"]:
                if n["tag"] == "NAME" and _text(n, "_MARNM"):
                    also.append(f"{names[0]['given']} {_text(n, '_MARNM')}" if " " not in _text(n, "_MARNM") else _text(n, "_MARNM").replace("/", ""))
            person = {**names[0], "also": [x for x in dict.fromkeys(also) if x and x != names[0]["name"]], "sex": _text(r, "SEX")[:1].upper(),
                      "uid": _text(r, "_UID") or _text(r, "UID")}
            for tag, field in (("BIRT", "born"), ("DEAT", "died")):
                if event := _get(r, tag):
                    person[field] = date(_text(event, "DATE"))
                    person[field + "_place"] = _text(event, "PLAC")
            notes = [n["value"].strip() for n in r["sub"] if n["tag"] == "NOTE" and not n["value"].startswith("@")]
            person["note"] = "\n\n".join(notes)
            person["pedi"] = {n["value"]: _text(n, "PEDI").lower() for n in r["sub"] if n["tag"] == "FAMC"}
            xref = r["xref"] or "@?@"
            while xref in people:  # two people with one number, or without: both are kept, the family links go to the first
                xref += "+"
            people[xref] = person
        elif r["tag"] == "FAM":
            of = lambda *tags: [n["value"] for n in r["sub"] if n["tag"] in tags]  # noqa: B023,E731
            marriage, divorce = _get(r, "MARR"), _get(r, "DIV")
            families.append({"xref": r["xref"], "partners": of("HUSB", "WIFE"), "children": of("CHIL"), "married": marriage is not None,
                             "from": date(_text(marriage, "DATE")) if marriage else None, "place": _text(marriage, "PLAC") if marriage else "",
                             "divorced": divorce is not None, "to": date(_text(divorce, "DATE")) if divorce else None})
    if not people:
        raise CoreError("There are no people in this file.")
    marks = Counter(p["uid"] for p in people.values())
    for p in people.values():
        if marks[p["uid"]] > 1:  # a mark that two people share marks nobody
            p["uid"] = ""
    return {"people": people, "families": families, "source": _text(top[0], "SOUR", "NAME") or _text(top[0], "SOUR")}


def _alike(one: str, two: str) -> bool:
    x, y = set(re.findall(r"\w+", fold(one))), set(re.findall(r"\w+", fold(two)))
    return bool(x and y) and len(x & y) >= max(1, min(len(x), len(y)) * 0.5)


def _called(a, person: str, name: str, data: dict) -> tuple[list[str], list[int]]:
    """(names, years of birth) to know somebody by in a newer file: what is shown, and what the earlier file said when a person corrected that."""
    names, years = [name], [edtf.year(data.get("born", {}).get("value"))]
    if any(data.get(k, {}).get("status") in (facts.CONFIRMED, facts.SETTLE) for k in ("name", "born")):
        slots = a._standing(person)
        said = {k: facts.answer([f for f in slots.get((k, ""), []) if f.get("tool") == TOOL])["value"] for k in ("name", "born")}
        names, years = [*names, said["name"]], [*years, edtf.year(said["born"])]
    return [n for n in dict.fromkeys(names) if n], [y for y in dict.fromkeys(years) if y]


def _find_again(a, tree: dict, into: str | None = None) -> tuple[str | None, dict[str, str]]:
    """(the tree this is a newer export of, {xref: person ID}) from what earlier files left behind."""
    known: dict[str, list[dict]] = {}
    for id_, name, data in a.db.execute("SELECT id, name, data FROM entities WHERE type='person'"):
        d = json.loads(data)
        trees = [(key[7:], v["value"]) for key, v in d.items() if key.startswith("gedcom:")]
        names, years = _called(a, id_, name, d) if trees else ([], [])
        for tree_id, v in trees:
            known.setdefault(tree_id, []).append({"id": id_, "names": names, "years": years, **v})
    best: tuple[str | None, dict[str, str]] = (None, {})
    for tree_id, those in known.items():
        if into and tree_id != into:
            continue
        uid = {k["uid"]: k for k in those if k.get("uid")}
        xref = {k["xref"]: k for k in those}
        by_name: dict[tuple, list] = {}
        for k in those:
            for name in {fold(n) for n in k["names"]}:
                for year in k["years"] or [None]:
                    by_name.setdefault((name, year), []).append(k)
        found, taken = {}, set()
        sure = {x for x in tree["people"] if _ANCESTRY.fullmatch(x)}

        def take(x, k):
            if k and k["id"] not in taken and x not in found:
                found[x] = k["id"]
                taken.add(k["id"])
        for x in tree["people"]:
            take(x, xref.get(x) if x in sure else None)
        for x, p in tree["people"].items():
            take(x, uid.get(p["uid"]) if p["uid"] else None)
        for x, p in tree["people"].items():
            k = xref.get(x)
            year = edtf.year(p.get("born"))
            if k and not (p["uid"] and k.get("uid")) and any(_alike(n, p["name"]) for n in k["names"]) and (not year or not k["years"] or any(abs(year - y) <= 2 for y in k["years"])):
                take(x, k)
        for x, p in tree["people"].items():
            same = [k for k in by_name.get((fold(p["name"]), edtf.year(p.get("born"))), []) if not (x in sure and _ANCESTRY.fullmatch(k["xref"]))]     # two numbers are two people
            take(x, same[0] if len(same) == 1 and p["name"] else None)
        if len(found) > len(best[1]) or into:
            best = (tree_id, found)
    return best if into or len(best[1]) >= max(1, 0.3 * min(len(tree["people"]), len(known.get(best[0], ())))) else (None, {})


FIELDS = ("name", "given", "family_name", "sex", "born", "born_place", "died", "died_place", "note")
KIN = ("parent", "partner", "sibling")


def own_work(a, person: str) -> dict:
    """What people did in KinFolio with somebody: {facts: [kinds], relatives: count, items: count, joined: [names]}, only what there is. Empty: everything came from a file."""
    kinds, kin = set(), set()
    for (kind, key), slot in a._standing(person).items():
        if any(not facts.is_tool(f) for f in slot):
            kin.add(key) if kind in KIN else kinds.add(kind)
    kin |= {x for x, in a.db.execute("SELECT a FROM kin WHERE b=? AND status NOT IN ('stated','probably','suggested')", (person,))}
    items = a.db.execute("SELECT count(DISTINCT item) FROM links WHERE subject=? AND status NOT IN ('stated','probably','suggested')", (person,)).fetchone()[0]
    joined = [n for n, in a.db.execute("SELECT name FROM entities WHERE root=? AND id<>root", (person,))]
    return {k: v for k, v in {"facts": sorted(kinds - {"is"}), "relatives": len(kin), "items": items, "joined": joined}.items() if v}


def _kept(a, person: str) -> bool:
    """A person said that this one stays, whatever the file says."""
    return a.answer(person, "is")["status"] == facts.CONFIRMED


def _became(a, gone: list[str], new: dict[str, dict]) -> dict[str, tuple[str, bool]]:
    """{left out: (who it probably is now, whether they also share a parent, partner or child)}: two people who were one, and were joined in the other program."""
    tree, near = family.Tree(a), {}
    for person, said in new.items():
        for kind, key in said:
            if kind in ("parent", "partner"):
                near.setdefault(person, {})[key] = 1 if kind == "parent" else 2
                near.setdefault(key, {})[person] = 2
    words = lambda t: [w for w in re.findall(r"\w+", fold(t or ""))]  # noqa: E731
    cards = {}
    for person, said in new.items():
        called = words(said.get(("name", ""), ""))
        cards[person] = (called, edtf.year(said.get(("born", ""))), said.get(("sex", "")))
    by_word: dict[str, set] = {}
    for person, (called, *_) in cards.items():
        for w in called:
            by_word.setdefault(w, set()).add(person)
    found = {}
    for x in gone:
        name, data = a.db.execute("SELECT name, data FROM entities WHERE id=?", (x,)).fetchone()
        names, years = _called(a, x, name, json.loads(data))
        ways, sex = [(words(n), y) for n in names for y in years or [None] if words(n)], (tree.people.get(x) or {}).get("sex")
        mine = {**dict.fromkeys(tree.parents.get(x, ()), 1), **dict.fromkeys(tree.partners.get(x, ()), 2), **dict.fromkeys(tree.children.get(x, ()), 2)}
        maybe = set().union(*(by_word.get(w, ()) for called, _ in ways for w in called), *(near.get(p, ()) for p in mine)) - {x, *mine}
        best = {}
        for y, (called, year) in ((y, way) for y in maybe for way in ways):
            theirs, born, their_sex = cards[y] if y in cards else ([], None, None)
            if not theirs or sex and their_sex and sex != their_sex or year and born and abs(year - born) > 5:
                continue
            shared = [n for p, n in mine.items() if p in near.get(y, ())]
            same_years = 0 if not (year and born) else 2 if abs(year - born) <= 1 else 1
            first = called[0] == theirs[0]
            if not first and same_years < 2 and 2 not in shared:        # Maria and Marie are sisters, unless more speaks for it
                continue
            if not first and difflib.SequenceMatcher(None, called[0], theirs[0]).ratio() < .6 and not (1 in (len(called[0]), len(theirs[0])) and called[0][0] == theirs[0][0]):
                continue
            shared = sum(shared)
            score = 3 * (called == theirs) + 2 + (called[-1] == theirs[-1]) + same_years + min(3, shared)
            if score >= 5 and (same_years or shared):
                best[y] = max(best.get(y, (0, 0, y)), (score, shared, y))
        best = sorted(best.values(), reverse=True)
        if best and (len(best) == 1 or best[0][:2] > best[1][:2]):      # two who fit as well: then it is nobody's guess
            found[x] = best[0][2], best[0][1] > 0
    return found


def waiting(a) -> dict:
    """What newer files left for a person to answer: {left_out: [{id, maybe, sure}], changed: [{person, kind, value, mine}]}.

    left_out: not in the newest file any more, but somebody worked on them. maybe: who they probably are now; sure: these two also share a close relative. Answer with: is (they stay), no to is (they go), or same.
    changed: the file has another answer now than a person gave. value: the file's. Answer by saying that value, or no to it."""
    found = {"left_out": [], "changed": []}
    for tree_id, in a.db.execute("SELECT id FROM entities WHERE id>='t-' AND id<'t.' AND type<>''").fetchall():
        asks = a.answer(tree_id, "asks")["value"] or {}
        for x in asks.get("left_out", ()):
            if _there(a, x) == x and not _kept(a, x):
                maybe = _there(a, asks.get("maybe", {}).get(x))
                found["left_out"].append({"id": x, "maybe": maybe if maybe != x else None, "sure": bool(maybe) and maybe != x and x in asks.get("sure", ())})
        found["changed"] += [{**c, "mine": mine} for c in asks.get("changed", ()) if (mine := _clash(a, c)) is not None]
    return found


def joined(a, pairs: list[tuple[str, str]], *, by: str) -> dict:
    """Those who were left out are these others now: [(left out, who it is)]. One step, with an undo. Photos, stories and what people said go along; what only the earlier file said
    of them doesn't: the newer one knows better."""
    with a.index.lock:
        batch, out = ids.new("batch"), []
        for x, y in pairs:
            slots, theirs = a._standing(x), a._standing(y)
            out.append(a.person_fact(slots.get(("same", ""), []), x, "same", "", y, by, replace=True))
            for kind in FIELDS[1:]:
                people = [f for f in slots.get((kind, ""), []) if not facts.is_tool(f)]
                if (said := facts.answer(people))["value"] is not None and facts.answer(theirs.get((kind, ""), []))["status"] == facts.NONE:
                    out.append(a.person_fact([], y, kind, "", said["value"], by))
            for about in (x, *(p for p, in a.db.execute("SELECT a FROM kin WHERE b=?", (x,)))):
                own = [f["id"] for (kind, key), slot in (slots if about == x else a._standing(about)).items() for f in slot
                       if f.get("tool") == TOOL and (kind not in ("is", "name") if about == x else kind in KIN and key == x)]
                if own:
                    out.append({"about": about, "kind": "take-back", "value": True, "takes_back": own, "tool": TOOL})
        out = [{**f, "batch": batch} for f in out if f]
        if not out:
            return {"batch": None, "changed": 0}
        a.write([*out, {"about": batch, "kind": "batch", "value": {"count": len(out), "label": f"{len(pairs)} the same as in the new family tree"}, "by": by}])
        return {"batch": batch, "changed": len(out)}


def _there(a, person: str | None) -> str | None:
    row = a.db.execute("SELECT e.root FROM entities e JOIN entities r ON r.id=e.root WHERE e.id=? AND r.type<>''", (person or "",)).fetchone()
    return row[0] if row else None


def _clash(a, c: dict):
    """What a person said, when the file's other answer is still open. Else None."""
    if not _there(a, c["person"]):
        return None
    people = [f for f in a._standing(c["person"]).get((c["kind"], ""), []) if not facts.is_tool(f)]
    said, same, dead = facts.answer(people), facts.plain(c["value"]), {r for f in people for r in f.get("replaces") or ()}
    if said["value"] is None or any(facts.plain(f["value"]) == same and f["id"] not in dead for f in people):     # taken over, or refused
        return None
    return said["value"]


def bring_in(a, sha: str, *, by: str, me: str | None = None, into: str | None = None, look: bool = False, data: bytes | None = None, media: list[str | None] | None = None) -> dict:
    """Read the family tree from an original that is in the archive. Use importer.add_file() first for a file from elsewhere.

    Returns {tree, newer, batch, people, families, new, changed, dropped, left_out, clashes, same_name, trees}. bulk.undo(a, batch) takes all of it back.
    dropped: [{id, name}] of an earlier export that this one leaves out. left_out: those of them who stay until somebody answers, because people worked on them; clashes: how many
    answers of the file differ from what a person said: see waiting(). same_name: there already and in the tree: maybe to be joined, see family.doubles().
    look: only tell what would happen. into: this file replaces that tree, also when few people are found again. me: never dropped without asking. trees: those it could replace.
    data: what is in the file, to look at one that isn't in the archive yet. media: for each picture and paper the file names, which item it is, or None; linked: how many were tied to somebody.
    """
    if data is None:
        original = a.original(sha)
        if not original:
            raise CoreError("That file is not in the archive.")
        with open(safe.long(original), "rb") as file:
            data = file.read()
    tree = read(data)
    with a.index.lock:
        there = [{"id": i, "name": n} for i, n in a.db.execute("SELECT id, name FROM entities WHERE type='tree' ORDER BY id")]
        if into and into not in {t["id"] for t in there}:
            raise CoreError("That family tree is not there any more.")
        tree_id, found = _find_again(a, tree, into)
        tree_id = tree_id or into
        newer = tree_id is not None
        tree_id = tree_id or ids.derived("tree", sha)
        taken = set(found.values())
        for x, p in tree["people"].items():
            if x not in found:
                parts = [tree_id, p["uid"] or x, "" if p["uid"] else fold(p["name"])]
                while (person := ids.derived("person", *parts)) in taken:  # an earlier export gave this number and name to somebody else
                    parts.append("again")
                found[x] = person
                taken.add(person)
        new_facts = _facts(tree, tree_id, found)
        before = {i for i, in a.db.execute("SELECT id FROM entities WHERE type='person'")}
        batch, out, changed, clashes = ids.new("batch"), [], set(), []
        if a.answer(tree_id, "is")["status"] == facts.NONE:
            out += [{"about": tree_id, "kind": "is", "value": "tree", "by": by}, {"about": tree_id, "kind": "name", "value": (a.item(sha) or {"name": ""})["name"], "by": by}]
        # those whom this file leaves out
        dropped, left_out, stay = [], [], set()
        for id_, root, name, data in a.db.execute("SELECT id, root, name, data FROM entities WHERE type='person'").fetchall() if newer else ():
            if f"gedcom:{tree_id}" not in json.loads(data) or id_ in new_facts:
                continue
            if _kept(a, id_):
                stay.add(id_)
            elif root == id_ and (id_ == me or own_work(a, id_)):
                stay.add(id_)
                left_out.append({"id": id_, "name": name})
            else:
                if root == id_:
                    dropped.append({"id": id_, "name": name})
                own = [f["id"] for slot in a._standing(id_).values() for f in slot if f.get("tool") == TOOL]
                out.append({"about": id_, "kind": "take-back", "value": True, "takes_back": own, "tool": TOOL})
        for person, said in new_facts.items():
            slots = a._standing(person)
            for (kind, key), value in said.items():
                slot = slots.get((kind, key), [])
                if kind in FIELDS and len(slot) and facts.plain(facts.answer([f for f in slot if f.get("tool") == TOOL])["value"]) != facts.plain(facts.tidy(value)):
                    clashes.append({"person": person, "kind": kind, "value": facts.tidy(value)})
                if fact := a.tool_fact(slot, person, kind, key, value, TOOL, None):
                    out.append(fact)
                    changed.add(person)
            for (kind, key), slot in slots.items():  # what an earlier export said and this one doesn't
                own = [f["id"] for f in slot if f.get("tool") == TOOL]
                if own and (kind, key) not in said and not (kind in KIN and key in stay):       # who stays, stays linked
                    out.append({"about": person, "kind": "take-back", "value": True, "takes_back": own, "tool": TOOL})
                    changed.add(person)
        was = a.answer(tree_id, "asks")["value"] or {}
        now = {(p, kind): facts.tidy(v) for p, said in new_facts.items() for (kind, key), v in said.items() if kind in FIELDS}
        clashes += [{k: c[k] for k in ("person", "kind", "value")} for c in was.get("changed", ()) if c not in clashes and now.get((c["person"], c["kind"])) == c["value"]]     # still not answered
        clashes = [c for c in clashes if _clash(a, c) is not None]
        maybe = _became(a, [x["id"] for x in left_out], new_facts)
        asks = {"left_out": [x["id"] for x in left_out], "maybe": {x: y for x, (y, _) in maybe.items()}, "sure": [x for x, (_, near) in maybe.items() if near], "changed": clashes}
        if (was or left_out or clashes) and (fact := a.tool_fact(a._standing(tree_id).get(("asks", ""), []), tree_id, "asks", "", asks, TOOL, None)):
            out.append(fact)
        linked = 0
        if media is not None and not look:
            more, linked = _about(a, tree["media"], media, found, {i for i, d in a.db.execute("SELECT id, data FROM entities WHERE type='person'") if f"gedcom:{tree_id}" in json.loads(d)})
            out += more
        # that this very file was brought in: a newer export goes into the tree of the older one, so the tree alone doesn't tell
        if fact := a.tool_fact(a._standing(sha).get(("searched", TOOL), []), sha, "searched", TOOL, {"found": len(tree["people"])}, TOOL, None):
            out.append(fact)
        if out and not look:
            out = [{**f, "batch": batch} for f in out]
            a.write([*out, {"about": batch, "kind": "batch", "value": {"count": len(out), "label": f"Family tree from {a.item(sha)['name']}"}, "by": by}])
        twins = []
        if not look:
            mine = {a.db.execute("SELECT root FROM entities WHERE id=?", (p,)).fetchone()[0] for p in new_facts}
            twins = [d for d in family.doubles(a) if d["keep"] in mine]     # nobody is joined without a yes
    return {"tree": tree_id, "newer": newer, "batch": batch if out and not look else None, "people": len(tree["people"]), "families": len(tree["families"]), "new": len(set(new_facts) - before),
            "changed": len(changed & before), "dropped": dropped, "left_out": left_out, "clashes": len(clashes), "same_name": twins, "trees": [t for t in there if t["id"] != tree_id], "linked": linked}


def _about(a, media: list[dict], items: list[str | None], found: dict[str, str], were: set[str]) -> tuple[list[dict], int]:
    """(what the file says about its pictures and papers, how many of them belong to somebody). The same picture can be in the file more than once: then it is about everybody together.
    A link that an earlier file gave and this one doesn't is taken back, unless a picture is missing: then nobody knows."""
    said, out = {}, []
    for m, sha in zip(media, items):
        if sha:
            s = said.setdefault(sha, {})
            s.update({("person", f"{found[x]}/about"): True for x in m["people"] if x in found})
            for kind in ("title", "date"):
                if m[kind]:
                    s.setdefault((kind, ""), m[kind])
            if m["note"] and m["note"] not in s.get(("note", ""), ""):
                s[("note", "")] = "\n\n".join(filter(None, (s.get(("note", "")), m["note"])))
    for sha, those in said.items():
        slots = a._standing(sha)
        out += [f for (kind, key), value in those.items() if (f := a.tool_fact(slots.get((kind, key), []), sha, kind, key, value, MEDIA, None))]
    if all(items):
        mine = were | set(found.values())
        for sha, in a.db.execute("SELECT DISTINCT about FROM facts WHERE kind='person' AND tool=?", (MEDIA,)).fetchall():
            own = [f["id"] for (kind, key), slot in a._standing(sha).items() if kind == "person" and key.partition("/")[0] in mine and (kind, key) not in said.get(sha, {}) for f in slot if f.get("tool") == MEDIA]
            if own:
                out.append({"about": sha, "kind": "take-back", "value": True, "takes_back": own, "tool": MEDIA})
    return out, sum(any(kind == "person" for kind, _ in those) for those in said.values())


def here(a, media: list[dict]) -> list[str | None]:
    """Which items these are, when the folder with the pictures was added before: the same name in a folder of the same name, and only one of them."""
    by_name: dict[tuple, set] = {}
    last = lambda folder: re.split(r"[\\/]", folder.strip("\\/"))[-1].casefold()  # noqa: E731
    for sha, name, folder in a.db.execute("SELECT sha, name, folder FROM items UNION SELECT about, json_extract(value,'$.name'), json_extract(value,'$.folder') FROM facts WHERE kind='found'"):
        by_name.setdefault((last(folder or ""), (name or "").casefold()), set()).add(sha)
    return [next(iter(those)) if len(those := by_name.get((last(m["folder"]), m["file"].casefold()), ())) == 1 else None for m in media]


def _facts(tree: dict, tree_id: str, found: dict[str, str]) -> dict[str, dict]:
    """Every person's answers as the file gives them: {person: {(kind, key): value}}."""
    said: dict[str, dict] = {}
    for x, p in tree["people"].items():
        s = said.setdefault(found[x], {})
        s[("is", "")] = "person"
        s[("gedcom", tree_id)] = {"xref": x, "uid": p["uid"]}
        for field in ("name", "given", "family_name", "sex", "born", "born_place", "died", "died_place", "note"):
            if p.get(field):
                s[(field, "")] = p[field]
        for other in p["also"]:
            s[("also", other)] = other
    for f in tree["families"]:
        partners = [found[x] for x in f["partners"] if x in found]
        roles = f.get("roles") or [0, 1]
        for child in f["children"]:
            if child in found:
                hows = tree["people"][child]["pedi"].get(f["xref"], "")
                for i, parent in enumerate(partners):
                    if parent == found[child]:
                        continue
                    how = hows if isinstance(hows, str) else hows[roles[i]]        # RootsMagic says it for the father and the mother apart
                    said[found[child]][("parent", parent)] = {"adopted": "adopted", "foster": "foster", "step": "step"}.get(how, "birth")
        if len(partners) == 2 and partners[0] != partners[1]:
            low, high = sorted(partners)
            value = {"kind": "married" if f["married"] or f["from"] else "divorced" if f["divorced"] else "partners", "from": f["from"], "to": f["to"], "place": f["place"], "ended": "divorced" if f["divorced"] else None}
            said[low][("partner", high)] = {k: v for k, v in value.items() if v}
    return said
