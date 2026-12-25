"""
BeMyPen artwork: the pixel-art logo and the line icons.

The logo is pixel art, kept as a text grid so it stays sharp at any size.
The icons are plain vector line icons (24 x 24, drawn here as SVG), used both by the
desktop windows and by the local web page, so both look the same.
"""
from __future__ import annotations

# ----------------------------------------------------------------------------
# Logo: 24 x 24 pixel-art pen nib. R red, D dark red, H highlight, P purple, Q dark purple, K cut-out.
# ----------------------------------------------------------------------------
LOGO = [
    "........................",
    "........PPPPPQQQQ.......",
    "........PPPPPQQQQ.......",
    "........QQQQQQQQQ.......",
    "......RRRRRRRDDDDDD.....",
    ".....RHRRRRRRDDDDDDD....",
    ".....RHRRRRRRDDDDDDD....",
    ".....RHRRRRRRDDDDDDD....",
    ".....RHRRRRRKDDDDDDD....",
    ".....RHRRRRKKKDDDDDD....",
    "......RHRRRKKKDDDDD.....",
    "......RHRRRRKDDDDDD.....",
    ".......RHRRRKDDDDD......",
    ".......RHRRRKDDDDD......",
    ".......RHRRRKDDDDD......",
    "........RHRRKDDDD.......",
    "........RHRRKDDDD.......",
    ".........RHRKDDD........",
    ".........RHRKDDD........",
    "..........RRKDD.........",
    "..........RRKDD.........",
    "...........RRD..........",
    "............R...........",
    "........................",
]
LOGO_SIZE = len(LOGO)
LOGO_COLOURS = {"R": "#E5484D", "D": "#AB242B", "H": "#FF8A8E", "P": "#8B5CF6", "Q": "#623EBE"}
LOGO_BACKGROUND = "#0B0B0F"

# ----------------------------------------------------------------------------
# Icons: the inside of a 24 x 24 SVG. Lines use the current colour; shapes marked FILL are solid.
# ----------------------------------------------------------------------------
FILL = 'fill="currentColor" stroke="none"'
ICONS = {
    "play": f'<path d="M7 4l13 8-13 8z" {FILL}/>',
    "stop": f'<rect x="6" y="6" width="12" height="12" {FILL}/>',
    "rec": f'<circle cx="12" cy="12" r="7" {FILL}/>',
    "star": f'<path d="M12 3l2.8 6 6.7.6-5.1 4.4 1.6 6.5-6-3.5-6 3.5 1.6-6.5-5.1-4.4 6.7-.6z" {FILL}/>',
    "bolt": f'<path d="M13 2L5 14h6l-1 8 8-12h-6z" {FILL}/>',
    "live": '<path d="M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4"/>',
    "library": '<path d="M3 6h2M3 12h2M3 18h2M9 6h12M9 12h12M9 18h12"/>',
    "system": '<path d="M4 6h10M18 6h2M4 12h2M10 12h10M4 18h8M16 18h4"/><rect x="14" y="4" width="4" height="4"/>'
              '<rect x="6" y="10" width="4" height="4"/><rect x="12" y="16" width="4" height="4"/>',
    "folder": '<path d="M3 6h7l2 3h9v10H3z"/>',
    "copy": '<rect x="8" y="8" width="12" height="12"/><path d="M16 8V4H4v12h4"/>',
    "export": '<path d="M12 15V4M7 8l5-5 5 5M4 14v6h16v-6"/>',
    "download": '<path d="M12 3v12M7 10l5 5 5-5M4 16v5h16v-5"/>',
    "mic": '<path d="M9 4h6v9H9z"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21M8.5 21h7"/>',
    "micoff": '<path d="M9 9V4h6v7M15 13H9v-2M5.5 11a6.5 6.5 0 0 0 11 4.7M18.5 11a6.5 6.5 0 0 1-.4 2.2M12 17.5V21M8.5 21h7M4 4l16 16"/>',
    "image": '<path d="M3 5h18v14H3z"/><path d="M3 16l5-5 4 4 3-3 6 6"/><path d="M15.5 9.5h.01"/>',
    "clip": '<path d="M19 11.5l-7.2 7.2a4.4 4.4 0 0 1-6.2-6.2l8-8a3 3 0 0 1 4.2 4.2l-7.9 7.9a1.5 1.5 0 0 1-2.1-2.1L15 7.3"/>',
    "speaker": '<path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 9a4 4 0 0 1 0 6M19 6.5a8 8 0 0 1 0 11"/>',
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5L21 21"/>',
    "send": '<path d="M4 12h15M13 6l6 6-6 6"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.5-5.8"/><path d="M20 4v5h-5"/>',
    "chat": '<path d="M4 5h16v11H10l-5 4v-4H4z"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 .9-1 1.7M12 17v.5"/>',
    "summary": '<path d="M4 6h16M4 11h12M4 16h16M4 21h8"/>',
    "open": '<path d="M14 4h6v6M20 4l-9 9M18 14v6H4V6h6"/>',
    "close": '<path d="M5 5l14 14M19 5L5 19"/>',
    "hide": '<path d="M5 18h14"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
    "power": '<path d="M12 3v9"/><path d="M6.5 6.5a8 8 0 1 0 11 0"/>',
    "teacher": '<path d="M2 9l10-5 10 5-10 5z"/><path d="M6 11.5V16c2 2 10 2 12 0v-4.5M22 9v6"/>',
    "incognito": '<path d="M3 3l18 18"/><path d="M10 6.2A9.5 9.5 0 0 1 21.5 12a10 10 0 0 1-2.6 3.6M6.3 7.7'
                 'A10 10 0 0 0 2.5 12 9.6 9.6 0 0 0 15 17.5"/><path d="M10 10a3 3 0 0 0 4 4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    "chip": '<rect x="6" y="6" width="12" height="12"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1.2 1.2M14 10a4 4 0 0 0-5.7 0l-3 3'
            'a4 4 0 0 0 5.7 5.7l1.2-1.2"/>',
    "book": '<path d="M12 6c-2-2-5-2-8-2v14c3 0 6 0 8 2 2-2 5-2 8-2V4c-3 0-6 0-8 2zM12 6v14"/>',
    "check": '<path d="M5 12l5 5 9-10"/>',
}


def svg(name: str, colour: str = "currentColor", size: int = 24) -> str:
    """A complete SVG document for one icon."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24" '
            f'fill="none" stroke="{colour}" stroke-width="2" stroke-linecap="square" stroke-linejoin="miter" '
            f'color="{colour}">{ICONS[name]}</svg>')


# ----------------------------------------------------------------------------
# Qt rendering (imported lazily so this file can also be used without Qt)
# ----------------------------------------------------------------------------
_cache: dict = {}


def pixmap(name: str, colour: str, size: int = 16, ratio: float = 1.0):
    """An icon as a pixmap of `size` logical pixels, rendered sharp for the given screen scale."""
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer
    key = (name, colour, size, ratio)
    if key not in _cache:
        px = max(1, round(size * ratio))
        pm = QPixmap(px, px)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        QSvgRenderer(QByteArray(svg(name, colour).replace("currentColor", colour).encode("utf-8"))).render(painter)
        painter.end()
        pm.setDevicePixelRatio(ratio)
        _cache[key] = pm
    return _cache[key]


def icon(name: str, colour: str, disabled: str | None = None, size: int = 16):
    """QIcon with sharp versions for normal and high-DPI screens."""
    from PySide6.QtGui import QIcon
    ic = QIcon()
    for ratio in (1.0, 1.25, 1.5, 2.0, 3.0):
        ic.addPixmap(pixmap(name, colour, size, ratio), QIcon.Mode.Normal)
        if disabled:
            ic.addPixmap(pixmap(name, disabled, size, ratio), QIcon.Mode.Disabled)
    return ic


def logo_pixmap(scale: int = 2, background: bool = False):
    """The pixel logo; every logo pixel becomes scale x scale screen pixels."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPixmap
    key = ("logo", background, scale)
    if key not in _cache:
        img = QImage(LOGO_SIZE, LOGO_SIZE, QImage.Format.Format_ARGB32)
        img.fill(QColor(LOGO_BACKGROUND) if background else 0)
        for y, row in enumerate(LOGO):
            for x, ch in enumerate(row):
                if ch in LOGO_COLOURS:
                    img.setPixelColor(x, y, QColor(LOGO_COLOURS[ch]))
        img = img.scaled(LOGO_SIZE * scale, LOGO_SIZE * scale, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.FastTransformation)
        _cache[key] = QPixmap.fromImage(img)
    return _cache[key]


def logo_icon(dot: str | None = None):
    """Window / tray icon. dot: optional colour of a status square in the corner."""
    from PySide6.QtGui import QColor, QIcon, QPainter
    ic = QIcon()
    for scale in (1, 2, 3, 4, 11):
        pm = logo_pixmap(scale, background=True)
        if dot:
            pm = pm.copy()
            painter = QPainter(pm)
            painter.fillRect(15 * scale, 0, 9 * scale, 9 * scale, QColor(LOGO_BACKGROUND))
            painter.fillRect(16 * scale, 1 * scale, 7 * scale, 7 * scale, QColor(dot))
            painter.end()
        ic.addPixmap(pm)
    return ic
