"""The server: when it stops, who it answers, and a real start, restart and quit from a copy without git."""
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

from kinfolio.server import PageLife

ROOT = Path(__file__).resolve().parents[1]
A, B = "a" * 16, "b" * 16


class Pages(unittest.TestCase):
    def setUp(self):
        self.life = PageLife(close=10, nobody=3600, silent=10800)

    def wait(self, seconds, busy=False):
        return any(self.life.over(busy, step=1) for _ in range(seconds))

    def test_stops_after_the_last_page_closes(self):
        self.life.say(A, True)
        self.life.say(B, True)
        self.life.say(A, False)
        self.assertFalse(self.wait(60))
        self.life.say(B, False)
        self.assertFalse(self.wait(9))
        self.assertTrue(self.wait(2))

    def test_a_reload_does_not_stop_it(self):
        self.life.say(A, True)
        self.life.say(A, False)
        self.wait(3)
        self.life.say(B, True)
        self.assertFalse(self.wait(60))

    def test_a_late_message_does_not_bring_a_closed_page_back(self):
        self.life.say(A, True)
        self.life.say(A, False)
        self.life.say(A, True)
        self.assertTrue(self.wait(11))

    def test_never_stops_while_busy(self):
        self.life.say(A, True)
        self.life.say(A, False)
        self.assertFalse(self.wait(5000, busy=True))

    def test_a_night_asleep_is_one_step(self):
        self.life.say(A, True)
        self.life.last -= 8 * 3600
        self.assertFalse(self.life.over(False))
        self.assertIn(A, self.life.pages)


class Live(unittest.TestCase):
    def ask(self, path, method="GET", **headers):
        request = urllib.request.Request(self.base + path, method=method, headers={"X-Token": self.token, **headers})
        try:
            with urllib.request.urlopen(request, timeout=10) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as problem:
            return problem.code, json.loads(problem.read())

    def gone(self):
        try:
            self.ask("/api/ping")
            return False
        except OSError:
            return True

    def test_start_restart_quit(self):
        with tempfile.TemporaryDirectory(prefix="kinfolio test ", ignore_cleanup_errors=True) as folder:
            root = Path(folder)
            os.environ["KINFOLIO_PC"] = str(root / "pc")      # who is speaking: never in the real place
            self.addCleanup(os.environ.pop, "KINFOLIO_PC", None)
            for one in ("app", "runtime"):
                shutil.copytree(ROOT / one, root / one, ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy(ROOT / "Start.cmd", root)

            def start():
                done = subprocess.run(["cmd", "/c", str(root / "Start.cmd"), "--no-browser"], capture_output=True, text=True,
                                      stdin=subprocess.DEVNULL, timeout=90)
                return re.search(r"(http://127\.0\.0\.1:\d+)/#token=(\w+)", done.stdout) or self.fail(done.stdout + done.stderr)

            self.base, self.token = start().groups()
            try:
                first = self.ask("/api/ping")[1]["pid"]
                self.assertEqual(start().groups(), (self.base, self.token), "a second start opens the running one")
                self.assertEqual(self.ask("/api/ping", **{"X-Token": "wrong"})[0], 401)
                self.assertEqual(self.ask("/api/ping", Host="example.com")[0], 403)
                self.assertEqual(self.ask("/api/ping", Origin="http://example.com")[0], 403)
                self.assertEqual(self.ask("/..%5Ckinfolio%5Cserver.py")[0], 404)
                self.assertFalse(self.ask("/api/app")[1]["checkout"])
                self.assertEqual(self.ask("/api/restart", "POST")[0], 200)
                end, now = time.monotonic() + 30, first
                while now == first and time.monotonic() < end:
                    time.sleep(0.3)
                    try:
                        now = self.ask("/api/ping")[1]["pid"]
                    except OSError:
                        pass
                self.assertNotEqual(now, first, "another server took its place, at the same address")
                self.assertNotIn(self.token, (root / "logs" / "server.log").read_text("utf-8"))
            finally:
                self.ask("/api/quit", "POST")
            end = time.monotonic() + 15
            while not self.gone() and time.monotonic() < end:
                time.sleep(0.3)
            self.assertTrue(self.gone(), "Quit stops it")


if __name__ == "__main__":
    unittest.main()
