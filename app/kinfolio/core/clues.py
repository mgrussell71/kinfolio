"""What a file says about itself: when it was taken, where, by which camera, and its title.

Each clue becomes a tool's suggestion, so a person's answer always counts above it:
  camera       the camera's own clock           stated
  file-name    a date in the file's name        0.9 for a whole day, less for a month or year
  folder-name  a date in the folder's name      0.7, or 0.6 for a year only
A date written by a scanner or a picture program is the day of scanning, so it is never used.
"""
import re
from pathlib import PurePath

from kinfolio.core import edtf

SCANNER = re.compile(r"scan|fastfoto|epson perf|silverfast|perfection|plustek|photoshop|lightroom|gimp|picasa|windows photo|irfanview|paint\.net|acdsee|digikam", re.I)
_EXIF = re.compile(r"(\d{4}):(\d\d):(\d\d)[ T](\d\d):(\d\d):(\d\d)")
_DAY = re.compile(r"(?<!\d)(1[89]\d\d|20\d\d)([-_. ]?)(0[1-9]|1[0-2])\2(0[1-9]|[12]\d|3[01])(?:[-_ T]+(?:at )?([01]\d|2[0-3])[-_.:h]?([0-5]\d)[-_.:m]?([0-5]\d))?(?!\d)")
_MONTH = re.compile(r"(?<!\d)(1[89]\d\d|20\d\d)[-_.](0[1-9]|1[0-2])(?![\d])")
_DECADE = re.compile(r"(?<!\d)(1[89]\d|20\d)0'?s\b", re.I)
_YEARS = re.compile(r"(?<!\d)(1[89]\d\d|20\d\d)\s*[-–]\s*(1[89]\d\d|20\d\d)(?!\d)")
_YEAR = re.compile(r"(?<![\d.,x])(1[89]\d\d|20\d\d)(?![\d.,]?\d|x\d|p\b|px)")
_SCANNED = re.compile(r"scan(?:ned)?[^a-z]*(?:199[5-9]|20\d\d)", re.I)      # Scan_20250220: the day of scanning
_IDLE = re.compile(r"^(olympus digital camera|sony dsc|minolta digital camera|kodak digital still camera|dcim|untitled|default|samsung|dji.*|img[_ -]?\d+|charset=.*)?$", re.I)
FACTORY = {(1970, 1, 1), (1980, 1, 1), (1990, 1, 1), (2000, 1, 1), (2001, 1, 1), (2002, 1, 1), (1904, 1, 1), (2002, 12, 8)}  # a clock that was never set


def in_text(name: str) -> tuple[str, float] | None:
    """A date in a file or folder name: (EDTF, how sure)."""
    if m := _DAY.search(name):
        day = f"{m[1]}-{m[3]}-{m[4]}" + (f"T{m[5]}:{m[6]}:{m[7]}" if m[5] else "")
        if edtf.valid(day):
            return day, 0.9
    if m := _MONTH.search(name):
        return f"{m[1]}-{m[2]}", 0.8
    if m := _DECADE.search(name):
        return m[1] + "X", 0.7
    if (m := _YEARS.search(name)) and m[1] < m[2]:
        return f"{m[1]}/{m[2]}", 0.7
    low = name.lower()
    if m := _YEAR.search(low):
        before = re.search(r"([a-z]{3,9})[ ._-]*$", low[:m.start()])
        if before and before[1] in edtf._NAMES:
            return f"{m[1]}-{edtf._NAMES[before[1]]:02}", 0.8
        if before and before[1] in edtf._SEASON:
            return f"{m[1]}-{edtf._SEASON[before[1]]}", 0.7
        return m[1], 0.6
    return None


_NOTHING = re.compile(r"""(?:dcim|misc|temp|tmp|test|stuff|various|others?|untitled|unsorted|sorted|to\ sort|old|new|copy|backup|backups|export|exports|import|imports|upload|uploads|download|downloads|desktop|documents?|files?|folder|new\ folder|data|media
    |photos?|pictures?|pics?|images?|img|videos?|movies|scans?|scanned|slides?|prints?|camera|camera\ roll|camera\ uploads|phone|iphone|ipad|android|screenshots|whatsapp\ images|mobile|drive\ [a-z]|sd\ card|usb|no\ name|added\ one\ by\ one
    |\d{3}[a-z_]{2,5})(?:[\ _-]*\(?\d{1,3}\)?)?(?:\ -\ copy)?|[a-z]?\d{1,3}|\W*""", re.I | re.X)


def says_nothing(folder: str) -> bool:
    """Whether the last name in a folder path is no clue to what is in it, such as DCIM, New folder (2) or Scans 2."""
    return bool(_NOTHING.fullmatch(folder.replace("\\", "/").rstrip("/").split("/")[-1].strip()))


def dates(meta: dict, name: str, folder: str) -> list[dict]:
    """Every usable date clue, the best first: [{value, tool, sure, note}]."""
    found = []
    written = " ".join(str(meta.get(k, "")) for k in ("EXIF:Software", "XMP:CreatorTool", "EXIF:Make", "EXIF:Model"))
    maker = str(meta.get("EXIF:Make") or meta.get("QuickTime:Make") or meta.get("EXIF:Model") or meta.get("QuickTime:Model") or meta.get("QuickTime:AndroidVersion") or "").strip()
    for tag in ("EXIF:DateTimeOriginal", "QuickTime:CreationDate", "QuickTime:DateTimeOriginal", "RIFF:DateTimeOriginal", "H264:DateTimeOriginal", "QuickTime:CreateDate"):
        m = _EXIF.match(str(meta.get(tag, "")))
        if not m or SCANNER.search(written) or tag.startswith("EXIF") and not maker:
            continue
        y, mo, d, h, mi, s = m.groups()
        value = f"{y}-{mo}-{d}T{h}:{mi}:{s}"
        if not edtf.valid(value) or not 1840 < int(y) < 2200:
            continue
        unset = (int(y), int(mo), int(d)) in FACTORY
        note = "the camera's clock looks as if it was never set" if unset else "from the camera"
        found.append({"value": value, "tool": "camera", "sure": 0.2 if unset else 0.95 if tag == "QuickTime:CreateDate" else None, "note": note})
        break
    if not _SCANNED.match(name) and (clue := in_text(PurePath(name).stem)):
        found.append({"value": clue[0], "tool": "file-name", "sure": clue[1], "note": f"from the file name {name}"})
    for part in reversed(PurePath(folder).parts):
        if clue := in_text(part):
            found.append({"value": clue[0], "tool": "folder-name", "sure": min(clue[1], 0.7), "note": f"from the folder name {part}"})
            break
    return sorted(found, key=lambda c: -(1.0 if c["sure"] is None else c["sure"]))


def position(meta: dict) -> dict | None:
    lat, lon = meta.get("Composite:GPSLatitude"), meta.get("Composite:GPSLongitude")
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or abs(lat) < 0.01 and abs(lon) < 0.01:
        return None
    return {"lat": round(lat, 6), "lon": round(lon, 6)}


def title(meta: dict) -> str | None:
    for tag in ("XMP:Title", "IPTC:ObjectName", "XMP:Description", "IPTC:Caption-Abstract", "EXIF:ImageDescription", "EXIF:XPTitle", "QuickTime:Title", "PDF:Title"):
        value = " ".join(str(meta.get(tag) or "").split())
        if value and not _IDLE.match(value) and len(value) < 300:
            return value
    return None


def camera(meta: dict) -> str | None:
    make, model = (str(meta.get(f"EXIF:{k}") or meta.get(f"QuickTime:{k}") or "").strip() for k in ("Make", "Model"))
    return (model if make.split(" ")[0].lower() in model.lower() else f"{make} {model}").strip() or None


def live(meta: dict) -> str | None:
    """The mark that a phone's photo and its few seconds of video share."""
    return next((str(v) for k, v in meta.items() if k.split(":")[-1] in ("ContentIdentifier", "MediaGroupUUID") and v), None)
