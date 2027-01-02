"""KinFolio's server: the page and its calls, for this PC only (127.0.0.1), with a new key at each start.

It has no window. It stops when its last page closes, with Quit, or when nobody has been there for a long time, but
never while something is running (App.busy). See PageLife.

The calls for the archive are in kinfolio/web. They are loaded, and the archive opened, after the page can be reached.
"""
import argparse
import hashlib
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from kinfolio import logs, parts, pc
from kinfolio.updater import API, UpdateError, Updater

TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml"}
CLOSE_SECONDS = 10          # after the last page closed: a page that only reloads is back well before
NOBODY_SECONDS = 60 * 60    # no page ever came, or none is known
MOST_SENT = 20_000_000       # one question of the page: a long text, or the IDs of very many items
BLOCK = 256 * 1024
# What the page may show by itself. Anything else from the archive is only offered as a file to save: an old web page must never run here.
SHOWN = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif", ".webp": "image/webp", ".mp4": "video/mp4", ".m4v": "video/mp4",
         ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".pdf": "application/pdf", ".txt": "text/plain; charset=utf-8", ".md": "text/plain; charset=utf-8"}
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
    def __init__(self, port: int, token: str, root: Path = pc.ROOT, api: str = API, life: PageLife | None = None, data: Path | None = None):
        self.port, self.token, self.root = port, token, Path(root)
        self.updater = Updater(root, api)
        self.life = life or PageLife()
        self.running: dict[str, str] = {}  # what is working now, in plain words, by a name of its own
        self.parts = parts.Parts(self.root, self.running)
        self.requests = 0
        self.lock = threading.Lock()
        self.again = False
        self.stopping = threading.Event()
        self.data = Path(data or root)              # the folder that holds archive/: beside app/, except in tests
        self.media = secrets.token_hex(16)          # pictures and videos are asked for without the key, so their address holds one of its own
        self.desk, self.problem = None, ""
        self.opener: threading.Thread | None = None

    def open(self) -> None:
        """Load the calls and open the archive, in the background: a large one takes a while the first time."""
        def work():
            self.parts.settle()         # new parts from outside go in now, before anything of lib/ is loaded
            try:
                from kinfolio import web
                web.load()
                from kinfolio.web import viewer
                desk = web.Desk(self.root, self.data, self.running, self.media)
            except Exception as problem:  # noqa: BLE001  something of the program itself is missing
                print(f"The archive can't be used: {type(problem).__name__}: {problem}", flush=True)
                self.problem = f"A part of KinFolio is missing or damaged on this drive: {problem}"
                return
            self.desk = desk
            desk.open()
            threading.Thread(target=viewer.Keeper(desk).run, args=(self.stopping,), daemon=True, name="kinfolio pages").start()
        self.opener = threading.Thread(target=work, daemon=True, name="kinfolio opening")
        self.opener.start()

    def close(self) -> None:
        self.stopping.set()
        if self.opener:
            self.opener.join()
        if self.desk:
            self.desk.close()

    def ask(self, name: str, body: dict) -> tuple[int, dict]:
        """One of the calls in kinfolio/web. Those of the parts work without any of them: what is missing may be why the rest can't start."""
        if name.startswith("parts/"):
            return parts.answer(self, name.partition("/")[2], body)
        if not self.desk:
            if name == "status":
                return 200, {"state": "failed" if self.problem else "opening", "text": "Starting", "count": 0, "error": self.problem, "jobs": [], "missing": parts.missing(self.root)}
            return (500, {"error": self.problem, "code": "wrong"}) if self.problem else (503, {"error": "KinFolio is still starting.", "code": "opening"})
        from kinfolio import web
        try:
            answer = self.desk.answer(name, body)
            return (200, answer) if answer is not None else (404, {"error": f"No such call: {name}"})
        except Exception as problem:  # noqa: BLE001  told to the person, and kept in the log
            return web.explain(problem)

    def busy(self) -> bool:
        return bool(self.running or self.requests)

    def must_be_idle(self) -> None:
        if self.running:
            raise UpdateError(f"KinFolio is still {' and '.join(self.running.values())}. Wait until that has finished.")
        if self.desk:
            self.desk.jobs.stop_quiet()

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
        self.answer(code, json.dumps(answer, default=str).encode("utf-8"), "application/json")

    def do_GET(self):
        self.serve("GET")

    def do_POST(self):
        self.serve("POST")

    def serve(self, method: str) -> None:
        app, path = self.app, unquote(urlsplit(self.path).path)
        size = self.headers.get("Content-Length") or "0"
        if not size.isdigit() or int(size) > MOST_SENT:
            self.close_connection = True
            return self.say(413, {"error": "Too much was sent."})
        sent = self.rfile.read(int(size))
        here = f"127.0.0.1:{app.port}"
        if self.headers.get("Host") != here or self.headers.get("Origin", f"http://{here}") != f"http://{here}":
            return self.say(403, {"error": "Refused: another address."})
        if path.startswith("/m/") and method == "GET":
            return self.picture(path)
        if not path.startswith("/api/"):
            return self.file(path) if method == "GET" else self.say(404, {"error": "There is nothing here."})
        if not secrets.compare_digest(self.headers.get("X-Token", "").encode(), app.token.encode()):
            return self.say(401, {"error": "This page is from an earlier start. Close it and start KinFolio again."})
        call = app.calls().get((method, path))
        ours = path.removeprefix("/api/") if method == "POST" and not call else ""
        if not call and not re.fullmatch("[a-z]+(/[a-z-]+)?", ours):
            return self.say(404, {"error": f"No such call: {method} {path}"})
        with app.lock:
            app.requests += 1
        try:
            body = json.loads(sent) if sent else {}
            if not isinstance(body, dict):
                raise ValueError
            code, answer = (200, call(body)) if call else self.app.ask(ours, body)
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

    def picture(self, path: str) -> None:
        """A picture, video or document: /m/<media key>/<what>/<part>/<part>. Large ones go out in pieces, and a video can be asked for from any point."""
        app, (_, _, key, *rest) = self.app, path.split("/") if path.count("/") > 2 else ["", "", "", ""]
        if not secrets.compare_digest(key.encode(), app.media.encode()) or not app.desk:
            return self.say(404, {"error": "There is nothing here."})
        try:
            found = app.desk.file(rest[0], rest[1:])
        except TypeError:
            found = None
        except Exception as problem:  # noqa: BLE001
            from kinfolio import web
            return self.say(*web.explain(problem))
        if not found or not (found.path or found.data is not None):
            return self.say(404, {"error": "There is nothing here."})
        from kinfolio.core import safe
        try:
            if found.path:
                there = os.stat(safe.long(found.path))
                size, mark, source = there.st_size, f"{there.st_mtime_ns}-{there.st_size}", open(safe.long(found.path), "rb")
            else:
                import io
                size, mark, source = len(found.data), hashlib.sha256(found.data).hexdigest(), io.BytesIO(found.data)
        except OSError:
            return self.say(404, {"error": "There is nothing here."})
        with source:
            mark = f'"{hashlib.sha256(mark.encode()).hexdigest()[:20]}"'
            ending = Path(found.save_as or found.path or "").suffix.lower()
            kind = found.type or SHOWN.get(ending, "")
            save = found.save_as or ("" if kind else Path(found.path or "file").name)
            headers = {"Cache-Control": f"private, max-age={found.keep}" if found.keep else "private, no-cache", "ETag": mark, "Accept-Ranges": "bytes",
                       "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                       # a PDF is shown inside KinFolio's own page, and nowhere else
                       "Content-Security-Policy": "frame-ancestors 'self'" if kind == "application/pdf" else "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'self'"}
            if save:
                headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{quote(save)}"
            if self.headers.get("If-None-Match") == mark:
                return self.head(304, headers)
            start, end, asked = 0, size - 1, re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            if asked and any(asked.groups()):
                first, last = asked.groups()
                start, end = (int(first), min(int(last or end), end)) if first else (max(0, size - int(last)), end)
                if start > end:
                    return self.head(416, {**headers, "Content-Range": f"bytes */{size}", "Content-Length": "0"})
                headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            left = end - start + 1
            self.head(206 if "Content-Range" in headers else 200, {**headers, "Content-Type": kind or mimetypes.guess_type(save)[0] or "application/octet-stream", "Content-Length": str(left)})
            source.seek(start)
            try:
                while left > 0 and (block := source.read(min(BLOCK, left))):
                    self.wfile.write(block)
                    left -= len(block)
            except OSError:  # the page closed or jumped to another point: that is normal
                left = 1
            if left:
                self.close_connection = True

    def head(self, code: int, headers: dict) -> None:
        self.send_response(code)
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()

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


def start_process(root: Path, port: int, token: str, api: str, data: Path | None = None) -> subprocess.Popen:
    """The key goes through the environment, never a command line that other programs can read."""
    return subprocess.Popen([pc.runtime(root), "-B", "-m", "kinfolio.server", "--port", str(port), "--api", api, *(["--data", str(data)] if data else [])],
                            cwd=root, env={**os.environ, "KINFOLIO_TOKEN": token}, close_fds=True,
                            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)


def main() -> int:
    options = argparse.ArgumentParser()
    options.add_argument("--port", type=int, default=0)
    options.add_argument("--api", default=API)
    options.add_argument("--data", type=Path)  # tests: another folder for archive/
    given = options.parse_args()
    try:  # there is no window to write to
        sys.stdout = sys.stderr = logs.begin(Path(given.data or pc.ROOT) / "logs")
    except OSError:
        sys.stdout = sys.stderr = open(os.devnull, "w")
    app = App(given.port, os.environ.pop("KINFOLIO_TOKEN", "") or secrets.token_hex(24), api=given.api, data=given.data)
    server = listen(app)
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} started, process {os.getpid()}", flush=True)
    app.open()
    run(app, server)
    app.close()  # before another one opens the archive
    print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {'restarting' if app.again else 'stopped'}, process {os.getpid()}", flush=True)
    if app.again:
        start_process(app.root, app.port, app.token, given.api, given.data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
