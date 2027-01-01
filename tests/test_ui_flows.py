"""What people do, done with a mouse and keys in a real browser, and then looked up in the archive: importing, a family tree, naming a face, tagging many,
correcting, settling, relatives, stories, albums, copying and merging."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from browser import Browser, edge
from rig import ROOT, SAMPLES, Rig

sys.path.insert(0, str(ROOT / "app"))


class Hands(Browser):
    """A browser with a few more words."""

    def begin(self, rig):
        self.open(rig.address)
        self.wait("live.now.state === 'ready'")
        self.js("void endTour()")
        self.go("#tree")

    def go(self, route):
        self.js(f"void (location.hash = {json.dumps(route)})")
        self.wait(f"route.hash === {json.dumps(route.lstrip('#'))} || location.hash === {json.dumps(route)}")
        self.wait("document.querySelector('#page h1, #p-settings:not(.hidden)')")

    def press(self, words, within="", seconds=20):
        """The button or link with these words: in the topmost dialog when one is open."""
        find = (f"[...([...document.querySelectorAll('dialog[open]')].at(-1) || document).querySelectorAll({json.dumps((within + ' ') * bool(within) + 'button, ' + (within + ' ') * bool(within) + 'a, ' + (within + ' ') * bool(within) + 'label')})]"
                f".find(e => (e.textContent.trim() === {json.dumps(words)} || e.getAttribute('aria-label') === {json.dumps(words)}) && !e.disabled && e.getClientRects().length)")
        self.press_found(find, seconds)

    def fill(self, label, words, enter=False):
        """Type in the box with this label."""
        box = f"[...([...document.querySelectorAll('dialog[open]')].at(-1) || document).querySelectorAll('input, textarea')].find(e => e.getAttribute('aria-label') === {json.dumps(label)} || (e.closest('label') && e.closest('label').querySelector('span')?.textContent === {json.dumps(label)}))"
        self.wait(box)
        self.js(f"void (({box}).focus(), ({box}).select())")
        self.type(words)
        if enter:
            self.wait("document.activeElement.getAttribute('role') !== 'combobox' || document.activeElement.getAttribute('aria-activedescendant')")
            self.key("Enter")

    def folder(self, path):
        """Choose a folder in the folder window."""
        self.fill("Folder", str(path))
        self.press("Go")
        self.wait(f"![...document.querySelectorAll('dialog[open] button')].find(b => b.textContent === 'Choose this folder').disabled && [...document.querySelectorAll('dialog[open] input')][0].value.toLowerCase() === {json.dumps(str(path).lower())}")
        self.press("Choose this folder")

    def undo(self):
        self.wait("!document.getElementById('notice').classList.contains('hidden')")
        self.press("Undo", "#notice")
        self.wait("document.getElementById('notice').classList.contains('hidden')")


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Flows(unittest.TestCase):
    def setUp(self):
        self.away = Path(tempfile.mkdtemp(prefix="kf-flow-")).resolve()
        self.addCleanup(shutil.rmtree, self.away, True)

    def test_from_nothing_to_a_named_face(self):
        with Rig() as r, Hands() as b:
            b.begin(r)
            b.wait("document.querySelector('.welcome')")
            b.press("Add photos", ".welcome")
            b.fill("Folder", str(SAMPLES / "family"), enter=True)
            b.wait("document.querySelector('.found')")
            self.assertIn("57 photos", b.js("document.querySelector('.found').textContent"))
            b.press("Import")
            b.fill("Your name", "Elena")        # KinFolio has to know who says all this, asks, and then goes on
            b.press("This is me")
            b.wait("document.body.innerText.includes('61 new items')", 90)
            b.press("Bring it in", seconds=60)
            b.wait("document.body.innerText.includes('The family tree is in')", 60)
            self.assertEqual(r.ask("tree/list")["total"], 25)
            for _ in range(600):        # the second job: faces, places, look-alikes
                if not any(j["state"] in ("running", "waiting") for j in r.ask("jobs/list")["jobs"]):
                    break
                b.js("new Promise(r => setTimeout(r, 200))")
            self.assertEqual([j["error"] for j in r.ask("jobs/list")["jobs"] if j["state"] == "failed"], [])

            b.go("#faces")
            b.wait("document.querySelector('.naming .faceTicks')")
            before = r.ask("faces/state")
            ticked = b.js("document.querySelectorAll('.faceTicks input:checked').length")
            b.fill("Find someone in the family, or add a new person", "Ida Vale", enter=True)
            b.wait("document.getElementById('notice').textContent.includes('Ida Vale')")
            ida = r.ask("tree/list", words="Ida Vale")["people"][0]
            self.assertGreaterEqual(ida["count"], 1)
            self.assertEqual(r.ask("faces/state")["unnamed"] + r.ask("faces/state")["suggested"], before["unnamed"] + before["suggested"] - ticked)
            b.undo()
            self.assertEqual(r.ask("tree/list", words="Ida Vale")["people"][0]["count"], 0)
            b.wait("document.querySelector('.naming .faceTicks')")
            b.fill("Find someone in the family, or add a new person", "Zelda Nobody", enter=True)
            b.press("Add as a new person", "dialog")      # somebody new is there from then on, and never by Enter alone
            b.wait("document.getElementById('notice').textContent.includes('Zelda Nobody')")
            self.assertEqual(r.ask("tree/list", words="Zelda")["total"], 1)

            b.go("#tree")
            b.press("Say who you are")
            b.fill("Find yourself in the family tree", "Elena Marsh", enter=True)
            b.press("This is me")
            b.wait("document.body.innerText.includes('your mother')")
            self.assertEqual([p for p in b.problems if "/api/import/start" not in p], [])

    def test_tagging_correcting_and_settling(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            elena, folder = r.ask("tree/around")["focus"], "family/1978-07 Summer at the lake"
            items = [i["sha"] for i in r.ask("find/items", filters={"folder": folder})["items"]]
            r.ask("many/apply", items=items[:1], changes=[{"kind": "date", "value": "1977"}], label="1977", different="replace")
            # many at once, one of them says something else
            b.go("#find?f=" + b.js(f"encodeURIComponent(JSON.stringify({{ folder: {json.dumps(folder)} }}))"))
            b.wait("document.querySelector('.chooseBar button')")
            b.press(f"Tick all {len(items)}")
            b.press("Tag these")
            b.fill("Date", "August 1978")
            b.fill("Who is in them?", "Petra", enter=True)
            b.wait("document.querySelector('dialog .plan').textContent.includes('1 already has another answer')")
            b.press(f"Tag all {len(items)}")
            b.wait("document.getElementById('notice').textContent.includes('Petra')")
            dates = [i["date"] for i in r.ask("find/items", filters={"items": items})["items"]]
            self.assertEqual(sorted(dates), ["1977", *["1978-08"] * (len(items) - 1)])
            b.undo()
            self.assertNotIn("1978-08", [i["date"] for i in r.ask("find/items", filters={"items": items})["items"]])

            # one item: a title, a story, and two answers to be settled
            photo = next(i for i in r.ask("find/items", filters={"folder": folder}, limit=50)["items"] if i["title_status"] == "to be settled")["sha"]
            b.go("#item/" + photo)
            b.press("On the pier, says Ruth")
            b.wait("document.querySelector('#page h1')?.textContent.startsWith('On the pier')")
            self.assertEqual(r.ask("find/items", filters={"items": [photo]})["items"][0]["title_status"], "confirmed")
            other = next(s for s in items if s != photo)
            b.go("#item/" + other)
            b.press("Give it a title")
            b.fill("Title", "The blue tin")
            b.press("Save")
            b.wait("document.querySelector('#page h1')?.textContent.startsWith('The blue tin')")
            b.fill("The story", "We rowed to the island and back.")
            b.press("Keep this story")
            b.wait("document.body.innerText.includes('We rowed to the island and back.') && !document.querySelector('textarea[aria-label=\"The story\"]')?.value")
            self.assertEqual(r.ask("find/items", filters={"words": "rowed island"})["total"], 1)

            # a relative, right from the tree
            b.go(f"#tree/{elena}")
            b.press("Child", ".sheet")
            b.fill("Name", "Quentin Marsh", enter=True)
            b.press("Add")
            b.wait("document.body.innerText.includes('Quentin Marsh') && !document.querySelector('dialog[open]')")
            self.assertIn("Quentin Marsh", [p["name"] for p in r.ask("tree/around", person=elena)["people"]])

            # guesses
            left = r.ask("review/counts")["suggested"]["date"]
            b.go("#review/date")
            b.press(f"Yes to the {left} ticked")
            b.wait("document.body.innerText.includes('All answered')")
            self.assertEqual(r.ask("review/counts")["suggested"].get("date", 0), 0)

            # an album that fills itself
            b.go("#find?f=" + b.js("encodeURIComponent(JSON.stringify({ types: ['video'] }))"))
            b.press("Save as an album")
            b.fill("Name", "Films")
            b.press("Fill it by itself")
            b.press("Save the album")
            b.wait("document.querySelector('#page h1')?.textContent === 'Films'")
            b.wait("document.querySelectorAll(':is(.p-place, .p-event, .p-album) .tile').length === 2")

            # a new event, and one corrected
            b.go("#events")
            b.press("New event")
            b.fill("Name", "The regatta")
            b.fill("Date", "summer 1979")
            b.press("Save")
            b.wait("document.querySelector('#page h1')?.textContent === 'The regatta'")
            b.press("Correct")
            b.fill("Name", "The great regatta")
            b.press("Save")
            b.wait("document.querySelector('#page h1')?.textContent === 'The great regatta'")
            self.assertIn("The great regatta", [t["name"] for t in r.ask("thing/list", kind="event")["things"]])
            self.assertEqual(b.problems, [])

    def test_one_photo_and_one_person(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            rows = r.ask("find/items", filters={"folder": "family/1978-07 Summer at the lake"}, limit=50)["items"]
            photo = rows[0]
            sha = photo["sha"]
            b.go("#item/" + sha)
            b.wait("document.querySelector('.viewer img')?.naturalWidth > 0")
            wide = b.js("document.querySelector('.viewer img').naturalWidth > document.querySelector('.viewer img').naturalHeight")
            b.press(next(w for w in ("\u21b7", "Turn right \u21b7", "Turn right") if b.js(f"[...document.querySelectorAll('button')].some(e => e.textContent.trim() === {json.dumps(w)})")))
            b.wait(f"document.querySelector('.viewer img')?.naturalWidth > 0 && (document.querySelector('.viewer img').naturalWidth > document.querySelector('.viewer img').naturalHeight) !== {json.dumps(wide)}")
            self.assertEqual(r.ask("find/items", filters={"items": [sha]})["items"][0]["turn"] % 180, 90)
            b.press(next(w for w in ("\u21b6", "\u21b6 Turn left", "Turn left") if b.js(f"[...document.querySelectorAll('button')].some(e => e.textContent.trim() === {json.dumps(w)})")))
            b.wait(f"document.querySelector('.viewer img')?.naturalWidth > 0 && (document.querySelector('.viewer img').naturalWidth > document.querySelector('.viewer img').naturalHeight) === {json.dumps(wide)}")

            # a face drawn by hand
            b.js("new Promise(r => setTimeout(r, 400))")
            count = len(r.ask("item/get", sha=sha)["faces"])
            b.press("Mark a face")
            x, y, w, h = b.js("(() => { const f = document.querySelector('.frame'); f.scrollIntoView({block: 'center'}); const q = f.getBoundingClientRect(); return [q.x, q.y, q.width, q.height]; })()")
            b.mouse(x + w * .02, y + h * .04, x + w * .1, y + h * .16)
            b.fill("Find someone in the family, or add a new person", "Hugo Marsh", enter=True)
            b.wait("document.querySelector('.inIt').textContent.includes('Hugo Marsh')")
            faces = r.ask("item/get", sha=sha)["faces"]
            self.assertEqual(len(faces), count + 1)
            new = next(f for f in faces if f["name"] == "Hugo Marsh")
            self.assertAlmostEqual(new["box"][0], .02, delta=.01)
            self.assertAlmostEqual(new["box"][3], .12, delta=.01)

            # an improved version beside the original
            b.press("Improve")
            b.click("dialog[open] input[type=checkbox]")
            b.wait("document.querySelector('dialog[open] .compare img')?.naturalWidth > 0", 40)
            b.press("Keep this version")
            b.wait("document.querySelector('.betterOne')", 40)
            self.assertEqual(len(r.ask("item/get", sha=sha)["better"]), 1)

            # what a letter says
            letter = r.ask("find/items", filters={"types": ["document"], "words": "letter"})["items"][0]["sha"]
            b.go("#item/" + letter)
            b.fill("What is written on it", "Dear Clementine, the boat came in late.")
            b.press("Save the text")
            b.wait("document.getElementById('notice').textContent.includes('The text is saved')")
            self.assertEqual(r.ask("paper/get", sha=letter)["text"]["value"], "Dear Clementine, the boat came in late.")

            # a person: a date, another name
            petra = r.ask("tree/list", words="Petra")["people"][0]["id"]
            b.go("#person/" + petra)
            b.press("Correct")
            b.fill("Born", "about 1968")
            b.fill("Another name", "Pet")
            b.press("Add this name")
            b.wait("document.querySelector('dialog[open] .chips').textContent.includes('Pet')")
            b.press("Save")
            b.wait("!document.querySelector('dialog[open]') && document.body.innerText.includes('about 1968')")
            self.assertEqual(r.ask("tree/list", words="Pet")["people"][0]["id"], petra)
            b.press("Correct")
            b.js("void document.querySelectorAll('dialog[open] details').forEach(d => { d.open = true; })")
            b.press("Remove Petra Marsh")
            b.press("Bring back", "#notice")
            b.wait("route.name === 'person' && document.querySelector('#page h1')?.textContent.includes('Petra Marsh')")

            # is this them? One is not
            b.go("#faces/check")
            b.wait("document.querySelector('.oneCheck .faceTicks input')")
            state = r.ask("faces/state")["suggested"]
            one = b.js("document.querySelectorAll('.oneCheck')[0].querySelectorAll('.faceTicks li').length")
            b.click(".oneCheck .faceTicks input")
            b.click(".oneCheck .change")
            b.wait("document.querySelector('.oneCheck').textContent.includes('done')")
            self.assertLessEqual(r.ask("faces/state")["suggested"], state - one + 1)

            # an offered group, tagged together
            b.go("#groups")
            b.click(".offer")
            b.press("Tag these")
            b.fill("What was it?", "A made up day", enter=True)
            b.wait("[...document.querySelectorAll('dialog[open] button')].some(e => /^Tag all/.test(e.textContent))")
            b.press(b.js("[...document.querySelectorAll('dialog[open] button')].find(e => /^Tag all/.test(e.textContent)).textContent"))
            b.wait("document.getElementById('notice').textContent.includes('A made up day')")
            self.assertGreaterEqual(next(t for t in r.ask("thing/list", kind="event")["things"] if t["name"] == "A made up day")["count"], 2)
            self.assertEqual(b.problems, [])

    def test_the_tree_with_keys_and_mouse(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            b.wait("document.querySelector('.kinSpot.focus')")
            b.js("void document.querySelector('.kinSpot.focus .kinCard').focus()")
            b.key("ArrowUp")
            name = b.js("document.activeElement.querySelector('.name').textContent")
            self.assertIn(name, ("Ida Vale", "Marcus Marsh"))
            b.key(" ")
            b.wait(f"document.querySelector('.kinSpot.focus .name').textContent === {json.dumps(name)} && !document.querySelector('.sheet').classList.contains('hidden')")
            before = b.js("document.querySelector('.world').style.transform")
            b.mouse(200, 700, 320, 640)
            self.assertNotEqual(b.js("document.querySelector('.world').style.transform"), before)
            b.js("void document.querySelector('.kinSpot.focus .kinCard').focus()")
            b.key("Enter")
            b.wait("route.name === 'person'")
            b.fill("Go to someone", "Clementine", enter=True)
            b.wait("document.querySelector('#page h1')?.textContent.includes('Clementine Quill')")
            self.assertEqual(b.problems, [])

    def test_a_cleaned_up_family_tree(self):
        import family_tree
        before, after = family_tree.cleaned()
        with Rig() as r, Hands() as b:
            r.ask("who/set", by="Ruth")
            for n, text in enumerate((before, after)):
                folder = self.away / f"export{n}"
                folder.mkdir()
                (folder / f"tree{n}.ged").write_text(text, "utf-8")
                r.finish(r.ask("import/start", folder=str(folder)))
                if not n:
                    r.finish(r.ask("tree/bring", sha=r.ask("tree/files")["trees"][0]["sha"]))
            find = lambda name: next((p["id"] for p in r.ask("tree/list", words=name)["people"] if p["name"] == name), None)
            felix, nina, theodor = find("Felix Brandt"), find("Nina Brandt"), find("Theodor Marsh")
            for person in (felix, nina, theodor):
                r.ask("person/say", person=person, kind="note", value="Told by Ruth")
            r.ask("person/say", person=find("Ida Vale"), kind="born", value="1936-06-15")
            b.begin(r)
            b.go("#add")
            b.press("Bring it in")
            b.wait("document.querySelector('dialog[open]')?.innerText.includes('Who is dropped?')")
            self.assertIn("Grace Adeyemi", b.js("document.querySelector('dialog[open] details').textContent"))
            self.assertIsNotNone(find("Grace Adeyemi"), "nothing has changed yet")
            b.press("Update the tree")
            b.press("Check them", seconds=60)
            b.wait("document.querySelectorAll('.askRows > li').length === 4")
            self.assertIsNone(find("Grace Adeyemi"))
            b.press("The same person")
            b.wait("document.querySelectorAll('.askRows > li').length === 3")
            b.press("Keep")
            b.wait("document.querySelectorAll('.askRows > li').length === 2")
            b.press("Drop")
            b.wait("document.querySelectorAll('.askRows > li').length === 1")
            b.js("void [...document.querySelectorAll('.askRows button')].find(x => x.textContent.startsWith('File:')).click()")
            b.wait("document.body.innerText.includes('All answered.')")
            self.assertEqual(sum(find(n) is not None for n in ("Felix Brandt", "Nina Brandt")), 1)
            self.assertIsNone(find("Theodor Marsh"))
            self.assertEqual(r.ask("person/life", person=find("Ida Vale"))["person"]["born"], "1937-06-16")
            self.assertEqual(r.ask("review/counts")["tree"], 0)
            self.assertEqual(b.problems, [])

    def test_the_whole_family_at_once(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            b.wait("document.querySelector('.kinSpot.focus')")
            near, all_ = b.js("document.querySelectorAll('.kinSpot').length"), len(r.ask("tree/around", whole=True)["people"])
            self.assertLess(near, all_)
            b.press("The whole family")
            b.wait(f"document.querySelectorAll('.kinSpot').length === {all_} && document.querySelector('.sheet.hidden')")
            b.js("new Promise(r => setTimeout(r, 700))")
            self.assertTrue(b.js("(() => { const v = document.querySelector('.treeView').getBoundingClientRect(); return [...document.querySelectorAll('.kinSpot')].every(c => { const r = c.getBoundingClientRect();"
                                 " return r.left >= v.left && r.right <= v.right && r.top >= v.top && r.bottom <= v.bottom; }); })()"), "everybody is in the window")
            b.press("Find me")
            b.wait("!document.querySelector('.treeView').classList.contains('tiny') && document.activeElement.closest('.kinSpot.focus')")
            b.press("Only the nearest")
            b.wait(f"document.querySelectorAll('.kinSpot').length === {near}")
            b.press("The whole family")
            b.wait(f"document.querySelectorAll('.kinSpot').length === {all_}")
            b.js("void [...document.querySelectorAll('.kinCard')].find(c => c.textContent.includes('Walter Vale')).click()")     # somebody in it: who that is, and from there the tree around them
            b.press("The tree around him")
            b.wait("document.querySelector('.kinSpot.focus .name').textContent === 'Walter Vale' && document.querySelector('.sheet:not(.hidden)')")
            self.assertEqual(b.problems, [])

    def test_a_card_shows_the_whole_name(self):
        """The name comes first: a long relation never pushes it out of the card, drawn large or small."""
        with Rig(samples=True) as r, Hands() as b:
            me, above = r.ask("tree/around")["focus"], r.ask("tree/list", words="Ambrose Vale")["people"][0]["id"]
            for n in range(6):
                r.ask("who/add", name=f"Bartholomew{n} Featherstone", other=above, sex="M", born="1785", **{"as": "parent"})
                above = r.ask("tree/list", words=f"Bartholomew{n}")["people"][0]["id"]
            r.ask("who/set", by="Elena", me=me)          # who/add is for adding yourself
            b.begin(r)
            b.go(f"#tree/{above}")
            b.wait("document.querySelector('.kinSpot.focus .name')?.textContent === 'Bartholomew5 Featherstone'")
            self.assertEqual(b.js("document.querySelector('.kinSpot.focus .word').textContent"), "your 6x great-grandfather")
            for far in ("false", "true"):
                cut = b.js(f"(() => {{ document.querySelector('.treeView').classList.toggle('far', {far}); return [...document.querySelectorAll('.kinCard')].filter(c => {{ const end = c.getBoundingClientRect().bottom + 1;"
                           " return [...c.querySelectorAll('.name, .word, .when')].some(e => e.scrollHeight > e.clientHeight + 2 || e.getBoundingClientRect().bottom > end); }).map(c => c.innerText); })()")
                self.assertEqual(cut, [], f"cut off, far={far}")
            self.assertEqual(b.problems, [])

    def test_the_tree_around_somebody_without_known_parents(self):
        with Rig(samples=True) as r, Hands() as b:
            old = r.ask("tree/list", words="Ambrose Vale")["people"][0]["id"]
            r.ask("who/add", name="Test Sister", other=old, sex="F", **{"as": "sibling"})
            t = r.ask("tree/around", person=old)
            self.assertEqual((len(t["siblings"]), [p for p in t["parents"] if p["child"] == old]), (1, []))
            b.begin(r)
            b.go(f"#tree/{old}")
            b.wait("document.querySelector('.kinSpot.ghost')?.innerText.includes('Add a parent') && document.querySelector('.kinSpot.focus')?.innerText.includes('Ambrose') && document.querySelector('.sheet:not(.hidden)')")
            self.assertTrue(b.js("!document.querySelector('#banner:not(.hidden)') && document.querySelectorAll('.ink path').length > 5"), "the page complains, or no line is drawn")
            self.assertEqual(b.problems, [])

    def test_a_copy_and_a_merge(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            b.go("#drives")
            b.press("Make a copy")
            b.folder(self.away)
            b.fill("Name", "Omar's drive")
            b.press("Make the copy")
            b.wait("document.body.innerText.includes('The new copy is complete')", 110)
            self.assertIn("Omar's drive", [c["name"] for c in r.ask("drives/list")["copies"]])
            home = next(p.parent for p in self.away.rglob("archive") if p.is_dir())
            self.assertTrue((home / "START HERE.html").exists())
            # somebody else says something else on the copy
            from kinfolio.core import Archive
            sha = r.ask("find/items", filters={"types": ["photo"]}, limit=1)["items"][0]["sha"]
            r.ask("item/say", sha=sha, kind="title", value="Ours")
            with Archive.open(home) as a:
                a.say(sha, "title", "Theirs", by="Omar")
            before = r.ask("review/counts")["settle"].get("title", 0)
            b.press("Merge with another drive")
            b.folder(home)
            b.press("Merge the two")
            b.wait("document.body.innerText.includes('Both drives are the same now')", 110)
            self.assertEqual(r.ask("review/counts")["settle"]["title"], before + 1)
            b.press("Settle them")
            b.wait("[...document.querySelectorAll('.choice')].some(c => c.textContent.includes('Theirs'))")
            b.click(".choice")
            # one original is damaged here and one is gone: the check names both, and the copy gives them back
            originals = sorted(p for p in (r.data / "archive" / "originals").rglob("*.jpg"))
            good, gone = originals[0].read_bytes(), originals[1].read_bytes()
            originals[0].chmod(0o666)
            originals[1].chmod(0o666)
            originals[0].write_bytes(b"x" * len(good))
            originals[1].unlink()
            b.go("#drives")
            b.press("Full check")
            b.wait("document.body.innerText.includes('1 original damaged') && document.body.innerText.includes('1 original missing')", 60)
            b.press("Repair from another copy")
            b.folder(home)
            b.press("Repair")
            b.wait("document.body.innerText.includes('2 originals put back') && document.body.innerText.includes('Everything is here now')", 60)
            self.assertEqual((originals[0].read_bytes(), originals[1].read_bytes()), (good, gone))
            b.press("Full check")
            b.wait("document.body.innerText.includes('every one was read and is good')", 60)
            self.assertEqual(b.problems, [])

    def test_stop_and_go_on(self):
        with Rig() as r, Hands() as b:
            b.begin(r)
            r.ask("who/set", by="Elena")
            b.go("#add")
            b.fill("Folder", str(SAMPLES / "family"), enter=True)
            b.press("Import")
            b.wait("document.querySelector('.bigJob button')")
            b.js("void (window.stopButton = document.querySelector('.bigJob button'), stopButton.focus())")
            b.js("live.look().then(() => live.look())")
            self.assertTrue(b.js("stopButton.isConnected && document.activeElement === stopButton"), "the Stop button was made anew while the job went on")
            b.key("Enter")
            b.wait("document.body.innerText.includes('was stopped')", 40)
            self.assertLess(r.ask("status")["counts"]["items"], 60)
            b.press("Go on")
            b.wait("document.body.innerText.includes('\u201Cfamily\u201D is in')", 90)
            self.assertEqual(r.ask("status")["counts"]["items"], 60, "the back of a scan is not one more")
            self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
