# Writing down what is said

**Now:** not on this drive. Text can be typed for any video or sound.

Look for a speech model that runs offline and may be copied; the Whisper family (MIT) and its small Windows programs are known ones. Make it an add-on with the job `speech`:
see `README.md`. It gets `file`, an MP4 or M4A copy or the original, and answers with `text`. `tools/ffmpeg/ffmpeg.exe` can turn that into the sound format a model wants.
Set `seconds_per_item` high enough for an hour of video.
