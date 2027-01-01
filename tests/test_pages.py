"""Every page opens in Edge, in light and dark, without a complaint in its console. The files in PAGES are looked at too."""
import re
import unittest

from browser import Browser, edge
from rig import ROOT, Rig

NAMES = sorted({n for f in (ROOT / "app" / "ui").glob("page-*.js") for n in re.findall(r"^\s*page\('([a-z]+)'", f.read_text("utf-8"), re.M)})


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Pages(unittest.TestCase):
    def look(self, samples, dark=False, width=1280):
        with Rig(samples=samples) as r, Browser(width, dark=dark) as b:
            b.open(r.address)
            b.wait("live.now.state === 'ready' && route.name === 'home'")
            self.assertTrue(b.js("tourAt < 0"), "the tour never opens by itself")
            b.js("void startTour()")
            steps = b.js("TOUR.length")
            for i in range(steps):
                b.wait(f"tourAt === {i} && tourAreas().length > 0")        # every step points at something
                b.key("Enter")      # Next has the focus; the card itself moves while the page behind it fills
            person = r.ask("tree/around")["focus"]
            items = r.ask("find/items", limit=1)["items"]
            first = {kind: next((t["id"] for t in r.ask("thing/list", kind=kind)["things"]), None) for kind in ("place", "event", "group")}
            for name in NAMES:
                part = {"person": person, "item": items and items[0]["sha"], "place": first["place"], "event": first["event"], "album": first["group"], "time": "1978"}.get(name, "")
                if part is None or part == []:
                    continue
                b.js(f"void (location.hash = '#{name}{'/' + part if part else ''}')")
                b.wait(f"route.name === '{name}' && (name => name === 'settings' || document.querySelector('#page h1'))('{name}')")
                self.assertTrue(b.js("document.getElementById('banner').classList.contains('hidden')"), f"{name}: {b.js('document.getElementById(`bannerText`).textContent')}")
                self.assertLessEqual(b.js("document.documentElement.scrollWidth - innerWidth"), 0, f"{name} is too wide")
                self.assertLessEqual(b.js("document.getElementById('detail').scrollWidth - document.getElementById('detail').clientWidth"), 0, f"{name} can be pushed sideways")
                self.assertEqual(b.js("""[...document.querySelectorAll('#page button, #page a, #page input, #page select, #page textarea')].filter(e => e.getClientRects().length
                    && !(e.textContent.trim() || e.getAttribute('aria-label') || e.title || e.closest('label')?.textContent.trim() || [...e.querySelectorAll('img')].some(i => i.alt))).map(e => e.outerHTML.slice(0, 120))"""), [], f"{name}: something without a name for a screen reader")
            self.assertEqual(b.problems, [])

    def test_with_a_family(self):
        self.look(True)

    def test_narrow(self):
        self.look(True, dark=True, width=390)

    def test_parts_of_pages(self):
        with Rig(samples=True) as r, Browser(390) as b:
            b.open(r.address)
            b.wait("live.now.state === 'ready'")
            b.js("void endTour()")
            person, group = r.ask("tree/around")["focus"], r.ask("groups/offers")["groups"][0]["key"]
            for route in (*(f"person/{person}/{part}" for part in ("photos", "writings", "stories", "places", "with", "undated")), "faces/check", "review/date", "review/settle", "events", "albums", "chronicle", "time/196X", "dating", "show", f"groups/{group.replace('/', '%2F').replace('|', '%7C').replace(' ', '%20')}"):
                b.js(f"void (location.hash = '#{route}')")
                b.wait(f"location.hash === '#{route}' && document.querySelector('#page h1')")
                b.js("new Promise(r => setTimeout(r, 300))")
                self.assertTrue(b.js("document.getElementById('banner').classList.contains('hidden')"), f"{route}: {b.js('document.getElementById(`bannerText`).textContent')}")
                self.assertLessEqual(b.js("document.getElementById('detail').scrollWidth - document.getElementById('detail').clientWidth"), 0, route)
            self.assertEqual(b.problems, [])

    def test_the_tour_with_a_mouse(self):
        with Rig(samples=True) as r, Browser() as b:
            b.open(r.address)
            b.wait("live.now.state === 'ready'")
            b.click("#help")
            for i in range(b.js("TOUR.length")):
                b.wait(f"tourAt === {i}")
                b.js("new Promise(r => setTimeout(r, 700))")
                b.click("#tourNext")
            b.wait("tourAt < 0")
            self.assertEqual(b.problems, [])

    def test_empty_and_dark(self):
        self.look(False, dark=True)


if __name__ == "__main__":
    unittest.main()
