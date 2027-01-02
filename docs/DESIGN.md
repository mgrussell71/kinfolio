# KinFolio, combined: the design

**The idea.** You start from a person or from a year. The family tree leads to lives, the chronicle to years and events, and every photo to both. KinFolio knows who *you* are, so
everybody has a word: "your great-aunt".
It should feel like one app by one maker.

**The look.** One menu under the kit's top bar, in two groups, so a page has the whole width. People are round (`face()`), names in a book's letters (`--book`), items are rectangular.
Colours only from `palettes.css`, four text sizes, a state is a mark and a word.

Contents: 1 Where everything is. 2 How it works. 3 The pages. 4 The calls. 5 START HERE.html. 6 What it does, and where. 7 Trying and testing.

## 1. Where everything is

| Subject | Pages in `app/ui/` | Calls in `app/kinfolio/web/` |
|---|---|---|
| Frame: menu, going to a name, theme, undo line, dialogs | `index.html`, `app` `parts` `begin` `theme` `tour` (.js) | `__init__`, `basics` |
| Welcome, who you are | `page-home` `who` | `welcome` |
| Tree and lives | `page-tree` `tree-layout` `page-person` | `relatives` `people` |
| Time: chronicle, events, dating, slideshow | `page-chronicle` `page-events` `page-dating` `page-show` `ruler` | `timeline` `events` `dating` `slides`; the work is in `kinfolio/chronicle.py` `dating.py` `homes.py` |
| Finding, tagging, keys 1 to 9 | `page-find` `grid` `many` `keys` | `find` `many` `rack` |
| Places and albums | `page-places` `page-albums` `things` `map` | `placemap` `things`; `kinfolio/outlines.py` |
| One item, stories, faces, questions | `page-item` `page-stories` `page-faces` `page-review` `page-groups` | `items` `media` `naming` `papers` `improve` `review` |
| Adding, drives | `page-add` `page-drives` | `importing` `drives` |
| Settings, updates, parts | `page-settings` `update` `parts-list` | `tools`; `kinfolio/updater.py` `parts.py`, `app/parts.json` |
| Activity log | `page-activity` | `activity` |
| START HERE.html, the Viewer | `app/viewer/` | `viewer` |

- **Used by many pages:** `head` `up` `tabs` `nothing` `undoNotice` `undoBatch` (parts.js), `grid` `trail` `shelf` `tile` `whenText` `decade` (grid.js), `chron` (page-chronicle.js), `dotMap` (map.js), `newThing` `correctThing` `thingOne` (things.js),
  `whoDialog` (who.js: true when somebody was chosen), `chooseBar` `tagDialog` `albumDialog` `applyMany` `storyCard` `lifeLine` (many.js), `readings` (page-stories.js), and in `web/people.py` `card` `portrait` `portraits` `counted` `years`.
- **Styles:** `style.css` is the kit's, `look.css` has what all pages share, `pages.css` the pages, and `home.css` `time.css` `find.css` those of their subject, whose classes begin with `w-`, `t-` and `f-`.
- All scripts share one scope: wrap helpers in `(() => { ... })()`.
- **Half-written words** (`drafts` in parts.js): a story, a transcript or the author's words stay in the browser tab until they are kept, also after another page or a refresh. Leaving says so, with *Go back to it*; Quit asks first.
- **A `picker` with several `kinds`** never has a "New ..." row ready for Enter: the person chooses whether it is an event, a place or a person.

## 2. How it works

**A call** is `POST /api/<area>/<verb>` with a JSON object, and answers with one. In Python (see `web/__init__.py`):

```python
from kinfolio.web import call, when, CoreError

@call("person/say")
def say(k, ask):
    person = ask.need("person")                 # missing: a sentence for the page
    k.a.say(person, "born", when(ask["value"]), by=k.by)
```

- Section 4 has every call. `tests/test_calls.py` fails when this file and the server don't have the same ones, or a page asks something that doesn't exist.
- `k.a` the archive. `k.by` who is speaking (needed for each change; the page asks for it by itself). `k.me` their ID in the tree, or None. `k.root_of(id)` the ID that is shown, after
  people were joined. `k.tree()`, `k.relation(id)`, `k.keep(name, make)`: kept until anything changes in the archive. `k.settings.get/set`: in `local/`, not in the archive.
- **Who uses KinFolio** is `k.who`, kept on this PC and not on the drive: `who.json` in `%LOCALAPPDATA%\KinFolio`, for each archive by the ID of its copy (`by`, `me`, `looking`, `known`). When `k.data` isn't the program's folder
  (a rig, a test) it is in `<data>/local/pc`; `KINFOLIO_PC` names another folder, and a test that runs `Start.cmd` must set it. What an older version kept on the drive moves over at the first opening.
  First visit: `status` has no `by` and `looking` is false. Never decide it by `prefs`: that cookie is shared by every KinFolio on this PC.
- **Time and items:** `kinfolio/homes.py` has the one rule for where a date lives. `home` is a filter beside those of the core: in `find/items`, `find/facets` and every *choice*. Use `homes.shas/find/where/plain/of`, never a second rule.
  With `home` the parts of a page add up to its total; `years` means "could be from", which is right for finding. An album can't fill itself with `home` (refused with a sentence).
- **Calls of the parts** (`parts/...`) are answered by `app/kinfolio/parts.py` before anything of `web/` or `core/` is needed. It imports the standard library only.
- `k.root` is the program's folder, `k.data` the one that holds `archive/`. They are the same, except in tests.
- **Problems.** Never catch a CoreError. Every refusal is `{"error": sentence, "code"}`: `say` (400, show the sentence), `who` (400, asks who is speaking), `opening` (503), `busy` (409),
  `full` (507, the drive), `wrong` (500, our fault, in `logs/server.log`). The page shows `error`.
- **Long work:** `return k.jobs.add("Adding photos", importer.add_folder, k.a, folder, by=k.by, kind="import", doing="adding photos", page="#add")`. The work gets the job as its first argument.
  The answer is `{"job": "j7"}`. Jobs run one after the other. `once=True`: when one of that kind already waits, that one will do. Anything that can take over two seconds is a job.
  Paths and other odd things in a result become text. `faces.suggest(a, job)` has the job second: queue `lambda job: faces.suggest(k.a, job)`.
- A new copy works out its look-alikes by itself at the first opening (`Desk._catch_up`, a job of kind `follow`).
- `status.unfinished` can also be there while an import runs: offer to go on only when no job of kind `import` is active.
- **Files for the page:** `@files("thumb")` in `media.py` is `GET /m/<media key>/thumb/<part>/<part>`; the page builds the address with `pic`. The server sends large files in pieces (206) and
  answers 304. A type a browser shouldn't run is only offered to save.
- Paths over 260 letters: `safe.long(path)` wherever you open a file that the core names.

**A page** is a file `app/ui/page-<name>.js`:

```js
page('person', { title: 'A life', place: 'tree', async draw(host, route) { await live.ready(); const life = await ask('person/life', { person: route.parts[0] }); ... } });
```

The address is `#name/part?key=value` (`address()`, `go()`, `link()`). `place` says which item of the menu is marked; `ruler: true` shows the ruler; `bare: true` leaves the top bar and menu away. `draw` may return a function that is called on leaving. After each `await`,
stop when `route.gone`. Wrap helpers in `(() => { ... })()`, because all scripts share one scope. Ready: `ask` `act` `button` `link` `live` `follow` `progress` `pic` `face` `personChip`
`yours` `mark` `grid` `tile` `picker` `dialog` `sure` `folderDialog` `whoDialog` `undoNotice` `up`. `style="..."` and `data:` are forbidden by the server: use `e.style.x = `, `<svg>` made with
`createElementNS`, and files.

### Shapes that many calls use

**Card** (a person): `{"id": "p-...", "name": "Ida Vale", "years": "born 1936", "born": "1936-06-14", "died": null, "sex": "F", "count": 16, "portrait": true, "word": "mother", "me": false}`.
`years` is text to show ("1934 to 2010", "about 1914 to 1996", ""). `word`: what this person is to the one who is speaking: "you", "mother", "wife of your uncle", or null when that isn't
known. Show it with `yours(card)`. With `portrait` false, show initials and don't ask for a picture.

**Row** (an item in a list): `{"sha", "type", "name", "folder", "date", "when", "year", "date_status", "title", "title_status", "width", "height", "seconds", "pages", "turn", "stories", "faces", "settle", "review", "added", "pair", "pair_is"}`,
as in API.md. `when` is text. A date with `date_status` "suggested" is a guess: "perhaps June 1959".

**Answer** (one thing that is known): `{"value", "status", "by", "tool", "sure", "at", "note", "choices": []}`, or null when nothing is known. A date also has `when`. With status
"to be settled", `choices` is `[{"value", "by", "at", "no", "when"}]`. Real ones:

```json
{"value": "1978-07", "status": "suggested", "by": null, "tool": "folder-name", "sure": 0.7, "note": "from the folder name 1978-07 Summer at the lake", "choices": [], "when": "July 1978"}
{"value": "Holiday", "status": "to be settled", "by": "Omar", "tool": null, "sure": null, "note": "", "choices": [{"value": "On the pier", "by": "Ruth", "no": 0}, {"value": "Holiday", "by": "Omar", "no": 0}]}
```

**Face:** `{"face": "f-...", "box": [x, y, w, h], "at": null, "who": "p-...", "name": "Ida Vale", "status": "probably", "sure": 0.98}`. The box is in parts (0 to 1) of the picture as shown.

**Batch:** `{"batch": "b-..." or null, "changed": 12, "left": 0}`. `left`: not changed, because someone already said something else. Give `batch` to `undoNotice`.

**Filters:** those of API.md, for example `{"people": ["p-..."], "years": [1960, 1969], "types": ["photo"], "words": "boat", "pairs": false}`, and `home`, an address of time:
`""` all, `196X`, `1978`, `1978-07`, `1978-07-14`, `=1978` (says no more than the year), `?1978` (could be, but lives elsewhere), `span:19780601-19780831`, `wide`, `undated`.

## 3. The pages

The menu: *Look back:* **Family tree, Chronicle, Events, Places, Stories, Photos and Papers.** *Look after:* **Add, Faces, Date Photos** (how many have no date, or only a guessed one)**, To Answer** (with a number)**, Drives.** On the right *Go to someone*
(any page, any name) and *you*. The brand, KinFolio, leads to the welcome page. Settings and Help are in the top bar. Up to 700 px wide the menu is one button with the name of the page; it opens both groups, and closes by choosing, Escape or a click beside it.
In code, `link(name, 'thing', [id])` leads to `#place/`, `#event/` or `#album/`: `address()` makes that of it.
A page inside another has its trail above the title: `head(up(link('Places', 'places')), ...)`. To its right first *Play it*, then what narrows or chooses, then *Correct*.

### Welcome: `#home`
Draws at once, also while the archive opens or when it can't be opened, and without `lib/`. Four states, from `welcome/get` and `status`:
- **First visit** (no `by`, not `looking`): the author's words; *Who are you?*; *Get started* with three large choices: Family tree, Chronicle, Add to the archive.
- **Who are you?** Choose yourself (search, portraits), or *I'm not there yet*: name, and "child of", "married to", "parent of" or "brother or sister of" somebody (`who/add`), one undo. Or *Just looking* (`who/set` with `looking`).
  In an empty archive there is nobody to relate to: only the name. This page and *Start with me* put you in the tree; the dialog that only asks who changes something keeps just the name, or a later GEDCOM would double you.
- **Later:** "Welcome back, Elena" ("Welcome, Elena" just after choosing), the three choices, *Switch person*, *Read the words again*. **Just looking:** the same without a name.
- **After a later GEDCOM with the same person:** `who/same` finds likely doubles of you; offer *That is me too, join them*. Never joined without a yes. `person/join` keeps all tags.
- **The words** are family content: a fact of our own kind `words` about `a-archive`, kept by `core/welcome.py`. *Edit* on the page. Two different texts after a merge: "to be settled", both shown, chosen here or in To Answer. Until somebody wrote them: a neutral starter text without names, marked as one to rewrite. **The tour** is offered here; it never opens by itself.

### Chronicle: `#chronicle`, `#time/<at>`
The family's story in time. `#chronicle` shows the decades; `#time/196X`, `1978`, `1978-07`, `1978-07-14` go deeper, with a trail back up and *earlier* and *later*. Each part: its title, up to three pictures, how many, events, births, weddings and deaths, stories.
**Shelves** hold what fits no smaller part ("summer 1978", "the 1960s"), so all adds up. "14 could be from 1978 too" leads to `?1978`; without a date leads to Date Photos. **Play it all** starts the slideshow of what is shown.

### The ruler
A strip of years along the bottom of Chronicle, Events, Date Photos, Photos and Papers and the slideshow. It is `const ruler` in `ruler.js`; the frame shows `#ruler` when the page has `ruler: true`, and calls `ruler.plain()` before each such page.
Its height is the style variable `--ruler` (92 px). Bars per year or decade: sure, about and guessed look different *and* are said in words. Keyboard: a slider with arrows, Page, Home and End. `at(address)` marks where the page is; `filter(filters)`
counts only those; `shade([{first, last, soft}])` marks the clues when dating; `choose((at, last) => ...)` lets the page take a stretch, null puts it back; `narrow((first, last) => ...)` is called once when a year is pressed or a drag ends; `press(address)` chooses; `fresh()` asks again.
At 390 px it shows decades.

### Events: `#events`, `#event/<id>`
Events by time, those without a date last, narrowed by words, person or place; *New event* (`newThing('event')`). One event is a page of the chronicle: name, when, where, introduction (its `note`), who was there, its days with their photos, stories, papers,
the event before and after, *Play it*. Correct, join and remove: `correctThing(t)` with what `thing/get` answers.

### Date Photos: `#dating`
One stack at a time, the easiest first: photos that lie together with the same guess. The clues beside it ("Petra is in it, born in 1967"), the stretch they leave shaded on the ruler; choose on the ruler or type ("summer 1978"), untick what doesn't belong, *Date these 4*, undo, next stack. *Skip*.
A date a person gave is never changed here. Applied with `many/apply`.

### Slideshow: `#show?f=<filters as JSON>`
Bare, dark in both themes. Cards for years and events between the pictures, people and place beneath, stories long enough to read. Space stops, arrows, Escape goes back to where you were. No fading with reduced motion. Videos play. The ruler shows where it is; it hides with the controls.
Every selection can be played: the Chronicle, an event, a person, an album, Photos and Papers (a link `address('show', [], { f })`).

### Places: `#places`, `#place/<id>`
The map with the places as dots sized by their photos, spots without a name yet, and the list beside it. Zoom by wheel, buttons, + and -; drag; arrows; *All*; a scale bar. Every dot is also in the list, so the map is never needed.
Behind it the outlines of coasts, countries and states, when that part is on the drive (`places/map` says so), with "Natural Earth" shown; else a plain grid and one honest sentence with a link to `#settings/parts`. One place: position and radius on the map, names, people, events, years, its photos.
`dotMap` stays for a person's Places tab.

### Albums: `#albums`, `#album/<id>`
A tab of Photos and Papers: pictures with a name, how many, *New album*. Also albums that fill themselves. An album shows all that was put in it, also the back of a scan; other pages leave backs out.

### Family tree: `#tree`, `#tree/<person>`
Shows the family drawn around one person: ancestors above, descendants below, partners beside, with lines. It can be dragged and zoomed (buttons, wheel, + and -), and it is as wide as the window.
- Pressing a card moves the tree to that person, smoothly (not with reduced motion), and opens the **side sheet**: large portrait, "Ida Vale is your mother", years, a small life line, the
  latest photos, **See her life**, and *Add a relative* (parent, partner, child, brother or sister).
- A card says how many more there are (`more`); a small button on it opens them (`up`/`down` one higher, or that person in the middle). A link that isn't by birth is dashed and has its word (adopted, step, foster).
  A partner who is a former one has a broken line. Everybody with the same relationship line back to you is lit when a card is pointed at or focused (`tree/relation` gives the path).
- **The whole family** (`#tree/<person>?whole=1`): everybody who is linked in any way, also cousins and in-laws, at most 5,000. Each line of descent is one block, placed as near to its link as there is room
  (`everybody()` in tree-layout.js). Far away only the faces are drawn. *Find me* zooms in; pressing somebody goes back to the tree around them.
- **Keyboard:** one card is in the Tab order. Arrow up: a parent; down: a child; left and right: partner, brothers and sisters; Enter: their life; Home: back to you. **List** beside the tree shows
  the same people as a plain list with words, and everybody by name (`tree/list`); for a screen reader it is the first choice. The choice is remembered (`prefs`).
- **Nobody yet:** "Your family starts here", with three equal ways: *Start with me* (`whoDialog`, then add your parents right on the tree), *Bring in a family tree* and *Add photos*. With photos but no
  tree it says how many faces wait for a name.
- *Nobody said who they are:* the tree opens at the person with the most around them, with one line: "Who are you? Then everybody gets a word."

### A life: `#person/<person>`
- **The head:** portrait, name (and other names), the sentence, born and died with places, and numbers that are links: in, wrote, about, stories. *Correct* opens the facts (name, dates, places, sex, note), each with who said it.
- **Family:** parents, partners, children, brothers and sisters as small round faces with a word. One press goes to them: walking through the family from life to life.
- **The life line:** from birth to death, or today; how many photos per year; events as marks. Pressing a year goes to its chapter; it stays in view while scrolling and shows where you are.
- **Chapters** (`person/life`): Childhood, Growing up, Twenties..., by decade when no birth year is known. Each has its moments (births, weddings, losses, events), then the items with the person's age
  ("Ida, 23"), *Show all 41*. Letters they **wrote** and what is **about** them look different from photos they are in, with the word on it.
- **Tabs that keep the same head:** Life, Photos (`grid`), Writings (wrote and about), Stories, Places (where they were, and when), With (who is most often with them), Undated (to help date them: `many/apply`).
- An empty life says what would fill it: name their face, tag a photo.

### Find and Photos and Papers: `#find?f=<filters as JSON>&sort=`, `#photos?f=...`
One page with two doors. *Photos and Papers* is for browsing: no words field, the filters folded, and the albums beside it. *Find*:
The large search field comes first, ready to type in. Under the number found, *Play it* and *Save as an album*; then, for words, **where it is written**: the passages of stories and papers with the word marked, looked up once (`find/items` gives them). The ruler shows the
years of what was found without its own years; pressing or dragging narrows, the same years again let go. Years can be typed too: "1978", "1970-1979", "1970s". Pictures keep their own shape, in even rows (`grid({ shapes: true })`).
Filters that combine, each a chip that can be taken off: people (together or any), role, years, place, event, album, type, words, what is missing. Counts beside the choices (`find/facets`). The items in a
`grid` with tick boxes: *All 214*, then **Tag these**: person, place, event, date, album: the plan first ("9 have another date"), one undo. Save as an album, or as one that fills itself.
A filter's own choices are counted without that filter, so you see what choosing another would give, and "nobody named", "no place" and so on are counted too (`missing`). **Quick tags,** the keys 1 to 9: until somebody presses *Set up* there is one line, and the keys do nothing. Then a small row of nine tags; press a number to
put that tag on what is ticked, or on the picture in focus; again takes it off; each press has its undo. The row says what each key does, can be clicked, and does nothing while typing. **Long lists:** jump to a year, to the end, or to a number
(`find/marks`, `find/position`); the grid loads what is there, not all before it. Previous and next on an item go on past what was loaded.
**Play it:** a link to the slideshow with these filters, `address('show', [], { f: JSON.stringify(filters) })`; the same on an album.

### One item: `#item/<item>`
The picture as large as the window allows, turned, zoomed. **The people in it** come first: round faces under the picture in the same order, with name, word and age; pointing at one shows its box, and the other way
round. *Who is this?* on an unnamed face; draw a box around a missed one. Then title, date (typed in plain words), place, event, album, stories (add one: whose is it?), papers beside their text, enhanced
versions (compare by sliding), look-alikes, *taken around the same time*, history (who said what; take back). Previous and next follow the list you came from (kept in `sessionStorage`), with the arrow keys.
A video plays, and its faces are at their second. "To be settled" shows the choices as buttons.

### Faces: `#faces`, `#faces/<person>`
**Naming in a flow.** One group of look-alike faces at a time, large: *Who is this?* with up to four guesses as cards ("Ida Vale, your mother, probably") and a name field. Untick those that are
somebody else. Keys 1 to 4 choose a guess (one below 0.5 is shown as "only a little alike" and takes a click: one key would name the whole group), N new, S somebody we don't know, Space skip. Then the next group. The number left goes down, and after each name the guesses get better.
Second part: **Is this Ida?** The suggested faces of one person beside a sure one; untick, then confirm all.

### Stories: `#stories`, `#stories/<person>`
Stories, letters and other writings to read, as pages of a book: the words large, the photo beside it, who wrote it and who it is about. Narrow by person or words.

### To Answer: `#review`, `#review/<kind>`, `#groups`, `#groups/<key>`
Cards with numbers: faces to name, dates, titles, places, texts that are drafts, "to be settled", family tree matches, and **offered groups** (same folder, day, place, faces, look-alikes, likely event).
Rows with the picture, the suggestion, why and how sure; everything that is surest is ticked; *Yes to the 18 ticked*, *No*. To be settled: the answers side by side, with who said it. Every bulk answer has an undo.
A group: its items ticked, untick what doesn't belong, then event, place, people, date.

### Add: `#add`
*Choose a folder*, what is in it, **Import**. Progress with time left, Stop, and go on later (`status.unfinished`). A short report: added, already there, problems with why. What will be left out is listed beforehand, with why. An import has no name to type: it is called by its day and number of files. Folder names are only clues; `clues.says_nothing` knows those that are none, such as DCIM.
**Still to do** (`import/todo`): for the last imports, faces, dates, events and look-alikes, counted from what is known now. Below it cards for the whole archive, family trees ("bring it in?", with what it changes), and earlier imports.

### Drives: `#drives`
Each copy as a card: name, who has it, where, last check, last merge, "this one". **Make a copy, Merge, Check, Repair:** each says beforehand what will happen, runs as a job, and ends with a short
report that names what couldn't be done. "If found, please return to". The start page and the Viewer: when they were written, open them, write them again.

### Activity log: `#activity?who=&kind=&from=&to=`
Every action that was ever done, the newest first, a year at a time; each line opens. Read from the facts, never shortened. The technical log (`logs/`, `kinfolio/logs.py`) is below it: packed at 1 MB, the last ten kept.

### Settings: `#settings`, `#settings/parts`
You; AI tools (ready, or "not on this drive", with its one-page guide, compare); updates; appearance. **Updates:** KinFolio, and below it (`#parts`, `parts-list.js`) every part from outside: what it is for, version here, version KinFolio was tested with, a mark and a word;
*Update* one or all, size and source first, progress, *Stop*. It also shows for a trial copy, and **must draw before `live.ready()`**: missing parts may be why the archive can't open. The strip at the bottom says "Not complete" with *Get the parts* while `status.missing` isn't empty.

## 4. The calls

An answer of `{}` below means `{"ok": true}`.

### The frame: `basics.py`

| Call | Asks | Answers |
|---|---|---|
| `status` | | `{"state": "ready", "text", "count", "error", "media", "by": "Elena", "me": {"id", "name", "portrait"} or null, "looking": false, "missing": [names of needed parts that aren't on this drive], "jobs": [job], "version": 4, "counts": {"items": 60, "to_date": 32, "types": {"document": 5, "photo": 54, "video": 2}, "bytes", "people": 25, "places": 3, "events": 2, "groups": 0, "undated": 14, "settle": 1, "review": 24, "first": 1948, "last": 2019}, "unfinished": {"folder", "name", "by", "import", "there"} or null}`. `state`: opening (`text` and `count` say how far), ready, failed (`error`). `counts` only when ready; its `review` leaves out descriptions by a tool, which are of use as they are; its `items` and `to_date` (no date, or a guessed one) leave out the backs of scans, `types` doesn't. `version` goes up with each change |
| `archive/open` | | tries again after failed: `{"state", "error"}` |
| `who/list` | | `{"by", "me", "looking", "known": [{"by": "Ruth", "me": "p-..."}]}` |
| `who/set` | `by`, `me` (ID or null), `make`: true makes a new person with that name; or only `looking`: true for "Just looking". `make` is refused once there is a tree: `who/add` asks for the relation | `{"by", "me", "looking"}` |
| `jobs/list` | | `{"jobs": [{"id", "kind", "page", "name", "state", "text", "done", "total", "seconds", "seconds_left", "result", "error"}], "version"}`. `state`: waiting, running, stopping, stopped, done, failed |
| `jobs/stop` | `id` | `{}` |
| `jobs/forget` | `id` (one that ended) | `{}` |
| `folders/list` | `path`, or nothing for the drives and usual places; `trees` | `{"path", "parent": path or "" or null, "folders": [{"name", "path"}], "files": 12, "trees": [{"name", "path"}], "archive": true}`. `trees`: the family tree files there, when asked for. `archive`: this is a KinFolio |
| `folders/new` | `path`, `name` | `{"path"}` |

### Pictures and files: `media.py`

`/m/<media>/` and: `thumb/<sha>/<turn>`, `view/<sha>/<page>/<turn>` (JPEG, MP4, or the original PDF, text or sound), `original/<sha>` (to save), `face/<sha>/<face>/<turn>`, `portrait/<person>`, `better/<sha>/<key>`. `thumb` of an item that can't be shown (a damaged photo) is a plain sheet with the ending of its name (SVG).
`try/<number>` for `improve/try`. A photo's viewing copy that is lost is made again; an enhanced TIFF or HEIC is shown as a JPEG. 404 when there is nothing.

| Call | Asks | Answers |
|---|---|---|
| `item/turn` | `sha`, `turn`: 0, 90, 180, 270 | `{"turn"}`. Only photos |
| `item/file` | `sha` | `{"path": "D:\\...", "folder", "exists", "size", "also": ["family/Camera/IMG_1.jpg"], "lasting": path or null}`: where the original is, and under which names it was seen |
| `item/show-file` | `sha` | `{}`: opens File Explorer with the original selected |

### Adding: `importing.py`

| Call | Asks | Answers |
|---|---|---|
| `import/look` | `folder` | `{"folder", "name", "files": 64, "bytes", "by_type": {"photo": 54}, "trees": 1, "other": 3, "left": [{"name", "why"}], "more": false, "kinfolio": false}`. `other`: files KinFolio can't add; `left`: the first 300 of them, and why. `kinfolio`: the folder is another KinFolio, so offer to merge instead. It looks for at most two seconds; `more`: there is more than it counted |
| `import/start` | `folder`, `name` | job, kind `import`. Result: that of `importer.add_folder` (API.md). Faces, places, look-alikes and text follow as a second job, kind `follow`, so that browsing can start; then always `viewer/write`. The result also has `follow`: the ID of that second job. After Stop only look-alikes and places follow; faces and text wait until the import went on or was forgotten |
| `import/forget` | | `{}`: don't go on with the unfinished one. What was added stays, and a `follow` job looks at it |
| `import/todo` | | `{"imports": [{"id", "at", "added", "left": {"faces", "dates", "events", "alike"}}]}`: the last three imports with something left to do, counted from what is known now |
| `import/done` | `import`, `what` | `{}`: take it off that list |
| `import/list` | | `{"imports": [{"id": "m-...", "name", "by", "at", "files", "added", "known", "left", "by_type"}]}`, newest first. `files`, `known` and `left` are null while an import isn't finished; `added` and `by_type` are counted from the items |

### Papers: `papers.py`

| Call | Asks | Answers |
|---|---|---|
| `paper/get` | `sha` | `{"sha", "name", "type", "show": "pdf" or "text" or "pages" or "picture" or "none", "pages": 3, "text": answer or null, "own": "the text inside the file itself" or null, "words": 120, "tools": {"text": true, "handwriting": false, "speech": false, "describe": false}, "drafts": [{"value", "tool", "sure", "at", "note"}]}`. `drafts`: other readings by tools. `show`: how to look at it: a frame with `view`, the text itself, page pictures `view/<sha>/<n>`, only the small picture, or nothing. `tools`: which readers are on this drive. Also for photos: a photo of a letter |
| `paper/save` | `sha`, `text` | `{"text": answer}`: typed or corrected, it takes the place of what is shown (`replace=True`). An empty `text`: there is no text here |
| `paper/confirm` | `sha` | `{"text": answer}`: the draft is right |
| `paper/reject` | `sha` | `{"text": answer or null}` |

### Enhanced versions: `improve.py`

| Call | Asks | Answers |
|---|---|---|
| `improve/steps` | | `{"steps": [{"key": "fade", "title": "Bring back faded colours"}]}` |
| `improve/try` | `sha`, `steps` | `{"file": "try/12"}`: the page asks for `pic.at('try', 12)`. Nothing is stored; the server keeps the last 8 in memory |
| `improve/make` | `sha`, `steps` | `{"key", "better": [{"key", "steps", "by", "at", "made_with", "type": "photo" or "video"}]}`. About a second for a large photo (24 million points), with `noise` 8 to 12: say that it is working |
| `improve/keep` | `sha`, `path` (a file made with another program), `note` | the same |
| `improve/drop` | `sha`, `key` | the same |

### Drives: `drives.py`

| Call | Asks | Answers |
|---|---|---|
| `drives/list` | | `{"copies": [{"id": "c-...", "name", "holder", "where", "note", "made", "here": true, "health", "merged"}], "return_to": text or null, "last_check": {...} or null, "free": bytes, "size": bytes, "used": bytes, "program": bytes}`, this one first ("This drive" when nobody named it). `free` and `size` are of the drive, `used` is what the originals take, `program` what the program and its tools take (they go along with a copy). `health` and `merged` as in FORMAT.md |
| `drives/describe` | `copy` (or this one), `name`, `holder`, `where`, `note` | `{}` |
| `drives/retire` | `copy` | `{}`: it doesn't exist any more |
| `drives/return` | `text` | `{"path"}`: writes IF FOUND, PLEASE RETURN TO.txt |
| `drives/copy` | `folder`, `name`, `holder`, `where` | job, kind `copy`: first `viewer/write` (when something changed), then `copies.copy_to` until `finished`, or until a second round doesn't get further. Result as in API.md, and `folder`. The same call goes on with a copy that was stopped, also when things were added or said in between. Without `name`: "Omar's drive", after the holder |
| `drives/check` | `full` | job, kind `check`. Result: `{"ok", "items", "missing": [...], "damaged": [...], "facts", "viewing_missing", "full", "finished"}`, the same as `last_check` |
| `drives/repair` | `folder` | job, kind `repair`. Result as in API.md |
| `drives/merge-look` | `folder` | `{"same_family", "name", "only_here", "only_there", "both", "bytes_to_here", "bytes_to_there", "room"}` |
| `drives/merge` | `folder` | job, kind `merge`: `merge.two_way`, then `follow_up(then=("alike", "places"))`, then `viewer/write` here and there. Result: `{"items_here", "items_there", "settle", "settle_new", "problems", "health": {"here", "there"}, "then"}`; health: `{"ok": true, false or null (nobody read every original), "checked", "missing", "damaged"}`. Stopped after the merge itself: the job is `stopped` and still has this result |
| `drives/rebuild` | | job, kind `rebuild`: makes the index again, then the same follow-up. Result: `{"items"}` |

`folder` is the other KinFolio's root. It must be closed there: Busy says so.

### The viewer: `viewer.py`

| Call | Asks | Answers |
|---|---|---|
| `viewer/state` | | `{"written": when or null, "items": 61, "changed": true, "path"}`. `changed`: something was added or said since |
| `viewer/write` | | job, kind `viewer`, `once`. Result: `{"items", "files", "bytes", "page"}`. `page` false: there is no `app/viewer/start.html` to give along, and `written` stays null |

### The tree: `relatives.py`

| Call | Asks | Answers |
|---|---|---|
| `tree/around` | see below | See below |
| `tree/alone` | `limit`, `offset` | `{"people": [card], "total": 3}`: those without any family link, except friends and neighbours |
| `tree/list` | `words`, `sort`: "name" or "count", `limit`, `offset` | `{"people": [card], "total": 25}` |
| `tree/relation` | `person`, `to` (or: you) | `{"word": "mother", "sentence": "Ida Vale is your mother", "blood": true, "path": [{"id", "name"}]}`. `word` null when nothing connects them |
| `tree/files` | | `{"trees": [{"sha", "name", "added", "brought": when or null, "people": 25, "families": 9}]}`: family tree files in the archive, and whether they were brought in. Also `problem`: a sentence when a file can't be read (then `people` and `families` are null) |
| `tree/bring` | `sha`, `into` | job, kind `tree`. Result of `gedcom.bring_in`. Who isn't in a newer file is dropped, unless people worked on them. `into`: the tree this file replaces |
| `tree/open` | `path`, `media`, `into` | the answer of `tree/look` for a file on this PC (.ged, .gedcom or .rmtree), and `name`, `path`, `media`: null, or `{"files", "found", "people", "bytes", "missing": [names]}`. `media` in the question: the folder the pictures are in, when they aren't beside the file. Nothing is changed |
| `tree/take` | `path`, `media`, `into` | job, kind `tree`: copies the file and the pictures it names, then brings in the tree and links them, in one step to undo. The result of `gedcom.bring_in`, and `media`: null, or `{"files", "added", "linked", "missing", "problems"}` |
| `tree/look` | `sha`, `into` | the same answer, and `before`: how many people the tree has now. Nothing is changed |
| `tree/asks` | `limit`, `offset` | `{"left_out": [card + {"work", "maybe": card or null}], "changed": [{"person": card, "about", "kind", "label", "value", "file", "mine"}], "total": {"left_out", "sure", "changed"}}` |
| `tree/answer` | `do`, `person`, `kind`, `with`, `all` | `{"batch", "answered"}`. `do`: join, keep or drop; mine or file |
| `tree/link` | `person`, `as`: "parent", "child", "partner", "sibling", `other` (ID) or `name` (a new one, with `sex`, `born`, `died`), `how`: birth, adopted, step, foster; for a partner `kind`: married, partners, `from`, `to`, `ended`; for a child `with`: the ID of the other parent, so that one call links it to both. `how` and `kind` that aren't sent: what is known already stays, else birth and married | `{"other": card, "batch"}`: give `batch` to `undoNotice`, it takes back a new person too. `as` is what the other is to `person`. A sibling gets the same parents; without parents: a CoreError that says to add a parent first |
| `tree/unlink` | `person`, `other` | `{"batch"}` |

`tree/around` asks `person` (or nothing: you, or else the best-connected one), `up` 2, `down` 2 (at most 8), `wide`: also brothers and sisters of the ancestors, `whole`: everybody who is linked (then `up` and `down` don't count), `open`: `[[person, "up"/"down"/"beside"], ...]`, whose relatives are wanted as well. It answers
`{"focus": "p-...", "people": [card + {"level": -1, "more": {"parents": 0, "children": 0, "partners": 0, "siblings": 2}}], "parents": [{"child", "parent", "how": "birth"}], "partners": [{"a", "b", "kind": "married", "from": "1959-06-06", "to", "ended"}], "siblings": [{"a", "b"}], "cut": false, "total": 25}`.
`level`: generations from the focus, -1 are the parents. Each person is there once, also when two lines lead to them. `more`: how many are not in this answer. `cut`: it stopped at 160 people. `siblings`: said by hand, when nobody knows the parents. An empty archive: `focus` null and empty lists.

### A person: `people.py`

| Call | Asks | Answers |
|---|---|---|
| `person/life` | `person` | See below |
| `person/chapter` | `person`, `from`, `to` (years), or `undated`: true; `role`, `limit` (12), `offset` | `{"items": [row + {"roles": ["in"], "age": 23 or null}], "total"}`. An uncertain date counts in its first year, so the chapters add up |
| `person/new` | `name`, `sex`, `born`, `died`; their place, in the same step: `as` (child, parent, partner, sibling) and `to` (ID), `how` (birth...) or `tie` (married, partners); or `outside`: true, a friend or neighbour | `{"person": card, "batch"}` |
| `person/outside` | `person`, `no` | batch: no family, or maybe family after all |
| `person/say` | `person`, `kind`: name, given, family_name, sex, born, born_place, died, died_place, note; `value` (dates as typed; "" takes it away) | `{"kind", "answer": answer or null}`. `replace`: true when the person saw another answer and corrects it; otherwise a different answer of someone else stays, to be settled |
| `person/also` | `person`, `name`, `no`: true takes it off | `{"also": [names]}` |
| `person/join` | `extra`, `keep` | `{"person": card, "batch"}`: the same person |
| `person/remove` | `person` | `{}`: with `person/back` as its undo |
| `person/back` | `person` | `{"person": card}` |
| `person/stories` | `person` (or nothing: all), `words`, `kind`: "story", "writing" or nothing, `limit`, `offset` | `{"stories": [{"sha", "key": "s-..." or null, "kind", "text": the first 1,200 letters, "more": true, "by", "at", "item": row, "people": [{"id", "name", "role", "word", "portrait"}]}], "total"}`, by date. `writing`: an item somebody wrote, or a paper with text. Each also has `status` and `note` (a text can be a tool's `draft`). `words` look in titles, stories, texts and names, not in file names |
| `person/places` | `person` | `{"places": [{"id", "name", "lat", "lon", "count", "first": 1978, "last": 1987, "cover": row}]}`, by first year |
| `person/together` | `person`, `limit` | `{"people": [card + {"together": 7, "first", "last"}]}`: who is most often in the same item |
| `person/portrait` | `person`, `sha`, `face` | `{}`: this is the picture to show (the fact `portrait`, a kind of our own: `{"item", "face"}`). Without `sha`: the clearest face again |

`person/life` answers `{"person": card, "about": {"born": {"value": "1936-06-14", "when": "14 June 1936", "status": "stated"}, "born_place": {...}, ...}, "also": ["Ida Marsh"], "sentence": "Ida Vale is your mother", "path": [...],`
`"family": {"parents": [card + "how": "birth"], "partners": [card + "how": {"kind": "married", "from": "1959-06-06"}], "children": [...], "siblings": [card + "how": "full" or "half"]},`
`"outside"`: a friend or neighbour; `"alone"`: without a place in the family yet,
`"counts": {"in": 15, "wrote": 1, "about": 0, "stories": 1}, "years": [{"year": 1959, "count": 2}], "undated": 5, "chapters": [{"title": "Twenties", "from": 1956, "to": 1965, "ages": "20 to 29", "years": "1956 to 1965", "count": 4,`
`"events": [{"kind": "partner", "date": "1959-06-06", "when": "6 June 1959", "year": 1959, "title": "Married Marcus Marsh", "id": "p-..."}]}]}`. Event kinds: birth, death, partner, child, loss, event. `word` is always what somebody is to *you*,
so for the family of Ida use the heading (parents, children) as well.

### Faces: `naming.py`

| Call | Asks | Answers |
|---|---|---|
| `faces/state` | | `{"available": true, "unnamed": 40, "groups": 9, "suggested": 12, "waiting": 0}`. `waiting`: photos not yet looked at |
| `faces/groups` | `limit` (10), `offset` | `{"groups": [{"key", "count": 7, "faces": [{"sha", "face", "when", "year"}], "years": "1978 to 1987", "guesses": [card + {"sure": 0.71}]}], "total"}`. At most 60 faces of each, the largest group first; `guesses` at most 4, the surest first. Faces like no other come last, as groups of one, so every face can be named. `sure` of a guess can be low (0.1 to 0.5: a weak hint) |
| `faces/suggested` | `person` (or nothing: everybody), `limit`, `offset` | `{"people": [{"person": card, "count": 5, "faces": [{"sha", "face", "sure", "when"}], "known": [{"sha", "face"}]}]}`. `known`: up to 3 confirmed faces to compare with. With `person`, `limit` and `offset` count their faces, and they are there also with `count` 0; without, they count people. Each face also has `status`: suggested or probably |
| `faces/name` | `faces`: `[{"sha", "face"}]`, `person`: an ID, or "stranger", or `name` for a new one, with their place as in `person/new` | batch + `{"person": card or null}`. Then `faces.suggest` as a job, `once` |
| `faces/refuse` | `faces`, `person` | batch: not this person |
| `faces/none` | `sha`, `face` | `{"batch"}`: this is no face |
| `faces/mark` | `sha`, `box`, `person` or `name`, `at` (video) | `{"face": "f-...", "faces": [face]}` |
| `faces/search` | | job, kind `faces`: looks at what is new |

### One item: `items.py`

| Call | Asks | Answers |
|---|---|---|
| `item/get` | `sha` | `{"sha", "type", "name", "folder", "size", "width", "height", "seconds", "pages", "camera", "added", "turn", "lat", "lon", "settle", "review", "pair", "pair_is", "when", "year", "there": true, "title": answer, "date": answer, "note", "describe", "text": answer, "stories": [{"key": "s-..."} + answer], "links": [{"kind": "person", "id", "name", "role": "in", "status", "sure", "word", "age"}], "faces": [face], "better": [{"key", "steps", "by", "at"}], "alike": 2}`. `there` false: the original is missing on this drive |
| `item/say` | `sha`, `kind`: title, date, note, describe; `value` (dates as typed) | `{"answer": answer or null, "batch"}`; `batch` is for the undo, null when something was taken away. Without `replace` a different answer of someone else stays, to be settled; `replace`: true when the person saw it and corrects it |
| `item/confirm` | `sha`, `kind`, `key` | `{"answer"}`. For a link or a face also `links`, as in item/get. The same for reject and settle |
| `item/reject` | `sha`, `kind`, `key` | `{"answer"}` |
| `item/settle` | `sha`, `kind`, `key`, `value`, `no` | `{"answer"}` |
| `item/history` | `sha` | `{"facts": [{"id", "kind", "key", "says": "Title: On the pier", "by", "tool", "at", "state": "counts"}]}`, newest first, `says` in plain words. Also `kind`, `key`, `sure`, `note`, `batch`, and `back`: whether item/take-back can take it back |
| `item/take-back` | `sha`, `fact` | `{}` |
| `item/story` | `sha`, `text`, `key` (to correct one; "" as text takes it away) | `{"key", "answer"}`. A correction takes the place of the older words, whoever wrote them |
| `item/link` | `sha`, `kind`: person, place, event, group; `id` or `name` (a new one; a person with their place as in `person/new`), `role`: in, wrote, about | `{"links": [as in item/get], "id", "batch"}` |
| `item/unlink` | `sha`, `kind`, `id`, `role` | `{"links", "batch"}`. Without `role`: every role. A person taken off is also not that named face any more |
| `item/near` | `sha` | `{"around": [row], "alike": [row], "similar": [row], "pair": row or null}`: taken within 3 hours, look-alikes, the same scene; each at most 24 |

### Finding: `find.py`

| Call | Asks | Answers |
|---|---|---|
| `find/items` | `filters`, `sort`: date, newest, added, name; `limit` (60), `offset`, `count` | `{"items": [row], "total"}`. With words each row has `snippet`, with the found words between the characters 2 and 3, and `snippet_in`: story, text, title or name |
| `find/facets` | `filters`, `which`: `["year", "type", "person", "place", "event", "group"]`, `limit` | `{"total", "year": [{"value": 1987, "count": 12}], "type": [...], "person": [{"id", "name", "count"}], ...}`. Each list is counted without its own filter, so its other choices stay in sight; people who are looked for *together* are counted among what is found. `year` counts what could be from that year, as `years` finds it; `{"value": null}`: undated. Also `"decade"`, and `"missing": {"person": 40, "year", "place", "event", "group", "title", "story", "text", "exact date"}`: how many have none. `which` can also ask for `missing` alone. `words`: only names like these, to look in one long list |
| `find/position` | `sha`, `filters`, `sort` | `{"position": 3 or null, "total": 61, "before": sha or null, "after": sha or null}`. `position` counts from 0; null: not in this list (any more) |
| `find/marks` | `filters`, `sort` | `{"total": 61, "marks": [{"year": 1948 or null, "label": "1948", "offset": 0, "count": 4}]}`: where each year begins in the list, null for those without a date. Sorts `date` and `newest`; else no marks |
| `find/all` | `filters` | `{"items": [sha]}`, all that fit, by date: what is ticked stays ticked when a tag takes it out of the list |
| `find/names` | `words`, `kinds`, `limit` (8 of each), `near`: when nobody has that name, those with almost that name, each with `near`: true | `{"names": [{"kind": "person"} + card, {"kind": "place", "id", "name", "count", "when"}]}` |

### Places, events, albums: `things.py`

| Call | Asks | Answers |
|---|---|---|
| `thing/list` | `kind`: place, event, group; `words`, `sort`: name, count, date (events: date, the others: name), `limit`, `offset` | `{"things": [{"id", "name", "count", "when", "date", "also", "lat", "lon", "radius", "rule", "cover": row or null}], "total"}`. Each also has `first`, `last` (years of its items) and `note` |
| `thing/get` | `id` | `{"id", "kind", "name", "also", "note", "date": answer, "position": {"lat", "lon", "radius"} or null, "place": {"id", "name"} or null, "rule", "count", "years": [{"year", "count"}], "people": [card + {"here": 5}], "events": [{"id", "name", "when"}]}`. Also `undated`, and `answers`: {name, note, date, place, position, rule} as answers, with who said it. `events` of a place: held there, or with the same items |
| `thing/new` | `kind`, `name`, `date`, `place`, `lat`, `lon`, `radius`, `address`, `note`, `rule` | `{"id", "batch"}`, with `job` after a position (see places/suggest) |
| `thing/say` | `id`, `kind`: name, note, address, date, place, position (`{"lat", "lon", "radius"}`), rule; `value` | `{"answer"}`. After a position: `places.suggest`, see there; then `job` is in the answer. `replace` as in item/say |
| `thing/also` | `id`, `name`, `no` | `{"also"}` |
| `thing/join` | `extra`, `keep` | `{"batch"}` |
| `thing/remove` | `id` | `{}` |
| `thing/back` | `id` | `{}` |
| `places/unnamed` | | `{"spots": [{"lat", "lon", "radius", "count", "items": [up to 12 IDs], "near": [{"id", "name", "metres"}]}]}`. Also `total`; `limit` 60, `offset` |
| `places/suggest` | | `{"suggested": 4}`. With more than 1,000 items that have a position it is a job: `{"suggested": null, "job": "j7"}`; otherwise `job` is null |
| `places/lookup` | `address` | `{"found": [{"address", "lat", "lon"}], "credit"}`. Asks the US Census Bureau, over the internet, with only the address. Only when somebody presses the button |

### Many at once: `many.py`

A **choice** of items is `items`: `[sha]`, or `filters` with `without`: `[sha]` (all that fit, except those). `changes`: `[{"kind": "event", "key": "e-..."}, {"kind": "date", "value": "summer 1987"}, {"kind": "person", "key": "p-.../in"}, {"kind": "place", "key", "no": true}]`; dates as typed.

| Call | Asks | Answers |
|---|---|---|
| `groups/offers` | `kinds`, `limit` | `{"groups": [{"key", "kind", "title", "why", "count", "bare", "when", "cover": [row]}]}`. Load it after the page: up to 2.5 seconds. `limit` is for each kind. Without `kinds`: all, and similar scenes only when they are known at once |
| `groups/items` | `key` | `{"items": [sha], "rows": [the first 200 rows]}` |
| `groups/scenes` | | job, kind `scenes`: then `groups/offers` with `kinds: ["scene"]` |
| `groups/save` | `name`, a choice, or `rule`: filters; `note` | `{"group", "batch"}`. With more than 1,500 items `batch` is null and there is a `job` that fills it |
| `many/plan` | a choice, `changes` (also kinds title, note, describe) | `{"new": 12, "same": 3, "different": [{"about", "kind", "key", "status", "value", "by", "row"}]}`, at most 200 different ones, and their number in `different_count`. Nothing changes. Also `items`: how many are chosen. **With more than 5,000 items: a job, kind `plan`, whose result is this.** A camera's own date counts as different |
| `many/apply` | a choice, `changes`, `label`, `different`: leave, replace, both | batch; with more than 1,500 items a job whose result is the batch. Somebody or something new: `{"kind": "event", "make": {"name", "date"}}` in place of `key` (a person: `"role"`). It is made in the same step, so one undo takes it back too; a new event is at the place that is given with it |
| `many/undo` | `batch` | `{}`. A change of more than 1,500: a job. `undoBatch` in `parts.js` waits for it |
| `many/redo` | `batch` | as `many/undo` |
| `many/recent` | | `{"changes": [{"batch", "label", "by", "at", "count", "undone"}]}` |

### To Answer: `review.py`

| Call | Asks | Answers |
|---|---|---|
| `review/counts` | | `{"suggested": {"who": 12, "date": 3}, "settle": {"title": 1}, "unnamed": 40, "groups": null, "alone": 3}` |
| `review/list` | `status`: "suggested" or "to be settled", `kind`, `value`, `limit` (60), `offset` | `{"rows": [{"about", "kind", "key", "value", "says": "June 1959", "name", "sure", "tool", "why", "choices", "item": row or null, "subject": {"id", "name"} or null}], "total"}`. `item` for an item, `subject` for a person, place.... Also `status`. `value` of the question chooses one person of kind who. `subject` also has `kind`. Each choice has `says` |
| `review/answer` | `rows`: `[{"about", "kind", "key", "value", "no": false}]` | batch. At most 1,500 rows. Rows can go back as they came |
| `review/settle` | `about`, `kind`, `key`, `value`, `no` | `{}` |

### AI tools: `tools.py`

| Call | Asks | Answers |
|---|---|---|
| `tools/status` | | `{"tools": [{"job": "handwriting", "title": "Read handwriting", "state": "not on this drive", "why", "tools": [{"name", "version", "licence", "online"}], "guide": "handwriting.md", "waiting": 0}]}` |
| `tools/guide` | `name` | `{"text"}`: the page from `docs/tools`, as Markdown |
| `tools/run` | `job`, `items` (or all it hasn't done), `name`, `online` | job, kind `tool`. Result: `{"tool", "items", "suggestions", "problems"}`. Not on this drive: a CoreError at once, not later in the job. `faces` and `scenes` work here too |
| `tools/will-send` | `items` | `{"items": [as addons.will_send]}`: shown before an online tool |
| `tools/compare` | `job`, `name` | job. Result: `{"tool", "items", "new", "old"}`. Not for an online tool |

### The chronicle: `timeline.py`

`filters` narrow every page of it, for example to one person. Unless `filters` say otherwise, a photo and its back count once.

| Call | Asks | Answers |
|---|---|---|
| `time/page` | `at` (""), `filters`, `newest`: the latest first | `{"at": "1959", "level": "all", "decade", "year", "month" or "day", "title", "total", "undated", "maybe", "up", "before", "after", "parts": [{"at", "title", "count", "sure", "about", "guess", "cover": [row, up to 3], "events": [ids], "milestones": 1}], "shelves": [{"home", "title", "count", "about", "guess", "cover"}], "events": [event], "milestones": [milestone]}`. `count` = `sure` + `about` + `guess`. The parts and shelves add up to `total` (with `undated` at "") |
| `time/ruler` | `filters` | `{"total", "undated", "wide", "decades": [[1960, 5]], "years": [[year, sure, about, guess]], "first", "last", "born"}` |
| `time/stories` | `filters` (with `home`), `limit`, `offset`, or `each` | `{"stories": [as in person/stories, with "home"], "total"}`, by time. `total` counts items with a story. `each`: so many items of each part of that page, and `counts`: how many each part has |
| `time/read` | `text`, or `first` and `last` (days as numbers) | `{"date": "1978-22", "when": "summer 1978", "first", "last", "home"}`: what somebody typed, or chose on the ruler, or a sentence that helps |

**Event** here: `{"id", "name", "date", "when", "own_date", "home", "first", "last", "count", "place": {"id", "name"} or null, "note", "cover": [row, up to 3]}`. `own_date` false: its time comes from its items. Also `faces`: up to 6 cards with `here`. A page of all time or a decade sends only the first events and milestones of each part; `events` of a part names them all.
A page below the whole also has `people` (cards with `here`) and `places` (`{"id", "name", "count"}`).
**Milestone:** `{"kind": "born", "married" or "died", "people": [{"id", "name"}], "date", "when", "home", "first"}`; people also have `portrait` and `word`.

### Events: `events.py`

| Call | Asks | Answers |
|---|---|---|
| `event/list` | `words`, `person`, `place`, `limit` (200), `offset` | `{"events": [event], "total"}`, by time, those without a time last |
| `event/get` | `id` | `{"event": event, "people": [card + {"here": 5}], "days": [{"home", "title", "count"}], "stories": [as in person/stories], "papers": [row], "milestones": [milestone], "before": {"id", "name", "when"} or null, "after"}`. The items of a day: `find/items` with `{"events": [id], "home": day}` |
| `event/new` | `name`, `date`, `place`, `note`, a choice of items or nothing | `{"id", "batch", "changed"}`: the event and its items in one step with one undo |

### The slideshow: `slides.py`

| Call | Asks | Answers |
|---|---|---|
| `show/slides` | `filters` or `items`, `limit` (100), `offset`, or `from` (an item) or `year` in its place | `{"total", "offset", "slides": [{"card": "year", "title", "text"} or {"card": "event", "id", "title", "when", "text"} or {"row": row, "people": [names], "place": name or null, "stories": [{"text", "by"}]}]}`. `total` and `offset` count items. Backs of scans, halves of a pair and papers are left out. Each slide has its `home`; `broken`: only the small picture can be shown |

### Date Photos: `dating.py`

| Call | Asks | Answers |
|---|---|---|
| `dating/stacks` | `limit` (20), `offset` | `{"total", "waiting", "undated" (of them without any date), "stacks": [{"key", "title", "count", "guess", "when", "sure", "from", "cover": [row, up to 6], "choice": {"items"} or {"filters"}}]}` |
| `dating/clues` | a choice | `{"clues": [{"kind", "text", "first", "last", "soft", "id" or "sha"}], "between": {"first", "last", "date", "when"} or null, "contradict": false, "guesses": [{"date", "when", "sure", "from", "count"}]}`. Soft clues don't narrow `between`. A clue about a person has `who`, their card |

### The map: `placemap.py`

| Call | Asks | Answers |
|---|---|---|
| `places/map` | | `{"places": [{"id", "name", "lat", "lon", "radius", "count", "first", "last"}], "spots": [{"lat", "lon", "radius", "count"}], "without": 3, "outlines": {"levels": ["land", "borders", "states"], "credit": "Natural Earth", "version"} or null}`. `without`: how many places have no position; `nowhere` lists them: id, name, count, first, last. At most 1,000 spots, the busiest; `more_spots`: how many more. `outlines` null: that part isn't on this drive |

`GET /m/<media>/outlines/<level>` is one level from `tools/outlines/<level>.json`: `{"level", "credit", "fill": the lines are closed areas, "lines": [[lon, lat, lon, lat, ...]]}`, numbers in thousandths of a degree. `kinfolio/outlines.py` has `make(source: Path, target: Path) -> None`, standard library only:
it turns the unpacked Natural Earth files into this folder. The installer (`parts.py`) calls it when `parts.json` says `"make": "outlines"`.

### Quick tags: `rack.py`

| Call | Asks | Answers |
|---|---|---|
| `rack/list` | | `{"rack": [nine of null or {"label", "change"}], "ready"}`; `ready`: somebody has set them up, until then the keys do nothing; `change` as in many/apply. In `local/settings.json`, under `rack`. A person, place or event that is gone gives null |
| `rack/start` | | the same as `rack/list`. The first time it fills them in: what was tagged last, then what most photos have |
| `rack/set` | `number` 1 to 9, `change` or null | the same |
| `rack/has` | `items` (at most 500) | `{"has": {sha: [1, 4]}}`: which have the tag of which key; one without any is left out |

### Welcome: `welcome.py`

| Call | Asks | Answers |
|---|---|---|
| `welcome/get` | | `{"words": answer or null, "starter": "the neutral text", "visit": "first", "looking" or "known", "people": 25, "items": 60}`. With status "to be settled" the answer has `choices` |
| `welcome/say` | `text`, `replace`; or `value`, one of the choices, to settle | `{"words": answer or null}`. "" takes the words away. Kept by `core/welcome.py` as kind `words` about `a-archive` |
| `who/add` | `name`, `sex`, `born`, `as`: child, partner, parent, sibling; `other` (ID; not asked for in an empty tree) | `{"by", "me", "person": card, "batch"}`: the person, the relation and "this is me" in one step. `as` is what you are to `other`. One undo |
| `who/same` | | `{"same": [card + {"why", "keep", "extra"}]}`: others in the tree who may be you, with a name and dates that agree. Join with `person/join` and this `keep` and `extra`: the one from the family tree file is kept |
| `who/different` | `person` | `{}`: that is somebody else, so it isn't offered again |

### The parts from outside: `kinfolio/parts.py`

Answered without `web/`, `core/`, `lib/` and `tools/`. `app/parts.json` is the list: each field is explained in `docs/PARTS.md`. New parts arrive in `local/parts/` and are swapped in by `Parts.settle()`, at the start of `App.open`, before anything of `lib/` is loaded.

| Call | Asks | Answers |
|---|---|---|
| `parts/list` | | `{"parts": [{"name", "title", "for", "needed", "apart", "here": version or null, "tested": version, "state", "bytes", "source", "from": [hosts], "licence", "checked", "why_not", "problem", "before": version or null, "next": version or null}], "work": {"name", "text", "done", "total"} or null, "restart": false}`. `state`: here, older, newer, missing, "after a restart", "not checked", failed, "not known" (a version that doesn't say which it is). `before`: kept, to go back to. `next`: ready for the restart |
| `parts/get` | `names` | `{"work"}`: begins, after the page showed size and source. Refused with a sentence for a part that isn't `checked` |
| `parts/stop` | | `{}` |
| `parts/keep` | – | `{"work"}`: checks the original files in `tools/originals`, and fetches those that are missing or damaged |
| `activity/list` | `who`, `kind`, `from`, `to` (dates), `year`, `offset` | `{"total", "years": [{"year", "count"}], "year", "actions": [{"key", "at", "by", "kind", "what", "count", "about", "batch", "undone"}], "more", "who": [names], "kinds": [{"kind", "name"}], "size"}`. One year at a time, the newest without `year`. `batch`: it can be undone |
| `activity/open` | `key`, `offset` | `{"facts": [{"about", "name", "what", "value", "no"}], "more"}`: what one action did |
| `log/state` | | `{"size", "older", "older_size"}`: the technical log |
| `log/read` | | `{"text"}`: the end of it |
| `log/clear` | | `{}` |
| `viewer/open` | `page`: start, viewer | `{}`: that page opens in a new window of the default browser |
| `parts/back` | `name` | `{}`: the version before again, after a restart. When a new one still waits for the restart: that one is forgotten |

## 5. START HERE.html

The first page of a drive, for any computer, without KinFolio and without a server: what this is, and how to open the Viewer or the app on this kind of computer. The Viewer only reads. `web/viewer.py` writes the data and copies the pages from `app/viewer/`. Its `Keeper` does that again by itself when nothing has changed for five minutes, or after an update.

`viewer/write` puts in the root (`k.data`), with `safe.write`, `about.js` last:

```
START HERE.html            app/viewer/start.html, start.js
KinFolio Viewer.html       app/viewer/view.html
viewer/                    viewer.js, viewer.css, and app/ui/palettes.css
viewer/data/about.js  people.js  family.js  things.js  items-0000.js ...  text-0000.js ...  of/<ID>.js
viewer/small/d6/<sha>.jpg  the small pictures (copied from the cache, only the new ones; a photo with a viewing copy uses that)
viewer/faces/<person>.jpg  portraits
```

They are not in `archive/`, so they aren't merged, and not in `cache/`, so a copy gets them. A page opened from a drive can't fetch files, so each data file is a script that calls `KF.<name>(...)`; the viewer adds a
`<script>` when it needs one. Data is JSON, with `<`, U+2028 and U+2029 escaped. Every path is relative to the root and percent-encoded for each part (names can have `#` and `%`).

```js
KF.about({"format": 1, "written": "2026-01-31T10:00:00Z", "copy": "Ruth's drive", "return_to": "...", "items": 61, "chunk": 500, "chunks": 1, "people": 25, "start": "p-...", "years": [[1948, 0, 3]]});   // year, number of its first item, how many
KF.people([{"id", "name", "years", "born", "died", "sex", "also": [], "note", "face": "viewer/faces/p-....jpg" or null, "count": 16}]);
KF.family({"parents": [["child", "parent", "birth"]], "partners": [["a", "b", {"kind": "married", "from": "1959-06-06"}]], "siblings": [["a", "b"]]});
KF.things({"place": [{"id", "name", "also", "note", "when", "lat", "lon", "place", "count"}], "event": [...], "group": [...]});
KF.items(0, [{"n": 0, "sha", "type", "name", "title", "when", "year", "guess": true, "file": "archive/originals/1959/...", "view": "archive/viewing/61/61c2....jpg" or null, "small": "viewer/small/61/61c2....jpg" or null, "pages": 1, "seconds": null,
             "stories": [["Ruth", "The boat leaked..."]], "people": [["p-...", "in", 0]], "places": ["l-..."], "events": [], "groups": [], "text": true}]);   // 1 after a role: "probably"
KF.text(0, {"17": "Dear Clementine..."});            // the texts of the same 500 items, by number
KF.of("p-...", {"in": [0, 4, 17], "wrote": [], "about": []});   // a person's items by number. Places, events and albums: {"items": [...]}
```

- More fields. `about`: `welcome` (the author's words as `[[by, text]]`, two when they are to be settled), `undated` (how many), `facts` (for `changed`). A person: `born_place`, `died_place`. A thing: `date`. An item, only when there is something: `title_guess`, `probably` (which answers are no more than that), `draft` (its text is
  a tool's draft: say so), `note`, `describe`, `views` (the address of each page, when there is more than one). `file` is null when the original is missing on this drive.
- `viewer/data` changes in one step, as a folder: old and new numbers are never mixed. Every file of `app/viewer/` goes to `viewer/`, but `start.html`. There is an `of/<ID>.js` for everybody and everything, also with empty lists.
- Items are numbered by date, undated last; item n is in chunk floor(n / 500). `guess`: the date is only a guess. `view` is what `a.viewing` gives, when it lies in `archive/`; a video that browsers play has its original there.
- "To be settled" shows the newest answer, as in the app. Suggestions that aren't "probably" are left out.
- **When:** after an import and a merge (on both drives), before a copy, and on request. In between, Drives says that it is older than the archive.
- 100,000 items are 200 item files. The viewer never loads them all, except for a search by words, with progress and Stop.
- **Tried by** `tests/test_ui_viewer.py`, from a folder with a space and a `#` in its name. The words on the cards say what somebody is to the one in the middle; nobody is "you" here.
- **The page:** the same idea and look: the tree, a life, an item (with previous and next), places, events, albums, years, and searching by name and words. Light or dark by the computer. Without JavaScript: where the photos are, and how to find one with File Explorer.

## 6. What it does, and where

`tests/test_twelve_points.py` walks through what the app is for, as a person would. What the combined version has beside that:

| What | Page | Calls |
|---|---|---|
| Chronicle, events, ruler | Chronicle, Events | `time/*`, `event/*` |
| Date Photos from clues | Date Photos | `dating/*`, `many/apply` |
| Slideshow | Slideshow | `show/slides` |
| Map and outlines | Places | `places/map`, `/outlines/` |
| Filters with counts, Quick tags, jumping | Find, Photos and Papers | `find/*`, `rack/*` |
| Albums on their own | Albums | `thing/*` |
| Author's words, who are you, adding yourself | Welcome | `welcome/*`, `who/*` |
| Outside code, starting without it | Settings, the strip | `parts/*` |
| Tour from the welcome page, guide for successors | everywhere | |

**Starting without `lib/` and `tools/`:** `core/later.py` loads PIL, NumPy, OpenCV and HEIC when first used. Keep it so: no module of `web/` or `kinfolio/` imports them at its top (use `from kinfolio.core.later import Image, np`).

## 7. Trying and testing

All with the kit's own Python, from this folder. `$py = "runtime\python-3.13.17\python.exe"`

- **A server to look at:** `& $py -B tests\rig.py time` prints an address; its data is in `local\rig\time`. Each name has its own data.
  `--fresh` begins again, `--empty` begins without anything. A changed `.js` or `.css` needs only a reload; changed Python needs a new start. Stop it by making the file `stop` in its folder. You are Elena, daughter of Ida.
- **In a test:** `with Rig(samples=True) as r: r.ask("find/items", limit=3)`, `r.finish(r.ask("import/start", folder=...))`, `r.fetch("thumb/" + sha)`. A refusal is `Refused`, with `.code` and `.answer`.
- **Edge without a window:** `tests\browser.py`: open, wait, click, type, key, mouse (dragging), js, picture, and `problems` (what the console complained about). It works with pages from the drive too, `file:///...`.
- **The frame:** `test_frame.py` (menu, who is using it, `homes.py`) and `test_pages.py` (every page in light, dark and at 390 px: no complaint, no sideways scrolling, every control has a name). A new page file is looked at by itself.
- **All tests:** `& $py -B -m unittest discover -s tests` (the app), and `& $py -B tests\core\run.py` (the core, about 6 minutes; one file: add its name).
- `Start.cmd` in this folder makes `archive\` and `cache\` here. Remove them, and `logs\`, before the version is handed over.
- The program's own copy (`drives/copy` with `program`) copies `k.data`. In a rig that folder has no `app/`, so test a whole copy with a copy of this folder.
