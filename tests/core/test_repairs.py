"""Every fault that the trial apps found in the core, so that none of them comes back. What was wrong stands in docs/CORE-CHANGES.md."""
import base64
import io
import json
import secrets
import shutil
import sqlite3
import subprocess
import time
import unittest
from unittest import mock

import numpy as np
from PIL import Image

import setup
from kinfolio.core import Archive, CoreError, addons, bulk, copies, edtf, facts, faces, family, gedcom, groups, ids, importer, index, jobs, merge, outside, paths, places, safe, scenes, search, video, welcome

LAKE = "1978-07 Summer at the lake"


class Reasons(setup.Case):
    def test_a_reason_never_has_a_path(self):
        for problem in (OSError(2, "No such file", r"C:\Users\somebody\Pictures\a b.jpg"), ValueError(r"cannot read 'C:\Users\somebody\a b.jpg'"), ValueError(r"\\?\C:\Users\somebody\a.jpg: broken"),
                        ValueError("cannot read C:/Users/somebody/a.jpg"), ValueError(r"\\box\somebody\photos\a.jpg: broken"), ValueError("//box/somebody/a.jpg broken"), ValueError(r"part 1 of D:\x (somebody)\a.jpg failed"),
                        ValueError(r'"\\box.lan\share$\somebody\a.jpg" is odd'), outside.ToolProblem(r"ffmpeg: E:\somebody\film.mov: Invalid data found")):
            said = safe.why(problem)
            self.assertNotIn("somebody", said)
            self.assertNotRegex(said, r"[A-Za-z]:[\\/]|\\\\")
            self.assertTrue(said)
        self.assertEqual(safe.why(OSError("image file is truncated (3 bytes not processed)")), "a part of the file is missing")
        self.assertEqual(safe.why(OSError("cannot identify image file 'x'")), "it is not a picture, whatever its name says, or it is damaged")
        self.assertEqual(safe.why(ValueError("Nothing odd at all")), "Nothing odd at all")

    def test_no_fact_holds_a_path_of_this_pc(self):
        a, folder = self.archive(), self.tmp / "somebody"
        folder.mkdir()
        Image.new("RGB", (400, 300), "red").save(folder / "cut.jpg")
        (folder / "cut.jpg").write_bytes((folder / "cut.jpg").read_bytes()[:900])
        for name in ("no.jpg", "no.heic", "no.mov", "no.pdf", "no.cr2"):
            (folder / name).write_bytes(b"this is something else")
        job = jobs.Job().run(importer.add_folder, a, folder, by="Ruth")
        self.assertEqual(job.state, "done", job.error)
        everything = b"".join(safe.read(p) for p in facts.files(a.path)).decode() + json.dumps(job.result["problems"]) + json.dumps(job.result["then"])
        self.assertNotIn(str(self.tmp).replace("\\", "\\\\"), everything)
        self.assertNotIn(self.tmp.as_posix(), everything)
        self.assertNotRegex(everything, r"[A-Za-z]:\\\\")


class TimeLeft(unittest.TestCase):
    def test_each_step_has_its_own_clock(self):
        job = jobs.Job()
        job.state, clock = "running", [100.0]
        with mock.patch.object(time, "monotonic", lambda: clock[0]):
            job.began = 100.0
            job.say("Copying", 0, 1000)
            clock[0] = 700.0
            job.step(1000)
            job.say("Comparing", 0, 100)
            self.assertIsNone(job.status()["seconds_left"], "nothing is known yet about a step that just began")
            clock[0] = 710.0
            job.step(10)
            self.assertEqual(job.status()["seconds_left"], 90, "ten in ten seconds; not what ten minutes of copying would say")
            job.say("Checking every original", 900, 1000)       # goes on where it was stopped
            clock[0] = 720.0
            job.step(20)
            self.assertEqual((job.status()["seconds_left"], job.status()["seconds"]), (40, 620.0))


class Folders(setup.Case):
    def test_another_kinfolio_is_not_a_folder_of_photos(self):
        a, other = self.archive(), self.tmp / "stick" / "KinFolio"
        safe.write(other / "archive" / "archive.json", "{}")
        (other / "archive" / "facts").mkdir()
        safe.write(other / "archive" / "originals" / "1978" / "a.txt", "theirs")
        safe.write(self.tmp / "stick" / "b.txt", "mine")
        for folder in (other, other / "archive", other / "archive" / "originals" / "1978"):
            job = jobs.Job().run(importer.add_folder, a, folder, by="Ruth")
            self.assertEqual(job.state, "failed")
            self.assertRegex(job.error, "Merge, on the page Drives")
        safe.write(other / "more photos" / "c.txt", "beside the archive, so not in it")
        self.assertEqual(importer.add_folder(jobs.quiet(), a, other / "more photos", by="Ruth", then=())["added"], 1)
        report = importer.add_folder(jobs.quiet(), a, self.tmp / "stick", by="Ruth", then=())
        self.assertEqual((report["added"], report["left"]), (1, 1))
        self.assertIn("Merge", report["problems"][0]["why"])

    def test_a_whole_drive_has_a_name(self):
        from pathlib import Path
        self.assertEqual([importer.name_of(Path(p)) for p in ("E:\\", "E:\\DCIM", "\\\\box\\photos\\", "\\\\box\\photos\\1978")], ["Drive E", "DCIM", "photos", "1978"])
        a = self.archive()
        (self.tmp / "in" / "DCIM").mkdir(parents=True)
        for name in ("top.txt", "DCIM/inside.txt"):
            (self.tmp / "in" / name).write_text(name)
        with mock.patch.object(importer, "name_of", lambda folder: "Drive E"):
            importer.add_folder(jobs.quiet(), a, self.tmp / "in", by="Ruth", then=())
        self.assertEqual({n: f for n, f in a.db.execute("SELECT name, folder FROM items")}, {"top.txt": "Drive E", "inside.txt": "Drive E/DCIM"})


class Films(setup.Case):
    def test_a_frame_is_the_picture_of_its_second(self):
        """A face is cut out of the film later, at the second that was noted with it."""
        for film in sorted(setup.SAMPLES.rglob("*.mp4")):
            seen = list(video.frames(film, every=2.0, longest=320))
            self.assertGreater(len(seen), 1)
            for at, shown in seen:
                there = np.asarray(Image.open(io.BytesIO(video.poster(film, at))).convert("RGB").resize(shown.shape[1::-1]), dtype=float)
                self.assertLess(np.abs(there - shown).mean(), 6, f"{film.name} at {at}")

    def test_a_film_that_gets_lighter(self):
        film = self.tmp / "lighter.mp4"
        for i in range(8):
            Image.new("L", (160, 120), 20 + i * 30).save(self.tmp / f"{i}.png")
        subprocess.run([str(paths.ffmpeg()), "-v", "error", "-framerate", "1", "-i", str(self.tmp / "%d.png"), "-r", "10", "-pix_fmt", "yuv420p", str(film)], check=True)
        seen = [(at, int(np.asarray(picture, int).mean())) for at, picture in video.frames(film, 2)]
        self.assertEqual([round(at) for at, _ in seen], [0, 2, 4, 6])
        for at, light in seen:
            self.assertAlmostEqual(light, 20 + round(at) * 30, delta=8)


class ManyAtOnce(setup.Family):
    def total(self, **filters):
        return search.find(self.a, filters)["total"]

    def lake(self):
        return search.shas(self.a, {"folder": f"family/{LAKE}"})

    def test_taking_away(self):
        """What only this person said goes without a question; somebody else's word is asked about first."""
        a, shas = self.a, search.shas(self.a, {"types": ["photo"]})[:4]
        ida = a.new("person", "Ida Vale", by="Ruth")
        tag, off = {"kind": "person", "key": f"{ida}/in"}, {"kind": "person", "key": f"{ida}/in", "no": True}
        bulk.apply(a, shas, tag, by="Ruth")
        self.assertEqual(bulk.plan(a, shas, off, by="Ruth")["different"], [])
        done = bulk.apply(a, shas, off, by="Ruth")
        self.assertEqual((done["changed"], done["items"], self.total(people=[ida])), (4, 4, 0))
        self.assertEqual((bulk.apply(a, shas, tag, by="Ruth")["changed"], self.total(people=[ida])), (4, 4), "who took it off may put it back")
        self.assertEqual({d["by"] for d in bulk.plan(a, shas, off, by="Omar")["different"]}, {"Ruth"})
        self.assertEqual((bulk.apply(a, shas, off, by="Omar")["left"], self.total(people=[ida])), (4, 4))
        bulk.apply(a, shas, off, by="Omar", different="replace")
        self.assertEqual(self.total(people=[ida]), 0)

    def test_somebody_who_is_there_by_a_face(self):
        a, ida = self.a, self.tree()["Ida Vale"]
        group = faces.groups(a)[0]
        faces.name(a, group, ida, by="Ruth")
        seen, sha = self.total(people=[ida]), group[0]["sha"]
        off = {"kind": "person", "key": f"{ida}/in", "no": True}
        self.assertTrue(bulk.plan(a, [sha], off, by="Omar")["different"])
        self.assertEqual(bulk.apply(a, [sha], off, by="Omar")["left"], 1)
        done = bulk.apply(a, [sha], off, by="Ruth")
        self.assertEqual((done["changed"], self.total(people=[ida])), (1, seen - 1))
        self.assertNotEqual(a.answer(sha, "who", group[0]["face"])["value"], ida, "nor may anything be learned from that face")
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual((self.total(people=[ida]), a.answer(sha, "who", group[0]["face"])["value"]), (seen, ida))
        bulk.redo(a, done["batch"], by="Ruth")
        faces.name(a, group[:1], ida, by="Ruth")
        self.assertEqual(self.total(people=[ida]), seen, "naming the face again says that she is in it after all")

    def test_dates(self):
        a, shas = self.a, self.lake()[:3]
        a.say(shas[0], "date", "1950~", by="Ruth")
        change = {"kind": "date", "value": "1978-22"}
        self.assertEqual([d["value"] for d in bulk.plan(a, shas, change, by="Ruth")["different"]], ["1950~"])
        bulk.apply(a, shas, change, by="Ruth", different="replace")
        self.assertEqual({a.answer(s, "date")["value"] for s in shas}, {"1978-22"})
        while bulk.apply(a, shas, {"kind": "date", "no": True}, by="Ruth")["changed"]:      # also the guesses that come up after it
            pass
        self.assertEqual({a.answer(s, "date")["status"] for s in shas}, {"no"})
        done = bulk.apply(a, shas, {"kind": "date", "value": "1987"}, by="Omar")
        self.assertEqual((done["changed"], done["left"]), (3, 0), "a no to 1978 says nothing against 1987")
        bulk.undo(a, done["batch"], by="Omar")
        self.assertEqual(len(bulk.plan(a, shas, change, by="Omar")["different"]), 3, "Ruth said that it is not 1978")
        clock = next(s for s, in a.db.execute("SELECT sha FROM items WHERE date_status='stated'"))
        self.assertEqual(len(bulk.plan(a, [clock], change, by="Ruth")["different"]), 1, "the camera's clock is an answer")

    def test_one_step_and_its_numbers(self):
        a, lake, event = self.a, self.lake(), ids.new("event")
        done = bulk.apply(a, lake[:4], [{"kind": "event", "key": event}, {"kind": "title", "value": "At the lake"}], by="Ruth", label="The lake", made=[{"about": event, "kind": k, "value": v} for k, v in (("name", "The lake"), ("is", "event"))])
        self.assertEqual((done["items"], self.total(events=[event])), (4, 4))
        self.assertGreater(done["changed"], 4)
        self.assertEqual({n: bulk.recent(a, 1)[0][n] for n in ("label", "items", "undone")}, {"label": "The lake", "items": 4, "undone": False})
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual(search.entities(a, "event"), [], "the new event goes with the undo")

    def test_twins_are_counted_once(self):
        a, sha = self.a, self.lake()[0]
        one, two = (a.new("person", n, by="Ruth") for n in ("Kit Marsh", "Kit Marsch"))
        for who in (one, two):
            a.say(sha, "person", key=f"{who}/in", by="Ruth")
        a.join(two, one, by="Ruth")
        plan = bulk.plan(a, [sha], {"kind": "person", "key": f"{one}/in", "no": True}, by="Ruth")
        self.assertEqual(plan["different"], [])
        bulk.apply(a, [sha], {"kind": "person", "key": f"{one}/in", "no": True}, by="Ruth")
        self.assertEqual(self.total(people=[one]), 0)

    def test_confirm_can_settle(self):
        a, sha = self.a, self.lake()[0]
        a.say(sha, "title", "One", by="Ruth")
        a.say(sha, "title", "Two", by="Omar")
        bulk.confirm(a, [{"about": sha, "kind": "title", "key": "", "value": "One", "replace": True}], by="Leo")
        self.assertEqual((a.answer(sha, "title")["status"], a.answer(sha, "title")["value"]), ("confirmed", "One"))


class Faces(setup.Family):
    def of(self, known, vector):
        offers, blob = [], base64.b64decode(faces.pack(vector))
        faces._compare(jobs.quiet(), {p: [base64.b64decode(faces.pack(v)) for v in those] for p, those in known.items()}, [["a" * 64, "f-x", blob, None, None, None, None, None]], {p: (0, 99999999) for p in known}, offers, [])
        return [(o["value"], o["sure"]) for o in offers]

    def test_one_named_face_never_says_probably(self):
        rng = np.random.default_rng(1)
        one = lambda: (v := rng.normal(size=128).astype("float32")) / np.linalg.norm(v)  # noqa: E731
        elena, jonas = one(), one()
        like = lambda who, much: (v := who * much + one() * (1 - much ** 2) ** .5) / np.linalg.norm(v)  # noqa: E731  another picture of the same person
        several = [like(elena, .8) for _ in range(5)]
        self.assertEqual(self.of({"p-elena": [elena]}, elena), [("p-elena", .8)], "one named face may be a mistake")
        self.assertEqual(self.of({"p-elena": [elena, elena]}, elena), [("p-elena", .8)], "a picture and its copy say the same thing twice")
        self.assertEqual(self.of({"p-elena": [elena, jonas]}, elena), [("p-elena", .8)], "the two don't agree")
        self.assertGreater(self.of({"p-elena": [elena, several[0]]}, elena)[0][1], .9, "two different ones agree")
        self.assertEqual(self.of({"p-elena": [*several, jonas]}, jonas), [("p-elena", .8)], "one odd face among many doesn't spread")
        self.assertGreater(self.of({"p-elena": [*several, jonas]}, elena)[0][1], .9)

    def test_one_wrong_name_and_its_undo(self):
        """Over the whole sample family: whoever is named wrongly once is not "probably" anywhere, and after Undo nothing of it is left."""
        a, people = self.a, self.tree()
        group = faces.groups(a)[0]
        done = faces.name(a, group[:1], people["Omar Reed"] if "Omar Reed" in people else people["Ida Vale"], by="Ruth")
        faces.suggest(a)
        self.assertLessEqual(faces.guesses(a, group[1:])[0]["sure"], .8, "nor on the page where faces get their names")
        guesses = lambda status: a.db.execute("SELECT count(*) FROM faces WHERE status=?", (status,)).fetchone()[0]  # noqa: E731
        self.assertEqual(guesses("probably"), 0)
        self.assertGreater(guesses("suggested"), 0, "they are asked about")
        bulk.undo(a, done["batch"], by="Ruth")
        faces.suggest(a)
        self.assertEqual((guesses("suggested"), guesses("confirmed")), (0, 0))

    def test_many_chosen_items(self):
        class Nobody:
            name = "faces/nobody"
            find = staticmethod(lambda rgb: [])
        self.assertEqual(faces.search(None, self.a, [secrets.token_hex(32) for _ in range(40_000)], model=Nobody)["items"], 0)

    def test_not_faces(self):
        a, those = self.a, faces.groups(self.a)[0][:3]
        done = faces.not_faces(a, those, by="Ruth")
        self.assertFalse({f["face"] for f in those} & {f for f, in a.db.execute("SELECT face FROM faces")})
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertTrue({f["face"] for f in those} <= {f for f, in a.db.execute("SELECT face FROM faces")})


class Finding(setup.Family):
    def test_a_year_is_a_word_too(self):
        found = lambda words: {i["name"] for i in search.find(self.a, {"words": words})["items"]}  # noqa: E731
        self.assertIn("DSC_0108.jpg", found("2006"), "its date, as its name doesn't hold the year")
        self.assertNotIn("slide 01.jpg", found("1961"), "the 1960s would bring half the album")

    def test_the_order_within_a_date(self):
        a = self.a
        lake = [i["name"] for i in search.find(a, {"folder": f"family/{LAKE}"})["items"]]
        self.assertEqual(lake, sorted(lake), "as in the folder")
        self.assertLess(index.in_folder("A", "scan 2.jpg"), index.in_folder("A", "scan 10.jpg"))
        every = search.shas(a)
        self.assertEqual([i["sha"] for start in range(0, len(every), 7) for i in search.find(a, limit=7, offset=start)["items"]], every, "a page shows what comes after the page before")
        self.assertEqual([i["sha"] for i in search.find(a, {"dated": True}, sort="newest", limit=100)["items"]], search.shas(a, {"dated": True})[::-1])
        last = search.find(a, limit=1, offset=len(every) - 1)["items"]
        self.assertEqual([i["sha"] for i in last], every[-1:], "the last one can be asked for at once")

    def test_names_while_typing(self):
        a = self.a
        self.tree()
        self.assertEqual(search.entity_count(a, "person", "marsh"), len(search.entities(a, "person", "marsh")))
        first = search.entities(a, "person", "mar", best=True)[0]["name"]
        self.assertTrue(first.startswith("Mar"), first)
        one = search.entities(a, "person", "Ida Vale")[0]
        self.assertEqual(search.entity(a, one["id"])["name"], "Ida Vale")
        self.assertIsNone(search.entity(a, "p-aaaaaaaaaaaaaaaa"))

    def test_the_review_page(self):
        a, ida = self.a, self.tree()["Ida Vale"]
        faces.name(a, faces.groups(a)[0][:1], ida, by="Ruth")
        faces.suggest(a)
        total = search.review_total(a, kind="who", value=ida)
        self.assertEqual(total, len(search.review(a, kind="who", value=ida, limit=500)))
        self.assertGreater(total, 0)
        self.assertLessEqual(search.review_total(a, kind="who", value=ida, sure=.7), total)
        self.assertTrue(all(r["sure"] >= .7 for r in search.review(a, kind="who", sure=.7)))
        self.assertLessEqual(len(search.review_first(a, "date", 2)), search.review_total(a, kind="date"))
        shas = search.shas(a, {"types": ["photo"]})[:3]
        a.suggest_many([{"about": s, "kind": "person", "key": f"{ida}/in", "sure": .6} for s in shas], tool="test/x 1")
        self.assertEqual((len(search.review(a, kind="person", value=ida)), len(search.review(a, kind="person", value=f"{ida}/wrote"))), (3, 0))

    def test_offered_groups_hold_what_they_counted(self):
        a = self.a
        for g in groups.offers(a, limit=200):
            self.assertEqual(len(groups.items(a, g["key"])), g["count"], g["key"])
        spot = next(g for g in groups.offers(a, ("place",)))
        those = groups.items(a, spot["key"])
        lake = a.new("place", "Lake", by="Ruth")
        a.say(those[0], "place", key=lake, by="Ruth")
        self.assertNotIn(those[0], groups.items(a, spot["key"]), "it has a place now")


class Scenes(setup.Case):
    def test_scenes_are_compared_once(self):
        """The same groups, whether the photos came at once or in two parts, and without comparing again."""
        a = self.archive("scenes")
        shas = [setup.item(a, secrets.token_hex(32), name=f"{i}.jpg") for i in range(60)]
        base = np.random.default_rng(3).normal(size=(3, 240))
        item = dict(a.db.execute("SELECT sha, item FROM items"))

        def measured(part):
            with a.index.write() as db:
                for i in part:
                    v = (base[i % 3] + np.random.default_rng(i).normal(size=240) * .1).astype(np.float32)
                    db.execute("INSERT INTO scenes VALUES(?,?)", (item[shas[i]], (v / np.linalg.norm(v)).tobytes()))
        wanted = lambda n: sorted(sorted(shas[i] for i in range(k, n, 3)) for k in range(3))  # noqa: E731
        measured(range(15))
        self.assertEqual(sorted(scenes.groups(a)), wanted(15), "with a few photos, those that are nearly the same")
        measured(range(15, 50))
        self.assertEqual(sorted(scenes.groups(a)), wanted(50))
        common = scenes._held(a)["common"]
        measured(range(50, 60))
        self.assertEqual(sorted(scenes.groups(a)), wanted(60))
        self.assertTrue((scenes._held(a)["common"] == common).all(), "ten more don't make it start again")
        self.assertIs(scenes.groups(a), scenes.groups(a))
        self.assertEqual({s for s, _ in scenes.near(a, shas[:2])}, set(shas) - set(wanted(60)[2] if shas[2] in wanted(60)[2] else next(g for g in wanted(60) if shas[2] in g)) - set(shas[:2]))
        safe.write(a.cache / "scenes.npz", b"damaged")
        self.assertEqual(scenes.waiting(a), 60)

        class Stopped(jobs.Job):
            def stopped(self):
                return self.done >= 14
        with mock.patch.object(scenes, "BLOCK", 7):
            self.assertRaises(InterruptedError, scenes.prepare, Stopped(), a)
            self.assertEqual(scenes.waiting(a), 46, "a stop keeps what was compared")
            scenes.prepare(None, a)
        self.assertEqual((scenes.waiting(a), sorted(scenes.groups(a))), (0, wanted(60)))


class Tables(setup.Case):
    def change(self, a, *statements):
        path = a.index.path
        a.close()
        self.opened.remove(a)
        db = sqlite3.connect(path)
        for s in statements:
            db.execute(s)
        db.commit()
        db.close()

    def test_an_index_of_another_shape_is_made_again(self):
        """Two trial apps both had a version 3, with different columns. Neither is ever read as if it were ours, also not in a merge."""
        for name, version in (("one", "3"), ("two", index.VERSION), ("three", "99")):
            a = self.archive(name)
            sha = setup.item(a)
            a.say(sha, "title", "Kept", by="Ruth")
            path = a.index.path
            self.change(a, "DROP INDEX items_sort", "DROP INDEX items_type", "ALTER TABLE items DROP COLUMN nth", f"UPDATE meta SET value='{version}' WHERE key='version'")
            a = self.archive(name)
            self.assertNotEqual(a.index.path, path)
            self.assertEqual([i["title"] for i in search.find(a)["items"]], ["Kept"])
            self.change(a, "DROP INDEX items_sort", "DROP INDEX items_type", "ALTER TABLE items DROP COLUMN nth", f"UPDATE meta SET value='{version}' WHERE key='version'")
        mine = self.archive("mine")
        for name in ("one", "two", "three"):
            merge.two_way(None, mine, self.tmp / name, by="Ruth")
        self.assertEqual({i["title"] for i in search.find(mine)["items"]}, {"Kept"})
        self.assertEqual(search.find(mine)["total"], 3)


class Merging(setup.Family):
    def two(self):
        copies.copy_to(None, self.a, self.tmp / "b", by="Ruth", name="B", program=False)
        return self.tmp / "b"

    @staticmethod
    def spoil(path):
        good = path.read_bytes()
        path.write_bytes(good[:700] + bytes([good[700] ^ 1]) + good[701:])

    def test_damage_is_told_on_either_side(self):
        a, other = self.a, self.two()
        ours, theirs = self.sha["Christmas 1987/xmas_1.jpg"], self.sha["Christmas 1987/xmas_3.jpg"]
        self.spoil(a.original(ours))
        with Archive.open(other) as b:
            self.spoil(b.original(theirs))
        quick = merge.two_way(None, a, other, by="Ruth", full=False)
        self.assertEqual((quick["health"]["here"]["ok"], quick["health"]["there"]["ok"], quick["health"]["here"]["checked"]), (None, None, None), "nobody looked: that isn't well")
        done = merge.two_way(None, a, other, by="Ruth")
        self.assertEqual([[d["sha"] for d in done["health"][w]["damaged"]] for w in ("here", "there")], [[ours], [theirs]])
        self.assertEqual((done["health"]["here"]["ok"], done["health"]["there"]["ok"]), (False, False))
        self.assertEqual({(p["sha"], "the other drive" in p["why"]) for p in done["problems"]}, {(ours, False), (theirs, True)})
        self.assertEqual({p["sha"] for p in merge.two_way(None, a, other, by="Ruth", full=False)["problems"]}, {ours, theirs}, "it is never forgotten")
        self.assertEqual({c["health"]["ok"] for c in copies.register(a)}, {False}, "both drives know it of both")
        self.assertEqual(copies.repair(None, a, other, by="Ruth")["repaired"], 1)
        with Archive.open(other) as b:
            self.assertEqual(copies.repair(None, b, a.root, by="Ruth")["repaired"], 1)
        done = merge.two_way(None, a, other, by="Ruth")
        self.assertEqual((done["problems"], done["health"]["here"]["ok"], done["health"]["there"]["ok"]), ([], True, True))

    def test_stop_while_reading_is_still_a_merge(self):
        a, other = self.a, self.two()
        job = jobs.Job()
        with mock.patch.object(copies, "check", side_effect=InterruptedError):
            done = merge.two_way(job, a, other, by="Ruth")
        self.assertEqual((done["problems"], done["health"]["here"]["ok"]), ([], None))

    def test_places_are_the_same_on_both(self):
        """One side has a place, the other brings photos taken there: right after the merge both have the very same notes."""
        a, other = self.a, self.two()
        spot = max(places.unnamed(a), key=lambda s: s["count"])
        with Archive.open(other) as b:
            places.create(b, "There", by="Omar", lat=spot["lat"], lon=spot["lon"], radius=400)
            places.suggest(b)
        near = places.create(a, "Here", by="Ruth", lat=spot["lat"], lon=spot["lon"], radius=300)
        places.suggest(a)
        merge.two_way(None, a, other, by="Ruth")
        all_ = lambda x: {f["id"] for p in facts.files(x.path) for f, _ in facts.read_file(p)}  # noqa: E731
        with Archive.open(other) as b:
            self.assertEqual(all_(a), all_(b))
            self.assertEqual((places.suggest(a), places.suggest(b)), (0, 0), "nothing is left to work out")
            self.assertEqual({search.find(x, {"places": [near]})["total"] for x in (a, b)}, {spot["count"]})

    def test_new_ones_are_counted_apart(self):
        a = self.archive("one")
        folder = self.tmp / "in"
        folder.mkdir()
        (folder / "one.txt").write_text("The first letter", "utf-8")
        jobs.Job().run(importer.add_folder, a, folder, by="Ruth", then=())
        copies.copy_to(None, a, self.tmp / "two", by="Ruth", name="B", program=False)
        with Archive.open(self.tmp / "two") as b:
            (folder / "two.txt").write_text("The second letter", "utf-8")
            jobs.Job().run(importer.add_folder, b, folder, by="Omar", then=())
        a.original(a.db.execute("SELECT sha FROM items").fetchone()[0]).write_bytes(b"The first lettex")
        copies.check(None, a, by="Ruth")
        done = copies.repair(None, a, self.tmp / "two", by="Ruth")
        self.assertEqual((done["repaired"], done["new"], done["still"], done["ok"]), (1, 1, [], True))


class Copying(setup.Family):
    def test_a_stopped_copy_never_names_the_wrong_drive(self):
        a, goal = self.a, self.tmp / "b"
        safe.write(a.root / "START HERE.html", "the page")
        for name in ("viewer.js", "data/about.js", "data/items-0000.js", "small/aa/x.jpg"):
            safe.write(a.root / "viewer" / name, "Ruth's drive")
        real, those = safe.copy, []

        def some(source, target, *more, **named):
            if "about.js" in str(source):
                raise InterruptedError
            those.append(source)
            return real(source, target, *more, **named)
        with mock.patch.object(safe, "copy", some):
            self.assertRaises(InterruptedError, copies.copy_to, jobs.quiet(), a, goal, by="Ruth", name="Omar's drive")
        self.assertGreater(len(those), 61)
        self.assertFalse(safe.exists(goal / "viewer" / "data" / "about.js"), "it says whose drive it is, so it goes last")
        self.assertTrue(copies.copy_to(None, a, goal, by="Ruth", name="Omar's drive")["finished"])


class PlacesAndNames(setup.Family):
    def test_a_place_that_goes_and_comes_back(self):
        a = self.a
        spot = max(places.unnamed(a), key=lambda s: s["count"])
        here = places.create(a, "Here", by="Ruth", lat=spot["lat"], lon=spot["lon"], radius=300)
        count = lambda: search.find(a, {"places": [here]})["total"]  # noqa: E731
        self.assertEqual(count(), spot["count"])
        a.remove(here, by="Ruth")
        places.suggest(a)
        a.bring_back(here, by="Ruth")
        places.suggest(a)
        self.assertEqual(count(), spot["count"])
        away = a.new("place", "Away", by="Ruth")
        a.join(here, away, by="Ruth")
        places.suggest(a)
        self.assertEqual(search.find(a, {"places": [away]})["total"], spot["count"], "a joined place keeps its positions")
        self.assertEqual([p["id"] for p in places.near(a, spot["lat"], spot["lon"])], [away], "named once")

    def test_which_file_a_tree_came_from(self):
        a, tree = self.a, self.report["trees"][0]
        done = gedcom.bring_in(a, tree, by="Ruth")
        noted = lambda: a.db.execute("SELECT 1 FROM facts WHERE about=? AND kind='searched' AND key='gedcom'", (tree,)).fetchone()  # noqa: E731
        self.assertTrue(noted() and "gedcom" in a.about(tree).get("searched", {}))
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertNotIn("gedcom", a.about(tree).get("searched", {}), "undone with the tree")

    def test_every_title_is_found_until_it_is_settled(self):
        a, sha = self.a, self.sha["Christmas 1987/xmas_1.jpg"]
        a.say(sha, "title", "Quince", by="Ruth")
        a.say(sha, "title", "Medlar", by="Omar")
        self.assertEqual([search.shas(a, {"words": w}) for w in ("quince", "medlar")], [[sha], [sha]])
        self.assertEqual(edtf.words("2005-08-02/2005-08-04"), "2 to 4 August 2005")


class ByHand(setup.Family):
    def test_everybody_has_a_place_in_the_family(self):
        a = self.a
        first = family.add_person(a, "Elena Marsh", by="Ruth")["person"]
        self.assertRaisesRegex(CoreError, "whose child", family.add_person, a, "Somebody", by="Ruth")
        self.assertRaisesRegex(CoreError, "Type a name", family.add_person, a, "  ", "child", first, by="Ruth")
        brother = family.add_person(a, "Otto Marsh", "sibling", first, by="Ruth", sex="M")
        niece = family.add_person(a, "Bea Marsh", "child", brother["person"], by="Ruth", sex="F", born="1999")["person"]
        partner = family.add_person(a, "Jo Reed", "partner", first, by="Ruth", kind="partners")["person"]
        child = family.add_person(a, "Kit Reed", "child", first, by="Ruth", other=partner)["person"]
        mother = family.add_person(a, "Ada Marsh", "parent", first, by="Ruth", sex="F")["person"]
        word = lambda x, y: family.relationship(a, x, y)["word"]  # noqa: E731
        self.assertEqual([word(first, x) for x in (brother["person"], niece, partner, child, mother)], ["brother", "niece", "partner", "child", "mother"])
        self.assertEqual((word(niece, child), word(child, niece)), ("first cousin", "first cousin"))
        self.assertEqual(family.add_person(a, "Lou Marsh", "sibling", first, by="Ruth")["batch"][:2], "b-")
        lou = search.entities(a, "person", "Lou")[0]["id"]
        self.assertEqual(set(family.Tree(a).parents[lou]), {mother}, "with a known parent, brothers and sisters share it")
        self.assertRaisesRegex(CoreError, "own ancestor", family.relate, a, first, "parent", mother, by="Ruth")
        bulk.undo(a, brother["batch"], by="Ruth")
        self.assertEqual((search.entity_count(a, "person", "Otto"), word(first, niece)), (0, None), "the person and the link go together")
        bulk.redo(a, brother["batch"], by="Ruth")
        family.unlink(a, first, brother["person"], by="Ruth")
        self.assertIsNone(word(first, brother["person"]))
        self.assertFalse(facts.fits(first, "sibling", first, "sibling"))

    def test_a_cut_off_line_leaves_nobody_loose(self):
        a = self.a
        first = family.add_person(a, "Elena Marsh", by="Ruth")["person"]
        family.add_person(a, "Otto Marsh", "sibling", first, by="Ruth")
        file = next(p for p in facts.files(a.path) if p.parent.name == a.copy)
        a.close()
        whole = file.read_bytes()
        file.write_bytes(whole[:whole.rindex(b"\n", 0, -1) + 20])       # unplugged before the closing line was written
        shutil.rmtree(a.cache)
        with Archive.open(a.root) as b:
            self.assertEqual([p["name"] for p in family.Tree(b).people.values()], ["Elena Marsh"])

    def test_a_later_family_tree(self):
        a, photo = self.a, self.sha["Christmas 1987/xmas_1.jpg"]
        me = family.add_person(a, "Elena Marsh", by="Elena", born="1962")["person"]
        kit = family.add_person(a, "Kit Marsh", "child", me, by="Elena")["person"]
        a.say(photo, "person", key=f"{me}/in", by="Elena")
        photos = lambda who: search.find(a, {"people": [who]})["total"]  # noqa: E731
        grown = gedcom.bring_in(a, self.report["trees"][0], by="Ruth")
        self.assertEqual((photos(me), family.relationship(a, me, kit)["word"]), (1, "child"), "the file takes nothing away")
        offer = next(d for d in grown["same_name"] if d["extra"] == me)
        self.assertEqual(family.doubles(a, me)[0]["keep"], offer["keep"])
        a.join(me, offer["keep"], by="Ruth")
        self.assertEqual((photos(offer["keep"]), family.relationship(a, offer["keep"], kit)["word"], family.doubles(a, me)), (1, "child", []))
        self.assertEqual(sum(p["name"] == "Elena Marsh" for p in family.Tree(a).people.values()), 1)
        newer = importer.add_file(a, next((setup.SAMPLES / "later").glob("*.ged")), by="Ruth")
        gedcom.bring_in(a, newer, by="Ruth")
        self.assertEqual((photos(offer["keep"]), family.relationship(a, offer["keep"], kit)["word"]), (1, "child"), "a newer file finds her again")
        bulk.undo(a, grown["batch"], by="Ruth")
        for b in [x["batch"] for x in bulk.recent(a) if x["label"].startswith("Family tree") and not x["undone"]]:
            bulk.undo(a, b, by="Ruth")
        self.assertEqual((photos(me), family.relationship(a, me, kit)["word"]), (1, "child"), "with the tree taken back she is there again, by hand")
        before = [tuple(r) for r in a.db.execute("SELECT * FROM entities ORDER BY id")]
        a.rebuild()
        self.assertEqual([tuple(r) for r in a.db.execute("SELECT * FROM entities ORDER BY id")], before)

    def test_who_is_twice(self):
        a = self.a
        hugo = family.add_person(a, "Hugo Vale", by="Ruth", born="1930", sex="M")["person"]
        son = family.add_person(a, "Hugo Vale", "child", hugo, by="Ruth", sex="M")["person"]
        self.assertEqual(family.doubles(a), [], "a father and a son with one name")
        other = family.add_person(a, "Hugo Vale", "child", son, by="Ruth", born="1990", sex="M")["person"]
        self.assertNotIn({hugo, other}, [{d["keep"], d["extra"]} for d in family.doubles(a)], "sixty years apart")
        ida = family.add_person(a, "Ida Marsh", "partner", hugo, by="Ruth", sex="F")["person"]
        again = family.add_person(a, "Ida Vale", "parent", son, by="Omar", sex="F")["person"]
        found = family.doubles(a, ida)
        self.assertEqual([{d["keep"], d["extra"]} for d in found], [{ida, again}], "her married name, and the same family")
        family.not_the_same(a, found[0]["extra"], found[0]["keep"], by="Ruth")
        self.assertEqual(family.doubles(a, ida), [])

    def test_the_same_person_on_two_drives(self):
        a = self.a
        first = family.add_person(a, "Ada Marsh", by="Ruth")["person"]
        copies.copy_to(None, a, self.tmp / "b", by="Ruth", name="B", program=False)
        one = family.add_person(a, "Kit Marsh", "child", first, by="Ruth")["person"]
        with Archive.open(self.tmp / "b") as b:
            two = family.add_person(b, "Kit Marsh", "child", first, by="Omar")["person"]
            welcome.write(b, "Omar's words.", by="Omar")
        welcome.write(a, "Ruth's words.", by="Ruth")
        merge.two_way(None, a, self.tmp / "b", by="Ruth")
        self.assertEqual([{d["keep"], d["extra"]} for d in family.doubles(a)], [{one, two}])
        self.assertEqual((welcome.words(a)["status"], {c["text"] for c in welcome.words(a)["choices"]}), ("to be settled", {"Omar's words.", "Ruth's words."}))
        self.assertIn(("a-archive", "words"), [(r["about"], r["kind"]) for r in search.review(a, "to be settled")])

    def test_the_authors_words(self):
        a = self.a
        now = welcome.words(a)
        self.assertEqual((now["starter"], now["text"], now["by"]), (True, welcome.STARTER, None))
        self.assertRaisesRegex(CoreError, "example words", welcome.write, a, welcome.STARTER, by="Ruth")
        now = welcome.write(a, " One.\r\n\r\nTwo. ", by="Ruth")
        self.assertEqual((now["starter"], now["text"], now["by"]), (False, "One.\n\nTwo.", "Ruth"))
        self.assertEqual(welcome.write(a, "Three.", by="Ruth")["status"], "confirmed", "your own text is replaced")
        self.assertEqual(welcome.write(a, "Four.", by="Omar", replace=True)["status"], "confirmed")
        self.assertEqual([f["value"] for f in a.history(ids.ARCHIVE)], ["One.\n\nTwo.", "Three.", "Four."])
        self.assertTrue(welcome.write(a, "", by="Omar")["starter"])
        a.rebuild()
        self.assertTrue(welcome.words(a)["starter"])


class Tools(setup.Family):
    def test_a_tool_that_goes_online_is_never_compared_by_itself(self):
        class Online:
            online, name = True, "Online reader"
        with mock.patch.object(addons, "pick", lambda *_: Online()):
            self.assertRaisesRegex(CoreError, "over the internet", addons.compare, None, self.a, "text", "x")


class WithoutParts(setup.Family):
    """lib/ and tools/ can be missing for a while: they are fetched, or renewed."""

    def test_everything_that_only_reads_works(self):
        gedcom.bring_in(self.a, self.report["trees"][0], by="Ruth")
        self.a.close()
        code = """
import importlib, pkgutil, sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if not any((Path(p) / x).exists() for x in ('PIL', 'numpy', 'cv2', 'pillow_heif'))]
import kinfolio.core as core
for m in pkgutil.iter_modules(core.__path__):
    importlib.import_module('kinfolio.core.' + m.name)
from kinfolio.core import Archive, CoreError, family, faces, groups, importer, jobs, places, search, welcome
a = Archive.open(sys.argv[1])
assert search.find(a, {'words': 'lake'})['total'] and search.facets(a)['total'] == 61 and search.review(a) and family.Tree(a).people and groups.offers(a, ('folder', 'day'))
sha = search.shas(a, {'types': ['photo']})[0]
assert a.viewing(sha) and a.about(sha) and welcome.words(a)['starter'] and places.unnamed(a)
a.say(sha, 'title', 'Said without lib', by='Ruth')
new = Path(sys.argv[2])
for work in ((importer.add_folder, a, new), ):
    job = jobs.Job().run(*work, by='Ruth')
    assert job.state == 'failed' and 'isn\\'t on this drive' in job.error and 'Pillow' in job.error, job.error
job = jobs.Job().run(faces.search, a)
assert job.state in ('failed', 'done'), job.error
did = importer.follow_up(jobs.quiet(), a, ('alike', 'places'))
assert search.find(a)['total'] == 61
print('good')
"""
        (self.tmp / "new").mkdir()
        Image.new("RGB", (50, 40)).save(self.tmp / "new" / "a.jpg")
        ran = setup.child(code, self.a.root, self.tmp / "new")
        self.assertEqual(ran.stdout.strip(), "good", ran.stderr)

    def test_nothing_is_added_without_the_tools(self):
        with mock.patch.object(paths, "exiftool", lambda: None):
            self.assertRaisesRegex(CoreError, "ExifTool", importer.add_folder, jobs.quiet(), self.a, setup.SAMPLES / "later", by="Ruth")
            self.assertRaisesRegex(CoreError, "ExifTool", importer.add_file, self.a, setup.SAMPLES / "truth.json", by="Ruth")
        self.assertEqual(paths.missing(), "")


if __name__ == "__main__":
    unittest.main()
