"""KinFolio's server: the page and its calls, for this PC only (127.0.0.1), with a new key at each start.

It has no window. It stops when its last page closes, with Quit, or when nobody has been there for a long time, but
never while something is running (App.busy). See PageLife.
"""
import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from kinfolio import pc
from kinfolio.updater import API, UpdateError, Updater

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml"}
CLOSE_SECONDS = 10          # after the last page closed: a page that only reloads is back well before
NOBODY_SECONDS = 60 * 60    # no page ever came, or none is known
SILENT_SECONDS = 3 * 3600   # a page that says nothing this long is taken as gone (they speak every 5 minutes)


class PageLife:
    """Which pages are open. A page says so when it opens and every few minutes, and when it closes.

    Time only counts while the PC is awake: it moves in small steps, so a night asleep is one step, not eight hours.
    """

    def __init__(self, close=CLOSE_SECONDS, nobody=NOBODY_SECONDS, silent=SILENT_SECONDS):
        self.close, self.nobody, self.silent = close, nobody, silent
        self.now, self.last = 0.0, time.monotonic()
        self.pages: dict[str, float] = {}
        self.gone: set[str] = set()
        self.quiet_since, self.left = 0.0, False
        self.lock = threading.Lock()

    def say(self, page: str, is_open: bool) -> None:
        if not re.fullmatch("[0-9a-f]{16}", page):
            return
        with self.lock:
            if not is_open:
                self.gone.add(page)  # a late "still open" must not bring it back
                if self.pages.pop(page, None) is not None and not self.pages:
                    self.quiet_since, self.left = self.now, True
            elif page not in self.gone:
                self.pages[page] = self.now
                self.left = False

    def over(self, busy: bool, step: float | None = None) -> bool:
        """Called every second or so. True when the server should stop."""
        with self.lock:
            clock = time.monotonic()
            self.now += min(clock - self.last, 5.0) if step is None else step
            self.last = clock
            for page in [p for p, seen in self.pages.items() if self.now - seen > self.silent]:
                del self.pages[page]
                self.quiet_since = self.now
            if busy or self.pages:
                self.quiet_since = self.now
                return False
            return self.now - self.quiet_since >= (self.close if self.left else self.nobody)


class App:
    def __init__(self, port: int, token: str, root: Path = pc.ROOT, api: str = API, life: PageLife | None = None):
        self.port, self.token, self.root = port, token, Path(root)
        self.updater = Updater(root, api)
        self.life = life or PageLife()
        self.running: dict[str, str] = {}  # what is working now, in plain words, by a name of its own
        self.requests = 0
        self.lock = threading.Lock()
        self.again = False
        self.stopping = threading.Event()

    def busy(self) -> bool:
        return bool(self.running or self.requests)

    def must_be_idle(self) -> None:
        if self.running:
            raise UpdateError(f"KinFolio is still {' and '.join(self.running.values())}. Wait until that has finished.")

    # ---- the calls: (method, path) -> function(body) -> answer --------------------------------------

    def calls(self) -> dict:
        return {("GET", "/api/ping"): lambda _: {"pid": os.getpid()},
                ("GET", "/api/app"): lambda _: {"pc": pc.name(), "user": pc.user(), "admin": pc.admin(), **self.updater.info()},
                ("POST", "/api/page"): self.page,
                ("POST", "/api/update/check"): lambda body: self.updater.check(auto=body.get("auto") is True),
                ("POST", "/api/update/install"): self.install,
                ("POST", "/api/restart"): lambda _: self.stop(again=True),
                ("POST", "/api/quit"): lambda _: self.stop()}

    def page(self, body: dict) -> dict:
        self.life.say(str(body.get("id", "")), body.get("open") is True)
        return {"ok": True}

    def install(self, body: dict) -> dict:
        with self.lock:
            self.must_be_idle()
            self.running["update"] = "installing an update"
        try:
            return self.updater.install(str(body.get("sha", "")))
        finally:
            del self.running["update"]

    def stop(self, again: bool = False) -> dict:
        self.must_be_idle()
        self.again = again
        self.stopping.set()
        return {"ok": True, "pid": os.getpid()}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    app: App
    timeout = 60

    def log_message(self, *_):  # addresses are not kept
        pass

    def answer(self, code: int, data: bytes, kind: str) -> None:
        self.send_response(code)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                            ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
                            ("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def say(self, code: int, answer: dict) -> None:
        self.answer(code, json.dumps(answer).encode("utf-8"), "application/json")

    def do_GET(self):
        self.serve("GET")

    def do_POST(self):
        self.serve("POST")

    def serve(self, method: str) -> None:
        app, path = self.app, unquote(urlsplit(self.path).path)
        size = self.headers.get("Content-Length") or "0"
        if not size.isdigit() or int(size) > 1_000_000:
            self.close_connection = True
            return self.say(413, {"error": "Too much was sent."})
        sent = self.rfile.read(int(size))
        here = f"127.0.0.1:{app.port}"
        if self.headers.get("Host") != here or self.headers.get("Origin", f"http://{here}") != f"http://{here}":
            return self.say(403, {"error": "Refused: another address."})
        if not path.startswith("/api/"):
            return self.file(path) if method == "GET" else self.say(404, {"error": "There is nothing here."})
        if not secrets.compare_digest(self.headers.get("X-Token", "").encode(), app.token.encode()):
            return self.say(401, {"error": "This page is from an earlier start. Close it and start KinFolio again."})
        call = app.calls().get((method, path))
        if not call:
            return self.say(404, {"error": f"No such call: {method} {path}"})
        with app.lock:
            app.requests += 1
        try:
            body = json.loads(sent) if sent else {}
            if not isinstance(body, dict):
                raise ValueError
            code, answer = 200, call(body)
        except UpdateError as problem:
            code, answer = 400, {"error": str(problem)}
        except ValueError:
            code, answer = 400, {"error": "KinFolio could not read what the page sent."}
        except Exception as problem:  # noqa: BLE001  told to the person, and kept in the log
            print(f"{method} {path}: {type(problem).__name__}: {problem}", flush=True)
            code, answer = 500, {"error": f"Something went wrong inside KinFolio: {problem}"}
        finally:
            with app.lock:
                app.requests -= 1
        return self.say(code, answer)

    def file(self, path: str) -> None:
        name = path.lstrip("/") or "index.html"
        found = self.app.root / "app" / "ui" / name
        if not re.fullmatch(r"[A-Za-z0-9-]+\.[a-z]+", name) or found.suffix not in TYPES or not found.is_file():
            return self.say(404, {"error": "There is nothing here."})
        return self.answer(200, found.read_bytes(), TYPES[found.suffix])


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False  # on Windows this would let two servers share a port


def listen(app: App) -> Server:
    handler = type("KinFolioHandler", (Handler,), {"app": app})
    for attempt in range(40):  # after a restart, the server before may still be letting go of the port
        try:
            server = Server(("127.0.0.1", app.port), handler)
            app.port = server.server_address[1]
            return server
        except OSError:
            if attempt == 39 or not app.port:
                raise
            time.sleep(0.25)
    raise AssertionError


def run(app: App, server: Server) -> None:
    """Until it is time to stop."""
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
    while not app.stopping.wait(1.0):
        if app.life.over(app.busy()):
            break
    end = time.monotonic() + 5
    while app.requests and time.monotonic() < end:  # let the last answers out
        time.sleep(0.05)
    time.sleep(0.2)
    server.shutdown()
    server.server_close()


def start_process(root: Path, port: int, token: str, api: str) -> subprocess.Popen:
    """The key goes through the environment, never a command line that other programs can read."""
    return subprocess.Popen([pc.runtime(root), "-B", "-m", "kinfolio.server", "--port", str(port), "--api", api],
                            cwd=root, env={**os.environ, "KINFOLIO_TOKEN": token}, close_fds=True,
                            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)


def main() -> int:
    options = argparse.ArgumentParser()
    options.add_argument("--port", type=int, default=0)
    options.add_argument("--api", default=API)
    given = options.parse_args()
    try:  # there is no window to write to
        (pc.ROOT / "logs").mkdir(exist_ok=True)
        log = pc.ROOT / "logs" / "server.log"
        sys.stdout = sys.stderr = open(log, "a" if not log.exists() or log.stat().st_size < 1_000_000 else "w", encoding="utf-8")
    except OSError:
        sys.stdout = sys.stderr = open(os.devnull, "w")
    app = App(given.port, os.environ.pop("KINFOLIO_TOKEN", "") or secrets.token_hex(24), api=given.api)
    server = listen(app)
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} started, process {os.getpid()}", flush=True)
    run(app, server)
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'restarting' if app.again else 'stopped'}, process {os.getpid()}", flush=True)
    if app.again:
        start_process(app.root, app.port, app.token, given.api)
    return 0


if __name__ == "__main__":
    sys.exit(main())
