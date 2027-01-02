"""A made-up RootsMagic tree, for the tests: a database with only the tables and columns that KinFolio reads, and a few pictures beside it."""
import sqlite3
from pathlib import Path

TABLES = {"PersonTable": "PersonID, UniqueID, Sex, Note", "NameTable": "NameID INTEGER PRIMARY KEY, OwnerID, Surname TEXT COLLATE RMNOCASE, Given, Suffix, Nickname, IsPrimary", "AncestryTable": "LinkType, rmID, anID",
          "FamilyTable": "FamilyID, FatherID, MotherID", "ChildTable": "RecID INTEGER PRIMARY KEY, ChildID, FamilyID, RelFather, RelMother, ChildOrder", "FactTypeTable": "FactTypeID, GedcomTag", "PlaceTable": "PlaceID, Name",
          "EventTable": "EventID INTEGER PRIMARY KEY, EventType, OwnerType, OwnerID, PlaceID, Date, SortDate, IsPrimary", "SourceTable": "SourceID, Name", "CitationTable": "CitationID, SourceID",
          "CitationLinkTable": "CitationID, OwnerType, OwnerID", "MultimediaTable": "MediaID INTEGER PRIMARY KEY, MediaPath, MediaFile, Caption, Date, Description", "MediaLinkTable": "LinkID INTEGER PRIMARY KEY, MediaID, OwnerType, OwnerID"}
NUMBER = {"edwin": 900000000001, "rosa": 900000000002, "nora": 900000000003, "felix": 900000000004, "felix2": 900000000005}


def day(year, month=0, date=0, sure=".", how="."):
    return f"D{how}+{year:04}{month:02}{date:02}.{sure}+00000000.."


def write(path: Path, *, newer: bool = False, numbers: bool = True) -> Path:
    """newer: after a clean-up. Edwin has another name and year, one Felix was joined with the other, and a picture is about somebody else."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.create_collation("RMNOCASE", lambda a, b: (a.lower() > b.lower()) - (a.lower() < b.lower()))
    for name, columns in TABLES.items():
        db.execute(f"CREATE TABLE {name}({columns})")
    add = lambda table, columns, *rows: db.executemany(f"INSERT INTO {table}({columns}) VALUES({','.join('?' * len(rows[0]))})", rows)  # noqa: E731
    who = [("edwin", "Edwin Karl" if newer else "Ed", "Brandtmann" if newer else "Brandt", 0, 1858 if newer else 1850), ("rosa", "Rosa", "Quill", 1, 1855), ("nora", "Nora", "Brandt", 1, 1880), ("felix", "Felix", "Brandt", 0, 1882),
           *([] if newer else [("felix2", "Felix", "Brandt", 0, 1882)])]
    add("FactTypeTable", "FactTypeID, GedcomTag", (1, "BIRT"), (2, "DEAT"), (300, "MARR"), (29, "RESI"))
    add("PlaceTable", "PlaceID, Name", (1, "Millbrook"))
    for n, (key, given, family, sex, born) in enumerate(who, 1):
        add("PersonTable", "PersonID, UniqueID, Sex, Note", (n, f"MARK{key}", sex, "<b>Kept</b> bees." if key == "edwin" else ""))
        add("NameTable", "OwnerID, Surname, Given, Suffix, Nickname, IsPrimary", (n, family, given, "Jr." if key == "felix" else "", "Ned" if key == "edwin" else "", 1))
        add("EventTable", "EventType, OwnerType, OwnerID, PlaceID, Date, SortDate, IsPrimary", (1, 0, n, 1, day(born, 3, 4) if key == "nora" else day(born, sure="A"), born, 1))
        if numbers:
            add("AncestryTable", "LinkType, rmID, anID", (0, n, f"{NUMBER[key]}:1030:5550001"))
    add("NameTable", "OwnerID, Surname, Given, Suffix, Nickname, IsPrimary", (2, "Brandt", "Rosa", "", "", 0))
    add("FamilyTable", "FamilyID, FatherID, MotherID", (7, 1, 2))
    add("EventTable", "EventID, EventType, OwnerType, OwnerID, PlaceID, Date, SortDate, IsPrimary", (50, 300, 1, 7, 1, day(1879, 5), 1879, 1))
    add("ChildTable", "ChildID, FamilyID, RelFather, RelMother, ChildOrder", (3, 7, 0, 0, 1), (4, 7, 0, 2, 2), *([] if newer else [(5, 7, 0, 0, 3)]))
    add("SourceTable", "SourceID, Name", (1, "1880 Census"), (2, "Marriages, Millbrook"))
    add("CitationTable", "CitationID, SourceID", (1, 1), (2, 2))
    add("CitationLinkTable", "CitationID, OwnerType, OwnerID", (1, 0, 3), (1, 7, 2), (2, 2, 50))       # a person, a name, and the event of a family
    here = f"*\\{path.stem}_media"
    add("MultimediaTable", "MediaID, MediaPath, MediaFile, Caption, Date, Description", (1, here, "edwin.jpg", "Edwin at the mill", day(1899, 7, 1), "Taken by\r\nhis brother"), (2, here, "1912_00017595-02584.jpg", "", ".", ""),
        (3, here, "30955_165945-04138.jpg", "", ".", ""), (4, here, "edwin copy.jpg", "Another name", ".", ""), (5, here, "letter.html", "A letter", ".", ""))
    add("MediaLinkTable", "MediaID, OwnerType, OwnerID", (1, 0, 1), (2, 4, 1), (3, 4, 2), (4, 0, 2), (5, 0, 4 if newer else 5))
    db.commit()
    db.close()
    pictures(path.with_name(path.stem + "_media"))
    return path


def pictures(folder: Path) -> None:
    from kinfolio.core.later import Image
    folder.mkdir(exist_ok=True)
    for name, colour in (("edwin.jpg", "navy"), ("1912_00017595-02584.jpg", "white"), ("30955_165945-04138.jpg", "silver")):
        if not (folder / name).exists():
            Image.new("RGB", (64, 48), colour).save(folder / name)
    if not (folder / "edwin copy.jpg").exists():
        (folder / "edwin copy.jpg").write_bytes((folder / "edwin.jpg").read_bytes())
    (folder / "letter.html").write_text("<p>Dear Nora</p>", "utf-8")


def gedcom(newer: bool = False) -> str:
    """The same family as the website itself writes it: no pictures, the same numbers."""
    name, born = ("Edwin Karl /Brandtmann/", 1858) if newer else ("Ed /Brandt/", 1850)
    return "\n".join(("0 HEAD", "1 SOUR Example Trees", "1 CHAR UTF-8", f"0 @I{NUMBER['edwin']}@ INDI", f"1 NAME {name}", "1 SEX M", "1 BIRT", f"2 DATE ABT {born}", "1 FAMS @F1@", f"0 @I{NUMBER['rosa']}@ INDI", "1 NAME Rosa /Quill/", "1 SEX F", "1 FAMS @F1@",
                      f"0 @I{NUMBER['nora']}@ INDI", "1 NAME Nora /Brandt/", "1 SEX F", "1 FAMC @F1@", f"0 @I{NUMBER['felix']}@ INDI", "1 NAME Felix /Brandt/", "1 SEX M", "1 BIRT", "2 DATE 1882", "1 FAMC @F1@",
                      "0 @F1@ FAM", f"1 HUSB @I{NUMBER['edwin']}@", f"1 WIFE @I{NUMBER['rosa']}@", f"1 CHIL @I{NUMBER['nora']}@", f"1 CHIL @I{NUMBER['felix']}@", "0 TRLR"))
