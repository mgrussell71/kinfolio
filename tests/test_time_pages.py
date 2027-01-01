"""The chronicle, events, dating and the slideshow, done with a mouse and keys in a real browser."""
import json
import secrets
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

from browser import edge
from rig import ROOT, Rig
from test_ui_flows import Hands

sys.path.insert(0, str(ROOT / "app"))
from kinfolio.core import Archive  # noqa: E402

RULER = "document.getElementById('ruler')"
BARS = f"{RULER}.querySelectorAll('rect.sure, rect.about, rect.guess').length"


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Time(unittest.TestCase):
    def start(self, width=1280, height=860):
        r = Rig(samples=True)
        r.__enter__()
        self.addCleanup(r.__exit__, None, None, None)
        b = Hands(width, height)
        b.__enter__()
        self.addCleanup(b.__exit__, None, None, None)
        b.begin(r)
        return r, b

    def key(self, b, name):
        """Home, End and Page, which browser.py doesn't know."""
        b.js(f"void document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {{ key: '{name}', bubbles: true, cancelable: true }}))")

    def over(self, b, year, last=None):
        """Press a year on the ruler, or drag from one to another."""
        b.wait(BARS)
        at = lambda y: b.js(f"(() => {{ const h = document.getElementById('rulerHand'), r = {RULER}.getBoundingClientRect(), from = +h.getAttribute('aria-valuemin'), to = +h.getAttribute('aria-valuemax') + 1; return [r.x + 20 + ({y} + .5 - from) / (to - from) * (r.width - 40), r.y + 40]; }})()")  # noqa: E731
        b.mouse(*at(year), *at(last or year))

    def test_from_the_decades_down_to_a_day_and_along_the_ruler(self):
        r, b = self.start()
        b.go("#chronicle")
        b.wait("document.querySelector('.t-event')")
        self.assertIn("The wedding of Ida and Marcus", b.js("document.querySelector('.t-thread').textContent"))
        self.assertIn("Nothing from the 1920s yet", b.js("document.querySelector('.t-thread').textContent"))
        b.press("1970s", ".t-stay")
        b.wait("document.querySelector('#page h1')?.textContent === 'The 1970s'")
        b.press("1978", ".t-stay")
        b.wait("document.querySelector('#page h1')?.textContent === '1978' && document.querySelector('.t-story')")
        self.assertIn("The boat leaked", b.js("document.querySelector('.t-story').textContent"))
        b.press("July", ".t-stay")
        b.wait("document.querySelector('#page h1')?.textContent === 'July 1978' && document.querySelectorAll('.t-pics .tile').length === 5")
        self.over(b, 2006)
        b.wait("location.hash === '#time/2006' && document.querySelector('#page h1')?.textContent === '2006'")
        # the ruler with keys
        b.js("void document.getElementById('rulerHand').focus()")
        self.assertEqual(b.js("document.activeElement.getAttribute('aria-valuenow')"), "2006")
        b.key("ArrowLeft")
        self.assertRegex(b.js("document.activeElement.getAttribute('aria-valuetext')"), r"^2005: \d+ item")
        self.key(b, "PageUp")
        self.assertEqual(b.js("document.activeElement.getAttribute('aria-valuenow')"), "1995")
        self.key(b, "Home")
        self.assertEqual(b.js("document.activeElement.getAttribute('aria-valuenow')"), b.js("document.activeElement.getAttribute('aria-valuemin')"))
        self.key(b, "End")
        b.key("Enter")
        b.wait("document.querySelector('#page h1')?.textContent === document.getElementById('rulerHand').getAttribute('aria-valuemax')")
        self.over(b, 1978, 1987)       # over several years: Photos and papers with these
        b.wait("route.name === 'find'")
        self.assertEqual(json.loads(b.js("route.query.f"))["years"], [1978, 1987])
        self.assertEqual(b.problems, [])

    def test_the_chronicle_of_one_person_stays_hers_on_every_step(self):
        r, b = self.start()
        ida = r.ask("find/names", words="Ida Vale", kinds=["person"])["names"][0]["id"]
        b.go("#person/" + ida)
        b.press("Her chronicle")
        b.wait("document.querySelector('#page h1')?.textContent === 'The chronicle of Ida Vale' && document.querySelector('.t-stay a')")
        self.assertNotIn("Hugo Marsh", b.js("document.querySelector('.t-thread').textContent"))
        total = r.ask("time/page", filters={"people": [ida]})["total"]
        b.wait(f"{RULER}.textContent && [...document.querySelectorAll('#page .head .muted')][0].textContent.startsWith('{total} items')")
        b.press("1970s", ".t-stay")
        b.wait("document.querySelector('#page h1')?.textContent === 'The 1970s'")
        b.press("\u2190 Earlier")
        b.wait("document.querySelector('#page h1')?.textContent === 'The 1960s'")
        self.assertEqual(json.loads(b.js("route.query.f")), {"people": [ida]})
        self.over(b, 1978)
        b.wait("route.parts[0] === '1978'")
        self.assertEqual(json.loads(b.js("route.query.f")), {"people": [ida]})
        self.assertEqual(b.problems, [])

    def test_an_event_from_a_time_and_its_page(self):
        r, b = self.start()
        b.go("#time/1987")
        b.press("Make an event of these")
        b.fill("Name", "The long winter")
        b.fill("Where was it?", "Hill farm", enter=True)
        b.fill("What happened", "It snowed for a week.")
        b.press("Make the event")
        b.wait("document.querySelector('#page h1')?.textContent === 'The long winter' && document.querySelectorAll('.t-pics .tile').length > 1")
        made = next(e for e in r.ask("event/list")["events"] if e["name"] == "The long winter")
        self.assertEqual((made["place"]["name"], made["note"], made["count"]), ("Hill farm", "It snowed for a week.", r.ask("find/items", filters={"home": "1987"}, limit=1)["total"]))
        # take one out, by ticking it
        b.press("Choose photos")
        b.click(".t-knot .tick input, .grid .tick input")
        b.press("Take out of The long winter")
        b.wait(f"document.querySelector('#page .lead')?.textContent.includes('{made['count'] - 1} item')")
        b.undo()
        b.wait(f"document.querySelector('#page .lead')?.textContent.includes('{made['count']} items')")
        b.go("#events")
        b.wait("document.querySelectorAll('.t-event').length >= 3")
        self.assertEqual(b.js("[...document.querySelectorAll('.t-stay h2')].map(h => h.textContent).slice(0, 3)"), ["1959", "1978", "1987"])
        b.fill("Find an event", "lake", enter=True)
        b.wait("document.querySelectorAll('.t-event').length === 1")
        self.assertEqual(b.problems, [])

    def test_dating_on_the_ruler_with_one_left_out_and_undone(self):
        r, b = self.start()
        b.go("#dating")
        b.wait("document.querySelector('.t-clues') && document.querySelectorAll('.t-dating .tick input:checked').length > 1")
        stack = r.ask("dating/stacks")["stacks"][0]
        self.assertIn("born", b.js("document.querySelector('.t-dating').textContent"))
        self.over(b, 1931)      # before anybody in it was born
        b.wait("document.querySelector('.t-says').textContent === '1931' && document.querySelector('.t-dating').textContent.includes('That doesn\u2019t fit')")
        self.over(b, 1978)
        b.wait("document.querySelector('.t-says').textContent === '1978' && !document.querySelector('.t-dating').textContent.includes('That doesn\u2019t fit')")
        b.press("Summer")
        b.wait("document.querySelector('.t-says').textContent === 'Summer 1978'")
        b.click(".t-dating .tick input")
        n = stack["count"] - 1
        b.press(f"Date these {n}")
        b.wait(f"document.getElementById('notice').textContent.includes('{n} photos dated')")
        those = r.ask("find/items", filters={"items": stack["choice"]["items"]}, limit=100)["items"]
        self.assertEqual(sorted(i["when"] == "summer 1978" for i in those), [False] + [True] * n)
        b.undo()
        self.assertTrue(all(i["when"] != "summer 1978" for i in r.ask("find/items", filters={"items": stack["choice"]["items"]}, limit=100)["items"]))
        b.wait("document.querySelectorAll('.t-dating .tick input:checked').length > 1")
        b.fill("Or type it", "nonsense")
        b.wait("document.querySelector('.t-dating').textContent.includes('could not read')")
        b.js("void (window.before = document.querySelector('.t-dating'))")
        b.fill("Or type it", "July 1978", enter=True)
        b.wait("document.getElementById('notice').textContent.includes('July 1978')")
        b.wait("!window.before.isConnected && document.querySelector('.t-dating')")       # the next group is drawn just after the notice
        b.press("Skip \u2192")
        b.wait("route.query.skip === '1' && document.querySelector('.t-dating')")
        self.assertEqual([p for p in b.problems if "/api/time/read" not in p], [])       # the date that could not be read

    def test_the_slideshow_plays_a_film_stops_and_goes_back(self):
        r, b = self.start()
        b.js("void prefs.set('showSeconds', '3')")
        film = r.ask("find/items", filters={"types": ["video"]}, limit=20)["items"]
        film = min(film, key=lambda i: i["seconds"] or 99)
        photo = r.ask("find/items", filters={"types": ["photo"], "home": "2006"}, limit=1)["items"][0]
        b.go("#chronicle")
        b.js(f"void (location.hash = '#show?f=' + {json.dumps(quote(json.dumps({'items': [film['sha'], photo['sha']]})))})")
        b.wait("document.querySelector('.t-slide video')", 20)
        self.assertEqual(b.js("getComputedStyle(document.querySelector('.p-show')).colorScheme"), "dark")
        b.wait("document.querySelector('.t-slide:not(.t-gone) > img') || document.body.innerText.includes('To be continued')", (film["seconds"] or 5) + 25)       # to its end, and on by itself
        b.key("ArrowLeft")
        b.key(" ")
        b.wait("document.querySelector('.t-bar button[aria-label=Play]')")
        b.key("Escape")
        b.wait("location.hash === '#chronicle' && document.querySelector('.t-thread')")
        self.assertFalse(b.js(f"{RULER}.classList.contains('t-show')"))
        # all of it: to a year with the ruler, and back over the beginning of a part
        b.press("\u25B6 Play it all")
        b.wait("document.querySelector('.t-bar')?.textContent.includes(' of ')")
        b.key(" ")
        self.over(b, 2006)
        b.wait("document.querySelector('.t-slide:not(.t-gone)')?.textContent.includes('2006')")
        where = b.js("parseInt(document.querySelector('.t-bar .small').textContent)")
        self.assertGreater(where, 10)
        for _ in range(3):
            b.key("ArrowLeft")
            b.js("new Promise(r => setTimeout(r, 300))")
        self.assertLess(b.js("parseInt(document.querySelector('.t-bar .small').textContent)"), where)
        self.assertEqual(b.problems, [])

    def test_the_slideshow_part_by_part_and_its_keys(self):
        r, b = self.start()
        b.js("void prefs.set('showSeconds', '10')")
        b.go("#chronicle")
        b.js("void (location.hash = '#show?part=7')")
        nth, total = "parseInt(document.querySelector('.t-bar .small')?.textContent)", r.ask("show/slides", limit=1)["total"]
        b.wait(f"{nth} === 1")
        b.key(" ")
        seen = []
        for _ in range(200):       # to the end, over all the parts
            b.key("ArrowRight")
            b.js("new Promise(r => setTimeout(r, 60))")
            if b.js("document.body.innerText.includes('To be continued')"):
                break
            seen.append(b.js(nth))
        self.assertEqual(sorted(set(seen)), list(range(1, total + 1)))
        self.assertEqual(seen, sorted(seen))
        for _ in range(12):       # back over the beginning of a part
            b.key("ArrowLeft")
            b.js("new Promise(r => setTimeout(r, 60))")
        self.assertLess(b.js(nth), total - 7)
        # to a year while the next part is still being asked for: what comes too late doesn't get in between
        self.over(b, 1959)
        self.over(b, 2006)
        self.over(b, 1978)
        b.wait("document.querySelector('.t-slide:not(.t-gone)')?.textContent.includes('1978')")
        here, after = b.js(nth), []
        for _ in range(25):
            b.key("ArrowRight")
            b.js("new Promise(r => setTimeout(r, 60))")
            after.append(b.js(nth))
        self.assertEqual(sorted(set([here, *after])), list(range(here, after[-1] + 1)))
        shown = [s["row"]["sha"] for s in r.ask("show/slides", limit=300)["slides"] if "row" in s]
        self.assertIn(shown[after[-1] - 1], b.js("document.querySelector('.t-slide:not(.t-gone)').innerHTML") + shown[after[-1] - 1] * bool(b.js("!!document.querySelector('.t-slide.t-card:not(.t-gone)')")))
        # the keys work also right after the speed was changed
        b.click(".t-bar .seg input[value='6']")
        b.key("Escape")
        b.wait("location.hash === '#chronicle'")
        self.assertEqual(b.problems, [])

    def test_an_event_of_very_many_is_there_when_its_page_opens(self):
        data = Path(tempfile.mkdtemp(prefix="kf-time-"))
        self.addCleanup(shutil.rmtree, data, True)
        with Archive.open(data) as a:
            new = []
            for i in range(1700):
                sha = secrets.token_hex(32)
                new += [{"about": sha, "kind": "item", "key": "m-t", "by": "Import", "value": {"name": f"p{i}.jpg", "folder": "Box", "path": f"originals/x/{sha}.jpg", "size": 1, "type": "photo"}}, {"about": sha, "kind": "date", "value": "1971-05", "by": "Ruth"}]
            a.write(new)
        with Rig(data=data) as r, Hands() as b:
            r.ask("who/set", by="Ruth")
            b.begin(r)
            b.go("#time/1971")
            b.press("Make an event of these")
            b.fill("Name", "A year at sea")
            b.press("Make the event")
            b.wait("document.querySelector('#page h1')?.textContent === 'A year at sea' && document.querySelector('#page .lead').textContent.includes('1,700 items')", 60)
            self.assertEqual([p for p in b.problems if "event/get" in p], [])
            b.undo()
            b.wait("route.name === 'events'", 60)
            self.assertEqual(r.ask("event/list")["total"], 0)
            last = r.ask("many/recent")["changes"][0]["batch"]
            for call, total in (("many/redo", 1), ("many/undo", 0)):       # so large a one is a job
                self.assertEqual(r.finish(r.ask(call, batch=last))["state"], "done")
                self.assertEqual(r.ask("event/list")["total"], total)

    def test_a_narrow_window_has_decades(self):
        r, b = self.start(390, 800)
        for route in ("#chronicle", "#time/1978", "#time/1978-07", "#events", "#event/" + r.ask("event/list")["events"][0]["id"], "#dating", "#time/%3F1965"):
            b.go(route)
            b.wait(BARS)
            b.js("new Promise(r => setTimeout(r, 500))")
            self.assertLessEqual(b.js("document.getElementById('detail').scrollWidth - document.getElementById('detail').clientWidth"), 0, route)
        self.assertLess(b.js(f"{RULER}.querySelectorAll('rect.sure').length"), 4)
        b.go("#chronicle")
        self.over(b, 1974)
        b.wait("route.parts[0] === '197X'")
        self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
