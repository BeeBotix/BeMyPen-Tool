"""The windows, driven without a real screen: live notes, recording frame, library, tutor, system page.

Run with:  QT_QPA_PLATFORM=offscreen python tests/test_ui.py [folder for screenshots]
"""
import json
import os
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import helpers
from helpers import FakeCapture, Seg, burst

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from bemypen import core, llm, ui

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None


class FakeModel:
    def transcribe(self, audio, **kw):
        return [Seg(0.4, 2.0, "So today we continue with chapter four, and the main idea is that the rate of "
                              "change depends on the slope of the tangent at that point.")], None


class FakeRecorder:
    made = []

    def __init__(self, cfg, capture, emit):
        self.region, self.thread = None, threading.Thread(target=lambda: None)
        FakeRecorder.made.append(self)

    def start(self, region):
        self.region = region

    def stop(self):
        self.thread.start()


class FakeSpeaker:
    def __init__(self, emit):
        self.calls, self.stops, self.emit = [], 0, emit

    def speak(self, items):
        self.calls.append(items)
        self.emit("tts_status", "Reading aloud with the natural voice.")
        self.emit("tts_pos", items[min(1, len(items) - 1)][0])

    def stop(self):
        self.stops += 1


core.AudioCapture = FakeCapture
core.get_model = lambda cfg, status=None, force_cpu=False: FakeModel()
core.ScreenRecorder = FakeRecorder
helpers.install_fake_ai(llm)

cfg = helpers.fresh_config(core)
notes = core.notes_dir(cfg)
para = ("and then the teacher explained that the derivative at a point is the limit of the average rate of change "
        "as the interval shrinks to zero, which is why we draw the tangent line there. ")
(notes / "2026-12-22_10-00_Physics_waves.md").write_text(
    "# Physics waves\n\n- Date: Tuesday, 22 December 2026\n- Started: 10:00\n- Audio source: Speakers\n"
    "- Speech model: medium (runs on this PC)\n\n## Summary\n\n**Key points**\n- Waves carry energy, not matter.\n"
    "- Frequency times wavelength gives speed.\n\n**Action items / homework**\n- Read chapter 9 before Thursday.\n\n"
    "## Transcript\n\n" + "".join(
        f"**[00:{i:02d}:05]** Segment {i}: {para}\n\n" + ("> **[00:02:40] Marked as important**\n\n" if i == 2 else "")
        for i in range(12)) + "---\nEnded 10:52 · length 00:52:10\n", encoding="utf-8")
(notes / "2026-12-23_09-30_Team_standup.md").write_text(
    "# Team standup\n\n- Date: Wednesday, 23 December 2026\n- Started: 09:30\n\n## Transcript\n\n" + "".join(
        f"**[00:0{i}:10]** Update {i}: {para}\n\n" for i in range(5)) + "---\nEnded 09:45 · length 00:15:00\n",
    encoding="utf-8")
os.utime(notes / "2026-12-22_10-00_Physics_waves.md", (time.time() - 5000,) * 2)
os.utime(notes / "2026-12-23_09-30_Team_standup.md", (time.time() - 9000,) * 2)

qt = ui.make_qt()
app = ui.App(cfg, qt)
app.speaker = FakeSpeaker(app.emit)
w = app.window
w.show()
boxes = []
QMessageBox.information = staticmethod(lambda *a, **k: boxes.append(("info", a[2])))
QMessageBox.question = staticmethod(lambda *a, **k: (boxes.append(("ask", a[2])), QMessageBox.StandardButton.Yes)[1])
QMessageBox.warning = staticmethod(lambda *a, **k: boxes.append(("warn", a[2])))
QMessageBox.critical = staticmethod(lambda *a, **k: boxes.append(("error", a[2])))


def wait(seconds=0.2, until=None):
    end = time.time() + seconds
    while time.time() < end:
        qt.processEvents()
        if until and until():
            return True
        time.sleep(0.01)
    return until() if until else True


def shot(name, widget=None):
    wait(0.15)
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        (widget or w).grab().save(str(SHOTS / f"{name}.png"))


# ---- live page -------------------------------------------------------------------------------
assert w.windowTitle() == f"BeMyPen V{core.__version__}" and w.idle_chip.isVisible() and not w.listen_chip.isVisible()
area = QGuiApplication.primaryScreen().availableGeometry()
assert area.contains(w.frameGeometry()), (area, w.frameGeometry())                      # the window fits the screen
assert abs(w.frameGeometry().center().x() - area.center().x()) <= 2, "and sits in the middle"
if SHOTS:
    w.resize(1280, 800)   # the test display is small; screenshots are taken at the normal window size
shot("live_idle")
w.live.title.setText("Maths class")
app.toggle_notes()
assert app.session is not None and w.live.notes_btn.text().strip() == "Stop notes" and w.live.mark_btn.isEnabled()
running = True


def feeder():
    n = 0
    while running:
        app.capture.feed(burst(0.1, 0.2 if (n // 10) % 4 != 3 else 0.0003))
        n += 1
        time.sleep(0.02)   # five times faster than real time


threading.Thread(target=feeder, daemon=True).start()
assert wait(15, lambda: "chapter four" in w.live.view.toPlainText()), "transcript text should arrive"
app.mark()
assert wait(3, lambda: "Marked as important" in w.live.view.toPlainText())
assert w.listen_chip.isVisible() and w.listen_chip.text.text().startswith("LISTENING")

# ---- choosing a screen area and the recording frame ------------------------------------------------
app.toggle_record()
assert len(app.overlays) == len(QGuiApplication.screens()) >= 1
overlay = app.overlays[0]
QTest.mousePress(overlay, Qt.MouseButton.LeftButton, pos=QPoint(120, 150))
QTest.mouseMove(overlay, QPoint(400, 380))
wait(0.1)
assert overlay.rect_.width() >= 270
shot("select_area", overlay)
QTest.mouseRelease(overlay, Qt.MouseButton.LeftButton, pos=QPoint(521, 451))
wait(0.3)
rec = FakeRecorder.made[-1]
assert app.recorder is rec and not app.overlays and rec.region[2:] == (402, 302), rec.region
assert app.rec_frame is not None and len(app.rec_frame.widgets) == 5
wait(0.6)
assert "REC" in app.rec_frame.badge.text() and "402 x 302" in app.rec_frame.badge.text() and "Ctrl+Alt+R" in app.rec_frame.badge.text()
assert w.rec_chip.isVisible() and w.live.rec_btn.text().strip() == "Stop recording"
shot("live_recording")
app.toggle_record()
assert app.recorder is None and app.rec_frame is None and w.live.rec_btn.text().strip() == "Record screen"
app.toggle_record(); QTest.keyClick(app.overlays[0], Qt.Key.Key_Escape); wait(0.2)
assert app.recorder is None and not app.overlays, "Esc cancels"

# ---- stop notes: saved, summarised by the local AI, shown in the library ------------------------------
session = app.session
app.toggle_notes()
running = False
assert wait(40, lambda: not session.thread.is_alive()), "notes should finish"
wait(0.3)
saved = session.path.read_text(encoding="utf-8")
assert "## Summary" in saved and "Exercise 4.2" in saved and "Marked as important" in saved and "chapter four" in saved
assert "Notes saved" in w.live.status.text() and w.live.notes_btn.text().strip() == "Start notes"

w.show_page("library")
lib = w.library
assert len(lib.files) == 3 and lib.list.item(0).text().startswith("Maths class"), [lib.list.item(i).text() for i in range(3)]
row = [i for i, f in enumerate(lib.files) if "Physics" in f.name][0]
lib.list.setCurrentRow(row); wait(0.2)
assert lib.path.name.startswith("2026-12-22") and any(b["section"] == "summary" for b in lib.blocks)
assert "★" not in lib.reader.toPlainText() and "Marked as important" in lib.reader.toPlainText()

if not SHOTS:   # small window: reader with either the list or the tutor, never three squeezed columns
    assert lib.left.isVisible() and not lib.tutor.isVisible() and lib.read_btn.text() == ""
    lib.toggle_tutor(); wait(0.1); assert lib.tutor.isVisible() and not lib.left.isVisible()
    assert not lib.mid.isVisible() or lib.mid.geometry().right() < lib.tutor.geometry().left(), "columns do not overlap"
    lib.toggle_tutor(); wait(0.1); assert lib.left.isVisible() and lib.mid.isVisible() and not lib.tutor.isVisible()
    assert lib.left.geometry().right() < lib.mid.geometry().left() and lib.mid.geometry().right() <= lib.split.width()
else:
    assert lib.left.isVisible() and lib.tutor.isVisible() and lib.read_btn.text().strip() == "Read aloud"
lib.brief(); wait(0.2)
items = app.speaker.calls[-1]
assert all(lib.blocks[i]["section"] == "summary" for i, _ in items) and "Waves carry energy" in " ".join(t for _, t in items)
assert lib.reading is not None and "natural voice" in lib.status.text()
lib.find.setText("tangent"); wait(0.1)
assert len(lib.found) == 12 and "12 matches" in lib.status.text(); lib.find_next()
lib.start_block = 9; lib.read_aloud(); wait(0.1)
assert app.speaker.calls[-1][0][0] == 9

# copy and export
clip = QGuiApplication.clipboard()
lib.copy("notes"); assert clip.text().startswith("# Physics waves") and "Segment 11" in clip.text()
lib.copy("summary"); assert clip.text().startswith("**Key points**") and "Transcript" not in clip.text()
lib.copy("prompt"); assert "NOTES START" in clip.text() and "speech recognition" in clip.text()
out = Path(os.environ["BEMYPEN_HOME"]) / "export"
out.mkdir()
for ext in (".md", ".txt", ".html"):
    lib.export_to(out / ("phys" + ext))
assert (out / "phys.md").read_text(encoding="utf-8").startswith("# Physics")
assert "**" not in (out / "phys.txt").read_text(encoding="utf-8") and "<h1>Physics waves</h1>" in (out / "phys.html").read_text(encoding="utf-8")
lib.export_to(out / "noext", "Plain text (*.txt)"); assert (out / "noext.txt").exists()

# ---- tutor ---------------------------------------------------------------------------------------------
tutor = lib.tutor
assert "test-model-Q4.gguf" in tutor.model.text() and tutor.send_btn.isEnabled() and not tutor.regen_btn.isEnabled()
tutor.input.setText("Explain the slope please"); tutor.ask(tutor.input.text())
assert tutor.pending is not None and not tutor.send_btn.isEnabled() and tutor.stop_btn.isEnabled()
assert wait(30, lambda: tutor.pending is None), "the tutor should answer"
q, a = tutor.history()[-1]
assert q == "Explain the slope please" and "[00:01:05]" in a and "Beyond the notes:" in a, a
assert "Step one" in tutor.view.toPlainText() and "**" not in tutor.view.toPlainText()
find_was = lib.find.text(); lib.find.setText("")
shot("library")
lib.find.setText(find_was)
tutor.ask("Tell me more about the rooms"); assert wait(30, lambda: tutor.pending is None)
assert "temperature 0.3" in tutor.history()[-1][1] and len(tutor.history()) == 2
tutor.regenerate(); assert wait(30, lambda: tutor.pending is None)
assert len(tutor.history()) == 2 and "temperature 0.8" in tutor.history()[-1][1], tutor.history()
tutor.ask(llm.QUICK["Quiz me"], shown="Quiz me"); assert wait(30, lambda: tutor.pending is None)
assert tutor.history()[-1][0] == "Quiz me" and len(tutor.history()) == 3
tutor.copy_answer(); assert clip.text() == tutor.history()[-1][1]

# ---- summarise notes that have no summary; Brief me reads the new summary --------------------------------
row = [i for i, f in enumerate(lib.files) if "standup" in f.name][0]
lib.list.setCurrentRow(row); wait(0.2)
assert not any(b["section"] == "summary" for b in lib.blocks) and tutor.history() == []
lib.brief(); assert lib.busy and not lib.sum_btn.isEnabled()
assert wait(40, lambda: not lib.busy)
assert any(b["section"] == "summary" for b in lib.blocks) and "Exercise 4.2" in lib.path.read_text(encoding="utf-8")
assert "Exercise 4.2" in " ".join(t for _, t in app.speaker.calls[-1]) and "again" in lib.sum_btn.toolTip()

# reading aloud is refused while notes are running
app.toggle_notes(); n = len(app.speaker.calls); lib.read_aloud()
assert len(app.speaker.calls) == n and boxes[-1][0] == "info" and "Stop notes first" in boxes[-1][1]
app.toggle_notes(); wait(1.0)

# ---- system page ---------------------------------------------------------------------------------------------
w.show_page("system")
sysp = w.system
assert f"V{core.__version__} by Beebotix" in sysp.values["Version"].text() and "built-in engine" in sysp.values["Local AI"].text()
assert "processor" in sysp.values["Speech to text"].text() and sysp.small_btn.isEnabled()
shot("system")
w.resize(w.minimumSize()); wait(0.2)
assert sysp.small_btn.height() >= 30 and sysp.large_btn.height() >= 30, "buttons are never squeezed until their text disappears"
assert "Install local AI" in sysp.small_btn.text()
w.move(5000, 5000); app.show(); wait(0.1)
assert area.contains(w.frameGeometry().center()), "a window that ended up off-screen comes back to the middle"

# ---- AI web page screen: link, on/off, memory ------------------------------------------------------------------
import urllib.request
w.show_page("web")
wp = w.webpage
assert app.hub.running and wp.link.text() == app.hub.url and "ON" in wp.state.text() and wp.power_btn.text().strip() == "Turn off"
assert "BeMyPen - Local AI" in urllib.request.urlopen(app.hub.url.replace("localhost", "127.0.0.1"), timeout=10).read().decode()
shot("web_screen")
wp.copy_link(); assert clip.text() == app.hub.url
assert app.toggle_web() is False and not app.hub.running and "OFF" in wp.state.text() and wp.power_btn.text().strip() == "Turn on"
assert json.loads((core.DATA_DIR / "config.json").read_text())["web"]["enabled"] is False, "the choice is remembered"
try:
    urllib.request.urlopen(app.hub.url.replace("localhost", "127.0.0.1"), timeout=3); raise AssertionError("page must be off")
except OSError:
    pass
assert app.toggle_web() is True and app.hub.running
llm.chat(cfg, [{"role": "user", "content": "hi"}]); wp.refresh()
assert "loaded in memory" in wp.engine.text() and wp.unload_btn.isEnabled()
wp.unload(); assert not llm.ENGINE.running and "not loaded" in wp.engine.text() and not wp.unload_btn.isEnabled()

# without the AI the tutor and Brief me explain what to do instead of failing
llm.ENGINE.stop()
for f in llm.LLM_DIR.glob("*.gguf"):
    f.unlink()
w.show_page("library"); tutor.refresh()
assert "not installed" in tutor.model.text()
tutor.ask("anything"); assert boxes[-1][0] == "info" and "System page" in boxes[-1][1]
row = [i for i, f in enumerate(lib.files) if "Physics" in f.name][0]; lib.list.setCurrentRow(row); wait(0.2)
lib.summarise(); assert "System page" in boxes[-1][1]

# ---- hide / show / quit -------------------------------------------------------------------------------------------
app.toggle_window(); assert not w.isVisible()
app.toggle_window(); assert w.isVisible()
w.close(); wait(0.1); assert not w.isVisible() and not app.quitting, "the X button only hides"
app.show(); app.quit()
assert wait(20, lambda: not app.timer.isActive()), "quit should finish"
assert not llm.ENGINE.running and not w.isVisible()
print("UI TEST PASSED" + (f" (screenshots in {SHOTS})" if SHOTS else ""))
