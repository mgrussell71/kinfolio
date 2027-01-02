"""The index: a SQLite file in cache/ that makes the facts quick to search. It can be deleted at any time.

It reads the facts files from where it stopped last time, works out the answers again for the subjects that changed, and
keeps them in plain tables. A rebuild and a small update use the same code (derive), so they give the same result.
"""
import hashlib
import json
import os
import re
import sqlite3
import threading
import unicodedata
import weakref
from itertools import groupby
from pathlib import Path

from kinfolio.core import edtf, facts, ids, safe

VERSION = "5"      # higher than every trial app had. The shape of the tables counts too: see _usable()
NOWHERE = 99999999
RANK = {facts.CONFIRMED: 5, facts.SETTLE: 4, facts.STATED: 3, facts.PROBABLY: 2, facts.SUGGESTED: 1}
LINKS = ("person", "place", "event", "group")

SCHEMA = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT) WITHOUT ROWID;
CREATE TABLE files(path TEXT PRIMARY KEY, done INTEGER, bad INTEGER) WITHOUT ROWID;
CREATE TABLE facts(about TEXT, id TEXT, n INTEGER, copy TEXT, kind TEXT, key TEXT, value TEXT, no INTEGER, by TEXT, tool TEXT,
  sure REAL, at TEXT, replaces TEXT, takes_back TEXT, batch TEXT, note TEXT, PRIMARY KEY(about, id)) WITHOUT ROWID;
CREATE INDEX facts_batch ON facts(batch) WHERE batch IS NOT NULL;
CREATE INDEX facts_link ON facts(key) WHERE kind IN ('person','place','event','group','parent','partner','sibling');
CREATE INDEX facts_who ON facts(value) WHERE kind IN ('who','same');
CREATE TABLE batches(id TEXT PRIMARY KEY, counts INTEGER, label TEXT, by TEXT, at TEXT, size INTEGER, n INTEGER) WITHOUT ROWID;
CREATE TABLE items(item INTEGER PRIMARY KEY, sha TEXT UNIQUE, type TEXT, name TEXT, folder TEXT, paths TEXT, size INTEGER,
  width INTEGER, height INTEGER, seconds REAL, pages INTEGER, camera TEXT, look TEXT, import TEXT, added TEXT,
  date TEXT, d0 INTEGER, d1 INTEGER, sort INTEGER, date_status TEXT, title TEXT, title_status TEXT, lat REAL, lon REAL,
  turn INTEGER, stories INTEGER, text INTEGER, faces INTEGER, settle INTEGER, review INTEGER, pair TEXT, pair_is TEXT,
  searched TEXT, nth TEXT);
CREATE INDEX items_sort ON items(sort, nth, item);
CREATE INDEX items_added ON items(added, item);
CREATE INDEX items_name ON items(name COLLATE NOCASE, item);
CREATE INDEX items_type ON items(type, sort, nth, item);
CREATE INDEX items_import ON items(import, folder);
CREATE INDEX items_lat ON items(lat, lon) WHERE lat IS NOT NULL;
CREATE TABLE links(item INTEGER, kind TEXT, subject TEXT, role TEXT, status TEXT, rank INTEGER, sure REAL,
  PRIMARY KEY(item, kind, subject, role)) WITHOUT ROWID;
CREATE INDEX links_subject ON links(subject, item, role, rank);
CREATE TABLE entities(id TEXT PRIMARY KEY, type TEXT, name TEXT, search TEXT, root TEXT, data TEXT, date TEXT, d0 INTEGER, d1 INTEGER,
  sort INTEGER, lat REAL, lon REAL, radius REAL, settle INTEGER) WITHOUT ROWID;
CREATE INDEX entities_type ON entities(type, name COLLATE NOCASE);
CREATE INDEX entities_root ON entities(root);
CREATE TABLE kin(a TEXT, b TEXT, link TEXT, how TEXT, status TEXT, PRIMARY KEY(a, link, b)) WITHOUT ROWID;
CREATE INDEX kin_b ON kin(b, link);
CREATE TABLE faces(face TEXT, item INTEGER, x REAL, y REAL, w REAL, h REAL, at REAL, score REAL, vector BLOB, model TEXT, who TEXT,
  status TEXT, sure REAL, refused TEXT, PRIMARY KEY(item, face)) WITHOUT ROWID;
CREATE INDEX faces_who ON faces(who, status);
CREATE TABLE review(about TEXT, kind TEXT, key TEXT, value TEXT, sure REAL, tool TEXT, status TEXT, item INTEGER,
  PRIMARY KEY(about, kind, key)) WITHOUT ROWID;
CREATE INDEX review_kind ON review(status, kind, value);
CREATE VIRTUAL TABLE words USING fts5(name, title, story, text, tokenize='unicode61 remove_diacritics 2', prefix='2 3');
CREATE TABLE seen(path TEXT PRIMARY KEY, size INTEGER, changed INTEGER, sha TEXT) WITHOUT ROWID;
CREATE TABLE alike(a INTEGER, b INTEGER, distance INTEGER, PRIMARY KEY(a, b)) WITHOUT ROWID;
CREATE TABLE compared(item INTEGER PRIMARY KEY);
CREATE TABLE scenes(item INTEGER PRIMARY KEY, vector BLOB);
"""
SHAPE = f"{VERSION} {hashlib.sha256(SCHEMA.encode()).hexdigest()[:8]}"     # two programs can call different tables version 3: then the index is made again, never misread
FACT_COLUMNS = "about,id,n,copy,kind,key,value,no,by,tool,sure,at,replaces,takes_back,batch,note"


def fold(text) -> str:
    """Lower case without accents, for finding names."""
    return "".join(c for c in unicodedata.normalize("NFKD", str(text or "")) if not unicodedata.combining(c)).casefold()


def _row(fact: dict, copy: str) -> tuple:
    return (fact["about"], fact["id"], int(fact["n"]), copy, fact["kind"], fact.get("key") or "", facts.plain(fact.get("value")),
            1 if fact.get("no") else 0, fact.get("by"), fact.get("tool"), fact.get("sure"), fact.get("at"),
            json.dumps(fact["replaces"]) if fact.get("replaces") else None,
            json.dumps(fact["takes_back"]) if fact.get("takes_back") else None, fact.get("batch"), fact.get("note"))


def _fact(row) -> dict:
    about, id_, n, copy, kind, key, value, no, by, tool, sure, at, replaces, takes, batch, note = row
    return {"about": about, "id": id_, "n": n, "copy": copy, "kind": kind, "key": key, "value": json.loads(value), "no": no, "by": by,
            "tool": tool, "sure": sure, "at": at, "replaces": json.loads(replaces) if replaces else (),
            "takes_back": json.loads(takes) if takes else (), "batch": batch, "note": note}


overlap = facts.overlap


class _Dropped:
    """`batch in dropped` is true for a bulk change that is unfinished, undone or not known."""

    def __init__(self, good: set[str]):
        self.good = good

    def __contains__(self, batch) -> bool:
        return bool(batch) and batch not in self.good


class Index:
    def __init__(self, archive: Path, cache: Path, progress=None, copy: str = ""):
        self.archive, self.cache, self.copy = Path(archive), Path(cache), copy
        self.cache.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()      # one writer at a time
        self.local = threading.local()
        self.open: weakref.WeakSet = weakref.WeakSet()
        self.progress = progress or (lambda *_: None)
        self.path = self._newest()
        try:
            if self._usable():
                self.update()
                return
        except sqlite3.DatabaseError:  # damaged: it is made again from the facts
            self.close()
            self._make()
            return
        try:
            self.save()
        except OSError as problem:  # a facts file can't be read: open with what can
            if safe.is_full(problem):
                raise
        self._make()

    # ---- the file ---------------------------------------------------------------------------------------------------

    def _newest(self) -> Path:
        there = sorted(self.cache.glob("index-*.sqlite"))
        for old in there[:-1]:
            self._remove(old)
        return there[-1] if there else self.cache / "index-00000.sqlite"

    @staticmethod
    def _remove(path: Path) -> None:
        for tail in ("", "-wal", "-shm", "-journal"):
            try:
                os.remove(str(path) + tail)
            except OSError:
                pass

    def _usable(self) -> bool:
        if not self.path.exists():
            return False
        try:
            db = self.db()
            found = dict(db.execute("SELECT key, value FROM meta WHERE key IN ('version','complete','copy')"))
            if found.get("version") != SHAPE or found.get("complete") != "1":
                return False
            if found.get("copy") != self.copy:
                if self._lost(db):  # another archive was put here, or a new one begun: nothing of the old one may get into it
                    return False
                db.execute("INSERT OR REPLACE INTO meta VALUES('copy',?)", (self.copy,))
            return True
        except sqlite3.DatabaseError:
            return False

    def _connect(self, path: Path) -> sqlite3.Connection:
        db = sqlite3.connect(path, timeout=60, isolation_level=None, check_same_thread=False)
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.DatabaseError:  # damaged: let go of the file, so that it can be removed
            db.close()
            raise
        db.execute("PRAGMA cache_size=-65536")
        db.execute("PRAGMA temp_store=MEMORY")
        db.create_function("fold", 1, fold, deterministic=True)
        return db

    def db(self) -> sqlite3.Connection:
        """This thread's own connection."""
        if getattr(self.local, "path", None) != self.path:
            self.local.held = _Held(self._connect(self.path))
            self.local.path = self.path
            self.open.add(self.local.held)
        return self.local.held.db

    def close(self) -> None:
        with self.lock:
            for held in list(self.open):
                held.close()
            self.local = threading.local()

    def write(self):
        """`with index.write() as db:` one change at a time, all of it or nothing."""
        return _Writing(self)

    # ---- reading facts files --------------------------------------------------------------------------------------------

    def rebuild(self) -> None:
        """Everything again, in a new file beside the old one, which stays in use until the new one is complete."""
        with self.lock:
            self.save()
            self._make()

    def _make(self) -> None:
        with self.lock:
            number = int(self.path.stem.split("-")[1]) + 1
            fresh = self.cache / f"index-{number:05}.sqlite"
            self._remove(fresh)
            db = self._connect(fresh)
            db.execute("PRAGMA synchronous=OFF")
            db.execute("PRAGMA cache_size=-400000")
            db.executescript(SCHEMA)
            db.execute("BEGIN")
            self._read_all(db)
            self._batches(db, None)
            self._entities(db, None)
            self._items(db, None)
            db.execute("INSERT INTO meta VALUES('version',?),('complete','1'),('copy',?)", (SHAPE, self.copy))
            db.execute("COMMIT")
            db.execute("ANALYZE")
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.close()
            with open(fresh, "rb+") as file:
                os.fsync(file.fileno())
            old, self.path = self.path, fresh
            self._remove(old)  # still open in another thread: removed at the next start

    def update(self) -> int:
        """Read what was added to the facts files since last time. Returns how many subjects changed."""
        with self.write() as db:
            changed: set[str] = set()
            self._read_all(db, changed)
            self.derive(db, changed)
            return len(changed)

    def _read_all(self, db, changed: set | None = None) -> None:
        known = {p: (done, bad) for p, done, bad in db.execute("SELECT path, done, bad FROM files")}
        lost = self._lost(db)
        for copy in {name.split("/")[0] for name in lost}:
            try:
                self.restore(copy, db)
                db.executemany("DELETE FROM files WHERE path=?", [(n,) for n in lost if n.startswith(copy + "/")])
            except OSError:  # no room, or a drive that can't be written: a health check keeps saying that it is lost
                lost -= {n for n in lost if n.startswith(copy + "/")}
        for path in facts.files(self.archive):
            name = f"{path.parent.name}/{path.name}"
            done, bad = (0, 0) if name in lost else known.get(name, (0, 0))
            size = safe.size(path)
            if size == done or size < done:
                continue
            self._read(db, path, name, done, bad, changed)

    def _lost(self, db) -> set[str]:
        """The facts files that are gone, or shorter than when they were read."""
        known = db.execute("SELECT path, done FROM files").fetchall()
        sizes = {f"{p.parent.name}/{p.name}": safe.size(p) for p in facts.files(self.archive)} if known else {}
        return {name for name, done in known if sizes.get(name, 0) < done}

    def save(self) -> None:
        """Before this index goes: write down the facts that only it still has, because their lines are damaged or their file is gone."""
        try:
            if not self.path.exists() or (self.db().execute("SELECT value FROM meta WHERE key='copy'").fetchone() or [""])[0] != self.copy:
                return  # of another archive, or never finished
            if self.db().execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                return  # damaged itself: nothing from it goes into the facts
            copies = [c for c, in self.db().execute("SELECT DISTINCT copy FROM facts")]
        except sqlite3.DatabaseError:
            return
        for copy in copies:
            try:
                self.restore(copy)
            except (sqlite3.DatabaseError, ValueError):  # a damaged index: what can't be read here can't be saved
                pass

    def restore(self, copy: str, db=None) -> int:
        """A facts file of this copy is gone or shorter than it was. What the index still remembers is written down again."""
        known, those = self.lines_of(copy, db), [p for p in facts.files(self.archive) if p.parent.name == copy]
        for path in those:
            for fact, _ in facts.read_file(path):
                known.pop(fact and fact["id"], None)
        if known:
            safe.append(those[-1] if those else self.archive / "facts" / copy / "00001.jsonl", list(known.values()))
        return len(known)

    def again(self, name: str) -> None:
        """Read this facts file from its beginning at the next update, because it is about to be replaced by a repaired one."""
        with self.write() as db:
            db.execute("DELETE FROM files WHERE path=?", (name,))

    def _read(self, db, path: Path, name: str, done: int, bad: int, changed: set | None) -> None:
        copy, rows, top = path.parent.name, [], self.top(db)

        def put():
            db.executemany(f"INSERT OR IGNORE INTO facts({FACT_COLUMNS}) VALUES({','.join('?' * 16)})", rows)
            rows.clear()
        try:
            for fact, done in facts.read_file(path, done):
                if fact is None:
                    bad += 1
                    continue
                top = max(top, fact["n"])
                rows.append(_row(fact, copy))
                if changed is not None:
                    changed.add(fact["about"])
                if len(rows) >= 5000:
                    put()
                    self.progress("Reading what is known", None)
        except OSError:  # a bad spot on the drive: the rest of the archive still opens, and a health check reports it
            pass
        put()
        db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)", (name, done, bad))
        db.execute("INSERT OR REPLACE INTO meta VALUES('n',?)", (str(top),))

    @staticmethod
    def top(db) -> int:
        """The highest order number seen, from any copy."""
        found = db.execute("SELECT value FROM meta WHERE key='n'").fetchone()
        return int(found[0]) if found else 0

    def added(self, db, path: Path, new: list[dict], before: int) -> None:
        """Facts this copy has just written: the same as reading them back, but quicker. before: how long the file was."""
        name, copy = f"{path.parent.name}/{path.name}", path.parent.name
        done = db.execute("SELECT done FROM files WHERE path=?", (name,)).fetchone()
        if (done[0] if done else 0) != before:  # an earlier write reached the drive but not the index: read all of it
            changed: set[str] = set()
            self._read_all(db, changed)
            self.derive(db, changed)
            return
        db.executemany(f"INSERT OR IGNORE INTO facts({FACT_COLUMNS}) VALUES({','.join('?' * 16)})", [_row(f, copy) for f in new])
        bad = db.execute("SELECT bad FROM files WHERE path=?", (name,)).fetchone()
        db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)", (name, safe.size(path), bad[0] if bad else 0))
        db.execute("INSERT OR REPLACE INTO meta VALUES('n',?)", (str(max(self.top(db), max(f["n"] for f in new))),))
        self.derive(db, {f["about"] for f in new})

    def lines_of(self, copy: str, db=None) -> dict[str, str]:
        """{ID: line} of every fact that this copy wrote, as the index remembers them. A repair needs it when a facts file is lost."""
        rows = map(_fact, (db or self.db()).execute(f"SELECT {FACT_COLUMNS} FROM facts WHERE copy=?", (copy,)))
        return {f["id"]: facts.line({**f, "no": bool(f["no"]), "replaces": list(f["replaces"]), "takes_back": list(f["takes_back"])}) for f in rows}

    def facts_of(self, about: str, db=None) -> list[dict]:
        rows = (db or self.db()).execute(f"SELECT {FACT_COLUMNS} FROM facts WHERE about=?", (about,))
        return [_fact(r) for r in rows]

    def dropped(self, db=None) -> _Dropped:
        return _Dropped({b for b, in (db or self.db()).execute("SELECT id FROM batches WHERE counts=1")})

    # ---- from facts to tables ---------------------------------------------------------------------------------------------

    def derive(self, db, changed: set[str]) -> None:
        """Work out the changed subjects again, and whatever depends on them."""
        if not changed:
            return
        changed = set(changed)
        batches = {a for a in changed if a.startswith("b-")}
        if batches:
            for batch in self._batches(db, batches):
                changed.update(a for a, in db.execute("SELECT DISTINCT about FROM facts WHERE batch=?", (batch,)))
        people = {a for a in changed if len(a) != 64 and not a.startswith("b-")}
        if people:
            for moved in self._entities(db, people):  # removed, brought back or joined with another: what points there changes
                changed.update(a for a, in db.execute(
                    "SELECT DISTINCT about FROM facts WHERE kind IN ('person','place','event','group','parent','partner','sibling') AND key>=? AND key<?",
                    (moved, moved + "0")))
                changed.update(a for a, in db.execute("SELECT DISTINCT about FROM facts WHERE kind IN ('who','same') AND value=?",
                                                      (facts.plain(moved),)))
            more = {a for a in changed if len(a) != 64 and not a.startswith("b-")} - people
            if more:
                self._entities(db, more)
        self._items(db, {a for a in changed if len(a) == 64})

    @staticmethod
    def _groups(db, abouts, where: str):
        """(subject, its facts) for the subjects asked for, or for all."""
        if abouts is None:
            rows = db.cursor().execute(f"SELECT {FACT_COLUMNS} FROM facts WHERE {where} ORDER BY about")
            for about, those in groupby(rows, key=lambda r: r[0]):
                yield about, [_fact(r) for r in those]
        else:
            for about in sorted(abouts):
                yield about, [_fact(r) for r in db.execute(f"SELECT {FACT_COLUMNS} FROM facts WHERE about=?", (about,))]

    def _batches(self, db, which) -> list[str]:
        changed = []
        for batch, those in self._groups(db, which, "about>='b-' AND about<'b.'"):
            counts = 0 if facts.dropped(those) else 1
            before = db.execute("SELECT counts FROM batches WHERE id=?", (batch,)).fetchone()
            closing = next((f for f in those if f["kind"] == "batch"), None)
            value = (closing or {}).get("value") or {}
            db.execute("INSERT OR REPLACE INTO batches VALUES(?,?,?,?,?,?,?)", (batch, counts, value.get("label", ""),
                       (closing or {}).get("by") or (closing or {}).get("tool"), (closing or {}).get("at"), value.get("count", 0), (closing or {}).get("n", 0)))
            if (before[0] if before else 0) != counts:
                changed.append(batch)
        return changed

    def _roots(self, db) -> dict[str, str]:
        return dict(db.execute("SELECT id, root FROM entities"))

    def _entities(self, db, which) -> list[str]:
        """People, places, events, groups, copies and imports. Returns those that were removed, came back or were joined."""
        dropped, moved, rows, kin = self.dropped(db), [], [], []
        before = {} if which is None else {i: (r, t) for i, r, t in db.execute("SELECT id, root, type FROM entities")}
        for about, those in self._groups(db, which, "length(about)<64 AND NOT (about>='b-' AND about<'b.')"):
            answers = facts.resolve(those, dropped)
            is_ = answers.get(("is", ""), {})
            if about == ids.ARCHIVE:     # the archive itself is always there: nobody makes or removes it
                is_ = {"value": "archive"}
            gone = is_.get("value") is None
            same = answers.get(("same", ""), {}).get("value")
            data, also, settle, review = {}, [], 0, []
            for (kind, key), a in answers.items():
                if a["status"] in (facts.NO, facts.NONE):
                    continue
                settle += a["status"] == facts.SETTLE
                if a["status"] in (facts.SETTLE, facts.SUGGESTED) and not gone:
                    review.append((about, kind, key, facts.plain(a["value"]), a.get("sure"), a.get("tool"), a["status"], None))
                if kind == "also":
                    also.append(key)
                elif kind in ("parent", "partner", "sibling"):
                    kin.append((about, key, kind, a["value"] if isinstance(a["value"], str) else facts.plain(a["value"]), a["status"]))
                    continue
                data[f"{kind}:{key}" if key else kind] = {k: a[k] for k in ("value", "status", "sure", "tool", "by") if a.get(k) is not None}
            if gone and is_.get("status") == facts.NO:
                data["is"] = {"status": facts.NO}      # removed by a person, which is something else than not known (yet)
            name = str(data.get("name", {}).get("value") or "")
            date = data.get("date" if about.startswith("e-") else "born", {}).get("value")
            d0, d1, sort = edtf.span(date) if edtf.valid(date) else (None, None, NOWHERE * 10**6)
            spot = data.get("position", {}).get("value") or {}
            rows.append((about, "" if gone else str(is_["value"]), name, " " + " ".join(fold(x) for x in [name, *also, *([str(data["address"].get("value") or "")] if "address" in data else [])]), same or about,
                         json.dumps(data, ensure_ascii=False), date, d0, d1, sort, spot.get("lat"), spot.get("lon"), spot.get("radius"), settle))
            if which is not None:
                db.execute("DELETE FROM review WHERE about=?", (about,))
                db.execute("DELETE FROM kin WHERE a=?", (about,))
            db.executemany("INSERT OR REPLACE INTO review VALUES(?,?,?,?,?,?,?,?)", review)
        db.executemany(f"INSERT OR REPLACE INTO entities VALUES({','.join('?' * 14)})", rows)
        if which is None or any(r[4] != r[0] or before.get(r[0], (r[0], "")) != (r[0], r[1]) for r in rows):
            self._join(db)
        known = {i: (r, t) for i, r, t in db.execute("SELECT id, root, type FROM entities")}
        db.executemany("INSERT OR REPLACE INTO kin VALUES(?,?,?,?,?)", kin)
        if which is not None:
            full = lambda those, i: (those.get(i, (i, ""))[0], those.get(those.get(i, (i, ""))[0], ("", ""))[1])  # noqa: E731  its root, and whether that exists
            moved = [i for i in known if full(before, i) != full(known, i)]
        return moved

    @staticmethod
    def _join(db) -> None:
        """Follow "same as" to one ID each. Two that point at each other become the one whose ID sorts first.

        One that points at somebody who isn't known shows as itself: when a family tree is taken back, those who were joined with the people in it stay, with
        their photos. (Somebody whom a person removed is known, and takes along who was joined with them.)"""
        same, there = {}, {i for i, in db.execute("""SELECT id FROM entities WHERE type<>'' OR data LIKE '%"is": {"status": "no"}%'""")}
        for about, data in db.execute("SELECT id, data FROM entities WHERE data LIKE '%\"same\"%'"):
            value = json.loads(data).get("same", {}).get("value")
            if value and value != about and value in there:
                same[about] = value
        db.execute("UPDATE entities SET root=id WHERE root<>id")
        for start in same:
            path, at = [start], start
            while at in same and same[at] not in path:
                at = same[at]
                path.append(at)
            root = min(path[path.index(same[at]):]) if at in same else at
            db.execute("UPDATE entities SET root=? WHERE id=?", (root, start))

    def _items(self, db, which) -> None:
        dropped, fresh = self.dropped(db), which is None
        known = {i: (r, t) for i, r, t in db.execute("SELECT id, root, type FROM entities")}
        count = 0
        for sha, those in self._groups(db, which, "length(about)=64"):
            self._item(db, sha, those, dropped, known, fresh)
            count += 1
            if count % 2000 == 0:
                self.progress("Preparing the index", count)

    def _item(self, db, sha: str, those: list[dict], dropped, known: dict, fresh: bool) -> None:
        there = None if fresh else db.execute("SELECT item FROM items WHERE sha=?", (sha,)).fetchone()
        if there:
            for table in ("links", "faces"):
                db.execute(f"DELETE FROM {table} WHERE item=?", there)
            db.execute("DELETE FROM words WHERE rowid=?", there)
            db.execute("DELETE FROM review WHERE about=?", (sha,))
        stand = facts.standing(those, dropped)
        records = sorted((f for f in stand if f["kind"] == "item" and not f.get("no") and facts.fits(sha, "item", f["key"], f["value"])), key=facts.order)
        if not records:
            if there:
                db.execute("DELETE FROM items WHERE item=?", there)
            return
        slots = facts.slots(stand)
        answers = {slot: facts.answer(s) for slot, s in slots.items()}

        def root(subject):
            seen, at = known.get(subject, (subject, "")), subject
            at = seen[0]
            return at if known.get(at, ("", ""))[1] else None  # nothing is linked to someone who was removed

        first = records[0]["value"]
        number = lambda k: v if isinstance(v := first.get(k), (int, float)) and abs(v) < 2**60 else None  # noqa: E731
        word = lambda k: v if isinstance(v := first.get(k), str) else None  # noqa: E731
        look = word("look") if len(word("look") or "") == 32 and not set(first["look"]) - set("0123456789abcdef") else None
        date = answers.get(("date", ""), {})
        when = date.get("value") if edtf.valid(date.get("value")) else None
        d0, d1, sort = edtf.span(when) if when else (None, None, NOWHERE * 10**6)
        title, spot = answers.get(("title", ""), {}), answers.get(("position", ""), {}).get("value") or {}
        links, faces, review, stories, texts, settle, turn, pair, pair_is, searched, refused = {}, [], [], [], [], 0, 0, None, None, None, set()

        def link(kind, subject, role, a):
            rank = RANK[a["status"]]
            if links.get((kind, subject, role), (0,))[0] < rank:
                links[(kind, subject, role)] = (rank, a["status"], a.get("sure"))

        for (kind, key), a in answers.items():
            status = a["status"]
            if kind == "person" and status == facts.NO:
                refused.add(f"{root(key.partition('/')[0])}/{key.partition('/')[2]}")
            if status in (facts.NO, facts.NONE):
                continue
            settle += status == facts.SETTLE
            if kind == "face":
                box = a["value"]
                who = answers.get(("who", key), {"status": facts.NONE, "value": None})
                pid = root(who["value"]) if who["value"] and who["value"] != "stranger" else who["value"]
                no = [f["value"] for f in slots.get(("who", key), ()) if f.get("no")]
                faces.append((key, box, a, who, pid, no))
            elif kind in LINKS:
                subject, _, role = key.partition("/")
                subject = root(subject)
                if subject:
                    link(kind, subject, role, a)
            elif kind == "story" and a["value"]:
                stories.append(str(a["value"]))
            elif kind in ("text", "describe", "note") and a["value"]:
                texts.append(str(a["value"]))
            elif kind == "turn":
                turn = a["value"]
            elif kind == "pair":
                pair, pair_is = key, a["value"]
            elif kind == "searched" and key.startswith("faces/"):
                searched = f"{searched or '|'}{key}|"
            if status in (facts.SETTLE, facts.SUGGESTED) and kind not in ("face", "enhanced", "item", "found", "pair", "searched") \
                    and not (kind == "who" and answers.get(("face", key), {}).get("status") in (None, facts.NO, facts.NONE)):
                review.append((sha, kind, key, facts.plain(a["value"]), a.get("sure"), a.get("tool"), status))
        for key, box, a, who, pid, no in faces:
            if pid and pid != "stranger" and who["status"] in RANK and f"{pid}/in" not in refused:
                link("person", pid, "in", who)
        values = (sha, first.get("type"), first.get("name"), first.get("folder"),
                  json.dumps(list(dict.fromkeys(r["value"]["path"] for r in records)), ensure_ascii=False), first.get("size"),
                  number("width"), number("height"), number("seconds"), number("pages"), word("camera"), look,
                  word("import"), records[0]["at"], when, d0, d1, sort, date.get("status"), title.get("value"), title.get("status"),
                  spot.get("lat"), spot.get("lon"), turn, len(stories), 1 if texts else 0, len(faces), settle, len(review), pair, pair_is, searched,
                  in_folder(word("folder") or "", word("name") or ""))
        if there:
            item = there[0]
            db.execute(f"INSERT OR REPLACE INTO items VALUES({','.join('?' * 34)})", (item, *values))
        else:
            item = db.execute(f"INSERT INTO items VALUES(NULL,{','.join('?' * 33)})", values).lastrowid
        db.executemany("INSERT INTO links VALUES(?,?,?,?,?,?,?)", [(item, *k, s, r, sure) for k, (r, s, sure) in links.items()])
        for i, (key, box, a, *rest) in enumerate(faces):  # a box drawn by a person has no numbers: those of the tool that saw the same face still serve
            seen = next((f for f in reversed(slots[("face", key)]) if facts.is_tool(f) and not f.get("no") and f["value"].get("v")), None)
            if seen and not box.get("v"):
                faces[i] = (key, {**seen["value"], **box}, {**a, "tool": seen["tool"]}, *rest)
        db.executemany("INSERT OR REPLACE INTO faces VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
            (key, item, *box["box"], box.get("at"), box["score"] if isinstance(box.get("score"), (int, float)) else None, _vector(box.get("v")), a.get("tool"), pid,
             who["status"] if who["status"] in RANK else None, who.get("sure"), json.dumps(no) if no else None)
            for key, box, a, who, pid, no in faces])
        db.executemany("INSERT OR REPLACE INTO review VALUES(?,?,?,?,?,?,?,?)", [(*r, item) for r in review])
        where = " ".join(dict.fromkeys(f"{r['value'].get('name', '')} {r['value'].get('folder', '')}" for r in records))
        titles = dict.fromkeys(str(t) for t in [title.get("value"), *sorted(str(c["value"]) for c in title.get("choices") or ())] if t)  # all of them while it is to be settled
        db.execute("INSERT INTO words(rowid, name, title, story, text) VALUES(?,?,?,?,?)",
                   (item, where, "\n".join(titles), "\n".join(stories), "\n".join(texts)))


def in_folder(folder: str, name: str) -> str:
    """Where a file stands in its folder, as File Explorer shows it: "scan 2" before "scan 10". The order of items with the same date."""
    return re.sub(r"\d+", lambda m: f"{len(m[0].lstrip('0')):02}{m[0].lstrip('0')}", f"{folder}\t{name}".lower())


class _Held:
    """A connection that closes itself when its thread is gone: a web server starts many short threads."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def close(self) -> None:
        try:
            self.db.close()
        except sqlite3.Error:
            pass

    __del__ = close


class _Writing:
    def __init__(self, index: Index):
        self.index = index

    def __enter__(self) -> sqlite3.Connection:
        self.index.lock.acquire()
        try:
            self.db = self.index.db()
            self.nested = self.db.in_transaction
            if not self.nested:
                self.db.execute("BEGIN IMMEDIATE")
        except BaseException:
            self.index.lock.release()
            raise
        return self.db

    def __exit__(self, kind, *_):
        try:
            if not self.nested:
                try:
                    self.db.execute("COMMIT" if kind is None else "ROLLBACK")
                except sqlite3.Error:  # no room for the index: the facts are safe on the drive, and are read again next time
                    if self.db.in_transaction:
                        self.db.execute("ROLLBACK")
                    if kind is None:
                        raise
        finally:
            self.index.lock.release()


def _vector(text: str | None) -> bytes | None:
    import base64
    try:
        found = base64.b64decode(text) if text else None
        return found if found and len(found) <= 8192 else None
    except ValueError:
        return None

