"""The welcome page: the author's words, who you are, adding yourself, and getting started."""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from browser import Browser, edge
from rig import SAMPLES, Refused, Rig, family

from kinfolio.core import Archive, jobs, merge, welcome

NEWER = SAMPLES / "later"


def stranger(case) -> Path:
    """The made-up family on a PC where nobody has said who they are."""
    folder = Path(tempfile.mkdtemp(prefix="kf-w-page-"))
    case.addCleanup(shutil.rmtree, folder, ignore_errors=True)
    family(folder)
    (folder / "local" / "settings.json").write_text("{}", "utf-8")
    return folder


class Asking(unittest.TestCase):
    def person(self, r, name):
        return next((p["id"] for p in r.ask("tree/list", words=name)["people"] if p["name"] == name), None)

    def test_the_words(self):
        with Rig(samples=True) as r:
            first = r.ask("welcome/get")
            self.assertEqual((first["words"], first["starter"], first["visit"], first["people"]), (None, welcome.STARTER, "known", 25))
            now = r.ask("welcome/say", text="These boxes stood in three attics.\n\nTell what you know.")["words"]
            self.assertEqual((now["value"].split("\n")[0], now["by"], now["status"], now["choices"]), ("These boxes stood in three attics.", "Elena", "confirmed", []))
            for wrong in ({"text": welcome.STARTER}, {"text": 5}, {}, {"value": "never written"}, {"text": "x" * 30_000}):
                with self.assertRaises(Refused):
                    r.ask("welcome/say", **wrong)
            r.finish(r.ask("viewer/write"))
            self.assertIn("three attics", (r.data / "viewer/data/about.js").read_text("utf-8"), "START HERE.html has them too")
            r.ask("who/set", by="Omar")
            two = r.ask("welcome/say", text="Everything we found.")["words"]
            self.assertEqual((two["status"], len(two["choices"])), ("to be settled", 2))
            self.assertEqual(r.ask("welcome/say", value=now["value"])["words"]["choices"], [])
            self.assertEqual(r.ask("review/list", status="suggested")["total"] >= 0, True)
            self.assertIsNone(r.ask("welcome/say", text="")["words"])
            r.ask("who/set", looking=True)
            with self.assertRaises(Refused) as no:
                r.ask("welcome/say", text="Nobody")
            self.assertEqual(no.exception.answer["code"], "who")

    def test_adding_yourself(self):
        with Rig(data=stranger(self)) as r:
            self.assertEqual(r.ask("welcome/get")["visit"], "first")
            ida, elena = self.person(r, "Ida Vale"), self.person(r, "Elena Marsh")
            for wrong in ({"name": "Pia Marsh"}, {"name": "", "as": "child", "other": ida}, {"name": "Pia", "other": ida}, {"name": "Pia", "as": "cousin", "other": ida}, {"name": "Pia", "as": "child", "other": "p-aaaaaaaaaaaaaaaa"}, {"name": "Pia", "as": "child", "other": ida, "born": "no date"}):
                with self.assertRaises(Refused, msg=wrong):
                    r.ask("who/add", **wrong)
            with self.assertRaisesRegex(Refused, "how you are related"):
                r.ask("who/set", by="Pia", make=True)
            self.assertEqual((r.ask("tree/list")["total"], r.ask("welcome/get")["visit"]), (25, "first"), "nothing half made")
            for as_, to, word in (("child", elena, "mother"), ("parent", elena, "daughter"), ("partner", elena, "wife"), ("sibling", elena, "sister")):
                done = r.ask("who/add", name="Pia Marsh", **{"as": as_}, other=to, born="1990", sex="F")
                self.assertEqual((done["by"], done["person"]["word"]), ("Pia Marsh", "you"))
                said = r.ask("tree/relation", person=to)["word"]
                self.assertIn(said, (word, "partner") if as_ == "partner" else (word,))
                self.assertEqual(r.ask("status")["me"]["name"], "Pia Marsh")
                r.ask("many/undo", batch=done["batch"])
                now = r.ask("status")
                self.assertEqual((r.ask("tree/list")["total"], now["me"], now["by"]), (25, None, "Pia Marsh"), "one undo, and nobody floats around")
            r.ask("who/set", looking=True)
            self.assertEqual(r.ask("welcome/get")["visit"], "looking")
            pia = next(w for w in r.ask("who/list")["known"] if w["by"] == "Pia Marsh")       # the button "On this PC before", after the undo
            self.assertEqual(r.ask("who/set", **pia)["by"], "Pia Marsh")

    def test_a_later_family_tree_has_you_too(self):
        with Rig(data=stranger(self)) as r:
            fresh = "Wren Lindqvist"        # only in the newer file, as a child of Oscar
            father = self.person(r, "Oscar Lindqvist")
            me = r.ask("who/add", name=fresh, **{"as": "child"}, other=father)["me"]
            items = [i["sha"] for i in r.ask("find/items", limit=3)["items"]]
            for sha in items:
                r.ask("item/link", sha=sha, kind="person", id=me, role="about")
            self.assertEqual(r.ask("who/same")["same"], [])
            end = r.finish(r.ask("import/start", folder=str(NEWER)))
            brought = r.finish(r.ask("tree/bring", sha=end["result"]["trees"][0]))["result"]
            self.assertEqual(r.ask("status")["me"]["id"], me, "still there, and still you")
            self.assertEqual(sum(p["name"] == fresh for p in r.ask("tree/list", limit=100)["people"]), 2, "both are kept until somebody decides")
            mine = lambda: {i["sha"] for i in r.ask("find/items", filters={"people": [r.ask("status")["me"]["id"]]}, limit=99)["items"]}  # noqa: E731
            same = r.ask("who/same")["same"]
            self.assertEqual((len(same), same[0]["name"], same[0]["extra"]), (1, fresh, me), "the one from the file is kept")
            done = r.ask("person/join", extra=same[0]["extra"], keep=same[0]["keep"])
            self.assertEqual((r.ask("status")["me"]["id"], mine(), r.ask("who/same")["same"]), (same[0]["keep"], set(items), []))
            r.ask("many/undo", batch=done["batch"])
            self.assertEqual((r.ask("status")["me"]["id"], mine()), (me, set(items)))
            r.ask("who/different", person=same[0]["id"])
            self.assertEqual(r.ask("who/same")["same"], [], "it isn't offered again")
            r.ask("many/undo", batch=brought["batch"])
            self.assertEqual((r.ask("status")["me"]["id"], mine()), (me, set(items)), "without the file: still you, with every tag")


    def test_a_first_name_in_an_empty_archive_and_then_the_tree(self):
        with Rig() as r:
            r.ask("who/add", name="Elena")
            end = r.finish(r.ask("import/start", folder=str(SAMPLES / "family")))
            r.finish(r.ask("tree/bring", sha=end["result"]["trees"][0]))
            same = r.ask("who/same")["same"]
            self.assertEqual([p["name"] for p in same], ["Elena Marsh"])
            r.ask("person/join", extra=same[0]["extra"], keep=same[0]["keep"])
            self.assertEqual((r.ask("tree/list")["total"], r.ask("status")["me"]["name"], r.ask("who/same")["same"]), (25, "Elena Marsh", []))


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Page(unittest.TestCase):
    def button(self, b, words, inside="body"):
        """Press the visible button with exactly these words."""
        find = f"[...document.querySelectorAll('{inside} button, {inside} summary')].find(e => e.getClientRects().length && e.textContent.trim() === {json.dumps(words)})"
        b.press_found(find)

    def field(self, b, label, words, inside="body"):
        find = f"{inside} input[aria-label={json.dumps(label)}]"
        b.click(find)
        b.js(f"document.querySelector({json.dumps(find)}).select()")
        b.type(words)

    def says(self, b, words):
        b.wait(f"document.querySelector('#page').innerText.includes({json.dumps(words)})")

    def fits(self, b):
        self.assertLessEqual(b.js("document.getElementById('detail').scrollWidth - document.getElementById('detail').clientWidth"), 0)
        self.assertEqual(b.problems, [])

    def test_the_first_visit_and_the_next(self):
        folder = stranger(self)
        with Rig(data=folder) as r, Browser(390, 800) as b:
            b.open(r.address)
            self.says(b, "Nobody has written the real words yet")
            b.wait("document.querySelector('.w-face')")
            self.assertTrue(b.js("tourAt < 0"), "the tour doesn't open on top of the first visit")
            self.assertEqual(b.js("[...document.querySelectorAll('.way')].map(a => a.getAttribute('href')).join()"), "#tree,#chronicle,#add")
            self.fits(b)
            self.field(b, "Find yourself in the family tree", "elena")
            b.wait("document.querySelector('.choices [aria-selected=true]')")
            b.key("Enter")
            b.wait("document.querySelector('.w-chosen input')")
            self.field(b, "Your name", "Elena", ".w-chosen")
            b.key("Enter")
            self.says(b, "Welcome, Elena")
            self.assertEqual(r.ask("status")["me"]["name"], "Elena Marsh")
            self.assertFalse(b.js("!!document.querySelector('.w-who')"), "a later visit is short")
            self.assertFalse(b.js("document.querySelector('.w-why').getClientRects().length > 0"))
            self.button(b, "Read the words again")
            self.says(b, "What you know is worth keeping")
            self.fits(b)
            # the tour is offered, and comes back here
            self.button(b, "Show me around")
            b.wait("tourAt === 0")
            b.key("Escape")
            b.wait("tourAt < 0 && route.name === 'home' && document.querySelector('.way')")
            # somebody else on this PC, and back
            self.button(b, "Switch person")
            b.wait("document.querySelector('dialog .w-who')")
            self.button(b, "Just looking", "dialog")
            b.wait("document.querySelector('#page h1').textContent === 'Welcome back' && !live.now.by")
            self.button(b, "Say who you are")
            self.button(b, "Elena", "dialog")
            self.says(b, "Welcome back, Elena")
            self.fits(b)
        with Rig(data=folder) as r, Browser() as b:       # the next day, at another address
            b.open(r.address)
            self.says(b, "Welcome back, Elena")

    def test_adding_yourself_on_the_page(self):
        with Rig(data=stranger(self)) as r, Browser(390, 800, dark=True) as b:
            b.open(r.address)
            self.button(b, "I\u2019m not there yet: add me")
            self.button(b, "Add me")
            b.wait("document.getElementById('bannerText').textContent === 'Type your name.'")
            self.field(b, "Your own name", "Ida Vale")
            self.button(b, "Add me")
            b.wait("document.getElementById('bannerText').textContent.startsWith('Choose who you are related to')")
            self.field(b, "To whom?", "walter")
            b.wait("document.querySelector('.choices [aria-selected=true]')")
            b.key("Enter")
            b.wait("document.querySelector('.w-related b')")
            self.button(b, "Add me")
            self.says(b, "Somebody by that name is in the family tree already. Is this you?")
            self.assertEqual(r.ask("tree/list")["total"], 25)
            self.field(b, "Your own name", "Pia Vale")
            self.fits(b)
            self.button(b, "Add me")
            self.says(b, "Welcome, Pia Vale")
            self.assertEqual(r.ask("status")["me"]["name"], "Pia Vale")
            self.button(b, "Undo")
            self.says(b, "You aren\u2019t in the family tree yet")
            self.assertEqual((r.ask("tree/list")["total"], r.ask("status")["me"]), (25, None))
            self.fits(b)

    def test_just_looking_and_then_changing_something(self):
        with Rig(data=stranger(self)) as r, Browser() as b:
            b.open(r.address)
            self.button(b, "Just looking")
            b.wait("document.querySelector('#page h1').textContent === 'Welcome to KinFolio'")
            self.button(b, "Read the words again")
            self.button(b, "Write your own words")
            self.button(b, "Keep these words", "dialog")
            b.wait("document.querySelector('dialog .boxError').textContent.includes('example words')")
            b.js("document.querySelector('dialog textarea').select()")
            b.type("Our own <b>words</b>.\n\nAnd more.")
            self.button(b, "Keep these words", "dialog")
            b.wait("document.querySelector('dialog .w-who')")       # a change needs a name: asked once, and then it is done
            self.assertFalse(b.js("[...document.querySelectorAll('dialog button')].some(e => e.textContent === 'Just looking')"))
            self.button(b, "Elena Marshborn 1960", "dialog")
            self.button(b, "This is me", "dialog")
            self.says(b, "Welcome back, Elena Marsh")
            b.wait("document.querySelector('.w-words').innerText.includes('Our own <b>words</b>.')")
            self.assertEqual(b.js("document.querySelectorAll('.w-words p').length"), 2)
            self.assertEqual(r.ask("welcome/get")["words"]["by"], "Elena Marsh")

    def test_an_empty_archive(self):
        with Rig() as r, Browser(390, 800) as b:
            b.open(r.address)
            self.says(b, "There is no family tree here yet")
            self.field(b, "Your own name", "Ruth Vale")
            self.fits(b)
            b.js("void whoDialog()")         # whoever only adds photos says a name, and no one floats around in the tree
            self.field(b, "Your own name", "Omar", "dialog")
            self.button(b, "This is me", "dialog")
            self.says(b, "Welcome back, Omar")
            self.assertEqual((r.ask("tree/list")["total"], r.ask("status")["me"]), (0, None))
            b.js("void whoDialog(true)")
            self.field(b, "Your own name", "Ruth Vale", "dialog")
            self.button(b, "This is me", "dialog")
            self.says(b, "Welcome back, Ruth Vale")
            self.assertEqual([p["word"] for p in r.ask("tree/list")["people"]], ["you"])
            b.click(".way[href='#tree']")
            b.wait("route.name === 'tree' && document.querySelector('.kinCard, .welcome')")
            self.assertEqual(b.problems, [])

    def test_different_words_after_a_merge(self):
        one, two = stranger(self), stranger(self)
        for folder, by, words in ((one, "Ruth", "Ruth's words."), (two, "Omar", "Omar's words.")):
            with Archive.open(folder) as a:
                if folder is two:       # another copy, as on another drive
                    a.close()
                    (folder / "archive" / "this-copy.json").unlink()
                    a = Archive.open(folder)
                    welcome.write(a, words, by=by)
                    a.close()
                else:
                    welcome.write(a, words, by=by)
        with Archive.open(one) as a:
            jobs.Job().run(merge.two_way, a, two, by="Ruth")
            self.assertEqual(welcome.words(a)["status"], "to be settled")
        with Rig(data=one) as r, Browser(390, 800) as b:
            b.open(r.address)
            self.says(b, "Different words were written on different drives")
            for words in ("Ruth's words.", "Omar's words."):
                self.says(b, words)
            b.wait("document.querySelector('.w-face')")
            self.fits(b)
            r.ask("who/set", by="Ruth")
            row = next(x for x in r.ask("review/list", status="to be settled")["rows"] if x["kind"] == "words")
            self.assertEqual((row["kind"], row["subject"]["kind"], len(row["choices"])), ("words", "archive", 2))
            b.js("void (location.hash = '#review/settle')")       # it is also among the questions, with the way to the page it is about
            b.wait("document.querySelector('.settleRow a[href=\"#home\"]')?.closest('.settleRow').querySelectorAll('.choice').length === 2")
            self.says(b, "Omar's words.")
            r.finish(r.ask("viewer/write"))
            both = (r.data / "viewer/data/about.js").read_text("utf-8")
            self.assertTrue("Ruth's words." in both and "Omar's words." in both, "START HERE.html shows both")
            b.js("void (location.hash = '#home')")
            self.button(b, "Make one text of them")
            self.button(b, "Keep these words", "dialog")       # both as they are, without typing anything
            b.wait("document.querySelector('.w-words') && !document.querySelector('.w-both') && !document.querySelector('dialog')")
            now = r.ask("welcome/get")["words"]
            self.assertEqual((sorted(now["value"].split("\n\n")), now["choices"]), (["Omar's words.", "Ruth's words."], []))
            r.ask("welcome/say", text="Ruth's words.", replace=True)
            r.ask("who/set", by="Omar")
            r.ask("welcome/say", text="Omar's words.")
            r.ask("who/set", by="Ruth")
            b.js("location.reload()")
            b.wait("document.querySelector('.w-both')")
            b.click('button[aria-label="Show the words of Omar"]')
            b.wait("live && document.querySelector('.w-words') && !document.querySelector('.w-both')")
            self.assertEqual(r.ask("welcome/get")["words"]["value"], "Omar's words.")
            r.ask("who/set", by="Omar")
            r.ask("welcome/say", text="Ruth's words.")
            b.js("void (location.hash = '#review/settle')")       # and settled there
            b.wait("document.querySelector('.settleRow a[href=\"#home\"]')")
            b.js("void [...document.querySelectorAll('.settleRow .choice')].find(e => e.textContent.includes('Ruth\\u2019s words.') || e.textContent.includes('Ruth\\'s words.')).setAttribute('id', 'ruths')")
            b.click("#ruths")
            b.wait("document.querySelector('.settleRow .st.ok')")
            now = r.ask("welcome/get")["words"]
            self.assertEqual((now["value"], now["choices"]), ("Ruth's words.", []))

    def test_joined_on_the_page(self):
        with Rig(data=stranger(self)) as r, Browser(390, 800) as b:
            walter = r.ask("tree/list", words="Walter Vale")["people"][0]
            ida = r.ask("tree/list", words="Ida Vale")["people"][0]
            r.ask("who/add", name="Walter Vale", **{"as": "sibling"}, other=ida["id"])
            b.open(r.address)
            self.says(b, "Is this you too?")
            self.fits(b)
            self.button(b, "That is me too, join them")
            b.wait("!document.querySelector('.w-same') && document.querySelector('.way')")
            self.assertEqual((r.ask("status")["me"]["id"], r.ask("tree/list")["total"]), (walter["id"], 25))
            self.button(b, "Undo")
            self.says(b, "Is this you too?")
            self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
