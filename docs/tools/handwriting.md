# Reading handwriting

**Now:** not on this drive. Typing a letter's text by hand always works.

Reading old handwriting needs a trained model, and these improve every year. Look for one that runs offline on an ordinary PC, has a licence that lets you copy it, and
reads whole pages. Models that see pictures and answer in text (often called vision-language models) usually do better on family letters than those for single lines.

**The first to try** is the one that describes pictures, Qwen3.5 in `tools/vision` (see `describe.md`): it can read too. On three made-up pages in neat fonts it made no mistake, and kept wrong spelling as it was. It hasn't been tried on real
letters, so KinFolio doesn't use it for them yet.

Make it an add-on with the job `handwriting`: see `README.md`. Everything it says is marked as a draft beside the scan, never more than 0.89 sure, until a person has checked it.
Try it first on five letters that someone has typed out: `addons.compare` shows how much was right.
