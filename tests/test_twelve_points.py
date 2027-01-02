"""The whole app, from an empty folder to a second drive: the twelve points of the brief, in order, through the pages as a person would use them.

One archive grows from test to test, so they run in this order and all together:  python -B -m unittest discover -s tests -p "test_twelve*.py"
What the pages did is then looked up in the archive, and compared with tests/samples/truth.json."""
import hashlib
import json
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from browser import Browser, edge
from rig import ROOT, SAMPLES, Rig
from test_ui_flows import Hands

TRUTH = json.loads((SAMPLES / "truth.json").read_text("utf-8"))
LAKE = "samples/family/1978-07 Summer at the lake"
READER = """import json, sys
for line in sys.stdin:
    ask = json.loads(line)
    print(json.dumps({"id": ask["id"], "suggestions": [{"kind": "text", "value": "Dear Clementine, the boat came in", "sure": 0.6}]}), flush=True)
"""


@unittest.skipUnless(edge(), "Edge is not on this computer")
class TwelvePoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.away = Path(tempfile.mkdtemp(prefix="kf-twelve-")).resolve()
        cls.addClassCleanup(shutil.rmtree, cls.away, True)
        cls.home = cls.away / "home"
        cls.before = {p: p.read_bytes() for p in SAMPLES.rglob("*") if p.is_file()}
        cls.problems = []
        cls.start()

    @classmethod
    def start(cls, addons=None):
        cls.r = Rig(data=cls.home, addons=addons).__enter__()
        cls.b = Hands().__enter__()
        cls.b.begin(cls.r)

    @classmethod
    def stop(cls):
        cls.problems += [p for p in cls.b.problems if "/api/import/start" not in p]      # that one asks who is speaking
        cls.b.__exit__(None, None, None)
        cls.r.__exit__(None, None, None)

    @classmethod
    def tearDownClass(cls):
        cls.stop()

    def calm(self, seconds=90):
        """Until every job is over. None may have failed."""
        end = time.monotonic() + seconds
        while any(j["state"] in ("waiting", "running", "stopping") for j in self.r.ask("jobs/list")["jobs"]):
            self.assertLess(time.monotonic(), end, "a job takes too long")
            time.sleep(.1)
        self.assertEqual([j["error"] for j in self.r.ask("jobs/list")["jobs"] if j["state"] == "failed"], [])

    def find(self, limit=200, **filters):
        return self.r.ask("find/items", filters=filters, limit=limit)["items"]

    def person(self, name):
        return next(p["id"] for p in self.r.ask("tree/list", words=name)["people"] if p["name"] == name)

    def noticed(self, words):
        self.b.wait(f"document.getElementById('notice').textContent.includes({json.dumps(words)})", 30)

    def says(self, words, seconds=30):
        self.b.wait(f"document.body.innerText.includes({json.dumps(words)})", seconds)

    # ---- 1

    def test_01_add_a_folder(self):
        r, b = self.r, self.b
        b.press("Add photos", ".welcome")
        b.fill("Folder", str(SAMPLES), enter=True)
        b.wait("document.querySelector('.found')")
        b.press("Import")
        b.fill("Your name", "Elena")
        b.press("This is me")
        self.says("68 new items", 90)
        self.calm()
        self.assertEqual(r.ask("status")["counts"]["items"], 67)              # the back of a scan is not counted apart
        b.go("#add")
        b.wait("document.querySelector('#page').innerText.includes('Added earlier')")
        rows = {i["name"]: i for i in self.find()}
        for name, kind in (("IMG_20190721_160000.heic", "photo"), ("Speech for Marcus 1994.pdf", "document")):
            self.assertEqual(rows[name]["type"], kind)
        self.assertEqual(len(self.find(types=["video"])), 2)
        for i in rows.values():
            code, headers, data = r.fetch("thumb/" + i["sha"])
            self.assertTrue(code == 200 and headers["Content-Type"].startswith("image/") and data, i["name"])
        for sha in {hashlib.sha256(d).hexdigest() for p, d in self.before.items() if p.suffix.lower() in (".jpg", ".heic", ".mp4", ".mov", ".pdf", ".docx")}:
            known = [i["sha"] for i in rows.values()]
            if sha in known:
                self.assertEqual(hashlib.sha256(r.fetch("original/" + sha)[2]).hexdigest(), sha)
        # the same folder again: nothing is doubled
        b.fill("Folder", str(SAMPLES / "family"), enter=True)
        b.wait("document.querySelector('.found')")
        b.js("new Promise(r => setTimeout(r, 300))")
        again = r.finish(r.ask("import/start", folder=str(SAMPLES / "family")))
        self.assertEqual((again["result"]["added"], r.ask("status")["counts"]["items"]), (0, 67))
        self.calm()
        self.assertEqual({p: p.read_bytes() for p in self.before}, self.before, "the folder it came from is as it was")

    # ---- 2

    def test_02_look_and_correct(self):
        r, b = self.r, self.b
        video = self.find(types=["video"])[0]["sha"]
        b.go("#item/" + video)
        b.wait("document.querySelector('video')?.readyState >= 2")
        b.js("(async () => { const v = document.querySelector('video'); v.muted = true; await v.play(); })()")
        b.wait("document.querySelector('video').currentTime > .3")
        pdf = next(i["sha"] for i in self.find(types=["document"]) if i["name"].endswith(".pdf"))
        b.go("#item/" + pdf)
        b.wait("document.querySelector('.sheetOfPaper iframe')")
        docx = next(i["sha"] for i in self.find(types=["document"]) if i["name"].endswith(".docx"))
        b.go("#item/" + docx)
        b.wait("document.querySelector('.paperText')?.textContent.length > 40")
        photo = next(i["sha"] for i in self.find(folder=LAKE) if i["name"] == "lake 4.jpg")       # three people, Elena is one of them
        type(self).photo = photo
        b.go("#item/" + photo)
        b.wait("document.querySelector('.viewer img')?.naturalWidth > 0")
        b.press("Give it a title")
        b.fill("Title", "Three on the pier")
        b.press("Save")
        b.wait("document.querySelector('#page h1')?.textContent.startsWith('Three on the pier')")
        b.press("Correct: Date") if b.js("!!document.querySelector('[aria-label=\"Correct: Date\"]')") else b.js("void [...document.querySelectorAll('.info .fact, .info > *')].find(x => /^Date/.test(x.textContent)).querySelector('button:last-of-type').click()")
        b.fill("Date", "14 July 1978")
        b.press("Save")
        self.says("14 July 1978")
        b.fill("The story", "The boat leaked, and nobody minded.")
        b.press("Keep this story")
        self.says("Told by Elena")
        now = self.find(items=[photo])[0]
        self.assertEqual((now["title"], now["date"]), ("Three on the pier", "1978-07-14"))

    # ---- 3

    def test_03_the_tree_and_who_is_who(self):
        r, b = self.r, self.b
        b.go("#add")
        b.wait("[...document.querySelectorAll('#page button')].some(x => x.textContent === 'Bring it in')")
        b.js("void [...document.querySelectorAll('#page .item, #page .row')].find(x => x.textContent.includes('vale and marsh.ged') && x.querySelector('button')).setAttribute('data-old', 1)")
        b.press("Bring it in", "[data-old]")
        self.says("The family tree is in", 60)
        self.assertEqual(r.ask("tree/list")["total"], 25)
        b.go("#tree")
        for who in dict.fromkeys(a for a, _, _ in TRUTH["relations"]):      # who are you? Every relation as it is true
            r.ask("who/set", by=who, me=self.person(who))
            for me, other, word in TRUTH["relations"]:
                if me == who:
                    self.assertEqual(r.ask("tree/relation", person=self.person(other))["word"], word, f"{other} to {me}")
        r.ask("who/set", by="Elena", me=None)
        b.go("#tree")
        b.js("void whoDialog()")
        b.fill("Find yourself in the family tree", "Elena Marsh", enter=True)
        b.press("This is me")
        self.says("your mother")
        letter = next(i["sha"] for i in self.find(words="letter") if i["name"].startswith("letter from Ida"))
        type(self).letter = letter
        b.go("#item/" + letter)
        b.js("void document.querySelectorAll('#page details').forEach(d => { d.open = true; })")
        for label, box, who in (("Add: Written by", "Who wrote it?", "Ida Vale"), ("Add: About", "Who is it about?", "Marcus Marsh")):
            b.press(label)
            b.fill(box, who, enter=True)
            b.wait(f"document.querySelector('.info').innerText.includes({json.dumps(who)})")
        for role, who in (("wrote", "Ida Vale"), ("about", "Marcus Marsh")):
            self.assertEqual([i["sha"] for i in self.find(people=[self.person(who)], role=role)], [letter])
        b.go(f"#person/{self.person('Ida Vale')}/writings")
        self.says("letter from Ida 1961.jpg")

    # ---- 4

    def test_04_name_the_faces(self):
        r, b = self.r, self.b

        def true(sha, box):
            i = self.find(items=[sha])[0]
            for path, t in TRUTH["files"].items():
                if path.endswith("/" + i["name"]):
                    for f in t.get("faces", ()):
                        x, y = box[0] + box[2] / 2, box[1] + box[3] / 2
                        if f["box"][0] < x < f["box"][0] + f["box"][2] and f["box"][1] < y < f["box"][1] + f["box"][3]:
                            return f["person"]
            return None

        b.go("#faces")
        named, most = 0, 0
        for _ in range(20):
            b.js("new Promise(r => setTimeout(r, 300))")
            if not r.ask("faces/groups", limit=1)["groups"]:
                break
            b.wait("document.querySelector('.naming .faceTicks') && document.querySelector('.naming [role=combobox]')")
            seen = {}       # who it is, as somebody who knows them all would see
            shown = b.js("[...document.querySelectorAll('.naming .faceTicks img')].map(i => i.src.split('?')[0].split('/').slice(-3, -1))")
            for sha, key in shown:
                name = true(sha, next(f for f in r.ask("item/get", sha=sha)["faces"] if f["face"] == key)["box"])
                seen[name] = seen.get(name, 0) + bool(name)
            who = max(seen, key=seen.get)
            most = max(most, len(shown))
            if who:
                b.fill("Find someone in the family, or add a new person", who, enter=True)
                self.noticed(who)
                named += 1
            else:
                b.press("SpaceSkip") if b.js("[...document.querySelectorAll('button')].some(x => x.textContent.trim() === 'SpaceSkip')") else b.key(" ")
            self.calm()
        self.assertGreater(named, 4)
        self.assertGreater(most, 3, "many faces with one answer")
        # guesses, a whole person at once
        b.go("#faces/check")
        b.js("new Promise(r => setTimeout(r, 500))")
        if b.js("!!document.querySelector('.oneCheck .change')"):
            b.click(".oneCheck .change")
            b.wait("document.querySelector('.oneCheck').textContent.includes('done')")
        wrong, right = [], 0
        for i in self.find(types=["photo", "video"]):
            for f in r.ask("item/get", sha=i["sha"])["faces"]:
                want = true(i["sha"], f["box"]) if f.get("name") and i["type"] == "photo" and not i["turn"] else None
                if want:
                    right += f["name"] == want
                    wrong += [(i["name"], f["name"], want, f["status"])] if f["name"] != want else []
        self.assertEqual(wrong, [])
        self.assertGreater(right, 30)
        self.assertTrue([f for v in self.find(types=["video"]) for f in r.ask("item/get", sha=v["sha"])["faces"]], "faces in videos")
        b.go("#person/" + self.person("Ida Vale"))
        b.wait("[...document.querySelectorAll('.chapter .tile img')].some(i => i.naturalWidth > 0)")

    # ---- 5

    def test_05_places_events_and_many_at_once(self):
        r, b = self.r, self.b
        lat, lon = TRUTH["places"]["Lake house"]
        b.go("#places")
        b.press("New place")
        b.fill("Name", "Lake house")
        b.click("dialog[open] summary")
        b.fill("North", str(lat))
        b.fill("East", str(lon))
        b.press("Save")
        b.wait("document.querySelector('#page h1')?.textContent === 'Lake house'")
        self.calm()
        lake = next(t for t in r.ask("thing/list", kind="place")["things"] if t["name"] == "Lake house")
        self.assertGreater(lake["count"], 2, "photos with that position belong to it by themselves")
        # an offered group: one is unticked, the rest gets an event, a place and a date, with one undo
        key = next(g["key"] for g in r.ask("groups/offers", limit=60)["groups"] if g["title"].startswith("1978-07 Summer"))
        shas = r.ask("groups/items", key=key)["items"]
        b.js(f"void (location.hash = address('groups', [{json.dumps(key)}]).slice(1))")
        b.wait("document.querySelector('.chooseBar .change')")
        b.click(".tile input[type=checkbox]")
        b.press("Tag these")
        b.fill("What was it?", "Summer at the lake", enter=True)
        b.fill("Where?", "Lake house", enter=True)
        b.fill("Date", "July 1978")
        b.press(f"Tag all {len(shas) - 1}")
        self.noticed("Summer at the lake")
        self.assertEqual(len(self.find(folder=LAKE, missing=["event"])), 1)
        event = r.ask("thing/list", kind="event")["things"][0]
        self.assertEqual((event["date"], r.ask("thing/get", id=event["id"])["place"]["name"]), ("1978-07", "Lake house"), "a new event was then and there")
        b.undo()
        self.assertEqual(len(self.find(folder=LAKE, missing=["event"])), len(shas))
        b.go("#find?f=" + b.js(f"encodeURIComponent(JSON.stringify({{ folder: {json.dumps(LAKE)} }}))"))
        b.press(f"Tick all {len(shas)}")
        b.press("Tag these")
        b.fill("What was it?", "Summer at the lake", enter=True)
        b.press(f"Tag all {len(shas)}")
        self.noticed("Summer at the lake")
        self.assertEqual(len(self.find(folder=LAKE, missing=["event"])), 0)
        self.assertEqual([t["name"] for t in r.ask("thing/list", kind="event")["things"]], ["Summer at the lake"], "not made twice")
        b.press("Tick all " + str(len(shas))) if b.js(f"[...document.querySelectorAll('button')].some(x => x.textContent.trim() === 'Tick all {len(shas)}')") else None
        b.press("Save as an album")
        b.fill("Name", "The lake")
        b.press("Fill it by itself")
        b.press("Save the album")
        b.wait("document.querySelector('#page h1')?.textContent === 'The lake'")
        self.assertEqual(r.ask("thing/list", kind="group")["things"][0]["count"], len(shas))

    # ---- 6

    def test_06_filters_together(self):
        b = self.b
        b.go("#find")

        def narrow(words):
            find = f"[...document.querySelectorAll('.facet')].find(x => x.textContent.startsWith({json.dumps(words)}))"
            b.wait(find)
            b.js(f"void (({find}).querySelector('input') || {find}).click()")
            b.js("new Promise(r => setTimeout(r, 700))")
        for words in ("Elena Marsh", "1970s", "Summer at the lake", "Photos"):
            narrow(words)
        b.fill("Words", "boat", enter=True)
        b.wait("document.querySelector('.chips.active')?.innerText.includes('boat') && document.querySelectorAll('.p-find .tile').length === 1")
        chips = b.js("document.querySelector('.chips.active').innerText")
        for words in ("1 item", "Elena Marsh", "Summer at the lake", "1970 to 1979", "photos"):
            self.assertIn(words, chips)
        self.assertIn(self.photo, b.js("document.querySelector('.p-find .tile a').href"))
        lake = next(t["id"] for t in self.r.ask("thing/list", kind="place")["things"] if t["name"] == "Lake house")
        both = self.find(places=[lake], people=[self.person("Elena Marsh")])
        self.assertTrue(both)
        self.assertLess(len(both), len(self.find(places=[lake])))

    # ---- 7

    def test_07_what_the_papers_say(self):
        r, b = self.r, self.b
        b.go("#item/" + self.letter)
        b.js("void document.querySelectorAll('#page details').forEach(d => { d.open = true; })")
        self.says("The tools that read print and handwriting are not on this drive")
        b.fill("What is written on it", "Port Merrin, 9 August 1961. Elena has found a starfish and calls it Winston.")
        b.press("Save the text")
        self.noticed("The text is saved")
        self.assertEqual([i["sha"] for i in self.find(words="starfish winston")], [self.letter])
        b.go("#settings")
        b.wait("document.querySelector('#p-settings').innerText.split('not on this drive').length >= 4")
        # with a made-up reader in tools/addons, and one that says it uses the internet
        self.calm()
        type(self).stop()
        for name, online in (("made-up", False), ("zz-far-away", True)):
            folder = self.away / ("near" if not online else "far") / name
            folder.mkdir(parents=True)
            (folder / "run.py").write_text(READER, "utf-8")
            (folder / "addon.json").write_text(json.dumps({"name": name, "version": "1", "job": "handwriting", "command": ["{python}", "run.py"], "online": online}), "utf-8")
        other = next(i["sha"] for i in self.find_after("near") if i["sha"] != self.letter)
        r, b = self.r, self.b
        b.go("#item/" + other)
        b.js("void document.querySelectorAll('#page details').forEach(d => { d.open = true; })")
        b.press("Read the handwriting")
        self.says("Compare it with the", 40)
        self.assertEqual(r.ask("paper/get", sha=other)["text"]["status"], "suggested")
        b.press("It is right as it is")
        b.wait("!document.body.innerText.includes('Compare it with the')")
        self.assertEqual(r.ask("paper/get", sha=other)["text"]["value"], "Dear Clementine, the boat came in")
        type(self).stop()
        third = next(i["sha"] for i in self.find_after("far") if i["sha"] not in (self.letter, other))
        r, b = self.r, self.b
        b.go("#item/" + third)
        b.js("void document.querySelectorAll('#page details').forEach(d => { d.open = true; })")
        b.press("Read the handwriting")
        self.says("This tool uses the internet")
        b.press("Don\u2019t send anything")
        self.assertIsNone(r.ask("paper/get", sha=third)["text"], "nothing is read without a yes")
        b.press("Read the handwriting")
        b.press("Send it, this once")
        self.says("Compare it with the", 40)
        b.press("Throw it away")
        b.wait("!document.body.innerText.includes('Compare it with the')")
        type(self).stop()
        type(self).start()

    def find_after(self, addons):
        type(self).start(self.away / addons)
        return self.find(types=["photo"], folder="samples/family/To sort")

    # ---- 8

    def test_08_guesses(self):
        r, b = self.r, self.b
        for i in self.find():
            for f in r.ask("item/get", sha=i["sha"])["faces"]:
                if f.get("status") == "probably":
                    self.assertGreaterEqual(f["sure"], .9)
                elif f.get("status") == "suggested":
                    self.assertLess(f["sure"], .9)
        count = r.ask("review/counts")["suggested"]["date"]
        self.assertGreater(count, 5)
        b.go("#review")
        b.press(b.js("[...document.querySelectorAll('#page a')].find(x => x.textContent.includes('Dates')).textContent.trim()"))
        b.click("#page input[type=checkbox]")       # one is not right
        b.press(f"Yes to the {count - 1} ticked")
        b.wait(f"document.querySelector('#page').innerText.includes('1 to go') || document.querySelectorAll('#page input[type=checkbox]').length === 1")
        self.assertEqual(r.ask("review/counts")["suggested"]["date"], 1)

    # ---- 9

    def test_09_a_copy_a_check_and_a_repair(self):
        r, b = self.r, self.b
        other = self.away / "omar"
        other.mkdir()
        type(self).other = other
        b.go("#drives")
        b.press("Change", ".drive")
        b.fill("Name", "Elena's drive")
        b.fill("Who has it", "Elena")
        b.fill("Where it is", "in the desk")
        b.press("Save")
        self.says("in the desk")
        b.press("Make a copy")
        b.folder(other)
        b.fill("Name", "Omar's drive")
        b.fill("Who gets it", "Omar")
        b.fill("Where it will be", "at the coast")
        b.press("Make the copy")
        self.says("The new copy is complete", 110)
        self.assertEqual({(c["name"], c["holder"], c["where"]) for c in r.ask("drives/list")["copies"]}, {("Elena's drive", "Elena", "in the desk"), ("Omar's drive", "Omar", "at the coast")})
        damaged, gone = sorted((self.home / "archive" / "originals").rglob("*.jpg"))[:2]
        good = damaged.read_bytes(), gone.read_bytes()
        raw = bytearray(good[0])
        raw[len(raw) // 2] ^= 1         # one bit
        damaged.chmod(0o666)
        gone.chmod(0o666)
        damaged.write_bytes(raw)
        gone.unlink()
        b.press("Full check")
        b.wait("document.body.innerText.includes('1 original damaged') && document.body.innerText.includes('1 original missing')", 60)
        b.press("Repair from another copy")
        b.folder(other)
        b.press("Repair")
        self.says("2 originals put back", 60)
        self.assertEqual((damaged.read_bytes(), gone.read_bytes()), good)
        self.assertNotIn("1 original damaged", b.js("document.body.innerText"), "the check from before the repair is no longer shown")
        b.press("Full check")
        self.says("All 68 items are here and every one was read and is good", 60)

    # ---- 10

    def test_10_two_drives_become_one(self):
        r, b = self.r, self.b
        import kinfolio  # noqa: F401  it names lib/
        from PIL import Image
        extra = self.away / "kite"
        extra.mkdir()
        Image.effect_noise((900, 600), 60).convert("RGB").save(extra / "kite 1999.jpg")
        with Rig(data=self.other) as o:        # Omar works on his own drive
            o.ask("who/set", by="Omar", me=None)
            o.finish(o.ask("import/start", folder=str(extra)))
            while any(j["state"] in ("waiting", "running") for j in o.ask("jobs/list")["jobs"]):
                time.sleep(.1)
            o.ask("item/say", sha=self.photo, kind="title", value="On the landing stage")
        (self.other / "server-output.txt").unlink(missing_ok=True)
        r.ask("item/say", sha=self.letter, kind="title", value="The starfish letter")
        b.go("#drives")
        b.press("Merge with another drive")
        b.folder(self.other)
        self.says("Merge with Omar's drive")
        b.press("Merge the two")
        self.says("Both drives are the same now", 110)
        self.calm()

        def holds(home):
            facts = {line for f in (home / "archive" / "facts").rglob("*.jsonl") for line in f.read_text("utf-8").splitlines()}
            return {hashlib.sha256(p.read_bytes()).hexdigest() for p in (home / "archive" / "originals").rglob("*") if p.is_file()}, facts
        here, there = holds(self.home), holds(self.other)
        self.assertEqual((len(here[0]), here[0] == there[0]), (69, True))
        self.assertEqual(here[1] ^ there[1], set(), "the same is known on both")
        b.press("Settle them")
        b.wait("document.querySelectorAll('.choice').length === 2")
        self.assertEqual({len(self.find(words=w)) for w in ("landing stage", "three pier")}, {1})
        b.press(b.js("[...document.querySelectorAll('.choice')].find(x => x.textContent.includes('Three on the pier')).textContent.trim()"))
        b.wait("document.querySelectorAll('.choice').length === 0")
        self.assertEqual(self.find(items=[self.photo])[0]["title"], "Three on the pier")

    # ---- 11

    def test_11_improved_and_similar(self):
        r, b = self.r, self.b
        original = r.fetch("original/" + self.photo)[2]
        b.go("#item/" + self.photo)
        b.wait("document.querySelector('.viewer img')?.naturalWidth > 0")
        b.press("Improve")
        b.click("dialog[open] input[type=checkbox]")
        b.wait("document.querySelector('dialog[open] .compare img')?.naturalWidth > 0", 40)
        b.press("Keep this version")
        b.wait("document.querySelector('.betterOne')", 40)
        self.assertEqual((len(r.ask("item/get", sha=self.photo)["better"]), r.fetch("original/" + self.photo)[2] == original), (1, True))
        b.go("#groups")
        b.press("Find similar scenes")
        b.wait("location.hash.includes('scene') && document.querySelector('.offer')", 60)
        groups = r.ask("groups/offers", limit=100)["groups"]
        self.assertTrue([g for g in groups if g["kind"] == "event"], "likely events")
        scenes = [g for g in groups if g["kind"] == "scene"]
        self.assertTrue(scenes)
        self.assertLess(max(g["count"] for g in scenes), 15)

    # ---- 12

    def test_12_for_whoever_finds_it(self):
        r, b = self.r, self.b
        b.go("#drives")
        b.fill("If found, please return to", "Elena Marsh\n1 Harbour Road, Penhallow")
        b.press("Save")
        self.noticed("Written on the drive")
        self.assertIn("1 Harbour Road, Penhallow", (self.home / "IF FOUND, PLEASE RETURN TO.txt").read_text("utf-8"))
        b.press("Write them again now")
        self.calm()
        self.assertFalse(r.ask("viewer/state")["changed"])
        self.says("up to date")
        ida = self.person("Ida Vale")
        for home in (self.home, self.other):        # (the program with its guide goes along too: test_archive_whole.py)
            self.assertTrue((home / "archive" / "FORMAT.md").exists() and (home / "archive" / "READ ME.txt").exists())
        guide = (ROOT / "docs" / "GUIDE.md").read_text("utf-8")
        self.assertIn("START HERE.html", guide)
        self.assertEqual(self.problems + self.b.problems, [])
        place = self.away / "found on a shelf #1"          # moved, and without the program
        place.mkdir()
        for page in ("START HERE.html", "KinFolio Viewer.html"):
            shutil.copy(self.home / page, place)
        for part in ("viewer", "archive"):
            shutil.copytree(self.home / part, place / part, ignore=shutil.ignore_patterns("in-use.lock"))
        with Browser() as v:
            v.open((place / "START HERE.html").as_uri())
            v.wait("document.getElementById('found')?.innerText.includes('1 Harbour Road')")
            v.click("#viewer a")
            v.wait("document.querySelector('.kinSpot')")
            v.js(f"void (location.hash = '#person/{ida}')")
            v.wait("[...document.querySelectorAll('.chapter .tile img')].some(i => i.naturalWidth > 0)")
            self.assertIn("Ida Vale", v.js("document.querySelector('#main h1').textContent"))
            v.js("void (location.hash = '#find/starfish')")
            v.wait("document.querySelector('#main').innerText.includes('The starfish letter')", 30)
            self.assertEqual(v.problems, [])


if __name__ == "__main__":
    unittest.main()
