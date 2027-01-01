"""Takes the files out of a Windows installer made with NSIS, without starting it. Standard library only.

    contents(open file or path, most)   {"tesseract.exe": bytes, "tessdata/configs/pdf": bytes, ...}: what it would put in the folder that somebody chooses

Tesseract is only published as such an installer. Starting it would change the PC: this reads it as a file. It understands what that one uses, and refuses the rest:
one packed stream (LZMA), names in Unicode, 32 or 64-bit. The layout is in NSIS's own source: Source/exehead/fileform.h.
"""
import lzma
import struct
from pathlib import Path

MARK = b"\xef\xbe\xad\xdeNullsoftInst"
FOLDER, EXTRACT = 11, 20        # what an installer does: go to a folder, write a file
INSTDIR, OUTDIR = 21, 22        # the folder somebody chooses, and the one it is writing in
ODD = "This installer is made in a way that KinFolio can't read."


def _stream(data: bytes, most: int) -> bytes:
    at = data.find(MARK)
    if at < 4:
        raise ValueError(ODD)
    head, rest = struct.unpack_from("<II", data, at + 16)
    start, end = at + 24, at - 4 + rest
    if end > len(data) or data[start] != 0x5D:
        raise ValueError(ODD)
    size, = struct.unpack_from("<I", data, start + 1)
    if size > 1 << 28:
        raise ValueError(ODD)
    unpacker = lzma.LZMADecompressor(lzma.FORMAT_RAW, filters=[{"id": lzma.FILTER_LZMA1, "dict_size": size, "lc": 3, "lp": 0, "pb": 2}])
    try:
        out = unpacker.decompress(data[start + 5:end], max_length=most + 1)
    except lzma.LZMAError:
        raise ValueError("The installer is damaged.") from None
    if len(out) > most:
        raise ValueError("The installer holds much more than it should.")
    if len(out) < 4 + head or struct.unpack_from("<I", out)[0] != head:
        raise ValueError(ODD)
    return out


def _words(header: bytes, strings: int, end: int, number: int) -> str:
    """One of its texts, with $21 for a variable. Codes 1 to 4 begin something else than letters."""
    at, out = strings + number * 2, []
    while at + 2 <= end:
        code, = struct.unpack_from("<H", header, at)
        at += 2
        if not code:
            return "".join(out)
        if code <= 4:
            value, = struct.unpack_from("<H", header, at)
            at += 2
            out.append(f"${(value & 0x7F) | ((value >> 8) & 0x7F) << 7}$" if code == 3 else chr(value) if code == 4 else "$?$")
        else:
            out.append(chr(code))
    raise ValueError(ODD)


def contents(source, most: int) -> dict[str, bytes]:
    data = source.read() if hasattr(source, "read") else Path(source).read_bytes()
    out = _stream(data, most)
    size, = struct.unpack_from("<I", out)
    header, files = out[4:4 + size], 4 + size
    for wide in (4, 8):         # in a 64-bit installer the places are written with 8 bytes
        blocks = [(int.from_bytes(header[4 + n * (wide + 4):4 + n * (wide + 4) + wide], "little"), int.from_bytes(header[4 + n * (wide + 4) + wide:8 + n * (wide + 4) + wide], "little")) for n in range(8)]
        (entries, count), (strings, _), (after, _) = blocks[2], blocks[3], blocks[4]
        if 0 < entries < strings < after <= size and entries + count * 28 == strings:
            break
    else:
        raise ValueError(ODD)
    found, folder = {}, None
    for n in range(count):
        what, a, b, c, *_ = struct.unpack_from("<7i", header, entries + n * 28)
        if what == FOLDER and b:
            name = _words(header, strings, after, a)
            folder = name.removeprefix(f"${INSTDIR}$").strip("\\") if name.startswith(f"${INSTDIR}$") else (f"{folder}\\{name.removeprefix(f'${OUTDIR}$').strip(chr(92))}" if folder is not None and name.startswith(f"${OUTDIR}$") else None)
        elif what == EXTRACT and folder is not None:
            name = _words(header, strings, after, b)
            if name.startswith(f"${INSTDIR}$"):
                name, base = name.removeprefix(f"${INSTDIR}$").strip("\\"), ""
            else:
                base = folder
            if "$" in name or "$" in base:
                continue        # its own helpers, and what isn't for that folder
            at = files + c
            long, = struct.unpack_from("<I", out, at)
            if c < 0 or long & 0x80000000 or at + 4 + long > len(out):
                raise ValueError(ODD)
            found["/".join(p for p in (base.replace("\\", "/"), name.replace("\\", "/")) if p)] = out[at + 4:at + 4 + long]
    if not found:
        raise ValueError(ODD)
    return found


# ---- Tesseract: what reading needs, without its training tools and manuals ----------------------------------------------------------

def tesseract(raw, target, most: int = 120_000_000) -> None:
    """From a folder with the installer (setup.exe) and the languages (*.traineddata): the program in `target`."""
    files = {n: d for n, d in contents(raw / "setup.exe", most).items() if n == "tesseract.exe" or ("/" not in n and n.endswith(".dll")) or n.startswith(("tessdata/configs/", "tessdata/tessconfigs/", "doc/")) or n == "tessdata/pdf.ttf"}
    for name, data in files.items():
        if ":" in name or any(p in ("", ".", "..") for p in name.split("/")):
            raise ValueError(ODD)
        path = target.joinpath(*name.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    languages = sorted(raw.glob("*.traineddata"))
    if "tesseract.exe" not in files or not languages:
        raise ValueError("Tesseract isn't complete.")
    for language in languages:
        (target / "tessdata").mkdir(exist_ok=True)
        (target / "tessdata" / language.name).write_bytes(language.read_bytes())
