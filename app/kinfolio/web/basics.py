"""Whether the archive is open, who is speaking, the background jobs, and choosing a folder."""
import os
from pathlib import Path

from kinfolio import dating, parts, pc
from kinfolio.core import gedcom, importer, safe, search
from kinfolio.web import CoreError, call, people


@call("status", archive=False)
def status(k, ask):
    answer = {"state": k.state, "text": k.text, "count": k.count, "error": k.error, "media": k.media, "by": k.who.get("by"), "looking": bool(k.who.get("looking")), "missing": parts.missing(k.root), "me": None, "jobs": k.jobs.list(), "version": k.version}
    if k.state != "ready":
        return answer
    me = k.me
    return {**answer, "me": {"id": me, "name": k.tree().people.get(me, {}).get("name", ""), "portrait": me in people.portraits(k)} if me else None,
            "counts": k.keep("counts", lambda: {**_counts(k.a), "alone": len(k.tree().alone()) + sum(len(x) for x in gedcom.waiting(k.a).values())}), "unfinished": importer.unfinished(k.a)}


def _counts(a) -> dict:
    """The numbers on the pages. `items` and `to_date` count as the pages do: a photo and the back of it are one."""
    one = lambda q: a.db.execute(f"SELECT count(*) FROM items i WHERE {q}").fetchone()[0]  # noqa: E731
    return {**search.counts(a), "items": one(dating.SHOWS), "to_date": one(dating.WAITS)}


@call("archive/open", archive=False)
def open_again(k, ask):
    if k.state == "failed":
        k.open()
    return {"state": k.state, "error": k.error}


@call("who/list")
def who_list(k, ask):
    known = [{"by": w["by"], "me": k.root_of(w.get("me"))} for w in k.who.get("known", [])]
    return {"by": k.who.get("by"), "me": k.me, "looking": bool(k.who.get("looking")), "known": known}


@call("who/set")
def who_set(k, ask):
    """Who speaks from now on. looking: nobody does, until a change asks for a name."""
    if ask.get("looking"):
        k.who.set(by=None, me=None, looking=True)
        return {"by": None, "me": None, "looking": True}
    by, me = str(ask.need("by")).strip()[:60], ask.get("me") or None
    if not by:
        raise CoreError("Type your name.")
    if ask.get("make"):
        if k.tree().people:
            raise CoreError("Say how you are related to somebody in the family tree, so that you get your place in it.")     # who/add does that
        me = k.a.new("person", by, by=by)
    elif me and not k.root_of(me):
        raise CoreError("That person is not in the family tree any more.")
    known = [{"by": by, "me": me}, *(w for w in k.who.get("known", []) if w["by"] != by)]
    k.who.set(by=by, me=me, known=known[:12], looking=None)
    return {"by": by, "me": me, "looking": False}


@call("jobs/list", archive=False)
def jobs_list(k, ask):
    return {"jobs": k.jobs.list(), "version": k.version}


@call("jobs/stop", archive=False)
def jobs_stop(k, ask):
    k.jobs.stop(ask.need("id"))


@call("jobs/forget", archive=False)
def jobs_forget(k, ask):
    k.jobs.forget(ask.need("id"))


@call("folders/list", archive=False)
def folders_list(k, ask):
    """The folders inside one, for choosing: a page can't ask Windows for a path. Without a path: the drives and the usual places. trees: also the family tree files in it."""
    path = str(ask.get("path") or "").strip().strip('"')
    if not path:
        drives = os.listdrives()  # only their letters: nothing on them is read
        usual = pc.usual_folders()
        return {"path": "", "parent": None, "archive": False, "files": 0, "trees": [],
                "folders": [{"name": p.name, "path": str(p)} for p in usual] + [{"name": d, "path": d} for d in drives]}
    if not os.path.isabs(path):
        raise CoreError("Write the whole path, such as E:\\Photos.")
    folders, files, trees = [], 0, []
    try:
        with os.scandir(safe.long(path)) as inside:
            for one in inside:
                try:
                    if one.is_dir():
                        if not one.stat(follow_symlinks=False).st_file_attributes & 0x6 or len(path) > 3 and not one.name.startswith("$"):  # not hidden or Windows' own
                            folders.append({"name": one.name, "path": os.path.join(path, one.name)})
                    else:
                        files += 1
                        if ask.get("trees") and os.path.splitext(one.name)[1].lower() in importer.TREES:
                            trees.append({"name": one.name, "path": os.path.join(path, one.name)})
                except OSError:
                    continue
    except OSError as problem:
        raise CoreError(f"KinFolio can't open that folder: {problem.strerror or problem}.") from None
    up = os.path.dirname(path.rstrip("\\/"))
    return {"path": path, "parent": "" if len(path) <= 3 or up == path else up, "folders": sorted(folders, key=lambda f: f["name"].lower()), "files": files, "trees": sorted(trees, key=lambda f: f["name"].lower()),
            "archive": os.path.exists(safe.long(os.path.join(path, "archive", "archive.json")))}


@call("folders/new", archive=False)
def folders_new(k, ask):
    """A new empty folder, for a copy."""
    name = importer.clean(str(ask.need("name")), 60)
    path = os.path.join(ask.need("path"), name)
    try:
        os.mkdir(safe.long(path))
    except OSError as problem:
        raise CoreError(f"KinFolio can't make that folder: {problem.strerror or problem}.") from None
    return {"path": path}
