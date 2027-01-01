"""One photo, video or document: everything known, and saying more."""
from kinfolio.core import edtf, enhance, faces, groups, ids, lookalike, scenes, search
from kinfolio.web import CoreError, call, when
from kinfolio.web.people import DATES, ITEM_LINKS, brand_new, change, learn, named, newcomer, rows, shown, subject, tell, text_of

SHOW = ("sha", "type", "name", "folder", "size", "width", "height", "seconds", "pages", "camera", "added", "turn", "lat", "lon", "settle", "review", "pair", "pair_is")
TEXTS = ("title", "date", "note", "describe")                                     # one answer each
ANSWERS = (*TEXTS, "text", "story", "position", "turn", "who", *ITEM_LINKS)        # what can be confirmed, refused and settled
ROLES = ("in", "wrote", "about")


def there(k, sha: str) -> dict:
    row = k.a.item(sha) if isinstance(sha, str) else None
    if not row:
        raise CoreError("That item is not in this archive.")
    return row


def links_of(k, sha: str) -> list[dict]:
    """The people, places, events and albums of an item, with what each person is to you and how old they were."""
    links, year = search.links(k.a, sha), edtf.year(there(k, sha)["date"])
    for link in links:
        if link["kind"] == "person":
            relation, b = k.relation(link["id"]), edtf.year(k.tree().people.get(link["id"], {}).get("born"))
            link["word"] = "you" if link["id"] == k.me else relation["word"] if relation else None
            link["age"] = year - b if b and year and year >= b else None
    return links


@call("item/get")
def get(k, ask):
    row = there(k, ask.need("sha"))
    sha, about = row["sha"], k.a.about(row["sha"])
    return {**{n: row[n] for n in SHOW}, "when": edtf.words(row["date"]), "year": edtf.year(row["date"]), "there": k.a.original(sha) is not None,
            "title": shown(about.get("title")), "date": shown(about.get("date"), date=True), "note": shown(about.get("note")), "describe": shown(about.get("describe")),
            "text": shown(about.get("text", {}).get("")),
            "stories": [{"key": key, **s} for key, one in about.get("story", {}).items() if (s := shown(one))], "links": links_of(k, sha), "faces": faces.of(k.a, sha),
            "better": [{"key": e["key"], "steps": e["steps"], "by": e["by"], "at": e["at"]} for e in enhance.of(k.a, sha)], "alike": len(lookalike.of(k.a, sha))}


# ---- saying, confirming, settling --------------------------------------------------------------------------------------

@call("item/say")
def say(k, ask):
    sha, kind, value = there(k, ask.need("sha"))["sha"], ask.need("kind"), ask.get("value")
    if kind not in TEXTS:
        raise CoreError(f"KinFolio can't keep {kind} this way.")
    if value is not None and not isinstance(value, str):
        raise CoreError("That is not a text.")
    if kind == "date" and value and value.strip():
        value = when(value)
    elif kind == "title" and value:
        value = " ".join(value.split())
    if not value or not value.strip():
        return {"answer": tell(k, sha, kind, None), "batch": None}
    label = f"{LABEL.get(kind) or kind.capitalize()}: {edtf.words(value) if kind in DATES else value.strip()[:60]}"
    batch = change(k, [{"about": sha, "kind": kind, "value": value.strip(), "replace": bool(ask.get("replace"))}], label)["batch"]     # one step, so that it can be undone
    return {"answer": shown(k.a.answer(sha, kind), date=kind in DATES), "batch": batch}


def _which(k, ask) -> tuple[str, str, str]:
    """(item, kind, key) of the answer that is meant. A link may stand under the ID of someone who was joined with the one that is shown."""
    sha, kind, key = there(k, ask.need("sha"))["sha"], ask.need("kind"), ask.get("key") or ""
    if kind not in ANSWERS:
        raise CoreError(f"KinFolio can't answer {kind} this way.")
    if kind in (*ITEM_LINKS, "story", "who") and not (isinstance(key, str) and key):
        raise CoreError("Something is missing: key.")
    return sha, kind, key


def _now(k, sha: str, kind: str, key: str) -> dict:
    """{"answer"}, and the links as well when they may have changed."""
    if kind == "who":
        learn(k)
    answer = shown(k.a.answer(sha, kind, key), date=kind in DATES)
    return {"answer": answer, **({"links": links_of(k, sha)} if kind in ("who", *ITEM_LINKS) else {})}


@call("item/confirm")
def confirm(k, ask):
    sha, kind, key = _which(k, ask)
    if kind in ITEM_LINKS and k.a.answer(sha, kind, key)["value"] is None:
        subject_, _, role = key.partition("/")
        if not any(link["kind"] == kind and link["id"] == subject_ and link["role"] == role for link in search.links(k.a, sha)):
            raise CoreError("There is nothing to confirm.")
        change(k, [{"about": sha, "kind": kind, "key": key, "value": True}], "Confirmed")   # seen through a face, or under a joined ID
    else:
        k.a.confirm(sha, kind, key, by=k.by)
    return _now(k, sha, kind, key)


@call("item/reject")
def reject(k, ask):
    sha, kind, key = _which(k, ask)
    if kind in ITEM_LINKS:
        take_off(k, sha, kind, *key.partition("/")[::2])
    else:
        k.a.reject(sha, kind, key, by=k.by)
    return _now(k, sha, kind, key)


@call("item/settle")
def settle(k, ask):
    sha, kind, key = _which(k, ask)
    k.a.settle(sha, kind, True if kind in ITEM_LINKS else ask.need("value"), key, by=k.by, no=bool(ask.get("no")))
    return _now(k, sha, kind, key)


@call("item/story")
def story(k, ask):
    """A new story, or a correction of one: the person sees what they correct, so it takes its place. The older words stay in the history."""
    sha, key, text = there(k, ask.need("sha"))["sha"], ask.get("key") or "", ask.get("text") or ""
    if not isinstance(text, str) or not isinstance(key, str):
        raise CoreError("That is not a text.")
    if key and k.a.answer(sha, "story", key)["value"] is None:
        raise CoreError("That story is not there any more.")
    if not text.strip():
        if not key:
            raise CoreError("Write the story first.")
        k.a.say(sha, "story", k.a.answer(sha, "story", key)["value"], key=key, by=k.by, no=True, replace=True)
        return {"key": key, "answer": None}
    key = key or f"s-{ids.fact()}"
    k.a.say(sha, "story", text.strip(), key=key, by=k.by, replace=True)
    return {"key": key, "answer": shown(k.a.answer(sha, "story", key))}


# ---- people, places, events and albums of an item -----------------------------------------------------------------------

@call("item/link")
def link(k, ask):
    """Tag it with someone or something that is there already, or with a new one by its name: both in one step, with one undo."""
    sha, kind, role = there(k, ask.need("sha"))["sha"], ask.need("kind"), ask.get("role") or "in"
    if kind not in ITEM_LINKS:
        raise CoreError("Choose a person, place, event or album.")
    if kind == "person" and role not in ROLES:
        raise CoreError("Choose in it, wrote it, or about them.")
    if ask.get("id"):
        id_, picks = subject(k, ask["id"], kind), []
    elif name := text_of(ask, "name"):
        id_, picks = newcomer(k, ask) if kind == "person" else brand_new(kind, name)
    else:
        raise CoreError("Choose who or what, or type a name.")
    done = change(k, [*picks, {"about": sha, "kind": kind, "key": f"{id_}/{role}" if kind == "person" else id_, "value": True}], f"Tagged with {named(k, id_) or text_of(ask, 'name')}")
    return {"links": links_of(k, sha), "id": id_, "batch": done["batch"]}


def take_off(k, sha: str, kind: str, id_: str, role: str = "") -> dict:
    """Not this one after all. A person who is seen through a named face is not that face either, or the picture would still say so."""
    id_ = subject(k, id_, kind)
    picks = [{"about": sha, "kind": kind, "key": f"{id_}/{link['role']}" if kind == "person" else id_, "value": True, "no": True}
             for link in search.links(k.a, sha) if link["kind"] == kind and link["id"] == id_ and (not role or link["role"] == role)]
    if not picks:
        raise CoreError("That is not linked to this item.")
    if kind == "person" and role in ("", "in"):
        for face in faces.of(k.a, sha):
            if face["who"] == id_:      # it may have been named with the ID of someone who was joined with this one
                picks.append({"about": sha, "kind": "who", "key": face["face"], "value": k.a.answer(sha, "who", face["face"])["value"], "no": True})
    done = change(k, picks, f"Not {named(k, id_)}")
    if any(p["kind"] == "who" for p in picks):
        learn(k)
    return done


@call("item/unlink")
def unlink(k, ask):
    sha, kind = there(k, ask.need("sha"))["sha"], ask.need("kind")
    if kind not in ITEM_LINKS:
        raise CoreError("Choose a person, place, event or album.")
    done = take_off(k, sha, kind, ask.need("id"), ask.get("role") or "")
    return {"links": links_of(k, sha), "batch": done["batch"]}


# ---- what else belongs to it --------------------------------------------------------------------------------------------

NEAR = 24


@call("item/near")
def near(k, ask):
    row = there(k, ask.need("sha"))
    sha, around = row["sha"], groups.around(k.a, row["sha"])
    if sha in around:       # on a busy day: those nearest in time
        at = around.index(sha)
        around = around[max(0, min(at - NEAR // 2, len(around) - NEAR - 1)):][:NEAR + 1]
    alike = [o["sha"] for o in lookalike.of(k.a, sha)][:NEAR]
    known = {sha, row["pair"], *alike}
    similar = [o["sha"] for o in scenes.similar(k.a, sha, sure=True) if o["sha"] not in known]
    return {"around": rows(k, [s for s in around if s not in known]), "alike": rows(k, alike), "similar": rows(k, similar), "pair": next(iter(rows(k, [row["pair"]])), None) if row["pair"] else None}


# ---- the history, in plain words ------------------------------------------------------------------------------------------

LABEL = {"title": "Title", "date": "Date", "note": "Note", "describe": "Description", "text": "Text", "story": "Story"}
FIXED = ("item", "found", "searched", "enhanced", "pair")        # what KinFolio itself wrote down about the file: without it the item would be gone, or damaged
AS_ROLE = {"in": "In it", "wrote": "Written by", "about": "About"}
PAIR = {"back": "The back of this photo is another item", "front": "This is the back of a photo", "live": "A few seconds of video belong to it", "still": "It belongs to a photo"}


def says(k, kind: str, key: str, value, about: str = "") -> str:
    """A fact in plain words. For the history and the page with questions."""
    who = lambda id_: named(k, k.root_of(id_) or id_) or "someone"  # noqa: E731
    if kind in ITEM_LINKS and key:
        id_, _, role = key.partition("/")
        return f"{AS_ROLE.get(role, 'Person')}: {who(id_)}" if kind == "person" else f"{'Album' if kind == 'group' else kind.capitalize()}: {who(id_)}"
    if kind == "place" and isinstance(value, str):        # where an event was
        return f"Place: {who(value)}"
    if kind in DATES and edtf.valid(value):
        return f"{ {'date': 'Date', 'born': 'Born', 'died': 'Died'}[kind]}: {edtf.words(value)}"
    if kind == "who":
        return "A face: someone we don't know" if value == "stranger" else f"A face: {who(value)}"
    if kind in ("same", "parent"):
        return f"The same as {who(value)}" if kind == "same" else f"Parent: {who(key)}{'' if value == 'birth' else f' ({value})'}"
    if kind == "partner":
        link_ = value if isinstance(value, dict) else {"kind": value}
        since = f", {edtf.words(link_['from'])}" if edtf.valid(link_.get("from")) else ""
        return f"{'Married to' if link_.get('kind') == 'married' else 'Divorced from' if link_.get('kind') == 'divorced' else 'Together with'} {who(key)}{since}{', ' + str(link_['ended']) if link_.get('ended') else ''}"
    if kind == "position" and isinstance(value, dict):
        return f"Position: {value.get('lat')}, {value.get('lon')}" + (f", within {round(value['radius'])} m" if value.get("radius") else "")
    if kind == "turn":
        return "Shown as it was scanned or taken" if value == 0 else f"Turned {value} degrees"
    if kind == "sex":
        return {"F": "Female", "M": "Male"}.get(value, "Female or male")
    if kind == "is":
        return "It is in this archive"
    value = value if isinstance(value, dict) else {"": value}
    if kind == "item":
        return f"Added as {value.get('name')}, from {value.get('folder')}"
    if kind == "found":
        return f"Also found as {value.get('name')}, in {value.get('folder')}"
    if kind == "face":
        return "A face in the picture" if value.get("at") is None else f"A face at {value['at']:g} seconds"
    if kind == "pair":
        return PAIR.get(value.get(""), "It belongs with another item")
    if kind == "enhanced":
        return "An enhanced version"
    if kind == "searched":
        n = value.get("faces", value.get("found"))
        return f"Looked for faces: {n} found" if key.startswith("faces/") else "The family tree was brought in" if key == "gedcom" else f"Read by {key}"
    text = str(value.get("", "")).strip()
    label = LABEL.get(kind) or {"also": "Also called", "born_place": "Born in", "died_place": "Died in", "family_name": "Family name", "given": "First names"}.get(kind) or kind.replace("_", " ").capitalize()
    return f"{label}: {text[:200]}{' ...' if len(text) > 200 else ''}"


@call("item/history")
def history(k, ask):
    """Who said what, the newest first. `back`: whether a person can take it back."""
    sha = there(k, ask.need("sha"))["sha"]
    taken = {f["id"]: f["takes_back"] for f in k.a.index.facts_of(sha) if f["kind"] == "take-back"}
    those = k.a.history(sha)
    words = {f["id"]: ("Not so: " if f.get("no") else "") + says(k, f["kind"], f["key"], f.get("value"), sha) for f in those if f["kind"] != "take-back"}
    found = []
    for f in reversed(those):
        text = words.get(f["id"]) or "Taken back: " + "; ".join(words.get(t, "an answer") for t in taken.get(f["id"], ())[:3])
        found.append({"id": f["id"], "kind": f["kind"], "key": f["key"], "says": text, "by": f.get("by"), "tool": f.get("tool"), "sure": f.get("sure"), "at": f.get("at"), "note": f.get("note"),
                      "state": f["state"], "batch": f["batch"], "back": f["state"] != "taken back" and f["kind"] not in FIXED})
    return {"facts": found}


@call("item/take-back")
def take_back(k, ask):
    sha, fact = there(k, ask.need("sha"))["sha"], ask.need("fact")
    one = next((f for f in k.a.history(sha) if f["id"] == fact), None)
    if not one:
        raise CoreError("That isn't in the history of this item.")
    if one["kind"] in FIXED:
        raise CoreError("That is about the file itself, so it can't be taken back.")
    if one["state"] == "taken back":
        raise CoreError("That was already taken back.")
    k.a.take_back(sha, [fact], by=k.by)
    if one["kind"] in ("who", "face"):
        learn(k)
