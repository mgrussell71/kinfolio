"""Facts, answers, undo and the index: the part everything else stands on."""
import itertools
import json
import random
import shutil
import unittest

import setup
from kinfolio.core import bulk, edtf, facts, ids, safe, search
from kinfolio.core.paths import CoreError


def everything(a):
    """All derived tables in a form that can be compared between copies."""
    db, name = a.db, {}
    for item, sha in db.execute("SELECT item, sha FROM items"):
        name[item] = sha
    out = {}
    for table in ("items", "links", "faces", "review", "entities", "kin", "batches"):
        cursor = db.execute(f"SELECT * FROM {table}")
        columns = [c[0] for c in cursor.description]
        rows = []
        for row in cursor:
            d = dict(zip(columns, row))
            if d.get("item") is not None:
                d["item"] = name[d["item"]]
            rows.append(json.dumps(d, sort_keys=True, default=repr))
        out[table] = sorted(rows)
    out["words"] = sorted((name[r[0]], *r[1:]) for r in db.execute("SELECT rowid, name, title, story, text FROM words"))
    return out


class Answers(setup.Case):
    def test_a_person_overrules_a_tool_and_a_tool_never_a_person(self):
        a = self.archive()
        s = setup.item(a)
        self.assertEqual(a.suggest(s, "date", "1990", tool="ocr/x 1", sure=0.95)["status"], "probably")
        self.assertEqual(a.say(s, "date", "1987~", by="Ruth")["status"], "confirmed")
        now = a.suggest(s, "date", "1991", tool="ocr/x 2", sure=0.99)
        self.assertEqual((now["value"], now["status"]), ("1987~", "confirmed"))
        self.assertEqual([x["value"] for x in now["suggestions"]], ["1991"], "a newer version of the tool replaced its own offer")
        # even a tool that claims to replace a person's fact is not obeyed
        a.write([{"about": s, "kind": "date", "value": "1800", "tool": "bad/x", "sure": 1, "replaces": [now["id"]], "takes_back": [now["id"]]}])
        self.assertEqual(a.answer(s, "date")["value"], "1987~")

    def test_two_people_disagree_until_it_is_settled(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "date", "1987", by="Ruth")
        now = a.say(s, "date", "1988", by="Omar")
        self.assertEqual(now["status"], "to be settled")
        self.assertEqual({c["value"] for c in now["choices"]}, {"1987", "1988"})
        self.assertEqual(a.item(s)["settle"], 1)
        now = a.settle(s, "date", "1987", by="Omar")
        self.assertEqual((now["status"], now["value"], a.item(s)["settle"]), ("confirmed", "1987", 0))
        self.assertEqual(len(a.history(s)), 4, "nothing is lost")

    def test_every_title_is_found_until_it_is_settled(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "title", "On the pier", by="Ruth")
        a.say(s, "title", "The landing stage", by="Omar")
        found = lambda w: search.find(a, {"words": w})["total"]  # noqa: E731
        self.assertEqual((found("pier"), found("landing")), (1, 1))
        a.settle(s, "title", "On the pier", by="Omar")
        self.assertEqual((found("pier"), found("landing")), (1, 0))

    def test_the_same_answer_from_two_people_is_no_disagreement(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "date", "1987", by="Ruth")
        self.assertEqual(a.say(s, "date", "1987", by="Omar")["status"], "confirmed")
        self.assertEqual(a.say(s, "date", "1986", by="Omar")["status"], "to be settled", "Ruth still says 1987")

    def test_reject_stays_rejected(self):
        a = self.archive()
        s, p = setup.item(a), a.new("person", "Ida Vale", by="Ruth")
        a.suggest(s, "person", key=f"{p}/in", tool="faces/x 1", sure=0.7)
        self.assertEqual(a.db.execute("SELECT count(*) FROM links").fetchone()[0], 1)
        self.assertEqual(a.reject(s, "person", f"{p}/in", by="Ruth")["status"], "no")
        self.assertEqual(a.suggest(s, "person", key=f"{p}/in", tool="faces/x 2", sure=0.99)["status"], "no")
        self.assertEqual(a.db.execute("SELECT count(*) FROM links").fetchone()[0], 0)

    def test_take_back_restores_what_was_replaced(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "title", "Lake", by="Ruth")
        second = a.say(s, "title", "River", by="Ruth")
        a.say(s, "title", "Sea", by="Ruth")
        self.assertEqual(a.answer(s, "title")["status"], "confirmed", "a chain of corrections has one answer")
        a.take_back(s, [a.answer(s, "title")["id"]], by="Ruth")
        self.assertEqual(a.answer(s, "title")["value"], "River")
        a.take_back(s, [second["id"]], by="Ruth")
        self.assertEqual(a.answer(s, "title")["value"], "Lake")

    def test_wrong_input_is_refused(self):
        a = self.archive()
        s = setup.item(a)
        for wrong in (lambda: a.say(s, "date", "yesterday", by="Ruth"), lambda: a.say(s, "date", "1987", by=" "),
                      lambda: a.say("nonsense", "date", "1987", by="Ruth"), lambda: a.take_back(s, ["nope"], by="Ruth")):
            self.assertRaises(CoreError, wrong)


class Bulk(setup.Case):
    def test_leaves_different_answers_alone_and_undoes_in_one_step(self):
        a = self.archive()
        shas = [setup.item(a) for _ in range(30)]
        a.say(shas[0], "date", "1950", by="Omar")
        a.say(shas[1], "date", "1987", by="Ruth")
        a.suggest(shas[2], "date", "1960", tool="x/y", sure=0.99)
        change = {"kind": "date", "value": "1987"}
        plan = bulk.plan(a, shas, change)
        self.assertEqual((plan["new"], plan["same"], [d["value"] for d in plan["different"]]), (28, 1, ["1950"]))
        before = everything(a)
        done = bulk.apply(a, shas, change, by="Ruth", label="Holiday")
        self.assertEqual((done["changed"], done["left"]), (28, 1))
        self.assertEqual(a.answer(shas[0], "date")["value"], "1950")
        self.assertEqual(a.answer(shas[2], "date")["value"], "1987")
        a.say(shas[5], "date", "1999", by="Ruth")  # a later correction
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual(a.answer(shas[5], "date")["value"], "1999", "stays")
        self.assertEqual(a.answer(shas[2], "date")["value"], "1960")
        now = everything(a)
        self.assertEqual([r for r in now["items"] if shas[5] not in r], [r for r in before["items"] if shas[5] not in r])
        bulk.redo(a, done["batch"], by="Ruth")
        self.assertEqual(a.answer(shas[2], "date")["value"], "1987")
        self.assertRaises(CoreError, bulk.redo, a, done["batch"], by="Ruth")
        self.assertFalse(bulk.recent(a)[0]["undone"])

    def test_undo_after_a_correction_leaves_no_false_disagreement(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "date", "1950", by="Omar")
        done = bulk.apply(a, [s], {"kind": "date", "value": "1987"}, by="Ruth", different="replace")
        a.say(s, "date", "1988", by="Ruth")
        bulk.undo(a, done["batch"], by="Ruth")
        self.assertEqual((a.answer(s, "date")["status"], a.answer(s, "date")["value"]), ("confirmed", "1988"))

    def test_a_cut_off_bulk_change_does_not_count(self):
        a = self.archive()
        shas = [setup.item(a) for _ in range(5)]
        bulk.apply(a, shas, {"kind": "title", "value": "Party"}, by="Ruth")
        path = facts.files(a.path)[-1]
        a.close()
        data = path.read_bytes()
        path.write_bytes(data[:data.rstrip(b"\n").rfind(b"\n") - 40])  # the closing line and half of the one before it are gone
        shutil.rmtree(a.cache)  # the index would still remember them, and write them down again
        a = self.archive()
        a.rebuild()
        self.assertEqual([a.answer(s, "title")["status"] for s in shas], ["none"] * 5)


class Entities(setup.Case):
    def test_join_and_remove(self):
        a = self.archive()
        s, t = setup.item(a), setup.item(a)
        one, two = a.new("person", "Ida Vale", by="Ruth"), a.new("person", "Grandma Ida", by="Omar")
        a.say(s, "person", key=f"{one}/in", by="Ruth")
        a.say(t, "person", key=f"{two}/wrote", by="Omar")
        a.join(two, one, by="Ruth")
        links = lambda: a.db.execute("SELECT subject, role FROM links ORDER BY role").fetchall()  # noqa: E731
        self.assertEqual(links(), [(one, "in"), (one, "wrote")])
        a.join(one, two, by="Omar")  # pointing at each other, as after a merge: one of them wins, on every copy the same one
        self.assertEqual({x[0] for x in links()}, {min(one, two)})
        a.remove(min(one, two), by="Ruth")
        self.assertEqual(links(), [])
        a.bring_back(min(one, two), by="Ruth")
        self.assertEqual(len(links()), 2)


class Files(setup.Case):
    def test_cut_off_at_every_byte(self):
        a = self.archive()
        s = setup.item(a)
        a.say(s, "title", "Größe 日本", by="Ruth")
        path = facts.files(a.path)[0]
        whole = path.read_bytes()
        a.close()
        start = whole.rstrip(b"\n").rfind(b"\n") + 1
        for cut in range(start, len(whole) + 1):
            for tail in (b"", b"\0" * 7):
                path.write_bytes(whole[:cut] + tail)
                safe.append(path, [facts.line({"id": "later", "n": 9, "about": s, "kind": "note", "value": "x", "by": "Ruth"})])
                got = [f["id"] for f, _ in facts.read_file(path) if f]
                self.assertEqual(got[0], json.loads(whole[:start])["id"])
                self.assertEqual(got[-1], "later")
                self.assertEqual(len(got), 3 if cut >= len(whole) - 1 else 2, (cut, tail))

    def test_a_changed_letter_is_noticed(self):
        good = facts.line({"id": "x", "n": 1, "about": "p-1", "kind": "name", "value": "Ida", "by": "Ruth"})
        self.assertEqual(facts.read_line(good)["value"], "Ida")
        self.assertIsNone(facts.read_line(good.replace("Ida", "Ada")))

    def test_a_copy_made_by_hand_gets_its_own_id(self):
        a = self.archive()
        setup.item(a)
        first = a.copy
        a.close()
        shutil.copytree(self.tmp / "one", self.tmp / "two")
        self.assertNotEqual(self.archive("two").copy, first)
        b = self.archive("one")
        self.assertEqual(b.copy, first)
        b.close()
        (self.tmp / "one").rename(self.tmp / "moved")
        self.assertEqual(self.archive("moved").copy, first, "only moved: still the same copy")

    def test_the_index_fails_once(self):
        """The fact is on the drive but the index could not take it (a full disk): the next change must bring both in."""
        a = self.archive()
        s = setup.item(a)
        real = a.index.added

        def fails(*_):
            raise OSError("no space")
        a.index.added = fails
        self.assertRaises(OSError, a.say, s, "title", "One", by="Ruth")
        a.index.added = real
        a.say(s, "note", "Two", by="Ruth")
        self.assertEqual((a.item(s)["title"], a.answer(s, "note")["value"]), ("One", "Two"))
        before = everything(a)
        a.rebuild()
        self.assertEqual(everything(a), before)

    def test_only_one_program_at_a_time(self):
        from kinfolio.core import Busy
        self.archive()
        self.assertRaises(Busy, self.archive)

    def test_killed_between_the_facts_and_the_index(self):
        a = self.archive()
        s = setup.item(a)
        a.close()
        code = "from kinfolio.core import Archive\na = Archive.open(sys.argv[1])\na.say(sys.argv[2], 'title', 'Saved', by='Ruth')"
        done = setup.child(code, self.tmp / "one", s, kill_at="facts:1")
        self.assertEqual(done.returncode, 77, done.stderr)
        a = self.archive()
        self.assertEqual(a.item(s)["title"], "Saved")


class Copies(setup.Case):
    """Random work on three copies, merged in any order, any number of times: the same answers everywhere."""

    def work(self, a, r, shas, who):
        entities = [i for i, in a.db.execute("SELECT id FROM entities WHERE type<>''")]
        for _ in range(12):
            s, by, pick = r.choice(shas), r.choice(who), r.random()
            if pick < .1:
                entities.append(a.new(r.choice(["person", "place", "event", "group"]), r.choice("ABCDEF"), by=by))
            elif pick < .3:
                a.say(s, "date", r.choice(["1987", "1988", "198X"]), by=by, replace=r.random() < .3)
            elif pick < .4:
                a.suggest(s, "date", r.choice(["1987", "1970"]), tool=r.choice(["a/1", "b/1"]), sure=r.random())
            elif pick < .6 and entities:
                e = r.choice(entities)
                kind = ids.type_of(e)
                a.say(s, kind, key=e + "/in" if kind == "person" else e, by=by, no=r.random() < .3)
            elif pick < .7:
                bulk.apply(a, r.sample(shas, 5), {"kind": "title", "value": r.choice("XYZ")}, by=by, different=r.choice(["leave", "replace", "both"]))
            elif pick < .8:
                change = r.choice(bulk.recent(a) or [None])
                if change:
                    (bulk.redo if change["undone"] else bulk.undo)(a, change["batch"], by=by)
            elif pick < .85 and len(entities) > 1:
                x, y = r.sample(entities, 2)
                if ids.type_of(x) == ids.type_of(y):
                    a.join(x, y, by=by)
            elif pick < .9 and entities:
                a.remove(r.choice(entities), by=by)
            elif pick < .95:
                mine = [h for h in a.history(s) if h["state"] != "taken back" and h["kind"] not in ("item", "take-back") and not h.get("tool")]
                if mine:
                    a.take_back(s, [r.choice(mine)["id"]], by=by)
            else:
                a.say(s, "story", r.choice(["one", "two"]), key="s-1", by=by)

    def test_random_work(self):
        for seed in range(6):
            r = random.Random(seed)
            three = [self.archive(f"{seed}-{n}") for n in "abc"]
            shas = [setup.item(three[0]) for _ in range(12)]
            for round_ in range(4):
                if round_:
                    for a in three:
                        self.work(a, r, shas, ["Ruth", "Omar", "Ida"])
                pairs = list(itertools.permutations(three, 2))
                r.shuffle(pairs)
                if round_ % 2:
                    pairs = pairs[:3]  # an incomplete merge now and then
                for x, y in pairs * 2 if not round_ % 2 else pairs:
                    facts.take_files(x.path, y.path)
                    y.index.update()
            for x, y in list(itertools.permutations(three, 2)) * 2:
                facts.take_files(x.path, y.path)
                y.index.update()
            first = everything(three[0])
            self.assertTrue(first["items"] and first["links"] and first["entities"] and first["batches"], seed)
            for other in three[1:]:
                now = everything(other)
                for table in first:
                    self.assertEqual(first[table], now[table], (seed, table))
            three[0].rebuild()
            self.assertEqual(everything(three[0]), first, "bit by bit and all at once give the same index")

    def test_removed_here_and_added_there(self):
        a, b = self.archive("a"), self.archive("b")
        s = setup.item(a)
        p = a.new("person", "Ida", by="Ruth")
        a.say(s, "person", key=f"{p}/in", by="Ruth")
        sync = lambda: [(facts.take_files(x.path, y.path), y.index.update()) for x, y in ((a, b), (b, a))]  # noqa: E731
        sync()
        a.reject(s, "person", f"{p}/in", by="Ruth")
        sync()
        self.assertEqual(b.answer(s, "person", f"{p}/in")["status"], "no", "a merge doesn't bring it back")
        b.say(s, "person", key=f"{p}/in", by="Omar")
        sync()
        self.assertEqual(a.answer(s, "person", f"{p}/in")["status"], "to be settled")


class Dates(unittest.TestCase):
    def test_spans(self):
        for text, first, last in (("1987", 19870101, 19871231), ("1987-02", 19870201, 19870228), ("198X", 19800101, 19891231), ("19XX~", 19000101, 19991231),
                                  ("1987~", 19870101, 19871231), ("1987-06/1987-08", 19870601, 19870831), ("1987-24", 19871201, 19880229),
                                  ("../1950", 0, 19501231), ("1950/..", 19500101, 99991231), ("1987-06-14T10:30:00", 19870614, 19870614)):
            self.assertEqual(edtf.span(text)[:2], (first, last), text)
        for wrong in ("1987-13", "1987-02-30", "87", "", "1990/1980", "../..", None, "1987-06-14T25:00:00"):
            self.assertFalse(edtf.valid(wrong), wrong)

    def test_what_people_type(self):
        for typed, want in (("about 1987", "1987~"), ("c. 1920", "1920~"), ("summer 1990", "1990-22"), ("14 June 1987", "1987-06-14"), ("June 14, 1987", "1987-06-14"),
                            ("1980s", "198X"), ("the 1980s", "198X"), ("between 1985 and 1987", "1985/1987"), ("1985-1987", "1985/1987"), ("before 1950", "../1950"),
                            ("after June 1950", "1950-06/.."), ("Sept 1960", "1960-09"), ("1960?", "1960?"), ("maybe 1960", "1960?"), ("early 1980s", "1980/1983"), ("1987-06", "1987-06")):
            self.assertEqual(edtf.read(typed), want, typed)
        for typed, want in (("14/06/1987", "1987-06-14"), ("6/14/1987", "1987-06-14"), ("5.6.2009", "2009-06-05"), ("6/6/2009", "2009-06-06"), ("Christmas 1987", "1987-12-25"), ("Christmas Eve 1987", "1987-12-24"),
                            ("New Year's Eve 1999", "1999-12-31"), ("circa 1920", "1920~"), ("ca 1920", "1920~"), ("ca. 1920", "1920~"), ("c1920", "1920~"), ("about Christmas 1987", "1987-12-25~")):
            self.assertEqual(edtf.read(typed), want, typed)
        for wrong, words in (("06/05/1987", "Is that 6 May or 5 June\\?"), ("32.1.1987", "There is no 32 January 1987"), ("June 87", "four digits"), ("31 February 1978", "There is no 31 February 1978"),
                             ("soon", "could not read .soon."), ("June", "could not read .June."), ("Christmas", "could not read .Christmas."), ("Car 1987", "could not read .Car 1987."), ("about the Sixties", "read .about the Sixties.")):
            self.assertRaisesRegex(ValueError, words, edtf.read, wrong)

    def test_words(self):
        for text, want in (("1987~", "about 1987"), ("1987-06-14T10:00:00", "14 June 1987"), ("198X", "the 1980s"), ("1987-22", "summer 1987"),
                           ("../1950", "before 1950"), ("1985/1987", "1985 to 1987"), (None, "Date not known"), ("19XX", "the 1900s")):
            self.assertEqual(edtf.words(text), want)


if __name__ == "__main__":
    unittest.main()
