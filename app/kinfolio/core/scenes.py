"""Similar scenes: pictures that may show the same room, house or beach, judged by where light, colours and edges lie.

This is a simple measure without a trained model. It finds the same view again; it doesn't know that two different views are one place.
So it only ever offers groups to look at. How to replace it with a better measure: docs/tools/scenes.md.
"""
from __future__ import annotations

import io
import zipfile

from kinfolio.core import lookalike, picture, safe
from kinfolio.core.jobs import quiet
from kinfolio.core.later import np

ALIKE, ALIKE_FEW, FEW = 0.6, 0.95, 30
MOST = 24        # pictures in one group
BLOCK = 500
NOW = 1000       # so many new photos are compared at once when somebody asks for groups; more wait for prepare()
GROWN = 1.25     # with so many times the photos, what they have in common is worked out again, and all are compared again


def measure(image) -> np.ndarray:
    """240 numbers, length 1: the direction of edges in 4 x 4 parts, and the colours in 4 x 4 parts."""
    small = np.asarray(image.convert("RGB").resize((96, 96)), dtype=np.float32) / 255
    grey = small.mean(axis=2)
    dy, dx = np.gradient(grey)
    strength, direction = np.hypot(dx, dy), ((np.arctan2(dy, dx) % np.pi) / np.pi * 8).astype(int) % 8
    edges = np.zeros((4, 4, 8), np.float32)
    rows, columns = np.mgrid[0:96, 0:96] // 24
    np.add.at(edges, (rows, columns, direction), strength)
    edges = np.sqrt(edges / (edges.sum() + 1e-6)).ravel()
    parts = small.reshape(4, 24, 4, 24, 3)
    colours = np.concatenate([parts.mean(axis=(1, 3)).ravel(), parts.std(axis=(1, 3)).ravel()])
    colours = colours - colours.mean()
    vector = np.concatenate([edges - edges.mean(), 0.6 * colours])
    return (vector / (np.linalg.norm(vector) + 1e-6)).astype(np.float32)


def prepare(job, a) -> int:
    """Measure the photos that weren't measured yet, from their small pictures, and compare them with the others. It can be stopped and started again."""
    job = job or quiet()
    todo = a.db.execute("SELECT i.item, i.sha FROM items i LEFT JOIN scenes s ON s.item=i.item WHERE i.type='photo' AND s.item IS NULL").fetchall()
    job.say("Comparing scenes", 0, len(todo))
    for start in range(0, len(todo), 200):
        job.check()
        rows = []
        for item, sha in todo[start:start + 200]:
            path = a.thumb(sha)
            if path:
                rows.append((item, measure(picture.load(path)[0]).tobytes()))
            job.step()
        with a.index.write() as db:
            db.executemany("INSERT OR REPLACE INTO scenes VALUES(?,?)", rows)
    _compare(job, a)
    return len(todo)


# ---- comparing, once ------------------------------------------------------------------------------------------------------------

def _held(a) -> dict | None:
    """What was compared before, from cache/scenes.npz: {items, pairs, alike, common, at}. None when there is nothing, or it belongs to another index."""
    try:
        with np.load(io.BytesIO(safe.read(a.cache / "scenes.npz")), allow_pickle=False) as file:
            if str(file["index"]) == a.index.path.name:
                return {n: file[n] for n in ("items", "pairs", "alike", "common", "at")}
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        pass
    return None


def _measured(a):
    """(items, vectors) as they were measured, by item."""
    rows = a.db.execute("SELECT s.item, s.vector FROM scenes s JOIN items i ON i.item=s.item ORDER BY s.item").fetchall()
    return np.array([r[0] for r in rows], np.int64), np.frombuffer(b"".join(r[1] for r in rows), np.float32).reshape(len(rows), -1) if rows else np.zeros((0, 1), np.float32)


def _fits(held: dict | None, count: int) -> bool:
    """Whether what pictures have in common can stay as it was worked out: not when there are far more now, nor when there were too few to tell."""
    return bool(held) and count <= max(int(held["at"]) * GROWN, FEW - 1 if int(held["at"]) < FEW else FEW) and (int(held["at"]) < FEW) == (count < FEW)


def _apart(vectors, common):
    """What most pictures have in common (light above, dark below) is taken off: else everything is like everything."""
    if not common.any():
        return vectors
    vectors = vectors - common
    return vectors / (np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-6)


def _common(vectors):
    """With only a few pictures there is no telling what they have in common, so nothing is taken off, and two have to be nearly the same."""
    return vectors.mean(axis=0) if len(vectors) >= FEW else np.zeros(vectors.shape[1], np.float32)


def _all(a):
    """(names, vectors, how alike two must be)."""
    items, vectors = _measured(a)
    held = _held(a)
    names = dict(a.db.execute("SELECT i.item, i.sha FROM items i JOIN scenes s ON s.item=i.item"))
    common = held["common"] if _fits(held, len(items)) else _common(vectors)
    return [names[i] for i in items.tolist()], _apart(vectors, common), ALIKE if len(items) >= FEW else ALIKE_FEW


def _compare(job, a, most: int | None = None) -> dict:
    """Compare the photos that weren't compared yet with all the others; the pairs are kept in cache/, because 100,000 photos take about a minute.
    With more than `most` new ones: only what is known already."""
    items, vectors = _measured(a)
    held = _held(a)
    if not _fits(held, len(items)):
        held = None
    done = held["items"] if held else np.zeros(0, np.int64)
    fresh = ~np.isin(items, done)
    if held and not fresh.any() or most is not None and fresh.sum() > most:
        return held or {"items": done, "pairs": np.zeros((0, 2), np.int64), "alike": np.zeros(0, np.float32)}
    common, at = (held["common"], held["at"]) if held else (_common(vectors), np.array(len(items)))
    least = ALIKE if len(items) >= FEW else ALIKE_FEW
    order = np.argsort(fresh, kind="stable")    # the old ones first: each new one is compared with all before it
    items, vectors, start = items[order], _apart(vectors, common)[order], int((~fresh).sum())
    job.say("Comparing scenes", 0, len(items) - start)
    pairs, alikes = ([held["pairs"]], [held["alike"]]) if held else ([np.zeros((0, 2), np.int64)], [np.zeros(0, np.float32)])

    def keep(until: int) -> dict:
        now, file = {"items": items[:until], "pairs": np.concatenate(pairs), "alike": np.concatenate(alikes), "common": common, "at": at}, io.BytesIO()
        np.savez_compressed(file, index=np.array(a.index.path.name), **now)
        safe.write(a.cache / "scenes.npz", file.getvalue())
        _last.clear()
        return now
    for first in range(start, len(items), BLOCK):
        if job.stopped():       # the next time goes on from here
            keep(first)
            raise InterruptedError
        block = vectors[first:first + BLOCK]
        alike = block @ vectors[:first + len(block)].T
        alike[np.arange(len(block)), np.arange(first, first + len(block))] = -1
        for i in np.flatnonzero((alike >= least).any(axis=1)):
            near = np.flatnonzero(alike[i, :first + i] >= least)
            if len(near) >= MOST:
                near = near[np.argsort(-alike[i, near], kind="stable")[:MOST - 1]]
            if len(near):
                pairs.append(np.stack([np.full(len(near), items[first + i]), items[near]], axis=1))
                alikes.append(alike[i, near])
        job.step(len(block))
    return keep(len(items))


def waiting(a) -> int:
    """How many measured photos were not compared with the others yet."""
    items, held = [i for i, in a.db.execute("SELECT s.item FROM scenes s JOIN items i ON i.item=s.item")], _held(a)
    return len(items) - (len(set(items) & set(held["items"].tolist())) if _fits(held, len(items)) else 0)


# ---- asking -----------------------------------------------------------------------------------------------------------------------

def near(a, shas: list[str], limit: int = 200) -> list[tuple[str, float]]:
    """The pictures that may well show the same scene as one of these: [(sha, how alike)], the closest first, without these themselves. For many at once:
    reading the measures of 100,000 photos takes most of a second. Call prepare() first."""
    names, vectors, least = _all(a)
    those = set(shas)
    mine = [i for i, s in enumerate(names) if s in those]
    if not mine:
        return []
    alike = (vectors @ vectors[mine].T).max(axis=1)
    found = [(names[i], round(float(alike[i]), 3)) for i in np.argsort(-alike, kind="stable").tolist() if alike[i] >= least and names[i] not in those]
    return found[:limit]


def similar(a, sha: str, limit: int = 24, sure: bool = False) -> list[dict]:
    """The pictures most like this one: [{sha, alike}], the closest first. sure: only those that may well be the same scene. Call prepare() first."""
    names, vectors, least = _all(a)
    if sha not in names:
        return []
    alike = vectors @ vectors[names.index(sha)]
    best = [i for i in np.argsort(-alike)[:limit + 1] if names[i] != sha and (not sure or alike[i] >= least)]
    return [{"sha": names[i], "alike": round(float(alike[i]), 3)} for i in best[:limit]]


_last: dict = {}


def groups(a) -> list[list[str]]:
    """As _groups. With 100,000 pictures that takes about a minute, so the answer is kept until pictures were added or compared again."""
    now = (str(a.path), *a.db.execute("SELECT count(*), max(item) FROM scenes").fetchone(), *a.db.execute("SELECT count(*), max(a) FROM alike").fetchone())
    if _last.get("now") != now:
        _last.update(now=now, groups=_groups(a))
    return _last["groups"]


def quick(a) -> bool:
    """Whether groups() answers at once."""
    count = a.db.execute("SELECT count(*), max(item) FROM scenes").fetchone()
    return count[0] < 5000 or _last.get("now", ())[1:3] == count


def _groups(a) -> list[list[str]]:
    """Pictures that look like one scene, apart from plain look-alikes. In a group everyone is like everyone: one that is only a little like
    the next, and that one like another, would end in one group of the whole archive."""
    held = _compare(quiet(), a, NOW)
    names, vectors, least = _all(a)
    n, place = len(names), {i: k for k, i in enumerate(_measured(a)[0].tolist())}
    if n < 2:
        return []
    close: list[list[tuple]] = [[] for _ in range(n)]
    for (x, y), alike in zip(held["pairs"].tolist(), held["alike"].tolist()):
        if x in place and y in place:
            close[place[x]].append((-alike, place[y]))
            close[place[y]].append((-alike, place[x]))
    near = [[j for _, j in sorted(those)[:MOST]] for those in close]
    alikes = {s: i for i, g in enumerate(lookalike.groups(a)) for s in g}
    found, taken = [], set()
    for i in sorted(range(n), key=lambda i: (-len(near[i]), i)):
        if i in taken:
            continue
        group = [i]
        for j in near[i]:
            if j not in taken and float((vectors[group] @ vectors[j]).min()) >= least:
                group.append(j)
        if len(group) > 1:
            taken.update(group)
            if len({alikes.get(names[j], names[j]) for j in group}) > 1:      # not only copies of one picture
                found.append(sorted(names[j] for j in group))
    return sorted(found, key=lambda g: (-len(g), g[0]))
