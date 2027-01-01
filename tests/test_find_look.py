"""Photos and papers: the large search field, the passages, the years on the ruler, and pictures in even rows."""
import unittest

import browser
from rig import Rig
from test_ui_flows import Hands

browser.KEYS.setdefault("End", (35, ""))
browser.KEYS.setdefault("Home", (36, ""))
FOUND = "document.querySelector('.p-find .chips.active')?.innerText"
AT = "document.activeElement.closest('.tile')?.dataset.sha"


@unittest.skipUnless(browser.edge(), "needs Microsoft Edge")
class Look(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = cls.enterClassContext(Rig(samples=True))

    def setUp(self):
        self.b = self.enterContext(Hands(1480, 900))
        self.b.begin(self.r)
        self.find()

    def tearDown(self):
        self.assertEqual(self.b.problems, [])

    def find(self):
        self.b.go("#find")
        self.b.wait("document.querySelector('.p-find .tile') && document.querySelector('.p-find .facet') && document.querySelector('#rulerHand')")

    def filters(self):
        return self.b.js("JSON.parse(route.query.f || '{}')")

    def total(self, **filters):
        return self.r.ask("find/items", filters={"pairs": False, **filters}, limit=1)["total"]

    def shows(self, **filters):
        n = self.total(**filters)
        self.b.wait(f"{FOUND}?.startsWith('{n} item')")

    def test_words_first_and_where_they_are_written(self):
        b = self.b
        b.wait("document.activeElement.getAttribute('aria-label') === 'Words'")
        b.type("lake")
        b.key("Enter")
        b.wait("document.querySelector('.f-told li mark')")
        self.shows(words="lake")
        self.assertTrue(all("lake" in w.lower() for w in b.js("[...document.querySelectorAll('.f-told li p')].map(p => p.querySelector('mark').textContent)")))
        self.assertLessEqual(b.js("document.querySelectorAll('.f-told li').length"), 5)
        self.assertEqual(b.js("document.querySelectorAll('.tile .snippet').length"), 0)
        self.assertNotEqual(b.js("document.activeElement.getAttribute('aria-label')"), "Words")        # what was found comes next, not the field again
        said = b.js("document.querySelector('.f-told ul').innerText")
        b.js("void document.querySelector('.tile a').focus()")
        b.key("End")
        b.wait(f"{AT} === [...document.querySelectorAll('.tile')].at(-1).dataset.sha")
        self.assertEqual(b.js("document.querySelector('.f-told ul').innerText"), said)                 # scrolling doesn't make it grow
        # its page knows the list it came from
        b.js("void document.querySelector('.f-told li div a').click()")
        b.wait(f"route.name === 'item' && document.querySelector('.itemBar')?.innerText.includes('of {self.total(words='lake')}')")

    def test_a_year_pressed_dragged_and_with_the_keyboard(self):
        b = self.b
        year = next(m["year"] for m in self.r.ask("find/marks", filters={"pairs": False})["marks"] if m["year"])
        place = "(() => { const r = document.getElementById('ruler').getBoundingClientRect(), h = document.getElementById('rulerHand'); return [r.left, r.top + 40, r.width, +h.getAttribute('aria-valuemin'), +h.getAttribute('aria-valuemax') + 1]; })()"

        def x(y):
            left, _, width, first, last = b.js(place)
            return left + 20 + (y + .5 - first) / (last - first) * (width - 40)
        high = b.js(place)[1]
        b.mouse(x(year), high, x(year), high)
        b.wait(f"JSON.parse(route.query.f || '{{}}').years?.join() === '{year},{year}'")
        self.shows(years=[year, year])
        self.assertIn(str(year), b.js("document.querySelector('#ruler .said').textContent"))
        self.assertGreater(b.js("document.querySelectorAll('#ruler svg rect.sure, #ruler svg rect.about').length"), 1)      # the other years stay in sight
        b.mouse(x(year), high, x(year), high)                                     # the same year again: all of them
        b.wait("!JSON.parse(route.query.f || '{}').years")
        b.wait("document.querySelector('.p-find .tile') && document.querySelector('#rulerHand')")
        hash_ = b.js("history.length")
        b.mouse(x(year), high, x(year + 6), high)
        b.wait(f"JSON.parse(route.query.f || '{{}}').years?.join() === '{year},{year + 6}'")
        self.assertEqual(b.js("history.length"), hash_ + 1)                       # once, not at every step of the drag
        self.shows(years=[year, year + 6])
        self.find()
        b.js("void document.getElementById('rulerHand').focus()")
        b.key("Home")
        b.key("Enter")
        b.wait("route.name === 'find' && JSON.parse(route.query.f || '{}').years")

    def test_years_typed(self):
        b, label = self.b, "Year, or years such as 1970-1979"
        b.fill(label, "1979-1970")
        b.key("Enter")
        b.wait("JSON.parse(route.query.f || '{}').years?.join() === '1970,1979'")
        self.shows(years=[1970, 1979])
        b.fill(label, "1978")
        b.key("Enter")
        b.wait("JSON.parse(route.query.f || '{}').years?.join() === '1978,1978'")
        self.assertEqual(self.filters()["years"], [1978, 1978])
        b.fill(label, "long ago")
        b.key("Enter")
        b.wait("document.body.innerText.includes('Type a year, such as 1978')")
        self.assertEqual(self.filters()["years"], [1978, 1978])

    def test_even_rows_with_headings(self):
        b = self.b
        rows = b.js("Object.values(Object.groupBy([...document.querySelectorAll('.p-find .tile img')], i => Math.round(i.getBoundingClientRect().top))).map(r => r.map(i => Math.round(i.getBoundingClientRect().height)))")
        self.assertTrue(rows)
        for row in rows:
            self.assertLessEqual(max(row) - min(row), 12, rows)
            self.assertLess(max(row), 275, rows)
        self.assertGreater(b.js("document.querySelectorAll('.gridHead').length"), 2)
        self.assertLessEqual(b.js("document.documentElement.scrollWidth - innerWidth"), 0)
        # the keyboard goes a row down and back
        b.js("void document.querySelector('.tile a').focus()")
        first = b.js(AT)
        b.key("ArrowDown")
        b.wait(f"{AT} !== '{first}'")
        b.key("ArrowUp")
        b.wait(f"{AT} === '{first}'")
        # play and album stand beside the number
        self.assertIn("Play it", b.js("document.querySelector('.f-found').innerText"))
        self.assertIn("Save as an album", b.js("document.querySelector('.f-found').innerText"))


if __name__ == "__main__":
    unittest.main()
