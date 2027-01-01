"""Where things are: the tools on the drive, and the folders inside an archive."""
import importlib
import importlib.util
import os
import sys
from pathlib import Path


class CoreError(Exception):
    """Something the person should read. The text is plain English and safe to show on the page."""


def program_root() -> Path:
    """The folder that holds app/, lib/ and tools/. In development, the one whose Python is running."""
    for folder in (os.environ.get("KINFOLIO_ROOT"), Path(__file__).resolve().parents[3], Path(sys.executable).resolve().parents[2]):
        if folder and (Path(folder) / "tools").is_dir():
            return Path(folder)
    return Path(__file__).resolve().parents[3]


def tool(*parts: str) -> Path:
    return program_root().joinpath("tools", *parts)


def exiftool() -> Path | None:
    return next(iter(sorted(tool("exiftool").glob("*/exiftool.exe"))), None)


def ffmpeg(name: str = "ffmpeg") -> Path | None:
    found = tool("ffmpeg", name + ".exe")
    return found if found.exists() else None


def model(name: str) -> Path:
    return tool("models", name)


def missing() -> str:
    """A sentence about the parts that adding photos needs and that aren't on this drive, or "". Without them a photo would be kept as one that can't be shown, or without
    its date, and never be looked at again: so nothing is added until they are there."""
    importlib.invalidate_caches()       # they may have been fetched a moment ago
    lack = [name for name, module in (("Pillow", "PIL"), ("pillow-heif", "pillow_heif"), ("NumPy", "numpy"), ("OpenCV", "cv2")) if module not in sys.modules and not importlib.util.find_spec(module)]
    lack += [name for name, there in (("ExifTool", exiftool()), ("FFmpeg", ffmpeg() and ffmpeg("ffprobe"))) if not there]
    return f"KinFolio can't add anything yet, because a part of it isn't on this drive: {', '.join(lack)}. Get the missing parts in Settings, then add the folder again." if lack else ""


def fan(sha: str) -> str:
    """Derived files are spread over 256 folders by the first two letters of the item's ID."""
    return sha[:2]
