"""Rebuild the logo files from the pixel grid in bemypen/icons.py (no extra packages needed).

    python scripts/make_assets.py

Writes bemypen/assets/logo.png, bemypen/assets/logo.ico and docs/img/logo.png.
"""
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bemypen.icons import LOGO, LOGO_BACKGROUND, LOGO_COLOURS  # noqa: E402


def rgba(hex_colour: str, alpha: int = 255) -> bytes:
    h = hex_colour.lstrip("#")
    return bytes((int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha))


def render(size: int, background: bool) -> tuple:
    """The pixel logo drawn `size` pixels wide (nearest pixel, so edges stay hard); returns (size, RGBA rows)."""
    empty = rgba(LOGO_BACKGROUND) if background else bytes(4)
    n = len(LOGO)
    cells = [[rgba(LOGO_COLOURS[ch]) if ch in LOGO_COLOURS else empty for ch in line] for line in LOGO]
    rows = []
    for y in range(size):
        line = cells[min(n - 1, int((y + 0.5) * n / size))]
        rows.append(b"".join(line[min(n - 1, int((x + 0.5) * n / size))] for x in range(size)))
    return size, rows


def png(size: int, rows: list) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + row for row in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico(sizes=(16, 24, 32, 48, 72, 256)) -> bytes:
    """Windows icon file holding several sizes."""
    images = [(size, png(*render(size, background=True))) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, data in images:
        shown = size if size < 256 else 0
        entries += struct.pack("<BBBBHHII", shown, shown, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    return header + entries + blobs


if __name__ == "__main__":
    assets = ROOT / "bemypen" / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    (ROOT / "docs" / "img").mkdir(parents=True, exist_ok=True)
    (assets / "logo.png").write_bytes(png(*render(264, background=True)))
    (assets / "logo.ico").write_bytes(ico())
    (ROOT / "docs" / "img" / "logo.png").write_bytes(png(*render(192, background=False)))
    print("logo.png, logo.ico and docs/img/logo.png written")
