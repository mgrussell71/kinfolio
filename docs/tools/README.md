# Adding or upgrading an AI tool

For a person, or an AI that helps one. The programs that KinFolio itself uses, such as FFmpeg, are in `docs/PARTS.md`. KinFolio works without these tools. Each does one job and only makes suggestions.

1. Make a folder `tools/addons/<name>/` on the drive. Put the program, its model files and its licence in it. It must run from there, without installing.
2. Add `addon.json`:

```json
{"name": "example-reader", "version": "1", "job": "handwriting", "command": ["{python}", "run.py"], "licence": "MIT", "seconds_per_item": 600}
```

- `job`: `text` (printed), `handwriting`, `describe` or `speech`.
- `command`: `{python}` is KinFolio's own Python (a program that uses NumPy, OpenCV or Pillow from `lib/` says `import kinfolio` first); the name of a file in the folder, such as `reader.exe`, is found there. The program starts in its own folder.
- `online`: `true` when it sends anything over the internet. KinFolio then asks each time, and shows what would be sent.

3. The program is started once. For each item it gets one line of JSON, and answers with one line:

```json
{"id": "d6a5...", "type": "photo", "name": "letter.jpg", "pictures": ["C:\\Temp\\1.jpg"], "file": null}
{"id": "d6a5...", "suggestions": [{"kind": "text", "value": "Dear Clementine", "sure": 0.62}]}
```

- `pictures`: JPEG copies, one for each page. `file`: a copy of a video or sound. They are removed afterwards.
- `kind`: `text`; for `describe`, `describe` or `title`. `sure`: 0 to 1. Nothing found: `"suggestions": []`. It went wrong: `"problem": "why"`.
- Print nothing else, and flush after each line. End when the input ends.

A complete `run.py`:

```python
import json, sys

def read(pictures):
    return "", 0.0                      # call your model here: the text, and how sure it is

for line in sys.stdin:
    ask = json.loads(line)
    text, sure = read(ask["pictures"])
    print(json.dumps({"id": ask["id"], "suggestions": [{"kind": "text", "value": text, "sure": sure}] if text else []}), flush=True)
```

4. Settings now shows it as ready.

**Upgrading.** Put the new version in a folder beside the old one, with another `name`. Compare them first, in Settings or with `addons.compare(None, a, "handwriting", "new-name")`: it tries it on items that
people have checked, and stores nothing. Keep the better one and remove the other folder. The new one then does all items again; what people wrote stays.

A mistake in `addon.json` shows in Settings as "can't be used", with the reason.
