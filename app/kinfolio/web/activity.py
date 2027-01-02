"""The activity log: everything that was ever done in this archive, the newest first. It is read from the facts themselves, so it is complete, and it is never shortened.

One line per action. Facts belong together when they are one bulk change, one import, what somebody said about one thing within a minute, or what one tool found on one day.
After a merge, what the other drive knew is here too, at the time when it was said there.
"""
import base64
import csv
import io
import json
from datetime import datetime, timezone

from kinfolio import logs
from kinfolio.core import edtf
from kinfolio.web import CoreError, File, call, files
from kinfolio.web.people import slowly

PAGE, INSIDE = 50, 100
# What somebody may want to see only: word -> the kinds of facts. The first that fits an action names it
KINDS = {"added": ("Files added", {"item", "report"}), "tree": ("Family tree", {"gedcom", "parent", "partner", "sibling", "born", "died", "given", "family_name"}), "names": ("Names and faces", {"who", "person", "face", "portrait"}),
         "dates": ("Dates", {"date"}), "places": ("Places", {"place", "position", "address"}), "events": ("Events and albums", {"event", "group", "rule"}),
         "stories": ("Stories and words", {"story", "title", "text", "note", "describe", "words"}), "drives": ("Drives", {"holder", "where", "health", "merged", "return_to"}),
         "undone": ("Undone", {"undo"}), "tools": ("Found by tools", set()), "other": ("Other", set())}
WORDS = {"who": "the name of a face", "person": "who it is", "born": "born", "died": "died", "born_place": "place of birth", "died_place": "place of death", "family_name": "family name", "given": "given name", "sex": "sex", "also": "another name",
         "is": "new", "position": "on the map", "text": "the text", "describe": "what is to be seen", "group": "album", "turn": "turned", "pair": "front and back", "same": "the same as", "gedcom": "in the family tree file", "return_to": "return to", "item": "file",
         "found": "also found as", "searched": "looked at", "enhanced": "improved version", "report": "the result", "outside": "friend of the family", "words": "the words on the first page"}
NEW = {"p": "person", "l": "place", "e": "event", "g": "album", "m": "import", "c": "copy", "t": "family tree"}
TOOLS = (("faces/match", "Suggested names for faces"), ("faces/", "Found faces"), ("camera", "Dates from cameras"), ("file-name", "Dates from file names"), ("folder-name", "Dates from folder names"), ("gps", "Places from cameras"), ("file", "Words from inside files"),
         ("import", "Put files together"), ("gedcom", "From family tree files"), ("rootsmagic", "From family tree files"), ("scenes", "Looked for what belongs together"))
GROUP = """CASE WHEN about>='b-' AND about<'b.' THEN 'u|'||id WHEN batch IS NOT NULL THEN 'b|'||batch WHEN kind='item' THEN 'm|'||coalesce(json_extract(value,'$.import'),'')
    WHEN about>='m-' AND about<'m.' THEN 'm|'||about WHEN by IS NULL THEN 't|'||substr(at,1,10)||'|'||coalesce(tool,'') ELSE 's|'||substr(at,1,16)||'|'||about||'|'||by END"""


def _here(at: str) -> str:
    """When it was, on the clock of this computer: facts keep it in UTC."""
    try:
        return datetime.fromisoformat(at.replace("Z", "+00:00")).replace(tzinfo=timezone.utc).astimezone().strftime("%Y-%m-%dT%H:%M:%S")
    except (ValueError, OSError, OverflowError):
        return at


def _actions(a) -> list[dict]:
    """Every action, the newest first: {key, at, by, kind, count, about (how many), one (the only thing it is about), kinds}."""
    batches = {b: (label, by, counts) for b, label, by, counts in a.db.execute("SELECT id, label, by, counts FROM batches")}
    found = []
    for key, at, by, count, abouts, one, kinds, n in a.db.execute(f"""SELECT {GROUP} g, max(at), max(by), count(*), count(DISTINCT about), min(about), group_concat(DISTINCT kind), max(n) FROM facts
                                                                     WHERE NOT (about>='b-' AND about<'b.' AND kind='batch') GROUP BY g"""):
        sort, _, rest = key.partition("|")
        has = set((kinds or "").split(","))
        label, counts = "", True
        if sort == "b":
            label, who, counts = batches.get(rest, ("", by, False))
            by = who if who != "gedcom" else by
        if sort == "u":
            kind = "undone"
        elif sort == "t":
            kind = "tools"
        elif sort == "m":
            kind = "added"
        elif one.startswith("c-"):
            kind = "drives"
        else:
            kind = next((name for name, (_, those) in KINDS.items() if has & those), {"p": "tree", "l": "places", "e": "events", "g": "events"}.get(one[:1] if one[1:2] == "-" else "", "other"))
        found.append({"key": key, "at": at or "", "day": _here(at or ""), "by": by, "kind": kind, "count": count, "about": abouts, "one": one if abouts == 1 else None, "kinds": has, "label": label, "undo": sort == "b" and rest if sort == "b" and rest in batches else None, "undone": not counts, "n": n})
    return sorted(found, key=lambda f: (f["at"], f["n"]), reverse=True)


class _Names:
    """What things are called, asked once each."""

    def __init__(self, a):
        self.a, self.known = a, {}

    def __call__(self, id_: str) -> str:
        if id_ not in self.known:
            if len(id_) == 64:
                row = self.a.db.execute("SELECT coalesce(nullif(title,''), name) FROM items WHERE sha=?", (id_,)).fetchone()
            else:
                row = self.a.db.execute("SELECT r.name FROM entities e JOIN entities r ON r.id=e.root WHERE e.id=?", (id_,)).fetchone()
            self.known[id_] = row[0] if row and row[0] else "the archive" if id_.startswith("a-") else "something that isn't there any more"
        return self.known[id_]


def _word(kind: str) -> str:
    return WORDS.get(kind, kind.replace("_", " "))


def _title(f: dict, name: _Names) -> str:
    sort, _, rest = f["key"].partition("|")
    if sort == "b":
        return f["label"] or "A change of many"
    if sort == "u":
        row = name.a.db.execute("SELECT about, no, takes_back FROM facts WHERE id=? AND about>='b-' AND about<'b.'", (rest,)).fetchone()
        label = name.a.db.execute("SELECT label FROM batches WHERE id=?", (row[0],)).fetchone() if row else None
        return f"{'Done again' if row and row[2] and row[2] != '[]' else 'Undone'}: {label[0] if label and label[0] else 'a change'}"
    if sort == "m":
        files_ = name.a.db.execute("SELECT count(*) FROM items WHERE import=?", (rest,)).fetchone()[0]
        return f"Added {files_:,} {'file' if files_ == 1 else 'files'}"
    if sort == "t":
        tool = rest.partition("|")[2]
        return next((words for start, words in TOOLS if tool.startswith(start)), f"Found by {tool.partition('/')[0] or 'a tool'}")
    one = name(f["one"]) if f["one"] else "several"
    if "is" in f["kinds"] and f["one"]:
        return f"New {NEW.get(f['one'][0], 'thing')}: {one}"
    return f"{one}: {', '.join(sorted(_word(k) for k in f['kinds']))}"


def _chosen(k, ask) -> list[dict]:
    """The actions that fit: who, kind, from, to."""
    those = slowly(k, "activity", lambda: _actions(k.a))
    who, kind, first, last = ask.get("who"), ask.get("kind"), str(ask.get("from") or ""), str(ask.get("to") or "")
    if kind and kind not in KINDS:
        raise CoreError("There is no such kind of change.")
    return [f for f in those if (not who or f["by"] == who) and (not kind or f["kind"] == kind) and (not first or f["day"][:len(first)] >= first) and (not last or f["day"][:len(last)] <= last)]


def _shown(f: dict, name: _Names) -> dict:
    return {"key": f["key"], "at": f["at"], "by": f["by"], "kind": f["kind"], "what": _title(f, name), "count": f["count"], "about": f["about"], "batch": f["undo"], "undone": f["undone"]}


@call("activity/list")
def list_(k, ask):
    """A page of actions of one year, and how many each year has."""
    those, name = _chosen(k, ask), _Names(k.a)
    years: dict[str, int] = {}
    for f in those:
        years[f["day"][:4]] = years.get(f["day"][:4], 0) + 1
    year = str(ask.get("year") or next(iter(years), ""))
    mine, offset = [f for f in those if f["day"][:4] == year], max(0, int(ask.get("offset") or 0))
    every = slowly(k, "activity", lambda: _actions(k.a))
    size = k.a.db.execute("SELECT coalesce(sum(done),0) FROM files").fetchone()[0]
    return {"total": len(those), "years": [{"year": y, "count": n} for y, n in years.items()], "year": year, "actions": [_shown(f, name) for f in mine[offset:offset + PAGE]], "more": len(mine) > offset + PAGE,
            "who": sorted({f["by"] for f in every if f["by"]}), "kinds": [{"kind": n, "name": words} for n, (words, _) in KINDS.items() if any(f["kind"] == n for f in every)], "size": size}


def _value(kind: str, key: str, value, name: _Names) -> str:
    """An answer in words."""
    if kind in ("person", "place", "event", "group", "parent", "partner", "sibling") and key:
        return name(key.partition("/")[0])
    if isinstance(value, str) and kind in ("who", "same", "place", "parent") and value[1:2] == "-":
        return name(value)
    if kind in ("date", "born", "died") and isinstance(value, str) and edtf.valid(value):
        return edtf.words(value)
    if kind == "item" and isinstance(value, dict):
        return str(value.get("name") or "")
    if isinstance(value, str):
        return value if len(value) <= 200 else value[:199] + "\u2026"
    return f"{value['lat']}, {value['lon']}" if kind == "position" and isinstance(value, dict) and "lat" in value and "lon" in value else str(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else ""


@call("activity/open")
def open_(k, ask):
    """What one action did, a piece at a time."""
    sort, _, rest = str(ask.need("key")).partition("|")
    offset, name = max(0, int(ask.get("offset") or 0)), _Names(k.a)
    parts = rest.split("|", 2)
    if sort == "b":
        where, values = "batch=?", [rest]
    elif sort == "u":
        where, values = "about>='b-' AND about<'b.' AND id=?", [rest]
    elif sort == "m":
        where, values = "about IN (SELECT sha FROM items WHERE import=?) AND kind='item' AND json_extract(value,'$.import')=?", [rest, rest]
    elif sort == "t" and len(parts) > 1:
        where, values = "batch IS NULL AND by IS NULL AND substr(at,1,10)=? AND coalesce(tool,'')=? AND kind<>'item' AND NOT (about>='m-' AND about<'m.')", [parts[0], rest.partition("|")[2]]
    elif sort == "s" and len(parts) == 3:
        where, values = "about=? AND by=? AND substr(at,1,16)=? AND batch IS NULL AND kind<>'item'", [parts[1], parts[2], parts[0]]
    else:
        raise CoreError("There is no such change.")
    rows = k.a.db.execute(f"SELECT about, kind, key, value, no, takes_back FROM facts WHERE {where} ORDER BY n, about, id LIMIT ? OFFSET ?", (*values, INSIDE + 1, offset)).fetchall()
    out = []
    for about, kind, key, value, no, takes in rows[:INSIDE]:
        try:
            value = json.loads(value) if value is not None else None
        except ValueError:
            value = None
        gone = about.startswith("b-")
        out.append({"about": about if len(about) == 64 or about[:2] in ("p-", "l-", "e-", "g-") else None, "name": "" if gone else name(about), "what": "the whole change" if gone else _word(kind),
                    "value": "" if gone or kind in ("is", "batch") else _value(kind, key or "", value, name), "no": bool(no) or bool(takes and takes != "[]")})
    return {"facts": out, "more": len(rows) > INSIDE}


@files("activity")
def save(k, asked=""):
    """The list as a file for Excel. asked: the filters as JSON, in base64 for addresses."""
    try:
        ask = json.loads(base64.urlsafe_b64decode(asked + "=" * (-len(asked) % 4))) if asked else {}
    except ValueError:
        return None
    safe_ = lambda text: f"'{text}" if str(text or "")[:1] in "=+-@\t\r" and text else text or ""  # noqa: E731    Excel would take it for a formula
    out, name = io.StringIO(newline=""), _Names(k.a)
    write = csv.writer(out)
    write.writerow(["When", "Who", "What", "Kind", "Answers", "About how many", "Undone"])
    for f in _chosen(k, ask if isinstance(ask, dict) else {}):
        write.writerow([f["day"].replace("T", " "), safe_(f["by"]), safe_(_title(f, name)), KINDS[f["kind"]][0], f["count"], f["about"], "yes" if f["undone"] else ""])
    return File(data=b"\xef\xbb\xbf" + out.getvalue().encode("utf-8"), save_as="KinFolio activity.csv")


# ---- the technical log --------------------------------------------------------------------------------------------------------------

@call("log/state", archive=False)
def log_state(k, ask):
    return logs.state(k.data / "logs")


@call("log/read", archive=False)
def log_read(k, ask):
    return {"text": logs.last(k.data / "logs")}


@call("log/clear", archive=False)
def log_clear(k, ask):
    logs.clear(k.data / "logs")


@files("log")
def log_save(k):
    return File(data=logs.pack(k.data / "logs"), save_as="KinFolio technical log.zip")
