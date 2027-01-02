"""Documents: the text that is already in them, and a small picture of the first page.

Text comes from plain text, Markdown, CSV, HTML, RTF, Word (.docx), OpenDocument and PDF files that hold real text. A scanned page
has no text: that is work for a person or for a text-reading tool (see addons). KinFolio has no PDF drawing tool; browsers show
PDFs themselves, and the small picture is the scan inside the PDF or else a card with the first words.
"""
from __future__ import annotations

import html
import io
import re
import zipfile
import zlib
from pathlib import Path

from kinfolio.core import picture, safe
from kinfolio.core.later import Image, ImageDraw, ImageFont

PLAIN = {".txt", ".md", ".csv", ".log", ".ged", ".gedcom", ".vcf", ".srt"}
DOCUMENTS = PLAIN | {".pdf", ".rtf", ".html", ".htm", ".docx", ".odt", ".doc", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp", ".eml", ".wps", ".wpd", ".pages", ".rmtree"}
MOST = 2_000_000  # letters of text kept from one document


def decode(data: bytes) -> str:
    for mark, name in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(mark):
            return data.decode(name, "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def text(path) -> tuple[str, int]:
    """(the text inside, number of pages or 0 when that isn't known). No text is not an error."""
    path = Path(path)
    suffix = path.suffix.lower()
    with open(safe.long(path), "rb") as file:
        data = file.read(300 * 1024 * 1024)
    try:
        if suffix in (".ged", ".gedcom", ".rmtree"):
            return "", 0
        if suffix in PLAIN:
            return decode(data)[:MOST], 0
        if suffix in (".html", ".htm"):
            return _tags(decode(data)), 0
        if suffix == ".rtf":
            return _rtf(data.decode("cp1252", "replace")), 0
        if suffix in (".docx", ".odt"):
            with zipfile.ZipFile(io.BytesIO(data)) as box:
                name = "word/document.xml" if suffix == ".docx" else "content.xml"
                if box.getinfo(name).file_size > 200 * 1024 * 1024:
                    return "", 0
                inside = box.read(name).decode("utf-8", "replace")
            inside = re.sub(r"<(?:w:tab|text:tab)[^>]*/>", "\t", re.sub(r"</(?:w:p|text:p|text:h)>|<w:br[^>]*/>|<text:line-break/>", "\n", inside))
            return html.unescape(re.sub(r"<[^<>]+>", "", inside)).strip()[:MOST], 0
        if suffix == ".pdf":
            return Pdf(data).text()
    except Exception:  # noqa: BLE001  a damaged document can fail in any way. It is kept, without its text
        pass
    return "", 0


def _without(page: str) -> str:
    """The page without its scripts, styles and head. One pass, so that a damaged page can't take forever."""
    out, at, ends = [], 0, {}
    for m in re.finditer(r"(?i)<(script|style|head)\b", page):
        if m.start() < at:
            continue
        name = m[1].lower()
        if ends.get(name, 0) <= m.end():
            found = re.compile(f"(?i)</{name}>").search(page, m.end())
            ends[name] = found.end() if found else len(page) + 1
        if ends[name] > len(page):
            continue
        out += [page[at:m.start()], " "]
        at = ends[name]
    return "".join(out) + page[at:]


def _tags(page: str) -> str:
    page = _without(page)
    page = re.sub(r"(?i)<(br|/p|/div|/h\d|/li|/tr)\b[^<>]*>", "\n", page)
    page = re.sub(r"[ \t]*\n[ \t]*", "\n", re.sub(r"[ \t]+", " ", html.unescape(re.sub(r"<[^<>]+>", "", page))))
    return re.sub(r"\n{3,}", "\n\n", page).strip()[:MOST]


def _rtf(source: str) -> str:
    out, stack, skip, i = [], [], False, 0
    skipped = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "generator", "themedata", "listtable", "rsidtbl"}
    for m in re.finditer(r"\\'([0-9a-fA-F]{2})|\\u(-?\d+) ?\??|\\([a-z]+)(-?\d+)? ?|\\([^a-z])|([{}])|([^\\{}\r\n]+)", source):
        hexa, uni, word, _, sign, brace, plain = m.groups()
        if brace == "{":
            stack.append(skip)
        elif brace == "}":
            skip = stack.pop() if stack else False
        elif word in skipped or sign == "*":
            skip = True
        elif skip:
            continue
        elif hexa:
            out.append(bytes([int(hexa, 16)]).decode("cp1252", "replace"))
        elif uni:
            out.append(chr(int(uni) % 65536))
        elif word in ("par", "line", "sect", "page"):
            out.append("\n")
        elif word == "tab":
            out.append("\t")
        elif sign in ("{", "}", "\\"):
            out.append(sign)
        elif sign == "~":
            out.append(" ")
        elif plain:
            out.append(plain)
    return "".join(out).strip()[:MOST]


# ---- PDF: just enough to get the words and the scans out ------------------------------------------------------------------

class Pdf:
    """Reads the objects of a PDF. Not every PDF can be read: a locked one, or odd lettering, gives no text rather than wrong text."""

    def __init__(self, data: bytes):
        self.data, self.objects, self.maps, ahead = data, {}, {}, {}
        self.locked = b"/Encrypt" in data

        def after(word: bytes, start: int) -> int:  # the objects come in order, so what was found for the last one often still holds
            asked, found = ahead.get(word, (-1, -1))
            if not (0 <= asked <= start and (found < 0 or found >= start)):
                found = data.find(word, start)
                ahead[word] = start, found
            return found
        for m in re.finditer(rb"(?<!\d)(\d+)\s+(\d+)\s+obj\b", data):
            end = after(b"endobj", m.end())
            stream = after(b"stream", m.end())
            if 0 <= stream < end or end < 0 <= stream:
                end = data.find(b"endobj", max(data.find(b"endstream", stream), stream))
            self.objects[int(m[1])] = data[m.end():end if end > 0 else len(data)]
        for body in list(self.objects.values()):
            if b"/ObjStm" in body[:400]:
                inside, count, first = self.stream(body), self.number(body, b"N"), self.number(body, b"First")
                if inside and count and first:
                    heads = [int(x) for x in inside[:first].split()[:count * 2]]
                    starts = heads[1::2] + [len(inside) - first]
                    for i, number in enumerate(heads[::2]):
                        self.objects.setdefault(number, inside[first + starts[i]:first + starts[i + 1]])

    @staticmethod
    def number(body: bytes, key: bytes) -> int:
        m = re.search(rb"/" + key + rb"\s+(\d+)", body)
        return int(m[1]) if m else 0

    def stream(self, body: bytes) -> bytes:
        start = body.find(b"stream")
        if start < 0:
            return b""
        start += 8 if body[start + 6:start + 8] == b"\r\n" else 7
        raw = body[start:body.rfind(b"endstream")]
        head = body[:start]
        if b"/FlateDecode" in head or b"/Fl " in head:
            try:
                raw = zlib.decompressobj().decompress(raw, 64 * 1024 * 1024)
            except zlib.error:
                return b""
        elif b"/Filter" in head:
            return b""
        return raw

    def _refs(self, body: bytes, key: bytes) -> list[int]:
        m = re.search(rb"/" + key + rb"\s*(\[[^\]]*\]|\d+\s+\d+\s+R)", body)
        if not m:
            return []
        found = [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", m[1])]
        if len(found) == 1 and not m[1].startswith(b"[") and self.objects.get(found[0], b"").lstrip().startswith(b"["):
            return [int(x) for x in re.findall(rb"(\d+)\s+\d+\s+R", self.objects[found[0]])]
        return found

    def pages(self) -> list[bytes]:
        roots = [b for b in self.objects.values() if re.search(rb"/Type\s*/Pages\b", b[:2000]) and b"/Parent" not in b]
        found, seen = [], set()

        def walk(number: int):
            if number in seen or len(found) > 5000:
                return
            seen.add(number)
            body = self.objects.get(number, b"")
            if re.search(rb"/Type\s*/Pages\b", body):
                for kid in self._refs(body, b"Kids"):
                    walk(kid)
            elif body:
                found.append(body)
        for body in roots[-1:]:
            for kid in self._refs(body, b"Kids"):
                walk(kid)
        return found or [b for b in self.objects.values() if re.search(rb"/Type\s*/Page\b(?!s)", b[:3000])]

    def _dict(self, body: bytes, key: bytes) -> bytes:
        """The dictionary under a key, written in place or elsewhere."""
        m = re.search(rb"/" + key + rb"\s*(?:(\d+)\s+\d+\s+R|<<)", body)
        if not m:
            return b""
        if m[1]:
            return self.objects.get(int(m[1]), b"")
        depth, i = 1, m.end()
        while depth and i < len(body):
            if body[i:i + 2] in (b"<<", b">>"):
                depth += 1 if body[i:i + 2] == b"<<" else -1
                i += 2
            else:
                i += 1
        return body[m.end():i]

    def _fonts(self, page: bytes) -> dict:
        resources = self._dict(page, b"Resources")
        parent = self._refs(page, b"Parent")
        if not resources and parent:
            resources = self._dict(self.objects.get(parent[0], b""), b"Resources")
        found = {}
        for name, number in re.findall(rb"/([^\s/<>\[\]()]+)\s+(\d+)\s+\d+\s+R", self._dict(resources, b"Font")):
            font = self.objects.get(int(number), b"")
            to = self._refs(font, b"ToUnicode")
            if to and to[0] not in self.maps:
                self.maps[to[0]] = self._map(self.stream(self.objects.get(to[0], b"")))
            found[name] = (self.maps[to[0]] if to else None, b"/Type0" in font)
        return found

    @staticmethod
    def _map(cmap: bytes) -> dict[int, str]:
        def say(h):
            return bytes.fromhex(h.decode()).decode("utf-16-be", "replace")
        table: dict[int, str] = {}
        for part in re.findall(rb"beginbfchar(.*?)endbfchar", cmap, re.S):
            for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", part):
                table[int(a, 16)] = say(b)
        for part in re.findall(rb"beginbfrange(.*?)endbfrange", cmap, re.S):
            for a, b, c, many in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]+)>|\[(.*?)\])", part, re.S):
                low, high = int(a, 16), min(int(b, 16), int(a, 16) + 65535)
                if c:
                    base = say(c)
                    for i in range(high - low + 1):
                        table[low + i] = base[:-1] + chr(min(ord(base[-1]) + i, 0x10FFFF)) if base else ""
                else:
                    for i, h in enumerate(re.findall(rb"<([0-9A-Fa-f]+)>", many)):
                        table[low + i] = say(h)
        return table

    _token = re.compile(rb"\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s/<>\[\]()]+|[-+]?\d*\.?\d+|[A-Za-z'\"*]+", re.S)

    def _page_text(self, page: bytes) -> str:
        fonts, font, out, stack = self._fonts(page), (None, False), [], []
        content = b"\n".join(self.stream(self.objects.get(n, b"")) for n in self._refs(page, b"Contents"))
        size, last_y = 1.0, None

        def say(token: bytes) -> str:
            table, wide = font
            if token[:1] == b"<":
                digits = re.sub(rb"\s", b"", token[1:-1])
                raw = bytes.fromhex((digits + b"0" * (len(digits) % 2)).decode())
            else:
                raw = re.sub(rb"\\([0-7]{1,3}|\r\n|.)", lambda m: bytes([int(m[1], 8) & 255]) if m[1][:1].isdigit() else
                             {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"", b"f": b"", b"\n": b"", b"\r\n": b""}.get(m[1], m[1]), token[1:-1], flags=re.S)
            if wide:
                return "".join((table or {}).get(int.from_bytes(raw[i:i + 2], "big"), "") for i in range(0, len(raw), 2))
            return "".join(table.get(b, "") for b in raw) if table else raw.decode("cp1252", "replace")

        for m in self._token.finditer(content):
            t = m[0]
            if t[:1] in b"(<[]/+-.0123456789":
                stack.append(t)
                continue
            numbers = [float(x) for x in stack if x[:1] in b"+-.0123456789"]
            if t == b"Tf" and len(stack) >= 2:
                font, size = fonts.get(stack[-2][1:], (None, False)), abs(numbers[-1]) or 1.0 if numbers else 1.0
            elif t in (b"Tj", b"'", b'"') and stack:
                if t != b"Tj":
                    out.append("\n")
                out.append(say(stack[-1]) if stack[-1][:1] in b"(<" else "")
            elif t == b"TJ":
                for x in stack:
                    if x[:1] in b"(<":
                        out.append(say(x))
                    elif x[:1] not in b"[]/" and float(x) < -180:
                        out.append(" ")
            elif t in (b"Td", b"TD") and len(numbers) >= 2:
                out.append("\n" if abs(numbers[-1]) > 0.1 else " ")
            elif t == b"T*":
                out.append("\n")
            elif t == b"Tm" and len(numbers) >= 6:
                out.append("\n" if last_y is None or abs(numbers[-1] - last_y) > 1 else " ")
                last_y = numbers[-1]
            stack.clear()
        lines = [re.sub(r"[ \t]+", " ", s).strip() for s in "".join(out).splitlines()]
        return "\n".join(s for s in lines if s)

    def text(self) -> tuple[str, int]:
        pages = self.pages()
        if self.locked:
            return "", len(pages)
        said = "\n\n".join(filter(None, (self._page_text(p) for p in pages)))[:MOST]
        letters = sum(c.isalnum() or c.isspace() for c in said)
        return (said if said and letters > 0.6 * len(said) else ""), len(pages)

    def scans(self) -> list[bytes]:
        """The JPEG pictures inside, largest first: in a scanned PDF these are its pages."""
        found = []
        for body in self.objects.values():
            head = body[:max(0, body.find(b"stream"))]
            if b"/DCTDecode" in head and b"/Image" in head and b"/FlateDecode" not in head:
                start = body.find(b"\xff\xd8", len(head))
                if start > 0:
                    found.append((self.number(head, b"Width") * self.number(head, b"Height"), body[start:body.rfind(b"endstream")]))
        return [d for _, d in sorted(found, key=lambda x: -x[0])]


def cover(path, size: int = picture.THUMB) -> bytes:
    """A small picture of a document: its scanned first page, or a white card with its first words."""
    path = Path(path)
    if path.suffix.lower() == ".pdf":
        with open(safe.long(path), "rb") as file:
            pdf = Pdf(file.read(300 * 1024 * 1024))
        if not pdf.text()[0]:
            for scan in pdf.scans()[:1]:
                try:
                    return picture.jpeg(picture.flat(Image.open(io.BytesIO(scan))), size, 80)
                except OSError:
                    break
    words = text(path)[0] or path.stem.rsplit("~", 1)[0]
    card = Image.new("RGB", (size * 3 // 4, size), "white")
    draw, font, y = ImageDraw.Draw(card), ImageFont.load_default(12), 14
    draw.rectangle([0, 0, card.width - 1, card.height - 1], outline=(170, 170, 170))
    for line in words[:900].splitlines():
        while line and y < size - 40:
            cut = len(line)
            while cut > 1 and draw.textlength(line[:cut], font) > card.width - 28:
                cut = line.rfind(" ", 0, cut) if " " in line[:cut - 1] and line.rfind(" ", 0, cut) > 0 else cut - 1
            draw.text((14, y), line[:cut], font=font, fill=(40, 40, 40))
            line, y = line[cut:].lstrip(), y + 16
    draw.text((14, size - 24), path.suffix[1:].upper(), font=font, fill=(90, 90, 90))
    return picture.jpeg(card, size, 85)
