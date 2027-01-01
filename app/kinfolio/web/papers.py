"""Documents: reading, typing and correcting their text."""
import re
import time

from kinfolio.core import addons, facts
from kinfolio.web import CoreError, call
from kinfolio.web.media import the_item

_readers = {"at": 0.0, "found": {}}


def readers() -> dict:
    """Which tools for one item are on this drive. Asking one for its version takes a moment, so the answer is kept for a minute."""
    if not _readers["found"] or time.monotonic() - _readers["at"] > 60:
        there = {t.job for t in addons.tools()[0]}
        _readers.update(at=time.monotonic(), found={job: job in there for job in ("text", "handwriting", "speech", "describe")})
    return dict(_readers["found"])


def answer(k, sha: str) -> dict | None:
    """The text as it is now, in the form that every call uses for an answer. An empty text is a person saying: there is none."""
    now = k.a.answer(sha, "text")
    if now["status"] in (facts.NO, facts.NONE) or not now["value"]:
        return None
    choices = [{n: c.get(n) for n in ("value", "by", "at", "no")} for c in now["choices"]] if now["status"] == facts.SETTLE else []
    return {**{n: now.get(n) for n in ("value", "status", "by", "tool", "sure", "at", "note")}, "choices": choices}


def how(k, row: dict, own) -> str:
    """How to look at it: in a frame, as text, page by page, only as a small picture, or not at all."""
    sha, view = row["sha"], k.a.viewing(row["sha"])
    if row["type"] == "document":
        if view and view.suffix.lower() == ".pdf":
            return "pdf"
        if own:
            return "text"
    elif row["type"] == "photo" and view:
        return "pages"
    return "picture" if row["type"] != "sound" and k.a.thumb(sha) else "none"


@call("paper/get")
def get(k, ask):
    row = the_item(k, ask.need("sha"))
    sha, now = row["sha"], answer(k, row["sha"])
    inside = [f for f in facts.standing(k.a.index.facts_of(sha), k.a.index.dropped()) if f["kind"] == "text" and f["tool"] and f["tool"].split(" ")[0] == "file-text"]
    own = inside[-1]["value"] if inside else None
    drafts = [{n: s.get(n) for n in ("value", "tool", "sure", "at", "note")} for s in k.a.answer(sha, "text")["suggestions"] if s["value"] != own]
    return {"sha": sha, "name": row["name"], "type": row["type"], "show": how(k, row, own), "pages": row["pages"] or 1, "text": now, "own": own,
            "words": len(re.findall(r"\w+", str(now["value"]))) if now else 0, "drafts": drafts, "tools": readers()}


@call("paper/save")
def save(k, ask):
    sha, text = the_item(k, ask.need("sha"))["sha"], ask.get("text")
    if not isinstance(text, str):
        raise CoreError("Something is missing: text.")
    text = text.replace("\r\n", "\n").strip()
    if text or answer(k, sha):
        k.a.say(sha, "text", text, by=k.by, replace=True)
    return {"text": answer(k, sha)}


@call("paper/confirm")
def confirm(k, ask):
    sha = the_item(k, ask.need("sha"))["sha"]
    k.a.confirm(sha, "text", by=k.by)
    return {"text": answer(k, sha)}


@call("paper/reject")
def reject(k, ask):
    sha = the_item(k, ask.need("sha"))["sha"]
    if not answer(k, sha):
        raise CoreError("There is nothing to reject.")
    k.a.reject(sha, "text", by=k.by)
    return {"text": answer(k, sha)}
