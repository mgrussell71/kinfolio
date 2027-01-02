"""The page: one set of colours, all readable (WCAG AA), four text sizes, and every id the scripts use exists."""
import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "app" / "ui"
CSS, STYLE, THEME = ((UI / name).read_text("utf-8") for name in ("palettes.css", "style.css", "theme.js"))
STYLE += "".join((UI / name).read_text("utf-8") for name in ("look.css", "pages.css", "home.css", "time.css", "find.css"))
VIEWER = UI.parent / "viewer"


def light(colour):
    parts = [int(colour[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    r, g, b = (x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


class Look(unittest.TestCase):
    def test_links_name_a_page(self):
        """link(text, page, [its parts]): with "settings/parts" as the page, it would lead to the front page."""
        for path in UI.glob("*.js"):
            self.assertEqual(re.findall(r"\blink\('[^']*', '[^']*/[^']*'", path.read_text("utf-8")), [], path.name)

    def test_colours_only_from_the_palettes(self):
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}(?=[;\s,)])", STYLE), [])
        for used in set(re.findall(r"var\(--([a-z-]+)\)", STYLE)):
            self.assertRegex(STYLE + CSS, rf"--{used}\s*:", used)
        self.assertEqual(re.findall(r"(?<!-)\b(?:color|background|fill|stroke|border-color): (?:white|black|red|green|blue|gr[ae]y)", STYLE), [])

    def test_four_text_sizes(self):
        body = "\n".join(line for line in STYLE.splitlines() if not line.startswith(".pv"))
        self.assertEqual(re.findall(r"font(?:-size)?: (?:\d+ )?[\d.]+px", body), [])

    def test_every_palette_is_offered_complete_and_readable(self):
        names = re.findall(r"--([a-z-]+): light-dark\(var\(--l-\1\), var\(--d-\1\)\)", STYLE)
        self.assertEqual(len(names), 17)
        layers = ("rail", "side", "page", "panel", "raise", "sel", "hover")
        pairs = [(f, b, 4.5) for b in layers for f in ("text", "muted", "ok", "warn", "bad", "change")]
        pairs += [(f, "change-soft", 4.5) for f in ("text", "muted", "ok", "change")]
        pairs += [("edge", b, 3) for b in layers[:5]] + [("on-change", "change", 4.5)]
        for mode in ("light", "dark"):
            offered = re.findall(r"'([a-z]+)'", re.search(rf"{mode}: \[([^\]]*)\]", THEME)[1])
            rules = re.findall(rf"\[data-{mode}=([a-z]+)\] \{{([^}}]*)\}}", CSS)
            self.assertEqual([name for name, _ in rules], offered)
            for name, rule in rules:
                colours = dict(re.findall(rf"--{mode[0]}-([a-z-]+): #([0-9a-f]{{6}});", rule))
                for front, back, least in pairs:
                    a, b = sorted((light(colours[front]), light(colours[back])), reverse=True)
                    self.assertGreaterEqual((a + 0.05) / (b + 0.05), least, f"{mode} {name}: {front} on {back}")

    def test_the_page_never_uses_style_in_its_text(self):
        for file in [*UI.glob("*.js"), UI / "index.html"]:
            self.assertNotRegex(file.read_text("utf-8"), r"[ {]style: ['\"`]|<[^>]* style=|innerHTML|setAttribute\('style'", f"{file.name}: the server's rules forbid it; use e.style.x and el()")

    def test_start_here_has_the_same_colours_and_sizes_and_needs_nothing(self):
        css, page, script = ((VIEWER / n).read_text("utf-8") for n in ("viewer.css", "view.html", "viewer.js"))
        start = (VIEWER / "start.html").read_text("utf-8") + (VIEWER / "start.js").read_text("utf-8")
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}(?=[;\s,)])", css), [])
        self.assertEqual(re.findall(r"font(?:-size)?: (?:\d+ )?[\d.]+px", css), [])
        for used in set(re.findall(r"var\(--([a-z-]+)", css)):
            self.assertRegex(css + CSS, rf"--{used}\s*:", used)
        self.assertEqual(sorted(re.findall(r"--([a-z-]+): var\(--l-\1\)", css)), sorted(re.findall(r"--([a-z-]+): var\(--d-\1\)", css)))
        self.assertNotRegex(page + script + start, r"innerHTML|https?://(?!www\.w3\.org/2000/svg)|fetch\(|XMLHttp")
        self.assertIn("<noscript>", page)

    def test_every_id_exists_and_nothing_from_outside(self):
        page = (UI / "index.html").read_text("utf-8")
        scripts = "".join(file.read_text("utf-8") for file in UI.glob("*.js"))
        made = set(re.findall(r'id="([A-Za-z-]+)"', page)) | set(re.findall(r"id: '([A-Za-z-]+)'", scripts))
        self.assertEqual(set(re.findall(r"\$\('([A-Za-z-]+)'\)", scripts)) - made, set())
        self.assertNotRegex(page, r"(?:src|href)=\"(?:https?:)?//")


if __name__ == "__main__":
    unittest.main()
