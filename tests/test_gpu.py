"""Graphics card: device choice, model loading, falling back to the processor."""
import json, sys, tempfile, time, types

import numpy as np

import helpers
from bemypen import core as m

# device choice
cfg = json.loads(json.dumps(m.DEFAULTS))
m._gpu_state = (True, "ready");  assert m.pick_device(cfg) == "cuda"
cfg["device"] = "cpu";           assert m.pick_device(cfg) == "cpu"
m._gpu_state = (False, "the NVIDIA library x is not installed"); said = []
cfg["device"] = "auto";          assert m.pick_device(cfg, said.append) == "cpu" and not said
cfg["device"] = "cuda";          assert m.pick_device(cfg, said.append) == "cpu" and "Graphics card not used" in said[0]
print("device choice ok")

# model loading: which device / precision is asked for, and the fallback when the card cannot load it
made = []
class FakeWhisper:
    fail_on = set()
    def __init__(self, name, device, compute_type, local_files_only=False, **kw):
        made.append((name, device, compute_type, local_files_only))
        if device in FakeWhisper.fail_on: raise RuntimeError("CUDA failed")
        self.device = device
sys.modules["faster_whisper"] = types.SimpleNamespace(WhisperModel=FakeWhisper)
def fresh(state): m._model = None; m._model_key = None; m._gpu_state = state; made.clear()
cfg = json.loads(json.dumps(m.DEFAULTS)); cfg["model"] = "medium"
fresh((True, "ready")); mod = m.get_model(cfg)
assert made == [("medium", "cuda", "float16", True)] and m._model_device == "cuda", made
assert m.get_model(cfg) is mod and len(made) == 1, "model must be cached"
assert "graphics card" in m.listening_text()
cfg["compute_type"] = "int8_float16"; fresh((True, "ready")); m.get_model(cfg); assert made[0][2] == "int8_float16"
fresh((False, "none")); m.get_model(cfg); assert made == [("medium", "cpu", "int8", True)], made    # GPU-only precision is not used on the processor
FakeWhisper.fail_on = {"cuda"}; fresh((True, "ready")); mod = m.get_model(cfg)
assert [x[1] for x in made] == ["cuda", "cuda", "cpu"] and made[-1][2] == "int8" and mod.device == "cpu" and m._model_device == "cpu"
assert m.gpu_status()[0] is False and "processor" in m.listening_text()
FakeWhisper.fail_on = set()
print("model loading and fallback ok")

# a session whose graphics card fails in the middle: the chunk is redone on the processor
class Seg:
    def __init__(self, s, e, t): self.start, self.end, self.text = s, e, t
class GpuModel:
    def transcribe(self, audio, **kw): raise RuntimeError("CUDA out of memory")
class CpuModel:
    def transcribe(self, audio, **kw): return [Seg(0.2, 1.0, "text written by the processor")], None
calls = []
def fake_get_model(cfg, status=None, force_cpu=False):
    calls.append(force_cpu)
    m._model_device = "cpu" if force_cpu else "cuda"
    return CpuModel() if force_cpu else GpuModel()
m.get_model = fake_get_model
class FakeCapture:
    rate, channels, device_name = 48000, 2, "Test speakers"
    def __init__(self): self.sinks = []
    def open(self): pass
    def add_sink(self, fn): self.sinks.append(fn)
    def remove_sink(self, fn): self.sinks.remove(fn)
cfg = helpers.fresh_config(m); cfg["notes_dir"] = tempfile.mkdtemp()
fc = FakeCapture(); ev = []
s = m.NotesSession(cfg, fc, "GPU test", lambda k, p: ev.append((k, p))); s.start()
a = (np.random.default_rng(0).standard_normal(48000 * 12) * 0.2 * 32767).astype(np.int16)
for fn in list(fc.sinks): fn(np.stack([a, a], axis=1))
time.sleep(1.0); s.stop(); s.thread.join(15)
text = s.path.read_text(encoding="utf-8")
assert calls == [False, True] and "text written by the processor" in text, (calls, text)
assert any("continuing on the processor" in p for k, p in ev if k == "status")
print("mid-meeting fallback ok"); print("GPU LOGIC TESTS PASSED")
