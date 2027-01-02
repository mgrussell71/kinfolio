"""Dating photos that don't say when: stacks that belong together, and the clues that narrow down the time.

    stacks(a)        photos and films without a date, or with only a guess, together when they lie in one folder and have the same guess
    clues(a, shas)   what is known around them: who is in it and when they lived, look-alikes, the other side of a scan, the rest of the folder

A clue is hard when it can't be otherwise (nobody is in a photo from before they were born), and soft when it only makes a time likely. Only
answers count as clues: a tool's guess never proves another guess.
"""
import json

from kinfolio import chronicle, homes
from kinfolio.core import clues as written
from kinfolio.core import edtf, facts, lookalike, scenes

SHOWS = chronicle.SHOWS
WAITS = f"(i.d0 IS NULL OR i.date_status='suggested') AND i.type IN ('photo','video') AND {SHOWS}"
KNOWN = "i.d0 IS NOT NULL AND i.date_status IN ('confirmed','stated')"
MOST = 5000             # never more than this in one stack; the rest makes the next one
LOOK = 300              # items of a choice that are looked at one by one
TOOLS = {"camera": "the camera", "file-name": "the file name", "folder-name": "the folder name"}


# ---- stacks -----------------------------------------------------------------------------------------------------------------

def stacks(a, limit: int = 20, offset: int = 0) -> dict:
    """{total, waiting, undated, stacks}: `total` counts stacks and `waiting` items, of which `undated` have no date at all. The easiest first: the surest guess, then the most photos. `cover` has IDs."""
    found = a.db.execute(f"""SELECT i.folder, i.d0, i.d1, min(i.date), count(*), max(r.sure), min(r.tool) FROM items i LEFT JOIN review r ON r.about=i.sha AND r.kind='date' AND r.key=''
        WHERE {WAITS} GROUP BY i.folder, i.d0, i.d1 ORDER BY i.d0 IS NULL, max(r.sure) DESC, count(*) DESC, i.folder, i.d0, i.d1""").fetchall()
    answer = []
    for folder, d0, d1, date, _, sure, tool in found[offset:offset + limit]:
        those = [s for s, in a.db.execute(f"SELECT i.sha FROM items i WHERE {WAITS} AND i.folder=? AND i.d0 IS ? AND i.d1 IS ? ORDER BY i.nth, i.item LIMIT ?", (folder, d0, d1, MOST))]
        answer.append({"key": f"{folder}|{date or ''}", "title": "Photos that lay together" if written.says_nothing(folder) else folder.split("/")[-1] or folder, "folder": folder, "count": len(those), "guess": date, "when": edtf.words(date), "sure": sure,
                       "from": source(tool), "cover": those[::max(1, len(those) // 6)][:6], "choice": {"items": those}})
    return {"total": len(found), "waiting": sum(f[4] for f in found), "undated": sum(f[4] for f in found if f[1] is None), "stacks": answer}


def source(tool: str | None) -> str | None:
    """Where a guess comes from, in words."""
    return TOOLS.get(tool.split(" ")[0], tool.split(" ")[0]) if tool else None


# ---- clues -------------------------------------------------------------------------------------------------------------------

def stretch(first: int, last: int) -> str:
    """A stretch of days as a date, with open ends: 19670101 to 19791112 is "1967/1979-11-12"."""
    def begin(d):
        return f"{d // 10000:04}" if d % 10000 == 101 else homes.address("month", d // 100) if d % 100 == 1 else homes.address("day", d)

    def end(d):
        month = homes.address("month", d // 100)
        return f"{d // 10000:04}" if d % 10000 == 1231 else month if d == edtf.span(month)[1] else homes.address("day", d)
    if first <= 0:
        return f"../{end(last)}"
    if last >= 99990000:
        return f"{begin(first)}/.."
    if first == last:
        return homes.address("day", first)
    if first % 100000 == 101 and last == first + 91130:
        return homes.address("decade", first // 100000)
    one, two = begin(first), end(last)
    return one if one == two else f"{one}/{two}"


def between(those: list[dict]) -> tuple[dict | None, bool]:
    """(what all hard clues together leave open, whether they contradict each other)"""
    hard = [c for c in those if not c["soft"]]
    if not hard:
        return None, False
    first, last = max(c["first"] for c in hard), min(c["last"] for c in hard)
    if first > last:
        return None, True
    if first <= 0 and last >= 99990000:
        return None, False
    date = stretch(first, last)
    return {"first": first, "last": last, "date": date, "when": edtf.words(date)}, False


def _on(date: str) -> str:
    """ "in 1967", "on 14 June 1936", "about 1914", "before 1971", "between 1911 and 1913"."""
    words, (one, _, two) = edtf.words(date), date.partition("/")
    if one.strip(".") and two.strip("."):
        return f"between {edtf.words(one)} and {edtf.words(two)}"
    return words if "/" in date or words.startswith(("about", "perhaps")) else f"on {words}" if len(date) >= 10 else f"in {words}"


def _span_words(first: int, last: int) -> str:
    one, two = first // 10000, last // 10000
    return f"from {edtf.words(stretch(first, last))}" if one == two else f"from {one} to {two}"


def _same_scene(a, shas: list[str], limit: int = 2) -> list[str]:
    """Photos with a sure date that look like the same scene as one of these. Nothing is measured here: that is done on Offered groups."""
    if not shas or not a.db.execute("SELECT 1 FROM scenes LIMIT 1").fetchone():
        return []
    near = [s for s, _ in scenes.near(a, shas)]
    known = {s for s, in a.db.execute(f"SELECT i.sha FROM items i WHERE i.sha IN (SELECT value FROM json_each(?)) AND {KNOWN}", (json.dumps(near),))}
    return [s for s in near if s in known][:limit]


def clues(a, shas: list[str]) -> dict:
    """{clues, between, contradict, guesses}: see dating/clues in docs/DESIGN.md."""
    many, mine, those_ = len(shas), json.dumps(shas), set(shas)
    rows = a.db.execute("SELECT i.item, i.sha, i.folder, i.nth, i.pair, i.pair_is, i.type FROM items i WHERE i.sha IN (SELECT value FROM json_each(?)) ORDER BY i.folder, i.nth, i.item", (mine,)).fetchall()
    found: list[dict] = []

    def add(kind, text, first, last, soft=False, **more):
        if (first > 0 or last < 99990000) and not any(c["kind"] == kind and c["text"] == text for c in found):
            found.append({"kind": kind, "text": text, "first": max(0, first), "last": min(last, edtf.LAST), "soft": soft, **more})

    def which(n):
        return "it" if many == 1 else "all of them" if n == many else "one of them" if n == 1 else f"{n} of them"
    inside = "SELECT item FROM items WHERE sha IN (SELECT value FROM json_each(?))"

    # who is in it. A name that is only "probably" right can't prove anything
    people = a.db.execute(f"""SELECT l.subject, e.name, e.data, count(DISTINCT l.item), max(l.rank) FROM links l JOIN entities e ON e.id=l.subject
        WHERE l.kind='person' AND l.role='in' AND l.rank>=2 AND l.item IN ({inside}) GROUP BY l.subject ORDER BY 4 DESC, 2 LIMIT 40""", (mine,)).fetchall()
    for id_, name, data, n, rank in people:
        d, soft = json.loads(data), rank != 5
        there = f"{name} is {'probably ' if soft else ''}in {which(n)}"
        for kind in ("born", "died"):
            date = d.get(kind, {}).get("value")
            if not edtf.valid(date):
                continue
            first, last, _ = edtf.span(date)
            unsure = soft or any(m in date for m in "~?%") or d[kind].get("status") not in (facts.CONFIRMED, facts.STATED)
            if kind == "born" and first > 0:
                add(kind, f"{there}, born {_on(date)}", first, edtf.LAST, unsure, id=id_)
            elif kind == "died" and last < 99990000:
                add(kind, f"{there}, who died {_on(date)}", 0, last, unsure, id=id_)
    names = {p[0]: p[1] for p in people}
    for one, two, how in a.db.execute("""SELECT x.root, y.root, k.how FROM kin k JOIN entities x ON x.id=k.a JOIN entities y ON y.id=k.b WHERE k.link='partner' AND k.status<>'suggested'
            AND x.root IN (SELECT value FROM json_each(?)) AND y.root IN (SELECT value FROM json_each(?))""", (json.dumps(list(names)),) * 2).fetchall():
        value = json.loads(how) if how and how.startswith("{") else {}
        if value.get("kind") == "married" and edtf.valid(value.get("from")) and edtf.span(value["from"])[0] > 0 and one in names and two in names and a.db.execute(
                f"SELECT 1 FROM links l JOIN links m ON m.item=l.item AND m.subject=? AND m.role='in' AND m.rank>=2 WHERE l.subject=? AND l.role='in' AND l.rank>=2 AND l.item IN ({inside}) LIMIT 1", (two, one, mine)).fetchone():
            add("married", f"{names[one]} and {names[two]} are in it together; they married {_on(value['from'])}", edtf.span(value["from"])[0], edtf.LAST, True, id=one)

    # what belongs to it
    for id_, name, date, d0, d1, data in a.db.execute(f"""SELECT e.id, e.name, e.date, e.d0, e.d1, e.data FROM links l JOIN entities e ON e.id=l.subject
            WHERE l.kind='event' AND l.rank>=3 AND l.item IN ({inside}) GROUP BY l.subject LIMIT 20""", (mine,)).fetchall():
        if date and d0 is not None:
            unsure = any(m in date for m in "~?%") or json.loads(data).get("date", {}).get("status") not in (facts.CONFIRMED, facts.STATED)
            add("event", f"“{name}” was {_on(date)}", d0, d1, unsure, id=id_)
        else:
            low, high, k = a.db.execute(f"SELECT min(i.d0), max(i.d1), count(*) FROM items i WHERE i.item IN (SELECT item FROM links WHERE subject=? AND rank>=3) AND {KNOWN} AND {homes.CLOSED} AND i.sha NOT IN (SELECT value FROM json_each(?))", (id_, mine)).fetchone()
            if k:
                add("event", f"{'One other' if k == 1 else f'{k} others'} of “{name}” {'is' if k == 1 else 'are'} {_span_words(low, high)}", low, high, True, id=id_)
    known = lambda sha: a.db.execute(f"SELECT i.date, i.d0, i.d1 FROM items i WHERE i.sha=? AND {KNOWN}", (sha,)).fetchone()  # noqa: E731
    for _, sha, _, _, pair, pair_is, _ in rows[:LOOK]:
        if pair and pair not in those_ and (there := known(pair)):
            add("pair", f"{'The other side of the scan' if pair_is in ('back', 'front') else 'The film that belongs to it' if pair_is == 'live' else 'The photo that belongs to it'} is from {edtf.words(there[0])}", there[1], there[2], sha=pair)
        for other in lookalike.of(a, sha):
            if other["sha"] not in those_ and (there := known(other["sha"])):
                soft = other["alike"] < 0.95
                add("alike", f"Looks {'almost ' if soft else ''}the same as one from {edtf.words(there[0])}", there[1], there[2], soft, sha=other["sha"])

    # what is around it
    by_folder: dict[str, list] = {}
    for r in rows:
        by_folder.setdefault(r[2], []).append(r)
    for folder, those in list(by_folder.items())[:20]:
        low, high, k = a.db.execute(f"SELECT min(i.d0), max(i.d1), count(*) FROM items i WHERE i.folder=? AND {KNOWN} AND {homes.CLOSED} AND i.sha NOT IN (SELECT value FROM json_each(?))", (folder, mine)).fetchone()
        if k:
            add("folder", f"{'One other' if k == 1 else f'{k} others'} in “{folder.split('/')[-1]}” {'is' if k == 1 else 'are'} {_span_words(low, high)}", low, high, True)
        for edge, sign, order, say in ((those[0], "<", "DESC", "before"), (those[-1], ">", "ASC", "after")):
            near = a.db.execute(f"SELECT i.sha, i.name, i.date, i.d0, i.d1, {KNOWN} FROM items i WHERE i.folder=? AND i.nth {sign} ? AND i.type IN ('photo','video') AND {chronicle.SHOWS} ORDER BY i.nth {order} LIMIT 1", (folder, edge[3])).fetchone()
            if near and near[5]:
                add("neighbour", f"The one {say} it in the folder ({near[1]}) is from {edtf.words(near[2])}", near[3], near[4], True, sha=near[0])
    for other in _same_scene(a, [r[1] for r in rows if r[6] == "photo"][:12]):
        there = known(other)
        add("scene", f"Looks like the same scene as one from {edtf.words(there[0])}", there[1], there[2], True, sha=other)

    # what is written: on the back, in the title, in the text. And what tools made of it
    guesses: dict[str, dict] = {}
    for _, sha, _, _, pair, _, _ in rows[:LOOK]:
        for one, where in ((sha, "it"), (pair, "the other side")):
            for kind in ("title", "text", "describe", "note") if one else ():
                said = a.answer(one, kind)
                if said["status"] in (facts.CONFIRMED, facts.STATED, facts.SETTLE) and isinstance(said["value"], str) and (date := written.in_text(said["value"][:5000])):
                    first, last, _ = edtf.span(date[0])
                    add("written", f"The {'description' if kind == 'describe' else kind} of {where} mentions {edtf.words(date[0][:10])}", first, last, True, sha=one)
        now = a.answer(sha, "date")
        for g in ([now] if now["status"] == facts.SUGGESTED else []) + now["suggestions"]:
            if g.get("tool") and edtf.valid(g["value"]):
                one = guesses.setdefault(g["value"], {"date": g["value"], "when": edtf.words(g["value"]), "sure": 0, "from": source(g["tool"]), "count": 0})
                one["count"] += 1
                if (g.get("sure") or 1) > one["sure"]:
                    one.update({"sure": g.get("sure") or 1, "from": source(g["tool"])})
    left, contradict = between(found)
    found.sort(key=lambda c: c["soft"])
    return {"clues": found[:60], "between": left, "contradict": contradict, "guesses": sorted(guesses.values(), key=lambda g: (-g["sure"], -g["count"], g["date"]))[:12]}
