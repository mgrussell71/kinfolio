# KinFolio: a guide

This drive holds a family's photos, videos, papers and stories. It needs no internet, no account and no password. This page has two parts:

- **Part 1, for a relative** who wants to look, and to add what they know.
- **Part 2, for a successor,** the person who looks after the drive later, or an AI that helps them.

# Part 1. For a relative

**Open it.** On a Windows PC, open `Start.cmd` on the drive. On any other computer, open `START HERE.html`: it leads to the Viewer, where you can look at everything, but not change it.

**You can't break anything.** The photos themselves are never changed. After most changes there is an *Undo* at the bottom of the page, and what others said is kept beside what you say.

1. **Say who you are.** The first page tells why this archive is here, and asks who you are. Find yourself in the family tree, and from then on KinFolio says what everybody is to you: "your aunt", "your great-grandfather". Not there yet? Add yourself, as somebody's child, partner, parent, brother or sister. Or choose *Just looking*. Your PC remembers it; the drive doesn't. To change it later, press your name at the top right. *KinFolio*, at the top left, always leads back to the first page.
2. **Look around.** *Family tree* begins with a person, *Chronicle* with a year. In the tree, press somebody to stand in the middle (*The whole family* shows everybody at once), and open their life: photos, letters and stories, by age. *Events* and *Places* show the same photos by occasion and on a map. *Play it* shows them one after the other. The box at the top goes straight to a name.
3. **Tell what you know.** Open a photo. Under *Stories*, write what you remember and press *Keep this story*. *Correct* or *Add* beside a date, a place or a title changes it. "About 1936" and "summer 1979" are good dates.
4. **Name the faces.** *Faces* shows faces that look alike. Untick what doesn't belong, and choose the name once for all of them. *Skip* when you don't know.
   Somebody who isn't among the guesses: type a few letters of their name and choose them from the list. For somebody new KinFolio first shows names that are almost the same, and asks how they are related. When you don't know that yet, they wait under *To Answer*, "Not linked to the family yet".
5. **Date the photos.** *Date Photos* shows photos without a date, with clues such as how old somebody was. Choose the years at the bottom of the page, or type them.
6. **Say yes or no.** *To Answer* holds KinFolio's guesses. "Perhaps" and "probably" mean that no person has said so yet.
7. **Find something.** *Find* combines people, years, places, events, types and words, all together. *Photos and Papers* is for browsing everything, and has the albums. Tick many photos and press *Tag these* to say the same about all of them. For many different ones, press *Set up* beside "Tag faster with the number keys": each key from 1 to 9 gets a person, place, event, album or date. Go through the photos with the arrow keys and press the number. The `/` key goes to the words box.
8. **Add your own photos.** *Add*: choose a folder, press *What is in it?* and then *Import*. Your folder stays as it is, and photos that are here already are skipped. Afterwards *Still to do* counts what is left, such as photos without a date, and the counts go down as you go.
9. **Do you have a drive of your own?** Now and then, connect both to one PC and press *Merge with another drive* under *Drives*. Then both have everything. If you two said something different, you are asked which is right.

When you are done, press *Quit* at the top before you take the drive out. *Help*, or *Show me around* on the first page, shows a short tour.

# Part 2. For whoever comes after

## 1. If you only want to look
- **On any computer:** open `START HERE.html`, and from there the Viewer. It shows the family tree, the lives, the photos and the stories. It changes nothing.
- **On Windows, to add and correct things too:** open `Start.cmd`.
- **Without either:** the originals are in `archive/originals`, in folders by year. Any computer can open them.

## 2. What to do, and how often
| When | What | How |
|---|---|---|
| Now | Make a second copy, and keep it in another house | *Drives*, Make a copy |
| Every year | Check each copy, all of it | *Drives*, Full check. It reads every file, so for a large archive it takes hours. You can stop it and go on later |
| After adding a lot | Merge the copies | *Drives*, Merge with another drive. Both drives then have everything |
| Every 5 to 8 years | Move to a new drive | Make a copy on the new one. Keep the old one too, as long as it works |
| When somebody moves or dies | Say who has which copy now | *Drives*, on the copy's card |

Drives fail without warning. Three copies in two houses are safe; one copy is not.

**The words on the first page** are yours to write: why this archive exists, and who made it. Press *Write your own words* there. They are kept in the archive, and `START HERE.html` shows them too.

**Who did what** is under *Settings*, Recent changes, *See the full activity log*: everything that was ever done, with an *Undo* where that is possible. It is never shortened.

**Updates** are under *Settings*: for KinFolio, and for the programs of others that it uses. Nothing is fetched until you choose it. `docs/PARTS.md` has more, also for when an address no longer works.

**Damaged or missing files:** connect another copy, then *Drives*, Repair from another copy. The good file is checked before it is put back. The damaged one goes to `archive/set-aside`.

**Two people said different things:** nothing is lost. Both answers stay, marked "to be settled", until someone chooses under *To Answer*.

## 3. What is on the drive
| Folder or file | What it is | Can it be lost? |
|---|---|---|
| `archive/` | **Everything that is the family's.** `READ ME.txt` and `FORMAT.md` in it explain it | **Never** |
| `START HERE.html`, `KinFolio Viewer.html`, `viewer/` | For looking, on any computer. Made from the archive | Yes: KinFolio writes it again by itself, or *Drives*, Write it again |
| `cache/` | The index and small pictures | Yes: it is made again when KinFolio opens |
| `local/`, `logs/` | Settings, parts that wait for a restart and their versions before, and notes about problems. Who you are is kept on each PC, not here | Yes |
| `app/`, `runtime/`, `lib/`, `tools/`, `docs/`, `Start.cmd` | The program, with all it needs | Another copy of the drive has it too. Without `lib/` and `tools/` KinFolio still starts, and offers to get them |
| `IF FOUND, PLEASE RETURN TO.txt` | Whom to give a lost drive back to | Write it again under *Drives* |

By hand, copy the whole folder, and leave out `archive/this-copy.json` if you can: it belongs to one drive only. Don't rename, change or remove anything in `archive/`.

## 4. When KinFolio doesn't start any more
In twenty years Windows may refuse this program. The archive doesn't depend on it.

1. Try `START HERE.html` first. It needs only a browser.
2. The photos are ordinary files. What people said about them is in `archive/facts`: text, one line for each fact, in JSON.
3. `archive/FORMAT.md` says exactly what each line means and how the lines add up to an answer. That page and the files are enough to build a new program.

This is the whole idea in a few lines of Python. It prints every title that people gave. It leaves out undone and settled changes, for which FORMAT.md has the rules:

```python
import json, pathlib
for file in sorted(pathlib.Path("archive/facts").glob("*/*.jsonl")):
    for line in open(file, encoding="utf-8", errors="replace"):
        try:
            fact = json.loads(line)
        except ValueError:      # a damaged line, or one that was cut off
            continue
        if fact["kind"] == "title" and "by" in fact:
            print(fact["about"][:8], fact["value"], "-", fact["by"])
```

The first eight characters are at the end of the original's name, after the `~`.

## 5. For whoever works on the program
Plain Python (its own copy is in `runtime/`), and plain HTML, CSS and JavaScript. There is no build step: change a file, start again.

| Where | What |
|---|---|
| `app/kinfolio/core/` | The archive itself: facts, index, import, faces, copies, merging. It knows nothing of pages |
| `app/kinfolio/web/` | The calls that the pages make, a file for each subject |
| `app/kinfolio/server.py`, `launch.py` | The server, for this PC only, and what `Start.cmd` runs |
| `app/ui/` | The pages |
| `app/viewer/` | The start page, the Viewer and their scripts |
| `lib/`, `tools/` | Pillow, NumPy, OpenCV, HEIC; ExifTool, FFmpeg and the face models. The list is `app/parts.json` |
| `tests/` | Tests with a made-up family |

Read in this order: `docs/PROJECT.md` (what it is for), `docs/FORMAT.md` (how things are stored), `docs/API.md` (the core), `docs/DESIGN.md` (pages and calls), `docs/PARTS.md` (a newer version of what others made), `docs/tools/` (adding or upgrading an AI tool).

**Rules that must not be broken**
1. An original is never changed, renamed or removed.
2. Facts are only added. A correction or a removal is a new line.
3. Each copy writes only in its own folder in `archive/facts`. That is why two copies can always be merged.
4. A tool suggests; a person decides.
5. A new kind of fact is fine: older programs leave it alone. Changing what a kind means needs a new format number.
6. Every write is safe when the drive is pulled out halfway: use `core/safe.py`.

**Kinds of this version's own.** `portrait`, about a person: `{"item": <item ID>, "face": <face ID>}`, the picture that somebody chose for them. `words`, about `a-archive`: the text of the first page. `sibling`, about a person: a brother or sister whose parents nobody knows. `docs/FORMAT.md` has them all.

**The viewer's data** is written by `app/kinfolio/web/viewer.py`. `docs/DESIGN.md`, section 5, has its form. A browser may not read files from a drive by itself, so each data file is a small script.

**Tests,** from the drive's own folder:

```
runtime\python-3.13.17\python.exe -B -m unittest discover -s tests
runtime\python-3.13.17\python.exe -B tests\core\run.py
```

The first line takes several minutes. `tests/test_twelve_points.py` goes through the whole app as a person would, in Edge without a window: start with that one (`-p "test_twelve*.py"`, a minute). They make their own folders and never touch `archive/`. Run both before you trust a change. Try it on a copy of the drive first, never on the only one.

**Mac and Linux.** The core is mostly plain Python. What is only for Windows: the lock in `core/archive.py` (`msvcrt`), long paths in `core/safe.py`, the programs in `tools/` and `lib/`, `launch.py` and `pc.py`.
