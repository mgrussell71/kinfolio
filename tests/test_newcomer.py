"""What somebody ran into who had never seen KinFolio: tried with real clicks and keys, and kept that way."""
import json
import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / p) for p in ("app", "lib", "tests")]
from browser import Browser, edge  # noqa: E402
from rig import SAMPLES, Rig  # noqa: E402

TELL = "document.querySelector('.tell:last-child textarea')"
PRESS = "[...document.querySelectorAll('%s')].find(b => b.textContent.trim() === %s)"


def by_text(words: str, where: str = "button") -> str:
    return PRESS % (where, json.dumps(words, ensure_ascii=False))


@unittest.skipUnless(edge(), "Edge is not on this PC")
class Newcomer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rig = cls.enterClassContext(Rig(samples=True))
        cls.browser = cls.enterClassContext(Browser(1366, 768))
        cls.browser.open(cls.rig.address)
        cls.browser.wait("live.now.state === 'ready'")

    def go(self, address: str, until: str):
        self.browser.js(f"location.hash = {json.dumps(address)}")
        self.browser.wait(until)

    def test_a_story_that_is_not_kept_yet_is_not_lost(self):
        b, r = self.browser, self.rig
        first, other = [i["sha"] for i in r.ask("find/items", filters={"words": "scan", "pairs": False}, limit=2)["items"]]
        self.go(f"#item/{first}", TELL)
        b.click(".tell:last-child textarea")
        b.type("We lost the oars.")
        b.press_found(by_text("Yes, that\u2019s right"))                      # an answer about something else draws the page again
        b.wait("document.querySelector('#notice') && !" + by_text("Yes, that\u2019s right"))
        self.assertEqual("We lost the oars.", b.js(TELL + ".value"))
        self.go(f"#item/{other}", f"{TELL} && {TELL}.value === ''")          # each photo has its own
        self.assertIn("Your story is not kept yet", b.js("document.getElementById('notice').textContent"))
        b.press_found(by_text("Go back to it", "#notice a"))
        b.wait(f"{TELL} && {TELL}.value === 'We lost the oars.'")
        b.press_found(by_text("Keep this story"))
        b.wait(f"{TELL} && {TELL}.value === ''")
        self.assertEqual(["We lost the oars."], [s["value"] for s in r.ask("item/get", sha=first)["stories"]])
        self.assertEqual("{}", b.js("sessionStorage.kinfolioDrafts"))        # and it doesn't come back
        self.assertEqual([], b.problems)

    def test_telling_a_story_starts_from_the_page_with_stories(self):
        b = self.browser
        self.go("#stories", by_text("Tell a story"))
        b.press_found(by_text("Tell a story"))
        b.wait("document.querySelector('.tellPics img')")
        b.type("ida")
        b.wait("document.querySelector('dialog .choices li b, dialog .choices li .face')")
        b.key("Enter")
        b.wait("document.querySelector('dialog .chip') && document.querySelector('.tellPics img')")
        b.wait("[...document.querySelectorAll('.tellPics img')].every(i => i.complete)")          # until then the pictures still move
        b.press_found("document.querySelector('.tellPics button')")
        b.wait(f"/tell=1/.test(location.hash) && document.activeElement === {TELL}")

    def test_enter_never_makes_a_person_of_an_event(self):
        b, r = self.browser, self.rig
        r.ask("rack/set", number=1, change=None)
        self.go("#find", "document.querySelector('[data-key=k0]') && document.querySelector('.tile') && document.querySelector('.facet')")
        b.press_found("document.querySelector('[data-key=k0]')")
        b.wait("document.querySelector('dialog[open] input')")
        b.type("Beach week")
        b.wait("document.querySelectorAll('dialog .choices li').length === 4")
        b.key("Enter")
        self.assertTrue(b.js("!!document.querySelector('dialog[open]')"))
        self.assertEqual([], r.ask("find/names", words="Beach week")["names"])
        for _ in range(3):
            b.key("ArrowDown")
        b.key("Enter")
        b.wait("!document.querySelector('dialog[open]')")
        self.assertEqual(["event"], [n["kind"] for n in r.ask("find/names", words="Beach week")["names"]])

    def test_the_wrong_answer_can_be_put_right_after_settling(self):
        b, r = self.browser, self.rig
        sha = r.ask("find/items", limit=1)["items"][0]["sha"]
        for by, words in (("Ruth", "One title"), ("Omar", "Two title")):
            r.ask("who/set", by=by, me=None)
            r.ask("item/say", sha=sha, kind="title", value=words)
        choice = "[...document.querySelectorAll('.choice')].find(e => e.textContent.startsWith('One title'))"
        self.go("#review/settle", choice)
        b.press_found(choice)
        b.wait(by_text("Open it", ".settleRow a"))
        self.assertNotIn("Two title", b.js(by_text("Open it", ".settleRow a") + ".closest('.settleRow').textContent"))
        b.press_found(by_text("Open it", ".settleRow a"))
        b.wait(f"location.hash.includes({json.dumps(sha)})")
        self.assertEqual("One title", r.ask("item/get", sha=sha)["title"]["value"])

    def test_words_for_a_screen_reader_are_not_on_the_screen(self):
        self.go("#find", "document.querySelector('.tile')")
        size = self.browser.js("(() => { const e = el('span', { class: 'skip' }, 'Has the tag of key 1, 2'); document.querySelector('.tile').append(e); const r = e.getBoundingClientRect(); e.remove(); return [r.width, r.height]; })()")
        self.assertLessEqual(max(size), 1)

    def test_a_day_is_the_day_on_the_calendar_here(self):
        for zone in ("America/New_York", "Pacific/Auckland"):
            self.browser.say("Emulation.setTimezoneOverride", timezoneId=zone)
            self.assertEqual("31 December 2026", self.browser.js("day('2026-12-31')"))
        self.browser.say("Emulation.setTimezoneOverride", timezoneId="")

    def test_a_slideshow_does_not_say_the_year_twice(self):
        cards = [(s["card"], s["title"]) for s in self.rig.ask("show/slides", filters={"years": [1978, 1978]})["slides"] if "card" in s]
        self.assertEqual([("event", "Summer at the lake")], cards)


@unittest.skipUnless(edge(), "Edge is not on this PC")
class Guesses(unittest.TestCase):
    def test_a_weak_guess_is_shown_but_is_not_on_a_key(self):
        """One press names a whole group: a guess that is weaker than a suggestion takes a click."""
        with Rig(samples=True) as r, Browser(1366, 768) as b:
            for _ in range(3):      # refuse two people, so that some groups are nobody's
                for one in r.ask("faces/suggested")["people"][1:3]:
                    r.ask("faces/refuse", person=one["person"]["id"], faces=[{"sha": f["sha"], "face": f["face"]} for f in one["faces"]])
                for job in r.ask("jobs/list")["jobs"]:
                    r.finish({"job": job["id"]})
            groups = r.ask("faces/groups", limit=50)["groups"]
            at = next(i for i, g in enumerate(groups) if g["guesses"] and g["guesses"][0]["sure"] < 0.5)
            b.open(r.address)
            b.wait("live.now.state === 'ready'")
            b.js("location.hash = '#faces'")
            b.wait("document.querySelector('.naming .namingAsk')")
            for _ in range(at):
                was = b.js("document.querySelector('.naming img').src")
                b.key(" ")
                b.wait(f"document.querySelector('.naming img') && document.querySelector('.naming img').src !== {json.dumps(was)}")
            b.wait("document.querySelector('.guessCard')")
            self.assertIn("only a little alike", b.js("document.querySelector('.guessCard').textContent"))
            self.assertFalse(b.js("!!document.querySelector('.guessCard kbd')"))
            before = r.ask("faces/state")["unnamed"]
            b.key("1")
            b.js("new Promise(go => setTimeout(go, 700))")
            self.assertEqual(before, r.ask("faces/state")["unnamed"])
            b.press_found("document.querySelector('.guessCard')")
            b.wait("document.getElementById('notice').textContent.includes('Undo')")
            self.assertLess(r.ask("faces/state")["unnamed"], before)


@unittest.skipUnless(edge(), "Edge is not on this PC")
class NoPlaceHasAName(unittest.TestCase):
    def test_places_without_names(self):
        with Rig() as r, Browser(1366, 768) as b:
            r.ask("who/set", by="Ruth", me=None)
            r.finish(r.ask("import/start", folder=str(SAMPLES / "family" / "Phone"), name="Phone"))
            b.open(r.address)
            b.wait("live.now.state === 'ready'")
            b.js("location.hash = '#places'")
            where = "(e => { const r = e.getBoundingClientRect(); return [Math.round(r.x), Math.round(r.y)]; })(document.querySelector('.f-dot .hit'))"
            b.wait("document.querySelector('.f-dot .hit')")
            b.wait(f"new Promise(go => {{ const was = String({where}); setTimeout(() => go(was === String({where})), 400); }})")      # the map has put its dots in place
            self.assertIn("No place has a name yet", b.js("document.querySelector('.f-listSide').textContent"))
            b.press_found("document.querySelector('.f-dot .hit')")
            b.wait("document.querySelector('dialog[open] input')")
            b.type("Lake house")
            b.press_found(by_text("Keep this name"))
            b.wait("!document.querySelector('dialog[open]') && document.querySelector('.f-names a')")
            self.assertEqual(["Lake house"], [n["name"] for n in r.ask("find/names", words="lake", kinds=["place"])["names"]])


if __name__ == "__main__":
    unittest.main()
