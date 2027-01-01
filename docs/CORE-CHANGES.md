# What the core got from the three trial apps

The way things are stored is unchanged: an archive of any of the three trial apps opens here, and one of these merges with it. Three kinds of facts are new (`FORMAT.md`): `words`, `sibling` and `portrait`.
The index is version 5 and makes itself again once. Each line: what was wrong, what it does now, who found it (A, B and C are the three trial apps of December 2026, N is new here), and the test in `tests/core/`.
A test without a file name is in `test_repairs.py`.

## Adding files
- `importer.py`: a whole drive (`E:\`) or share gave folders without a name. Now "Drive E", or the name of the share. A, B. `test_a_whole_drive_has_a_name`
- `importer.py`: a folder that is another KinFolio, or has one in it, was added as if its viewing copies and guides were family photos. Now it says: use Merge. B. `test_another_kinfolio_is_not_a_folder_of_photos`
- `importer.py`, `faces.py`, `addons.py`, `copies.py`, `merge.py`: raw errors, with the path on that PC and so the account's name, went into the facts. One helper now, `safe.why`, in place of A's sentences, B's `why` and C's
  `plain_why`. It also knows `\\nas\...`, `C:/...` and `\\?\...`, and paths with spaces. A, B, C. `Reasons`
- `video.py`: a picture from a film belonged to another second than the one noted with it. Faces that an older core found in films keep the wrong second until they are searched again. A, B, C. `Films`
- `jobs.py`: "time left" was wildly off when a new step began, as it counted from the beginning of the job. Each step has its own clock now. N. `TimeLeft`
- `later.py`: Pillow, NumPy, OpenCV and pillow-heif are loaded when first used, so the archive opens without `lib/` and `tools/`; adding files says what is missing before it begins. N. `WithoutParts`

## Faces and scenes
- `faces.py`: one wrong name made "probably" of every face that looks like it. "Probably" now needs two different named faces of that person that agree; with less it is a suggestion, 0.8 at most. This is stricter than B's rule, which
  still trusted people with one or two named faces. After Undo no guess is left. The hints on the naming page follow the same rule. B, N. `test_one_named_face_never_says_probably`, `test_one_wrong_name_and_its_undo`
- `faces.py`: 40,000 faces without a name are compared again only near what changed; `known()` and `guesses()`. A. `test_people.py`. C's `likely()` did the same as `guesses()` and was left out.
- `faces.py`: naming a face after that person was taken off the photo brings them back. C. `test_somebody_who_is_there_by_a_face`
- `faces.py`: a search in more than 32,766 chosen items failed. B, C. `test_many_chosen_items`
- `faces.py`: `not_faces()`, several at once with one undo. C. `test_not_faces`
- `scenes.py`: A's measure (what all pictures have in common is taken off, and in a group everyone is like everyone) with B's `prepare()`, which compares once and keeps the pairs in `cache/scenes.npz`. What is in common is worked out
  again when the archive has grown by a quarter. `waiting()`; and `near()`, which B's dating needs in place of its own reading of the tables. A, B. `test_scenes_are_compared_once`
- `groups.py`: a scene is called "Like <title>". A.

## Many at once
- `bulk.py`: taking off what only you said did nothing, as it counted as "different". Now it is done; somebody else's word is asked about. `plan(by=)`. B, C. `test_taking_away`
- `bulk.py`: somebody who is in a photo by a named face only could not be taken off. The face is then said not to be theirs, too. A, B, C. `test_somebody_who_is_there_by_a_face`
- `bulk.py`: after a wrong date was taken away, a new one was skipped. C. And what the file itself states is asked about before it is changed. A. `test_dates`
- `bulk.py`: `apply(made=...)`: a new event goes with the undo of its tags. A. `items`: how many photos, beside how many answers. B. `test_one_step_and_its_numbers`
- `bulk.py`: `confirm` with `"replace": True` settles. C. `test_confirm_can_settle`
- `groups.py`: an offered group held more than it had counted ("the same people", "place"). A, C. `test_offered_groups_hold_what_they_counted`

## Finding
- `index.py`, `search.py`, `groups.py`: within one date there was no order. Now by folder and name, 2 before 10 (`nth`), the same on every drive. C. `test_the_order_within_a_date`
- `search.py`: a year typed as a word finds what is dated in it. C. `test_a_year_is_a_word_too`
- `index.py`: while a title is to be settled, all its answers are found. A. `test_every_title_is_found_until_it_is_settled`
- `search.py`: `entity`, `entity_count`, `entities(best=)`, `review_total`, `review_first`, `review(sure=, value=)`. C. `test_names_while_typing`, `test_the_review_page`
- `edtf.py`: reads 14/06/1987, 5.6.2009 and "Christmas 1987"; 06/05/1987 is asked about; a day that doesn't exist is named; a message quotes what was typed ("hristmas 1987" before). C, N. "2 to 4 August 2005" in place of the month twice. A. `test_facts.py`, `test_repairs.py`

## Places and family trees
- `places.py`: photos were never offered a place again that had been moved or removed and put back. A, B. A joined place keeps its positions, and `near()` names each place once. A. `test_a_place_that_goes_and_comes_back`
- `gedcom.py`: the file that was brought in is noted (`searched`, key `gedcom`). A, C. `test_which_file_a_tree_came_from`
- `family.py`: somebody can be added by hand, always with a relation, in one step (`add_person`, `relate`, `link_sibling`); `doubles()` finds who is in the family twice, by hand and in a file, or by hand on two drives; `not_the_same`.
  All of it survives a newer family tree, and its undo. N. `ByHand`
- `welcome.py`: the author's words. N. `test_the_authors_words`, `test_the_same_person_on_two_drives`

## Drives
- `merge.py`: "all is well" was said while an original on the other drive was damaged. `two_way` now tells the health of both drives, and says None when nobody looked. Up to 2 GB both are read. N. `test_damage_is_told_on_either_side`
- `merge.py`: right after a merge the two drives had different automatic place notes. Now they are worked out once and given to both. N. `test_places_are_the_same_on_both`
- `index.py`: versions 3 of A and C have other columns, and could have been taken for each other. Now the shape of the tables is part of the version, also when merging. N. `test_an_index_of_another_shape_is_made_again`
- `copies.py`: `repair` tells `new` apart from `repaired`. A, C. `test_new_ones_are_counted_apart`. A photo that never had a viewing copy isn't "missing" one; `program_size()`. A. `test_copies.py`
- `copies.py`: going on with a stopped copy could leave old data of START HERE.html. A. `test_copies.py`, `tests/test_archive_drives.py`
- `copies.py`: a stopped copy could name the wrong owner. The files that say whose drive it is go last. C, in another way. `test_a_stopped_copy_never_names_the_wrong_drive`
- `addons.py`: `compare()` never uses an online tool without being told to. B, C. `Tools`

## START HERE.html (`web/viewer.py`, `app/viewer/`)
- Photos are shown from their viewing copies, and only films, sounds and papers get a small picture; folders are listed once; the files reach the drive together. B's way with A's pages. 20,000 made-up items with files and 3,000 people
  on an internal disk: 57 s before, 16 s now, 12 s when written again. `test_viewer.py`
- It has the author's words, on a first page of their own when there are any; brothers and sisters whose parents aren't known; and "probably" beside a date only when it is that.

## Finding (`search.py`)
- `snippet` is looked for in stories first, then texts, titles and names, and `snippet_in` says which: Photos and papers lists the passages of stories and papers above the pictures. `test_people.py`, `tests/test_find_look.py`.

## Not in the core
The other entries of the three lists are about pages and calls (`web/`, `calls/`), or are kept as they are in A's `web/`. B's `chronicle.py` and `dating.py` stay outside the core: they only read, and `scenes.near()` is all they lacked.

**For adding people (31 December 2026).** `search.near()`: names that are almost the same. `family.Tree.alone()`: those without a family link. `family.links()` (was `_links`), so that a page can make a person, their place and a named face one step. A new kind of fact, `outside`.

## Known
- A film in which faces were found by an older core needs a new search for faces, to get the seconds right.
- Large archives aren't read through at a merge. The answer then says when each drive was last read, or that it never was.
