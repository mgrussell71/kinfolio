"""Reading printed text with the real Tesseract, from adding a folder to finding a word."""
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from rig import ROOT, Rig

LETTER = """Dear Clementine,
The boat came in on Tuesday with your parcel.
Mother keeps the blue tin on the kitchen shelf,
and Walter has painted the whole fence white."""


@unittest.skipUnless((ROOT / "tools" / "tesseract" / "tesseract.exe").is_file(), "Tesseract is not on this drive")
class Reading(unittest.TestCase):
    def setUp(self):
        from PIL import Image, ImageDraw, ImageFont
        self.away = Path(tempfile.mkdtemp(prefix="kf-reader-"))
        self.addCleanup(shutil.rmtree, self.away, ignore_errors=True)
        for name, words in (("one", LETTER), ("two", LETTER.replace("Tuesday", "Saturday").replace("parcel", "bicycle"))):
            (self.away / name).mkdir()
            page = Image.new("RGB", (1500, 700), (250, 246, 232))
            ImageDraw.Draw(page).multiline_text((90, 90), words, font=ImageFont.load_default(46), fill=(50, 45, 45), spacing=30)
            page.save(self.away / name / f"letter {name}.jpg", quality=85)
        Image.effect_noise((900, 600), 60).convert("RGB").save(self.away / "one" / "a photo.jpg")

    def test_a_letter_is_read_and_found(self):
        with Rig(reader=True) as r:
            r.ask("who/set", by="Ruth", me=None)
            first = r.ask("import/start", folder=str(self.away / "one"))
            second = r.ask("import/start", folder=str(self.away / "two"))        # also while the first one is still being read
            r.finish(first)
            r.finish(second)
            end = time.monotonic() + 60
            while time.monotonic() < end and not (r.ask("find/items", filters={"words": "parcel"})["total"] and r.ask("find/items", filters={"words": "bicycle"})["total"]):
                time.sleep(.2)
            for word, name in (("parcel", "letter one.jpg"), ("bicycle", "letter two.jpg"), ('"blue tin"', None)):
                found = r.ask("find/items", filters={"words": word})
                self.assertEqual(found["total"], 1 if name else 2, word)
                self.assertEqual({i["snippet_in"] for i in found["items"]}, {"text"})
                if name:
                    self.assertEqual(found["items"][0]["name"], name)
            text = r.ask("paper/get", sha=r.ask("find/items", filters={"words": "parcel"})["items"][0]["sha"])["text"]
            self.assertIn("The boat came in on Tuesday with your parcel.", text["value"])
            self.assertIn(text["status"], ("suggested", "probably"))       # never as sure as a person


if __name__ == "__main__":
    unittest.main()
