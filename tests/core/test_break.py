"""Attempts to break it: values that don't fit, a full drive, odd names, damaged files, bad moments, strange family trees."""
import errno
import hashlib
import itertools
import json
import msvcrt
import os
import random
import shutil
import sqlite3
import stat
import threading
import time
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import setup
from kinfolio.core import Archive, bulk, copies, documents, edtf, faces, facts, family, gedcom, groups, ids, importer, jobs, lookalike, merge, outside, picture, places, safe, search
from kinfolio.core.paths import CoreError
from test_facts import everything

ADD = "from kinfolio.core import Archive, importer, jobs\na = Archive.open(sys.argv[1])\nj = jobs.Job().run(importer.add_folder, a, sys.argv[2], by='Ruth', then=())\nprint(j.state, j.error, j.result)"


def photo(path, shade=90, size=(80, 60), **more):
    os.makedirs(safe.long(Path(path).parent), exist_ok=True)
    pixels = np.random.default_rng(shade).integers(0, 255, (6, 8, 3), np.uint8)
    with open(safe.long(path), "wb") as file:
        Image.fromarray(pixels).resize(size).save(file, "JPEG", **more)


def add(a, folder, **more):
    return jobs.Job().run(importer.add_folder, a, folder, by="Ruth", then=(), **more)


def full(*_, **__):
    raise OSError(errno.ENOSPC, "No space left on device")


def sync(a, b):
    for x, y in ((a, b), (b, a), (a, b)):
        facts.take_files(x.path, y.path)
        y.index.update()


def use(a):
    """Everything a page would ask."""
    search.find(a, {"words": "a"}, snippets=True)
    search.facets(a, {})
    search.counts(a)
    search.review(a)
    search.review(a, "to be settled")
    groups.offers(a)
    groups.saved(a)
    places.unnamed(a)
    places.all_places(a)
    copies.register(a)
    faces.groups(a)
    faces.suggest(a)
    family.Tree(a)
    bulk.recent(a)
    for s, in a.db.execute("SELECT sha FROM items").fetchall():
        a.about(s), a.history(s), a.viewing(s), faces.of(a, s), search.links(a, s)
    for kind in ("person", "place", "event", "group"):
        for e in search.entities(a, kind):
            a.about(e["id"])


class Values(setup.Case):
    WEIRD = [None, "", "x", 0, -1, 2**70, 1.5, True, [], ["x"], {}, {"lat": "x", "lon": 1}, {"lat": 91, "lon": 0}, {"box": [1, 2]}, {"box": "abcd"}, {"box": [0, 0, 1, 1], "v": "!"}, {"box": [0, 0, 1, 1], "at": "x", "score": "y"},
             {"path": "../../x", "name": "x", "folder": "x", "type": "photo", "size": 1}, {"path": "originals/x", "size": "big"}, {"people": 5}, {"x": {"y": [None]}}, "stranger", "p-aaaaaaaaaaaaaaaa", "1987", "0000", "a" * 3000]

    def test_what_does_not_fit_is_refused(self):
        a = self.archive()
        s, p, g = setup.item(a), a.new("person", "Ida", by="Ruth"), a.new("group", "Best", by="Ruth")
        for about, kind, key, value in ((s, "turn", "", "sideways"), (s, "turn", "", 45), (s, "title", "", {"x": 1}), (s, "title", "", None), (p, "same", "", ["x"]), (s, "position", "", {"lat": 1}), (s, "position", "", "here"),
                                        (s, "person", p, True), (s, "person", f"{p}/friend", True), (s, "person", f"{g}/in", True), (s, "place", p, True), (s, "group", "", True), (p, "parent", p, "birth"),
                                        (s, "who", "f-1", g), (g, "rule", "", "x"), (p, "born", "", "soon"), (s, "date", "", "0000"), (s, "date", "", "1987\n"), (s, "date", "", "١٩٨٧"), (s, "note", "", float("nan"))):
            lines = len(a.history(about))
            with self.assertRaises(CoreError, msg=(kind, value)):
                a.say(about, kind, value, key=key, by="Ruth")
            with self.assertRaises(CoreError, msg=(kind, value)):
                a.suggest(about, kind, value, key=key, tool="x/y", sure=.5)
            self.assertEqual(len(a.history(about)), lines, "nothing was written")
        self.assertRaises(CoreError, a.say, "z" * 64, "title", "x", by="Ruth")
        self.assertRaises(CoreError, a.new, "person", "x", by="  ")
        self.assertRaises(CoreError, a.reject, s, "title", by="Ruth")
        a.say(s, "my-own-kind", {"any": ["thing"]}, by="Ruth")  # a kind of a team's own may hold anything

    def test_strange_facts_from_another_drive_stop_nothing(self):
        """Lines with a good checksum but values nobody expects: the archive opens, answers, rebuilds and merges."""
        a = self.archive("a")
        subjects = {"item": setup.item(a), **{k: a.new(k, k.title(), by="Ruth") for k in ("person", "place", "event", "group")}, "batch": "b-aaaaaaaaaaaaaaaa", "copy": a.copy, "tree": "t-aaaaaaaaaaaaaaaa"}
        a.say(subjects["item"], "title", "Boat", by="Ruth")
        a.close()
        kinds = sorted({*facts._ITEM, *facts._OTHER, "searched", "undo", "take-back"})
        lines, n = [], 1000
        for about, kind, value in itertools.product(subjects.values(), kinds, self.WEIRD):
            for key in ("", "f-1", subjects["person"] + "/in", about):
                for who in ({"by": "Omar"}, {"tool": "x/y", "sure": .95}):
                    n += 1
                    if n % 7 == 0:  # enough of them, spread evenly
                        lines.append(facts.line({"id": f"w{n}", "n": n, "at": "?", "about": about, "kind": kind, "key": key, "value": value, "no": n % 5 == 0, **who}))
        good = {"id": "g", "n": 1, "at": "x", "about": subjects["item"], "kind": "note", "key": "", "value": "x", "by": "Omar"}
        for field, value in (("n", "7"), ("n", 2**80), ("n", -1), ("n", None), ("n", True), ("key", 5), ("by", ["x"]), ("sure", "very"), ("sure", 7), ("replaces", "abc"), ("replaces", [5]), ("takes_back", {"a": 1}), ("about", 5), ("kind", ["x"]), ("id", 9), ("batch", 3)):
            lines.append(facts.line({**good, "id": f"bad-{field}", field: value}))
        safe.append(self.tmp / "a/archive/facts/c-bbbbbbbbbbbbbbbb/00001.jsonl", lines)
        a = self.archive("a")
        use(a)
        now = everything(a)
        a.rebuild()
        again = everything(a)
        for table in now:
            for x, y in zip(now[table], again[table]):
                if x != y:
                    x, y = ({**(d := json.loads(z)), **json.loads(d.get("data") or "{}")} if isinstance(z, str) else {"row": z} for z in (x, y))
                    self.fail((table, [(k, str(x.get(k))[:200], str(y.get(k))[:200]) for k in {**x, **y} if x.get(k) != y.get(k)][:9]))
        use(a)
        self.archive("b").close()
        a.settle(subjects["item"], "title", "Boat", by="Ruth")
        merge.two_way(None, a, self.tmp / "b", by="Ruth")
        b = self.archive("b")
        self.assertEqual(everything(b), everything(a))
        self.assertEqual((a.answer(subjects["item"], "title")["value"], b.answer(subjects["item"], "title")["status"]), ("Boat", "confirmed"))

    def test_half_letters(self):
        """Half of an emoji: from an old document, a cut-off text in a browser, or a file name."""
        a, folder = self.archive(), self.tmp / "in"
        folder.mkdir()
        (folder / "smile.rtf").write_bytes(rb"{\rtf1 Hello \u-10179?\u-8704? and \u-10179? end}")
        photo(folder / "2011-04-23 half \ud83d.jpg", exif=self.exif("2005:08:02 10:15:00"))
        photo(folder / "sub \udc00" / "plain.jpg", 2)
        job = add(a, folder)
        self.assertEqual((job.state, job.error, job.result["added"], job.result["problems"]), ("done", None, 3, []))
        json.dumps(job.result, ensure_ascii=False).encode("utf-8")
        text = next(v for s, in a.db.execute("SELECT sha FROM items WHERE type='document'") for v in [a.about(s)["text"][""]["value"]])
        self.assertIn("Hello \U0001f600 and", text)
        self.assertEqual(a.db.execute("SELECT date FROM items WHERE name LIKE '%half%'").fetchone()[0], "2005-08-02T10:15:00", "the camera's date is found all the same")
        self.assertEqual(add(a, folder).result["known"], 3)
        s = a.db.execute("SELECT sha FROM items").fetchone()[0]
        self.assertEqual(a.say(s, "title", "ab\ud83d", by="Ruth")["value"], "ab\ufffd")
        a.rebuild()

    @staticmethod
    def exif(when):
        e = Image.Exif()
        e[0x010F], e[0x0110] = "NIKON", "D70"
        e.get_ifd(0x8769)[0x9003] = when
        return e

    def test_names_with_a_space_behind(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "title", "One", by="Ruth ")
        self.assertEqual(a.say(s, "title", "Two", by=" Ruth")["status"], "confirmed", "Ruth is Ruth")


class Answers(setup.Case):
    def test_none_of_it_is_so(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "title", "X", by="Ruth")
        a.say(s, "title", "Y", by="Omar")
        self.assertEqual(a.settle(s, "title", "X", by="Ruth", no=True)["status"], "no")

    def test_taking_off_someone_who_was_joined(self):
        a = self.archive()
        s, one, two = setup.item(a), a.new("person", "Ida", by="Ruth"), a.new("person", "Grandma", by="Ruth")
        a.say(s, "person", key=f"{two}/in", by="Ruth")
        a.join(two, one, by="Ruth")
        shown = [x["id"] for x in search.links(a, s)]
        self.assertEqual(shown, [one])
        a.reject(s, "person", f"{one}/in", by="Ruth")
        self.assertEqual(search.links(a, s), [], "what the page shows can be taken off")
        a.say(s, "person", key=f"{two}/in", by="Ruth")
        done = bulk.apply(a, [s], {"kind": "person", "key": f"{one}/in", "no": True}, by="Ruth", different="replace")
        self.assertEqual(search.links(a, s), [])
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual(len(search.links(a, s)), 1)
        # filters and saved groups that name the one who was joined still work
        group = groups.save(a, "With Grandma", by="Ruth", rule={"people": [two]})["group"]
        for f in ({"people": [two]}, {"people": [one]}, {"groups": [group]}):
            self.assertEqual(search.find(a, f)["total"], 1, f)

    def test_unlink_after_a_join(self):
        a = self.archive()
        child, mother, other = (a.new("person", n, by="Ruth") for n in ("Kit", "Ann", "Anne"))
        family.link_parent(a, child, other, by="Ruth")
        a.join(other, mother, by="Ruth")
        family.unlink(a, child, mother, by="Ruth")
        self.assertEqual(family.Tree(a).around(child)["parents"], [])

    def test_a_refusal_without_a_fact_survives_a_merge(self):
        """A face puts Ida in the photo; Ruth says she isn't in it. On the other drive Omar says she is."""
        a, b = self.archive("a"), self.archive("b")
        s, ida = setup.item(a), a.new("person", "Ida", by="Ruth")
        a.write([{"about": s, "kind": "face", "key": "f-1", "value": {"box": [.1, .1, .2, .2]}, "tool": "faces/x"}])
        a.say(s, "who", ida, key="f-1", by="Ruth")
        sync(a, b)
        a.reject(s, "person", f"{ida}/in", by="Ruth")
        self.assertEqual(search.links(a, s), [])
        b.say(s, "person", key=f"{ida}/in", by="Omar")
        sync(a, b)
        self.assertEqual(a.answer(s, "person", f"{ida}/in")["status"], "to be settled")

    def test_of_two_equally_sure_the_newest(self):
        for order in ((0, 1), (1, 0)):
            both = [{"id": f"x{i}", "n": n, "copy": "c-1", "about": "p-1", "kind": "born", "key": "", "value": v, "tool": "gedcom"} for i, (n, v) in enumerate(((5, "1941"), (9, "1941-10-19")))]
            self.assertEqual(facts.answer([both[i] for i in order])["value"], "1941-10-19")


class SameFace(setup.Case):
    BOX, NEAR = [.1, .1, .2, .2], [.11, .1, .2, .21]

    def two(self):
        a, b = self.archive("a"), self.archive("b")
        s = setup.item(a)
        self.ida, self.eva = (a.new("person", n, by="Ruth") for n in ("Ida", "Eva"))
        sync(a, b)
        return a, b, s

    def test_marked_on_two_drives(self):
        a, b, s = self.two()
        one, two = faces.mark(a, s, self.BOX, by="Ruth", person=self.ida), faces.mark(b, s, self.NEAR, by="Omar", person=self.eva)
        sync(a, b)
        for x in (a, b):
            f, = faces.of(x, s)
            self.assertEqual((f["status"], x.item(s)["settle"]), ("to be settled", 1))
            self.assertEqual({x.answer(s, "who", k)["status"] for k in (one, two)}, {"to be settled"}, "both IDs lead to it")
        self.assertEqual(len(search.review(a, "to be settled")[0]["choices"]), 2)
        self.assertEqual(a.settle(s, "who", self.ida, max(one, two), by="Ruth")["status"], "confirmed")
        sync(a, b)
        for x in (a, b):
            self.assertEqual([(f["who"], f["status"]) for f in faces.of(x, s)], [(self.ida, "confirmed")])
            self.assertEqual([k["id"] for k in search.links(x, s)], [self.ida])
        before = everything(a)
        a.rebuild()
        self.assertEqual(everything(a), before)

    def test_not_a_face_is_not_a_face(self):
        a, b, s = self.two()
        numbers = faces.pack(np.random.default_rng(1).normal(size=128))
        a.suggest(s, "face", {"box": self.BOX, "score": .9, "v": numbers}, key="f-1", tool="faces/one", sure=None)
        b.suggest(s, "face", {"box": self.NEAR, "score": .8, "v": numbers}, key="f-2", tool="faces/two", sure=None)
        sync(a, b)
        self.assertEqual(len(faces.of(a, s)), 1)
        faces.not_a_face(a, s, "f-2", by="Ruth")
        sync(a, b)
        self.assertEqual((faces.of(a, s), faces.of(b, s)), ([], []), "the other finding doesn't take its place")

    def test_a_box_by_hand_keeps_the_numbers(self):
        a, _, s = self.two()
        a.suggest(s, "face", {"box": self.BOX, "score": .9, "v": faces.pack(np.ones(128))}, key="f-zz", tool="faces/one", sure=None)
        faces.mark(a, s, self.NEAR, by="Ruth", person=self.ida)
        self.assertEqual(a.db.execute("SELECT count(*), sum(vector IS NOT NULL), max(model) FROM faces").fetchone(), (1, 1, "faces/one"))

    def test_two_models_side_by_side(self):
        """After a better model came, its longer numbers are never compared with the old ones."""
        a, _, s = self.two()
        r, t = np.random.default_rng(3), [setup.item(a) for _ in range(6)]
        for i, sha in enumerate(t):
            long_ = 128 if i < 3 else 512
            a.suggest(sha, "face", {"box": self.BOX, "score": .9, "v": faces.pack(np.ones(long_) + r.normal(size=long_) / 9)}, key=f"f-{i}", tool=f"faces/m{long_}", sure=None)
        self.assertEqual(sorted(len(g) for g in faces.groups(a)), [3, 3])
        faces.name(a, [{"sha": t[0], "face": "f-0"}], self.ida, by="Ruth")
        faces.suggest(a)
        self.assertEqual({x for x, in a.db.execute("SELECT item-(SELECT min(item) FROM items WHERE sha=?) FROM faces WHERE who IS NOT NULL", (t[0],))}, {0, 1, 2})


class Filters(setup.Case):
    def test_no_items_means_none(self):
        a = self.archive()
        shas = [setup.item(a) for _ in range(3)]
        self.assertEqual((search.find(a, {"items": []})["total"], search.shas(a, {"items": []}), search.find(a, {"items": None})["total"]), (0, [], 3))
        self.assertEqual(search.find(a, {"items": shas[:2]})["total"], 2)

    def test_a_group_of_groups(self):
        a = self.archive()
        one, two, three = (setup.item(a) for _ in range(3))
        inner = groups.save(a, "Inner", [one], by="Ruth")["group"]
        outer = groups.save(a, "Outer", by="Ruth", rule={"groups": [inner]})["group"]
        self.assertEqual(search.shas(a, {"groups": [outer]}), [one])
        a.say(inner, "rule", {"groups": [outer]}, by="Ruth")  # they name each other
        self.assertEqual(search.shas(a, {"groups": [outer]}), [one])
        a.say(outer, "note", "x", by="Ruth")
        groups.saved(a)

    def test_uncertain_dates(self):
        a, by = self.archive(), {}
        for date in ("1987", "1987~", "198X", "19XX", "1987-06/1987-08", "../1950", "1990/..", "1985/1988", "1987-24", "1987-06-14T23:59:59", "1987-02", None):
            by[date] = setup.item(a)
            if date:
                a.say(by[date], "date", date, by="Ruth")
        name = {v: k for k, v in by.items()}
        got = lambda **f: {name[s] for s in search.shas(a, f)}  # noqa: E731
        self.assertEqual(got(years=1987), {"1987", "1987~", "198X", "19XX", "1987-06/1987-08", "1985/1988", "1987-24", "1987-06-14T23:59:59", "1987-02"})
        self.assertEqual(got(years=[1988, 1988]), {"198X", "19XX", "1985/1988", "1987-24"}, "the winter of 1987 ends in 1988")
        self.assertEqual(got(**{"from": "1987-06-14", "to": "1987-06-14"}), {"1987", "1987~", "198X", "19XX", "1987-06/1987-08", "1985/1988", "1987-06-14T23:59:59"})
        self.assertEqual(got(years=[1900, 1940]), {"19XX", "../1950"})
        self.assertEqual(got(**{"from": 1991}), {"1990/..", "19XX"})
        self.assertEqual(got(years=[1989, 1987]), got(years=[1987, 1989]), "the wrong way round is understood")
        self.assertEqual(got(missing=["date"]), {None})
        self.assertEqual(got(missing=["exact date"]), set(by) - {"1987-06-14T23:59:59"})
        for wrong in ("soon", "1990/1980", True, 3.5, {"x": 1}):
            self.assertRaises(CoreError, search.find, a, {"from": wrong})

    def test_years_long_ago(self):
        a = self.archive()
        s = [setup.item(a) for _ in range(4)]
        for x, date in zip(s, ("0987-05-05", "0987-05-05T01:00:00", "9999-12-31", "0001-01-01")):
            a.say(x, "date", date, by="Ruth")
            groups.around(a, x)
        self.assertEqual(set(groups.around(a, s[0])), {s[0], s[1]})
        groups.offers(a, least=1)
        self.assertFalse(edtf.valid("0000-01-01"))


class Trees(setup.Case):
    def bring(self, a, text, name="tree.ged"):
        (self.tmp / name).write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return gedcom.bring_in(a, importer.add_file(a, self.tmp / name, by="Ruth"), by="Ruth")

    def people(self, a):
        return sorted(n for n, in a.db.execute("SELECT name FROM entities WHERE type='person'"))

    def test_strange_content(self):
        a = self.archive()
        text = """0 HEAD
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Ann /Vale/
1 _UID SAME
0 @I2@ INDI
1 NAME Bob /Vale/
1 _UID SAME
0 @I2@ INDI
1 NAME Bobby /Twice/
0 INDI
1 NAME No /Number/
0 @I3@ INDI
1 NAME
1 BIRT
2 DATE 31 FEB 1900
0 @I4@ INDI
1 NAME Self /Parent/
1 SEX ?
1 NOTE @N1@
1 BIRT Y
99 DEEP down
nonsense line
0 @I5@ INDI
1 NAME "Quote" 'n <b>bold</b> // /O'Neil "x"/ Jr.
2 GIVN %s
0 @F1@ FAM
1 HUSB @I4@
1 WIFE @I4@
1 CHIL @I4@
1 CHIL @GONE@
0 @F2@ FAM
1 HUSB @I1@
1 CHIL @I2@
0 @F3@ FAM
1 HUSB @I2@
1 CHIL @I1@
0 TRLR""" % ("x" * 5000)
        r = self.bring(a, text)
        self.assertEqual(r["people"], 7)
        names = self.people(a)
        self.assertEqual(len(names), 7, names)
        for n in ("Ann Vale", "Bob Vale", "Bobby Twice", "No Number", ""):
            self.assertIn(n, names)
        tree = family.Tree(a)  # Ann and Bob are each other's parent in this file
        for x, y in itertools.product(tree.people, repeat=2):
            self.assertTrue(family.relationship(a, x, y, tree)["sentence"])
            tree.around(x), tree.ancestors(x), tree.descendants(x)
        use(a)
        now = everything(a)
        a.rebuild()
        self.assertEqual(everything(a), now)

    def test_a_newer_file_gives_a_number_to_somebody_else(self):
        a = self.archive()
        one = "0 HEAD\n0 @I1@ INDI\n1 NAME Ann /Vale/\n1 BIRT\n2 DATE 1900\n0 @I2@ INDI\n1 NAME Bob /Vale/\n1 BIRT\n2 DATE 1901\n0 TRLR"
        self.bring(a, one)
        ann = search.entities(a, "person", "Ann")[0]["id"]
        two = "0 HEAD\n0 @I1@ INDI\n1 NAME Ann /Vale/\n1 BIRT\n2 DATE 1950\n0 @I5@ INDI\n1 NAME Ann /Vale/\n1 BIRT\n2 DATE 1900\n0 @I2@ INDI\n1 NAME Bob /Vale/\n1 BIRT\n2 DATE 1901\n0 TRLR"
        r = self.bring(a, two, "two.ged")
        self.assertEqual((r["newer"], r["new"], len(self.people(a))), (True, 1, 3), "a second Ann, not the first one changed")
        self.assertEqual(a.answer(ann, "born")["value"], "1900")

    def test_damaged_trees(self):
        whole = (setup.SAMPLES / "family/Family tree/vale and marsh.ged").read_bytes()
        r = random.Random(5)
        for i in range(60):
            data = bytearray(whole)
            for _ in range(r.randint(1, 40)):
                data[r.randrange(len(data))] = r.randrange(256)
            try:
                gedcom.read(bytes(data[:r.randrange(len(data))] if i % 2 else data))
            except CoreError:
                pass


class Merging(setup.Case):
    def test_any_order(self):
        """Trees, faces, turns, removing and bringing back on three drives. Facts files arrive in any order; the outcome is the same."""
        trees = []
        for i, year in enumerate((1900, 1905, 1910)):
            text = "0 HEAD\n" + "".join(f"0 @I{n}@ INDI\n1 NAME {name} /Vale/\n1 _UID U{n}\n1 BIRT\n2 DATE {year + n}\n" for n, name in enumerate(("Ann", "Bob", "Cid", "Dot")[:4 - i % 2]))
            trees.append(self.tmp / f"tree {i}.ged")
            trees[i].write_text(text + f"0 @F1@ FAM\n1 HUSB @I0@\n1 WIFE @I1@\n1 CHIL @I{2 + i % 2}@\n0 TRLR", "utf-8")
        for seed in range(5):
            r = random.Random(seed)
            three = [self.archive(f"{seed}-{n}") for n in "abc"]
            shas = [setup.item(three[0]) for _ in range(5)]
            for x in three:
                gedcom.bring_in(x, importer.add_file(x, trees[0], by="Ruth"), by="Ruth")
            for x in three[1:]:
                sync(three[0], x)
            for _ in range(3):
                for a in three:
                    self.work(a, r, shas, trees)
                x, y = r.sample(three, 2)
                facts.take_files(x.path, y.path)
                y.index.update()
            # every facts file goes to a new archive in an order of its own, some of them first in a shorter form
            files = {}
            for a in three:
                for p in facts.files(a.path):
                    key, data = f"{p.parent.name}/{p.name}", p.read_bytes()
                    files[key] = max(files.get(key, b""), data, key=len)
            seen = []
            for turn in range(3):
                fresh = self.archive(f"{seed}-fresh{turn}")
                order = list(files) * 2
                r.shuffle(order)
                for i, key in enumerate(order):
                    data = files[key]
                    if i < len(order) // 2 and key in order[i + 1:]:
                        data = data[:data.rfind(b"\n", 0, r.randrange(1, len(data))) + 1]
                    if data and len(data) > (os.path.getsize(p) if (p := fresh.path / "facts" / key).exists() else 0):
                        safe.write(p, data)
                    fresh.index.update()
                seen.append(everything(fresh))
                if turn == 2:
                    fresh.rebuild()
                    seen.append(everything(fresh))
            for other in seen[1:]:
                for table in other:
                    self.assertEqual(seen[0][table], other[table], (seed, table))

    def work(self, a, r, shas, trees):
        people = [i for i, in a.db.execute("SELECT id FROM entities WHERE id LIKE 'p-%' ORDER BY id")]
        for _ in range(14):
            s, p, by, pick = r.choice(shas), r.choice(people), r.choice(("Ruth", "Omar")), r.randrange(11)
            if pick == 0:
                gedcom.bring_in(a, importer.add_file(a, r.choice(trees), by=by), by=by)
            elif pick == 1:
                a.suggest(s, "face", {"box": [r.choice((.1, .12, .5)), .1, .2, .2], "score": .9}, key=f"f-{r.randrange(4)}", tool=r.choice(("faces/a", "faces/b")), sure=None)
            elif pick in (2, 3) and faces.of(a, s):
                a.say(s, "who", r.choice([p, "stranger"]), key=r.choice(faces.of(a, s))["face"], by=by, no=r.random() < .3)
            elif pick == 4 and faces.of(a, s):
                faces.not_a_face(a, s, r.choice(faces.of(a, s))["face"], by=by)
            elif pick == 5:
                a.remove(p, by=by)
            elif pick == 6:
                a.bring_back(p, by=by)
            elif pick == 7:
                a.reject(s, "person", f"{p}/in", by=by)
            elif pick == 8:
                q = r.choice(people)
                (a.join if r.random() < .5 and p != q else lambda x, y, by: family.unlink(a, x, y, by=by))(p, q, by=by)
            elif pick == 9:
                a.say(s, "turn", r.choice((0, 90)), by=by, replace=True)
            elif (last := bulk.recent(a)) and not (one := r.choice(last))["undone"]:
                bulk.undo(a, one["batch"], by=by)

    def test_removed_stays_removed_with_a_newer_tree(self):
        a, b = self.archive("a"), self.archive("b")
        ged = "0 HEAD\n0 @I1@ INDI\n1 NAME Ann /Vale/\n0 @I2@ INDI\n1 NAME Bob /Vale/\n0 TRLR"
        for i, text in enumerate((ged, ged.replace("0 TRLR", "0 @I3@ INDI\n1 NAME Cid /Vale/\n0 TRLR"))):
            (self.tmp / f"{i}.ged").write_text(text, "utf-8")
        gedcom.bring_in(a, importer.add_file(a, self.tmp / "0.ged", by="Ruth"), by="Ruth")
        sync(a, b)
        ann = search.entities(a, "person", "Ann")[0]["id"]
        a.remove(ann, by="Ruth")
        gedcom.bring_in(b, importer.add_file(b, self.tmp / "1.ged", by="Omar"), by="Omar")
        b.say(ann, "note", "She sang.", by="Omar")
        sync(a, b)
        for x in (a, b):
            self.assertEqual([p["name"] for p in search.entities(x, "person")], ["Bob Vale", "Cid Vale"])
        gedcom.bring_in(a, importer.add_file(a, self.tmp / "1.ged", by="Ruth"), by="Ruth")
        self.assertEqual(len(search.entities(a, "person")), 2)
        a.bring_back(ann, by="Ruth")
        self.assertEqual(a.answer(ann, "note")["value"], "She sang.")

    def test_two_files_one_name(self):
        """Two different files whose names and first eight letters of the ID are the same: neither ever takes the other's place."""
        seen, pair = {}, None
        for i in itertools.count():
            data = f"note {i:08}".encode()
            head = hashlib.sha256(data).hexdigest()[:8]
            if head in seen:
                pair = [seen[head], data]
                break
            seen[head] = data
        one, two = (hashlib.sha256(d).hexdigest() for d in pair)
        for i, data in enumerate(pair):
            (self.tmp / f"in{i}" / "Notes").mkdir(parents=True)
            (self.tmp / f"in{i}" / "Notes" / "note.txt").write_bytes(data)
        a, b = self.archive("a"), self.archive("b")
        for x, i in ((a, 0), (b, 1)):
            self.assertEqual(add(x, self.tmp / f"in{i}" / "Notes").result["added"], 1)
        b.close()
        merge.two_way(None, a, self.tmp / "b", by="Ruth")
        b = self.archive("b")

        def right():
            for x in (a, b):
                self.assertEqual([x.original(s).read_bytes() for s in (one, two)], pair)
                self.assertTrue(copies.check(None, x, by="Ruth")["ok"])
        right()
        for s in (one, two):  # each is lost once, and comes back without touching the other
            a.original(s).unlink()
            self.assertEqual([m["sha"] for m in copies.check(None, a, by="Ruth", full=False)["missing"] + copies.check(None, a, by="Ruth")["damaged"]], [s])
            b.close()
            self.assertEqual(copies.repair(None, a, self.tmp / "b", by="Ruth")["repaired"], 1)
            b = self.archive("b")
            right()
        made = copies.copy_to(None, a, self.tmp / "c", by="Ruth", name="Third")
        self.assertEqual((made["damaged"], made["problems"], made["finished"]), ([], [], True))
        b = self.archive("c")
        right()


class Drive(setup.Case):
    """A full drive, a bad spot, files marked read-only, and the wrong folder."""

    def test_a_full_drive_adds_all_lines_or_none(self):
        a = self.archive()
        s = setup.item(a)
        path = facts.files(a.path)[0]
        before = path.read_bytes()
        real = safe._put

        def half(file, data):
            if len(data) < 60:
                full()
            return real(file, bytes(data[:len(data) // 2]))
        safe._put = half
        try:
            self.assertRaises(OSError, a.write, [{"about": s, "kind": "note", "value": f"line {i}", "by": "Ruth"} for i in range(9)])
        finally:
            safe._put = real
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(a.answer(s, "note")["status"], "none")
        a.say(s, "note", "Later", by="Ruth")
        self.assertEqual(a.answer(s, "note")["value"], "Later")

    def test_the_drive_fills_up_during_an_import(self):
        source = self.tmp / "in"
        for i in range(12):
            photo(source / f"{i}.jpg", i)
        for name, after in (("write", 3), ("write", 9), ("copy", 0), ("copy", 9), ("_put", 0), ("_put", 1)):
            a = self.archive(f"{name} {after}")
            real, count = getattr(safe, name), itertools.count()

            def fills(*x, **y):
                if next(count) >= after and (name != "write" or "viewing" in str(x[0])):
                    full()
                return real(*x, **y)
            setattr(safe, name, fills)
            try:
                job = add(a, source)
            finally:
                setattr(safe, name, real)
            self.assertEqual(job.state, "failed", (name, after))
            self.assertIn("full", job.error)
            self.assertTrue(importer.unfinished(a), "it can go on")
            again = add(a, source)
            self.assertEqual((again.state, a.db.execute("SELECT count(*), count(width) FROM items").fetchone()), ("done", (12, 12)), (name, after))
            self.assertEqual(again.result["problems"], [])
            a.close()

    def test_no_room_for_the_index(self):
        a = self.archive()
        s = setup.item(a)
        a.db.execute(f"PRAGMA max_page_count={a.db.execute('PRAGMA page_count').fetchone()[0]}")
        job = jobs.Job().run(lambda job, a: a.say(s, "story", "x" * 3_000_000, key="s-1", by="Ruth"), a)
        self.assertIn("full", job.error or "")
        with self.assertRaises(sqlite3.OperationalError) as told:
            a.say(s, "story", "y" * 3_000_000, key="s-2", by="Ruth")
        self.assertTrue(safe.is_full(told.exception))
        self.assertFalse(a.db.in_transaction)
        a.db.execute("PRAGMA max_page_count=1000000")
        a.say(s, "title", "Boat", by="Ruth")
        self.assertEqual((a.item(s)["title"], a.item(s)["stories"]), ("Boat", 2), "both stories were safe on the drive")

    def test_files_from_a_cd(self):
        """Files from a CD are marked read-only. Unplugged before one has its name, it must still go on the next time."""
        source = self.tmp / "in"
        for i in range(3):
            photo(source / f"{i}.jpg", i)
            os.chmod(source / f"{i}.jpg", stat.S_IREAD)
        try:
            self.assertEqual(setup.child(ADD, self.tmp / "one", source, kill_at="copy:1").returncode, 77)
            for left in (self.tmp / "one").rglob("*" + safe.PART):
                os.chmod(left, stat.S_IREAD)  # as an older KinFolio left it
            a = self.archive()
            job = add(a, source)
            self.assertEqual((job.state, job.result["added"], job.result["problems"]), ("done", 3, []))
            self.assertEqual(list(a.path.rglob("*" + safe.PART)), [])
            for s, in a.db.execute("SELECT sha FROM items").fetchall():
                self.assertTrue(os.stat(a.original(s)).st_mode & stat.S_IWRITE)
        finally:
            for i in range(3):
                os.chmod(source / f"{i}.jpg", stat.S_IWRITE)

    def test_a_copy_cut_off_at_the_very_start(self):
        a = self.archive()
        setup.item(a)
        a.close()
        code = "from kinfolio.core import Archive, copies\na = Archive.open(sys.argv[1])\ncopies.copy_to(None, a, sys.argv[2], by='Ruth', name='Second')"
        for kill in ("write:1", "copy:1", "write:2"):
            self.assertEqual(setup.child(code, self.tmp / "one", self.tmp / "two", kill_at=kill).returncode, 77, kill)
            if (self.tmp / "two/archive/copying.json").exists():
                there = sorted(self.tmp.joinpath("two").rglob("*"))
                self.assertRaises(CoreError, Archive.open, self.tmp / "two")
                self.assertEqual(sorted(self.tmp.joinpath("two").rglob("*")), there, "it doesn't become an empty archive of its own")
        done = setup.child(code, self.tmp / "one", self.tmp / "two")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.archive("two")

    def test_a_folder_with_files_of_somebody(self):
        a = self.archive()
        setup.item(a)
        (a.root / "docs").mkdir()
        (a.root / "docs/guide.txt").write_text("program", "utf-8")
        mine = self.tmp / "drive/docs/guide.txt"
        mine.parent.mkdir(parents=True)
        mine.write_text("my own work", "utf-8")
        self.assertRaises(CoreError, copies.copy_to, None, a, self.tmp / "drive", by="Ruth", name="x")
        self.assertEqual((mine.read_text("utf-8"), (self.tmp / "drive/archive").exists()), ("my own work", False))

    def test_a_bad_spot(self):
        """A part of a file can't be read. Here another program holds it, which gives the same kind of error."""
        source = self.tmp / "in"
        for i in range(4):
            photo(source / f"{i}.jpg", i)
        a = self.archive("a")
        add(a, source)
        self.assertTrue(copies.copy_to(None, a, self.tmp / "good", by="Ruth", name="Good")["finished"])
        sha, other = (s for s, in a.db.execute("SELECT sha FROM items ORDER BY sha LIMIT 2"))
        victims = [a.original(sha), a.viewing(other)]
        with open(victims[0], "rb+") as one, open(victims[1], "rb+") as two:
            for file in (one, two):
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 50)
            made = copies.copy_to(None, a, self.tmp / "b", by="Ruth", name="B")
            self.assertEqual(([d["sha"] for d in made["damaged"]], len(made["problems"]), made["finished"]), ([sha], 1, True), "the rest is copied")
            self.assertEqual([d["sha"] for d in copies.check(None, a, by="Ruth")["damaged"]], [sha])
            fixed = copies.repair(None, a, self.tmp / "b", by="Ruth")
            self.assertEqual((fixed["repaired"], len(fixed["still"])), (0, 1))
            for file in (one, two):
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 50)
        b = self.archive("b")
        self.assertEqual([m["sha"] for m in copies.check(None, b, by="Ruth")["missing"]], [sha])
        self.assertEqual(copies.repair(None, b, self.tmp / "good", by="Ruth")["ok"], True)

    def test_facts_that_cannot_be_read(self):
        a = self.archive("a")
        s = setup.item(a)
        safe.append(a.path / "facts/c-bbbbbbbbbbbbbbbb/00001.jsonl", [facts.line({"id": f"b{i}", "n": 50 + i, "about": s, "kind": "story", "key": f"s-{i}", "value": "x" * 900, "by": "Omar"}) for i in range(40)])
        a.close()
        shutil.copytree(self.tmp / "a", self.tmp / "b")
        shutil.rmtree(self.tmp / "a/cache")
        with open(self.tmp / "a/archive/facts/c-bbbbbbbbbbbbbbbb/00001.jsonl", "rb+") as file:
            file.seek(20_000)
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 50)
            a = self.archive("a")
            self.assertIsNotNone(a.item(s), "it opens, with what can be read")
            health = copies.check(None, a, by="Ruth", full=False)
            self.assertFalse(health["ok"])
            r = merge.two_way(None, a, self.tmp / "b", by="Ruth")
            self.assertEqual(len([p for p in r["problems"] if p["file"].startswith("facts/")]), 2, "said, on the way there and back")
            self.assertEqual([p["sha"] for p in r["problems"] if "sha" in p], [s], "a made-up item has no original, and a merge says so")
            file.seek(20_000)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 50)
        a.index.update()
        self.assertEqual(a.item(s)["stories"], 40)

    def test_a_facts_file_that_is_gone(self):
        """The index still knows what was in it, and writes it down again: at the next opening, or at the next thing said."""
        a = self.archive("a")
        s, other = setup.item(a), "c-bbbbbbbbbbbbbbbb"
        safe.append(a.path / f"facts/{other}/00001.jsonl", [facts.line({"id": f"b{i}", "n": 50 + i, "about": s, "kind": "story", "key": f"s-{i}", "value": f"{i}", "by": "Omar"}) for i in range(9)])
        a.index.update()
        done = bulk.apply(a, [s], {"kind": "title", "value": "Boat"}, by="Ruth")
        bulk.undo(a, done["batch"], by="Ruth")
        a.say(s, "title", "Ship", by="Ruth")
        a.say(s, "title", "Pier", by="Omar")
        mine, theirs = a.path / f"facts/{a.copy}/00001.jsonl", a.path / f"facts/{other}/00001.jsonl"
        ids_ = lambda: {f["id"] for p in (mine, theirs) for f, _ in facts.read_file(p) if f}  # noqa: E731
        want, before = ids_(), everything(a)
        a.close()
        mine.unlink()
        theirs.write_bytes(theirs.read_bytes()[:300])
        a = self.archive("a")
        self.assertEqual((ids_(), everything(a)), (want, before))
        a.rebuild()
        self.assertEqual(everything(a), before)
        mine.unlink()  # while it is open
        self.assertEqual(copies.check(None, a, by="Ruth", full=False)["facts"]["damaged"], [{"file": f"facts/{a.copy}/00001.jsonl", "line": 0}], "it is said")
        self.assertLess(want, ids_(), "and already put right")
        a.rebuild()
        self.assertEqual(everything(a)["items"], before["items"])

    def test_a_rebuild_loses_nothing_that_only_the_index_knows(self):
        """One changed letter, and somebody makes the index again before a repair. The same when a newer KinFolio needs a new index."""
        a = self.archive()
        s = setup.item(a)
        a.say(s, "title", "Boat", by="Ruth")
        a.say(s, "note", "She sang", by="Ruth")
        path = facts.files(a.path)[0]
        path.write_bytes(path.read_bytes().replace(b"She sang", b"She sank"))
        with open(path, "rb+") as file:  # it can't be read just now: then the index stays as it is
            msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 50)
            self.assertRaises(CoreError, a.rebuild)
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 50)
        a.rebuild()
        self.assertEqual((a.answer(s, "title")["value"], a.answer(s, "note")["value"]), ("Boat", "She sang"))
        self.assertEqual(len(copies.check(None, a, by="Ruth", full=False)["facts"]["damaged"]), 1, "the damaged line is still reported")
        path.write_bytes(path.read_bytes().replace(b"Boat", b"Goat"))
        a.db.execute("UPDATE meta SET value='0' WHERE key='version'")
        a.close()
        a = self.archive()
        self.assertEqual((a.answer(s, "title")["value"], a.answer(s, "note")["value"]), ("Boat", "She sang"))

    def test_another_archive_in_the_same_place(self):
        """Someone starts over, or puts another archive there, and forgets cache/. Nothing of the old one gets into it."""
        a = self.archive("a")
        a.say(setup.item(a), "title", "Old family", by="Ruth")
        a.close()
        b = self.archive("b")
        b.say(setup.item(b), "title", "New family", by="Omar")
        b.close()
        shutil.rmtree(self.tmp / "a/archive")
        a = self.archive("a")
        self.assertEqual(a.db.execute("SELECT count(*) FROM items").fetchone()[0], 0)
        a.new("person", "Ida", by="Ruth")
        a.close()
        shutil.rmtree(self.tmp / "a/archive")
        shutil.copytree(self.tmp / "b/archive", self.tmp / "a/archive")
        a = self.archive("a")
        self.assertEqual([t for t, in a.db.execute("SELECT title FROM items")], ["New family"])
        self.assertEqual(search.entities(a, "person"), [])
        self.assertNotIn(b"Old family", b"".join(p.read_bytes() for p in facts.files(a.path)))

    def test_a_damaged_index_is_made_again(self):
        a = self.archive()
        s = setup.item(a)
        for i in range(300):
            a.say(s, "story", f"{i} " * 100, key=f"s-{i}", by="Ruth")
        a.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        path = a.index.path
        a.close()
        for start, end in ((0, 100), (4096, 40960), (path.stat().st_size // 2, path.stat().st_size)):
            data = bytearray(path.read_bytes())
            data[start:end] = b"\xaa" * (end - start)
            path.write_bytes(data)
            a = self.archive()
            a.rebuild() if a.index.path == path else None
            self.assertEqual(a.item(s)["stories"], 300)
            path = a.index.path
            a.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            a.close()

    def test_the_index_remembers_what_only_this_copy_knew(self):
        """A damaged line and a lost file, about things said after the other copy was made."""
        a = self.archive("a")
        s = setup.item(a)
        copies.copy_to(None, a, self.tmp / "b", by="Ruth", name="B")
        a.say(s, "title", "Only here", by="Ruth")
        a.say(s, "note", "Also only here", by="Ruth")
        path = facts.files(a.path)[0]
        for harm in (lambda: path.write_bytes(path.read_bytes().replace(b"Only here", b"Only hare")), lambda: path.write_bytes(path.read_bytes().replace(b'{"id":"', b'{"ix":"', 1)), path.unlink):
            before = everything(a)["items"]
            harm()
            self.assertEqual(len(copies.check(None, a, by="Ruth", full=False)["facts"]["damaged"]), 1)
            copies.repair(None, a, self.tmp / "b", by="Ruth")
            self.assertEqual(copies.last_check(a)["facts"]["damaged"], [])
            a.rebuild()
            self.assertEqual(everything(a)["items"], before)

    def test_adding_a_lost_file_again_brings_it_back(self):
        photo(self.tmp / "in/1.jpg", 1)
        a = self.archive()
        add(a, self.tmp / "in")
        s = a.db.execute("SELECT sha FROM items").fetchone()[0]
        a.original(s).unlink()
        self.assertEqual(add(a, self.tmp / "in").result["known"], 1)
        self.assertEqual(safe.sha256(a.original(s)), s)

    def test_unplugged_while_repairing_facts(self):
        a = self.archive("a")
        shas = [setup.item(a) for _ in range(3)]
        for s in shas:
            a.say(s, "title", "Boat house", by="Ruth")
        copies.copy_to(None, a, self.tmp / "b", by="Ruth", name="B")
        path = facts.files(a.path)[0]
        a.close()
        whole = path.read_bytes()
        code = "from kinfolio.core import Archive, copies\na = Archive.open(sys.argv[1])\ncopies.repair(None, a, sys.argv[2], by='Ruth')"
        for n in range(1, 7):
            data = path.read_bytes().replace(whole[:len(whole) // 2], whole[:len(whole) // 2].replace(b"Boat", b"Goat"), 1)
            path.write_bytes(data)
            shutil.rmtree(self.tmp / "a/cache")  # so that the index doesn't know the damaged lines either
            self.assertIn(setup.child(code, self.tmp / "a", self.tmp / "b", kill_at=f"write:{n}").returncode, (0, 77))
            self.assertTrue(path.exists())
            self.assertEqual(setup.child(code, self.tmp / "a", self.tmp / "b").returncode, 0)
            a = self.archive("a")
            self.assertEqual({a.answer(s, "title")["value"] for s in shas}, {"Boat house"}, n)
            self.assertEqual([a.item(s)["title"] for s in shas], ["Boat house"] * 3)
            self.assertEqual(copies.last_check(a)["facts"]["damaged"], [])
            a.close()

    def test_a_repair_keeps_the_look_alikes(self):
        source = self.tmp / "in"
        photo(source / "1.jpg", 1, (400, 300))
        photo(source / "2.jpg", 1, (200, 150))
        a = self.archive("a")
        add(a, source)
        lookalike.compare(a)
        copies.copy_to(None, a, self.tmp / "b", by="Ruth", name="B")
        path = facts.files(a.path)[0]
        path.write_bytes(path.read_bytes().replace(b"Ruth", b"Rath", 1))
        copies.repair(None, a, self.tmp / "b", by="Ruth")
        self.assertEqual(len(lookalike.groups(a)), 1)

    def test_a_file_held_by_another_program_for_a_moment(self):
        target = self.tmp / "x.txt"
        safe.write(target, "one")
        held = open(target, "rb")
        threading.Timer(0.4, held.close).start()
        safe.write(target, "two")
        self.assertEqual(target.read_text("utf-8"), "two")

    def test_many_pages_ask_for_one_small_picture(self):
        photo(self.tmp / "in/1.jpg", 1, (900, 700))
        a = self.archive()
        add(a, self.tmp / "in")
        s = a.db.execute("SELECT sha FROM items").fetchone()[0]
        for _ in range(5):
            picture.thumb_path(a, s).unlink()
            got = []
            threads = [threading.Thread(target=lambda: got.append(a.thumb(s))) for _ in range(12)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            self.assertEqual(len([g for g in got if g and g.exists()]), 12)


class Adding(setup.Case):
    def test_writing_cut_off_at_any_line(self):
        """The last lines of an import never reached the drive. Adding the folder again brings back every clue."""
        source = self.tmp / "in" / "1987-06 Boat"
        exif = Values.exif("2005:08:02 10:15:00")
        exif[0x010E], gps = "Ida and the boat", exif.get_ifd(0x8825)
        gps[1], gps[2], gps[3], gps[4] = "N", (54.0, 30.0, 6.0), "W", (3.0, 9.0, 1.0)
        photo(source / "one.jpg", 1, exif=exif)
        photo(source / "two.jpg", 2)
        (source / "three.txt").write_text("Dear Ida", "utf-8")
        a = self.archive()
        add(a, source)
        told = lambda a: {s: {k: v["value"] for k, v in a.about(s).items() if k in ("date", "position", "title")} | {"text": a.item(s)["text"]} for s, in a.db.execute("SELECT sha FROM items").fetchall()}  # noqa: E731
        want, path = told(a), facts.files(a.path)[0]
        self.assertEqual(sorted(len(v) for v in want.values()), [2, 2, 4])
        whole = path.read_bytes()
        a.close()
        ends = [i + 1 for i, b in enumerate(whole) if b == 10]
        for end in ends[1:]:
            for cut in (end, end - 30):
                path.write_bytes(whole[:cut])
                shutil.rmtree(self.tmp / "one/cache")
                a = self.archive()
                self.assertEqual(add(a, source).state, "done")
                self.assertEqual(told(a), want, cut)
                a.close()

    def test_the_first_of_two_equal_files_cannot_be_read(self):
        source = self.tmp / "in"
        photo(source / "1.jpg", 1)
        shutil.copyfile(source / "1.jpg", source / "2.jpg")
        for bad in ("1.jpg", "2.jpg"):
            a, real = self.archive(bad), safe.copy

            def fails(path, *more, **named):
                if Path(path).name == bad:
                    raise OSError(errno.EIO, "Input/output error")
                return real(path, *more, **named)
            safe.copy = fails
            try:
                r = add(a, source, workers=1).result
            finally:
                safe.copy = real
            self.assertEqual((r["added"], a.db.execute("SELECT count(*) FROM items").fetchone()[0]), (1, 1), (bad, r))

    def test_odd_names(self):
        source = self.tmp / "in"
        names = ["Holiday/a.jpg", "Holiday /b.jpg", "Dots../c.jpg", "aux/d.jpg", "con.jpg", "x" * 240 + ".jpg", "a~b~~c.jpg", "100% & 'so' ! ^ `$x`.jpg", "‏עברית.jpg", "\U0001f600" * 60 + ".jpg", "e\u0301 and \u00e9.jpg",
                 "name .jpg", "two\u2028lines.jpg", "-dash.jpg", "@at.jpg", "#hash [1].jpg", "UPPER.JPG", "{ready}.jpg", " first.jpg"]
        for i, name in enumerate(names):
            photo(source / name, i, exif=Values.exif(f"2005:08:{i + 1:02} 10:15:00"))
        a = self.archive()
        job = add(a, source)
        self.assertEqual((job.state, job.result["added"], job.result["problems"]), ("done", len(names), []))
        for i, name in enumerate(names):
            sha = hashlib.sha256(safe.read(source / name)).hexdigest()
            self.assertEqual((a.item(sha)["name"], a.item(sha)["date"]), (name.split("/")[-1], f"2005-08-{i + 1:02}T10:15:00"))
            self.assertEqual(safe.sha256(a.original(sha)), sha)
        for p in (a.path / "originals").rglob("*"):
            self.assertTrue(p.exists() and not p.name.endswith((" ", ".")), "every name works on every drive")
        self.assertEqual(add(a, source).result["known"], len(names))

    def test_long_paths_on_a_pc_that_refuses_them(self):
        """Most PCs refuse a path of 260 letters that isn't marked as long. This process does so too."""
        source = self.tmp / "in" / "/".join(["a long folder name " + "x" * 40] * 5) / ("Boat " + "y" * 50)
        photo(source / "one.jpg", 1, exif=Values.exif("2005:08:02 10:15:00"))
        photo(source / "two.jpg", 2, (400, 300))
        shutil.copyfile(setup.SAMPLES / "family/Phone/IMG_20190721_160000.heic", safe.long(source / "three.heic"))
        shutil.copyfile(setup.SAMPLES / "family/Camera/MOV_0120.avi", safe.long(source / "four.avi"))
        shutil.copyfile(setup.SAMPLES / "family/Documents/Speech for Marcus 1994.pdf", safe.long(source / "five.pdf"))
        room = 175 - len(str(self.tmp))
        code = """
import os, builtins
def refuse(path):
    if isinstance(path, (str, os.PathLike)) and len(os.path.abspath(path) if not str(path).startswith("\\\\\\\\?") else "") >= 259:
        raise FileNotFoundError(2, "too long for this PC", str(path))
def hook(event, given):
    if event in ("open", "os.scandir", "os.listdir", "os.mkdir", "os.remove", "os.rename", "os.utime", "os.chmod", "sqlite3.connect"):
        for p in given[:2]:
            refuse(p)
for owner, name in ((os, "stat"), (os, "replace"), (os.path, "exists"), (os.path, "isdir"), (os.path, "isfile")):
    def wrap(real, soft):
        def ask(path, *more, **named):
            try:
                refuse(path)
            except FileNotFoundError:
                if soft:
                    return False
                raise
            return real(path, *more, **named)
        return ask
    setattr(owner, name, wrap(getattr(owner, name), owner is os.path))
from pathlib import Path
from kinfolio.core import Archive, copies, enhance, faces, importer, jobs, merge, picture, safe
sys.addaudithook(hook)
one, two, source = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
a = Archive.open(one)
j = jobs.Job().run(importer.add_folder, a, source, by="Ruth", then=("alike", "places", "faces"))
assert j.state == "done" and j.result["added"] == 5 and not j.result["problems"], (j.error, j.result)
rows = {n: s for s, n in a.db.execute("SELECT sha, name FROM items")}
assert a.item(rows["one.jpg"])["date"] == "2005-08-02T10:15:00", a.item(rows["one.jpg"])
assert len(str(a.original(rows["one.jpg"]))) > 260, len(str(a.original(rows["one.jpg"])))
for s in rows.values():
    assert a.viewing(s) and safe.exists(a.viewing(s)) and a.thumb(s), a.item(s)
assert safe.exists(a.path / "lasting" / rows["three.heic"][:2] / (rows["three.heic"] + ".tif"))
picture.set_turn(a, rows["two.jpg"], 90, by="Ruth")
enhance.make(a, rows["two.jpg"], ["fade"], by="Ruth")
assert len(enhance.of(a, rows["two.jpg"])) == 1
made = copies.copy_to(None, a, two, by="Ruth", name="Two")
assert made["finished"] and not made["problems"] and not made["damaged"], made
os.remove(safe.long(a.original(rows["one.jpg"])))
assert len(copies.check(None, a, by="Ruth")["missing"]) == 1
fixed = copies.repair(None, a, two, by="Ruth")
assert fixed["ok"] and fixed["repaired"] == 1, fixed
b = Archive.open(two); importer.add_file(b, sys.argv[4], by="Omar"); b.close()
r = merge.two_way(None, a, two, by="Ruth")
assert (r["items_here"], r["problems"]) == (1, []), r
print("good")
"""
        roots = [self.tmp / (n * room) for n in "ab"]
        done = setup.child(code, *roots, source, setup.SAMPLES / "later/2021-05-10 visit.jpg")
        self.assertIn("good", done.stdout, done.stderr[-3000:])
        for r in (*roots, self.tmp / "in"):
            shutil.rmtree(safe.long(r, always=True), ignore_errors=True)

    def test_damaged_files_of_every_type(self):
        """Bits changed, parts missing: the import never stops, and every file is kept."""
        r, folder = random.Random(11), self.tmp / "in"
        folder.mkdir()
        seeds = [setup.SAMPLES / "family" / p for p in ("Phone/IMG_20190721_160000.heic", "Camera/DSC_0150.jpg", "Documents/school report.tif", "Documents/letter to Hugo.pdf", "Documents/Speech for Marcus 1994.pdf",
                                                        "Documents/family meeting.docx", "To sort/2011-04-23 walk.png", "Phone/VID_20180715_101500.mp4", "Camera/MOV_0120.avi")]
        whole = {p.suffix: p.read_bytes() for p in seeds}
        for suffix, form in ((".gif", "GIF"), (".bmp", "BMP"), (".webp", "WEBP"), (".tga", "TGA"), (".pcx", "PCX"), (".jp2", "JPEG2000")):
            Image.new("RGB", (40, 30), (200, 30, 30)).save(self.tmp / f"x{suffix}", form)
            whole[suffix] = (self.tmp / f"x{suffix}").read_bytes()
        whole.update({".rtf": rb"{\rtf1 Hello {\b there} \u8364? \'e9}", ".html": "<p>Größe &#xD800; &amp; <script>x</p>".encode(), ".psd": b"8BPS\0\1" + bytes(60), ".cr2": b"II*\0" + bytes(300), ".mp3": b"ID3" + bytes(400), ".avif": b"\0\0\0 ftypavif" + bytes(90), ".odt": b"PK\3\4" + bytes(50), ".vob": b"\0\0\1\xba" + bytes(900)})
        for suffix, data in whole.items():
            for n in range(5):
                bad = bytearray(data)
                for _ in range(r.randint(1, 30)):
                    bad[r.randrange(min(len(bad), 3000 if n % 2 else len(bad)))] = r.randrange(256)
                (folder / f"{n}{suffix}").write_bytes(bytes(bad[:r.randrange(1, len(bad))] if n > 2 else bad) + bytes([n]))
        a = self.archive()
        job = jobs.Job().run(importer.add_folder, a, folder, by="Ruth", then=("alike", "places", "faces"))
        self.assertEqual((job.state, job.error), ("done", None))
        self.assertEqual(job.result["left"], 0, job.result["problems"])
        for p in folder.iterdir():
            sha = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(a.original(sha).read_bytes(), p.read_bytes())
            a.thumb(sha)
        self.assertIsInstance(job.result["then"]["faces"], dict)
        use(a)

    def test_documents_that_would_take_forever(self):
        """Damaged pages with thousands of open tags, and a long PDF whose pages share one lettering."""
        page = b"<< /Type /Page /Parent 2 0 R /Contents 5 0 R /Resources << /Font << /F1 6 0 R >> >> >>"
        table = b"beginbfrange\n" + b"\n".join(b"<%04x> <%04x> <%04x>" % (i, i, i) for i in range(20000)) + b"\nendbfrange"
        pdf = b"%PDF-1.4\n2 0 obj\n<< /Type /Pages /Kids [" + b" ".join(b"%d 0 R" % (10 + i) for i in range(300)) + b"] >>\nendobj\n5 0 obj\n<<>>\nstream\nBT /F1 12 Tf <00410042> Tj ET\nendstream\nendobj\n" \
            + b"6 0 obj\n<< /Type0 /ToUnicode 7 0 R >>\nendobj\n7 0 obj\n<<>>\nstream\n" + table + b"\nendstream\nendobj\n" + b"".join(b"%d 0 obj\n%s\nendobj\n" % (10 + i, page) for i in range(300)) \
            + b"".join(b"%d 0 obj\n<< /X /Y >>\nendobj\n" % (1000 + i) for i in range(60000))
        for name, data, want in (("a.html", b"<script>" * 30000 + b"x" * 50000, None), ("b.html", b"<" * 300000, None), ("c.html", b"<b>Hi</b><script>no</script><style>no</style> there", "Hi there"), ("d.pdf", pdf, "\n\n".join(["AB"] * 300)),
                                 ("e.pdf", b"%PDF 1 0 obj <</Type /Page /Contents 2 0 R>> endobj 2 0 obj <<>> stream\n" + b"(a" * 60000 + b"\nendstream endobj", None)):
            (self.tmp / name).write_bytes(data)
            start = time.perf_counter()
            text = documents.text(self.tmp / name)[0]
            self.assertLess(time.perf_counter() - start, 8, name)
            if want:
                self.assertEqual(text, want)

    def test_a_phones_photo_and_its_few_seconds(self):
        source = self.tmp / "in"
        photo(source / "IMG_1.jpg", 1)
        shutil.copyfile(setup.SAMPLES / "family/Phone/VID_20180715_101500.mp4", source / "IMG_1.mp4")
        a, real = self.archive(), outside.exif.read
        outside.exif.read = lambda path: {**real(path), "MakerNotes:ContentIdentifier": "ABC-1"}  # a maker's note can't be made up with the tools here
        try:
            self.assertEqual(add(a, source).state, "done")
        finally:
            del outside.exif.read
        still, clip = (a.db.execute("SELECT sha FROM items WHERE type=?", (t,)).fetchone()[0] for t in ("photo", "video"))
        self.assertEqual((a.about(still)["pair"][clip]["value"], a.about(clip)["pair"][still]["value"]), ("live", "still"))
        self.assertEqual(search.shas(a, {"pairs": False}), [still])


if __name__ == "__main__":
    unittest.main()
