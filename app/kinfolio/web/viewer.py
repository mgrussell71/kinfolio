"""START HERE.html (what this drive is, and how to open it) and KinFolio Viewer.html with its data, for any computer without KinFolio. The pages themselves are in app/viewer/.

write() makes everything again from the index, in viewer/data.new, and then puts that in the place of viewer/data in one step: numbers in one
file point into another, so old and new must never be mixed. The form of each file is in docs/DESIGN.md, section 5.

It is quick because it asks as little as possible of the drive: photos are shown from their viewing copies, which are on every drive anyway, so only films and papers
get a small picture here; which files there are is read a folder at a time; and the data files reach the drive all together at the end, before the swap.
"""
import hashlib
import json
import os
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote

from kinfolio import pc
from kinfolio.core import copies, edtf, facts, family, picture, safe, search, welcome
from kinfolio.core.archive import both_names, viewing_name
from kinfolio.core.index import FACT_COLUMNS, _fact
from kinfolio.core.jobs import quiet
from kinfolio.core.later import PartMissing
from kinfolio.web import CoreError, call, people

CHUNK = 500
PAGE, VIEWER = "START HERE.html", "KinFolio Viewer.html"
PAGES = {"start.html": PAGE, "view.html": VIEWER}
AFTER = 300         # seconds without a change before the pages are written by themselves
SPOKEN = ("story", "text", "note", "describe", "take-back")
PLAYS = (".mp4", ".m4v", ".mp3", ".m4a", ".pdf", ".txt", ".md")       # what a browser shows from the original
_ID = re.compile(r"[a-z]-[a-z0-9]+")


# ---- small helpers --------------------------------------------------------------------------------------------------------------

def script(name: str, *values) -> bytes:
    """KF.name(value, ...); as a script that may stand in any page."""
    those = ",".join(json.dumps(v, ensure_ascii=False, separators=(",", ":")) for v in values)
    return f"KF.{name}({those.replace('<', chr(92) + 'u003c').replace(chr(0x2028), chr(92) + 'u2028').replace(chr(0x2029), chr(92) + 'u2029')});\n".encode("utf-8", "replace")


def address(root: Path, path) -> str | None:
    """The way from START HERE.html to a file, for a browser."""
    return "/".join(quote(p, safe="") for p in Path(path).relative_to(root).parts) if path else None


def put(path: Path, data: bytes) -> int:
    """Write a file, unless it is there with the same bytes. Then a copy of the drive needn't copy it again."""
    try:
        if safe.size(path) == len(data) and safe.read(path) == data:
            return 0
    except OSError:
        pass
    safe.write(path, data)
    return len(data)


class _There:
    """Which files are in the archive and how large, a folder at a time: many times quicker than asking for each file, most of all on a USB drive."""

    def __init__(self, home: Path):
        self.home, self.folders = home, {}

    def __call__(self, path: str, size: int | None = None) -> bool:
        folder, _, name = path.rpartition("/")
        if folder not in self.folders:
            try:
                with os.scandir(safe.long(self.home / folder)) as those:
                    self.folders[folder] = {e.name.lower(): e.stat().st_size for e in those}
            except OSError:
                self.folders[folder] = {}
        there = self.folders[folder].get(name.lower())
        return there is not None and size in (None, there)


def said(a) -> int:
    """How long all facts are together, without those about the copies themselves. It only grows, also by a merge: so it tells whether anything
    changed. (Counting the facts would take seconds in a large archive.)"""
    rows = a.db.execute(f"SELECT {FACT_COLUMNS} FROM facts WHERE about>='c-' AND about<'c.'")
    copies_ = sum(len(facts.line({**f, "no": bool(f["no"]), "replaces": list(f["replaces"]), "takes_back": list(f["takes_back"])}).encode("utf-8")) + 1 for f in map(_fact, rows))
    return a.db.execute("SELECT coalesce(sum(done),0) FROM files").fetchone()[0] - copies_


def about_file(root: Path) -> dict | None:
    """What viewer/data/about.js says, or None when there is no (whole) viewer."""
    try:
        text = safe.read(root / "viewer" / "data" / "about.js").decode("utf-8")
        found = json.loads(text[text.index("(") + 1:text.rindex(")")])
        return found if isinstance(found, dict) and "written" in found and safe.exists(root / PAGE) and safe.exists(root / VIEWER) else None
    except (OSError, ValueError):
        return None


def return_text(a) -> str | None:
    """What IF FOUND, PLEASE RETURN TO.txt says. On a copy that was made from another one only the file is there."""
    if now := a.answer(a.copy, "return_to")["value"]:
        return now
    try:
        text = safe.read(a.root / copies.RETURN).decode("utf-8", "replace").replace("\r\n", "\n")
    except OSError:
        return None
    return text.partition("\n\n")[2].rpartition("\n\nIt holds")[0].strip() or None


def refresh(root: Path, **what) -> None:
    """Only the name of the copy, or whom to return it to, has changed."""
    now = about_file(root)
    if now and {**now, **what} != now:
        safe.write(root / "viewer" / "data" / "about.js", script("about", {**now, **what}))


def look(program: Path) -> str:
    """Which version of the pages a program has: with another one they are written again."""
    found = hashlib.sha256()
    for path in [*sorted((program / "app" / "viewer").glob("*")), program / "app" / "ui" / "palettes.css"]:
        if path.is_file():
            found.update(path.read_bytes())
    return found.hexdigest()[:12]


def changed(a, program: Path = pc.ROOT) -> bool:
    now = about_file(a.root)
    return not now or now.get("facts") != said(a) or now.get("look") != look(Path(program))


# ---- writing it --------------------------------------------------------------------------------------------------------------------

def write(job, a, program: Path = pc.ROOT) -> dict:
    """Everything for START HERE.html, in the root of the archive `a`. Returns {items, files, bytes, page}; files and bytes: what was new or different.
    page is False when this program has no viewer page to give along (then only the data is written)."""
    job = job or quiet()
    return _Viewer(job, a, Path(program)).write()


class _Viewer:
    def __init__(self, job, a, program: Path):
        self.job, self.a, self.program, self.root = job, a, program, a.root
        self.home, self.fresh, self.data = a.root / "viewer", a.root / "viewer" / "data.new", a.root / "viewer" / "data"
        self.files = self.bytes = 0
        self.there, self.made = _There(a.path), []
        # what the functions of people.py need of a desk
        self.desk = SimpleNamespace(a=a, keep=lambda name, make: make(), settings=None)

    def count(self, size: int) -> None:
        self.files += size > 0
        self.bytes += size

    def new(self, name: str, *script_) -> None:
        """A data file. Nobody reads it before the swap, so it needn't be on the drive yet: settle() sees to all of them."""
        path = self.fresh / name
        with open(safe.long(path), "wb") as file:
            file.write(script(*script_))
        self.made.append(path)

    def settle(self, pool) -> None:
        """Everything really on the drive, before it gets its place: unplugged after that, no file may turn out to be empty."""
        def one(path: Path) -> None:
            self.job.check()
            with open(safe.long(path), "r+b") as file:
                os.fsync(file.fileno())
        for _ in pool.map(one, self.made):
            pass

    def write(self) -> dict:
        self.a.db.execute("BEGIN")          # one moment, whatever is said while this runs
        try:
            return self.everything()
        finally:
            self.a.db.execute("ROLLBACK")

    def everything(self) -> dict:
        a, job = self.a, self.job
        job.say("Preparing the start page and the Viewer")
        facts_then, self.dropped = said(a), a.index.dropped()
        shutil.rmtree(safe.long(self.fresh), ignore_errors=True)
        safe.sweep(self.home)
        os.makedirs(safe.long(self.fresh / "of"))
        # the numbers are given out once, here: whatever is said while this runs can't move them. Two copies that know the same give the same numbers
        rows = a.db.execute(f"""SELECT item, CASE WHEN d0 IS NULL THEN NULL WHEN d0=0 THEN d1/10000 ELSE d0/10000 END y, date FROM items ORDER BY y IS NULL, y, sort, nth, sha""").fetchall()
        self.year = [y for _, y, _ in rows]
        self.order = [i for i, _, _ in rows]
        self.number = {item: n for n, item in enumerate(self.order)}
        years: list[list] = []      # [the year, the first number, how many, how many of them only have their decade]
        for n, (_, y, date) in enumerate(rows):
            if y is not None:
                if not years or years[-1][0] != y:
                    years.append([y, n, 0, 0])
                years[-1][2] += 1
                years[-1][3] += str(date or "").endswith("X")
        self.of: dict[str, dict[str, list[int]]] = {}
        self.names = {i for i, in a.db.execute("SELECT id FROM entities WHERE type IN ('person','place','event','group') AND root=id") if _ID.fullmatch(i)}
        self.fill_albums()
        self.small_there = {e.name for folder in self.folders(self.home / "small") for e in os.scandir(folder) if e.stat().st_size}
        self.small_used: set[str] = set()
        chunks = range(0, len(self.order), CHUNK)
        job.say("Writing the start page and the Viewer", 0, len(self.order))
        with ThreadPoolExecutor(6, "kinfolio-viewer") as pool:
            for start in chunks:
                job.check()
                self.chunk(start // CHUNK, start, pool)
                job.step(min(CHUNK, len(self.order) - start))
            job.say("Writing the people of the Viewer")
            tree = family.Tree(a)
            self.new("people.js", "people", self.people(tree, pool))
            self.new("family.js", "family", self.family(tree))
            self.new("things.js", "things", self.things())
            for _ in pool.map(lambda id_: job.check() or self.new(f"of/{id_}.js", "of", id_, self.of.get(id_) or ({"in": [], "wrote": [], "about": []} if id_.startswith("p-") else {"items": []})), sorted(self.names)):
                pass
            self.settle(pool)
        page = self.pages()
        here = next((c["name"] for c in copies.register(a) if c["here"]), None)
        self.new("about.js", "about", {"format": 1, "written": facts.now(), "copy": here, "return_to": return_text(a), "items": len(self.order), "chunk": CHUNK, "chunks": len(chunks),
                                       "people": len(tree.people), "start": self.start(tree), "years": years, "undated": sum(y is None for y in self.year), "facts": facts_then, "look": look(self.program), "types": dict(a.db.execute("SELECT type, count(*) FROM items GROUP BY type")), "welcome": self.welcome()})
        with open(safe.long(self.fresh / "about.js"), "r+b") as file:
            os.fsync(file.fileno())
        self.swap()
        self.clear()
        return {"items": len(self.order), "files": self.files, "bytes": self.bytes, "page": page}

    @staticmethod
    def folders(path: Path) -> list[str]:
        return [e.path for e in os.scandir(safe.long(path)) if e.is_dir()] if safe.exists(path) else []

    def welcome(self) -> list[list]:
        """What the author wrote for the first page, as [who, the text]: more than one as long as two texts are to be settled, none when nobody wrote anything."""
        now = welcome.words(self.a)
        return [] if now["starter"] else [[c["by"], c["text"]] for c in now["choices"] or [now]]

    # ---- items

    def fill_albums(self) -> None:
        """Albums with a rule have no links: their items are looked up."""
        self.albums: dict[int, list[str]] = {}
        for id_, in self.a.db.execute("SELECT id FROM entities WHERE type='group' AND root=id AND data LIKE '%\"rule\"%'").fetchall():
            if id_ in self.names and search.group_rule(self.a, id_):
                conditions, values = search.where(self.a, {"groups": [id_]})
                for item, in self.a.db.execute(f"SELECT i.item FROM items i WHERE {conditions}", values):
                    self.albums.setdefault(item, []).append(id_)

    def chunk(self, k: int, start: int, pool) -> None:
        a, items = self.a, self.order[start:start + CHUNK]
        marks = ",".join("?" * len(items))
        cursor = a.db.execute(f"SELECT item, sha, type, name, title, title_status, date, date_status, seconds, pages, turn, stories, text, paths, size FROM items WHERE item IN ({marks})", items)
        names = [c[0] for c in cursor.description]
        rows = {r[0]: dict(zip(names, r)) for r in cursor}
        links: dict[int, list] = {}
        for item, kind, subject, role, status in a.db.execute(f"SELECT item, kind, subject, role, status FROM links WHERE item IN ({marks}) AND rank>=2 ORDER BY rank DESC, subject", items):
            if subject in self.names:
                links.setdefault(item, []).append((kind, subject, role, status))
        found, texts, wanted = [], {}, []
        for i, item in enumerate(items):
            n, r = start + i, rows.get(item)
            if not r:       # it can't disappear; but if it does, the numbers of the others stay right
                found.append({"n": n, "sha": "", "type": "photo", "name": "", "title": None, "when": "", "year": None, "guess": False, "file": None, "view": None, "small": None, "pages": 1,
                              "seconds": None, "stories": [], "people": [], "places": [], "events": [], "groups": [], "text": False})
                continue
            one = self.item(n, r, links.get(item, ()), self.albums.get(item, ()), texts)
            wanted.append((one, r))
            found.append(one)
        for one, r in wanted:       # a photo without its viewing copy gets one again, when that can be
            if r["type"] == "photo" and not one["view"] and self.a.thumb(r["sha"]):
                one["view"] = address(self.root, self.a.viewing(r["sha"]))
        for (one, r), small in zip(wanted, pool.map(lambda w: w[0]["view"] if w[1]["type"] == "photo" and w[0]["view"] else self.small(w[1]), wanted)):
            one["small"] = small
        self.new(f"items-{k:04}.js", "items", k, found)
        self.new(f"text-{k:04}.js", "text", k, texts)

    def item(self, n: int, r: dict, links, albums, texts: dict) -> dict:
        a, sha = self.a, r["sha"]
        original = next((p for path in json.loads(r["paths"]) for p in reversed(both_names(path, sha)) if self.there(p, r["size"])), None)
        shown = lambda page=1: next((f"archive/{quote(p)}" for p in [viewing_name(sha, r["type"], r["turn"] or 0, page)] if self.there(p)), None)  # noqa: E731
        view = shown() or (f"archive/{quote(original)}" if original and r["type"] != "photo" and original.lower().endswith(PLAYS) else None)
        one = {"n": n, "sha": sha, "type": r["type"], "name": r["name"], "title": r["title"], "when": edtf.words(r["date"], ""), "year": self.year[n], "guess": r["date_status"] == facts.SUGGESTED,
               "file": f"archive/{quote(original)}" if original else None, "view": view, "small": None, "pages": r["pages"] or 1, "seconds": r["seconds"],
               "stories": [], "people": [], "places": [], "events": [], "groups": [], "text": False}
        if r["date_status"] == facts.PROBABLY:
            one["probably"] = True
        if r["title_status"] == facts.SUGGESTED:
            one["title_guess"] = True
        if r["type"] == "photo" and one["pages"] > 1:
            one["views"] = [shown(p) for p in range(1, one["pages"] + 1)]
        for kind, subject, role, status in links:
            if kind == "person":
                one["people"].append([subject, role, 1 if status == facts.PROBABLY else 0])
                self.of.setdefault(subject, {"in": [], "wrote": [], "about": []})[role].append(n)
            else:
                one[f"{kind}s"].append(subject)
                self.of.setdefault(subject, {"items": []})["items"].append(n)
        for album in albums:
            if album not in one["groups"]:
                one["groups"].append(album)
                self.of.setdefault(album, {"items": []})["items"].append(n)
        if r["stories"] or r["text"]:
            self.words(sha, n, one, texts)
        return one

    def words(self, sha: str, n: int, one: dict, texts: dict) -> None:
        """The stories and texts. Only the facts of these kinds are read: a photo can also have many faces, and those are long."""
        rows = self.a.db.execute(f"SELECT {FACT_COLUMNS} FROM facts WHERE about=? AND kind IN ({','.join('?' * len(SPOKEN))})", (sha, *SPOKEN))
        for (kind, _), now in facts.resolve([_fact(r) for r in rows], self.dropped).items():
            if not isinstance(now["value"], str) or not now["value"].strip():
                continue
            if kind == "story" and now["status"] != facts.SUGGESTED:
                one["stories"].append([now.get("by"), now["value"]])
            elif kind == "text":        # a weak reading shows too, but always with the word: draft
                texts[str(n)], one["text"] = now["value"], True
                if now["status"] == facts.SUGGESTED or now.get("tool") and now.get("note") == "draft":
                    one["draft"] = True
            elif kind in ("note", "describe") and now["status"] != facts.SUGGESTED:
                one[kind] = now["value"]

    def small(self, r: dict) -> str | None:
        """The small picture, copied from the cache. Its name says which picture it is and how it was turned, so one that is there is right."""
        self.job.check()
        sha, turn = r["sha"], (r["turn"] or 0) if r["type"] == "photo" else 0
        name = picture.thumb_path(self.a, sha, turn).name
        goal = self.home / "small" / sha[:2] / name
        if name not in self.small_there:
            path = self.a.thumb(sha)
            if not path:
                return None
            data = safe.read(path)
            safe.write(goal, data)
            self.count(len(data))
        self.small_used.add(name)
        return address(self.root, goal)

    # ---- people and things

    def people(self, tree, pool) -> list[dict]:
        a, faces = self.a, people.portraits(self.desk)
        notes = {i: json.loads(d) for i, d in a.db.execute("SELECT id, data FROM entities WHERE type='person' AND root=id")}
        self.faces_used: set[str] = set()

        def one(id_: str) -> dict:
            self.job.check()
            p, data, face = tree.people[id_], notes.get(id_, {}), None
            goal = self.home / "faces" / f"{id_}.jpg"
            try:
                path = people.portrait(self.desk, id_) if id_ in faces else None
            except PartMissing:         # no new pictures without the parts in lib/: the one that is there stays
                path = goal if safe.exists(goal) else None
            if path:
                if path != goal:
                    self.count(put(goal, safe.read(path)))
                self.faces_used.add(goal.name)
                face = address(self.root, goal)
            return {"id": id_, "name": p["name"], "years": people.years(p), "born": p.get("born"), "died": p.get("died"), "sex": p.get("sex"), "also": [n[5:] for n in data if n.startswith("also:")],
                    "note": data.get("note", {}).get("value"), "born_place": data.get("born_place", {}).get("value"), "died_place": data.get("died_place", {}).get("value"), "face": face,
                    "count": len(set().union(*self.of.get(id_, {}).values()))}
        return list(pool.map(one, sorted((i for i in tree.people if i in self.names), key=lambda i: (tree.people[i]["name"].casefold(), i))))

    def family(self, tree) -> dict:
        known = lambda *those: all(i in self.names for i in those)  # noqa: E731
        return {"parents": [[c, p, how] for c, them in sorted(tree.parents.items()) for p, how in sorted(them.items()) if known(c, p)],
                "siblings": [[x, y] for x, them in sorted(tree.sibs.items()) for y in sorted(them) if x < y and known(x, y)],
                "partners": [[x, y, link] for x, them in sorted(tree.partners.items()) for y, link in sorted(them.items()) if x < y and known(x, y)]}

    def things(self) -> dict:
        found: dict[str, list] = {"place": [], "event": [], "group": []}
        for id_, type_, name, date, lat, lon, data in self.a.db.execute("""SELECT id, type, name, date, lat, lon, data FROM entities WHERE type IN ('place','event','group') AND root=id
                                                                           ORDER BY type, sort, name COLLATE NOCASE, id"""):
            if id_ not in self.names:
                continue
            d = json.loads(data)
            place = d.get("place", {}).get("value")
            row = self.a.db.execute("SELECT root FROM entities WHERE id=?", (place,)).fetchone() if place else None
            found[type_].append({"id": id_, "name": name, "also": [n[5:] for n in d if n.startswith("also:")], "note": d.get("note", {}).get("value"), "when": edtf.words(date, "") if type_ == "event" else "",
                                 "date": date if type_ == "event" else None, "address": d.get("address", {}).get("value") or None, "lat": lat, "lon": lon, "place": row[0] if row and row[0] in self.names else None, "count": len(self.of.get(id_, {}).get("items", ()))})
        return found

    def start(self, tree) -> str | None:
        """Whoever has the most photos among those with family around them: there the tree opens."""
        near = lambda p: len(tree.parents.get(p, ())) + len(tree.children.get(p, ())) + len(tree.partners.get(p, ())) + len(tree.sibs.get(p, ()))  # noqa: E731
        size = lambda p: sum(map(len, self.of.get(p, {}).values()))  # noqa: E731
        return max((p for p in tree.people if p in self.names), key=lambda p: (near(p) > 1, size(p), near(p), p), default=None)

    # ---- putting it in its place

    def pages(self) -> bool:
        """The pages themselves, from the program."""
        source, there = self.program / "app" / "viewer", False
        for path in sorted(source.glob("*")) if source.is_dir() else ():
            if path.is_file():
                there = there or path.name == "start.html"
                self.count(put(self.root / PAGES[path.name] if path.name in PAGES else self.home / path.name, path.read_bytes()))
        colours = self.program / "app" / "ui" / "palettes.css"
        if colours.is_file():
            self.count(put(self.home / "palettes.css", colours.read_bytes()))
        return there

    def swap(self) -> None:
        """The new data takes the place of the old in one step."""
        self.job.check()
        for path in Path(safe.long(self.fresh)).rglob("*.js"):
            self.count(path.stat().st_size)
        old = self.home / "data.old"
        shutil.rmtree(safe.long(old), ignore_errors=True)
        if safe.exists(self.data):
            safe.replace(self.data, old)
        safe.step("viewer")
        try:
            safe.replace(self.fresh, self.data)
        except OSError:
            if safe.exists(old):
                safe.replace(old, self.data)
            raise
        shutil.rmtree(safe.long(old), ignore_errors=True)

    def clear(self) -> None:
        """Small pictures and faces that nothing points to any more, such as those of a photo that was turned."""
        for folder, used in [*((f, self.small_used) for f in self.folders(self.home / "small")), (safe.long(self.home / "faces"), self.faces_used)]:
            for entry in os.scandir(folder) if os.path.isdir(folder) else ():
                if entry.name not in used:
                    try:
                        os.remove(entry.path)
                    except OSError:
                        pass


# ---- the calls ------------------------------------------------------------------------------------------------------------------------

def later(k, a=None) -> dict:
    """Queue it. One that is waiting already will do."""
    a = a or k.a
    return k.jobs.add("Writing the start page and the Viewer", write, a, k.root, kind="viewer", doing="writing the start page and the Viewer", page="#drives", once=True)


class Keeper:
    """Writes the pages by themselves, when nothing has changed for a while. Nobody waits for it: it stops for any other work, and when KinFolio closes."""

    def __init__(self, k, after: float = AFTER):
        self.k, self.after = k, after
        self.seen, self.since, self.tried, self.job = None, 0.0, None, None

    def look(self, now: float) -> bool:
        """Every half minute or so. True when it began to write."""
        k = self.k
        state = k.jobs.state(self.job) if self.job else None
        if state in ("waiting", "running", "stopping"):
            return False
        if state == "stopped":
            self.tried = None
        self.job = None
        if k.state != "ready" or k.jobs.running:
            self.since = now
            return False
        mark = said(k.a)
        if mark != self.seen:
            self.seen, self.since = mark, now
            return False
        if now - self.since < self.after or mark == self.tried or not changed(k.a, k.root):
            return False
        self.tried = mark
        self.job = k.jobs.add("Writing the start page and the Viewer", write, k.a, k.root, kind="viewer", quiet=True)["job"]
        return True

    def run(self, over) -> None:
        """Until over, an Event, is set."""
        while not over.wait(30):
            try:
                self.look(time.monotonic())
            except Exception as problem:  # noqa: BLE001  it can wait: Drives says that the pages are older
                print(f"The start page could not be kept up to date: {type(problem).__name__}: {problem}", flush=True)


@call("viewer/state")
def state(k, ask):
    now, a = about_file(k.a.root), k.a
    return {"written": now["written"] if now else None, "items": now.get("items", 0) if now else 0, "changed": not now or k.keep("viewer changed", lambda: said(a)) != now.get("facts") or now.get("look") != look(k.root),
            "path": str(a.root / PAGE)}


@call("viewer/open")
def open_(k, ask):
    """One of the two pages, in a new window of the browser that this PC uses."""
    name = {"start": PAGE, "viewer": VIEWER}.get(ask.need("page"))
    if not name:
        raise CoreError("There is no such page.")
    if not about_file(k.a.root):
        raise CoreError("The pages are not written yet. Press Write them now first.")
    pc.open_window(k.a.root / name)


@call("viewer/write")
def write_(k, ask):
    return later(k)
