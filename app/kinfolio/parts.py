"""The parts of KinFolio that come from others (app/parts.json): what is here, getting and updating them.

This module must work when lib/ and tools/ are empty, so it uses the standard library only, and nothing of kinfolio/core or kinfolio/web.

How a part arrives, each step in a folder of its own under local/parts, which is on the same drive and doesn't go along with a copy:

    fetch/    what is being downloaded. It stays after Stop, so that it goes on from there
    work/     a part that is being unpacked and tried: started once, by another process
    ready/    complete and tried. It waits until nothing uses the old one: the next start (App.open), before anything of lib/ is loaded
    before/   the version before. It is put back when the new one doesn't start in its place, or when somebody asks
    swap.json written before the first file moves. When the drive is pulled out halfway, the next start reads it and goes on, or goes back

A part that isn't here at all needs no waiting: it goes in at once. Nothing is ever fetched by itself, and nothing that arrives is unpacked or started before its size
and SHA-256 are those of the list.
"""
from __future__ import annotations

import fnmatch
import hashlib
import http.client
import importlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

from kinfolio import pc

CALLS: dict = {}
BLOCK = 256 * 1024
PLACES = ("lib", "tools")   # a part never goes anywhere else
MOST_FILES = 20_000
WAIT = 20                   # seconds without a sound from the other side
MOVE_SECONDS = 10           # a KinFolio that is just stopping may hold a file a little longer, and so may a virus scanner


class PartsError(Exception):
    """Something to tell the person, in plain words."""


class Offline(PartsError):
    """The other side can't be reached: trying the next part makes no sense."""


class Stopped(Exception):
    pass


def call(name: str):
    """Make a function(app, ask) the answer to POST /api/parts/<name>. app is the App of server.py."""
    def put(work):
        CALLS[name] = work
        return work
    return put


def answer(app, name: str, ask: dict) -> tuple[int, dict]:
    """(HTTP code, answer), in the same shape as the other calls."""
    if name not in CALLS:
        return 404, {"error": f"No such call: parts/{name}"}
    try:
        return 200, CALLS[name](app, ask) or {"ok": True}
    except PartsError as problem:
        return 400, {"error": str(problem), "code": "say"}


@call("list")
def _list(app, ask):
    return app.parts.list()


@call("get")
def _get(app, ask):
    return app.parts.get(ask.get("names"))


@call("keep")
def _keep(app, ask):
    return app.parts.keep()


@call("stop")
def _stop(app, ask):
    app.parts.stop()


@call("back")
def _back(app, ask):
    app.parts.back(str(ask.get("name") or ""))


# ---- files ---------------------------------------------------------------------------------------------------------------------

def _long(path) -> Path:
    """The same path without Windows' limit of 260 letters."""
    text = os.path.abspath(path)
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return Path(text)
    return Path("\\\\?\\UNC\\" + text[2:] if text.startswith("\\\\") else "\\\\?\\" + text)


def _plain(path) -> str:
    """The path as other programs like it: the opposite of _long."""
    text = str(path)
    return "\\\\" + text[8:] if text.startswith("\\\\?\\UNC\\") else text.removeprefix("\\\\?\\")


def step(name: str) -> None:
    """Called at each point where the drive could be pulled out. Tests replace it."""


def _write(path: Path, what) -> None:
    """A small JSON file, whole or not at all."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with open(part, "w", encoding="utf-8") as file:
        json.dump(what, file, ensure_ascii=False, indent=1)
        file.flush()
        os.fsync(file.fileno())
    step(f"write {path.name}")
    _patiently(lambda: os.replace(part, path))


def _read(path: Path) -> dict:
    try:
        found = json.loads(path.read_text("utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _patiently(do, seconds: float | None = None):
    """Again for a while when Windows says that somebody still uses it."""
    end = time.monotonic() + (MOVE_SECONDS if seconds is None else seconds)
    while True:
        try:
            return do()
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(.2)


def _move(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    step(f"move {source.name}")
    _patiently(lambda: os.rename(source, target))       # never over something that is there: on Windows that is an error


def _inside(path: str) -> bool:
    """Whether a path of the list stays in lib/ or tools/."""
    parts = PurePosixPath(path).parts
    return len(parts) > 1 and parts[0] in PLACES and "\\" not in path and ":" not in path and not path.startswith("/") and ".." not in parts


# ---- the list ------------------------------------------------------------------------------------------------------------------

def manifest(root: Path) -> list[dict]:
    """The parts of app/parts.json. A list that can't be read is a PartsError; KinFolio itself goes on without it."""
    try:
        parts = json.loads((Path(root) / "app" / "parts.json").read_text("utf-8"))["parts"]
        for p in parts:
            if not re.fullmatch(r"[a-z0-9-]+", p["name"]) or not p["owns"] or not all(_inside(x) for x in (*p["owns"], *p["must"], p["folder"] + "/x")):
                raise ValueError(p["name"])
            p["title"], p["files"], p["checked"]        # noqa: B018  they have to be there
        return parts
    except (OSError, ValueError, KeyError, TypeError):
        raise PartsError("The list of KinFolio's parts, app/parts.json, is missing or damaged. Another copy of the drive has it too, and so has an update.") from None


def _there(root: Path, pattern: str) -> list[str]:
    """What fits this pattern, as paths from the root. No pattern, or one that fits nothing: []."""
    if "*" not in pattern:
        return [pattern] if (root / pattern).exists() else []
    return sorted(p.relative_to(root).as_posix() for p in root.glob(pattern))


def missing(root: Path) -> list[str]:
    """The needed parts that are not on this drive, by title. Asked often, so it only looks whether their files are there."""
    try:
        return [p["title"] for p in manifest(root) if p.get("needed") and not all(_there(Path(root), m) for m in p["must"])]
    except (PartsError, OSError):
        return []


def version_here(root: Path, part: dict) -> str | None:
    """The version on this drive. None: not here, or not whole. "": here, but it doesn't say which it is."""
    if not all(_there(root, m) for m in part["must"]):
        return None
    if part.get("version_in"):          # in the name of a file or folder
        found = []
        for pattern in part["version_in"]:
            fits = re.compile(re.escape(pattern).replace(re.escape("{version}"), r"([^/]+)"), re.IGNORECASE)
            names = [m[1] for name in _there(root, pattern.replace("{version}", "*")) if (m := fits.fullmatch(name))]
            if len(names) != 1:
                return ""
            found += names
        return ", ".join(found)
    size = lambda name: os.stat(root / name).st_size  # noqa: E731
    if part.get("sizes") and all((root / n).exists() and size(n) == s for n, s in part["sizes"].items()):
        return part["version"]
    said = _read(root / part["folder"] / "part.json")       # written along when KinFolio put it there. It counts for exactly those files
    try:
        if said.get("name") == part["name"] and said.get("version") and said.get("sizes") and all(size(n) == s for n, s in said["sizes"].items()):
            return str(said["version"])
    except OSError:
        pass
    return ""


def _order(version: str) -> list[int]:
    return [int(n) for n in re.findall(r"\d+", version)] if re.fullmatch(r"[\d.]+", version or "") else []


# ---- fetching ------------------------------------------------------------------------------------------------------------------

def _allowed(address: str, test: bool) -> bool:
    """Only https. A test's own server on this PC may do without, when the list itself names it."""
    try:
        at = urlsplit(address)
        return bool(at.hostname) and not at.username and (at.scheme == "https" or test and at.scheme == "http" and at.hostname == "127.0.0.1")
    except ValueError:
        return False


class _Redirects(urllib.request.HTTPRedirectHandler):
    """An address may send us on, but never to one that isn't secure."""

    def __init__(self, test: bool):
        self.test = test

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl, self.test):
            raise PartsError("Refused: the address sends KinFolio on to one that isn't secure (https). Nothing was changed.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _sha256(file, stop: threading.Event) -> str:
    found = hashlib.sha256()
    while block := file.read(1024 * 1024):
        if stop.is_set():
            raise Stopped
        found.update(block)
    return found.hexdigest()


BY_HAND = "The file in local/parts/by-hand isn't the one that KinFolio was tested with: its checksum is different."
WRONG = "What arrived isn't the file that KinFolio was tested with: its {}. It was thrown away, and nothing was changed."


def fetch(file: dict, folder: Path, stop: threading.Event, tell=lambda n: None) -> Path:
    """Download one file of the list, or go on with it. Returns its path; its size is right by then, its checksum is not looked at yet."""
    path, size = folder / "fetch" / f"{file['sha256']}.part", file["bytes"]
    test = file["address"].startswith("http://127.0.0.1:")
    if not _allowed(file["address"], test):
        raise PartsError("Refused: its address in KinFolio's list isn't a secure one (https).")
    path.parent.mkdir(parents=True, exist_ok=True)
    have = path.stat().st_size if path.exists() else 0
    if have > size:
        path.unlink()
        have = 0
    tell(have)
    if have == size:
        return path
    opener = urllib.request.build_opener(_Redirects(test), *([urllib.request.ProxyHandler({})] if test else []))
    request = urllib.request.Request(file["address"], headers={"User-Agent": "KinFolio", "Accept-Encoding": "identity", **({"Range": f"bytes={have}-"} if have else {})})
    try:
        with opener.open(request, timeout=WAIT) as got:
            if got.status == 206 and have and (got.headers.get("Content-Range") or "").startswith(f"bytes {have}-"):
                pass
            elif got.status == 200:
                have = 0
            else:
                raise PartsError(f"The other side gave an answer that KinFolio can't use ({got.status}). Try again later.")
            length = got.headers.get("Content-Length")
            if length and length.isdigit() and have + int(length) != size:
                path.unlink(missing_ok=True)
                raise PartsError(WRONG.format("size is different"))
            with open(path, "ab" if have else "wb") as out:
                while True:
                    if stop.is_set():
                        raise Stopped
                    block = got.read1(BLOCK)
                    if not block:
                        break
                    have += len(block)
                    if have > size:
                        break
                    try:
                        out.write(block)
                    except OSError as problem:
                        raise PartsError(f"It can't be written on this drive: {problem.strerror or problem}.") from None
                    tell(have)
    except urllib.error.HTTPError as problem:
        if 300 <= problem.code < 400:
            raise PartsError("Refused: the address sends KinFolio on to one that it doesn't trust. Nothing was changed.") from None
        if problem.code == 416:         # what was kept doesn't fit any more
            path.unlink(missing_ok=True)
        raise PartsError("It isn't at its address any more. docs/PARTS.md says how to put it in by hand." if problem.code in (404, 410) else f"The other side refused ({problem.code}). Try again later.") from None
    except (urllib.error.URLError, http.client.HTTPException, OSError) as problem:
        if isinstance(why := getattr(problem, "reason", problem), OSError) and type(why).__name__ == "SSLCertVerificationError":
            raise PartsError("The other side could not prove that it is the right one, so nothing was fetched.") from None
        if have:
            raise Offline("The connection broke off. What arrived is kept: try again, and it goes on from there.") from None
        raise Offline(f"KinFolio can't reach {urlsplit(file['address']).hostname}. Is there an internet connection? Everything that is on the drive goes on working without it.") from None
    if have > size:
        path.unlink(missing_ok=True)
        raise PartsError(WRONG.format("size is different"))
    if have < size:
        raise Offline("The connection broke off. What arrived is kept: try again, and it goes on from there.")
    return path


# ---- unpacking -----------------------------------------------------------------------------------------------------------------

BAD = "The file holds something that KinFolio doesn't trust ({}). It was thrown away, and nothing was changed."


def _name(info: zipfile.ZipInfo) -> str:
    """The name of something in a zip file, when it can only end up inside the folder."""
    raw = info.orig_filename
    parts = raw.rstrip("/").split("/")
    if not raw or raw.startswith("/") or "\\" in raw or ":" in raw or "\0" in raw or len(raw) > 200 or any(p in ("", ".", "..") or os.path.isreserved(p) for p in parts):
        raise PartsError(BAD.format("a name that points outside its folder, or that Windows can't have"))
    if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR) or info.flag_bits & 1:
        raise PartsError(BAD.format("a link or a locked file"))
    return "/".join(parts)


def unpack(source, target: Path, most: int, stop: threading.Event, take: dict | None = None, rename: dict | None = None) -> None:
    """Unpack a zip file into an empty folder. Every name is looked at before anything is written. take: only these, under these names. rename: these get another name."""
    try:
        with zipfile.ZipFile(source) as packed:
            those, seen, folders = [], set(), set()
            if len(packed.infolist()) > MOST_FILES:
                raise PartsError(BAD.format("too many files"))
            for info in packed.infolist():
                name = _name(info)
                if info.is_dir():
                    folders.add(name.casefold())
                    continue
                if name.casefold() in seen:
                    raise PartsError(BAD.format("the same name twice"))
                seen.add(name.casefold())
                folders.update(str(p).casefold() for p in PurePosixPath(name).parents)
                if take is None or name in take:
                    those.append((info, (take or rename or {}).get(name, name)))
            if seen & folders:
                raise PartsError(BAD.format("a file and a folder with one name"))
            if lost := set(take or rename or {}) - {i.orig_filename for i, _ in those}:
                raise PartsError(f"The file doesn't hold what KinFolio expects: {sorted(lost)[0]}. Nothing was changed.")
            if sum(i.file_size for i, _ in those) > most:
                raise PartsError(BAD.format("much more than it should hold"))
            left = most
            for info, name in those:
                path = target.joinpath(*name.split("/"))
                path.parent.mkdir(parents=True, exist_ok=True)
                with packed.open(info) as inside, open(path, "xb") as out:
                    while block := inside.read(1024 * 1024):
                        if stop.is_set():
                            raise Stopped
                        if (left := left - len(block)) < 0:
                            raise PartsError(BAD.format("much more than it should hold"))
                        out.write(block)
                    out.flush()
                    os.fsync(out.fileno())          # on the drive before anything old gives way to it
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, RuntimeError):
        raise PartsError("The file can't be unpacked: it is damaged. Nothing was changed.") from None


# ---- trying it once --------------------------------------------------------------------------------------------------------------

_MODULES = """import sys, os, glob, importlib
mine, places, names = sys.argv[1], sys.argv[2].split('|'), sys.argv[3].split(',')
sys.path[:0] = places
for place in places:
    found = glob.glob(glob.escape(place) + '/*.data/platlib')
    for p in found: os.add_dll_directory(p)
    if found: break
for name in names:
    file = os.path.normcase(os.path.abspath(importlib.import_module(name).__file__))
    if mine and not file.startswith(os.path.normcase(os.path.abspath(mine)) + os.sep): sys.exit(name + ' came from another folder')
print('it starts')"""
_MODELS = """import sys
sys.path.insert(0, sys.argv[1])
import cv2
for path in sys.argv[2:]:
    (cv2.FaceDetectorYN.create(path, '', (320, 320)) if 'detection' in path else cv2.FaceRecognizerSF.create(path, ''))
print('it starts')"""


def _run(command: list[str], says: str, stop: threading.Event | None, seconds: float = 120, folder: str | None = None) -> str:
    """Start something once. "" when it did what it should, or else what it said."""
    try:
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=folder, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
            end = time.monotonic() + seconds
            while True:
                try:
                    out, _ = process.communicate(timeout=.3)
                    break
                except subprocess.TimeoutExpired:
                    if stop and stop.is_set() or time.monotonic() > end:
                        process.kill()
                        process.communicate()
                        if stop and stop.is_set():
                            raise Stopped from None
                        return "it never finished"
    except OSError as problem:
        return problem.strerror or "Windows can't start it"
    text = out.decode("utf-8", "replace").strip()
    return "" if process.returncode == 0 and says in text else (text.splitlines() or [f"it stopped with code {process.returncode}"])[-1][:300]


def trial(root: Path, part: dict, tree: Path, others: list[Path] = (), stop: threading.Event | None = None) -> str:
    """Start this part once, where it lies in `tree` (a folder with lib/ or tools/ in it), in another process: a part that crashes can't take KinFolio along.
    "" when it works, or why it doesn't. others: more such folders, with parts that arrived together with it."""
    how, python, base = part.get("try") or {}, pc.runtime(Path(_plain(root)), window=True), tree / part["folder"]
    if how.get("modules"):
        places = [_plain(t / "lib") for t in (tree, *others, root)]
        return _run([python, "-I", "-B", "-c", _MODULES, _plain(tree / "lib"), "|".join(dict.fromkeys(places)), ",".join(how["modules"])], "it starts", stop)
    for command in how.get("run") or ():
        program = next(iter(sorted(base.glob(command[0]))), None)
        if not program:
            return f"{command[0]} isn't in it"
        if problem := _run([_plain(program), *command[1:]], how.get("says", ""), stop, folder=_plain(program.parent)):
            return problem
    for pattern in how.get("json") or ():
        found = sorted(p for p in base.glob(pattern) if p.name != "part.json")
        try:
            if not found or not all(json.loads(p.read_text("utf-8")) for p in found):
                return "it is empty"
        except (OSError, ValueError):
            return "its files can't be read"
    if how.get("models") and (root / "lib" / "cv2").is_dir():       # without OpenCV they can't be tried. Their checksum was right
        found = [_plain(p) for pattern in how["models"] for p in sorted(base.glob(pattern))]
        return _run([python, "-I", "-B", "-c", _MODELS, _plain(root / "lib"), *found], "it starts", stop)
    return ""


# ---- the parts of one KinFolio -----------------------------------------------------------------------------------------------------

class Parts:
    def __init__(self, root: Path, running: dict | None = None):
        self.root, self.running = _long(root), running if running is not None else {}
        self.folder = self.root / "local" / "parts"
        self.work, self.problems, self.halt = None, {}, threading.Event()
        self.lock, self.thread = threading.Lock(), None

    # ---- what is here -------------------------------------------------------------------------------------------------------

    def _ready(self, name: str) -> dict:
        return _read(self.folder / "ready" / name / "part.json")

    def _failed(self) -> dict:
        return _read(self.folder / "failed.json")

    def _fail(self, name: str, what: dict | None) -> None:
        """Remember, also after a restart, that this version didn't start here. None: forget it."""
        failed = {n: w for n, w in {**self._failed(), name: what}.items() if w}
        if failed != self._failed():
            _write(self.folder / "failed.json", failed)

    def one(self, part: dict) -> dict:
        here, tested, failed, problem = version_here(self.root, part), part["version"], self._failed().get(part["name"]), self.problems.get(part["name"])
        whole = bool(part["checked"] and part["files"] and all(f.get("address") and f.get("bytes") and f.get("sha256") for f in part["files"]))
        ready, half = self._ready(part["name"]), here is None and any(_there(self.root, o) for o in part["owns"])
        if ready:
            state = "after a restart"
        elif here is not None and here == tested:
            state = "here"
        elif failed and failed.get("version") == tested:
            state, problem = "failed", problem or failed["why"]
        elif here is None:
            state = "missing" if whole or part.get("needed") else "not checked"
            problem = problem or ("Only a piece of it is on this drive." if half else None)
        elif here and _order(here) and tested and _order(tested):
            state = "newer" if _order(here) > _order(tested) else "older"
        else:
            state = "not known"
        return {**{n: part.get(n) for n in ("name", "title", "for", "source", "licence")}, "needed": bool(part.get("needed")), "apart": bool(part.get("apart")), "here": here or None, "tested": tested, "state": state, "problem": problem,
                "bytes": sum(f.get("bytes") or 0 for f in part["files"]) or None, "from": sorted({"comes with KinFolio" if self._along(f) else "this drive" if self._kept(part, f) else urlsplit(f["address"]).hostname for f in part["files"] if f.get("address")}), "checked": whole,
                "kept": bool(part["files"]) and all(self._along(f) or self._kept(part, f) for f in part["files"]),
                "why_not": None if whole else self.why_not(part), "before": _read(self.folder / "before" / part["name"] / "part.json").get("version"), "next": ready.get("version")}

    @staticmethod
    def why_not(part: dict) -> str:
        if not part["files"]:
            return "Nothing was chosen for this yet, so there is nothing to fetch."
        return "Nobody has checked yet that its address and checksum are right, so KinFolio doesn't fetch it."

    def list(self) -> dict:
        with self.lock:
            work = dict(self.work) if self.work else None
        return {"parts": [self.one(p) for p in manifest(self.root)], "work": work, "restart": any((self.folder / "ready").glob("*/part.json"))}

    # ---- getting --------------------------------------------------------------------------------------------------------------

    def get(self, names) -> dict:
        """Begin to fetch these, one after the other. Everything is checked beforehand."""
        if not isinstance(names, list) or not names or not all(isinstance(n, str) for n in names):
            raise PartsError("Choose a part first.")
        known = {p["name"]: p for p in manifest(self.root)}
        if not set(names) <= set(known):
            raise PartsError("KinFolio doesn't know that part.")
        those = [p for p in known.values() if p["name"] in names]       # in the order of the list: what others need comes first
        for p in those:
            now = self.one(p)
            if not now["checked"]:
                raise PartsError(f"{p['title']}: {self.why_not(p)}")
            if now["state"] == "after a restart":
                raise PartsError(f"{p['title']} is waiting already. Press Restart app, and it is put in its place.")
        need = sum(sum(f["bytes"] for f in p["files"]) + 2 * p.get("unpacked", 0) for p in those)
        if need > (free := shutil.disk_usage(self.root).free):
            raise PartsError(f"There is not enough room on this drive: {need / 1e6:,.0f} MB is needed for a moment, and {free / 1e6:,.0f} MB is free.")
        self._begin(lambda: self._all(those), "Beginning", sum(f["bytes"] for p in those for f in p["files"]))
        return {"work": dict(self.work or {}) or None}

    def keep(self) -> dict:
        """See that the original file of every part is on this drive and undamaged, and fetch those that aren't. Nothing that is in use changes."""
        those = [p for p in manifest(self.root) if (now := self.one(p))["checked"] and (now["needed"] or now["state"] != "missing")]      # what nobody wanted isn't fetched for this
        need = sum(f["bytes"] for p in those for f in p["files"] if not (self._along(f) or self._kept(p, f)))
        if need > (free := shutil.disk_usage(self.root).free):
            raise PartsError(f"There is not enough room on this drive: {need / 1e6:,.0f} MB is needed, and {free / 1e6:,.0f} MB is free.")
        self._begin(lambda: self._all(those, self._keep), "Beginning", sum(f["bytes"] for p in those for f in p["files"]))
        return {"work": dict(self.work or {}) or None}

    def _begin(self, do, text: str, total: int) -> None:
        with self.lock:
            if self.work:
                raise PartsError("KinFolio is busy with a part already. Wait until that is done, or stop it.")
            self.work, self.running["parts"] = {"name": "", "text": text, "done": 0, "total": total}, "getting a part of itself"
            self.halt.clear()

        def work():
            try:
                do()
            finally:
                with self.lock:
                    self.work = None
                    self.running.pop("parts", None)
        self.thread = threading.Thread(target=work, daemon=True, name="kinfolio parts")
        self.thread.start()

    def _say(self, **what) -> None:
        with self.lock:
            if self.work:
                self.work.update(what)

    def stop(self) -> None:
        with self.lock:
            if self.work:
                self.halt.set()
                self.work["text"] = "Stopping"

    def _all(self, those: list[dict], do=None) -> None:
        done = 0
        for part in those:
            self.problems.pop(part["name"], None)
        for part in those:
            name, size = part["name"], sum(f["bytes"] for f in part["files"])
            try:
                (do or self._one)(part, done)
            except Stopped:
                self.problems[name] = "Stopped. What was fetched is kept, so it goes on from there."
                break
            except Offline as problem:
                self.problems.update({p["name"]: str(problem) for p in those[those.index(part):]})
                break
            except PartsError as problem:
                self.problems[name] = str(problem)
            except Exception as problem:  # noqa: BLE001  told to the person, and kept in the log
                traceback.print_exception(problem)
                self.problems[name] = f"It didn't work, and nothing was changed: {getattr(problem, 'strerror', None) or type(problem).__name__}."
            finally:
                self._drop(self.folder / "work")
            done += size

    def _by_hand(self, file: dict) -> Path | None:
        """The same file, put on the drive by a person, in local/parts/by-hand. It is checked like any other."""
        return self._at(self.folder / "by-hand", file)

    def _along(self, file: dict) -> Path | None:
        """The same file, when it comes with KinFolio, in app/parts: for makers who take away their older versions. It is checked like any other."""
        return self._at(self.root / "app" / "parts", file)

    def _kept(self, part: dict, file: dict) -> Path | None:
        """The same file, as it was fetched before. They are in tools/originals, so every copy of the drive has them, and needs nobody to put a part in again."""
        return self._at(self.root / "tools" / "originals" / part["name"], file)

    def _hold(self, part: dict, file: dict, path: Path) -> None:
        """Keep this file, whose checksum is right, in tools/originals. One that a person put on the drive stays where it is."""
        if self._along(file) or self._kept(part, file):
            return
        goal = self.root / "tools" / "originals" / part["name"] / unquote(PurePosixPath(urlsplit(file["address"]).path).name)
        goal.parent.mkdir(parents=True, exist_ok=True)
        if path.parent == self.folder / "fetch":
            _patiently(lambda: os.replace(path, goal))
        else:
            half = goal.with_name(goal.name + ".part")
            shutil.copyfile(path, half)
            _patiently(lambda: os.replace(half, goal))

    def _tidy(self, part: dict) -> None:
        """The originals of a version that isn't on the list any more make way."""
        folder, names = self.root / "tools" / "originals" / part["name"], {unquote(PurePosixPath(urlsplit(f["address"]).path).name) for f in part["files"]}
        for old in folder.iterdir() if folder.is_dir() else ():
            if old.is_file() and old.name not in names:
                old.unlink(missing_ok=True)

    def _keep(self, part: dict, before: int) -> None:
        for file in part["files"]:
            self._say(name=part["name"], text=f"Checking {part['title']}", done=before)
            while True:
                hand, here = self._by_hand(file), self._along(file) or self._kept(part, file)
                if not here:
                    self._say(text=f"Fetching {part['title']}")
                path = here or hand or fetch(file, self.folder, self.halt, lambda n, at=before: self._say(done=at + n))
                with open(path, "rb") as got:
                    right = _sha256(got, self.halt) == file["sha256"]
                if right:
                    break
                if here and here == self._along(file):
                    raise PartsError(f"The copy of {part['title']} that comes with KinFolio is damaged. The next update brings a good one.")
                if hand and not here:
                    raise PartsError(BY_HAND)
                path.unlink(missing_ok=True)
                if not here:
                    raise PartsError(WRONG.format("checksum is different"))
            self._hold(part, file, path)
            before += file["bytes"]
        self._tidy(part)

    @staticmethod
    def _at(folder: Path, file: dict) -> Path | None:
        path = folder / unquote(PurePosixPath(urlsplit(file.get("address") or "").path).name or "-")
        return path if path.is_file() and path.stat().st_size == file["bytes"] else None

    def _one(self, part: dict, before: int) -> None:
        name, title, tree = part["name"], part["title"], self.folder / "work" / part["name"] / "tree"
        base, raw = tree / part["folder"], self.folder / "work" / part["name"] / "raw"
        self._drop(self.folder / "work")
        self._say(name=name)
        for file in part["files"]:
            self._say(text=f"Fetching {title}", done=before)
            hand, along, kept = self._by_hand(file), self._along(file), self._kept(part, file)
            if kept and not hand and not along:
                with open(kept, "rb") as got:
                    if _sha256(got, self.halt) != file["sha256"]:
                        kept = None
                if not kept:            # damaged: a new one takes its place
                    self._kept(part, file).unlink(missing_ok=True)
            path = hand or along or kept or fetch(file, self.folder, self.halt, lambda n, at=before: self._say(done=at + n))
            before += file["bytes"]
            self._say(text=f"Checking {title}", done=before)
            goal = raw if part.get("make") else base
            with open(path, "rb") as got:           # what is checked is what is unpacked: the same open file
                right = _sha256(got, self.halt) == file["sha256"]
                if right:
                    got.seek(0)
                    self._say(text=f"Unpacking {title}")
                    goal.mkdir(parents=True, exist_ok=True)
                    if file.get("unpack"):
                        unpack(got, goal, part["unpacked"], self.halt, file.get("take"), file.get("rename"))
                    else:
                        with open(goal / file["as"], "xb") as out:
                            shutil.copyfileobj(got, out, 1024 * 1024)
                            out.flush()
                            os.fsync(out.fileno())
            if not right:
                if along and not hand:
                    raise PartsError(f"The copy of {title} that comes with KinFolio is damaged. Nothing was changed. docs/PARTS.md says how to put it in by hand.")
                if not hand:
                    path.unlink(missing_ok=True)
                raise PartsError(WRONG.format("checksum is different") if not hand else BY_HAND)
        if part.get("make"):
            self._say(text=f"Preparing {title}")
            self._make(part["make"], raw, base)
        entries = self._entries(part, tree)
        if part.get("version_in") is None:      # it doesn't say itself which version it is
            sizes = {m: os.stat(tree / m).st_size for m in part["must"] if (tree / m).is_file()}
            _write(base / "part.json", {"name": name, "version": part["version"], "sizes": sizes, "from": part["source"]})
        if not all(_there(tree, m) for m in part["must"]):
            raise PartsError("The file doesn't hold what KinFolio expects. Nothing was changed.")
        self._say(text=f"Trying {title}")
        if why := trial(self.root, part, tree, [p.parent / "tree" for p in (self.folder / "ready").glob("*/part.json")], self.halt):
            raise PartsError(f"It doesn't start on this PC, so nothing was changed. It said: {why}")
        if self.halt.is_set():
            raise Stopped
        self._say(text=f"Putting {title} in its place")
        info = {"name": name, "version": part["version"], "entries": entries, "owns": part["owns"], "why": "repair" if version_here(self.root, part) == part["version"] else "get"}
        self._drop(raw)
        _write(tree.parent / "part.json", info)
        ready = self.folder / "ready" / name
        self._drop(ready)
        _move(tree.parent, ready)
        self._fail(name, None)
        try:
            for file in part["files"]:
                if path := self._by_hand(file) or next(iter((self.folder / "fetch").glob(f"{file['sha256']}.part")), None):
                    self._hold(part, file, path)
            self._tidy(part)
        except OSError as problem:      # the part itself is fine
            print(f"The original file of {title} could not be kept: {problem}", flush=True)
        for file in part["files"]:
            (self.folder / "fetch" / f"{file['sha256']}.part").unlink(missing_ok=True)
        if not any(_there(self.root, o) for o in part["owns"]):     # nothing gives way, so nothing can be in use
            self._swap(part, info, again=False)
            importlib.invalidate_caches()

    @staticmethod
    def _make(what: str, raw: Path, target: Path) -> None:
        try:
            if what == "outlines":
                from kinfolio import outlines
                make, failed = outlines.make, "Its files could not be turned into a map. Nothing was changed."
            elif what == "tesseract":
                from kinfolio import nsis
                make, failed = nsis.tesseract, "Its installer could not be opened. Nothing was changed."
            else:
                raise PartsError("This KinFolio doesn't know how to prepare that part.")
        except ImportError:
            raise PartsError("This KinFolio can't prepare that part yet.") from None
        target.mkdir(parents=True, exist_ok=True)
        try:
            make(raw, target)
        except Exception as problem:  # noqa: BLE001  whatever is wrong with the files: nothing was changed
            traceback.print_exception(problem)
            raise PartsError(failed) from None

    @staticmethod
    def _entries(part: dict, tree: Path) -> list[str]:
        """What moves as one piece: the files and folders that are this part's own. Anything else in there would overwrite somebody else's, so it is refused."""
        found = []

        def look(folder: Path):
            for one in sorted(folder.iterdir()):
                at = one.relative_to(tree).as_posix()
                if any(fnmatch.fnmatch(at.lower(), o.lower()) and at.count("/") == o.count("/") for o in part["owns"]):
                    found.append(at)
                elif one.is_dir() and any(o.lower().startswith(at.lower() + "/") for o in part["owns"]):
                    look(one)
                else:
                    raise PartsError(BAD.format("something that belongs to another part"))
        look(tree)
        return found

    def _drop(self, path: Path) -> None:
        """Away with it. First under another name, so that something half removed is never taken for whole."""
        if not path.exists():
            return
        waste = self.folder / "waste" / secrets.token_hex(6)
        waste.parent.mkdir(parents=True, exist_ok=True)
        try:
            _patiently(lambda: os.rename(path, waste))
            shutil.rmtree(waste, ignore_errors=True)
        except OSError:
            shutil.rmtree(path, ignore_errors=True)

    # ---- the swap: renames only. Whatever happens in between, the next start makes it whole --------------------------------------------

    def back(self, name: str) -> None:
        """The version before again. It is put in its place like any other: at the next start."""
        known = {p["name"]: p for p in manifest(self.root)}
        if name not in known:
            raise PartsError("KinFolio doesn't know that part.")
        with self.lock:
            if self.work:
                raise PartsError("KinFolio is busy with a part already. Wait until that is done, or stop it.")
            if self._ready(name):
                self._drop(self.folder / "ready" / name)        # it wasn't in its place yet, so this is all
                return
            old = self.folder / "before" / name
            info = _read(old / "part.json")
            if not info.get("entries"):
                raise PartsError(f"There is no earlier version of {known[name]['title']} on this drive.")
            _write(old / "part.json", {**info, "why": "back"})
            _move(old, self.folder / "ready" / name)
            self._fail(name, None)
            self.problems.pop(name, None)

    def settle(self) -> None:
        """At the start, before anything of lib/ or tools/ is used: finish what was cut off, and put in what is ready. It never keeps KinFolio from starting."""
        try:
            if not self.folder.exists():
                return
            known = {p["name"]: p for p in manifest(self.root)}
            with self.lock:
                self.work, self.running["parts"] = {"name": "", "text": "Putting the new parts in their place", "done": 0, "total": 0}, "putting new parts in their place"
            swap, done = _read(self.folder / "swap.json"), []
            if swap.get("name") and all(_inside(e) for e in (*swap.get("old", ()), *swap.get("new", ()))):
                part = known.get(swap["name"])
                if not part:            # an update took it off the list meanwhile
                    self._undo(swap["name"], swap)
                elif swap.get("phase") == "moving":
                    if self._forward(part, swap):
                        done.append(part)
                elif swap.get("phase") == "back" and not swap.get("fail"):      # it could not move, and was going back: it is still ready
                    self._undo(part["name"], swap)
                else:       # it stopped while the new one was tried, or while the old one was put back because the new one failed
                    self._return(part, swap, swap.get("fail") or "KinFolio stopped while it was being tried, so the version before was put back.")
            for path in sorted((self.folder / "ready").glob("*/part.json")):
                name, info = path.parent.name, _read(path)
                part = known.get(name)
                if not part or not info.get("entries") or not all(_inside(e) for e in info["entries"]) or info.get("why") in ("get", "repair") and info.get("version") != part["version"]:
                    self._drop(path.parent)         # KinFolio itself was updated since: this isn't the version that belongs to it any more
                elif self._swap(part, info):
                    done.append(part)
            if any(p["folder"] == "lib" for p in done):
                self._together(known, done)
            for name in ("waste", "work"):
                shutil.rmtree(self.folder / name, ignore_errors=True)
        except Exception as problem:  # noqa: BLE001
            print("The parts from outside could not be looked after:", flush=True)
            traceback.print_exception(problem)
        finally:
            with self.lock:
                self.work = None
                self.running.pop("parts", None)
        importlib.invalidate_caches()

    def _together(self, known: dict, done: list[dict]) -> None:
        """Those in lib/ use each other. When one that is here doesn't start any more beside a new one, the new ones make way again."""
        for part in known.values():
            if part["folder"] != "lib" or version_here(self.root, part) is None or not (why := trial(self.root, part, self.root)):
                continue
            for new in done:
                before = self.folder / "before" / new["name"]
                if new["folder"] == "lib" and (info := _read(before / "part.json")).get("entries"):
                    _move(before, self.folder / "ready" / new["name"])
                    self._swap(new, info, again=False)
                    self._drop(self.folder / "before" / new["name"])
                    self._fail(new["name"], {"version": new["version"], "why": f"{part['title']} didn't start any more beside it, so the version before was put back. It said: {why}"})
            return

    def _swap(self, part: dict, info: dict, again: bool = True) -> bool:
        """Put ready/<name> in its place, and what is there now in before/<name>. again: try it once more where it is now."""
        name, before = part["name"], self.folder / "before" / part["name"]
        older = before.with_name(name + ".older")       # the version before the one before: only until this is over
        if older.exists():
            self._drop(before)
        elif before.exists():
            _move(before, older)
        old = list(dict.fromkeys(e for o in (*part["owns"], *info["owns"]) for e in _there(self.root, o)))
        old = [e for e in old if _inside(e)]
        _write(before / "part.json", {"name": name, "version": version_here(self.root, part), "entries": old, "owns": part["owns"]})
        swap = {"name": name, "phase": "moving", "version": info["version"], "old": old, "new": info["entries"], "why": info.get("why")}
        _write(self.folder / "swap.json", swap)
        return self._forward(part, swap, again)

    def _forward(self, part: dict, swap: dict, again: bool = True) -> bool:
        name = part["name"]
        before, ready = self.folder / "before" / name / "tree", self.folder / "ready" / name / "tree"
        try:
            for e in swap["old"]:
                if not (before / e).exists() and (self.root / e).exists():
                    _move(self.root / e, before / e)
            for e in swap["new"]:
                if (ready / e).exists():
                    _move(ready / e, self.root / e)
        except OSError as problem:
            print(f"{part['title']} could not be put in its place: {problem}", flush=True)
            self._undo(name, swap)          # and it stays ready, for the next start
            self.problems[name] = "Something still uses the version that is here, so the new one waits until the next start."
            return False
        if again:
            _write(self.folder / "swap.json", {**swap, "phase": "trying"})
            if why := trial(self.root, part, self.root):
                self._return(part, swap, f"It didn't start in its place, so the version before was put back. It said: {why}" if swap["old"] else f"It didn't start in its place, so it was taken out again. It said: {why}")
                return False
        if not swap["old"]:
            self._drop(self.folder / "before" / name)
        self._over()
        self._drop(self.folder / "ready" / name)
        older = self.folder / "before" / f"{name}.older"
        if swap.get("why") == "repair" and swap["old"]:       # the same version, perhaps damaged: nobody wants that back
            self._drop(self.folder / "before" / name)
            if older.exists():
                _move(older, self.folder / "before" / name)
        self._drop(older)
        return True

    def _undo(self, name: str, swap: dict) -> None:
        """The old one in its place again, and the new one back in ready/. Each step can be done twice."""
        _write(self.folder / "swap.json", {**swap, "phase": "back"})
        before, ready = self.folder / "before" / name, self.folder / "ready" / name
        for e in swap["new"]:
            if not (ready / "tree" / e).exists() and (self.root / e).exists() and (e not in swap["old"] or (before / "tree" / e).exists()):
                _move(self.root / e, ready / "tree" / e)
        for e in swap["old"]:
            if (before / "tree" / e).exists() and not (self.root / e).exists():
                _move(before / "tree" / e, self.root / e)
        self._drop(before)
        if (older := before.with_name(name + ".older")).exists():
            _move(older, before)
        self._over()

    def _return(self, part: dict, swap: dict, why: str) -> None:
        self._fail(part["name"], {"version": swap["version"], "why": why})      # first, so that it is known whatever happens next
        self._undo(part["name"], {**swap, "fail": why})
        self._drop(self.folder / "ready" / part["name"])

    def _over(self) -> None:
        step("over")
        _patiently(lambda: (self.folder / "swap.json").unlink(missing_ok=True))


# ---- for whoever looks after the list (docs/PARTS.md) ----------------------------------------------------------------------------------

def look(path: str) -> str:
    """What app/parts.json has to say about a file that somebody downloaded. It only reads the file."""
    with open(path, "rb") as file:
        out = [f'"bytes": {os.path.getsize(path)}, "sha256": "{_sha256(file, threading.Event())}"']
        if zipfile.is_zipfile(file):
            with zipfile.ZipFile(file) as packed:
                names = [_name(i) for i in packed.infolist()]
                out += [f'"unpacked": {sum(i.file_size for i in packed.infolist())}', "In it: " + ", ".join(sorted({n.split("/")[0] for n in names}))]
    return "\n".join(out)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "look":
        sys.exit("Use: runtime\\python-3.13.17\\python.exe -B -m kinfolio.parts look <file>")
    try:
        print(look(sys.argv[2]))
    except (OSError, PartsError) as problem:
        sys.exit(str(problem))
