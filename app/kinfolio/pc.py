"""Where KinFolio is running.

Names are read when asked and never written to a file.
"""
import ctypes
import os
import socket
import sys
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the folder with Start.cmd


def name() -> str:
    return os.environ.get("COMPUTERNAME") or socket.gethostname() or "not known"


def user() -> str:
    """The account as Windows says it, for example PC\\name."""
    try:
        size = wintypes.ULONG(512)
        text = ctypes.create_unicode_buffer(size.value)
        if ctypes.WinDLL("secur32").GetUserNameExW(2, text, ctypes.byref(size)):
            return text.value
    except (OSError, AttributeError):
        pass
    return os.environ.get("USERNAME") or "not known"


def admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (OSError, AttributeError):
        return False


def runtime(root: Path = ROOT, window: bool = False) -> str:
    """The Python that this version of the app says it needs (app\\runtime.txt), from the drive itself."""
    folder = (root / "app" / "runtime.txt").read_text("utf-8").strip()
    found = root / "runtime" / folder / ("python.exe" if window else "pythonw.exe")
    return str(found) if found.exists() else sys.executable
