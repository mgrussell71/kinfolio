"""Long work: it runs in its own thread, says how far it is, and can be stopped. Whatever is stopped can be started again.

    job = Job("Import").start(work, a, folder)      # work(job, a, folder)
    job.status()   ->  {name, state, text, done, total, seconds, seconds_left, result, error}      state: running, stopping, stopped, done, failed
    job.stop(); job.wait()
"""
import sqlite3
import threading
import time
import traceback

from kinfolio.core import safe
from kinfolio.core.outside import ToolProblem
from kinfolio.core.paths import CoreError


FULL = "The drive is full. Make room and start this again: what was saved is safe."


class Job:
    def __init__(self, name: str = ""):
        self.name, self.state, self.text = name, "ready", ""
        self.done, self.total = 0, None
        self.result, self.error = None, None
        self.began = self.ended = self.step_began = 0.0
        self.step_done = 0      # how much was done already when this step started: a check that goes on doesn't start at 0
        self._stop, self.thread = threading.Event(), None

    def start(self, work, *arguments, **named) -> "Job":
        self.state = "running"
        self.thread = threading.Thread(target=self.run, args=(work, *arguments), kwargs=named, daemon=True, name=f"kinfolio {self.name}")
        self.thread.start()
        return self

    def run(self, work, *arguments, **named) -> "Job":
        """The same in this thread. Problems end up in .error, in words a person can read."""
        self.state, self.began = "running", time.monotonic()
        try:
            self.result = work(self, *arguments, **named)
            self.state = "stopped" if self._stop.is_set() else "done"
        except InterruptedError:
            self.state = "stopped"
        except (CoreError, ToolProblem) as problem:
            self.state, self.error = "failed", str(problem)
        except OSError as problem:
            self.state, self.error = "failed", FULL if safe.is_full(problem) else f"A file or the drive could not be used: {problem.strerror or problem}"
            traceback.print_exc()
        except sqlite3.DatabaseError as problem:
            self.state, self.error = "failed", FULL if "full" in str(problem) else f"KinFolio's index could not be used ({problem}). Close KinFolio and open it again."
            traceback.print_exc()
        except Exception as problem:  # noqa: BLE001  told to the person; the details go to the log
            self.state, self.error = "failed", f"{type(problem).__name__}: {problem}"
            traceback.print_exc()
        self.ended = time.monotonic()
        return self

    def stop(self) -> None:
        self._stop.set()
        if self.state == "running":
            self.state = "stopping"

    def stopped(self) -> bool:
        return self._stop.is_set()

    def check(self) -> None:
        if self._stop.is_set():
            raise InterruptedError

    def say(self, text: str, done: int = 0, total: int | None = None) -> None:
        if text != self.text or total != self.total or done < self.done:    # another step: what is left of it says nothing about the one before
            self.step_began, self.step_done = time.monotonic(), done
        self.text, self.done, self.total = text, done, total

    def step(self, more: int = 1) -> None:
        self.done += more

    def wait(self, seconds: float | None = None) -> "Job":
        if self.thread:
            self.thread.join(seconds)
        return self

    def status(self) -> dict:
        ran = (self.ended or time.monotonic()) - self.began if self.began else 0
        now, did = time.monotonic() - self.step_began, self.done - self.step_done
        left = max(0, round(now / did * (self.total - self.done))) if self.state == "running" and self.step_began and self.total and (did > 5 or did > 0 and now > 5) else None
        return {"name": self.name, "state": self.state, "text": self.text, "done": self.done, "total": self.total,
                "seconds": round(ran, 1), "seconds_left": left, "result": self.result, "error": self.error}


def quiet() -> Job:
    """For calling a job's work directly, without a thread."""
    return Job()
