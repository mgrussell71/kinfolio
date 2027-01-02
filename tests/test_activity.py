"""The activity log, made from the facts, and the technical log."""
import csv
import io
import json
import base64
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from browser import edge
from rig import Rig
from test_ui_flows import Hands

from kinfolio import logs


class Activity(unittest.TestCase):
    def test_one_line_for_each_action(self):
        with Rig(samples=True) as r:
            lake = r.ask("thing/new", kind="place", name="The blue house", address="=12 Made Up Lane")["id"]
            shas = [i["sha"] for i in r.ask("find/items", limit=3)["items"]]
            batch = r.ask("many/apply", items=shas, changes=[{"kind": "place", "key": lake}], label="At the blue house")["batch"]
            got = r.ask("activity/list")
            what = [a["what"] for a in got["actions"]]
            self.assertEqual(what[0], "At the blue house")
            self.assertTrue(any("The blue house" in w for w in what), what)
            self.assertEqual([a["what"] for a in r.ask("activity/list", kind="added")["actions"]], ["Added 61 files"])
            tree = next(a for a in r.ask("activity/list", kind="tree")["actions"] if a["batch"])
            self.assertIn("Family tree from", tree["what"])
            self.assertEqual(sum(y["count"] for y in got["years"]), got["total"])
            one = next(a for a in got["actions"] if a["batch"] == batch)
            self.assertEqual([(f["what"], f["value"]) for f in r.ask("activity/open", key=one["key"])["facts"]], [("place", "The blue house")] * 3)
            for a in got["actions"]:        # every line opens, and holds as much as it says
                n, more = 0, True
                while more and n < 400:
                    part = r.ask("activity/open", key=a["key"], offset=n)
                    n, more = n + len(part["facts"]), part["more"]
                if not a["key"].startswith("m|") and not more:
                    self.assertIn(a["count"] - n, (0, 1), a)     # the closing line of a bulk change is not counted
            r.ask("many/undo", batch=batch)
            top = r.ask("activity/list")["actions"][0]
            self.assertEqual((top["what"], top["kind"]), ("Undone: At the blue house", "undone"))
            self.assertTrue(next(a for a in r.ask("activity/list")["actions"] if a["batch"] == batch)["undone"])
            r.ask("many/redo", batch=batch)
            self.assertIn("Done again: At the blue house", [a["what"] for a in r.ask("activity/list")["actions"]])
            self.assertEqual({a["by"] for a in r.ask("activity/list", who="Omar")["actions"]}, {"Omar"})
            self.assertEqual(r.ask("activity/list", **{"from": "2999-01-01"})["total"], 0)
            # for Excel
            asked = base64.urlsafe_b64encode(json.dumps({"who": "Ruth"}).encode()).decode().rstrip("=")
            code, headers, data = r.fetch(f"activity/{asked}")
            self.assertEqual((code, data[:3]), (200, b"\xef\xbb\xbf"))
            self.assertIn("attachment", headers["Content-Disposition"])
            rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))
            self.assertEqual({x[1] for x in rows[1:]}, {"Ruth"})
            self.assertEqual(len(rows) - 1, r.ask("activity/list", who="Ruth")["total"])

    def test_no_formula_reaches_excel(self):
        with Rig(samples=True) as r:
            r.ask("thing/new", kind="group", name="x")
            sha = r.ask("find/items", limit=1)["items"][0]["sha"]
            r.ask("item/say", sha=sha, kind="title", value="=HYPERLINK(1)", replace=True)
            rows = list(csv.reader(io.StringIO(r.fetch("activity")[2].decode("utf-8-sig"))))
            self.assertFalse([c for x in rows for c in x if c[:1] in ("=", "+", "@")])

    @unittest.skipUnless(edge(), "Edge is not on this computer")
    def test_the_page(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            b.go("#settings")
            b.wait("document.querySelector('#recentBox a[href=\"#activity\"]')")
            b.js("void document.querySelector('#recentBox a').click()")
            b.wait("document.querySelector('.a-line')")
            b.js("void document.querySelector('.a-line summary').click()")
            b.wait("document.querySelector('.a-in li')")
            b.js("(() => { const s = document.querySelector('select[aria-label=\"What kind of change\"]'); s.value = 'added'; s.dispatchEvent(new Event('change')); })()")
            b.wait("document.querySelectorAll('.a-line').length === 1 && document.querySelector('.a-line').innerText.includes('Added 61 files')")
            b.js("location.hash = '#activity'")
            b.wait("document.querySelectorAll('.a-line').length > 1 && !document.querySelector('[aria-label=From]').value")
            b.js("window.sameField = document.querySelector('[aria-label=From]'); sameField.focus()")
            b.js("for (const v of ['0002-01-05', '0020-01-05', '0202-01-05']) { sameField.value = v; sameField.dispatchEvent(new Event('change')); }")
            b.js("new Promise(r => setTimeout(r, 300))")
            self.assertTrue(b.js("sameField.isConnected"), "the page stays while a year is typed")
            b.js("void (sameField.value = '2999-01-05', sameField.dispatchEvent(new Event('change')))")
            b.wait("document.querySelector('#page').innerText.includes('Nothing fits these together')")
            b.press("Look at it")
            b.wait("document.querySelector('dialog[open] .a-log')")
            self.assertEqual(b.problems, [])


class Technical(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory(prefix="kf-logs-")
        self.addCleanup(self.home.cleanup)
        self.folder = Path(self.home.name) / "logs"

    def test_a_large_one_is_packed_and_ten_are_kept(self):
        self.folder.mkdir()
        (self.folder / "holiday.zip").write_bytes(b"not ours")
        with mock.patch.object(logs, "MOST", 100):
            for n in range(13):
                with logs.begin(self.folder) as log:
                    log.write(f"start {n}\n" + "x" * 200 + "\n")
        self.assertEqual(len(logs.older(self.folder)), 10)
        self.assertTrue((self.folder / "holiday.zip").exists())
        with zipfile.ZipFile(logs.older(self.folder)[0]) as packed:
            self.assertIn("start 11", packed.read(logs.NAME).decode())
        self.assertIn("start 12", logs.last(self.folder))
        self.assertEqual(len(zipfile.ZipFile(io.BytesIO(logs.pack(self.folder))).namelist()), 11)

    def test_cleared_while_it_is_in_use(self):
        with logs.begin(self.folder) as log:
            log.write("before\n" * 1000)
            log.flush()
            logs.clear(self.folder)
            log.write("after\n")
            log.flush()
            self.assertEqual((self.folder / logs.NAME).read_bytes().replace(b"\r\n", b"\n"), b"after\n")

    def test_it_never_stops_kinfolio_from_starting(self):
        self.folder.mkdir()
        (self.folder / logs.NAME).write_text("x" * 300)
        with mock.patch.object(logs, "MOST", 100), mock.patch.object(os, "replace", side_effect=OSError("full")):
            with logs.begin(self.folder) as log:
                log.write("goes on")
        self.assertIn("goes on", logs.last(self.folder) or (self.folder / logs.NAME).read_text())


if __name__ == "__main__":
    unittest.main()
