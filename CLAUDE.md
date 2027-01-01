# KinFolio: instructions for AI helpers

A family archive of photos, videos and documents on one portable drive. **[docs/PROJECT.md](docs/PROJECT.md) is the plan.**
Read it first. If something isn't on that page, it isn't built without the curator's yes.

The project before the clean start of 2026-12-30 is a separate, private one: `C:\GitHub\kinfolio-old`, reference only.
Nothing may depend on it. Bring a piece across only when a step needs it and it fits the plan, together with its tests, and
without any family details.

## The curator
- Knows PowerShell, Windows and Azure; is not a Python developer and is still learning git. Plain English, short.
- Ask one question at a time. Prefer steps in GitHub Desktop and File Explorer. Commands shown are PowerShell.

## Ground rules
1. **Ask before** installing software, deleting or renaming files, or changing the system outside this repository.
2. **Commit only on a yes to a message you have shown.** Never push: the curator does that with GitHub Desktop.
3. **This repository is public. No family data in it, ever,** also not in commit messages: no photos, videos, GEDCOM files, drive registers, real names, addresses, PC or
   account names, NAS names or paths, or credentials. Tests use made-up data. What belongs to one PC goes in `local/`.
4. **Never modify source media.** On the family's NAS, write only inside the KinFolio folder or a test folder the curator
   names, and only when asked for that task. Everything else there is read-only, and only when asked.
5. Work on `main`: no branches or pull requests unless asked. Run the tests before a push.

## How it is made
- `Start.cmd` runs `app/kinfolio/launch.py` with the Python in `runtime/`, which starts `server.py` without a window and
  opens `app/ui/`: plain HTML and JavaScript, no build step, nothing from the internet.
- The page follows the look and the top bar shared by the curator's other apps (Slurp, Lab Configurator, Workstation
  Configurator). Colours come only from `palettes.css`. A state is always a mark and a word.
- **Every push to `main` that changes `app/` is a release** offered to installed copies by `updater.py`. The commit's first
  line is shown there as "what's new", so write it for the curator. An update replaces `app/`, `docs/` and the files in
  `TOP`, and never touches the archive. Anything new the app needs at the top level must be added to its lists.
- A git checkout is never updated by the app.

## Tests
- The app: `runtime\python-3.13.17\python.exe -B -m unittest discover -s tests`
- The core: `runtime\python-3.13.17\python.exe -B tests\core\run.py`
- Before a push that changes `app/`: `runtime\python-3.13.17\python.exe -B tests\addresses.py` (does every part from others still come from its address?)

Both test runs need `lib/` and `tools/` (Settings, parts from others), which are not in Git.
