"""
BeMyPen windows (Qt): Live notes, Library with reader and tutor, the AI web page screen,
System page, the screen-area selector, the on-screen recording frame, tray icon and hotkeys.
"""
from __future__ import annotations

import ctypes
import datetime as dt
import html
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QGuiApplication, QPainter, QPen, QTextBlockFormat,
                           QTextCharFormat, QTextCursor, QTextFormat, QTextOption)
from PySide6.QtWidgets import (QApplication, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QScrollArea, QSplitter,
                               QStackedWidget, QSystemTrayIcon, QTextBrowser, QTextEdit, QVBoxLayout, QWidget)

from . import APP_NAME, AUTHOR, __version__, core, icons, llm
from .core import IS_WIN, fmt_time, log, notes_dir
from .theme import C, MONO, stylesheet

GUIDE = core.ROOT / "docs" / "guide.html"
META_KEYS = ("Date:", "Started:", "Audio source:", "Speech model:", "Source file:")


def hotkey_label(spec: str) -> str:
    return "+".join(part.strip("<>").capitalize() for part in spec.split("+"))


# ----------------------------------------------------------------------------
# Small building blocks
# ----------------------------------------------------------------------------
class Bridge(QObject):
    """Carries events from worker threads to the window thread."""
    event = Signal(str, object)


def button(text: str, icon: str | None = None, kind: str = "", slot=None, tip: str = "") -> QPushButton:
    b = QPushButton()
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if slot:
        b.clicked.connect(lambda _checked=False: slot())
    if tip:
        b.setToolTip(tip)
    style_button(b, kind, icon, text)
    return b


def style_button(b: QPushButton, kind: str = "", icon: str | None = None, text: str | None = None) -> None:
    if text is not None:  # a leading space keeps the text off the icon
        b.setText((" " + text.strip()) if (icon and text.strip() and kind != "nav") else text)
    b.setProperty("kind", kind)
    if icon:
        colour = C["white"] if kind in ("primary", "accent") else C["red_hi"] if kind == "running" else C["text"]
        b.setIcon(icons.icon(icon, colour, C["faint"]))
        b.setIconSize(QSize(16, 16))
    b.style().unpolish(b)
    b.style().polish(b)


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(wrap)
    return lb


class Chip(QWidget):
    """A small status marker: coloured icon + text."""

    def __init__(self, icon: str, colour: str):
        super().__init__()
        self.colour = colour
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.dot = QLabel()
        self.dot.setPixmap(icons.icon(icon, colour, size=12).pixmap(QSize(12, 12)))
        self.text = label("", "chip")
        self.text.setStyleSheet(f"color: {colour};")
        row.addWidget(self.dot)
        row.addWidget(self.text)

    def set(self, text: str) -> None:
        self.text.setText(text)
        self.setVisible(bool(text))


def md_to_html(text: str) -> str:
    """Small Markdown to HTML converter for AI answers (headings, lists, bold, code)."""
    out, mode = [], ""

    def close():
        nonlocal mode
        if mode:
            out.append(f"</{mode}>")
            mode = ""

    def inline(s: str) -> str:
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"`([^`]+)`", rf'<span style="font-family:{MONO}; color:{C["purple_hi"]}">\1</span>', s)
        return s

    for raw in text.split("\n"):
        line = raw.strip()
        bullet = re.match(r"[-*•]\s+(.*)", line)
        number = re.match(r"\d+[.)]\s+(.*)", line)
        if bullet or number:
            want = "ul" if bullet else "ol"
            if mode != want:
                close()
                out.append(f'<{want} style="margin-left:-18px">')
                mode = want
            out.append(f"<li>{inline((bullet or number).group(1))}</li>")
            continue
        close()
        if not line:
            continue
        heading = re.match(r"#{1,4}\s+(.*)", line)
        if heading:
            out.append(f'<p style="margin-top:10px"><b>{inline(heading.group(1))}</b></p>')
        else:
            out.append(f"<p>{inline(line)}</p>")
    close()
    return "".join(out)


def exclude_from_capture(widget: QWidget) -> None:
    """Keep a helper window out of screen recordings (Windows 10 version 2004 and later)."""
    if not IS_WIN:
        return
    try:
        user32 = ctypes.windll.user32
        user32.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        user32.SetWindowDisplayAffinity(int(widget.winId()), 0x11)
    except Exception:
        log.exception("could not hide a helper window from the recording")


def open_path(path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


# ----------------------------------------------------------------------------
# Screen area: choosing it, and showing it while it is being recorded
# ----------------------------------------------------------------------------
def to_physical(rect: QRect, screen) -> tuple:
    """Qt works in scaled units; the recorder needs real screen pixels."""
    g, ratio = screen.geometry(), screen.devicePixelRatio()
    return (g.x() + round((rect.x() - g.x()) * ratio), g.y() + round((rect.y() - g.y()) * ratio),
            round(rect.width() * ratio), round(rect.height() * ratio))


class RegionOverlay(QWidget):
    """Dims one screen and lets the user drag a rectangle on it."""

    def __init__(self, screen, on_done):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.screen_, self.on_done = screen, on_done
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(screen.geometry())
        self.start: QPoint | None = None
        self.rect_ = QRect()
        self.setMouseTracking(True)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 120))
        if not self.rect_.isNull():
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            p.fillRect(self.rect_, Qt.GlobalColor.transparent)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            p.setPen(QPen(QColor(C["red"]), 2))
            p.drawRect(self.rect_.adjusted(0, 0, -1, -1))
            p.setPen(QColor(C["white"]))
            p.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            p.drawText(self.rect_.left() + 4, max(16, self.rect_.top() - 6),
                       f"{self.rect_.width()} x {self.rect_.height()}")
        p.setPen(QColor(C["white"]))
        p.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        p.drawText(QRect(0, 40, self.width(), 70), Qt.AlignmentFlag.AlignHCenter,
                   "Drag to choose the area to record\n"
                   "Enter or double-click = this whole screen      Esc or right-click = cancel")

    def mousePressEvent(self, e) -> None:
        if e.button() == Qt.MouseButton.RightButton:
            self.on_done(None, None)
        elif e.button() == Qt.MouseButton.LeftButton:
            self.start = e.position().toPoint()
            self.rect_ = QRect(self.start, self.start)
            self.update()

    def mouseMoveEvent(self, e) -> None:
        if self.start is not None:
            self.rect_ = QRect(self.start, e.position().toPoint()).normalized()
            self.update()

    def mouseReleaseEvent(self, e) -> None:
        if e.button() != Qt.MouseButton.LeftButton or self.start is None:
            return
        self.rect_ = QRect(self.start, e.position().toPoint()).normalized()
        self.start = None
        if self.rect_.width() >= 40 and self.rect_.height() >= 40:
            self.on_done(self.rect_.translated(self.geometry().topLeft()), self.screen_)
        else:
            self.rect_ = QRect()
            self.update()

    def mouseDoubleClickEvent(self, _e) -> None:
        self.on_done(self.screen_.geometry(), self.screen_)

    def keyPressEvent(self, e) -> None:
        if e.key() == Qt.Key.Key_Escape:
            self.on_done(None, None)
        elif e.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.on_done(self.screen_.geometry(), self.screen_)


class RecFrame:
    """A red frame around the recorded area plus a REC badge, visible for the whole recording."""

    def __init__(self, area: QRect, screen, stop_hint: str, size_text: str):
        self.widgets: list = []
        t = 3
        g = screen.geometry()
        x0 = area.left() - t if area.left() - t >= g.left() else area.left()
        y0 = area.top() - t if area.top() - t >= g.top() else area.top()
        x1 = area.right() + 1 if area.right() + 1 + t <= g.right() + 1 else area.right() + 1 - t
        y1 = area.bottom() + 1 if area.bottom() + 1 + t <= g.bottom() + 1 else area.bottom() + 1 - t
        for x, y, w, h in ((x0, y0, x1 + t - x0, t), (x0, y1, x1 + t - x0, t),
                           (x0, y0, t, y1 + t - y0), (x1, y0, t, y1 + t - y0)):
            self.widgets.append(self._strip(QRect(x, y, w, h)))
        self.tail = f"   {size_text}   stop: {stop_hint}"
        self.badge = QLabel()
        self._flags(self.badge)
        self.badge.setStyleSheet(f"background: {C['red']}; color: {C['white']}; font-weight: 700; "
                                 "font-size: 9pt; padding: 4px 10px;")
        self.tick(0)
        self.badge.adjustSize()
        by = y0 - self.badge.height() if y0 - self.badge.height() >= g.top() else y0 + t
        self.badge.move(x0, by)
        self.badge.show()
        exclude_from_capture(self.badge)
        self.widgets.append(self.badge)

    @staticmethod
    def _flags(w: QWidget) -> None:
        w.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

    def _strip(self, rect: QRect) -> QWidget:
        w = QWidget()
        self._flags(w)
        w.setStyleSheet(f"background: {C['red']};")
        w.setGeometry(rect)
        w.show()
        exclude_from_capture(w)
        return w

    def tick(self, seconds: float) -> None:
        self.badge.setText(f"REC  {fmt_time(seconds)}{self.tail}")
        self.badge.adjustSize()

    def close(self) -> None:
        for w in self.widgets:
            w.close()
        self.widgets = []


# ----------------------------------------------------------------------------
# Live page
# ----------------------------------------------------------------------------
class LivePage(QWidget):
    def __init__(self, app: "App"):
        super().__init__()
        self.app = app
        self.setObjectName("page")
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 16)
        box.setSpacing(8)
        box.addWidget(label("SESSION TITLE", "caption"))
        self.title = QLineEdit()
        self.title.setPlaceholderText("Meeting or class name (optional)")
        box.addWidget(self.title)
        box.addSpacing(6)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.notes_btn = button("Start notes", "play", "primary", app.toggle_notes)
        self.rec_btn = button("Record screen", "rec", "", app.toggle_record)
        self.mark_btn = button("Mark", "star", "", app.mark, "Mark this moment as important")
        self.mark_btn.setEnabled(False)
        row.addWidget(self.notes_btn, 2)
        row.addWidget(self.rec_btn, 2)
        row.addWidget(self.mark_btn, 1)
        box.addLayout(row)
        box.addSpacing(10)

        box.addWidget(label("LIVE TRANSCRIPT", "caption"))
        self.view = QTextEdit()
        self.view.setReadOnly(True)
        self.view.document().setDocumentMargin(14)
        self.view.setHtml(f'<p style="color:{C["muted"]}">Words spoken in your meeting appear here shortly '
                          "after you press Start notes.</p>")
        self._empty = True
        box.addWidget(self.view, 1)
        self.status = label("Ready.", "muted", wrap=True)
        box.addWidget(self.status)

    def add_line(self, line: str) -> None:
        if self._empty:
            self._empty = False
            self.view.clear()
        m = re.match(r"\[(\d\d:\d\d:\d\d)\] (.*)", line, re.S)
        if line.startswith("MARK "):
            text = html.escape(line[5:].strip())
            self.view.append(f'<p style="background:{C["red_bg"]}; color:{C["red_hi"]}; font-weight:600">'
                             f"&nbsp; {text} &nbsp;</p>")
        elif m:
            self.view.append(f'<p><span style="font-family:{MONO}; font-size:9pt; color:{C["purple_hi"]}">{m[1]}'
                             f"</span>&nbsp;&nbsp;&nbsp;{html.escape(m[2])}</p>")
        else:
            self.view.append(f"<p>{html.escape(line)}</p>")
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())


# ----------------------------------------------------------------------------
# Library page: notes list, reader, tutor
# ----------------------------------------------------------------------------
class Reader(QTextEdit):
    clicked = Signal(int)

    def __init__(self):
        super().__init__()
        self.setReadOnly(True)
        self.document().setDocumentMargin(26)

    def mouseReleaseEvent(self, e) -> None:
        super().mouseReleaseEvent(e)
        if not self.textCursor().hasSelection():
            self.clicked.emit(self.cursorForPosition(e.position().toPoint()).position())


class Tutor(QWidget):
    """Ask questions about the open notes; the local AI answers and can explain or quiz."""

    def __init__(self, app: "App", library: "LibraryPage"):
        super().__init__()
        self.app, self.library = app, library
        self.histories: dict = {}
        self.pending: tuple | None = None  # (question, partial answer)
        self.run_id = 0
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)
        box.addWidget(label("ASK YOUR NOTES", "caption"))
        self.model = label("", "muted", wrap=True)
        box.addWidget(self.model)
        self.view = QTextBrowser()
        self.view.setOpenLinks(False)
        self.view.document().setDocumentMargin(12)
        box.addWidget(self.view, 1)

        quick = QGridLayout()
        quick.setSpacing(6)
        for i, name in enumerate(llm.QUICK):
            quick.addWidget(button(name, None, "small", lambda n=name: self.ask(llm.QUICK[n], shown=n)), i // 2, i % 2)
        box.addLayout(quick)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask anything about these notes")
        self.input.returnPressed.connect(lambda: self.ask(self.input.text()))
        self.send_btn = button("", "send", "accent", lambda: self.ask(self.input.text()), "Send")
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        box.addLayout(row)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.regen_btn = button("Regenerate", "refresh", "small", self.regenerate, "Answer the last question again")
        self.stop_btn = button("Stop", "stop", "small", self.stop)
        self.copy_btn = button("Copy", "copy", "small", self.copy_answer, "Copy the last answer")
        for b in (self.regen_btn, self.stop_btn, self.copy_btn):
            row.addWidget(b)
        row.addStretch(1)
        box.addLayout(row)
        self.refresh()

    # -- state -----------------------------------------------------------------
    def history(self) -> list:
        return self.histories.setdefault(str(self.library.path), [])

    def refresh(self) -> None:
        state = llm.status(self.app.cfg)
        if state["engine"]:
            self.model.setText(f"Local AI: {state['model']} ({state['engine']}). Runs on this PC.")
        else:
            self.model.setText("Local AI is not installed yet. Open the System page and press Install local AI.")
        busy = self.pending is not None
        has_notes = self.library.path is not None
        self.send_btn.setEnabled(not busy and has_notes)
        self.input.setEnabled(has_notes)
        self.regen_btn.setEnabled(not busy and bool(self.history()) if has_notes else False)
        self.stop_btn.setEnabled(busy)
        self.copy_btn.setEnabled(bool(self.history()) if has_notes else False)
        self.render()

    def render(self) -> None:
        parts = []
        turns = list(self.history()) if self.library.path is not None else []
        if self.pending is not None:
            turns.append(self.pending)
        if not turns:
            parts.append(f'<p style="color:{C["muted"]}">Ask a question about the open notes, or press one of '
                         "the buttons below. The answer is written from your notes by the AI on this PC.</p>")
        for question, answer in turns:
            parts.append(f'<p style="color:{C["muted"]}; font-size:8pt; font-weight:700; margin-top:14px">YOU</p>'
                         f"<p>{html.escape(question)}</p>"
                         f'<p style="color:{C["purple_hi"]}; font-size:8pt; font-weight:700; margin-top:10px">'
                         f"{APP_NAME.upper()}</p>")
            parts.append(md_to_html(answer) if answer else f'<p style="color:{C["muted"]}">Thinking...</p>')
        self.view.setHtml("".join(parts))
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    # -- actions ----------------------------------------------------------------
    def ask(self, question: str, shown: str | None = None, creative: bool = False) -> None:
        question = question.strip()
        if not question or self.pending is not None or self.library.path is None:
            return
        if not llm.ready(self.app.cfg):
            QMessageBox.information(self, APP_NAME, "The local AI is not installed yet.\n\nOpen the System page "
                                                    "and press Install local AI (one time).")
            return
        self.input.clear()
        self.run_id += 1
        run, path = self.run_id, self.library.path
        shown = shown or question
        self.pending = (shown, "")
        self.refresh()
        notes_text = path.read_text(encoding="utf-8")
        history = [(q, a) for q, a in self.history()]
        emit = self.app.bridge.event.emit

        def work() -> None:
            try:
                answer = llm.ask(self.app.cfg, notes_text, history, question,
                                 on_token=lambda piece: emit("ai_token", (run, piece)),
                                 cancelled=lambda: run != self.run_id,
                                 say=lambda text: emit("ai_say", (run, text)), creative=creative)
                emit("ai_done", (run, str(path), shown, answer))
            except Exception as exc:
                log.exception("the tutor failed")
                emit("ai_error", (run, str(exc)))

        threading.Thread(target=work, daemon=True).start()

    def regenerate(self) -> None:
        hist = self.history()
        if hist and self.pending is None:
            question, _old = hist.pop()
            full = llm.QUICK.get(question, question)
            self.ask(full, shown=question, creative=True)

    def stop(self) -> None:
        if self.pending is not None:
            shown, partial = self.pending
            self.run_id += 1  # the worker sees this and stops reading
            if partial.strip():
                self.history().append((shown, partial.strip() + "\n\n(stopped)"))
            self.pending = None
            self.refresh()

    def copy_answer(self) -> None:
        hist = self.history()
        if hist:
            QGuiApplication.clipboard().setText(hist[-1][1])
            self.library.set_status("The last answer was copied.")

    def on_event(self, kind: str, payload) -> None:
        if payload[0] != self.run_id or self.pending is None:
            return
        if kind == "ai_token":
            self.pending = (self.pending[0], self.pending[1] + payload[1])
            self.render()
        elif kind == "ai_say":
            self.library.set_status(payload[1])
        elif kind == "ai_done":
            _run, path, shown, answer = payload
            self.histories.setdefault(path, []).append((shown, answer or "(no answer)"))
            self.pending = None
            self.library.set_status("")
            self.refresh()
        elif kind == "ai_error":
            self.pending = None
            self.refresh()
            QMessageBox.warning(self, APP_NAME, payload[1])


class LibraryPage(QWidget):
    def __init__(self, app: "App"):
        super().__init__()
        self.app = app
        self.setObjectName("page")
        self.files: list = []
        self.path: Path | None = None
        self.blocks: list = []
        self.start_block: int | None = None
        self.reading: int | None = None
        self.found: list = []
        self.busy = False
        self._formats()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 12)
        outer.setSpacing(10)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setHandleWidth(14)
        split.setChildrenCollapsible(False)
        outer.addWidget(split, 1)

        # notes list
        left = QWidget()
        lbox = QVBoxLayout(left)
        lbox.setContentsMargins(0, 0, 0, 0)
        lbox.setSpacing(8)
        head = QHBoxLayout()
        head.addWidget(label("NOTES", "caption"))
        head.addStretch(1)
        head.addWidget(button("", "refresh", "small", self.refresh, "Refresh the list"))
        lbox.addLayout(head)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._select)
        lbox.addWidget(self.list, 1)
        split.addWidget(left)

        # reader
        mid = QWidget()
        mbox = QVBoxLayout(mid)
        mbox.setContentsMargins(0, 0, 0, 0)
        mbox.setSpacing(8)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.brief_btn = button("Brief me", "bolt", "accent", self.brief, "Read the summary aloud")
        self.read_btn = button("Read aloud", "speaker", "", self.read_aloud, "Read from the top, or from the paragraph you clicked")
        self.stop_btn = button("Stop", "stop", "", self.stop_reading)
        self.sum_btn = button("Summarise", "summary", "", self.summarise, "Write the summary with the local AI")
        for b in (self.brief_btn, self.read_btn, self.stop_btn, self.sum_btn):
            bar.addWidget(b)
        bar.addStretch(1)
        mbox.addLayout(bar)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find in notes (Enter = next)")
        self.find.textChanged.connect(lambda _t: self._mark_matches())
        self.find.returnPressed.connect(self.find_next)
        bar.addWidget(self.find, 1)
        self.copy_btn = button("Copy", "copy", "", None, "Copy these notes")
        menu = QMenu(self.copy_btn)
        menu.addAction("Copy notes", lambda: self.copy("notes"))
        menu.addAction("Copy summary only", lambda: self.copy("summary"))
        menu.addAction("Copy as a prompt for another AI", lambda: self.copy("prompt"))
        self.copy_btn.setMenu(menu)
        bar.addWidget(self.copy_btn)
        self.export_btn = button("Export", "export", "", self.export, "Save as Markdown, text or a web page")
        bar.addWidget(self.export_btn)
        bar.addWidget(button("", "open", "", self.open_file, "Open the notes file"))
        self.tutor_btn = button("", "chat", "", self.toggle_tutor, "Show or hide the tutor (Ask your notes)")
        bar.addWidget(self.tutor_btn)
        mbox.addLayout(bar)
        self.reader = Reader()
        self.reader.clicked.connect(self._click)
        mbox.addWidget(self.reader, 1)
        split.addWidget(mid)

        # tutor
        self.tutor = Tutor(app, self)
        split.addWidget(self.tutor)
        self.left, self.mid, self.split = left, mid, split
        self.tutor_choice: bool | None = None  # None = automatic: shown when the window is wide enough
        self.tutor_wanted = True
        self._narrow: bool | None = None
        left.setMinimumWidth(160)
        mid.setMinimumWidth(310)
        self.tutor.setMinimumWidth(270)
        self.find.setMinimumWidth(70)
        split.setSizes([215, 490, 300])
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setStretchFactor(2, 0)

        self.status = label("", "muted", wrap=True)
        outer.addWidget(self.status)
        self.refresh()

    # -- fitting three columns into the window ---------------------------------------------
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange()

    def toggle_tutor(self) -> None:
        self.tutor_choice = not self.tutor_wanted
        self._arrange()

    def _arrange(self) -> None:
        """Wide window: list, reader and tutor side by side. Narrow window: the reader with either the
        list or the tutor, and short buttons, so nothing overlaps."""
        narrow = self.width() < 1000
        self.tutor_wanted = (not narrow) if self.tutor_choice is None else self.tutor_choice
        self.tutor.setVisible(self.tutor_wanted)
        self.left.setVisible(not (narrow and self.tutor_wanted))
        self.mid.setVisible(not (self.tutor_wanted and self.width() < 660))  # tiny window: tutor alone
        style_button(self.tutor_btn, "accent" if self.tutor_wanted else "", "chat")
        if narrow != self._narrow:
            self._narrow = narrow
            for b, icon, text, kind in ((self.read_btn, "speaker", "Read aloud", ""), (self.stop_btn, "stop", "Stop", ""),
                                        (self.sum_btn, "summary", "Summarise", ""), (self.copy_btn, "copy", "Copy", ""),
                                        (self.export_btn, "export", "Export", "")):
                style_button(b, kind, icon, "" if narrow else text)

    # -- text formats -------------------------------------------------------------
    def _formats(self) -> None:
        def char(size: float, colour: str = C["text"], bold: bool = False, mono: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setFontPointSize(size)
            f.setForeground(QColor(colour))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if mono:
                f.setFontFamilies(["Consolas", "Cascadia Mono", "DejaVu Sans Mono"])
            return f

        def block(top: int, bottom: int, left: int = 0, indent: int = 0) -> QTextBlockFormat:
            f = QTextBlockFormat()
            f.setTopMargin(top)
            f.setBottomMargin(bottom)
            f.setLeftMargin(left)
            f.setTextIndent(indent)
            f.setLineHeight(128, 1)  # proportional line height
            return f

        self.cf = dict(h1=char(19, bold=True), h2=char(12.5, C["purple_hi"], True), meta=char(9, C["muted"]),
                       ts=char(9, C["muted"], mono=True), body=char(11), bold=char(11, bold=True),
                       mark=char(10, C["red_hi"], True))
        self.cf["mark"].setBackground(QColor(C["red_bg"]))
        self.bf = dict(h1=block(0, 8), h2=block(18, 6), meta=block(0, 0), body=block(0, 8),
                       bullet=block(0, 5, 26, -16), para=block(0, 9, 92, -92), mark=block(2, 10), rule=block(8, 8))
        self.bf["para"].setTabPositions([QTextOption.Tab(92, QTextOption.TabType.LeftTab)])
        self.bf["bullet"].setTabPositions([QTextOption.Tab(16, QTextOption.TabType.LeftTab)])

    # -- list -----------------------------------------------------------------------
    @staticmethod
    def _label(path: Path) -> str:
        m = re.match(r"(\d{4})-(\d\d)-(\d\d)_(\d\d)-(\d\d)_(.*)", path.stem)
        if not m:
            return path.stem
        when = dt.datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4]), int(m[5]))
        return f"{m[6].replace('_', ' ')}\n{when:%d %b %Y, %H:%M}"

    def refresh(self, reload: bool = True) -> None:
        keep = str(self.path) if self.path else None
        try:
            self.files = sorted(notes_dir(self.app.cfg).glob("*.md"), key=lambda f: f.stat().st_mtime, reverse=True)
        except OSError:
            self.files = []
        self.list.blockSignals(True)
        self.list.clear()
        for f in self.files:
            self.list.addItem(QListWidgetItem(self._label(f)))
        index = next((i for i, f in enumerate(self.files) if str(f) == keep), 0)
        if self.files:
            self.list.setCurrentRow(index)
        self.list.blockSignals(False)
        if self.files:
            if reload or self.path != self.files[index]:
                self.show_notes(self.files[index])
        else:
            self.path = None
            self.blocks = []
            self.reader.setHtml(f'<p style="color:{C["muted"]}">No notes yet. Start notes on the Live page; '
                                "finished notes appear here.</p>")
            self.set_status("")
        self._buttons()
        self.tutor.refresh()

    def _select(self, row: int) -> None:
        if 0 <= row < len(self.files) and self.files[row] != self.path:
            self.stop_reading()
            self.tutor.stop()
            self.show_notes(self.files[row])
            self.tutor.refresh()

    def _buttons(self) -> None:
        has = self.path is not None
        for b in (self.brief_btn, self.read_btn, self.stop_btn, self.sum_btn, self.copy_btn):
            b.setEnabled(has and not (self.busy and b in (self.brief_btn, self.sum_btn)))

    # -- rendering ----------------------------------------------------------------------
    def show_notes(self, path: Path) -> None:
        self.path = path
        self.start_block = self.reading = None
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            text = f"# Could not open this file\n\n{exc}"
        doc = self.reader.document()
        doc.clear()
        cur = QTextCursor(doc)
        self.blocks = []
        first = True

        def add(kind: str, pieces: list, speak: str, section: str) -> None:
            nonlocal first
            if not first:
                cur.insertBlock()
            first = False
            cur.setBlockFormat(self.bf[kind])
            start = cur.position()
            for txt, fmt in pieces:
                cur.insertText(txt, self.cf[fmt])
            self.blocks.append(dict(start=start, end=cur.position(), speak=speak, section=section))

        def inline(s: str) -> list:
            return [(part, "bold" if i % 2 else "body") for i, part in enumerate(s.split("**")) if part]

        section = "head"
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.startswith("# "):
                add("h1", [(line[2:], "h1")], line[2:] + ".", section)
            elif line.startswith("## "):
                section = line[3:].strip().lower()
                add("h2", [(line[3:], "h2")], line[3:] + ".", section)
            elif line == "---":
                section = "foot"
                add("rule", [("", "meta")], "", section)
            elif section == "foot" or (section == "head" and line.startswith("- ") and line[2:].startswith(META_KEYS)):
                add("meta", [(line.lstrip("- "), "meta")], "", section)
            elif line.startswith(">"):
                text_ = line.lstrip("> ★").replace("**", "").strip()
                add("mark", [(f"  {text_}  ", "mark")], "Marked as important.", section)
            else:
                m = re.match(r"\*\*\[(\d\d:\d\d:\d\d)\]\*\*\s*(.*)", line)
                if m:
                    add("para", [(m[1] + "\t", "ts")] + inline(m[2]), m[2], section)
                elif line[:2] in ("- ", "* ", "• "):
                    add("bullet", [("-\t", "meta")] + inline(line[2:]), line[2:], section)
                else:
                    add("body", inline(line), line, section)
        self.reader.verticalScrollBar().setValue(0)
        has_summary = any(b["section"] == "summary" for b in self.blocks)
        self.sum_btn.setToolTip("Write the summary again with the local AI" if has_summary
                                else "Write the summary with the local AI")
        self.set_status("Click a paragraph, then Read aloud, to start listening from there.")
        self._buttons()
        self._mark_matches()

    def _selection(self, start: int, end: int, colour: str, full: bool = False):
        sel = QTextEdit.ExtraSelection()
        c = QTextCursor(self.reader.document())
        c.setPosition(start)
        c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        sel.cursor = c
        sel.format.setBackground(QColor(colour))
        if full:
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        return sel

    def _paint(self) -> None:
        sels = [self._selection(a, b, "#5A2A30") for a, b in self.found]
        if self.reading is not None and 0 <= self.reading < len(self.blocks):
            blk = self.blocks[self.reading]
            sels.insert(0, self._selection(blk["start"], max(blk["end"], blk["start"] + 1), C["purple_bg"], True))
        self.reader.setExtraSelections(sels)

    def _highlight(self, i: int | None) -> None:
        self.reading = i
        self._paint()
        if i is not None and 0 <= i < len(self.blocks):
            c = QTextCursor(self.reader.document())
            c.setPosition(self.blocks[i]["start"])
            self.reader.setTextCursor(c)
            self.reader.ensureCursorVisible()

    def _click(self, pos: int) -> None:
        for i, b in enumerate(self.blocks):
            if b["start"] <= pos <= b["end"]:
                self.start_block = i
                self.reading = i
                self._paint()
                return

    # -- find ---------------------------------------------------------------------------
    def _mark_matches(self) -> int:
        word = self.find.text().strip()
        self.found = []
        doc = self.reader.document()
        pos = 0
        while word:
            c = doc.find(word, pos)
            if c.isNull():
                break
            self.found.append((c.selectionStart(), c.selectionEnd()))
            pos = c.selectionEnd()
        self._paint()
        self._find_at = -1
        if word:
            n = len(self.found)
            self.set_status(f'{n} match{"es" if n != 1 else ""} for "{word}". Press Enter for the next one.')
        return len(self.found)

    def find_next(self) -> None:
        if not self.found:
            return
        self._find_at = (getattr(self, "_find_at", -1) + 1) % len(self.found)
        c = QTextCursor(self.reader.document())
        c.setPosition(self.found[self._find_at][0])
        self.reader.setTextCursor(c)
        self.reader.ensureCursorVisible()

    # -- listening ------------------------------------------------------------------------
    def _read(self, indices: list) -> None:
        if self.app.session is not None:
            QMessageBox.information(self, APP_NAME, "Stop notes first.\n\nWhile notes are running, BeMyPen would "
                                                    "hear its own voice through the speakers and write it down.")
            return
        items = [(i, self.blocks[i]["speak"]) for i in indices if self.blocks[i]["speak"]]
        if items:
            self.set_status("Preparing the voice...")
            self.app.speaker.speak(items)

    def read_aloud(self) -> None:
        self._read(list(range(self.start_block or 0, len(self.blocks))))

    def brief(self) -> None:
        """Tell me what was there: read the summary, writing it first if needed."""
        summary = [i for i, b in enumerate(self.blocks) if b["section"] == "summary"]
        if len(summary) > 1:
            self._read(summary)
        else:
            self.summarise(then_read=True)

    def stop_reading(self) -> None:
        self.app.speaker.stop()
        self._highlight(None)
        self.set_status("")

    def on_tts(self, kind: str, payload) -> None:
        if kind == "tts_pos":
            self._highlight(payload)
        elif kind == "tts_done":
            self._highlight(None)
            self.set_status("Finished reading.")
        elif kind == "tts_status":
            self.set_status(payload)

    # -- summary -----------------------------------------------------------------------------
    def summarise(self, then_read: bool = False) -> None:
        if self.path is None or self.busy:
            return
        path = self.path
        if self.app.session is not None and self.app.session.path == path:
            QMessageBox.information(self, APP_NAME, "These notes are still being written. Stop notes first.")
            return
        if not llm.ready(self.app.cfg):
            text = ("A summary needs the local AI, which is not installed yet.\n\n"
                    "Open the System page and press Install local AI (one time).")
            if then_read:
                ask = QMessageBox.question(self, APP_NAME, text + "\n\nRead the full notes aloud for now?")
                if ask == QMessageBox.StandardButton.Yes:
                    self.read_aloud()
            else:
                QMessageBox.information(self, APP_NAME, text)
            return
        self.busy = True
        self._buttons()
        self.set_status("Writing the summary with the local AI. This can take a minute...")
        emit = self.app.bridge.event.emit

        def work() -> None:
            ok = False
            try:
                ok = llm.resummarize(self.app.cfg, path, lambda text: emit("lib_status", text))
            except Exception:
                log.exception("summary failed")
            emit("summary_done", (str(path), ok, then_read))

        threading.Thread(target=work, daemon=True).start()

    def summary_done(self, path: str, ok: bool, then_read: bool) -> None:
        self.busy = False
        self._buttons()
        if not ok:
            self.set_status("No summary was written (the notes may be too short, or the local AI did not answer).")
            return
        if self.path is not None and str(self.path) == path:
            self.show_notes(self.path)
            self.set_status("Summary added.")
            if then_read:
                self._read([i for i, b in enumerate(self.blocks) if b["section"] == "summary"])

    # -- copy / export --------------------------------------------------------------------------
    def copy(self, what: str) -> None:
        if self.path is None:
            return
        text = self.path.read_text(encoding="utf-8")
        if what == "summary":
            _h, summary, _t, _f = core.split_notes(text)
            if not summary:
                self.set_status("These notes have no summary yet. Press Summarise first.")
                return
            text, done = summary + "\n", "The summary was copied."
        elif what == "prompt":
            text, done = llm.as_prompt(text), "Copied with a short instruction. Paste it into any AI chat."
        else:
            done = "The notes were copied."
        QGuiApplication.clipboard().setText(text)
        self.set_status(done)

    def export(self) -> None:
        if self.path is None:
            return
        target, chosen = QFileDialog.getSaveFileName(
            self, "Export notes", str(Path.home() / self.path.stem),
            "Markdown (*.md);;Plain text (*.txt);;Web page (*.html)")
        if target:
            self.export_to(Path(target), chosen)

    def export_to(self, target: Path, chosen: str = "") -> None:
        text = self.path.read_text(encoding="utf-8")
        if not target.suffix:
            target = target.with_suffix(".txt" if "txt" in chosen else ".html" if "html" in chosen else ".md")
        kind = target.suffix.lower()
        data = core.notes_plain(text) if kind == ".txt" else core.notes_html(text) if kind in (".html", ".htm") else text
        target.write_text(data, encoding="utf-8")
        self.set_status(f"Exported to {target}")

    def open_file(self) -> None:
        if self.path:
            open_path(self.path)

    def set_status(self, text: str) -> None:
        self.status.setText(text)


# ----------------------------------------------------------------------------
# System page
# ----------------------------------------------------------------------------
class SystemPage(QWidget):
    def __init__(self, app: "App"):
        super().__init__()
        self.app = app
        self.setObjectName("page")
        self.installing = False
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 16)
        box.setSpacing(12)

        card, grid = self._card("STATUS")
        self.values = {}
        for row, key in enumerate(("Version", "Speech to text", "Reading voice", "Local AI", "BeMyPen folder")):
            grid.addWidget(label(key, "muted"), row, 0)
            self.values[key] = label("", "value", wrap=True)
            grid.addWidget(self.values[key], row, 1)
        grid.setColumnMinimumWidth(0, 150)
        grid.setColumnStretch(1, 1)
        box.addWidget(card)

        card, grid = self._card("LOCAL AI (SUMMARIES AND TUTOR)")
        text = ("The AI runs inside BeMyPen with the llama.cpp engine. It uses your graphics card and your "
                "normal memory (RAM) together, so models bigger than the card still run. Pick one model:")
        grid.addWidget(label(text, "muted", wrap=True), 0, 0, 1, 2)
        small, large = llm.MODELS["small"], llm.MODELS["large"]
        self.small_btn = button(f"Install local AI - {small['name']} ({small['size_gb']} GB)", "download", "primary",
                                lambda: self.install("small"))
        self.large_btn = button(f"Install bigger model - {large['name']} ({large['size_gb']} GB)", "download", "",
                                lambda: self.install("large"))
        grid.addWidget(self.small_btn, 1, 0)
        grid.addWidget(label(small["note"], "muted", wrap=True), 1, 1)
        grid.addWidget(self.large_btn, 2, 0)
        grid.addWidget(label(large["note"], "muted", wrap=True), 2, 1)
        grid.addWidget(label("Any other .gguf model file works too: put it in the models/llm folder and press "
                             "Check again.", "muted", wrap=True), 3, 0, 1, 2)
        self.progress = label("", "value", wrap=True)
        grid.addWidget(self.progress, 4, 0, 1, 2)
        grid.setColumnStretch(1, 1)
        box.addWidget(card)

        card, grid = self._card("HOTKEYS")
        hk = app.cfg["hotkeys"]
        names = (("Show or hide BeMyPen", "show_hide"), ("Start or stop notes", "notes"),
                 ("Start or stop screen recording", "record"), ("Mark this moment", "mark"), ("Open the library", "library"))
        for row, (name, key) in enumerate(names):
            grid.addWidget(label(name, "muted"), row, 0)
            grid.addWidget(label(hotkey_label(hk.get(key, "")), "value"), row, 1)
        grid.setColumnMinimumWidth(0, 240)
        grid.setColumnStretch(1, 1)
        box.addWidget(card)

        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(button("Check again", "refresh", "", self.refresh))
        row.addWidget(button("Notes", "folder", "", lambda: open_path(notes_dir(app.cfg)), "Open the notes folder"))
        row.addWidget(button("Models", "folder", "", lambda: open_path(core.MODELS_DIR), "Open the folder with all AI models"))
        row.addWidget(button("Classroom", "folder", "", lambda: open_path(core.CLASS_DIR), "Open the classroom folder"))
        row.addWidget(button("Settings file", "open", "", lambda: open_path(core.DATA_DIR / "config.json")))
        row.addStretch(1)
        box.addLayout(row)
        box.addStretch(1)  # the values are filled in when the page is opened (MainWindow.show_page)

    @staticmethod
    def _card(title: str):
        card = QWidget()
        card.setObjectName("card")
        outer = QVBoxLayout(card)
        outer.setContentsMargins(18, 14, 18, 16)
        outer.setSpacing(10)
        outer.addWidget(label(title, "caption"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        outer.addLayout(grid)
        return card, grid

    def refresh(self) -> None:
        from . import tts
        cfg = self.app.cfg
        self.values["Version"].setText(f"{APP_NAME} V{__version__} by {AUTHOR}")
        want = str(cfg.get("device") or "auto")
        if want == "cpu":
            where = "processor (set in settings)"
        else:
            usable, why = core.gpu_status()
            where = "NVIDIA graphics card" if usable else f"processor ({why})"
        self.values["Speech to text"].setText(f"model \"{cfg['model']}\" on the {where}")
        import importlib.util
        if importlib.util.find_spec("kokoro_onnx") is not None:
            voice = "natural voice installed" if tts.files_ready() else "natural voice, downloads on first use (340 MB)"
        else:
            voice = "basic Windows voice (natural voice needs Python 3.11 to 3.13)"
        self.values["Reading voice"].setText(voice)
        self.values["Local AI"].setText(llm.status(cfg)["detail"])
        self.values["BeMyPen folder"].setText(str(core.HOME))
        self.small_btn.setEnabled(not self.installing)
        self.large_btn.setEnabled(not self.installing)

    def install(self, key: str) -> None:
        if self.installing:
            return
        info = llm.MODELS[key]
        ask = QMessageBox.question(
            self, APP_NAME, f"Download the AI engine and the model {info['name']} ({info['size_gb']} GB)?\n\n"
                            "They are saved in the models folder on this PC. After the download the AI works "
                            "without the internet.")
        if ask != QMessageBox.StandardButton.Yes:
            return
        self.installing = True
        self.refresh()
        emit = self.app.bridge.event.emit

        def work() -> None:
            from . import setup_ai
            try:
                setup_ai.install(key, lambda text: emit("install_say", text), engine=llm.find_server() is None)
                emit("install_done", "")
            except Exception as exc:
                log.exception("local AI install failed")
                emit("install_done", str(exc))

        threading.Thread(target=work, daemon=True).start()

    def on_event(self, kind: str, payload) -> None:
        if kind == "install_say":
            self.progress.setText(payload)
        elif kind == "install_done":
            self.installing = False
            if payload:
                self.progress.setText(f"Could not finish: {payload}")
            self.refresh()
            self.app.window.library.tutor.refresh()


# ----------------------------------------------------------------------------
# AI web page screen: link, on/off, memory, start with Windows
# ----------------------------------------------------------------------------
def autostart_link() -> Path | None:
    base = os.environ.get("APPDATA")
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "BeMyPen.lnk" if base else None


class WebPage(QWidget):
    def __init__(self, app: "App"):
        super().__init__()
        self.app = app
        self.setObjectName("page")
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 20, 24, 16)
        box.setSpacing(12)

        card, grid = SystemPage._card("LOCAL AI WEB PAGE")
        grid.addWidget(label("A page in your own browser with a chat, an incognito chat and the Classroom with "
                             "Teacher. It is served only to this PC and works while BeMyPen is running, also when "
                             "BeMyPen is hidden in the tray. Type this address into your browser:", "muted", wrap=True), 0, 0, 1, 4)
        self.link = label("", "link")
        self.link.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        grid.addWidget(self.link, 1, 0, 1, 4)
        self.state = label("", "muted", wrap=True)
        grid.addWidget(self.state, 2, 0, 1, 4)
        self.open_btn = button("Open in browser", "globe", "primary", app.open_web)
        self.copy_btn = button("Copy link", "copy", "", self.copy_link)
        self.power_btn = button("Turn off", "power", "", app.toggle_web)
        grid.addWidget(self.open_btn, 3, 0)
        grid.addWidget(self.copy_btn, 3, 1)
        grid.addWidget(self.power_btn, 3, 2)
        grid.setColumnStretch(3, 1)
        box.addWidget(card)

        card, grid = SystemPage._card("WHAT IS ON THE PAGE")
        for row, (name, text) in enumerate((
                ("Chat", "Programming help and everyday questions. Chats are saved in a list."),
                ("Incognito", "The same chat, but nothing is saved. It is gone when you close the page."),
                ("Classroom", "Give Teacher your own files (PDF, Word, PowerPoint, text, your notes). Teacher "
                              "teaches from them, answers questions and quizzes you."),
                ("Models", "See the AI models on this PC, pick one, or add any model from a link."))):
            grid.addWidget(label(name, "value"), row, 0)
            grid.addWidget(label(text, "muted", wrap=True), row, 1)
        grid.setColumnMinimumWidth(0, 110)
        grid.setColumnStretch(1, 1)
        box.addWidget(card)

        card, grid = SystemPage._card("MEMORY")
        self.engine = label("", "value", wrap=True)
        grid.addWidget(self.engine, 0, 0, 1, 2)
        grid.addWidget(label("The AI model is loaded only when you ask something and is unloaded by itself after "
                             "some idle minutes. Turning the web page off stops the page; Unload frees the "
                             "model's memory at once.", "muted", wrap=True), 1, 0, 1, 2)
        self.unload_btn = button("Unload AI now", "power", "", self.unload)
        grid.addWidget(self.unload_btn, 2, 0)
        grid.setColumnStretch(1, 1)
        box.addWidget(card)

        card, grid = SystemPage._card("START WITH WINDOWS")
        self.auto_state = label("", "value", wrap=True)
        grid.addWidget(self.auto_state, 0, 0, 1, 2)
        grid.addWidget(label("When this is on, BeMyPen starts hidden in the tray when you sign in, so the web page "
                             "address works straight away.", "muted", wrap=True), 1, 0, 1, 2)
        self.auto_btn = button("Turn on", "power", "", self.toggle_autostart)
        grid.addWidget(self.auto_btn, 2, 0)
        grid.setColumnStretch(1, 1)
        box.addWidget(card)
        box.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        hub = self.app.hub
        self.link.setText(hub.url)
        if hub.running:
            self.state.setText("The page is ON.")
        else:
            self.state.setText(hub.error or "The page is OFF. Nothing is running in the background for it.")
        style_button(self.power_btn, "", "power", "Turn off" if hub.running else "Turn on")
        self.open_btn.setEnabled(True)
        state = llm.status(self.app.cfg)
        if llm.ENGINE.running:
            self.engine.setText(f"AI model loaded in memory: {llm.ENGINE.model_name}")
        elif state["engine"]:
            self.engine.setText(f"AI model not loaded, uses no memory right now ({state['model']}).")
        else:
            self.engine.setText("Local AI is not installed yet (System page: Install local AI).")
        self.unload_btn.setEnabled(llm.ENGINE.running)
        link = autostart_link()
        if not IS_WIN or link is None:
            self.auto_state.setText("Only available on Windows.")
            self.auto_btn.setEnabled(False)
        else:
            on = link.exists()
            self.auto_state.setText("BeMyPen starts with Windows." if on else "BeMyPen does not start with Windows.")
            style_button(self.auto_btn, "", "power", "Turn off" if on else "Turn on")

    def copy_link(self) -> None:
        QGuiApplication.clipboard().setText(self.app.hub.url)
        self.state.setText("The link was copied. Paste it into your browser's address bar.")

    def unload(self) -> None:
        llm.ENGINE.stop()
        self.refresh()

    def toggle_autostart(self) -> None:
        link = autostart_link()
        if link is None:
            return
        action = "autostart-off" if link.exists() else "autostart-on"
        try:
            subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                            str(core.ROOT / "scripts" / "shortcuts.ps1"), "-Action", action],
                           timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception:
            log.exception("could not change the autostart shortcut")
        self.refresh()


# ----------------------------------------------------------------------------
# Main window
# ----------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self, app: "App"):
        super().__init__()
        self.app = app
        self.setWindowTitle(f"{APP_NAME} V{__version__}")
        self.setWindowIcon(icons.logo_icon())
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        side = QWidget()
        side.setObjectName("side")
        side.setFixedWidth(208)
        sbox = QVBoxLayout(side)
        sbox.setContentsMargins(0, 0, 0, 14)
        sbox.setSpacing(2)
        brandbar = QWidget()
        brandbar.setObjectName("brandbar")
        brand = QHBoxLayout(brandbar)
        brand.setContentsMargins(14, 14, 12, 14)
        brand.setSpacing(10)
        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(2))
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(label(APP_NAME, "brand"))
        names.addWidget(label(f"by {AUTHOR}", "muted"))
        brand.addLayout(names)
        brand.addStretch(1)
        sbox.addWidget(brandbar)
        sbox.addSpacing(8)

        self.nav: dict = {}
        for key, text, icon in (("live", "Live notes", "live"), ("library", "Library", "library"),
                                ("web", "AI web page", "globe"), ("system", "System", "system")):
            b = button("  " + text, icon, "nav", lambda k=key: self.show_page(k))
            b.setCheckable(True)
            self.nav[key] = b
            sbox.addWidget(b)
        sbox.addStretch(1)
        sbox.addWidget(button("  User guide", "help", "nav", app.open_guide))
        sbox.addWidget(button("  Notes folder", "folder", "nav", app.open_folder))
        sbox.addWidget(button("  Hide to tray", "hide", "nav", app.hide))
        sbox.addWidget(button("  Quit", "close", "nav", app.quit))
        version = label(f"V{__version__}", "muted")
        version.setContentsMargins(19, 10, 0, 0)
        sbox.addWidget(version)
        row.addWidget(side)

        main = QVBoxLayout()
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(0)
        top = QWidget()
        top.setObjectName("topbar")
        tbox = QHBoxLayout(top)
        tbox.setContentsMargins(24, 14, 24, 14)
        self.title = label("", "title")
        tbox.addWidget(self.title)
        tbox.addStretch(1)
        self.rec_chip = Chip("rec", C["red"])
        self.listen_chip = Chip("live", C["purple_hi"])
        self.idle_chip = Chip("stop", C["muted"])
        for chip in (self.rec_chip, self.listen_chip, self.idle_chip):
            tbox.addWidget(chip)
            tbox.addSpacing(10)
        main.addWidget(top)
        self.stack = QStackedWidget()
        self.live = LivePage(app)
        self.library = LibraryPage(app)
        self.system = SystemPage(app)
        self.webpage = WebPage(app)

        def scrolled(page: QWidget) -> QScrollArea:  # tall pages scroll instead of being squeezed
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setWidget(page)
            return area

        self.pages = {"live": (self.live, "Live notes"), "library": (self.library, "Library"),
                      "web": (scrolled(self.webpage), "AI web page"), "system": (scrolled(self.system), "System")}
        for page, _title in self.pages.values():
            self.stack.addWidget(page)
        main.addWidget(self.stack, 1)
        row.addLayout(main, 1)
        self.show_page("live")
        self.fit_to_screen()

    def fit_to_screen(self) -> None:
        """Size the window so it fits the screen it is on, and put it in the middle of that screen."""
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        width = max(640, min(1280, area.width() - 40))
        height = max(420, min(800, area.height() - 70))  # leaves room for the title bar
        self.setMinimumSize(min(900, width), min(540, height))
        self.resize(width, height)
        self.move(area.x() + (area.width() - width) // 2, area.y() + max(0, (area.height() - height - 30) // 2))

    def on_a_screen(self) -> bool:
        centre = self.frameGeometry().center()
        return any(screen.availableGeometry().contains(centre) for screen in QGuiApplication.screens())

    def show_page(self, key: str) -> None:
        page, title = self.pages[key]
        self.stack.setCurrentWidget(page)
        self.title.setText(title)
        for name, b in self.nav.items():
            b.setChecked(name == key)
        if key == "library":
            self.library.refresh(reload=False)
        elif key == "system":
            self.system.refresh()
        elif key == "web":
            self.webpage.refresh()

    def closeEvent(self, event) -> None:
        if self.app.quitting:
            event.accept()
        else:  # the X button only hides; Quit really closes
            event.ignore()
            self.app.hide()


# ----------------------------------------------------------------------------
# Application controller: sessions, tray, hotkeys
# ----------------------------------------------------------------------------
class App:
    def __init__(self, cfg: dict, qt: QApplication):
        from .tts import Speaker
        self.cfg, self.qt = cfg, qt
        self.bridge = Bridge()
        self.bridge.event.connect(self._on_event)
        self.capture = core.AudioCapture()
        self.speaker = Speaker(cfg, self.emit)
        self.session = None
        self.recorder = None
        self.rec_frame: RecFrame | None = None
        self.rec_started = 0.0
        self.overlays: list = []
        self.workers: list = []
        self.tray = None
        self.hotkeys = None
        self.quitting = False
        from .web import Hub
        self.hub = Hub(cfg)
        if (cfg.get("web") or {}).get("enabled", True):
            self.hub.start()
        self.window = MainWindow(self)
        if cfg.get("always_on_top"):
            self.window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
        self._start_tray()
        self._start_hotkeys()
        self.timer = QTimer()
        self.timer.timeout.connect(self._tick)
        self.timer.start(250)
        self._tick()

    # -- events from worker threads ---------------------------------------------------
    def emit(self, kind: str, payload) -> None:
        self.bridge.event.emit(kind, payload)

    def post(self, fn) -> None:
        self.bridge.event.emit("call", fn)

    def _on_event(self, kind: str, payload) -> None:
        try:
            w = self.window
            if kind == "call":
                payload()
            elif kind == "text":
                w.live.add_line(payload)
            elif kind == "status":
                self.set_status(payload)
            elif kind.startswith("tts"):
                w.library.on_tts(kind, payload)
            elif kind.startswith("ai_"):
                w.library.tutor.on_event(kind, payload)
            elif kind == "lib_status":
                w.library.set_status(payload)
            elif kind == "summary_done":
                w.library.summary_done(*payload)
            elif kind.startswith("install_"):
                w.system.on_event(kind, payload)
            elif kind == "failed":
                session, message = payload
                if self.session is session:
                    session.stop()
                    self.session = None
                    self.set_status("Notes stopped.")
                    self._refresh()
                QMessageBox.critical(w, APP_NAME, message)
            elif kind == "done":
                self.set_status(f"Notes saved: {Path(payload).name}")
                w.library.refresh(reload=False)
        except Exception:
            log.exception("window event %s", kind)

    def set_status(self, text: str) -> None:
        self.window.live.status.setText(text)

    def _tick(self) -> None:
        w = self.window
        w.listen_chip.set(f"LISTENING  {fmt_time(self.session.elapsed())}" if self.session else "")
        if self.recorder is not None:
            seconds = time.monotonic() - self.rec_started
            w.rec_chip.set(f"REC  {fmt_time(seconds)}")
            if self.rec_frame is not None:
                self.rec_frame.tick(seconds)
        else:
            w.rec_chip.set("")
        w.idle_chip.set("" if (self.session or self.recorder) else "IDLE")
        llm.ENGINE.stop_if_idle(self.cfg)
        self._ticks = getattr(self, "_ticks", 0) + 1
        if self._ticks % 8 == 0 and w.stack.currentWidget() is w.pages["web"][0]:
            w.webpage.refresh()  # keeps "loaded / not loaded" up to date while the screen is open

    # -- window ---------------------------------------------------------------------------
    def hide(self) -> None:
        self.window.hide()

    def show(self) -> None:
        self.window.showNormal()
        if not self.window.on_a_screen():  # e.g. a second monitor was unplugged
            self.window.fit_to_screen()
        self.window.raise_()
        self.window.activateWindow()

    # -- the local AI web page -----------------------------------------------------------
    def open_web(self) -> None:
        if not self.hub.running and not self.toggle_web():
            return
        QDesktopServices.openUrl(QUrl(self.hub.url))

    def toggle_web(self) -> bool:
        """Switch the web page on or off and remember the choice. Returns True when it is on afterwards."""
        if self.hub.running:
            self.hub.stop()
        elif not self.hub.start():
            QMessageBox.warning(self.window, APP_NAME, self.hub.error)
        self.cfg.setdefault("web", {})["enabled"] = self.hub.running
        core.save_config(self.cfg)
        self.window.webpage.refresh()
        if self.tray is not None:
            self.tray_web.setText("Turn the AI web page off" if self.hub.running else "Turn the AI web page on")
        return self.hub.running

    def toggle_window(self) -> None:
        if self.window.isVisible() and not self.window.isMinimized():
            self.hide()
        else:
            self.show()

    def open_library(self) -> None:
        self.show()
        self.window.show_page("library")

    def open_guide(self) -> None:
        open_path(GUIDE)

    def open_folder(self) -> None:
        open_path(notes_dir(self.cfg))

    # -- notes ------------------------------------------------------------------------------
    def toggle_notes(self) -> None:
        if self.quitting:
            return
        if self.session is None:
            self.speaker.stop()  # never write down our own reading voice
            if not llm.ENGINE.busy:
                llm.ENGINE.stop()  # leave the graphics card to the speech model during the meeting
            title = self.window.live.title.text().strip() or "Meeting"
            session = core.NotesSession(self.cfg, self.capture, title, self.emit)
            try:
                session.start()
            except Exception as exc:
                log.exception("could not start notes")
                QMessageBox.critical(self.window, APP_NAME, f"Could not start notes:\n\n{exc}")
                return
            self.session = session
            self.workers.append(session.thread)
            self.set_status("Starting...")
        else:
            self.session.stop()
            self.session = None
            self.set_status("Finishing the notes...")
        self._refresh()

    def mark(self) -> None:
        if self.session is not None:
            self.session.mark()

    # -- screen recording ------------------------------------------------------------------------
    def toggle_record(self) -> None:
        if self.quitting or self.overlays:
            return
        if self.recorder is None:
            for screen in QGuiApplication.screens():
                overlay = RegionOverlay(screen, self._area_chosen)
                overlay.show()
                self.overlays.append(overlay)
            if self.overlays:
                self.overlays[0].activateWindow()
                self.overlays[0].setFocus()
        else:
            recorder, self.recorder = self.recorder, None
            if self.rec_frame is not None:
                self.rec_frame.close()
                self.rec_frame = None
            try:
                recorder.stop()
                self.workers.append(recorder.thread)
            except Exception:
                log.exception("stopping the screen recording")
            self._refresh()

    def _area_chosen(self, area: QRect | None, screen) -> None:
        overlays, self.overlays = self.overlays, []
        for overlay in overlays:
            overlay.close()
        if area is None:
            return
        region = to_physical(area, screen)
        recorder = core.ScreenRecorder(self.cfg, self.capture, self.emit)
        try:
            recorder.start(region)
        except Exception as exc:
            log.exception("could not start the screen recording")
            QMessageBox.critical(self.window, APP_NAME, f"Could not start the screen recording:\n\n{exc}")
            return
        self.recorder = recorder
        self.rec_started = time.monotonic()
        try:
            size = f"{region[2] - region[2] % 2} x {region[3] - region[3] % 2}"
            self.rec_frame = RecFrame(area, screen, hotkey_label(self.cfg["hotkeys"].get("record", "")), size)
        except Exception:
            log.exception("could not draw the recording frame")
        self.set_status("Recording the area inside the red frame. Press the record hotkey or button again to stop.")
        self._refresh()

    # -- shutting down --------------------------------------------------------------------------------
    def quit(self) -> None:
        if self.quitting:
            return
        self.speaker.stop()
        self.window.library.tutor.stop()
        if self.session is not None:
            self.toggle_notes()
        if self.recorder is not None:
            self.toggle_record()
        self.quitting = True
        self.set_status("Finishing... BeMyPen closes by itself when everything is saved.")
        self.window.show_page("live")
        self._wait_quit(time.monotonic() + 900)

    def _wait_quit(self, deadline: float) -> None:
        if any(t is not None and t.is_alive() for t in self.workers) and time.monotonic() < deadline:
            QTimer.singleShot(300, lambda: self._wait_quit(deadline))
            return
        self.timer.stop()
        for stopper in (getattr(self.hotkeys, "stop", None), self.capture.close, self.hub.stop, llm.ENGINE.stop):
            try:
                if stopper:
                    stopper()
            except Exception:
                log.exception("shutting down")
        if self.tray is not None:
            self.tray.hide()
        self.window.close()
        self.qt.quit()

    # -- tray icon and buttons ----------------------------------------------------------------------------
    def _start_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(icons.logo_icon(), self.qt)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.addAction("Show / hide BeMyPen", self.toggle_window)
        self.tray_notes = menu.addAction("Start notes", self.toggle_notes)
        self.tray_rec = menu.addAction("Record screen", self.toggle_record)
        menu.addAction("Mark this moment", self.mark)
        menu.addAction("Library", self.open_library)
        menu.addSeparator()
        menu.addAction("Open the AI web page", self.open_web)
        self.tray_web = menu.addAction("Turn the AI web page off" if self.hub.running else "Turn the AI web page on",
                                       self.toggle_web)
        menu.addSeparator()
        menu.addAction("User guide", self.open_guide)
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.toggle_window()
                                    if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def _refresh(self) -> None:
        """Bring buttons and the tray icon in line with what is running."""
        live = self.window.live
        if self.session is not None:
            style_button(live.notes_btn, "running", "stop", "Stop notes")
        else:
            style_button(live.notes_btn, "primary", "play", "Start notes")
        if self.recorder is not None:
            style_button(live.rec_btn, "running", "stop", "Stop recording")
        else:
            style_button(live.rec_btn, "", "rec", "Record screen")
        live.mark_btn.setEnabled(self.session is not None)
        dot = C["red"] if self.recorder else C["purple"] if self.session else None
        self.window.setWindowIcon(icons.logo_icon(dot))
        if self.tray is not None:
            self.tray.setIcon(icons.logo_icon(dot))
            self.tray.setToolTip(f"{APP_NAME} - recording screen" if self.recorder
                                 else f"{APP_NAME} - taking notes" if self.session else APP_NAME)
            self.tray_notes.setText("Stop notes" if self.session else "Start notes")
            self.tray_rec.setText("Stop screen recording" if self.recorder else "Record screen")
        self._tick()

    # -- hotkeys ----------------------------------------------------------------------------------------------
    def _start_hotkeys(self) -> None:
        try:
            from pynput import keyboard
            hk = self.cfg["hotkeys"]
            actions = {
                hk.get("show_hide"): self.toggle_window,
                hk.get("notes"): self.toggle_notes,
                hk.get("record"): self.toggle_record,
                hk.get("mark"): self.mark,
                hk.get("library"): self.open_library,
            }
            self.hotkeys = keyboard.GlobalHotKeys(
                {combo: (lambda fn=fn: self.post(fn)) for combo, fn in actions.items() if combo}
            )
            self.hotkeys.start()
        except Exception as exc:
            log.exception("hotkeys are not available")
            self.set_status(f"Hotkeys are off ({exc}). The buttons and the tray icon still work.")


def make_qt() -> QApplication:
    qt = QApplication.instance() or QApplication(sys.argv[:1])
    qt.setApplicationName(APP_NAME)
    qt.setApplicationDisplayName(APP_NAME)
    qt.setOrganizationName(AUTHOR)
    qt.setQuitOnLastWindowClosed(False)
    qt.setStyle("Fusion")
    qt.setStyleSheet(stylesheet())
    qt.setWindowIcon(icons.logo_icon())
    return qt


def run(cfg: dict, hidden: bool = False) -> None:
    qt = make_qt()
    app = App(cfg, qt)
    if not (hidden and app.tray is not None):  # --tray: start hidden next to the clock
        app.window.show()
    first = core.DATA_DIR / ".guide_shown"
    if not first.exists() and not os.environ.get("BEMYPEN_NO_GUIDE"):
        try:  # very first start on this PC: open the user guide once
            first.write_text(dt.datetime.now().isoformat(), encoding="utf-8")
            if not (core.DATA_DIR / ".installed_by_script").exists():
                app.open_guide()
        except OSError:
            pass
    qt.exec()

