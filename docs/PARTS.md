# The parts that others made

For the person who looks after KinFolio, or an AI that helps them. KinFolio uses programs and sets of data that others made: NumPy, OpenCV, Pillow, pillow-heif, ExifTool, FFmpeg, two face models, the outlines of the map, Tesseract and Whisper. The last three it can do without. They are on the drive, in `lib/` and `tools/`, and a copy of the drive brings them along. The list is `app/parts.json`.

- **Without them KinFolio starts,** shows its pages and says what is missing. It can't add photos, make small pictures or find faces then. The family's archive never depends on them.
- **Nothing is fetched by itself.** Under *Settings, Updates* you see each part, its version, how large it is and where it comes from. Only then you choose.
- **Only versions on the list are offered.** What arrives must have exactly the size and the checksum (SHA-256) of the list, and must start, before it takes the place of the old one. The version before is kept, with *Back to* beside it.
- **Large ones apart:** *Speech* (1.1 GB) and *Speech, faster* (0.7 GB, only for an NVIDIA graphics card) and *Pictures in words* (6.6 GB) are fetched only with their own *Get it*, never with the others.
- **"Nobody has checked yet"** means that an address or checksum was never tried. KinFolio refuses to fetch it.

## Get or update a part
1. *Settings*, *Updates*, then *Get it* or *Update*. Look at the size and the source, and press *Fetch*.
2. A part that was missing works at once. One that replaces another waits: press *Restart now*.
3. Something is wrong with it: *Back to* the version before, and restart.

## The original files
KinFolio keeps every file as its makers gave it, in `tools/originals/`, one folder for each part. A copy of the drive brings them along. With them a part can be put in again without the internet, also when its maker is gone.

- **Repair:** *Settings*, *Updates*, *Repair* beside the part, and then *Restart now*.
- **Parts that were here before KinFolio kept the files:** *Keep them* beside *Original files* fetches what is missing. A part that isn't needed and isn't on the drive is left out. Once all are there, *Check them* compares each with its checksum, and fetches a damaged one again.
- **A new KinFolio without parts:** copy the folder `tools\originals` into it from another drive. *Get it* then takes everything from there.

When a newer version of a part is fetched, its original takes the place of the older one.

## Parts that come with KinFolio
The makers of ExifTool take an older version away as soon as there is a new one, so its address stops working within weeks. Its file therefore comes with KinFolio, in `app/parts/`, under the name that `address` ends with. *Get it* takes it from there, without internet, and checks it like any other. Changing ExifTool's version means putting the new file there and taking the old one out, besides changing the list. Its licence allows passing it on, and the file holds its source: ExifTool is written in Perl.

Do the same for another part whose old versions disappear, if its licence allows it and the file is under 100 MB, the most GitHub accepts.

## An address doesn't work any more
The file may still be somewhere else: another download page, an older drive, an internet archive. It doesn't matter where it comes from, because the checksum says whether it is the right one.

1. Find the name of the file in `app/parts.json`: the last piece of `address`.
2. Make the folder `local\parts\by-hand` on the drive, and put the file in it under exactly that name. Don't unpack it.
3. *Settings*, *Updates*, *Get it* or *Update*. KinFolio takes that file instead of the internet, and checks it in the same way.

Another drive with KinFolio has the parts too. With KinFolio closed on both, copy its folders `lib` and `tools` over.

## Before a release
`runtime\python-3.13.17\python.exe -B tests\addresses.py` asks every address whether the file is still there, with the right size. It fetches nothing.

## Try a newer version
Do this on a copy of the drive, never on the only one. All commands are for PowerShell, in the drive's own folder.

1. **Read** what changed, on the part's own page (`source` in the list). Look at the licence, and whether it still has a version for Windows, 64-bit, and for the Python in `runtime/` (a name with `cp313` and `win_amd64` belongs to Python 3.13).
2. **Download the file** from that page into a folder of its own, and note the full address.
3. **Compare its checksum** with the one that its makers show. PyPI, GitHub and exiftool.org show a SHA-256. This says what you have:
   ```
   runtime\python-3.13.17\python.exe -B -m kinfolio.parts look "C:\Downloads\the file.whl"
   ```
   It prints `bytes` and `sha256`, and for a .zip or .whl how large it is `unpacked` and what is in it.
4. **Change the entry** in `app/parts.json`: `version`, `address`, `bytes`, `sha256`, `unpacked`, and each other place where the old version is written, such as `rename`, `sizes` and `says`. In `checked_by`, write the date and what you compared. Only then `"checked": true`.
5. **Get it** in KinFolio, and restart. Then run the tests, all of them (`docs/GUIDE.md`, part 2, section 5). For the face models, also look at *Faces* yourself: a new model gives other numbers, so all faces must be searched again.
6. **It fails:** *Back to* the version before, and put the entry back as it was.

NumPy and OpenCV belong together: a new OpenCV may ask for a newer NumPy. Update both in one go; they are tried together.

## What each field means
| Field | Meaning |
|---|---|
| `name`, `title`, `for` | Short name, the name on the page, and what it is for |
| `version`, `checked`, `checked_by` | The version KinFolio was tested with, whether address and checksum were really tried, and how |
| `needed` | `true`: KinFolio says "Not complete" without it |
| `apart` | `true`: large, and not for everybody. It isn't offered together with the others |
| `licence`, `source` | What its makers allow, and their own page |
| `folder` | Where it goes: in `lib` or `tools`, never anywhere else |
| `files` | Each file: `address` (https only), `bytes`, `sha256`, and either `unpack` (a .zip or .whl) or `as` (kept under this name). `take`: only these files from it, and their names here. `rename`: names that change |
| `unpacked` | The most that may come out of it, in bytes. More is refused |
| `owns` | The files and folders that are this part's own. They are replaced as one, and a file outside them is refused |
| `must` | What has to be there for the part to be here |
| `version_in`, `sizes` | How KinFolio sees which version is here: in a name, or by the size of its files |
| `try` | How it is started before it is used: `modules` for Python, `run` with the words that it `says`, `models` or `json` |
| `make` | `outlines`: `app/kinfolio/outlines.py` turns the files into the map. `tesseract`: `app/kinfolio/nsis.py` takes the program out of its installer, without starting it. Else `null` |

## Still to be done
- **Handwriting:** nothing was chosen yet. `docs/tools/` says what to look for.

## How it works inside
`app/kinfolio/parts.py` uses only what is in Python itself. Everything on its way is in `local/parts/`: `fetch`, `work`, `ready`, `before`. `swap.json` is written before the first file moves; when the drive is pulled out halfway, the next start goes on, or goes back. `tests/test_welcome_parts.py` tries what can go wrong, with a made-up part and a server on this PC.
