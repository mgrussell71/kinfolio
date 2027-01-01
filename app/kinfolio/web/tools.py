"""The AI tools: what is on this drive, running one, and comparing two."""
import re

from kinfolio.core import addons, faces, scenes
from kinfolio.web import CoreError, call
from kinfolio.web.items import there
from kinfolio.web.naming import waiting

ABSENT = "Nobody has put a tool for this on the drive yet. The guide says what to look for and how to add it. Typing it by hand always works."
A_PART = "It isn't on this drive yet. Get it on this page, under Parts from others. Typing it by hand always works."


@call("tools/status")
def status(k, ask):
    """What can be done, honestly. `waiting`: how many items a tool that is here hasn't done yet."""
    ready, _ = addons.tools()
    found = []
    for t in addons.status():
        mine = [one for one in ready if one.job == t["job"]]
        n = 0
        if t["state"] == "ready":
            n = waiting(k) if t["job"] == "faces" else k.a.db.execute("SELECT count(*) FROM items i LEFT JOIN scenes s ON s.item=i.item WHERE i.type='photo' AND i.width IS NOT NULL AND s.item IS NULL").fetchone()[0] \
                if t["job"] == "scenes" else len(addons.waiting(k.a, mine[0])) if mine else 0
        found.append({"job": t["job"], "title": t["title"], "state": t["state"], "why": t.get("why") or ((A_PART if t["job"] in ("text", "speech", "describe") else ABSENT) if t["state"] == addons.MISSING else ""), "tools": t["tools"], "guide": t["guide"], "waiting": n})
    return {"tools": found}


@call("tools/guide")
def guide(k, ask):
    name = ask.need("name")
    path = k.root / "docs" / "tools" / str(name)
    if not re.fullmatch(r"[A-Za-z0-9-]+\.md", str(name)) or not path.is_file():
        raise CoreError("There is no such guide on this drive.")
    return {"text": path.read_text("utf-8")}


def _items(k, given) -> list[str] | None:
    if given is None:
        return None
    if not isinstance(given, list) or not given:
        raise CoreError("Choose one or more items.")
    return [there(k, s)["sha"] for s in given]


@call("tools/run")
def run(k, ask):
    """A tool that isn't here is said at once, not later in the job. What it finds are suggestions."""
    a, job, shas = k.a, ask.need("job"), _items(k, ask.get("items"))
    k.by    # it changes the archive, so somebody has to be there who asked for it
    if job == "faces":
        if not faces.available():
            raise CoreError(f"Find and compare faces: the models are {addons.MISSING}.")
        return k.jobs.add("Looking for faces", faces.search, a, shas, kind="faces", page="#faces", doing="looking for faces")
    if job == "scenes":
        return k.jobs.add("Looking for similar scenes", scenes.prepare, a, kind="scenes", page="#groups", doing="looking for similar scenes", once=True)
    name, online = str(ask.get("name") or ""), ask.get("online") is True
    tool = addons.pick(job, name)
    if tool.online and not online:
        raise CoreError(f"{tool.name} sends files over the internet. That is off unless you allow it for this one job.")
    return k.jobs.add(addons.JOBS[job]["title"], addons.run, a, job, shas, name=tool.name, online=online, kind="tool", page="#review", doing="letting a tool read")


@call("tools/will-send")
def will_send(k, ask):
    return {"items": addons.will_send(k.a, _items(k, ask.need("items")))}


@call("tools/compare")
def compare(k, ask):
    """Try a tool on what people have checked already. Nothing is stored. One that sends files over the internet is not tried this way."""
    job = ask.need("job")
    tool = addons.pick(job, str(ask.need("name")))
    if tool.online:
        raise CoreError(f"{tool.name} sends files over the internet, so KinFolio doesn't try it out by itself.")
    return k.jobs.add(f"Trying {tool.name}", addons.compare, k.a, job, tool.name, kind="tool", page="#settings", doing="trying a tool")
