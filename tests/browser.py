"""Edge without a window, driven over its debugging port, for tests of the pages. It has a profile of its own that is removed afterwards.

    with Browser() as b:
        b.open(rig.address);  b.wait("document.querySelector('.person')");  b.click("#find");  b.type("ida");  b.key("Enter")
        b.js("location.hash");  b.picture("local/tree.png");  b.problems      # what the page complained about: should be []
"""
import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

KEYS = {"Enter": (13, "\r"), "Escape": (27, ""), "Tab": (9, ""), "ArrowLeft": (37, ""), "ArrowUp": (38, ""), "ArrowRight": (39, ""), "ArrowDown": (40, ""), " ": (32, " "), "Delete": (46, ""), "Backspace": (8, "")}


def edge() -> Path | None:
    places = (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""))
    return next((p for p in (Path(x) / "Microsoft/Edge/Application/msedge.exe" for x in places if x) if p.exists()), None)


class Browser:
    def __init__(self, width: int = 1280, height: int = 860, dark: bool = False):
        self.size, self.dark, self.number, self.problems = (width, height), dark, 0, []

    def __enter__(self) -> "Browser":
        self.profile = Path(tempfile.mkdtemp(prefix="kf-browser-"))
        self.process = subprocess.Popen([str(edge()), "--headless=new", "--mute-audio", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking",
                                         "--disable-sync", "--disable-component-update", f"--user-data-dir={self.profile}", "--remote-debugging-port=0", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                                         "--autoplay-policy=no-user-gesture-required", f"--window-size={self.size[0]},{self.size[1]}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port, end = self.profile / "DevToolsActivePort", time.monotonic() + 30
            def told() -> list[str]:
                try:
                    return port.read_text().split()
                except OSError:     # not there yet, or Edge is writing it
                    return []
            while len(told()) < 2:
                if time.monotonic() > end:
                    raise TimeoutError("Edge did not start")
                time.sleep(.1)
            number = told()[0]
            while not (pages := [p for p in json.loads(urllib.request.urlopen(f"http://127.0.0.1:{number}/json", timeout=10).read()) if p["type"] == "page"]):
                time.sleep(.1)
            self._connect(int(number), pages[0]["webSocketDebuggerUrl"].split(number, 1)[1])
            for domain in ("Page", "Runtime", "Log", "Network"):
                self.say(f"{domain}.enable")
            self.say("Emulation.setDeviceMetricsOverride", width=self.size[0], height=self.size[1], deviceScaleFactor=1, mobile=False)
            self.say("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if self.dark else "light"}])
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        if hasattr(self, "socket"):
            self.socket.close()
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.process.pid)], capture_output=True)  # the whole tree of this Edge, and only this one
        self.process.wait(10)
        for _ in range(40):
            shutil.rmtree(self.profile, ignore_errors=True)
            if not self.profile.exists():
                break
            time.sleep(.25)

    # ---- the line to Edge: a small WebSocket ------------------------------------------------------------------------

    def _connect(self, port: int, path: str) -> None:
        self.socket = socket.create_connection(("127.0.0.1", port), 60)
        self.socket.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {base64.b64encode(os.urandom(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
        self.reader = self.socket.makefile("rb")
        while self.reader.readline() not in (b"\r\n", b""):
            pass

    def _send(self, text: str) -> None:
        data, mask = text.encode(), os.urandom(4)
        head = bytes([0x81]) + (bytes([0x80 | len(data)]) if len(data) < 126 else bytes([0x80 | 126]) + struct.pack(">H", len(data)) if len(data) < 65536 else bytes([0x80 | 127]) + struct.pack(">Q", len(data)))
        long_mask = (mask * (len(data) // 4 + 1))[:len(data)]
        self.socket.sendall(head + mask + (int.from_bytes(data) ^ int.from_bytes(long_mask)).to_bytes(len(data)))

    def _receive(self) -> dict:
        whole = b""
        while True:
            first, size = self.reader.read(2)
            size &= 127
            if size > 125:
                size = struct.unpack(">H" if size == 126 else ">Q", self.reader.read(2 if size == 126 else 8))[0]
            whole += self.reader.read(size)
            if first & 0x80:
                return json.loads(whole)

    def say(self, method: str, **what) -> dict:
        self.number += 1
        self._send(json.dumps({"id": self.number, "method": method, "params": what}))
        while True:
            answer = self._receive()
            if answer.get("id") == self.number:
                if "error" in answer:
                    raise RuntimeError(f"{method}: {answer['error']}")
                return answer["result"]
            self._heard(answer)

    def _heard(self, event: dict) -> None:
        kind, what = event.get("method"), event.get("params", {})
        if kind == "Runtime.exceptionThrown":
            d = what["exceptionDetails"]
            self.problems.append(f"{d.get('exception', {}).get('description') or d['text']} ({d.get('url', '').rsplit('/', 1)[-1]}:{d['lineNumber'] + 1})")
        elif kind == "Runtime.consoleAPICalled" and what["type"] in ("error", "assert"):
            self.problems.append(" ".join(str(a.get("value", a.get("description", ""))) for a in what["args"]))
        elif kind == "Log.entryAdded" and what["entry"]["level"] == "error":
            self.problems.append(f"{what['entry']['text']} {what['entry'].get('url', '').split('#')[0]}")

    # ---- what a person does ---------------------------------------------------------------------------------------------

    def open(self, address: str) -> None:
        self.say("Page.navigate", url=address)
        self.wait("document.readyState === 'complete'")

    def js(self, code: str):
        """The value of an expression in the page. A promise is waited for."""
        found = self.say("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in found:
            raise RuntimeError(f"{code}: {found['exceptionDetails'].get('exception', {}).get('description')}")
        return found["result"].get("value")

    def wait(self, code: str, seconds: float = 15):
        """Until the expression is true."""
        end = time.monotonic() + seconds
        while not (found := self.js(f"(() => {{ const x = ({code}); return x instanceof Element ? true : x; }})()")):
            if time.monotonic() > end:
                raise TimeoutError(f"{code}\nproblems: {self.problems}\npage: {self.js('document.body.innerText')[:600]}")
            time.sleep(.05)
        return found

    def click(self, selector: str) -> None:
        """A real press of the mouse in the middle of the element."""
        self.wait(f"document.querySelector({json.dumps(selector)})")
        x, y = self.js(f"(() => {{ const e = document.querySelector({json.dumps(selector)}); e.scrollIntoView({{block: 'center', inline: 'center'}}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
        self.mouse(x, y, x, y)

    def press_found(self, find: str, seconds: float = 20) -> None:
        """A real press on what this JavaScript finds. A page may draw itself again between looking and pressing: then it is looked up once more."""
        middle = f"(() => {{ const e = {find}; if (!e) return null; e.scrollIntoView({{block: 'center', inline: 'center'}}); const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()"
        self.wait(middle, seconds)
        while not (at := self.js(middle)):
            self.wait(middle, seconds)
        self.mouse(*at, *at)

    def mouse(self, x: float, y: float, to_x: float, to_y: float) -> None:
        """Press at one point, drag, and let go at another."""
        self.say("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        self.say("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
        if (x, y) != (to_x, to_y):
            for i in range(1, 6):
                self.say("Input.dispatchMouseEvent", type="mouseMoved", x=x + (to_x - x) * i / 5, y=y + (to_y - y) * i / 5, button="left", buttons=1)
        self.say("Input.dispatchMouseEvent", type="mouseReleased", x=to_x, y=to_y, button="left", clickCount=1)

    def type(self, text: str) -> None:
        self.say("Input.insertText", text=text)

    def key(self, name: str, shift: bool = False, ctrl: bool = False) -> None:
        code, text = KEYS.get(name) or (ord(name.upper()), name)
        what = {"key": name, "code": name if name in KEYS else f"Key{name.upper()}", "windowsVirtualKeyCode": code, "modifiers": shift * 8 + ctrl * 2}
        self.say("Input.dispatchKeyEvent", type="keyDown", **what, **({"text": text} if text and not ctrl else {}))
        self.say("Input.dispatchKeyEvent", type="keyUp", **what)

    def picture(self, path) -> Path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(base64.b64decode(self.say("Page.captureScreenshot", format="png")["data"]))
        return Path(path)
