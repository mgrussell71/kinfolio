"""The technical log: what the program itself says, for finding out what went wrong. logs/server.log is the one in use; larger ones are packed as
logs/server-<when>.zip, and the last ten are kept. It is not the archive: what people said and did is in archive/facts, and never goes."""
import io
import os
import re
import time
import zipfile
from pathlib import Path

NAME, MOST, KEPT = "server.log", 1_000_000, 10
_OLD = re.compile(r"server-\d{8}-\d{6}(-\d+)?\.zip")


def older(folder: Path) -> list[Path]:
    """The packed ones, the latest first."""
    return sorted((p for p in folder.glob("server-*.zip") if _OLD.fullmatch(p.name)), key=_nth, reverse=True) if folder.is_dir() else []


def _nth(path: Path) -> tuple[str, int]:
    return path.stem[:22], int(path.stem[23:] or 0)     # two in one second get a number

def begin(folder: Path):
    """The log to write in, as an open file. A large one is packed first; when that can't be done it just goes on."""
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / NAME
    try:
        if log.exists() and log.stat().st_size >= MOST:
            name = f"server-{time.strftime('%Y%m%d-%H%M%S')}"
            same = [_nth(p)[1] for p in older(folder) if p.stem[:22] == name]
            goal = folder / f"{name}{f'-{max(same) + 1}' if same else ''}.zip"
            part = goal.with_suffix(".part")
            with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as packed:
                packed.write(log, NAME)
            os.replace(part, goal)
            os.truncate(log, 0)
        for path in older(folder)[KEPT:]:
            path.unlink()
    except OSError as problem:
        print(f"The log could not be packed: {problem}", flush=True)
    return open(log, "a", encoding="utf-8", errors="replace")       # "a": every line goes to the end, also after clear()


def state(folder: Path) -> dict:
    log, packed = folder / NAME, older(folder)
    return {"size": log.stat().st_size if log.exists() else 0, "older": len(packed), "older_size": sum(p.stat().st_size for p in packed)}


def last(folder: Path, most: int = 200_000) -> str:
    """The end of the one in use."""
    try:
        with open(folder / NAME, "rb") as file:
            file.seek(0, 2)
            start = max(0, file.tell() - most)
            file.seek(start)
            text = file.read().decode("utf-8", "replace").replace("\r\n", "\n")
    except OSError:
        return ""
    return text.partition("\n")[2] if start else text


def pack(folder: Path) -> bytes:
    """All of them in one ZIP file, to keep or to send to whoever helps."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as packed:
        for path in [folder / NAME, *older(folder)]:
            if path.exists():
                packed.write(path, path.name)
    return out.getvalue()


def clear(folder: Path) -> None:
    for path in older(folder):
        path.unlink(missing_ok=True)
    if (folder / NAME).exists():
        os.truncate(folder / NAME, 0)
