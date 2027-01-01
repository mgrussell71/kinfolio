"""Run the tests: all of them, one file after the other, or only those named.

    runtime/python-3.13.17/python.exe tests/core/run.py [test_facts test_import ...]
"""
import subprocess
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
names = sys.argv[1:] or sorted(p.stem for p in here.glob("test_*.py"))
bad = []
for name in names:
    print(f"\n{name}", flush=True)
    code = "import sys, unittest; sys.path.insert(0, sys.argv[1]); import setup; unittest.main(module=None, argv=['tests', sys.argv[2]])"
    if subprocess.run([sys.executable, "-B", "-c", code, str(here), name]).returncode:
        bad.append(name)
print("\nAll passed." if not bad else f"\nFailed: {', '.join(bad)}")
sys.exit(bool(bad))
