"""IDs that cannot collide between copies, and the ID of this copy itself."""
import base64
import hashlib
import json
import os
import re
import secrets
from pathlib import Path

KINDS = {"person": "p", "place": "l", "event": "e", "group": "g", "copy": "c", "import": "m", "batch": "b", "tree": "t", "archive": "a"}
TYPES = {v: k for k, v in KINDS.items()}
ARCHIVE = "a-archive"     # the family's archive itself. The same ID on every copy, so that what two people wrote about it meets


def _text(data: bytes) -> str:
    return base64.b32encode(data).decode().lower().rstrip("=")


def new(kind: str) -> str:
    """A random ID, such as p-k3v9x2m4q7ab1cde (80 random bits)."""
    return f"{KINDS[kind]}-{_text(secrets.token_bytes(10))}"


def fact() -> str:
    return _text(secrets.token_bytes(10))


def derived(kind: str, *parts) -> str:
    """The same ID on every copy for the same input, for example a person in one GEDCOM file."""
    return f"{KINDS.get(kind, kind)}-{_text(hashlib.sha256(chr(31).join(map(str, parts)).encode()).digest()[:10])}"


def type_of(about: str) -> str:
    """item, person, place, event, group, copy, import, batch, tree or archive."""
    if len(about) == 64:
        return "item" if re.fullmatch("[0-9a-f]{64}", about) else ""
    return TYPES.get(about.split("-", 1)[0], "")


def copy_id(archive: Path) -> str:
    """This copy's own ID, kept in this-copy.json, which is never copied or merged.

    The file remembers which disk and which place on it it was written to. Copied by hand to another drive, that no longer
    fits, and the new copy gets an ID of its own. (Moving the folder within a drive keeps the ID.) A new ID is always safe.
    """
    path = Path(archive) / "this-copy.json"

    def mark() -> str:
        info = os.stat(path)
        return hashlib.sha256(f"{info.st_dev}/{info.st_ino}".encode()).hexdigest()[:16]

    before = ""
    try:
        found = json.loads(path.read_text("utf-8"))
        if found["mark"] == mark():
            return found["copy"]
        before = found["copy"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    path.unlink(missing_ok=True)
    mine = new("copy")
    with open(path, "w", encoding="utf-8") as file:  # written in place, so that the mark stays true
        file.flush()
        json.dump({"copy": mine, "mark": mark(), "copied_from": before,
                   "note": "This file belongs to this drive only. Leave it out when you copy the archive by hand."}, file)
        file.flush()
        os.fsync(file.fileno())
    return mine
