"""The frame: the menu, wide and narrow, and who is using KinFolio."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from browser import Browser, edge
from rig import ROOT, Rig

from kinfolio import homes, web
from kinfolio.core import Archive, CoreError

INDEX = (ROOT / "app" / "ui" / "index.html").read_text("utf-8")
MENU = re.findall(r'class="place" href="#([a-z]+)"', INDEX)


class Files(unittest.TestCase):
    def test_every_script_and_style_is_there_and_loaded(self):
        ui = ROOT / "app" / "ui"
        self.assertEqual(set(re.findall(r'<script src="([^"]+)"', INDEX)), {f.name for f in ui.glob("*.js")})
        self.assertEqual(set(re.findall(r'stylesheet" href="([^"]+)"', INDEX)), {f.name for f in ui.glob("*.css")})


class WhoUsesIt(unittest.TestCase):
    def test_on_this_pc_and_not_on_the_drive(self):
        with tempfile.TemporaryDirectory(prefix="kf-who-") as folder:
            drive, pc = Path(folder) / "drive", Path(folder) / "pc"
            drive.mkdir()
            old = web.Settings(drive)
            old.set(by="Ruth", me="p-aaaaaaaaaaaaaaaa", known=[{"by": "Ruth", "me": "p-aaaaaaaaaaaaaaaa"}], rack=[1])
            who = web.Who(pc)
            who.open("c-one", old)
            self.assertEqual((who.get("by"), web.Settings(drive).get("by"), web.Settings(drive).get("rack")), ("Ruth", None, [1]), "what was on the drive moved here")
            who.set(by=None, me=None, looking=True)
            other = web.Who(pc)
            other.open("c-two", web.Settings(drive))
            self.assertEqual(other.now, {}, "another archive on this PC: a first visit")
            other.set(by="Omar")
            again = web.Who(pc)
            again.open("c-one", web.Settings(drive))
            self.assertEqual((again.get("by"), again.get("looking")), (None, True))
            (pc / "who.json").write_text("[broken", "utf-8")
            again.open("c-one", web.Settings(drive))
            self.assertEqual(again.now, {})


class Homes(unittest.TestCase):
    """The filter `home`: where a date lives. The parts of a page add up to its total."""

    def test_the_rule_in_sql_and_in_python_is_the_same(self):
        dates = ("1978-07-14", "1978-07", "1978-22", "1978", "1978-11/1979-02", "1978-03/1979-02", "197X", "19XX", "../1950", "1978/1984", None)
        lives = ("1978-07-14", "1978-07", "1978", "1978", "1978", "197X", "197X", "wide", "wide", "wide", "undated")
        with tempfile.TemporaryDirectory(prefix="kf-homes-", ignore_cleanup_errors=True) as folder, Archive.open(Path(folder)) as a:
            from kinfolio.core import edtf, importer, jobs
            source = Path(folder) / "from"
            source.mkdir()
            for i, _ in enumerate(dates):
                (source / f"{i:02}.txt").write_text(f"note {i}", "utf-8")
            jobs.Job().run(importer.add_folder, a, source, by="Ruth", then=())
            items = dict(a.db.execute("SELECT name, sha FROM items").fetchall())
            for i, date in enumerate(dates):
                if date:
                    a.say(items[f"{i:02}.txt"], "date", date, by="Ruth")
            for i, (date, home) in enumerate(zip(dates, lives, strict=True)):
                first, last, _ = edtf.span(date) if date else (None, None, None)
                self.assertEqual(homes.of(first, last), home, date)
                self.assertIn(items[f"{i:02}.txt"], homes.shas(a, {"home": home}), date)
            count = {at: homes.find(a, {"home": at})["total"] for at in ("", "197X", "=197X", "1978", "=1978", "1978-07", "=1978-07", "1978-07-14", "wide", "undated", "?1978")}
            self.assertEqual(count, {"": 11, "197X": 7, "=197X": 2, "1978": 5, "=1978": 3, "1978-07": 2, "=1978-07": 1, "1978-07-14": 1, "wide": 3, "undated": 1, "?1978": 4})
            self.assertEqual(count["197X"] + count["wide"] + count["undated"], count[""])
            self.assertEqual(sorted(homes.plain(a, {"home": "1978"})["items"]), sorted(homes.shas(a, {"home": "1978"})))
            for wrong in ("1978-13", "x", "=", 5, "span:1"):
                with self.assertRaises(CoreError):
                    homes.shas(a, {"home": wrong})


class Lists(unittest.TestCase):
    def test_a_page_of_the_chronicle_as_a_choice_but_not_as_an_album_that_fills_itself(self):
        with Rig(samples=True) as r:
            some = r.ask("find/items", filters={"home": "1978"})
            self.assertGreater(some["total"], 0)
            self.assertEqual(r.ask("find/facets", filters={"home": "1978"}, which=["type"])["total"], some["total"])
            self.assertEqual(r.ask("many/plan", filters={"home": "1978"}, changes=[{"kind": "title", "value": "x"}])["items"], some["total"])
            with self.assertRaisesRegex(Exception, "chronicle"):
                r.ask("groups/save", name="No", rule={"home": "1978"})
            self.assertGreater(len(r.ask("parts/list")["parts"]), 6)
            self.assertTrue(r.ask("who/set", looking=True)["looking"])
            now = r.ask("status")
            self.assertEqual((now["by"], now["looking"], now["missing"]), (None, True, []))


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Menu(unittest.TestCase):
    def go(self, b, route, to):
        b.js(f"void (location.hash = {json.dumps(route)})")
        b.wait(f"location.hash === {json.dumps(to)} && document.querySelector('#page h1')")

    def test_wide(self):
        with Rig(samples=True) as r, Browser(1200) as b:
            b.open(r.address)
            b.wait("live.now.state === 'ready' && route.name === 'home' && document.querySelector('#toDate').textContent")
            self.assertEqual(MENU, "tree chronicle events places stories photos find add faces dating review drives".split())
            self.assertFalse(b.js("document.getElementById('menuButton').getClientRects().length"))
            self.assertEqual(b.js("new Set([...document.querySelectorAll('a.place')].map(a => Math.round(a.getBoundingClientRect().top))).size"), 1, "one row")
            for name in MENU:
                b.click(f'a.place[href="#{name}"]')
                b.wait(f"route.name === '{name}' && document.querySelector('#page h1')")
                self.assertEqual(b.js("[...document.querySelectorAll('[aria-current=page]')].filter(e => e.closest('#rail, .topbar')).map(e => e.getAttribute('href') || '').join()"), f"#{name}")
            place, event = (r.ask("thing/list", kind=k)["things"][0]["id"] for k in ("place", "event"))
            self.go(b, f"#place/{place}", f"#place/{place}")
            self.assertEqual(b.js("document.querySelector('a.place[aria-current]').getAttribute('href')"), "#places")
            self.go(b, f"#event/{event}", f"#event/{event}")
            self.assertEqual(b.js(f"address('thing', ['{event}']) + address('things', ['group'])"), f"#event/{event}#albums")
            b.click("#home")
            b.wait("route.name === 'home'")
            self.assertEqual(b.problems, [])

    def test_narrow(self):
        with Rig(samples=True) as r, Browser(390) as b:
            b.open(r.address)
            b.wait("live.now.state === 'ready'")
            shut = "!document.querySelector('#places').getClientRects().length && document.querySelector('#menuButton').getAttribute('aria-expanded') === 'false'"
            self.assertTrue(b.js(shut))
            b.click("#menuButton")
            b.wait("document.querySelector('#places').getClientRects().length && document.activeElement.matches('a.place')")
            self.assertEqual(b.js("[...document.querySelectorAll('a.place')].filter(a => { const r = a.getBoundingClientRect(); return r.left < 0 || r.right > innerWidth || r.height < 34; }).length"), 0)
            b.key("Escape")
            b.wait(shut + " && document.activeElement.id === 'menuButton'")
            b.click("#menuButton")
            b.wait("document.querySelector('#places').getClientRects().length")
            b.click('a.place[href="#places"]')
            b.wait("route.name === 'places' && document.querySelector('#page h1') && document.getElementById('menuName').textContent === 'Places' && " + shut)
            b.click("#menuButton")
            b.click("#goto input")
            b.wait(shut)
            self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
