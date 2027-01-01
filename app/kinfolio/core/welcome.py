"""The author's words: why this archive is there, in the family's own words, on the first page and in START HERE.html.

They are the family's, not the program's: a fact about the archive itself (a-archive, kind "words"), on every copy, merged like any other answer. When two people
wrote different ones on two drives, both are kept and it is "to be settled". The app itself only has STARTER, which is never stored and is shown as one to rewrite.
"""
from kinfolio.core import facts
from kinfolio.core.ids import ARCHIVE
from kinfolio.core.paths import CoreError

MOST = 20_000       # letters
STARTER = """This is our family's archive: photos, films, letters and the stories that go with them. They were in many places. Here they are together, on a drive that also works without internet.

Look around as long as you like: nothing can break, and the originals always stay as they are. Do you know who is in a photo, or when it was? Say so, also when you aren't sure. What you know is worth keeping."""


def words(a) -> dict:
    """{"text", "starter", "status", "by", "at", "choices": [{"text", "by", "at"}]}. starter: nobody wrote anything yet, and this is the app's own example.
    choices: every text, when people wrote different ones; text is then the newest."""
    now = a.answer(ARCHIVE, "words")
    if not (now["value"] or "").strip():
        return {"text": STARTER, "starter": True, "status": facts.NONE, "by": None, "at": None, "choices": []}
    choices = {c["value"]: c for c in now["choices"] if not c.get("no")} if now["status"] == facts.SETTLE else {}
    return {"text": now["value"], "starter": False, "status": now["status"], "by": now["by"], "at": now["at"],
            "choices": [{"text": t, "by": c.get("by"), "at": c.get("at")} for t, c in sorted(choices.items(), key=lambda x: (x[1].get("at") or "", x[0]), reverse=True)]}


def write(a, text: str, *, by: str, replace: bool = False) -> dict:
    """Keep these as the author's words. Your own earlier text is replaced; somebody else's stays beside it, to be settled, unless replace=True (settled, or knowingly
    rewritten: the earlier text stays in the history). An empty text: back to none. Returns words(a)."""
    text = str(text or "").replace("\r\n", "\n").strip()
    if len(text) > MOST:
        raise CoreError(f"That is too long for the first page: {len(text):,} letters, and {MOST:,} is the most.")
    if text == STARTER:
        raise CoreError("These are still the example words. Change them into your own first.")
    if text:
        a.say(ARCHIVE, "words", text, by=by, replace=replace)
    elif a.answer(ARCHIVE, "words")["value"]:
        a.say(ARCHIVE, "words", "", by=by, replace=True)
    return words(a)
