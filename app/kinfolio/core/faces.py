"""Faces: finding them, putting the same ones together, suggesting names, and learning from every yes and no.

YuNet finds faces and SFace turns each into 128 numbers; both run on this PC. The numbers are kept with the face (one byte each), so no
copy has to do the work again. How alike two faces are is a number up to 1. The limits are those the first KinFolio used:
"""
from __future__ import annotations

import base64
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kinfolio.core import bulk, edtf, facts, ids, paths, picture, safe, video
from kinfolio.core.jobs import quiet
from kinfolio.core.later import PartMissing, cv2, np
from kinfolio.core.paths import CoreError

SUGGEST, SURE, MARGIN, GROUP = 0.40, 0.55, 0.10, 0.50
LONGEST, PER_PERSON, BLOCK = 1600, 80, 500
YUNET, SFACE = "face_detection_yunet_2023mar.onnx", "face_recognition_sface_2021dec.onnx"


class OpenCVModel:
    """The real model. Give another object with the same name, find() and numbers() to search() to try a newer one."""

    name = "faces/yunet-2023mar+sface-2021dec"

    def __init__(self, least: float = 0.8):
        for file in (YUNET, SFACE):
            if not paths.model(file).exists():
                raise CoreError("The face models are not on this drive (tools/models). Faces can still be marked by hand.")
        try:
            cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)
        except AttributeError:
            pass
        self.finder = cv2.FaceDetectorYN.create(str(paths.model(YUNET)), "", (320, 320), least, 0.3, 5000)
        self.matcher = cv2.FaceRecognizerSF.create(str(paths.model(SFACE)), "")

    def find(self, rgb: np.ndarray) -> list[dict]:
        """[{box: [x, y, w, h] in pixels, score, raw}]"""
        height, width = rgb.shape[:2]
        self.finder.setInputSize((width, height))
        _, rows = self.finder.detect(rgb[:, :, ::-1].copy())
        found = []
        for row in rows if rows is not None else ():
            x0, y0, x1, y1 = max(0.0, float(row[0])), max(0.0, float(row[1])), min(width, float(row[0] + row[2])), min(height, float(row[1] + row[3]))
            if x1 - x0 >= 12 and y1 - y0 >= 12:
                found.append({"box": [x0, y0, x1 - x0, y1 - y0], "score": float(row[14]), "raw": row})
        return found

    def numbers(self, rgb: np.ndarray, face: dict) -> np.ndarray:
        vector = self.matcher.feature(self.matcher.alignCrop(rgb[:, :, ::-1].copy(), face["raw"])).astype(np.float32).ravel()
        return vector / (np.linalg.norm(vector) or 1.0)


def available() -> bool:
    return paths.model(YUNET).exists() and paths.model(SFACE).exists()


def pack(vector: np.ndarray) -> str:
    return base64.b64encode(np.round(vector * 127 / max(1e-6, float(np.abs(vector).max()))).astype(np.int8).tobytes()).decode()


def unpack(blobs: list[bytes]) -> np.ndarray:
    v = np.frombuffer(b"".join(blobs), dtype=np.int8).reshape(len(blobs), -1).astype(np.float32)
    return v / np.maximum(1e-6, np.linalg.norm(v, axis=1, keepdims=True))


# ---- finding ------------------------------------------------------------------------------------------------------------------

def look_at(model, rgb: np.ndarray, sha: str, at: float | None = None) -> list[dict]:
    height, width = rgb.shape[:2]
    found = []
    for face in model.find(rgb):
        x, y, w, h = face["box"]
        box = [round(x / width, 4), round(y / height, 4), round(w / width, 4), round(h / height, 4)]
        value = {"box": box, "score": round(face["score"], 3), "v": pack(model.numbers(rgb, face))}
        if at is not None:
            value["at"] = round(at, 1)
        found.append({"id": ids.derived("f", sha, model.name, *(round(b, 2) for b in box), "" if at is None else round(at, 1)), "value": value})
    return found


def _in_photo(model, a, sha: str, turn: int) -> list[dict]:
    path = a.viewing(sha) or a.original(sha)
    if not path:
        raise OSError("there is no picture to look at")
    image, _ = picture.load(path)
    if max(image.size) > LONGEST:
        image.thumbnail((LONGEST, LONGEST))
    found = look_at(model, np.asarray(image), sha)
    for face in found:  # boxes are kept for the picture before a person turned it
        face["value"]["box"] = [round(b, 4) for b in picture.turn_box(face["value"]["box"], (360 - turn) % 360)]
    return found


def _in_video(model, a, sha: str) -> list[dict]:
    """The same person is seen in many frames: the clearest view of each is kept, with its second."""
    best: list[tuple[np.ndarray, dict]] = []
    for at, rgb in video.frames(a.original(sha)):
        for face in look_at(model, rgb, sha, at):
            v = unpack([base64.b64decode(face["value"]["v"])])[0]
            same = next((i for i, (w, _) in enumerate(best) if float(v @ w) >= GROUP), None)
            if same is None:
                best.append((v, face))
            elif face["value"]["score"] * face["value"]["box"][3] > best[same][1]["value"]["score"] * best[same][1]["value"]["box"][3]:
                best[same] = (v, face)
    return [f for _, f in best[:40]]


def search(job, a, shas: list[str] | None = None, model=OpenCVModel, workers: int = 4) -> dict:
    """Look for faces in every photo and video that this model hasn't seen yet, then suggest names. It can be stopped and started again."""
    job = job or quiet()
    first = model()
    where = "" if shas is None else "AND sha IN (SELECT value FROM json_each(?))"
    todo = a.db.execute(f"SELECT sha, type, turn FROM items WHERE type IN ('photo','video') AND instr(coalesce(searched,''), '|' || ? || '|')=0 {where} ORDER BY type, item", (first.name, *(() if shas is None else (json.dumps(list(shas)),)))).fetchall()
    job.say("Looking for faces", 0, len(todo))
    local, spare, lock = threading.local(), [first], threading.Lock()

    def one(row):
        if job.stopped():
            return row, None, ""
        if not hasattr(local, "model"):
            with lock:
                local.model = spare.pop() if spare else None
            local.model = local.model or model()
        sha, type_, turn = row
        try:
            return row, _in_photo(local.model, a, sha, turn or 0) if type_ == "photo" else _in_video(local.model, a, sha), ""
        except PartMissing:     # nothing is wrong with the picture: it must be looked at another time
            raise
        except Exception as problem:  # noqa: BLE001  one picture that can't be read doesn't stop the others
            return row, [], safe.why(problem)
    count = 0
    with ThreadPoolExecutor(max(1, min(workers, len(todo) or 1)), "kinfolio-faces") as pool:
        for start in range(0, len(todo), 64):
            new = []
            for (sha, _, _), found, problem in pool.map(one, todo[start:start + 64]):
                if found is None:
                    continue
                count += len(found)
                new += [{"about": sha, "kind": "face", "key": f["id"], "value": f["value"], "sure": None} for f in found]
                new.append({"about": sha, "kind": "searched", "key": first.name, "value": {"faces": len(found), **({"problem": problem} if problem else {})}, "sure": None})
                job.step()
            a.suggest_many(new, tool=first.name)
            safe.step("faces")
            job.check()
    return {"items": len(todo), "faces": count, "suggested": suggest(a, job)}


# ---- names ---------------------------------------------------------------------------------------------------------------------------

COPY = 0.95      # two named faces this alike come from one picture and its copy: they count as one
UNBACKED = 0.8   # as sure as it gets while only one named face agrees


def _sure(alike: float, margin: float) -> float:
    """How sure a name is: 0.5 at the lowest limit, 0.9 where it may show as "probably", and never quite 1."""
    sure = float(np.interp(alike, [SUGGEST, SURE, 0.75], [0.5, 0.9, 0.98]))
    return round(sure if margin >= MARGIN else min(sure, 0.8), 2)


def _named(a) -> dict[tuple, dict[str, list[bytes]]]:
    """The faces that people named: {(model, length): {person: [numbers]}}. The numbers of two models can't be compared, so each has its own."""
    known: dict[tuple, dict[str, list[bytes]]] = {}
    for model, long_, who, vector in a.db.execute("SELECT model, length(vector), who, vector FROM faces WHERE status='confirmed' AND who<>'stranger' AND vector IS NOT NULL ORDER BY score DESC, face"):
        those = known.setdefault((model, long_), {}).setdefault(who, [])
        if len(those) < PER_PERSON:
            those.append(vector)
    return known


def _lives(a) -> dict[str, tuple[int, int]]:
    """{person: (first day, last day)} between which they can be in a photo."""
    life = {}
    for person, data in a.db.execute("SELECT id, data FROM entities WHERE type='person'"):
        d = json.loads(data)
        born, died = d.get("born", {}).get("value"), d.get("died", {}).get("value")
        life[person] = (edtf.span(born)[0] if edtf.valid(born) else 0, edtf.span(died)[1] + 10000 if edtf.valid(died) else 99999999)
    return life


def suggest(a, job=None) -> int:
    """Suggest a name for every face nobody has answered yet, from the faces that people confirmed. Returns how many changed.

    Nobody is suggested in a photo from before they were born, nor long after they died.
    """
    job = job or quiet()
    job.say("Comparing faces with the people you named")
    known = _named(a)
    rows: dict[tuple, list] = {}
    for model, long_, *row in a.db.execute("""SELECT f.model, length(f.vector), i.sha, f.face, f.vector, f.who, f.sure, f.refused, i.d0, i.d1 FROM faces f JOIN items i ON i.item=f.item
                           WHERE f.vector IS NOT NULL AND (f.status IS NULL OR f.status IN ('probably','suggested'))"""):
        rows.setdefault((model, long_), []).append(row)
    life = _lives(a)
    offers, withdraw = [], []
    for model, those in rows.items():
        _compare(job, known.get(model, {}), those, life, offers, withdraw)
    gone = []
    for sha, face in withdraw:
        those = [f["id"] for f in a._standing(sha).get(("who", face), []) if facts.is_tool(f)]
        if those:
            gone.append({"about": sha, "kind": "take-back", "value": True, "takes_back": those, "tool": "faces/match"})
    a.write(gone)
    return a.suggest_many(offers, tool="faces/match") + len(gone)


def _apart(vectors: np.ndarray) -> np.ndarray:
    """Which of somebody's named faces are really different pictures: a scan and its copy say the same thing twice. Of those that are the same, the first counts."""
    again = np.zeros(len(vectors), bool)
    for start in range(0, len(vectors), BLOCK):
        again[start:start + BLOCK] = np.tril(vectors[start:start + BLOCK] @ vectors.T >= COPY, start - 1).any(axis=1)
    return np.flatnonzero(~again)


def _compare(job, known: dict, rows: list, life: dict, offers: list, withdraw: list) -> None:
    """The faces of one model with the people it knows: adds to offers and withdraw."""
    order = sorted(known)
    if order:
        vectors = unpack([v for p in order for v in known[p]])
        starts = np.cumsum([0] + [len(known[p]) for p in order[:-1]])
        apart = [_apart(vectors[s:s + len(known[p])]) for s, p in zip(starts, order)]
    for start in range(0, len(rows), BLOCK):
        job.check()
        block = rows[start:start + BLOCK]
        if order:
            alike = unpack([r[2] for r in block]) @ vectors.T
            best = np.maximum.reduceat(alike, starts, axis=1)
            # one wrongly named face must not make "probably" of everybody who looks like it: a second named face of that person has to agree
            backed = np.stack([(alike[:, s + those] >= SURE).sum(axis=1) > 1 for s, those in zip(starts, apart)], axis=1)
        for i, (sha, face, _, who, sure, refused, d0, d1) in enumerate(block):
            pick = None
            if order:
                no = set(json.loads(refused)) if refused else set()
                scores = [(float(best[i, j]), p) for j, p in enumerate(order) if best[i, j] >= SUGGEST - MARGIN and p not in no
                          and not (d0 is not None and (d1 < life[p][0] or d0 > life[p][1]))]
                scores.sort(reverse=True)
                if scores and scores[0][0] >= SUGGEST:
                    pick = (scores[0][1], _sure(scores[0][0], scores[0][0] - (scores[1][0] if len(scores) > 1 else 0)))
                    if not backed[i, order.index(pick[0])]:
                        pick = (pick[0], min(pick[1], UNBACKED))
            if pick and (pick[0] != who or abs(pick[1] - (sure or 0)) > 0.03):
                offers.append({"about": sha, "kind": "who", "key": face, "value": pick[0], "sure": pick[1]})
            elif not pick and who:
                withdraw.append((sha, face))


_grouped: dict = {}
_grouping = threading.Lock()


def _nearest(v: np.ndarray, rows: np.ndarray, most: int = 8):
    """For each of these rows its nearest others, at most 8 and at least GROUP alike: pairs of row numbers."""
    for start in range(0, len(rows), BLOCK):
        block = rows[start:start + BLOCK]
        alike = v[block] @ v.T
        alike[np.arange(len(block)), block] = -1
        x, y = np.nonzero(alike >= GROUP)
        if len(x) > 200 * len(block):  # many of the same person: pick the best of each row first
            k = min(most, len(v) - 1)
            near = np.argpartition(-alike, k - 1, axis=1)[:, :k]
            x, at = np.nonzero(np.take_along_axis(alike, near, 1) >= GROUP)
            y = near[x, at]
        elif len(x):
            order = np.lexsort((-alike[x, y], x))
            x, y = x[order], y[order]
            best = np.arange(len(x)) - np.searchsorted(x, np.arange(len(block)))[x] < most
            x, y = x[best], y[best]
        yield from zip(block[x].tolist(), y.tolist())


def groups(a, least: int = 2) -> list[list[dict]]:
    """Faces without any name, put together when they look alike: [[{sha, face}]], the largest group first.

    Comparing 40,000 faces takes some seconds. After a name was given only the faces near those that went or came are compared again.
    """
    from kinfolio.core.lookalike import join_up
    with _grouping:
        everyone = a.db.execute("SELECT i.sha, f.face, f.model, length(f.vector) FROM faces f JOIN items i ON i.item=f.item WHERE f.who IS NULL AND f.vector IS NOT NULL ORDER BY f.item, f.face").fetchall()
        mark = hash(tuple(everyone))
        known = _grouped.get(str(a.root))
        if not known or known["mark"] != mark:
            now, before = {r[:2]: r[2:] for r in everyone}, known["faces"] if known else {}
            same = {f for f, model in now.items() if before.get(f) == model}
            pairs = [p for p in known["pairs"] if p[0] in same and p[1] in same] if known else []
            again = {f for f in now if f not in same} | {x for p in (known["pairs"] if known else ()) for x, y in (p, p[::-1]) if x in same and y not in same}
            models: dict[tuple, list] = {}
            for face, model in now.items():
                models.setdefault(model, []).append(face)
            for those in models.values() if again else ():
                rows = np.array([i for i, f in enumerate(those) if f in again], dtype=np.int64)
                if len(rows) and len(those) > 1:
                    blobs = {(s, f): v for s, f, v in a.db.execute("SELECT i.sha, f.face, f.vector FROM faces f JOIN items i ON i.item=f.item WHERE f.who IS NULL AND f.vector IS NOT NULL")}
                    those = [f for f in those if f in blobs]
                    rows = np.array([i for i, f in enumerate(those) if f in again], dtype=np.int64)
                    pairs += [(those[x], those[y]) for x, y in _nearest(unpack([blobs[f] for f in those]), rows)]
            pairs = list(dict.fromkeys(pairs))
            found = [[{"sha": s, "face": f} for s, f in g] for g in join_up(pairs)]
            _grouped[str(a.root)] = known = {"mark": mark, "faces": now, "pairs": pairs, "groups": found}
        return [g for g in known["groups"] if len(g) >= least]


def known(a) -> dict[tuple, dict[str, np.ndarray]]:
    """{(model, length): {person: the numbers of their confirmed faces}}, for guesses()."""
    return {model: {who: unpack(v) for who, v in people.items()} for model, people in _named(a).items()}


def guesses(a, faces: list[dict], these: dict | None = None, most: int = 4) -> list[dict]:
    """Who a group of faces without a name may be: [{person, sure}], the surest first. For a person who is naming them, never stored.

    suggest() leaves out what is less than SUGGEST alike. Here it is still a useful hint, and "sure" says honestly how weak it is: less than 0.5.
    As in suggest(), somebody of whom only one named face looks like these is never surer than UNBACKED.
    """
    these = known(a) if these is None else these
    rows: dict[tuple, list] = {}
    for f in faces:
        row = a.db.execute("SELECT f.model, length(f.vector), f.vector, f.refused, i.d0, i.d1 FROM items i JOIN faces f ON f.item=i.item WHERE i.sha=? AND f.face=? AND f.vector IS NOT NULL", (f["sha"], f["face"])).fetchone()
        if row:
            rows.setdefault(row[:2], []).append(row[2:])
    best: dict[str, float] = {}
    backed: set[str] = set()
    for model, those in rows.items():
        mine = unpack([r[0] for r in those])
        no = {p for r in those if r[1] for p in json.loads(r[1])}
        for person, vectors in these.get(model, {}).items():
            if person not in no:
                alike = mine @ vectors.T
                best[person] = max(best.get(person, 0), float(alike.max(axis=1).mean()))
                agree = np.flatnonzero(alike.max(axis=0) >= SURE)
                if len(agree) > 1 and len(_apart(vectors[agree])) > 1:
                    backed.add(person)
    found = []
    for person, alike in sorted(best.items(), key=lambda p: (-p[1], p[0])):
        if alike < 0.15 or len(found) == most:
            break
        data = a.db.execute("SELECT data FROM entities WHERE id=? AND type='person'", (person,)).fetchone()
        life = json.loads(data[0]) if data else {}
        born, died = (life.get(n, {}).get("value") for n in ("born", "died"))
        if data and not any(d0 is not None and (edtf.valid(born) and d1 < edtf.span(born)[0] or edtf.valid(died) and d0 > edtf.span(died)[1] + 10000) for those in rows.values() for _, _, d0, d1 in those):
            sure = round(float(np.interp(alike, [0.15, SUGGEST, SURE, 0.75], [0.1, 0.5, 0.9, 0.98])), 2)
            found.append({"person": person, "sure": sure if person in backed else min(sure, UNBACKED)})
    return found


def name(a, faces: list[dict], person: str, *, by: str, label: str = "") -> dict:
    """These faces ([{sha, face}]) are this person: one step to undo. person "stranger" means: someone we don't know."""
    picks = [{"about": f["sha"], "kind": "who", "key": f["face"], "value": person} for f in faces]
    done = bulk.confirm(a, [*picks, *in_again(a, picks)], by=by, label=label or "Named faces")
    return done


def in_again(a, picks: list[dict]) -> list[dict]:
    """Someone who was taken off a picture stays off, whatever a face says. Naming a face there says that they are in it after all."""
    more = {}
    for p in picks:
        if p["kind"] == "who" and not p.get("no") and p["value"] != "stranger" and a.answer(p["about"], "person", f"{p['value']}/in")["status"] == facts.NO:
            more[p["about"], p["value"]] = {"about": p["about"], "kind": "person", "key": f"{p['value']}/in", "value": True}
    return list(more.values())


def refuse(a, faces: list[dict], person: str, *, by: str, label: str = "") -> dict:
    """These faces are not this person."""
    return bulk.confirm(a, [{"about": f["sha"], "kind": "who", "key": f["face"], "value": person, "no": True} for f in faces], by=by, label=label or "Not this person")


def not_a_face(a, sha: str, face: str, *, by: str) -> None:
    value = a.answer(sha, "face", face)["value"]
    if value is None:
        raise CoreError("There is no such face in this picture.")
    a.say(sha, "face", value, key=face, by=by, no=True)


def not_faces(a, those: list[dict], *, by: str, label: str = "") -> dict:
    """The same for many, [{sha, face}], as one step to undo."""
    return bulk.confirm(a, [{"about": f["sha"], "kind": "face", "key": f["face"], "no": True} for f in those], by=by, label=label or "Not a face")


def mark(a, sha: str, box: list[float], *, by: str, person: str = "", at: float | None = None) -> str:
    """A person draws a box around a face the tool missed. The box is in parts of the picture as it is shown now (0 to 1)."""
    if len(box) != 4 or not all(0 <= b <= 1 for b in box) or min(box[2:]) <= 0:
        raise CoreError("That box is outside the picture.")
    item = a.item(sha)
    box = [round(b, 4) for b in picture.turn_box(box, (360 - (item["turn"] or 0)) % 360)]
    face = "f-" + ids.fact()
    a.write([{"about": sha, "kind": "face", "key": face, "value": {"box": box, **({"at": at} if at is not None else {})}, "by": by}])
    if person:
        a.say(sha, "who", person, key=face, by=by)
    return face


def of(a, sha: str) -> list[dict]:
    """The faces of an item: [{face, box (as shown now), at, who, name, status, sure}], from left to right."""
    rows = a.db.execute("""SELECT f.face, f.x, f.y, f.w, f.h, f.at, f.who, e.name, f.status, f.sure, i.turn FROM items i JOIN faces f ON f.item=i.item
                           LEFT JOIN entities e ON e.id=f.who WHERE i.sha=?""", (sha,))
    found = [{"face": f, "box": picture.turn_box([x, y, w, h], turn or 0), "at": at, "who": who, "name": n, "status": s, "sure": q} for f, x, y, w, h, at, who, n, s, q, turn in rows]
    return sorted(found, key=lambda f: (f["at"] or 0, f["box"][0]))


def cut_out(a, sha: str, face: str) -> Path | None:
    """A small square picture of one face, kept in cache/."""
    row = a.db.execute("SELECT f.x, f.y, f.w, f.h, f.at, i.type, i.turn FROM items i JOIN faces f ON f.item=i.item WHERE i.sha=? AND f.face=?", (sha, face)).fetchone()
    if not row:
        return None
    *box, at, type_, turn = row
    path = a.cache / "faces" / paths.fan(sha) / f"{face}{f'.t{turn}' if turn else ''}.jpg"
    if not path.exists():
        try:
            if type_ == "video":
                import io
                frame = picture.flat(picture.Image.open(io.BytesIO(video.poster(a.original(sha), at or 0, 1280))))
                temporary = a.cache / f"kf-part-{ids.fact()}.jpg"
                frame.save(temporary, quality=92)
                try:
                    data = picture.crop(temporary, box)
                finally:
                    temporary.unlink(missing_ok=True)
            else:
                data = picture.crop(a.viewing(sha), box, turn=turn or 0)
        except (OSError, TypeError, ValueError, AttributeError, video.outside.ToolProblem):
            return None
        safe.write(path, data)
    return path


def portrait(a, person: str) -> Path | None:
    """The clearest confirmed face of a person (or else the likeliest one)."""
    for sha, face in a.db.execute("""SELECT i.sha, f.face FROM faces f JOIN items i ON i.item=f.item WHERE f.who=? AND f.status IN ('confirmed','probably')
                                     ORDER BY f.status='confirmed' DESC, f.at IS NOT NULL, f.h * coalesce(f.score, 0.5) * coalesce(i.height, 1) DESC LIMIT 3""", (person,)):
        if found := cut_out(a, sha, face):
            return found
    return None
