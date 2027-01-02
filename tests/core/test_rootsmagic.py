"""Family trees from RootsMagic: the people, the numbers from Ancestry, and the pictures that come along."""
import json
import unittest

from setup import Case

import rootsmagic_file as made
from kinfolio.core import CoreError, bulk, clues, gedcom, importer, jobs, rootsmagic


class RootsMagic(Case):
    def setUp(self):
        super().setUp()
        self.file = made.write(self.tmp / "pc" / "Our tree.rmtree")
        self.a = self.archive()

    def take(self, file, without=(), job=None):
        tree = gedcom.read(file.read_bytes())
        at = [p if p and p.name not in without else None for p in rootsmagic.where(file, tree["media"])]
        ids, report = importer.add_files(job or jobs.quiet(), self.a, [p for p in at if p], by="Ruth", name="Pictures", coded={p for p, m in zip(at, tree["media"]) if p and m["coded"]})
        return gedcom.bring_in(self.a, importer.add_file(self.a, file, by="Ruth"), by="Ruth", media=[ids.get(p) for p in at]), report

    def person(self, key):
        return next((i for i, d in self.a.db.execute("SELECT id, data FROM entities WHERE type='person'") if f"@I{made.NUMBER[key]}@" in d), None)

    def about(self, name):
        """The people this file is about, by their number's name."""
        sha = next(s for s, n in self.a.db.execute("SELECT sha, name FROM items") if n == name)
        people = {self.person(k): k for k in made.NUMBER}
        return {people.get(p) for p, in self.a.db.execute("SELECT subject FROM links WHERE item=(SELECT item FROM items WHERE sha=?) AND kind='person' AND role='about'", (sha,))}

    def said(self, name, kind):
        return self.a.answer(next(s for s, n in self.a.db.execute("SELECT sha, name FROM items") if n == name), kind)["value"]

    def test_what_is_in_the_file(self):
        before = self.file.read_bytes()
        tree = gedcom.read(before)
        ed = tree["people"][f"@I{made.NUMBER['edwin']}@"]
        self.assertEqual((ed["name"], ed["born"], ed["born_place"], ed["sex"], ed["also"], ed["note"], ed["uid"]), ("Ed Brandt", "1850~", "Millbrook", "M", ["Ned"], "Kept bees.", ""))
        self.assertEqual(tree["people"][f"@I{made.NUMBER['rosa']}@"]["also"], ["Rosa Brandt"])
        self.assertEqual(tree["people"][f"@I{made.NUMBER['felix']}@"]["name"], "Felix Brandt Jr.")
        self.assertEqual([(f["from"], f["place"], len(f["children"])) for f in tree["families"]], [("1879-05", "Millbrook", 3)])
        media = {m["file"]: m for m in tree["media"]}
        number = {k: f"@I{v}@" for k, v in made.NUMBER.items()}
        self.assertEqual(media["30955_165945-04138.jpg"]["people"], [number["edwin"], number["rosa"]], "the source of a wedding is about both")
        self.assertEqual(media["1912_00017595-02584.jpg"]["people"], [number["nora"], number["rosa"]])
        self.assertEqual((media["edwin.jpg"]["title"], media["edwin.jpg"]["date"], media["edwin.jpg"]["note"]), ("Edwin at the mill", "1899-07-01", "Taken by\nhis brother"))
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual([p.name for p in self.file.parent.iterdir() if p.is_file()], [self.file.name], "nothing is left beside it")

    def test_dates(self):
        for text, value in (("D.+19580000..+00000000..", "1958"), ("DB+19300102..+00000000..", "../1930-01-02"), ("DA+19300000..+00000000..", "1930/.."), ("DR+19000000..+19050000..", "1900/1905"), ("D.+18770000.C+00000000..", "1877~"),
                            (".", None), ("", None), (None, None), ("TABT 1902", "1902~"), ("Tunknown", None), ("D.-00440315..+00000000..", None), ("D.+19580231..+00000000..", None)):
            self.assertEqual(rootsmagic.date(text), value, text)

    def test_odd_files(self):
        for data in (rootsmagic.MARK, rootsmagic.MARK + b"\0" * 5000, self.file.read_bytes()[:6000]):
            with self.assertRaises(CoreError):
                gedcom.read(data)
        import sqlite3
        other = self.tmp / "other.rmtree"
        db = sqlite3.connect(other)
        db.execute("CREATE TABLE notes(a)")
        db.commit()
        db.close()
        with self.assertRaisesRegex(CoreError, "RootsMagic"):
            gedcom.read(other.read_bytes())
        self.assertFalse(rootsmagic.busy(self.file))
        self.file.with_name(self.file.name + "-wal").write_bytes(b"changes")
        self.assertTrue(rootsmagic.busy(self.file))

    def test_the_tree_with_its_pictures_and_one_undo(self):
        done, report = self.take(self.file)
        self.assertEqual((done["new"], done["linked"], report["added"], report["known"]), (5, 4, 4, 1))
        self.assertEqual(self.about("edwin.jpg") | self.about("letter.html"), {"edwin", "rosa", "felix2"}, "the same picture twice is about everybody together")
        self.assertEqual(self.about("1912_00017595-02584.jpg"), {"nora", "rosa"})
        self.assertEqual((self.said("edwin.jpg", "title"), self.said("edwin.jpg", "date")), ("Edwin at the mill", "1899-07-01"))
        self.assertEqual((self.said("1912_00017595-02584.jpg", "title"), self.said("1912_00017595-02584.jpg", "note")), ("1880 Census", "Source: 1880 Census"))
        self.assertEqual(self.said("1912_00017595-02584.jpg", "date"), "1880", "the census says its year; the number of a film is no date")
        self.assertIsNone(self.said("30955_165945-04138.jpg", "date"))
        self.assertIsNone(rootsmagic._year(["1850 Census", "Marriages"]))
        nora, felix = self.person("nora"), self.person("felix")
        self.assertEqual(self.a.answer(felix, "parent", self.person("rosa"))["value"], "step")
        self.assertEqual(self.a.answer(felix, "parent", self.person("edwin"))["value"], "birth")
        again, report = self.take(self.file)
        self.assertEqual((again["batch"], report), (None, None), "a second time changes nothing")
        bulk.undo(self.a, done["batch"], by="Ruth")
        self.assertIsNone(self.person("nora"))
        self.assertEqual(self.a.db.execute("SELECT count(*) FROM links WHERE kind='person'").fetchone()[0], 0)
        self.assertEqual(self.a.db.execute("SELECT count(*) FROM items").fetchone()[0], 5, "the files stay")
        self.assertTrue(nora)

    def test_the_number_counts_and_not_the_name(self):
        """After a clean-up: another name and eight years later is still the same person; the same name and year with another number isn't."""
        self.a.say(self.a.write([{"about": "p-aaaaaaaaaaaaaaaa", "kind": "is", "value": "person", "by": "Ruth"}])[0]["about"], "name", "Made By Hand", by="Ruth")
        self.take(self.file)
        was = {k: self.person(k) for k in made.NUMBER}
        done, _ = self.take(made.write(self.file, newer=True))
        self.assertEqual({k: self.person(k) for k in made.NUMBER}, {**was, "felix2": None})
        self.assertEqual((done["new"], [d["id"] for d in done["dropped"]], done["left_out"]), (0, [was["felix2"]], []))
        self.assertEqual(self.a.answer(was["edwin"], "name")["value"], "Edwin Karl Brandtmann")
        self.assertEqual(self.about("letter.html"), {"felix"}, "the old link is gone")

    def test_a_file_from_the_website_leaves_the_pictures_alone(self):
        self.take(self.file)
        edwin, links = self.person("edwin"), self.about("edwin.jpg")
        site = self.tmp / "site.ged"
        site.write_text(made.gedcom(newer=True), "utf-8")
        done = gedcom.bring_in(self.a, importer.add_file(self.a, site, by="Ruth"), by="Ruth")
        self.assertEqual((done["newer"], done["new"], self.person("edwin")), (True, 0, edwin))
        self.assertEqual(self.about("edwin.jpg"), links)
        back, _ = self.take(self.file)
        self.assertEqual((back["newer"], self.person("edwin")), (True, edwin), "and the other way round")

    def test_a_missing_picture_and_what_a_person_said(self):
        self.take(self.file)
        edwin = self.person("edwin")
        sha = next(s for s, n in self.a.db.execute("SELECT sha, name FROM items") if n == "edwin.jpg")
        self.a.say(sha, "person", True, key=f"{edwin}/about", no=True, by="Ruth")
        self.a.say(sha, "title", "At the weir", by="Ruth")
        self.take(made.write(self.file, newer=True), without=("letter.html",))
        self.assertEqual(self.a.answer(sha, "person", f"{edwin}/about")["status"], "no", "who said no is not asked again")
        self.assertEqual(self.a.answer(sha, "title")["value"], "At the weir")
        self.assertEqual(self.a.answer(next(s for s, n in self.a.db.execute("SELECT sha, name FROM items") if n == "letter.html"), "title")["value"], "A letter", "it isn't there, so nothing is said about it")

    def test_stopped_and_done_again(self):
        class Stops(type(jobs.quiet())):
            def check(self):
                raise InterruptedError
        job = jobs.quiet()
        job.check = Stops.check.__get__(job)
        with self.assertRaises(InterruptedError):
            self.take(self.file, job=job)
        self.assertIsNone(importer.unfinished(self.a), "the page must not offer to go on with the folder alone")
        done, _ = self.take(self.file)
        self.assertEqual((done["new"], done["linked"]), (5, 4))

    def test_where_the_pictures_are(self):
        media = gedcom.read(self.file.read_bytes())["media"]
        folder = self.file.with_name("Our tree_media")
        elsewhere = self.tmp / "moved" / "deep"
        elsewhere.parent.mkdir()
        folder.rename(elsewhere)
        self.assertEqual(rootsmagic.where(self.file, media), [None] * 5)
        self.assertEqual([p.name for p in rootsmagic.where(self.file, media, self.tmp / "moved")], [m["file"] for m in media])
        bad = [{"file": "..\\secret.txt", "folder": "*\\x"}, {"file": "secret.txt", "folder": "*\\..\\.."}]
        (self.tmp / "secret.txt").write_text("x")
        self.assertEqual(rootsmagic.where(self.file, bad), [None, None])

    def test_the_whole_folder_was_added_before(self):
        importer.add_folder(jobs.quiet(), self.a, self.file.parent, by="Ruth", then=())
        media = gedcom.read(self.file.read_bytes())["media"]
        found = gedcom.here(self.a, media)
        self.assertTrue(all(found))
        sha = next(s for s, n in self.a.db.execute("SELECT sha, name FROM items") if n.endswith(".rmtree"))
        self.assertEqual(gedcom.bring_in(self.a, sha, by="Ruth", media=found)["linked"], 4)

    def test_without_numbers_from_ancestry(self):
        done, _ = self.take(made.write(self.file, numbers=False))
        self.assertEqual(done["new"], 5)
        data = [json.loads(d) for d, in self.a.db.execute("SELECT data FROM entities WHERE type='person'")]
        self.assertTrue(all("MARK" in json.dumps(d) for d in data), "then RootsMagic's own mark is kept")
        self.assertEqual(self.take(self.file)[0]["new"], 0)

    def test_the_day_of_scanning_is_no_date(self):
        self.assertEqual(clues.dates({}, "Scan_20250220 (3) Mill.jpg", "x"), [])
        self.assertEqual(clues.dates({}, "1987-06-08 Mill.jpg", "x")[0]["value"], "1987-06-08")


if __name__ == "__main__":
    unittest.main()
