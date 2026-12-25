"""BeMyPen - local notes for online meetings and classes. Made by Beebotix."""
from pathlib import Path

APP_NAME = "BeMyPen"
AUTHOR = "Beebotix"
__license__ = "GPL-3.0-only"   # the full text is in the LICENSE file
try:  # one source of truth for the version: the VERSION file in the repository root
    __version__ = (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip()
except OSError:
    __version__ = "0.0.0"
