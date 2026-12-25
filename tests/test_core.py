"""Engine: resampling, the capture clock, a whole notes session, file mode, exports."""
import tempfile, time
from pathlib import Path

import numpy as np

import helpers
from helpers import FakeCapture, Seg
from bemypen import core as m

# 1. resampler: chunked output must equal the expected tone and length
for rate in (48000, 44100, 32000, 96000, 22050):
    t = np.arange(rate * 3) / rate
    x = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    r = m.Resampler(rate); out = []
    rng = np.random.default_rng(1); i = 0
    while i < len(x):
        n = int(rng.integers(1, 5000)); out.append(r.process(x[i:i+n])); i += n
    y = np.concatenate(out)
    assert abs(len(y) - 3 * m.SR) <= 2, (rate, len(y))
    ref = np.sin(2 * np.pi * 440 * (np.arange(len(y)) / m.SR + (0 if not r.k else (r.k - 1) / 2 / rate)))
    err = float(np.abs(y - ref).max())
    assert err < 0.06, (rate, err)
    print(f"resampler {rate} -> 16000 ok, {len(y)} samples, max err {err:.4f}")

# 2. capture clock: silence is filled in when Windows delivers nothing
cap = m.AudioCapture(); cap.rate, cap.channels = 48000, 2
got = []; cap._sinks.append(lambda f: got.append(len(f)))
cap._run = True; cap._t0 = time.monotonic(); cap._delivered = 0
t_start = time.monotonic()
for _ in range(10):                      # 1 s of real audio in 100 ms blocks
    cap._push(np.zeros((4800, 2), dtype=np.int16)); time.sleep(0.1)
for _ in range(4):                       # 2 s of nothing (only the ticker runs)
    time.sleep(0.5); cap._push(None)
for _ in range(10):
    cap._push(np.ones((4800, 2), dtype=np.int16)); time.sleep(0.1)
wall = time.monotonic() - t_start
print(f"capture clock: delivered {sum(got)/48000:.2f} s of audio in {wall:.2f} s of wall time")
assert abs(sum(got) / 48000 - wall) < 0.6
cap._t0 -= 3600                           # pretend the PC slept for an hour
cap._push(None); assert sum(got) / 48000 < wall + 2, "sleep must be skipped, not filled"
print("capture sleep skip ok")

# 3. notes session with a stand-in model and simulated speaker audio
calls = []
class FakeModel:
    extra = ''
    def transcribe(self, audio, **kw):
        calls.append((len(audio) / m.SR, kw))
        return [Seg(0.5, 2.0, f" spoken words ({len(audio)/m.SR:.1f} s chunk) " + FakeModel.extra), Seg(2.0, 3.0, "  ")], None
m.get_model = lambda cfg, status=None, force_cpu=False: FakeModel()

tmp = Path(tempfile.mkdtemp())
cfg = helpers.fresh_config(m); cfg["notes_dir"] = str(tmp)
cfg["vocabulary_hint"] = "Kubernetes, Dr. Rao"
events = []
fc = FakeCapture()
s = m.NotesSession(cfg, fc, "Physics: class / 12", lambda k, p: events.append((k, p)))
s.start()
rng = np.random.default_rng(0)
def burst(sec, amp):
    a = (rng.standard_normal(int(48000 * sec)) * amp * 32767).clip(-32767, 32767).astype(np.int16)
    return np.stack([a, a], axis=1)
pattern = [burst(5.0, 0.2), burst(0.6, 0.0003)] * 10 + [burst(30, 0.0)] + [burst(4, 0.2)]
for i, block in enumerate(pattern):
    for j in range(0, len(block), 4800): fc.feed(block[j:j+4800])
    if i == 3: s.mark()
time.sleep(1.5)
s.stop(); s.thread.join(20); assert not s.thread.is_alive()
text = s.path.read_text(encoding="utf-8")
print("---- notes file ----"); print(text); print("--------------------")
print("chunk lengths sent to the model:", [round(c[0], 1) for c in calls])
assert s.path.name.endswith("_Physics_class_12.md"), s.path.name
assert all(8 <= c[0] <= 24.1 for c in calls[:-1]), calls
assert calls[0][1]["initial_prompt"] == "Kubernetes, Dr. Rao" and calls[0][1]["language"] is None
assert "Marked as important" in text and text.index("Marked") > text.index("**[00:00:00]**")
assert "length 00:01:30" in text, "timeline must cover speech + silence"
assert events[-1][0] == "done"
assert len(calls) == 4 and sum(c[0] for c in calls) < 75, "the silent stretch must be skipped"

# 6. --file mode with the stand-in model
class FileModel:
    def transcribe(self, audio, **kw):
        assert isinstance(audio, str) and kw["vad_filter"]
        return [Seg(3.0, 6.0, " first sentence "), Seg(65.0, 70.0, " second sentence ")], None
m.get_model = lambda cfg, status=None, force_cpu=False: FileModel()
out = m.transcribe_file(cfg, "/somewhere/Lecture 7 - waves.mp4").read_text(encoding="utf-8")
assert "**[00:00:03]** first sentence" in out and "**[00:01:05]** second sentence" in out
print("file mode ok")

# 7. exports
note = "# Title\n\n- Date: x\n\n## Summary\n\n**Key points**\n- one\n\n## Transcript\n\n**[00:00:01]** hello **world**\n\n> **[00:00:02] Marked as important**\n\n---\nEnded 10:00\n"
plain = m.notes_plain(note); assert "**" not in plain and "#" not in plain and "[00:00:01] hello world" in plain and "* [00:00:02] Marked" in plain, plain
page = m.notes_html(note); assert "<h1>Title</h1>" in page and '<span class="ts">00:00:01</span> hello <b>world</b>' in page and "<li>one</li>" in page and 'class="mark"' in page
print("exports ok")

print("CORE TESTS PASSED")
