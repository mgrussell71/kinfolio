"""KinFolio's shared foundation: how the family's archive is stored, searched, copied and merged. Start with API.md."""
from kinfolio.core.archive import Archive, Busy
from kinfolio.core.paths import CoreError

__all__ = ["Archive", "Busy", "CoreError"]
