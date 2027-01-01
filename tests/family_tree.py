"""The family tree of the made-up family, and its two GEDCOM files. No GEDCOM file goes into Git, also no made-up one: the tests write them here."""
import os
import tempfile
from pathlib import Path

# key: name, sex, born, died, born where, parents' family
PEOPLE = {
    "ambrose": ("Ambrose /Vale/", "M", "3 MAR 1911", "12 NOV 1979", "Penhallow", None), "clementine": ("Clementine /Quill/", "F", "ABT 1914", "1996", "Port Merrin", None),
    "hugo": ("Hugo /Marsh/", "M", "1908", "BEF 1971", "Aldermoor", None), "odette": ("Odette /Finch/", "F", "BET 1911 AND 1913", "1990", "", None),
    "ida": ("Ida /Vale/", "F", "14 JUN 1936", None, "Penhallow", "F1"), "walter": ("Walter /Vale/", "M", "2 FEB 1939", None, "Penhallow", "F1"),
    "rosalind": ("Rosalind /Vale/", "F", "SEP 1943", "2001", "Penhallow", "F1"), "marcus": ("Marcus /Marsh/", "M", "1934", "5 MAY 2010", "Aldermoor", "F2"),
    "theo": ("Theo /Marsh/", "M", "1938", None, "Aldermoor", "F2"), "nadia": ("Nadia /Okoye/", "F", "1941", None, "", None), "felix": ("Felix /Brandt/", "M", "1940", None, "", None),
    "elena": ("Elena /Marsh/", "F", "20 APR 1960", None, "Port Merrin", "F3"), "jonas": ("Jonas /Marsh/", "M", "1963", None, "Port Merrin", "F3"),
    "petra": ("Petra /Marsh/", "F", "1967", None, "Port Merrin", "F3"), "samuel": ("Samuel /Vale/", "M", "1968", None, "", "F4"), "lydia": ("Lydia /Vale/", "F", "1971", None, "", "F4"),
    "nina": ("Nina /Brandt/", "F", "1970", None, "", "F5"), "tomas": ("Tomas /Lindqvist/", "M", "1958", None, "", None), "mei": ("Mei /Tan/", "F", "1965", None, "", None),
    "grace": ("Grace /Adeyemi/", "F", "1970", None, "", None), "oscar": ("Oscar /Lindqvist/", "M", "1986", None, "", "F6"), "freya": ("Freya /Lindqvist/", "F", "1989", None, "", "F6"),
    "iris": ("Iris /Marsh/", "F", "8 AUG 1993", None, "", "F7"), "leo": ("Leo /Marsh/", "M", "1996", None, "", "F7"), "ruby": ("Ruby /Vale/", "F", "1999", None, "", "F8")}
FAMILIES = {"F1": ("ambrose", "clementine", "1934"), "F2": ("hugo", "odette", "ABT 1932"), "F3": ("marcus", "ida", "6 JUN 1959"), "F4": ("walter", "nadia", "1966"), "F5": ("felix", "rosalind", None),
            "F6": ("tomas", "elena", "1984"), "F7": ("jonas", "mei", "1991"), "F8": ("samuel", "grace", "1997")}


def name_of(key: str) -> str:
    return PEOPLE[key][0].replace("/", "")


def gedcom(newer: bool = False) -> str:
    """The tree as a program would write it. The newer export has a new baby, a changed date and other numbers for two people."""
    number = {k: f"@I{i + 1}@" for i, k in enumerate(PEOPLE)}
    if newer:
        number["lydia"], number["nina"] = number["nina"], number["lydia"]
    out = ["0 HEAD", "1 SOUR SampleTree", "2 NAME Sample Tree", "1 GEDC", "2 VERS 5.5.1", "1 CHAR UTF-8"]
    for key, (name, sex, born, died, where, family) in PEOPLE.items():
        if newer and key == "nadia":
            born = "19 OCT 1941"
        out += [f"0 {number[key]} INDI", f"1 NAME {name}", f"1 SEX {sex}", "1 BIRT", f"2 DATE {born}"] + ([f"2 PLAC {where}"] if where else [])
        if key == "ida":
            out += ["1 NAME Ida /Marsh/", "2 TYPE married"]
        if key == "clementine":
            out += ["1 NOTE Kept bees behind the house at Penhallow, and wrote", "2 CONC  a letter every Sunday.", "2 CONT Her recipes are in the blue tin."]
        if died:
            out += ["1 DEAT", f"2 DATE {died}"]
        if family:
            out.append(f"1 FAMC @{family}@")
            if key == "leo":
                out.append("2 PEDI adopted")
        out += [f"1 FAMS @{f}@" for f, (h, w, _) in FAMILIES.items() if key in (h, w)]
    if newer:
        out += ["0 @I26@ INDI", "1 NAME Wren /Lindqvist/", "1 SEX F", "1 BIRT", "2 DATE 4 JAN 2021", "1 FAMC @F9@", "0 @F9@ FAM", f"1 HUSB {number['oscar']}", "1 CHIL @I26@"]
    for f, (husband, wife, married) in FAMILIES.items():
        out += [f"0 @{f}@ FAM", f"1 HUSB {number[husband]}", f"1 WIFE {number[wife]}"] + (["1 MARR", f"2 DATE {married}"] if married else []) + (["1 DIV", "2 DATE 1995"] if f == "F6" else [])
        out += [f"1 CHIL {number[k]}" for k, p in PEOPLE.items() if p[5] == f]
    return "\n".join([*out, "0 TRLR", ""])


def cleaned() -> tuple[str, str]:
    """(before, after) of a clean-up in the other program: Theo was there twice, once with wrong parents and a wrong death, four people are gone, and Ida has another birthday."""
    before = gedcom().replace("0 TRLR", "0 @I90@ INDI\n1 NAME Theodor /Marsh/\n1 SEX M\n1 BIRT\n2 DATE 1938\n1 DEAT\n2 DATE 1999\n1 FAMC @F1@\n0 TRLR").replace("0 @F1@ FAM", "0 @F1@ FAM\n1 CHIL @I90@")
    gone, blocks = {"@I90@", *(f"@I{list(PEOPLE).index(k) + 1}@" for k in ("felix", "nina", "grace"))}, before.split("\n0 ")
    after = "\n0 ".join(b for b in blocks if b.split(" ")[0] not in gone)
    after = "\n".join(line for line in after.split("\n") if line.split(" ")[-1] not in gone)
    return before, after.replace("2 DATE 14 JUN 1936", "2 DATE 16 JUN 1937")


def write(samples: Path) -> None:
    """The two files, where they are missing. Several tests may do this at the same moment, so each file arrives whole."""
    for name, newer in (("family/Family tree/vale and marsh.ged", False), ("later/vale and marsh 2021.ged", True)):
        file = samples / name
        if file.exists():
            continue
        file.parent.mkdir(parents=True, exist_ok=True)
        handle, fresh = tempfile.mkstemp(prefix="kinfolio-", suffix=".part", dir=samples.parent)
        with os.fdopen(handle, "wb") as out:
            out.write(gedcom(newer).replace("\n", "\r\n").encode("utf-8"))
        try:
            os.replace(fresh, file)
        except OSError:  # another test wrote it just now and is reading it
            os.unlink(fresh)
            if not file.exists():
                raise
