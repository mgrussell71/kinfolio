"""Adding a folder.

An import has two jobs. The first puts every file safely in the archive; then the page can show them. The second looks at them: look-alikes,
places, faces, printed text. START HERE.html is written after that.
"""
import json
import os
import time
from pathlib import Path

from kinfolio.chronicle import SHOWS
from kinfolio.core import groups, importer, lookalike, safe
from kinfolio.web import CoreError, call, viewer
from kinfolio.web.people import slowly

ALL, QUICK = ("alike", "places", "faces", "text"), ("alike", "places")
LOOK_SECONDS = 2
NAMED = 300         # of the files that are left out, this many are told by name
TREE = "(lower(name) LIKE '%.ged' OR lower(name) LIKE '%.gedcom' OR lower(name) LIKE '%.rmtree')"


def a_folder(value, there: bool = True) -> Path:
    """A folder as the page sends it, also when it was pasted with quotes around it."""
    text = str(value).strip().strip('"').strip()
    if not os.path.isabs(text):
        raise CoreError("Write the whole path, such as E:\\Photos.")
    if there and not os.path.isdir(safe.long(text)):
        raise CoreError(f"There is no folder {text}. Is the drive connected?")
    return Path(text)


def for_adding(k, value) -> Path:
    folder = a_folder(value)
    here, inside = os.path.abspath(folder).lower().rstrip("\\") + os.sep, os.path.abspath(k.a.path).lower() + os.sep
    if inside.startswith(here) or here.startswith(inside):
        raise CoreError("That folder holds the archive itself. Choose the folder with the new files.")
    return folder


def follow(k, then=ALL, finish: str = "") -> dict:
    """Queue the work that comes after new items: then START HERE.html is written again.
    finish: an import that was stopped and won't go on. Its videos still have to be made ready to play, and its backs of photos found."""
    a = k.a

    def work(job):
        try:
            if finish:
                importer._pairs(a, finish)
                importer.make_playable(job, a, finish)
            return importer.follow_up(job, a, then)
        finally:
            viewer.later(k, a)
    text = ("Looking at what is new", "looking at what is new") if "faces" in then else ("Comparing pictures", "comparing pictures")
    return k.jobs.add(text[0], work, kind="follow", doing=text[1], page="#faces")


@call("import/look")
def look(k, ask):
    """What is in a folder, before anything is added. It never takes long: a very large folder is counted only partly."""
    folder, end = for_adding(k, ask.need("folder")), time.monotonic() + LOOK_SECONDS
    answer = {"folder": str(folder), "name": importer.name_of(folder), "files": 0, "bytes": 0, "by_type": {}, "trees": 0, "other": 0, "left": [], "more": False,
              "kinfolio": safe.exists(folder / "archive" / "archive.json")}
    for path, stat, problem in importer.walk(folder):
        why = problem if not stat else importer.why_left(path, stat.st_size)
        if why:
            answer["other"] += 1
            if len(answer["left"]) < NAMED:
                answer["left"].append({"name": path.relative_to(folder).as_posix(), "why": why})
        if stat:
            type_ = importer.type_of(path.name)
            answer["files"] += 1
            answer["bytes"] += stat.st_size
            if path.suffix.lower() in importer.TREES:
                answer["trees"] += 1
            elif not why:
                answer["by_type"][type_] = answer["by_type"].get(type_, 0) + 1
        if time.monotonic() > end:
            answer["more"] = True
            break
    return answer


@call("import/start")
def start(k, ask):
    a, by, folder, name = k.a, k.by, for_adding(k, ask.need("folder")), str(ask.get("name") or "").strip()[:120]

    def work(job):
        before = importer.unfinished(a)
        other = before["import"] if before and os.path.normcase(before["folder"]) != os.path.normcase(str(folder)) else ""     # this one takes its place
        try:
            report = importer.add_folder(job, a, folder, by=by, name=name, then=())
        except InterruptedError:
            follow(k, QUICK, other)    # what was added is there to stay. The slow part waits until the import has gone on, or is forgotten
            raise
        trees = a.db.execute(f"SELECT count(*) FROM items WHERE import=? AND {TREE}", (report["import"],)).fetchone()[0]
        return {**report, "trees_added": trees if report["added"] else 0, "follow": follow(k, QUICK if job.stopped() else ALL, other)["job"]}
    return k.jobs.add("Adding photos", work, kind="import", doing="adding photos", page="#add")


@call("import/forget")
def forget(k, ask):
    if any(j["kind"] == "import" and j["state"] in ("waiting", "running", "stopping") for j in k.jobs.list()):
        raise CoreError("KinFolio is still adding photos. Stop that first.")
    if before := importer.unfinished(k.a):
        importer.forget_unfinished(k.a)
        follow(k, finish=before["import"])


@call("import/list")
def list_(k, ask):
    return {"imports": k.keep("imports", lambda: _imports(k.a))}


def _imports(a) -> list[dict]:
    """Counted from the items themselves: the report of an import that was stopped and went on only knows its last part."""
    types: dict[str, dict] = {}
    for import_, type_, n in a.db.execute(f"SELECT import, CASE WHEN {TREE} THEN 'tree' ELSE type END t, count(*) FROM items GROUP BY import, t"):
        types.setdefault(import_, {})[type_] = n
    said = {about: (at, by) for about, at, by in a.db.execute("SELECT about, at, by FROM facts WHERE about>='m-' AND about<'m.' AND kind='is' ORDER BY n DESC")}
    found = []
    for id_, name, data in a.db.execute("SELECT id, name, data FROM entities WHERE type='import'"):
        report, by_type = json.loads(data).get("report", {}).get("value") or {}, types.get(id_, {})
        at, by = said.get(id_, (None, None))
        found.append({"id": id_, "name": name, "by": by, "at": at, "files": report.get("files"), "added": sum(by_type.values()), "known": report.get("known"), "left": report.get("left"), "by_type": by_type})
    return sorted(found, key=lambda i: (i["at"] or "", i["id"]), reverse=True)


# ---- what is still to do about what was added ------------------------------------------------------------------------------------------

LEFT, MANY = ("faces", "dates", "events", "alike"), 12       # only the last 12 imports are looked at


@call("import/todo")
def todo(k, ask):
    """For the last imports that have anything left to do. Counted from what is known now, so the counts go down by themselves, for whoever does it, and wherever."""
    done = k.settings.get("todo_done")
    done = done if isinstance(done, dict) else {}
    last = [i for i in k.keep("imports", lambda: _imports(k.a)) if i["added"]][:MANY]
    counts, found = slowly(k, "todo", lambda: _left(k.a, [i["id"] for i in last])), []
    for i in last:
        left = {n: c for n, c in counts.get(i["id"], {}).items() if c and n not in done.get(i["id"], ())}
        if left and len(found) < 3:
            found.append({"id": i["id"], "at": i["at"], "added": i["added"], "left": left})
    return {"imports": found}


def _left(a, imports: list[str]) -> dict[str, dict]:
    """For each import. faces: without a name; dates: photos and videos without a date; events: groups that look like one event, where nobody said an event yet;
    alike: sets of look-alikes, until each of them has a person, place or event."""
    db, found = a.db, {}
    said = lambda kinds: {i for i, in db.execute(f"SELECT DISTINCT item FROM links WHERE kind IN ({kinds}) AND rank>=4")}  # noqa: E731
    events, any_ = said("'event'"), said("'event','person','place'")
    runs, sets, item = [r for r in groups._runs(a) if len(r) >= 4 and not any(x[0] in events for x in r)], lookalike.groups(a), {}
    for start in range(0, len(those := [s for g in sets for s in g]), 500):
        part = those[start:start + 500]
        item.update(db.execute(f"SELECT sha, item FROM items WHERE sha IN ({','.join('?' * len(part))})", part))
    sets = [g for g in sets if any(item.get(s) not in any_ for s in g)]
    for import_ in imports:
        mine = {s for s, in db.execute("SELECT sha FROM items WHERE import=?", (import_,))}
        found[import_] = {"faces": db.execute("SELECT count(*) FROM faces f JOIN items i ON i.item=f.item WHERE f.who IS NULL AND i.import=?", (import_,)).fetchone()[0],
                          "dates": db.execute(f"SELECT count(*) FROM items i WHERE import=? AND d0 IS NULL AND type IN ('photo','video') AND {SHOWS}", (import_,)).fetchone()[0],
                          "events": sum(any(r[1] in mine for r in run) for run in runs), "alike": sum(any(s in mine for s in g) for g in sets)}
    return found


@call("import/done")
def todo_done(k, ask):
    """Somebody says that this is done, or not worth doing: it is not offered again."""
    import_, what = ask.need("import"), ask.need("what")
    if what not in LEFT:
        raise CoreError("There is no such thing to do.")
    done = k.settings.get("todo_done")
    done = dict(done) if isinstance(done, dict) else {}
    done[import_] = sorted({*done.get(import_, ()), what})
    k.settings.set(todo_done=done)
