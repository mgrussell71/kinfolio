"""Pictures: reading them upright, viewing copies, small pictures, lossless copies, and how two pictures compare."""
from __future__ import annotations

import io
import os
from pathlib import Path

from kinfolio.core import outside, paths, safe
from kinfolio.core.later import Image, ImageOps, cv2, np, pillow_heif

VIEW, THUMB, FACE = 2048, 320, 160
HEIF = {".heic", ".heif", ".hif"}
RAW = {".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".dng", ".orf", ".rw2", ".raf", ".pef", ".srw", ".x3f"}
PHOTOS = {".jpg", ".jpeg", ".jpe", ".jfif", ".png", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".mpo", ".jp2", ".tga", ".pcx", ".psd", ".avif"} | HEIF | RAW


def flat(image: Image.Image) -> Image.Image:
    """8-bit RGB, on white where it is see-through."""
    if image.mode.startswith("I") or image.mode == "F":
        deep = np.asarray(image, dtype=np.float32)
        image = Image.fromarray((deep / (257.0 if deep.max(initial=0) > 255 else 1)).clip(0, 255).astype(np.uint8))
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        image = image.convert("RGBA")
        back = Image.new("RGB", image.size, "white")
        back.paste(image, mask=image.getchannel("A"))
        return back
    return image.convert("RGB")


def load(path, page: int = 1) -> tuple[Image.Image, dict]:
    """The picture upright, and {pages, icc, extra}. The camera's "turn me" mark is applied once (HEIC readers do it themselves)."""
    path, info = Path(path), {"pages": 1, "extra": 0}
    if path.suffix.lower() in RAW:
        data = b""
        for tag in ("-JpgFromRaw", "-PreviewImage", "-OtherImage", "-ThumbnailImage"):
            data = outside.run(paths.exiftool(), ["-b", tag, safe.long(path)], timeout=120)
            if data[:2] == b"\xff\xd8":
                break
        if data[:2] != b"\xff\xd8":
            raise OSError("This RAW photo holds no preview that KinFolio can show")
        source = io.BytesIO(data)
    else:
        source = safe.long(path)
    with Image.open(source) as image:
        frames = getattr(image, "n_frames", 1)
        if image.format == "TIFF":
            info["pages"] = frames
            image.seek(min(page, frames) - 1)
        elif image.format in ("MPO", "HEIF") and frames > 1:
            info["extra"] = frames - 1  # depth maps, previews, a second eye: they stay in the original
            if image.format == "HEIF":
                pass  # the reader already stands at the main picture
            else:
                image.seek(0)
        info["icc"] = image.info.get("icc_profile")
        image.load()
        upright = ImageOps.exif_transpose(image)
        return flat(upright), info


def jpeg(image: Image.Image, longest: int, quality: int, icc: bytes | None = None) -> bytes:
    image = image.copy() if max(image.size) <= longest else image.resize(
        [max(1, round(s * longest / max(image.size))) for s in image.size], Image.LANCZOS, reducing_gap=3.0)
    out = io.BytesIO()
    image.save(out, "JPEG", quality=quality, optimize=True, progressive=longest > THUMB, icc_profile=icc)
    return out.getvalue()


def look(image: Image.Image) -> str | None:
    """How a picture looks in 128 bits: is each part brighter than the one beside it, and than the one below it."""
    grey = image.convert("L")
    small = np.asarray(grey.resize((9, 9), Image.LANCZOS), dtype=np.int16)
    if small.std() < 4:  # an even surface looks like every other one
        return None
    bits = np.concatenate([(small[:8, 1:] > small[:8, :-1]).ravel(), (small[1:, :8] > small[:-1, :8]).ravel()])
    return np.packbits(bits).tobytes().hex()


def make_viewing(a, sha: str, original: Path, turn: int = 0) -> dict:
    """Write the viewing copies and the small picture of a photo. Returns {width, height, pages, extra, look}."""
    from kinfolio.core.archive import viewing_name
    image, info = load(original)
    found = {"width": image.width, "height": image.height, "look": look(image)}
    if info["pages"] > 1:
        found["pages"] = info["pages"]
    if info["extra"]:
        found["extra"] = info["extra"]
    for page in range(1, min(info["pages"], 500) + 1):
        if page > 1:
            image, _ = load(original, page)
        if turn:
            image = image.rotate(-turn, expand=True)
        safe.write(a.path / viewing_name(sha, "photo", turn, page), jpeg(image, VIEW, 88, info["icc"]))
        if page == 1:
            safe.write(thumb_path(a, sha, turn), jpeg(image, THUMB, 80, info["icc"]))
    return found


def thumb_path(a, sha: str, turn: int = 0) -> Path:
    return a.cache / "thumbs" / paths.fan(sha) / f"{sha}{f'.t{turn}' if turn else ''}.jpg"


def thumb(a, sha: str, type_: str, turn: int = 0) -> Path | None:
    """The small picture, made again when it is missing. None when there is nothing to show."""
    path = thumb_path(a, sha, turn)
    if safe.exists(path):
        return path
    try:
        view = a.viewing(sha)
        if type_ == "photo":
            if not view:
                original = a.original(sha)
                if not original:
                    return None
                make_viewing(a, sha, original, turn)
                return path
            safe.write(path, jpeg(load(view)[0], THUMB, 80))
        elif type_ == "video":
            from kinfolio.core import video
            safe.write(path, video.poster(view or a.original(sha)))
        else:
            from kinfolio.core import documents
            safe.write(path, documents.cover(a.original(sha)))
        return path
    except Exception:  # noqa: BLE001  a damaged picture can fail in many ways; the page shows a sign instead
        return path if safe.exists(path) else None


def make_lasting(a, sha: str, original: Path) -> Path | None:
    """A lossless TIFF beside a HEIC, with its full depth (10 bits are kept in 16), checked point by point."""
    if original.suffix.lower() not in HEIF:
        return None
    target = a.path / "lasting" / paths.fan(sha) / f"{sha}.tif"
    if safe.exists(target):
        return target
    deep = pillow_heif.open_heif(safe.long(original), convert_hdr_to_8bit=False)
    pixels = np.asarray(deep)
    order = cv2.COLOR_RGBA2BGRA if pixels.shape[-1] == 4 else cv2.COLOR_RGB2BGR
    good, data = cv2.imencode(".tif", cv2.cvtColor(pixels, order), [cv2.IMWRITE_TIFF_COMPRESSION, 5])
    if not good or not np.array_equal(cv2.imdecode(data, cv2.IMREAD_UNCHANGED), cv2.cvtColor(pixels, order)):
        raise OSError("The lossless copy could not be made")
    part = Path(str(target) + safe.PART)
    os.makedirs(safe.long(part.parent), exist_ok=True)
    with open(safe.long(part), "wb") as file:
        file.write(data.tobytes())
    outside.exif.run(["-m", "-overwrite_original", "-tagsFromFile", safe.long(original), "-all:all", "-icc_profile", "-Orientation#=1", safe.long(part)])
    safe.adopt(part, target)
    return target


def crop(path, box: list[float], size: int = FACE, turn: int = 0) -> bytes:
    """A square cut-out around a box given in parts of the picture (0 to 1), with some room around it."""
    image, _ = load(path)
    x, y, w, h = turn_box(box, turn)
    cx, cy = (x + w / 2) * image.width, (y + h / 2) * image.height
    half = max(w * image.width, h * image.height) * 0.8
    cut = image.crop([int(max(0, cx - half)), int(max(0, cy - half)), int(min(image.width, cx + half)), int(min(image.height, cy + half))])
    return jpeg(ImageOps.fit(cut, (min(size, max(cut.size)),) * 2), size, 85)


def turn_box(box: list[float], turn: int) -> list[float]:
    """Where a box lies after the picture was turned clockwise. Boxes are always stored for the picture before that turn."""
    x, y, w, h = box
    return {0: [x, y, w, h], 90: [1 - y - h, x, h, w], 180: [1 - x - w, 1 - y - h, w, h], 270: [y, 1 - x - w, h, w]}[turn % 360]


def set_turn(a, sha: str, turn: int, *, by: str) -> None:
    """A person turns a photo: 0, 90, 180 or 270 degrees clockwise. The original stays as it is; a viewing copy is added."""
    turn %= 360
    if turn not in (0, 90, 180, 270):
        raise paths.CoreError("A photo can be turned by 90, 180 or 270 degrees.")
    original = a.original(sha)
    if not original:
        raise paths.CoreError("The original is not on this drive. Check this copy's health.")
    make_viewing(a, sha, original, turn)
    a.say(sha, "turn", turn, by=by, replace=True)
