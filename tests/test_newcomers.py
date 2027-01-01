"""Somebody new: nobody is added twice by accident, and everybody gets a place in the family."""
import unittest

from rig import Rig
from test_ui_flows import Hands

FIND = "Find someone in the family, or add a new person"


class Calls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = cls.enterClassContext(Rig(samples=True))
        cls.r.ask("who/set", by="Ruth", me=None)

    def names(self, words, **more):
        return [(n["name"], bool(n.get("near"))) for n in self.r.ask("find/names", words=words, kinds=["person"], near=True, **more)["names"]]

    def test_almost_the_same_name(self):
        for typed in ("Helena Marsh", "Elena March", "Elenna Marshe", "Ellie Marsh", "lena", "Elena Rosamund", "Elena Jane Marsh"):
            self.assertEqual(self.names(typed)[:1], [("Elena Marsh", True)], typed)
        self.assertEqual(self.names("elena"), [("Elena Marsh", False)])       # somebody has that name: nothing is guessed
        for typed in ("Zelda Nobody", "Xy", "", "Bartholomew"):
            self.assertFalse([n for n in self.names(typed) if n[1]], typed)
        self.assertEqual(self.r.ask("find/names", words="Elena March", kinds=["person"])["names"], [])      # only when it is asked for
        self.assertEqual([n["name"] for n in self.r.ask("find/names", words="Lake hose", kinds=["place"], near=True)["names"]], ["Lake house"])

    def test_a_place_in_one_step_with_one_undo(self):
        r = self.r
        jonas = r.ask("find/names", words="Jonas Marsh", kinds=["person"])["names"][0]["id"]
        for as_, kind in (("child", "parents"), ("parent", "children"), ("partner", "partners"), ("sibling", "siblings")):
            new = r.ask("person/new", name="Rosa Testling", to=jonas, **{"as": as_})
            self.assertIn(jonas, [p["id"] for p in r.ask("person/life", person=new["person"]["id"])["family"][kind]], as_)
            r.ask("many/undo", batch=new["batch"])
            self.assertEqual(r.ask("tree/list", words="Testling")["total"], 0)

    def test_who_has_no_place_yet(self):
        r, before = self.r, self.r.ask("tree/alone")["total"]
        self.assertEqual(r.ask("review/counts")["alone"], before)
        one, two = (r.ask("person/new", name=n)["person"]["id"] for n in ("Abel Loose", "Bea Loose"))
        friend = r.ask("person/new", name="Cy Friendly", outside=True)["person"]["id"]
        there = {p["id"] for p in r.ask("tree/alone")["people"]}
        self.assertTrue({one, two} <= there and friend not in there)
        life = r.ask("person/life", person=one)
        self.assertEqual((life["alone"], life["outside"]), (True, False))
        self.assertEqual((r.ask("person/life", person=friend)["alone"], r.ask("person/life", person=friend)["outside"]), (False, True))
        undo = r.ask("person/outside", person=one)["batch"]
        self.assertEqual(r.ask("tree/alone")["total"], before + 1)
        r.ask("many/undo", batch=undo)
        self.assertEqual(r.ask("tree/alone")["total"], before + 2)
        r.ask("tree/link", person=one, other=two, **{"as": "sibling"})
        self.assertEqual(r.ask("tree/alone")["total"], before)
        r.ask("tree/link", person=one, other=friend, **{"as": "partner"})         # family after all
        self.assertFalse(r.ask("person/life", person=friend)["outside"])


class Pages(unittest.TestCase):
    def test_from_a_face_to_a_place_in_the_tree(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            for one in r.ask("faces/suggested", limit=10)["people"]:        # the guesses are all refused, so there are faces without a name
                r.ask("faces/refuse", faces=[{"sha": f["sha"], "face": f["face"]} for f in one["faces"]], person=one["person"]["id"])
            total = r.ask("tree/list")["total"]
            b.go("#faces")
            b.wait("document.querySelector('.naming .faceTicks')")
            b.fill(FIND, "Elena March")
            b.wait("document.querySelector('.choices li.near') && document.querySelector('.naming .choices').innerText.includes('Did you mean')")
            b.key("Enter")          # asks first, and shows who is there already
            b.wait("document.querySelector('dialog[open] .likeThem')")
            self.assertEqual(r.ask("tree/list")["total"], total)
            b.js("void document.querySelector('dialog[open] .likeThem button').click()")
            b.wait("document.getElementById('notice').textContent.includes('Elena Marsh')")
            self.assertEqual(r.ask("tree/list")["total"], total, "nobody was added")
            b.undo()

            b.wait("document.querySelector('.naming .faceTicks')")
            b.fill(FIND, "Rosa Testling", enter=True)
            b.wait("document.querySelector('dialog[open] .placeForm select')")
            b.js("(() => { const s = document.querySelector('dialog .placeForm select'); s.value = 'child'; s.dispatchEvent(new Event('change')); })()")
            b.press("Add as a new person", "dialog")
            b.wait("document.querySelector('dialog[open] .boxError').textContent.includes('Choose whose child')")
            b.fill("Of whom?", "Jonas", enter=True)
            b.wait("document.querySelector('dialog .placeForm').innerText.includes('Jonas Marsh')")
            b.press("Add as a new person", "dialog")
            b.wait("document.getElementById('notice').textContent.includes('Rosa Testling')")
            rosa = r.ask("tree/list", words="Rosa Testling")["people"][0]
            self.assertGreater(rosa["count"], 0)
            self.assertEqual([p["name"] for p in r.ask("person/life", person=rosa["id"])["family"]["parents"]], ["Jonas Marsh"])

            loose = r.ask("person/new", name="Abel Loose")["person"]["id"]
            self.assertEqual(r.ask("status")["counts"]["alone"], 1)          # part of the number beside "To answer"
            b.go("#review/alone")
            b.press("Say how", ".askRows")
            b.wait("document.querySelector('dialog[open] .placeForm select')")
            b.js("(() => { const s = document.querySelector('dialog .placeForm select'); s.value = 'sibling'; s.dispatchEvent(new Event('change')); })()")
            b.fill("Of whom?", "Rosa", enter=True)
            b.wait("document.querySelector('dialog .placeForm').innerText.includes('Rosa Testling')")
            b.press("Save", "dialog")
            b.wait("document.body.innerText.includes('Everybody has a place')")
            self.assertEqual([p["name"] for p in r.ask("person/life", person=loose)["family"]["parents"]], ["Jonas Marsh"])
            self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
