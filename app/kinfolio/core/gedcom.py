"""Family trees from GEDCOM files: bringing one in, and a newer export later.

The file itself is kept as an original. What it says is recorded as stated by the tool "gedcom", so what a person said in KinFolio always counts
above it. People get the same IDs on every copy that brings in the same file. A newer export finds everyone again by the program's own ID, by the
number in the file together with the name, or by name and year of birth; nobody loses a photo.
"""
import json
import re
import unicodedata
from collections import Counter

from kinfolio.core import documents, edtf, facts, family, ids, safe
from kinfolio.core.index import fold
from kinfolio.core.paths import CoreError

TOOL = "gedcom"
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
    """What the file says: {people: {xref: {...}}, families: [...], source}."""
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


def _find_again(a, tree: dict) -> tuple[str | None, dict[str, str]]:
    """(the tree this is a newer export of, {xref: person ID}) from what earlier files left behind."""
    known: dict[str, list[dict]] = {}
    for id_, name, data in a.db.execute("SELECT id, name, data FROM entities WHERE type='person'"):
        d = json.loads(data)
        for key, v in d.items():
            if key.startswith("gedcom:"):
                known.setdefault(key[7:], []).append({"id": id_, "name": name, "year": edtf.year(d.get("born", {}).get("value")), **v["value"]})
    best: tuple[str | None, dict[str, str]] = (None, {})
    for tree_id, those in known.items():
        uid = {k["uid"]: k for k in those if k.get("uid")}
        xref = {k["xref"]: k for k in those}
        by_name: dict[tuple, list] = {}
        for k in those:
            by_name.setdefault((fold(k["name"]), k["year"]), []).append(k)
        found, taken = {}, set()

        def take(x, k):
            if k and k["id"] not in taken and x not in found:
                found[x] = k["id"]
                taken.add(k["id"])
        for x, p in tree["people"].items():
            take(x, uid.get(p["uid"]) if p["uid"] else None)
        for x, p in tree["people"].items():
            k = xref.get(x)
            year = edtf.year(p.get("born"))
            if k and not (p["uid"] and k.get("uid")) and (_alike(k["name"], p["name"]) and (not year or not k["year"] or abs(year - k["year"]) <= 2)):
                take(x, k)
        for x, p in tree["people"].items():
            same = by_name.get((fold(p["name"]), edtf.year(p.get("born"))), [])
            take(x, same[0] if len(same) == 1 and p["name"] else None)
        if len(found) > len(best[1]):
            best = (tree_id, found)
    return best if len(best[1]) >= max(1, 0.3 * min(len(tree["people"]), len(known.get(best[0], ())))) else (None, {})


def bring_in(a, sha: str, *, by: str) -> dict:
    """Read the family tree from an original that is in the archive. Use importer.add_file() first for a file from elsewhere.

    Returns {tree, batch, people, new, changed, no_longer, same_name}. bulk.undo(a, batch) takes all of it back.
    no_longer: people of an earlier export that this one leaves out (they stay). same_name: there already and in the tree: maybe to be joined, see family.doubles().
    """
    original = a.original(sha)
    if not original:
        raise CoreError("That file is not in the archive.")
    with open(safe.long(original), "rb") as file:
        tree = read(file.read())
    with a.index.lock:
        tree_id, found = _find_again(a, tree)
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
        batch, out, changed = ids.new("batch"), [], set()
        if a.answer(tree_id, "is")["status"] == facts.NONE:
            out += [{"about": tree_id, "kind": "is", "value": "tree", "by": by}, {"about": tree_id, "kind": "name", "value": a.item(sha)["name"], "by": by}]
        for person, said in new_facts.items():
            slots = a._standing(person)
            for (kind, key), value in said.items():
                if fact := a.tool_fact(slots.get((kind, key), []), person, kind, key, value, TOOL, None):
                    out.append(fact)
                    changed.add(person)
            for (kind, key), slot in slots.items():  # what an earlier export said and this one doesn't
                own = [f["id"] for f in slot if f.get("tool") == TOOL]
                if own and (kind, key) not in said:
                    out.append({"about": person, "kind": "take-back", "value": True, "takes_back": own, "tool": TOOL})
                    changed.add(person)
        # that this very file was brought in: a newer export goes into the tree of the older one, so the tree alone doesn't tell
        if fact := a.tool_fact(a._standing(sha).get(("searched", TOOL), []), sha, "searched", TOOL, {"found": len(tree["people"])}, TOOL, None):
            out.append(fact)
        gone = []
        if newer:
            for id_, name, data in a.db.execute("SELECT id, name, data FROM entities WHERE type='person'"):
                if f"gedcom:{tree_id}" in json.loads(data) and id_ not in new_facts:
                    gone.append({"id": id_, "name": name})
        if out:
            out = [{**f, "batch": batch} for f in out]
            a.write([*out, {"about": batch, "kind": "batch", "value": {"count": len(out), "label": f"Family tree from {a.item(sha)['name']}"}, "by": by}])
        mine = {a.db.execute("SELECT root FROM entities WHERE id=?", (p,)).fetchone()[0] for p in new_facts}
        twins = [d for d in family.doubles(a) if d["keep"] in mine]     # nobody is joined without a yes
    return {"tree": tree_id, "newer": newer, "batch": batch if out else None, "people": len(tree["people"]), "families": len(tree["families"]), "new": len(set(new_facts) - before),
            "changed": len(changed & before), "no_longer": gone, "same_name": twins}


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
        for child in f["children"]:
            if child in found:
                how = tree["people"][child]["pedi"].get(f["xref"], "")
                for parent in partners:
                    if parent == found[child]:
                        continue
                    said[found[child]][("parent", parent)] = {"adopted": "adopted", "foster": "foster", "step": "step"}.get(how, "birth")
        if len(partners) == 2 and partners[0] != partners[1]:
            low, high = sorted(partners)
            value = {"kind": "married" if f["married"] or f["from"] else "divorced" if f["divorced"] else "partners", "from": f["from"], "to": f["to"], "place": f["place"], "ended": "divorced" if f["divorced"] else None}
            said[low][("partner", high)] = {k: v for k, v in value.items() if v}
    return said
