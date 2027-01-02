"""KinFolio Viewer.html: quick, without the program, and with what the family wrote. (The app's own tests try it further, through its calls.)"""
import json
import os
import shutil
import sys
import unittest
from pathlib import Path
from urllib.parse import unquote

import setup
from kinfolio.core import faces, family, importer, jobs, merge, picture, safe, search, welcome
from kinfolio.web import viewer

sys.path.append(str(Path(__file__).resolve().parents[1]))
from browser import Browser, edge  # noqa: E402


def data(root, name):
    text = safe.read(root / "viewer" / "data" / name).decode("utf-8")
    return json.loads(f"[{text[text.index('(') + 1:text.rindex(')')]}]")


class Viewer(setup.Family):
    def write(self, a=None):
        job = jobs.Job().run(viewer.write, a or self.a)
        self.assertEqual(job.state, "done", job.error)
        return job.result

    def items(self):
        return {i["sha"]: i for i in data(self.a.root, "items-0000.js")[1]}

    def test_photos_are_shown_from_their_viewing_copies(self):
        a = self.a
        self.write()
        for i in self.items().values():
            self.assertEqual(i["small"].startswith("viewer/small/"), i["type"] != "photo", i["name"])
            self.assertTrue(all(safe.exists(a.root / unquote(x)) for x in (i["file"], i["view"], i["small"]) if x))
            self.assertEqual(unquote(i["file"]), a.original(i["sha"]).relative_to(a.root).as_posix())
            self.assertEqual(i["view"] and unquote(i["view"]), (v := a.viewing(i["sha"])) and v.relative_to(a.root).as_posix())
        self.assertEqual(len(list((a.root / "viewer" / "small").rglob("*.jpg"))), sum(i["type"] != "photo" for i in self.items().values()))

    def test_what_is_not_there(self):
        """Without its viewing copy a photo is shown small, or that copy is made again. An original that is gone, or cut off, isn't offered."""
        a = self.a
        view, gone, cut = self.sha["Christmas 1987/xmas_1.jpg"], self.sha["Christmas 1987/xmas_2.jpg"], self.sha["Christmas 1987/xmas_3.jpg"]
        small = self.sha["Christmas 1987/xmas_4.jpg"]
        for sha in (view, small):
            os.remove(safe.long(a.viewing(sha)))
        os.remove(safe.long(a.thumb(view) or picture.thumb_path(a, view)))
        os.remove(safe.long(a.original(gone)))
        a.original(cut).write_bytes(b"short")
        self.write()
        items = self.items()
        self.assertTrue(items[view]["view"] and a.viewing(view))
        self.assertEqual((items[small]["view"], items[small]["small"][:13]), (None, "viewer/small/"))
        self.assertEqual((items[gone]["file"], items[cut]["file"]), (None, None))
        self.assertTrue(items[gone]["view"] and items[cut]["view"])

    def test_the_order_within_a_date(self):
        a = self.a
        folder = self.tmp / "Slides 1971"
        folder.mkdir()
        for n in (10, 2, 1):
            (folder / f"note {n}.txt").write_text(f"This is number {n}", "utf-8")
        importer.add_folder(jobs.quiet(), a, folder, by="Ruth", then=())
        self.write()
        self.assertEqual([i["name"] for i in self.items().values() if i["name"].startswith("note ")], ["note 1.txt", "note 2.txt", "note 10.txt"])

    def test_without_the_parts(self):
        """The faces that are there stay, also when new ones can't be cut out for a while."""
        a, ida = self.a, self.tree()["Ida Vale"]
        faces.name(a, faces.groups(a)[0], ida, by="Ruth")
        self.write()
        face = a.root / "viewer" / "faces" / f"{ida}.jpg"
        self.assertTrue(face.exists())
        shutil.rmtree(a.cache / "faces")
        a.close()
        ran = setup.child("""
import sys
from pathlib import Path
sys.path[:] = [p for p in sys.path if not any((Path(p) / x).exists() for x in ('PIL', 'numpy', 'cv2', 'pillow_heif'))]
from kinfolio.core import Archive
from kinfolio.web import viewer
with Archive.open(sys.argv[1]) as a:
    print(viewer.write(None, a)["items"])
""", a.root)
        self.assertEqual(ran.stdout.strip(), "61", ran.stderr)
        self.assertTrue(face.exists())
        self.assertIn(f"viewer/faces/{ida}.jpg", [p["face"] for p in data(a.root, "people.js")[0]])

    def test_how_sure(self):
        a, shas = self.a, search.shas(self.a, {"missing": ["date"]})[:2]
        a.suggest_many([{"about": s, "kind": "date", "value": "1987", "sure": sure} for s, sure in zip(shas, (.6, .95))], tool="test/x 1")
        self.write()
        one, two = (self.items()[s] for s in shas)
        self.assertEqual([(i["guess"], i.get("probably", False)) for i in (one, two)], [(True, False), (False, True)], "a weak guess never says probably")

    def test_the_words_and_the_family(self):
        a = self.a
        self.write()
        self.assertEqual(data(a.root, "about.js")[0]["welcome"], [], "the app's example words aren't the family's")
        self.assertFalse(viewer.changed(a))
        welcome.write(a, "Our <b>words</b>.\n\nTwo.", by="Ruth")
        self.assertTrue(viewer.changed(a))
        welcome.write(self.archive("b"), "Others.", by="Omar")
        self.opened[-1].close()
        merge.two_way(None, a, self.tmp / "b", by="Ruth")
        one = family.add_person(a, "Elena Marsh", by="Ruth")["person"]
        two = family.add_person(a, "Otto Marsh", "sibling", one, by="Ruth", sex="M")["person"]
        self.write()
        self.assertEqual(sorted(data(a.root, "about.js")[0]["welcome"]), [["Omar", "Others."], ["Ruth", "Our <b>words</b>.\n\nTwo."]])
        self.assertEqual(data(a.root, "family.js")[0]["siblings"], [sorted((one, two))])
        if not edge():
            return
        with Browser() as b:
            b.open((a.root / viewer.VIEWER).as_uri())
            b.wait("document.querySelector('.words')")
            text = b.js("document.querySelector('main').innerText")
            self.assertTrue("Our <b>words</b>." in text and "Others." in text and "More than one person" in text, text)
            b.js(f"void (location.hash = '#tree/{one}')")
            b.wait("document.querySelector('.kinSpot.focus')")
            self.assertIn("brother", b.js("document.querySelector('.treeView').innerText"))
            b.js(f"void (location.hash = '#person/{two}')")
            b.wait("document.querySelector('.kin')")
            self.assertIn("Elena Marsh", b.js("document.querySelector('.kin').innerText"))
            self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
