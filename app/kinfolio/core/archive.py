"""The archive: opening it, saying something about an item, person, place or event, and asking what is known.

    a = Archive.open(root)                      # root is the folder that holds app/ and archive/
    a.say(sha, "date", "1987~", by="Ruth")      # a person answers: this counts above every tool
    a.suggest(sha, "date", "1990", tool="ocr/example 1", sure=0.6)
    a.about(sha)                                # everything known, with who said so and when
"""
import json
import msvcrt
import sqlite3
from pathlib import Path

from kinfolio.core import edtf, facts, ids, safe
from kinfolio.core.index import Index
from kinfolio.core.paths import CoreError, fan

FORMAT = 1
MANY = {"person", "place", "event", "group", "story", "text", "face", "who", "also", "parent", "partner", "sibling", "enhanced", "item", "found",
        "pair", "gedcom", "health", "searched"}
DATES = {"date", "born", "died"}
LINKS = {"person", "place", "event", "group"}
README = """This folder is a family archive. It was made with KinFolio, but it makes sense without it.

originals   The photos, videos and documents, exactly as they were added, in folders by year.
            A name ends with ~ and eight letters and digits: the start of the item's ID, so that names never clash.
viewing     Copies made for looking at: JPEG pictures and MP4 videos, named by the item's full ID.
lasting     Lossless TIFF copies of pictures in formats that may become hard to open, such as HEIC.
enhanced    Improved versions. The original is always in "originals".
facts       What is known: who, where, when, the stories. Text files with one fact (JSON) on each line.
FORMAT.md   How all of this fits together, in plain English.

Nothing here should be changed, renamed or removed by hand. Copying the whole folder is always fine.
An item's ID is the SHA-256 checksum of its original file.
"""


class Busy(CoreError):
    pass


class Archive:
    def __init__(self, root: Path, progress=None):
        self.root = Path(root)
        self.path = self.root / "archive"
        self.cache = self.root / "cache"
        self.cache.mkdir(parents=True, exist_ok=True)
        self._lock()
        try:
            self.copy = ids.copy_id(self.path)
            self.writer = facts.Writer(self.path, self.copy)
            self.index = Index(self.path, self.cache, progress, self.copy)
        except BaseException:
            self._unlock()
            raise

    # ---- opening and closing ------------------------------------------------------------------------------------------

    @classmethod
    def open(cls, root, progress=None) -> "Archive":
        """Open the archive beside app/, or start an empty one. Only one program can have it open at a time (else Busy)."""
        try:
            return cls._open(Path(root), progress)
        except OSError as problem:
            if safe.is_full(problem):
                raise CoreError("The drive is full. KinFolio needs a little room to open its archive.") from None
            raise CoreError(f"KinFolio can't open the archive in {root}: {problem.strerror or problem}. Is the drive write-protected, or failing?") from None

    @classmethod
    def _open(cls, root: Path, progress) -> "Archive":
        path = root / "archive"
        sheet = path / "archive.json"
        if (path / "copying.json").exists():
            raise CoreError("This copy isn't finished yet. Start the copy again on the drive it came from; it goes on where it stopped.")
        if sheet.exists():
            try:
                version = int(json.loads(sheet.read_text("utf-8"))["format"])
            except (ValueError, KeyError, TypeError):
                version = FORMAT  # a damaged sheet doesn't stop anyone: the facts are what counts
            if version > FORMAT:
                raise CoreError("This archive was made by a newer KinFolio. Update KinFolio, then open it again.")
        else:
            path.mkdir(parents=True, exist_ok=True)
            safe.write(sheet, json.dumps({"format": FORMAT, "made": facts.now(), "what": "A KinFolio family archive. See READ ME.txt."}))
        if not (path / "READ ME.txt").exists():
            safe.write(path / "READ ME.txt", README.replace("\n", "\r\n"))
        guide = Path(__file__).with_name("FORMAT.md")
        if guide.exists() and (not (path / "FORMAT.md").exists() or (path / "FORMAT.md").stat().st_size != guide.stat().st_size):
            safe.write(path / "FORMAT.md", guide.read_bytes())
        return cls(root, progress)

    def _lock(self) -> None:
        self._held = open(self.cache / "in-use.lock", "a+b")
        try:
            self._held.seek(0)
            msvcrt.locking(self._held.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self._held.close()
            raise Busy("This archive is already open in another KinFolio. Close that one first.") from None

    def _unlock(self) -> None:
        try:
            self._held.seek(0)
            msvcrt.locking(self._held.fileno(), msvcrt.LK_UNLCK, 1)
        except (OSError, ValueError):
            pass
        self._held.close()

    def close(self) -> None:
        self.index.close()
        self._unlock()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @property
    def db(self):
        """This thread's connection to the index, for reading."""
        return self.index.db()

    # ---- saying something -------------------------------------------------------------------------------------------------

    def write(self, new: list[dict]) -> list[dict]:
        """Add facts as they are: number them, put them on the disk, then in the index. The other calls end up here."""
        if not new:
            return []
        for fact in new:
            fact.update(facts.tidy(fact))
        with self.index.write() as db:
            top, at = self.index.top(db), facts.now()
            for i, fact in enumerate(new):
                fact.setdefault("id", ids.fact())
                fact["n"], fact["at"], fact["copy"] = top + 1 + i, fact.get("at") or at, self.copy
            path = self.writer.path()
            before = safe.size(path) if safe.exists(path) else 0
            self.writer.add(new)
            safe.step("facts")
            self.index.added(db, path, new, before)
        return new

    def _standing(self, about: str) -> facts.Slots:
        with self.index.lock:
            return facts.slots(facts.standing(self.index.facts_of(about), self.index.dropped()))

    @staticmethod
    def _check(about: str, kind: str, value, no: bool = False, key: str = "") -> None:
        if not ids.type_of(about):
            raise CoreError(f"KinFolio doesn't know what {about!r} is.")
        if no:  # whatever is there, a person can refuse it
            return
        if kind in DATES and not edtf.valid(value):
            raise CoreError(f"{value!r} is not a date KinFolio understands. Try 1987, 1987-06, 1987~ or 1987/1989.")
        if not facts.fits(about, kind, key, value):
            if kind == "position":
                raise CoreError("That position is not on the map.")
            raise CoreError(f"KinFolio can't use {facts.plain(facts.tidy(value))[:80]} as {kind}{f' of {key}' if key else ''}.")

    def twins(self, slots: facts.Slots, kind: str, key: str) -> list[str]:
        """The same link under other IDs: when two people were joined, a photo may name either one, and both go together."""
        if kind not in LINKS and kind not in ("parent", "partner", "sibling"):
            return []
        subject, dash, role = key.partition("/")
        others = [k for name, k in slots if name == kind and k != key and k.partition("/")[1:] == (dash, role)]
        if not others:
            return []
        mine = {i for i, in self.db.execute("SELECT id FROM entities WHERE root=(SELECT root FROM entities WHERE id=?)", (subject,))}
        return [k for k in others if k.partition("/")[0] in mine]

    def person_fact(self, slot: list[dict], about: str, kind: str, key: str, value, by: str, no=False, replace=False, note="") -> dict | None:
        """The fact that says this for a person, or None when it would add nothing. slot: the standing facts it answers."""
        if not by or not by.strip():
            raise CoreError("Who is saying this? Choose a name first.")
        by, value = facts.tidy(by.strip()), facts.tidy(value)
        self._check(about, kind, value, no, key)
        said, same = facts.answer(slot), facts.same({"kind": kind, "value": value})
        people = [f for f in slot if not facts.is_tool(f)]
        dead = {r for f in people for r in f.get("replaces") or ()}
        touched = [f for f in people if facts.same(f) == same or (not no or replace) and not f.get("no")]
        replaces = [f["id"] for f in touched if f["id"] in dead or f["by"] == by or replace]
        mine = [f for f in touched if f["id"] not in dead and f["by"] == by and bool(f.get("no")) == no and facts.same(f) == same and (kind != "face" or no or f["value"] == value)]
        if mine and said["status"] != facts.SETTLE:
            return None
        return {"about": about, "kind": kind, "key": key, "value": value, "no": no, "by": by, "replaces": replaces, "note": note}

    def tool_fact(self, slot: list[dict], about: str, kind: str, key: str, value, tool: str, sure: float | None, note="") -> dict | None:
        """The same for a tool. It never replaces what a person said, and a refused value isn't offered again."""
        value = facts.tidy(value)
        self._check(about, kind, value, False, key)
        plain, name = facts.plain(value), tool.split(" ")[0]
        same = facts.same({"kind": kind, "value": value})
        people = [f for f in slot if not facts.is_tool(f)]
        said = facts.answer(people)
        if any(f.get("no") and facts.same(f) == same for f in people):
            return None
        if said["status"] == facts.CONFIRMED and facts.plain(said["value"]) == plain:
            return None
        sure = None if sure is None or sure >= 1 else round(max(0.01, float(sure)), 3)
        own = [f for f in slot if facts.is_tool(f) and f["tool"].split(" ")[0] == name]
        dead = {r for f in own for r in f.get("replaces") or ()}
        if any(f["id"] not in dead and facts.plain(f["value"]) == plain and f.get("sure") == sure for f in own):
            return None
        return {"about": about, "kind": kind, "key": key, "value": value, "tool": tool, "sure": sure, "replaces": [f["id"] for f in own], "note": note}

    def say(self, about: str, kind: str, value=True, *, by: str, key: str = "", no: bool = False, replace: bool = False, note: str = "") -> dict:
        """A person answers. Their own earlier answer is replaced. Someone else's different answer stays beside it, "to be
        settled", unless replace=True. Returns the answer as it is now."""
        with self.index.lock:
            slots = self._standing(about)
            these = [self.person_fact(slots.get((kind, key), []), about, kind, key, value, by, no, replace, note)]
            if no:
                these += [self.person_fact(slots[(kind, k)], about, kind, k, facts.answer(slots[(kind, k)])["value"], by, True, replace, note)
                          for k in self.twins(slots, kind, key) if facts.answer(slots[(kind, k)])["value"] is not None]
            self.write([f for f in these if f])
            return self.answer(about, kind, key)

    def suggest(self, about: str, kind: str, value=True, *, tool: str, sure: float | None, key: str = "", note: str = "") -> dict:
        """A tool offers an answer. sure: 0 to 1, or None for something a file itself states, such as the camera's clock."""
        self.suggest_many([{"about": about, "kind": kind, "value": value, "key": key, "sure": sure, "note": note}], tool=tool)
        return self.answer(about, kind, key)

    def suggest_many(self, offers: list[dict], *, tool: str) -> int:
        """Many suggestions at once, each {about, kind, value, key, sure, note}. Returns how many were new."""
        with self.index.lock:
            new = []
            for about, those in _by_subject(offers).items():
                slots = self._standing(about)
                for o in those:
                    slot = slots.setdefault((o["kind"], o.get("key", "")), [])
                    fact = self.tool_fact(slot, about, o["kind"], o.get("key", ""), o.get("value", True), o.get("tool", tool), o.get("sure"), o.get("note", ""))
                    if fact:
                        new.append(fact)
            self.write(new)
            return len(new)

    def confirm(self, about: str, kind: str, key: str = "", *, by: str) -> dict:
        """Yes, the answer shown now is right."""
        now = self.answer(about, kind, key)
        if now["status"] in (facts.NONE, facts.NO):
            raise CoreError("There is nothing to confirm.")
        return self.say(about, kind, now["value"], by=by, key=key)

    def reject(self, about: str, kind: str, key: str = "", *, by: str, value=None) -> dict:
        """No, that value is wrong. No tool can offer it again. Without a value: the one shown now."""
        if value is None:
            value = True if kind in LINKS and ids.type_of(about) == "item" else self.answer(about, kind, key)["value"]
        if value is None:
            raise CoreError("There is nothing to reject.")
        return self.say(about, kind, value, by=by, key=key, no=True)

    def settle(self, about: str, kind: str, value, key: str = "", *, by: str, no: bool = False) -> dict:
        """Decide between different answers. All the earlier ones stay in the history. no=True: none of it is so."""
        return self.say(about, kind, value, by=by, key=key, no=no, replace=True)

    def take_back(self, about: str, fact_ids: list[str], *, by: str) -> None:
        """As if it was never said: what those facts replaced counts again."""
        there = {f["id"] for f in self.index.facts_of(about)}
        wrong = [f for f in fact_ids if f not in there]
        if wrong or not fact_ids:
            raise CoreError("That isn't in the history of this item.")
        self.write([{"about": about, "kind": "take-back", "value": True, "takes_back": list(fact_ids), "by": by}])

    # ---- people, places, events, groups ------------------------------------------------------------------------------------

    def new(self, kind: str, name: str, *, by: str, **more) -> str:
        """Make a person, place, event or group: a.new("place", "Lake house", by="Ruth", position={"lat":..,"lon":..}). Returns its ID."""
        about = ids.new(kind)
        more = {k: v for k, v in {"name": name, **more}.items() if v not in (None, "")}
        if not by or not by.strip():
            raise CoreError("Who is saying this? Choose a name first.")
        for k, v in more.items():
            self._check(about, k, v)
        # "is" comes last: cut off before it, nothing half made is left
        self.write([{"about": about, "kind": k, "value": v, "by": by.strip()} for k, v in {**more, "is": kind}.items()])
        return about

    def remove(self, about: str, *, by: str) -> None:
        """Remove a person, place, event or group. Its links disappear with it; undo with bring_back()."""
        self.say(about, "is", ids.type_of(about), by=by, no=True, replace=True)

    def bring_back(self, about: str, *, by: str) -> None:
        self.say(about, "is", ids.type_of(about), by=by, replace=True)

    def join(self, extra: str, keep: str, *, by: str) -> None:
        """These two are the same person, place or event. Everything linked to `extra` shows under `keep`."""
        if ids.type_of(extra) != ids.type_of(keep) or extra == keep:
            raise CoreError("Only two of the same kind can be joined.")
        self.say(extra, "same", keep, by=by, replace=True)

    # ---- asking -----------------------------------------------------------------------------------------------------------------

    def answer(self, about: str, kind: str, key: str = "") -> dict:
        """One answer: {status, value, by or tool, sure, at, choices, suggestions}."""
        return facts.answer(self._standing(about).get((kind, key), []))

    def about(self, about: str) -> dict:
        """Everything known. A kind that can have several (people, stories, faces) is a dictionary by key."""
        found: dict = {}
        for (kind, key), those in self._standing(about).items():
            a = facts.answer(those)
            if a["status"] == facts.NONE:
                continue
            if kind == "face" and isinstance(a["value"], dict):
                a["value"] = {k: v for k, v in a["value"].items() if k != "v"}
                a["suggestions"] = []
            if kind in MANY:
                found.setdefault(kind, {})[key] = a
            else:
                found[kind] = a
        return found

    def history(self, about: str) -> list[dict]:
        """Every fact ever recorded about it, oldest first, each with state: counts, replaced or taken back."""
        those = self.index.facts_of(about)
        stand = facts.standing(those, self.index.dropped())
        counts = {f["id"] for f in stand}
        replaced = {r for f in stand for r in f.get("replaces") or ()}
        return [{**facts.brief(f), "kind": f["kind"], "key": f["key"], "batch": f["batch"], "copy": f["copy"],
                 "state": "taken back" if f["id"] not in counts else "replaced" if f["id"] in replaced else "counts"}
                for f in sorted(those, key=facts.order)]

    # ---- files --------------------------------------------------------------------------------------------------------------------

    def original(self, sha: str) -> Path | None:
        """The original on this copy. Another copy may keep it in another folder, so every recorded path is tried."""
        row = self.db.execute("SELECT paths, size FROM items WHERE sha=?", (sha,)).fetchone()
        for path in json.loads(row[0]) if row else ():
            for name in reversed(both_names(path, sha)):  # the whole ID can't be mistaken
                full = self.path / name
                if safe.exists(full) and safe.size(full) == row[1]:
                    return full
        return None

    def viewing(self, sha: str, page: int = 1) -> Path | None:
        """The copy for looking at (JPEG or MP4), or the original when a browser can play it as it is."""
        row = self.db.execute("SELECT type, turn, name FROM items WHERE sha=?", (sha,)).fetchone()
        if not row:
            return None
        found = self.path / viewing_name(sha, row[0], row[1], page)
        if safe.exists(found):
            return found
        original = self.original(sha) if row[0] in ("video", "sound", "document") else None
        return original if original and original.suffix.lower() in (".mp4", ".m4v", ".mp3", ".m4a", ".pdf", ".txt", ".md") else None

    def thumb(self, sha: str) -> Path | None:
        """A small picture (320 pixels), made again from the viewing copy when it is missing."""
        from kinfolio.core import picture
        row = self.db.execute("SELECT type, turn FROM items WHERE sha=?", (sha,)).fetchone()
        return picture.thumb(self, sha, *row) if row else None

    def item(self, sha: str) -> dict | None:
        """The item's row in the index."""
        cursor = self.db.execute("SELECT * FROM items WHERE sha=?", (sha,))
        row = cursor.fetchone()
        return dict(zip([c[0] for c in cursor.description], row)) if row else None

    def rebuild(self) -> None:
        """Make the index again from the facts."""
        try:
            self.index.rebuild()
        except OSError as problem:
            raise CoreError("The drive is full. Make room, then make the index again." if safe.is_full(problem) else
                            f"A facts file can't be read ({problem.strerror or problem}), so the index stays as it is. Repair the archive from another copy first.") from None


def viewing_name(sha: str, type_: str, turn: int = 0, page: int = 1) -> str:
    if type_ in ("video", "sound"):
        return f"viewing/{fan(sha)}/{sha}{'.mp4' if type_ == 'video' else '.m4a'}"
    return f"viewing/{fan(sha)}/{sha}{f'.p{page}' if page > 1 else ''}{f'.t{turn}' if turn else ''}.jpg"


def both_names(path: str, sha: str) -> tuple[str, str]:
    """The path of an original, and the one with the whole ID, which is used when two different files would have the same path."""
    folder, slash, name = path.rpartition("/")
    return path, folder + slash + (name if f"~{sha}" in name else name.replace(f"~{sha[:8]}", f"~{sha}"))


def _by_subject(changes: list[dict]) -> dict[str, list[dict]]:
    found: dict[str, list[dict]] = {}
    for c in changes:
        found.setdefault(c["about"], []).append(c)
    return found
