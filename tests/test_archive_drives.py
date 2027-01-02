"""START HERE.html's data, and copies: who has one, making, checking, repairing and merging them. All with made-up data, in this process."""
import json
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import unquote

import rig

from kinfolio import web
from kinfolio.core import Archive, CoreError, copies, facts, jobs, safe, search

if not web.CALLS:
    web.load()
from kinfolio.web import drives, viewer  # noqa: E402

PAGE = "<!doctype html><title>made up</title>"


def data(root: Path, name: str) -> list:
    """What a data file of the viewer gives to KF.<name>()."""
    text = (root / "viewer" / "data" / name).read_text("utf-8")
    assert "<" not in text and text.startswith("KF.") and text.endswith(");\n"), text[:80]
    return json.loads("[" + text[text.index("(") + 1:text.rindex(")")] + "]")


def whole(root: Path) -> dict:
    """The viewer as a browser would see it, with every address checked."""
    about = data(root, "about.js")[0]
    items = [i for c in range(about["chunks"]) for i in data(root, f"items-{c:04}.js")[1]]
    texts = {int(n): t for c in range(about["chunks"]) for n, t in data(root, f"text-{c:04}.js")[1].items()}
    persons, things = data(root, "people.js")[0], data(root, "things.js")[0]
    of = {p["id"]: data(root, f"of/{p['id']}.js") for p in [*persons, *(t for those in things.values() for t in those)]}
    assert all(id_ == said for id_, (said, _) in of.items())
    for address in [x for i in items for x in (i["file"], i["view"], i["small"], *i.get("views", ()))] + [p["face"] for p in persons]:
        assert address is None or (root / unquote(address)).is_file() and "%" not in unquote(address).replace("50%", ""), address
    return {"about": about, "items": items, "texts": texts, "people": persons, "things": things, "of": {i: v for i, (_, v) in of.items()}, "family": data(root, "family.js")[0]}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kf-test-"))
        self.addCleanup(shutil.rmtree, safe.long(self.tmp, always=True), ignore_errors=True)
        self.program = self.tmp / "program"         # START HERE.html itself isn't what is tested here
        (self.program / "app" / "viewer").mkdir(parents=True)
        (self.program / "app" / "viewer" / "start.html").write_text(PAGE, "utf-8")
        (self.program / "app" / "viewer" / "view.html").write_text(PAGE, "utf-8")
        (self.program / "app" / "viewer" / "viewer.js").write_text("// made up", "utf-8")
        self.k = self.desk("one")

    def desk(self, name, family=True):
        root = self.tmp / name
        root.mkdir(exist_ok=True)
        if family and not (root / "archive").exists():
            rig.family(root)
        k = web.Desk(self.program, root, {}, "x")
        k.open()
        self.assertEqual(k.state, "ready", k.error)
        self.addCleanup(k.close)
        k.who.set(by="Ruth")
        self.calm(k)
        return k

    def ask(self, call_, **body):
        return self.k.answer(call_, body)

    def calm(self, k=None):
        k, end = k or self.k, time.monotonic() + 90
        while k.jobs.running:
            self.assertLess(time.monotonic(), end)
            time.sleep(.02)
        return k.jobs.list()

    def job(self, call_, **body):
        id_ = self.ask(call_, **body)["job"]
        end = next(j for j in self.calm() if j["id"] == id_)
        self.assertEqual(end["state"], "done", end)
        json.dumps(end)
        return end["result"]

    def sha(self, name):
        return self.k.a.db.execute("SELECT sha FROM items WHERE name=?", (name,)).fetchone()[0]


class Viewer(Case):
    def test_everything_is_there_and_every_number_fits(self):
        a, odd = self.k.a, self.tmp / "50% off #1 日本 & co"
        odd.mkdir()
        shutil.copy(rig.SAMPLES / "later" / "2021-05-10 visit.jpg", odd / "été #2 50% 'x'.jpg")
        (odd / "note.txt").write_text("Closing </script> early \u2028 <!-- and going on", "utf-8")
        self.job("import/start", folder=str(odd))
        turned, letter, story = self.sha("scan_020.jpg"), self.sha("letter from Ida 1961.jpg"), self.sha("slide 01.jpg")
        self.ask("item/turn", sha=turned, turn=90)
        a.suggest(letter, "text", "Dear Hugo, maybe", tool="handwriting/example 1", sure=.6, note="draft")
        a.say(story, "story", "It rained.", key="s-rain", by="Omar")
        a.say(story, "story", "Not so.", key="s-gone", by="Omar")
        a.reject(story, "story", "s-gone", by="Omar")
        early = a.new("group", "Before 1960", by="Ruth", rule={"to": 1959})
        result = self.job("viewer/write")
        root = self.k.data
        self.assertEqual((root / viewer.PAGE).read_text("utf-8"), PAGE)
        v = whole(root)
        self.assertEqual((result["items"], result["page"], v["about"]["items"], len(v["items"])), (63, True, 63, 63))
        self.assertEqual([i["n"] for i in v["items"]], list(range(63)))
        by_sha = {i["sha"]: i for i in v["items"]}
        for y, first, count, loose in v["about"]["years"]:
            self.assertEqual({i["year"] for i in v["items"][first:first + count]}, {y})
        self.assertEqual(sum(c for _, _, c, _ in v["about"]["years"]) + v["about"]["undated"], 63)
        self.assertTrue(all(i["year"] is None for i in v["items"][63 - v["about"]["undated"]:]))
        self.assertTrue(all(i["file"] and i["small"] for i in v["items"]), "each has its original and a small picture")
        self.assertIn("%23", next(i for i in v["items"] if i["name"].startswith("été"))["file"])

        for p in v["people"]:
            for role, those in v["of"][p["id"]].items():
                self.assertEqual({v["items"][n]["sha"] for n in those}, set(search.shas(a, {"people": [p["id"]], "role": role})), (p["name"], role))
            self.assertEqual(p["count"], search.find(a, {"people": [p["id"]]})["total"], p["name"])
        for kind, name in (("place", "places"), ("event", "events"), ("group", "groups")):
            self.assertTrue(v["things"][kind])
            for t in v["things"][kind]:
                self.assertEqual({v["items"][n]["sha"] for n in v["of"][t["id"]]["items"]}, set(search.shas(a, {name: [t["id"]]})), t["name"])
                self.assertEqual(t["count"], len(v["of"][t["id"]]["items"]))
        self.assertGreater(next(g for g in v["things"]["group"] if g["id"] == early)["count"], 3, "an album that fills itself")
        self.assertEqual((len(v["people"]), len(v["family"]["parents"])), (self.k.answer("tree/list", {})["total"], sum(map(len, self.k.tree().parents.values()))))
        self.assertTrue(any(p["face"] for p in v["people"]))
        self.assertIn(v["about"]["start"], {p["id"] for p in v["people"] if p["count"]})

        self.assertIn(".t90.jpg", by_sha[turned]["small"])
        self.assertIn(".t90.jpg", by_sha[turned]["view"])
        self.assertEqual(by_sha[story]["stories"], [["Omar", "It rained."]])
        self.assertTrue(by_sha[letter]["draft"] and by_sha[letter]["text"])
        self.assertEqual(v["texts"][by_sha[letter]["n"]], "Dear Hugo, maybe")
        self.assertEqual(set(v["texts"]), {i["n"] for i in v["items"] if i["text"]})
        self.assertIn("</script> early \u2028", v["texts"][next(i["n"] for i in v["items"] if i["name"] == "note.txt")])
        school = by_sha[self.sha("school report.tif")]
        self.assertEqual(len(school["views"]), school["pages"])
        settled = next(i for i in v["items"] if i["title"] in ("Holiday", "On the pier"))
        self.assertEqual(settled["title"], "Holiday", "the newest, as in the app")
        self.assertTrue(all(i["file"].startswith("archive/originals/") for i in v["items"]))

    def test_what_counts_as_changed(self):
        self.assertTrue(self.ask("viewer/state")["changed"])
        self.job("viewer/write")
        small = {p: p.stat().st_mtime_ns for p in (self.k.data / "viewer" / "small").rglob("*.jpg")}
        self.assertEqual(self.ask("viewer/state")["changed"], False)
        self.job("drives/check", full=False)
        self.ask("drives/describe", name="The blue drive")
        self.ask("drives/return", text="Ruth Vale\n1 Harbour Road")
        self.assertFalse(self.ask("viewer/state")["changed"], "about the drive itself")
        about = data(self.k.data, "about.js")[0]
        self.assertEqual((about["copy"], about["return_to"]), ("The blue drive", "Ruth Vale\n1 Harbour Road"))
        sha = self.sha("slide 03.jpg")
        self.k.a.say(sha, "title", "By the harbour", by="Ruth")
        self.ask("item/turn", sha=self.sha("scan_020.jpg"), turn=180)
        self.assertTrue(self.ask("viewer/state")["changed"])
        self.job("viewer/write")
        self.assertIn("By the harbour", [i["title"] for i in whole(self.k.data)["items"]])
        now = {p: p.stat().st_mtime_ns for p in (self.k.data / "viewer" / "small").rglob("*.jpg")}
        used = {i["small"] for i in whole(self.k.data)["items"]}
        self.assertTrue(small and now)
        self.assertEqual(now, small, "photos use their viewing copies, and the others are as they were")
        self.assertEqual({p.relative_to(self.k.data).as_posix() for p in now}, {u for u in used if u.startswith("viewer/small/")}, "none too many, and none missing")
        self.assertTrue(any(".t180.jpg" in u for u in used), "the turned one is new")

    def test_stopped_or_unplugged_the_old_one_stays(self):
        self.job("viewer/write")
        before = data(self.k.data, "about.js")[0]
        self.k.a.say(self.sha("slide 03.jpg"), "title", "New", by="Ruth")
        for spot in ("things", "pages", "swap"):
            job, real = jobs.Job(), getattr(viewer._Viewer, spot)
            with mock.patch.object(viewer._Viewer, spot, lambda self_, *x: (job.stop(), real(self_, *x), job.check())[1] if spot != "swap" else (_ for _ in ()).throw(InterruptedError())):
                self.assertEqual(job.run(viewer.write, self.k.a, self.program).state, "stopped", spot)
            self.assertEqual(whole(self.k.data)["about"], before)
        with mock.patch.object(safe, "step", side_effect=lambda n: (_ for _ in ()).throw(KeyboardInterrupt) if n == "viewer" else None):  # between the two steps
            self.assertRaises(KeyboardInterrupt, viewer.write, None, self.k.a, self.program)
        self.assertIsNone(self.ask("viewer/state")["written"], "it says that there is none")
        self.job("viewer/write")
        whole(self.k.data)
        self.assertEqual(sorted(p.name for p in (self.k.data / "viewer").iterdir()), ["data", "faces", "small", "viewer.js"])

    def test_an_empty_archive(self):
        self.k = self.desk("empty", family=False)
        self.job("viewer/write")
        v = whole(self.k.data)
        self.assertEqual((v["items"], v["about"]["chunks"], v["about"]["start"]), ([], 0, None))


class Register(Case):
    def test_who_has_which(self):
        k = self.k
        now = self.ask("drives/list")
        self.assertEqual((now["copies"][0]["here"], now["copies"][0]["name"], now["return_to"], now["last_check"]), (True, "This drive", None, None))
        self.assertIn("Ruth's drive", [c["name"] for c in now["copies"]], "the one this was copied from")
        self.ask("drives/describe", holder="Elena")
        self.ask("drives/describe", where="On the shelf")
        self.assertEqual({n: self.ask("drives/list")["copies"][0][n] for n in ("name", "holder", "where")}, {"name": "This drive", "holder": "Elena", "where": "On the shelf"})
        old = next(c["id"] for c in now["copies"] if not c["here"])
        for name, body in (("drives/describe", {"name": " "}), ("drives/describe", {"copy": "c-nothing", "name": "x"}), ("drives/retire", {"copy": k.a.copy}), ("drives/return", {"text": " "})):
            self.assertRaises(CoreError, self.ask, name, **body)
        self.ask("drives/retire", copy=old)
        self.assertEqual(len(self.ask("drives/list")["copies"]), 1)
        self.assertTrue(Path(self.ask("drives/return", text="Elena, 2 Mill Lane")["path"]).is_file())
        self.assertEqual(self.ask("drives/list")["return_to"], "Elena, 2 Mill Lane")


class Copying(Case):
    def test_a_copy_that_opens_and_knows_its_name(self):
        self.ask("drives/return", text="Ruth, 1 Harbour Road")
        target = self.tmp / "drive E"
        r = self.job("drives/copy", folder=str(target), holder="Omar", where="Port Merrin")
        self.assertEqual((r["finished"], r["problems"], r["damaged"]), (True, [], []))
        there = whole(target)
        self.assertEqual((there["about"]["copy"], there["about"]["items"]), ("Omar's drive", 61))
        self.assertRaisesRegex(CoreError, "already an archive", self.ask, "drives/copy", folder=str(target))
        self.assertRaisesRegex(CoreError, "outside", self.ask, "drives/copy", folder=str(self.k.data / "x"))
        self.assertRaisesRegex(CoreError, "whole path", self.ask, "drives/copy", folder="x")
        mine, self.k = self.k, self.desk("drive E")
        now = self.ask("drives/list")
        self.assertEqual((now["copies"][0]["name"], now["copies"][0]["holder"], now["return_to"]), ("Omar's drive", "Omar", "Ruth, 1 Harbour Road"))
        self.assertFalse(self.ask("viewer/state")["changed"], "nothing to write again")
        self.assertEqual(facts_of(mine.a), facts_of(self.k.a))

    def test_stopped_changed_and_gone_on(self):
        self.job("viewer/write")
        target, real, n = self.tmp / "two", safe.copy, []

        def some(source, goal, expected="", stop=None):
            n.append(source)
            if len(n) == 150:       # by then the viewer's files are partly there too
                self.k.jobs.stop_all()
            return real(source, goal, expected, stop)
        with mock.patch.object(safe, "copy", some):
            self.ask("drives/copy", folder=str(target), name="Second")
            self.assertEqual(self.calm()[-1]["state"], "stopped")
        self.assertRaisesRegex(CoreError, "isn't finished", self.ask, "drives/merge", folder=str(target))
        self.k.a.say(self.sha("slide 03.jpg"), "title", "Said in between", by="Ruth")
        self.job("viewer/write")
        r = self.job("drives/copy", folder=str(target), name="Second")
        self.assertTrue(r["finished"], r)
        self.assertGreater(r["skipped"], 100)
        self.assertIn("Said in between", [i["title"] for i in whole(target)["items"]])
        with Archive.open(target) as b:
            self.assertEqual(b.db.execute("SELECT count(*) FROM items").fetchone()[0], 61)
            self.assertFalse(viewer.changed(b, self.program))

    def test_files_that_fail_are_tried_again(self):
        real, fails = safe.copy, {"slide 02": 1, "slide 03": 9}

        def some(source, goal, expected="", stop=None):
            word = next((w for w in fails if w in Path(source).name), None)
            if word and fails[word] and "originals" in str(source):
                fails[word] -= 1
                raise PermissionError(13, "Access is denied")
            return real(source, goal, expected, stop)
        with mock.patch.object(safe, "copy", some):
            r = self.job("drives/copy", folder=str(self.tmp / "two"), name="Second")
        self.assertFalse(r["finished"])
        self.assertEqual(len(r["problems"]), 1, "one got there the second time")
        self.assertIn("slide 03", r["problems"][0]["file"])
        self.assertTrue(self.job("drives/copy", folder=str(self.tmp / "two"), name="Second")["finished"])


def facts_of(a) -> set:
    """Everything that both sides know, but for what a drive says about itself."""
    return {f["id"] for path in facts.files(a.path) for f, _ in facts.read_file(path) if f and not f["about"].startswith("c-")}


class HealthAndMerge(Case):
    def test_check_and_repair(self):
        self.job("drives/copy", folder=str(self.tmp / "two"), name="Second")
        self.assertTrue(self.job("drives/check")["ok"])
        flip, gone = (self.k.a.original(self.sha(n)) for n in ("xmas_1.jpg", "xmas_3.jpg"))
        good = flip.read_bytes()
        flip.write_bytes(good[:500] + bytes([good[500] ^ 1]) + good[501:])
        gone.unlink()
        r = self.job("drives/check")
        self.assertEqual((r["ok"], [x["name"] for x in r["missing"]], [x["name"] for x in r["damaged"]]), (False, ["xmas_3.jpg"], ["xmas_1.jpg"]))
        here = self.ask("drives/list")
        self.assertEqual((here["copies"][0]["health"]["ok"], len(here["last_check"]["damaged"])), (False, 1))
        self.assertRaisesRegex(CoreError, "no KinFolio", self.ask, "drives/repair", folder=str(self.program))
        self.assertRaisesRegex(CoreError, "itself", self.ask, "drives/repair", folder=str(self.k.data / "archive"))
        self.job("viewer/write")
        self.assertEqual(sum(i["file"] is None for i in whole(self.k.data)["items"]), 1)
        r = self.job("drives/repair", folder=str(self.tmp / "two" / "archive"))
        self.assertEqual([i["name"] for i in whole(self.k.data)["items"] if i["file"] is None], [], "START HERE.html finds it again")
        self.assertEqual((r["repaired"], r["still"], r["ok"]), (2, [], True))
        self.assertEqual(flip.read_bytes(), good)
        self.assertTrue(self.job("drives/check")["ok"])

    def test_merge_both_ways(self):
        self.job("drives/copy", folder=str(self.tmp / "two"), name="Omar's drive")
        ruth, omar = self.k, self.desk("two")
        sha = self.sha("slide 03.jpg")
        self.k = omar
        self.job("import/start", folder=str(rig.SAMPLES / "later"))
        omar.a.say(sha, "title", "The harbour", by="Omar")
        self.k = ruth
        ruth.a.say(sha, "title", "The quay", by="Ruth")
        folder = str(self.tmp / "two")
        with self.assertRaises(CoreError) as no:
            self.ask("drives/merge-look", folder=folder)
        self.assertEqual(web.explain(no.exception)[1]["code"], "busy")
        omar.close()
        look = self.ask("drives/merge-look", folder=folder)
        self.assertEqual({n: look[n] for n in ("same_family", "name", "only_here", "only_there", "both", "room")},
                         {"same_family": True, "name": "Omar's drive", "only_here": 0, "only_there": 4, "both": 61, "room": True})
        r = self.job("drives/merge", folder=folder)
        self.assertEqual((r["items_here"], r["items_there"], r["settle_new"], r["problems"]), (4, 0, 1, []))
        here, there = whole(ruth.data), whole(self.tmp / "two")
        self.assertEqual((here["about"]["copy"], there["about"]["copy"]), ("The first copy", "Omar's drive"))
        self.assertEqual({n: v for n, v in here.items() if n != "about"}, {n: v for n, v in there.items() if n != "about"}, "both show the same")
        self.assertEqual(len(here["items"]), 65)
        self.assertFalse(self.ask("viewer/state")["changed"])
        self.assertTrue(self.ask("drives/list")["copies"][0]["merged"])
        with Archive.open(self.tmp / "two") as b:
            self.assertEqual(facts_of(ruth.a), facts_of(b))
            self.assertEqual({a.answer(sha, "title")["status"] for a in (ruth.a, b)}, {"to be settled"})
            self.assertFalse(viewer.changed(b, self.program))

    def test_a_merge_says_how_the_originals_are_on_each_drive(self):
        self.job("drives/copy", folder=str(self.tmp / "two"), name="Second")
        health = self.job("drives/merge", folder=str(self.tmp / "two"))["health"]
        self.assertEqual([health[n]["ok"] for n in ("here", "there")], [True, True])
        sha = self.sha("slide 03.jpg")
        spoiled = self.tmp / "two" / Path(self.k.a.original(sha)).relative_to(self.tmp / "one")
        os.chmod(spoiled, 0o600)
        spoiled.write_bytes(spoiled.read_bytes()[:-9] + b"made up 9")
        r = self.job("drives/merge", folder=str(self.tmp / "two"))
        self.assertEqual((r["health"]["here"]["ok"], r["health"]["there"]["ok"], [d["name"] for d in r["health"]["there"]["damaged"]]), (True, False, ["slide 03.jpg"]))

    def test_stop_after_the_merge_keeps_its_report(self):
        self.job("drives/copy", folder=str(self.tmp / "two"), name="Second")
        with mock.patch.object(viewer, "write", side_effect=InterruptedError):
            self.ask("drives/merge", folder=str(self.tmp / "two"))
            end = self.calm()[-1]
        self.assertEqual((end["state"], end["result"]["items_here"]), ("stopped", 0))

    def test_no_room_for_the_viewer_is_not_a_failed_merge(self):
        self.job("drives/copy", folder=str(self.tmp / "two"), name="Second")
        with mock.patch.object(viewer, "write", side_effect=OSError(28, "No space left")):
            r = self.job("drives/merge", folder=str(self.tmp / "two"))
        self.assertEqual([p["why"] for p in r["problems"]], ["the drive is full"] * 2)

    def test_rebuild(self):
        version, before = self.k.version, search.counts(self.k.a)
        self.assertEqual(self.job("drives/rebuild")["items"], 61)
        self.assertGreater(self.k.version, version)
        self.assertEqual(search.counts(self.k.a), before)
        self.assertGreater(len(self.k.answer("item/near", {"sha": self.sha("lake 2.jpg")})["alike"]), 0, "look-alikes are worked out again")


if __name__ == "__main__":
    unittest.main()
