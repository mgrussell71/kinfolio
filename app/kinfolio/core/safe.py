"""Safe writes: every write survives the drive being unplugged halfway.

A new file is written under a temporary name (*.kf-part), forced to the disk, and then given its real name in one step.
A line is added to the end and forced to the disk; a cut-off last line is closed off first, never welded onto.
"""
import errno
import hashlib
import os
import re
import shutil
import sqlite3
import stat
import threading
import time
from pathlib import Path

PART = ".kf-part"
CHUNK = 4 * 1024 * 1024
_steps: dict[str, int] = {}
_writing = [threading.Lock() for _ in range(64)]  # two pages asking for one small picture must not write it at the same time
# names Windows changes or refuses unless it is told to take them as they are: a last dot or space, and names such as aux.jpg
_ODD = re.compile(r"[ .](?=[\\/]|$)|(?:^|[\\/])(?:con|prn|aux|nul|com\d|lpt\d)(?=[\\/. ]|$)", re.I)


def step(name: str) -> None:
    """Does nothing in normal use. Tests set KINFOLIO_KILL_AT=name:3 to end the process, as if unplugged, at the third."""
    wanted = os.environ.get("KINFOLIO_KILL_AT")
    if wanted:
        _steps[name] = _steps.get(name, 0) + 1
        if wanted == f"{name}:{_steps[name]}":
            os._exit(77)


# a whole path of a PC or of a network drive, with or without quotes around it
_PLACE = re.compile(r"""(['"])(?:[\\/?]+)?(?:[A-Za-z]:|[\\/]{2}[\w.])[^'"]*\1|(?:\\\\\?\\)?\b[A-Za-z]:[\\/][^'"\n:*?<>|]*|[\\/]{2}[\w.$?-]+[\\/][^'"\n:*?<>|]*""")


def why(problem) -> str:
    """What went wrong, for a person. It can end up in the facts, which are kept for ever and go to every copy: so it never holds a place on this PC, which can hold
    the name of an account. The one helper for this: use it wherever a problem with a file is shown or kept. problem: an exception, or a text."""
    if type(problem).__name__ == "UnidentifiedImageError" or "cannot identify image" in str(problem):
        return "it is not a picture, whatever its name says, or it is damaged"
    text = str(getattr(problem, "strerror", None) or problem or type(problem).__name__)
    if "truncated" in text.lower():
        return "a part of the file is missing"
    text = " ".join(_PLACE.sub("the file", text).split())
    if re.search(r"[A-Za-z]:[\\/]|[\\/]{2}\w|\\\w+\\|/(?:home|Users)/", text, re.I):     # something of a path is still there: rather say less
        return "it could not be read"
    return text[:200]


def long(path, always: bool = False) -> str:
    """Windows needs a prefix for paths over 260 letters, and for names it doesn't like, such as "Holiday " with a space at the end."""
    given = os.fspath(path)
    if os.name != "nt":
        return os.path.abspath(given)
    if given.startswith("\\\\?\\"):
        return given
    odd = _ODD.search(given)
    text = os.path.normpath(os.path.join(os.getcwd(), given)) if odd else os.path.abspath(given)
    if len(text) < 240 and not odd and not always:
        return text
    return "\\\\?\\UNC\\" + text[2:] if text.startswith("\\\\") else "\\\\?\\" + text


def exists(path) -> bool:
    return os.path.exists(long(path))


def size(path) -> int:
    return os.path.getsize(long(path))


def read(path) -> bytes:
    with open(long(path), "rb") as file:
        return file.read()


def remove(path) -> None:
    """Remove a file of KinFolio's own, also when it is marked read-only. A file that isn't there is fine."""
    try:
        try:
            os.remove(long(path))
        except PermissionError:
            os.chmod(long(path), stat.S_IWRITE)
            os.remove(long(path))
    except FileNotFoundError:
        pass


def replace(source, target) -> None:
    """Give a file its name in one step. A virus scanner or a page may hold the file for a moment, so this is tried for a while."""
    for wait in (0.02, 0.05, 0.1, 0.2, 0.4, 0.8, 1.5, None):
        try:
            os.replace(long(source), long(target))
            return
        except PermissionError:
            if wait is None:
                raise
            try:
                if not os.stat(long(target)).st_mode & stat.S_IWRITE:
                    os.chmod(long(target), stat.S_IWRITE)
            except OSError:
                pass
            time.sleep(wait)


def is_full(problem: BaseException | None) -> bool:
    """Whether this is Windows, or the index, saying that the drive is full."""
    if isinstance(problem, sqlite3.OperationalError):
        return "full" in str(problem)
    return isinstance(problem, OSError) and (problem.errno in (errno.ENOSPC, errno.EDQUOT) or getattr(problem, "winerror", None) in (39, 112))


def sha256(path, stop=None) -> str:
    digest = hashlib.sha256()
    with open(long(path), "rb") as file:
        while block := file.read(CHUNK):
            digest.update(block)
            if stop and stop():
                raise InterruptedError
    return digest.hexdigest()


def _sync(file) -> None:
    file.flush()
    os.fsync(file.fileno())


def write(path, data: bytes | str, over: bool = True) -> None:
    """The whole file or nothing. With over=False a file that is already there is an error."""
    path = Path(path)
    os.makedirs(long(path.parent), exist_ok=True)
    if not over and exists(path):
        raise FileExistsError(str(path))
    part = str(path) + PART
    with _writing[hash(part.lower()) % len(_writing)]:
        try:
            with open(long(part), "wb") as file:
                file.write(data.encode("utf-8") if isinstance(data, str) else data)
                _sync(file)
            step("write")
            replace(part, path)
        except OSError:
            _drop(part)
            raise


def _drop(part) -> None:
    try:
        remove(part)
    except OSError:
        pass


def adopt(part, path) -> None:
    """Give a finished temporary file, made by another program, its real name."""
    with open(long(part), "rb+") as file:
        os.fsync(file.fileno())
    os.makedirs(long(Path(path).parent), exist_ok=True)
    replace(part, path)


def append(path, lines: list[str]) -> None:
    """Add whole lines to the end: all of them, or none when the drive is full. What was there is never touched."""
    if not lines:
        return
    path = Path(path)
    os.makedirs(long(path.parent), exist_ok=True)
    data = ("\n".join(lines) + "\n").encode("utf-8")
    with open(long(path), "ab+", buffering=0) as file:
        size = file.seek(0, os.SEEK_END)
        if size:
            file.seek(size - 1)
            if file.read(1) != b"\n":  # cut off by an earlier unplugging: close that line, readers skip it
                data = b"\n" + data
        try:
            rest = memoryview(data)
            while rest:
                rest = rest[_put(file, rest):]
            os.fsync(file.fileno())
        except OSError:
            try:
                file.truncate(size)
            except OSError:
                pass
            raise
    step("append")


def _put(file, data) -> int:
    return file.write(data)


def copy(source, target, expected: str = "", stop=None) -> str:
    """Copy one file, read it back, and only then give it its name. Returns its SHA-256.

    A target that is already there is kept when it holds the same bytes, so a stopped copy can be started again.
    """
    target = Path(target)
    if exists(target):
        there = sha256(target, stop)
        if there == (expected or sha256(source, stop)):
            return there
        raise FileExistsError(str(target))
    os.makedirs(long(target.parent), exist_ok=True)
    part, digest = str(target) + PART, hashlib.sha256()
    try:
        remove(part)
        with open(long(source), "rb") as reader, open(long(part), "wb") as writer:
            while block := reader.read(CHUNK):
                digest.update(block)
                writer.write(block)
                step("copy-block")
                if stop and stop():
                    raise InterruptedError
            _sync(writer)
        found = digest.hexdigest()
        if expected and found != expected:
            raise OSError(f"{Path(source).name} changed or is damaged: its bytes are not what was recorded")
        if sha256(part, stop) != found:
            raise OSError(f"{target.name} could not be written correctly. The drive may be failing.")
        try:  # its times, but not "read-only": a file from a CD would then get in the way
            when = os.stat(long(source))
            os.utime(long(part), ns=(when.st_atime_ns, when.st_mtime_ns))
        except (OSError, OverflowError, ValueError):
            pass
    except (OSError, InterruptedError):
        _drop(part)
        raise
    step("copy")
    replace(part, target)
    return found


def sweep(folder) -> int:
    """Remove temporary files that a stopped run left behind."""
    gone = 0
    for current, _, files in os.walk(long(folder, always=True)):
        for name in files:
            if name.endswith(PART) or name.startswith("kf-part-"):
                try:
                    remove(os.path.join(current, name))
                    gone += 1
                except OSError:
                    pass
    return gone


def free(path) -> int:
    path = Path(path)
    while not exists(path) and path != path.parent:
        path = path.parent
    return shutil.disk_usage(path).free
