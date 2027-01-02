"""Bringing in a tree from RootsMagic on the page Add: choosing the file, what would happen, the pictures, and taking it back."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from browser import edge
from rig import ROOT, Refused, Rig
from test_ui_flows import Hands

sys.path.insert(0, str(ROOT / "app"))
import rootsmagic_file as made  # noqa: E402


class Calls(unittest.TestCase):
    def setUp(self):
        self.pc = Path(tempfile.mkdtemp(prefix="kf-rm-"))
        self.addCleanup(shutil.rmtree, self.pc, True)
        self.file = made.write(self.pc / "Our tree.rmtree")

    def test_look_take_and_a_folder_that_moved(self):
        with Rig() as r:
            r.ask("who/set", by="Ruth")
            self.assertEqual([t["name"] for t in r.ask("folders/list", path=str(self.pc), trees=True)["trees"]], ["Our tree.rmtree"])
            self.assertEqual(r.ask("folders/list", path=str(self.pc))["trees"], [])
            look = r.ask("tree/open", path=str(self.file))
            self.assertEqual((look["people"], look["newer"], look["media"]["files"], look["media"]["found"], look["media"]["missing"]), (5, False, 5, 5, []))
            self.assertEqual(r.ask("status")["counts"]["items"], 0, "looking changes nothing")
            (self.pc / "Our tree_media").rename(self.pc / "Elsewhere")
            self.assertEqual(r.ask("tree/open", path=str(self.file))["media"]["found"], 0)
            self.assertEqual(r.ask("tree/open", path=str(self.file), media=str(self.pc / "Elsewhere"))["media"]["found"], 5)
            (self.pc / "Elsewhere" / "letter.html").unlink()
            done = r.finish(r.ask("tree/take", path=str(self.file), media=str(self.pc / "Elsewhere")))
            self.assertEqual((done["state"], done["result"]["media"]["linked"], done["result"]["media"]["missing"]), ("done", 3, ["letter.html"]))
            for what, words in (({"path": str(self.pc / "no.rmtree")}, "no file"), ({"path": str(self.pc / "x.txt")}, "family tree file"), ({"path": "Our tree.rmtree"}, "family tree file")):
                with self.assertRaises(Refused) as no:
                    r.ask("tree/open", **what)
                self.assertIn(words, no.exception.answer["error"])

    @unittest.skipUnless(edge(), "needs Microsoft Edge")
    def test_on_the_page(self):
        with Rig() as r, Hands() as b:
            r.ask("who/set", by="Ruth")
            b.begin(r)
            b.go("#add")
            b.press("Choose a family tree file")
            b.fill("Folder", str(self.pc))
            b.press("Go")
            b.press("Our tree.rmtree")
            b.wait("document.querySelector('dialog[open]')?.innerText.includes('5 pictures and papers')")
            self.assertEqual(r.ask("status")["counts"]["items"], 0)
            b.press("Bring it in")
            b.wait("document.querySelector('#page').innerText.includes('4 pictures and papers linked')", 60)
            nora = next(p for p in r.ask("tree/list", words="Nora")["people"])
            b.go(f"#person/{nora['id']}")
            b.wait("document.querySelector('#page').innerText.includes('1 about her')")
            made.write(self.file, newer=True)
            (self.pc / "Our tree_media" / "letter.html").unlink()
            b.go("#add")
            b.press("Choose a family tree file")
            b.fill("Folder", str(self.file))
            b.press("Go")
            b.wait("document.querySelector('dialog[open]')?.innerText.includes('can\\u2019t be found') && document.querySelector('dialog[open]').innerText.includes('dropped')")
            b.press("Update the tree")
            b.wait("document.querySelector('#page').innerText.includes('The newer family tree is in')", 60)
            b.press("Take it out again")
            b.wait("document.querySelector('#page').innerText.includes('The pictures themselves stay')")
            self.assertEqual(r.ask("tree/list")["total"], 5, "back to how it was")
            self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
