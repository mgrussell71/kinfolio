"""The chronicle and the clues, without a server: every item has exactly one home in time, so that the parts of each page add up to its total."""
import secrets
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from kinfolio import chronicle, dating, homes  # noqa: E402
from kinfolio.core import Archive, bulk, edtf  # noqa: E402

DATES = {"1978-07-14T10:00:00": "1978-07-14", "1978-07": "1978-07", "1978-07-14/1978-07-16": "1978-07", "1978-22": "1978", "1978~": "1978", "1978-07-30/1978-08-02": "1978",
         "1978-24": "1978", "1979-12-20/1980-01-05": "1979", "1978-08/1979-08": "197X", "196X": "196X", "1961/1967": "196X", "1968/1972": "wide", "19XX": "wide", "../1950": "wide",
         "1950/..": "wide", None: "undated", "1963?": "1963", "2001-01-01": "2001-01-01"}


class Case(unittest.TestCase):
    def setUp(self):
        folder = Path(tempfile.mkdtemp(prefix="kf-time-"))
        self.a = Archive.open(folder)
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.addCleanup(self.a.close)

    def items(self, *those):
        """Made-up photos, only as facts: (name, folder, date or None, tool or None for a person). Their IDs."""
        new, shas = [], []
        for name, folder, date, tool in those:
            sha = secrets.token_hex(32)
            shas.append(sha)
            new.append({"about": sha, "kind": "item", "key": "m-t", "by": "Import", "value": {"name": name, "folder": folder, "path": f"originals/x/{sha}.jpg", "size": 1, "type": "photo"}})
            if date:
                new.append({"about": sha, "kind": "date", "value": date, **({"by": "Ruth"} if not tool else {"tool": tool, "sure": None if tool == "camera" else .7})})
        self.a.write(new)
        return shas


class Chronicle(Case):
    def setUp(self):
        super().setUp()
        shas = self.items(*((f"photo {i}.jpg", "Box", date, None if i % 3 else "folder-name") for i, date in enumerate(DATES)))
        self.sha = dict(zip(DATES, shas, strict=True))

    def test_the_parts_add_up(self):
        seen, a = [], self.a

        def walk(at):
            page = chronicle.page(a, at)
            self.assertEqual(page["total"], len(homes.shas(a, {"home": at})), at)
            if page["level"] == "day":
                seen.extend(homes.shas(a, {"home": at}))
                return
            self.assertEqual(page["total"], sum(p["count"] for p in page["parts"]) + sum(s["count"] for s in page["shelves"]) + page["undated"], at)
            for part in page["parts"]:
                self.assertEqual(part["count"], part["sure"] + part["about"] + part["guess"], part)
                self.assertTrue(part["cover"] and set(part["cover"]) <= set(homes.shas(a, {"home": part["at"]})), part)
                walk(part["at"])
            for shelf in page["shelves"]:
                inside = homes.shas(a, {"home": shelf["home"]})
                self.assertEqual(shelf["count"], len(inside), shelf["home"])
                seen.extend(inside)
        walk("")
        seen += homes.shas(a, {"home": "undated"})
        self.assertEqual(sorted(seen), sorted(self.sha.values()), "everything once, and nothing twice")
        ruler = chronicle.ruler(a)
        self.assertEqual((ruler["total"], ruler["undated"], ruler["wide"]), (len(DATES), 1, 4))
        self.assertEqual(chronicle.page(a, "1965")["maybe"], 4)
        self.assertEqual(set(homes.shas(a, {"home": "?1965"})), {self.sha[d] for d in ("196X", "1961/1967", "19XX", "1950/..")})

    def test_events_and_neighbours(self):
        event = self.a.new("event", "Summer at the lake", by="Ruth")
        for date in ("1978-07-14T10:00:00", "1978-07-14/1978-07-16"):
            self.a.say(self.sha[date], "event", key=event, by="Ruth")
        self.a.new("event", "Some day", by="Ruth")
        found = chronicle.events(self.a)
        self.assertEqual([e["name"] for e in found], ["Summer at the lake", "Some day"], "without a time: last")
        self.assertEqual((found[0]["home"], found[0]["date"], found[0]["own_date"], found[0]["count"], found[1]["home"]), ("1978-07", "1978-07-14/1978-07-16", False, 2, "undated"))
        page = chronicle.page(self.a, "1978")
        self.assertEqual([e["id"] for e in page["events"]], [event])
        self.assertEqual((page["before"], page["after"], page["up"]), ("1963", "1979", "197X"))
        self.assertEqual((chronicle.page(self.a, "1963")["before"], chronicle.page(self.a, "200X")["after"]), (None, None))

    def test_a_year_with_only_a_birth_is_there_and_earlier_leads_to_it(self):
        ida, omar = self.a.new("person", "Ida", by="Ruth", born="1936-06-14"), self.a.new("person", "Omar", by="Ruth", born="1940")
        page = chronicle.page(self.a, "1963")
        self.assertEqual((page["before"], chronicle.page(self.a, "1940")["before"]), ("1940", "1936"))
        whole = chronicle.page(self.a)
        self.assertEqual([(p["at"], p["count"], p["milestones"]) for p in whole["parts"]][:2], [("193X", 0, 1), ("194X", 0, 1)])
        self.assertEqual([p["at"] for p in chronicle.page(self.a, "1936-06")["parts"]], ["1936-06-14"])

    def test_a_chronicle_of_one_person_has_only_their_events_and_milestones(self):
        ida, omar = self.a.new("person", "Ida", by="Ruth", born="1936-06-14"), self.a.new("person", "Omar", by="Ruth", born="1940")
        lake, fair = (self.a.new("event", n, by="Ruth", date="1978") for n in ("At the lake", "The fair"))
        one, two = self.sha["1978-07"], self.sha["1978-22"]
        for sha, person, event in ((one, ida, lake), (two, omar, fair)):
            self.a.say(sha, "person", key=f"{person}/in", by="Ruth")
            self.a.say(sha, "event", key=event, by="Ruth")
        page = chronicle.page(self.a, "", {"people": [ida]})
        self.assertEqual(([e["name"] for e in page["events"]], [m["people"][0]["name"] for m in page["milestones"]], page["total"]), (["At the lake"], ["Ida"], 1))
        self.assertEqual([p["at"] for p in page["parts"]], ["193X", "197X"])
        self.assertEqual(chronicle.page(self.a, "1978", {"people": [ida]})["before"], "1936")
        self.assertEqual(chronicle.page(self.a, "", {"types": ["video"]})["parts"], [], "films: nobody's birthday is one")
        self.assertEqual(len(chronicle.page(self.a, "", {"pairs": False})["milestones"]), 2, "without the backs of scans it is still the whole family")

    def test_a_span_claims_no_more_than_it_has_to(self):
        for first, last, date in ((19590601, 19590630, "1959-06"), (19590601, 19590629, "1959-06-01/1959-06-29"), (19590101, 19591231, "1959"), (19600101, 19691231, "196X"), (19500101, 19691231, "1950/1969"),
                                  (19780601, 19780831, "1978-06/1978-08"), (19780714, 19780714, "1978-07-14"), (20240201, 20240229, "2024-02")):
            self.assertEqual(chronicle.as_date(first, last), date)
            self.assertEqual(edtf.span(date)[:2], (first, last))


class Dating(Case):
    def test_stretches(self):
        for first, last, date in ((19670101, 19791112, "1967/1979-11-12"), (0, 19791231, "../1979"), (19670601, 99991231, "1967-06/.."), (19600101, 19691231, "196X"), (19780701, 19780731, "1978-07"),
                                  (19780714, 19780714, "1978-07-14"), (19780101, 19781231, "1978"), (19780714, 19781231, "1978-07-14/1978"), (19780201, 19780228, "1978-02")):
            self.assertEqual(dating.stretch(first, last), date)
            self.assertEqual(edtf.span(date)[:2], (first, last))

    def test_a_large_stack_is_only_what_it_says(self):
        self.items(*((f"p{i:03}.jpg", "Big/inside" if 230 <= i < 245 else "Big", "1970", "camera" if i >= 245 else "folder-name") for i in range(260)))
        found = dating.stacks(self.a)
        self.assertEqual((found["total"], found["waiting"]), (2, 245))
        stack = next(s for s in found["stacks"] if s["folder"] == "Big")
        self.assertEqual((stack["count"], len(stack["choice"]["items"]), len(stack["cover"])), (230, 230, 6))
        left = stack["choice"]["items"].pop(3)      # one was unticked
        self.assertEqual(bulk.apply(self.a, stack["choice"]["items"], {"kind": "date", "value": "1971"}, by="Ruth")["changed"], 229)
        self.assertEqual({(f, d): n for f, d, n in self.a.db.execute("SELECT folder, date, count(*) FROM items GROUP BY 1, 2")}, {("Big", "1971"): 229, ("Big", "1970"): 16, ("Big/inside", "1970"): 15})
        self.assertEqual(next(s for s in dating.stacks(self.a)["stacks"] if s["folder"] == "Big")["choice"]["items"], [left], "it waits still")

    def test_what_stands_in_between_in_the_folder(self):
        two, ten, eleven = self.items(("scan 2.jpg", "Box", "1950", None), ("scan 10.jpg", "Box", None, None), ("scan 11.jpg", "Box", "1952", None))
        self.assertEqual({(c["sha"], c["text"].split(" it ")[0]) for c in dating.clues(self.a, [ten])["clues"] if c["kind"] == "neighbour"}, {(two, "The one before"), (eleven, "The one after")})

    def test_who_is_in_it_narrows_the_time_and_a_guess_proves_nothing(self):
        photo, guessed, other = self.items(("a 1.jpg", "Box", None, None), ("a 2.jpg", "Box", "1902", "folder-name"), ("b.jpg", "Else", "1901", "folder-name"))
        petra, hugo = self.a.new("person", "Petra", by="Ruth", born="1967-05-03", died="2001"), self.a.new("person", "Hugo", by="Ruth", born="1920~")
        self.assertEqual(dating.clues(self.a, [photo]), {"clues": [], "between": None, "contradict": False, "guesses": []})
        for one in (petra, hugo):
            self.a.say(photo, "person", key=f"{one}/in", by="Ruth")
        found = dating.clues(self.a, [photo])
        self.assertEqual((found["between"]["date"], found["contradict"]), ("1967-05-03/2001", False))
        self.assertTrue(next(c for c in found["clues"] if c["id"] == hugo)["soft"], "about 1920 proves nothing")
        self.a.say(photo, "person", key=f"{self.a.new('person', 'Odette', by='Ruth', died='1950')}/in", by="Ruth")
        found = dating.clues(self.a, [photo])
        self.assertEqual((found["between"], found["contradict"]), (None, True))
        self.a.write([{"about": other, "kind": "person", "key": f"{petra}/in", "value": True, "tool": "faces", "sure": .4}])
        self.assertEqual([c for c in dating.clues(self.a, [other])["clues"] if not c["soft"]], [], "a face that only looks like her")
        self.assertEqual([g["when"] for g in dating.clues(self.a, [guessed])["guesses"]], ["1902"])


if __name__ == "__main__":
    unittest.main()
