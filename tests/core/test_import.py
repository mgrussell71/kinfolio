"""Adding files: the sample family, odd files, stopping halfway, and what is read from the files themselves."""
import hashlib
import io
import json
import shutil
import unittest

import numpy as np
from PIL import Image

import setup
from kinfolio.core import Archive, clues, documents, edtf, facts, importer, jobs, lookalike, outside, picture, safe, video

ADD = "from kinfolio.core import Archive, importer, jobs\na = Archive.open(sys.argv[1])\nj = jobs.Job().run(importer.add_folder, a, sys.argv[2], by='Ruth', then=())\nprint(j.state, j.error, j.result)"


class Whole(setup.Family):
    def test_against_the_truth(self):
        a, r = self.a, self.report
        self.assertEqual((r["added"], r["known"], r["left"], r["by_type"]), (61, 3, 0, {"photo": 54, "video": 2, "document": 5}))
        self.assertEqual(r["problems"], [])
        for path, t in self.files.items():
            if "duplicate_of" in t:
                self.assertNotIn(path, self.sha)
                other = self.sha[t["duplicate_of"][7:]]
                self.assertIn(path.split("/")[-1], [f["value"]["name"] for f in a.about(other)["found"].values()], "its other name and folder are remembered")
                continue
            i = a.item(self.sha[path])
            original = setup.SAMPLES / "family" / path
            self.assertEqual(i["type"], t["type"])
            self.assertEqual(a.original(i["sha"]).read_bytes(), original.read_bytes(), "byte for byte")
            self.assertEqual(i["sha"], hashlib.sha256(original.read_bytes()).hexdigest())
            self.assertTrue(a.thumb(i["sha"]).exists(), path)
            if t.get("width"):
                self.assertEqual((i["width"], i["height"]), (t["width"], t["height"]), path)
            if t.get("date_from") == "camera":
                self.assertEqual((i["date"], i["date_status"]), (t["date"], "stated"), path)
            elif t.get("date_from"):
                low, high, _ = edtf.span(i["date"])
                want = edtf.span(t["date"])
                self.assertTrue(low <= want[0] and want[1] <= high, (path, i["date"]))
            elif t.get("date"):
                self.assertIsNone(i["date"], f"{path}: a scanner's date is not used")
            if t.get("gps"):
                self.assertAlmostEqual(i["lat"], t["gps"][0], 4)
                self.assertAlmostEqual(i["lon"], t["gps"][1], 4)
            if t.get("pages"):
                self.assertEqual(i["pages"], t["pages"])

    def test_sideways_photos_are_shown_upright(self):
        for path, t in self.files.items():
            if t.get("sideways"):
                with Image.open(self.a.original(self.sha[path])) as raw, Image.open(self.a.viewing(self.sha[path])) as shown:
                    self.assertEqual(shown.size, (1280, 960))
                    self.assertNotEqual(raw.getexif().get(0x0112), 1)
                    self.assertEqual(shown.getexif().get(0x0112, 1), 1)
                    top, bottom = (np.asarray(shown.convert("RGB"))[y, :, 2].mean() for y in (12, 940))
                    if "lake" in path or path.endswith("112000.jpg"):
                        self.assertGreater(top, bottom, "the sky is at the top")

    def test_heic_gets_a_lossless_copy_with_its_details(self):
        sha = self.sha["Phone/IMG_20190721_160000.heic"]
        tiff = self.a.path / "lasting" / sha[:2] / f"{sha}.tif"
        with Image.open(tiff) as copy, Image.open(self.a.original(sha)) as heic:
            self.assertTrue(np.array_equal(np.asarray(copy.convert("RGB")), np.asarray(heic.convert("RGB"))))
        self.assertEqual(outside.exif.read(tiff).get("EXIF:DateTimeOriginal"), "2019:07:21 16:00:00")

    def test_look_alikes_only_where_they_are(self):
        pairs = {frozenset(k.split("/")[-1] for k, v in self.sha.items() if v in g) for g in lookalike.groups(self.a)}
        want = {frozenset({k.split("/")[-1], v["alike"].split("/")[-1]}) for k, v in self.files.items() if v.get("alike")}
        self.assertEqual(pairs, want)
        self.assertEqual(lookalike.of(self.a, self.sha["Camera/DSC_0111.jpg"])[0]["name"], "garden again.jpg")

    def test_pairs_pages_and_two_pictures_in_one(self):
        front, back = (self.sha[f"Old album/Loose prints/scan_010{x}.jpg"] for x in ("", "_b"))
        self.assertEqual(self.a.about(front)["pair"][back]["value"], "back")
        report = self.sha["Documents/school report.tif"]
        self.assertTrue(self.a.viewing(report, 2).exists())
        fact = next(f for f in self.a.index.facts_of(self.sha["Camera/DSC_0150.jpg"]) if f["kind"] == "item")
        self.assertEqual(fact["value"]["extra"], 1)

    def test_videos(self):
        old, new = self.sha["Camera/MOV_0120.avi"], self.sha["Phone/VID_20180715_101500.mp4"]
        view = video.probe(self.a.viewing(old))
        self.assertEqual((view["video"], view["audio"]), ("h264", "aac"))
        self.assertAlmostEqual(view["seconds"], 8, delta=.5)
        self.assertEqual(self.a.viewing(new), self.a.original(new), "it plays as it is, so no second copy")
        self.assertEqual(self.a.item(new)["seconds"], 6)

    def test_words_in_documents(self):
        for path, word in (("Documents/honey cake.txt", "cinnamon"), ("Documents/Speech for Marcus 1994.pdf", "(even the dog)"), ("Documents/family meeting.docx", "negatives")):
            answer = self.a.about(self.sha[path])["text"][""]
            self.assertIn(word, answer["value"])
            self.assertEqual(answer["status"], "stated")
        self.assertNotIn("text", self.a.about(self.sha["Documents/letter to Hugo.pdf"]), "a scan has no text of its own")

    def test_again_is_quick_and_adds_nothing(self):
        files = sorted(p.name for p in (self.a.path / "originals").rglob("*") if p.is_file())
        lines = self.a.index.top(self.a.db)
        job = jobs.Job().run(importer.add_folder, self.a, setup.SAMPLES / "family", by="Ruth", then=())
        self.assertEqual((job.result["added"], job.result["known"]), (0, 64))
        self.assertEqual(sorted(p.name for p in (self.a.path / "originals").rglob("*") if p.is_file()), files)
        self.assertLessEqual(self.a.index.top(self.a.db) - lines, 3, "only the import itself")

    def test_turn_a_photo_by_hand(self):
        sha = self.sha["Camera/DSC_0104.jpg"]
        before = self.a.original(sha).read_bytes()
        picture.set_turn(self.a, sha, 90, by="Ruth")
        with Image.open(self.a.viewing(sha)) as shown, Image.open(self.a.thumb(sha)) as small:
            self.assertEqual(shown.size, (960, 1280))
            self.assertLess(small.width, small.height)
        self.assertEqual(self.a.original(sha).read_bytes(), before)
        box = [.1, .2, .3, .1]
        for turn in (90, 180, 270):
            back = picture.turn_box(picture.turn_box(box, turn), 360 - turn)
            self.assertTrue(np.allclose(back, box))


class Odd(setup.Case):
    def test_odd_files(self):
        a = self.archive()
        job = jobs.Job().run(importer.add_folder, a, setup.SAMPLES / "odd", by="Ruth", then=())
        why = {p["file"].split("/")[-1]: p["why"] for p in job.result["problems"]}
        self.assertEqual(job.state, "done", job.error)
        self.assertEqual(set(why), {"cut off.jpg", "empty.jpg", "not a photo.jpg", "box.zip", "program.exe"})
        self.assertIn("unpack", why["box.zip"])
        self.assertIn("can't be shown", why["cut off.jpg"])
        self.assertEqual(job.result["added"], 3, "damaged files are kept as they are; Thumbs.db isn't mentioned")
        self.assertEqual(a.db.execute("SELECT count(*) FROM words WHERE words MATCH '日本'").fetchone()[0], 1)
        for sha, in a.db.execute("SELECT sha FROM items").fetchall():
            self.assertTrue(a.original(sha).exists())

    def test_wrong_folders(self):
        a = self.archive()
        for folder, say in ((self.tmp / "nowhere", "no folder"), (a.path / "originals", "archive itself"), (self.tmp, "archive itself")):
            job = jobs.Job().run(importer.add_folder, a, folder, by="Ruth")
            self.assertEqual(job.state, "failed")
            if folder != a.path / "originals":
                self.assertIn(say, job.error)

    def test_long_names_and_clashes(self):
        a, folder = self.archive(), self.tmp / "in"
        for i in range(2):
            deep = folder / f"part {i}" / ("Long folder name " * 5).strip()
            deep.mkdir(parents=True)
            Image.new("RGB", (60, 40), (i * 99, 50, 90)).save(deep / ("a very long photo name " * 4 + ".jpg"))
        job = jobs.Job().run(importer.add_folder, a, folder, by="Ruth", then=())
        self.assertEqual((job.state, job.result["added"]), ("done", 2), job.result)

    def test_single_file(self):
        a = self.archive()
        one = importer.add_file(a, setup.SAMPLES / "later" / "2021-05-10 visit.jpg", by="Ruth")
        self.assertEqual(a.item(one)["date"], "2021-05-10")
        self.assertEqual(importer.add_file(a, setup.SAMPLES / "later" / "2021-05-10 visit.jpg", by="Ruth"), one)


class Unplugged(setup.Case):
    """The process is ended at many points, as if the drive was pulled out. Starting again must end with everything, once."""

    def test_killed_and_started_again(self):
        source = self.tmp / "in"
        for folder in ("Christmas 1987", "Phone", "Camera"):
            shutil.copytree(setup.SAMPLES / "family" / folder, source / folder)
        want = {hashlib.sha256(p.read_bytes()).hexdigest() for p in source.rglob("*") if p.is_file()}
        before = {p: p.stat().st_mtime_ns for p in source.rglob("*")}
        seen = []
        for name, kill in (("two", "facts:2"), ("two", "video:1"), ("three", "append:2"), ("four", "flush:1"), ("one", "copy-block:3"), ("one", "copy:5"), ("one", "original:9"), ("one", "write:20"), ("one", "facts:1")):
            root = self.tmp / name
            done = setup.child(ADD, root, source, kill_at=kill)
            self.assertEqual(done.returncode, 77, (kill, done.stdout, done.stderr))
            seen.append(done.returncode)
            a = Archive.open(root)
            for sha, in a.db.execute("SELECT sha FROM items").fetchall():  # whatever is known is really there, whole
                self.assertEqual(safe.sha256(a.original(sha)), sha)
            if done.returncode == 77:
                self.assertTrue(importer.unfinished(a)["there"], "it can offer to continue")
            a.close()
        for name in ("two", "three", "four", "one"):
            done = setup.child(ADD, self.tmp / name, source)
            self.assertIn("done", done.stdout, done.stderr)
        a = self.archive()
        self.assertEqual({s for s, in a.db.execute("SELECT sha FROM items")}, want)
        originals = [p for p in (a.path / "originals").rglob("*") if p.is_file()]
        self.assertEqual(len(originals), len(want), "no doubles and no leftovers")
        self.assertEqual({hashlib.sha256(p.read_bytes()).hexdigest() for p in originals}, want)
        self.assertEqual(a.db.execute("SELECT count(DISTINCT import) FROM items").fetchone()[0], 1, "it is still one import")
        self.assertIsNone(importer.unfinished(a))
        self.assertEqual({p: p.stat().st_mtime_ns for p in source.rglob("*")}, before, "the source was only read")

    def test_stop_button(self):
        a, job = self.archive(), jobs.Job("Import")
        real = job.step

        def step(more=1):
            real(more)
            if job.done == 6:
                job.stop()
        job.step = step
        job.run(importer.add_folder, a, setup.SAMPLES / "family", by="Ruth", then=())
        self.assertEqual(job.state, "stopped")
        some = a.db.execute("SELECT count(*) FROM items").fetchone()[0]
        self.assertTrue(6 <= some < 61, some)
        again = jobs.Job().run(importer.add_folder, a, setup.SAMPLES / "family", by="Ruth", then=())
        self.assertEqual((again.state, again.result["added"] + again.result["added_before"]), ("done", 61))


class Clues(unittest.TestCase):
    def test_dates_in_names(self):
        for name, want in (("IMG_20180714_112000", "2018-07-14T11:20:00"), ("2011-04-23 walk", "2011-04-23"), ("Christmas 1987", "1987"), ("1978-07 Summer", "1978-07"), ("Slides 1960s", "196X"),
                           ("Wedding June 1959", "1959-06"), ("summer 1990", "1990-22"), ("WhatsApp Image 2019-03-02 at 18.05.11", "2019-03-02T18:05:11"), ("1950-1955 album", "1950/1955"),
                           ("DSC_1987", "1987"), ("1920x1080", None), ("IMG_19871301", None), ("photo 12", None), ("video 1080p", None), ("invoice 201987", None)):
            got = clues.in_text(name)
            self.assertEqual(got and got[0], want, name)

    def test_which_clocks_count(self):
        camera = {"EXIF:Make": "NIKON", "EXIF:DateTimeOriginal": "2005:08:02 10:15:00"}
        self.assertEqual(clues.dates(camera, "a.jpg", "x")[0]["value"], "2005-08-02T10:15:00")
        self.assertEqual(clues.dates({**camera, "EXIF:Make": "EPSON", "EXIF:Software": "EPSON Scan"}, "a.jpg", "Album 1950")[0]["value"], "1950")
        self.assertLess(clues.dates({**camera, "EXIF:DateTimeOriginal": "2000:01:01 00:00:12"}, "a.jpg", "x")[0]["sure"], .5)
        self.assertEqual(clues.dates({**camera, "EXIF:DateTimeOriginal": "0000:00:00 00:00:00"}, "a.jpg", "x"), [])


class Documents(setup.Case):
    def test_rtf_html_and_old_lettering(self):
        for name, data, want in (("a.rtf", rb"{\rtf1\ansi{\fonttbl{\f0 Arial;}}\f0 Dear Ida,\par caf\'e9 \u8364? {\*\junk no}end}", "Dear Ida,\ncafé € end"),
                                 ("a.html", b"<head><title>x</title></head><p>One &amp; two</p><script>no()</script>three", "One & two\nthree"), ("a.txt", b"caf\xe9", "café")):
            (self.tmp / name).write_bytes(data)
            self.assertEqual(documents.text(self.tmp / name)[0], want)

    def test_broken_pdf_gives_no_nonsense(self):
        whole = (setup.SAMPLES / "family/Documents/Speech for Marcus 1994.pdf").read_bytes()
        self.assertIn("Speech", documents.Pdf(whole[:460]).text()[0] or "Speech")  # what is readable in a cut-off file is fine
        for data in (whole[:200], b"%PDF-1.7 rubbish", whole.replace(b"/Root", b"/Encrypt 9 0 R /Root")):
            (self.tmp / "a.pdf").write_bytes(data)
            self.assertEqual(documents.text(self.tmp / "a.pdf")[0], "")
            self.assertTrue(documents.cover(self.tmp / "a.pdf").startswith(b"\xff\xd8"))

    @unittest.skipUnless(setup.edge(), "Edge is not on this PC")
    def test_a_pdf_as_programs_make_them(self):
        """With packed objects and lettering of its own, printed by Edge."""
        import subprocess
        (self.tmp / "a.html").write_text("<meta charset=utf-8><h1>Größe of the café</h1><p>Marcus built three boats, and sank only one.</p><p style='break-before:page'>Second page.</p>", "utf-8")
        subprocess.run([str(setup.edge()), "--headless", "--mute-audio", "--disable-gpu", "--no-first-run", f"--user-data-dir={self.tmp / 'edge'}", "--no-pdf-header-footer",
                        f"--print-to-pdf={self.tmp / 'a.pdf'}", (self.tmp / "a.html").as_uri()], capture_output=True, timeout=60)
        text, pages = documents.text(self.tmp / "a.pdf")
        self.assertEqual(pages, 2)
        self.assertEqual(text.split(), "Größe of the café Marcus built three boats, and sank only one. Second page.".split())

    def test_ten_bit_colour_is_kept(self):
        import cv2
        import pillow_heif
        a = self.archive()
        deep = (np.linspace(0, 65535, 128 * 96 * 3).astype(np.uint16) // 64 * 64).reshape(96, 128, 3)
        pillow_heif.from_bytes("RGB;16", (128, 96), deep.tobytes()).save(self.tmp / "deep.heic", quality=-1)
        sha = importer.add_file(a, self.tmp / "deep.heic", by="Ruth")
        stored = cv2.imread(str(a.path / "lasting" / sha[:2] / f"{sha}.tif"), cv2.IMREAD_UNCHANGED)
        self.assertEqual(stored.dtype, np.uint16)
        self.assertGreater(len(np.unique(stored)), 256)

    def test_deep_grey_picture(self):
        Image.fromarray((np.linspace(0, 65535, 100 * 100).astype(np.uint16)).reshape(100, 100)).save(self.tmp / "deep.png")
        shown = np.asarray(picture.load(self.tmp / "deep.png")[0])
        self.assertTrue(shown.max() > 240 and shown.min() < 10 and 100 < shown.mean() < 150)
        self.assertTrue(picture.jpeg(Image.open(io.BytesIO(picture.jpeg(picture.load(self.tmp / "deep.png")[0], 50, 80))), 50, 80))


if __name__ == "__main__":
    unittest.main()
