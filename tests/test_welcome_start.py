"""KinFolio without lib/ and tools/, started for real from a copy with a Python of its own: it opens, shows every page, and gets its parts."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from browser import Browser, edge
from rig import ROOT, family
from test_pages import NAMES
from test_welcome_parts import Case, toy

from kinfolio import parts


class Started:
    """Start.cmd in a folder of its own. Everything it needs is in there, so nothing of this folder's lib/ or tools/ can help it."""

    def __init__(self, case, name="kf-w-start-"):
        self.root = Path(tempfile.mkdtemp(prefix=name)) / "KinFolio"
        case.addCleanup(self.away)
        for one in ("app", "docs", "runtime"):
            shutil.copytree(ROOT / one, self.root / one, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "Start.cmd", self.root)
        (self.root / "TRIAL.txt").write_text("A test: it doesn't ask GitHub whether there is an update.", "utf-8")
        self.env = {n: v for n, v in os.environ.items() if n not in ("KINFOLIO_ROOT", "KINFOLIO_TOKEN")} | {"KINFOLIO_PC": str(self.root.parent / "pc")}

    def away(self):
        """Windows holds the files of a program a moment longer than it runs."""
        for _ in range(40):
            shutil.rmtree(self.root.parent, ignore_errors=True)
            if not self.root.parent.exists():
                return
            time.sleep(.25)

    def __enter__(self):
        done = subprocess.run(["cmd", "/c", str(self.root / "Start.cmd"), "--no-browser"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90, env=self.env)
        self.address = re.search(r"http://\S+", done.stdout)[0]
        self.base, self.token = self.address.split("/#token=")
        return self

    def __exit__(self, *_):
        end = time.monotonic() + 40
        while time.monotonic() < end:
            try:
                self.ask("quit")
            except urllib.error.HTTPError:      # it is still busy
                pass
            except OSError:
                break
            time.sleep(.3)

    def ask(self, name, **body):
        request = urllib.request.Request(f"{self.base}/api/{name}", json.dumps(body).encode(), {"X-Token": self.token})
        with urllib.request.urlopen(request, timeout=60) as answer:
            return json.loads(answer.read())

    def ready(self, state="ready"):
        end = time.monotonic() + 60
        while (now := self.ask("status"))["state"] == "opening" and time.monotonic() < end:
            time.sleep(.1)
        assert now["state"] == state, now
        return now


@unittest.skipUnless(edge(), "Edge is not on this computer")
class WithoutParts(unittest.TestCase):
    def every_page(self, s, b):
        ids = {"person": s.ask("tree/around")["focus"], "item": next((i["sha"] for i in s.ask("find/items", limit=1)["items"]), None)}
        ids |= {page: next((t["id"] for t in s.ask("thing/list", kind=kind)["things"]), None) for page, kind in (("place", "place"), ("event", "event"), ("album", "group"))}
        for name in NAMES:
            part = "1978" if name == "time" else ids.get(name, "")
            if part is None:
                continue
            with self.subTest(name):
                b.js(f"void (location.hash = '#{name}{'/' + part if part else ''}')")
                b.wait(f"route.name === '{name}' && (route.name === 'settings' || document.querySelector('#page h1'))")
                b.js("new Promise(r => setTimeout(r, 400))")
                said = b.js("document.getElementById('bannerText').textContent")
                self.assertTrue(not said or "isn't on this drive" in said and "Settings" in said, said)     # comparing photos needs numpy: it may say so

    def test_every_page(self):
        for full in (False, True):
            s = Started(self)
            if full:
                family(s.root)
            with s, Browser() as b:
                now = s.ready()
                self.assertEqual(now["missing"], [p["title"] for p in parts.manifest(ROOT) if p["needed"]])
                self.assertFalse((s.root / "lib").exists() or (s.root / "tools").exists())
                b.open(s.address)
                b.wait("document.querySelector('#strip').innerText.includes('Not complete')")
                self.every_page(s, b)
                b.js("void (location.hash = '#home')")
                b.wait("document.querySelector('.way')")
                b.click("#strip a.go")
                b.wait("location.hash === '#settings/parts' && document.querySelectorAll('#parts .item').length > 6")
                b.wait("document.getElementById('parts').getBoundingClientRect().top < innerHeight")
                b.wait("document.querySelector('#recent').childElementCount")
                b.js("new Promise(r => setTimeout(r, 800))")
                # size and source first. Nothing is fetched here: it is cancelled
                b.click("#parts button.strong")
                b.wait("document.querySelector('dialog')?.innerText.includes('github.com') && document.querySelector('dialog')?.innerText.includes('MB')")
                b.key("Escape")
                b.wait("!document.querySelector('dialog')")
                self.assertIsNone(s.ask("parts/list")["work"])
                self.assertFalse((s.root / "local" / "parts").exists())
                if not full:        # adding says plainly what is missing, and adds nothing
                    with self.assertRaises(urllib.error.HTTPError) as no:
                        s.ask("import/start", folder=str(ROOT / "tests" / "samples" / "family" / "Camera"))
                    self.assertEqual(no.exception.code, 400)
                self.assertEqual([p for p in b.problems if "/m/" not in p and not re.search("/api/(groups/offers|item/near)$", p)], [])

    def test_an_archive_that_cant_be_opened(self):
        """The welcome page and the parts draw all the same."""
        s = Started(self)
        (s.root / "archive").write_text("not a folder", "utf-8")
        with s, Browser(390, 800) as b:
            s.ready("failed")
            b.open(s.address)
            b.wait("document.querySelector('#page').innerText.includes('The archive can\u2019t be opened') && document.querySelectorAll('.way').length === 3")
            b.js("void (location.hash = '#settings/parts')")
            b.wait("document.querySelectorAll('#parts .item').length > 6")

    def test_what_a_release_is_tried_with(self):
        s = Started(self)
        done = subprocess.run([str(s.root / "runtime/python-3.13.17/python.exe"), "-B", "-c", "import ssl, ctypes, kinfolio.server, kinfolio.launch, sys; from kinfolio import web; web.load(); print(sorted({'PIL', 'numpy', 'cv2', 'pillow_heif'} & set(sys.modules)))"], capture_output=True, text=True, env=s.env)
        self.assertEqual(done.stdout.strip(), "[]", done.stderr)


@unittest.skipUnless(edge(), "Edge is not on this computer")
class GettingThem(Case):
    """The whole way in the app: get, progress, stop, restart, back. With a made-up part and a made-up server."""

    def test_the_whole_way(self):
        s = Started(self)
        self.root = s.root          # the made-up list goes into this copy
        self.here()
        self.entry(toy(big=os.urandom(60_000).hex()), way="slow", owns=["lib/toy", "lib/toy-*.dist-info", "lib/big"])
        with s, Browser(390, 800) as b:
            s.ready()
            b.open(s.address)
            b.js("void (location.hash = '#settings/parts')")
            b.wait("document.querySelector('#parts [data-part]')?.innerText.includes('an older version is here')")
            # A button that is there but can't be pressed yet: KinFolio is still putting a part in its place
            press = lambda words, inside="#parts": (b.wait(f"[...document.querySelectorAll('{inside} button')].some(e => e.textContent === '{words}' && !e.disabled)"), b.js(f"void [...document.querySelectorAll('{inside} button')].find(e => e.textContent === '{words}').click()"))  # noqa: E731
            press("Update")
            b.wait("document.querySelector('dialog')?.innerText.includes('127.0.0.1')")
            b.click("dialog button.change")
            b.wait("document.querySelector('#parts progress')")
            with self.assertRaises(urllib.error.HTTPError):
                s.ask("restart")
            press("Stop")
            b.wait("document.querySelector('#parts [data-part]')?.innerText.includes('Stopped')")
            self.entry(toy())
            press("Update")
            b.click("dialog button.change")
            b.wait("document.querySelector('#parts [data-part]')?.innerText.includes('ready, after a restart')", 30)
            self.assertLessEqual(b.js("document.getElementById('detail').scrollWidth - document.getElementById('detail').clientWidth"), 0)
            b.js("void (window.before = true)")
            press("Restart now")
            b.wait("!window.before && typeof partsList === 'object'", 40)      # the page has loaded again
            b.wait("document.querySelector('#parts [data-part]')?.innerText.includes('Version 2.0') && document.querySelector('#parts [data-part]')?.innerText.includes('Back to 1.0')", 40)
            self.assertEqual(self.whole(), "new")
            press("Back to 1.0")
            b.js("void (window.before = true)")
            press("Restart now")
            b.wait("!window.before && typeof partsList === 'object'", 40)      # the page has loaded again
            b.wait("document.querySelector('#parts [data-part]')?.innerText.includes('Version 1.0')", 40)
            self.assertEqual(self.whole(), "old")
            self.assertEqual([p for p in b.problems if "ERR_CONNECTION" not in p and "400" not in p], [])


class Copies(unittest.TestCase):
    def test_the_parts_go_along(self):
        from kinfolio.core import Archive, copies, jobs
        with tempfile.TemporaryDirectory(prefix="kf-w-copy-", ignore_cleanup_errors=True) as folder:
            root, target = Path(folder) / "here", Path(folder) / "there"
            for name, text in {"app/kinfolio/x.py": "", "lib/toy/__init__.py": "x = 1", "tools/ffmpeg/part.json": '{"version": "9.1"}', "local/parts/ready/toy/part.json": "{}", "local/parts/before/toy/part.json": "{}"}.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, "utf-8")
            with Archive.open(root) as a:
                job = jobs.Job()
                job.run(copies.copy_to, a, target, by="Ruth", name="Omar's drive")
                self.assertEqual(job.state, "done", job.error)
            self.assertEqual((target / "lib/toy/__init__.py").read_text(), "x = 1")
            self.assertTrue((target / "tools/ffmpeg/part.json").exists())
            self.assertFalse((target / "local").exists(), "what was still waiting stays here")


if __name__ == "__main__":
    unittest.main()
