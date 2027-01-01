"""The family tree, relationships, faces, places, groups and finding things."""
import json
import time
import unittest

import numpy as np

import setup
from kinfolio.core import bulk, faces, family, gedcom, groups, importer, places, scenes, search
from kinfolio.core.paths import CoreError


class Tree(setup.Family):
    def test_bring_in_and_relationships(self):
        people = self.tree()
        self.assertEqual((self.grown["new"], len(people)), (25, 25))
        ida = self.a.about(people["Ida Vale"])
        self.assertEqual((ida["born"]["value"], ida["born"]["status"], list(ida["also"])), ("1936-06-14", "stated", ["Ida Marsh"]))
        self.assertEqual(self.a.about(people["Clementine Quill"])["note"]["value"], "Kept bees behind the house at Penhallow, and wrote a letter every Sunday.\nHer recipes are in the blue tin.")
        tree = family.Tree(self.a)
        for me, other, want in self.truth["relations"]:
            self.assertEqual(family.relationship(self.a, people[me], people[other], tree)["word"], want, (me, other))
        for me, other, want in (("Oscar Lindqvist", "Ida Vale", "Ida Vale is your grandmother"), ("Nadia Okoye", "Elena Marsh", "Elena Marsh is the niece of your husband"), ("Ida Vale", "Ida Vale", "Ida Vale is you"),
                                ("Nadia Okoye", "Marcus Marsh", None), ("Theo Marsh", "Ruby Vale", None), ("Tomas Lindqvist", "Grace Adeyemi", None)):
            said = family.relationship(self.a, people[me], people[other], tree)["sentence"]
            if want:
                self.assertEqual(said, want)
            self.assertNotIn("None", said)
        for one in people.values():  # any two people get a sentence
            for two in people.values():
                self.assertTrue(family.relationship(self.a, one, two, tree)["sentence"])
        around = tree.around(people["Elena Marsh"])
        self.assertEqual([p["name"] for p in around["children"]], ["Oscar Lindqvist", "Freya Lindqvist"])
        self.assertEqual({p["name"] for p in around["siblings"]}, {"Jonas Marsh", "Petra Marsh"})

    def test_a_newer_export(self):
        people, a = self.tree(), self.a
        photo = self.sha["Camera/DSC_0104.jpg"]
        a.say(photo, "person", key=f"{people['Lydia Vale']}/in", by="Ruth")
        a.say(people["Ida Vale"], "born", "1936-06-15", by="Ruth")   # the curator knows better than the tree
        a.say(people["Mei Tan"], "name", "Mei Tan-Marsh", by="Ruth")
        newer = importer.add_file(a, setup.SAMPLES / "later" / "vale and marsh 2021.ged", by="Ruth")
        r = gedcom.bring_in(a, newer, by="Ruth")
        self.assertEqual((r["newer"], r["new"], [*r["dropped"], *r["left_out"]]), (True, 1, []))
        now = {n: i for i, n in a.db.execute("SELECT id, name FROM entities WHERE type='person'")}
        self.assertEqual(now["Lydia Vale"], people["Lydia Vale"], "found again, although the file gave her another number")
        self.assertEqual(now["Mei Tan-Marsh"], people["Mei Tan"])
        self.assertEqual(a.answer(people["Nadia Okoye"], "born")["value"], "1941-10-19")
        self.assertEqual(a.answer(people["Ida Vale"], "born")["value"], "1936-06-15")
        self.assertEqual([x["id"] for x in search.links(a, photo) if x["kind"] == "person" and x["status"] == "confirmed"], [people["Lydia Vale"]])
        self.assertEqual(family.relationship(a, people["Elena Marsh"], now["Wren Lindqvist"])["word"], "granddaughter")
        self.assertIsNone(gedcom.bring_in(a, newer, by="Ruth")["batch"], "the same file again changes nothing")
        bulk.undo(a, r["batch"], by="Ruth")
        self.assertEqual(a.answer(people["Nadia Okoye"], "born")["value"], "1941")
        self.assertEqual(a.db.execute("SELECT count(*) FROM entities WHERE type='person'").fetchone()[0], 25)

    def test_a_cleaned_up_export(self):
        import family_tree
        a, files = self.a, []
        for n, text in enumerate(family_tree.cleaned()):
            (self.tmp / f"tree{n}.ged").write_text(text, "utf-8")
            files.append(importer.add_file(a, self.tmp / f"tree{n}.ged", by="Ruth"))
        gedcom.bring_in(a, files[0], by="Ruth")
        who = {n: i for i, n in a.db.execute("SELECT id, name FROM entities WHERE type='person'")}
        names = lambda: {n for n, in a.db.execute("SELECT name FROM entities WHERE type='person' AND root=id")}
        photo, other = self.sha["Camera/DSC_0104.jpg"], next(s for p, s in self.sha.items() if p.endswith(".jpg") and "DSC_0104" not in p)
        a.say(photo, "person", key=f"{who['Theodor Marsh']}/in", by="Ruth")
        a.say(other, "person", key=f"{who['Felix Brandt']}/in", by="Ruth")
        a.say(who["Ida Vale"], "born", "1936-06-15", by="Ruth")
        kit = a.new("person", "Kit Brandt", by="Ruth")
        family.link_parent(a, kit, who["Nina Brandt"], by="Ruth")
        before = names()
        seen = gedcom.bring_in(a, files[1], by="Ruth", look=True)
        self.assertEqual((names(), seen["batch"], gedcom.waiting(a)), (before, None, {"left_out": [], "changed": []}), "looking changes nothing")
        done = gedcom.bring_in(a, files[1], by="Ruth")
        self.assertEqual([done[k] for k in ("dropped", "left_out", "clashes", "new")], [seen[k] for k in ("dropped", "left_out", "clashes", "new")])
        self.assertEqual([p["name"] for p in done["dropped"]], ["Grace Adeyemi"])
        self.assertEqual(names(), before - {"Grace Adeyemi"}, "who was added by hand, and who was worked on, is still there")
        waiting = gedcom.waiting(a)
        self.assertEqual({x["id"]: x["maybe"] for x in waiting["left_out"]}, {who["Theodor Marsh"]: who["Theo Marsh"], who["Felix Brandt"]: None, who["Nina Brandt"]: None})
        self.assertFalse(any(x["sure"] for x in waiting["left_out"]), "Theodor had other parents: no clear match")
        self.assertEqual(waiting["changed"], [{"person": who["Ida Vale"], "kind": "born", "value": "1937-06-16", "mine": "1936-06-15"}])
        self.assertEqual(family.relationship(a, kit, who["Rosalind Vale"])["word"], "grandmother", "who waits is still linked")
        self.assertEqual(gedcom.own_work(a, who["Felix Brandt"]), {"items": 1})
        # the answers
        everything = lambda: (sorted(a.db.execute("SELECT id, type, name, root, data FROM entities WHERE id LIKE 'p-%'")), sorted(a.db.execute("SELECT * FROM kin")))
        now, theo = everything(), who["Theo Marsh"]
        a.say(who["Theodor Marsh"], "note", "He sang", by="Ruth")
        now = everything()
        one = gedcom.joined(a, [(who["Theodor Marsh"], theo)], by="Ruth")
        bulk.undo(a, one["batch"], by="Ruth")
        self.assertEqual(everything(), now)
        gedcom.joined(a, [(who["Theodor Marsh"], theo)], by="Ruth")

        def merged(when):
            self.assertEqual([x["id"] for x in search.links(a, photo) if x["kind"] == "person" and x["status"] == "confirmed"], [theo], f"the photo went along, {when}")
            self.assertEqual((a.answer(theo, "died")["value"], a.answer(theo, "note")["value"]), (None, "He sang"), f"what Ruth said, and not what the old file said, {when}")
            self.assertEqual(set(family.Tree(a).parents[theo]), {who["Hugo Marsh"], who["Odette Finch"]}, when)
        merged("at once")
        a.say(who["Nina Brandt"], "is", "person", by="Ruth")
        a.remove(who["Felix Brandt"], by="Ruth")
        a.reject(who["Ida Vale"], "born", by="Ruth", value="1937-06-16")
        self.assertEqual(gedcom.waiting(a), {"left_out": [], "changed": []})
        again = gedcom.bring_in(a, files[1], by="Ruth")
        self.assertEqual((again["dropped"], again["left_out"], again["clashes"]), ([], [], 0), "what was answered isn't asked again")
        merged("after another import")
        self.assertEqual(a.answer(who["Ida Vale"], "born")["value"], "1936-06-15")
        self.assertEqual(family.relationship(a, kit, who["Rosalind Vale"])["word"], "grandmother")

    def test_found_again_although_somebody_corrected_it(self):
        a, people = self.a, self.tree()
        a.say(people["Theo Marsh"], "born", "1951", by="Ruth")
        a.say(people["Mei Tan"], "name", "Somebody Else", by="Ruth")
        a.say(people["Felix Brandt"], "born", "1952", by="Ruth")
        import family_tree
        text = family_tree.gedcom().replace("Theo /Marsh/", "Theodore /Marsh/").replace("Mei /Tan/", "Mei Lin /Tan/")
        number = f"@I{list(family_tree.PEOPLE).index('felix') + 1}@"
        text = text.replace(number, "@I95@").replace("Felix /Brandt/", "Felice /Brandt/")      # another number and another name: only to be guessed
        (self.tmp / "again.ged").write_text(text, "utf-8")
        done = gedcom.bring_in(a, importer.add_file(a, self.tmp / "again.ged", by="Ruth"), by="Ruth")
        self.assertEqual((done["new"], done["dropped"], [x["name"] for x in done["left_out"]]), (1, [], ["Felix Brandt"]))
        self.assertEqual((a.answer(people["Theo Marsh"], "name")["value"], a.answer(people["Theo Marsh"], "born")["value"]), ("Theodore Marsh", "1951"))
        felice = a.db.execute("SELECT id FROM entities WHERE name='Felice Brandt'").fetchone()[0]
        self.assertEqual(gedcom.waiting(a)["left_out"], [{"id": people["Felix Brandt"], "maybe": felice, "sure": True}])

    def test_take_back_a_cleaned_up_export(self):
        import family_tree
        a, files = self.a, []
        for n, text in enumerate(family_tree.cleaned()):
            (self.tmp / f"tree{n}.ged").write_text(text, "utf-8")
            files.append(importer.add_file(a, self.tmp / f"tree{n}.ged", by="Ruth"))
        gedcom.bring_in(a, files[0], by="Ruth")
        everything = lambda: (sorted(a.db.execute("SELECT id, type, name, root FROM entities WHERE id LIKE 'p-%'")), sorted(a.db.execute("SELECT * FROM kin")))
        before, first = everything(), a.db.execute("SELECT name FROM entities WHERE type='tree'").fetchall()
        done = gedcom.bring_in(a, files[1], by="Ruth")
        self.assertEqual((len(done["dropped"]), done["left_out"]), (4, []), "nobody worked on them")
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual((everything(), a.db.execute("SELECT name FROM entities WHERE type='tree'").fetchall()), (before, first))
        # the one who is speaking is never dropped without asking; another family is no newer version, unless somebody says so
        me = a.db.execute("SELECT id FROM entities WHERE name='Grace Adeyemi'").fetchone()[0]
        self.assertEqual([x["id"] for x in gedcom.bring_in(a, files[1], by="Ruth", me=me, look=True)["left_out"]], [me])
        (self.tmp / "other.ged").write_text("0 HEAD\n0 @X1@ INDI\n1 NAME Una /Pike/\n0 @X2@ INDI\n1 NAME Ugo /Pike/\n0 TRLR", "utf-8")
        other = importer.add_file(a, self.tmp / "other.ged", by="Ruth")
        seen = gedcom.bring_in(a, other, by="Ruth", look=True)
        self.assertEqual((seen["newer"], seen["dropped"], len(seen["trees"])), (False, [], 1))
        self.assertEqual(len(gedcom.bring_in(a, other, by="Ruth", into=seen["trees"][0]["id"], look=True)["dropped"]), 26)

    def test_same_file_on_two_copies_gives_the_same_people(self):
        b = self.archive("other")
        sha = importer.add_file(b, setup.SAMPLES / "family/Family tree/vale and marsh.ged", by="Omar")
        gedcom.bring_in(b, sha, by="Omar")
        self.assertEqual({i for i, in b.db.execute("SELECT id FROM entities WHERE type='person'")}, set(self.tree().values()))

    def test_by_hand(self):
        a, people = self.a, self.tree()
        new = a.new("person", "Kit Marsh", by="Ruth", born="2020")
        family.link_parent(a, new, people["Leo Marsh"], by="Ruth")
        self.assertEqual(family.relationship(a, new, people["Ida Vale"])["word"], "great-grandmother")
        self.assertRaises(CoreError, family.link_parent, a, people["Hugo Marsh"], new, by="Ruth")
        family.unlink(a, new, people["Leo Marsh"], by="Ruth")
        self.assertIsNone(family.relationship(a, new, people["Ida Vale"])["word"])
        self.assertIn("doesn't know yet", family.relationship(a, new, people["Ida Vale"])["sentence"])

    def test_many_greats_are_counted(self):
        a, people = self.a, self.tree()
        me, above, words = people["Oscar Lindqvist"], people["Ambrose Vale"], []
        for n in range(4):
            new = a.new("person", f"Older {n}", by="Ruth", sex="M")
            family.link_parent(a, above, new, by="Ruth")
            words.append(family.relationship(a, me, new)["word"])
            above = new
        self.assertEqual(words, ["2x great-grandfather", "3x great-grandfather", "4x great-grandfather", "5x great-grandfather"])
        self.assertEqual(family.relationship(a, me, above)["sentence"], "Older 3 is your 5x great-grandfather")
        self.assertEqual(family.relationship(a, above, me)["word"], "5x great-grandson")
        aunt = a.new("person", "An Aunt", by="Ruth", sex="F")
        family.link_parent(a, aunt, above, by="Ruth")
        self.assertEqual((family.relationship(a, me, aunt)["word"], family.relationship(a, aunt, me)["word"]), ("5x great-aunt", "5x great-nephew"))

    def test_dates_and_lettering(self):
        for text, want in (("ABT 1902", "1902~"), ("BET 1900 AND 1905", "1900/1905"), ("BEF JUN 1950", "../1950-06"), ("AFT 1950", "1950/.."), ("12 NOV 1979", "1979-11-12"), ("FROM 1914 TO 1918", "1914/1918"),
                           ("INT 1900 (about then)", "1900"), ("unknown", None), ("@#DFRENCH R@ 1 VEND 2", None), ("", None), ("30 FEB 1900", None)):
            self.assertEqual(gedcom.date(text), want, text)
        ansel = b"0 HEAD\r\n1 CHAR ANSEL\r\n0 @I1@ INDI\r\n1 NAME Ren\xe2ee /M\xe8uller/\r\n0 TRLR"
        self.assertEqual(gedcom.read(ansel)["people"]["@I1@"]["name"], "Renée Müller")
        wide = "0 HEAD\n1 CHAR UNICODE\n0 @I1@ INDI\n1 NAME Łucja /Nowak/\n0 TRLR".encode("utf-16")
        self.assertEqual(gedcom.read(wide)["people"]["@I1@"]["name"], "Łucja Nowak")
        for wrong in (b"", b"hello", b"0 HEAD\n0 TRLR"):
            self.assertRaises(CoreError, gedcom.read, wrong)


class Faces(setup.Family):
    """With the real models: YuNet and SFace on the drawn people."""

    def test_find_group_name_and_learn(self):
        a, people = self.a, self.tree()
        true = sum(len(t.get("faces", ())) for t in self.files.values())
        rows = a.db.execute("SELECT i.sha, f.face FROM faces f JOIN items i ON i.item=f.item WHERE i.type='photo'").fetchall()
        right = [r for r in rows if self.who(*r)]
        self.assertGreater(len(right) / true, .9, f"{len(right)} of {true} drawn faces found")
        sets = faces.groups(a)
        for g in sets:
            self.assertEqual(len({self.who(f["sha"], f["face"]) for f in g} - {None}), 1, "a group is one person")
        self.assertEqual(len(sets), 8)
        first = sets[0]
        person = people[next(w for f in first if (w := self.who(f["sha"], f["face"])))]
        done = faces.name(a, first[:3], person, by="Ruth")
        self.assertEqual(done["changed"], 3)
        self.assertGreater(faces.suggest(a), 5)
        guessed = a.db.execute("SELECT i.sha, f.face, f.who, f.status FROM faces f JOIN items i ON i.item=f.item WHERE f.status IN ('probably','suggested')").fetchall()
        for sha, face, who, _ in guessed:
            self.assertIn(self.who(sha, face), (None, next(n for n, i in people.items() if i == who)))
        self.assertTrue(any(s == "probably" for *_, s in guessed))
        sha, face, who, _ = guessed[0]
        self.assertIn(who, [x["id"] for x in search.links(a, sha)], "a face links the person to the photo")
        faces.refuse(a, [{"sha": sha, "face": face}], who, by="Ruth")
        faces.suggest(a)
        self.assertNotEqual(next(f for f in faces.of(a, sha) if f["face"] == face)["who"], who, "a no is remembered")
        self.assertEqual(faces.suggest(a), 0, "asking again changes nothing")
        bulk.undo(a, done["batch"], by="Ruth")
        faces.suggest(a)
        self.assertEqual(a.db.execute("SELECT count(*) FROM faces WHERE who=?", (who,)).fetchone()[0], 0, "without a yes there is nothing to learn from")
        self.assertTrue(faces.cut_out(a, *right[0]).exists())

    def test_nobody_before_their_birth(self):
        a, people = self.a, self.tree()
        elena = [r for r in a.db.execute("SELECT i.sha, f.face FROM faces f JOIN items i ON i.item=f.item WHERE i.type='photo'").fetchall() if self.who(*r) == "Elena Marsh"]
        late = next(r for r in elena if a.item(r[0])["date"] and a.item(r[0])["date"] > "2018")
        self.assertLess(1, len(elena))
        faces.name(a, [{"sha": late[0], "face": late[1]}], people["Leo Marsh"], by="Ruth")  # wrong on purpose: Leo was born in 1996
        faces.suggest(a)
        for sha, in a.db.execute("SELECT i.sha FROM faces f JOIN items i ON i.item=f.item WHERE f.who=? AND f.status<>'confirmed'", (people["Leo Marsh"],)):
            self.assertGreaterEqual(a.item(sha)["d1"] or 99999999, 19960101)

    def test_in_videos(self):
        for path, name in (("Camera/MOV_0120.avi", "Marcus Marsh"), ("Phone/VID_20180715_101500.mp4", "Elena Marsh")):
            found = faces.of(self.a, self.sha[path])
            self.assertEqual(len(found), 1, "one person walks by: one face, not one for every frame")
            self.assertIsNotNone(found[0]["at"])
            cut = faces.cut_out(self.a, self.sha[path], found[0]["face"])
            self.assertGreater(cut.stat().st_size, 1000)
            group = next(g for g in faces.groups(self.a) if found[0]["face"] in [f["face"] for f in g])
            self.assertIn(name, {self.who(f["sha"], f["face"]) for f in group if not f["sha"] == self.sha[path]})

    def test_a_second_of_a_video_is_that_second(self):
        """The frame that is looked at for "second 4" is the one a person sees at second 4: else the box and the small picture show the background."""
        import io
        from PIL import Image
        from kinfolio.core import video
        path = setup.SAMPLES / "family" / "Phone" / "VID_20180715_101500.mp4"
        shown = {s: np.asarray(Image.open(io.BytesIO(video.poster(path, s, 960))).convert("RGB")).astype(int) for s in (0.0, 1.0, 2.0, 3.0, 4.0, 5.0)}
        seen = {s: frame.astype(int) for s, frame in video.frames(path)}
        self.assertEqual(sorted(seen), [0.0, 2.0, 4.0])
        for second, frame in seen.items():
            self.assertEqual(min(shown, key=lambda s: abs(shown[s] - frame).mean()), second)

    def test_by_hand_and_turned(self):
        from kinfolio.core import picture
        a, sha, people = self.a, self.sha["Camera/DSC_0104.jpg"], self.tree()
        before = faces.of(a, sha)[0]["box"]
        picture.set_turn(a, sha, 90, by="Ruth")
        self.assertTrue(np.allclose(faces.of(a, sha)[0]["box"], picture.turn_box(before, 90)), "boxes follow a turned photo")
        face = faces.mark(a, sha, [.1, .1, .2, .2], by="Ruth", person=people["Grace Adeyemi"])
        mine = next(f for f in faces.of(a, sha) if f["face"] == face)
        self.assertTrue(np.allclose(mine["box"], [.1, .1, .2, .2]))
        self.assertEqual((mine["name"], mine["status"]), ("Grace Adeyemi", "confirmed"))
        faces.not_a_face(a, sha, face, by="Ruth")
        self.assertNotIn(people["Grace Adeyemi"], [x["id"] for x in search.links(a, sha)])
        self.assertRaises(CoreError, faces.mark, a, sha, [.9, .9, 0, 2], by="Ruth")


class PlacesAndGroups(setup.Family):
    def test_places_by_gps(self):
        a = self.a
        spots = places.unnamed(a)
        self.assertEqual(sorted(s["count"] for s in spots), [1, 3, 5])
        lake = places.create(a, "Lake house", by="Ruth", lat=spots[0]["lat"], lon=spots[0]["lon"], radius=400, also=["The cabin", "Seehütte"])
        there = search.find(a, {"places": [lake]})["items"]
        self.assertEqual({i["sha"] for i in there}, {self.sha[k] for k, v in self.files.items() if v.get("gps") and v.get("place") == "Lake house" and "duplicate_of" not in v})
        self.assertEqual(places.of_item(a, there[0]["sha"])[0]["status"], "probably")
        self.assertEqual([p["id"] for p in places.find(a, "seehutte")], [lake], "any of its names, without the dots too")
        self.assertEqual(search.find(a, {"words": "cabin 2018"})["total"], 5)
        a.reject(there[0]["sha"], "place", lake, by="Ruth")
        a.say(lake, "position", {"lat": spots[0]["lat"], "lon": spots[0]["lon"], "radius": 401}, by="Ruth")
        places.suggest(a)
        self.assertEqual(search.find(a, {"places": [lake]})["total"], 4, "a refused place isn't offered again")
        a.say(lake, "position", {"lat": 0.5, "lon": 0.5, "radius": 50}, by="Ruth")
        places.suggest(a)
        self.assertEqual(search.find(a, {"places": [lake]})["total"], 0, "offers that no longer fit are withdrawn")

    def test_offers_tagging_and_saved_groups(self):
        a = self.a
        found = groups.offers(a, kinds=("event", "folder", "day", "place", "alike"), least=2)
        self.assertEqual({o["kind"] for o in found}, {"event", "folder", "day", "place", "alike"})
        event = next(o for o in found if o["kind"] == "event" and o["date"] == "2005-08-02/2005-08-04")
        shas = groups.items(a, event["key"])
        self.assertEqual({self.files[k]["event"] for k, v in self.sha.items() if v in shas}, {"Holiday in Port Merrin"})
        for o in found:
            self.assertEqual(len(groups.items(a, o["key"])), o["count"], o)
        holiday = a.new("event", "Holiday in Port Merrin", by="Ruth", date="2005-08")
        done = bulk.apply(a, shas[1:], {"kind": "event", "key": holiday}, by="Ruth", label="Holiday")
        self.assertEqual(search.find(a, {"events": [holiday]})["total"], len(shas) - 1)
        self.assertEqual(next(o for o in groups.offers(a, ("event",)) if o["key"] == event["key"])["bare"], 1)
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual(search.find(a, {"events": [holiday]})["total"], 0)
        album = groups.save(a, "Best of", shas[:2], by="Ruth")["group"]
        smart = groups.save(a, "Before 1960", by="Ruth", rule={"to": 1959})["group"]
        self.assertEqual({g["id"]: g["count"] for g in groups.saved(a)}, {album: 2, smart: search.find(a, {"to": 1959})["total"]})
        self.assertEqual(search.find(a, {"groups": [album, smart]})["total"], 2 + search.find(a, {"to": 1959})["total"])
        self.assertRaises(CoreError, groups.save, a, "Wrong", by="Ruth", rule={"colour": "red"})

    def test_filters_together(self):
        a, people = self.a, self.tree()
        for path, t in self.files.items():
            if "duplicate_of" not in t:
                for name in t.get("people", ()):
                    a.say(self.sha[path], "person", key=f"{people[name]}/in", by="Ruth")
        letter = self.sha["Documents/letter from Ida 1961.jpg"]
        a.say(letter, "person", key=f"{people['Ida Vale']}/wrote", by="Ruth")
        a.say(letter, "text", self.files["Documents/letter from Ida 1961.jpg"]["text"], by="Ruth")
        ida, marcus = people["Ida Vale"], people["Marcus Marsh"]
        true = lambda *names: {self.sha[k] for k, t in self.files.items() if "duplicate_of" not in t and set(names) <= set(t.get("people", ()))}  # noqa: E731
        got = lambda f: {i["sha"] for i in search.find(a, f, limit=999)["items"]}  # noqa: E731
        self.assertEqual(got({"people": [ida], "role": "in"}), true("Ida Vale"))
        self.assertEqual(got({"people": [ida, marcus]}), true("Ida Vale", "Marcus Marsh"))
        self.assertEqual(got({"people": [ida, marcus], "any_person": True, "role": "in"}), true("Ida Vale") | true("Marcus Marsh"))
        self.assertEqual(got({"people": [ida], "role": "wrote"}), {letter})
        self.assertEqual(got({"people": [ida], "years": [1950, 1969], "types": ["photo"], "words": "starfish wins"}), {letter})
        self.assertEqual(got({"words": "marsh cinnamon"}), set())
        self.assertEqual(got({"words": "ida starfish"}), {letter}, "a name and a word from the text")
        self.assertIn("\x02starfish", search.find(a, {"words": "starfish"}, snippets=True)["items"][0]["snippet"])
        self.assertEqual(got({"years": 1964}) & {self.sha["Slides 1960s/slide 01.jpg"]}, {self.sha["Slides 1960s/slide 01.jpg"]}, "196X can be 1964")
        self.assertEqual(got({"missing": "date"}), {s for s, in a.db.execute("SELECT sha FROM items WHERE date IS NULL")})
        f = search.facets(a, {"people": [ida]})
        self.assertEqual(f["total"], sum(y["count"] for y in f["year"]))
        self.assertEqual(f["person"][0]["id"], ida)
        both = [i["sha"] for page in (0, 7, 14) for i in search.find(a, {}, limit=7, offset=page)["items"]]
        self.assertEqual(both, search.shas(a, {})[:21], "pages follow on")
        self.assertRaises(CoreError, search.find, a, {"years": "soon"})
        for nasty in ('"', "a\"b", "NEAR(", "*", "' OR 1=1 --", "100%", "_"):
            search.find(a, {"words": nasty})
        self.assertEqual(search.counts(a)["people"], 25)

    def test_index_from_nothing_is_the_same(self):
        from test_facts import everything
        people = self.tree()
        faces.name(self.a, faces.groups(self.a)[0][:3], people["Ida Vale"], by="Ruth")
        faces.suggest(self.a)
        before = everything(self.a)
        self.a.rebuild()
        after = everything(self.a)
        for table in before:
            self.assertEqual(after[table], before[table], table)

    def test_review_page(self):
        a = self.a
        n = search.review_counts(a)["suggested"]["date"]
        rows = search.review(a, kind="date")
        self.assertEqual(len(rows), n)
        self.assertEqual([r["sure"] for r in rows], sorted((r["sure"] for r in rows), reverse=True))
        done = bulk.confirm(a, rows[:5] + [{**rows[5], "no": True}], by="Ruth")
        self.assertEqual(search.review_counts(a)["suggested"]["date"], n - 6)
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual(search.review_counts(a)["suggested"]["date"], n)
        a.say(rows[0]["about"], "title", "One", by="Ruth")
        a.say(rows[0]["about"], "title", "Two", by="Omar")
        self.assertEqual({c["value"] for c in search.review(a, "to be settled")[0]["choices"]}, {"One", "Two"})

    def test_similar_scenes(self):
        from PIL import Image, ImageEnhance
        a = self.a
        source = self.tmp / "again"
        source.mkdir()
        with Image.open(a.viewing(self.sha["To sort/2011-04-23 walk.png"])) as im:  # the same view, further to the left and in the evening
            ImageEnhance.Brightness(im.crop((60, 0, 900, 640)).resize((900, 675))).enhance(.8).save(source / "evening.jpg")
        other = importer.add_file(a, source / "evening.jpg", by="Ruth")
        scenes.prepare(None, a)
        best = [x["sha"] for x in scenes.similar(a, other, 3)]
        self.assertIn(self.sha["To sort/2011-04-23 walk.png"], best)
        self.assertEqual(scenes.prepare(None, a), 0)
        offered = groups.offers(a, ("scene",), least=2)
        self.assertIs(scenes.groups(a), scenes.groups(a))
        self.assertTrue(offered, "the same view again is offered")
        self.assertLess(max(o["count"] for o in offered), 15, "not nearly everything in one group")
        self.assertEqual(len(groups.items(a, offered[0]["key"])), offered[0]["count"])


class Threads(setup.Family):
    def test_reading_and_writing_at_once(self):
        """A server answers many requests at the same time."""
        import threading
        a, shas, wrong = self.a, list(self.sha.values()), []

        def work(n):
            try:
                for i in range(15):
                    a.say(shas[(n * 15 + i) % len(shas)], "story", f"{n} {i}", key=f"s-{n}-{i}", by=f"Person {n}")
                    search.find(a, {"words": "scan"}, limit=5)
                    a.about(shas[i])
            except Exception as problem:  # noqa: BLE001
                wrong.append(problem)
        threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(wrong, [])
        self.assertEqual(a.db.execute("SELECT sum(stories) FROM items").fetchone()[0], 120)
        numbers = [n for n, in a.db.execute("SELECT n FROM facts")]
        self.assertEqual(len(numbers), len(set(numbers)), "every fact has its own number")
        time.sleep(.2)
        self.assertLess(len(a.index.open), 6, "connections of finished threads are closed")
        self.assertTrue(json.dumps(a.about(shas[0])))


if __name__ == "__main__":
    unittest.main()
