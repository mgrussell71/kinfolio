"""KinFolio: a family archive on one portable drive. See docs/PROJECT.md. Standard library only, so far."""
import os
import sys
from pathlib import Path

# The parts from others are in lib/. An updated drive keeps the settings file (_pth) of its older Python, which doesn't name that folder, so it is said here.
# Also when lib/ isn't there yet: its parts can arrive while KinFolio runs.
_lib = str(Path(__file__).resolve().parents[2] / "lib")
if os.path.normcase(_lib) not in {os.path.normcase(os.path.abspath(p)) for p in sys.path if p}:
    sys.path.append(_lib)
