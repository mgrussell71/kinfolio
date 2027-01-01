"""The calls of the chronicle, events, dating and the slideshow, on the sample family."""
import unittest

from rig import Refused, Rig

NOTHING = "e-0000000000000000"


class Time(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rig = Rig(samples=True)
        cls.rig.__enter__()
        cls.addClassCleanup(cls.rig.__exit__, None, None, None)

    def ask(self, name, /, **values):
        return self.rig.ask(name, **values)

    def refused(self, name, words, /, **values):
        with self.assertRaises(Refused) as caught:
            self.ask(name, **values)
        self.assertIn(words, str(caught.exception.answer))
        self.assertLess(caught.exception.code, 500)

    def event(self, name):
        return next(e for e in self.ask("event/list")["events"] if e["name"] == name)

    # ---- the chronicle

    def test_every_page_adds_up_and_agrees_with_the_grid(self):
        walked = []

        def walk(at, filters):
            page = self.ask("time/page", at=at, filters=filters)
            self.assertEqual(page["total"], self.ask("find/items", filters={"pairs": False, **filters, "home": at}, limit=1)["total"], at)
            walked.append(at)
            if page["level"] != "day":
                self.assertEqual(page["total"], sum(p["count"] for p in page["parts"] + page["shelves"]) + page["undated"], at)
            for part in page["parts"]:
                self.assertEqual(bool(part["cover"]), part["count"] > 0 and bool(self.ask("find/items", filters={**filters, "home": part["at"], "types": ["photo", "video"]}, limit=1)["total"]), part["at"])
                walk(part["at"], filters)
        walk("", {})
        self.assertGreater(len(walked), 20)
        ida = self.ask("find/names", words="Ida", kinds=["person"])["names"][0]["id"]
        walk("", {"people": [ida]})

    def test_the_page_of_1978(self):
        page = self.ask("time/page", at="1978")
        self.assertEqual((page["level"], page["title"], page["up"]), ("year", "1978", "197X"))
        lake = next(e for e in page["events"] if e["name"] == "Summer at the lake")
        self.assertEqual(lake["place"]["name"], "Lake house")
        self.assertTrue(lake["cover"] and lake["cover"][0]["sha"] and lake["faces"])
        self.assertTrue(page["people"] and page["people"][0]["name"] and page["places"])
        self.refused("time/page", "", at="1978-13")
        self.refused("time/page", "filters", at="", filters=3)

    def test_the_ruler_counts_what_the_chronicle_counts(self):
        ruler, page = self.ask("time/ruler"), self.ask("time/page")
        self.assertEqual((ruler["total"], ruler["undated"]), (page["total"], page["undated"]))
        for year, sure, about, guess in ruler["years"]:
            self.assertEqual(self.ask("find/items", filters={"home": str(year)}, limit=1)["total"], sure + about + guess)

    def test_stories_in_order_of_time(self):
        found = self.ask("time/stories")
        self.assertTrue(found["stories"])
        first = found["stories"][0]
        self.assertTrue({"sha", "text", "by", "item", "people", "home", "more"} <= set(first))
        self.assertEqual(self.ask("time/stories", filters={"home": first["home"]})["stories"][0]["key"], first["key"])

    def test_some_stories_of_each_part(self):
        for i in self.ask("find/items", filters={"home": "2006"}, limit=3)["items"]:
            self.ask("item/story", sha=i["sha"], text="A long day.")
        found = self.ask("time/stories", each=2)
        self.assertEqual(found["total"], self.ask("time/stories")["total"])
        self.assertEqual(sum(found["counts"].values()), self.ask("time/stories", limit=500)["total"] - self.ask("time/stories", filters={"home": "undated"})["total"])
        in_2006 = self.ask("time/stories", filters={"home": "2006"})["total"]
        self.assertGreater(in_2006, 1)
        self.assertEqual(self.ask("time/stories", each=1, filters={"home": "200X"})["counts"]["2006"], in_2006)
        self.assertEqual(len([s for s in self.ask("time/stories", each=1, filters={"home": "200X"})["stories"] if s["home"].startswith("2006")]), 1)

    def test_a_date_as_it_is_typed(self):
        self.assertEqual(self.ask("time/read", text="summer 1978")["when"], "summer 1978")
        self.assertEqual(self.ask("time/read", first=19780701, last=19780731)["date"], "1978-07")
        self.assertEqual(self.ask("time/read", first=0, last=19781231)["date"], "../1978")
        self.refused("time/read", "", text="once upon a time")
        self.refused("time/read", "two days", first=19781231, last=19780101)
        self.refused("time/read", "two days", first=19780231, last=19781201)

    # ---- events

    def test_events_narrowed_by_words_person_and_place(self):
        every = self.ask("event/list")
        firsts = [e["first"] for e in every["events"] if e["first"]]
        self.assertEqual(firsts, sorted(firsts))
        lake = self.event("Summer at the lake")
        for narrow in ({"words": "lake"}, {"words": "summer 1978"}, {"place": lake["place"]["id"]}, {"person": lake["faces"][0]["id"]}):
            self.assertIn(lake["id"], [e["id"] for e in self.ask("event/list", **narrow)["events"]], narrow)
        self.assertEqual(self.ask("event/list", words="zeppelin")["total"], 0)

    def test_one_event(self):
        got = self.ask("event/get", id=self.event("Summer at the lake")["id"])
        self.assertEqual(sum(d["count"] for d in got["days"]), got["event"]["count"])
        for day in got["days"]:
            self.assertEqual(self.ask("find/items", filters={"events": [got["event"]["id"]], "home": day["home"]}, limit=1)["total"], day["count"], day)
        self.assertTrue(got["people"][0]["here"] >= got["people"][-1]["here"] >= 1)
        self.assertEqual(self.ask("event/get", id=got["before"]["id"])["after"]["id"], got["event"]["id"])
        self.assertTrue(all(s["day"] in {d["home"] for d in got["days"]} for s in got["stories"]))
        self.refused("event/get", "", id=NOTHING)

    def test_a_new_event_with_photos_and_a_new_place_is_one_step(self):
        shas, places = [i["sha"] for i in self.ask("find/items", limit=4)["items"]], len(self.ask("find/facets")["place"])
        made = self.ask("event/new", name="A made-up fair", date="May 1971", place={"name": "Fair ground"}, note="It rained.", items=shas)
        got = self.ask("event/get", id=made["id"])["event"]
        self.assertEqual((got["count"], got["when"], got["place"]["name"], got["note"]), (4, "May 1971", "Fair ground", "It rained."))
        self.ask("many/undo", batch=made["batch"])
        self.refused("event/get", "", id=made["id"])
        self.assertNotIn("A made-up fair", [e["name"] for e in self.ask("event/list")["events"]])
        self.assertEqual(len(self.ask("find/facets")["place"]), places)
        self.refused("event/new", "Type a name", name=" ")
        self.refused("event/new", "", name="Never", items=["x"])
        self.assertNotIn("Never", [e["name"] for e in self.ask("event/list")["events"]])

    # ---- dating

    def test_the_stacks_hold_every_photo_that_waits(self):
        found = self.ask("dating/stacks", limit=100)
        self.assertEqual(sum(s["count"] for s in found["stacks"]), found["waiting"])
        for stack in found["stacks"]:
            self.assertEqual(len(stack["choice"]["items"]), stack["count"])
            got = self.ask("dating/clues", **stack["choice"])
            for clue in got["clues"]:
                self.assertLessEqual(clue["first"], clue["last"])
            if got["between"]:
                hard = [c for c in got["clues"] if not c["soft"]]
                self.assertEqual((got["between"]["first"], got["between"]["last"]), (max(c["first"] for c in hard), min(c["last"] for c in hard)))
        self.refused("dating/clues", "")

    def test_dating_a_stack_changes_no_answer_of_a_person(self):
        stack = self.ask("dating/stacks")["stacks"][0]
        done = self.ask("many/apply", **stack["choice"], changes=[{"kind": "date", "value": "June 1971"}], label="Date", different="leave")
        self.assertEqual(done["changed"], stack["count"])
        self.assertTrue(all(self.ask("item/get", sha=s)["when"] == "June 1971" for s in stack["choice"]["items"]))
        self.assertNotIn(stack["key"], [s["key"] for s in self.ask("dating/stacks", limit=100)["stacks"]])
        again = self.ask("many/apply", **stack["choice"], changes=[{"kind": "date", "value": "1999"}], label="Date", different="leave")
        self.assertEqual(again["changed"], 0, "a person's date is never changed here")
        self.ask("many/undo", batch=done["batch"])
        self.assertIn(stack["key"], [s["key"] for s in self.ask("dating/stacks", limit=100)["stacks"]])

    # ---- the slideshow

    def test_the_slideshow_is_the_same_in_any_parts(self):
        whole = self.ask("show/slides", limit=300)
        shown = [s["row"]["sha"] for s in whole["slides"] if "row" in s]
        self.assertEqual(len(shown), whole["total"])
        self.assertEqual(whole["slides"][0]["card"], "year")
        for size in (1, 7):
            parts, offset = [], 0
            while offset < whole["total"]:
                parts += self.ask("show/slides", limit=size, offset=offset)["slides"]
                offset += size
            self.assertEqual(parts, whole["slides"], size)
        self.assertEqual(self.ask("show/slides", **{"from": shown[5]})["offset"], 5)
        self.assertIn("Summer at the lake", [s.get("title") for s in whole["slides"]])
        year = self.ask("show/slides", year=1978, limit=1)["slides"]
        self.assertTrue(year[-1]["home"].startswith("1978"), year)
        self.assertEqual(self.ask("show/slides", items=shown[:3])["total"], 3)
        self.assertEqual(self.ask("show/slides", filters={"home": "1901"}), {"total": 0, "offset": 0, "slides": []})
        self.refused("show/slides", "Choose", items="x")


class Empty(unittest.TestCase):
    def test_an_empty_archive(self):
        with Rig() as r:
            page = r.ask("time/page")
            self.assertEqual((page["total"], page["parts"], page["events"]), (0, [], []))
            self.assertEqual(r.ask("time/ruler")["first"], None)
            self.assertEqual((r.ask("event/list")["total"], r.ask("dating/stacks")["total"], r.ask("show/slides")["total"], r.ask("time/stories")["total"]), (0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
