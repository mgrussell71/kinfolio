"""KinFolio Viewer.html and START HERE.html, opened from a folder as on a computer without KinFolio, with the data that viewer/write makes."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from browser import Browser, edge
from rig import Rig


@unittest.skipUnless(edge(), "Edge is not on this computer")
class StartHere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp(prefix="kf viewer #1 ")).resolve()       # a folder with a space and a # in its name
        cls.addClassCleanup(shutil.rmtree, cls.home, True)
        with Rig(samples=True) as r:
            assert r.finish(r.ask("viewer/write"))["state"] == "done"
            cls.person = r.ask("tree/list", words="Ida Vale")["people"][0]["id"]
            cls.count = r.ask("find/items", limit=1)["total"]
            for part in ("START HERE.html", "KinFolio Viewer.html", "viewer", "archive"):
                (shutil.copytree if (r.data / part).is_dir() else shutil.copy)(r.data / part, cls.home / part, **({"ignore": shutil.ignore_patterns("in-use.lock")} if (r.data / part).is_dir() else {}))

    def begin(self, b):
        b.open((self.home / "KinFolio Viewer.html").as_uri())
        b.wait("document.querySelector('#main h1')")

    def go(self, b, route):
        b.js(f"void (document.querySelector('#main').replaceChildren(), location.hash = {json.dumps(route)})")
        b.wait("document.querySelector('#main h1')")

    def test_every_page_wide_and_narrow(self):
        for width in (1280, 390):
            with self.subTest(width), Browser(width, dark=width < 500) as b:
                self.begin(b)
                b.wait("document.querySelector('.kinSpot.focus')")
                for route in ("#people", f"#person/{self.person}", "#item/0", f"#item/{self.count - 1}", "#item/99999", "#years", "#year/1959", "#undated", "#places", "#events", "#albums", "#thing/e-none", "#find/", "#tree"):
                    self.go(b, route)
                    b.js("new Promise(r => setTimeout(r, 150))")
                    self.assertNotIn("Something is missing", b.js("document.body.innerText"), route)
                    self.assertLessEqual(b.js("document.getElementById('main').scrollWidth - document.getElementById('main').clientWidth"), 0, route)
                self.assertEqual(b.problems, [])

    def test_the_start_page_knows_the_computer(self):
        sees = {"Windows NT 10.0; Win64; x64": ("runs Windows, so both", "app"), "Windows NT 6.1": ("older Windows", "viewer"), "Macintosh; Intel Mac OS X 10_15_7": ("macOS", "viewer"), "X11; Linux x86_64": ("Linux", "viewer")}
        for agent, (says, best) in sees.items():
            with self.subTest(agent), Browser(390 if "Linux" in agent else 1280, dark="Mac" in agent) as b:
                b.say("Network.setUserAgentOverride", userAgent=f"Mozilla/5.0 ({agent}) AppleWebKit/537.36")
                b.open((self.home / "START HERE.html").as_uri())
                b.wait("document.getElementById('inside')?.textContent.includes('last updated')")
                self.assertIn(says, b.js("document.getElementById('best').textContent"))
                self.assertEqual(b.js("document.querySelector('.ways .best').id"), best)
                self.assertRegex(b.js("document.getElementById('inside').textContent"), r"\d+ photos.*\d+ people.*from \d{4} to \d{4}")
                self.assertLessEqual(b.js("document.getElementById('main').scrollWidth - document.getElementById('main').clientWidth"), 0)
                b.click("#viewer a")
                b.wait("document.querySelector('.kinSpot, .words')")
                self.assertEqual(b.problems, [])

    def test_from_a_life_to_its_photos(self):
        with Browser() as b:
            self.begin(b)
            self.go(b, f"#person/{self.person}")
            b.wait("[...document.querySelectorAll('.chapter .tile img')].some(i => i.naturalWidth > 0)")
            b.click(".chapter .tile a")
            b.wait("document.querySelector('.picture img')?.naturalWidth > 0")
            self.assertIn("Ida Vale", b.js("document.querySelector('.stepper').textContent"))
            first = b.js("location.hash")
            b.key("ArrowRight")
            b.wait(f"location.hash !== {json.dumps(first)} && document.querySelector('.stepper')?.textContent.includes('2 of')")
            self.assertEqual(b.problems, [])

    def test_searching_in_words_and_stories(self):
        with Browser() as b:
            self.begin(b)
            b.click("#words")
            b.type("BLUE tin")
            b.key("Enter")
            b.wait("document.querySelector('.searching')?.textContent.includes('1 photo, video or paper with')")
            self.assertEqual(b.js("document.querySelectorAll('.tile').length"), 1)
            self.assertEqual(b.problems, [])

    def test_a_pdf_is_shown_and_a_decade_is_no_year(self):
        with Browser() as b:
            self.begin(b)
            self.go(b, "#find/speech")
            b.wait("document.querySelector('.tile')")
            b.click(".tile a, a.tile")
            b.wait("document.querySelector('iframe.pages')?.src.includes('.pdf')")
            self.assertNotIn("show it", b.js("document.querySelector('.item').innerText"))
            self.go(b, "#years")
            self.assertIn("Some year", b.js("document.querySelector('main').innerText"))
            self.assertEqual(b.problems, [])

    def test_a_missing_part_says_so(self):
        there, away = self.home / "viewer" / "data" / "items-0000.js", self.home / "away.js"
        there.rename(away)
        try:
            with Browser() as b:
                self.begin(b)
                self.go(b, "#item/0")
                self.assertIn("items-0000.js is missing", b.js("document.body.innerText"))
                self.assertIn("folder archive, then originals", b.js("document.body.innerText"))
        finally:
            away.rename(there)


if __name__ == "__main__":
    unittest.main()
