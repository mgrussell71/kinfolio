"""Merging: two drives on one PC, and afterwards both know and hold the same.

First the originals each side lacks are copied, then the facts. So a fact never arrives before its file, and a merge that was cut off is simply
started again. Different answers both stay, and wait "to be settled". Something removed on one side isn't brought back by the other.
"""
from pathlib import Path

from kinfolio.core import copies, facts, places, safe
from kinfolio.core.archive import Archive, both_names
from kinfolio.core.jobs import quiet
from kinfolio.core.paths import CoreError

READ = 2_000_000_000        # an archive up to this size is read in full after a merge: that takes a minute at most


def _open(a, other) -> Archive:
    root = Path(other)
    if not (root / "archive" / "archive.json").exists() and not (root / "archive" / "facts").is_dir():
        raise CoreError("There is no KinFolio archive in that folder. Choose the folder that holds Start.cmd.")
    if (root / "archive").resolve() == a.path.resolve():
        raise CoreError("That is this copy itself. Choose the other one.")
    return Archive.open(root)


def _shas(a) -> dict[str, int]:
    return dict(a.db.execute("SELECT sha, size FROM items"))


def look(a, other) -> dict:
    """What a merge would do, without changing anything: {same_family, only_here, only_there, both, bytes_to_here, bytes_to_there, room}."""
    b = _open(a, other)
    try:
        mine, theirs = _shas(a), _shas(b)
        shared = a.db.execute("SELECT count(*) FROM (SELECT DISTINCT path FROM files)").fetchone()[0]
        known = {p for p, in a.db.execute("SELECT path FROM files")} & {p for p, in b.db.execute("SELECT path FROM files")}
        here, there = theirs.keys() - mine.keys(), mine.keys() - theirs.keys()
        to_here, to_there = sum(theirs[s] for s in here), sum(mine[s] for s in there)
        return {"same_family": bool(known or mine.keys() & theirs.keys() or not shared or not theirs), "only_here": len(there), "only_there": len(here), "both": len(mine.keys() & theirs.keys()),
                "bytes_to_here": to_here, "bytes_to_there": to_there, "room": to_here * 1.1 < safe.free(a.path) and to_there * 1.1 < safe.free(b.path),
                "name": next((c["name"] for c in copies.register(b) if c["here"]), "")}
    finally:
        b.close()


def _files(job, source: Archive, target: Archive, problems: list) -> int:
    """The originals that target lacks."""
    have, count = _shas(target), 0
    todo = [s for s in _shas(source) if s not in have or not target.original(s)]
    job.say("Copying what only one side has", 0, len(todo))
    for sha in todo:
        job.check()
        job.step()
        good = source.original(sha)
        if not good:
            if sha not in have:
                problems.append({"sha": sha, "file": source.item(sha)["name"], "why": "its original is missing on the drive that knows about it"})
            continue
        names = both_names(good.relative_to(source.path).as_posix(), sha)
        try:
            try:
                safe.copy(good, target.path / names[0], sha, job.stopped)
            except FileExistsError:  # another file, or a damaged one, has that name here
                safe.copy(good, target.path / names[1], sha, job.stopped)
            count += 1
        except InterruptedError:
            raise
        except OSError as problem:
            if safe.is_full(problem):
                raise CoreError(f"The drive with {target.root} is full. Make room, then start the merge again: it goes on where it stopped.") from None
            problems.append({"sha": sha, "file": good.name, "why": safe.why(problem)})
    return count


def _health(job, side: Archive, where: str, by: str, full: bool | None, problems: list) -> dict:
    """What is known about the originals of one side: {ok, checked, missing, damaged}. ok: True only when every original was read and is good, False when some
    aren't, None when nobody read them all. checked: when that was. A merge must never sound as if all is well on a drive that nobody looked at."""
    if full or full is None and side.db.execute("SELECT coalesce(sum(size),0) FROM items").fetchone()[0] <= READ:
        try:
            copies.check(job, side, by=by, full=True)
        except InterruptedError:        # the merge itself is done: only the reading was stopped, and it goes on the next time
            pass
    last, found = copies.last_check(side, full=True), {"missing": [], "damaged": []}
    for entry in copies._known_damage(side):
        if bad := copies._bad(side, entry["sha"]):
            found[bad].append(entry)
            if not any(p.get("sha") == entry["sha"] for p in problems):
                problems.append({"sha": entry["sha"], "file": entry["name"], "why": f"its original is {bad} on {where}. A repair can bring it back from a copy where it is good"})
    bad = bool(found["missing"] or found["damaged"])
    return {"ok": False if bad else True if last else None, "checked": last["finished"] if last else None, **found}


def two_way(job, a, other, *, by: str, full: bool | None = None) -> dict:
    """Make both the same. Returns {items_here, items_there, settle, settle_new, problems, health}: how many items came to each side, and how many answers now differ.

    health: {"here", "there"}, each {ok, checked, missing, damaged}, see _health(). full: read every original on both sides afterwards, to be certain. True can take
    hours; left out, it is done when a side is small. False: only what earlier checks found is looked at again.

    An item whose original is damaged on its own drive isn't lost: it is listed in problems, and its facts are merged all the same.
    """
    job = job or quiet()
    b = _open(a, other)
    try:
        job.say("Looking at both drives")
        missing_here = sum(s for k, s in _shas(b).items() if not a.original(k))
        missing_there = sum(s for k, s in _shas(a).items() if not b.original(k))
        for side, need in ((a, missing_here), (b, missing_there)):
            if need * 1.1 > safe.free(side.path):
                raise CoreError(f"There is not enough room on {side.root.drive or side.root}: {need * 1.1 / 1e9:.1f} GB is needed.")
        settle = a.db.execute("SELECT count(*) FROM review WHERE status='to be settled'").fetchone()[0]
        before = len(_shas(a)), len(_shas(b))
        for side in (a, b):
            for part in ("originals", "viewing", "lasting", "enhanced"):
                safe.sweep(side.path / part)
        problems: list = []
        later: list = []            # of the facts, the second and third time: only what is new is said
        _files(job, b, a, problems)
        _files(job, a, b, problems)
        job.say("Copying viewing copies")
        for part in ("viewing", "lasting", "enhanced"):
            copies.take_missing(job, b.path / part, a.path / part, problems)
            copies.take_missing(job, a.path / part, b.path / part, problems)
        job.check()
        job.say("Bringing together what is known")
        for side, one in ((a, b), (b, a)):
            if side.answer(side.copy, "is")["status"] != facts.CONFIRMED:
                copies.describe(side, by=by, name="Another copy" if side is b else "The first copy")
            side.say(side.copy, "merged", {"at": facts.now(), "with": one.copy}, by=by, replace=True)
        _facts(a, b, problems)
        if places.suggest(a):       # what one side brings can lie in a place of the other. Worked out here once, so that both have the very same notes
            _facts(a, b, later)
        now = a.db.execute("SELECT count(*) FROM review WHERE status='to be settled'").fetchone()[0]
        report = {"items_here": len(_shas(a)) - before[0], "items_there": len(_shas(b)) - before[1], "settle": now, "settle_new": max(0, now - settle), "problems": problems}
        report["health"] = {"here": _health(job, a, "this drive", by, full, problems), "there": _health(job, b, "the other drive", by, full, problems)}
        _facts(a, b, later)         # what the reading found belongs in the register of both. 
        problems += [p for i, p in enumerate(later) if p not in problems and p not in later[:i]]
        return report
    finally:
        b.close()


def _facts(a: Archive, b: Archive, problems: list) -> None:
    with a.index.lock, b.index.lock:
        facts.take_files(b.path, a.path, problems)
        facts.take_files(a.path, b.path, problems)
        a.index.update()
        b.index.update()
