# Finding similar scenes

**Now:** ready, with a simple measure of KinFolio's own: where light, colours and edges lie. It finds the same view again. It can't tell that two different
views show the same house, and it sometimes puts unrelated pictures together. So it only offers groups to look at.

**Upgrading.** A model that turns a picture into numbers ("image embedding"), runs offline and may be copied, does this much better. Put it in `tools/models/`, and replace `measure(image)` in
`app/kinfolio/core/scenes.py`: it gets a small picture and returns numbers of length 1. Set `ALIKE` (and `ALIKE_FEW`, for an archive with fewer than 30 pictures) again by looking at examples, and rebuild the index so that all pictures are measured again.
