"""Luma's version, read from the VERSION file beside the code (also bundled into the packaged app)."""
from pathlib import Path

try:
    VERSION = (Path(__file__).parent / "VERSION").read_text(encoding="utf-8").strip()
except OSError:
    VERSION = "dev"


def numbers(version=VERSION):
    """(major, minor, patch, 0) for the exe's file properties. Unparseable parts become 0."""
    parts = []
    for part in version.split(".")[:3]:
        digits = "".join(c for c in part if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts + [0] * (4 - len(parts)))
