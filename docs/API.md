# KinFolio core: how to use it

Everything a page needs, without reading the code. How things are stored is in `FORMAT.md`; what was repaired since the trial apps, in `CORE-CHANGES.md`. **Every Python example here is run, in this
order, by `tests/core/test_docs.py`**, with the sample family.

## Before you start

- `root` is the folder that holds `app/`, `lib/`, `tools/`. The core makes `archive/` and `cache/` in it.
- Every problem a person should read is a `CoreError`: show `str(problem)` as it is. `Busy` (a CoreError) means another KinFolio has this archive open.
- **Threads.** One `Archive` for the whole server. Every function may be called from any thread; writing waits its turn.
- **Tests.** `runtime\python-3.13.17\python.exe -B tests\core\run.py` runs all (about 8 minutes), with `test_facts` behind it one file.
  `test_break.py` holds the attempts to break it: a full drive, a pulled plug, odd names, damaged files, strange family trees. `test_repairs.py`: every fault the trial apps found.
- **Samples.** In `tests/samples`: `family` (64 files), `later` (a second import, with a newer family tree), `odd` (broken files), and
  `truth.json` (what is true about each). `tests/make_samples.py` draws them again.
- **Without `lib/` or `tools/`** the archive opens and everything that only reads works. Pillow, NumPy, OpenCV and pillow-heif are loaded when they are first used, through `core/later.py`; whatever really needs
  a part that isn't there raises `later.PartMissing` (a `CoreError`), and adding files is refused before it begins. `paths.missing()` is that sentence, or `""`. In your own modules write
  `from kinfolio.core.later import Image, np`, never `import numpy` at the top.
- **Reasons.** What goes wrong with a file is told with `safe.why(problem)`: plain words, never a path. Use it for every reason that is stored or shown: facts go to every copy, and stay.

| Module | For |
|---|---|
| `archive` | open, say, confirm, history, files of an item |
| `search` | find with filters, counts, people and places lists, the review page |
| `bulk` | one change for many items, one undo |
| `importer`, `jobs` | add a folder; long work with progress and Stop |
| `gedcom`, `family` | family trees and relationships; adding somebody by hand; who is in it twice |
| `welcome` | the author's words |
| `faces`, `places`, `groups`, `lookalike`, `scenes` | faces, places, offered and saved groups |
| `picture`, `video`, `documents`, `enhance` | turning, frames, text inside, improved versions |
| `addons` | AI tools |
| `copies`, `merge` | copy, register, health, repair, merge |
| `edtf` | dates |

## Open and import

```python
from pathlib import Path
from kinfolio.core import Archive, Busy, CoreError
from kinfolio.core import addons, bulk, copies, edtf, enhance, faces, family, gedcom, groups, importer, jobs, lookalike, merge, picture, places, safe, scenes, search, welcome

a = Archive.open(root)              # makes an empty archive the first time; a.close() at the end
```

`Archive.open(root, progress)`: the first opening on a new drive makes the index: 35 to 50 seconds for 100,000 items. `progress(text, count)` is called meanwhile; start the
server first and show it. Later openings take a moment. A damaged index is made again by itself, which takes as long as the first opening.
To begin with an empty archive during development, delete `archive/` and `cache/` while KinFolio is closed.

```python
job = jobs.Job("Import").start(importer.add_folder, a, samples / "family", by="Ruth")
job.status()                        # {"name", "state", "text", "done", "total", "seconds", "seconds_left", "result", "error"}
job.wait()
report = job.result                 # {"import", "name", "files", "added", "known", "left", "by_type", "trees", "problems", "seconds", "then"}
assert job.state == "done" and report["added"] == 61 and report["known"] == 3
```

- `seconds_left` is about the step that is going on (`text`), and None until enough of it is done to say.
- A folder that is another KinFolio is refused, and one inside the chosen folder is left out (it is in `problems`): that is what Merge is for. `importer.is_kinfolio(folder)` tells beforehand.
- `state`: running, stopping, stopped, done, failed (then `error` is a sentence to show). `job.stop()` stops at the next file.
- Stopped or unplugged? `importer.unfinished(a)` gives `{folder, name, by, import, there}` or None. Call `add_folder` with the same folder to go on.
  `importer.forget_unfinished(a)` drops the offer; what was added stays.
- **A full drive** ends any job as failed, with a sentence that says so. Nothing is half written, and starting the same thing again goes on. Outside a job it is an `OSError` (nothing was
  saved) or a `sqlite3.OperationalError` (it is saved, only the index has no room; it catches up at the next change or opening). `safe.is_full(problem)` is True for both.
- `problems`: `[{file, why}]`, why in plain words: files that could not be read, and videos that are kept but can't be shown. `known`: exact duplicates, skipped; if the original is missing on
  this drive, it is put back. `trees`: item IDs of family tree files: ask whether to bring them in.
- `then=("alike", "places", "faces", "text")` is the work after the files are in. Leave parts out and start them later with `importer.follow_up(job, a, then=("faces",))`.
- One file: `sha = importer.add_file(a, path, by="Ruth")`.
- **Any function with `job` first** works in `Job().start(function, a, ...)`, or directly with `None` in place of the job.
- Run one writing job at a time. Reading and small answers are fine while a job runs.

## Find things

```python
page = search.find(a, {"years": [1980, 1989], "types": ["photo"]}, sort="date", limit=60, offset=0)
page["total"], page["items"][0]["sha"]
```

Each item: `sha` (its ID everywhere), `type` (photo, video, sound, document), `name`, `folder`, `date` (EDTF), `when` ("June 1959"), `year`, `date_status`, `title`, `title_status`,
`width`, `height`, `seconds`, `pages`, `turn`, `stories` (how many), `faces` (how many), `settle`, `review` (how many wait), `added`, `pair` (the ID of the other one of a pair),
`pair_is` (what that other one is: `back`, `front`, `live`, `still`).
Within one date the order is that of the folder and the name, with 2 before 10. `offset` may be anything up to the total, so the last page is as near as the first.
Sorts: `date` (undated last), `newest`, `added`, `name`. `count=False` leaves out the total; `snippets=True` adds `snippet`, with found words between `\x02` and `\x03`, and `snippet_in`: `story`, `text`, `title` or `name`, the first of these that has the words.

**Filters** (all combine with "and"):

| Filter | Example | Meaning |
|---|---|---|
| `people` | `[ida, marcus]` | together in one item; with `"any_person": True` any of them |
| `role` | `"in"`, `"wrote"`, `"about"` | the role of those people |
| `years`, or `from` and `to` | `[1960, 1969]`, `"1987-06"` | uncertain dates count when they can overlap, suggested ones too |
| `places`, `events`, `groups` | `[lake]` | any of them; groups with a rule work too |
| `types` | `["photo", "video"]` | |
| `words` | `boat "blue tin"` | in names, folders, titles, stories, texts, and names of people, places and events. The start of a word is enough; quoted words stay together; accents don't matter. A year also finds what is dated in it |
| `missing` | `["people", "date"]` | `date`, `exact date`, `title`, `story`, `people`, `place`, `event`, `group` (in no album), `text`, `position` |
| `dated` | `True`, `False` | |
| `sure` | `"confirmed"`, `"suggested"` | usually "probably" counts and weaker suggestions don't. `confirmed`: without "probably"; `suggested`: everything. It is about people, places, events and groups |
| `status` | `"to review"`, `"to be settled"` | |
| `import`, `folder` | `"family/Camera"` | the folder with the ones inside it |
| `items` | `[sha, ...]` | only these; an empty list finds nothing |
| `alike`, `near` | `sha`, `{"lat", "lon", "radius"}` | |
| `pairs` | `False` | leaves out backs of scans and the few seconds that belong to a phone's photo |

```python
search.shas(a, {"types": ["photo"]})                      # only the IDs, all of them: for bulk changes
f = search.facets(a, {"years": 1987})                     # {"total", "year": [{value, count}], "type", "person": [{id, name, count}], "place", "event", "group"}
search.counts(a)                                          # {"items", "types", "bytes", "people", "places", "events", "groups", "undated", "settle", "review", "first", "last"}
search.near(a, "person", "Elena March")                    # almost the same name, for "Did you mean?"; the same answer as entities()
search.entities(a, "person", "ida")                       # [{id, name, count, date, when, also, born, died, sex, ...}]; also "place", "event", "group"
for p in search.entities(a, "person", "ma", limit=8, best=True):               # while somebody types: names that begin with it first
    search.entity(a, p["id"])                             # one of them, in the same form; None when there is no such
search.entity_count(a, "person", "ma")                    # how many there are
```

## One item

```python
sha = page["items"][0]["sha"]
a.item(sha)                         # its row in the index
a.viewing(sha)                      # Path to show: JPEG or MP4 (or the original, when browsers can play it). a.viewing(sha, 2): page 2
a.thumb(sha)                        # Path of a small JPEG (320 points), made again when missing
a.original(sha)                     # Path of the original, or None when it is missing. Never write to it
everything = a.about(sha)
everything["date"]["value"], everything["date"]["status"]
search.links(a, sha)                # [{kind, id, name, role, status, sure}]: people, places, events, groups, as shown
a.history(sha)                      # every fact, oldest first, with "state": counts, replaced, taken back
```

**Paths can be longer than 260 letters.** Most PCs then need `open(safe.long(path), "rb")`; also `safe.exists`, `safe.size` and `safe.read`. Do it wherever you open a file that the core names.

`a.about(x)` gives `{kind: answer}`; kinds that can have several are `{kind: {key: answer}}`: `person`, `place`, `event`, `group`, `story`, `text`, `face`, `who`, `also`, `parent`,
`partner`, `enhanced`, `item`, `found`, `pair`. (`text` has the one key `""`.) An **answer**:

`{"status", "value", "by" or "tool", "sure", "at", "note", "id", "choices": [...], "suggestions": [...]}`

| `status` | Show |
|---|---|
| `confirmed`, `stated` | the value. Stated: the file itself says so, for example the camera's clock |
| `probably` | the value and the word "probably" |
| `suggested` | only for review: a tool's guess. **Dates and titles are the exception:** an item's `date` and `title` hold the guess when there is nothing better, and it sorts and filters. So look at `date_status` and `title_status`, and mark it |
| `to be settled` | mark it, and offer the `choices` |
| `no`, `none` | nothing |

## Say something

```python
a.say(sha, "title", "Breakfast on the pier", by="Ruth")
a.say(sha, "date", edtf.read("summer 1987"), by="Ruth")   # what people type; a ValueError is a sentence to show
a.say(sha, "story", "The boat leaked.", key="s-pier", by="Ruth")   # each story has its own key: "s-" and an ID
a.say(sha, "text", "Dear all, ...", by="Ruth")            # the text of a document, typed or corrected
a.confirm(sha, "date", by="Omar")                         # yes, what is shown is right
a.reject(sha, "title", by="Ruth")                         # no, that is wrong
answer = a.answer(sha, "date")
```

- `say` returns the new answer. The same person's earlier answer is replaced. Someone else's different one stays, so the status can become `to be settled`:

```python
a.say(sha, "title", "On the pier", by="Ruth")
a.say(sha, "title", "Holiday", by="Omar")["status"]       # "to be settled"
a.settle(sha, "title", "On the pier", by="Omar")
last = a.history(sha)[-1]
a.take_back(sha, [last["id"]], by="Omar")                 # undo one answer: what it replaced counts again
a.settle(sha, "title", "On the pier", by="Omar")
```

- A value that doesn't fit is refused with a `CoreError` to show: a date nobody can read, a turn of 45, a person as a place. Kinds of your own may hold anything that JSON can.
- `reject` refuses what is shown, and raises a `CoreError` when nothing is shown. `a.settle(..., no=True)`: it isn't that either, whoever said it.
- When a person knowingly corrects what is shown, whoever said it, use `a.say(..., replace=True)`.
- `edtf.words("1987~")` is "about 1987". `edtf.valid`, `edtf.year`, `edtf.span` (first day, last day, sort number) help too.

## People, places, events, groups

```python
lake = places.create(a, "Lake house", by="Ruth", lat=54.50189, lon=-3.150365, radius=400, also=["The cabin"])
holiday = a.new("event", "Summer at the lake", by="Ruth", date="1978-07", place=lake)
album = a.new("group", "For Grandma's birthday", by="Ruth", note="Print these")
me = a.new("person", "Kit Marsh", by="Ruth", born="2020")
a.say(sha, "person", key=f"{me}/in", by="Ruth")           # roles: in, wrote, about
a.say(sha, "place", key=lake, by="Ruth")
a.say(sha, "event", key=holiday, by="Ruth")
a.say(sha, "group", key=album, by="Ruth")
a.reject(sha, "place", lake, by="Ruth")                   # take it off again
a.say(lake, "also", "Seehütte", key="Seehütte", by="Ruth")   # one more name; correct one with a.say(lake, "name", ...)
a.remove(album, by="Ruth"); a.bring_back(album, by="Ruth")
twin = a.new("person", "Kit Marsch", by="Omar")
a.join(twin, me, by="Ruth")                               # the same person: twin's photos now show under me
a.reject(sha, "person", f"{me}/in", by="Ruth")            # use the ID that is shown; links to a joined one are taken off with it
```

**Places by position**

```python
places.unnamed(a)                   # spots with photos but no place: [{lat, lon, radius, count, items}]
places.suggest(a)                   # links items to known places by GPS ("probably"). After an import it runs by itself; run it after a place moved
places.near(a, 54.5, -3.15)         # known places around, with metres
places.find(a, "cabin")             # by any name
places.items_near(a, 54.5, -3.15, 2000)
```

## Many at once, with one undo

```python
shas = search.shas(a, {"folder": "family/Camera"})
change = {"kind": "event", "key": holiday}                # or a list of changes; {"kind": "date", "value": "1978-07"}; "no": True takes away
bulk.plan(a, shas, change)                                # {"new", "same", "different": [{about, kind, key, status, value, by}]}; nothing is changed yet
done = bulk.apply(a, shas, change, by="Ruth", label="Summer at the lake")   # {"batch", "changed", "left"}
bulk.undo(a, done["batch"], by="Ruth"); bulk.redo(a, done["batch"], by="Ruth")
bulk.recent(a)                                            # [{batch, label, by, at, count, items, undone}]
```

Where people already gave a different answer, nothing changes (`different="leave"`), unless you say `different="replace"` or `"both"` (then it waits to be settled).

- Say `by=` to `plan` too: what only this person said isn't "different", so taking your own tag off goes without a question. Somebody else's word is asked about, and so is what the file itself states.
- `done["items"]` is the number of photos and papers, `done["changed"]` that of the answers: say the first.
- `{"kind": "person", "key": f"{person}/in", "no": True}` also takes somebody off who is there by a named face only: that face is then no longer theirs.
- `apply(..., made=[{about, kind, value}])` writes a new person, place or event in the same step, so that one undo takes it back too.

## Offered and saved groups

```python
offered = groups.offers(a)          # [{key, kind, title, why, count, bare, date, cover}], those with most to do first
inside = groups.items(a, offered[0]["key"])               # the IDs: show them, let people untick, then bulk.apply()
groups.around(a, sha, hours=3)                            # taken just before and after
saved = groups.save(a, "Best of the lake", inside[:5], by="Ruth")          # {"group", "batch"}
groups.save(a, "Before 1960", by="Ruth", rule={"to": 1959})                # fills itself: the rule is a set of filters
groups.saved(a)                                           # [{id, name, count, rule, note}]
lookalike.of(a, sha)                                      # [{sha, name, alike}]
```

Kinds: `event` (days in a row, one region), `folder`, `day`, `place`, `people`, `alike`, `scene`. For `scene`, first run `scenes.prepare(job, a)` (a job) and ask for it:
`groups.offers(a, ("scene",))`. `scenes.similar(a, sha)` gives the pictures most like one, `scenes.near(a, shas)` those that show the same scene as any of these (`[(sha, how alike)]`), and
`scenes.waiting(a)` how many photos were not compared yet: with more than a thousand, run `scenes.prepare` first.

## Family tree

```python
tree = gedcom.bring_in(a, report["trees"][0], by="Ruth")  # {"tree", "newer", "batch", "people", "families", "new", "changed", "no_longer", "same_name"}
ida, elena = (search.entities(a, "person", n)[0]["id"] for n in ("Ida Vale", "Elena Marsh"))
family.relationship(a, elena, ida)["sentence"]            # "Ida Vale is your mother"; also word, blood, path: [{id, name}]
whole = family.Tree(a)                                    # all links at once: pass it as relationship(a, me, other, whole) for many questions
whole.around(ida)                                         # {"parents", "partners", "children", "siblings"}: [{id, name, born, died, how}]
whole.ancestors(ida); whole.descendants(ida)              # {person: steps}
family.link_parent(a, me, elena, by="Ruth", how="adopted")   # birth, adopted, step, foster
family.link_partner(a, ida, me, by="Ruth", start="2001")
family.unlink(a, ida, me, by="Ruth")
```

**Somebody new, by hand.** The person and their place in the family are one step with one undo, so nobody floats loose:

```python
kit = family.add_person(a, "Kit Vale", "child", elena, by="Ruth", born="2021")   # {"person", "batch"}: the child, parent, partner or sibling of somebody
bo = family.add_person(a, "Bo Reed", "partner", kit["person"], by="Ruth", kind="partners")["person"]
family.add_person(a, "Ari Reed", "sibling", bo, by="Ruth")                       # Bo's parents aren't known: the two are linked to each other
family.relate(a, me, "sibling", kit["person"], by="Ruth")                        # the same for two who are there already: {"batch"}
for d in family.doubles(a):                               # who may be in it twice: [{keep, extra, name, other, why, sure}], the surest first
    family.not_the_same(a, d["extra"], d["keep"], by="Ruth")                     # or a.join(d["extra"], d["keep"], by="Ruth")
```

- `add_person(a, name, as_, to, *, by, other=None, how="birth", kind="married", **more)`. `other`: the second parent of a child. `more`: `born`, `sex`, `given`, `family_name`, `note`. Without `as_`
  and `to` it is refused, but for the very first person.
- A brother or sister gets the same parents when those are known. If not, the two are linked to each other (`sibling`): `Tree.sibs` holds `{person: {those linked}}`, `Tree.siblings()` and
  `relationship()` count them. **A page that draws the tree has to draw this link itself**, as there are no parents to hang the two from. `family.unlink` takes it off.
- What people added by hand survives every family tree file. `family.doubles(a)` finds who is in the family twice, also when both were made by hand on two drives; ask, and use `a.join` or
  `family.not_the_same`. `doubles(a, person)`: only about this one. After a join the family tree file can be taken back and nobody loses a photo.
- `newer`: this file updated a tree that was there. Tags stay. `no_longer`: people the newer file leaves out (they stay); `same_name`: those of `family.doubles`
  that this file brought about: offer `a.join(extra, keep, by=...)`. `bulk.undo(a, tree["batch"], by=...)` takes the whole tree back.
- "Who are you?" is yours to remember, in the settings, not in the archive.

## The author's words

```python
welcome.words(a)                    # {"text", "starter", "status", "by", "at", "choices"}. starter: nobody wrote any yet, and text is the app's example: mark it as one to rewrite
welcome.write(a, "These boxes stood in three attics.", by="Ruth")                # returns words(a)
two = welcome.write(a, "Everything we found.", by="Omar")
assert two["status"] == "to be settled" and len(two["choices"]) == 2             # [{"text", "by", "at"}], the newest first
welcome.write(a, two["choices"][1]["text"], by="Ruth", replace=True)             # settled; the other one stays in the history
```

Plain text, with empty lines between paragraphs. It is a fact about the archive itself (`ids.ARCHIVE`, kind `words`), so `a.history(ids.ARCHIVE)` and `search.review(a, "to be settled")` know it too: there
`about` is `a-archive`, which is no item and has no page. `START HERE.html` shows the words as well.

## Faces

```python
faces.available()                   # are the models on this drive?
faces.search(None, a)               # finds faces in new photos and videos, then suggests names (a job)
unknown = faces.groups(a)           # [[{sha, face}, ...]]: faces without a name that look alike, the largest group first
done = faces.name(a, unknown[0][:4], ida, by="Ruth")      # one undo: done["batch"]. "stranger" in place of a person: nobody we know
faces.suggest(a)                    # look again with what was learned. Quick; run it as a job after naming
faces.of(a, unknown[0][0]["sha"])   # [{face, box, at, who, name, status, sure}]; box [x, y, w, h] in parts (0 to 1) of the picture as shown
faces.cut_out(a, **unknown[0][0])   # Path of a small square picture
faces.portrait(a, ida)              # Path of the best face, or None
faces.refuse(a, unknown[0][4:5], ida, by="Ruth")          # not this person
mine = faces.mark(a, sha, [.4, .3, .1, .15], by="Ruth", person=me)   # a box drawn by hand; at=12.5 for a video
faces.not_a_face(a, sha, mine, by="Ruth")
faces.not_faces(a, unknown[1][:2], by="Ruth")             # the same for several, with one undo: {"batch", "changed", ...}
faces.guesses(a, unknown[1])                              # who a group may be: [{person, sure}], the likeliest first. Never stored
```

A named face puts that person in the photo; no `person` fact is needed. Naming it again brings back somebody who was taken off that photo.

**A name never spreads from one face.** "Probably" needs two different named faces of that person that both look like the new one; a photo and its copy count as one. With less, the name is only suggested, with
0.8 at most, however alike the faces are. So one wrong name gives questions, not wrong photos, and its undo takes those questions away after the next `faces.suggest(a)`.

## The review page

```python
search.review_counts(a)             # {"suggested": {"who": 12, "date": 3}, "to be settled": {"title": 1}}
rows = search.review(a, kind="date", limit=100)           # the surest first: [{about, kind, key, value, name, sure, tool, file, type, title, date}]
bulk.confirm(a, rows[:20], by="Ruth")                     # yes to all of these: one undo
bulk.confirm(a, [{**rows[20], "no": True}], by="Ruth")    # no
search.review(a, kind="who", value=ida)                   # everything suggested as one person
search.review(a, kind="date", sure=.7)                    # only those the tool was this sure of
search.review_total(a, kind="date", sure=.7)              # how many, also with value=
search.review_first(a, "date", 8)                         # the first few, quickly, for a card
search.review(a, "to be settled")                         # with "choices": answer with a.settle(about, kind, value, key, by=...), or bulk.confirm with {**row, "value": ..., "replace": True}
```

## Pictures, improved versions

```python
photo = search.shas(a, {"words": "xmas_1"})[0]
picture.set_turn(a, photo, 90, by="Ruth")                 # 0, 90, 180, 270 clockwise; the original stays as it is
enhance.STEPS                                             # {"fade": "Bring back faded colours", ...}
jpeg = enhance.preview(a, photo, ["fade", "noise"])       # bytes, nothing stored
made = enhance.make(a, photo, ["fade", "noise"], by="Ruth")                # {"key", "path"}
enhance.of(a, photo)                                      # [{key, path, steps, made_with, by, at}]
enhance.keep_file(a, photo, made["path"], by="Ruth", note="GIMP")          # made with another program
enhance.drop(a, photo, made["key"], by="Ruth")
```

## AI tools

```python
addons.status()                     # for Settings: [{job, title, state, tools, guide}]; state "ready" or "not on this drive"; guide: a file in docs/tools
try:
    addons.run(None, a, "handwriting", [photo])           # jobs: text, handwriting, describe, speech. None in place of IDs: all it hasn't done
except CoreError as problem:
    str(problem)                    # "Read handwriting: a tool for this is not on this drive."
```

- `run` returns `{tool, items, suggestions, problems}`. What a tool says arrives as suggestions, never as an answer. Handwriting is always marked `"note": "draft"`.
- `addons.compare(job, a, "text", "newer-tool")` gives `{tool, items, new, old}` on items that people have checked: is the new one better? It stores nothing.
- A tool with `"online": true` is refused, unless a person was shown `addons.will_send(a, shas)` and chose to: `online=True`, for that one run. The same goes for `compare`.
- Suggest something yourself: `a.suggest(sha, "title", "Pier", tool="my-idea/words 1", sure=0.6)`, or many with `a.suggest_many([{about, kind, key, value, sure}], tool=...)`.

## Copies, health, merge

```python
copies.describe(a, by="Ruth", name="Ruth's drive", holder="Ruth", where="Penhallow")
copies.return_to(a, "Ruth Vale, 1 Harbour Road", by="Ruth")                # IF FOUND, PLEASE RETURN TO.txt
made = copies.copy_to(None, a, other, by="Ruth", name="Omar's drive", holder="Omar", where="Port Merrin")   # a job: {copy, files, bytes, skipped, damaged, problems, finished}
copies.register(a)                  # [{id, name, holder, where, note, made, here, health, merged}]
health = copies.check(None, a, by="Ruth", full=True)      # a job: {ok, items, missing, damaged, facts, viewing_missing}. full=False: quick
copies.last_check(a); copies.last_check(a, full=True)     # the last one of all; the last one that read every original
copies.repair(None, a, other, by="Ruth")                  # a job: {repaired, new, still, facts, viewing, problems, ok}
merge.look(a, other)                # before: {same_family, name, only_here, only_there, both, bytes_to_here, bytes_to_there, room}
merge.two_way(None, a, other, by="Ruth")                  # a job, both ways: {items_here, items_there, settle, settle_new, problems, health}
a.close()
```

- `other` is the root folder of the other KinFolio, which must be closed there. Warn when `same_family` is False: that is somebody else's archive.
- **A merge says how both drives are:** `health` is `{"here": ..., "there": ...}`, each `{ok, checked, missing, damaged}`. `ok` is True only when every original there was read and is good, False when some
  aren't, and **None when nobody looked: never show that as "all is well"**. Archives of up to 2 GB are read through at the end of the merge; for larger ones the last full check counts. `full=True` reads them in
  any case, `full=False` never.
- `other` in `copy_to` is an empty folder, an unfinished copy, or a KinFolio program without an archive. A folder where something of somebody's would be replaced is refused.
- After a stop, call `copy_to` again to go on. The same when `finished` is False: some files (in `problems`) didn't get there, and the copy can't be opened yet. `damaged` lists originals that are no longer good here: they are not copied, so say so and offer a repair.
- `facts` in `check` is `{lines, damaged: [{file, line}], cut_off}`. Line 0: the whole file is missing, shorter than it was, or can't be read.
- `problems` in `copy_to`, `repair` and `two_way` is `[{file, why}]`: what could not be read. The rest is done all the same. Show it.
- `repair` returns `still`, what the other copy couldn't help with: `[{sha, name, path, why}]`. Try another copy. What was damaged is kept in `archive/set-aside`. Look-alikes stay.
- A quick check reads what an earlier full check found damaged again, so it can't hide that.
- **Look-alikes and scenes are kept in the index only.** After a merge, after `a.rebuild()`, and when a new copy is opened for the first time, start this as a job (100,000 pictures: about 20 seconds):
  `importer.follow_up(job, a, then=("alike", "places"))`, and `scenes.prepare(job, a)` if you show scenes.
- `copy_to` copies the program too (`program=False`: only the archive): everything beside `archive/`, but not `cache`, `logs` or `local`.

## Good to know

- **Never write in `archive/` yourself.** Files of your own go in `cache/` (can be lost) or `local/`.
- The index is SQLite, and `a.db.execute("SELECT ...")` is fine for reading. The tables are described at the top of `index.py`. `a.rebuild()` makes it again, and first saves what only the index
  still knew. If it can't read a facts file it leaves the index alone and raises a `CoreError`.
- `START HERE.html` is written by `web/viewer.py`, outside the core: 20,000 items in 16 seconds the first time and 12 after that, on an internal disk. Photos are shown from their viewing copies; only films, sounds
  and papers get a picture in `viewer/small`.
- Measured with 100,000 made-up items and 456,000 facts on an internal disk: filters by person, year, type, place and event 2 to 60 ms; words 40 to 350 ms; `missing` 30 to 220 ms;
  all counts beside a list up to 650 ms; one answer 10 ms; tagging 1,000 items 1 s, **20,000 items 15 s, so run large bulk changes as a job**; a family tree of 5,000 people 4 s;
  a quick check about a minute (a job); **`groups.offers` 1.7 to 2.5 s**, so load it after the page.
- For a job around a function without `job`: `Job("Tagging").start(lambda job: bulk.apply(a, shas, change, by="Ruth"))`.
