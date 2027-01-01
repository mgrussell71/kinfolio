"""The family tree, one person, naming faces, and reading stories: each call with its result, its refusals and its undo."""
import unittest

from rig import Refused, Rig

NOBODY, NOTHING = "p-aaaaaaaaaaaaaaaa", "0" * 64


class Known(unittest.TestCase):
    """A class with one made-up family for all its tests. Each test leaves it as it found it, or uses people of its own."""

    @classmethod
    def setUpClass(cls):
        cls.rig = Rig(samples=True)
        cls.rig.__enter__()
        cls.addClassCleanup(cls.rig.__exit__)

    def ask(self, name, /, **what):
        return self.rig.ask(name, **what)

    def refused(self, name, words="", /, **what):
        """A sentence for the page (400), never a fault of ours (500)."""
        with self.assertRaises(Refused) as no:
            self.ask(name, **what)
        self.assertEqual((no.exception.code, no.exception.answer["code"]), (400, "say"), no.exception)
        self.assertIn(words, no.exception.answer["error"])

    def person(self, name):
        return next(p["id"] for p in self.ask("tree/list", words=name)["people"] if p["name"] == name)

    def quiet(self):
        """Wait until the work in the background is over."""
        for job in self.ask("jobs/list")["jobs"]:
            self.assertNotEqual(self.rig.finish({"job": job["id"]})["state"], "failed", job)


class Tree(Known):
    def test_a_parent_child_partner_and_sister_with_undo(self):
        new = self.ask("person/new", name="  Bram   Quill ", sex="m", born="about 1890")
        bram = new["person"]["id"]
        self.assertEqual((new["person"]["name"], new["person"]["sex"], new["person"]["years"]), ("Bram Quill", "M", "born about 1890"))
        sister = self.ask("tree/link", person=bram, **{"as": "sibling"}, name="Nobody Quill")       # nobody said who their parents are: that is fine
        self.assertEqual([p["name"] for p in self.ask("person/life", person=bram)["family"]["siblings"]], ["Nobody Quill"])
        self.ask("many/undo", batch=sister["batch"])
        self.assertEqual(self.ask("tree/list", words="Nobody Quill")["total"], 0, "nothing half made is left")
        self.refused("tree/link", "could not read", person=bram, **{"as": "partner"}, name="Nobody Quill", **{"from": "some day"})
        self.refused("tree/link", "Choose", person=bram, **{"as": "cousin"}, name="Nobody Quill")
        self.refused("tree/link", "Choose by birth", person=bram, **{"as": "child"}, name="Nobody Quill", how="found")
        self.refused("tree/link", "not in this archive", person=NOBODY, **{"as": "child"}, name="Nobody Quill")
        self.refused("tree/link", "Type a name", person=bram, **{"as": "child"})
        self.assertEqual(self.ask("tree/list", words="Nobody Quill")["total"], 0)
        wife = self.ask("tree/link", person=bram, **{"as": "partner"}, name="Ada Quill", sex="F", **{"from": "June 1912"})["other"]["id"]
        clementine = self.person("Clementine Quill")
        self.ask("tree/link", person=bram, **{"as": "child"}, other=clementine, **{"with": wife})
        family = self.ask("person/life", person=clementine)["family"]
        self.assertEqual({p["name"] for p in family["parents"]}, {"Bram Quill", "Ada Quill"})
        self.assertEqual(self.ask("tree/relation", person=bram)["word"], "great-grandfather")
        self.refused("tree/link", "own ancestor", person=clementine, **{"as": "child"}, other=bram)
        self.refused("tree/link", "own ancestor", person=self.person("Ida Vale"), **{"as": "child"}, other=bram)
        self.refused("tree/link", "two people", person=bram, **{"as": "child"}, other=bram)
        sister = self.ask("tree/link", person=clementine, **{"as": "sibling"}, name="Dora Quill", sex="F")
        self.assertEqual({p["name"]: p["how"] for p in self.ask("person/life", person=clementine)["family"]["siblings"]}, {"Dora Quill": "full"})
        self.ask("many/undo", batch=sister["batch"])
        self.assertEqual((self.ask("person/life", person=clementine)["family"]["siblings"], self.ask("tree/list", words="Dora Quill")["total"]), ([], 0))
        ended = self.ask("tree/link", person=wife, **{"as": "partner"}, other=bram, ended="divorced", to="1920")
        link = self.ask("person/life", person=bram)["family"]["partners"][0]["how"]
        self.assertEqual((link["from"], link["to"], link["ended"], link["kind"]), ("1912-06", "1920", "divorced", "married"))
        self.ask("many/undo", batch=ended["batch"])
        self.assertNotIn("ended", self.ask("person/life", person=bram)["family"]["partners"][0]["how"])
        self.ask("tree/unlink", person=bram, other=clementine)
        self.ask("tree/unlink", person=clementine, other=wife)
        self.assertEqual(self.ask("person/life", person=clementine)["family"]["parents"], [])
        self.refused("tree/unlink", "not parent and child", person=bram, other=clementine)

    def test_what_the_file_says_stays_when_a_couple_is_corrected(self):
        ida, marcus = self.person("Ida Vale"), self.person("Marcus Marsh")
        before = next(p for p in self.ask("person/life", person=ida)["family"]["partners"] if p["id"] == marcus)["how"]
        done = self.ask("tree/link", person=marcus, **{"as": "partner"}, other=ida, to="2010")
        now = next(p for p in self.ask("person/life", person=ida)["family"]["partners"] if p["id"] == marcus)["how"]
        self.assertEqual(now, {**before, "to": "2010"})
        self.ask("many/undo", batch=done["batch"])

    def test_what_is_known_about_a_link_stays_when_it_isnt_said(self):
        one = self.ask("person/new", name="Pia Finch")["person"]["id"]
        two = self.ask("tree/link", person=one, **{"as": "partner"}, name="Rolf Finch", kind="partners")["other"]["id"]
        self.ask("tree/link", person=two, **{"as": "partner"}, other=one, to="1950")
        how = self.ask("person/life", person=one)["family"]["partners"][0]["how"]
        self.assertEqual((how["kind"], how["to"]), ("partners", "1950"))
        child = self.ask("tree/link", person=one, **{"as": "child"}, name="Nils Finch", how="adopted")["other"]["id"]
        self.ask("tree/link", person=one, **{"as": "child"}, other=child, **{"with": two})
        self.assertEqual({p["name"]: p["how"] for p in self.ask("person/life", person=child)["family"]["parents"]}, {"Pia Finch": "adopted", "Rolf Finch": "birth"})
        self.ask("tree/link", person=child, **{"as": "parent"}, other=one, how="foster")
        self.assertEqual({p["name"]: p["how"] for p in self.ask("person/life", person=child)["family"]["parents"]}["Pia Finch"], "foster")

    def test_family_tree_files(self):
        trees = self.ask("tree/files")["trees"]
        self.assertEqual((len(trees), trees[0]["people"]), (1, 25))
        self.assertTrue(trees[0]["brought"])
        self.refused("tree/bring", "not in the archive", sha=NOTHING)
        again = self.rig.finish(self.ask("tree/bring", sha=trees[0]["sha"]))
        self.assertEqual((again["state"], again["result"]["new"], again["result"]["batch"]), ("done", 0, None))


class OnePerson(Known):
    def test_correcting_and_who_said_it(self):
        p = self.ask("person/new", name="Tilda Finch")["person"]["id"]
        self.assertEqual(self.ask("person/say", person=p, kind="born", value="summer 1901")["answer"]["when"], "summer 1901")
        self.assertEqual(self.ask("person/life", person=p)["about"]["born"]["by"], "Elena")
        self.assertEqual(self.ask("person/say", person=p, kind="born", value="")["answer"], None)
        self.assertNotIn("born", self.ask("person/life", person=p)["about"])
        self.assertEqual(self.ask("person/say", person=p, kind="born", value="1901")["answer"]["value"], "1901")
        self.refused("person/say", "could not read", person=p, kind="born", value="long ago")
        self.refused("person/say", "Type a name", person=p, kind="name", value=" ")
        self.refused("person/say", "female or male", person=p, kind="sex", value="x")
        self.refused("person/say", "can't keep", person=p, kind="is", value="place")
        self.refused("person/say", "not in this archive", person=NOBODY, kind="note", value="x")
        self.refused("person/say", "missing", kind="note", value="x")
        self.refused("person/new", "Type a name", name="  ")

    def test_nothing_is_nothing_also_when_the_family_tree_file_said_it_too(self):
        p = self.person("Walter Vale")
        self.assertEqual(self.ask("person/say", person=p, kind="born", value="1940")["answer"]["value"], "1940")
        self.assertEqual(self.ask("person/say", person=p, kind="born", value="")["answer"], None)
        self.assertEqual(self.ask("tree/list", words="Walter Vale")["people"][0]["years"], "")
        self.assertEqual(self.ask("person/say", person=p, kind="born", value="1939-02-02")["answer"]["status"], "confirmed")

    def test_two_people_disagree_and_one_settles_it(self):
        p = self.ask("person/new", name="Otto Finch", born="1905")["person"]["id"]
        self.ask("who/set", by="Omar")
        try:
            answer = self.ask("person/say", person=p, kind="born", value="1906")["answer"]
            self.assertEqual((answer["status"], [c["when"] for c in answer["choices"]]), ("to be settled", ["1905", "1906"]))
            self.assertEqual(len(self.ask("person/life", person=p)["about"]["born"]["choices"]), 2)
            row = next(r for r in self.ask("review/list", status="to be settled", kind="born")["rows"] if r["about"] == p)
            self.assertEqual((row["subject"], row["says"]), ({"id": p, "name": "Otto Finch", "kind": "person"}, "Born: 1906"))
            self.ask("review/settle", about=p, kind="born", value="1905")
            self.assertEqual(self.ask("person/life", person=p)["about"]["born"]["status"], "confirmed")
            self.assertEqual(self.ask("person/say", person=p, kind="born", value="1907", replace=True)["answer"]["status"], "confirmed")
        finally:
            self.ask("who/set", by="Elena", me=self.person("Elena Marsh"))

    def test_other_names_joining_and_removing(self):
        keep, extra = (self.ask("person/new", name=n)["person"]["id"] for n in ("Greta Finch", "Margarete Finch"))
        self.assertEqual(self.ask("person/also", person=keep, name="Gretel")["also"], ["Gretel"])
        sha = self.ask("find/items", filters={"types": ["photo"]})["items"][3]["sha"]
        self.ask("item/link", sha=sha, kind="person", id=extra)
        self.refused("person/join", "already the same", extra=keep, keep=keep)
        self.refused("person/join", "parent or grandparent", extra=self.person("Ida Vale"), keep=self.person("Elena Marsh"))
        joined = self.ask("person/join", extra=extra, keep=keep)
        self.assertEqual((joined["person"]["id"], joined["person"]["count"]), (keep, 1))
        self.assertEqual(self.ask("person/life", person=extra)["also"], ["Gretel", "Margarete Finch"])
        self.refused("person/also", "was joined", person=keep, name="Margarete Finch", no=True)
        self.assertIn(keep, [p["id"] for p in self.ask("item/get", sha=sha)["links"]])
        self.ask("item/confirm", sha=sha, kind="person", key=f"{keep}/in")      # it is written under the other ID
        self.ask("item/unlink", sha=sha, kind="person", id=keep, role="in")
        self.assertNotIn(keep, [p["id"] for p in self.ask("item/get", sha=sha)["links"]])
        self.ask("many/undo", batch=joined["batch"])
        self.ask("person/say", person=extra, kind="born", value="about 1920")
        again = self.ask("person/join", extra=extra, keep=keep)
        self.assertEqual((again["person"]["born"], self.ask("person/life", person=keep)["about"]["born"]["when"]), ("1920~", "about 1920"), "what only the other one knew is not lost")
        self.ask("many/undo", batch=again["batch"])
        self.assertIsNone(self.ask("person/life", person=keep)["person"]["born"])
        self.assertEqual(self.ask("tree/list", words="Margarete Finch")["people"][0]["id"], extra)
        self.assertEqual(self.ask("person/also", person=keep, name="Gretel", no=True)["also"], [])
        self.ask("person/remove", person=keep)
        self.refused("person/life", person=keep)
        self.assertEqual(self.ask("person/back", person=keep)["person"]["name"], "Greta Finch")
        self.refused("person/back", "never knew", person=NOBODY)

    def test_places_company_and_the_chosen_picture(self):
        ida = self.person("Ida Vale")
        lake, photos = self.ask("find/names", words="Lake house", kinds=["place"])["names"][0]["id"], self.ask("find/items", filters={"people": [ida], "types": ["photo"]}, limit=3)["items"]
        for photo in photos:
            self.ask("item/link", sha=photo["sha"], kind="place", id=lake)
        there = self.ask("person/places", person=ida)["places"]
        self.assertTrue(there)
        for p in there:
            self.assertEqual(p["count"], self.ask("find/items", filters={"people": [ida], "places": [p["id"]], "pairs": False})["total"], p["name"])
            self.assertTrue(p["cover"]["sha"])
        with_ = self.ask("person/together", person=ida)["people"]
        self.assertEqual([p["together"] for p in with_], sorted((p["together"] for p in with_), reverse=True))
        self.assertEqual(with_[0]["together"], self.ask("find/items", filters={"people": [ida, with_[0]["id"]], "role": "in", "pairs": False})["total"])
        self.assertNotIn(ida, [p["id"] for p in with_])
        known = self.ask("faces/suggested", person=ida)["people"][0]["known"]
        self.ask("person/portrait", person=ida, sha=known[-1]["sha"], face=known[-1]["face"])
        self.assertEqual(self.rig.fetch(f"portrait/{ida}")[2], self.rig.fetch(f"face/{known[-1]['sha']}/{known[-1]['face']}")[2])
        self.assertEqual(self.ask("review/list", status="to be settled", kind="portrait")["total"], 0)
        self.refused("person/portrait", "no such face", person=ida, sha=known[0]["sha"], face="f-aaaaaaaaaaaaaaaa")
        self.ask("person/portrait", person=ida)
        self.assertEqual(self.rig.fetch(f"portrait/{ida}")[0], 200)

    def test_an_event_without_a_date_is_in_a_life_by_its_photos(self):
        ida = self.ask("tree/list", words="Ida Vale")["people"][0]["id"]
        item = next(i for i in self.ask("find/items", filters={"people": [ida]}, limit=50)["items"] if i["date"])
        made = self.ask("thing/new", kind="event", name="A day without a date")
        done = self.ask("item/link", sha=item["sha"], kind="event", id=made["id"])
        those = [e for c in self.ask("person/life", person=ida)["chapters"] for e in c["events"] if e["id"] == made["id"]]
        self.assertEqual([e["date"] for e in those], [item["date"]])
        self.ask("many/undo", batch=done["batch"])
        self.ask("many/undo", batch=made["batch"])

    def test_stories_and_writings(self):
        everything = self.ask("person/stories", limit=100)
        self.assertEqual(everything["total"], len(everything["stories"]))
        boat = next(s for s in everything["stories"] if s["key"] == "s-boat")
        self.assertEqual((boat["kind"], boat["by"], boat["more"], boat["item"]["title"] is not None), ("story", "Ruth", False, True))
        self.assertFalse([s for s in everything["stories"] if s["item"]["name"].lower().endswith(".ged")], "a family tree file is no writing")
        parts = [self.ask("person/stories", limit=1, offset=n)["stories"][0] for n in range(everything["total"])]
        self.assertEqual([(s["sha"], s["key"]) for s in parts], [(s["sha"], s["key"]) for s in everything["stories"]])
        self.assertEqual([s["key"] for s in self.ask("person/stories", words="blue tin")["stories"]], ["s-boat"])
        self.assertEqual(self.ask("person/stories", words="blue tin", kind="writing")["total"], 0)
        writings = self.ask("person/stories", person=self.person("Ida Vale"), kind="writing")["stories"]
        self.assertIn("wrote", [p["role"] for s in writings for p in s["people"] if p["name"] == "Ida Vale"])
        self.assertTrue(all(s["kind"] == "writing" and s["key"] is None for s in writings))
        self.refused("person/stories", "Choose", kind="poem")


class Faces(Known):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for _ in range(3):      # in the sample family every face has a suggestion: refuse those of two people, so that some are nobody's
            for one in cls.rig.ask("faces/suggested")["people"][1:3]:
                cls.rig.ask("faces/refuse", person=one["person"]["id"], faces=[{"sha": f["sha"], "face": f["face"]} for f in one["faces"]])
            for job in cls.rig.ask("jobs/list")["jobs"]:
                cls.rig.finish({"job": job["id"]})

    def test_naming_a_group_and_taking_it_back(self):
        before = self.ask("faces/state")
        self.assertTrue(before["available"])
        self.assertEqual(before["waiting"], 0)
        first = self.ask("faces/groups", limit=50)
        self.assertEqual((first["total"], sum(g["count"] for g in first["groups"])), (before["groups"], before["unnamed"]), "every unnamed face can be reached")
        self.assertEqual([g["count"] for g in first["groups"]], sorted((g["count"] for g in first["groups"]), reverse=True))
        group = first["groups"][0]
        self.assertTrue(all(0 < g["sure"] < 1 for x in first["groups"] for g in x["guesses"]))
        self.assertTrue(any(x["guesses"] for x in first["groups"]))
        done = self.ask("faces/name", faces=[{"sha": f["sha"], "face": f["face"]} for f in group["faces"]], name="Una Vale")
        self.assertEqual((done["person"]["name"], done["person"]["count"], done["left"]), ("Una Vale", len({f["sha"] for f in group["faces"]}), 0))
        self.quiet()
        self.assertLess(self.ask("faces/state")["unnamed"], before["unnamed"])
        self.ask("many/undo", batch=done["batch"])
        self.quiet()
        self.assertEqual((self.ask("faces/state")["unnamed"], self.ask("tree/list", words="Una Vale")["total"]), (before["unnamed"], 0))
        self.assertEqual(self.ask("faces/groups", limit=1)["groups"][0]["key"], group["key"])

    def test_is_this_ida(self):
        every = self.ask("faces/suggested")
        self.assertEqual(every["total"], len(every["people"]))
        one = every["people"][0]
        self.assertEqual(len(one["faces"]), one["count"])
        self.assertTrue(1 <= len(one["known"]) <= 3)
        face = {n: one["faces"][-1][n] for n in ("sha", "face")}
        done = self.ask("faces/refuse", faces=[face], person=one["person"]["id"])
        self.quiet()
        now = next(f for f in self.ask("item/get", sha=face["sha"])["faces"] if f["face"] == face["face"])
        self.assertNotEqual(now["who"], one["person"]["id"])
        self.ask("many/undo", batch=done["batch"])
        self.quiet()
        yes = self.ask("faces/name", faces=[face], person=one["person"]["id"])
        now = next(f for f in self.ask("item/get", sha=face["sha"])["faces"] if f["face"] == face["face"])
        self.assertEqual((now["who"], now["status"]), (one["person"]["id"], "confirmed"))
        self.ask("many/undo", batch=yes["batch"])

    def test_refusals(self):
        self.refused("faces/name", "not there any more", faces=[{"sha": NOTHING, "face": "f-x"}], name="Una")
        self.refused("faces/name", "Choose one or more", faces="all", name="Una")
        face = self.ask("faces/groups")["groups"][0]["faces"][0]
        self.refused("faces/name", "who it is", faces=[face])
        self.refused("faces/name", "not in this archive", faces=[face], person=NOBODY)
        self.refused("faces/mark", "outside", sha=face["sha"], box=[.9, .9, "x", .1])
        self.refused("faces/mark", "outside", sha=face["sha"], box=[2, .9, .1, .1])
        self.refused("faces/mark", "not in this archive", sha=NOTHING, box=[.1, .1, .1, .1])
        self.assertEqual(self.ask("tree/list", words="Una")["total"], 0)

    def test_a_box_by_hand_strangers_and_no_face(self):
        sha = next(i["sha"] for i in self.ask("find/items", filters={"types": ["photo"]}, limit=100)["items"] if not i["faces"])
        made = self.ask("faces/mark", sha=sha, box=[.4, .3, .1, .15], name="Wilma Vale")
        got = self.ask("item/get", sha=sha)
        self.assertEqual([(f["face"], f["name"], [round(b, 2) for b in f["box"]]) for f in got["faces"]], [(made["face"], "Wilma Vale", [.4, .3, .1, .15])])
        self.assertIn("Wilma Vale", [n["name"] for n in got["links"]])
        self.assertEqual(self.rig.fetch(f"face/{sha}/{made['face']}")[0], 200)
        again = self.ask("faces/mark", sha=sha, box=[.41, .31, .1, .15])
        self.assertIn(again["face"], [f["face"] for f in self.ask("item/get", sha=sha)["faces"]], "a box around the same face is that face")
        self.assertEqual(len(self.ask("item/get", sha=sha)["faces"]), 1)
        self.ask("faces/name", faces=[{"sha": sha, "face": again["face"]}], person="stranger")
        got = self.ask("item/get", sha=sha)
        self.assertEqual((got["faces"][0]["who"], [n for n in got["links"] if n["kind"] == "person"]), ("stranger", []))
        gone = self.ask("faces/none", sha=sha, face=again["face"])
        self.assertEqual(self.ask("item/get", sha=sha)["faces"], [])
        self.ask("many/undo", batch=gone["batch"])
        self.assertEqual(len(self.ask("item/get", sha=sha)["faces"]), 1)
        self.ask("who/set", by="Omar")      # Elena drew it; Omar says that it is no face
        try:
            self.ask("faces/none", sha=sha, face=again["face"])
        finally:
            self.ask("who/set", by="Elena", me=self.person("Elena Marsh"))
        got = self.ask("item/get", sha=sha)
        self.assertEqual((got["faces"], got["settle"]), ([], 0))
        self.quiet()

    def test_somebody_taken_out_of_a_photo_and_named_again(self):
        ida = self.person("Ida Vale")
        nobody = self.ask("faces/suggested", person=self.person("Walter Vale"))["people"][0]
        self.assertEqual((nobody["count"], nobody["faces"], nobody["known"]), (0, [], []))
        face = self.ask("faces/suggested", person=ida)["people"][0]["known"][0]
        off = self.ask("item/unlink", sha=face["sha"], kind="person", id=ida, role="in")
        got = self.ask("item/get", sha=face["sha"])
        self.assertNotIn(ida, [n["id"] for n in got["links"]])
        self.quiet()
        self.ask("faces/name", faces=[{"sha": face["sha"], "face": face["face"]}], person=ida)
        self.assertIn(ida, [n["id"] for n in self.ask("item/get", sha=face["sha"])["links"]])
        self.assertTrue(off["batch"])

    def test_looking_for_faces(self):
        done = self.rig.finish(self.ask("faces/search"))
        self.assertEqual((done["state"], done["result"]["items"]), ("done", 0))


class NewerTree(unittest.TestCase):
    def test_a_newer_export_of_the_family_tree(self):
        import shutil
        import tempfile
        import time
        from pathlib import Path
        from rig import ROOT, SAMPLES, family
        from kinfolio import web
        from kinfolio.core import importer
        if not web.CALLS:
            web.load()
        folder = Path(tempfile.mkdtemp(prefix="kf-rig-"))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        family(folder)
        k = web.Desk(ROOT, folder, {}, "x")
        k.open()
        self.addCleanup(k.close)
        sha = importer.add_file(k.a, next(SAMPLES.glob("later/**/*.ged")), by="Ruth")
        importer.add_file(k.a, self.broken(folder), by="Ruth")
        brought = lambda: {t["name"]: bool(t["brought"]) for t in k.answer("tree/files", {})["trees"]}  # noqa: E731
        name = k.a.item(sha)["name"]
        self.assertEqual((len(brought()), brought()[name], brought()["broken.ged"]), (3, False, False))
        self.assertTrue(next(t for t in k.answer("tree/files", {})["trees"] if t["name"] == "broken.ged")["problem"])
        job = k.answer("tree/bring", {"sha": sha})["job"]
        end = time.monotonic() + 60
        while (now := next(j for j in k.jobs.list() if j["id"] == job))["state"] in ("waiting", "running") and time.monotonic() < end:
            time.sleep(.05)
        self.assertEqual((now["state"], now["result"]["newer"]), ("done", True), now)
        self.assertTrue(brought()[name])
        k.answer("many/undo", {"batch": now["result"]["batch"]})
        self.assertFalse(brought()[name])
        self.assertEqual(sum(brought().values()), 1)

    @staticmethod
    def broken(folder):
        (folder / "broken.ged").write_text("this is no family tree", "utf-8")
        return folder / "broken.ged"


if __name__ == "__main__":
    unittest.main()
