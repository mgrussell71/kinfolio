# Finding and comparing faces

**Now:** ready. YuNet (MIT) finds faces, SFace (Apache 2.0) turns each into 128 numbers. Both are in `tools/models/` and run on this PC.

A name is suggested from 0.40 alike, and shown as "probably" from 0.55, when the next person is at least 0.10 behind and two different named faces of that person agree. With one named face it stays a suggestion, so one wrong name doesn't spread. Below 0.40 nothing is suggested; the page for naming still shows such a guess, with a low number. These limits are at the top of `app/kinfolio/core/faces.py`.
Children, side views and very small or faded faces are often missed or mixed up. A box can always be drawn by hand.

**Upgrading.** Write a class with a `name` (such as `faces/newmodel-1`), `find(rgb)` and `numbers(rgb, face)`, like `OpenCVModel` in that file, and give it to `faces.search(job, a, model=NewModel)`.
All photos are then looked at again. Numbers of different models are never compared with each other, and confirmed names stay with their faces.
Try it on a copy of the archive first: the new limits have to be found by looking at pairs that people have confirmed.
