# Improving old pictures

**Now:** ready, with classic methods from OpenCV (Apache 2.0): faded colours, light, noise, dust and scratches, sharpness, and black and white. They don't invent anything.

Newer models can do more, such as repairing faces, but they make up detail that was never there. If you use one, say so in the note.
Any program will do: save its result and add it with "Keep a version made elsewhere" (`enhance.keep_file`). It is kept beside the original, which never changes.
To add a step of your own, see `STEPS` and `_apply` in `app/kinfolio/core/enhance.py`.
