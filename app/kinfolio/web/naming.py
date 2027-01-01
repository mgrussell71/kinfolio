"""Naming faces: groups of look-alike faces with guesses, the suggested faces of one person, and drawing a box."""
from kinfolio.core import edtf, facts, faces
from kinfolio.web import CoreError, call
from kinfolio.web.items import there
from kinfolio.web.people import YEAR, card, change, learn, named, newcomer, page_of, slowly, subject, text_of

STRANGER = "someone we don't know"
MOST = 60       # faces of one group or person at a time
OFFERED = "f.who<>'stranger' AND f.status IN ('probably','suggested')"


def waiting(k) -> int:
    """Photos and videos that nobody looked for faces in yet."""
    return k.a.db.execute("SELECT count(*) FROM items WHERE type IN ('photo','video') AND instr(coalesce(searched,''), '|' || ? || '|')=0", (faces.OpenCVModel.name,)).fetchone()[0]


def unnamed(k) -> list[list[dict]]:
    """Every face without a name: those that look alike together, the largest group first, and then each face that is like no other."""
    def make():
        groups = faces.groups(k.a)
        those = {(f["sha"], f["face"]) for g in groups for f in g}
        single = k.a.db.execute("SELECT i.sha, f.face FROM faces f JOIN items i ON i.item=f.item WHERE f.who IS NULL ORDER BY f.h * coalesce(f.score, 0.5) DESC, f.item, f.face").fetchall()
        return groups + [[{"sha": s, "face": f}] for s, f in single if (s, f) not in those]
    return slowly(k, "faces without a name", make)


@call("faces/state")
def state(k, ask):
    one = lambda where: k.a.db.execute(f"SELECT count(*) FROM faces f WHERE {where}").fetchone()[0]  # noqa: E731
    return {"available": faces.available(), "unnamed": one("f.who IS NULL"), "groups": len(unnamed(k)), "suggested": one(OFFERED), "waiting": waiting(k)}


def _dates(k, those: list[dict]) -> dict[tuple, dict]:
    """{(sha, face): {"when", "year"}} for these faces."""
    shas = list({f["sha"] for f in those})
    found = {}
    for start in range(0, len(shas), 500):
        part = shas[start:start + 500]
        found.update(k.a.db.execute(f"SELECT sha, date FROM items WHERE sha IN ({','.join('?' * len(part))})", part))
    return {(f["sha"], f["face"]): {"when": edtf.words(d := found.get(f["sha"])), "year": edtf.year(d)} for f in those}


@call("faces/groups")
def groups(k, ask):
    limit, offset = page_of(ask, 10, 50)
    whole = unnamed(k)
    found = []
    for those in whole[offset:offset + limit]:
        dates = _dates(k, those)
        years = sorted(d["year"] for d in dates.values() if d["year"])
        guesses = faces.guesses(k.a, those[:MOST], slowly(k, "known faces", lambda: faces.known(k.a)))
        found.append({"key": f"{those[0]['sha']}/{those[0]['face']}", "count": len(those), "faces": [{**f, **dates[(f["sha"], f["face"])]} for f in those[:MOST]],
                      "years": "" if not years else str(years[0]) if years[0] == years[-1] else f"{years[0]} to {years[-1]}",
                      "guesses": [{**card(k, g["person"]), "sure": g["sure"]} for g in guesses if g["person"] in k.tree().people]})
    return {"groups": found, "total": len(whole)}


@call("faces/suggested")
def suggested(k, ask):
    """Is this Ida? The faces that a tool thinks are somebody, the surest first, beside faces that people confirmed. limit and offset count faces for one person, and people without one."""
    limit, offset = page_of(ask, MOST if ask.get("person") else 12, 200)
    db = k.a.db
    if ask.get("person"):
        person = subject(k, ask["person"], "person")
        people = db.execute(f"SELECT f.who, count(*) FROM faces f WHERE f.who=? AND {OFFERED} GROUP BY f.who", (person,)).fetchall() or [(person, 0)]      # also when nothing waits: the page shows whom it is about
        total, part = 1, (limit, offset)
    else:
        total = db.execute(f"SELECT count(DISTINCT f.who) FROM faces f WHERE {OFFERED}").fetchone()[0]
        people = db.execute(f"SELECT f.who, count(*) n FROM faces f WHERE {OFFERED} GROUP BY f.who ORDER BY n DESC, f.who LIMIT ? OFFSET ?", (limit, offset)).fetchall()
        part = (MOST, 0)
    found = []
    for who, count in people:
        those = db.execute(f"""SELECT i.sha, f.face, f.sure, f.status, i.date FROM faces f JOIN items i ON i.item=f.item WHERE f.who=? AND {OFFERED}
                               ORDER BY f.sure DESC, f.item, f.face LIMIT ? OFFSET ?""", (who, *part)).fetchall()
        known = db.execute(f"""SELECT i.sha, f.face, CASE WHEN i.d0 IS NULL THEN NULL ELSE {YEAR} END FROM faces f JOIN items i ON i.item=f.item WHERE f.who=? AND f.status='confirmed'
                               ORDER BY f.at IS NOT NULL, f.h * coalesce(f.score, 0.5) DESC, f.face LIMIT 3""", (who,)).fetchall()
        if who in k.tree().people:
            found.append({"person": card(k, who), "count": count, "faces": [{"sha": s, "face": f, "sure": q, "status": st, "when": edtf.words(d), "year": edtf.year(d)} for s, f, q, st, d in those],
                          "known": [{"sha": s, "face": f, "year": y} for s, f, y in known]})
    return {"people": found, "total": total}


# ---- saying who it is ----------------------------------------------------------------------------------------------------

def _those(k, given) -> list[dict]:
    """The faces that the page means. They must be there: a fact about a face that doesn't exist would never be seen again."""
    if not isinstance(given, list) or not all(isinstance(f, dict) and isinstance(f.get("sha"), str) and isinstance(f.get("face"), str) for f in given):
        raise CoreError("Choose one or more faces.")
    those = [{"sha": f["sha"], "face": f["face"]} for f in given]
    for f in those:
        if not k.a.db.execute("SELECT 1 FROM items i JOIN faces f ON f.item=i.item WHERE i.sha=? AND f.face=?", (f["sha"], f["face"])).fetchone():
            raise CoreError("One of these faces is not there any more. Look at the page again.")
    return those


def _person(k, ask) -> tuple[str, list[dict]]:
    """(who, picks that make a new person): an ID, "stranger", or a new one by name."""
    if ask.get("person") == "stranger":
        return "stranger", []
    if ask.get("person"):
        return subject(k, ask["person"], "person"), []
    if text_of(ask, "name"):
        return newcomer(k, ask)
    raise CoreError("Choose who it is, or type a name.")


def _again(k, sha: str, person: str) -> list[dict]:
    """Someone said that this person is not in the photo. Naming their face says that they are."""
    key = f"{person}/in"
    return [{"about": sha, "kind": "person", "key": key, "value": True}] if person != "stranger" and k.a.answer(sha, "person", key)["status"] == facts.NO else []


@call("faces/name")
def name(k, ask):
    those = _those(k, ask.need("faces"))
    person, picks = _person(k, ask)
    who = STRANGER if person == "stranger" else named(k, person) or text_of(ask, "name")
    picks += [{"about": f["sha"], "kind": "who", "key": f["face"], "value": person} for f in those]
    picks += [p for sha in {f["sha"] for f in those} for p in _again(k, sha, person)]
    done = change(k, picks, f"{len(those)} {'face' if len(those) == 1 else 'faces'}: {who}")
    learn(k)
    return {**done, "person": None if person == "stranger" else card(k, person)}


@call("faces/refuse")
def refuse(k, ask):
    those, person = _those(k, ask.need("faces")), subject(k, ask.need("person"), "person")
    picks = []
    for f in those:     # it may have been suggested under the ID of someone who was joined with this one
        now = k.a.answer(f["sha"], "who", f["face"])["value"]
        picks.append({"about": f["sha"], "kind": "who", "key": f["face"], "value": now if now and now != "stranger" and k.root_of(now) == person else person, "no": True})
    done = change(k, picks, f"Not {named(k, person)}")
    learn(k)
    return done


@call("faces/none")
def none(k, ask):
    face = _those(k, [{"sha": ask.need("sha"), "face": ask.need("face")}])[0]
    done = change(k, [{"about": face["sha"], "kind": "face", "key": face["face"], "no": True, "replace": True}], "Not a face")    # also when somebody else drew it: nobody could settle that
    learn(k)
    return {"batch": done["batch"]}


@call("faces/mark")
def mark(k, ask):
    """A box drawn by hand, in parts (0 to 1) of the picture as it is shown. With a person or a name it is named at once."""
    row, box, at = there(k, ask.need("sha")), ask.need("box"), ask.get("at")
    number = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)  # noqa: E731
    if row["type"] not in ("photo", "video", "document"):
        raise CoreError("There is no picture to draw on.")
    if not isinstance(box, list) or not all(number(b) for b in box):
        raise CoreError("That box is outside the picture.")
    if row["type"] == "video":
        at = at if number(at) and at >= 0 else 0
    person, picks = _person(k, ask) if ask.get("person") or ask.get("name") else ("", [])
    who = STRANGER if person == "stranger" else named(k, person) or text_of(ask, "name")
    sha, by = row["sha"], k.by
    face = faces.mark(k.a, sha, box, by=by, at=at if row["type"] == "video" else None)
    face = k.a._standing(sha).faces.get(face, face)     # around a face that is known already, it is that face
    if person:
        change(k, [*picks, {"about": sha, "kind": "who", "key": face, "value": person}, *_again(k, sha, person)], f"1 face: {who}")
        learn(k)
    return {"face": face, "faces": faces.of(k.a, sha)}


@call("faces/search")
def search(k, ask):
    if not faces.available():
        raise CoreError("The face models are not on this drive (tools/models). Faces can still be marked by hand.")
    return k.jobs.add("Looking for faces", faces.search, k.a, kind="faces", page="#faces", doing="looking for faces", once=True)
