# KinFolio

The family's photos, videos and documents, with everything known about them, on one portable drive.
The plan is on one page: [docs/PROJECT.md](docs/PROJECT.md).

**Now:** the first version with everything in it. Add photos, films, letters and a family tree (GEDCOM); browse them by person, year,
place and event; name faces, date old photos, tell stories; copy the drive, and merge two drives again. It has been tried with a made-up
family only, so keep your own photos somewhere else too. The guide is [docs/GUIDE.md](docs/GUIDE.md).

## Start
Double-click **Start.cmd**. Nothing to install and no administrator rights: KinFolio brings its own Python and runs on
Windows from the folder or drive it is in. It stops when you close its window.

Your copy belongs in a folder or on a drive of its own: on this page choose **Code**, then **Download ZIP**, and unzip it there.
The first time, choose **Settings**, then get the parts KinFolio uses from others, such as the picture and video tools. They are too large
for this page. After that it needs no internet.

KinFolio tells you when there is a new version and installs it when you choose **Update now**. It never touches the archive.

## Folders
| Folder | What it is |
|---|---|
| `app` | The program: `kinfolio` is the Python code, `ui` the page |
| `runtime` | The Python it runs with |
| `docs` | The plan, the guide and how it is made |
| `lib`, `tools` | Parts from others. KinFolio fetches them; they are not on this page |
| `tests` | Checks for the program |
