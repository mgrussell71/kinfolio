"""A KinFolio to try things on, each with its own data folder and port, so several can run at the same time.

In a test:      with Rig(samples=True) as r:  r.ask("find/items", limit=3);  r.address
By hand:        runtime\\python-3.13.17\\python.exe -B tests/rig.py pages          a made-up family, ready to look at
                It keeps its data in local/rig/pages, prints the address, and runs until Ctrl+C, or until the file local/rig/pages/stop is there.
                --fresh begins again, --empty begins without anything.
"""
import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from kinfolio.core import paths  # noqa: E402

SAMPLES = ROOT / "tests" / "samples"
sys.path.insert(1, str(ROOT / "tests"))
import family_tree  # noqa: E402

family_tree.write(SAMPLES)
_tool = paths.tool
paths.tool = lambda *parts: Path("no reader in the tests") if parts[0] == "tesseract" else _tool(*parts)       # the same with and without Tesseract on this drive. The real one: tests/test_reader.py


class Refused(Exception):
    def __init__(self, code, answer):
        super().__init__(f"{code}: {answer.get('error')}")
        self.code, self.answer = code, answer


def make_family(folder: Path, by="Ruth", me="Elena Marsh") -> None:
    """An archive with the sample family, its tree, some confirmed faces, places, events and stories. Takes about half a minute."""
    from kinfolio.core import Archive, bulk, copies, faces, gedcom, importer, jobs, places, search
    truth = json.loads((SAMPLES / "truth.json").read_text("utf-8"))
    with Archive.open(folder) as a:
        report = jobs.Job().run(importer.add_folder, a, SAMPLES / "family", by=by)
        assert report.state == "done", report.error
        gedcom.bring_in(a, report.result["trees"][0], by=by)
        people = {p["name"]: p["id"] for p in search.entities(a, "person")}
        paths = {f"{f}/{n}": s for s, n, f in a.db.execute("SELECT sha, name, folder FROM items")}
        for name, (lat, lon) in truth["places"].items():
            places.create(a, name, by=by, lat=lat, lon=lon, radius=400)
        places.suggest(a)
        lake = places.find(a, "Lake house")[0]["id"]
        holiday = a.new("event", "Summer at the lake", by=by, date="1978-07", place=lake)
        bulk.apply(a, search.shas(a, {"folder": "family/1978-07 Summer at the lake"}), {"kind": "event", "key": holiday}, by=by, label="Summer at the lake")
        wedding = a.new("event", "The wedding of Ida and Marcus", by=by, date="1959-06")
        bulk.apply(a, search.shas(a, {"folder": "family/Old album/Wedding June 1959"}), {"kind": "event", "key": wedding}, by=by, label="Wedding")
        for path, true in truth["files"].items():          # half of the faces get their right name; the rest is for the naming page
            sha = paths.get(path)
            if not sha or not true.get("faces"):
                continue
            for face in faces.of(a, sha)[::2]:
                from kinfolio.core.index import overlap
                best = max(true["faces"], key=lambda t: overlap({"box": t["box"]}, {"box": face["box"]}))
                if overlap({"box": best["box"]}, {"box": face["box"]}) > .3 and best["person"] in people:
                    faces.name(a, [{"sha": sha, "face": face["face"]}], people[best["person"]], by=by)
        faces.suggest(a)
        one = search.shas(a, {"events": [holiday]})[0]
        a.say(one, "story", "The boat leaked, and nobody minded. We bailed it out with the blue tin.", key="s-boat", by=by)
        a.say(one, "title", "On the pier", by=by)
        a.say(one, "title", "Holiday", by="Omar")          # to be settled
        letter = next((s for s, in a.db.execute("SELECT sha FROM items WHERE type='document' AND name LIKE '%letter%'")), None)
        if letter:
            a.say(letter, "person", key=f"{people['Ida Vale']}/wrote", by=by)
            a.say(letter, "person", key=f"{people['Marcus Marsh']}/about", by=by)
        copies.describe(a, by=by, name="Ruth's drive", holder="Ruth", where="Penhallow")
        me = people[me]
    (folder / "local").mkdir(exist_ok=True)
    (folder / "local" / "settings.json").write_text(json.dumps({"by": "Elena", "me": me, "known": [{"by": "Elena", "me": me}]}), "utf-8")


def family(target: Path) -> None:
    """A copy of one made-up family that is kept in local/rig, because making it takes a while."""
    home = ROOT / "local" / "rig"
    kept = home / f"_family-{Path(__file__).stat().st_mtime_ns}"         # a changed rig.py gets a new one. Never replaced: another test may be copying it
    if not kept.exists():
        home.mkdir(parents=True, exist_ok=True)
        fresh = Path(tempfile.mkdtemp(prefix="_making-", dir=home))
        make_family(fresh)
        try:
            fresh.rename(kept)
        except OSError:  # another test made it at the same moment
            shutil.rmtree(fresh, ignore_errors=True)
            if not kept.exists():
                raise
        for old in home.glob("_family*"):
            if old != kept:
                shutil.rmtree(old, ignore_errors=True)
    for part in ("archive", "cache", "local"):
        shutil.copytree(kept / part, target / part, dirs_exist_ok=True, ignore=shutil.ignore_patterns("in-use.lock"))


class Rig:
    """A running server with a data folder of its own. samples=True: the made-up family; False: an empty archive. addons: a folder used as tools/addons.
    reader: with the Tesseract of this drive; else there is none, so that the tests are the same everywhere."""

    def __init__(self, samples: bool = False, data: Path | None = None, addons: Path | None = None, reader: bool = False):
        self.own, self.addons, self.reader = data is None, addons, reader
        self.data = Path(data or tempfile.mkdtemp(prefix="kf-rig-"))
        self.data.mkdir(parents=True, exist_ok=True)
        if samples and not (self.data / "archive").exists():
            family(self.data)
        self.token = secrets.token_hex(24)
        self.process = None

    def __enter__(self) -> "Rig":
        os.environ.pop("KINFOLIO_PC", None)     # who is speaking is kept in the data folder of this Rig, never in the real place
        self.log = open(self.data / "server-output.txt", "a+", encoding="utf-8")
        code = ("import sys; from pathlib import Path; from kinfolio.server import App, listen, run; from kinfolio import pc\n"
                "from kinfolio.core import paths; real, mine = paths.tool, sys.argv[2]\n"
                "paths.tool = lambda *parts: Path(mine, *parts[1:]) if mine and parts[0] == 'addons' else Path('no reader') if parts[0] == 'tesseract' and sys.argv[3] != 'reader' else real(*parts)\n"
                "app = App(0, sys.stdin.readline().strip(), data=Path(sys.argv[1])); server = listen(app); print('port', app.port, flush=True); app.open(); run(app, server); app.close()")
        self.process = subprocess.Popen([sys.executable, "-B", "-c", code, str(self.data), str(self.addons or ""), "reader" if self.reader else ""], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.log, text=True,
                                        creationflags=subprocess.CREATE_NO_WINDOW)
        self.process.stdin.write(self.token + "\n")
        self.process.stdin.flush()
        self.port = int(re.match(r"port (\d+)", self.process.stdout.readline())[1])
        self.base = f"http://127.0.0.1:{self.port}"
        self.address = f"{self.base}/#token={self.token}"
        end = time.monotonic() + 60
        while (now := self.ask("status"))["state"] == "opening" and time.monotonic() < end:
            time.sleep(.1)
        self.media = now.get("media")
        return self

    def __exit__(self, *_):
        try:
            for job in self.ask("jobs/list")["jobs"]:
                self.ask("jobs/stop", id=job["id"])
        except Exception:  # noqa: BLE001
            pass
        self.process.kill()
        self.process.wait(10)
        self.process.stdin.close()
        self.process.stdout.close()
        self.log.close()
        if self.own:
            shutil.rmtree(self.data, ignore_errors=True)

    def ask(self, name: str, /, **body) -> dict:
        """POST /api/<name>. A refusal is a Refused, with .code and .answer."""
        request = urllib.request.Request(f"{self.base}/api/{name}", json.dumps(body).encode(), {"X-Token": self.token, "Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=90) as answer:
                return json.loads(answer.read())
        except urllib.error.HTTPError as problem:
            raise Refused(problem.code, json.loads(problem.read())) from None

    def fetch(self, path: str, **headers) -> tuple[int, dict, bytes]:
        """GET /m/<media key>/<path>: a picture or video."""
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{self.base}/m/{self.media}/{path}", headers=headers), timeout=60) as answer:
                return answer.status, dict(answer.headers), answer.read()
        except urllib.error.HTTPError as problem:
            return problem.code, dict(problem.headers), problem.read()

    def finish(self, job: dict, seconds: float = 100) -> dict:
        """Wait for a job, {"job": id}, and return how it ended."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            now = next(j for j in self.ask("jobs/list")["jobs"] if j["id"] == job["job"])
            if now["state"] in ("done", "failed", "stopped"):
                return now
            time.sleep(.1)
        raise TimeoutError(str(now))


def main():
    options = argparse.ArgumentParser()
    options.add_argument("name")
    options.add_argument("--fresh", action="store_true")
    options.add_argument("--empty", action="store_true")
    given = options.parse_args()
    data = ROOT / "local" / "rig" / given.name
    stop = data / "stop"
    if given.fresh:
        shutil.rmtree(data, ignore_errors=True)
    stop.unlink(missing_ok=True)
    with Rig(samples=not given.empty, data=data) as r:
        print(f"{r.address}\nprocess {r.process.pid}. To stop: make the file {stop}", flush=True)
        try:
            while not stop.exists() and r.process.poll() is None:
                time.sleep(.5)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
