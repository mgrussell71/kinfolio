"""One item, places, events and albums, many at once, the questions that wait, and the AI tools: each call with its result, its refusals and its undo."""
import shutil
import unittest

from rig import ROOT, Rig
from test_knowledge_people import NOBODY, NOTHING, Known as _Known


class OneItem(_Known):
    def test_one_correction_has_an_undo(self):
        i = next(i for i in self.ask("find/items", limit=200)["items"] if i["date_status"] == "stated")
        done = self.ask("item/say", sha=i["sha"], kind="date", value="about 1950", replace=True)
        self.assertEqual(self.ask("item/get", sha=i["sha"])["date"]["when"], "about 1950")
        self.ask("many/undo", batch=done["batch"])
        self.assertEqual(self.ask("item/get", sha=i["sha"])["date"]["when"], i["when"])

    def photo(self, n=0, **filters):
        return self.ask("find/items", filters={"types": ["photo"], **filters}, limit=100)["items"][n]["sha"]

    def test_saying_and_taking_away(self):
        sha = self.photo(5)
        self.assertEqual(self.ask("item/say", sha=sha, kind="title", value="  The   blue boat ")["answer"]["value"], "The blue boat")
        self.assertEqual(self.ask("item/say", sha=sha, kind="date", value="summer 1987")["answer"]["when"], "summer 1987")
        self.assertEqual(self.ask("item/get", sha=sha)["when"], "summer 1987")
        for kind in ("title", "date", "note", "describe"):
            self.assertIsNone(self.ask("item/say", sha=sha, kind=kind, value="")["answer"], kind)
        self.assertIsNone(self.ask("item/get", sha=sha)["date"])
        self.refused("item/say", "could not read", sha=sha, kind="date", value="once")
        self.refused("item/say", "can't keep", sha=sha, kind="item", value="x")
        self.refused("item/say", "not a text", sha=sha, kind="title", value={"a": 1})
        self.refused("item/say", "not in this archive", sha=NOTHING, kind="title", value="x")
        self.refused("item/get", "not in this archive", sha=["x"])

    def test_confirm_reject_and_settle(self):
        rows = self.ask("review/list", kind="date")["rows"]
        sha = rows[0]["about"]
        self.assertEqual(self.ask("item/confirm", sha=sha, kind="date")["answer"]["status"], "confirmed")
        sha = rows[1]["about"]
        refused = self.ask("item/reject", sha=sha, kind="date")["answer"]
        self.assertTrue(refused is None or refused["value"] != rows[1]["value"])
        settle = self.ask("find/items", filters={"status": "to be settled"})["items"][0]["sha"]
        got = self.ask("item/get", sha=settle)["title"]
        self.assertEqual({c["value"] for c in got["choices"]}, {"On the pier", "Holiday"})
        self.assertEqual(self.ask("item/settle", sha=settle, kind="title", value="On the pier")["answer"]["status"], "confirmed")
        self.refused("item/confirm", "nothing to confirm", sha=sha, kind="note")
        self.refused("item/confirm", "can't answer", sha=sha, kind="item")
        self.refused("item/reject", "missing", sha=sha, kind="person")

    def test_the_history_in_words(self):
        sha = self.photo(8)
        self.ask("item/say", sha=sha, kind="title", value="First")
        self.ask("item/say", sha=sha, kind="title", value="Second")
        facts = self.ask("item/history", sha=sha)["facts"]
        self.assertEqual([(f["says"], f["state"]) for f in facts[:2]], [("Title: Second", "counts"), ("Title: First", "replaced")])
        self.assertTrue(facts[-1]["says"].startswith("Added as") or any(f["says"].startswith("Added as") for f in facts))
        self.ask("item/take-back", sha=sha, fact=facts[0]["id"])
        self.assertEqual(self.ask("item/get", sha=sha)["title"]["value"], "First")
        now = self.ask("item/history", sha=sha)["facts"]
        self.assertEqual((now[0]["says"], now[1]["state"]), ("Taken back: Title: Second", "taken back"))
        self.refused("item/take-back", "already", sha=sha, fact=facts[0]["id"])
        added = next(f for f in facts if f["kind"] == "item")
        self.assertFalse(added["back"])
        self.refused("item/take-back", "file itself", sha=sha, fact=added["id"])
        self.refused("item/take-back", "history", sha=sha, fact="nothing")
        self.ask("item/take-back", sha=sha, fact=now[0]["id"])      # taking back what was taken back
        self.assertEqual(self.ask("item/get", sha=sha)["title"]["value"], "Second")
        for item in self.ask("find/items", limit=100)["items"]:      # nothing unreadable anywhere
            for f in self.ask("item/history", sha=item["sha"])["facts"]:
                self.assertTrue(f["says"] and "{" not in f["says"] and "p-" not in f["says"] and "None" not in f["says"], f["says"])

    def test_stories(self):
        sha = self.photo(9)
        made = self.ask("item/story", sha=sha, text="It rained all day.\n\nWe played cards.")
        self.assertTrue(made["key"].startswith("s-"))
        self.ask("who/set", by="Omar")
        try:
            again = self.ask("item/story", sha=sha, key=made["key"], text="It rained all week.")
            self.assertEqual((again["answer"]["status"], again["answer"]["by"], again["key"]), ("confirmed", "Omar", made["key"]))
        finally:
            self.ask("who/set", by="Elena", me=self.person("Elena Marsh"))
        self.assertEqual(self.ask("item/story", sha=sha, key=made["key"], text=" ")["answer"], None)
        self.assertEqual(self.ask("item/get", sha=sha)["stories"], [])
        self.refused("item/story", "not there any more", sha=sha, key=made["key"], text="x")
        self.refused("item/story", "Write the story", sha=sha, text="")

    def test_linking(self):
        sha, ida = self.photo(10), self.person("Ida Vale")
        done = self.ask("item/link", sha=sha, kind="person", id=ida, role="about")
        link = next(n for n in done["links"] if n["id"] == ida and n["role"] == "about")
        self.assertEqual((link["word"], link["status"]), ("mother", "confirmed"))
        new = self.ask("item/link", sha=sha, kind="event", name="Picnic")
        self.assertIn("Picnic", [n["name"] for n in new["links"]])
        self.ask("many/undo", batch=new["batch"])
        self.assertEqual(self.ask("thing/list", kind="event", words="Picnic")["total"], 0)
        left = self.ask("item/unlink", sha=sha, kind="person", id=ida, role="about")["links"]
        self.assertNotIn(("about", ida), [(n["role"], n["id"]) for n in left])
        self.refused("item/unlink", "not linked", sha=sha, kind="person", id=ida, role="about")
        self.refused("item/link", "Choose in it", sha=sha, kind="person", id=ida, role="painted")
        self.refused("item/link", "not a place", sha=sha, kind="place", id=ida)
        self.refused("item/link", "type a name", sha=sha, kind="place")
        self.refused("item/link", "not in this archive", sha=sha, kind="person", id=NOBODY)

    def test_what_is_near(self):
        found = {"around": 0, "alike": 0, "pair": 0, "similar": 0}
        self.assertEqual(self.rig.finish(self.ask("groups/scenes"))["state"], "done")
        for item in self.ask("find/items", limit=100)["items"]:
            near = self.ask("item/near", sha=item["sha"])
            for kind in ("around", "alike", "similar"):
                self.assertNotIn(item["sha"], [r["sha"] for r in near[kind]])
                self.assertLessEqual(len(near[kind]), 24)
                found[kind] += len(near[kind])
            found["pair"] += near["pair"] is not None
        self.assertTrue(all(found.values()), found)


class Things(_Known):
    def id_of(self, kind, name):
        return self.ask("thing/list", kind=kind, words=name)["things"][0]["id"]

    def test_lists(self):
        for kind, n in (("place", 3), ("event", 2), ("group", 0)):
            got = self.ask("thing/list", kind=kind)
            self.assertEqual((got["total"], len(got["things"])), (n, n))
        events = self.ask("thing/list", kind="event")["things"]
        self.assertEqual([e["when"] for e in events], ["June 1959", "July 1978"], "events by date")
        self.assertTrue(all(e["cover"]["type"] == "photo" and e["first"] <= e["last"] for e in events))
        self.assertEqual(self.ask("thing/list", kind="event", limit=1, offset=1)["things"][0]["id"], events[1]["id"])
        self.refused("thing/list", "Choose places", kind="person")

    def test_one_of_them(self):
        lake, holiday = self.id_of("place", "Lake house"), self.id_of("event", "Summer")
        got = self.ask("thing/get", id=holiday)
        self.assertEqual((got["kind"], got["date"]["when"], got["place"]), ("event", "July 1978", {"id": lake, "name": "Lake house"}))
        self.assertEqual(got["count"], sum(y["count"] for y in got["years"]) + got["undated"])
        self.assertTrue(got["people"][0]["here"])
        place = self.ask("thing/get", id=lake)
        self.assertEqual((place["position"]["radius"], place["events"][0]["id"]), (400, holiday))
        self.refused("thing/get", "not in this archive", id="l-aaaaaaaaaaaaaaaa")
        self.refused("thing/get", "doesn't know", id=self.person("Ida Vale"))

    def test_making_correcting_joining_removing(self):
        attic = self.ask("thing/new", kind="place", name="The attic", note="Hot in summer")["id"]
        self.assertEqual(self.ask("thing/get", id=attic)["note"], "Hot in summer")
        self.refused("thing/new", "not on the map", kind="place", name="Nowhere", lat=200, lon=1)
        self.refused("thing/new", "two numbers", kind="place", name="Nowhere", lat="north", lon=1)
        self.refused("thing/new", "could not read", kind="event", name="Nowhere", date="once")
        self.refused("thing/new", "not a place", kind="event", name="Nowhere", place=self.person("Ida Vale"))
        self.refused("thing/new", "filter", kind="group", name="Nowhere", rule={"colour": "red"})
        for kind in ("place", "event", "group"):
            self.assertEqual(self.ask("thing/list", kind=kind, words="Nowhere")["total"], 0)
        party = self.ask("thing/new", kind="event", name="Party", date="about 1970", place=attic)["id"]
        self.assertEqual(self.ask("thing/say", id=party, kind="date", value="June 1971")["answer"]["when"], "June 1971")
        self.assertIsNone(self.ask("thing/say", id=party, kind="place", value="")["answer"])
        self.assertIsNone(self.ask("thing/get", id=party)["place"])
        self.refused("thing/say", "can't keep", id=party, kind="position", value={"lat": 1, "lon": 1})
        self.refused("thing/say", "Type a name", id=party, kind="name", value="")
        self.assertEqual(self.ask("thing/also", id=attic, name="Upstairs")["also"], ["Upstairs"])
        self.assertEqual(self.ask("thing/list", kind="place", words="upst")["things"][0]["id"], attic)
        lake = self.id_of("place", "Lake house")
        self.refused("thing/join", "same kind", extra=party, keep=lake)
        joined = self.ask("thing/join", extra=attic, keep=lake)
        self.assertEqual(self.ask("thing/get", id=attic)["id"], lake)
        self.ask("many/undo", batch=joined["batch"])
        self.assertEqual(self.ask("thing/get", id=attic)["name"], "The attic")
        self.ask("thing/remove", id=party)
        self.refused("thing/get", "any more", id=party)
        self.ask("thing/back", id=party)
        self.assertEqual(self.ask("thing/get", id=party)["name"], "Party")
        self.refused("thing/back", "never knew", id="e-aaaaaaaaaaaaaaaa")

    def test_joining_keeps_the_photos_and_what_only_the_other_one_knew(self):
        lake = next(p for p in self.ask("thing/list", kind="place", sort="count")["things"] if p["lat"])
        count = lambda id_: self.ask("find/items", filters={"places": [id_]})["total"]  # noqa: E731
        before = count(lake["id"])
        house = self.ask("thing/new", kind="place", name="The boathouse")["id"]
        joined = self.ask("thing/join", extra=lake["id"], keep=house)
        got = self.ask("thing/get", id=house)
        self.assertEqual((got["name"], got["position"]["lat"], count(house)), ("The boathouse", lake["lat"], before))
        self.ask("thing/say", id=house, kind="position", value={"lat": -60, "lon": 100, "radius": 100}, replace=True)
        self.assertLess(count(house), before, "a place that moves doesn't stay behind under the name it was joined with")
        self.ask("thing/say", id=house, kind="position", value={"lat": lake["lat"], "lon": lake["lon"], "radius": lake["radius"]}, replace=True)
        self.assertEqual(count(house), before)
        self.ask("many/undo", batch=joined["batch"])
        self.ask("thing/remove", id=house)
        self.assertEqual(count(lake["id"]), before)
        # two that both have a position: the photos of both spots stay
        other = next(p for p in self.ask("thing/list", kind="place", sort="count")["things"] if p["lat"] and p["id"] != lake["id"])
        there = count(other["id"])
        self.assertTrue(there)
        joined = self.ask("thing/join", extra=other["id"], keep=lake["id"])
        self.assertEqual(count(lake["id"]), before + there)
        self.ask("many/undo", batch=joined["batch"])
        self.assertEqual((count(lake["id"]), count(other["id"])), (before, there))

    def test_a_place_moves_goes_and_comes_back_with_its_photos(self):
        lake = next(p for p in self.ask("thing/list", kind="place", sort="count")["things"] if p["lat"])
        count = lambda: self.ask("find/items", filters={"places": [lake["id"]]})["total"]  # noqa: E731
        before, spots = count(), self.ask("places/unnamed")["total"]
        self.assertTrue(before)
        self.ask("thing/say", id=lake["id"], kind="position", value={"lat": -60, "lon": 100, "radius": 100}, replace=True)
        self.assertLess(count(), before)
        self.assertGreater(self.ask("places/unnamed")["total"], spots)
        self.ask("thing/say", id=lake["id"], kind="position", value={"lat": lake["lat"], "lon": lake["lon"], "radius": lake["radius"]}, replace=True)
        self.assertEqual(count(), before)
        self.ask("thing/remove", id=lake["id"])
        self.ask("thing/back", id=lake["id"])
        self.assertEqual((count(), self.ask("places/suggest")["suggested"]), (before, 0))

    def test_undoing_a_small_place_gives_its_photos_back_to_the_large_one(self):
        lake = next(p for p in self.ask("thing/list", kind="place", sort="count")["things"] if p["lat"])
        count = lambda id_: self.ask("find/items", filters={"places": [id_]})["total"]  # noqa: E731
        before = count(lake["id"])
        shas = [i["sha"] for i in self.ask("find/items", filters={"places": [lake["id"]]}, limit=200)["items"]]
        spot = next(g for g in (self.ask("item/get", sha=s) for s in shas) if g["lat"])
        pier = self.ask("thing/new", kind="place", name="The pier", lat=spot["lat"], lon=spot["lon"], radius=20)
        self.assertTrue(count(pier["id"]))
        self.assertLess(count(lake["id"]), before)
        self.ask("many/undo", batch=pier["batch"])
        self.assertEqual(count(lake["id"]), before)
        self.ask("many/redo", batch=pier["batch"])
        self.assertTrue(count(pier["id"]))
        self.ask("many/undo", batch=pier["batch"])

    def test_unnamed_spots(self):
        lake = next(p for p in self.ask("thing/list", kind="place", sort="count")["things"] if p["lat"])
        self.ask("thing/say", id=lake["id"], kind="position", value={"lat": lake["lat"] + .01, "lon": lake["lon"], "radius": 50}, replace=True)
        spot = next(s for s in self.ask("places/unnamed")["spots"] if lake["id"] in [n["id"] for n in s["near"]])
        self.assertTrue(spot["items"] and 0 < spot["near"][0]["metres"] < 5000)
        self.ask("thing/say", id=lake["id"], kind="position", value={"lat": lake["lat"], "lon": lake["lon"], "radius": lake["radius"]}, replace=True)


class Many(_Known):
    def test_plan_apply_undo_redo(self):
        party = self.ask("thing/new", kind="event", name="Party")["id"]
        all_ = self.ask("find/items", filters={"types": ["photo"]}, limit=200)["items"]
        choice = {"filters": {"types": ["photo"]}, "without": [all_[0]["sha"]]}
        change = [{"kind": "event", "key": party}, {"kind": "person", "key": self.person("Ida Vale") + "/about"}]
        plan = self.ask("many/plan", **choice, changes=change)
        self.assertEqual((plan["items"], plan["new"], plan["different_count"]), (len(all_) - 1, 2 * (len(all_) - 1), 0))
        done = self.ask("many/apply", **choice, changes=change)
        self.assertEqual((done["changed"], done["left"]), (plan["new"], 0))
        count = lambda: self.ask("find/items", filters={"events": [party]})["total"]  # noqa: E731
        self.assertEqual(count(), len(all_) - 1)
        self.assertEqual(self.ask("many/plan", **choice, changes=change)["new"], 0)
        self.assertEqual(self.ask("many/recent")["changes"][0]["label"], "Party, Ida Vale")
        self.ask("many/undo", batch=done["batch"])
        self.assertEqual(count(), 0)
        self.refused("many/undo", "already undone", batch=done["batch"])
        self.ask("many/redo", batch=done["batch"])
        self.assertEqual(count(), len(all_) - 1)
        self.refused("many/redo", "isn't undone", batch=done["batch"])
        self.refused("many/undo", "doesn't know", batch="b-x")

    def test_new_things_go_with_the_undo(self):
        shas = [i["sha"] for i in self.ask("find/items", limit=3)["items"]]
        changes = [{"kind": "event", "make": {"name": "Regatta", "date": "summer 1987"}}, {"kind": "place", "make": {"name": "The old pier"}}, {"kind": "person", "make": {"name": "Wilma Tern", "role": "about"}}]
        self.assertEqual(self.ask("many/plan", items=shas, changes=changes)["new"], 9)
        there = lambda: [[t["name"] for t in self.ask("thing/list", kind=k, words=w)["things"]] for k, w in (("event", "Regatta"), ("place", "The old pier"))] + [self.ask("tree/list", words="Wilma")["total"]]  # noqa: E731
        self.assertEqual(there(), [[], [], 0], "looking makes nothing")
        done = self.ask("many/apply", items=shas, changes=changes, label="Regatta")
        self.assertEqual((done["changed"], there()), (9, [["Regatta"], ["The old pier"], 1]))
        event = self.ask("thing/get", id=self.ask("thing/list", kind="event", words="Regatta")["things"][0]["id"])
        self.assertEqual((event["count"], event["place"]["name"], event["date"]["when"]), (3, "The old pier", "summer 1987"))
        self.ask("many/undo", batch=done["batch"])
        self.assertEqual(there(), [[], [], 0], "nothing empty is left")
        self.ask("many/redo", batch=done["batch"])
        self.assertEqual(there(), [["Regatta"], ["The old pier"], 1])
        self.ask("many/undo", batch=done["batch"])
        self.refused("many/apply", "Type a name", items=shas, changes={"kind": "event", "make": {"name": " "}})

    def test_a_date_for_many_leaves_what_the_camera_and_people_said(self):
        items = self.ask("find/items", limit=200)["items"]
        stated = [i for i in items if i["date_status"] == "stated"]
        loose = [i for i in items if i["date_status"] == "suggested"]
        self.assertTrue(stated and loose)
        shas = [i["sha"] for i in stated + loose]
        plan = self.ask("many/plan", items=shas, changes={"kind": "date", "value": "summer 1987"})
        self.assertEqual((plan["different_count"], plan["new"]), (len(stated), len(loose)))
        self.assertTrue(all(d["row"]["sha"] == d["about"] and d["when"] for d in plan["different"]))
        done = self.ask("many/apply", items=shas, changes={"kind": "date", "value": "summer 1987"})
        self.assertEqual((done["changed"], done["left"]), (len(loose), len(stated)))
        self.ask("many/undo", batch=done["batch"])
        done = self.ask("many/apply", items=shas, changes={"kind": "date", "value": "summer 1987"}, different="replace")
        self.assertEqual((done["changed"], done["left"]), (len(shas), 0))
        self.ask("many/undo", batch=done["batch"])
        self.assertEqual([i["date"] for i in self.ask("find/items", limit=200)["items"]], [i["date"] for i in items])

    def test_somebody_who_is_there_by_face_can_be_taken_off_many(self):
        ida = self.person("Ida Vale")
        shas = [i["sha"] for i in self.ask("find/items", filters={"people": [ida], "role": "in"}, limit=200)["items"]]
        change = {"kind": "person", "key": f"{ida}/in", "no": True}
        plan = self.ask("many/plan", items=shas, changes=change)
        self.assertEqual((plan["new"] + plan["different_count"], plan["same"]), (len(shas), 0))
        done = self.ask("many/apply", items=shas, changes=change, different="replace")
        self.assertEqual(self.ask("find/items", filters={"people": [ida], "role": "in"})["total"], 0)
        self.ask("many/undo", batch=done["batch"])
        self.assertEqual(self.ask("find/items", filters={"people": [ida], "role": "in"})["total"], len(shas))

    def test_nothing_never_means_everything(self):
        change = {"kind": "title", "value": "Everything"}
        self.refused("many/apply", "Choose one or more items", changes=change)
        self.refused("many/apply", "no items", changes=change, items=[])
        self.refused("many/apply", "no items", changes=change, filters={"words": "zzzzzz"})
        self.refused("many/apply", "not in this archive", changes=change, items=[NOTHING])
        sha = self.ask("find/items")["items"][0]["sha"]
        self.refused("many/apply", "Choose what to say", items=[sha], changes=[])
        self.refused("many/apply", "can't change", items=[sha], changes={"kind": "item", "value": "x"})
        self.refused("many/apply", "Choose the event", items=[sha], changes={"kind": "event"})
        self.refused("many/apply", "Choose leave", items=[sha], changes=change, different="maybe")
        self.refused("many/apply", "could not read", items=[sha], changes={"kind": "date", "value": "x"})
        self.assertEqual(self.ask("find/items", filters={"words": "Everything"})["total"], 0)

    def test_offered_groups(self):
        offers = self.ask("groups/offers", kinds=["folder", "day", "event", "place", "people", "alike"])["groups"]
        self.assertTrue({"folder", "event", "people", "alike"} <= {g["kind"] for g in offers}, {g["kind"] for g in offers})
        for g in offers:
            inside = self.ask("groups/items", key=g["key"])
            self.assertEqual((len(inside["items"]), len(inside["rows"])), (g["count"], g["count"]), g["key"])
            self.assertTrue(g["cover"][0]["sha"] in inside["items"])
        self.refused("groups/items", "doesn't know", key="event|x")
        self.refused("groups/items", "doesn't know", key="colour|red")
        self.refused("groups/offers", "doesn't offer", kinds=["colour"])
        self.assertEqual(self.rig.finish(self.ask("groups/scenes"))["state"], "done")
        self.ask("groups/offers", kinds=["scene"])

    def test_albums(self):
        shas = [i["sha"] for i in self.ask("find/items", limit=5)["items"]]
        album = self.ask("groups/save", name="For Grandma", items=shas, note="Print these")
        got = self.ask("thing/get", id=album["group"])
        self.assertEqual((got["count"], got["note"], got["name"]), (5, "Print these", "For Grandma"))
        self.ask("many/undo", batch=album["batch"])
        self.assertEqual(self.ask("thing/list", kind="group", words="Grandma")["total"], 0)
        rule = {"to": 1960}
        old = self.ask("groups/save", name="Before 1961", rule=rule)["group"]
        n = self.ask("find/items", filters=rule)["total"]
        listed = next(g for g in self.ask("thing/list", kind="group")["things"] if g["id"] == old)
        self.assertEqual((listed["count"], listed["rule"], self.ask("thing/get", id=old)["count"]), (n, rule, n))
        self.assertTrue(listed["cover"])
        self.refused("groups/save", "Choose one or more items", name="Empty")
        self.refused("groups/save", "Type a name", items=shas)
        self.refused("groups/save", "at least one filter", name="All", rule={"pairs": False})
        self.refused("thing/say", "itself", id=old, kind="rule", value={"groups": [old]})


class Review(_Known):
    def test_counts_and_rows(self):
        counts = self.ask("review/counts")
        for kind, n in counts["suggested"].items():
            got = self.ask("review/list", kind=kind)
            self.assertEqual((got["total"], len(got["rows"])), (n, min(n, 60)), kind)
            for r in got["rows"]:
                self.assertTrue(r["says"] and "{" not in r["says"] and r["why"] and (r["item"] or r["subject"]), r)
        self.assertEqual(sum(counts["settle"].values()), self.ask("review/list", status="to be settled")["total"])
        row = self.ask("review/list", status="to be settled", kind="title")["rows"][0]
        self.assertEqual({c["says"] for c in row["choices"]}, {"Title: On the pier", "Title: Holiday"})
        self.refused("review/list", "Choose the suggestions", status="all")

    def test_yes_and_no_with_one_undo(self):
        before = self.ask("review/counts")["suggested"]
        rows = self.ask("review/list", kind="date")["rows"][:3]
        done = self.ask("review/answer", rows=[rows[0], rows[1], {**rows[2], "no": True}])
        self.assertEqual((done["changed"], done["left"]), (3, 0))
        self.assertLessEqual(self.ask("review/counts")["suggested"].get("date", 0), before["date"] - 2)
        self.assertEqual(self.ask("many/recent")["changes"][0]["label"], "2 suggestions confirmed, 1 refused")
        self.ask("many/undo", batch=done["batch"])
        self.assertEqual(self.ask("review/counts")["suggested"], before)
        self.refused("review/answer", "not there any more", rows=[{"about": NOTHING, "kind": "date", "value": "1987"}])
        self.refused("review/answer", "Choose one", rows="all")

    def test_settling(self):
        row = self.ask("review/list", status="to be settled", kind="title")["rows"][0]
        self.refused("review/settle", "Choose one of", about=row["about"], kind="title")
        self.ask("review/settle", about=row["about"], kind="title", key="", value="Holiday")
        self.assertEqual(self.ask("item/get", sha=row["about"])["title"]["status"], "confirmed")


class Tools(unittest.TestCase):
    """With the real folder of tools: nothing there reads text or handwriting, and that is what it says."""

    @classmethod
    def setUpClass(cls):
        cls.rig = Rig(samples=True)
        cls.rig.__enter__()
        cls.addClassCleanup(cls.rig.__exit__)

    ask, refused = _Known.ask, _Known.refused

    def test_what_is_here_and_what_is_not(self):
        tools = {t["job"]: t for t in self.ask("tools/status")["tools"]}
        self.assertEqual((tools["faces"]["state"], tools["faces"]["waiting"]), ("ready", 0))
        for job in ("text", "handwriting", "describe", "speech"):
            if tools[job]["state"] == "ready":      # somebody added one
                continue
            self.assertEqual((tools[job]["state"], tools[job]["waiting"], bool(tools[job]["why"])), ("not on this drive", 0, True))
            self.refused("tools/run", "not on this drive", job=job)
            self.refused("tools/compare", "not on this drive", job=job, name="newer")
        for t in tools.values():
            self.assertTrue(self.ask("tools/guide", name=t["guide"])["text"].startswith("# "), t["guide"])
        for name in ("../DESIGN.md", "..\\DESIGN.md", "nothing.md", "C:\\x.md", "faces"):
            self.refused("tools/guide", "no such guide", name=name)
        self.refused("tools/run", job="cooking")

    def test_scenes_and_what_would_be_sent(self):
        self.assertEqual(self.rig.finish(self.ask("tools/run", job="scenes"))["state"], "done")
        self.assertEqual({t["job"]: t["waiting"] for t in self.ask("tools/status")["tools"]}["scenes"], 0)
        shas = [i["sha"] for i in self.ask("find/items", filters={"types": ["photo"]}, limit=2)["items"]]
        sent = self.ask("tools/will-send", items=shas)["items"]
        self.assertEqual(([s["sha"] for s in sent], all(s["bytes"] > 0 for s in sent)), (shas, True))
        self.refused("tools/will-send", "not in this archive", items=[NOTHING])


ADDON = """import json, sys
for line in sys.stdin:
    ask = json.loads(line)
    print(json.dumps({"id": ask["id"], "suggestions": [{"kind": "text", "value": "Dear all, the boat came in", "sure": 0.6}]}), flush=True)
"""


class AddOn(unittest.TestCase):
    """A made-up handwriting reader, in a copy of the tools folder: the calls work with a tool that is there."""

    def test_reading_comparing_and_online(self):
        import json
        import tempfile
        from pathlib import Path
        from rig import family
        from kinfolio import web
        from kinfolio.core import paths
        if not web.CALLS:
            web.load()
        folder = Path(tempfile.mkdtemp(prefix="kf-rig-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        family(folder)
        for name, online in (("made-up", False), ("far-away", True)):
            (folder / "tools" / "addons" / name).mkdir(parents=True)
            (folder / "tools" / "addons" / name / "run.py").write_text(ADDON, "utf-8")
            (folder / "tools" / "addons" / name / "addon.json").write_text(json.dumps({"name": name, "version": "1", "job": "handwriting", "command": ["{python}", "run.py"], "online": online}), "utf-8")
        real, k = paths.tool, web.Desk(ROOT, folder, {}, "x")
        paths.tool = lambda *parts: folder.joinpath("tools", *parts) if parts[0] == "addons" else real(*parts)
        self.addCleanup(setattr, paths, "tool", real)
        k.open()
        self.addCleanup(k.close)

        def finish(job):
            import time
            end = time.monotonic() + 60
            while time.monotonic() < end:
                now = next(j for j in k.jobs.list() if j["id"] == job["job"])
                if now["state"] in ("done", "failed", "stopped"):
                    return now
                time.sleep(.05)
        tool = next(t for t in k.answer("tools/status", {})["tools"] if t["job"] == "handwriting")
        self.assertEqual((tool["state"], {t["name"]: t["online"] for t in tool["tools"]}), ("ready", {"made-up": False, "far-away": True}))
        shas = [i["sha"] for i in k.answer("find/items", {"filters": {"types": ["photo"]}, "limit": 2})["items"]]
        for online in (None, False, "yes"):
            with self.assertRaisesRegex(web.CoreError, "over the internet"):
                k.answer("tools/run", {"job": "handwriting", "name": "far-away", "items": shas, "online": online})
        done = finish(k.answer("tools/run", {"job": "handwriting", "name": "made-up", "items": shas}))
        self.assertEqual((done["state"], done["result"]["items"], done["result"]["suggestions"], done["error"]), ("done", 2, 2, None))
        rows = k.answer("review/list", {"kind": "text"})["rows"]
        self.assertEqual({(r["about"], r["why"], r["says"]) for r in rows}, {(s, "draft", "Text: Dear all, the boat came in") for s in shas})
        k.answer("review/answer", {"rows": rows[:1]})
        done = finish(k.answer("tools/compare", {"job": "handwriting", "name": "made-up"}))
        self.assertEqual((done["state"], done["result"]["items"], done["result"]["new"]), ("done", 1, 1.0))
        with self.assertRaisesRegex(web.CoreError, "over the internet"):
            k.answer("tools/compare", {"job": "handwriting", "name": "far-away"})


if __name__ == "__main__":
    unittest.main()
