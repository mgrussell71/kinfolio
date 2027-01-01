"""Before a release: does every part of app/parts.json still come from its address, with the right size? Needs the internet, so it isn't one of the tests.

    runtime\\python-3.13.17\\python.exe -B tests\\addresses.py
"""
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def look(job):
    title, file = job
    name = file["address"].rsplit("/", 1)[-1]
    if (ROOT / "app" / "parts" / name).is_file():
        return True, title, name, "comes with KinFolio"
    try:
        with urllib.request.urlopen(urllib.request.Request(file["address"], method="HEAD", headers={"User-Agent": "KinFolio", "Accept-Encoding": "identity"}), timeout=30) as got:
            size = got.headers.get("Content-Length")
    except OSError as problem:
        return False, title, name, str(problem)
    return (True, title, name, "there") if size == str(file["bytes"]) else (False, title, name, f"its size is {size}, not {file['bytes']}")


def main() -> int:
    parts = json.loads((ROOT / "app" / "parts.json").read_text("utf-8"))["parts"]
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(look, [(p["title"], f) for p in parts for f in p["files"] if f.get("address")]))
    for good, title, name, says in found:
        print("ok     " if good else "PROBLEM", f"{title}: {name}: {says}")
    return 0 if found and all(f[0] for f in found) else 1


if __name__ == "__main__":
    sys.exit(main())
