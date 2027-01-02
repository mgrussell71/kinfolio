# KinFolio on one page

**Status:** the plan since the clean start of 2026-12-30. It replaces the earlier specs and decision records.

## Purpose
One portable drive that holds the family's photos, videos and documents, with everything known about them. It can be
browsed, added to, copied and merged without the internet, for generations.

## Principles
1. Originals are never changed.
2. Everything known about an item stays with it, including who said so and when.
3. Only open formats and free, open-source tools, with copies kept on the drive.
4. The files make sense without KinFolio.
5. Every copy is complete and equal. There is no master.
6. AI helps but is never required. People always overrule it.

## What you do with it
- **Add:** pick a folder and press Import. Exact duplicates are skipped; look-alikes are grouped and all kept.
- **Describe:** people, places, events, dates (also "about 1987") and stories. A person's link to an item says how: in it,
  wrote it, or it is about them. A place can have several names.
- **Describe in groups:** tag many items at once. KinFolio offers groups: same import folder, same day or period, same
  place, same faces, look-alikes, likely same event. You can also pick your own and save it, such as an album. Untick
  what doesn't belong, then apply. A bulk change can be undone in one step, and never replaces a different answer
  without asking.
- **Browse:** choose a person in the family tree and see everything connected to them. Narrow by year, place, event, type
  or words in documents, in any combination.
- **Begin:** a welcome page says, in the author's words, why this exists. A relative chooses who they are, or adds themselves to the
  tree, or just looks, and goes on to the family tree, the chronicle, or adding something. The words belong to the archive.
- **See places on a map** that works without the internet: dots, with the outlines of coasts, countries and states behind them. No streets.
- **Copy:** make another full drive, and record who has it and where.
- **Merge:** connect two drives to one PC, and both end up the same. Disagreements are kept, marked "to be settled".
- **Check:** test a drive's health, and repair it from another copy.

## How AI fits in
- Each AI tool is a small add-on: it is given an item and returns suggestions. Tools can be added or replaced.
- A suggestion records the tool, how sure it is, and when. A person confirms, corrects or rejects it, also in bulk.
- Very sure suggestions show while browsing, marked "probably". Less sure ones wait for review. Handwriting drafts always
  show, marked as drafts, beside the scan.
- Faces and printed text run after each import. Slower jobs run when asked, on a strong PC. Their results are stored, so
  every copy benefits.
- The AI tools, their models and their setup are on the drive, ready to use without the internet. Only tools whose licence
  allows passing them on are chosen. Slower jobs still need a strong PC.
- **Upgrading:** each job has a one-page description of what goes in, what comes out and how to add a newer tool, written
  for a person or an AI. A new tool is first tried on items people have already checked, so old and new can be compared.
  It then adds suggestions; it never changes what a person confirmed. The old tool stays until the new one is accepted.
- Online AI is off unless turned on for one job, after showing what will be sent.

## On every drive
- The originals, viewing copies, any enhanced versions, and all descriptions as plain, documented files.
- A viewer that opens in any browser on any computer, with nothing to install.
- The program for adding, describing, copying and merging. Windows first; the documentation lets others build Mac and
  Linux versions.
- The source code, the free tools and AI models it uses with their setup, and a short guide a person or an AI can work from.
- An "If found, please return to" file. There is no password: easy access matters more.

## The app itself
- It starts from the drive with `Start.cmd`: nothing to install, no administrator rights.
- It looks and works like the curator's other apps: the same top bar, colours, Settings and guided tour.
- Updates come from the app: it shows what is new and installs it when told to. An update never touches the archive, and the
  version before it is kept.
- Code from others (picture and video tools, face models, map outlines) is listed with its version, licence and source. Settings shows
  what is here and what is newer, and fetches a part only when told to and only when its checksum fits. The version before is kept.
  KinFolio starts without them and says what is missing.
- Originals are kept as they are. A lossless TIFF is added only for formats that may become hard to open, such as HEIC.

## Build order
**First version,** in steps that are each tried with real photos:
1. **Add and browse:** photos, videos and documents, from the drive.
2. **People:** family tree (GEDCOM, or RootsMagic with its pictures and papers), faces, browsing by person.
3. **Dates, places and events:** groups and bulk tagging, places from GPS, combined filters.
4. **Documents:** text from print, typed or corrected transcripts, word search, and handwriting drafts, with the model
   chosen by trying a few on about 20 pages.
5. **Copy and check.**

**Second:** merging. The data is stored ready for it from step 1.

**Later:** faces in videos, "same place" and event suggestions from the pictures, enhanced versions.

## Size and people
About 1 to 4 TB of originals. One to three people add content.

## How we work
- This page is the plan. A new feature gets a few lines and the curator's yes.
- Automated tests protect the originals and the descriptions.
- No family photos, names, addresses or other family data in the code project.
