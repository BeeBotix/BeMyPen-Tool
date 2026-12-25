"""BeMyPen look: black, flat, square corners. Red for the brand and actions, purple for information.
No gradients."""

C = dict(
    bg="#0B0B0F", panel="#121217", field="#18181F", line="#262631",
    text="#ECECF1", muted="#8E8EA0", faint="#55556A", white="#FFFFFF",
    red="#E5484D", red_hi="#F2676B", red_bg="#33161A",
    purple="#8B5CF6", purple_hi="#A78BFA", purple_bg="#211A38",
)
FONT = '"Segoe UI", "Inter", "Noto Sans", sans-serif'
MONO = '"Consolas", "Cascadia Mono", "DejaVu Sans Mono", monospace'


def stylesheet() -> str:
    c = C
    return f"""
* {{ font-family: {FONT}; font-size: 10pt; color: {c['text']}; outline: 0; }}
QMainWindow, QWidget#root, QWidget#page, QScrollArea, QScrollArea > QWidget > QWidget#page {{ background: {c['bg']}; }}
QScrollArea {{ border: 0; }}
QWidget#side {{ background: {c['panel']}; border-right: 1px solid {c['line']}; }}
QWidget#brandbar {{ background: {c['panel']}; border-bottom: 2px solid {c['red']}; }}
QWidget#topbar {{ background: {c['bg']}; border-bottom: 1px solid {c['line']}; }}
QWidget#card {{ background: {c['panel']}; border: 1px solid {c['line']}; }}
QLabel {{ background: transparent; }}
QLabel#brand {{ font-size: 13pt; font-weight: 700; }}
QLabel#title {{ font-size: 13pt; font-weight: 600; }}
QLabel#caption {{ color: {c['muted']}; font-size: 8pt; font-weight: 700; }}
QLabel#muted {{ color: {c['muted']}; font-size: 9pt; }}
QLabel#chip {{ font-size: 8pt; font-weight: 700; }}
QLabel#value {{ color: {c['text']}; font-size: 10pt; }}
QLabel#link {{ color: {c['purple_hi']}; font-size: 15pt; font-weight: 600; }}

QPushButton {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 0; padding: 7px 14px;
    min-height: 18px; }}
QPushButton:hover {{ background: {c['field']}; border-color: {c['muted']}; }}
QPushButton:pressed {{ background: {c['line']}; }}
QPushButton:disabled {{ color: {c['faint']}; border-color: {c['line']}; background: {c['panel']}; }}
QPushButton::menu-indicator {{ image: none; width: 0; }}
QPushButton[kind="primary"] {{ background: {c['red']}; border-color: {c['red']}; color: {c['white']}; font-weight: 600; }}
QPushButton[kind="primary"]:hover {{ background: {c['red_hi']}; border-color: {c['red_hi']}; }}
QPushButton[kind="primary"]:disabled {{ background: {c['red_bg']}; border-color: {c['red_bg']}; color: {c['muted']}; }}
QPushButton[kind="accent"] {{ background: {c['purple']}; border-color: {c['purple']}; color: {c['white']}; font-weight: 600; }}
QPushButton[kind="accent"]:hover {{ background: {c['purple_hi']}; border-color: {c['purple_hi']}; }}
QPushButton[kind="accent"]:disabled {{ background: {c['purple_bg']}; border-color: {c['purple_bg']}; color: {c['muted']}; }}
QPushButton[kind="running"] {{ background: {c['red_bg']}; border: 1px solid {c['red']}; color: {c['red_hi']}; font-weight: 600; }}
QPushButton[kind="running"]:hover {{ background: #4A1D23; border-color: {c['red_hi']}; }}
QPushButton[kind="small"] {{ padding: 4px 10px; font-size: 9pt; min-height: 16px; }}
QPushButton[kind="nav"] {{ background: transparent; border: 0; border-left: 3px solid transparent;
    padding: 10px 16px; text-align: left; color: {c['muted']}; }}
QPushButton[kind="nav"]:hover {{ background: {c['field']}; color: {c['text']}; }}
QPushButton[kind="nav"]:checked {{ background: {c['field']}; color: {c['text']}; border-left: 3px solid {c['red']}; }}

QLineEdit {{ background: {c['field']}; border: 1px solid {c['line']}; border-radius: 0; padding: 7px 10px;
    min-height: 18px; selection-background-color: {c['purple']}; selection-color: {c['white']}; }}
QLineEdit:focus {{ border-color: {c['purple']}; }}
QTextEdit, QTextBrowser, QListWidget {{ background: {c['field']}; border: 1px solid {c['line']}; border-radius: 0;
    selection-background-color: #3B2A6E; selection-color: {c['white']}; }}
QListWidget::item {{ padding: 10px 12px; border-bottom: 1px solid {c['line']}; border-left: 3px solid transparent; }}
QListWidget::item:hover {{ background: {c['panel']}; }}
QListWidget::item:selected {{ background: {c['purple_bg']}; border-left: 3px solid {c['purple']}; color: {c['text']}; }}

QScrollBar:vertical {{ background: {c['field']}; width: 10px; margin: 0; border: 0; }}
QScrollBar::handle:vertical {{ background: {c['line']}; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0; }}

QSplitter::handle {{ background: {c['bg']}; }}
QMenu {{ background: {c['panel']}; border: 1px solid {c['line']}; padding: 4px 0; }}
QMenu::item {{ padding: 8px 22px; }}
QMenu::item:selected {{ background: {c['purple_bg']}; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: 4px 0; }}
QToolTip {{ background: {c['panel']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 4px 8px; }}
QMessageBox, QDialog, QFileDialog {{ background: {c['panel']}; }}
"""
