"""Dates that may be uncertain, written as EDTF: 1987, 1987-06, 1987-06-14, 1987~, 1987?, 198X, 1987-06/1987-08, 1987-21.

span() gives the first and last day a date can mean, which is what filters and sorting use. words() says it in English.
read() turns what a person types ("about 1987", "summer 1990", "14 June 1987") into EDTF.
"""
import calendar
import re
from datetime import datetime
from functools import lru_cache

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
SEASONS = {21: "spring", 22: "summer", 23: "autumn", 24: "winter"}
SEASON_MONTHS = {21: (3, 5), 22: (6, 8), 23: (9, 11), 24: (12, 2)}
_ONE = re.compile(r"^(\d{4}|\d{3}X|\d{2}XX)(?:-(\d{2}))?(?:-(\d{2}))?(?:T(\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)?([~?%]?)", re.ASCII)
FIRST, LAST = 0, 99991231


def _one(text: str) -> tuple[int, int, int]:
    """(first day, last day, sort number with the time) as 19870614 and 19870614103000."""
    found = _ONE.fullmatch(text)
    if not found:
        raise ValueError(f"{text!r} is not a date KinFolio understands")
    year, month, day, hour, minute, second, _ = found.groups()
    if "X" in year:
        if month:
            raise ValueError(f"{text!r} is not a date KinFolio understands")
        low, high = int(year.replace("X", "0")), int(year.replace("X", "9"))
        return low * 10000 + 101, high * 10000 + 1231, (low * 10000 + 101) * 10**6
    y, m = int(year), int(month or 0)
    if not y:
        raise ValueError(f"{text!r}: there was no year 0")
    if m in SEASONS and not day:
        a, b = SEASON_MONTHS[m]
        end = y + (b < a)
        return y * 10000 + a * 100 + 1, end * 10000 + b * 100 + calendar.monthrange(max(end, 1), b)[1], (y * 10000 + a * 100 + 1) * 10**6
    if month and not 1 <= m <= 12:
        raise ValueError(f"{text!r} has no such month")
    if day and not 1 <= int(day) <= calendar.monthrange(max(y, 1), m)[1]:
        raise ValueError(f"There is no {int(day)} {MONTHS[m - 1]} {y}.")
    first = y * 10000 + (m or 1) * 100 + int(day or 1)
    last = y * 10000 + (m or 12) * 100 + int(day or calendar.monthrange(max(y, 1), m or 12)[1])
    clock = int(hour or 0) * 10000 + int(minute or 0) * 100 + int(second or 0)
    if hour and (int(hour) > 23 or int(minute) > 59 or int(second or 0) > 59):
        raise ValueError(f"{text!r} has no such time")
    return first, last, first * 10**6 + clock


@lru_cache(20_000)
def span(text: str) -> tuple[int, int, int]:
    """(first day, last day, sort number). An open end ("../1950", "1950/..") reaches to the start or end of time."""
    if not isinstance(text, str):
        raise ValueError(f"{text!r} is not a date KinFolio understands")
    if "/" not in text:
        return _one(text)
    a, _, b = text.partition("/")
    if a in ("", "..") and b in ("", ".."):
        raise ValueError(f"{text!r} is not a date KinFolio understands")
    if a in ("", ".."):
        low, high, _ = _one(b)
        return FIRST, high, high * 10**6
    low, high, sort = _one(a)
    if b in ("", ".."):
        return low, LAST, sort
    end = _one(b)[1]
    if end < low:
        raise ValueError("The end is before the start")
    return low, end, sort


def valid(text) -> bool:
    try:
        span(text)
        return True
    except (ValueError, TypeError):
        return False


def year(text: str | None) -> int | None:
    """The year to show it under, or None."""
    try:
        first, last, _ = span(text)
    except (ValueError, TypeError):
        return None
    return (last if first == FIRST else first) // 10000


def _say(text: str) -> str:
    year, month, day, hour, minute, _, mark = _ONE.fullmatch(text).groups()
    if year.endswith("XX"):
        said = f"the {year[:2]}00s"
    elif year.endswith("X"):
        said = f"the {year[:3]}0s"
    elif month and int(month) in SEASONS:
        said = f"{SEASONS[int(month)]} {year}"
    elif day:
        said = f"{int(day)} {MONTHS[int(month) - 1]} {int(year)}"
    elif month:
        said = f"{MONTHS[int(month) - 1]} {int(year)}"
    else:
        said = str(int(year))
    return {"~": "about ", "%": "perhaps about ", "?": "perhaps "}.get(mark, "") + said


def words(text: str | None, unknown: str = "Date not known") -> str:
    if not text or not valid(text):
        return unknown
    if "/" not in text:
        return _say(text)
    a, _, b = text.partition("/")
    if a in ("", ".."):
        return f"before {_say(b)}"
    if b in ("", ".."):
        return f"after {_say(a)}"
    if len(a) == len(b) == 10 and a[:7] == b[:7] and a[-2:].isdigit() and b[-2:].isdigit():
        return f"{int(a[-2:])} to {_say(b)}"        # 2 to 4 August 2005
    return f"{_say(a)} to {_say(b)}"


_NAMES = {n.lower(): i + 1 for i, n in enumerate(MONTHS)} | {n[:3].lower(): i + 1 for i, n in enumerate(MONTHS)} | {"sept": 9}
_SEASON = {"spring": 21, "summer": 22, "autumn": 23, "fall": 23, "winter": 24}


NOT_READ = "KinFolio could not read \u201c{}\u201d as a date. Try 1987, June 1987, 14 June 1987, about 1987 or 1980s."


class _NotRead(ValueError):
    pass


def _a_day(year: str, month: int, day: int) -> str:
    if not 1 <= month <= 12:
        raise ValueError(f"There is no month {month}.")
    return f"{year}-{month:02}-{day:02}"


def _read_one(text: str) -> str:
    text = text.strip(" .,").lower()
    if text.upper() == text.upper().strip() and valid(text.upper().replace("t", "T")):
        return text.upper()
    if m := re.fullmatch(r"(?:the )?(\d{3})0'?s", text):
        return m[1] + "X"
    if m := re.fullmatch(r"(?:the )?(\d{2})00'?s", text):
        return m[1] + "XX"
    if m := re.fullmatch(r"(?:the )?(early|mid|late)[ -](\d{3})0'?s", text):
        low, high = {"early": (0, 3), "mid": (4, 6), "late": (7, 9)}[m[1]]
        return f"{m[2]}{low}/{m[2]}{high}"
    if m := re.fullmatch(r"([a-z]+)\.?,? (\d{4})", text):
        if m[1] in _SEASON:
            return f"{m[2]}-{_SEASON[m[1]]}"
        if m[1] in _NAMES:
            return f"{m[2]}-{_NAMES[m[1]]:02}"
    if m := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?(?: of)? ([a-z]+)\.?,? (\d{4})", text):
        if m[2] in _NAMES:
            return f"{m[3]}-{_NAMES[m[2]]:02}-{int(m[1]):02}"
    if m := re.fullmatch(r"([a-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4})", text):
        if m[1] in _NAMES:
            return f"{m[3]}-{_NAMES[m[1]]:02}-{int(m[2]):02}"
    if m := re.fullmatch(r"(christmas eve|christmas(?: day)?|new year'?s eve),? (\d{4})", text):
        return f"{m[2]}-12-" + ("24" if m[1] == "christmas eve" else "25" if m[1].startswith("c") else "31")
    if m := re.fullmatch(r"(\d{1,2})([./-])(\d{1,2})\2(\d{4})", text):  # with points the day comes first everywhere; with a stroke that depends on the country
        a, b = int(m[1]), int(m[3])
        if m[2] == "." or a > 12 or a == b:
            return _a_day(m[4], b, a)
        if b > 12:
            return _a_day(m[4], a, b)
        raise ValueError(f"Is that {a} {MONTHS[b - 1]} or {b} {MONTHS[a - 1]}? Write the month as a word.") if a and b else _NotRead(text)
    if not re.match(r"\d{4}", text) and re.search(r"(?:^|[a-z./-] ?|')'?\d{2}$", text):
        raise ValueError("Write the year with four digits, such as 1978.")
    raise _NotRead(text)


def read(text: str) -> str:
    """What a person types, as EDTF. Raises ValueError with a sentence to show. 06/05/1987 is refused: May or June?"""
    given = " ".join(str(text).split())
    try:
        return _read(given)
    except _NotRead:
        raise ValueError(NOT_READ.format(given[:60])) from None      # what was typed, letter for letter: not the part that was left after "about"


def _read(given: str) -> str:
    if valid(given):
        return given
    low = given.lower()
    if m := re.fullmatch(r"(?:between|from) (.+?) (?:and|to|until) (.+)", low) or re.fullmatch(r"(.+?) (?:-|–|to|until) (.+)", low) \
            or re.fullmatch(r"(\d{4}) ?[-–] ?(\d{4})", low):
        answer = f"{_read_one(m[1])}/{_read_one(m[2])}"
    elif m := re.fullmatch(r"(?:before|until|by) (.+)", low):
        answer = f"../{_read_one(m[1])}"
    elif m := re.fullmatch(r"(?:after|since) (.+)", low):
        answer = f"{_read_one(m[1])}/.."
    elif m := re.fullmatch(r"(?:about|around|circa|approximately|ca?\.|ca?(?= )|c(?=\d)|~) ?(.+)", low):
        one = _read_one(m[1])
        answer = one if "/" in one or one[-1] in "~?%" else one + "~"
    elif m := re.fullmatch(r"(?:perhaps|maybe|probably|possibly) (.+)", low) or re.fullmatch(r"(.+?) ?\?", low):
        one = _read_one(m[1])
        answer = one if "/" in one or one[-1] in "~?%" else one + "?"
    else:
        answer = _read_one(low)
    span(answer)
    return answer


def of_time(when: datetime) -> str:
    return when.strftime("%Y-%m-%dT%H:%M:%S")
