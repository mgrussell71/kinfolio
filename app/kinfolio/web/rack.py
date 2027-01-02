"""Quick tags: the keys 1 to 9, each with a tag. They are kept in local/settings.json."""
import json

from kinfolio.core import edtf
from kinfolio.core.index import RANK
from kinfolio.web import CoreError, call
from kinfolio.web.many import changes_of
from kinfolio.web.people import ITEM_LINKS, named

HOW = {"in": "", "wrote": "wrote it", "about": "about"}


def _shown(k, change) -> dict | None:
    """{"label", "change"} with the name as it is today. None when it is empty, or about somebody or something that is gone."""
    if not isinstance(change, dict):
        return None
    try:
        kind, key, value = change.get("kind"), str(change.get("key") or ""), change.get("value")
        if kind == "date":
            return {"label": edtf.words(value), "change": {"kind": "date", "value": value}} if edtf.valid(value) else None
        if kind not in ITEM_LINKS or not (root := k.root_of(key.partition("/")[0])):
            return None
        role = key.partition("/")[2] or "in"
        words = HOW.get(role, "") if kind == "person" else ""
        return {"label": named(k, root) + (f" ({words})" if words else ""), "change": {"kind": kind, "key": f"{root}/{role}" if kind == "person" else root}}
    except (CoreError, ValueError, TypeError):
        return None


def _rack(k) -> list:
    kept = k.settings.get("rack")
    kept = kept if isinstance(kept, list) else []
    return [_shown(k, kept[n] if n < len(kept) else None) for n in range(9)]


@call("rack/list")
def rack_list(k, ask):
    return {"rack": _rack(k), "ready": isinstance(k.settings.get("rack"), list)}


@call("rack/start")
def rack_start(k, ask):
    """Somebody wants to use them. The first time they are filled in with what was tagged last, and then with whoever and wherever most photos are of."""
    if not isinstance(k.settings.get("rack"), list):
        kinds = f"({','.join('?' * len(ITEM_LINKS))})"
        used = k.a.db.execute(f"SELECT kind, key FROM facts WHERE kind IN {kinds} AND by IS NOT NULL AND no=0 AND length(about)=64 GROUP BY kind, key ORDER BY max(n) DESC LIMIT 40", tuple(ITEM_LINKS)).fetchall()
        most = k.a.db.execute(f"SELECT kind, CASE kind WHEN 'person' THEN subject||'/in' ELSE subject END FROM links WHERE kind IN {kinds} AND rank>=2 GROUP BY kind, subject ORDER BY count(*) DESC LIMIT 40", tuple(ITEM_LINKS)).fetchall()
        rack, seen = [], set()
        for kind, key in [*used, *most]:
            one = _shown(k, {"kind": kind, "key": key})
            if one and one["label"] not in seen and len(rack) < 9:
                seen.add(one["label"])
                rack.append(one["change"])
        k.settings.set(rack=[*rack, *[None] * 9][:9])
    return rack_list(k, ask)


@call("rack/set")
def rack_set(k, ask):
    number, change = ask.get("number"), ask.get("change")
    if type(number) is not int or not 1 <= number <= 9:
        raise CoreError("Choose a key from 1 to 9.")
    if change is not None:
        if not isinstance(change, dict) or change.get("make") or change.get("no") or change.get("kind") not in (*ITEM_LINKS, "date"):
            raise CoreError("A key can hold a person, a place, an event, an album or a date.")
        ask["changes"] = [change]
        good = changes_of(k, ask)[0]
        change = {"kind": "date", "value": good["value"]} if good["kind"] == "date" else {"kind": good["kind"], "key": good["key"]}
    kept = k.settings.get("rack")
    kept = [*(kept if isinstance(kept, list) else []), *[None] * 9][:9]
    kept[number - 1] = change
    k.settings.set(rack=kept)
    return {"rack": _rack(k)}


@call("rack/has")
def rack_has(k, ask):
    """Which of these items have the tag of which key: {"has": {item: [1, 4]}}, for the small numbers on the pictures. At most 500 items; one without any is left out."""
    shas = ask.get("items")
    if not isinstance(shas, list):
        raise CoreError("Choose one or more items.")
    found: dict[str, set] = {}
    those = json.dumps([str(s) for s in shas[:500]])
    for number, one in enumerate(_rack(k), 1):
        if not one:
            continue
        kind, key = one["change"]["kind"], one["change"].get("key", "")
        if kind == "date":
            rows = k.a.db.execute("SELECT sha FROM items WHERE sha IN (SELECT value FROM json_each(?)) AND date=? AND date_status<>'suggested'", (those, one["change"]["value"]))
        else:
            subject, _, role = key.partition("/")
            rows = k.a.db.execute("SELECT i.sha FROM items i JOIN links l ON l.item=i.item WHERE i.sha IN (SELECT value FROM json_each(?)) AND l.kind=? AND l.subject=? AND l.role=? AND l.rank>=?",
                                  (those, kind, subject, role, RANK["probably"]))
        for sha, in rows.fetchall():
            found.setdefault(sha, set()).add(number)
    return {"has": {s: sorted(n) for s, n in found.items()}}
