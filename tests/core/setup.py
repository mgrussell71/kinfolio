"""Every test starts with `import setup` (run with -s tests). It finds the core, here or inside a finished app."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]  # tests/
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kinfolio  # noqa: E402,F401
from kinfolio.core import paths  # noqa: E402

_tool = paths.tool
paths.tool = lambda *parts: Path("no reader in the tests") if parts[0] == "tesseract" else _tool(*parts)       # the same with and without Tesseract on this drive. The real one: tests/test_reader.py

SAMPLES = HERE / "samples"
sys.path.insert(1, str(HERE))
import family_tree  # noqa: E402

family_tree.write(SAMPLES)


class Case(unittest.TestCase):
    """A test with a temporary folder of its own."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kf-core-test "))
        self.opened = []

    def tearDown(self):
        for a in self.opened:
            try:
                a.close()
            except Exception:  # noqa: BLE001
                pass
        from kinfolio.core import safe
        shutil.rmtree(safe.long(self.tmp, always=True), ignore_errors=True)

    def archive(self, name="one"):
        from kinfolio.core import Archive
        a = Archive.open(self.tmp / name)
        self.opened.append(a)
        return a


def child(code: str, *arguments, kill_at: str = "", timeout: float = 110) -> subprocess.CompletedProcess:
    """Run code in another Python with the core ready. kill_at="copy:3" ends it there, as if the drive was unplugged."""
    start = f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parent)!r}); import setup\n"
    env = {**os.environ, "KINFOLIO_KILL_AT": kill_at}
    return subprocess.run([sys.executable, "-B", "-c", start + code, *map(str, arguments)], env=env, capture_output=True, text=True, timeout=timeout)


def item(a, sha=None, name="photo.jpg", type_="photo", **more):
    """A made-up item record without a file, for tests about facts."""
    import secrets
    sha = sha or secrets.token_hex(32)
    a.write([{"about": sha, "kind": "item", "key": "m-test", "by": "Import", "value": {"name": name, "folder": "Test", "path": f"originals/Undated/Test/{name}~{sha[:8]}.jpg",
              "size": 1000, "type": type_, "import": "m-test", **more}}])
    return sha


_ready: dict = {}


def family_archive(target: Path):
    """An archive with the sample family imported, copied to `target`. The import itself runs once per test run."""
    import atexit
    from kinfolio.core import Archive, importer, jobs
    if "path" not in _ready:
        folder = Path(tempfile.mkdtemp(prefix="kf-core-family "))
        atexit.register(shutil.rmtree, folder, ignore_errors=True)
        a = Archive.open(folder / "family")
        job = jobs.Job("Import").run(importer.add_folder, a, SAMPLES / "family", by="Ruth")
        a.close()
        assert job.state == "done", job.error
        _ready.update(path=folder / "family", report=job.result)
    shutil.copytree(_ready["path"], target)
    return Archive.open(target), _ready["report"]


class Family(Case):
    """A test that starts with the sample family already imported: self.a, self.sha["Christmas 1987/xmas_1.jpg"], self.truth."""

    def setUp(self):
        import json
        super().setUp()
        self.a, self.report = family_archive(self.tmp / "family")
        self.opened.append(self.a)
        self.truth = json.loads((SAMPLES / "truth.json").read_text("utf-8"))
        self.files = {k[7:]: v for k, v in self.truth["files"].items() if k.startswith("family/")}
        self.sha = {f"{folder}/{name}"[7:]: sha for sha, name, folder in self.a.db.execute("SELECT sha, name, folder FROM items")}

    def tree(self):
        """Bring in the family tree and return {name: person ID}."""
        from kinfolio.core import gedcom
        self.grown = gedcom.bring_in(self.a, self.report["trees"][0], by="Ruth")
        return {n: i for i, n in self.a.db.execute("SELECT id, name FROM entities WHERE type='person'")}

    def who(self, sha: str, face: str) -> str | None:
        """Who a face really is, by the truth file."""
        from kinfolio.core import faces, index
        path = next(k for k, v in self.sha.items() if v == sha)
        box = next(f["box"] for f in faces.of(self.a, sha) if f["face"] == face)
        those = sorted(((index.overlap({"box": t["box"]}, {"box": box}), t["person"]) for t in self.files[path].get("faces", ())), reverse=True)
        return those[0][1] if those and those[0][0] > 0.2 else None


def edge() -> Path | None:
    """Edge, for tests with a browser of their own: always with --headless and a --user-data-dir in a temporary folder."""
    places = (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""))
    return next((p for p in (Path(x) / "Microsoft/Edge/Application/msedge.exe" for x in places if x) if p.exists()), None)
