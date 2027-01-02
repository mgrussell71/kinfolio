"""Copies: who has one, making one, health, repair, merging."""
import os
import shutil
import sqlite3
from pathlib import Path

from kinfolio.core import Archive, copies, facts, importer, merge, safe
from kinfolio.web import CoreError, call, viewer
from kinfolio.web.importing import QUICK, a_folder

UNNAMED = "This drive"


def other_root(k, value) -> Path:
    """The root of another KinFolio. The archive folder itself will do too."""
    folder = a_folder(value)
    if folder.name.lower() == "archive" and safe.exists(folder / "archive.json"):
        folder = folder.parent
    if safe.exists(folder / "archive" / "copying.json"):
        raise CoreError("The copy in that folder isn't finished yet. Start the copy again on the drive it came from; it goes on where it stopped.")
    if not safe.exists(folder / "archive" / "archive.json") and not safe.exists(folder / "archive" / "facts"):
        raise CoreError("There is no KinFolio archive in that folder. Choose the folder that holds Start.cmd.")
    if os.path.realpath(folder).lower() == os.path.realpath(k.a.root).lower():
        raise CoreError("That is this copy itself. Choose the other one.")
    return folder


def register(a) -> list[dict]:
    """Every copy that is known, this one first, also when nobody described it yet."""
    known = copies.register(a)
    if not any(c["here"] for c in known):
        known.append({"id": a.copy, "name": "", "here": True, **dict.fromkeys(("holder", "where", "note", "made", "health", "merged"))})
    return sorted(({**c, "name": c["name"] or (UNNAMED if c["here"] else "A copy without a name")} for c in known), key=lambda c: (not c["here"], c["name"].casefold()))


def last_check(a) -> dict | None:
    found = copies.last_check(a)
    return {n: v for n, v in found.items() if n not in ("after", "began")} if found else None


# ---- who has which ----------------------------------------------------------------------------------------------------------------

_program: dict = {}      # its size doesn't change while it runs


@call("drives/list")
def list_(k, ask):
    drive = shutil.disk_usage(k.a.path)
    if k.a.root not in _program:
        _program[k.a.root] = copies.program_size(k.a.root)
    return {"copies": register(k.a), "return_to": viewer.return_text(k.a), "last_check": last_check(k.a), "free": drive.free, "size": drive.total,
            "used": k.keep("bytes", lambda: k.a.db.execute("SELECT coalesce(sum(size),0) FROM items").fetchone()[0]), "program": _program[k.a.root]}


def _known(k, copy: str) -> str:
    if copy != k.a.copy and copy not in {c["id"] for c in copies.register(k.a)}:
        raise CoreError("KinFolio doesn't know that copy.")
    return copy


@call("drives/describe")
def describe(k, ask):
    copy, by = _known(k, str(ask.get("copy") or k.a.copy)), k.by
    what = {n: str(ask[n] or "").strip()[:2000] for n in ("name", "holder", "where", "note") if n in ask}
    if what.get("name") == "":
        raise CoreError("Give the copy a name, such as Ruth's drive.")
    if not what:
        return
    if "name" not in what and not next((c["name"] for c in copies.register(k.a) if c["id"] == copy), ""):
        what["name"] = UNNAMED
    copies.describe(k.a, by=by, copy=copy, **what)
    if copy == k.a.copy and "name" in what:
        viewer.refresh(k.a.root, copy=what["name"])


@call("drives/retire")
def retire(k, ask):
    copy = _known(k, str(ask.need("copy")))
    if copy == k.a.copy:
        raise CoreError("This is the copy you are using now.")
    copies.retire(k.a, copy, by=k.by)


@call("drives/return")
def return_(k, ask):
    text = str(ask.get("text") or "").strip()
    path = copies.return_to(k.a, text, by=k.by)
    viewer.refresh(k.a.root, return_to=text)
    return {"path": str(path)}


# ---- another copy --------------------------------------------------------------------------------------------------------------------

def copy_work(job, k, a, target: Path, by: str, name: str, holder: str, where: str) -> dict:
    """START HERE.html first, so that the new copy has it. Files that fail are tried again, as long as that helps."""
    if viewer.changed(a, k.root):
        viewer.write(job, a, k.root)
    first = before = None
    while True:
        report = copies.copy_to(job, a, target, by=by, name=name, holder=holder, where=where)
        first = first or report
        report = {**report, **{n: first[n] for n in ("files", "bytes", "skipped")}}
        if report["finished"] or before is not None and len(report["problems"]) >= before:
            break
        before = len(report["problems"])
    if report["finished"]:
        viewer.refresh(target, copy=name)
    return {**report, "folder": str(target)}


@call("drives/copy")
def copy(k, ask):
    a, by, target = k.a, k.by, a_folder(ask.need("folder"), there=False)
    holder, where = (str(ask.get(n) or "").strip() for n in ("holder", "where"))
    name = str(ask.get("name") or "").strip() or (f"{holder}'s drive" if holder else f"Copy of {facts.now()[:10]}")
    if not safe.exists(target.anchor):
        raise CoreError(f"There is no drive {target.anchor}. Is it connected?")
    here, new = os.path.abspath(a.root).lower().rstrip("\\") + os.sep, os.path.abspath(target).lower().rstrip("\\") + os.sep
    if here.startswith(new) or new.startswith(here):
        raise CoreError("Choose a folder outside this KinFolio.")
    if safe.exists(target / "archive" / "archive.json") and not safe.exists(target / "archive" / "copying.json"):
        raise CoreError("There is already an archive in that folder. Merge the two instead, or choose an empty folder.")
    return k.jobs.add("Making a copy", copy_work, k, a, target, by, name, holder, where, kind="copy", doing="making a copy", page="#drives")


# ---- health ------------------------------------------------------------------------------------------------------------------------------

@call("drives/check")
def check(k, ask):
    a, by, full = k.a, k.by, ask.get("full") is not False

    def work(job):
        copies.check(job, a, by=by, full=full)
        return last_check(a)
    return k.jobs.add("Checking this drive", work, kind="check", doing="checking this drive", page="#drives")


@call("drives/repair")
def repair(k, ask):
    a, by, other = k.a, k.by, other_root(k, ask.need("folder"))

    def work(job):
        report = job.result = copies.repair(job, a, other, by=by)
        if report["facts"]:     # what the other copy knew came along
            importer.follow_up(job, a, QUICK)
        if report["repaired"] or report["viewing"] or viewer.changed(a, k.root):       # a file that was missing has an address again
            viewer.later(k, a)
        return report
    return k.jobs.add("Repairing", work, kind="repair", doing="repairing this drive", page="#drives")


@call("drives/rebuild")
def rebuild(k, ask):
    a = k.a

    def work(job):
        job.say("Making the index again")
        a.index.progress, before = (lambda text="", number=None, *_: job.say(str(text), number or 0)), a.index.progress
        try:
            a.rebuild()
        finally:
            a.index.progress = before
            k.version += 1
        did = importer.follow_up(job, a, QUICK)
        viewer.later(k, a)
        return {"items": a.db.execute("SELECT count(*) FROM items").fetchone()[0], "then": did}
    return k.jobs.add("Making the index again", work, kind="rebuild", doing="making the index again", page="#drives")


# ---- merging -------------------------------------------------------------------------------------------------------------------------------

@call("drives/merge-look")
def merge_look(k, ask):
    return merge.look(k.a, other_root(k, ask.need("folder")))


def merge_work(job, k, a, other: Path, by: str) -> dict:
    """The merge, then look-alikes and places, then START HERE.html on both. From the moment that the two are the same, the report stays: also
    when somebody presses Stop later on."""
    report = job.result = merge.two_way(job, a, other, by=by)
    report["then"] = importer.follow_up(job, a, QUICK)

    def there():
        job.say("Opening the other drive")
        with Archive.open(other) as b:
            merge._facts(a, b, report["problems"])      # places were just worked out here: the other side needn't do that again
            viewer.write(job, b, k.root)
    for where, work in (("this drive", lambda: viewer.write(job, a, k.root)), ("the other drive", there)):
        try:
            work()
        except InterruptedError:
            raise
        except (CoreError, OSError, sqlite3.Error) as problem:     # the merge itself is done: it isn't called failed for this
            report["problems"].append({"file": f"{viewer.PAGE} on {where}", "why": "the drive is full" if safe.is_full(problem) else str(getattr(problem, "strerror", None) or problem)})
    return report


@call("drives/merge")
def merge_(k, ask):
    a, by, other = k.a, k.by, other_root(k, ask.need("folder"))
    return k.jobs.add("Merging", merge_work, k, a, other, by, kind="merge", doing="merging two drives", page="#drives")
