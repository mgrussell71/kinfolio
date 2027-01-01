"""Add-ons for AI tools (with made-up ones), and improved versions of photos."""
import json
import os
import shutil
import unittest

import numpy as np
from PIL import Image

import setup
from kinfolio.core import addons, enhance, paths, search
from kinfolio.core.paths import CoreError

FAKE = r'''
import json, sys, os
for line in sys.stdin:
    ask = json.loads(line)
    mode = MODE
    if mode == "crash": sys.exit(3)
    if mode == "rubbish": print("hello", flush=True); continue
    if mode == "greedy":
        for p in ask["pictures"]: open(p, "wb").write(b"spoiled")
        print(json.dumps({"id": ask["id"], "suggestions": [{"kind": "date", "value": "1900", "sure": 1}, {"kind": "text", "value": "all of it", "sure": 5}, "x"]}), flush=True); continue
    text = TEXT if "letter" in ask["name"] else ""
    print(json.dumps({"id": ask["id"], "suggestions": [{"kind": "text", "value": text, "sure": 0.97}] if text else []}), flush=True)
'''


class AddOns(setup.Family):
    def setUp(self):
        super().setUp()
        real = paths.program_root()
        self.drive = self.tmp / "drive"
        (self.drive / "tools/addons").mkdir(parents=True)
        self.models = real / "tools/models"
        self.before = os.environ.get("KINFOLIO_ROOT")
        os.environ["KINFOLIO_ROOT"] = str(self.drive)

    def tearDown(self):
        os.environ.pop("KINFOLIO_ROOT")
        if self.before:
            os.environ["KINFOLIO_ROOT"] = self.before
        super().tearDown()

    def add(self, name, job="handwriting", mode="good", text="Dear Clementine", **more):
        folder = self.drive / "tools/addons" / name
        folder.mkdir()
        (folder / "run.py").write_text(FAKE.replace("MODE", repr(mode)).replace("TEXT", repr(text)), "utf-8")
        (folder / "addon.json").write_text(json.dumps({"name": name, "version": "1", "job": job, "command": ["{python}", "run.py"], "licence": "MIT", **more}), "utf-8")

    def test_honest_when_absent(self):
        state = {r["job"]: r["state"] for r in addons.status()}
        self.assertEqual((state["text"], state["handwriting"], state["describe"]), ("not on this drive",) * 3)
        self.assertRaisesRegex(CoreError, "not on this drive", addons.run, None, self.a, "text")
        self.assertEqual(addons.read_new(None, self.a), "not on this drive")

    def test_a_draft_beside_the_scan(self):
        self.add("reader")
        self.assertEqual({r["job"]: r["state"] for r in addons.status()}["handwriting"], "ready")
        letter = self.sha["Documents/letter from Ida 1961.jpg"]
        scan = self.sha["Documents/letter to Hugo.pdf"]
        r = addons.run(None, self.a, "handwriting", [letter, scan, self.sha["Camera/DSC_0104.jpg"]])
        self.assertEqual((r["items"], r["suggestions"], r["problems"]), (3, 2, []))
        draft = self.a.about(letter)["text"][""]
        self.assertEqual((draft["status"], draft["sure"], draft["tool"], draft["note"]), ("suggested", .89, "handwriting/reader 1", "draft"), "handwriting is never more than a draft")
        self.assertEqual(search.find(self.a, {"words": "dear clementine"})["total"], 2, "a draft can already be searched")
        self.assertEqual(addons.run(None, self.a, "handwriting", [letter])["items"], 0, "done once is enough")
        self.a.say(letter, "text", "Dear Clementine, the boat came in", by="Ruth")
        self.add("newer", text="Dear Clementine, the boat came in!")
        r = addons.compare(None, self.a, "handwriting", "newer")
        self.assertEqual(r["items"], 1)
        self.assertGreater(r["new"], r["old"] or 0)
        self.assertEqual(self.a.about(letter)["text"][""]["value"], "Dear Clementine, the boat came in")

    def test_bad_tools_do_no_harm(self):
        sha = self.sha["Documents/letter from Ida 1961.jpg"]
        view = self.a.viewing(sha).read_bytes()
        self.add("greedy", job="text", mode="greedy")
        addons.run(None, self.a, "text", [sha])
        self.assertEqual(self.a.viewing(sha).read_bytes(), view, "a tool only gets copies")
        self.assertNotEqual(self.a.answer(sha, "date")["value"], "1900", "and only answers for its own job")
        self.assertEqual(self.a.about(sha)["text"][""]["sure"], .99)
        for mode in ("crash", "rubbish"):
            self.add(mode, job="describe", mode=mode)
            r = addons.run(None, self.a, "describe", [sha], name=mode)
            self.assertEqual(len(r["problems"]), 1)
        self.add("cloud", job="speech", online=True)
        self.assertRaisesRegex(CoreError, "internet", addons.run, None, self.a, "speech")
        self.add("odd", job="cooking")
        self.assertIn("can't be used", [r["state"] for r in addons.status()])

    def test_tesseract_is_known(self):
        """A stand-in for tesseract.exe: a copy of Python can't be one, so only its table is read here."""
        tool = addons.Tesseract()
        self.assertEqual(tool.version, "")
        table = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n" + "".join(
            f"5\t1\t1\t1\t{n}\t1\t0\t0\t9\t9\t{c}\t{w}\n" for n, c, w in ((1, 95, "Dear"), (1, 91, "Ida"), (2, 90, '"Hello"'), (2, -1, "")))
        real, addons.outside.run = addons.outside.run, lambda *_, **__: table.encode()
        try:
            self.assertEqual(tool.ask({"pictures": ["x"]})["suggestions"], [{"kind": "text", "value": 'Dear Ida\n"Hello"', "sure": .92}])
        finally:
            addons.outside.run = real


class Enhance(setup.Family):
    def test_beside_the_original(self):
        a, sha = self.a, self.sha["Christmas 1987/xmas_1.jpg"]
        before = a.original(sha).read_bytes()
        done = enhance.make(a, sha, ["noise", "fade"], by="Ruth")
        self.assertEqual(done["key"], "fade-noise")
        with Image.open(done["path"]) as new, Image.open(a.original(sha)) as old:
            self.assertEqual(new.size, old.size)
            spread = lambda im: np.asarray(im.convert("RGB")).astype(float)[60:-60, 60:-60].std(axis=(0, 1)).mean()  # noqa: E731
            self.assertGreater(spread(new), spread(old) * 1.1, "the colours reach further")
        self.assertEqual(a.original(sha).read_bytes(), before)
        for step in enhance.STEPS:
            self.assertTrue(enhance.preview(a, sha, [step], 500).startswith(b"\xff\xd8"), step)
        self.assertEqual([v["key"] for v in enhance.of(a, sha)], ["fade-noise"])
        shutil.copy(done["path"], self.tmp / "mine.jpg")
        enhance.keep_file(a, sha, self.tmp / "mine.jpg", by="Omar", note="GIMP")
        self.assertEqual(len(enhance.of(a, sha)), 2)
        enhance.drop(a, sha, "fade-noise", by="Ruth")
        self.assertEqual(len(enhance.of(a, sha)), 1)
        self.assertRaises(CoreError, enhance.make, a, sha, ["magic"], by="Ruth")
        self.assertRaises(CoreError, enhance.make, a, self.sha["Documents/honey cake.txt"], ["fade"], by="Ruth")

    def test_dust(self):
        rgb = np.full((300, 300, 3), 120, np.uint8)
        rgb[100, 40:200] = 250
        rgb[200:203, 200:203] = 10
        clean = enhance._apply(rgb, "dust")
        self.assertLess(np.abs(clean.astype(int) - 120).max(), 12)


if __name__ == "__main__":
    unittest.main()
