"""Moving around in the drawn tree with a real mouse: presses reach the right person, nothing is lost out of sight, and Back shows what was there."""
import json
import time
import unittest

from browser import edge
from rig import Rig
from test_ui_flows import Hands

LOOK = """(() => { const v = document.querySelector('.treeView').getBoundingClientRect(), n = (c) => c && c.querySelector('.name')?.textContent, m = document.querySelector('.world').style.transform.match(/-?[\\d.]+/g).map(Number);
  const cards = Object.fromEntries([...document.querySelectorAll('.kinSpot')].map((c) => { const r = c.getBoundingClientRect(); return [n(c), [Math.round(r.x + r.width / 2), Math.round(r.y + r.height / 2), r.right > v.left && r.left < v.right && r.bottom > v.top && r.top < v.bottom]]; }));
  return { focus: n(document.querySelector('.kinSpot.focus')), k: m[2], cards, panel: document.querySelector('.sheet:not(.hidden) h2')?.textContent || null, tiny: document.querySelector('.treeView').classList.contains('tiny'),
    back: document.getElementById('back').title, steps: navigation.currentEntry.index, view: [v.left, v.top, v.right, v.bottom] }; })()"""


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Moving(unittest.TestCase):
    def setUp(self):
        self.rig = self.enterContext(Rig(samples=True))
        self.b = self.enterContext(Hands())
        self.b.begin(self.rig)
        self.b.wait("document.querySelector('.kinSpot.focus')")
        self.look()

    def tearDown(self):
        self.assertEqual(self.b.problems, [])

    def look(self):
        """Once everything stands still."""
        self.b.js("new Promise(r => setTimeout(r, 650))")
        return self.b.js(LOOK)

    def at(self, name):
        return self.b.js(LOOK)["cards"][name][:2]

    def hit(self, name):
        x, y = self.at(name)
        self.b.mouse(x, y, x, y)
        return self.look()

    def small(self, name, cls):
        self.b.press_found(f"[...document.querySelectorAll('.kinSpot')].find(c => c.querySelector('.name').textContent === {json.dumps(name)}).querySelector('.more.{cls}')")
        return self.look()

    def back(self):
        self.b.js("void history.back()")
        return self.look()

    def same(self, one, two):
        """The same people at the same places, as large as before."""
        self.assertEqual(one["cards"].keys(), two["cards"].keys())
        self.assertAlmostEqual(one["k"], two["k"], 3)
        for name, (x, y, _) in one["cards"].items():
            self.assertLess(abs(x - two["cards"][name][0]) + abs(y - two["cards"][name][1]), 4, name)

    def person(self, name):
        return self.rig.ask("tree/list", words=name)["people"][0]["id"]

    def test_aunts_stand_beside_their_own_sister(self):
        self.b.js("void prefs.set('treeWide', 1)")
        self.b.go(f"#tree/{self.person('Iris Marsh')}")
        self.b.wait("document.querySelector('.kinSpot.focus .name').textContent === 'Iris Marsh'")
        cards = self.look()["cards"]
        self.assertNotIn("Ambrose Vale", cards, "their parents are above the top row")
        row = sorted((n for n in ("Theo Marsh", "Marcus Marsh", "Ida Vale", "Walter Vale", "Rosalind Vale")), key=lambda n: cards[n][0])
        self.assertEqual(row, ["Theo Marsh", "Marcus Marsh", "Ida Vale", "Walter Vale", "Rosalind Vale"])
        t = self.rig.ask("tree/around", person=self.person("Iris Marsh"), wide=True)
        name = {p["id"]: p["name"] for p in t["people"]}
        self.assertEqual({frozenset((name[s["a"]], name[s["b"]])) for s in t["siblings"]}, {frozenset(x) for x in (("Theo Marsh", "Marcus Marsh"), ("Ida Vale", "Walter Vale"), ("Walter Vale", "Rosalind Vale"))})

    def test_a_double_click_is_one_step(self):
        before = self.look()["steps"]
        x, y = self.at("Ida Vale")
        self.b.mouse(x, y, x, y)
        time.sleep(.08)
        self.b.mouse(x, y, x, y)
        now = self.look()
        self.assertEqual((now["focus"], now["steps"]), ("Ida Vale", before + 1))

    def test_let_go_beside_the_drawing(self):
        l, t, r, b = self.look()["view"]
        move = lambda kind, x, y, **how: self.b.say("Input.dispatchMouseEvent", type=kind, x=x, y=y, **how)  # noqa: E731
        move("mouseMoved", l + 300, t + 2)
        move("mousePressed", l + 300, t + 2, button="left", clickCount=1)
        move("mouseMoved", l + 300, t - 60, button="left", buttons=1)       # straight out: the drawing never heard of a drag
        move("mouseReleased", l + 300, t - 60, button="left", clickCount=1)
        before = self.look()
        for x in (300, 500, 700):
            self.b.say("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=t + 300)
        self.same(before, self.look())

    def test_far_out_and_out_of_sight(self):
        x, y = self.at("Ida Vale")
        self.b.say("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=3000)
        self.assertTrue(self.look()["tiny"])
        now = self.hit("Ida Vale")
        self.assertEqual((now["focus"], now["tiny"]), ("Ida Vale", False))
        self.assertGreater(now["k"], .6)
        l, t, r, b = now["view"]
        for _ in range(4):
            self.b.mouse(l + 10, b - 10, r - 10, t + 10)
        self.assertTrue(any(seen for *_, seen in self.look()["cards"].values()))

    def test_back_shows_what_was_there(self):
        self.hit("Ida Vale")
        self.small("Marcus Marsh", "up")
        l, t, r, b = self.look()["view"]
        self.b.mouse(l + 20, b - 20, l + 90, b - 60)
        before = self.look()
        self.hit("Marcus Marsh")
        self.assertEqual(self.look()["back"], "Back to Ida Vale\u2019s family tree")
        self.same(before, self.back())
        self.b.press("Close", ".sheet")
        closed = self.look()
        self.assertIsNone(closed["panel"])
        self.same(before, closed)
        self.b.go("#stories")
        again = self.back()
        self.same(before, again)
        self.assertIsNone(again["panel"])
        focus = again["cards"]["Ida Vale"][:2]
        self.b.press("Aunts and uncles")
        wide = self.look()
        self.assertEqual(wide["cards"]["Ida Vale"][:2], focus)
        self.assertEqual(self.b.js("document.activeElement.type"), "checkbox")

    def test_the_small_buttons_open_only_this_persons_relatives(self):
        self.b.go(f"#tree/{self.person('Iris Marsh')}")
        self.b.wait("document.querySelector('.kinSpot.focus .name').textContent === 'Iris Marsh'")
        before = self.look()
        opened = self.small("Ida Vale", "up")
        self.assertEqual(opened["cards"].keys() - before["cards"].keys(), {"Ambrose Vale", "Clementine Quill"})
        self.assertEqual((opened["focus"], opened["steps"]), ("Iris Marsh", before["steps"]))
        self.assertTrue(all(opened["cards"][n][2] for n in ("Ida Vale", "Ambrose Vale", "Clementine Quill")))
        more = self.small("Ida Vale", "beside")
        self.assertEqual(more["cards"].keys() - opened["cards"].keys(), {"Walter Vale", "Rosalind Vale"})
        kids = self.small("Walter Vale", "down")
        self.assertEqual(kids["cards"].keys() - more["cards"].keys(), {"Samuel Vale", "Lydia Vale"})
        places = [tuple(c[:2]) for c in kids["cards"].values()]
        self.assertEqual(len(places), len(set(places)))
        self.hit("Ida Vale")
        self.same(kids, self.back())
        self.b.press("Only the nearest")
        self.assertEqual(self.look()["cards"].keys(), before["cards"].keys())

    def test_a_new_relative_comes_into_view(self):
        self.b.say("Emulation.setDeviceMetricsOverride", width=1280, height=620, deviceScaleFactor=1, mobile=False)
        self.b.go(f"#tree/{self.person('Petra Marsh')}")
        self.b.wait("document.querySelector('.kinSpot.focus .name').textContent === 'Petra Marsh'")
        self.look()
        self.b.press("Child", ".sheet")
        self.b.fill("Name", "Zebulon Quince", enter=True)
        self.b.press("Add")
        self.b.wait("!document.querySelector('dialog[open]') && [...document.querySelectorAll('.kinSpot .name')].some(n => n.textContent === 'Zebulon Quince')")
        self.look()
        self.assertTrue(self.b.js("(() => { const v = document.querySelector('.treeView').getBoundingClientRect(), c = [...document.querySelectorAll('.kinSpot')].find(c => c.textContent.includes('Zebulon Quince')).getBoundingClientRect();"
                                  " return c.top >= v.top && c.bottom <= v.bottom && c.left >= v.left && c.right <= v.right; })()"))

    def test_you_are_like_everybody(self):
        start = self.look()
        self.assertEqual((start["focus"], start["panel"]), ("Elena Marsh", "Elena Marsh"))
        self.b.press("Close", ".sheet")
        self.look()
        self.assertEqual((self.hit("Elena Marsh")["panel"], self.look()["steps"]), ("Elena Marsh", start["steps"]), "the panel opens again, and that is no step")
        self.hit("Ida Vale")
        self.b.press("Back to you")
        now = self.look()
        self.assertEqual((now["focus"], now["panel"]), ("Elena Marsh", "Elena Marsh"))
        self.b.go("#tree/p-aaaaaaaaaaaaaaaa")
        self.b.press("Go to the family tree")
        self.b.wait("document.querySelector('.kinSpot.focus')")
        self.assertEqual(len(self.b.problems), 1, "the answer that this person isn't there")
        self.b.problems.clear()

    def test_the_whole_family_stays(self):
        self.b.press("The whole family")
        self.look()
        self.b.press("Find me")
        before = self.look()
        now = self.hit("Ida Vale")
        self.assertEqual((now["panel"], now["focus"], now["steps"], now["cards"].keys()), ("Ida Vale", "Elena Marsh", before["steps"], before["cards"].keys()))
        self.b.press("The tree around her")
        self.assertEqual(self.look()["focus"], "Ida Vale")
        again = self.back()
        self.same(now, again)
        self.assertEqual(again["panel"], "Ida Vale")


if __name__ == "__main__":
    unittest.main()
