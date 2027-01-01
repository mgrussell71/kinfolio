"""AI tools as add-ons: each does one job, is given items, and returns suggestions. None of them is needed for the rest to work.

An add-on is a folder in tools/addons/ with an addon.json; docs/tools/ says how to make one. It is started once, gets one line of JSON per
item, and answers each with one line. It never sees the archive's own files as something it can write to, and what it says is only ever a
suggestion. Tesseract (tools/tesseract) is known already: put it there and printed text is read. So is Whisper (tools/whisper), which writes down what is said, and
Qwen (tools/vision, in vision.py), which describes pictures.
"""
import csv
import difflib
import io
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from kinfolio.core import documents, faces, facts, outside, paths, safe, video, vision
from kinfolio.core.jobs import quiet
from kinfolio.core.paths import CoreError

JOBS = {
    "text": {"title": "Read printed text", "kinds": ("text",), "types": ("photo", "document"), "most": 0.99, "guide": "printed-text.md"},
    "handwriting": {"title": "Read handwriting", "kinds": ("text",), "types": ("photo", "document"), "most": 0.89, "guide": "handwriting.md"},  # always a draft
    "describe": {"title": "Describe pictures in words", "kinds": ("describe", "title"), "types": ("photo",), "most": 0.89, "guide": "describe.md"},
    "speech": {"title": "Write down what is said", "kinds": ("text",), "types": ("video", "sound"), "most": 0.89, "guide": "speech.md"},
}
MISSING = "not on this drive"


class Tesseract:
    """Printed text with Tesseract, when tools/tesseract/tesseract.exe is there."""

    job, name, online = "text", "tesseract", False
    licence = "Apache-2.0"

    def __init__(self):
        self.program = paths.tool("tesseract", "tesseract.exe")
        self.version = ""
        if self.program.exists():
            found = re.search(rb"tesseract v?([\d.]+)", outside.run(self.program, ["--version"], timeout=30))
            self.version = found[1].decode() if found else ""

    def ask(self, request: dict) -> dict:
        lines, sure = [], []
        for page in request["pictures"]:
            table = outside.run(self.program, [page, "stdout", "-l", request.get("languages") or "eng", "--psm", "3", "tsv"], timeout=600).decode("utf-8", "replace")
            last = None
            for row in csv.DictReader(io.StringIO(table), delimiter="\t", quoting=csv.QUOTE_NONE):
                if row.get("text", "").strip() and float(row["conf"]) > 0:
                    here = (page, row["block_num"], row["par_num"], row["line_num"])
                    lines.append(("" if last is None else "\n" if here != last else " ") + row["text"])
                    sure.append(float(row["conf"]) / 100)
                    last = here
        mean = sum(sure) / len(sure) if sure else 0
        return {"suggestions": [{"kind": "text", "value": "".join(lines), "sure": round(mean, 2)}] if len(sure) >= 3 and mean >= 0.5 else []}

    def close(self) -> None:
        pass


class Whisper:
    """What is said in videos and recordings, with whisper.cpp, when tools/whisper is there. tools/whisper-nvidia does the same work on an NVIDIA graphics card, much faster.

    Parts without speech are left out first (the Silero model): without that, Whisper writes sentences that nobody said. docs/tools/speech.md says what was tried.
    """

    job, name, online = "speech", "whisper", False
    licence = "MIT"
    stop = None         # asked while it works, which can take an hour: whether somebody pressed Stop

    def __init__(self):
        self.program, card = paths.tool("whisper", "whisper-cli.exe"), paths.tool("whisper-nvidia", "whisper-cli.exe")
        models = sorted(paths.tool("whisper").glob("ggml-*.bin"))
        self.finder = next((m for m in models if "silero" in m.name), None)
        self.model = next((m for m in models if "silero" not in m.name), None)
        self.card = card if card.exists() and (Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32" / "nvcuda.dll").exists() else None
        self.version = ""
        if self.ready():
            found = re.search(rb"version: v?([\d.]+)", outside.run(self.program, ["--version"], timeout=30))
            self.version = f"{found[1].decode() if found else ''} {self.model.stem.removeprefix('ggml-')}".strip()

    def ready(self) -> bool:
        return bool(self.program.exists() and self.model and self.finder)

    def ask(self, request: dict) -> dict:
        source = request["file"]
        if not source or not video.probe(source)["audio"]:
            return {"suggestions": []}
        # It can't open a path with letters that this Windows doesn't use, such as in somebody's name. So it starts in the root, and all its paths begin there.
        root = paths.program_root()
        (root / "local").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="speech-", dir=root / "local", ignore_cleanup_errors=True) as folder:
            folder = Path(folder)
            outside.run(paths.ffmpeg(), ["-v", "error", "-i", source, "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", folder / "sound.wav"], stop=self.stop)
            near = lambda path: path.relative_to(root).as_posix()  # noqa: E731
            arguments = ["-m", near(self.model), "-f", near(folder / "sound.wav"), "-of", near(folder / "said"), "-ojf", "-np", "-l", "en", "-t", max(2, min(8, (os.cpu_count() or 4) // 2)), "-mc", "0",
                         "--vad", "-vm", near(self.finder), "-vt", "0.3", "-vp", "400", "-vsd", "500"]
            for program in filter(None, (self.card, self.program)):
                try:
                    outside.run(program, arguments, timeout=24 * 3600, stop=self.stop, folder=root, gently=True)
                    said = json.loads((folder / "said.json").read_bytes().decode("utf-8", "replace"))
                    break
                except (outside.ToolProblem, FileNotFoundError, ValueError) as problem:
                    if program == self.program:
                        raise outside.ToolProblem(f"whisper could not listen to it: {problem}") from problem
                    self.card = None        # no room on the card, or its driver is too old: the processor can always do it
        return self.suggest(said)

    @staticmethod
    def suggest(said: dict) -> dict:
        """Its answer as a text: a new line where nobody spoke for two seconds. Notes of its own, such as "[BLANK_AUDIO]" and "(music)", are left out."""
        text, sure, last = "", [], None
        for part in said.get("transcription") or ():
            words = " ".join(part["text"].split())
            if not words or re.fullmatch(r"[\[(*\u266a].*[\])*\u266a]", words):
                continue
            text += ("" if last is None else "\n" if part["offsets"]["from"] - last >= 2000 else " ") + words
            last = part["offsets"]["to"]
            sure += [t["p"] for t in part.get("tokens") or () if not t["text"].startswith("[_")]
        return {"suggestions": [{"kind": "text", "value": text, "sure": round(sum(sure) / len(sure), 2) if sure else .5}] if text else []}

    def close(self) -> None:
        pass


class Program:
    """An add-on from tools/addons: a program that reads and writes lines of JSON."""

    def __init__(self, folder: Path):
        self.folder, sheet = folder, json.loads((folder / "addon.json").read_text("utf-8"))
        self.name, self.version, self.job = str(sheet["name"]), str(sheet.get("version", "")), sheet["job"]
        self.licence, self.online, self.command = sheet.get("licence", ""), bool(sheet.get("online")), sheet["command"]
        self.wait = float(sheet.get("seconds_per_item", 600))
        if self.job not in JOBS or not isinstance(self.command, list) or not self.command:
            raise ValueError(f"addon.json asks for a job that KinFolio doesn't have: {self.job}")
        self.process = None

    def _start(self) -> None:
        command = [sys.executable if c == "{python}" else str(self.folder / c) if (self.folder / c).is_file() else c for c in self.command]
        self.process = subprocess.Popen(command, cwd=self.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=outside.HIDDEN)
        self.lines: queue.Queue = queue.Queue()

        def read(pipe, lines):
            try:
                for line in pipe:
                    lines.put(line)
            except ValueError:  # closed while waiting
                pass
            lines.put(None)
        threading.Thread(target=read, args=(self.process.stdout, self.lines), daemon=True).start()

    def ask(self, request: dict) -> dict:
        if not self.process or self.process.poll() is not None:
            self.close()
            self._start()
        try:
            self.process.stdin.write(json.dumps(request).encode("utf-8") + b"\n")
            self.process.stdin.flush()
            line = self.lines.get(timeout=self.wait)
        except queue.Empty:
            self.close()
            raise outside.ToolProblem(f"{self.name} took too long") from None
        except OSError as problem:
            raise outside.ToolProblem(f"{self.name} stopped: {problem}") from problem
        if line is None:
            raise outside.ToolProblem(f"{self.name} stopped without an answer")
        try:
            answer = json.loads(line)
            if not isinstance(answer, dict):
                raise ValueError
        except ValueError:
            raise outside.ToolProblem(f"{self.name} gave an answer KinFolio can't read") from None
        if answer.get("problem"):
            raise outside.ToolProblem(str(answer["problem"])[:300])
        return answer

    def close(self) -> None:
        if self.process:
            if self.process.poll() is None:
                self.process.kill()
                self.process.wait()
            for pipe in (self.process.stdin, self.process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
        self.process = None


def tools() -> tuple[list, list[dict]]:
    """(the add-ons that are ready, the folders that can't be used and why)"""
    found, broken = [], []
    if paths.tool("tesseract", "tesseract.exe").exists():
        try:
            found.append(Tesseract())
        except outside.ToolProblem as problem:
            broken.append({"name": "tesseract", "job": "text", "why": str(problem)})
    try:
        if (whisper := Whisper()).ready():
            found.append(whisper)
    except outside.ToolProblem as problem:
        broken.append({"name": "whisper", "job": "speech", "why": str(problem)})
    if (seeing := vision.Vision()).ready():
        found.append(seeing)
    for sheet in sorted(paths.tool("addons").glob("*/addon.json")):
        try:
            found.append(Program(sheet.parent))
        except (OSError, ValueError, KeyError, TypeError) as problem:
            broken.append({"name": sheet.parent.name, "job": None, "why": f"its addon.json can't be used: {problem}"})
    return found, broken


def status() -> list[dict]:
    """Every job and what does it, for Settings: [{job, title, state, tools, guide}]. state is "ready", or honestly "not on this drive"."""
    ready, broken = tools()
    rows = [{"job": "faces", "title": "Find and compare faces", "state": "ready" if faces.available() else MISSING, "guide": "faces.md",
             "tools": [{"name": "YuNet and SFace", "version": "2023mar, 2021dec", "licence": "MIT, Apache-2.0", "online": False}] if faces.available() else []}]
    for job, about in JOBS.items():
        mine = [t for t in ready if t.job == job]
        rows.append({"job": job, "title": about["title"], "state": "ready" if mine else MISSING, "guide": about["guide"],
                     "tools": [{"name": t.name, "version": t.version, "licence": t.licence, "online": t.online} for t in mine]})
    rows += [{"job": "enhance", "title": "Improve old pictures", "state": "ready", "guide": "enhance.md", "tools": [{"name": "OpenCV", "version": "", "licence": "Apache-2.0", "online": False}]},
             {"job": "scenes", "title": "Find similar scenes", "state": "ready", "guide": "scenes.md", "tools": [{"name": "KinFolio's own measure", "version": "1", "licence": "MIT", "online": False}]}]
    return rows + [{"job": b["job"], "title": b["name"], "state": "can't be used", "why": b["why"], "tools": [], "guide": "README.md"} for b in broken]


def pick(job: str, name: str = ""):
    for tool in tools()[0]:
        if tool.job == job and name in ("", tool.name):
            return tool
    raise CoreError(f"{JOBS[job]['title'] if job in JOBS else job}: {'that tool is' if name else 'a tool for this is'} {MISSING}.")


def label(tool) -> str:
    return f"{tool.job}/{tool.name} {tool.version}".strip()


def _request(a, sha: str, row: tuple, folder: Path) -> dict:
    """What a tool gets. Pictures are copies, so it can't change anything that matters."""
    type_, pages, name = row
    request = {"id": sha, "type": type_, "name": name, "pictures": [], "file": None}
    if type_ == "photo":
        views = [a.viewing(sha, p) for p in range(1, (pages or 1) + 1)]
        for i, view in enumerate(v for v in views if v):
            shutil.copyfile(view, folder / f"{i + 1}.jpg")
            request["pictures"].append(str(folder / f"{i + 1}.jpg"))
    else:
        original = a.original(sha)
        if type_ == "document" and original and original.suffix.lower() == ".pdf":
            with open(safe.long(original), "rb") as file:
                scans = documents.Pdf(file.read()).scans()
            for i, scan in enumerate(scans[:200]):
                (folder / f"{i + 1}.jpg").write_bytes(scan)
                request["pictures"].append(str(folder / f"{i + 1}.jpg"))
        elif type_ in ("video", "sound"):
            source = a.viewing(sha) or original
            shutil.copyfile(source, folder / f"1{source.suffix}")
            request["file"] = str(folder / f"1{source.suffix}")
    return request


def _ask(tool, a, sha: str, row: tuple) -> list[dict]:
    about = JOBS[tool.job]
    with tempfile.TemporaryDirectory(prefix="kinfolio-tool-", ignore_cleanup_errors=True) as folder:
        request = _request(a, sha, row, Path(folder))
        if not request["pictures"] and not request["file"]:
            return []
        said = tool.ask(request)
    good = []
    for s in said.get("suggestions") or ():
        if isinstance(s, dict) and s.get("kind") in about["kinds"] and isinstance(s.get("value"), str) and s["value"].strip():
            try:
                sure = min(about["most"], max(0.01, float(s.get("sure", 0.5))))
            except (TypeError, ValueError):
                sure = 0.5
            good.append({"about": sha, "kind": s["kind"], "key": "", "value": s["value"].strip(), "sure": sure, "note": "draft" if tool.job == "handwriting" else ""})
    return good


def waiting(a, tool, shas: list[str] | None = None) -> list[tuple]:
    """Items of the right type that this version of the tool hasn't done, and that no person has written the text or the description of."""
    types = JOBS[tool.job]["types"]
    rows = a.db.execute(f"""SELECT i.sha, i.type, i.pages, i.name FROM items i WHERE i.type IN ({','.join('?' * len(types))})
        AND NOT EXISTS (SELECT 1 FROM facts f WHERE f.about=i.sha AND (f.kind='searched' AND f.key=? OR f.kind=? AND (f.by IS NOT NULL OR f.tool='file-text')))""",
                        (*types, label(tool), JOBS[tool.job]["kinds"][0])).fetchall()
    if shas is not None:
        wanted = set(shas)
        rows = [r for r in rows if r[0] in wanted]
    return rows


def run(job, a, what: str, shas: list[str] | None = None, *, name: str = "", online: bool = False) -> dict:
    """Let a tool do its job for these items, or for all it hasn't done: {items, suggestions, problems}. It can be stopped and started again.

    online=True must be the person's own choice, for this one time, after seeing what will be sent (will_send).
    """
    job, tool = job or quiet(), pick(what, name)
    if tool.online and not online:
        raise CoreError(f"{tool.name} sends files over the internet. That is off unless you allow it for this one job.")
    rows, said, problems = waiting(a, tool, shas), 0, []
    tool.stop = job.stopped
    job.say(JOBS[what]["title"], 0, len(rows))
    try:
        for sha, *row in rows:
            job.check()
            try:
                offers = _ask(tool, a, sha, row)
            except InterruptedError:        # an OSError too, but it is the person who pressed Stop
                raise
            except (OSError, outside.ToolProblem) as problem:
                problems.append({"sha": sha, "name": row[2], "why": safe.why(problem)})
                if len(problems) >= 5 and len(problems) == job.done + 1:
                    raise CoreError(f"{tool.name} doesn't work: {problem}") from None
                job.step()
                continue
            said += a.suggest_many([*offers, {"about": sha, "kind": "searched", "key": label(tool), "value": {"found": len(offers)}, "sure": None}], tool=label(tool)) - 1
            safe.step("addon")
            job.step()
    finally:
        tool.close()
    return {"tool": label(tool), "items": len(rows), "suggestions": max(0, said), "problems": problems}


def will_send(a, shas: list[str]) -> list[dict]:
    """What an online tool would be sent: the viewing copies of these items, by name, with their size."""
    return [{"sha": s, "name": a.item(s)["name"], "bytes": safe.size(v)} for s in shas if (v := a.viewing(s))]


def read_new(job, a) -> dict | str:
    """Printed text after an import, when a tool for it is on the drive."""
    if not any(t.job == "text" and not t.online for t in tools()[0]):
        return MISSING
    return run(job, a, "text")


def compare(job, a, what: str, name: str, limit: int = 50, *, online: bool = False) -> dict:
    """Try a tool on items that people have already checked, without storing anything, and compare it with what the older tools had said.

    {tool, items, new, old}: new and old are how much of the checked text was right, 0 to 1. old is None when no other tool had tried.
    """
    job, tool = job or quiet(), pick(what, name)
    if tool.online and not online:
        raise CoreError(f"{tool.name} sends files over the internet. That is off unless you allow it for this one job.")
    kind, checked = JOBS[what]["kinds"][0], []
    for sha, in a.db.execute("SELECT DISTINCT about FROM facts WHERE kind=? AND by IS NOT NULL AND length(about)=64", (kind,)).fetchall():
        now = a.answer(sha, kind)
        if now["status"] == facts.CONFIRMED and now["value"]:
            checked.append((sha, now["value"]))
    checked, new, old = checked[:limit], [], []
    tool.stop = job.stopped
    job.say(f"Trying {tool.name}", 0, len(checked))
    alike = lambda x, y: difflib.SequenceMatcher(None, " ".join(x.split()), " ".join(y.split()), autojunk=False).ratio()  # noqa: E731
    try:
        for sha, right in checked:
            job.check()
            row = a.db.execute("SELECT type, pages, name FROM items WHERE sha=?", (sha,)).fetchone()
            try:
                offers = [o for o in _ask(tool, a, sha, row) if o["kind"] == kind]
            except InterruptedError:
                raise
            except (OSError, outside.ToolProblem):
                offers = []
            new.append(alike(offers[0]["value"], right) if offers else 0.0)
            before = [f for f in a.index.facts_of(sha) if f["kind"] == kind and f["tool"] and f["tool"].split(" ")[0] != label(tool).split(" ")[0]]
            if before:
                old.append(alike(before[-1]["value"], right))
            job.step()
    finally:
        tool.close()
    mean = lambda x: round(sum(x) / len(x), 3) if x else None  # noqa: E731
    return {"tool": label(tool), "items": len(checked), "new": mean(new), "old": mean(old)}
