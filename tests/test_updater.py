"""Updating, against a made-up GitHub. A release is made of what git would put in one, so a file git leaves out is missed here
too. The copy that is updated sits in a temporary folder, with a small made-up archive beside it."""
import http.server
import io
import json
import re
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from kinfolio.updater import NEEDS, UpdateError, Updater

ROOT = Path(__file__).resolve().parents[1]
OLD, NEW = "a" * 40, "b" * 40


def tracked():
    listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "-co", "--exclude-standard"], capture_output=True,
                            check=True).stdout.decode("utf-8").split("\0")
    return [f for f in listed if f and (ROOT / f).is_file()]


FILES = {name: (ROOT / name).read_bytes() for name in tracked()}


class GitHub:
    """Answers the three questions the updater asks."""

    def __init__(self):
        self.change, self.damaged, self.asked = {}, False, []
        outer = self

        class Answer(http.server.BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                outer.asked.append((self.path, dict(self.headers)))
                extra = {}
                if "/zipball/" in self.path:
                    data = b"not a zip" if outer.damaged else outer.release()
                else:
                    data = json.dumps([{"sha": sha, "commit": {"committer": {"date": day}, "message": text}} for sha, day, text in (
                        (NEW, "2027-01-02T10:00:00Z", "Import a folder\n\nMore about it."), (OLD, "2027-01-01T10:00:00Z", "Clean start"))]).encode()
                    extra["Link"] = '<https://x/commits?per_page=1&page=2>; rel="next", <https://x/commits?per_page=1&page=7>; rel="last"'
                self.send_response(200)
                for name, value in {**extra, "Content-Length": str(len(data))}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data)

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Answer)
        self.api = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def release(self):
        files = {**FILES, "docs/new.md": b"new\n", **self.change}
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as packed:
            for name, data in files.items():
                if data is not None:
                    packed.writestr(f"owner-kinfolio-{NEW[:7]}/{name}", data)
        return out.getvalue()


class Updating(unittest.TestCase):
    def setUp(self):
        self.github = GitHub()
        self.addCleanup(self.github.server.server_close)
        self.addCleanup(self.github.server.shutdown)
        folder = tempfile.TemporaryDirectory(prefix="kinfolio update ", ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name, data in {**FILES, "docs/before.md": b"before\n", "archive/photos/1987/swim.jpg": b"\xff\xd8made up",
                           "archive/facts.jsonl": b'{"who":"made up"}\n'}.items():
            (self.root / name).parent.mkdir(parents=True, exist_ok=True)
            (self.root / name).write_bytes(data)
        (self.root / "app/version.json").write_text(json.dumps({"commit": OLD, "date": "2027-01-01T10:00:00Z", "title": "Clean start"}))
        self.updater = Updater(self.root, self.github.api)
        self.before = self.everything()

    def everything(self, inside=""):
        return {f.relative_to(self.root).as_posix(): f.read_bytes() for f in (self.root / inside).rglob("*")
                if f.is_file() and f.relative_to(self.root).parts[0] not in ("backups", "logs")}

    def refuses(self, words, sha=NEW):
        with self.assertRaisesRegex(UpdateError, words):
            self.updater.install(sha)
        self.assertEqual(self.everything(), self.before, "nothing may have changed")

    def test_what_a_release_needs_is_in_git(self):
        self.assertEqual(set(NEEDS) - set(FILES), set())
        self.assertIn("runtime/python-3.13.17/_ssl.pyd", FILES)

    def test_shows_what_is_new_and_nothing_about_this_pc(self):
        found = self.updater.check()
        self.assertEqual((found["newer"], found["current"], [c["title"] for c in found["changes"]]), (True, False, ["Import a folder"]))
        (_, headers), = self.github.asked
        self.assertEqual(headers["User-Agent"], "KinFolio")
        self.assertNotIn("Authorization", headers)

    def test_a_copy_from_a_zip_gets_the_newest(self):
        (self.root / "app/version.json").unlink()
        found = self.updater.check()
        self.assertTrue(found["newer"] and found["more"])

    def test_up_to_date_is_said_only_when_github_says_so(self):
        (self.root / "app/version.json").write_text(json.dumps({"commit": NEW}))
        self.assertTrue(self.updater.check()["current"])
        with self.assertRaisesRegex(UpdateError, "could not be reached"):
            Updater(self.root, "http://127.0.0.1:9").check()

    def test_a_git_checkout_is_left_alone(self):
        (self.root / ".git").mkdir()
        self.assertFalse(self.updater.check()["current"])
        self.refuses("git checkout")

    def test_bad_releases_change_nothing(self):
        self.refuses("does not list", "c" * 40)
        self.github.damaged = True
        self.refuses("damaged")
        self.github.damaged = False
        for change, words in (({"app/ui/app.js": None}, "missing app/ui/app.js"),
                              ({"runtime/python-3.13.17/_ssl.pyd": None}, "does not start"),
                              ({"app/kinfolio/server.py": b"def broken(:\n"}, "error in server.py"),
                              ({"app/kinfolio/server.py": b"import not_there\n"}, "does not start")):
            self.github.change = change
            self.refuses(words)

    def test_a_failure_halfway_puts_the_version_before_it_back(self):
        with open(self.root / "app/ui/index.html", "rb"):  # Windows then refuses to rename the folder
            self.refuses("previous version was put back")

    def test_start_cmd_finishes_an_update_that_was_cut_off(self):
        (self.root / "app").rename(self.root / "app.before")
        done = subprocess.run(["cmd", "/c", str(self.root / "Start.cmd"), "--check-update", "--api", self.github.api],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertIn("Import a folder", done.stdout, done.stderr)
        self.assertEqual(self.everything(), self.before)

    def test_from_the_page(self):
        """A running KinFolio checks, installs and restarts, as Update now does."""
        done = subprocess.run(["cmd", "/c", str(self.root / "Start.cmd"), "--no-browser", "--api", self.github.api],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)
        base, key = re.search(r"(http://127\.0\.0\.1:\d+)/#token=(\w+)", done.stdout).groups()

        def ask(path, body=None):
            data = None if body is None else json.dumps(body).encode()
            with urllib.request.urlopen(urllib.request.Request(base + path, data, {"X-Token": key}), timeout=90) as answer:
                return json.loads(answer.read())
        try:
            first = ask("/api/ping")["pid"]
            self.assertTrue(ask("/api/app")["checkDue"])
            newest = ask("/api/update/check", {"auto": True})["changes"][0]["sha"]
            self.assertFalse(ask("/api/app")["checkDue"], "asked by itself only once each start")
            backup = ask("/api/update/install", {"sha": newest})["backup"]
            ask("/api/restart", {})
            end, now = time.monotonic() + 30, first
            while now == first and time.monotonic() < end:
                time.sleep(0.3)
                try:
                    now = ask("/api/ping")["pid"]
                except (urllib.error.URLError, OSError):
                    pass
            self.assertNotEqual(now, first)
            version = ask("/api/app")["version"]
            self.assertEqual((version["commit"], version["title"], version["number"]), (NEW, "Import a folder", 7))
            self.assertTrue(ask("/api/update/check", {})["current"])
        finally:
            ask("/api/quit", {})
        now = self.everything("archive")        # KinFolio opens the archive and may add its own files, but what was there stays as it was
        self.assertEqual({k: now.get(k) for k in self.before if k.startswith("archive/")}, {k: v for k, v in self.before.items() if k.startswith("archive/")})
        self.assertTrue((self.root / "docs/new.md").exists())
        self.assertFalse((self.root / "docs/before.md").exists(), "files a release dropped are gone")
        self.assertEqual([f.name for f in self.root.iterdir() if f.suffix in (".new", ".before", ".part")], [])
        with zipfile.ZipFile(self.root / "backups" / backup) as packed:
            self.assertEqual(packed.read("docs/before.md"), b"before\n")


if __name__ == "__main__":
    unittest.main()
