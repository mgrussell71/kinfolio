"""Adding, files, papers and enhanced versions, as the page asks for them. All with made-up data."""
import io
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from rig import SAMPLES, Refused, Rig

from kinfolio import web
from kinfolio.core import addons, importer

if not web.CALLS:
    web.load()
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class Live(unittest.TestCase):
    samples = True

    @classmethod
    def setUpClass(cls):
        cls.rig = Rig(samples=cls.samples)
        cls.rig.__enter__()
        cls.addClassCleanup(cls.rig.__exit__)
        cls.tmp = Path(tempfile.mkdtemp(prefix="kf-test-"))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)

    def ask(self, name, /, **body):
        return self.rig.ask(name, **body)

    def refused(self, name, words="", /, **body):
        with self.assertRaises(Refused) as no:
            self.ask(name, **body)
        self.assertEqual(no.exception.code, 400, no.exception.answer)
        self.assertIn(words, no.exception.answer["error"])

    def calm(self, seconds=100):
        """Until no job is left. All that ended, by kind."""
        end = time.monotonic() + seconds
        while True:
            jobs = self.ask("jobs/list")["jobs"]
            if not any(j["state"] in ("waiting", "running", "stopping") for j in jobs):
                return jobs
            self.assertLess(time.monotonic(), end, jobs)
            time.sleep(.1)

    def sha(self, name):
        return next(i["sha"] for i in self.ask("find/items", limit=500)["items"] if i["name"] == name)


class Adding(Live):
    samples = False

    def test_from_a_folder_to_the_viewer(self):
        with self.assertRaises(Refused) as no:
            self.ask("import/start", folder=str(SAMPLES / "family"))
        self.assertEqual(no.exception.answer["code"], "who", "it is asked before the work begins")
        self.ask("who/set", by="Ruth")
        found = self.ask("import/look", folder=f'"{SAMPLES / "family"}"')
        self.assertEqual((found["name"], found["files"], found["other"], found["more"], found["kinfolio"]), ("family", 64, 0, False, False))
        self.assertEqual(self.ask("import/look", folder=str(SAMPLES / "odd"))["other"], 3, "a program, a box and an empty file")
        self.refused("import/look", "whole path", folder="Photos")
        self.refused("import/start", "no folder", folder=str(self.tmp / "nowhere"))
        self.refused("import/start", "archive itself", folder=str(self.rig.data))

        end = self.rig.finish(self.ask("import/start", folder=str(SAMPLES / "family"), name="The first box"))
        self.assertEqual((end["state"], end["result"]["added"], end["result"]["known"], end["result"]["name"]), ("done", 61, 3, "The first box"))
        jobs = {j["kind"]: j for j in self.calm()}
        self.assertEqual({k: j["state"] for k, j in jobs.items()}, {"import": "done", "follow": "done", "viewer": "done"}, jobs)
        self.assertEqual(jobs["follow"]["id"], end["result"]["follow"])
        self.assertGreater(jobs["follow"]["result"]["faces"]["faces"] if isinstance(jobs["follow"]["result"]["faces"], dict) else 0, 10, jobs["follow"]["result"])
        self.assertEqual(jobs["viewer"]["result"]["items"], 61)
        again = self.rig.finish(self.ask("import/start", folder=str(SAMPLES / "family")))["result"]
        self.assertEqual((again["added"], again["known"]), (0, 64))
        listed = self.ask("import/list")["imports"]
        self.assertEqual([(i["name"], i["added"], i["by"]) for i in listed], [("family", 0, "Ruth"), ("The first box", 61, "Ruth")])
        self.assertEqual(sum(listed[1]["by_type"].values()), 61)
        self.calm()


class Stopping(unittest.TestCase):
    """In this process, so that Stop comes at a chosen moment."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kf-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.k = web.Desk(ROOT, self.tmp / "data", {}, "x")
        self.k.open()
        self.addCleanup(self.k.close)
        self.k.who.set(by="Ruth")

    def calm(self):
        end = time.monotonic() + 90
        while self.k.jobs.running and time.monotonic() < end:
            time.sleep(.05)
        return [(j["kind"], j["state"]) for j in self.k.jobs.list()]

    def stopped_import(self, folder=SAMPLES / "family" / "Camera"):
        one, count = importer._Adder.one, []

        def slow(adder, f):
            count.append(f)
            if len(count) == 9:
                while not count[0].state:       # the first file is in by then
                    time.sleep(.01)
                adder.job.stop()
            return one(adder, f)
        with mock.patch.object(importer._Adder, "one", slow):
            self.k.answer("import/start", {"folder": str(folder)})
            return self.calm()

    def test_videos_of_an_import_that_never_went_on_can_be_played(self):
        for way in ("forget", "another folder"):
            with self.subTest(way):
                box = self.tmp / way
                shutil.copytree(SAMPLES / "family" / "Camera", box)
                name = f"a first {way}.avi"
                (box / name).write_bytes((box / "MOV_0120.avi").read_bytes() + way.encode())     # another item each time, and the first in line
                for photo in box.glob("*.jpg"):
                    photo.write_bytes(photo.read_bytes() + way.encode())
                self.stopped_import(box)
                sha = self.k.a.db.execute("SELECT sha FROM items WHERE name=?", (name,)).fetchone()[0]
                self.assertIsNone(self.k.a.viewing(sha))
                if way == "forget":
                    self.k.answer("import/forget", {})
                else:
                    self.k.answer("import/start", {"folder": str(SAMPLES / "later")})
                self.assertEqual({state for kind, state in self.calm() if kind != "import"}, {"done"})
                self.assertEqual(self.k.a.viewing(sha).suffix, ".mp4")

    def test_stop_go_on_and_forget(self):
        self.assertEqual(self.stopped_import(), [("import", "stopped"), ("follow", "done"), ("viewer", "done")])
        some = self.k.answer("import/list", {})["imports"][0]
        self.assertIsNone(some["files"])
        self.assertGreater(some["added"], 0)
        self.assertLess(some["added"], 13)
        self.assertEqual(self.k.a.db.execute("SELECT count(*) FROM items WHERE searched IS NOT NULL").fetchone()[0], 0, "faces wait")
        self.assertTrue(importer.unfinished(self.k.a))
        self.k.answer("import/start", {"folder": str(SAMPLES / "family" / "Camera")})
        self.assertEqual(self.calm()[3:], [("import", "done"), ("follow", "done"), ("viewer", "done")])
        whole = self.k.answer("import/list", {})["imports"]
        self.assertEqual((len(whole), whole[0]["added"]), (1, 13), "one import, also when it took two times")
        self.assertIsNone(importer.unfinished(self.k.a))

    def test_forget_looks_for_faces_after_all(self):
        self.stopped_import()
        self.k.answer("import/forget", {})
        self.calm()
        self.assertIsNone(importer.unfinished(self.k.a))
        self.assertGreater(self.k.a.db.execute("SELECT count(*) FROM items WHERE searched IS NOT NULL").fetchone()[0], 0)

    def test_a_whole_drive_has_a_name(self):
        self.assertEqual([importer.name_of(Path(p)) for p in ("E:\\", "E:\\Photos", "\\\\nas\\photos\\", "\\\\nas\\photos\\1987")], ["Drive E", "Photos", "photos", "1987"])


class Files(Live):
    def test_turning(self):
        sha = self.sha("scan_020.jpg")
        self.assertEqual(self.ask("item/turn", sha=sha, turn=90), {"turn": 90})
        before, after = (Image.open(io.BytesIO(self.rig.fetch(f"view/{sha}/1/{t}")[2])).size for t in (0, 90))
        row = self.ask("item/get", sha=sha)
        self.assertEqual((row["turn"], after), (90, before))         # both are what is shown now
        self.assertEqual((after[0] > after[1]), row["height"] > row["width"])
        self.ask("item/turn", sha=sha, turn=0)
        self.refused("item/turn", "Only photos", sha=self.sha("honey cake.txt"), turn=90)
        self.refused("item/turn", "90, 180", sha=sha, turn=45)
        self.refused("item/turn", "90, 180", sha=sha, turn="left")
        self.refused("item/turn", "not in this archive", sha="0" * 64, turn=90)

    def test_where_the_file_is(self):
        f = self.ask("item/file", sha=self.sha("DSC_0104.jpg"))
        self.assertTrue(f["exists"] and Path(f["path"]).is_file())
        self.assertEqual(sorted(f["also"]), ["family/Camera/DSC_0104.jpg", "family/To sort/DSC_0104.jpg"])
        self.assertIsNone(f["lasting"])
        self.assertTrue(Path(self.ask("item/file", sha=self.sha("IMG_20190721_160000.heic"))["lasting"]).is_file())

    def test_a_lost_viewing_copy_is_made_again(self):
        sha = self.sha("slide 02.jpg")
        path = self.rig.data / "archive" / "viewing" / sha[:2] / f"{sha}.jpg"
        path.unlink()
        self.assertEqual(self.rig.fetch(f"view/{sha}")[0], 200)
        self.assertTrue(path.exists())


class ShowFile(unittest.TestCase):
    def test_explorer_gets_the_file(self):
        """Without opening a window here."""
        from kinfolio.web import media
        path = Path("C:/made up/a, b & c~12345678.jpg")
        k = mock.Mock()
        k.a.item.return_value, k.a.original.return_value = {"sha": "x"}, path
        with mock.patch.object(media.subprocess, "Popen") as started:
            media.show_file(k, web.Ask(sha="x"))
        self.assertTrue(started.call_args[0][0].endswith(f'explorer.exe" /select,"{path}"'))
        k.a.original.return_value = None
        self.assertRaises(web.CoreError, media.show_file, k, web.Ask(sha="x"))


class Papers(Live):
    def test_how_each_is_shown(self):
        want = {"letter to Hugo.pdf": "pdf", "honey cake.txt": "text", "family meeting.docx": "text", "school report.tif": "pages", "vale and marsh.ged": "picture", "letter from Ida 1961.jpg": "pages", "MOV_0120.avi": "picture"}
        got = {n: self.ask("paper/get", sha=self.sha(n)) for n in want}
        self.assertEqual({n: p["show"] for n, p in got.items()}, want)
        self.assertEqual(got["school report.tif"]["pages"], len([1 for n in range(1, 9) if self.rig.fetch(f"view/{self.sha('school report.tif')}/{n}")[0] == 200]))
        ready = {t.job for t in addons.tools()[0]}
        self.assertEqual(got["honey cake.txt"]["tools"]["text"], "text" in ready)

    def test_typing_correcting_and_saying_no(self):
        sha = self.sha("letter from Ida 1961.jpg")
        self.assertIsNone(self.ask("paper/get", sha=sha)["text"])
        self.assertEqual(self.ask("paper/save", sha=sha, text="")["text"], None)
        self.refused("paper/save", "missing", sha=sha)
        self.refused("paper/confirm", "nothing to confirm", sha=sha)
        self.refused("paper/reject", "nothing to reject", sha=sha)
        now = self.ask("paper/save", sha=sha, text="Dear Hugo,\r\nthe zeppelin came.\r\n")["text"]
        self.assertEqual((now["value"], now["status"], now["by"]), ("Dear Hugo,\nthe zeppelin came.", "confirmed", "Elena"))
        self.assertEqual(self.ask("find/items", filters={"words": "zeppelin"})["total"], 1)
        self.assertEqual(self.ask("paper/get", sha=sha)["words"], 5)
        self.assertIsNone(self.ask("paper/save", sha=sha, text=" ")["text"])
        self.assertEqual(self.ask("find/items", filters={"words": "zeppelin"})["total"], 0)

    def test_the_text_inside_stays_beside_a_correction(self):
        sha = self.sha("honey cake.txt")
        own = self.ask("paper/get", sha=sha)["own"]
        self.assertTrue(own)
        self.ask("paper/save", sha=sha, text="Three spoons of honey")
        paper = self.ask("paper/get", sha=sha)
        self.assertEqual((paper["own"], paper["text"]["value"]), (own, "Three spoons of honey"))
        cake = self.sha("family meeting.docx")
        self.assertEqual(self.ask("paper/confirm", sha=cake)["text"]["status"], "confirmed")
        self.assertIsNone(self.ask("paper/reject", sha=cake)["text"])


class Better(Live):
    def test_try_make_keep_and_drop(self):
        self.assertEqual({s["key"] for s in self.ask("improve/steps")["steps"]}, {"fade", "light", "noise", "dust", "sharp", "grey"})
        sha = self.sha("slide 01.jpg")
        first = self.ask("improve/try", sha=sha, steps=["fade"])["file"]
        code, head, data = self.rig.fetch(first)
        self.assertEqual((code, head["Content-Type"]), (200, "image/jpeg"))
        self.assertEqual(Image.open(io.BytesIO(data)).format, "JPEG")
        self.assertEqual(self.ask("item/get", sha=sha)["better"], [])
        for _ in range(8):
            last = self.ask("improve/try", sha=sha, steps=["grey"])["file"]
        self.assertEqual((self.rig.fetch(first)[0], self.rig.fetch(last)[0]), (404, 200), "the last eight are kept")
        made = self.ask("improve/make", sha=sha, steps=["sharp", "fade"])
        self.assertEqual((made["key"], made["better"][0]["by"]), ("fade-sharp", "Elena"))
        self.assertEqual(self.rig.fetch(f"better/{sha}/fade-sharp")[0], 200)
        mine = self.tmp / "my own.tif"
        Image.fromarray(np.full((40, 60, 3), 90, np.uint8)).save(mine)
        kept = self.ask("improve/keep", sha=sha, path=f'"{mine}"', note="GIMP")
        self.assertEqual(len(kept["better"]), 2)
        self.assertEqual(self.rig.fetch(f"better/{sha}/{kept['key']}")[1]["Content-Type"], "image/jpeg", "a TIFF is shown as a JPEG")
        self.assertEqual([v["key"] for v in self.ask("improve/drop", sha=sha, key="fade-sharp")["better"]], [kept["key"]])
        self.refused("improve/drop", "isn't there", sha=sha, key="fade-sharp")
        self.refused("improve/try", "Choose what", sha=sha, steps=[])
        self.refused("improve/make", "doesn't know the step", sha=sha, steps=["magic"])
        self.refused("improve/keep", "whole path", sha=sha, path="my own.tif")
        self.refused("improve/keep", "no file", sha=sha, path=str(self.tmp / "none.jpg"))
        self.refused("improve/make", "Only photos", sha=self.sha("honey cake.txt"), steps=["fade"])


if __name__ == "__main__":
    unittest.main()
