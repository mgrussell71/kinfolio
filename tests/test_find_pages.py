"""Photos and papers and Places as a person uses them: with the keyboard, with undo, in a long list and on a small screen."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tests")]

import browser  # noqa: E402
from kinfolio import outlines  # noqa: E402
from test_find_counts import MapRig, made_up_world  # noqa: E402
from test_ui_flows import Hands  # noqa: E402

browser.KEYS.setdefault("End", (35, ""))
browser.KEYS.setdefault("Home", (36, ""))
AT = "document.activeElement.closest('.tile')?.dataset.sha"


@unittest.skipUnless(browser.edge(), "needs Microsoft Edge")
class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        box = tempfile.TemporaryDirectory(prefix="kf-find-")
        cls.addClassCleanup(box.cleanup)
        outlines.make(made_up_world(Path(box.name) / "in"), Path(box.name) / "out")
        cls.r = cls.enterClassContext(MapRig(samples=True, addons=Path(box.name) / "out"))
        cls.person = cls.r.ask("find/names", words="Marcus", kinds=["person"])["names"][0]

    def setUp(self):
        self.b = self.enterContext(Hands(1480, 900))
        self.b.begin(self.r)

    def tearDown(self):
        self.assertEqual(self.b.problems, [])

    def open_list(self, **filters):
        self.b.go("#find" + (f"?f={quote(json.dumps(filters))}" if filters else ""))
        self.b.wait("document.querySelector('.p-find .tile') && document.querySelector('.p-find .facet') && document.querySelector('.f-key')")

    def held(self, sha):
        return self.r.ask("rack/has", items=[sha])["has"].get(sha, [])

    def test_the_keys_on_and_off_and_undo(self):
        r, b = self.r, self.b
        r.ask("rack/set", number=1, change=None)
        self.open_list()
        shas = [i["sha"] for i in r.ask("find/items", filters={"pairs": False}, limit=60)["items"]]
        free = [n for n, s in enumerate(shas) if not any(x["subject"] == self.person["id"] if "subject" in x else False for x in r.ask("item/get", sha=s)["links"])]
        # an empty key asks what goes on it
        b.js("void document.querySelector('.tile a').focus()")
        b.key("1")
        b.fill("What goes on this key?", "Marcus")
        b.wait("document.activeElement.getAttribute('aria-expanded') === 'true' && document.querySelector('dialog [role=option]')")
        b.key("ArrowDown") if not b.js("document.activeElement.getAttribute('aria-activedescendant')") else None
        b.key("Enter")
        b.wait("!document.querySelector('dialog[open]') && document.querySelector('.f-key:not(.vacant)')")
        self.assertEqual(r.ask("rack/list")["rack"][0]["change"]["key"], self.person["id"] + "/in")
        at = next(n for n in free if not self.held(shas[n]))
        # to a picture with the arrows, then the number
        b.js("void document.querySelector('.tile a').focus()")
        for _ in range(at):
            b.key("ArrowRight")
        b.wait(f"{AT} === '{shas[at]}'")
        self.assertIn("puts its tag on", b.js("document.querySelector('.f-on').textContent"))
        b.key("1")
        b.wait(f"document.querySelector('[data-sha=\"{shas[at]}\"] .f-has')")
        self.assertEqual(self.held(shas[at]), [1])
        self.assertEqual(b.js(AT), shas[at])                       # it doesn't move on by itself
        b.key("1")
        b.wait(f"!document.querySelector('[data-sha=\"{shas[at]}\"] .f-has')")
        self.assertEqual(self.held(shas[at]), [])
        # Ctrl+Z, twice: on again, and off again
        b.key("z", ctrl=True)
        b.wait(f"document.querySelector('[data-sha=\"{shas[at]}\"] .f-has')")
        self.assertEqual(self.held(shas[at]), [1])
        b.key("z", ctrl=True)
        b.wait(f"!document.querySelector('[data-sha=\"{shas[at]}\"] .f-has')")
        self.assertEqual(self.held(shas[at]), [])
        # nothing while somebody types
        b.js("void document.querySelector('.narrowBox input').focus()")
        b.key("1")
        self.assertEqual(b.js("document.activeElement.value"), "1")
        self.assertEqual(self.held(shas[at]), [])

    def test_the_key_for_all_that_is_ticked(self):
        r, b = self.r, self.b
        place = r.ask("thing/new", kind="place", name="Harbour of the test")
        r.ask("rack/set", number=4, change={"kind": "place", "key": place["id"]})
        self.open_list(missing=["place"], pairs=False)
        first = [i["sha"] for i in r.ask("find/items", filters={"missing": ["place"], "pairs": False}, limit=5)["items"]]
        before = r.ask("find/items", filters={"missing": ["place"], "pairs": False}, limit=1)["total"]
        b.js("void document.querySelector('.tile a').focus()")
        b.key(" ")
        b.key("ArrowRight")
        b.key("ArrowRight")
        b.key(" ", shift=True)
        b.wait("document.querySelector('.chooseBar').innerText.includes('3 chosen')")
        b.key("4")
        b.wait("document.querySelectorAll('.f-has').length === 3")
        self.assertEqual({s: self.held(s) for s in first[:3]}, {s: [4] for s in first[:3]})
        # the tiles stay for an undo, still ticked; the total and the counts are new
        b.wait(f"document.querySelector('.chips.active').innerText.includes('{before - 3} items')")
        self.assertIn("3 chosen", b.js("document.querySelector('.chooseBar').innerText"))
        self.assertEqual(len(set(b.js("[...document.querySelectorAll('.tile')].map(t => t.dataset.sha)"))), b.js("document.querySelectorAll('.tile').length"))
        b.press("Undo", "#notice")
        b.wait(f"document.querySelector('.chips.active').innerText.includes('{before} items') && !document.querySelector('.f-has')")
        # all of the filter, then the same key again: the same ones, though none of them fits the filter any more
        b.press(f"All {before}")
        b.key("4")
        b.wait("document.querySelector('.chips.active').innerText.startsWith('0 items')")
        self.assertEqual(r.ask("find/items", filters={"places": [place["id"]]}, limit=1)["total"], before)
        b.key("4")
        b.wait(f"document.querySelector('.chips.active').innerText.startsWith('{before} items')")
        self.assertEqual(r.ask("find/items", filters={"places": [place["id"]]}, limit=1)["total"], 0)
        r.ask("many/undo", batch=place["batch"])

    def test_another_answer_is_not_replaced_without_asking(self):
        r, b = self.r, self.b
        one = r.ask("find/items", filters={"pairs": False}, limit=1)["items"][0]
        said = r.ask("many/apply", items=[one["sha"]], changes=[{"kind": "date", "value": "1950"}], label="1950", different="replace")
        r.ask("rack/set", number=5, change={"kind": "date", "value": "summer 1978"})
        self.open_list(items=[one["sha"]])
        b.js("void document.querySelector('.tile a').focus()")
        b.key("5")
        b.wait("document.getElementById('notice').innerText.includes('another answer')")
        self.assertIn("1950", r.ask("item/get", sha=one["sha"])["when"])
        b.press("Change that too", "#notice")
        b.wait("document.querySelector('.tile .cap').innerText.includes('1978')")
        self.assertIn("1978", r.ask("item/get", sha=one["sha"])["when"])
        b.press("Undo", "#notice")
        b.wait("document.querySelector('.tile .cap').innerText.includes('1950')")
        r.ask("many/undo", batch=said["batch"])
        r.ask("rack/set", number=5, change=None)

    def test_the_choices_keep_the_keyboard(self):
        b = self.b
        self.open_list()
        b.js("void [...document.querySelectorAll('.facet')].find(x => x.textContent.startsWith('Videos')).querySelector('input').focus()")
        n = int(b.js("document.activeElement.closest('.facet').querySelector('.n').textContent"))
        b.key(" ")
        b.wait(f"document.querySelector('.chips.active').innerText.includes('{n} item') && document.activeElement.checked && document.activeElement.closest('.facet').textContent.startsWith('Videos')")
        b.key(" ")
        b.wait("!document.querySelector('.chips.active .chip') && document.activeElement.closest('.facet')?.textContent.startsWith('Videos')")
        b.js("document.activeElement.blur()")
        b.key("/")
        b.wait("document.activeElement.getAttribute('aria-label') === 'Words'")
        # one of many people, by a few letters
        b.fill("Find in people", "nad")
        b.wait("document.querySelectorAll('section[aria-label=People] .facet').length === 1")
        b.key("Enter")
        b.wait("document.querySelector('.chips.active').innerText.includes('Nadia Okoye')")

    def test_jumping_and_walking(self):
        r, b = self.r, self.b
        rows = [i["sha"] for i in r.ask("find/items", limit=500)["items"]]
        self.assertGreater(len(rows), 60)
        self.open_list(status="", types=["photo", "video", "document", "sound"])
        b.wait("document.querySelector('.f-jump')")
        marks = r.ask("find/marks", filters={"types": ["photo", "video", "document", "sound"]})["marks"]
        m = [x for x in marks if x["offset"] > 20][0]
        b.js(f"void (() => {{ const s = document.querySelector('.f-jump'); s.value = '{m['offset']}'; s.dispatchEvent(new Event('change')); }})()")
        b.wait(f"document.querySelector('.tile')?.dataset.sha === '{rows[m['offset']]}' && {AT} === '{rows[m['offset']]}'")
        b.key("ArrowLeft")                          # what is before it comes when somebody goes there
        b.wait(f"{AT} === '{rows[m['offset'] - 1]}'")
        b.key("End")
        b.wait(f"{AT} === '{rows[-1]}'")
        b.key("Enter")
        b.wait(f"route.name === 'item' && document.querySelector('.itemBar')?.innerText.includes('{len(rows)} of {len(rows)}')")
        for n in range(2, 5):
            b.key("ArrowLeft")
            b.wait(f"location.hash === '#item/{rows[-n]}' && document.querySelector('.itemBar')?.innerText.includes('{len(rows) - n + 1} of')")
        b.click(".itemBar a")                       # back: the list opens where one was, with that picture in focus
        b.wait(f"route.name === 'find' && {AT} === '{rows[-4]}'")
        b.key("Home")
        b.wait(f"{AT} === '{rows[0]}'")

    def test_the_keys_on_the_page_of_one_picture(self):
        r, b = self.r, self.b
        r.ask("rack/set", number=1, change={"kind": "person", "key": self.person["id"] + "/about"})
        self.open_list()
        sha = b.js("document.querySelector('.tile').dataset.sha")
        b.js("void document.querySelector('.tile a').click()")
        b.wait("route.name === 'item' && document.querySelector('.f-key:not(.vacant)')")
        b.key("1")
        b.wait("document.querySelector('.f-key.on')")
        self.assertEqual(self.held(sha), [1])
        b.key("z", ctrl=True)
        b.wait("!document.querySelector('.f-key.on')")
        self.assertEqual(self.held(sha), [])
        b.wait("document.querySelector('#page a[href^=\"#time/1948\"]')")      # from a photo to its days

    def test_undo_reaches_back_to_the_picture_before(self):
        r, b = self.r, self.b
        r.ask("rack/set", number=1, change={"kind": "person", "key": self.person["id"] + "/about"})
        self.open_list()
        first = b.js("document.querySelector('.tile').dataset.sha")
        b.js("void document.querySelector('.tile a').click()")
        b.wait("route.name === 'item' && document.querySelector('.f-key:not(.vacant)')")
        b.key("1")
        b.wait("document.querySelector('.f-key.on')")
        b.key("ArrowRight")
        b.wait(f"location.hash !== '#item/{first}' && document.querySelector('.itemBar')?.innerText.includes('2 of') && document.querySelector('.f-key:not(.vacant)')")
        b.key("z", ctrl=True)
        b.wait("document.querySelector('#notice').innerText.includes('Undone')")
        self.assertEqual(self.held(first), [])
        # and the notice, on another page: that page shows what is there now
        place = r.ask("places/map")["places"][0]
        r.ask("rack/set", number=2, change={"kind": "place", "key": place["id"]})
        self.open_list(missing=["place"], pairs=False)
        b.js("void document.querySelector('.tile a').focus()")
        b.key("2")
        b.wait("document.querySelector('#notice').innerText.includes(' on 1 item')")
        b.go("#place/" + place["id"])
        b.wait(f"document.querySelector('#page .head')?.innerText.includes('{place['count'] + 1} item')")
        b.press("Undo", "#notice")
        b.wait(f"document.querySelector('#page .head')?.innerText.includes('{place['count']} item')")

    def test_a_date_by_key_hides_nothing_further_on(self):
        r, b = self.r, self.b
        r.ask("rack/set", number=6, change={"kind": "date", "value": "2024-05-01"})
        kinds = {"types": ["photo", "video", "document", "sound"]}
        rows = [i["sha"] for i in r.ask("find/items", filters=kinds, limit=500)["items"]]
        self.open_list(**kinds)
        b.wait("document.querySelectorAll('.tile').length >= 60")
        shown = b.js("document.querySelectorAll('.tile').length")
        if shown >= len(rows):
            self.skipTest("everything was loaded at once")
        b.js("void document.querySelector('.tile a').focus()")
        b.key(" ")
        for _ in range(9):
            b.key("ArrowRight")
        b.key(" ", shift=True)
        b.wait("document.querySelector('.chooseBar').innerText.includes('10 chosen')")
        b.key("6")
        b.wait("document.querySelector('#notice').innerText.includes(' on ')")
        if b.js("[...document.querySelectorAll('#notice button')].some(x => x.textContent === 'Change that too')"):
            b.press("Change that too", "#notice")
            b.wait("![...document.querySelectorAll('#notice button')].some(x => x.textContent === 'Change that too')")
        b.wait("document.querySelector('.tile .cap').innerText.includes('2024')")
        b.js("(async () => { for (let n = 0; n < 40 && document.querySelector('.gridEnd:last-child button'); n++) { document.querySelector('.gridEnd:last-child').scrollIntoView(); await new Promise(r => setTimeout(r, 150)); } })()")
        there = b.js("[...document.querySelectorAll('.tile')].map(t => t.dataset.sha)")
        self.assertEqual(sorted(there), sorted(rows))
        b.press("Undo", "#notice")
        b.wait("!document.querySelector('.tile .cap').innerText.includes('2024')")
        r.ask("rack/set", number=6, change=None)

    def test_closer_never_leaves_an_empty_map(self):
        b = self.b
        b.go("#places")
        b.wait("document.querySelector('.f-dot[transform]:not(.hidden)')")
        inside = """(() => { const m = document.querySelector('.f-map').getBoundingClientRect(); return [...document.querySelectorAll('.f-dot:not(.hidden) circle:not(.hit)')].some(c => { const r = c.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2; return x > m.left && x < m.right && y > m.top && y < m.bottom; }); })()"""
        for _ in range(16):
            b.js("void document.querySelector('.f-zoom button').click()")
            b.js("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            self.assertTrue(b.js(inside))

    def test_places_with_the_keyboard(self):
        r, b = self.r, self.b
        b.go("#places")
        b.wait("document.querySelectorAll('.f-names li').length > 0 && document.querySelector('.f-map .f-dot[transform]')")
        self.assertIn("Natural Earth", b.js("document.querySelector('.f-credit').textContent"))
        where = "document.querySelector('.f-dot:not(.hidden)').getAttribute('transform')"
        b.js("void document.querySelector('.f-map').focus()")
        before = b.js(f"(async () => {{ let was, now = {where}; do {{ was = now; await new Promise(r => setTimeout(r, 400)); now = {where}; }} while (was !== now); return now; }})()")      # once the page has its size
        b.key("ArrowRight")
        b.wait(f"{where} !== '{before}'")
        b.key("0")
        b.wait(f"{where} === '{before}'")
        scale = b.js("document.querySelector('.f-scale').innerText")
        for _ in range(4):
            b.key("+")
        b.wait(f"document.querySelector('.f-scale').innerText !== '{scale}'")
        # the names: a few letters, and Enter
        name = r.ask("places/map")["places"][0]["name"]
        b.fill("Find a place", name[:4], enter=False)
        b.wait("document.querySelectorAll('.f-names li').length === 1 && document.querySelector('.f-dot.faint')")
        b.key("Enter")
        b.wait(f"route.name === 'place' && document.querySelector('#page h1')?.textContent === {json.dumps(name)} && document.querySelector('.f-map .f-reach')")

    def test_a_position_by_the_cross_and_undo(self):
        r, b = self.r, self.b
        place = r.ask("thing/new", kind="place", name="Not found yet")
        b.go("#place/" + place["id"])
        b.press("Put it on the map")
        b.wait("document.querySelector('dialog .f-map .f-cross')")
        b.js("void document.querySelector('dialog .f-map').focus()")
        for key in ("+", "+", "ArrowRight", "ArrowUp"):
            b.key(key)
        b.js("new Promise(r => setTimeout(r, 200))")
        b.press("It is here")
        b.wait("document.querySelector('#page .f-map .f-dot.now')")
        self.assertIsNotNone(r.ask("thing/get", id=place["id"])["position"])
        b.press("Undo", "#notice")
        b.wait("!document.querySelector('#page .f-map')")
        self.assertIsNone(r.ask("thing/get", id=place["id"])["position"])
        r.ask("many/undo", batch=place["batch"])

    def test_a_spot_gets_a_name(self):
        r, b = self.r, self.b
        lake = r.ask("places/map")["places"][0]           # a place that isn't there any more leaves a spot
        r.ask("many/apply", filters={"places": [lake["id"]]}, changes=[{"kind": "place", "key": lake["id"], "no": True}], label="x", different="replace")
        r.ask("thing/say", id=lake["id"], kind="position", value=None, replace=True)
        spots = r.ask("places/map")["spots"]
        self.assertTrue(spots)
        b.go("#places")
        b.press("Give it a name")
        b.fill("Name of this place", "Spot of the test")
        b.wait("document.querySelector('dialog [role=option]')")
        b.js("void [...document.querySelectorAll('dialog [role=option]')].at(-1).dispatchEvent(new MouseEvent('mousedown', {bubbles: true, cancelable: true}))")
        b.js("void [...document.querySelectorAll('dialog [role=option]')].at(-1)?.click()")
        b.wait("document.querySelector('.f-names')?.innerText.includes('Spot of the test')")
        self.assertEqual(len(r.ask("places/map")["spots"]), len(spots) - 1)
        b.press("Undo", "#notice")
        b.wait("!document.querySelector('.f-names')?.innerText.includes('Spot of the test')")

    def test_a_small_screen(self):
        b = self.enterContext(Hands(390, 800))
        b.begin(self.r)
        place = self.r.ask("places/map")["places"][0]["id"]
        for route in ("#find", "#places", "#place/" + place, "#albums"):
            b.go(route)
            b.js("new Promise(r => setTimeout(r, 600))")
            self.assertLessEqual(b.js("document.documentElement.scrollWidth"), 390, route)
            self.assertLessEqual(b.js("document.querySelector('#page').scrollWidth - document.querySelector('#page').clientWidth"), 1, route)
        b.go("#find")
        b.wait("document.querySelector('.f-rack')")
        self.assertFalse(b.js("document.querySelector('.f-rack').open || document.querySelector('.narrowBox').open"))
        self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
