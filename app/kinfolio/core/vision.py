"""Describing pictures in words, with Qwen3.5 and llama.cpp, when tools/vision is there. docs/tools/describe.md says what was tried.

llama-server answers one question after the other, so the large model is read from the drive only once. It listens only on this PC, and only to who has a secret key that
is new each time. It uses the graphics card (through Vulkan, so no maker's own files are needed) as far as there is room on it, and the processor for the rest.
"""
import atexit
import base64
import ctypes
import http.client
import io
import json
import math
import os
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import weakref

from kinfolio.core import outside, paths

SIDE = 1280         # pixels: larger takes longer, and didn't help
QUESTION = ("Describe this picture in one or two plain sentences, so that it can be found again by searching for words: who or what is in it (such as 'two children'), what they are doing, "
            "the surroundings, and things or occasions that stand out, such as a birthday cake. Start with the people or things themselves, not with 'This picture'. "
            "Say only what can be seen. Don't guess names, places, dates or how people are related. Answer with the description only.")
running: weakref.WeakSet = weakref.WeakSet()


def _with_us(process: subprocess.Popen):
    """Ends the program when KinFolio ends, whatever happened: it holds gigabytes, and a file in use keeps Windows from ejecting the drive. Returns what has to be kept until then."""
    if os.name != "nt":
        return None
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    limits = (ctypes.c_ubyte * (144 if ctypes.sizeof(ctypes.c_void_p) == 8 else 112))()     # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000                                  # KILL_ON_JOB_CLOSE
    kernel.SetInformationJobObject(job, 9, limits, ctypes.sizeof(limits))
    kernel.AssignProcessToJobObject(job, ctypes.c_void_p(int(process._handle)))
    return job


class Vision:
    job, name, online = "describe", "qwen", False
    licence = "Apache-2.0, MIT"
    stop = None         # asked while it works: whether somebody pressed Stop
    patience = 1800     # seconds for one picture, on a slow processor

    def __init__(self):
        self.program = paths.tool("vision", "llama-server.exe")
        models = sorted(paths.tool("vision").glob("*.gguf"))
        self.eyes = next((m for m in models if m.name.startswith("mmproj")), None)
        self.model = next((m for m in models if not m.name.startswith("mmproj")), None)
        self.version = self.model.stem if self.model else ""
        self.process, self.card = None, True
        running.add(self)

    def ready(self) -> bool:
        return bool(self.program.exists() and self.model and self.eyes)

    def _halt(self) -> None:
        if self.stop and self.stop():
            raise InterruptedError

    def _start(self) -> None:
        root = paths.program_root()
        near = lambda path: path.relative_to(root).as_posix()  # noqa: E731     (a full path may hold letters that the program can't open)
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            self.port = free.getsockname()[1]
        self.key, self.log = secrets.token_urlsafe(24), tempfile.TemporaryFile()
        command = [str(self.program), "-m", near(self.model), "--mmproj", near(self.eyes), "--host", "127.0.0.1", "--port", str(self.port), "-c", "4096", "-np", "1", "--cache-ram", "0",
                   "--offline", "--no-ui", "--no-slots", "--reasoning", "off", *([] if self.card else ["--device", "none", "--no-mmproj-offload"])]
        self.process = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL, stdout=self.log, stderr=self.log, creationflags=outside.HIDDEN | outside.GENTLY,
                                        env={**os.environ, "LLAMA_API_KEY": self.key})
        self.held, end = _with_us(self.process), time.monotonic() + 600
        while True:
            self._halt()
            if self.process.poll() is not None:
                raise outside.ToolProblem(f"it didn't start: {self._said()}")
            try:
                if self._send("GET", "/health", timeout=5)[0] == 200:
                    return
            except OSError:
                pass
            if time.monotonic() > end:
                raise outside.ToolProblem("it took too long to start")
            time.sleep(.25)

    def _said(self) -> str:
        """The end of what the program printed, for who looks for the reason."""
        self.log.seek(max(0, self.log.seek(0, 2) - 300))
        return " ".join(self.log.read().decode("utf-8", "replace").split())

    def _send(self, way: str, path: str, body: bytes | None = None, timeout: float = 30) -> tuple[int, bytes]:
        line = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        try:
            line.request(way, path, body, {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}"})
            answer = line.getresponse()
            return answer.status, answer.read()
        except http.client.HTTPException as problem:        # it ended halfway
            raise ConnectionError(str(problem)) from problem
        finally:
            line.close()

    def _ask(self, question: dict) -> dict:
        """Its answer. Asked beside this thread, so that Stop works at once: a processor can take minutes."""
        if not self.process or self.process.poll() is not None:
            self.close()
            self._start()
        got = {}

        def work():
            try:
                got["answer"] = self._send("POST", "/v1/chat/completions", json.dumps(question).encode(), self.patience)
            except OSError as problem:
                got["problem"] = problem
        asking = threading.Thread(target=work, daemon=True)
        asking.start()
        while asking.is_alive():
            self._halt()
            asking.join(.3)
        if "problem" in got:
            self.close()        # it may still be ending
            raise outside.ToolProblem(f"it stopped: {got['problem']}")
        status, text = got["answer"]
        if status != 200:
            raise outside.ToolProblem(f"it can't read this picture ({status})")
        try:
            return json.loads(text)["choices"][0]
        except (ValueError, LookupError, TypeError):
            raise outside.ToolProblem("it gave an answer KinFolio can't read") from None

    def ask(self, request: dict) -> dict:
        if not request["pictures"]:
            return {"suggestions": []}
        from PIL import Image       # not at the top: KinFolio starts without it, to fetch it
        with Image.open(request["pictures"][0]) as image:
            image = image.convert("RGB")
        image.thumbnail((SIDE, SIDE))
        data = io.BytesIO()
        image.save(data, "JPEG", quality=90)
        question = {"messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(data.getvalue()).decode()}},
                                                             {"type": "text", "text": QUESTION}]}], "temperature": 0, "max_tokens": 200, "logprobs": True}
        try:
            try:
                return self.suggest(self._ask(question))
            except outside.ToolProblem:
                if not self.card or self.process and self.process.poll() is None:
                    raise
                self.close()            # it ended: no room on the card, or its driver is too old. The processor can always do it
                self.card = False
                return self.suggest(self._ask(question))
        except InterruptedError:
            self.close()
            raise

    @staticmethod
    def suggest(answer: dict) -> dict:
        """One line of text. A sentence that was cut off is left out."""
        text = " ".join(str(answer["message"].get("content") or "").split())
        if answer.get("finish_reason") == "length":
            text = text[:text.rfind(".") + 1]
        if not re.search(r"\w", text):
            return {"suggestions": []}
        sure = [math.exp(t["logprob"]) for t in (answer.get("logprobs") or {}).get("content") or ()]
        return {"suggestions": [{"kind": "describe", "value": text, "sure": round(sum(sure) / len(sure), 2) if sure else .5}]}

    def close(self) -> None:
        if self.process:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait()
            self.log.close()
            if self.held:
                ctypes.WinDLL("kernel32").CloseHandle(self.held)
        self.process = None


@atexit.register
def _close_all() -> None:
    for tool in list(running):
        tool.close()
