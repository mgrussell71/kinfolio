# How a KinFolio archive is stored (format 1)

This file is copied into every archive. With it, a person or a program can read everything, or build a new KinFolio, without the old one.

## 1. The folders

```
archive/
  READ ME.txt            what this is, for whoever finds it
  FORMAT.md              this file
  archive.json           {"format": 1, "made": "2026-01-31T10:00:00Z", "what": "..."}
  this-copy.json         the ID of this one copy (belongs to this drive only: never copied, never merged)
  originals/             the files as they were added, byte for byte
    1978/1978-07 Summer at the lake/lake 1~d6a5fd7d.jpg
    Undated/Loose prints/scan_010~faed8a8e.jpg
  viewing/d6/<item ID>.jpg       a JPEG for looking at, at most 2048 points wide or high, upright
  lasting/56/<item ID>.tif       a lossless TIFF of a HEIC picture
  enhanced/28/<item ID>.fade.jpg an improved version
  facts/<copy ID>/00001.jsonl    what is known: one fact on each line
  set-aside/             damaged files that a repair replaced
cache/                   beside archive/: the index and small pictures. It can be deleted at any time.
```

- **An item** is one original file. Its ID is the SHA-256 checksum of its bytes: 64 letters and digits, 0-9 and a-f. The same photo added on two
  drives is therefore the same item.
- **Originals are never changed, renamed or removed.** Their path is `originals/<year or Undated>/<the folder it came from>/<name>~<first 8 of the
  ID>.<ending>`. The year is a first guess from the file. When the date is corrected later the file stays where it is; the facts hold the date.
- **Names.** These become `_`: `< > : " / \ | ? * ~`, control characters and half letters (a cut-off emoji). A name has at most 80 letters, a folder 60. If two different files
  still get the same path, the later one has its whole ID after the `~`. Look for both forms.
- **Copies in `viewing`, `lasting` and `enhanced`** are in 256 folders, named after the first two letters of the ID.
  - `<ID>.jpg` is a photo or its first page, `<ID>.p2.jpg` its second page, `<ID>.t90.jpg` the photo as a person turned it, 90 degrees clockwise.
  - `<ID>.mp4` (H.264 and AAC, at most 1080 lines) or `<ID>.m4a` is only there when browsers can't play the original itself.
  - `<ID>.<key>.jpg` in `enhanced` is an improved version; the key says how it was made.
- **Safe writing.** A new file is written as `<name>.kf-part`, forced to the disk, checked, and then given its real name in one step. A `.kf-part` file is a
  leftover of something that was cut off and can be deleted.

## 2. Facts

Nothing that is known is ever overwritten. A change is a new line. A line looks like this:

```jsonl
{"id":"k3v9x2m4q7ab2cde","n":412,"at":"2026-01-31T10:05:00Z","by":"Ruth","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"date","value":"1978-07~","replaces":["ezodpo6vhe6kqicv"],"c":"274e9d9b"}
```

| Field | Meaning |
|---|---|
| `id` | the fact's own ID: 16 random letters and digits |
| `n` | the order number: see "Order" |
| `at` | when, by the PC's clock (UTC). Only to show. It never decides anything |
| `by` | the person who said it |
| `tool` | the tool that said it, as `job/name version`, in place of `by`. A fact with `tool` is a tool's, whatever else it says |
| `sure` | how sure the tool is, 0.01 to 0.999. Left out: the file itself states it |
| `about` | what it is about: an item, or the ID of a person, place, event, group... |
| `kind`, `key` | which question it answers. `key` is needed when there can be several answers, such as several people in a photo |
| `value` | the answer: text, a number, `true`, or an object |
| `no` | `true`: this value is wrong |
| `replaces` | IDs of earlier answers to the same question that this one takes the place of |
| `takes_back` | IDs of facts about the same thing that count as never said |
| `batch` | the bulk change it is part of |
| `note` | a remark |
| `c` | the checksum: CRC-32, as 8 hexadecimal digits, of every byte of the line before `,"c":` |

Empty fields are left out. The text is UTF-8, each line ends with a line feed, and `c` is always last. A line whose checksum doesn't fit is damaged and is
skipped. A last line without an end was cut off by unplugging; the next write ends it first, so it never spoils another line. When the drive is full, a write that
didn't fit is taken out again, so all of its lines are there or none. The line that makes something exist (`item`, `is`) is written after the lines that describe it.

**Files.** Each copy writes only in its own folder, `facts/<copy ID>/`, and only at the end of the newest file. At 8 MB it starts the next one: `00002.jsonl`.

### IDs

| Starts with | For | | Starts with | For |
|---|---|---|---|---|
| 64 digits | an item | | `c-` | a copy (a drive) |
| `p-` | a person | | `m-` | an import |
| `l-` | a place | | `b-` | a bulk change |
| `e-` | an event | | `t-` | a family tree file |
| `g-` | a group or album | | `f-` | a face (a key, not an `about`) |
| `a-archive` | the archive itself: always this ID | | | |

After the letter come 16 letters and digits (80 random bits, base32), so two copies never make the same one. People from a family tree and faces found by a
tool get an ID calculated from the file, so that two copies that read the same file get the same people and faces.

**The copy's ID** is in `this-copy.json` with a mark of the disk and the file's place on it. After a copy by hand the mark doesn't fit, and that drive makes an
ID of its own. A new ID is always safe.

### Order

`n` is the highest `n` seen in any facts file, plus one. So a fact always has a higher number than everything its writer could know of. Where order matters,
facts are sorted by `n`, then by copy ID, then by `id`. PC clocks can be wrong; they are not used.

## 3. From facts to the answer

An **answer** belongs to one `about` + `kind` + `key`. To find it:

1. Leave out the facts of a bulk change that doesn't count (section 5).
   Leave out values that don't fit their kind as well, such as a turn of 45 or a person linked as a place. They stay in the file, like kinds that aren't known. A "no" always counts.
2. Leave out facts that were taken back. Go from the newest to the oldest, so a take-back that was itself taken back has no effect. A tool can only take back a tool's facts.
3. Leave out facts that another remaining fact *replaces*. A replaced answer stays replaced, also when the one that replaced it is replaced in turn. A tool can
   only replace a tool's facts. (Taking back is different: what the taken-back fact replaced counts again.)
4. Look at what is left:

| What people said | Status | Shown as |
|---|---|---|
| all the same value | `confirmed` | the answer |
| different values, or one says yes and another no to the same value | `to be settled` | the newest, marked, with all the choices |
| only "no" to some value | `no`, unless a tool offers another value | nothing |
| nothing; a tool states it without `sure` | `stated` | the answer |
| nothing; a tool is 0.9 sure or more | `probably` | the answer, marked "probably" |
| nothing; a tool is less sure | `suggested` | only on the review page. Dates and titles are the exception: better a marked guess than nothing |

A person's answer always comes above every tool's. A value a person said no to is never offered again. Among tools the surest counts, and
of equally sure ones the newest.

**Faces.** Two boxes in one item are the same face when they share more than half (the shared part divided by all that either covers) and are at most half a second apart in a
video. All facts of kind `face` and `who` then count under the face ID that sorts first. So two people can mark the same face on two drives. Boxes themselves are never "to be
settled", and "no" to a `face` means: this is no face, whatever its box.

**What a person's action writes**
- *Answer or correct:* a fact that replaces that person's own earlier answer. Another person's different answer isn't replaced, so it becomes "to be settled".
- *Confirm:* the shown value, said by the person. *Reject:* the value with `"no": true`.
- *Settle:* the chosen value, replacing everybody's answers.
- *Undo one answer:* a `take-back`.

```jsonl
{"id":"aaaaaaaaaaaaaaa2","n":501,"at":"2026-02-01T09:00:00Z","tool":"faces/match","sure":0.71,"about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"who","key":"f-neow7wi6log2llzy","value":"p-eev76f7iojfoaikc","c":"6ad43635"}
{"id":"aaaaaaaaaaaaaaa3","n":502,"at":"2026-02-01T09:01:00Z","by":"Ruth","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"who","key":"f-neow7wi6log2llzy","value":"p-eev76f7iojfoaikc","no":true,"c":"82783ace"}
{"id":"aaaaaaaaaaaaaaa4","n":503,"at":"2026-02-01T09:02:00Z","by":"Omar","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"date","value":"1978-08","replaces":["k3v9x2m4q7ab2cde"],"c":"653c55b7"}
{"id":"aaaaaaaaaaaaaaa5","n":504,"at":"2026-02-01T09:03:00Z","by":"Omar","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"take-back","value":true,"takes_back":["aaaaaaaaaaaaaaa4"],"c":"a071778f"}
```

Above: a tool suggests a face is Ida, Ruth says no, Omar settles a date, and then takes that back, so Ruth's date counts again.

## 4. Every kind of fact

### About an item

| `kind` | `key` | `value` |
|---|---|---|
| `item` | import ID | the file itself, see below. **An item exists when it has one of these.** Two imports on two copies give two; the oldest describes it, and every `path` is a place to look |
| `found` | folder/name | `{"name","folder"}`: the same file was seen again under this name |
| `date` | | an EDTF date (section 6) |
| `title` | | text |
| `story` | `s-` and an ID | text. Every story has its own key, so several people can each write one |
| `text` | | what is written in a document or said in a video: typed, or a tool's draft (`"note": "draft"`) |
| `describe` | | a description in words |
| `note` | | text |
| `person` | person ID`/`role | `true`. Roles: `in` (is in it), `wrote`, `about` |
| `place` | place ID | `true` |
| `event` | event ID | `true` |
| `group` | group ID | `true` |
| `position` | | `{"lat","lon"}` in degrees |
| `turn` | | 0, 90, 180 or 270: turn it this far clockwise to look at it |
| `face` | face ID | `{"box":[x,y,w,h],"score","v","at"}`. The box is in parts (0 to 1) of the upright picture before `turn`. `v` is a row of signed bytes in base64 (128 with today's model), which describe the face for the model named in `tool`; only rows of one model can be compared. `at` is the second in a video |
| `who` | face ID | person ID, or `stranger` for someone nobody knows |
| `pair` | other item | what the other one is to this one: `back` or `front` of a scan, `live` (the few seconds of video) or `still` |
| `enhanced` | version | `{"path","sha","steps","made_with"}`; `sha` is that file's checksum |
| `searched` | tool | this version of the tool has looked at it: `{"faces":2}` or `{"found":1}` |

```jsonl
{"id":"zso733l32gymtyyh","n":3,"at":"2026-01-31T10:00:02Z","by":"Ruth","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"item","key":"m-lt7aqqly66rnszks","value":{"name":"lake 1.jpg","folder":"family/1978-07 Summer at the lake","path":"originals/1978/1978-07 Summer at the lake/lake 1~d6a5fd7d.jpg","size":182359,"type":"photo","import":"m-lt7aqqly66rnszks","width":1280,"height":960,"look":"00ff18e7c3a5b4d200ff18e7c3a5b4d2"},"c":"ec638571"}
{"id":"ezodpo6vhe6kqicv","n":4,"at":"2026-01-31T10:00:02Z","tool":"folder-name","sure":0.7,"about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"date","value":"1978-07","note":"from the folder name 1978-07 Summer at the lake","c":"002b3e08"}
{"id":"aaaaaaaaaaaaaab2","n":510,"at":"2026-02-01T10:00:00Z","by":"Ruth","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"person","key":"p-eev76f7iojfoaikc/in","value":true,"c":"a599a277"}
{"id":"aaaaaaaaaaaaaab3","n":511,"at":"2026-02-01T10:01:00Z","by":"Ruth","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"story","key":"s-aaaaaaaaaaaaaaaa","value":"The boat leaked, and nobody minded.","c":"00a0ba50"}
{"id":"aaaaaaaaaaaaaab4","n":512,"at":"2026-02-01T10:02:00Z","tool":"handwriting/example 2","sure":0.62,"about":"ee526ed0971472079794eafb799a2371e2bc39e61211f777b9900e1b73907187","kind":"text","value":"Dear Clementine, the boat came in","note":"draft","c":"a3766e3a"}
{"id":"aaaaaaaaaaaaaab5","n":513,"at":"2026-02-01T10:03:00Z","tool":"faces/yunet-2023mar+sface-2021dec","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"face","key":"f-neow7wi6log2llzy","value":{"box":[0.2043,0.3998,0.1126,0.1611],"score":0.905},"c":"5974d8dc"}
```

More fields of `item`: `type` is `photo`, `video`, `sound` or `document`; `seconds`, `pages`, `camera`; `extra` (more pictures inside the file);
`live` (the mark that a phone's photo and video share); `look` (128 bits for finding look-alikes); `broken` (why it can't be shown).
A named face also counts as that person being in the item, unless someone said no to `person` with `<person ID>/in`.

### About a person, place, event or group

| `kind` | For | `value` |
|---|---|---|
| `is` | all | `person`, `place`, `event`, `group`, `copy`, `import` or `tree`. **It exists when this counts.** Removing is `"no": true` |
| `name` | all | the name to show |
| `also` | all | another name; the name itself is the `key` too |
| `note` | all | text |
| `same` | all | the ID it is the same as. Everything linked to this one then shows under the other |
| `given`, `family_name`, `sex` (`F`, `M`), `born`, `born_place`, `died`, `died_place` | person | text, or an EDTF date |
| `parent` | child | `key` is the parent; value `birth`, `adopted`, `step` or `foster` |
| `sibling` | person | `key` is the brother or sister; value `sibling`. Only when nobody said who the parents are; brothers and sisters with a known parent follow from `parent`. Written once, about the one whose ID sorts first |
| `outside` | person | `friend`: a friend or neighbour, no family. It doesn't count for somebody with a family link |
| `partner` | person | `key` is the partner. It is written once, about the one whose ID sorts first. `{"kind":"married","from":"1957-06-08","to":...,"place":...,"ended":"divorced"}`; `kind` is `married`, `partners` or `divorced` |
| `gedcom` | person | `key` is the tree; `{"xref":"@I1@","uid":"..."}`: who this is in that file |
| `portrait` | person | the picture to show for this person: `{"item","face"}` |
| `position` | place | `{"lat","lon","radius"}`, the radius in metres |
| `address` | place | text, as somebody would write it on a letter |
| `date`, `place` | event | an EDTF date; a place ID |
| `rule` | group | filters: the group fills itself, such as `{"people":["p-..."],"to":1959}` |

```jsonl
{"id":"aaaaaaaaaaaaaac2","n":520,"at":"2026-02-02T10:00:00Z","by":"Ruth","about":"l-xpdr5jrkbkjuurf6","kind":"is","value":"place","c":"ec9cca75"}
{"id":"aaaaaaaaaaaaaac3","n":521,"at":"2026-02-02T10:00:00Z","by":"Ruth","about":"l-xpdr5jrkbkjuurf6","kind":"name","value":"Lake house","c":"dac106c0"}
{"id":"aaaaaaaaaaaaaac4","n":522,"at":"2026-02-02T10:00:00Z","by":"Ruth","about":"l-xpdr5jrkbkjuurf6","kind":"also","key":"The cabin","value":"The cabin","c":"5aa5d44b"}
{"id":"aaaaaaaaaaaaaac5","n":523,"at":"2026-02-02T10:00:00Z","by":"Ruth","about":"l-xpdr5jrkbkjuurf6","kind":"position","value":{"lat":54.50189,"lon":-3.150365,"radius":400},"c":"6f23e0a7"}
{"id":"aaaaaaaaaaaaaac6","n":524,"at":"2026-02-02T10:01:00Z","tool":"gedcom","about":"p-eev76f7iojfoaikc","kind":"parent","key":"p-3j54m32kx47izjk4","value":"birth","c":"53730308"}
{"id":"aaaaaaaaaaaaaac7","n":525,"at":"2026-02-02T10:02:00Z","by":"Ruth","about":"p-aaaaaaaaaaaaaaaa","kind":"same","value":"p-eev76f7iojfoaikc","c":"1f01e600"}
```

**A person added by hand** is a person like any other: `is`, `name` and a link (`parent`, `partner` or `sibling`) are one bulk change (section 5), so nobody is left without a place in the
family. A family tree file never changes or removes what a person said. When a later file has the same person, there are two, until somebody says `same` about the one made by hand. Its photos, stories and
links then show under the other. "No" to `same` means: these are two people. If the other one isn't known (its family tree was taken back), the joined one shows as itself again.

```jsonl
{"id":"aaaaaaaaaaaaaaf2","n":551,"at":"2026-02-05T10:00:00Z","by":"Kit","about":"p-bbbbbbbbbbbbbbbb","kind":"name","value":"Kit Marsh","batch":"b-eeeeeeeeeeeeeeee","c":"3552efb8"}
{"id":"aaaaaaaaaaaaaaf3","n":552,"at":"2026-02-05T10:00:00Z","by":"Kit","about":"p-aaaaaaaaaaaaaaaa","kind":"sibling","key":"p-bbbbbbbbbbbbbbbb","value":"sibling","batch":"b-eeeeeeeeeeeeeeee","c":"c6a81c4b"}
{"id":"aaaaaaaaaaaaaaf4","n":553,"at":"2026-02-05T10:00:00Z","by":"Kit","about":"p-bbbbbbbbbbbbbbbb","kind":"is","value":"person","batch":"b-eeeeeeeeeeeeeeee","c":"1b88d21f"}
{"id":"aaaaaaaaaaaaaaf5","n":554,"at":"2026-02-05T10:00:00Z","by":"Kit","about":"b-eeeeeeeeeeeeeeee","kind":"batch","value":{"count":3,"label":"Kit Marsh, a brother or sister of Omar Vale"},"c":"70dbc9a0"}
```

**Family trees.** The GEDCOM file is an item like any other. What it says is written by the tool `gedcom` without `sure`, so it is `stated`, and what a person
says counts above it. A newer export finds each person again by the file's own ID (`uid`), by its number together with the name, or by name and year of birth.
What it no longer says is taken back; people it leaves out stay.

### About the archive itself

`a-archive` always exists and has no `is`.

| `kind` | `value` |
|---|---|
| `words` | the author's words: why this archive is there, in the family's own words, shown on the first page and in `START HERE.html`. Text; a line without letters starts a new paragraph. Two people who wrote different ones make it "to be settled", like any other answer, and both are kept |

```jsonl
{"id":"aaaaaaaaaaaaaag2","n":560,"at":"2026-02-05T10:00:00Z","by":"Ruth","about":"a-archive","kind":"words","value":"These boxes stood in three attics. Now everybody has all of it.","c":"45edbc5b"}
```

### About a copy, an import or a bulk change

| `about` | `kind` | `value` |
|---|---|---|
| copy | `is`, `name`, `holder`, `where`, `note`, `made` | the register: which copies there are, who has each one, and where |
| copy | `health` | the latest check: `{"at","ok","full","items","missing","damaged","facts_damaged"}`. `full`: every byte was read |
| copy | `merged` | `{"at","with"}`: the latest merge |
| copy | `return_to` | the text of `IF FOUND, PLEASE RETURN TO.txt` |
| import | `is`, `name`, `report` | `{"files","added","known","left","by_type"}` |
| bulk change | `batch` | `{"count","label"}`: the closing line |
| bulk change | `undo` | `true` |

```jsonl
{"id":"aaaaaaaaaaaaaad2","n":530,"at":"2026-02-03T10:00:00Z","by":"Ruth","about":"c-bbbbbbbbbbbbbbbb","kind":"holder","value":"Omar","c":"fd1f6ef1"}
{"id":"aaaaaaaaaaaaaad3","n":531,"at":"2026-02-03T10:05:00Z","by":"Ruth","about":"c-bbbbbbbbbbbbbbbb","kind":"health","value":{"at":"2026-02-03T10:05:00Z","ok":true,"full":true,"items":61,"missing":0,"damaged":0,"facts_damaged":0},"c":"b51a818d"}
```

A program that finds a kind it doesn't know leaves it alone and keeps it. New kinds can be added without a new format number.

## 5. Bulk changes

Each fact of a bulk change has the same `batch`. The last line is about the batch itself, with kind `batch`. **Without that line none of it counts**, so a change that
was cut off never happened. Undo is one fact of kind `undo` about the batch; taking that fact back is redo.

```jsonl
{"id":"aaaaaaaaaaaaaae2","n":540,"at":"2026-02-04T10:00:00Z","by":"Ruth","about":"d6a5fd7d0cf6c71470b6a2d2759b3b6afc0494a18f1735da5c34657da7c05733","kind":"event","key":"e-cccccccccccccccc","value":true,"batch":"b-dddddddddddddddd","c":"df713c73"}
{"id":"aaaaaaaaaaaaaae3","n":541,"at":"2026-02-04T10:00:00Z","by":"Ruth","about":"b-dddddddddddddddd","kind":"batch","value":{"count":1,"label":"Lake holiday"},"c":"8af48bed"}
{"id":"aaaaaaaaaaaaaae4","n":542,"at":"2026-02-04T10:01:00Z","by":"Ruth","about":"b-dddddddddddddddd","kind":"undo","value":true,"c":"ea6fc057"}
```

## 6. Dates

Dates are EDTF, the Extended Date/Time Format (ISO 8601-2).

| Written | Means |
|---|---|
| `1987`, `1987-06`, `1987-06-14`, `1987-06-14T15:30:00` | a year, month, day, time (local, without a zone) |
| `1987~`, `1987?`, `1987%` | about, perhaps, both |
| `198X`, `19XX` | the 1980s, the 1900s |
| `1987-21` to `1987-24` | spring, summer, autumn, winter |
| `1987-06/1987-08` | from June to August 1987 |
| `../1950`, `1950/..` | 1950 or before, 1950 or after |

To filter and sort, a date is the span from its first to its last possible day; it fits a filter when the two overlap. "About" doesn't widen the span.

## 7. Merging two copies

Merging makes both sides the same, whichever side starts it:

1. Copy each original that one side lacks to the same path on the other, and compare its checksum. If another file has that path, use the long name.
2. Copy the files that one side lacks in `viewing`, `lasting` and `enhanced`.
3. Copy the facts files, by copy ID and number:
   - only on one side: copy the file;
   - one is the beginning of the other: the longer one takes its place;
   - both have lines the other lacks (a drive that was copied by hand, or a damaged line): add the facts whose `id` is missing to the end.
4. Work out the answers again. There is nothing else to decide: the rules in section 3 don't depend on the order in which facts arrive.

So originals come before facts, and a merge that was cut off is simply started again. Different answers become "to be settled". Something removed on one
side stays removed. Something removed here and used there in the meantime stays removed too, and is back completely with "bring back".

`this-copy.json` and `cache/` are never merged. A copy is made in the same way, into an empty folder. While it isn't finished it holds
`archive/copying.json`, and KinFolio won't open it.

## 8. Health and repair

A full check reads each original and compares it with its ID, and each fact with its `c`. A repair takes a missing or damaged file from another copy, but only
after that one's checksum was found right. The damaged file goes to `set-aside/`. A damaged line gets its good form back from the other copy, or from the index in `cache/`, which
remembers every fact it has read. The index also writes facts down again when a facts file is gone or shorter than it was, and before it is made anew. It never does so in another archive.
By hand: `certutil -hashfile "lake 1~d6a5fd7d.jpg" SHA256` must give a checksum that starts with `d6a5fd7d`.
