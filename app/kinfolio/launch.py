"""What Start.cmd runs: starts the server without a window, waits for it, and opens the page.

Started twice from the same folder, it opens the KinFolio that is already running.
"""
import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import webbrowser
from pathlib import Path

from kinfolio import pc
from kinfolio.server import start_process
from kinfolio.updater import API, UpdateError, Updater


def note(root: Path, data: Path | None = None) -> Path:
    """Where the running one's port and key are kept: this user's own temporary folder, never the drive."""
    return Path(tempfile.gettempdir()) / f"kinfolio-{hashlib.sha256(str(data or root).lower().encode()).hexdigest()[:16]}.json"


def answers(port: int, token: str, wait: float = 2) -> bool:
    try:
        request = urllib.request.Request(f"http://127.0.0.1:{port}/api/ping", headers={"X-Token": token})
        with urllib.request.urlopen(request, timeout=wait) as answer:
            return answer.status == 200
    except (OSError, ValueError):
        return False


def already(root: Path, data: Path | None = None) -> tuple[int, str] | None:
    try:
        found = json.loads(note(root, data).read_text("utf-8"))
        port, token = int(found["port"]), str(found["token"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return (port, token) if answers(port, token) else None


def show(address: str, tab: bool) -> None:
    places = (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""))
    edge = next((p for p in (Path(x) / "Microsoft/Edge/Application/msedge.exe" for x in places if x) if p.exists()), None)
    if edge and not tab:
        subprocess.Popen([str(edge), f"--app={address}", "--window-size=1200,860"], close_fds=True)
    else:
        webbrowser.open(address)


def update(updater: Updater, install: bool) -> int:
    found = updater.check()
    if not found["newer"]:
        print(found["message"])
        return 0
    for change in found["changes"]:
        print(f"{change['date'][:10]}  {change['title']}")
    if install:
        updater.install(found["changes"][0]["sha"])
        print("Updated. If KinFolio is open, choose Restart app.")
    else:
        print("Start again with --update to install it.")
    return 0


def main() -> int:
    options = argparse.ArgumentParser(prog="Start.cmd", description="Opens KinFolio.")
    options.add_argument("--browser-tab", action="store_true", help="open in the default browser")
    options.add_argument("--no-browser", action="store_true", help="only print the link")
    options.add_argument("--check-update", action="store_true", help="list what is new on GitHub")
    options.add_argument("--update", action="store_true", help="install the newest release")
    options.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests: a made-up GitHub
    options.add_argument("--data", type=lambda p: Path(p).resolve(), help=argparse.SUPPRESS)  # tests: another folder for archive/
    given = options.parse_args()
    if given.check_update or given.update:
        try:
            return update(Updater(api=given.api), given.update)
        except UpdateError as problem:
            print(problem)
            return 1
    found = already(pc.ROOT, given.data)
    if not found:
        print("Starting KinFolio...", flush=True)
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        token = secrets.token_hex(24)
        process = start_process(pc.ROOT, port, token, given.api, given.data)
        end = time.monotonic() + 60
        while not answers(port, token, 1):
            if process.poll() is not None or time.monotonic() > end:
                print("KinFolio did not start. The reason is at the end of logs\\server.log.")
                return 1
            time.sleep(0.2)
        note(pc.ROOT, given.data).write_text(json.dumps({"port": port, "token": token}), "utf-8")
        found = port, token
    address = f"http://127.0.0.1:{found[0]}/#token={found[1]}"
    if given.no_browser:
        print(f"Ready. Open this link to use it: {address}")
    else:
        show(address, given.browser_tab)
    return 0


if __name__ == "__main__":
    sys.exit(main())
