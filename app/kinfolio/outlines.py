"""Turns map data of Natural Earth (public domain, naturalearthdata.com) into the outlines behind KinFolio's map. Standard library only.

    make(Path("unpacked"), Path("tools/outlines"))
    python -m kinfolio.outlines <folder with the downloaded files> <target folder>        by hand, from app/

The source is a folder with what was downloaded, in any arrangement, also still zipped: shapefiles (.shp) or GeoJSON, 1:10m, 1:50m or 1:110m. By their names:

    land      ne_..._land, or else ne_..._coastline
    borders   ne_..._admin_0_boundary_lines_land, or else ne_..._admin_0_countries
    states    ne_..._admin_1_states_provinces_lines, or else ne_..._admin_1_states_provinces

The finest one is used. A level that isn't there is left out; without any it is a ValueError with a sentence. The target gets land.json, borders.json, states.json:
{"level", "credit", "fill": the lines are closed areas, "lines": [[lon, lat, lon, lat, ...]]}, whole numbers in thousandths of a degree; and about.json: {"credit", "version", "levels"}.
Points that no map here could show are left out, more of them when a level would be larger than MOST points, so that a slow PC can still draw it.
"""
import json
import math
import os
import re
import struct
import sys
import zipfile
from pathlib import Path

CREDIT = "Natural Earth"
LEVELS = ("land", "borders", "states")
WANTED = {"land": (r"_land", r"_coastline"), "borders": (r"_admin_0_boundary_lines_land", r"_admin_0_countries(_lakes)?"), "states": (r"_admin_1_states_provinces_lines", r"_admin_1_states_provinces(_lakes)?")}
MOST = 250_000      # points in one level
FINEST = 3          # thousandths of a degree that a line may be off: about 300 metres
BIGGEST = 600_000_000   # bytes of one file: more is no map


# ---- finding and reading ----------------------------------------------------------------------------------------------------

def _files(source: Path) -> dict:
    """{name in small letters: how to read it}, also inside zip files."""
    found = {}
    for path in sorted(p for p in Path(source).rglob("*") if p.is_file()):
        if path.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(path) as z:
                    for one in z.infolist():
                        if not one.is_dir() and one.file_size <= BIGGEST:
                            found.setdefault(one.filename.replace("\\", "/").rsplit("/", 1)[-1].lower(), lambda path=path, name=one.filename: _unzip(path, name))
            except (zipfile.BadZipFile, OSError):
                raise ValueError(f"{path.name} is damaged. Download it again.") from None
        elif path.stat().st_size <= BIGGEST:
            found[path.name.lower()] = path.read_bytes
    return found


def _unzip(path: Path, name: str) -> bytes:
    with zipfile.ZipFile(path) as z:
        return z.read(name)


def _choose(names, level: str) -> str | None:
    """The file for this level: the best kind, the finest scale, a shapefile rather than GeoJSON."""
    for kind in WANTED[level]:
        those = [(int(m[1]), n.endswith("json"), n) for n in names if (m := re.fullmatch(rf"ne_(\d+)m{kind}\.(?:shp|geojson|json)", n))]
        if those:
            return min(those)[2]
    return None


def _shapes(data: bytes, name: str) -> tuple[list, bool]:
    """The lines of a shapefile as [[(lon, lat), ...]], and whether they are closed areas. Heights and measures, when there are any, come after the points and are not read."""
    wrong = ValueError(f"KinFolio can't read {name}: it is not a whole shapefile.")
    if len(data) < 100 or struct.unpack(">i", data[:4])[0] != 9994:
        raise wrong
    lines, areas, at = [], False, 100
    try:
        while at < len(data):
            size = struct.unpack_from(">i", data, at + 4)[0] * 2
            start, at = at + 8, at + 8 + size
            if at > len(data) or size < 4:
                raise wrong
            kind = struct.unpack_from("<i", data, start)[0]
            if kind not in (3, 5, 13, 15, 23, 25):
                if kind == 0:
                    continue
                raise ValueError(f"{name} holds no lines or areas.")
            areas = areas or kind % 10 == 5
            parts, points = struct.unpack_from("<2i", data, start + 36)
            if parts < 0 or points < 0 or 44 + 4 * parts + 16 * points > size:
                raise wrong
            firsts = [*struct.unpack_from(f"<{parts}i", data, start + 44), points]
            numbers = struct.unpack_from(f"<{2 * points}d", data, start + 44 + 4 * parts)
            if any(not 0 <= a <= b <= points for a, b in zip(firsts, firsts[1:])):
                raise wrong
            lines += [list(zip(numbers[2 * a:2 * b:2], numbers[2 * a + 1:2 * b:2])) for a, b in zip(firsts, firsts[1:])]
    except struct.error:
        raise wrong from None
    return lines, areas


def _geojson(data: bytes, name: str) -> tuple[list, bool]:
    lines, areas = [], False

    def take(g):
        nonlocal areas
        kind, c = (g or {}).get("type"), (g or {}).get("coordinates")
        if kind == "GeometryCollection":
            for one in g["geometries"]:
                take(one)
        elif kind == "LineString":
            lines.append(c)
        elif kind in ("MultiLineString", "Polygon"):
            lines.extend(c)
        elif kind == "MultiPolygon":
            lines.extend(ring for area in c for ring in area)
        areas = areas or kind in ("Polygon", "MultiPolygon")
    try:
        whole = json.loads(data)
        for f in whole.get("features") or [whole]:
            take(f.get("geometry") if f.get("type") == "Feature" else f)
        return [[(float(p[0]), float(p[1])) for p in line] for line in lines], areas
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        raise ValueError(f"KinFolio can't read {name}: it is not GeoJSON.") from None


# ---- fewer points -------------------------------------------------------------------------------------------------------------

def _simple(line: list, off: float) -> list:
    """The same line with fewer points, nowhere further off than this (Douglas and Peucker). A degree east is shorter towards the poles, so it counts less there."""
    if len(line) < 3:
        return line
    flat = max(.05, math.cos(math.radians(line[len(line) // 2][1] / 1000)))
    keep, work, limit = {0, len(line) - 1}, [(0, len(line) - 1)], off * off
    while work:
        a, b = work.pop()
        if b - a < 2:
            continue
        ax, ay = line[a]
        dx, dy = (line[b][0] - ax) * flat, line[b][1] - ay
        long, most, at = dx * dx + dy * dy, limit, 0
        for i in range(a + 1, b):
            x, y = (line[i][0] - ax) * flat, line[i][1] - ay
            if long:
                t = (x * dx + y * dy) / long
                if t > 1:
                    x, y = x - dx, y - dy
                elif t > 0:
                    x, y = x - t * dx, y - t * dy
            if (d := x * x + y * y) > most:
                most, at = d, i
        if at:
            keep.add(at)
            work += [(a, at), (at, b)]
    return [line[i] for i in sorted(keep)]


def _compact(lines: list, areas: bool, off: float) -> list:
    """Whole numbers, without what is too small to see. An area that shrinks to a line is left out, a line never."""
    found = []
    for line in lines:
        line = _simple(line, off)
        if len(line) > (3 if areas else 1):
            found.append(line)
    return found


def _whole(lines: list, name: str) -> list:
    """In thousandths of a degree, without points that fall on the one before."""
    found = []
    for line in lines:
        new = []
        for lon, lat in line:
            if not (-180.5 <= lon <= 180.5 and -90.5 <= lat <= 90.5):
                raise ValueError(f"{name} is not in degrees, so KinFolio can't draw it.")
            p = (round(lon * 1000), round(lat * 1000))
            if not new or p != new[-1]:
                new.append(p)
        if len(new) > 1:
            found.append(new)
    return found


# ---- making -----------------------------------------------------------------------------------------------------------------------

def make(source: Path, target: Path) -> None:
    """The outlines from a folder of downloaded files. The target folder is made; files of an older one there are replaced, each in one step."""
    source, target = Path(source), Path(target)
    if not source.is_dir():
        raise ValueError("That folder isn't there.")
    files = _files(source)
    chosen = {level: name for level in LEVELS if (name := _choose(files, level))}
    if not chosen:
        raise ValueError("There is no map data of Natural Earth in that folder. The files are called ne_50m_land.shp, for example.")
    target.mkdir(parents=True, exist_ok=True)
    made = {}
    for level, name in chosen.items():
        data = files[name]()
        lines, areas = (_shapes if name.endswith(".shp") else _geojson)(data, name)
        lines, off = _whole(lines, name), FINEST
        while True:
            small = _compact(lines, areas, off)
            points = sum(map(len, small))
            if points <= MOST or off > 200:
                break
            off *= 1.6
        if not small:
            raise ValueError(f"{name} holds no lines.")
        _write(target / f"{level}.json", {"level": level, "credit": CREDIT, "fill": areas and level == "land", "lines": [[n for p in line for n in p] for line in small]})
        made[level] = {"from": name, "lines": len(small), "points": points}
    for level in LEVELS:
        if level not in made:
            (target / f"{level}.json").unlink(missing_ok=True)
    _write(target / "about.json", {"credit": CREDIT, "version": _version(files, chosen["land"] if "land" in chosen else next(iter(chosen.values()))), "levels": made})


def _version(files: dict, name: str) -> str:
    """Natural Earth puts a file with the version beside each: ne_50m_land.VERSION.txt."""
    note = files.get(name.rsplit(".", 1)[0] + ".version.txt") or files.get("version") or files.get("version.txt")
    text = note().decode("utf-8", "replace").strip() if note else ""
    return text if re.fullmatch(r"[\w.\- ]{1,20}", text) else ""


def _write(path: Path, what: dict) -> None:
    new = path.with_name(path.name + ".new")
    with open(new, "w", encoding="utf-8", newline="\n") as f:
        json.dump(what, f, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(new, path)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("python -m kinfolio.outlines <folder with the downloaded files> <target folder>")
    try:
        make(Path(sys.argv[1]), Path(sys.argv[2]))
        print(json.dumps(json.loads(Path(sys.argv[2], "about.json").read_text("utf-8")), indent=1))
    except ValueError as problem:
        sys.exit(str(problem))
