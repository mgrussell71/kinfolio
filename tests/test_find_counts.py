"""Finding: the number beside a choice is what pressing it gives; jumping and walking; the keys 1 to 9; the map; the outlines. With the made-up family and made-up coasts."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "tests")]

import rig  # noqa: E402
from kinfolio import outlines  # noqa: E402
from rig import Refused, Rig  # noqa: E402

SQUARE = [(5.0, 50.0), (5.0, 52.0), (7.5, 52.0), (10.0, 52.0), (10.0, 50.0), (5.0, 50.0)]      # one point too many: it lies on the line


def shapefile(lines: list, kind: int = 5) -> bytes:
    """A shapefile of these lines, each an area (5) or a line (3); 13 and 15 also have heights."""
    records = b""
    for n, line in enumerate(lines, 1):
        body = struct.pack("<i4d2ii", kind, 0, 0, 0, 0, 1, len(line), 0) + b"".join(struct.pack("<2d", *p) for p in line)
        if kind > 10:
            body += struct.pack(f"<{2 + len(line)}d", 0, 9, *[9.0] * len(line))
        records += struct.pack(">2i", n, len(body) // 2) + body
    return struct.pack(">7i", 9994, 0, 0, 0, 0, 0, (100 + len(records)) // 2) + struct.pack("<2i8d", 1000, kind, *[0.0] * 8) + records


def made_up_world(folder: Path) -> Path:
    """Downloads as Natural Earth gives them: land zipped, borders as GeoJSON, states as lines with heights."""
    (folder / "deep").mkdir(parents=True)
    with zipfile.ZipFile(folder / "ne_50m_land.zip", "w") as z:
        z.writestr("ne_50m_land/ne_50m_land.shp", shapefile([SQUARE, [(-180, -80), (-180, -90), (180, -90), (180, -80), (0, -70), (-180, -80)]]))
        z.writestr("ne_50m_land/ne_50m_land.VERSION.txt", "5.1.2\n")
    (folder / "ne_110m_land.shp").write_bytes(shapefile([SQUARE[:3]]))
    (folder / "ne_50m_admin_0_countries.shp").write_bytes(b"not read, because there are lines")
    (folder / "deep" / "ne_50m_admin_0_boundary_lines_land.geojson").write_text(json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {}, "geometry": {"type": "LineString", "coordinates": [[7, 50], [7, 52]]}}, {"type": "Feature", "geometry": None},
        {"type": "Feature", "geometry": {"type": "MultiLineString", "coordinates": [[[8, 50], [8, 51, 3]]]}}]}), "utf-8")
    (folder / "ne_10m_admin_1_states_provinces_lines.shp").write_bytes(shapefile([[(5.5, 50.5), (6.5, 50.5)]], 13))
    return folder


class MapRig(Rig):
    """A server that finds its outlines in a folder of the test. Nothing made up is ever put into tools/."""

    def __enter__(self):
        real = subprocess.Popen

        def start(command, **how):
            return real([c.replace("== 'addons'", "== 'outlines'") for c in command], **how)
        with mock.patch.object(rig.subprocess, "Popen", start):
            return super().__enter__()


class Outlines(unittest.TestCase):
    def setUp(self):
        self.box = tempfile.TemporaryDirectory(prefix="kf-find-")
        self.addCleanup(self.box.cleanup)
        self.at = Path(self.box.name)

    def read(self, level):
        return json.loads((self.at / "out" / f"{level}.json").read_text("utf-8"))

    def test_three_levels(self):
        outlines.make(made_up_world(self.at / "in"), self.at / "out")
        land = self.read("land")
        self.assertEqual((land["level"], land["credit"], land["fill"]), ("land", "Natural Earth", True))
        self.assertEqual(land["lines"][0], [5000, 50000, 5000, 52000, 10000, 52000, 10000, 50000, 5000, 50000])      # the finest scale, and without the point on the line
        self.assertEqual(self.read("borders")["lines"], [[7000, 50000, 7000, 52000], [8000, 50000, 8000, 51000]])
        self.assertEqual(self.read("states")["lines"], [[5500, 50500, 6500, 50500]])
        self.assertFalse(self.read("states")["fill"])
        about = self.read("about")
        self.assertEqual((about["version"], sorted(about["levels"])), ("5.1.2", ["borders", "land", "states"]))
        self.assertEqual(sorted(p.name for p in (self.at / "out").iterdir()), ["about.json", "borders.json", "land.json", "states.json"])

    def test_a_later_one_replaces_all_of_it(self):
        outlines.make(made_up_world(self.at / "in"), self.at / "out")
        (self.at / "second").mkdir()
        (self.at / "second" / "ne_110m_coastline.shp").write_bytes(shapefile([[(1, 1), (2, 3)]], 3))
        outlines.make(self.at / "second", self.at / "out")
        self.assertEqual(self.read("land")["lines"], [[1000, 1000, 2000, 3000]])
        self.assertFalse(self.read("land")["fill"])
        self.assertFalse((self.at / "out" / "states.json").exists())

    def test_what_it_cannot_read_is_a_sentence(self):
        folder = self.at / "in"
        folder.mkdir()
        with self.assertRaisesRegex(ValueError, "no map data"):
            outlines.make(folder, self.at / "out")
        whole = shapefile([SQUARE])
        for bad in (b"", b"x" * 300, whole[:-9], whole[:150], whole[:144] + struct.pack("<2i", 1, 9999999) + whole[152:]):
            (folder / "ne_10m_land.shp").write_bytes(bad)
            with self.assertRaisesRegex(ValueError, "ne_10m_land.shp"):
                outlines.make(folder, self.at / "out")
        (folder / "ne_10m_land.shp").write_bytes(shapefile([[(500000.0, 6000000.0), (500100.0, 6000000.0)]]))
        with self.assertRaisesRegex(ValueError, "not in degrees"):
            outlines.make(folder, self.at / "out")
        self.assertFalse((self.at / "out" / "land.json").exists())

    def test_by_hand(self):
        made_up_world(self.at / "in")
        done = subprocess.run([sys.executable, "-B", "-m", "kinfolio.outlines", str(self.at / "in"), str(self.at / "out")], cwd=ROOT / "app", capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('"version": "5.1.2"', done.stdout)


class Calls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = tempfile.TemporaryDirectory(prefix="kf-find-")
        cls.addClassCleanup(cls.box.cleanup)
        cls.r = cls.enterClassContext(MapRig(samples=True, addons=Path(cls.box.name) / "out"))

    def total(self, filters):
        return self.r.ask("find/items", filters=filters, limit=1)["total"]

    def test_each_number_is_what_pressing_gives(self):
        r = self.r
        people = [p["id"] for p in r.ask("find/facets", filters={"pairs": False})["person"]]
        lake = r.ask("find/facets", filters={"pairs": False})["place"][0]["id"]
        album = r.ask("thing/new", kind="group", name="Photos of the test", rule={"types": ["photo"]})
        starts = [{}, {"pairs": False}, {"pairs": False, "people": people[:1]}, {"pairs": False, "people": people[:1], "role": "in"}, {"pairs": False, "people": people[:2], "any_person": True}, {"pairs": False, "places": [lake]},
                  {"pairs": False, "types": ["photo"]}, {"pairs": False, "years": [1960, 1979]}, {"pairs": False, "missing": ["place"]}, {"pairs": False, "missing": ["people"], "types": ["photo"]}, {"pairs": False, "words": "lake"},
                  {"pairs": False, "home": "197X"}, {"pairs": False, "sure": "confirmed"}, {"pairs": False, "sure": "suggested"}]
        checked = 0
        for f in starts:
            c = r.ask("find/facets", filters=f, limit=400)
            self.assertEqual(c["total"], self.total(f), f)

            def same(key, value, count, gap=None, **more):
                nonlocal checked
                g = {**f, **more, key: value}
                if gap and gap in g.get("missing", []):
                    g["missing"] = [m for m in g["missing"] if m != gap]
                self.assertEqual(count, self.total(g), (f, key, value))
                checked += 1
            for key, name, gap in (("places", "place", "place"), ("events", "event", "event"), ("groups", "group", None)):
                for row in c[name]:
                    same(key, [row["id"]], row["count"], gap)
            for row in c["person"]:
                if f.get("any_person"):
                    same("people", [row["id"]], row["count"], "people")
                else:
                    same("people", list(dict.fromkeys([*f.get("people", []), row["id"]])), row["count"], "people")
            for row in c["type"]:
                same("types", [row["value"]], row["count"])
            for row in c["year"]:
                if row["value"] is not None:
                    same("years", [row["value"]] * 2, row["count"], "date")
            for row in c["decade"]:
                same("years", [row["value"], row["value"] + 9], row["count"], "date")
            for name, gap, own in (("person", "people", ("people", "role", "any_person")), ("year", "date", ("years",)), ("place", "place", ("places",)), ("event", "event", ("events",)), ("group", "group", ("groups",)), ("title", "title", ()), ("story", "story", ()), ("text", "text", ()), ("exact date", "exact date", ())):
                g = {k: v for k, v in f.items() if k not in own}
                g["missing"] = [*(m for m in f.get("missing", []) if m != gap), gap]
                self.assertEqual(c["missing"][name], self.total(g), (f, gap))
                checked += 1
        self.assertGreater(checked, 500)
        self.assertIn(album["id"], [g["id"] for g in r.ask("find/facets", filters={})["group"]])
        r.ask("many/undo", batch=album["batch"])

    def test_looking_in_one_long_list(self):
        c = self.r.ask("find/facets", filters={}, which=["person"], words="mar")
        self.assertTrue(c["person"])
        self.assertEqual(set(c), {"total", "person"})
        self.assertLess(len(c["person"]), len(self.r.ask("find/facets", filters={})["person"]))       # by any of their names
        with self.assertRaises(Refused):
            self.r.ask("find/facets", filters={}, which=["colour"])
        with self.assertRaises(Refused):
            self.r.ask("find/facets", filters={"colour": "red"})

    def test_the_place_in_the_list(self):
        for sort in ("date", "newest", "added", "name"):
            for f in ({}, {"pairs": False, "types": ["photo"]}):
                rows = self.r.ask("find/items", filters=f, sort=sort, limit=500)["items"]
                for n in {0, 1, len(rows) // 2, len(rows) - 1}:
                    got = self.r.ask("find/position", sha=rows[n]["sha"], filters=f, sort=sort)
                    self.assertEqual(got, {"position": n, "total": len(rows), "before": rows[n - 1]["sha"] if n else None, "after": rows[n + 1]["sha"] if n + 1 < len(rows) else None}, (sort, n))
                marks = self.r.ask("find/marks", filters=f, sort=sort)
                self.assertEqual(marks["total"], len(rows))
                if sort in ("added", "name"):
                    self.assertEqual(marks["marks"], [])
                for m, after in zip(marks["marks"], [*marks["marks"][1:], None]):
                    part = rows[m["offset"]:after["offset"] if after else None]
                    self.assertEqual(len(part), m["count"])
                    self.assertEqual({r["date"] is None for r in part}, {m["year"] is None}, (sort, m))
        self.assertEqual(self.r.ask("find/position", sha="0" * 64, filters={})["position"], None)
        self.assertEqual(self.r.ask("find/all", filters={})["items"], [i["sha"] for i in self.r.ask("find/items", limit=500)["items"]])

    def test_the_keys(self):
        r = self.r
        person, items = r.ask("find/names", words="Marcus", kinds=["person"])["names"][0], r.ask("find/items", limit=5)["items"]
        self.assertEqual(r.ask("rack/list"), {"rack": [None] * 9, "ready": False})
        rack = r.ask("rack/set", number=2, change={"kind": "person", "key": person["id"] + "/wrote"})["rack"]
        self.assertEqual(rack[1]["label"], f"{person['name']} (wrote it)")
        self.assertIn("1978", r.ask("rack/set", number=9, change={"kind": "date", "value": "summer 1978"})["rack"][8]["label"])
        place = r.ask("thing/new", kind="place", name="Test Corner")
        r.ask("rack/set", number=1, change={"kind": "place", "key": place["id"]})
        done = r.ask("many/apply", items=[items[0]["sha"]], changes=[r.ask("rack/list")["rack"][0]["change"]], label="x")
        self.assertEqual(r.ask("rack/has", items=[i["sha"] for i in items]), {"has": {items[0]["sha"]: [1]}})
        r.ask("many/undo", batch=done["batch"])
        self.assertEqual(r.ask("rack/has", items=[items[0]["sha"]]), {"has": {}})
        r.ask("many/undo", batch=place["batch"])
        self.assertIsNone(r.ask("rack/list")["rack"][0])        # gone: the key is empty again
        for wrong in ({"number": 0, "change": None}, {"number": 10, "change": None}, {"number": True, "change": None}, {"number": 1, "change": {"kind": "place", "make": {"name": "New"}}}, {"number": 1, "change": {"kind": "title", "value": "x"}},
                      {"number": 1, "change": {"kind": "place", "key": "l-nothing"}}, {"number": 1, "change": {"kind": "date", "value": "yesterday-ish"}}, {"number": 1, "change": "x"}):
            with self.assertRaises(Refused, msg=wrong):
                r.ask("rack/set", **wrong)
        r.ask("rack/set", number=2, change=None)
        r.ask("rack/set", number=9, change=None)
        self.assertEqual(r.ask("rack/list"), {"rack": [None] * 9, "ready": True})

    def test_the_map(self):
        r, out = self.r, Path(self.box.name) / "out"
        self.assertIsNone(r.ask("places/map")["outlines"])
        self.assertEqual(r.fetch("outlines/land")[0], 404)
        with tempfile.TemporaryDirectory(prefix="kf-find-") as box:
            outlines.make(made_up_world(Path(box) / "in"), out)
        found = r.ask("places/map")
        self.assertEqual(found["outlines"], {"levels": ["land", "borders", "states"], "credit": "Natural Earth", "version": "5.1.2"})
        code, headers, data = r.fetch("outlines/land/5.1.2")
        self.assertEqual((code, headers["Content-Type"], json.loads(data)["level"]), (200, "application/json", "land"))
        for wrong in ("about", "..%2Fland", "land.json", ""):
            self.assertEqual(r.fetch(f"outlines/{wrong}")[0], 404, wrong)
        self.assertTrue(found["places"])
        for p in found["places"]:
            self.assertEqual(p["count"], self.total({"places": [p["id"]]}))
            self.assertTrue(p["radius"] > 0)
        self.assertEqual(found["without"], len(found["nowhere"]))
        place = r.ask("thing/new", kind="place", name="Nowhere yet")
        self.assertIn("Nowhere yet", [p["name"] for p in r.ask("places/map")["nowhere"]])
        r.ask("thing/say", id=place["id"], kind="position", value={"lat": -10.5, "lon": 179.9, "radius": 200}, replace=True)
        self.assertIn(("Nowhere yet", -10.5), [(p["name"], p["lat"]) for p in r.ask("places/map")["places"]])
        r.ask("thing/say", id=place["id"], kind="position", value=None, replace=True)
        self.assertIn("Nowhere yet", [p["name"] for p in r.ask("places/map")["nowhere"]])
        r.ask("many/undo", batch=place["batch"])


if __name__ == "__main__":
    unittest.main()
