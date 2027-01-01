"""Where an item lives in time, so that the chronicle, the ruler, the grid and a bulk change mean the same items.

A date is often uncertain. The rule: an item's **home** is the smallest of day, month, year and decade that its date certainly
fits in. "1978-07" lives in July 1978, "summer 1978" in 1978, "196X" in the 1960s, "before 1950" and "19XX" in none of them
("wide"), and an item without a date in "undated". So the parts of a page always add up to its total, and nothing is shown
as more certain than it is. A stretch of a winter (October to March) that crosses New Year lives in the year it began.

An address says which items. It is the filter `home`, beside the filters of the core (docs/API.md), in every call that takes filters:

    ""            all                       "wide"       dated, but fits in no decade
    "196X"        the 1960s, all of it      "undated"    no date
    "1978"        1978, all of it           "=1978"      only those that say no more than the year
    "1978-07"     July 1978                 "?1978"      could be from 1978 too, but live somewhere else
    "1978-07-14"  that day                  "span:19780601-19780831"   exactly this span, such as summer 1978

The filter `years` of the core is something else: everything that *could* be from those years. That is right for finding and wrong for counting.
The core doesn't know `home`, so an album can't fill itself with it (things.rule_of refuses it).
"""
import re

from kinfolio.core import edtf, search
from kinfolio.core.paths import CoreError

# Days are numbers such as 19780714: d0 the first a date can mean, d1 the last. 0 and 99991231 are open ends.
CLOSED = "i.d0>0 AND i.d1<99990000"
YEAR = f"""(CASE WHEN NOT ({CLOSED}) THEN NULL WHEN i.d0/10000=i.d1/10000 THEN i.d0/10000
  WHEN i.d1/10000=i.d0/10000+1 AND i.d0%10000>=1001 AND i.d1%10000<=331 THEN i.d0/10000 END)"""
DECADE = f"(CASE WHEN {YEAR} IS NOT NULL THEN {YEAR}/10 WHEN {CLOSED} AND i.d0/100000=i.d1/100000 THEN i.d0/100000 END)"
MONTH = f"(CASE WHEN {CLOSED} AND i.d0/100=i.d1/100 THEN i.d0/100 END)"
DAY = "(CASE WHEN i.d0=i.d1 THEN i.d0 END)"
LEVELS = ("all", "decade", "year", "month", "day")
KEY = {"decade": DECADE, "year": YEAR, "month": MONTH, "day": DAY}
_AT = re.compile(r"(\d{3})X|(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?")


def place(at: str) -> tuple[str, int]:
    """("year", 1978) for "1978"; ("month", 197807) for "1978-07"; ("all", 0) for ""."""
    if not at:
        return "all", 0
    match = _AT.fullmatch(at) if isinstance(at, str) else None
    if not match or not edtf.valid(at):
        raise CoreError(f"KinFolio doesn't know the time {at}.")
    decade, year, month, day = match.groups()
    return ("decade", int(decade)) if decade else ("day", int(year + month + day)) if day else ("month", int(year + month)) if month else ("year", int(year))


def address(level: str, key: int) -> str:
    text = f"{key:0{ {'decade': 3, 'year': 4, 'month': 6, 'day': 8}[level]}}"
    return text + "X" if level == "decade" else "-".join(p for p in (text[:4], text[4:6], text[6:]) if p)


def of(first: int | None, last: int | None) -> str:
    """The address where a span lives: the same rule as in the SQL above."""
    if first is None or last is None:
        return "undated"
    if first <= 0 or last >= 99990000:
        return "wide"
    if first == last:
        return address("day", first)
    if first // 100 == last // 100:
        return address("month", first // 100)
    if first // 10000 == last // 10000 or last // 10000 == first // 10000 + 1 and first % 10000 >= 1001 and last % 10000 <= 331:
        return address("year", first // 10000)
    return address("decade", first // 100000) if first // 100000 == last // 100000 else "wide"


def sql(home: str) -> tuple[str, list]:
    """The condition for an address, to add to search.where()."""
    if not home:
        return "1", []
    if not isinstance(home, str):
        raise CoreError("KinFolio doesn't know that time.")
    if home == "undated":
        return "i.d0 IS NULL", []
    if home == "wide":
        return f"(i.d0 IS NOT NULL AND {DECADE} IS NULL)", []
    if match := re.fullmatch(r"span:(\d{1,8})-(\d{8})", home):
        return "(i.d0=? AND i.d1=?)", [int(match[1]), int(match[2])]
    mark, at = (home[0], home[1:]) if home[0] in "=?" else ("", home)
    level, key = place(at)
    if level == "all":
        raise CoreError(f"KinFolio doesn't know the time {home}.")
    first, last, _ = edtf.span(at)
    near = "i.d0 IS NOT NULL AND i.d0<=? AND i.d1>=?"
    inside = f"(i.sort BETWEEN ? AND ? AND {KEY[level]} IS NOT NULL AND {KEY[level]}=?)"     # sort has an index, and begins with the first day
    span = [first * 10**6, last * 10**6 + 999_999, key]
    if mark == "?":
        return f"({near} AND ({KEY[level]} IS NULL OR {KEY[level]}<>?))", [last, first, key]
    if mark == "=" and level != "day":
        finer = KEY[LEVELS[LEVELS.index(level) + 1]]
        return f"({inside} AND {finer} IS NULL)", span
    return inside, span


def where(a, filters: dict | None) -> tuple[str, list]:
    """search.where(), and the filter `home`."""
    filters = dict(filters or {})
    home = filters.pop("home", "")
    conditions, values = search.where(a, filters)
    more, theirs = sql(home)
    return f"({conditions}) AND {more}", [*values, *theirs]


def shas(a, filters: dict | None = None) -> list[str]:
    """Every item that fits, by date."""
    conditions, values = where(a, filters)
    return [s for s, in a.db.execute(f"SELECT i.sha FROM items i WHERE {conditions} ORDER BY {search.SORTS['date']}", values)]


def plain(a, filters: dict | None) -> dict:
    """The same items in filters that the core understands."""
    filters = dict(filters or {})
    if not filters.get("home"):
        filters.pop("home", None)
        return filters
    those = shas(a, filters)
    return {**{n: filters[n] for n in ("sure", "words") if n in filters}, "items": those}


def find(a, filters: dict | None = None, *, sort: str = "date", limit: int = 60, offset: int = 0, count: bool = True, snippets: bool = False) -> dict:
    """search.find(), also with the filter `home`."""
    if not (filters or {}).get("home"):
        return search.find(a, plain(a, filters), sort=sort, limit=limit, offset=offset, count=count, snippets=snippets)
    if sort not in search.SORTS:
        raise CoreError(f"KinFolio can't sort by {sort}.")
    conditions, values = where(a, filters)
    order = ("i.d0 IS NULL, " if sort == "newest" else "") + search.SORTS[sort]
    page = [s for s, in a.db.execute(f"SELECT i.sha FROM items i WHERE {conditions} ORDER BY {order} LIMIT ? OFFSET ?", (*values, limit, offset))]
    words = {"words": filters["words"]} if filters.get("words") else {}
    found = search.find(a, {"items": page, **words}, sort=sort, limit=limit, count=False, snippets=snippets)
    if count:
        found["total"] = a.db.execute(f"SELECT count(*) FROM items i WHERE {conditions}", values).fetchone()[0]
    return found
