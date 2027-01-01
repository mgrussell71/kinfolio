# Reading printed text (OCR)

**Now:** Tesseract 5.5.6, a free program (Apache 2.0) that works offline, with English. It is one of KinFolio's parts: *Settings*, *Updates* shows whether it is on this drive, and fetches it when it isn't.

- New photos and papers are read by themselves after they were added. Older ones: *Settings*, "Read printed text".
- What it reads is a suggestion, and can be searched. A person's own words always win.
- It reads photos of documents and scanned PDFs. PDFs, Word files and text files with real text in them don't need it.
- **Tried on 31 December 2026, with made-up letters:** clear print was right word for word, also a little crooked and out of focus. Neat letters that look like handwriting came out about two thirds right, so real handwriting needs another tool. Old, stained or faded papers were not tried.

**Another language:** get its `.traineddata` file from github.com/tesseract-ocr/tessdata_best and put it in `tools/tesseract/tessdata/`. KinFolio asks for English (`eng`) only, in `Tesseract.ask` of `app/kinfolio/core/addons.py`.
For a better program, make an add-on with the job `text`: see `README.md`.

**A newer version:** `docs/PARTS.md`. Its makers publish it for Windows only as an installer. KinFolio never starts that: `app/kinfolio/nsis.py` takes the files out of it, so nothing is installed on the PC. A new version may be packed in another way; then it says so, and nothing changes.
