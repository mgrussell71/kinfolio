"""The documents are right: every example in them is run, or read back."""
import json
import re
import unittest
from pathlib import Path

import setup
from kinfolio.core import addons, archive, facts
from kinfolio.core.paths import CoreError

HERE = Path(__file__).resolve().parents[2] / "docs"


class Documents(setup.Case):
    def test_every_example_in_api_md(self):
        blocks = re.findall(r"```python\n(.*?)```", (HERE / "API.md").read_text("utf-8"), re.S)
        self.assertGreater(len(blocks), 14)
        names = {"root": self.tmp / "one", "other": self.tmp / "two", "samples": setup.SAMPLES}
        try:
            for i, block in enumerate(blocks):
                try:
                    exec(compile(block, f"API.md, example {i + 1}", "exec"), names)
                except Exception as problem:
                    raise AssertionError(f"example {i + 1} fails: {problem!r}\n{block}") from problem
        finally:
            names["a"].close()

    def test_format_md(self):
        text = (HERE / "FORMAT.md").read_text("utf-8")
        self.assertEqual(text, Path(archive.__file__).with_name("FORMAT.md").read_text("utf-8"), "the two are the same")
        lines = re.findall(r'^\{"id".*$', text, re.M)
        self.assertGreater(len(lines), 15)
        for line in lines:
            self.assertIsNotNone(facts.read_line(line), line)
        everything = [{**facts.read_line(x), "copy": "c-a"} for x in lines]
        lake = facts.resolve([f for f in everything if f["about"].startswith("d6a5")], {"b-dddddddddddddddd"})
        self.assertEqual((lake[("date", "")]["value"], lake[("date", "")]["by"]), ("1978-07~", "Ruth"), "as the document says")
        self.assertEqual(lake[("who", "f-neow7wi6log2llzy")]["status"], "no")
        self.assertNotIn(("event", "e-cccccccccccccccc"), lake)
        self.assertTrue(facts.dropped([f for f in everything if f["about"].startswith("b-")]))

    def test_every_kind_that_is_used_is_described(self):
        text = (HERE / "FORMAT.md").read_text("utf-8")
        a, _ = setup.family_archive(self.tmp / "a")
        self.opened.append(a)
        for kind, in a.db.execute("SELECT DISTINCT kind FROM facts").fetchall():
            self.assertIn(f"`{kind}`", text)

    def test_the_guides_for_tools(self):
        for row in addons.status():
            self.assertTrue((HERE / "tools" / row["guide"]).exists(), row["guide"])
        guide = (HERE / "tools/README.md").read_text("utf-8")
        folder = self.tmp / "example"
        folder.mkdir()
        sheet, *_ = re.findall(r"```json\n(.*?)```", guide, re.S)
        json.loads(sheet)
        (folder / "addon.json").write_text(sheet, "utf-8")
        (folder / "run.py").write_text(re.search(r"```python\n(.*?)```", guide, re.S)[1].replace('"", 0.0', '"Dear Ida", 0.6'), "utf-8")
        tool = addons.Program(folder)
        try:
            self.assertEqual(tool.ask({"id": "x", "pictures": []})["suggestions"][0]["value"], "Dear Ida")
        finally:
            tool.close()

    def test_a_person_can_find_a_photo_with_file_explorer(self):
        a, _ = setup.family_archive(self.tmp / "a")
        self.opened.append(a)
        self.assertIn("originals", (a.path / "READ ME.txt").read_text("utf-8"))
        self.assertTrue((a.path / "FORMAT.md").exists())
        self.assertEqual(len(list((a.path / "originals/1978/1978-07 Summer at the lake").glob("lake 1~*.jpg"))), 1)
        self.assertRaises(CoreError, a.say, "nonsense", "title", "x", by="Ruth")


if __name__ == "__main__":
    unittest.main()
