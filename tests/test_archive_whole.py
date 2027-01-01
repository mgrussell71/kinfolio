"""A whole drive: the program with its tools and a made-up family, copied to another folder, stopped, gone on, and started there.

It copies about 1.5 GB in the temporary folder, so it only runs when asked for:
    set KINFOLIO_WHOLE=1, then: runtime\\python-3.13.17\\python.exe -B -m unittest discover -s tests -p "test_archive_whole.py"
"""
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

import rig

from kinfolio.launch import note

PARTS = ("app", "docs", "lib", "runtime", "tools", "Start.cmd", "LICENSE")


@unittest.skipUnless(os.environ.get("KINFOLIO_WHOLE"), "only with KINFOLIO_WHOLE=1")
class Whole(unittest.TestCase):
    def start(self, root: Path):
        os.environ["KINFOLIO_PC"] = str(root.parent / "pc")       # who is speaking: never in the real place
        self.addCleanup(os.environ.pop, "KINFOLIO_PC", None)
        done = subprocess.run(["cmd", "/c", str(root / "Start.cmd"), "--no-browser"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=90)
        base, token = (re.search(r"(http://127\.0\.0\.1:\d+)/#token=(\w+)", done.stdout) or self.fail(done.stdout + done.stderr)).groups()

        def ask(name, /, **body):
            request = urllib.request.Request(f"{base}/api/{name}", json.dumps(body).encode(), {"X-Token": token}, method="POST")
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.loads(answer.read())
        self.addCleanup(note(root).unlink, missing_ok=True)
        self.addCleanup(self.quit, ask)
        while (now := ask("status"))["state"] == "opening":
            time.sleep(.2)
        self.assertEqual(now["state"], "ready", now["error"])
        self.calm(ask)
        return ask

    @staticmethod
    def quit(ask):
        try:
            for job in ask("jobs/list")["jobs"]:
                ask("jobs/stop", id=job["id"])
            for _ in range(50):
                try:
                    ask("quit")
                    break
                except urllib.error.HTTPError:      # a job is still ending
                    time.sleep(.2)
            while True:
                ask("status")
                time.sleep(.2)
        except OSError:
            time.sleep(1)       # it lets go of its files

    @staticmethod
    def calm(ask):
        while any(j["state"] in ("waiting", "running", "stopping") for j in ask("jobs/list")["jobs"]):
            time.sleep(.1)
        return (ask("jobs/list")["jobs"] or [None])[-1]

    def test_it(self):
        tmp = Path(tempfile.mkdtemp(prefix="kf-whole-"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        one, two = tmp / "one", tmp / "drive two"
        one.mkdir()
        (one / "TRIAL.txt").write_text("A test: it never asks GitHub for an update.", "utf-8")
        for part in PARTS:
            source = rig.ROOT / part
            if source.is_dir():
                shutil.copytree(source, one / part, ignore=shutil.ignore_patterns("__pycache__"))
            elif source.exists():
                shutil.copy(source, one / part)
        rig.family(one)
        ask = self.start(one)
        ask("drives/return", text="Ruth, 1 Harbour Road")
        ask("drives/copy", folder=str(two), name="Omar's drive", holder="Omar")
        while (now := ask("jobs/list")["jobs"][-1])["kind"] != "copy" or now["state"] == "running" and not (now["text"] == "Copying" and now["done"] > 400):
            time.sleep(.02)
        ask("jobs/stop", id=now["id"])
        self.assertEqual(self.calm(ask)["state"], "stopped", now)
        self.assertTrue((two / "archive" / "copying.json").exists())
        sha = ask("find/items", limit=1)["items"][0]["sha"]
        ask("import/start", folder=str(rig.SAMPLES / "later"))
        self.assertEqual(self.calm(ask)["state"], "done")
        ask("drives/copy", folder=str(two), name="Omar's drive", holder="Omar")
        end = self.calm(ask)
        self.assertEqual((end["state"], end["result"]["finished"], end["result"]["problems"]), ("done", True, []), end)

        files = lambda root, part: {p.relative_to(root).as_posix() for p in (root / part).rglob("*") if p.is_file() and "__pycache__" not in p.parts}  # noqa: E731
        for part in ("app", "docs", "lib", "runtime", "tools", "viewer"):
            self.assertEqual(files(one, part) - files(two, part), set(), part)
        for name in ("Start.cmd", "IF FOUND, PLEASE RETURN TO.txt"):
            self.assertTrue((two / name).is_file(), name)
        self.assertFalse((two / "local").exists() or (two / "logs").exists())

        there = self.start(two)
        self.assertEqual((there("status")["counts"]["items"], there("status")["by"]), (64, None), "it asks again who is speaking")
        drives = there("drives/list")
        self.assertEqual((drives["copies"][0]["name"], drives["return_to"]), ("Omar's drive", "Ruth, 1 Harbour Road"))
        self.assertFalse(there("viewer/state")["changed"])
        there("who/set", by="Omar")
        there("item/turn", sha=sha, turn=90)            # its own pictures, with its own tools
        there("drives/check", full=True)
        self.assertTrue(self.calm(there)["result"]["ok"])


if __name__ == "__main__":
    unittest.main()
