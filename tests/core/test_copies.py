"""Copies, health, repair and merging, also when the drive is pulled out halfway."""
import json
import os
import shutil
import time
import unittest

import setup
from kinfolio.core import Archive, bulk, copies, enhance, facts, importer, jobs, merge, safe, search
from kinfolio.core.paths import CoreError
from test_facts import everything

COPY = "from kinfolio.core import Archive, copies\na = Archive.open(sys.argv[1])\nprint(copies.copy_to(None, a, sys.argv[2], by='Ruth', name='Second'))"
MERGE = "from kinfolio.core import Archive, merge\na = Archive.open(sys.argv[1])\nprint(merge.two_way(None, a, sys.argv[2], by='Ruth'))"


def files(a):
    return {r: safe.sha256(a.path / r) for part in ("originals", "viewing", "lasting", "enhanced") for r, _ in [(f"{part}/{x}", s) for x, s in copies.tree(a.path / part)]} if a.path.exists() else {}


def same_answers(test, a, b):
    one, two = everything(a), everything(b)
    for table in one:
        test.assertEqual(one[table], two[table], table)


class Copying(setup.Family):
    def test_a_full_copy(self):
        a = self.a
        (a.root / "Start.cmd").write_text("rem", "utf-8")
        (a.root / "app").mkdir()
        (a.root / "app/x.py").write_text("1", "utf-8")
        copies.return_to(a, "Ruth, Harbour Road 1", by="Ruth")
        target = self.tmp / "drive E" / "KinFolio"
        r = copies.copy_to(None, a, target, by="Ruth", name="Omar's drive", holder="Omar", where="Port Merrin")
        self.assertEqual(r["problems"], [])
        b = Archive.open(target)
        self.opened.append(b)
        self.assertEqual(b.copy, r["copy"])
        self.assertEqual(files(a), files(b))
        self.assertTrue((target / "app/x.py").exists() and (target / copies.RETURN).exists())
        self.assertFalse(any((target / "cache").glob("unfinished*")))
        same_answers(self, a, b)
        known = {c["name"]: c for c in copies.register(b)}
        self.assertEqual((known["Omar's drive"]["holder"], known["Omar's drive"]["here"], known["The first copy"]["here"]), ("Omar", True, False))
        for wrong in (target, a.root / "inside", self.tmp):
            self.assertRaises(CoreError, copies.copy_to, None, a, wrong, by="Ruth", name="x")

    def test_unplugged_while_copying(self):
        a, target = self.a, self.tmp / "two"
        a.close()
        for kill in ("copy:20", "copy-block:30", "copy:60", "write:2"):
            done = setup.child(COPY, a.root, target, kill_at=kill)
            self.assertEqual(done.returncode, 77, (kill, done.stdout, done.stderr))
            self.assertRaises(CoreError, Archive.open, target)  # an unfinished copy says so
        done = setup.child(COPY, a.root, target)
        self.assertEqual(done.returncode, 0, done.stderr)
        a, b = Archive.open(a.root), Archive.open(target)
        self.opened += [a, b]
        self.assertEqual(files(a), files(b))
        same_answers(self, a, b)
        self.assertEqual(list(target.rglob("*" + safe.PART)), [])
        self.assertEqual(len(copies.register(a)), 2, "one new copy, however often it was started")


class Health(setup.Family):
    def test_find_and_repair(self):
        a = self.a
        copies.copy_to(None, a, self.tmp / "two", by="Ruth", name="Second")
        good = files(a)
        self.assertTrue(copies.check(None, a, by="Ruth")["ok"])
        flip, cut, gone, view = (a.original(self.sha[k]) for k in ("Christmas 1987/xmas_1.jpg", "Christmas 1987/xmas_2.jpg", "Christmas 1987/xmas_3.jpg", "Camera/DSC_0104.jpg"))
        data = bytearray(flip.read_bytes())
        data[5000] ^= 1  # one bit
        flip.write_bytes(data)
        cut.write_bytes(cut.read_bytes()[:900])
        gone.unlink()
        a.viewing(self.sha["Camera/DSC_0104.jpg"]).unlink()
        path = next(p for p in facts.files(a.path) if b"xmas_4.jpg" in p.read_bytes())
        text = path.read_bytes()
        spot = text.index(b"xmas_4.jpg")
        path.write_bytes(text[:spot] + b"X" + text[spot + 1:])
        quick = copies.check(None, a, by="Ruth", full=False)
        self.assertEqual((len(quick["missing"]), len(quick["damaged"])), (1, 1), "a quick check sees what is missing or shorter")
        r = copies.check(None, a, by="Ruth")
        self.assertEqual(([x["name"] for x in r["missing"]], sorted(x["name"] for x in r["damaged"]), len(r["facts"]["damaged"]), r["viewing_missing"], r["ok"]),
                         (["xmas_3.jpg"], ["xmas_1.jpg", "xmas_2.jpg"], 1, 1, False))
        self.assertFalse(next(c for c in copies.register(a) if c["here"])["health"]["ok"])
        a.rebuild()
        fixed = copies.repair(None, a, self.tmp / "two", by="Ruth")
        self.assertEqual((fixed["repaired"], fixed["still"], fixed["ok"]), (3, [], True))
        self.assertTrue(copies.check(None, a, by="Ruth")["ok"])
        self.assertEqual(files(a), good)
        self.assertEqual(len(list((a.path / "set-aside").iterdir())), 3, "damaged files are kept aside, not thrown away: two photos and the facts file")
        self.assertTrue(view.exists())

    def test_what_only_the_other_copy_has_is_told_apart(self):
        a = self.a
        copies.copy_to(None, a, self.tmp / "two", by="Ruth", name="Second")
        from PIL import Image
        (self.tmp / "extra").mkdir()
        Image.new("RGB", (800, 600), (20, 120, 200)).save(self.tmp / "extra" / "kite.jpg")
        with Archive.open(self.tmp / "two") as b:
            jobs.Job().run(importer.add_folder, b, self.tmp / "extra", by="Omar")
        a.original(self.sha["Christmas 1987/xmas_1.jpg"]).unlink()
        r = copies.repair(None, a, self.tmp / "two", by="Ruth")
        self.assertEqual((r["repaired"], r["new"], r["still"], r["ok"]), (1, 1, [], True))

    def test_a_damaged_donor_is_not_used(self):
        a = self.a
        copies.copy_to(None, a, self.tmp / "two", by="Ruth", name="Second")
        mine = a.original(self.sha["Christmas 1987/xmas_1.jpg"])
        theirs = self.tmp / "two" / "archive" / mine.relative_to(a.path)
        theirs.write_bytes(b"x" * mine.stat().st_size)
        mine.unlink()
        r = copies.repair(None, a, self.tmp / "two", by="Ruth")
        self.assertEqual((r["repaired"], len(r["still"]), r["ok"]), (0, 1, False))
        self.assertFalse(mine.exists())

    def test_unplugged_while_repairing(self):
        a = self.a
        copies.copy_to(None, a, self.tmp / "two", by="Ruth", name="Second")
        good = files(a)
        for k in ("Christmas 1987/xmas_1.jpg", "Christmas 1987/xmas_2.jpg"):
            path = a.original(self.sha[k])
            path.write_bytes(b"x" * path.stat().st_size)
        self.assertEqual(len(copies.check(None, a, by="Ruth")["damaged"]), 2)
        a.close()
        code = "from kinfolio.core import Archive, copies\na = Archive.open(sys.argv[1])\nprint(copies.repair(None, a, sys.argv[2], by='Ruth'))"
        for kill in ("copy-block:1", "copy:1", "repair:1", "repair:1"):  # the last ones: the damaged file is aside, the good one not yet in its place
            self.assertEqual(setup.child(code, a.root, self.tmp / "two", kill_at=kill).returncode, 77, kill)
        self.assertEqual(setup.child(code, a.root, self.tmp / "two").returncode, 0)
        a = Archive.open(a.root)
        self.opened.append(a)
        self.assertEqual(files(a), good, "both are back, and nothing is left lying about")

    def test_goes_on_where_it_stopped(self):
        job = jobs.Job()
        step = job.step
        job.step = lambda more=1: (step(more), job.done >= 20 and job.stop())
        job.run(copies.check, self.a, by="Ruth")
        self.assertEqual(job.state, "stopped")
        bad = [s for s, in self.a.db.execute("SELECT sha FROM items ORDER BY sha")]
        for sha in (bad[3], bad[50]):  # one before the place where it stopped, one after
            self.flip(sha)
        state = self.a.cache / "health-full.json"
        state.write_text(json.dumps({"after": bad[20], "began": time.time(), "missing": [], "damaged": [{"sha": bad[3], "name": "x", "path": "x"}, {"sha": bad[5], "name": "y", "path": "y"}], "viewing_missing": 0}), "utf-8")
        self.a.rebuild()  # the index is made again in between: its own numbers are different now
        r = copies.check(None, self.a, by="Ruth")
        self.assertEqual(({d["sha"] for d in r["damaged"]}, r["items"]), ({bad[3], bad[50]}, 61), "found before the stop, found after it, and not the one that is good again")

    def flip(self, sha, a=None):
        """One bit of an original changes; its size and time stay the same, so only reading it shows that."""
        path = (a or self.a).original(sha)
        before, data = path.stat(), bytearray(path.read_bytes())
        data[len(data) // 2] ^= 1
        path.write_bytes(data)
        os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))

    def test_known_damage_is_never_forgotten(self):
        a, sha = self.a, self.sha["Christmas 1987/xmas_1.jpg"]
        copies.copy_to(None, a, self.tmp / "good", by="Ruth", name="Good")
        self.flip(sha)
        here = lambda: next(c for c in copies.register(a) if c["here"])["health"]["ok"]  # noqa: E731
        self.assertFalse(copies.check(None, a, by="Ruth")["ok"])
        self.assertFalse(copies.check(None, a, by="Ruth", full=False)["ok"], "a quick check doesn't hide what the full one found")
        self.assertFalse(here())
        made = copies.copy_to(None, a, self.tmp / "bad", by="Ruth", name="Made from the damaged one")
        self.assertEqual(([d["sha"] for d in made["damaged"]], made["problems"]), ([sha], []), "a damaged original isn't passed on, and it is said")
        b = Archive.open(self.tmp / "bad")
        self.assertEqual([m["sha"] for m in copies.check(None, b, by="Ruth", full=False)["missing"]], [sha])
        b.close()
        r = copies.repair(None, a, self.tmp / "bad", by="Ruth")
        self.assertEqual((r["repaired"], len(r["still"]), r["ok"], here()), (0, 1, False, False))
        r = copies.repair(None, a, self.tmp / "good", by="Ruth")
        self.assertEqual((r["repaired"], r["still"], r["ok"], here()), (1, [], True, True))
        self.assertTrue(copies.check(None, a, by="Ruth", full=False)["ok"])
        self.assertTrue(copies.check(None, a, by="Ruth")["ok"])


class Merging(setup.Family):
    def two(self):
        a = self.a
        self.people = self.tree()
        copies.copy_to(None, a, self.tmp / "two", by="Ruth", name="Omar's drive")
        b = Archive.open(self.tmp / "two")
        self.opened.append(b)
        return a, b

    def apart(self, a, b):
        """Two people work on two drives for a while."""
        xmas = [self.sha[f"Christmas 1987/xmas_{i}.jpg"] for i in range(1, 5)]
        jobs.Job().run(importer.add_folder, b, setup.SAMPLES / "later", by="Omar", then=())
        one = importer.add_file(a, setup.SAMPLES / "later" / "2021-05-10 visit.jpg", by="Ruth")   # the same photo on both
        importer.add_file(a, setup.SAMPLES / "odd" / "not a photo.jpg", by="Ruth")                # only here
        a.say(xmas[0], "date", "1987-12-25", by="Ruth")
        b.say(xmas[0], "date", "1986-12-25", by="Omar")                                            # they disagree
        a.say(xmas[1], "title", "Balloons", by="Ruth")
        b.say(xmas[1], "title", "Balloons", by="Omar")                                             # they agree
        a.say(xmas[2], "person", key=f"{self.people['Ida Vale']}/in", by="Ruth")
        bulk.apply(b, xmas, {"kind": "event", "key": b.new("event", "Christmas 1987", by="Omar")}, by="Omar")
        enhance.make(b, xmas[3], ["fade"], by="Omar")
        return xmas, one

    def test_both_ways(self):
        a, b = self.two()
        xmas, one = self.apart(a, b)
        b.close()
        look = merge.look(a, self.tmp / "two")
        self.assertEqual((look["same_family"], look["only_here"], look["only_there"], look["name"]), (True, 1, 3, "Omar's drive"))
        r = merge.two_way(None, a, self.tmp / "two", by="Ruth")
        self.assertEqual((r["items_here"], r["items_there"], r["settle"], r["problems"]), (3, 1, 1, []))
        b = Archive.open(self.tmp / "two")
        self.opened.append(b)
        same_answers(self, a, b)
        for x in (a, b):
            self.assertTrue(copies.check(None, x, by="Ruth")["ok"])
            date = x.answer(xmas[0], "date")
            self.assertEqual((date["status"], {c["value"] for c in date["choices"]}), ("to be settled", {"1987-12-25", "1986-12-25"}))
            self.assertEqual(x.answer(xmas[1], "title")["status"], "confirmed")
            self.assertEqual(search.find(x, {"words": "christmas", "people": [self.people["Ida Vale"]]})["total"], 1)
            self.assertEqual(len(enhance.of(x, xmas[3])), 1)
            self.assertTrue(x.original(one).exists() and x.viewing(one).exists())
        b.settle(xmas[0], "date", "1987-12-25", by="Omar")
        b.close()
        r = merge.two_way(None, a, self.tmp / "two", by="Ruth")
        self.assertEqual((r["items_here"], r["items_there"], r["settle"]), (0, 0, 0))
        self.assertEqual(a.answer(xmas[0], "date")["status"], "confirmed")

    def test_a_damaged_original_on_the_other_side(self):
        a, b = self.two()
        self.apart(a, b)
        gone = next(s for s, in b.db.execute("SELECT sha FROM items WHERE folder LIKE 'later%' AND type='photo'") if not a.item(s))
        Health.flip(self, gone, b)
        b.close()
        r = merge.two_way(None, a, self.tmp / "two", by="Ruth")
        self.assertEqual([p["sha"] for p in r["problems"]], [gone])
        self.assertIsNone(a.original(gone))
        self.assertIsNotNone(a.item(gone), "what is known about it is there all the same")
        self.assertEqual([m["sha"] for m in copies.check(None, a, by="Ruth", full=False)["missing"]], [gone])

    def test_unplugged_while_merging(self):
        a, b = self.two()
        self.apart(a, b)
        a.close()
        b.close()
        for kill in ("copy-block:1", "copy:2", "copy:5", "take-facts:1", "write:2", "facts:1"):
            done = setup.child(MERGE, a.root, b.root, kill_at=kill)
            self.assertIn(done.returncode, (0, 77), (kill, done.stderr))
            if kill in ("copy-block:1", "copy:2"):
                self.assertEqual(done.returncode, 77)
            for root in (a.root, b.root):  # after every cut both drives open, and hold every file they know of
                x = Archive.open(root)
                self.assertEqual([s for s, in x.db.execute("SELECT sha FROM items").fetchall() if not x.original(s)], [])
                x.close()
        done = setup.child(MERGE, a.root, b.root)
        self.assertEqual(done.returncode, 0, done.stderr)
        a, b = Archive.open(a.root), Archive.open(b.root)
        self.opened += [a, b]
        same_answers(self, a, b)
        self.assertEqual(a.db.execute("SELECT count(*) FROM items").fetchone()[0], 61 + 4 + 1, "the photo that both added counts once")

    def test_a_copy_made_by_hand_is_merged_too(self):
        """Copied with File Explorer, both used: the second gets its own ID, and nothing is lost."""
        a = self.a
        s, t = self.sha["Camera/DSC_0104.jpg"], self.sha["Camera/DSC_0105.jpg"]
        a.close()
        shutil.copytree(a.root, self.tmp / "hand")
        a, b = Archive.open(a.root), Archive.open(self.tmp / "hand")
        self.opened += [a, b]
        self.assertNotEqual(a.copy, b.copy)
        a.say(s, "title", "Here", by="Ruth")
        b.say(t, "title", "There", by="Ruth")
        # the worst case: both wrote in the same file, as if the ID had not been noticed
        for x, sha in ((a, s), (b, t)):
            x.close()
            safe.append(facts.files(x.path)[0], [facts.line({"id": f"clash{sha[:4]}", "n": 900000, "about": sha, "kind": "note", "value": "both wrote", "by": "Ruth"})])
        a = Archive.open(a.root)
        self.opened.append(a)
        merge.two_way(None, a, b.root, by="Ruth")
        b = Archive.open(b.root)
        self.opened.append(b)
        same_answers(self, a, b)
        self.assertEqual((a.item(s)["title"], a.item(t)["title"]), ("Here", "There"))
        self.assertEqual({a.answer(x, "note")["value"] for x in (s, t)}, {"both wrote"})

    def test_wrong_folders(self):
        self.assertRaises(CoreError, merge.look, self.a, self.tmp)
        self.assertRaises(CoreError, merge.look, self.a, self.a.root)
        other = self.archive("strangers")
        setup.item(other)
        other.close()
        self.assertFalse(merge.look(self.a, self.tmp / "strangers")["same_family"], "it warns before mixing two families")


if __name__ == "__main__":
    unittest.main()
