"""How a page's question reaches the archive. The plumbing for every call, file and background job.

    from kinfolio.web import call, files, CoreError

    @call("person/say")                         # POST /api/person/say, with a JSON object; answers with a JSON object
    def say(k, ask):
        return k.a.say(ask.need("person"), ask.need("kind"), ask.get("value"), by=k.by)

    @files("thumb")                             # GET /m/<media key>/thumb/<part>/<part>, for <img> and <video>
    def thumb(k, sha):
        return k.a.thumb(sha)                   # a Path, File(...), or None for "not there"

    k.jobs.add("Adding photos", importer.add_folder, k.a, folder, by=k.by, doing="adding photos")      # long work

`k` is the desk: k.a the archive, k.by who is speaking, k.me who that is in the tree, k.tree(), k.jobs, k.settings, k.who.
A call never catches CoreError: its text goes to the page as it is. docs/DESIGN.md lists every call.
"""
import importlib
import json
import os
import threading
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import count
from pathlib import Path

from kinfolio import pc
from kinfolio.core import Archive, Busy, CoreError, edtf, family, importer, safe
from kinfolio.core.jobs import FULL, Job
from kinfolio.core.outside import ToolProblem

MODULES = ("basics", "importing", "media", "papers", "improve", "drives", "viewer", "relatives", "people", "naming", "items", "find", "things", "many", "review", "tools",
           "timeline", "events", "slides", "dating",
           "placemap", "rack", "activity",
           "welcome")
CALLS: dict[str, tuple] = {}
FILES: dict[str, object] = {}


class Opening(CoreError):
    pass


class NoName(CoreError):
    pass


class Ask(dict):
    """What the page sent."""

    def need(self, name: str):
        value = self.get(name)
        if value in (None, ""):
            raise CoreError(f"Something is missing: {name}.")
        return value


@dataclass
class File:
    """A file, or bytes, for the page. keep: seconds the browser may keep it without asking. save_as: download under this name."""
    path: Path | None = None
    data: bytes | None = None
    type: str = ""
    keep: int = 0
    save_as: str = ""


def _put(table: dict, name: str, what) -> None:
    if name in table:
        raise RuntimeError(f"{name} is there twice")
    table[name] = what


def call(name: str, archive: bool = True):
    """Make a function(k, ask) the answer to POST /api/<name>. archive=False: it also works while the archive isn't open."""
    def put(work):
        _put(CALLS, name, (work, archive))
        return work
    return put


def files(name: str):
    def put(work):
        _put(FILES, name, work)
        return work
    return put


def when(text) -> str:
    """A date as a person types it, as EDTF."""
    try:
        return edtf.read(str(text))
    except ValueError as problem:
        raise CoreError(str(problem)) from None


def explain(problem: BaseException) -> tuple[int, dict]:
    """A problem as (HTTP code, answer). `code` is for the page, `error` is the sentence to show."""
    for kind, number, code in ((Opening, 503, "opening"), (NoName, 400, "who"), (Busy, 409, "busy")):
        if isinstance(problem, kind):
            return number, {"error": str(problem), "code": code}
    if safe.is_full(problem):
        return 507, {"error": FULL, "code": "full"}
    if isinstance(problem, (CoreError, ToolProblem)):
        return 400, {"error": str(problem), "code": "say"}
    traceback.print_exception(problem)
    return 500, {"error": f"Something went wrong inside KinFolio: {problem}", "code": "wrong"}


class Settings:
    """What this KinFolio remembers for itself, in local/settings.json on the drive. Never in the archive, and never copied to another drive. Not who is using it: that is Who."""

    def __init__(self, folder: Path):
        self.path, self.lock = folder / "local" / "settings.json", threading.Lock()
        try:
            found = json.loads(self.path.read_text("utf-8"))
            self.all = found if isinstance(found, dict) else {}
        except (OSError, ValueError):
            self.all = {}

    def get(self, name: str, other=None):
        return self.all.get(name, other)

    def set(self, **what) -> None:
        with self.lock:
            self.all = {k: v for k, v in {**self.all, **what}.items() if v is not None}
            safe.write(self.path, json.dumps(self.all, ensure_ascii=False, indent=1))


class Who:
    """Who uses KinFolio on this PC: {"by", "me", "looking", "known"} for each archive (the ID of this copy), in who.json in pc.own_folder(). Not on the drive: a drive goes from hand to hand.

    `by` is the name that changes are recorded with, `me` that person in the tree. `looking`: they chose "Just looking". `known`: everybody who said so here, the latest first.
    Without anything stored it is somebody's first visit."""

    def __init__(self, folder: Path):
        self.path, self.lock, self.copy, self.now = Path(folder) / "who.json", threading.Lock(), "", {}

    def _all(self) -> dict:
        try:
            found = json.loads(self.path.read_text("utf-8"))
            return found if isinstance(found, dict) else {}
        except (OSError, ValueError):
            return {}

    def open(self, copy: str, settings: Settings) -> None:
        """Which archive it is about. What an earlier KinFolio kept on the drive moves to this PC."""
        self.copy = copy
        found = self._all().get(copy)
        self.now = found if isinstance(found, dict) else {}
        if settings.get("by"):
            if not self.now:
                self.set(**{n: settings.get(n) for n in ("by", "me", "known")})
            settings.set(by=None, me=None, known=None)

    def get(self, name: str, other=None):
        return self.now.get(name, other)

    def set(self, **what) -> None:
        with self.lock:
            self.now = {n: v for n, v in {**self.now, **what}.items() if v not in (None, False)}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            safe.write(self.path, json.dumps({**self._all(), self.copy: self.now}, ensure_ascii=False, indent=1))


class Jobs:
    """Long work, one after the other: a second one waits its turn. The page asks jobs/list how far they are."""

    def __init__(self, running: dict):
        self.running, self.all, self.waiting = running, [], []
        self.numbers, self.lock, self.wake = count(1), threading.RLock(), threading.Event()
        threading.Thread(target=self._work, daemon=True, name="kinfolio jobs").start()

    def add(self, name: str, work, /, *arguments, doing: str = "", kind: str = "", page: str = "", once: bool = False, quiet: bool = False, **named) -> dict:
        """Runs work(job, *arguments, **named). Answers {"job": id}, which the page follows.
        doing: "adding photos", for "KinFolio is still adding photos". page: where the result is shown, "#add".
        once: when one of this kind is already waiting, that one will do.
        quiet: nobody asked for it. It isn't shown, KinFolio can close while it runs, and it stops for any other work."""
        with self.lock:
            if not quiet:
                self.stop_quiet(0)
            if once and (same := next((j for j in self.waiting if j["kind"] == kind), None)):
                return {"job": same["id"]}
            job = Job(name)
            job.state = "waiting"
            entry = {"id": f"j{next(self.numbers)}", "kind": kind, "page": page, "job": job, "doing": doing or "working", "quiet": quiet, "do": (work, arguments, named)}
            self.all.append(entry)
            self.waiting.append(entry)
            if not quiet:
                self.running[entry["id"]] = entry["doing"]
            ended = [j for j in self.all if j["job"].state in ("done", "stopped", "failed")]
            for old in ended[:-20]:
                self.all.remove(old)
        self.wake.set()
        return {"job": entry["id"]}

    def _work(self) -> None:
        while True:
            self.wake.wait()
            with self.lock:
                entry = self.waiting.pop(0) if self.waiting else None
                if not entry:
                    self.wake.clear()
                    continue
                entry["job"].state = "running"
            work, arguments, named = entry.pop("do")
            entry["job"].run(work, *arguments, **named)
            self.running.pop(entry["id"], None)

    def list(self) -> list[dict]:
        with self.lock:
            return [{"id": j["id"], "kind": j["kind"], "page": j["page"], **j["job"].status()} for j in self.all if not j["quiet"]]

    def state(self, id_: str) -> str | None:
        return next((j["job"].state for j in list(self.all) if j["id"] == id_), None)

    def stop_quiet(self, seconds: float = 10) -> None:
        """Stop what nobody asked for, and wait that long until it has."""
        those = [j for j in list(self.all) if j["quiet"] and j["job"].state in ("waiting", "running", "stopping")]
        for j in those:
            self.stop(j["id"])
        end = time.monotonic() + seconds
        while any(j["job"].state in ("running", "stopping") for j in those) and time.monotonic() < end:
            time.sleep(.05)

    def stop(self, id_: str) -> None:
        with self.lock:
            for j in self.all:
                if j["id"] == id_:
                    if j in self.waiting:
                        self.waiting.remove(j)
                        j["job"].state = "stopped"
                        self.running.pop(id_, None)
                    elif j["job"].state == "running":
                        j["job"].stop()

    def forget(self, id_: str) -> None:
        with self.lock:
            self.all = [j for j in self.all if j["id"] != id_ or j["job"].state in ("waiting", "running", "stopping")]

    def stop_all(self) -> None:
        for j in list(self.all):
            self.stop(j["id"])


class Desk:
    """One for the whole server. The archive opens in the background: the page is there first."""

    def __init__(self, root: Path, data: Path, running: dict, media: str):
        self.root, self.data, self.media = Path(root), Path(data), media    # root: the program. data: where archive/ is, usually the same
        self.settings, self.jobs = Settings(self.data), Jobs(running)
        self.who = Who(self.data / "local" / "pc" if self.data != self.root and not os.environ.get("KINFOLIO_PC") else pc.own_folder())     # a test never writes in the real one
        self.state, self.text, self.count, self.error = "opening", "Opening the archive", 0, ""
        self.version = 0            # goes up with every change
        self.kept: dict = {}
        self._a, self.lock = None, threading.RLock()

    def open(self) -> None:
        self.state, self.text, self.error = "opening", "Opening the archive", ""
        try:
            a = Archive.open(self.data, self._progress)
            self._watch(a)
            self.who.open(a.copy, self.settings)
            self._a, self.state = a, "ready"
            self._catch_up(a)
        except Exception as problem:  # noqa: BLE001
            self.state, self.error = "failed", explain(problem)[1]["error"]

    def _catch_up(self, a) -> None:
        """Look-alikes are kept in the index only: on a new copy they have to be worked out once."""
        if a.db.execute("SELECT 1 FROM items WHERE look IS NOT NULL AND item NOT IN (SELECT item FROM compared) LIMIT 1").fetchone():
            self.jobs.add("Getting this copy ready", importer.follow_up, a, then=("alike", "places"), kind="follow", doing="getting this copy ready", once=True)

    def _progress(self, text: str = "", number: int = 0, *_) -> None:
        self.text, self.count = str(text), number

    def _watch(self, a) -> None:
        write = a.index.write

        @contextmanager
        def counted():
            try:
                with write() as db:
                    yield db
            finally:
                self.version += 1
        a.index.write = counted

    def close(self) -> None:
        self.jobs.stop_quiet()
        if self._a:
            a, self._a, self.state = self._a, None, "closed"
            a.close()

    @property
    def a(self) -> Archive:
        if self._a:
            return self._a
        if self.state == "failed":
            raise CoreError(self.error)
        raise Opening("KinFolio is still opening the archive.")

    @property
    def by(self) -> str:
        """Who is speaking: every change needs it."""
        if not (name := self.who.get("by")):
            raise NoName("Say who you are first, so KinFolio can remember who said what.")
        return name

    @property
    def me(self) -> str | None:
        """The person in the tree who is speaking, or None."""
        return self.root_of(self.who.get("me"))

    def root_of(self, person: str | None) -> str | None:
        """The ID that is shown: people who were joined have one. None when there is no such person any more."""
        row = self.a.db.execute("SELECT root FROM entities WHERE id=?", (person or "",)).fetchone()
        there = row and self.a.db.execute("SELECT 1 FROM entities WHERE id=? AND type<>''", (row[0],)).fetchone()
        return row[0] if there else None

    def keep(self, name, make):
        """The answer of make(), kept until something changes in the archive."""
        with self.lock:
            now = (self.version, self.a.index.path)
            if self.kept.get("now") != now:
                self.kept = {"now": now}
            if name not in self.kept:
                self.kept[name] = make()
            return self.kept[name]

    def tree(self) -> family.Tree:
        return self.keep("tree", lambda: family.Tree(self.a))

    def relation(self, person: str) -> dict | None:
        """What this person is to the one who is speaking: {word, sentence, path, blood}. None when nobody said who they are."""
        me = self.me
        if not me or me not in self.tree().people or person not in self.tree().people:
            return None
        return self.keep(("relation", me, person), lambda: family.relationship(self.a, me, person, self.tree()))

    def answer(self, name: str, body: dict) -> dict:
        if name not in CALLS:
            return None
        work, archive = CALLS[name]
        if archive:
            self.a
        found = work(self, Ask(body))
        return {"ok": True} if found is None else found

    def file(self, name: str, parts: list[str]) -> File | None:
        if name not in FILES:
            return None
        found = FILES[name](self, *parts)
        return File(path=found) if isinstance(found, (Path, str)) else found


def load() -> None:
    for name in MODULES:
        importlib.import_module(f"kinfolio.web.{name}")


