"""Finds a newer release of KinFolio on GitHub and installs it in place, when asked to.

The same way as the owner's other apps: a release is a commit on main that changed app/, its first line is shown as
"what's new", and app/version.json says which one this copy is. Only a release GitHub lists is ever installed.
Installing replaces app/, docs/ and the files in TOP, and adds a runtime this drive does not have yet. Everything else
on the drive, the family's archive first of all, is never touched. The version before is zipped into backups/ and put
back if installing fails. A git checkout is never updated: git does that.

The repository is public: GitHub is asked without an account, a token or anything about this PC.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from kinfolio import pc

REPO = "mgrussell71/kinfolio"
API = "https://api.github.com"
DIRS = ("app", "docs")
TOP = ("Start.cmd", "README.md", "LICENSE")
# What a release must have before anything is changed.
NEEDS = ("Start.cmd", "app/runtime.txt", "app/kinfolio/launch.py", "app/kinfolio/server.py", "app/kinfolio/updater.py",
         "app/kinfolio/pc.py", "app/kinfolio/parts.py", "app/parts.json", "app/ui/index.html", "app/ui/app.js", "app/ui/update.js")
KEEP_BACKUPS = 5


class UpdateError(Exception):
    """Something to tell the person, in plain words."""


class Updater:
    def __init__(self, root: Path = pc.ROOT, api: str = API):
        self.root, self.api = Path(root), api.rstrip("/")
        self.asked = False  # whether this start of the app has asked GitHub already

    # ---- this copy ------------------------------------------------------------------------------

    def checkout(self) -> bool:
        return (self.root / ".git").exists() or (self.root / "TRIAL.txt").exists()

    def version(self) -> dict | None:
        try:
            found = json.loads((self.root / "app" / "version.json").read_text("utf-8"))
            return found if found.get("commit") else None
        except (OSError, ValueError, AttributeError):
            return None

    def info(self) -> dict:
        return {"version": self.version(), "checkout": self.checkout(), "checkDue": not self.checkout() and not self.asked}

    # ---- GitHub ---------------------------------------------------------------------------------

    def _get(self, path: str, to: Path | None = None, wait: float = 15):
        request = urllib.request.Request(f"{self.api}/repos/{REPO}/{path}", headers={
            "User-Agent": "KinFolio", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(request, timeout=300 if to else wait) as answer:
                if to is None:
                    return answer.read(), answer.headers
                with open(to, "wb") as file:
                    shutil.copyfileobj(answer, file)
                return b"", answer.headers
        except urllib.error.HTTPError as problem:
            if problem.code in (403, 429):
                raise UpdateError("GitHub is busy for now. Try again in an hour.") from None
            raise UpdateError(f"GitHub answered {problem.code}.") from None
        except OSError as problem:
            raise UpdateError(f"GitHub could not be reached: {getattr(problem, 'reason', problem)}") from None

    def releases(self, wait: float = 15) -> list[dict]:
        """Newest first."""
        data, _ = self._get("commits?path=app&sha=main&per_page=30", wait=wait)
        try:
            return [{"sha": c["sha"], "date": c["commit"]["committer"]["date"],
                     "title": c["commit"]["message"].strip().splitlines()[0]} for c in json.loads(data)]
        except (ValueError, KeyError, TypeError, IndexError):
            raise UpdateError("GitHub's answer could not be read.") from None

    def _number(self, sha: str) -> int | None:
        """How many releases there are up to this one; None when GitHub doesn't say."""
        try:
            _, headers = self._get(f"commits?path=app&sha={sha}&per_page=1")
            found = re.search(r'[?&]page=(\d+)>; rel="last"', headers.get("Link") or "")
            return int(found[1]) if found else 1
        except UpdateError:
            return None

    def check(self, auto: bool = False) -> dict:
        """What is new. Changes nothing. auto: the check the page does by itself when it opens, which gives up sooner."""
        out = {"newer": False, "current": False, "changes": [], "more": False, "message": ""}
        if self.checkout():
            return {**out, "message": "This copy is a git checkout: it is updated with git."}
        self.asked = True
        found = self.releases(wait=8 if auto else 15)
        if not found:
            return {**out, "message": "GitHub lists no releases."}
        mine = (self.version() or {}).get("commit")
        at = next((i for i, release in enumerate(found) if release["sha"] == mine), -1)
        if at == 0:
            return {**out, "current": True, "message": "Up to date."}
        return {**out, "newer": True, "more": at < 0, "changes": found[:10] if at < 0 else found[:at]}

    # ---- installing -----------------------------------------------------------------------------

    def install(self, sha: str) -> dict:
        """Installs one release that GitHub lists."""
        if self.checkout():
            raise UpdateError("This copy is a git checkout: it is updated with git.")
        new = next((r for r in self.releases() if r["sha"] == sha), None)
        if not new or not re.fullmatch("[0-9a-f]{40}", new["sha"]):
            raise UpdateError("GitHub does not list that release. Nothing was changed: check for updates again.")
        with tempfile.TemporaryDirectory(prefix="kinfolio-update-") as folder:
            work = Path(folder)
            self._get(f"zipball/{new['sha']}", to=work / "release.zip")
            try:
                with zipfile.ZipFile(work / "release.zip") as packed:
                    packed.extractall(work / "new")
                source = next((work / "new").iterdir())  # GitHub puts all of it in one folder
            except (zipfile.BadZipFile, StopIteration, OSError):
                raise UpdateError("The download was damaged. Nothing was changed: try again.") from None
            self._complete(source)
            version = {"commit": new["sha"], "date": new["date"], "number": self._number(new["sha"]),
                       "title": new["title"], "installed": time.strftime("%Y-%m-%dT%H:%M:%S")}
            (source / "app" / "version.json").write_text(json.dumps(version, indent=2) + "\n", "utf-8")
            try:
                self._add_runtime(source)
                backup = self._back_up()
            except OSError as problem:
                raise UpdateError(f"The update could not be prepared: {problem}. Nothing was changed.") from None
            self._put_in_place(source, backup)
        return {"version": version, "backup": backup.name}

    @staticmethod
    def _complete(source: Path) -> None:
        for needed in NEEDS:
            if not (source / needed).exists():
                raise UpdateError(f"The release is missing {needed}. Nothing was changed.")
        runtime = (source / "app" / "runtime.txt").read_text("utf-8").strip()
        python = source / "runtime" / runtime / "python.exe"
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", runtime) or not python.exists():
            raise UpdateError("The release is missing the Python it needs. Nothing was changed.")
        for file in (source / "app").rglob("*.py"):
            try:
                compile(file.read_bytes(), file.name, "exec")
            except (SyntaxError, ValueError):
                raise UpdateError(f"The release has an error in {file.name}. Nothing was changed.") from None
        try:  # the release's own Python must be able to start the release
            subprocess.run([str(python), "-B", "-c", "import ssl, ctypes, kinfolio.server, kinfolio.launch"], check=True,
                           capture_output=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            raise UpdateError("The release does not start on this PC. Nothing was changed.") from None

    def _add_runtime(self, source: Path) -> None:
        """A Python in use can't be replaced, so each version has a folder of its own, and is only ever added."""
        name = (source / "app" / "runtime.txt").read_text("utf-8").strip()
        target = self.root / "runtime" / name
        if target.exists():
            return
        part = target.with_name(name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        shutil.copytree(source / "runtime" / name, part)
        part.rename(target)

    def _back_up(self) -> Path:
        folder = self.root / "backups"
        folder.mkdir(exist_ok=True)
        commit = (self.version() or {}).get("commit", "unknown")[:7]
        backup = folder / f"app-{time.strftime('%Y%m%d-%H%M%S')}-{commit}.zip"
        with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as packed:
            for one in DIRS:
                for file in sorted((self.root / one).rglob("*")):
                    if file.is_file() and "__pycache__" not in file.parts:
                        packed.write(file, file.relative_to(self.root).as_posix())
            for one in TOP:
                if (self.root / one).exists():
                    packed.write(self.root / one, one)
        for older in sorted(folder.glob("app-*.zip"))[:-KEEP_BACKUPS]:
            older.unlink()
        return backup

    def _put_in_place(self, source: Path, backup: Path) -> None:
        """Copies beside the old first, then swaps by renaming. Start.cmd finishes a swap that was cut off."""
        swapped, top = [], {}
        try:
            for one in DIRS:
                shutil.rmtree(self.root / f"{one}.new", ignore_errors=True)
                shutil.rmtree(self.root / f"{one}.before", ignore_errors=True)
                if (source / one).is_dir():
                    shutil.copytree(source / one, self.root / f"{one}.new")
            for one in TOP:
                if (source / one).exists():
                    top[one] = (self.root / one).read_bytes() if (self.root / one).exists() else None
                    self._write(self.root / one, (source / one).read_bytes())
            for one in reversed(DIRS):  # app last: it is what counts
                if (self.root / f"{one}.new").exists():
                    if (self.root / one).exists():
                        (self.root / one).rename(self.root / f"{one}.before")
                    swapped.append(one)
                    (self.root / f"{one}.new").rename(self.root / one)
        except OSError as problem:
            try:
                for one in swapped:
                    if (self.root / f"{one}.before").exists():
                        shutil.rmtree(self.root / one, ignore_errors=True)
                        (self.root / f"{one}.before").rename(self.root / one)
                for one, data in top.items():
                    if data is not None:
                        self._write(self.root / one, data)
            except OSError:
                raise UpdateError(f"Installing the update failed: {problem}. The previous version could not be put back "
                                  f"either: unzip backups\\{backup.name} over KinFolio's folder.") from None
            raise UpdateError(f"Installing the update failed, and the previous version was put back. {problem}") from None
        finally:
            for one in DIRS:
                shutil.rmtree(self.root / f"{one}.new", ignore_errors=True)
                if (self.root / one).exists():
                    shutil.rmtree(self.root / f"{one}.before", ignore_errors=True)

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        part = path.with_name(path.name + ".part")
        part.write_bytes(data)
        os.replace(part, path)
