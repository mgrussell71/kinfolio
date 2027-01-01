"""The large parts in lib/ (pictures, arithmetic, OpenCV), loaded when they are first really used.

So KinFolio opens an archive, shows it and answers, also on a drive where lib/ isn't there yet or is being renewed. Use them as always, but from here:

    from kinfolio.core.later import Image, cv2, np

Whatever needs a part that isn't there ends with a CoreError that says so. In a module that uses them in its annotations, start with `from __future__ import annotations`.
"""
import importlib
import importlib.util
import os
import threading
from pathlib import Path

from kinfolio.core.paths import CoreError

_lock = threading.RLock()


class PartMissing(CoreError):
    """A part in lib/ isn't there. Nothing is wrong with the item that was being looked at, so nothing may be kept about it."""


class _Later:
    def __init__(self, name: str, ready=None):
        self._name, self._ready, self._module = name, ready, None

    def __getattr__(self, attribute: str):      # only for what isn't kept yet
        if attribute.startswith("__"):
            raise AttributeError(attribute)
        with _lock:
            if self._module is None:
                try:
                    found = importlib.import_module(self._name)
                    if self._ready:
                        self._ready(found)
                except ImportError:
                    raise PartMissing(f"A part of KinFolio isn't on this drive: {self._name.partition('.')[0]}, in the folder lib. Get the missing parts in Settings, then try this again.") from None
                self._module = found
        value = getattr(self._module, attribute)
        if self._name != "PIL.Image" or attribute != "MAX_IMAGE_PIXELS":
            self.__dict__[attribute] = value
        return value


def _pictures(image) -> None:
    """HEIC pictures open like any other, and large scans are normal here."""
    import pillow_heif as found
    found.register_heif_opener()
    image.MAX_IMAGE_PIXELS = 600_000_000


def _heif() -> None:
    spec = importlib.util.find_spec("pillow_heif")
    for folder in Path(spec.origin).parents[1].glob("pillow_heif-*.data/platlib") if spec else ():     # an unzipped wheel keeps the HEIC libraries here, where Windows doesn't look
        os.add_dll_directory(str(folder))


np = _Later("numpy")
cv2 = _Later("cv2")
Image = _Later("PIL.Image", lambda image: (_heif(), _pictures(image)))
ImageOps = _Later("PIL.ImageOps")
ImageDraw = _Later("PIL.ImageDraw")
ImageFont = _Later("PIL.ImageFont")
pillow_heif = _Later("pillow_heif", lambda _: Image.MAX_IMAGE_PIXELS)
