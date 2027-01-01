"""Starting the programs in tools/. They only ever read an original, and write only to temporary files that are then adopted."""
import atexit
import json
import os
import queue
import subprocess
import threading
from pathlib import Path

from kinfolio.core import paths, safe

LONGEST = 600  # seconds for the details of one file
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
GENTLY = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)


class ToolProblem(Exception):
    """A program could not do its work. The text says why."""


def run(program: Path | None, arguments: list, data: bytes | None = None, timeout: float = 3600, stop=None, folder=None, gently: bool = False) -> bytes:
    """Run a program and return what it printed. Raises ToolProblem when it is missing or ends with an error.

    folder: where it starts. gently: other programs on the PC go first, for work of many minutes.
    """
    if not program or not Path(program).exists():
        raise ToolProblem(f"{Path(program).name if program else 'A program'} is not on this drive")
    process = subprocess.Popen([str(program), *map(str, arguments)], stdin=subprocess.PIPE if data is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=folder, creationflags=HIDDEN | (GENTLY if gently else 0))
    waited = 0.0
    while True:
        try:
            out, errors = process.communicate(data, timeout=min(1.0, timeout))
            break
        except subprocess.TimeoutExpired:
            data, waited = None, waited + 1
            if waited >= timeout or stop and stop():
                process.kill()
                process.communicate()
                if waited >= timeout:
                    raise ToolProblem(f"{Path(program).name} took too long") from None
                raise InterruptedError from None
    if process.returncode:
        raise ToolProblem(errors.decode("utf-8", "replace").strip()[-400:] or f"{Path(program).name} ended with code {process.returncode}")
    return out


class ExifTool:
    """ExifTools that stay open, because starting one takes most of a second."""

    def __init__(self, size: int = 4):
        self.free: queue.Queue = queue.Queue()
        self.all: list[subprocess.Popen] = []
        self.size, self.lock = size, threading.Lock()

    def _start(self) -> subprocess.Popen:
        program = paths.exiftool()
        if not program:
            raise ToolProblem("ExifTool is not on this drive")
        process = subprocess.Popen([str(program), "-stay_open", "True", "-@", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, creationflags=HIDDEN)
        with self.lock:
            self.all.append(process)
        return process

    def _take(self) -> subprocess.Popen:
        with self.lock:
            fresh = len([p for p in self.all if p.poll() is None]) < self.size and self.free.empty()
        process = self._start() if fresh else self.free.get()
        return process if process.poll() is None else self._start()

    def run(self, arguments: list) -> bytes:
        arguments = [str(a) for a in arguments]
        if any("\n" in a or "\r" in a for a in arguments):
            raise ValueError("an argument may not hold a line break")
        process = self._take()
        late = threading.Timer(LONGEST, process.kill)  # a file that ExifTool never finishes must not hold up an import for good
        late.start()
        try:
            process.stdin.write(("\n".join(["-charset", "filename=utf8", *arguments, "-execute"]) + "\n").encode("utf-8"))
            process.stdin.flush()
            out = []
            while (text := process.stdout.readline()).rstrip(b"\r\n") != b"{ready}":
                if not text:
                    raise ToolProblem("ExifTool stopped")
                out.append(text)
            return b"".join(out)
        except OSError as problem:
            raise ToolProblem(f"ExifTool stopped: {problem}") from problem
        finally:
            late.cancel()
            self.free.put(process)

    def read(self, path) -> dict:
        """Every tag, as {"EXIF:DateTimeOriginal": ...}, numbers as numbers."""
        text = self.run(["-j", "-G", "-n", "-api", "LargeFileSupport=1", safe.long(path)]).decode("utf-8", "replace")
        try:
            return json.loads(text[text.index("[{"):text.rindex("}]") + 2])[0]
        except (ValueError, IndexError):
            raise ToolProblem(" ".join(text.split())[:300] or "ExifTool gave no answer") from None

    def close(self) -> None:
        for process in self.all:
            if process.poll() is None:
                process.kill()
        self.all.clear()
        self.free = queue.Queue()


exif = ExifTool()
atexit.register(exif.close)
