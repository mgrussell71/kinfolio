"""Improved versions of old photos, kept beside the original, which never changes.

    enhance.make(a, sha, ["fade", "noise"], by="Ruth")

These are classic methods from OpenCV, not a model that invents detail: what you see was in the photo. A better tool can be added later.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from kinfolio.core import paths, picture, safe
from kinfolio.core.later import Image, cv2, np
from kinfolio.core.paths import CoreError

TOOL = "enhance/opencv 1"
LONGEST = 6000
STEPS = {"fade": "Bring back faded colours", "light": "Lighten dark parts", "noise": "Remove grain", "dust": "Remove dust and thin scratches", "sharp": "Sharpen", "grey": "Black and white"}


def _apply(rgb: np.ndarray, step: str) -> np.ndarray:
    if step == "fade":  # each colour is stretched to its full range: this also takes away a yellow or red cast
        out = np.empty_like(rgb)
        for c in range(3):
            low, high = np.percentile(rgb[:, :, c][::4, ::4], (0.5, 99.5))
            table = ((np.arange(256) - low) * 255 / max(high - low, 40)).clip(0, 255).astype(np.uint8)
            out[:, :, c] = table[rgb[:, :, c]]
        return cv2.addWeighted(out, 0.85, rgb, 0.15, 0)
    if step == "light":
        lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
        lab[:, :, 0] = cv2.createCLAHE(2.0, (8, 8)).apply(lab[:, :, 0])
        return cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    if step == "noise":
        return cv2.fastNlMeansDenoisingColored(rgb, None, 4, 6, 5, 15)
    if step == "dust":
        grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
        spots = np.maximum(cv2.morphologyEx(grey, cv2.MORPH_TOPHAT, kernel), cv2.morphologyEx(grey, cv2.MORPH_BLACKHAT, kernel))
        busy = cv2.blur((spots > 45).astype(np.float32), (41, 41)) > 0.12  # a pattern, not dust
        mask = ((spots > 45) & ~busy).astype(np.uint8)
        return cv2.inpaint(rgb, cv2.dilate(mask, np.ones((3, 3), np.uint8)), 3, cv2.INPAINT_TELEA) if mask.any() else rgb
    if step == "sharp":
        return cv2.addWeighted(rgb, 1.5, cv2.GaussianBlur(rgb, (0, 0), max(1.0, max(rgb.shape) / 1500)), -0.5, 0)
    if step == "grey":
        return cv2.cvtColor(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), cv2.COLOR_GRAY2RGB)
    raise CoreError(f"KinFolio doesn't know the step {step}.")


def preview(a, sha: str, steps: list[str], longest: int = 1200) -> bytes:
    """What it would look like, as a JPEG. Nothing is stored."""
    return picture.jpeg(_make(a, sha, steps, longest), longest, 88)


def _make(a, sha: str, steps: list[str], longest: int) -> Image.Image:
    if not steps or (wrong := [s for s in steps if s not in STEPS]):
        raise CoreError("Choose what to improve." if not steps else f"KinFolio doesn't know the step {wrong[0]}.")
    item = a.item(sha)
    if not item or item["type"] != "photo":
        raise CoreError("Only photos can be improved.")
    source = a.original(sha) if longest > picture.VIEW else a.viewing(sha)
    if not source:
        raise CoreError("The original is not on this drive. Check this copy's health.")
    image, _ = picture.load(source)
    if source.parent.parent.name != "viewing" and item["turn"]:
        image = image.rotate(-item["turn"], expand=True)
    if max(image.size) > longest:
        image.thumbnail((longest, longest), Image.LANCZOS)
    rgb = np.asarray(image).copy()
    for step in STEPS:  # always in this order, whatever order they were ticked in
        if step in steps:
            rgb = _apply(rgb, step)
    return Image.fromarray(rgb)


def make(a, sha: str, steps: list[str], *, by: str) -> dict:
    """Make and keep an improved version. The same steps again give the same file. Returns {key, path}."""
    steps = [s for s in STEPS if s in steps]
    data = picture.jpeg(_make(a, sha, steps, LONGEST), LONGEST, 92)
    return _keep(a, sha, "-".join(steps), data, ".jpg", {"steps": steps, "made_with": TOOL}, by)


def keep_file(a, sha: str, path, *, by: str, note: str = "") -> dict:
    """Keep an improved version that was made with another program."""
    path = Path(path)
    if path.suffix.lower() not in picture.PHOTOS | {".mp4"}:
        raise CoreError("Choose a picture, or an MP4 video.")
    if not os.path.isfile(safe.long(path)):
        raise CoreError(f"There is no file {path}.")
    data = safe.read(path)
    return _keep(a, sha, hashlib.sha256(data).hexdigest()[:8], data, path.suffix.lower(), {"made_with": note or "another program"}, by)


def _keep(a, sha: str, key: str, data: bytes, suffix: str, value: dict, by: str) -> dict:
    turn = a.item(sha)["turn"] or 0
    key = f"{key}.t{turn}" if turn else key
    name = f"enhanced/{paths.fan(sha)}/{sha}.{key}{suffix}"
    safe.write(a.path / name, data)
    a.say(sha, "enhanced", {"path": name, "sha": hashlib.sha256(data).hexdigest(), **value}, key=key, by=by)
    return {"key": key, "path": a.path / name}


def of(a, sha: str) -> list[dict]:
    """The improved versions: [{key, path, steps, by, at}]."""
    return [{"key": k, "path": a.path / v["value"]["path"], "steps": v["value"].get("steps", []), "made_with": v["value"].get("made_with"), "by": v["by"], "at": v["at"]}
            for k, v in a.about(sha).get("enhanced", {}).items() if v["value"] and safe.exists(a.path / v["value"]["path"])]


def drop(a, sha: str, key: str, *, by: str) -> None:
    """Don't show this version any more. Its file stays, so taking this back is always possible."""
    a.reject(sha, "enhanced", key, by=by)
