# Describing pictures in words

**Now:** Qwen3.5 9B, a free model (Apache-2.0), with the free program llama.cpp (MIT). It works offline. It is one of KinFolio's parts: *Settings*, *Updates*, *Pictures in words*, a download of 6.6 GB that takes about 13 GB on the drive, because the
original files are kept too. Without it, words find names, places, events, titles, stories and texts, but not "a dog on a beach" when nobody wrote that down.

- **All photos:** *Settings*, "Describe pictures in words", *Do them now*. You can stop and go on later. **One of them:** open it, then *Describe this picture*.
- What it writes stands under *Seen in it*. It can be searched at once, and waits under *To answer* as a suggestion. It doesn't count in the number beside *To answer*, because nobody has to check thousands of them. A person's own words always win.
- It says what can be seen. It doesn't know who somebody is, and it can be wrong: about how many people there are, or what somebody is doing.
- It is never started by itself after photos are added.

**How long it takes:** with a graphics card with 12 GB of memory, 1 to 2 seconds for a photo, after about a minute for the first one. It should work with cards of any maker that know Vulkan; it was tried with one of NVIDIA's, and needs no files of NVIDIA. What has no room on the card is done by
the processor. Without a card, a PC with 12 cores took about half a minute for a photo. Close games first. The results are in the archive, so one fast PC can do it for everybody.

**Tried on 1 January 2027** on ten real photos, beside Gemma 4 12B: Qwen made mistakes in one photo, Gemma in four. Gemma miscounted groups of people, and took one thing for another.

**To change the question or the size of the picture:** `QUESTION` and `SIDE` in `app/kinfolio/core/vision.py`. Ask it to say what is visible, and not to guess names, places or dates.

**A newer or better one:** `docs/PARTS.md` says how to change a part. Any model that llama.cpp can show pictures to will do: its `.gguf` file, and the one that begins with `mmproj`. Or make an add-on with the job `describe`: see `README.md`. It may
answer with `describe` (a sentence or two, used for searching) and `title` (a few words).
