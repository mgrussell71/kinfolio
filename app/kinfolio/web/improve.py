"""Enhanced versions, beside the original."""
import threading
from collections import OrderedDict
from itertools import count
from pathlib import Path

from kinfolio.core import enhance
from kinfolio.web import CoreError, File, call, files
from kinfolio.web.media import the_item

KEPT = 8
_tries: OrderedDict[str, bytes] = OrderedDict()
_numbers, _lock = count(1), threading.Lock()


def versions(k, sha: str) -> list[dict]:
    return [{**{n: e[n] for n in ("key", "steps", "by", "at", "made_with")}, "type": "video" if e["path"].suffix.lower() == ".mp4" else "photo"} for e in enhance.of(k.a, sha)]


def steps_of(ask) -> list[str]:
    steps = ask.get("steps")
    if not isinstance(steps, list) or not steps:
        raise CoreError("Choose what to improve.")
    if wrong := [s for s in steps if s not in enhance.STEPS]:
        raise CoreError(f"KinFolio doesn't know the step {wrong[0]}.")
    return steps


@call("improve/steps", archive=False)
def steps(k, ask):
    return {"steps": [{"key": key, "title": title} for key, title in enhance.STEPS.items()]}


@call("improve/try")
def try_(k, ask):
    """Only to look at: nothing is stored."""
    data = enhance.preview(k.a, the_item(k, ask.need("sha"))["sha"], steps_of(ask))
    with _lock:
        number = str(next(_numbers))
        _tries[number] = data
        while len(_tries) > KEPT:
            _tries.popitem(last=False)
    return {"file": f"try/{number}"}


@files("try")
def tried(k, number):
    data = _tries.get(number)
    return File(data=data, type="image/jpeg") if data else None


@call("improve/make")
def make(k, ask):
    sha, by = the_item(k, ask.need("sha"))["sha"], k.by
    made = enhance.make(k.a, sha, steps_of(ask), by=by)
    return {"key": made["key"], "better": versions(k, sha)}


@call("improve/keep")
def keep(k, ask):
    row, by, path = the_item(k, ask.need("sha")), k.by, str(ask.need("path")).strip().strip('"')
    if row["type"] not in ("photo", "video"):
        raise CoreError("Only photos and videos can have an enhanced version.")
    if not Path(path).is_absolute():
        raise CoreError("Write the whole path of the file, such as E:\\Photos\\wedding better.jpg.")
    made = enhance.keep_file(k.a, row["sha"], path, by=by, note=str(ask.get("note") or "").strip())
    return {"key": made["key"], "better": versions(k, row["sha"])}


@call("improve/drop")
def drop(k, ask):
    sha, key = the_item(k, ask.need("sha"))["sha"], ask.need("key")
    if key not in [e["key"] for e in enhance.of(k.a, sha)]:
        raise CoreError("That version isn't there any more.")
    enhance.drop(k.a, sha, key, by=k.by)
    return {"key": key, "better": versions(k, sha)}
