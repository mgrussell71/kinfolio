"""The drawn tree: nobody stands on somebody else, every link has its line, and couples stand together. Also: START HERE.html draws it in the same way."""
import json
import random
import re
import unittest

from browser import Browser, edge
from rig import ROOT

CODE = (ROOT / "app" / "ui" / "tree-layout.js").read_text("utf-8")


def person(id_, level, sex="F", born=None):
    return {"id": id_, "level": level, "sex": sex, "born": born}


def birth(child, *parents, how="birth"):
    return [{"child": child, "parent": p, "how": how} for p in parents]


def pair(a, b, **more):
    return {"a": min(a, b), "b": max(a, b), "kind": "married", **more}


def big(seed, most=160):
    """A made-up family as tree/around gives it: ancestors with their brothers and sisters, descendants with partners, and some cousins who married."""
    r, people, parents, partners = random.Random(seed), [person("me", 0, born="1960")], [], []
    row = ["me"]
    for level in range(-1, -5, -1):
        above = []
        for c in row:
            if r.random() < .15 and len(above) > 1:
                f, m = above[0], above[1]           # the same grandparents by two lines
            else:
                f, m = f"f{level}{c}", f"m{level}{c}"
                people += [person(f, level, "M", str(1960 + level * 28)), person(m, level, "F", str(1961 + level * 28))]
                partners.append(pair(f, m))
                above += [f, m]
            parents += birth(c, f, m)
            for i in range(r.randint(0, 2)):
                kin = f"k{i}{c}"
                people.append(person(kin, level + 1, "F", str(1955 + level * 28 + 3 * i)))
                parents += birth(kin, f, m)
        row = above[:10]
    row = ["me"]
    for level in range(1, 5):
        below = []
        for p in row:
            for w in range(r.randint(0, 3)):
                if len(people) >= most:
                    break
                mate = f"w{w}{p}"
                people.append(person(mate, level - 1, "M", "1960"))
                partners.append(pair(p, mate, ended="divorced" if w else None))
                for i in range(r.randint(0, 3)):
                    c = f"c{i}{mate}"
                    people.append(person(c, level, "F", str(1960 + level * 26 + i)))
                    parents += birth(c, p, mate)
                    below.append(c)
        row = below[:9]
    there = {p["id"] for p in people[:most]}
    return {"focus": "me", "people": people[:most], "parents": [x for x in parents if x["child"] in there and x["parent"] in there], "partners": [x for x in partners if x["a"] in there and x["b"] in there]}


@unittest.skipUnless(edge(), "Edge is not on this computer")
class Layout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.edge = Browser()
        cls.b = cls.edge.__enter__()
        cls.addClassCleanup(cls.edge.__exit__)
        cls.b.js(CODE.replace("'use strict';", "") + "; window.layoutTree = layoutTree; true")

    def lay(self, t):
        found = self.b.js(f"(() => {{ const t = {json.dumps(t)}, o = layoutTree(t); return {{ at: Object.fromEntries(o.at), lines: o.lines, W: o.W, H: o.H, box: o.box, "
                          "roads: [...t.parents.map((l) => o.route(l.parent, l.child)), ...t.partners.map((l) => o.route(l.a, l.b))] }; })()")
        at = found["at"]
        self.assertEqual(set(at), {p["id"] for p in t["people"]}, "somebody has no place")
        spots = sorted(((p["y"], p["x"], id_) for id_, p in at.items()))
        for (y, x, a), (y2, x2, b) in zip(spots, spots[1:]):
            self.assertFalse(y == y2 and x2 - x < found["W"], f"{a} and {b} touch")
        self.assertNotIn(None, found["roads"], "a link has no line")
        self.assertNotIn("NaN", json.dumps(found["lines"]))
        for p in t["people"]:
            self.assertEqual(at[p["id"]]["y"] // 1, p["level"] * (at_step(found) if not t.get("whole") else round(abs(at[t["people"][1]["id"]]["y"]) / abs(t["people"][1]["level"]))), "everybody is in the row of their generation")
        return found

    def test_one_alone_and_nobody(self):
        self.assertEqual(self.lay({"focus": "a", "people": [person("a", 0)], "parents": [], "partners": []})["at"], {"a": {"x": 0, "y": 0}})
        self.assertEqual(self.lay({"focus": None, "people": [], "parents": [], "partners": []})["at"], {})

    def test_a_couple_stands_together_with_their_parents_above(self):
        t = {"focus": "a", "people": [person("a", 0, born="1960"), person("old", 0, born="1955"), person("young", 0, born="1964"), person("b", 0, "M"), person("f", -1, "M"), person("m", -1), person("c", 1), person("d", 1)],
             "parents": birth("a", "f", "m") + birth("old", "f", "m") + birth("young", "f", "m") + birth("c", "a", "b") + birth("d", "a", "b"), "partners": [pair("a", "b"), pair("f", "m")]}
        at = self.lay(t)["at"]
        self.assertLess(at["old"]["x"], at["a"]["x"])
        self.assertLess(at["b"]["x"], at["young"]["x"], "the partner stands next to a, not behind the younger sister")
        self.assertLess(at["f"]["x"], at["m"]["x"])
        self.assertAlmostEqual(at["c"]["x"] + at["d"]["x"], at["a"]["x"] + at["b"]["x"], delta=2)

    def test_three_partners_and_children_of_each(self):
        t = {"focus": "a", "people": [person("a", 0), *(person(x, 0, "M", y) for x, y in (("p", "1950"), ("q", "1951"), ("r", "1952"))), *(person(x, 1) for x in "uvwxyz")],
             "parents": birth("u", "a", "p") + birth("v", "a", "p") + birth("w", "a", "q") + birth("x", "a", "q") + birth("y", "a", "r") + birth("z", "a"), "partners": [pair("a", "p", ended="divorced"), pair("a", "q"), pair("a", "r")]}
        found = self.lay(t)
        self.assertEqual(sum(1 for line in found["lines"] if line.get("ended")), 1)
        bars = [(line["d"].split("H")[0].split(" ")[-1]) for line in found["lines"] if line["kind"] == "family" and "H" in line["d"]]
        self.assertGreater(len(set(bars)), 1, "children of different couples hang from different bars")

    def test_half_and_step(self):
        t = {"focus": "a", "people": [person("a", 0), person("half", 0), person("f", -1, "M"), person("m", -1), person("s", -1, "M")],
             "parents": birth("a", "f", "m") + birth("half", "m") + birth("a", "s", how="step"), "partners": [pair("f", "m")]}
        words = [w["text"] for line in self.lay(t)["lines"] for w in line.get("words", [])]
        self.assertEqual(words, ["step"])

    def test_brothers_and_sisters_without_known_parents(self):
        t = {"focus": "a", "people": [person("a", 0, born="1960"), person("b", 0, "M"), person("old", 0, born="1950"), person("young", 0, born="1970"), person("f", -1, "M"), person("m", -1)],
             "parents": birth("a", "f", "m"), "partners": [pair("a", "b"), pair("f", "m")], "siblings": [{"a": "a", "b": "old"}, {"a": "old", "b": "young"}]}
        found = self.lay(t)
        self.assertEqual(sorted(sorted(line["pair"]) for line in found["lines"] if line["kind"] == "sibling"), [["a", "old"], ["old", "young"]])
        self.assertLess(found["at"]["old"]["x"], found["at"]["a"]["x"])
        t["parents"] += birth("old", "f", "m")
        self.assertEqual([line["pair"] for line in self.lay(t)["lines"] if line["kind"] == "sibling"], [["old", "young"]], "with a parent they hang from the parent")

    def test_two_lines_to_the_same_grandparents(self):
        t = {"focus": "a", "people": [person("a", 0), person("f", -1, "M"), person("m", -1), person("g", -2, "M"), person("h", -2)],
             "parents": birth("a", "f", "m") + birth("f", "g", "h") + birth("m", "g", "h"), "partners": [pair("f", "m"), pair("g", "h")]}
        self.lay(t)

    def test_large_ones(self):
        for seed in range(25):
            with self.subTest(seed=seed):
                self.lay(big(seed))

    def test_the_whole_family(self):
        """Cousins with their children, and the families of those who married in: nobody touches, the rows stay rows, and a couple stands together."""
        for seed in range(12):
            with self.subTest(seed=seed):
                t = {**big(seed, 400), "whole": True}
                for n, uncle in enumerate([p["id"] for p in t["people"] if p["id"].startswith("k")][:12]):
                    at = next(p["level"] for p in t["people"] if p["id"] == uncle)
                    t["people"] += [person(f"x{n}", at, "M"), person(f"y{n}", at + 1), person(f"v{n}", at - 1, "M"), person(f"u{n}", at - 1)]
                    t["parents"] += birth(f"y{n}", uncle, f"x{n}") + birth(f"x{n}", f"v{n}", f"u{n}")
                    t["partners"] += [pair(uncle, f"x{n}"), pair(f"v{n}", f"u{n}")]
                found = self.lay(t)
                for n in range(12):
                    if f"x{n}" in found["at"]:
                        self.assertEqual(abs(found["at"][f"v{n}"]["x"] - found["at"][f"u{n}"]["x"]), found["W"] + 18)

    def test_the_viewer_draws_it_in_the_same_way(self):
        part = re.compile(r"// <layout>\n.*// </layout>", re.S)
        viewer = (ROOT / "app" / "viewer" / "viewer.js").read_text("utf-8")
        self.assertEqual(part.search(viewer)[0], part.search(CODE)[0], "copy the part between <layout> and </layout> to app/viewer/viewer.js")


def at_step(found):
    return found["H"] + 66


if __name__ == "__main__":
    unittest.main()
