"""Makes the made-up family used for trying things out and for the tests: drawn photos, videos, documents and a family tree.

    ..\\kit\\runtime\\python-3.13.17\\python.exe -B make_samples.py [folder]

Everything here is invented: the people, the places' use, the stories. samples/truth.json says what is true about every file, so tests can
check what KinFolio makes of it. The faces are drawn so that the real face models find them and can tell these eight people apart.
"""
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "core")]
import setup  # noqa: E402,F401  finds the core

import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps  # noqa: E402

from family_tree import FAMILIES, PEOPLE, gedcom, name_of  # noqa: E402
from kinfolio.core import paths, picture  # noqa: E402  (picture also makes HEIC work)

# ---- the family ------------------------------------------------------------------------------------------------------------------

FACES = {"clementine": 158, "ambrose": 493, "ida": 58, "marcus": 457, "elena": 546, "jonas": 198, "nadia": 237, "samuel": 614}


# ---- drawing people ------------------------------------------------------------------------------------------------------------------

SKIN = [(236, 196, 170), (214, 168, 138), (170, 120, 90), (245, 212, 192), (120, 82, 60), (92, 62, 46), (225, 180, 140)]
HAIR = [(40, 28, 20), (110, 70, 35), (205, 170, 100), (150, 150, 150), (140, 50, 25), (20, 18, 22), (225, 225, 222)]


def head(seed: int, size: int, take: int = 0, background=None) -> Image.Image:
    """One person's head on a see-through square. seed is who it is; take changes the light and the tilt a little."""
    r, j = np.random.default_rng(seed), np.random.default_rng(take * 7919 + seed + 1)
    s = 600
    image = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    skin, hair = SKIN[r.integers(len(SKIN))], HAIR[r.integers(len(HAIR))]
    shade = lambda c, k: tuple(int(min(255, x * k)) for x in c)  # noqa: E731
    w, h = s * r.uniform(.20, .31), s * r.uniform(.29, .37)
    cx, cy = s / 2, s * .5
    ey, eye, er = cy - h * r.uniform(.02, .24), w * r.uniform(.34, .54), w * r.uniform(.10, .20)
    style, long = r.integers(5), r.uniform(.0, 1.1)
    if style != 0:
        d.ellipse([cx - w * 1.2, cy - h * 1.27, cx + w * 1.2, cy + h * long], fill=hair)
    d.rounded_rectangle([cx - w * .42, cy + h * .6, cx + w * .42, cy + h * 1.45], 20, fill=shade(skin, .82))
    d.ellipse([cx - w * 1.1, cy - h * .15, cx - w * .85, cy + h * .22], fill=shade(skin, .85))
    d.ellipse([cx + w * .85, cy - h * .15, cx + w * 1.1, cy + h * .22], fill=shade(skin, .85))
    if r.random() < .4:
        d.rounded_rectangle([cx - w, cy - h * .95, cx + w, cy + h], int(w * r.uniform(.5, .9)), fill=skin)
    else:
        d.ellipse([cx - w, cy - h, cx + w, cy + h], fill=skin)
    if style in (1, 2):
        d.pieslice([cx - w * 1.05, cy - h * 1.15, cx + w * 1.05, cy + h * .2], 180 + (0 if style == 1 else 40), 360, fill=hair)
        d.ellipse([cx - w * .85, cy - h * .62, cx + w * .85, cy + h * .55], fill=skin)
    beard = r.random()
    if beard < .28:
        d.pieslice([cx - w * .98, cy - h * .6, cx + w * .98, cy + h * 1.05], 15, 165, fill=hair)
        d.ellipse([cx - w * .62, cy - h * .3, cx + w * .62, cy + h * .52], fill=skin)
    brow, tilt, brow_y = er * r.uniform(.2, .85), r.uniform(-.5, .5), r.uniform(1.5, 2.6)
    iris = [(60, 40, 30), (70, 100, 130), (70, 95, 60), (30, 24, 22)][r.integers(4)]
    slim = r.uniform(.4, .85)
    for side in (-1, 1):
        x = cx + side * eye
        d.ellipse([x - er * 1.6, ey - er * 1.3, x + er * 1.6, ey + er * 1.4], fill=shade(skin, r.uniform(.7, .8) if side == -1 else .75))
        d.ellipse([x - er * 1.2, ey - er * slim, x + er * 1.2, ey + er * slim], fill=(244, 244, 242))
        d.ellipse([x - er * .55, ey - er * .55, x + er * .55, ey + er * .55], fill=iris)
        d.ellipse([x - er * .25, ey - er * .25, x + er * .25, ey + er * .25], fill=(12, 10, 10))
        d.line([x - er * 1.5, ey - er * (brow_y + side * tilt), x + er * 1.5, ey - er * (brow_y - side * tilt)], fill=shade(hair, .8), width=max(4, int(brow)))
    if r.random() < .3:
        for side in (-1, 1):
            x = cx + side * eye
            d.ellipse([x - er * 1.9, ey - er * 1.7, x + er * 1.9, ey + er * 1.8], outline=(35, 30, 30), width=8)
        d.line([cx - eye + er * 1.9, ey, cx + eye - er * 1.9, ey], fill=(35, 30, 30), width=8)
    nw, ny = w * r.uniform(.12, .32), cy + h * r.uniform(.14, .34)
    d.polygon([(cx - nw * .35, ey), (cx - nw, ny), (cx + nw, ny), (cx + nw * .3, ey)], fill=shade(skin, .9))
    d.ellipse([cx - nw, ny - nw * .5, cx + nw, ny + nw * .45], fill=shade(skin, .93))
    for side in (-1, 1):
        d.ellipse([cx + side * nw * .55 - nw * .25, ny - nw * .1, cx + side * nw * .55 + nw * .25, ny + nw * .28], fill=shade(skin, .5))
    mw, my, mh = w * r.uniform(.28, .62), cy + h * r.uniform(.46, .66), h * r.uniform(.03, .11)
    lips = shade((190, 85, 85), r.uniform(.7, 1.1))
    d.ellipse([cx - mw, my - mh, cx + mw, my + mh], fill=lips)
    if r.random() < .4:
        d.ellipse([cx - mw * .8, my - mh * .5, cx + mw * .8, my + mh * .5], fill=(246, 244, 240))
    else:
        d.line([cx - mw, my, cx + mw, my], fill=(90, 35, 35), width=6)
    if .28 <= beard < .45:
        d.rounded_rectangle([cx - mw * 1.1, my - mh - h * .11, cx + mw * 1.1, my - mh * .9], 10, fill=hair)
    image = image.filter(ImageFilter.GaussianBlur(3.5))
    a = np.asarray(image).astype(np.float32)
    yy, xx = np.mgrid[0:s, 0:s]
    light = 1.1 - .33 * (((xx - cx) / w) ** 2 * .5 + ((yy - cy) / h) ** 2 * .3).clip(0, 1)
    a[..., :3] = (a[..., :3] * (light * j.uniform(.88, 1.08) * (1 + j.uniform(-.1, .1) * (xx - cx) / s))[..., None]).clip(0, 255)
    return Image.fromarray(a.astype(np.uint8), "RGBA").rotate(j.uniform(-6, 6), Image.BICUBIC).resize((size, size), Image.LANCZOS)

# ---- drawing photos --------------------------------------------------------------------------------------------------------------------

W, H = 1280, 960


def _sky(d, r, top, bottom, horizon):
    for y in range(horizon):
        k = y / max(1, horizon)
        d.line([0, y, W, y], fill=tuple(int(a + (b - a) * k) for a, b in zip(top, bottom)))


def scene(kind: str, seed: int) -> Image.Image:
    r = random.Random(f"{kind}{seed}")
    image = Image.new("RGB", (W, H), (190, 190, 180))
    d = ImageDraw.Draw(image)
    flip = r.random() < .5
    if kind in ("lake", "beach", "hills", "garden", "house"):
        horizon = r.randint(300, 520)
        _sky(d, r, (r.randint(80, 150), r.randint(130, 180), r.randint(190, 235)), (r.randint(190, 235), r.randint(200, 235), r.randint(215, 245)), horizon)
        x = r.randint(80, W - 200)
        d.ellipse([x, r.randint(30, 120), x + 90, r.randint(125, 215)], fill=(250, 240, 200))
        for _ in range(r.randint(2, 6)):
            x, y = r.randint(0, W), r.randint(40, max(60, horizon - 120))
            for i in range(4):
                d.ellipse([x + i * 45, y + r.randint(-14, 14), x + i * 45 + 95, y + 55], fill=(240, 242, 246))
        ground = {"lake": (92, 128, 150), "beach": (214, 194, 150), "hills": (110, 142, 84), "garden": (98, 146, 80), "house": (122, 150, 90)}[kind]
        if kind in ("lake", "hills"):
            for layer in range(3):
                base, step = horizon + layer * 25, r.randint(120, 260)
                points = [(0, base)] + [(x, base - r.randint(20, 170 - layer * 40)) for x in range(0, W + step, step)] + [(W, base)]
                d.polygon(points, fill=(70 + layer * 14, 100 + layer * 14, 90 + layer * 4))
        d.rectangle([0, horizon, W, H], fill=ground)
        for _ in range(160):
            x, y = r.randint(0, W), r.randint(horizon, H)
            c = r.randint(-16, 16)
            d.line([x, y, x + r.randint(20, 110), y], fill=tuple(max(0, min(255, g + c)) for g in ground), width=3)
        if kind == "beach":
            d.polygon([(0, horizon), (W, horizon), (W, horizon + r.randint(60, 200)), (0, horizon + r.randint(60, 200))], fill=(70, 130, 160))
        for _ in range({"lake": 3, "garden": 7, "house": 4, "hills": 5, "beach": 1}[kind]):
            x, y, s = r.randint(0, W), r.randint(horizon - 10, horizon + 130), r.uniform(.6, 1.7)
            d.rectangle([x - 11 * s, y - 100 * s, x + 11 * s, y + 20 * s], fill=(86, 62, 44))
            for _ in range(9):
                a, b = x + r.randint(-60, 60) * s, y - r.randint(90, 200) * s
                d.ellipse([a - 45 * s, b - 40 * s, a + 45 * s, b + 40 * s], fill=(40 + r.randint(0, 40), 92 + r.randint(0, 50), 46))
        if kind in ("house", "lake"):
            x, w, wall = r.randint(60, W - 460), r.randint(230, 390), [(226, 214, 190), (176, 92, 72), (150, 170, 186)][r.randrange(3)]
            top = horizon - r.randint(110, 190)
            d.rectangle([x, top, x + w, horizon + 45], fill=wall)
            d.polygon([(x - 26, top), (x + w // 2, top - r.randint(80, 150)), (x + w + 26, top)], fill=(110, 58, 46))
            for i in range(3):
                d.rectangle([x + 28 + i * w // 3, top + 34, x + 28 + i * w // 3 + 44, top + 94], fill=(88, 110, 128), outline="white", width=5)
    else:  # indoors: room, kitchen, church, party
        wall = {"room": (196, 176, 140), "kitchen": (206, 214, 196), "church": (186, 180, 170), "party": (222, 196, 176)}[kind]
        wall = tuple(c + r.randint(-26, 26) for c in wall)
        d.rectangle([0, 0, W, H], fill=wall)
        floor = r.randint(600, 740)
        for x in range(0, W, r.randint(60, 130)):
            d.line([x, 0, x, floor], fill=tuple(c - 10 for c in wall), width=r.randint(3, 14))
        d.rectangle([0, floor, W, H], fill=tuple(int(c * .62) for c in wall))
        for _ in range(r.randint(1, 3)):
            x, y, w, h = r.randint(40, W - 330), r.randint(50, 230), r.randint(130, 290), r.randint(130, 290)
            d.rectangle([x, y, x + w, y + h], fill=(r.randint(120, 210), r.randint(150, 220), r.randint(190, 240)), outline=(240, 236, 226), width=14)
            d.line([x + w // 2, y, x + w // 2, y + h], fill=(240, 236, 226), width=10)
        if kind == "church":
            for i in range(5):
                x = 120 + i * 260 + r.randint(-30, 30)
                d.polygon([(x - 56, 420), (x - 56, 190), (x, 90), (x + 56, 190), (x + 56, 420)], fill=(r.randint(120, 220), r.randint(90, 180), r.randint(110, 220)), outline=(90, 84, 80))
        if kind in ("party", "kitchen"):
            x = r.randint(120, 640)
            d.rectangle([x, floor - 90, x + 560, floor - 50], fill=(150, 104, 66))
            for i in range(6):
                d.ellipse([x + 30 + i * 85, floor - 130 - r.randint(0, 30), x + 80 + i * 85, floor - 86], fill=(r.randint(120, 250), r.randint(80, 200), r.randint(70, 180)))
        if kind == "party":
            for _ in range(11):
                x, y, c = r.randint(0, W), r.randint(10, 260), (r.randint(150, 250), r.randint(60, 220), r.randint(60, 220))
                d.ellipse([x, y, x + 62, y + 78], fill=c)
                d.line([x + 31, y + 78, x + 31 + r.randint(-20, 20), y + 180], fill=(120, 110, 100), width=2)
        if kind == "room":
            x = r.randint(20, 700)
            d.rounded_rectangle([x, floor - 210, x + 540, floor + 40], 40, fill=(r.randint(90, 160), r.randint(60, 120), r.randint(60, 130)))
    return ImageOps.mirror(image) if flip else image


def add_people(image: Image.Image, who: list[str], backs: int, seed: int, size: int = 250) -> list[dict]:
    """Draw people in a row. `backs` more stand turned away: real people in a real photo can't always be recognised either."""
    r, d, found = random.Random(seed * 31 + 7), ImageDraw.Draw(image), []
    order = [("back", i) for i in range(backs)] + [("face", w) for w in who]
    r.shuffle(order)
    n = max(1, len(order))
    size = min(size, int(W / n * .98))
    for i, (kind, w) in enumerate(order):
        cx, top = int(W * (i + .5) / n + r.randint(-14, 14)), r.randint(270, 360)
        s = int(size * r.uniform(.9, 1.0))
        cloth = tuple(r.randint(50, 210) for _ in range(3))
        d.rounded_rectangle([cx - s * .46, top + s * .84, cx + s * .46, H + 40], int(s * .2), fill=cloth)
        if kind == "back":
            c = [(60, 42, 30), (150, 112, 60), (28, 24, 24), (170, 170, 168)][r.randrange(4)]
            d.ellipse([cx - s * .27, top + s * .18, cx + s * .27, top + s * .88], fill=c)
        else:
            face = head(FACES[w], s, take=seed)
            image.paste(face, (cx - s // 2, top), face)
            found.append({"person": w, "box": [round((cx - s * .3) / W, 3), round((top + s * .15) / H, 3), round(s * .6 / W, 3), round(s * .7 / H, 3)]})
    return sorted(found, key=lambda f: f["box"][0])


def aged(image: Image.Image, how: str, seed: int) -> Image.Image:
    """How prints of a time look: grey, sepia, or faded colours, with a white edge."""
    if how == "new":
        return image
    n = np.random.default_rng(seed)
    if how in ("grey", "sepia"):
        image = ImageOps.colorize(ImageOps.grayscale(image), (28, 24, 22) if how == "grey" else (52, 34, 18), (236, 236, 232) if how == "grey" else (240, 222, 184))
    else:
        image = ImageEnhance.Contrast(ImageEnhance.Color(image).enhance(.72)).enhance(.78)
        image = Image.blend(image, Image.new("RGB", image.size, (214, 164, 110)), .15)
    a = np.asarray(image).astype(np.int16) + n.normal(0, 5, (H, W, 1)).astype(np.int16)
    image = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    ImageDraw.Draw(image).rectangle([0, 0, W - 1, H - 1], outline=(244, 240, 230), width=26)
    return image


def exif(when: str = "", make: str = "", model: str = "", turn: int = 1, software: str = "", gps: tuple | None = None, about: str = "") -> Image.Exif:
    e = Image.Exif()
    if when:
        e[0x0132] = when
        e.get_ifd(0x8769)[0x9003] = when
        e.get_ifd(0x8769)[0x9004] = when
    for tag, value in ((0x010F, make), (0x0110, model), (0x0131, software), (0x010E, about)):
        if value:
            e[tag] = value
    if turn != 1:
        e[0x0112] = turn
    if gps:
        part = lambda v: (float(int(v)), float(int(v * 60 % 60)), round(v * 3600 % 60, 3))  # noqa: E731
        e.get_ifd(0x8825).update({1: "N" if gps[0] >= 0 else "S", 2: part(abs(gps[0])), 3: "E" if gps[1] >= 0 else "W", 4: part(abs(gps[1]))})
    return e


# Made-up uses of spots in the open sea and hills: nobody lives at these positions.
SPOTS = {"Lake house": (54.5021, -3.1504), "Port Merrin": (50.0312, -5.6187), "Marsh flat": (51.9001, 4.4903)}

# file, scene, who can be recognised, how many are turned away, date, where the date can be read, place, event, style
P = [
    ("Old album/Penhallow 1948/scan_001.jpg", "house", ["ambrose", "clementine"], 3, "1948", "folder", "Penhallow", None, "grey"),
    ("Old album/Penhallow 1948/scan_002.jpg", "garden", ["clementine"], 1, "1948", "folder", "Penhallow", None, "grey"),
    ("Old album/Penhallow 1948/scan_003.jpg", "hills", ["ambrose"], 0, "1948", "folder", None, None, "grey"),
    ("Old album/Penhallow 1948/scan_004.jpg", "room", [], 4, "1948", "folder", "Penhallow", None, "grey"),
    ("Old album/Loose prints/scan_010.jpg", "beach", ["ida"], 2, "1956", None, "Port Merrin", None, "sepia"),
    ("Old album/Loose prints/scan_011.jpg", "garden", ["ida", "clementine"], 0, "1955", None, "Penhallow", None, "sepia"),
    ("Old album/Loose prints/scan_012.jpg", "hills", [], 2, "1950", None, None, None, "sepia"),
    ("Old album/Loose prints/scan_013.jpg", "kitchen", ["clementine"], 0, "1957", None, "Penhallow", None, "grey"),
    ("Old album/Wedding June 1959/scan_020.jpg", "church", ["ida", "marcus"], 0, "1959-06-06", "folder", None, "Wedding of Ida and Marcus", "grey"),
    ("Old album/Wedding June 1959/scan_021.jpg", "church", ["ida", "marcus", "ambrose", "clementine"], 0, "1959-06-06", "folder", None, "Wedding of Ida and Marcus", "grey"),
    ("Old album/Wedding June 1959/scan_022.jpg", "garden", ["ambrose", "clementine"], 4, "1959-06-06", "folder", None, "Wedding of Ida and Marcus", "grey"),
    ("Old album/Wedding June 1959/scan_023.jpg", "party", ["marcus"], 5, "1959-06-06", "folder", None, "Wedding of Ida and Marcus", "grey"),
    ("Slides 1960s/slide 01.jpg", "beach", ["marcus"], 2, "1964", "folder", "Port Merrin", None, "faded"),
    ("Slides 1960s/slide 02.jpg", "house", ["ida"], 2, "1965", "folder", None, None, "faded"),
    ("Slides 1960s/slide 03.jpg", "room", ["ida", "marcus"], 1, "1966", "folder", None, None, "faded"),
    ("Slides 1960s/slide 04.jpg", "hills", [], 0, "1968", "folder", None, None, "faded"),
    ("Slides 1960s/slide 05.jpg", "party", ["nadia"], 3, "1966", "folder", None, None, "faded"),
    ("1978-07 Summer at the lake/lake 1.jpg", "lake", ["marcus", "ida"], 2, "1978-07", "folder", "Lake house", "Summer at the lake", "faded"),
    ("1978-07 Summer at the lake/lake 2.jpg", "lake", ["elena", "jonas"], 1, "1978-07", "folder", "Lake house", "Summer at the lake", "faded"),
    ("1978-07 Summer at the lake/lake 3.jpg", "lake", ["jonas"], 0, "1978-07", "folder", "Lake house", "Summer at the lake", "faded"),
    ("1978-07 Summer at the lake/lake 4.jpg", "house", ["clementine", "ida", "elena"], 0, "1978-07", "folder", "Lake house", "Summer at the lake", "faded"),
    ("1978-07 Summer at the lake/lake 5.jpg", "hills", ["marcus"], 3, "1978-07", "folder", "Lake house", "Summer at the lake", "faded"),
    ("Christmas 1987/xmas_1.jpg", "room", ["ida", "marcus", "clementine"], 1, "1987-12-25", "folder", None, "Christmas 1987", "faded"),
    ("Christmas 1987/xmas_2.jpg", "party", ["elena"], 3, "1987-12-25", "folder", None, "Christmas 1987", "faded"),
    ("Christmas 1987/xmas_3.jpg", "kitchen", ["clementine", "nadia"], 0, "1987-12-25", "folder", None, "Christmas 1987", "faded"),
    ("Christmas 1987/xmas_4.jpg", "room", ["jonas", "samuel"], 0, "1987-12-25", "folder", None, "Christmas 1987", "faded"),
]
CAMERA = [  # a digital camera, 2005 to 2008: dates in the file
    ("Camera/DSC_{n:04}.jpg", "beach", ["marcus", "ida"], 0, "2005-08-02T10:15:00", "Port Merrin"), ("Camera/DSC_{n:04}.jpg", "beach", ["elena"], 2, "2005-08-02T10:40:00", "Port Merrin"),
    ("Camera/DSC_{n:04}.jpg", "beach", [], 1, "2005-08-02T15:05:00", "Port Merrin"), ("Camera/DSC_{n:04}.jpg", "hills", ["ida"], 0, "2005-08-03T09:30:00", "Port Merrin"),
    ("Camera/DSC_{n:04}.jpg", "house", ["ida", "marcus", "elena"], 1, "2005-08-03T18:20:00", "Port Merrin"), ("Camera/DSC_{n:04}.jpg", "beach", ["marcus"], 1, "2005-08-04T11:00:00", "Port Merrin"),
    ("Camera/DSC_{n:04}.jpg", "party", ["jonas", "nadia"], 2, "2006-02-11T19:10:00", None), ("Camera/DSC_{n:04}.jpg", "party", ["samuel", "nadia"], 1, "2006-02-11T19:32:00", None),
    ("Camera/DSC_{n:04}.jpg", "party", ["samuel"], 4, "2006-02-11T20:05:00", None), ("Camera/DSC_{n:04}.jpg", "kitchen", ["elena", "jonas"], 0, "2007-10-21T12:00:00", None),
    ("Camera/DSC_{n:04}.jpg", "garden", ["ida", "nadia"], 0, "2008-05-17T14:45:00", None)]
PHONE = [  # a phone, 2018 to 2019: dates and positions in the file
    ("Phone/IMG_{t}.jpg", "lake", ["elena", "samuel"], 1, "2018-07-14T11:20:00", "Lake house", 1), ("Phone/IMG_{t}.jpg", "lake", ["jonas"], 0, "2018-07-14T11:45:00", "Lake house", 6),
    ("Phone/IMG_{t}.jpg", "house", ["elena", "jonas", "nadia"], 0, "2018-07-14T17:30:00", "Lake house", 1), ("Phone/IMG_{t}.jpg", "lake", ["nadia"], 2, "2018-07-15T09:05:00", "Lake house", 8),
    ("Phone/IMG_{t}.jpg", "hills", ["samuel"], 1, "2018-07-15T13:50:00", "Lake house", 3), ("Phone/IMG_{t}.jpg", "room", ["elena"], 1, "2019-03-02T20:10:00", "Marsh flat", 1),
    ("Phone/IMG_{t}.jpg", "kitchen", ["jonas"], 0, "2019-03-02T18:00:00", "Marsh flat", 6), ("Phone/IMG_{t}.jpg", "room", ["elena", "jonas"], 2, "2019-03-03T10:30:00", "Marsh flat", 1)]


# ---- documents -----------------------------------------------------------------------------------------------------------------------------

RECIPE = """Grandma Clementine's honey cake

Three eggs, a cup of honey from the Penhallow hives, two cups of flour, a spoon of cinnamon.
Bake it slowly until the kitchen smells right. Ambrose liked it a day old, with butter.
"""
LETTER = ["Port Merrin, 9 August 1961", "", "Dear Clementine,", "", "The boat came in late but the children", "were good as gold. Elena has found a", "starfish and calls it Winston.", "",
          "Marcus mended the garden gate. We hope", "to see you both at the lake house", "before the summer ends.", "", "Your loving daughter,", "Ida"]
SPEECH = ["Speech for the sixtieth birthday of Marcus Marsh", "", "Dear family, dear friends,", "Marcus built three boats and sank only one of them.", "He taught all of us to swim at the lake house (even the dog).",
          "", "Let us raise a glass to the captain."]
MINUTES = "Family meeting\n\nPresent: Elena, Jonas, Petra and Samuel.\nWe agreed to scan the old albums before the winter.\nLydia keeps the negatives in a dry place."


def pdf(lines: list[str] | None = None, picture_: bytes | None = None, size=(0, 0), title: str = "") -> bytes:
    """A small, correct PDF: a page of text, or a scan."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>"]
    if picture_:
        content = b"q 595 0 0 842 0 0 cm /Im1 Do Q"
        objects += [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /XObject << /Im1 5 0 R >> >> /Contents 4 0 R >>"]
        last = b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n%s\nendstream" % (*size, len(picture_), picture_)
    else:
        safe_ = [re.sub(r"([\\()])", r"\\\1", s) for s in lines]
        content = ("BT /F1 13 Tf 60 770 Td 18 TL " + " ".join(f"({s}) Tj T*" for s in safe_) + " ET").encode("cp1252")
        objects += [b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>"]
        last = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    packed = zlib.compress(content)
    objects += [b"<< /Length %d /Filter /FlateDecode >>\nstream\n%s\nendstream" % (len(packed), packed), last, b"<< /Title (%s) /Producer (KinFolio samples) >>" % title.encode()]
    out, places = b"%PDF-1.4\n", []
    for i, body in enumerate(objects, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, body)
    table = b"".join(b"%010d 00000 n \n" % p for p in places)
    return out + b"xref\n0 %d\n0000000000 65535 f \n%strailer\n<< /Size %d /Root 1 0 R /Info 6 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, table, len(objects) + 1, len(out))


def letter(lines: list[str]) -> Image.Image:
    """Handwriting-like lettering on old paper, scanned a little askew."""
    font = next((ImageFont.truetype(p, 44) for p in (r"C:\Windows\Fonts\segoesc.ttf", r"C:\Windows\Fonts\Inkfree.ttf") if os.path.exists(p)), ImageFont.load_default(40))
    page, r = Image.new("RGB", (1240, 1600), (236, 224, 196)), random.Random(4)
    d = ImageDraw.Draw(page)
    for i, line in enumerate(lines):
        d.text((130 + r.randint(-6, 6), 130 + i * 92 + r.randint(-5, 5)), line, font=font, fill=(38, 44, 92))
    a = np.asarray(page).astype(np.int16) + np.random.default_rng(1).normal(0, 5, (1600, 1240, 1)).astype(np.int16)
    return Image.fromarray(a.clip(0, 255).astype(np.uint8)).rotate(-1.2, Image.BICUBIC, fillcolor=(214, 204, 180)).filter(ImageFilter.GaussianBlur(.7))


def film(path: Path, who: str, kind: str, seconds: int, options: list[str], size=(640, 480)) -> None:
    """A person walks through the picture."""
    back, face = scene(kind, 900 + seconds).resize(size), head(FACES[who], 210, take=5)
    program = subprocess.Popen([str(paths.ffmpeg()), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{size[0]}x{size[1]}", "-r", "12", "-i", "-",
                                "-f", "lavfi", "-i", f"sine=frequency=330:duration={seconds}", "-shortest", *options, str(path)], stdin=subprocess.PIPE, creationflags=0x08000000)
    for i in range(seconds * 12):
        frame, x = back.copy(), int(-60 + (size[0] - 100) * i / (seconds * 12))
        ImageDraw.Draw(frame).rounded_rectangle([x + 20, 300, x + 190, size[1] + 30], 40, fill=(90, 60, 110))
        frame.paste(face, (x, 120), face)
        program.stdin.write(frame.tobytes())
    program.stdin.close()
    if program.wait():
        raise SystemExit("FFmpeg could not make a film")


# ---- everything ----------------------------------------------------------------------------------------------------------------------------------

def main(folder: Path) -> None:
    shutil.rmtree(folder, ignore_errors=True)
    family, later, odd = folder / "family", folder / "later", folder / "odd"
    truth: dict[str, dict] = {}
    number = 0

    def tell(path: Path, **about) -> None:
        truth[path.relative_to(folder).as_posix()] = {k: v for k, v in about.items() if v not in (None, [], "")}

    def make(root: Path, name: str, kind: str, who: list[str], backs: int, date: str, source, place, event, style: str, turn: int = 1, tags: dict | None = None, seed: int = 0) -> Image.Image:
        nonlocal number
        number += 1
        image = scene(kind, seed or number)
        faces = add_people(image, who, backs, seed or number)
        image = aged(image, style, number)
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        stored = image.transpose({3: Image.Transpose.ROTATE_180, 6: Image.Transpose.ROTATE_90, 8: Image.Transpose.ROTATE_270}[turn]) if turn != 1 else image
        stored.save(path, quality=84, exif=exif(turn=turn, **(tags or {})))
        tell(path, type="photo", date=date, date_from=source, people=[name_of(w) for w in who], faces=[{**f, "person": name_of(f["person"])} for f in faces], place=place, event=event,
             sideways=turn != 1 or None, gps=(tags or {}).get("gps"), width=W, height=H)
        return image

    for name, kind, who, backs, date, source, place, event, style in P:
        make(family, name, kind, who, backs, date, source, place, event, style, tags={"when": "2019:11:02 15:00:00", "make": "EPSON", "model": "Perfection V600", "software": "EPSON Scan"} if name.startswith("Old album/Loose") else None)
    for i, (name, kind, who, backs, date, place) in enumerate(CAMERA):
        event = "Holiday in Port Merrin" if place else "Birthday of Nadia" if date.startswith("2006") else None
        make(family, name.format(n=101 + i), kind, who, backs, date, "camera", place, event, "new", tags={"when": date.replace("-", ":").replace("T", " "), "make": "NIKON CORPORATION", "model": "NIKON D70"})
    r = random.Random(3)
    for name, kind, who, backs, date, place, turn in PHONE:
        spot = tuple(round(c + r.uniform(-.0004, .0004), 6) for c in SPOTS[place])
        make(family, name.format(t=date.replace("-", "").replace("T", "_").replace(":", "")), kind, who, backs, date, "camera", place, "Lake weekend 2018" if place == "Lake house" else None, "new", turn,
             {"when": date.replace("-", ":").replace("T", " "), "make": "Sample", "model": "Phone 9", "gps": spot})

    # the same bytes twice, in another folder and under another name
    for source, copy in (("Christmas 1987/xmas_2.jpg", "Old album/Loose prints/copy of xmas.jpg"), ("Phone/IMG_20180714_112000.jpg", "To sort/lake elena.jpg"), ("Camera/DSC_0104.jpg", "To sort/DSC_0104.jpg")):
        (family / copy).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(family / source, family / copy)
        tell(family / copy, type="photo", duplicate_of=f"family/{source}")
    # look-alikes: saved smaller, improved by a scanner program, and two shots a moment apart
    for source, copy, change in (("1978-07 Summer at the lake/lake 2.jpg", "To sort/lake 2 small.jpg", lambda im: im.resize((800, 600), Image.LANCZOS)),
                                 ("Old album/Wedding June 1959/scan_020.jpg", "To sort/wedding improved.jpg", lambda im: ImageEnhance.Brightness(ImageOps.autocontrast(im, 1)).enhance(1.06)),
                                 ("Camera/DSC_0111.jpg", "To sort/garden again.jpg", lambda im: im.crop((8, 6, W, H)).resize((W, H), Image.LANCZOS))):
        with Image.open(family / source) as image:
            change(image.convert("RGB")).save(family / copy, quality=88)
        tell(family / copy, type="photo", alike=f"family/{source}", people=truth[f"family/{source}"].get("people"))
        truth[f"family/{source}"]["alike"] = f"family/{copy}"
    # the back of a print
    back = Image.new("RGB", (W, H), (232, 224, 204))
    ImageDraw.Draw(back).text((200, 380), "Ida at Port Merrin, 1956", font=ImageFont.load_default(64), fill=(70, 74, 110))
    back.save(family / "Old album/Loose prints/scan_010_b.jpg", quality=84)
    tell(family / "Old album/Loose prints/scan_010_b.jpg", type="photo", back_of="family/Old album/Loose prints/scan_010.jpg", says="Ida at Port Merrin, 1956")
    # a phone's HEIC, with 10-bit colour, turned by the camera's mark
    image = scene("beach", 700)
    faces = add_people(image, ["samuel", "elena"], 0, 700)
    heic, when = family / "Phone/IMG_20190721_160000.heic", "2019:07:21 16:00:00"
    image.save(heic, quality=88, exif=exif(when, "Sample", "Phone 9", gps=SPOTS["Port Merrin"]))
    tell(heic, type="photo", date="2019-07-21T16:00:00", date_from="camera", people=["Samuel Vale", "Elena Marsh"], faces=[{**f, "person": name_of(f["person"])} for f in faces], place="Port Merrin", gps=SPOTS["Port Merrin"], width=W, height=H)
    # one JPEG with two pictures in it, a PNG, and a scan of two pages in one TIFF
    left, right = scene("garden", 720), scene("garden", 720).transform((W, H), Image.Transform.AFFINE, (1, 0, 9, 0, 1, 0))
    left.save(family / "Camera/DSC_0150.jpg", format="MPO", save_all=True, append_images=[right], quality=84, exif=exif("2009:06:01 12:00:00", "Sample", "3D Camera"))
    tell(family / "Camera/DSC_0150.jpg", type="photo", date="2009-06-01T12:00:00", date_from="camera", pictures=2)
    scene("hills", 730).resize((900, 675)).save(family / "To sort/2011-04-23 walk.png")
    tell(family / "To sort/2011-04-23 walk.png", type="photo", date="2011-04-23", date_from="file")
    pages = [Image.new("L", (900, 1200), 240) for _ in range(2)]
    for i, page in enumerate(pages):
        for y in range(120, 1000, 60):
            ImageDraw.Draw(page).line([100, y, 760 - (y * (i + 3)) % 260, y], fill=60, width=14)
    (family / "Documents").mkdir()
    pages[0].save(family / "Documents/school report.tif", save_all=True, append_images=pages[1:], compression="tiff_lzw")
    tell(family / "Documents/school report.tif", type="photo", pages=2)

    film(family / "Camera/MOV_0120.avi", "marcus", "beach", 8, ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "mp3"])
    tell(family / "Camera/MOV_0120.avi", type="video", seconds=8, people=["Marcus Marsh"], plays=False)
    film(family / "Phone/VID_20180715_101500.mp4", "elena", "garden", 6, ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart"])
    tell(family / "Phone/VID_20180715_101500.mp4", type="video", seconds=6, people=["Elena Marsh"], plays=True, date="2018-07-15T10:15:00", date_from="file")

    docs = family / "Documents"
    (docs / "honey cake.txt").write_text(RECIPE, "utf-8")
    tell(docs / "honey cake.txt", type="document", words="cinnamon hives", wrote=["Clementine Quill"])
    (docs / "Speech for Marcus 1994.pdf").write_bytes(pdf(SPEECH, title="Speech for Marcus"))
    tell(docs / "Speech for Marcus 1994.pdf", type="document", words="captain boats", about=["Marcus Marsh"], date="1994", date_from="file", pages=1)
    page = letter(LETTER)
    page.save(docs / "letter from Ida 1961.jpg", quality=80)
    tell(docs / "letter from Ida 1961.jpg", type="photo", text="\n".join(LETTER), wrote=["Ida Vale"], date="1961-08-09", date_from="file")
    data = io.BytesIO()
    letter(["Aldermoor, 1 May 1949", "", "Dear Hugo,", "The roof is finished at last."]).save(data, "JPEG", quality=78)
    (docs / "letter to Hugo.pdf").write_bytes(pdf(picture_=data.getvalue(), size=page.size, title=""))
    tell(docs / "letter to Hugo.pdf", type="document", scanned=True, about=["Hugo Marsh"], pages=1)
    with zipfile.ZipFile(docs / "family meeting.docx", "w", zipfile.ZIP_DEFLATED) as box:
        body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in MINUTES.split("\n"))
        box.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/>'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        box.writestr("_rels/.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        box.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    tell(docs / "family meeting.docx", type="document", words="negatives albums")
    (family / "Family tree").mkdir()
    (family / "Family tree/vale and marsh.ged").write_text(gedcom(), "utf-8")
    tell(family / "Family tree/vale and marsh.ged", type="document", people_count=len(PEOPLE), families=len(FAMILIES))

    # a second folder, for adding more later and for merging
    later.mkdir()
    (later / "vale and marsh 2021.ged").write_text(gedcom(newer=True), "utf-8")
    tell(later / "vale and marsh 2021.ged", type="document", people_count=len(PEOPLE) + 1)
    for i, who in enumerate((["ida"], ["nadia", "jonas"], ["elena"])):
        make(later, f"2021-0{i + 5}-10 visit.jpg", ["garden", "room", "beach"][i], who, i, f"2021-0{i + 5}-10", "file", None, None, "new", seed=800 + i)
    # files that aren't what they should be
    odd.mkdir()
    whole = (family / "Camera/DSC_0101.jpg").read_bytes()
    (odd / "cut off.jpg").write_bytes(whole[:len(whole) // 3])
    (odd / "empty.jpg").write_bytes(b"")
    (odd / "not a photo.jpg").write_bytes(b"This is only text.")
    (odd / "Thumbs.db").write_bytes(b"system")
    (odd / "box.zip").write_bytes(b"PK\x05\x06" + b"\0" * 18)
    (odd / "program.exe").write_bytes(b"MZ")
    (odd / "naïve – 日本 'x'.txt").write_text("Odd letters in a name are fine.", "utf-8")

    people = {name_of(k): {"sex": s, "born": b, "died": d, "family": f, "has_face": k in FACES} for k, (_, s, b, d, _, f) in PEOPLE.items()}
    relations = [["Oscar Lindqvist", "Ida Vale", "grandmother"], ["Oscar Lindqvist", "Ambrose Vale", "great-grandfather"], ["Iris Marsh", "Oscar Lindqvist", "first cousin"],
                 ["Ruby Vale", "Iris Marsh", "second cousin"], ["Iris Marsh", "Samuel Vale", "first cousin once removed"], ["Elena Marsh", "Rosalind Vale", "aunt"], ["Iris Marsh", "Walter Vale", "great-uncle"],
                 ["Ida Vale", "Nadia Okoye", "sister-in-law"], ["Mei Tan", "Ida Vale", "mother-in-law"], ["Elena Marsh", "Tomas Lindqvist", "former husband"], ["Jonas Marsh", "Leo Marsh", "adopted son"],
                 ["Leo Marsh", "Mei Tan", "adopted mother"], ["Elena Marsh", "Nadia Okoye", "aunt by marriage"], ["Nadia Okoye", "Elena Marsh", "niece of your husband"], ["Ida Vale", "Marcus Marsh", "husband"], ["Petra Marsh", "Elena Marsh", "sister"]]
    (folder / "truth.json").write_text(json.dumps({"note": "What is true about every made-up file. relations: to the first, the second is ...", "places": SPOTS, "people": people, "relations": relations, "files": truth}, indent=1, ensure_ascii=False), "utf-8")
    photos = [t for t in truth.values() if t["type"] == "photo"]
    print(f"{len(truth)} files: {len(photos)} photos, {sum(t['type'] == 'video' for t in truth.values())} videos, {sum(t['type'] == 'document' for t in truth.values())} documents; {sum(f.stat().st_size for f in folder.rglob('*') if f.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "samples")
