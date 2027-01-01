"""The parts from outside, with a made-up server on this PC and made-up parts: nothing is ever fetched from the internet here."""
import contextlib
import hashlib
import io
import json
import lzma
import os
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit

from kinfolio import nsis, parts
from kinfolio.parts import Parts, PartsError
from kinfolio.updater import Updater

ROOT = Path(__file__).resolve().parents[1]
CUT = """import os, sys
from pathlib import Path
from kinfolio import parts
left = [int(sys.argv[2])]
def step(name):
    left[0] -= 1
    if left[0] < 0: os._exit(9)         # as when the drive is pulled out: nothing is tidied
parts.step = step
p = parts.Parts(Path(sys.argv[1]))
if sys.argv[3] == 'get':
    p.get(['toy']); p.thread.join()
elif sys.argv[3] == 'back':
    p.back('toy')
else:
    p.settle()
"""


def packed(files: dict, links=()) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            info = zipfile.ZipInfo("x")
            info.filename = name        # as it is, also with a backslash
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (stat.S_IFLNK if name in links else stat.S_IFREG) << 16
            z.writestr(info, text)
    return out.getvalue()


def toy(version="2.0", code=None, **more) -> bytes:
    return packed({"toy/__init__.py": code if code is not None else f"version = '{version}'\n", "toy/data.txt": version * 1000, f"toy-{version}.dist-info/METADATA": version, **more})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        s = self.server
        s.asked.append((self.path, self.headers.get("Range"), dict(self.headers)))
        way, _, name = self.path.strip("/").partition("/")
        data = s.files.get(name, b"")
        if way == "gone":
            return self.send_error(404)
        if way.startswith("to-"):
            self.send_response(302)
            self.send_header("Location", {"to-http": "http://localhost:9/x", "to-file": "file:///C:/Windows/win.ini", "to-good": f"/good/{name}"}[way])
            self.send_header("Content-Length", "0")
            return self.end_headers()
        start = 0
        if way != "no-range" and (asked := self.headers.get("Range")):
            start = int(asked[6:-1])
        self.send_response(206 if start else 200)
        if start:
            self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
        if way != "no-length":
            self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        body = data[start:]
        with contextlib.suppress(OSError):
            if way == "half":
                self.wfile.write(body[:len(body) // 2])
            elif way == "slow":
                for i in range(0, len(body), 500):
                    self.wfile.write(body[i:i + 500])
                    self.wfile.flush()
                    time.sleep(.05)
            else:
                self.wfile.write(body)
        self.close_connection = True


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="kf-w-parts-"))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        self.root = self.folder / "KinFolio"
        (self.root / "app").mkdir(parents=True)
        shutil.copy(ROOT / "app" / "runtime.txt", self.root / "app")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.files, self.server.asked = {}, []
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .05}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.at = f"http://127.0.0.1:{self.server.server_address[1]}"
        quick = mock.patch.object(parts, "MOVE_SECONDS", .5)
        quick.start()
        self.addCleanup(quick.stop)
        self.entries = {}

    def entry(self, data: bytes, version="2.0", way="good", name="toy", **more) -> dict:
        """An entry of the list for this file, which the server has."""
        self.server.files[f"{name}-{version}.zip"] = data
        self.entries[name] = {"name": name, "title": name.capitalize(), "for": "Tests", "version": version, "needed": True, "checked": True, "licence": "MIT", "source": "https://example.com", "folder": "lib", "make": None, "unpacked": 200_000,
                              "files": [{"address": f"{self.at}/{way}/{name}-{version}.zip", "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "unpack": True}],
                              "owns": [f"lib/{name}", f"lib/{name}-*.dist-info"], "must": [f"lib/{name}/__init__.py"], "version_in": [f"lib/{name}-{{version}}.dist-info"], "try": {"modules": [name]}, **more}
        self.save()
        return self.entries[name]

    def save(self):
        (self.root / "app" / "parts.json").write_text(json.dumps({"parts": list(self.entries.values())}), "utf-8")

    def here(self, version="1.0", name="toy", code=None):
        """An older one that is on the drive already."""
        with zipfile.ZipFile(io.BytesIO(toy(version, code))) as z:
            for one in z.namelist():
                path = self.root / "lib" / one.replace("toy", name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(z.read(one))

    def get(self, *names, p=None) -> dict:
        p = p or Parts(self.root)
        p.get(list(names or ["toy"]))
        p.thread.join(60)
        self.assertEqual((p.work, p.running), (None, {}))
        return self.now(p, names[0] if names else "toy")

    def now(self, p=None, name="toy") -> dict:
        return next(x for x in (p or Parts(self.root)).list()["parts"] if x["name"] == name)

    def tree(self) -> dict:
        return {f.relative_to(self.root).as_posix(): f.read_bytes() for f in self.root.rglob("*") if f.is_file() and f.relative_to(self.root).parts[0] in ("lib", "tools") and "originals" not in f.parts}

    def whole(self) -> str:
        """The version that is in its place, when every file is of that one."""
        files = self.tree()
        with zipfile.ZipFile(io.BytesIO(self.server.files["toy-2.0.zip"])) as z:
            new = {f"lib/{n}": z.read(n) for n in z.namelist()}
        with zipfile.ZipFile(io.BytesIO(toy("1.0"))) as z:
            old = {f"lib/{n}": z.read(n) for n in z.namelist()}
        return "new" if files == new else "old" if files == old else "nothing" if not files else f"mixed: {sorted(files)}"

    def refused(self, words: str, **more):
        """It didn't work, it says why, and nothing changed."""
        before = self.tree()
        now = self.get(**more)
        self.assertIn(words, now["problem"] or "")
        self.assertEqual(self.tree(), before)
        self.assertFalse(Parts(self.root).list()["restart"])
        self.assertFalse(list((self.root / "local" / "parts").glob("work/*")))
        return now


class Getting(Case):
    def test_a_missing_part_goes_in_at_once(self):
        self.entry(toy())
        self.assertEqual(parts.missing(self.root), ["Toy"])
        self.assertEqual(self.now()["state"], "missing")
        self.assertEqual(self.server.asked, [], "nothing is fetched by itself")
        now = self.get()
        self.assertEqual((now["state"], now["here"], now["problem"], self.whole(), parts.missing(self.root)), ("here", "2.0", None, "new", []))
        self.assertFalse(Parts(self.root).list()["restart"])
        heads = self.server.asked[0][2]
        self.assertEqual({h.lower() for h in heads} - {"host", "connection"}, {"user-agent", "accept-encoding"}, "nothing about this PC goes along")
        self.assertEqual(heads["User-Agent"], "KinFolio")

    def test_a_newer_one_waits_for_the_next_start_and_can_go_back(self):
        self.here()
        self.entry(toy())
        self.assertEqual((self.now()["state"], self.now()["here"]), ("older", "1.0"))
        now = self.get()
        self.assertEqual((now["state"], now["next"], self.whole()), ("after a restart", "2.0", "old"))
        p = Parts(self.root)
        with self.assertRaisesRegex(PartsError, "waiting"):
            p.get(["toy"])
        p.settle()
        now = self.now(p)
        self.assertEqual((now["state"], now["before"], self.whole(), p.list()["restart"]), ("here", "1.0", "new", False))
        p.back("toy")
        self.assertEqual((self.now()["state"], self.whole()), ("after a restart", "new"))
        Parts(self.root).settle()
        now = self.now()
        self.assertEqual((now["state"], now["here"], now["before"], self.whole()), ("older", "1.0", "2.0", "old"))
        with self.assertRaises(PartsError):
            p.back("nobody")

    def test_going_back_before_the_restart_only_forgets_it(self):
        self.here()
        self.entry(toy())
        self.get()
        p = Parts(self.root)
        p.back("toy")
        self.assertEqual((self.now(p)["state"], self.whole()), ("older", "old"))
        with self.assertRaisesRegex(PartsError, "no earlier version"):
            p.back("toy")

    def test_what_is_refused_before_anything_is_fetched(self):
        good = self.entry(toy())
        for change, words in (({"checked": False}, "Nobody has checked"), ({"files": []}, "Nothing was chosen")):
            self.entries["toy"] = {**good, **change}
            self.save()
            with self.assertRaisesRegex(PartsError, words):
                Parts(self.root).get(["toy"])
        self.entries["toy"] = {**good, "files": [{**good["files"][0], "sha256": None}]}
        self.save()
        with self.assertRaisesRegex(PartsError, "Nobody has checked"):
            Parts(self.root).get(["toy"])
        for names in (None, [], "toy", ["other"], [5]):
            with self.assertRaises(PartsError):
                Parts(self.root).get(names)
        with mock.patch.object(shutil, "disk_usage", return_value=mock.Mock(free=1000)):
            self.entries["toy"] = good
            self.save()
            with self.assertRaisesRegex(PartsError, "not enough room"):
                Parts(self.root).get(["toy"])
        self.assertEqual(self.server.asked, [])

    def test_only_secure_addresses(self):
        good = self.entry(toy())
        for address in ("http://example.com/x.zip", "http://localhost:80/x.zip", "ftp://example.com/x", "file:///C:/x.zip", "http://127.0.0.1.example.com/x", "https://user@example.com/x", "x"):
            self.entries["toy"] = {**good, "files": [{**good["files"][0], "address": address}]}
            self.save()
            self.refused("secure")
        self.entries["toy"] = {**good, "files": [{**good["files"][0], "address": f"{self.at}/to-good/toy-2.0.zip"}]}
        for way in ("to-http", "to-file"):
            self.entry(toy(), way=way)
            self.refused("Refused")
        self.assertFalse(parts._allowed("http://127.0.0.1:80/x", False), "a real address may not send us on to this PC")
        self.entry(toy(), way="to-good")
        self.assertEqual(self.get()["state"], "here")

    def test_a_wrong_checksum_and_a_wrong_size(self):
        self.here()
        entry = self.entry(toy())
        self.server.files["toy-2.0.zip"] = toy()[:-1] + b"x"
        self.refused("checksum is different")
        self.assertFalse(list((self.root / "local" / "parts" / "fetch").iterdir()), "thrown away")
        for data in (toy() + b"x", toy()[:-5]):
            self.server.files["toy-2.0.zip"] = data
            self.refused("size is different")
        entry["files"][0]["address"] = entry["files"][0]["address"].replace("/good/", "/no-length/")
        self.save()
        self.server.files["toy-2.0.zip"] = toy() + b"x" * 5_000_000
        self.refused("size is different")
        self.server.files["toy-2.0.zip"] = toy()
        self.assertEqual(self.whole(), "old")

    def test_no_network_and_an_address_that_is_gone(self):
        self.here()
        good = self.entry(toy())
        self.entry(toy(), name="toy2", version="3.0")
        self.entries["toy"] = {**good, "files": [{**good["files"][0], "address": "http://127.0.0.1:9/x.zip"}]}
        self.save()
        p = Parts(self.root)
        began = time.monotonic()
        self.refused("internet connection", p=p)
        self.assertLess(time.monotonic() - began, 15)
        self.entry(toy(), way="gone")
        self.refused("by hand")

    def test_offline_isnt_asked_again_for_every_part(self):
        for name in ("toy", "toy2"):
            entry = self.entry(toy(), name=name)
            entry["files"][0]["address"] = f"http://127.0.0.1:9/{name}.zip"
        self.save()
        p = Parts(self.root)
        self.get("toy", "toy2", p=p)
        self.assertEqual(p.problems["toy"], p.problems["toy2"])

    def test_a_connection_that_breaks_off_goes_on_from_there(self):
        data = toy(big=os.urandom(40_000).hex())
        self.entry(data, way="half", owns=["lib/toy", "lib/toy-*.dist-info", "lib/big"])
        self.refused("broke off")
        kept = next((self.root / "local" / "parts" / "fetch").iterdir()).stat().st_size
        self.assertEqual(kept, len(data) // 2)
        self.entry(data, owns=["lib/toy", "lib/toy-*.dist-info", "lib/big"])
        self.assertEqual(self.get()["state"], "here")
        self.assertEqual(self.server.asked[-1][1], f"bytes={kept}-")

    def test_the_other_side_cant_go_on(self):
        self.entry(toy(), way="half")
        self.refused("broke off")
        self.entry(toy(), way="no-range")
        self.assertEqual(self.get()["state"], "here")

    def test_what_was_kept_is_damaged(self):
        entry = self.entry(toy())
        kept = self.root / "local" / "parts" / "fetch" / f"{entry['files'][0]['sha256']}.part"
        kept.parent.mkdir(parents=True)
        kept.write_bytes(b"x" * 100)
        self.refused("checksum")
        self.assertEqual(self.get()["state"], "here", "the second time it begins again")

    def test_stop(self):
        self.here()
        self.entry(toy(big=os.urandom(60_000).hex()), way="slow", owns=["lib/toy", "lib/toy-*.dist-info", "lib/big"])
        p = Parts(self.root)
        p.get(["toy"])
        end = time.monotonic() + 10
        while (p.work or {}).get("done", 0) < 2000 and time.monotonic() < end:
            time.sleep(.01)
        with self.assertRaisesRegex(PartsError, "busy"):
            p.get(["toy"])
        with self.assertRaisesRegex(PartsError, "busy"):
            p.back("toy")
        self.assertIn("parts", p.running, "so the server stays")
        p.stop()
        p.thread.join(5)
        self.assertFalse(p.thread.is_alive())
        self.assertIn("Stopped", self.now(p)["problem"])
        self.assertEqual(self.now(p)["here"], "1.0")
        self.assertTrue(list((self.root / "local" / "parts" / "fetch").iterdir()))
        p.stop()        # nothing to stop: fine

    def test_it_comes_with_kinfolio(self):
        """Some makers take away their older versions. Then the file is in app/parts, and nobody is asked for it."""
        self.entry(toy(), way="gone")
        along = self.root / "app" / "parts"
        along.mkdir()
        (along / "toy-2.0.zip").write_bytes(toy()[:-1] + b"x")
        self.refused("is damaged")
        (along / "toy-2.0.zip").write_bytes(toy())
        self.assertEqual(self.now(Parts(self.root))["from"], ["comes with KinFolio"])
        self.assertEqual(self.get()["state"], "here")
        self.assertEqual(self.server.asked, [])
        self.assertTrue((along / "toy-2.0.zip").exists(), "it stays, for the next drive")

    def original(self, data: bytes | None = None) -> Path:
        path = self.root / "tools" / "originals" / "toy" / "toy-2.0.zip"
        path.parent.mkdir(parents=True, exist_ok=True)
        if data is not None:
            path.write_bytes(data)
        return path

    def test_the_original_is_kept_and_repairs_without_the_internet(self):
        self.entry(toy())
        kept = self.original()
        (kept.parent / "toy-1.0.zip").write_bytes(b"older")
        self.assertFalse(self.now()["kept"])
        self.assertTrue(self.get()["kept"])
        self.assertEqual([f.name for f in kept.parent.iterdir()], ["toy-2.0.zip"], "the older one made way")
        self.assertEqual(kept.read_bytes(), toy())
        asked = len(self.server.asked)
        (self.root / "lib/toy/data.txt").write_bytes(b"damaged")
        self.assertEqual(self.now()["from"], ["this drive"])
        self.assertEqual(self.get()["state"], "after a restart")
        Parts(self.root).settle()
        self.assertEqual((self.whole(), self.now()["before"]), ("new", None), "nobody is offered the damaged one")
        self.assertEqual(len(self.server.asked), asked)

    def test_a_repair_keeps_the_version_before(self):
        self.here("1.0")
        self.entry(toy())
        for _ in range(2):
            self.get()
            Parts(self.root).settle()
            self.assertEqual((self.whole(), self.now()["before"]), ("new", "1.0"))
        Parts(self.root).back("toy")
        Parts(self.root).settle()
        self.assertEqual(self.whole(), "old")

    def test_a_new_drive_with_only_the_originals(self):
        self.entry(toy(), way="gone")
        self.original(toy())
        self.assertEqual(self.get()["state"], "here")
        self.assertEqual(self.server.asked, [])

    def test_a_damaged_original_is_fetched_again(self):
        self.entry(toy())
        kept = self.original(toy()[:-1] + b"x")
        self.assertEqual(self.get()["state"], "here")
        self.assertEqual(kept.read_bytes(), toy())

    def keep(self) -> dict:
        p = Parts(self.root)
        p.keep()
        p.thread.join(60)
        self.assertEqual((p.work, p.running), (None, {}))
        return self.now(p)

    def test_keep_the_originals_of_what_is_here_already(self):
        self.here("2.0")
        self.entry(toy())
        before, kept = self.tree(), self.original()
        now = self.keep()
        self.assertEqual((now["kept"], now["problem"], now["state"]), (True, None, "here"))
        self.assertEqual((kept.read_bytes(), self.tree()), (toy(), before))
        asked = len(self.server.asked)
        self.keep()
        self.assertEqual(len(self.server.asked), asked, "a good one isn't fetched again")
        kept.write_bytes(toy()[:-1] + b"x")
        self.assertTrue(self.keep()["kept"])
        self.assertEqual(kept.read_bytes(), toy())

    def test_keep_leaves_alone_what_nobody_wanted(self):
        """A large part that isn't needed and isn't here: only Get it fetches it."""
        self.entry(toy(), needed=False, apart=True)
        now = self.keep()
        self.assertEqual((now["state"], now["apart"], now["kept"], self.server.asked), ("missing", True, False, []))
        self.assertEqual(self.get()["state"], "here")
        self.assertTrue(self.now()["kept"])

    def test_keep_says_why_not(self):
        self.here("2.0")
        self.entry(toy(), way="gone")
        now = self.keep()
        self.assertFalse(now["kept"])
        self.assertIn("any more", now["problem"])
        self.assertEqual(now["state"], "here")

    def test_what_comes_along_is_what_the_list_says(self):
        known = {f["address"].rsplit("/", 1)[-1]: f for p in parts.manifest(ROOT) for f in p["files"] if f.get("address")}
        files = list((ROOT / "app" / "parts").iterdir())
        self.assertIn("exiftool", " ".join(f.name for f in files))
        for file in files:
            self.assertEqual(hashlib.sha256(file.read_bytes()).hexdigest(), known[file.name]["sha256"], file.name)
            self.assertLess(file.stat().st_size, 100_000_000, "GitHub takes no larger file")

    def test_put_in_by_hand(self):
        entry = self.entry(toy(), way="gone")
        hand = self.root / "local" / "parts" / "by-hand"
        hand.mkdir(parents=True)
        (hand / "toy-2.0.zip").write_bytes(toy()[:-1] + b"x")
        self.refused("by-hand")
        (hand / "toy-2.0.zip").write_bytes(toy())
        self.assertEqual(self.get()["state"], "here")
        self.assertEqual(self.server.asked, [])
        self.assertTrue((hand / "toy-2.0.zip").exists(), "a person's file stays")
        self.assertIn(entry["files"][0]["sha256"], parts.look(str(hand / "toy-2.0.zip")))


class Tricks(Case):
    def test_names_that_point_outside(self):
        self.here()
        for name in ("../evil.txt", "toy/../../../evil.txt", "/evil.txt", "C:/evil.txt", "C:evil.txt", "toy\\..\\..\\evil.txt", "//server/share/evil.txt", "toy/evil.txt:stream", "toy/NUL", "toy/com1.txt", "toy/evil.", "toy/evil ", "toy//evil", "./evil", "toy/a\x07b", "toy/" + "x" * 300):
            with self.subTest(name):
                self.entry(toy(**{name: "evil"}))
                self.refused("doesn't trust")
        self.assertFalse([f for f in self.folder.rglob("*evil*")])

    def test_links_twins_and_bombs(self):
        self.here()
        self.entry(packed({"toy/__init__.py": "", "toy-2.0.dist-info/METADATA": "", "toy/link": "C:/Windows"}, links=("toy/link",)))
        self.refused("a link")
        self.entry(toy(**{"TOY/__INIT__.py": "x"}))
        self.refused("same name twice")
        self.entry(toy(**{"toy/data.txt/inside": "x"}))
        self.refused("a file and a folder")
        self.entry(toy(**{"toy/bomb": "0" * 5_000_000}))
        self.refused("much more")

    def test_a_size_that_lies(self):
        """The zip says that a file is small, and it isn't."""
        data = bytearray(toy(**{"toy/bomb": "0" * 5_000_000}))
        real, small = (5_000_000).to_bytes(4, "little"), (10).to_bytes(4, "little")
        self.assertEqual(data.count(real), 2)
        self.entry(bytes(data.replace(real, small)))
        self.refused("damaged")

    def test_nothing_of_another_part(self):
        self.here("1.0", "other")
        self.entry(toy(**{"other/__init__.py": "evil"}))
        self.refused("belongs to another part")
        self.entry(toy(**{"sitecustomize.py": "evil"}))
        self.refused("belongs to another part")

    def test_no_zip_and_not_what_is_expected(self):
        self.entry(b"this is a web page, not a zip file")
        self.refused("damaged")
        self.entry(packed({"toy/other.py": "", "toy-2.0.dist-info/METADATA": ""}))
        self.refused("doesn't hold what KinFolio expects")
        entry = self.entry(toy())
        entry["files"][0]["take"] = {"toy/nowhere.py": "toy/__init__.py"}
        self.save()
        self.refused("doesn't hold what KinFolio expects")

    def test_a_list_that_points_elsewhere(self):
        good = self.entry(toy())
        for change in ({"owns": ["archive/originals"]}, {"owns": ["lib/../archive"]}, {"owns": ["lib"]}, {"folder": "../x"}, {"folder": "archive"}, {"must": ["C:/x"]}, {"name": "../x"}):
            self.entries["toy"] = {**good, **change}
            self.save()
            with self.assertRaisesRegex(PartsError, "missing or damaged"):
                Parts(self.root).list()
            self.assertEqual(parts.missing(self.root), [], "KinFolio itself goes on")
            Parts(self.root).settle()


class Trying(Case):
    def test_a_part_that_doesnt_start(self):
        for code in ("raise ImportError('a DLL is missing')", "import os; os._exit(3)", "import nothing_like_this", "syntax error ="):
            with self.subTest(code):
                shutil.rmtree(self.root / "lib", ignore_errors=True)
                self.here()
                self.entry(toy(code=code))
                self.refused("doesn't start")
                shutil.rmtree(self.root / "lib")
                self.refused("doesn't start")

    def test_an_old_one_isnt_taken_for_the_new_one(self):
        self.here()
        self.entry(packed({"toy2/x": "", "toy-2.0.dist-info/METADATA": ""}), owns=["lib/toy", "lib/toy2", "lib/toy-*.dist-info"], must=["lib/toy2/x"])
        self.refused("another folder")

    def test_it_starts_beside_but_not_in_its_place(self):
        """Then the version before is put back, and it isn't tried again and again."""
        self.here()
        self.entry(toy(code="import os\nif 'ready' not in __file__ and 'work' not in __file__: raise ImportError('not here')\n"))
        self.assertEqual(self.get()["state"], "after a restart")
        p = Parts(self.root)
        p.settle()
        now = self.now()
        self.assertEqual((now["state"], now["here"], self.whole(), p.list()["restart"]), ("failed", "1.0", "old", False))
        self.assertIn("put back", now["problem"])
        self.assertIn("not here", now["problem"])
        asked = len(self.server.asked)
        Parts(self.root).settle()
        self.assertEqual((self.whole(), len(self.server.asked)), ("old", asked))

    def test_another_part_doesnt_work_beside_it(self):
        self.here()
        self.entry(toy())
        self.here("1.0", "friend", code="import toy\nassert toy.version == '1.0', 'needs toy 1'\n")
        self.entry(b"never asked for", version="1.0", name="friend")
        self.assertEqual(self.get()["state"], "after a restart")
        Parts(self.root).settle()
        now = self.now()
        self.assertEqual((now["state"], now["here"]), ("failed", "1.0"))
        self.assertIn("Friend didn't start any more beside it", now["problem"])
        self.assertEqual(self.now(name="friend")["state"], "here")

    def test_a_program(self):
        tool = {"folder": "tools/tool", "owns": ["tools/tool"], "must": ["tools/tool/tool.cmd"], "try": {"run": [["tool.cmd", "--version"]], "says": "version 2.0"}, "version_in": None}
        self.entry(packed({"top/tool.cmd": "@echo version 1.9\r\n"}), **tool)["files"][0]["take"] = {"top/tool.cmd": "tool.cmd"}
        self.save()
        self.refused("version 1.9")
        self.entry(packed({"top/tool.cmd": "@echo version 2.0\r\n", "top/other.exe": "x"}), **tool)["files"][0]["take"] = {"top/tool.cmd": "tool.cmd"}
        self.save()
        self.assertEqual((self.get()["state"], sorted(self.tree())), ("here", ["tools/tool/part.json", "tools/tool/tool.cmd"]))
        (self.root / "tools/tool/tool.cmd").write_text("@echo another one", "utf-8")       # somebody put another version there by hand
        self.assertEqual((self.now()["state"], self.now()["here"]), ("not known", None))

    def test_something_that_has_to_be_made(self):
        made = {"folder": "tools/outlines", "owns": ["tools/outlines"], "must": ["tools/outlines/land.json"], "try": {"json": ["*.json"]}, "version_in": None, "make": "outlines"}
        self.entry(packed({"land.shp": "0,0,1,1"}), **made)
        fake = mock.Mock(make=lambda source, target: (target / "land.json").write_text(json.dumps({"lines": [(source / "land.shp").read_text()]})))
        with mock.patch.dict(sys.modules, {"kinfolio.outlines": fake}), mock.patch.object(sys.modules["kinfolio"], "outlines", fake, create=True):
            self.assertEqual((self.get()["state"], self.now()["here"]), ("here", "2.0"))
        self.assertEqual(sorted(self.tree()), ["tools/outlines/land.json", "tools/outlines/part.json"])
        # the real one, with a made-up island
        shutil.rmtree(self.root / "tools")
        island = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [[[1, 1], [9, 1], [9, 7], [1, 7], [1, 1]]]}}]}
        self.entry(packed({"ne_50m_land.geojson": json.dumps(island)}), **made)
        self.assertEqual(self.get()["state"], "here", self.now()["problem"])
        self.assertEqual(json.loads((self.root / "tools/outlines/land.json").read_text("utf-8"))["level"], "land")
        from kinfolio.web import placemap
        with mock.patch.object(placemap.paths, "tool", lambda name: self.root / "tools" / name):
            self.assertEqual(placemap.about()["levels"], ["land"])          # and the map finds it
        shutil.rmtree(self.root / "tools")
        fake.make = lambda source, target: 1 / 0
        with mock.patch.dict(sys.modules, {"kinfolio.outlines": fake}), mock.patch.object(sys.modules["kinfolio"], "outlines", fake, create=True), contextlib.redirect_stderr(io.StringIO()):
            self.refused("could not be turned into a map")


class Swapping(Case):
    def test_a_file_that_is_open(self):
        """Something still uses the old one at the next start: KinFolio starts with the old one, and the new one goes in at the start after that."""
        self.here()
        shutil.copy(ROOT / "runtime" / "python-3.13.17" / "select.pyd", self.root / "lib" / "toy" / "select.pyd")
        before = self.tree()
        self.entry(toy())
        self.assertEqual(self.get()["state"], "after a restart")
        with open(self.root / "lib" / "toy" / "select.pyd", "rb"):
            p = Parts(self.root)
            with contextlib.redirect_stdout(io.StringIO()):
                p.settle()
            self.assertEqual(self.tree(), before)
            self.assertEqual(self.now(p)["state"], "after a restart")
            self.assertIn("still uses", self.now(p)["problem"])
        Parts(self.root).settle()
        self.assertEqual((self.now()["state"], self.whole()), ("here", "new"))

    def test_a_pyd_that_is_loaded_elsewhere(self):
        """It can't be removed, and Windows lets its folder be renamed. So the new one goes in, and the other program goes on with the old one, which is kept."""
        self.here()
        path = self.root / "lib" / "toy" / "select.pyd"
        shutil.copy(ROOT / "runtime" / "python-3.13.17" / "select.pyd", path)
        self.entry(toy())
        self.get()
        with subprocess.Popen([sys.executable, "-c", f"import ctypes; x = ctypes.WinDLL({str(path)!r}); print('loaded', flush=True); input(); print(bool(x.PyInit_select))"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as other:
            self.assertEqual(other.stdout.readline().strip(), "loaded")
            with self.assertRaises(PermissionError):
                path.unlink()
            Parts(self.root).settle()
            self.assertEqual((self.whole(), self.now()["state"]), ("new", "here"))
            self.assertTrue((self.root / "local/parts/before/toy/tree/lib/toy/select.pyd").exists())
            self.assertEqual(other.communicate("\n", timeout=20)[0].strip(), "True")

    def test_the_one_before_is_just_stopping(self):
        """After Restart the server before may hold its files a moment longer."""
        self.here()
        self.entry(toy())
        self.get()
        held = open(self.root / "lib" / "toy" / "data.txt", "rb")
        threading.Timer(1, held.close).start()
        with mock.patch.object(parts, "MOVE_SECONDS", 8):
            Parts(self.root).settle()
        self.assertEqual(self.whole(), "new")

    def cut(self, n: int, what: str) -> int:
        return subprocess.run([sys.executable, "-B", "-c", CUT, str(self.root), str(n), what], cwd=ROOT, capture_output=True, timeout=60).returncode

    def every_cut(self, prepare, what: str, fine: set) -> None:
        """Pull the drive out at every step there is. The next start always finds one whole version, and afterwards it can still be updated."""
        for n in range(200):
            shutil.rmtree(self.root / "lib", ignore_errors=True)
            shutil.rmtree(self.root / "local", ignore_errors=True)
            prepare()
            code = self.cut(n, what)
            with self.subTest(what=what, step=n):
                self.assertIn(code, (0, 9))
                p = Parts(self.root)
                p.settle()
                self.assertIn(self.whole(), fine)
                self.assertFalse((self.root / "local/parts/swap.json").exists())
                if self.whole() != "new" and self.now(p)["state"] != "after a restart":
                    self.get()
                    Parts(self.root).settle()
                    self.assertEqual(self.whole(), "new")
            if code == 0:
                self.assertGreater(n, 1)
                return
        self.fail("it never ended")

    def test_pulled_out_while_getting(self):
        self.entry(toy())
        self.every_cut(lambda: None, "get", {"nothing", "new"})
        self.every_cut(self.here, "get", {"old", "new"})

    def test_pulled_out_while_swapping(self):
        self.entry(toy())

        def prepare():
            self.here()
            self.get()
        self.every_cut(prepare, "settle", {"old", "new"})

    def test_pulled_out_while_going_back(self):
        self.entry(toy())

        def prepare():
            self.here()
            self.get()
            Parts(self.root).settle()
        self.every_cut(prepare, "back", {"old", "new"})

    def test_pulled_out_while_a_bad_one_makes_way(self):
        self.entry(toy(code="if 'ready' not in __file__ and 'work' not in __file__: raise ImportError('not here')\n"))
        for n in range(60):
            shutil.rmtree(self.root / "lib", ignore_errors=True)
            shutil.rmtree(self.root / "local", ignore_errors=True)
            self.here()
            self.get()
            code = self.cut(n, "settle")
            Parts(self.root).settle()
            self.assertEqual((self.whole(), self.now()["state"]), ("old", "failed"), n)
            if code == 0:
                return
        self.fail("it never ended")


def installer(files, wide=4, spoil=None) -> bytes:
    """A made-up installer as NSIS makes them: files = [(folder, name, bytes)]. $21 is the folder that somebody chooses."""
    words, data, steps = bytearray(b"\0\0"), bytearray(), []

    def say(text):
        at = len(words) // 2
        for n, piece in enumerate(text.split("$21")):
            words.extend((b"\x03\x00" + struct.pack("<H", 0x8080 | 21) if n else b"") + piece.encode("utf-16-le"))
        words.extend(b"\0\0")
        return at
    for folder, name, content in files:
        steps.append((11, say(folder), 1, 0, 0, 0, 0))
        steps.append((20, 0, say(name), len(data), 0, 0, 0))
        data += struct.pack("<I", len(content)) + content
    entries = b"".join(struct.pack("<7i", *s) for s in steps)
    first = 4 + 8 * (wide + 4)
    places = [0, 0, (first, len(steps)), (first + len(entries), 0), (first + len(entries) + len(words), 0), 0, 0, 0]
    header = b"\0" * 4 + b"".join((p[0] if p else 0).to_bytes(wide, "little") + (p[1] if p else 0).to_bytes(4, "little") for p in places) + entries + bytes(words)
    inside = struct.pack("<I", len(header)) + header + bytes(data)
    stream = b"\x5d" + struct.pack("<I", 1 << 20) + lzma.compress(inside, lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA1, "dict_size": 1 << 20, "lc": 3, "lp": 0, "pb": 2}])
    body = b"\0" * 4 + nsis.MARK + struct.pack("<II", len(header), 28 + len(stream)) + stream
    return b"MZ" + b"\0" * 510 + (spoil(body) if spoil else body)


class Installer(Case):
    FILES = [("$21", "tesseract.exe", b"MZ program"), ("$21", "lib one.dll", b"MZ dll"), ("$21", "trainer.exe", b"MZ not needed"), ("$21\\tessdata\\configs", "tsv", b"tsv 1"), ("$PLUGINS", "helper.dll", b"never")]

    def test_what_is_in_it(self):
        for wide in (4, 8):
            found = nsis.contents(io.BytesIO(installer(self.FILES, wide)), 10_000)
            self.assertEqual((found["tesseract.exe"], found["tessdata/configs/tsv"]), (b"MZ program", b"tsv 1"))
        with self.assertRaises(ValueError):
            nsis.contents(io.BytesIO(installer(self.FILES)), 50)            # more than it may hold
        for bad in (b"MZ no installer", installer(self.FILES)[:-20], installer(self.FILES, spoil=lambda b: b.replace(b"\x5d", b"\x31", 1))):
            with self.assertRaises(ValueError):
                nsis.contents(io.BytesIO(bad), 10_000)

    def test_only_what_reading_needs_and_never_outside(self):
        raw, target = self.folder / "raw", self.folder / "out"
        raw.mkdir()
        target.mkdir()
        (raw / "eng.traineddata").write_bytes(b"words")
        (raw / "setup.exe").write_bytes(installer(self.FILES))
        nsis.tesseract(raw, target)
        self.assertEqual(sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()), ["lib one.dll", "tessdata/configs/tsv", "tessdata/eng.traineddata", "tesseract.exe"])
        (raw / "setup.exe").write_bytes(installer([*self.FILES, ("$21\\doc", "..\\..\\..\\outside.txt", b"x")]))
        with self.assertRaises(ValueError):
            nsis.tesseract(raw, target)
        self.assertFalse((self.folder / "outside.txt").exists() or (self.folder.parent / "outside.txt").exists())


class AfterAnUpdate(unittest.TestCase):
    def test_the_app_finds_what_arrives_in_lib(self):
        """A drive that was updated keeps its older Python settings, which don't name lib/; and lib/ comes while KinFolio runs."""
        with tempfile.TemporaryDirectory(prefix="kf-w-lib-") as folder:
            package = Path(folder) / "app" / "kinfolio"
            package.mkdir(parents=True)
            shutil.copy(ROOT / "app" / "kinfolio" / "__init__.py", package)
            code = """import importlib, pathlib, sys
root = pathlib.Path(sys.argv[1]); sys.path[:] = [str(root / 'app')] + [p for p in sys.path if 'python313.zip' in p or p.endswith('python-3.13.17')]
import kinfolio
try: import kf_toy
except ImportError: pass
else: sys.exit('too early')
(root / 'lib' / 'kf_toy').mkdir(parents=True); (root / 'lib' / 'kf_toy' / '__init__.py').write_text('here = 1')
importlib.invalidate_caches()
import kf_toy
print('found', kf_toy.here)"""
            done = subprocess.run([sys.executable, "-B", "-c", code, folder], capture_output=True, text=True)
            self.assertIn("found 1", done.stdout, done.stderr)

    def test_the_python_settings_are_the_released_ones(self):
        """The updater never replaces them (updater._add_runtime), so nothing may depend on a change in them."""
        name = (ROOT / "app" / "runtime.txt").read_text("utf-8").strip()
        self.assertEqual((ROOT / "runtime" / name / "python313._pth").read_text("utf-8").split(), ["python313.zip", ".", "..\\..\\app"])


class TheList(unittest.TestCase):
    """app/parts.json itself, and the parts that are on this drive."""

    def test_the_list(self):
        found = parts.manifest(ROOT)
        self.assertEqual(json.loads((ROOT / "app/parts.json").read_text("utf-8")).keys(), {"about", "parts"})
        for p in found:
            with self.subTest(p["name"]):
                self.assertTrue(p["checked_by"] and p["title"] and p["for"])
                for f in p["files"]:
                    at = urlsplit(f["address"])
                    self.assertEqual((at.scheme, at.query, at.username), ("https", "", None))
                if p["checked"]:
                    self.assertTrue(p["files"] and p["licence"] and p["version"] and p["unpacked"])
                    for f in p["files"]:
                        self.assertRegex(f["sha256"], "^[0-9a-f]{64}$")
                        self.assertGreater(f["bytes"], 0)
                else:
                    self.assertFalse(p["needed"])

    @unittest.skipUnless((ROOT / "lib" / "PIL").is_dir() and (ROOT / "tools" / "ffmpeg").is_dir(), "the parts are not on this drive")
    def test_what_is_here_is_recognized_and_starts(self):
        for p in parts.manifest(ROOT):
            if p["checked"] and not (p.get("apart") and parts.version_here(ROOT, p) is None):
                with self.subTest(p["name"]):
                    self.assertEqual(Parts(ROOT).one(p)["state"], "here")
                    self.assertEqual(parts.trial(ROOT, p, ROOT), "")

    def test_a_release_has_the_list(self):
        from kinfolio import updater
        self.assertLessEqual({"app/parts.json", "app/kinfolio/parts.py"}, set(updater.NEEDS))
        for needed in updater.NEEDS:
            self.assertTrue((ROOT / needed).exists(), needed)
        self.assertTrue(Updater(ROOT))


if __name__ == "__main__":
    unittest.main()
