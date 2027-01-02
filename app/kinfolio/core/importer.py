"""Adding a folder: one press. Every file is copied, checked, described and made ready for looking at.

    job = Job("Import").start(importer.add_folder, a, "E:/Holiday 1987", by="Ruth")

The facts about a file are written last, so an item either is there completely or not at all. A stopped import is started again by
calling it with the same folder: what was finished is skipped quickly. The folder itself is only ever read.
"""
import json
import os
import re
import threading
import time
import traceback
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kinfolio.core import clues, documents, edtf, facts, ids, jobs, outside, paths, picture, safe, video
from kinfolio.core.archive import both_names
from kinfolio.core.paths import CoreError

SYSTEM = {"thumbs.db", "ehthumbs.db", "ehthumbs_vista.db", "desktop.ini", ".ds_store", ".picasa.ini", "picasa.ini"}
SYSTEM_FOLDERS = {"$recycle.bin", "system volume information", "@eadir", ".git", "__macosx"}
RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
TREES = {".ged", ".gedcom", ".rmtree"}
FULL = "The drive is full. What was added so far is safe. Make room, then import the same folder again: it goes on where it stopped."


def name_of(folder: Path) -> str:
    """What to call the folder that is added. A whole drive or card has no folder name: "Drive E", or the name of the share."""
    drive = folder.drive.rstrip("\\").rpartition("\\")[2]
    return folder.name or (f"Drive {drive[0].upper()}" if drive.endswith(":") else drive) or str(folder)


def type_of(name: str) -> str | None:
    suffix = Path(name).suffix.lower()
    for type_, those in (("photo", picture.PHOTOS), ("video", video.VIDEOS), ("sound", video.SOUNDS), ("document", documents.DOCUMENTS)):
        if suffix in those:
            return type_
    return None


def clean(name: str, longest: int = 80) -> str:
    """A name that is allowed on every drive."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f~]+', "_", facts.tidy(name)).strip(" .")[:longest].strip(" .") or "unnamed"
    return "_" + name if name.lower().split(".")[0] in RESERVED else name


def why_left(path: Path, size: int) -> str:
    """Why a file isn't added, or "" when it is."""
    if not type_of(path.name):
        return "a box of files: unpack it first, then add the folder" if path.suffix.lower() in (".zip", ".rar", ".7z", ".tar", ".gz") else "not a photo, video, sound or document"
    return "" if size else "the file is empty"


def _is_archive(folder: Path) -> bool:
    return os.path.isfile(safe.long(folder / "archive.json")) and os.path.isdir(safe.long(folder / "facts"))


def is_kinfolio(folder: Path) -> bool:
    """Whether this folder is a KinFolio, or the archive in one."""
    return _is_archive(Path(folder)) or _is_archive(Path(folder) / "archive")


def walk(folder: Path):
    """Yield (path, stat, problem). Links are not followed, and what Windows or a Mac made for itself is left out."""
    waiting = [Path(folder)]
    while waiting:
        here = waiting.pop()
        try:
            with os.scandir(safe.long(here)) as listing:
                entries = sorted(listing, key=lambda e: e.name.lower())
        except OSError as problem:
            yield here, None, f"the folder could not be opened ({problem.strerror})"
            continue
        inside = []
        for entry in entries:
            path = Path(os.path.join(here, entry.name))
            try:
                if entry.is_symlink() or entry.is_junction():
                    yield path, None, "a link, not followed"
                elif entry.is_dir():
                    if is_kinfolio(path):
                        yield path, None, "a KinFolio of its own: bring it in with Merge, on the page Drives"
                    elif entry.name.lower() not in SYSTEM_FOLDERS:
                        inside.append(path)
                elif entry.name.lower() not in SYSTEM and not entry.name.startswith("._"):
                    yield path, os.stat(safe.long(path)), ""
            except OSError as problem:
                yield path, None, f"could not be read ({problem.strerror})"
        waiting.extend(reversed(inside))


def unfinished(a) -> dict | None:
    """The import that was stopped, to offer "Continue": {folder, name, by, import, there}. It is kept in cache/ only."""
    try:
        found = json.loads((a.cache / "unfinished-import.json").read_text("utf-8"))
        return {**found, "there": os.path.isdir(safe.long(found["folder"]))}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def forget_unfinished(a) -> None:
    (a.cache / "unfinished-import.json").unlink(missing_ok=True)


class _File:
    """What happened to one file: added, known (already in the archive), or left (with a reason)."""

    def __init__(self, path: Path, folder: str, stat=None, left: str = "", coded: bool = False):
        self.coded = coded      # its name is a number of some collection: no date is read from it
        self.path, self.folder, self.stat, self.left = path, facts.tidy(folder), stat, left
        self.name = facts.tidy(path.name)
        self.sha, self.state, self.facts, self.type = "", "left" if left else "", [], None


def add_folder(job, a, folder, *, by: str, name: str = "", then=("alike", "places", "faces", "text"), workers: int = 0) -> dict:
    """The work of an import. Returns the report: {import, name, added, known, left, by_type, trees, problems, seconds}.

    then: what to do afterwards with the new items: "alike" (look-alikes), "places" (known places by GPS), "faces" and "text" (printed text,
    when a tool for it is on the drive). Every one of them can also be started by itself later.
    """
    folder = Path(folder)
    if not os.path.isdir(safe.long(folder)):
        raise CoreError(f"There is no folder {folder}.")
    if not by.strip():
        raise CoreError("Who is adding this? Choose a name first.")
    inside = os.path.abspath(folder).lower() + os.sep
    if inside.startswith(os.path.abspath(a.path).lower() + os.sep) or (os.path.abspath(a.path).lower() + os.sep).startswith(inside):
        raise CoreError("That folder holds the archive itself. Choose the folder with the new files.")
    if is_kinfolio(folder) or any(_is_archive(p) for p in folder.parents):
        raise CoreError("That is a KinFolio of its own. Bring it in with Merge, on the page Drives: then everything known about the photos comes along.")
    if missing := paths.missing():
        raise CoreError(missing)
    began, before = time.monotonic(), unfinished(a)
    again = bool(before and os.path.normcase(before["folder"]) == os.path.normcase(str(folder)))
    import_, name = (before["import"], before["name"]) if again else (ids.new("import"), name or name_of(folder))
    if before:
        for part in ("originals", "viewing", "lasting"):
            safe.sweep(a.path / part)
    safe.write(a.cache / "unfinished-import.json", json.dumps({"folder": str(folder), "name": name, "by": by, "import": import_}))
    if a.answer(import_, "is")["status"] == facts.NONE:
        a.write([{"about": import_, "kind": "name", "value": name, "by": by}, {"about": import_, "kind": "is", "value": "import", "by": by}])

    job.say("Looking through the folder")
    files, size, top = [], 0, name_of(folder)
    for path, stat, problem in walk(folder):
        job.check()
        relative = path.parent.relative_to(folder).as_posix() if path != folder else "."
        files.append(_File(path, top if relative == "." else f"{top}/{relative}", stat, problem))
        size += stat.st_size if stat else 0
    report = {"import": import_, "name": name, **_take(job, a, files, import_, by, workers)}
    if again:  # counts of the whole import, also of what was added before it was stopped
        report["added_before"] = max(0, a.db.execute("SELECT count(*) FROM items WHERE import=?", (import_,)).fetchone()[0] - report["added"])
    report["seconds"] = round(time.monotonic() - began, 1)
    a.write([{"about": import_, "kind": "report", "value": {k: report[k] for k in ("files", "added", "known", "left", "by_type")}, "by": by}])
    forget_unfinished(a)
    report["then"] = follow_up(job, a, then)
    return report


def add_files(job, a, paths_: list[Path], *, by: str, name: str, coded=()) -> tuple[dict[Path, str], dict | None]:
    """Add only these files, such as the pictures that a family tree names. Returns ({path: item ID}, the report), without a report when all of them were here already.
    After a stop: simply ask it again, and it goes on where it was.
    coded: those whose names are numbers of some collection, such as 30955_165945-04138.jpg."""
    if missing := paths.missing():
        raise CoreError(missing)
    before, ids_, new = {(p, s, c): sha for p, s, c, sha in a.db.execute("SELECT path, size, changed, sha FROM seen")}, {}, []
    for path in dict.fromkeys(paths_):
        stat = os.stat(safe.long(path))
        sha = before.get((_place(path), stat.st_size, stat.st_mtime_ns))
        if sha and a.item(sha) and a.original(sha):
            ids_[path] = sha
        else:
            new.append(_File(path, name_of(path.parent), stat, coded=path in coded))
    if not new:
        return ids_, None
    import_ = ids.new("import")
    a.write([{"about": import_, "kind": "name", "value": name, "by": by}, {"about": import_, "kind": "is", "value": "import", "by": by}])
    report = {"import": import_, "name": name, **_take(job, a, new, import_, by)}
    a.write([{"about": import_, "kind": "report", "value": {k: report[k] for k in ("files", "added", "known", "left", "by_type")}, "by": by}])
    return {**ids_, **{f.path: f.sha for f in new if f.state in ("added", "known")}}, report


def _take(job, a, files: list, import_: str, by: str, workers: int | None = None) -> dict:
    """Put these files in the archive, several at once, and say what became of them."""
    known = {(p, s, c): sha for p, s, c, sha in a.db.execute("SELECT path, size, changed, sha FROM seen")}
    need = sum(f.stat.st_size for f in files if f.stat and type_of(f.name) and (_place(f.path), f.stat.st_size, f.stat.st_mtime_ns) not in known)
    if need * 1.1 > safe.free(a.path):
        raise CoreError(f"There is not enough room: about {need * 1.1 / 1e9:.1f} GB is needed and {safe.free(a.path) / 1e9:.1f} GB is free.")

    job.say("Adding", 0, len(files))
    adder = _Adder(a, job, import_, by, known)
    pool = ThreadPoolExecutor(workers or max(2, min(8, (os.cpu_count() or 4) - 2)), "kinfolio-import")
    waiting: deque = deque()
    try:
        for f in files:
            job.check()
            waiting.append(pool.submit(adder.one, f))
            while len(waiting) > 32 or waiting and waiting[0].done():
                adder.done(waiting.popleft().result())
            if adder.full:
                break
        while waiting:
            job.check()
            adder.done(waiting.popleft().result())
        adder.flush()
        for f in [f for f in files if f.state == "known" and not a.item(f.sha)]:  # the same file elsewhere went first, and could not be read
            job.check()
            f.state = ""
            adder.batch.append(adder.one(f))
        adder.flush()
        if adder.full:
            raise CoreError(FULL)
    finally:
        for later in waiting:
            later.cancel()
        pool.shutdown(wait=True)
        for later in waiting:  # what the workers had finished when Stop was pressed is kept
            if later.done() and not later.cancelled() and not later.exception():
                adder.done(later.result())
        adder.flush(last=True)
    _pairs(a, import_)
    unplayable = make_playable(job, a, import_)["failed"]
    report = {"files": len(files), "added": 0, "known": 0, "left": 0, "by_type": {}, "trees": [], "problems": []}
    for f in files:
        report[f.state] += 1
        if f.state == "added":
            report["by_type"][f.type] = report["by_type"].get(f.type, 0) + 1
        if f.state == "left" or f.left:
            report["problems"].append({"file": f"{f.folder}/{f.name}", "why": f.left})
        if f.sha and f.path.suffix.lower() in TREES:
            report["trees"].append(f.sha)
    report["problems"] += [{"file": f"{p['folder']}/{p['name']}", "why": f"added, but it can't be played here: {p['why']}"} for p in unplayable]
    return report


def follow_up(job, a, then=("alike", "places", "faces", "text")) -> dict:
    """The work after an import. One part that fails doesn't stop the others."""
    from kinfolio.core import addons, faces, lookalike, places
    did = {}
    for part in then:
        job.check()
        try:
            if part == "alike":
                did[part] = lookalike.compare(a, job)
            elif part == "places":
                did[part] = places.suggest(a)
            elif part == "faces":
                did[part] = faces.search(job, a)
            elif part == "text":
                did[part] = addons.read_new(job, a)
        except InterruptedError:
            raise
        except (CoreError, outside.ToolProblem) as problem:
            did[part] = safe.why(problem)
        except Exception as problem:  # noqa: BLE001
            traceback.print_exc()
            did[part] = f"This didn't work: {safe.why(problem)}"
    return did


class _Adder:
    def __init__(self, a, job, import_: str, by: str, known: dict):
        self.a, self.job, self.import_, self.by, self.known = a, job, import_, by, known
        self.claimed: dict[str, _File] = {}
        self.lock = threading.Lock()
        self.batch: list[_File] = []
        self.full = False
        self.last = time.monotonic()

    def one(self, f: _File) -> _File:
        """Everything for one file, in a worker thread. Nothing is known about it until its facts are written by done()."""
        if f.state:
            return f
        if self.full:
            f.state, f.left = "left", "the drive is full"
            return f
        try:
            self._one(f)
            return f
        except InterruptedError:
            f.state, f.left = "left", "stopped"
        except Exception as problem:  # noqa: BLE001  one odd file never stops the others
            self.full = self.full or self._no_room(problem)
            f.state, f.left = "left", f"could not be added: {safe.why(problem)}"
        with self.lock:
            if self.claimed.get(f.sha) is f:
                del self.claimed[f.sha]
        return f

    def _no_room(self, problem: BaseException) -> bool:
        """A full drive also shows as a program in tools/ that could not write."""
        return safe.is_full(problem) or safe.free(self.a.path) < 1_000_000

    def _details(self, f: _File, path) -> dict:
        """What the file says about itself. When that can't be read, it is said, and the file is added all the same."""
        if f.type == "document" and f.path.suffix.lower() != ".pdf":
            return {}
        try:
            return outside.exif.read(path)
        except outside.ToolProblem as problem:
            f.left = f"added, but its own details could not be read: {safe.why(problem)}"
            return {}

    def _one(self, f: _File) -> None:
        name, stat = f.name, f.stat
        f.type = type_of(name)
        if why := why_left(f.path, stat.st_size):
            f.state, f.left = "left", why
            return
        f.sha = self.known.get((_place(f.path), stat.st_size, stat.st_mtime_ns)) or safe.sha256(f.path, self.job.stopped)
        with self.lock:
            first = f.sha not in self.claimed
            if first:
                self.claimed[f.sha] = f
        if not first:
            f.state = "known"
            return
        if row := self.a.db.execute("SELECT paths FROM items WHERE sha=?", (f.sha,)).fetchone():
            if not self.a.original(f.sha):  # known, but its original is lost on this drive: here it is again
                names = both_names(json.loads(row[0])[0], f.sha)
                try:
                    safe.copy(f.path, self.a.path / names[0], f.sha, self.job.stopped)
                except FileExistsError:
                    safe.copy(f.path, self.a.path / names[1], f.sha, self.job.stopped)
            f.state = "known"
            return
        plain = str(f.path) == facts.tidy(str(f.path))  # ExifTool can't be told a name with half letters: it reads the copy instead
        meta = self._details(f, f.path) if plain else {}
        dates = clues.dates(meta, "" if f.coded else name, f.folder)
        year = next((edtf.year(d["value"]) for d in dates if (1 if d["sure"] is None else d["sure"]) >= 0.6), None)
        parent = clean(f.folder.split("/")[-1], 60)
        path = f"originals/{year or 'Undated'}/{parent}/{clean(f.path.stem)}~{f.sha[:8]}{f.path.suffix.lower()}"
        try:
            safe.copy(f.path, self.a.path / path, f.sha, self.job.stopped)
        except FileExistsError:  # two different files with the same name and the same first eight letters
            path = both_names(path, f.sha)[1]
            safe.copy(f.path, self.a.path / path, f.sha, self.job.stopped)
        safe.step("original")
        if not plain:
            meta = self._details(f, self.a.path / path)
            dates = clues.dates(meta, "" if f.coded else name, f.folder)
        value = {"name": name, "folder": f.folder, "path": path, "size": stat.st_size, "type": f.type, "import": self.import_,
                 "camera": clues.camera(meta), "live": clues.live(meta)}
        text = ""
        try:
            original = self.a.path / path
            if f.type == "photo":
                value.update(picture.make_viewing(self.a, f.sha, original))
                picture.make_lasting(self.a, f.sha, original)
            elif f.type in ("video", "sound"):
                info = video.probe(original)
                value.update({k: info[k] for k in ("seconds", "width", "height") if info.get(k)})
            else:
                text, pages = documents.text(original)
                value["pages"] = pages or meta.get("PDF:PageCount")
            if f.type != "photo":
                picture.thumb(self.a, f.sha, f.type)
        except Exception as problem:  # noqa: BLE001  kept all the same: the original is what matters
            if self._no_room(problem):
                raise
            why = safe.why(problem)      # kept in the facts for ever, and on every copy: never a path of this PC
            f.left = f"added, but it can't be shown: {why}"
            value["broken"] = why
        value = {k: v for k, v in value.items() if v not in (None, "")}
        for d in dates:
            f.facts.append({"about": f.sha, "kind": "date", **d})
        if spot := clues.position(meta):
            f.facts.append({"about": f.sha, "kind": "position", "value": spot, "tool": "gps", "note": "from the file"})
        if title := clues.title(meta):
            f.facts.append({"about": f.sha, "kind": "title", "value": title, "tool": "file", "note": "written in the file"})
        if text.strip():
            f.facts.append({"about": f.sha, "kind": "text", "value": text, "tool": "file-text", "note": "the text in the file itself"})
        # the item itself comes last: when the writing is cut off before it, the file counts as not added, and its clues aren't lost
        f.facts.append({"about": f.sha, "kind": "item", "key": self.import_, "value": value, "by": self.by})
        f.state = "added"

    def done(self, f: _File) -> None:
        self.job.step()
        self.batch.append(f)
        if len(self.batch) >= 50 or time.monotonic() - self.last > 2:
            self.flush()

    def flush(self, last: bool = False) -> None:
        """Write the facts of the files that are finished, all in one go."""
        batch, self.batch, self.last = self.batch, [], time.monotonic()
        if not batch:
            return
        with self.a.index.write():
            self.a.write([fact for f in batch for fact in f.facts])
            others = []
            for f in batch:
                f.facts = []
                if f.state == "known":
                    row = self.a.db.execute("SELECT name, folder FROM items WHERE sha=?", (f.sha,)).fetchone()
                    if not row and not last:
                        self.batch.append(f)  # the same file under another name isn't finished yet
                    elif row and row != (f.name, f.folder):
                        others.append({"about": f.sha, "kind": "found", "key": f"{f.folder}/{f.name}", "value": {"name": f.name, "folder": f.folder}, "sure": None})
            if others:  # another name or folder may hold a clue, so it is kept
                self.a.suggest_many(others, tool="import")
            self.a.db.executemany("INSERT OR REPLACE INTO seen VALUES(?,?,?,?)", [
                (_place(f.path), f.stat.st_size, f.stat.st_mtime_ns, f.sha) for f in batch if f.state in ("added", "known")])
        safe.step("flush")


def _place(path) -> str:
    """A path as text that can be stored, whatever letters are in it."""
    return str(path).encode("utf-8", "backslashreplace").decode("utf-8")


def _pairs(a, import_: str) -> None:
    """A phone's photo and its few seconds of video, and a scan with the back of the same photo (name and name_b)."""
    offers, live, names = [], {}, {}
    for sha, name, folder, type_ in a.db.execute("SELECT sha, name, folder, type FROM items WHERE import=?", (import_,)):
        names[(folder.lower(), name.lower())] = sha
        if type_ in ("photo", "video"):
            mark = next((f["value"].get("live") for f in a.index.facts_of(sha) if f["kind"] == "item" and f["value"].get("live")), None) if name.lower().endswith((".heic", ".jpg", ".jpeg", ".mov", ".mp4")) else None
            if mark:
                live.setdefault(mark, {})[type_] = sha
    for pair in live.values():
        if len(pair) == 2:
            offers += [{"about": pair["photo"], "kind": "pair", "key": pair["video"], "value": "live"}, {"about": pair["video"], "kind": "pair", "key": pair["photo"], "value": "still"}]
    for (folder, name), sha in names.items():
        stem, dot, suffix = name.rpartition(".")
        front = names.get((folder, f"{stem[:-2]}.{suffix}")) if stem.endswith("_b") else None
        if front:
            offers += [{"about": front, "kind": "pair", "key": sha, "value": "back"}, {"about": sha, "kind": "pair", "key": front, "value": "front"}]
    a.suggest_many(offers, tool="import")


def make_playable(job, a, import_: str | None = None) -> dict:
    """Make the viewing copies of videos and sounds that need one. This can take long, so it comes after everything is safely in."""
    where, values = ("AND import=?", (import_,)) if import_ else ("", ())
    rows = a.db.execute(f"SELECT sha, type, name, folder FROM items WHERE type IN ('video','sound') {where}", values).fetchall()
    job.say("Making videos ready to play", 0, len(rows))
    made, failed = 0, []
    for sha, type_, name, folder in rows:
        job.check()
        try:
            original = a.original(sha)
            if original:
                made += video.make_viewing(a, sha, original, type_, job.stopped) is not None
        except (OSError, ValueError, outside.ToolProblem) as problem:
            if isinstance(problem, InterruptedError):
                raise
            if safe.is_full(problem) or safe.free(a.path) < 1_000_000:
                raise CoreError(FULL) from None
            failed.append({"sha": sha, "name": name, "folder": folder, "why": safe.why(problem)})
        job.step()
    return {"made": made, "failed": failed}


def add_file(a, path, *, by: str, folder: str = "Added one by one") -> str:
    """Add a single file, such as a family tree, without the rest of its folder. Returns its item ID."""
    path = Path(path)
    if not os.path.isfile(safe.long(path)):
        raise CoreError(f"There is no file {path}.")
    if missing := paths.missing():
        raise CoreError(missing)
    import_ = ids.derived("import", a.copy, "single files")
    if a.answer(import_, "is")["status"] == facts.NONE:
        a.write([{"about": import_, "kind": "name", "value": folder, "by": by}, {"about": import_, "kind": "is", "value": "import", "by": by}])
    adder = _Adder(a, jobs.quiet(), import_, by, {})
    f = adder.one(_File(path, folder, os.stat(safe.long(path))))
    if f.state == "left":
        raise CoreError(FULL if adder.full else f"{path.name}: {f.left}.")
    adder.batch.append(f)
    adder.flush(last=True)
    if f.type in ("video", "sound"):
        try:
            video.make_viewing(a, f.sha, a.original(f.sha), f.type)
        except outside.ToolProblem:  # it is in the archive all the same; make_playable() tries it again
            pass
    return f.sha
