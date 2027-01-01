"""The Back button: from person to person in the tree, and back the same way."""
import json
import unittest

from rig import Rig
from test_ui_flows import Hands


class Back(unittest.TestCase):
    def test_from_person_to_person_and_back(self):
        with Rig(samples=True) as r, Hands(1200, 700) as b:
            b.begin(r)
            one, two = (r.ask("find/names", words=n, kinds=["person"])["names"][0]["id"] for n in ("Elena Marsh", "Ida Vale"))
            head = lambda name: f"document.querySelector('.lifeHead h1')?.textContent === {json.dumps(name)}"  # noqa: E731
            b.go("#tree")
            b.wait("document.querySelector('.canvas')")
            b.go(f"#person/{one}")
            b.wait(head("Elena Marsh"))
            b.js("void (document.getElementById('detail').scrollTop = 300)")
            far = b.js("document.getElementById('detail').scrollTop")
            self.assertGreater(far, 0)
            b.go(f"#person/{two}")
            b.wait(head("Ida Vale"))
            self.assertEqual(b.js("document.getElementById('detail').scrollTop"), 0)
            self.assertEqual(b.js("document.getElementById('back').title"), "Back to Elena Marsh")
            b.js("void document.getElementById('back').click()")
            b.wait(head("Elena Marsh"))
            b.wait(f"Math.abs(document.getElementById('detail').scrollTop - {far}) < 3")      # where somebody was reading
            b.wait("document.getElementById('back').title === 'Back to your family tree'")
            b.js("void document.getElementById('back').click()")
            b.wait("location.hash === '#tree' && document.querySelector('.canvas')")
            self.assertEqual(b.problems, [])
            self.assertLess(b.js("document.getElementById('rail').getBoundingClientRect().height"), 70, "the menu stays one line in the window KinFolio opens")

    def test_nothing_to_go_back_to(self):
        with Rig(samples=True) as r, Hands() as b:
            b.begin(r)
            for _ in range(30):         # to the very first page
                if b.js("document.getElementById('back').disabled"):
                    break
                b.js("document.getElementById('back').click(), new Promise(r => setTimeout(r, 250))")
            self.assertTrue(b.js("document.getElementById('back').disabled && !!document.getElementById('page').textContent"))


if __name__ == "__main__":
    unittest.main()
