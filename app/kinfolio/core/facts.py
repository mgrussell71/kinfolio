"""Facts: one JSON object per line, only ever added. This file knows their form and how they add up to an answer.

resolve() is the one place that decides what the current answer is. It looks only at the facts of one subject, so it gives
the same result whatever order they arrived in, on every copy. The rules are written out in FORMAT.md.
"""
import json
import os
import zlib
from datetime import datetime, timezone
from pathlib import Path

from kinfolio.core import edtf, ids, safe
from kinfolio.core.paths import CoreError

SURE = 0.9                     # a tool this sure is shown while browsing, marked "probably"
SEGMENT = 8 * 1024 * 1024      # a facts file that reaches this size is left, and the next one started

CONFIRMED, STATED, PROBABLY, SUGGESTED, SETTLE, NO, NONE = \
    "confirmed", "stated", "probably", "suggested", "to be settled", "no", "none"
SHOWN = (CONFIRMED, STATED, PROBABLY, SETTLE)

ORDER = ("id", "n", "at", "by", "tool", "sure", "about", "kind", "key", "value", "no", "replaces", "takes_back", "batch", "note")


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def plain(value) -> str:
    """One way of writing a value, so that two equal values compare equal."""
    return _plain(value)


_plain = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode


def same(fact: dict) -> str:
    """What is compared when two facts answer one question. Two boxes around one face differ a little, but both say: this is a face."""
    return "" if fact["kind"] == "face" else plain(fact.get("value"))


# ---- what fits ------------------------------------------------------------------------------------------------------

def _number(value, low: float, high: float) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high


def inside(path, folder: str) -> bool:
    """A path within this folder of the archive, and nowhere else."""
    return isinstance(path, str) and path.startswith(folder + "/") and not any(c in path for c in "\\:\0") and ".." not in path.split("/")


def _position(v, key) -> bool:
    return isinstance(v, dict) and _number(v.get("lat"), -90, 90) and _number(v.get("lon"), -180, 180) and (v.get("radius") is None or _number(v["radius"], 0, 2e7))


def _box(v, key) -> bool:
    return isinstance(v, dict) and isinstance(v.get("box"), list) and len(v["box"]) == 4 and all(_number(b, -2, 3) for b in v["box"]) \
        and (v.get("at") is None or _number(v["at"], 0, 1e7)) and isinstance(v.get("v") or "", str)


def _item(v, key) -> bool:
    return isinstance(v, dict) and inside(v.get("path"), "originals") and all(isinstance(v.get(k), str) for k in ("name", "folder", "type")) and _number(v.get("size"), 0, 2**62)


def _portrait(v, key) -> bool:
    return isinstance(v, dict) and isinstance(v.get("item"), str) and ids.type_of(v["item"]) == "item" and isinstance(v.get("face"), str)


def _link(kind: str):
    def fits(v, key) -> bool:
        subject, _, role = key.partition("/")
        return ids.type_of(subject) == kind and (role in ("in", "wrote", "about") if kind == "person" else not role)
    return fits


def _text(v, key) -> bool:
    return isinstance(v, str)


def _thing(v, key) -> bool:
    return isinstance(v, dict)


def _date(v, key) -> bool:
    return edtf.valid(v)


_ITEM = {"item": _item, "found": _thing, "date": _date, "title": _text, "story": _text, "text": _text, "describe": _text, "note": _text, "position": _position,
         "turn": lambda v, key: isinstance(v, int) and v in (0, 90, 180, 270), "face": _box, "who": lambda v, key: v == "stranger" or isinstance(v, str) and ids.type_of(v) == "person",
         "pair": _text, "enhanced": lambda v, key: isinstance(v, dict) and inside(v.get("path"), "enhanced"), **{k: _link(k) for k in ("person", "place", "event", "group")}}
_OTHER = {**dict.fromkeys(("name", "note", "given", "family_name", "sex", "born_place", "died_place", "holder", "where", "made", "return_to", "place", "outside", "address"), _text),
          "also": lambda v, key: isinstance(v, str) and v == key, "born": _date, "died": _date, "date": _date, "position": _position, "rule": _thing, "health": _thing, "merged": _thing, "gedcom": _thing, "asks": _thing, "report": _thing, "batch": _thing,
          "parent": lambda v, key: isinstance(v, str) and ids.type_of(key) == "person", "partner": lambda v, key: isinstance(v, (str, dict)) and ids.type_of(key) == "person",
          "sibling": lambda v, key: isinstance(v, str) and ids.type_of(key) == "person", "words": _text, "portrait": _portrait}


def fits(about: str, kind: str, key: str, value) -> bool:
    """Whether KinFolio can use this value. One that doesn't fit is kept on the drive but doesn't count, like a kind it doesn't know."""
    test = (_ITEM if len(about) == 64 else _OTHER).get(kind)
    try:
        if kind in ("is", "same"):  # a person is a person, and the same as another person
            return value != about and ids.type_of(about) == (value if kind == "is" else ids.type_of(value))
        return key != about and (test is None or test(value, key or ""))
    except (TypeError, ValueError, AttributeError):
        return False


def tidy(value):
    """The same value with only letters that can be written as UTF-8. Half letters come from odd file names and old documents."""
    if isinstance(value, str):
        try:
            value.encode("utf-8")
            return value
        except UnicodeEncodeError:
            return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    if isinstance(value, dict):
        return {tidy(k): tidy(v) for k, v in value.items()}
    return [tidy(v) for v in value] if isinstance(value, (list, tuple)) else value


def line(fact: dict) -> str:
    """The fact as it stands in the file, ending with a checksum of everything before it."""
    try:
        body = json.dumps({k: fact[k] for k in ORDER if fact.get(k) not in (None, "", [], False) or k == "value" and k in fact},
                          ensure_ascii=False, separators=(",", ":"), allow_nan=False)[:-1]
    except (TypeError, ValueError, RecursionError):
        raise CoreError(f"KinFolio can't keep that as {fact.get('kind')}.") from None
    return f'{body},"c":"{zlib.crc32(body.encode("utf-8")):08x}"}}'


def read_line(text: bytes | str) -> dict | None:
    """The fact, or None when the line is cut off or damaged."""
    if isinstance(text, str):
        text = text.encode("utf-8")
    text = text.strip(b"\r\n \0")
    try:
        cut = text.rindex(b',"c":"')
        if int(text[cut + 6:cut + 14], 16) != zlib.crc32(text[:cut]) or text[cut + 14:] != b'"}':
            return None
        fact = json.loads(text[:cut] + b"}")
        return fact if _whole(fact) else None
    except (ValueError, KeyError, TypeError, RecursionError):
        return None


def _whole(fact: dict) -> bool:
    """Whether every field has the form that FORMAT.md gives it, so that nothing later on can stumble over it."""
    texts = all(isinstance(fact.get(k) or "", str) for k in ("at", "by", "tool", "key", "batch", "note"))
    lists = all(isinstance(those := fact.get(k) or [], list) and all(isinstance(x, str) for x in those) for k in ("replaces", "takes_back"))
    return texts and lists and all(isinstance(fact[k], str) and fact[k] for k in ("id", "about", "kind")) and type(fact["n"]) is int and 0 <= fact["n"] < 2**60 \
        and (fact.get("sure") is None or _number(fact["sure"], 0, 1))


def read_file(path, start: int = 0):
    """Yield (fact or None, position after its line) for every whole line from start. A cut-off last line is not yielded."""
    with open(safe.long(path), "rb") as file:
        file.seek(start)
        at = start
        for text in file:
            if not text.endswith(b"\n"):
                fact = read_line(text)
                if fact:  # whole, only its line end is missing
                    yield fact, at + len(text)
                return
            at += len(text)
            if text.strip(b"\r\n \0"):
                yield read_line(text), at


def files(archive) -> list[Path]:
    found, folder = [], Path(archive) / "facts"
    if os.path.isdir(safe.long(folder)):
        for copy in os.listdir(safe.long(folder)):
            if os.path.isdir(safe.long(folder / copy)):
                found += [folder / copy / name for name in os.listdir(safe.long(folder / copy)) if name.endswith(".jsonl")]
    return sorted(found)


class Writer:
    """Adds facts to this copy's own files. It never writes in another copy's folder."""

    def __init__(self, archive, copy: str):
        self.folder = Path(archive) / "facts" / copy

    def path(self) -> Path:
        there = sorted(n for n in os.listdir(safe.long(self.folder)) if n.endswith(".jsonl")) if safe.exists(self.folder) else []
        if not there:
            return self.folder / "00001.jsonl"
        last = self.folder / there[-1]
        return last if safe.size(last) < SEGMENT else self.folder / f"{int(last.stem) + 1:05}.jsonl"

    def add(self, facts: list[dict]) -> Path:
        path = self.path()
        safe.append(path, [line(f) for f in facts])
        return path


# ---- from facts to answers ------------------------------------------------------------------------------------------

def order(fact: dict) -> tuple:
    return fact["n"], fact.get("copy", ""), fact["id"]


def is_tool(fact: dict) -> bool:
    return bool(fact.get("tool"))


def standing(facts: list[dict], dropped_batches=frozenset()) -> list[dict]:
    """The facts that count: without those taken back, and without those of an unfinished or undone bulk change."""
    kept, taken = [], {}  # taken: id -> True when a person took it back
    for fact in sorted(facts, key=order, reverse=True):  # a fact is always newer than what it takes back
        by_person = not is_tool(fact)
        if fact.get("batch") in dropped_batches and fact.get("batch"):
            continue
        if fact["id"] in taken and (taken[fact["id"]] or is_tool(fact)):
            continue
        for other in fact.get("takes_back") or ():
            taken[other] = taken.get(other, False) or by_person
        kept.append(fact)
    return kept[::-1]


def answer(slot: list[dict]) -> dict:
    """The current answer of one slot (one kind of thing about one subject), from its standing facts."""
    if len(slot) == 1 and not slot[0].get("no"):  # most slots: the same outcome as below, sooner
        best = slot[0]
        return _found(_strength(best) if is_tool(best) else CONFIRMED, best)
    replaced = set()
    for fact in slot:
        if not is_tool(fact):
            replaced.update(fact.get("replaces") or ())
    by_tool = set()
    for fact in slot:
        if is_tool(fact):
            by_tool.update(fact.get("replaces") or ())
    live = [f for f in slot if f["id"] not in replaced and not (is_tool(f) and f["id"] in by_tool)]
    said = [f for f in live if not is_tool(f)]
    yes = [f for f in said if not f.get("no")]
    refused = {same(f) for f in said if f.get("no")}
    values = {same(f) for f in yes}
    offers, seen = [], set()
    newest = sorted((f for f in live if is_tool(f)), key=order, reverse=True)
    for fact in sorted(newest, key=lambda f: -(f["sure"] if f.get("sure") is not None else 1.0)):  # of two equally sure ones the newest
        value = same(fact)
        if value not in refused and value not in seen and not fact.get("no"):
            seen.add(value)
            offers.append(fact)
    choices = []
    if len(values) > 1 or values & refused:
        status, best = SETTLE, max(yes, key=order)
        choices = [f for f in said if not f.get("no") or same(f) in values]
    elif yes:
        status, best = CONFIRMED, max(yes, key=order)
    elif offers:
        status, best = _strength(offers[0]), offers[0]
    elif refused:
        status, best = NO, max((f for f in said if f.get("no")), key=order)
    else:
        return {"status": NONE, "value": None, "choices": [], "suggestions": []}
    known = same(best)
    return _found(status, best, [brief(f) for f in choices], [brief(f) for f in offers if same(f) != known])


def _strength(fact: dict) -> str:
    sure = fact["sure"] if fact.get("sure") is not None else 1.0
    return STATED if sure >= 1 else PROBABLY if sure >= SURE else SUGGESTED


def _found(status: str, best: dict, choices=(), suggestions=()) -> dict:
    return {"status": status, "value": best.get("value") if status != NO else None, "by": best.get("by"), "tool": best.get("tool"),
            "sure": best.get("sure"), "at": best.get("at"), "note": best.get("note"), "id": best["id"],
            "choices": list(choices), "suggestions": list(suggestions)}


def brief(fact: dict) -> dict:
    return {k: fact.get(k) for k in ("id", "value", "no", "by", "tool", "sure", "at", "note") if fact.get(k) is not None}


class Slots(dict):
    """{(kind, key): facts}. One face may have two IDs, one from each copy that found or marked it: both lead to the same slot."""

    faces: dict[str, str] = {}

    def _at(self, slot):
        return (slot[0], self.faces.get(slot[1], slot[1])) if slot[0] in ("face", "who") else slot

    def get(self, slot, default=None):
        return super().get(self._at(slot), default)

    def __getitem__(self, slot):
        return super().__getitem__(self._at(slot))

    def __contains__(self, slot):
        return super().__contains__(self._at(slot))

    def setdefault(self, slot, default=None):
        return super().setdefault(self._at(slot), default)


def slots(facts: list[dict]) -> Slots:
    """The facts by the question they answer. Those whose value doesn't fit are left out; a "no" always counts."""
    found = Slots()
    good = [f for f in facts if f["kind"] not in ("take-back", "undo") and (f.get("no") or fits(f["about"], f["kind"], f.get("key") or "", f.get("value")))]
    found.faces = same_faces(good)
    for fact in good:
        found.setdefault((fact["kind"], fact.get("key") or ""), []).append(fact)
    return found


def same_faces(stand: list[dict]) -> dict[str, str]:
    """{face: the ID it goes by}. Boxes in one picture that lie on each other are one face, with the ID that sorts first."""
    found = {f["key"]: f["value"] for f in stand if f["kind"] == "face" and not f.get("no") and len(f["about"]) == 64}
    if len(found) < 2:
        return {}
    keys, one = sorted(found), {}
    for i, b in enumerate(keys):
        for a in keys[:i]:
            if a not in one and overlap(found[a], found[b]) > 0.5:
                one[b] = a
                break
    return one


def overlap(a: dict, b: dict) -> float:
    """How much two boxes share, 0 to 1: the part they have in common of all that they cover."""
    if abs((a.get("at") or 0) - (b.get("at") or 0)) > 0.5:
        return 0.0
    (ax, ay, aw, ah), (bx, by, bw, bh) = a["box"], b["box"]
    w, h = min(ax + aw, bx + bw) - max(ax, bx), min(ay + ah, by + bh) - max(ay, by)
    return 0.0 if w <= 0 or h <= 0 else w * h / (aw * ah + bw * bh - w * h)


def resolve(facts: list[dict], dropped_batches=frozenset()) -> dict[tuple[str, str], dict]:
    """Every answer about one subject: {(kind, key): answer}."""
    return {slot: answer(those) for slot, those in slots(standing(facts, dropped_batches)).items()}


def dropped(batch_facts: list[dict]) -> bool:
    """Whether a bulk change does not count: its closing line is missing, or it was undone. These are the facts about the batch."""
    stand = standing(batch_facts)
    return not any(f["kind"] == "batch" for f in stand) or any(f["kind"] == "undo" for f in stand)


def take_files(source, target, problems: list | None = None) -> int:
    """Give the archive `target` every fact that `source` has. Returns how many facts files changed. Safe to repeat.

    A file that only grew is replaced by the longer one in one step. When both sides have lines the other lacks (a damaged
    line, or a drive that was copied by hand), the missing facts are added to the end. Nothing is ever taken out.
    """
    changed = 0
    for path in files(source):
        mine = Path(target) / "facts" / path.parent.name / path.name
        try:
            changed += _take(path, mine)
        except OSError as problem:  # one bad spot on a drive doesn't keep the other files back
            if problems is None or safe.is_full(problem):
                raise
            problems.append({"file": f"facts/{path.parent.name}/{path.name}", "why": f"could not be read or written ({problem.strerror or problem})"})
    return changed


def _take(path: Path, mine: Path) -> bool:
    theirs = safe.read(path)
    if not safe.exists(mine):
        safe.write(mine, theirs)
        safe.step("take-facts")
        return True
    ours = safe.read(mine)
    if ours.startswith(theirs):
        return False
    if theirs.startswith(ours) and ours.endswith(b"\n"):
        safe.write(mine, theirs)
    else:
        have = {f["id"] for f in map(read_line, ours.split(b"\n")) if f}
        new = [text for text in theirs.split(b"\n") if (f := read_line(text)) and f["id"] not in have]
        if not new:
            return False
        safe.append(mine, [text.strip(b"\r\0 ").decode("utf-8") for text in new])  # each line as it stands, also with fields this KinFolio doesn't know
    safe.step("take-facts")
    return True

