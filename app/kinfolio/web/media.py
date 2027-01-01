"""Pictures, videos and files for the page, and the few calls about the file itself."""
import json
import os
import subprocess

from kinfolio.core import enhance, faces, picture, safe
from kinfolio.core.outside import ToolProblem
from kinfolio.web import CoreError, File, call, files
from kinfolio.web.people import portrait as portrait_of

DAY = 86400
SHEET = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 240" width="320" height="240"><rect width="320" height="240" fill="#8a8f98"/><path d="M115 45h60l30 30v110h-90z" fill="#fff"/>'
         '<path d="M175 45v30h30" fill="none" stroke="#5b6068" stroke-width="4"/><text x="160" y="140" text-anchor="middle" font-family="sans-serif" font-size="24" fill="#3a3f47">NAME</text></svg>')
BROWSERS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".mp4")


def the_item(k, sha: str) -> dict:
    row = k.a.item(str(sha))
    if not row:
        raise CoreError("That item is not in this archive.")
    return row


# ---- what the page shows ------------------------------------------------------------------------------------------------

@files("thumb")
def thumb(k, sha, turn=""):
    """320 points. The page adds the turn to the address, so a turned photo has a new one and the old may be kept.
    For an item that can't be shown (a damaged file): a plain sheet with the ending of its name, never a broken picture."""
    path = k.a.thumb(sha)
    if path or not (row := k.a.item(sha)):
        return File(path=path, keep=30 * DAY)
    ending = "".join(c for c in os.path.splitext(row["name"])[1][1:6].upper() if c.isascii() and c.isalnum())
    return File(data=SHEET.replace("NAME", ending).encode(), type="image/svg+xml")


@files("view")
def view(k, sha, page="1", turn=""):
    """What to look at: JPEG, MP4, or the original when a browser can show it. A photo's viewing copy that is lost is made again."""
    page = int(page) if page.isdigit() else 1
    path = k.a.viewing(sha, page)
    if not path and (row := k.a.item(sha)) and row["type"] == "photo" and 1 <= page <= (row["pages"] or 1) and not row_broken(k, sha) and (original := k.a.original(sha)):
        try:
            picture.make_viewing(k.a, sha, original, row["turn"] or 0)
            path = k.a.viewing(sha, page)
        except (OSError, ValueError, SyntaxError, ToolProblem) as problem:
            if safe.is_full(problem):
                raise
    return File(path=path, keep=DAY)


def row_broken(k, sha: str) -> bool:
    """Whether the picture could not be read when it was added: then trying each time would only take time."""
    return any(f["value"].get("broken") for f in k.a.index.facts_of(sha) if f["kind"] == "item" and isinstance(f["value"], dict))


@files("original")
def original(k, sha):
    row, path = k.a.item(sha), k.a.original(sha)
    return File(path=path, save_as=row["name"]) if path else None


@files("face")
def face(k, sha, face_id, turn=""):
    return File(path=faces.cut_out(k.a, sha, face_id), keep=DAY)


@files("portrait")
def portrait(k, person):
    """It can change with every name that is given, so the browser asks each time (and mostly hears "the same")."""
    return File(path=portrait_of(k, person))


@files("better")
def better(k, sha, key):
    """An enhanced version. One that another program saved as a TIFF, for example, is shown as a JPEG that is made for it."""
    path = next((e["path"] for e in enhance.of(k.a, sha) if e["key"] == key), None)
    if path and path.suffix.lower() not in BROWSERS:
        shown = k.a.cache / "better" / f"{path.name}.jpg"
        if not safe.exists(shown):
            image, info = picture.load(path)
            safe.write(shown, picture.jpeg(image, picture.VIEW, 90, info.get("icc")))
        path = shown
    return File(path=path, keep=DAY)


# ---- about the file itself ------------------------------------------------------------------------------------------------

@call("item/turn")
def turn(k, ask):
    row = the_item(k, ask.need("sha"))
    if row["type"] != "photo":
        raise CoreError("Only photos can be turned.")
    try:
        degrees = int(ask.need("turn")) % 360
    except (TypeError, ValueError):
        raise CoreError("A photo can be turned by 90, 180 or 270 degrees.") from None
    by = k.by
    try:
        picture.set_turn(k.a, row["sha"], degrees, by=by)
    except (OSError, ValueError, SyntaxError) as problem:
        if safe.is_full(problem):
            raise
        raise CoreError("This picture can't be read, so it can't be turned.") from None
    return {"turn": degrees}


@call("item/file")
def file(k, ask):
    row = the_item(k, ask.need("sha"))
    sha, path = row["sha"], k.a.original(row["sha"])
    seen = [f"{f['value'].get('folder')}/{f['value'].get('name')}" for f in k.a.index.facts_of(sha) if f["kind"] in ("item", "found") and isinstance(f["value"], dict)]

    where, lasting = path or k.a.path / json.loads(row["paths"])[0], k.a.path / "lasting" / sha[:2] / f"{sha}.tif"
    return {"path": str(where), "folder": str(where.parent), "exists": path is not None, "size": row["size"], "also": list(dict.fromkeys(seen)),
            "lasting": str(lasting) if safe.exists(lasting) else None}


@call("item/show-file")
def show_file(k, ask):
    path = k.a.original(the_item(k, ask.need("sha"))["sha"])
    if not path:
        raise CoreError("The original is not on this drive. Check this copy's health.")
    explorer = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "explorer.exe")
    subprocess.Popen(f'"{explorer}" /select,"{path}"', close_fds=True)     # one text, not a list: Explorer reads its own kind of quotes
