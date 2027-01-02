"""Family trees from RootsMagic (.rmtree): the people, and the list of pictures and papers that belong to them.

Such a file is an SQLite database. It is read from memory, so the file itself is never touched. read() gives the same answer as gedcom.read(), and `media` as well.
A tree that came from Ancestry keeps Ancestry's own number for everybody: people are known by that, just as in a file from Ancestry itself.
"""
import os
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from kinfolio.core import edtf, safe
from kinfolio.core.paths import CoreError

MARK = b"SQLite format 3\0"
SUFFIX = ".rmtree"
PERSON, FAMILY, EVENT, CITATION, NAME = 0, 1, 2, 4, 7       # who or what owns something
HOW = {1: "adopted", 2: "step", 3: "foster"}


def _open(data: bytes) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    try:
        if data[18:20] == b"\2\2":       # its changes are kept in a second file while it is open: not possible in memory
            data = data[:18] + b"\1\1" + data[20:]
        db.deserialize(data)
        db.execute("PRAGMA trusted_schema=OFF")
        db.create_collation("RMNOCASE", lambda x, y: (x.lower() > y.lower()) - (x.lower() < y.lower()))
        db.text_factory = lambda b: b.decode("utf-8", "replace")
        tables = {n for n, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"PersonTable", "NameTable", "FamilyTable", "ChildTable", "EventTable"} <= tables:
            raise CoreError("This doesn't look like a family tree from RootsMagic.")
        return db
    except (sqlite3.Error, OverflowError):
        db.close()
        raise CoreError("This RootsMagic file is damaged, or it is from a version KinFolio doesn't know.") from None
    except CoreError:
        db.close()
        raise


def date(text: str | None) -> str | None:
    """RootsMagic's date as EDTF. D.+19580000..+00000000.. is 1958; an A after the day is "about"; the second letter says before, after or between."""
    text = text or ""
    if text[:1] == "T":
        from kinfolio.core import gedcom
        return gedcom.date(text[1:])
    if not (m := re.match(r"D(.)([+-])(\d{4})(\d\d)(\d\d)(.)(.)(?:([+-])(\d{4})(\d\d)(\d\d))?", text)) or m[2] == "-" or m[3] == "0000":
        return None
    day = lambda y, mo, d: y + (f"-{mo}" + (f"-{d}" if d != "00" else "") if mo != "00" else "")  # noqa: E731
    first, second = day(m[3], m[4], m[5]), day(m[9], m[10], m[11]) if m[8] == "+" and m[9] != "0000" else None
    how = m[1]
    if second and how in "RS-O":
        value = f"{first}/{second}"
    elif how in "BTUY":
        value = f"../{first}"
    elif how in "AFI":
        value = f"{first}/.."
    else:
        value = first + ("~" if m[7] in "ACELS" else "")
    return value if edtf.valid(value) else first if edtf.valid(first) else None


def _plain(text: str | None) -> str:
    return " ".join((text or "").split())


def _words(text: str | None) -> str:
    """A remark without RootsMagic's marks for bold and the like."""
    return re.sub(r"</?[a-zA-Z][^<>]{0,40}>", "", text or "").replace("\r\n", "\n").strip()


def read(data: bytes) -> dict:
    """{people, families, source, media}. media: [{file, folder, people: [xref], title, date, note, coded}], everybody it is about, also by way of a source."""
    db = _open(data)
    try:
        return _read(db)
    except (sqlite3.Error, IndexError, TypeError, ValueError):
        raise CoreError("This RootsMagic file is damaged, or it is from a version KinFolio doesn't know.") from None
    finally:
        db.close()


def _read(db) -> dict:
    q = lambda text: db.execute(text).fetchall()  # noqa: E731
    tables = {n for n, in q("SELECT name FROM sqlite_master WHERE type='table'")}
    ancestry = {person: str(number).split(":")[0] for person, number in q("SELECT rmID, anID FROM AncestryTable WHERE LinkType=0")} if "AncestryTable" in tables else {}
    rows = q("SELECT PersonID, UniqueID, Sex, Note FROM PersonTable")
    if not rows:
        raise CoreError("There are no people in this file.")
    numbers = Counter(ancestry.values())
    xref = {p: f"@I{ancestry[p]}@" if ancestry.get(p, "").isdigit() and numbers[ancestry[p]] == 1 else f"@RM{p}@" for p, *_ in rows}
    tags, places = dict(q("SELECT FactTypeID, GedcomTag FROM FactTypeTable")), dict(q("SELECT PlaceID, Name FROM PlaceTable"))
    events, owner = defaultdict(dict), {}
    for id_, type_, of, who, place, when in q("SELECT EventID, EventType, OwnerType, OwnerID, PlaceID, Date FROM EventTable ORDER BY IsPrimary DESC, SortDate, EventID"):
        owner[id_] = (of, who)
        events[of, who].setdefault(tags.get(type_), {"date": date(when), "place": _plain(places.get(place))})
    names = defaultdict(list)
    for who, given, family, suffix, nick in q("SELECT OwnerID, Given, Surname, Suffix, Nickname FROM NameTable ORDER BY IsPrimary DESC, NameID"):
        names[who].append([_plain(x) for x in (given, family, suffix, nick)])
    people, pedi = {}, defaultdict(dict)
    for child, family, father, mother in q("SELECT ChildID, FamilyID, RelFather, RelMother FROM ChildTable"):
        pedi[child][str(family)] = [HOW.get(father, ""), HOW.get(mother, "")]
    for who, unique, sex, note in rows:
        called = names[who] or [["", "", "", ""]]
        whole = [" ".join(x for x in n[:3] if x) for n in called]
        p = {"name": whole[0], "given": called[0][0], "family_name": called[0][1], "also": [x for x in dict.fromkeys([*whole[1:], *(n[3] for n in called)]) if x and x != whole[0]],
             "sex": {0: "M", 1: "F"}.get(sex, ""), "uid": "" if xref[who].startswith("@I") else unique or "", "note": _words(note), "pedi": pedi[who]}
        for tag, field in (("BIRT", "born"), ("DEAT", "died")):
            if event := events[PERSON, who].get(tag):
                p[field], p[field + "_place"] = event["date"], event["place"]
        people[xref[who]] = p
    children = defaultdict(list)
    for child, family in q("SELECT ChildID, FamilyID FROM ChildTable ORDER BY ChildOrder, RecID"):
        if child in xref:
            children[family].append(xref[child])
    families, couple = [], {}
    for id_, father, mother in q("SELECT FamilyID, FatherID, MotherID FROM FamilyTable"):
        couple[id_] = [x for x in (father, mother) if x in xref]
        married, divorced = events[FAMILY, id_].get("MARR"), events[FAMILY, id_].get("DIV")
        families.append({"xref": str(id_), "partners": [xref[x] for x in couple[id_]], "roles": [0 if x == father else 1 for x in couple[id_]], "children": children[id_], "married": married is not None, "from": married and married["date"],
                         "place": married["place"] if married else "", "divorced": divorced is not None, "to": divorced and divorced["date"]})
    return {"people": people, "families": families, "source": "RootsMagic", "media": _media(q, xref, owner, couple)}


def _media(q, xref: dict, owner: dict, couple: dict) -> list[dict]:
    of_name = dict(q("SELECT NameID, OwnerID FROM NameTable"))

    def who(kind, id_) -> list:
        if kind == PERSON:
            return [id_]
        if kind == FAMILY:
            return couple.get(id_, [])
        if kind == NAME:
            return [of_name.get(id_)]
        return who(*owner[id_]) if kind == EVENT and id_ in owner and owner[id_][0] in (PERSON, FAMILY) else []
    about, sources, cited = defaultdict(dict), defaultdict(dict), defaultdict(list)
    for citation, kind, id_ in q("SELECT CitationID, OwnerType, OwnerID FROM CitationLinkTable"):
        cited[citation] += who(kind, id_)
    named = dict(q("SELECT c.CitationID, s.Name FROM CitationTable c JOIN SourceTable s ON s.SourceID=c.SourceID"))
    for media, kind, id_ in q("SELECT MediaID, OwnerType, OwnerID FROM MediaLinkTable ORDER BY LinkID"):
        about[media].update(dict.fromkeys(cited[id_] if kind == CITATION else who(kind, id_)))
        if kind == CITATION and _plain(named.get(id_)):
            sources[media][_plain(named[id_])] = True
    found = []
    for id_, folder, file, caption, when, words in q("SELECT MediaID, MediaPath, MediaFile, Caption, Date, Description FROM MultimediaTable ORDER BY MediaID"):
        if not file:
            continue
        from_ = list(sources[id_])
        found.append({"file": file, "folder": folder or "", "people": [xref[p] for p in about[id_] if p in xref], "title": _plain(caption) or (from_[0] if from_ else ""), "date": date(when) or _year(from_), "coded": bool(from_) and not _plain(caption) and " " not in file,
                      "note": "\n\n".join(x for x in (_words(words), f"Source: {'; '.join(from_)}" if from_ else "") if x)})
    return found


def _year(sources: list[str]) -> str | None:
    """A source that is of one year says so at the start: 1900 United States Federal Census."""
    years = {m[1] if (m := re.match(r"(1[6-9]\d\d|20\d\d) (?![-\u2013])", s)) else None for s in sources}
    return years.pop() if len(years) == 1 else None


def busy(path: Path) -> bool:
    """Whether RootsMagic still has it open with changes that aren't in the file itself."""
    return any(os.path.isfile(name := safe.long(Path(f"{path}{end}"))) and os.path.getsize(name) for end in ("-wal", "-journal"))


def where(tree: Path, media: list[dict], folder: Path | None = None) -> list[Path | None]:
    """Where each file is now, or None. folder: where the person says they are; else beside the tree, or at the place that RootsMagic noted."""
    inside: dict[str, Path | None] | None = None
    home, found = tree.parent, []

    def search(name: str) -> Path | None:
        nonlocal inside
        if inside is None:
            inside = {}
            for at, _, files in os.walk(safe.long(folder)) if folder else ():
                for f in files:
                    inside[f.lower()] = None if f.lower() in inside else Path(at) / f      # two with one name: then nobody knows which
        return inside.get(name.lower())
    for m in media:
        name, noted = m["file"], m["folder"].replace("/", "\\")
        rest = noted[1:].strip("\\") if noted[:1] in ("*", "?", "~") else None
        if "\\" in name or "/" in name or rest and ".." in rest.split("\\"):
            found.append(None)
            continue
        if folder:
            maybe = [folder / rest / name if rest else None, folder / name]
        else:
            maybe = [home / rest / name if rest is not None else Path(noted) / name if os.path.isabs(noted) else None, home / f"{tree.stem}_media" / name]
        found.append(next((p for p in maybe if p and os.path.isfile(safe.long(p))), None) or (search(name) if folder else None))
    return found
