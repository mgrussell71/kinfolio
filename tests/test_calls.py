"""The plumbing: every call of docs/DESIGN.md exists and the other way round, problems arrive as sentences, files go out in pieces, jobs wait their turn."""
import re
import threading
import time
import unittest
from pathlib import Path

from rig import Refused, Rig

from kinfolio import parts, web
from kinfolio.core import CoreError

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "app" / "ui"
if not web.CALLS:
    web.load()
CALLS = set(web.CALLS) | {f"parts/{n}" for n in parts.CALLS}


class Design(unittest.TestCase):
    def test_the_design_and_the_server_have_the_same_calls(self):
        text = (ROOT / "docs" / "DESIGN.md").read_text("utf-8")
        self.assertEqual(set(re.findall(r"^\| `([a-z]+(?:/[a-z-]+)?)` \|", text, re.M)), CALLS)

    def test_the_pages_only_ask_what_exists(self):
        for file in UI.glob("*.js"):
            asked = set(re.findall(r"\bask(?:Once)?\('([^']+)'", file.read_text("utf-8")))
            self.assertEqual(asked - CALLS, set(), file.name)


class Jobs(unittest.TestCase):
    def test_one_after_the_other_and_stopping_one_that_waits(self):
        running, order, go = {}, [], threading.Event()
        jobs = web.Jobs(running)

        def first(job):
            go.wait(5)
            order.append(1)
        a = jobs.add("One", first, doing="adding photos")
        b = jobs.add("Two", lambda job: order.append(2))
        c = jobs.add("Three", lambda job, name: order.append(3) or {"n": 3}, kind="x", name="the work's own name")
        self.assertEqual(jobs.add("Three again", print, kind="x", once=True), c)
        self.assertIn("adding photos", running.values())
        jobs.stop(b["job"])
        go.set()
        end = time.monotonic() + 5
        while running and time.monotonic() < end:
            time.sleep(.01)
        self.assertEqual(order, [1, 3])
        self.assertEqual([j["state"] for j in jobs.list()], ["done", "stopped", "done"])
        self.assertEqual(jobs.list()[2]["result"], {"n": 3})
        self.assertEqual(running, {}, "nothing keeps the server alive")
        jobs.forget(a["job"])
        self.assertEqual(len(jobs.list()), 2)


class Chapters(unittest.TestCase):
    def test_nothing_falls_between_two_chapters(self):
        from kinfolio.web.people import chapters
        counts = {1850: 1, 1870: 1, 1882: 1, 1883: 1, 1979: 2, 1980: 4, 2005: 8, None: 3}
        for born, died in ((1870, None), (1870, 1940), (1990, None), (None, 1940), (None, None), (2010, 2004)):
            self.assertEqual(sum(c["count"] for c in chapters(born, died, counts, [])), 18, (born, died))


class RealJob(unittest.TestCase):
    def test_an_import_and_then_a_new_copy(self):
        import shutil
        import tempfile
        from kinfolio.core import importer
        folder = Path(tempfile.mkdtemp(prefix="kf-rig-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)

        def desk():
            k = web.Desk(ROOT, folder, {}, "x")
            k.open()
            return k

        def finished(k):
            end = time.monotonic() + 60
            while k.jobs.running and time.monotonic() < end:
                time.sleep(.05)
            return [(j["name"], j["state"], j["error"]) for j in k.jobs.list()]
        k = desk()
        k.jobs.add("Adding photos", importer.add_folder, k.a, ROOT / "tests/samples/family/Camera", by="Ruth", name="From the camera", then=())
        self.assertEqual(finished(k), [("Adding photos", "done", None)])
        self.assertEqual(k.jobs.list()[0]["result"]["name"], "From the camera")
        k.close()
        k = desk()      # as a new copy: its look-alikes aren't worked out yet
        self.assertEqual(finished(k), [("Getting this copy ready", "done", None)])
        k.close()
        k = desk()
        self.assertEqual(finished(k), [])
        k.close()


class Problems(unittest.TestCase):
    def test_what_a_person_reads(self):
        self.assertEqual(web.explain(CoreError("Choose two people."))[1], {"error": "Choose two people.", "code": "say"})
        self.assertEqual(web.explain(web.NoName("x"))[0:2], (400, {"error": "x", "code": "who"}))
        self.assertEqual(web.explain(OSError(28, "No space"))[1]["code"], "full")
        with self.assertRaises(CoreError):
            web.when("no date at all")
        self.assertEqual(web.when("summer 1987"), "1987-22")


class Family(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rig = Rig(samples=True)
        cls.rig.__enter__()
        cls.addClassCleanup(cls.rig.__exit__)

    def person(self, name):
        return self.rig.ask("tree/list", words=name)["people"][0]["id"]

    def test_the_tree_around_someone(self):
        t = self.rig.ask("tree/around")
        by = {p["name"]: p for p in t["people"]}
        self.assertEqual((by["Elena Marsh"]["word"], by["Ida Vale"]["word"], by["Ida Vale"]["level"], by["Ambrose Vale"]["level"]), ("you", "mother", -1, -2))
        self.assertEqual(by["Ida Vale"]["more"]["siblings"], 2)
        self.assertIn("Walter Vale", {p["name"] for p in self.rig.ask("tree/around", wide=True)["people"]})
        self.assertEqual({p["level"] for p in self.rig.ask("tree/around", up=0, down=0)["people"]}, {0})
        whole = self.rig.ask("tree/around", whole=True)
        level = {p["name"]: p["level"] for p in whole["people"]}
        self.assertTrue(whole["whole"] and not whole["cut"] and len(t["people"]) < len(whole["people"]) <= whole["total"])
        self.assertEqual((level["Elena Marsh"], level["Ida Vale"], level["Walter Vale"], level["Iris Marsh"]), (0, -1, -1, 1))
        shown = {p["id"] for p in whole["people"]}
        self.assertTrue(all(link["child"] in shown and link["parent"] in shown for link in whole["parents"]))
        self.assertEqual({n for p in whole["people"] for n in p["more"].values()}, {0}, "nobody is left out")
        with self.assertRaises(Refused) as no:
            self.rig.ask("tree/around", person="p-aaaaaaaaaaaaaaaa")
        self.assertEqual(no.exception.code, 400)

    def test_a_life_adds_up(self):
        for name in ("Ida Vale", "Elena Marsh", "Clementine Quill"):
            life = self.rig.ask("person/life", person=self.person(name))
            self.assertEqual(sum(c["count"] for c in life["chapters"]), sum(y["count"] for y in life["years"]), name)
            for c in life["chapters"]:
                got = self.rig.ask("person/chapter", person=life["person"]["id"], **{"from": c["from"], "to": c["to"]}, limit=200)
                self.assertEqual((got["total"], len(got["items"])), (c["count"], c["count"]), c["title"])
            self.assertEqual(self.rig.ask("person/chapter", person=life["person"]["id"], undated=True)["total"], life["undated"])

    def test_videos_go_out_in_pieces(self):
        sha = self.rig.ask("find/items", filters={"types": ["video"]})["items"][0]["sha"]
        code, _, whole = self.rig.fetch(f"view/{sha}")
        self.assertEqual(code, 200)
        code, heads, part = self.rig.fetch(f"view/{sha}", Range="bytes=100-199")
        self.assertEqual((code, heads["Content-Range"], part), (206, f"bytes 100-199/{len(whole)}", whole[100:200]))
        self.assertEqual(self.rig.fetch(f"view/{sha}", Range="bytes=-50")[2], whole[-50:])
        self.assertEqual(self.rig.fetch(f"view/{sha}", Range=f"bytes={len(whole)}-")[0], 416)
        self.assertEqual(self.rig.fetch(f"view/{sha}", **{"If-None-Match": heads["ETag"]})[0], 304)
        self.assertEqual(self.rig.fetch(f"thumb/{sha}/0/too/many")[0], 404)
        self.assertEqual(self.rig.fetch("../../api/quit")[0], 404)
        self.assertIn("attachment", self.rig.fetch(f"original/{sha}")[1]["Content-Disposition"])

    def test_who_is_speaking_and_choosing_a_folder(self):
        ida, before = self.person("Ida Vale"), self.rig.ask("who/list")
        try:
            self.rig.ask("who/set", by="Ida", me=ida)
            self.assertEqual(self.rig.ask("status")["me"], {"id": ida, "name": "Ida Vale", "portrait": True})
            self.assertEqual({p["name"]: p["word"] for p in self.rig.ask("tree/around")["people"]}["Elena Marsh"], "daughter")
        finally:
            self.rig.ask("who/set", by=before["by"], me=before["me"])
        here = self.rig.ask("folders/list", path=str(self.rig.data))
        self.assertTrue(here["archive"])
        self.assertIn("archive", [f["name"] for f in here["folders"]])
        self.assertEqual(self.rig.ask("folders/list")["parent"], None)
        with self.assertRaises(Refused):
            self.rig.ask("folders/list", path="Photos")


if __name__ == "__main__":
    unittest.main()
