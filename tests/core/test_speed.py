"""Speed with 100,000 made-up records (facts only, no pictures). The limits are wide; the measured times are printed."""
import random
import shutil
import tempfile
import time
import unittest
from pathlib import Path

import setup
from kinfolio.core import Archive, bulk, facts, groups, ids, search

ITEMS = 100_000
WORDS = "lake garden boat winter honey letter birthday train bicycle church harbour picnic storm piano dog school orchard candle window market".split()


def make(path: Path) -> dict:
    """An archive as after years of use: 100,000 items, 300 people, 200 places, 400 events, half of the items described."""
    r, writer, n, batch = random.Random(1), facts.Writer(path, "c-aaaaaaaaaaaaaaaa"), 0, []

    def add(about, kind, value=True, key="", tool=None, sure=None):
        nonlocal n
        n += 1
        batch.append({"id": f"{n:016x}", "n": n, "at": "2026-01-01T00:00:00Z", "about": about, "kind": kind, "key": key, "value": value, "tool": tool, "sure": sure, "by": None if tool else "Ruth"})
        if len(batch) >= 20000:
            writer.add(batch)
            batch.clear()
    made = {k: [ids.derived(k, i) for i in range(count)] for k, count in (("person", 300), ("place", 200), ("event", 400), ("group", 40))}
    for kind, those in made.items():
        for i, one in enumerate(those):
            add(one, "is", kind)
            add(one, "name", f"{kind.title()} {WORDS[i % 20]} {i}")
    shas = []
    for i in range(ITEMS):
        sha = f"{r.getrandbits(256):064x}"
        shas.append(sha)
        year = 1930 + int(90 * r.random() ** .5)
        name, folder = f"IMG_{i:06}.jpg", f"Import {i // 5000}/{year} {r.choice(WORDS)}"
        add(sha, "item", {"name": name, "folder": folder, "path": f"originals/{year}/{folder}/{name}", "size": 3_000_000, "type": "photo" if i % 20 else "document", "import": f"m-{i // 5000:016}", "width": 4000, "height": 3000,
                          "look": f"{r.getrandbits(128):032x}"}, key=f"m-{i // 5000:016}")
        add(sha, "date", f"{year}-{r.randint(1, 12):02}-{r.randint(1, 28):02}T{r.randint(8, 20):02}:00:00" if i % 3 else str(year), tool="camera" if i % 3 else "folder-name", sure=None if i % 3 else .6)
        for p in {made["person"][int(300 * r.random() ** 2)] for _ in range(r.choice((0, 1, 1, 2, 3)))}:  # some are in many photos
            add(sha, "person", key=p + "/in", tool=None if i % 2 else "faces/x", sure=None if i % 2 else .7)
        if i % 2:
            add(sha, "place", key=r.choice(made["place"]))
            add(sha, "event", key=made["event"][year * 7 % 400])
        if i % 20 == 0:
            add(sha, "text", " ".join(r.choice(WORDS) for _ in range(250)))
        if i % 10 == 0:
            add(sha, "title", f"{r.choice(WORDS)} by the {r.choice(WORDS)}")
    writer.add(batch)
    return {**made, "shas": shas, "facts": n}


class Speed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="kf-core-speed "))
        cls.addClassCleanup(shutil.rmtree, cls.tmp, ignore_errors=True)
        cls.made = make(cls.tmp / "archive")
        start = time.perf_counter()
        cls.a = Archive.open(cls.tmp)
        cls.addClassCleanup(cls.a.close)
        cls.built = time.perf_counter() - start

    def timed(self, what, limit, work, times=3):
        best = []
        for _ in range(times):
            start = time.perf_counter()
            answer = work()
            best.append(time.perf_counter() - start)
        print(f"  {what:<58}{min(best) * 1000:8.1f} ms   (first {best[0] * 1000:.0f})")
        self.assertLess(min(best), limit, what)
        return answer

    def test_all(self):
        a, m = self.a, self.made
        size = sum(p.stat().st_size for p in facts.files(a.path)) / 1e6
        print(f"\n  {ITEMS:,} items, {m['facts']:,} facts ({size:.0f} MB); index made from nothing in {self.built:.1f} s, {a.index.path.stat().st_size / 1e6:.0f} MB")
        self.assertLess(self.built, 100)
        p, q, place, event = m["person"][3], m["person"][4], m["place"][5], m["event"][2010 * 7 % 400]
        find = lambda f, **k: lambda: search.find(a, f, limit=60, **k)  # noqa: E731
        self.assertEqual(self.timed("first page, everything", .3, find({}))["total"], ITEMS)
        self.timed("page 1500", .3, find({}, offset=90_000))
        self.timed("one person", .3, find({"people": [p]}))
        self.assertGreater(self.timed("two people together", .3, find({"people": [p, q], "sure": "suggested"}))["total"], 0)
        self.assertGreater(self.timed("person + years + type", .3, find({"people": [p], "years": [1960, 1989], "types": ["photo"]}))["total"], 0)
        self.timed("person + year + place + event + type + words", .3, find({"people": [p], "years": [1950, 2020], "places": [place], "events": [event], "types": ["photo"], "words": "lake"}))
        self.assertGreater(self.timed("a word", .5, find({"words": "piano"}, snippets=True))["total"], 1000)
        self.assertGreater(self.timed("two words and a name", .5, find({"words": "piano storm person"}))["total"], 0)
        self.assertGreater(self.timed("the start of a word", .5, find({"words": "orch"}))["total"], 1000)
        self.timed("without people, newest first", .5, find({"missing": ["people"]}, sort="newest"))
        self.timed("everything, newest first", .5, find({}, sort="newest"))
        self.timed("without place, event and people", .8, find({"missing": ["place", "event", "people"]}))
        self.timed("without the backs and halves of pairs", .3, find({"pairs": False}))
        self.timed("everything to review", .5, find({"status": "to review"}))
        self.timed("four words with snippets", 1, find({"words": "lake piano storm person"}, snippets=True))
        self.timed("all counts beside the list, for everything", 2.5, lambda: search.facets(a, {}))
        self.timed("all counts beside the list, for one person", .5, lambda: search.facets(a, {"people": [p]}))
        self.timed("numbers for the home page", .5, lambda: search.counts(a))
        self.timed("300 people with their counts", .5, lambda: search.entities(a, "person"))
        self.timed("everything about one item", .05, lambda: a.about(m["shas"][777]))
        self.timed("one answer from a person", .3, lambda: a.say(m["shas"][5], "title", f"T{time.perf_counter()}", by="Ruth"))
        self.timed("the review page", .5, lambda: search.review(a, kind="date"))
        self.timed("offered groups", 8, lambda: groups.offers(a, ("event", "folder", "day")), 1)
        shas = search.shas(a, {"events": [event]})[:1000]
        self.assertGreater(len(shas), 500)
        done = self.timed(f"tag {len(shas)} items at once", 10, lambda: bulk.apply(a, shas, {"kind": "group", "key": m["group"][0]}, by="Ruth"), 1)
        self.timed("undo that", 10, lambda: bulk.undo(a, done["batch"], by="Ruth"), 1)
        a.close()
        start = time.perf_counter()
        type(self).a = a = Archive.open(self.tmp)
        self.addClassCleanup(a.close)
        print(f"  {'open it again':<58}{(time.perf_counter() - start) * 1000:8.1f} ms")


if __name__ == "__main__":
    unittest.main()
