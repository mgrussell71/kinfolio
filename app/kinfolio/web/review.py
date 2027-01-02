"""What waits for a person: suggestions, and answers to be settled."""
from kinfolio.core import edtf, facts, gedcom, ids, search
from kinfolio.core.ids import ARCHIVE
from kinfolio.web import CoreError, call
from kinfolio.web.items import says
from kinfolio.web.people import DATES, change, learn, named, page_of, rows, shown

FROM = {"faces": "looks like faces that have this name", "gps": "from the position in the file", "gedcom": "from the family tree file", "rootsmagic": "from the family tree file", "folder-name": "from the name of the folder",
        "file-name": "from the name of the file", "text": "read by a tool", "handwriting": "read by a tool, a draft", "describe": "described by a tool", "speech": "written down by a tool"}


@call("review/counts")
def counts(k, ask):
    found = search.review_counts(k.a)
    return {"suggested": found[facts.SUGGESTED], "settle": found[facts.SETTLE], "unnamed": k.a.db.execute("SELECT count(*) FROM faces WHERE who IS NULL").fetchone()[0], "groups": None, "alone": len(k.tree().alone()), "tree": sum(len(x) for x in k.keep("tree asks", lambda: gedcom.waiting(k.a)).values())}


@call("review/list")
def review(k, ask):
    """The surest first. `says` and `why` in words. A row can go back as it is to review/answer."""
    status, kind, (limit, offset) = ask.get("status") or facts.SUGGESTED, ask.get("kind") or "", page_of(ask, 60, 300)
    if status not in (facts.SUGGESTED, facts.SETTLE):
        raise CoreError("Choose the suggestions, or what is to be settled.")
    value = ask.get("value")
    found = search.review(k.a, status, kind, value=value, limit=limit, offset=offset)
    items, answer = {r["sha"]: r for r in rows(k, [f["about"] for f in found if len(f["about"]) == 64])}, []
    for f in found:
        about, now = f["about"], k.a.answer(f["about"], f["kind"], f["key"])
        same = facts.plain(now["value"]) == facts.plain(f["value"])
        one = {n: f[n] for n in ("about", "kind", "key", "value", "name", "sure", "tool")}
        choices = (shown(now, date=f["kind"] in DATES) or {}).get("choices", [])
        for c in choices:
            c["says"] = ("Not so: " if c["no"] else "") + says(k, f["kind"], f["key"], c["value"], about)
        about_ = {"id": ARCHIVE, "name": "the welcome page", "kind": "archive"} if about == ARCHIVE else {"id": k.root_of(about) or about, "name": named(k, about), "kind": ids.type_of(about)}
        answer.append({**one, "status": status, "says": says(k, f["kind"], f["key"], f["value"], about),
                       "why": (now.get("note") if same else "") or FROM.get(str(f["tool"] or "").split(" ")[0].split("/")[0], ""), "choices": choices,
                       "item": items.get(about), "subject": about_ if len(about) != 64 else None})
    where, values = "status=?", [status]
    if kind:
        where, values = where + " AND kind=?", [*values, kind]
    if value is not None:
        where, values = where + " AND value=?", [*values, facts.plain(value)]
    return {"rows": answer, "total": k.a.db.execute(f"SELECT count(*) FROM review WHERE {where}", values).fetchone()[0]}


def _row(k, r) -> dict:
    """One question that the page answers. It must be about something that is there."""
    if not isinstance(r, dict) or not isinstance(r.get("about"), str) or not isinstance(r.get("kind"), str):
        raise CoreError("Choose one or more rows.")
    table, column = ("items", "sha") if len(r["about"]) == 64 else ("entities", "id")
    here = r["about"] == ARCHIVE and r["kind"] == "words"       # the author's words, on the welcome page
    if not here and (r["kind"] in ("item", "found", "searched", "take-back") or not k.a.db.execute(f"SELECT 1 FROM {table} WHERE {column}=?", (r["about"],)).fetchone()):
        raise CoreError("That question is not there any more. Look at the page again.")
    return {"about": r["about"], "kind": r["kind"], "key": r.get("key") or "", "no": bool(r.get("no")), **({"value": r["value"]} if r.get("value") is not None else {})}


@call("review/answer")
def answer(k, ask):
    given = ask.need("rows")
    if not isinstance(given, list):
        raise CoreError("Choose one or more rows.")
    picks = [_row(k, r) for r in given]
    if len(picks) > 1500:
        raise CoreError("That is too many at once. Answer at most 1,500 in one go.")
    no = sum(p["no"] for p in picks)
    done = change(k, picks, f"{len(picks) - no} suggestions confirmed" if not no else f"{no} suggestions refused" if no == len(picks) else f"{len(picks) - no} suggestions confirmed, {no} refused")
    if any(p["kind"] in ("who", "face") for p in picks):
        learn(k)
    return done


@call("review/settle")
def settle(k, ask):
    row = _row(k, ask)
    if "value" not in row:
        raise CoreError("Choose one of the answers.")
    if row["kind"] in DATES and not edtf.valid(row["value"]):
        from kinfolio.web import when
        row["value"] = when(row["value"])
    k.a.settle(row["about"], row["kind"], row["value"], row["key"], by=k.by, no=row["no"])
    if row["kind"] == "who":
        learn(k)
