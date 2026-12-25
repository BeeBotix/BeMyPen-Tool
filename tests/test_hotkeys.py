"""Global hotkeys reach the right actions. Needs a display for the keyboard listener:
   Linux:  xvfb-run -a env QT_QPA_PLATFORM=offscreen python tests/test_hotkeys.py"""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import helpers
from helpers import FakeCapture

from bemypen import core, ui


class FakeModel:
    def transcribe(self, audio, **kw):
        return [], None


core.AudioCapture = FakeCapture
core.get_model = lambda cfg, status=None, force_cpu=False: FakeModel()
cfg = helpers.fresh_config(core)
cfg["ai"]["summary_on_stop"] = False
qt = ui.make_qt()
app = ui.App(cfg, qt)
app.window.show()
assert app.hotkeys is not None, app.window.live.status.text()
from pynput.keyboard import Key, KeyCode  # noqa: E402


def press(ch):  # the library ignores simulated key presses, so feed its handler the way a real keyboard would
    keys = (Key.ctrl_l, Key.alt_l, KeyCode.from_char(ch))
    for k in keys:
        app.hotkeys._on_press(k, False)
    for k in reversed(keys):
        app.hotkeys._on_release(k, False)
    end = time.time() + 0.4
    while time.time() < end:
        qt.processEvents()
        time.sleep(0.01)


press("t"); assert app.session is not None, "Ctrl+Alt+T starts notes"
press("m"); assert "Marked as important" in app.window.live.view.toPlainText(), "Ctrl+Alt+M marks"
press("n"); assert not app.window.isVisible(), "Ctrl+Alt+N hides"
press("n"); assert app.window.isVisible(), "Ctrl+Alt+N shows"
press("l"); assert app.window.stack.currentWidget() is app.window.library, "Ctrl+Alt+L opens the library"
press("r"); assert app.overlays, "Ctrl+Alt+R opens the area selector"
app._area_chosen(None, None)
press("t"); assert app.session is None, "Ctrl+Alt+T stops notes"
app.quit()
end = time.time() + 10
while app.timer.isActive() and time.time() < end:
    qt.processEvents()
    time.sleep(0.01)
print("HOTKEY TEST PASSED")
