# Writing down what is said

**Now:** Whisper large-v2, a free model (MIT) from OpenAI, with the free program whisper.cpp 1.9.6 (MIT). It works offline, and expects English. It is one of KinFolio's parts: *Settings*, *Updates*, *Speech*, 1.1 GB.

- **All videos and recordings:** *Settings*, "Write down what is said", *Do them now*. **One of them:** open it, then *What is said*, *Write down what is said*.
- What it writes is a suggestion, and can be searched. A person's own words always win. **Check the names:** it often writes another name that sounds alike.
- It is never started by itself after photos and videos are added, because it can take long.

**How long it takes:** on an ordinary processor, roughly as long as the video itself or longer. With an NVIDIA graphics card, about 7 seconds for a minute of talk: get *Speech, faster* too, 0.7 GB. KinFolio uses the card when there is
one, and the processor when there isn't, or when the card has no room. Three of the files in that part are NVIDIA's own: free, and they may be passed on with an application, but they are not open source. Nothing depends on them.

**Tried on 1 January 2027:** made-up family talk by computer voices, and a few short clips of an early digital camera.

- Clear speech: about 2 words in 100 were wrong. With some noise 3, with quiet voices 5, with long gaps between the sentences 8. With a lot of noise it left out whole sentences.
- **In silence, wind and music, Whisper writes sentences that nobody said,** such as "Thank you." So a second small model, Silero, first finds the parts with speech. With it, nothing was written where nobody spoke; within unclear speech it can still guess wrong. Keep that when you change something: `Whisper` in `app/kinfolio/core/addons.py`.
- The smaller Whisper large-v3-turbo was twice as fast, and somewhat less good with quiet voices and gaps.

**Another language:** change `"-l", "en"` in `Whisper.ask` to that language, or to `auto`.

**A newer or better one:** `docs/PARTS.md` says how to change a part. Or make an add-on with the job `speech`: see `README.md`. It gets `file`, an MP4 or M4A copy or the original, and answers with `text`. `tools/ffmpeg/ffmpeg.exe` can
turn that into the sound format a model wants. Set `seconds_per_item` high enough for an hour of video. Compare both on videos whose text people have checked, in Settings.
