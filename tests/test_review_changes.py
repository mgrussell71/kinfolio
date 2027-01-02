"""What the curator asked for after going through the whole app: the Chronicle from now back, My timeline, and the order of Settings."""
import http.server
import json
import os
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

from browser import edge
import browser
from rig import Rig
from test_ui_flows import Hands

TITLES = "[...document.querySelectorAll('.t-stay h2')].map(h => h.textContent)"


class Lookup(http.server.BaseHTTPRequestHandler):
    """A made-up address service, which remembers what it was asked."""
    asked: list = []

    def do_GET(self):
        one = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        Lookup.asked.append((one, dict(self.headers)))
        street = one["address"][0].split(",")[0].upper()
        those = [] if "GONE" in street else [f"{street}, ALPHA, OH"] if "TWO" not in street else [f"{street}, ALPHA, OH", f"{street}, BETA, OH"]
        data = b"<html>" if "BROKEN" in street else json.dumps({"result": {"addressMatches": [{"matchedAddress": a, "coordinates": {"x": -81.5 - i, "y": 41.1 + i}} for i, a in enumerate(those)]}}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def lookup_service(test) -> None:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Lookup)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Lookup.asked.clear()
    os.environ["KINFOLIO_LOOKUP"] = f"http://127.0.0.1:{server.server_port}/"
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    test.addCleanup(os.environ.pop, "KINFOLIO_LOOKUP", None)


class Address(unittest.TestCase):
    def test_an_address_is_kept_found_and_taken_away(self):
        with Rig(samples=True) as r:
            id_ = r.ask("thing/new", kind="place", name="The blue house", address="12 Made Up Lane, Alpha, Ohio")["id"]
            self.assertEqual(r.ask("thing/get", id=id_)["address"], "12 Made Up Lane, Alpha, Ohio")
            self.assertEqual([n["id"] for n in r.ask("find/names", words="made up", kinds=["place"])["names"]], [id_])
            self.assertEqual(next(p for p in r.ask("places/map")["nowhere"] if p["id"] == id_)["address"], "12 Made Up Lane, Alpha, Ohio")
            r.ask("thing/say", id=id_, kind="address", value="", replace=True)
            self.assertIsNone(r.ask("thing/get", id=id_)["address"])
            self.assertEqual(r.ask("find/names", words="made up", kinds=["place"])["names"], [])

    def test_only_the_address_is_sent(self):
        lookup_service(self)
        with Rig(samples=True) as r:
            self.assertEqual(r.ask("places/lookup", address="12 Made Up Lane,  Alpha")["found"], [{"address": "12 MADE UP LANE, ALPHA, OH", "lat": 41.1, "lon": -81.5}])
            (asked, headers), = Lookup.asked
            self.assertEqual(asked, {"address": ["12 Made Up Lane, Alpha"], "benchmark": ["Public_AR_Current"], "format": ["json"]})
            self.assertEqual(headers["User-Agent"], "KinFolio")
            for wrong, says in (("x", "whole address"), ("1 Broken Road", "can't read")):
                with self.assertRaisesRegex(Exception, says):
                    r.ask("places/lookup", address=wrong)


class KeptUpToDate(unittest.TestCase):
    """START HERE and the Viewer are kept up to date without anybody asking."""

    def test_written_when_it_is_quiet_and_never_in_the_way(self):
        import shutil
        import tempfile
        import time
        from pathlib import Path
        from kinfolio import web
        from kinfolio.web import viewer
        root = Path(tempfile.mkdtemp(prefix="kf-pages-"))
        self.addCleanup(shutil.rmtree, root, True)
        web.load()
        k = web.Desk(Path(__file__).resolve().parents[1], root, {}, "0" * 32)
        k.open()
        self.addCleanup(k.close)
        k.who.set(by="Ruth")
        keeper = viewer.Keeper(k, after=100)

        def ended():
            end = time.monotonic() + 60
            while k.jobs.state(keeper.job) in ("waiting", "running", "stopping") and time.monotonic() < end:
                time.sleep(.05)
            return k.jobs.state(keeper.job)
        self.assertEqual([keeper.look(n) for n in (0, 50, 99)], [False] * 3)
        self.assertTrue(keeper.look(101))
        self.assertEqual((k.jobs.running, k.jobs.list()), ({}, []), "it is not shown, and does not keep KinFolio from closing")
        self.assertEqual(ended(), "done")
        self.assertTrue((root / "START HERE.html").exists() and (root / "KinFolio Viewer.html").exists() and not viewer.changed(k.a, k.root))
        self.assertFalse(keeper.look(300) or keeper.look(600), "nothing changed")
        k.a.new("place", "Lake house", by="Ruth")
        self.assertFalse(keeper.look(700) or keeper.look(750))
        begun, go = threading.Event(), threading.Event()
        k.jobs.add("Adding", lambda job: (begun.set(), go.wait(20)))
        begun.wait(20)
        self.assertFalse(keeper.look(900), "other work first")
        go.set()
        while k.jobs.running:
            time.sleep(.05)
        self.assertFalse(keeper.look(950))
        slow = threading.Event()
        real, viewer._Viewer.write = viewer._Viewer.write, lambda self_: [slow.set(), [(time.sleep(.02), self_.job.check()) for _ in range(1000)]]
        try:
            self.assertTrue(keeper.look(1001))
            slow.wait(20)
            job = k.jobs.add("Adding", lambda job: "added")["job"]      # somebody wants something: this stops
            self.assertEqual(ended(), "stopped")
            while k.jobs.state(job) != "done":
                time.sleep(.05)
        finally:
            viewer._Viewer.write = real
        self.assertTrue(keeper.look(1002), "and then tries again")
        self.assertEqual(ended(), "done")

    def test_the_links_open_one_of_two_pages(self):
        import tempfile
        from pathlib import Path
        opened = Path(tempfile.mkdtemp(prefix="kf-opened-")) / "opened.txt"
        os.environ["KINFOLIO_OPENED"] = str(opened)
        self.addCleanup(os.environ.pop, "KINFOLIO_OPENED", None)
        with Rig(samples=True) as r, browser.Browser() as b:
            with self.assertRaisesRegex(Exception, "not written yet"):
                r.ask("viewer/open", page="viewer")
            r.finish(r.ask("viewer/write"))
            b.open(r.address)
            b.wait("document.querySelector('#page h1, .kinSpot')")
            b.js("void (location.hash = '#drives')")
            b.press_found("[...document.querySelectorAll('#page button')].find(x => x.textContent === 'Open the start page')")
            b.press_found("[...document.querySelectorAll('#page button')].find(x => x.textContent === 'Open the Viewer')")
            b.js("new Promise(r => setTimeout(r, 500))")
            self.assertEqual(opened.read_text("utf-8").split("\n")[:2], ["START HERE.html", "KinFolio Viewer.html"])
            for wrong in ("../archive/archive.json", "C:\\Windows\\notepad.exe", ""):
                with self.assertRaises(Exception):
                    r.ask("viewer/open", page=wrong)
            self.assertEqual(b.problems, [])


class Order(unittest.TestCase):
    def test_back_through_time_is_the_same_the_other_way_round(self):
        with Rig(samples=True) as r:
            for at in ("", "197X", "1978", "1978-07"):
                old, new = r.ask("time/page", at=at), r.ask("time/page", at=at, newest=True)
                self.assertEqual([p["at"] for p in new["parts"]], [p["at"] for p in old["parts"]][::-1], at)
                self.assertEqual(new["total"], old["total"])
                for p, q in zip(new["parts"], old["parts"][::-1]):
                    self.assertEqual(p["events"], q["events"][::-1])
                self.assertEqual((new["before"], new["after"]), (old["before"], old["after"]), "Earlier stays earlier")
            day = "1993-08-08"
            self.assertEqual(r.ask("time/page", at=day, newest=True), r.ask("time/page", at=day), "a day runs from morning to evening")

    def test_of_many_births_the_latest_are_shown_first(self):
        from kinfolio.web import timeline
        found = {"level": "all", "at": "", "events": [], "parts": [], "milestones": [{"home": str(y), "kind": "born"} for y in range(1900, 1910)][::-1]}
        timeline._some(found)
        self.assertEqual(found["milestones"][0]["home"], "1909")
        self.assertNotIn("1900", [m["home"] for m in found["milestones"]])


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Pages(unittest.TestCase):
    def start(self, width=1280, height=860):
        r = Rig(samples=True)
        r.__enter__()
        self.addCleanup(r.__exit__, None, None, None)
        b = Hands(width, height)
        b.__enter__()
        self.addCleanup(b.__exit__, None, None, None)
        b.begin(r)
        return r, b

    def test_the_chronicle_starts_now_and_can_be_turned_round(self):
        r, b = self.start()
        b.go("#chronicle")
        b.wait("document.querySelector('.t-event')")
        decades = lambda: [t for t in b.js(TITLES) if t.endswith("0s") and t[:4].isdigit()]  # noqa: E731
        self.assertEqual(decades(), sorted(decades(), reverse=True))
        self.assertEqual(b.js(TITLES)[-1], "No date", "what has no date comes last")
        self.assertIn("Nothing from the 1920s yet", b.js("document.querySelector('.t-thread').textContent"))
        self.assertRegex(b.js("document.querySelector('#page .head').textContent"), r"from the (1\d\d0)s to the 20\d0s")
        b.js("void [...document.querySelectorAll('#page .seg label')].find(l => l.textContent === 'Oldest first').querySelector('input').click()")
        b.wait(f"{TITLES}.filter(t => /^\\d{{4}}s$/.test(t))[0] < '1950s'")
        self.assertEqual(decades(), sorted(decades()))
        b.go("#time/1978")          # it is remembered, also on other pages of time
        b.wait("document.querySelector('#page h1')?.textContent === '1978' && document.querySelector('.t-stay')")
        self.assertEqual(b.js("document.querySelector('#page .seg input:checked').value"), "old")
        self.assertEqual(b.problems, [])

    def test_an_address_finds_its_place_on_the_map(self):
        lookup_service(self)
        r, b = self.start()
        b.go("#places")
        b.press("New place")
        b.wait("document.querySelector('dialog[open] input[aria-label=Address]')")
        box = lambda name, value: b.js(f"void (document.querySelector('dialog[open] input[aria-label=\"{name}\"]').value = '{value}')")  # noqa: E731
        box("Name", "The blue house")
        box("Address", "9 Gone Street")
        b.press("Find on map", "dialog[open]")
        b.wait("document.querySelector('dialog[open]').innerText.includes('Not found')")
        box("Address", "2 Two Street")
        b.press("Find on map", "dialog[open]")
        b.press("2 TWO STREET, BETA, OH", "dialog[open]")
        b.wait("document.querySelector('dialog[open] input[aria-label=North]').value === '42.1'")
        b.press("Save", "dialog[open]")
        b.wait("document.querySelector('#page h1')?.textContent === 'The blue house' && document.getElementById('page').innerText.includes('2 Two Street')")
        place = r.ask("thing/list", kind="place", words="blue house")["things"][0]
        self.assertEqual((place["address"], place["lat"], place["lon"]), ("2 Two Street", 42.1, -82.5))
        self.assertEqual(b.problems, [])

    def test_my_timeline_is_my_own_life(self):
        r, b = self.start()
        b.go("#chronicle")
        b.wait("document.querySelector('.t-event')")
        b.press("My timeline")
        me = r.ask("status")["me"]["id"]
        b.wait(f"location.hash === '#person/{me}' && document.querySelector('#page h1')?.textContent === 'Elena Marsh'")
        r.ask("who/set", looking=True)
        b.js("void live.look()")
        b.go("#chronicle")
        b.wait("document.querySelector('.t-event') && !live.now.me")
        b.press("My timeline")
        b.wait("document.querySelector('dialog[open] h2')?.textContent === 'Who are you?'")

    def test_settings_begin_with_updates_and_name_each_tool_once(self):
        r, b = self.start()
        b.go("#settings")
        b.wait("document.querySelector('#parts [data-job=scenes]')")
        self.assertEqual(b.js("[...document.querySelectorAll('#p-settings section > h2')].map(h => h.textContent)"),
                         ["Updates", "You", "Appearance", "Software on this drive", "Recent changes you can undo"])
        names = b.js("[...document.querySelectorAll('#parts .item .h')].map(h => h.textContent)")
        self.assertEqual(len(names), len(set(names)), names)
        self.assertLess(names.index("Face models"), names.index("NumPy"))
        self.assertEqual(b.js("[...document.querySelectorAll('#parts [data-part=face-models]')].length"), 1)
        self.assertEqual(b.problems, [])


class QuickTags(unittest.TestCase):
    @unittest.skipUnless(browser.edge(), "Edge is not on this computer")
    def test_the_keys_do_nothing_until_they_are_set_up(self):
        with Rig(samples=True) as r, Hands() as b:
            lake = r.ask("thing/new", kind="place", name="The blue house")["id"]
            sha = r.ask("find/items", limit=1)["items"][0]["sha"]
            r.ask("many/apply", items=[sha], changes=[{"kind": "place", "key": lake}], label="x")
            b.begin(r)
            b.go("#photos")
            b.wait("document.querySelector('.f-start') && document.querySelector('.tile')")
            self.assertFalse(b.js("!!document.querySelector('.f-rack')"))
            self.assertFalse(r.ask("rack/list")["ready"])
            before = len(r.ask("many/recent")["changes"])
            b.js("void document.querySelector('.tile').focus()")
            b.key("1")
            b.js("new Promise(r => setTimeout(r, 400))")
            self.assertEqual(len(r.ask("many/recent")["changes"]), before)
            self.assertFalse(b.js("!!document.querySelector('dialog[open]')"))
            b.press("Set up")
            b.wait("document.querySelector('.f-rack [data-key=k0]')")
            got = r.ask("rack/list")
            self.assertEqual((got["ready"], got["rack"][0]["label"]), (True, "The blue house"))
            r.ask("rack/set", number=1, change=None)
            self.assertIsNone(r.ask("rack/start")["rack"][0], "filled in once only")
            self.assertEqual(b.problems, [])


class Adding(unittest.TestCase):
    def test_names_that_say_nothing(self):
        from kinfolio.core import clues
        for name in ("DCIM", "New folder", "New folder (2)", "Scans 2", "100APPLE", "x/Camera Roll", "12", "Photos", "To sort", "."):
            self.assertTrue(clues.says_nothing(name), name)
        for name in ("Christmas 1987", "Summer at the lake", "x/Wedding", "1978-07 Lake", "Scans of Ida", "Old album", "1987"):
            self.assertFalse(clues.says_nothing(name), name)

    def test_what_is_left_out_and_what_is_left_to_do(self):
        with Rig(samples=True) as r, tempfile.TemporaryDirectory(prefix="kf-left-") as folder:
            (Path(folder) / "sub").mkdir()
            for name, data in (("sub/tool.exe", b"x"), ("box.zip", b"x"), ("empty.jpg", b""), ("letter.txt", b"Dear Ida")):
                (Path(folder) / name).write_bytes(data)
            seen = r.ask("import/look", folder=folder)
            self.assertEqual((seen["other"], seen["by_type"]), (3, {"document": 1}))
            self.assertEqual({x["name"]: x["why"] for x in seen["left"]}["empty.jpg"], "the file is empty")
            self.assertIn("sub/tool.exe", [x["name"] for x in seen["left"]])
            offers = r.ask("groups/offers", kinds=["folder"])["groups"]
            self.assertFalse({"Camera", "Phone", "To sort"} & {g["title"] for g in offers}, offers)

            todo = r.ask("import/todo")["imports"]
            self.assertEqual(len(todo), 1)
            one = todo[0]
            self.assertEqual(one["left"]["dates"], r.ask("find/items", filters={"import": one["id"], "missing": ["date"], "types": ["photo", "video"], "pairs": False}, limit=1)["total"])
            sha = r.ask("find/items", filters={"import": one["id"], "missing": ["date"], "types": ["photo", "video"]}, limit=1)["items"][0]["sha"]
            r.ask("item/say", sha=sha, kind="date", value="1950", replace=True)
            self.assertEqual(r.ask("import/todo")["imports"][0]["left"]["dates"], one["left"]["dates"] - 1, "it goes down by itself")
            # somebody says what one group is, without a photo that doesn't belong: the group is done
            group = max(r.ask("groups/offers", kinds=["event"])["groups"], key=lambda g: g["bare"])
            before = r.ask("import/todo")["imports"][0]["left"]
            those = r.ask("groups/items", key=group["key"])["items"]
            event = r.ask("thing/new", kind="event", name="A day out")["id"]
            r.ask("many/apply", items=those[1:], changes=[{"kind": "event", "key": event}], label="x")
            self.assertEqual(r.ask("import/todo")["imports"][0]["left"].get("events", 0), before["events"] - 1)
            for group in r.ask("groups/offers", kinds=["alike"])["groups"]:
                r.ask("many/apply", items=r.ask("groups/items", key=group["key"])["items"], changes=[{"kind": "event", "key": event}], label="x")
            self.assertNotIn("alike", r.ask("import/todo")["imports"][0]["left"], "all of them have something said")
            for what in one["left"]:
                r.ask("import/done", **{"import": one["id"], "what": what})
            self.assertEqual(r.ask("import/todo")["imports"], [])

    @unittest.skipUnless(browser.edge(), "Edge is not on this computer")
    def test_the_page(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            b.go("#add")
            b.wait("document.querySelector('.a-todo .item')")
            self.assertIn("61 files", b.js("document.querySelector('.a-todo').innerText"))
            b.fill("Folder", str(Path(__file__).parent / "samples" / "odd"), enter=True)
            b.wait("document.querySelector('.a-left')")
            self.assertFalse(b.js("[...document.querySelectorAll('#addBox input')].length > 1"), "no box for a name")
            self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
