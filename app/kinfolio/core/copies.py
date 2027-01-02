"""Copies: making a complete one on another drive, who has which, checking a copy's health, and repairing it from another.

Every copy is complete and equal. Nothing here ever changes a good original.
"""
import json
import os
import re
import time
from pathlib import Path

from kinfolio.core import facts, ids, safe
from kinfolio.core.archive import both_names, viewing_name
from kinfolio.core.jobs import quiet
from kinfolio.core.paths import CoreError

OWN = {"this-copy.json", "copying.json"}          # belong to one drive only
LEFT = {"archive", "cache", "logs", "local", ".git", ".venv", "system volume information", "$recycle.bin", "app.before"}  # not part of the program
RETURN = "IF FOUND, PLEASE RETURN TO.txt"


def tree(folder: Path):
    """Yield (path relative to folder, stat) for every file, without the ones that belong to this drive only."""
    start = safe.long(folder, always=True)
    for current, inside, names in os.walk(start):
        inside.sort()
        for name in sorted(names):
            path = os.path.join(current, name)
            relative = path[len(start):].lstrip(os.sep)
            if not name.endswith(safe.PART) and relative not in OWN:
                yield relative, os.stat(path)


def program_size(root: Path) -> int:
    """Bytes of the program and its tools, which go along with every copy. Without the viewer: that grows with the archive."""
    return sum(e.stat().st_size if e.is_file() else sum(s.st_size for r, s in tree(Path(e)) if "__pycache__" not in r)
               for e in os.scandir(root) if e.name.lower() not in LEFT | {"viewer"})


# ---- who has which ---------------------------------------------------------------------------------------------------------------

def register(a) -> list[dict]:
    """Every copy known: [{id, name, holder, where, note, made, here, health, merged}]."""
    found = []
    for id_, name, data in a.db.execute("SELECT id, name, data FROM entities WHERE type='copy' ORDER BY name"):
        d = json.loads(data)
        value = lambda k: d.get(k, {}).get("value")  # noqa: E731,B023
        found.append({"id": id_, "name": name, "here": id_ == a.copy, **{k: value(k) for k in ("holder", "where", "note", "made", "health", "merged")}})
    return found


def describe(a, *, by: str, copy: str = "", **what) -> None:
    """Say something about a copy (this one, unless given): name, holder, where, note."""
    copy = copy or a.copy
    if wrong := set(what) - {"name", "holder", "where", "note", "made"}:
        raise CoreError(f"A copy has no {', '.join(wrong)}.")
    if a.answer(copy, "is")["status"] != facts.CONFIRMED:
        a.say(copy, "is", "copy", by=by, replace=True)
    for kind, value in what.items():
        if value is not None:
            a.say(copy, kind, value, by=by, replace=True)


def retire(a, copy: str, *, by: str) -> None:
    """That copy doesn't exist any more. Its facts stay, of course."""
    a.remove(copy, by=by)


def return_to(a, text: str, *, by: str) -> Path:
    """Write the "If found, please return to" file in the root of this drive. Every copy made from it gets it too."""
    if not text.strip():
        raise CoreError("Write a name and how to reach you.")
    a.say(a.copy, "return_to", text.strip(), by=by, replace=True)
    path = a.root / RETURN
    safe.write(path, ("If you found this drive, please return it to:\n\n" + text.strip() + "\n\nIt holds a family's photos and stories. Thank you.\n").replace("\n", "\r\n"))
    return path


# ---- another full copy ---------------------------------------------------------------------------------------------------------------

def copy_to(job, a, target, *, by: str, name: str, holder: str = "", where: str = "", program: bool = True) -> dict:
    """Make a complete copy in the folder `target`, for example "E:/KinFolio". Stopped or unplugged, call it again: it goes on where it was.

    Every file is read back and compared. Returns {copy, files, bytes, skipped, damaged, problems, finished}. damaged: originals that are no longer
    good on this drive. They are left out of the new copy, which then reports them as missing; repair both from another copy. problems: other files
    that could not be copied. finished is False when some of those could not be written: the copy can't be opened until copy_to() has gone on.
    """
    job, target = job or quiet(), Path(target)
    there = target / "archive"
    here, new = os.path.abspath(a.root).lower() + os.sep, os.path.abspath(target).lower() + os.sep
    if here.startswith(new) or new.startswith(here):
        raise CoreError("Choose a folder outside this KinFolio.")
    marker = there / "copying.json"
    going_on = marker.exists()
    if not going_on and there.exists() and any(not n.endswith(safe.PART) for n in os.listdir(there)):
        raise CoreError("There is already an archive in that folder. Merge the two instead, or choose an empty folder.")
    if going_on:
        try:
            begun = json.loads(marker.read_text("utf-8")).get("from")
        except (ValueError, AttributeError):
            begun = None
        if begun != a.copy:
            raise CoreError("That folder holds an unfinished copy from another drive. Choose an empty folder.")
    job.say("Looking at what is there")
    plan = [(a.path, there, r, s) for r, s in tree(a.path) if not r.startswith("facts" + os.sep)]
    if program:
        for entry in sorted(os.scandir(a.root), key=lambda e: e.name):
            if entry.name.lower() in LEFT:
                continue
            if entry.is_dir():
                plan += [(Path(entry), target / entry.name, r, s) for r, s in tree(Path(entry)) if "__pycache__" not in r]
            elif not entry.name.endswith(safe.PART):
                plan.append((a.root, target, entry.name, entry.stat()))
    same = lambda path, s: safe.exists(path) and (t := os.stat(safe.long(path))).st_size == s.st_size and abs(t.st_mtime - s.st_mtime) < 3  # noqa: E731
    fresh = lambda f, t: f.suffix == ".js" and t.parent.name == "data" and safe.read(f) != safe.read(t)  # noqa: E731    START HERE.html's data is written anew after every change: as long as before, and seconds later
    todo = [(f / r, t / r, s.st_size) for f, t, r, s in plan if not same(t / r, s) or fresh(f / r, t / r)]
    if not going_on and not (target / "app" / "kinfolio").is_dir():  # nobody's own files are replaced by the program's
        if there_ := next((goal for _, goal, _ in todo if safe.exists(goal)), None):
            raise CoreError(f"That folder already holds something else named {there_.relative_to(target).parts[0]}. Choose an empty folder.")
    todo.sort(key=lambda x: x[1] in (target / "START HERE.html", target / "KinFolio Viewer.html", target / "viewer" / "data" / "about.js"))      # last: it says whose drive this is, and a stopped copy must not say the wrong one
    size = sum(s for *_, s in todo)
    if size * 1.02 > safe.free(target):
        raise CoreError(f"There is not enough room: {size / 1e9:.1f} GB is needed and {safe.free(target) / 1e9:.1f} GB is free.")
    there.mkdir(parents=True, exist_ok=True)
    safe.write(marker, json.dumps({"from": a.copy, "started": facts.now()}))
    safe.sweep(target)
    copy = ids.copy_id(there)
    job.say("Copying", 0, len(todo))
    problems, damaged, finished = [], [], True
    known: dict[str, set] = {}  # path of an original -> its ID, so that a damaged one isn't passed on as good
    for sha, those in a.db.execute("SELECT sha, paths FROM items"):
        for p in json.loads(those):
            for name_ in both_names(p, sha):
                known.setdefault(os.path.normcase(a.path / name_), set()).add(sha)
    for source, goal, _ in todo:
        job.check()
        shas = known.get(os.path.normcase(source), set())
        try:
            if safe.exists(goal):  # an older version of a program or guide file, or a half file from another program
                safe.remove(goal)
            if len(shas) > 1:  # two items whose names clash: which of them this is, its bytes say
                found = safe.sha256(source, job.stopped)
                shas = {found} if found in shas else shas
            safe.copy(source, goal, next(iter(shas)) if len(shas) == 1 else "", job.stopped)
        except InterruptedError:
            raise
        except OSError as problem:
            if safe.is_full(problem) or safe.free(target) < 1_000_000:
                raise CoreError("The drive is full. Make room, then start the copy again: it goes on where it stopped.") from None
            try:
                found = safe.sha256(source, job.stopped)
            except InterruptedError:
                raise
            except OSError:  # a bad spot on this drive. It must not keep the rest from being copied, now least of all
                found = ""
            if shas and found not in shas:
                damaged += [{"sha": sha, "name": source.name, "path": source.relative_to(a.path).as_posix()} for sha in sorted(shas)]
            else:
                problems.append({"file": source.name, "why": safe.why(problem)})
                finished = finished and not found
        job.step()
    if a.answer(a.copy, "is")["status"] != facts.CONFIRMED:
        describe(a, by=by, name="The first copy")
    describe(a, by=by, copy=copy, name=name, holder=holder or None, where=where or None, made=facts.now())
    with a.index.lock:
        before = len(problems)
        facts.take_files(a.path, there, problems)
        finished = finished and len(problems) == before
    if finished:
        safe.remove(marker)
    return {"copy": copy, "files": len(todo), "bytes": size, "skipped": len(plan) - len(todo), "damaged": damaged, "problems": problems, "finished": finished}


# ---- health ---------------------------------------------------------------------------------------------------------------------------------

def _facts_health(a) -> dict:
    """Damaged lines are changed bytes. A cut-off line was never finished (the drive was unplugged): it does no harm.
    A facts file that is gone or shorter than it was is damage too: the index still knows how long it was. Its line is 0 then."""
    lines, damaged, cut, there = 0, [], 0, {}
    for path in facts.files(a.path):
        name = f"{path.parent.name}/{path.name}"
        try:
            there[name] = safe.size(path)
            with open(safe.long(path), "rb") as file:
                for n, text in enumerate(file, 1):
                    if not text.strip(b"\r\n \0"):
                        continue
                    lines += 1
                    if facts.read_line(text) is None:
                        if text.rstrip(b"\r\n \0").endswith(b'"}') or b',"c":"' in text:
                            damaged.append({"file": f"facts/{name}", "line": n})
                        else:
                            cut += 1
        except OSError:
            damaged.append({"file": f"facts/{name}", "line": 0})
    damaged += [{"file": f"facts/{name}", "line": 0} for name, done in a.db.execute("SELECT path, done FROM files").fetchall() if there.get(name, 0) < done]
    return {"lines": lines, "damaged": damaged, "cut_off": cut}


def check(job, a, *, by: str, full: bool = True) -> dict:
    """Test this copy. full reads every original and compares it with its ID (hours for terabytes; it goes on where it was stopped).

    Without full: every original is there and has the right size, and what the last full check found damaged is read again, so that a quick
    check never forgets it. The outcome is kept in the register. Returns {ok, full, items, missing, damaged,
    facts, viewing_missing}; missing and damaged are lists of {sha, name, path}.
    """
    job = job or quiet()
    state = a.cache / f"health-{'full' if full else 'quick'}.json"
    result = {"after": "", "began": time.time(), "missing": [], "damaged": [], "viewing_missing": 0}
    before = _state(a, "full" if full else "quick")
    if before and not before.get("finished") and isinstance(before.get("after"), str) and time.time() - before.get("began", 0) < 30 * 86400:
        result = before
    # by ID, not by the index's own numbers: those change when the index is made again
    rows = a.db.execute("SELECT sha, name, size, paths, type, turn, width FROM items WHERE sha>? ORDER BY sha", (result["after"],)).fetchall()
    total = a.db.execute("SELECT count(*) FROM items").fetchone()[0]
    job.say("Checking every original" if full else "Checking that every original is there", total - len(rows), total)
    saved = time.monotonic()
    for sha, name, size, those, type_, turn, width in rows:
        job.check()
        where = [p for p in json.loads(those) if safe.exists(a.path / p)]
        entry = {"sha": sha, "name": name, "path": (where or json.loads(those))[0]}
        if not a.original(sha):
            result["damaged" if where else "missing"].append(entry)
        elif full:
            try:
                good = safe.sha256(a.original(sha), job.stopped) == sha
            except OSError:
                good = False
            if not good:
                result["damaged"].append(entry)
        if type_ == "photo" and width and not safe.exists(a.path / viewing_name(sha, type_, turn or 0)):
            result["viewing_missing"] += 1
        result["after"] = sha
        job.step()
        if time.monotonic() - saved > 5:
            safe.write(state, json.dumps(result))
            saved = time.monotonic()
        safe.step("check")
    found = {e["sha"]: e for e in result["missing"] + result["damaged"]}
    if not full:
        found.update({e["sha"]: e for e in _known_damage(a) if e["sha"] not in found})
    result["missing"], result["damaged"] = [], []
    for sha, entry in found.items():  # some may be older, and repaired since
        job.check()
        if bad := _bad(a, sha):
            result[bad].append(entry)
    result["facts"] = _facts_health(a)
    result.update(items=total, full=full, finished=facts.now(), ok=not (result["missing"] or result["damaged"] or result["facts"]["damaged"]))
    safe.write(state, json.dumps(result))
    if a.answer(a.copy, "is")["status"] != facts.CONFIRMED:
        describe(a, by=by, name="The first copy")
    a.say(a.copy, "health", {"at": result["finished"], "ok": result["ok"], "full": full, "items": total, "missing": len(result["missing"]),
                             "damaged": len(result["damaged"]), "facts_damaged": len(result["facts"]["damaged"])}, by=by, replace=True)
    return result


def _state(a, name: str) -> dict | None:
    try:
        found = json.loads((a.cache / f"health-{name}.json").read_text("utf-8"))
        return found if isinstance(found, dict) and isinstance(found.get("missing"), list) and isinstance(found.get("damaged"), list) else None
    except (OSError, ValueError):
        return None


def _known_damage(a) -> list[dict]:
    """Everything that any check has found missing or damaged, also one that was stopped. It may have been repaired since."""
    return list({e["sha"]: e for s in (_state(a, "full"), _state(a, "quick")) if s for e in s["missing"] + s["damaged"]}.values())


def _bad(a, sha: str) -> str:
    """"missing", "damaged", or "" when the original is good. This reads the whole file."""
    path = a.original(sha)
    if not path:
        row = a.db.execute("SELECT paths FROM items WHERE sha=?", (sha,)).fetchone()
        return "" if not row else "damaged" if any(safe.exists(a.path / p) for p in json.loads(row[0])) else "missing"
    try:
        return "" if safe.sha256(path) == sha else "damaged"
    except OSError:
        return "damaged"


def last_check(a, full: bool = False) -> dict | None:
    """The latest finished check of this copy, with its lists. full: the latest that read every original."""
    return max((s for s in (_state(a, "full"), None if full else _state(a, "quick")) if s and s.get("finished")), key=lambda s: s["finished"], default=None)


def _find(other: Path, sha: str, those: list[str]) -> Path | None:
    """A good original in another copy, whichever folder it is in there."""
    def good(path) -> bool:
        try:
            return safe.exists(path) and safe.sha256(path) == sha
        except OSError:
            return False
    named = [other / n for p in those for n in both_names(p, sha)]
    return next((p for p in named if good(p)), None) or next((p for r, _ in tree(other / "originals") if f"~{sha[:8]}" in r and good(p := other / "originals" / r)), None)


def repair(job, a, other, *, by: str) -> dict:
    """Bring back what is missing or damaged here from another copy (its root folder), which is only read.

    A replacement is checked before anything changes. A damaged file is moved to archive/set-aside, not removed. Returns {repaired, new, still, facts, viewing, problems, ok}.
    What the other copy knows comes along, because that is how damaged facts are made whole. new: originals of items that only the other copy had.
    """
    job, other = job or quiet(), Path(other) / "archive"
    if not (other / "facts").is_dir():
        raise CoreError("There is no KinFolio archive in that folder.")
    if os.path.abspath(other).lower() == os.path.abspath(a.path).lower():
        raise CoreError("That is this copy itself. Choose another one.")
    if not last_check(a):
        check(job, a, by=by, full=False)
    before = {s for s, in a.db.execute("SELECT sha FROM items")} | {e["sha"] for e in _known_damage(a)}
    unread: list = []
    healed = _heal_facts(a, other, unread)
    todo = {e["sha"]: e for e in _known_damage(a)}
    for sha, name, those in a.db.execute("SELECT sha, name, paths FROM items").fetchall():
        if sha not in todo and not a.original(sha):
            todo[sha] = {"sha": sha, "name": name, "path": json.loads(those)[0]}
    job.say("Repairing", 0, len(todo))
    repaired, new, still = 0, 0, []
    for sha, entry in todo.items():
        job.check()
        row = a.db.execute("SELECT paths FROM items WHERE sha=?", (sha,)).fetchone()
        those = json.loads(row[0]) if row else [entry["path"]]
        job.step()
        if not _bad(a, sha):
            continue
        good = _find(other, sha, those)
        if not good:
            still.append({**entry, "why": "the other copy doesn't have a good one either"})
            continue
        path = next((p for p in those if facts.inside(p, "originals")), None) or entry["path"]
        goals = [a.path / n for n in both_names(path, sha)]
        goal = goals[1] if _holds_another(a, goals[0], sha) else goals[0]  # never push a good original of another item aside
        fresh = Path(f"{goal}.good{safe.PART}")
        try:
            safe.remove(fresh)
            safe.copy(good, fresh, sha, job.stopped)
        except InterruptedError:
            raise
        except OSError as problem:
            if safe.is_full(problem):
                raise CoreError("The drive is full. Make room, then start the repair again.") from None
            still.append({**entry, "why": safe.why(problem)})
            continue
        for old in goals:  # also a damaged one under the other name, which would be found first
            if safe.exists(old) and not _holds_another(a, old, sha):
                _aside(a, old)
        safe.step("repair")
        safe.replace(fresh, goal)
        repaired += sha in before
        new += sha not in before
    viewing = 0
    for part in ("viewing", "lasting", "enhanced"):
        viewing += take_missing(job, other / part, a.path / part, unread)
    outcome = check(job, a, by=by, full=False)
    return {"repaired": repaired, "new": new, "still": still, "facts": healed, "viewing": viewing, "problems": unread, "ok": outcome["ok"] and not still}


def _heal_facts(a, other: Path, problems: list) -> int:
    """Put damaged lines right, bring in what the other copy knows, and write down again what only the index still remembers.
    Returns how many facts files changed. The file as it was is kept in set-aside."""
    healed, touched = 0, set()
    with a.index.lock:
        for path in facts.files(a.path):
            copy, name = path.parent.name, path.name
            try:
                theirs = safe.read(other / "facts" / copy / name) if safe.exists(other / "facts" / copy / name) else b""
            except OSError:
                theirs = b""
            try:
                ours = safe.read(path)
                data = _mended(a, copy, ours, theirs)
                if data == ours:
                    continue
                safe.write(a.path / "set-aside" / f"{facts.now().replace(':', '')} {copy} {name}", ours)
            except OSError as problem:
                if safe.is_full(problem):
                    raise CoreError("The drive is full. Make room, then start the repair again.") from None
                data = b"".join(text + b"\n" for text in theirs.split(b"\n") if facts.read_line(text))  # ours can't be read at all
            a.index.again(f"{copy}/{name}")
            touched.add(copy)
            safe.write(path, data)  # in one step: there is no moment without a facts file
            healed += 1
        healed += facts.take_files(other, a.path, problems)
        for copy in touched:
            try:
                healed += a.index.restore(copy) > 0
            except OSError as problem:
                problems.append({"file": f"facts/{copy}", "why": safe.why(problem)})
        a.index.update()
    return healed


def _mended(a, copy: str, ours: bytes, theirs: bytes) -> bytes:
    """Our facts file with each damaged line replaced by the good one: found by its ID, or else by its place in the other copy's file."""
    lines, other, by_id = ours.split(b"\n"), theirs.split(b"\n"), None
    for i, text in enumerate(lines):
        if not text.strip(b"\r \0") or facts.read_line(text):
            continue
        if by_id is None:
            by_id = {k: v.encode("utf-8") for k, v in a.index.lines_of(copy).items()}
            by_id.update({f["id"]: t for t in other if (f := facts.read_line(t))})
        mark = re.match(rb'\{"id":"([^"]+)"', text)
        good = by_id.get(mark[1].decode("utf-8", "replace")) if mark else None
        if not good and i < len(other) and len(other[i]) == len(text) and sum(x != y for x, y in zip(other[i], text)) < 64 and facts.read_line(other[i]):
            good = other[i]
        lines[i] = good or text
    return b"\n".join(lines)


def _aside(a, path: Path) -> Path:
    """Move a damaged file to archive/set-aside, under a name that is free."""
    folder, start = a.path / "set-aside", f"{facts.now().replace(':', '')} "
    os.makedirs(safe.long(folder), exist_ok=True)
    goal, n = folder / (start + path.name), 1
    while safe.exists(goal):
        n += 1
        goal = folder / f"{start}({n}) {path.name}"
    safe.replace(path, goal)
    return goal


def _holds_another(a, path: Path, sha: str) -> bool:
    """Whether the file with this name is the good original of another item."""
    if not safe.exists(path):
        return False
    try:
        found = safe.sha256(path)
    except OSError:
        return False
    return found != sha and a.item(found) is not None


def take_missing(job, source: Path, target: Path, problems: list | None = None) -> int:
    """Copy the files that `target` doesn't have. Their names say what they are, so the same name is the same file."""
    count = 0
    if not source.is_dir():
        return 0
    for relative, _ in tree(source):
        if not safe.exists(target / relative):
            job.check()
            try:
                safe.copy(source / relative, target / relative, stop=job.stopped)
                count += 1
            except InterruptedError:
                raise
            except OSError as problem:
                if safe.is_full(problem):
                    raise CoreError("The drive is full. Make room, then start again: it goes on where it stopped.") from None
                if problems is None:
                    raise
                problems.append({"file": relative, "why": safe.why(problem)})
    return count
