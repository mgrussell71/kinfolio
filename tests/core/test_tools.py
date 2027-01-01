"""Add-ons for AI tools (with made-up ones), and improved versions of photos."""
import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

import setup
from kinfolio.core import addons, enhance, paths, search
from kinfolio.core.jobs import Job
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

    def whisper(self, answer, card=False):
        """Stand-ins for whisper.cpp and FFmpeg: what they are asked is noted, and this is the answer. An exception as the answer is what the graphics card does."""
        for name in ("whisper/whisper-cli.exe", "whisper/ggml-large-v2-q5_0.bin", "whisper/ggml-silero-v6.2.0.bin", *(["whisper-nvidia/whisper-cli.exe"] if card else [])):
            (self.drive / "tools" / name).parent.mkdir(exist_ok=True)
            (self.drive / "tools" / name).write_bytes(b"x")
        asked = []

        def run(program, arguments, **more):
            arguments = list(map(str, arguments))
            if "--version" in arguments:
                return b"whisper.cpp version: 1.9.6\n"
            if Path(program).name == "whisper-cli.exe":
                asked.append((Path(program).parent.name, arguments, more))
                if isinstance(answer, InterruptedError) or isinstance(answer, tuple) and len(asked) == 1:
                    raise answer if isinstance(answer, InterruptedError) else answer[0]
                (self.drive / (arguments[arguments.index("-of") + 1] + ".json")).write_text(json.dumps(answer[1] if isinstance(answer, tuple) else answer), "utf-8")
            return b""
        for thing, name, put in ((addons.outside, "run", run), (addons.video, "probe", lambda path: {"audio": "pcm"}), (addons.paths, "ffmpeg", lambda name="ffmpeg": Path("ffmpeg.exe"))):
            patch = mock.patch.object(thing, name, put)
            patch.start()
            self.addCleanup(patch.stop)
        return asked

    SAID = {"transcription": [
        {"text": " Hello everybody.", "offsets": {"from": 0, "to": 1500}, "tokens": [{"text": "[_BEG_]", "p": .1}, {"text": " Hello", "p": .8}, {"text": " everybody.", "p": .6}]},
        {"text": " Careful.", "offsets": {"from": 1600, "to": 2000}, "tokens": [{"text": " Careful.", "p": .7}]},
        {"text": " (gentle music)", "offsets": {"from": 2000, "to": 9000}, "tokens": [{"text": " (gentle", "p": .1}]},
        {"text": " [BLANK_AUDIO]", "offsets": {"from": 9000, "to": 10000}, "tokens": []},
        {"text": " Say cheese!", "offsets": {"from": 10000, "to": 11000}, "tokens": [{"text": " Say", "p": .7}]}]}

    def test_whisper_is_known(self):
        self.assertFalse(addons.Whisper().ready())
        asked = self.whisper(self.SAID)
        tool = addons.pick("speech")
        self.assertEqual(addons.label(tool), "speech/whisper 1.9.6 large-v2-q5_0")
        said = tool.ask({"file": "film.mp4"})["suggestions"]
        self.assertEqual(said, [{"kind": "text", "value": "Hello everybody. Careful.\nSay cheese!", "sure": .7}], "its own notes are left out")
        (where, arguments, more), = asked
        self.assertEqual((where, more["folder"], more["gently"]), ("whisper", self.drive, True))
        self.assertIn("--vad", arguments, "without it, words are made up in silence")
        for option in ("-m", "-f", "-of", "-vm"):
            self.assertNotIn(":", arguments[arguments.index(option) + 1], "it can't open every full path, so they begin in the root")
        self.assertEqual(list((self.drive / "local").iterdir()), [], "nothing is left behind")
        self.assertEqual(addons.Whisper.suggest({"transcription": []}), {"suggestions": []})

    def test_whisper_without_sound(self):
        asked = self.whisper(self.SAID)
        with mock.patch.object(addons.video, "probe", lambda path: {"audio": None}):
            self.assertEqual(addons.pick("speech").ask({"file": "silent.mp4"}), {"suggestions": []})
        self.assertEqual(asked, [])

    def test_whisper_goes_on_without_the_graphics_card(self):
        asked = self.whisper((addons.outside.ToolProblem("out of memory"), self.SAID), card=True)
        tool = addons.pick("speech")
        tool.card = self.drive / "tools/whisper-nvidia/whisper-cli.exe"      # also on a PC without one
        self.assertTrue(tool.ask({"file": "film.mp4"})["suggestions"])
        tool.ask({"file": "film.mp4"})
        self.assertEqual([a[0] for a in asked], ["whisper-nvidia", "whisper", "whisper"], "and it doesn't try the card again")

    def test_stop_stops_whisper(self):
        """Pressing Stop is not a problem with the video, and the next time it is done after all."""
        film = next(s for s, in self.a.db.execute("SELECT sha FROM items WHERE type='video'"))
        with mock.patch.object(self.a, "viewing", lambda sha: self.a.original(sha)):
            self.whisper(InterruptedError())
            job = Job("x").run(addons.run, self.a, "speech", [film])
            self.assertEqual((job.state, job.error), ("stopped", None))
            self.assertEqual(len(addons.waiting(self.a, addons.pick("speech"), [film])), 1)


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
