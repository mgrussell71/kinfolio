"""Where KinFolio is running.

The names of the PC and the account are read when asked and never written to a file.
"""
import ctypes
import os
import socket
import subprocess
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


def own_folder() -> Path:
    """What belongs to this Windows account on this PC, and never to the drive: who is using KinFolio. Tests and trials set KINFOLIO_PC."""
    given = os.environ.get("KINFOLIO_PC")
    return Path(given) if given else Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "KinFolio"


def open_window(path: Path) -> None:
    """A page on this drive, in a new window of the browser that this PC uses. Without one that is known: as if it was double-clicked."""
    if given := os.environ.get("KINFOLIO_OPENED"):      # the tests only want to know which
        with open(given, "a", encoding="utf-8") as file:
            file.write(Path(path).name + "\n")
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as key:
            kind = winreg.QueryValueEx(key, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, kind + r"\shell\open\command") as key:
            command = winreg.QueryValueEx(key, "")[0]
        program = Path(command.split('"')[1] if command.startswith('"') else command.split(" ")[0])
        new = {"msedge.exe": "--new-window", "chrome.exe": "--new-window", "brave.exe": "--new-window", "vivaldi.exe": "--new-window", "opera.exe": "--new-window", "firefox.exe": "-new-window"}[program.name.lower()]
        subprocess.Popen([str(program), new, Path(path).as_uri()], close_fds=True)
    except (OSError, KeyError, IndexError):
        os.startfile(path)


def usual_folders() -> list[Path]:
    """Pictures, Videos, Documents, Desktop and Downloads of whoever uses KinFolio. Often they are somewhere else than in the user's folder, such as in OneDrive: Windows knows where."""
    import winreg
    found = []
    for name, value in (("Pictures", "My Pictures"), ("Videos", "My Video"), ("Documents", "Personal"), ("Desktop", "Desktop"), ("Downloads", "{374DE290-123F-4565-9164-39C4925E467B}")):
        path = Path.home() / name
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
                path = Path(os.path.expandvars(winreg.QueryValueEx(key, value)[0]))
        except OSError:
            pass
        if not str(path).startswith("\\\\") and path.is_dir():       # one on another computer would make the window wait
            found.append(path)
    return found
