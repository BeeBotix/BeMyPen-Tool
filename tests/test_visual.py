"""The Visualizer: installing the picture engine and model files, making pictures, errors, cancel."""
import http.server
import io
import json
import os
import sys
import threading
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helpers  # noqa: E402  (sets BEMYPEN_HOME to a temp folder)
from bemypen import core, llm, setup_ai, visual  # noqa: E402

cfg = helpers.fresh_config(core)
st = visual.status(cfg)
assert not st["ready"] and not st["engine"] and [f["installed"] for f in st["files"]] == [False] * 3 and 7 < st["missing_gb"] < 8, st
try:
    visual.generate(cfg, "a fox"); raise AssertionError("made a picture without an engine")
except RuntimeError as exc:
    assert "not installed yet" in str(exc)

# which release files are chosen (names of the real release master-1086-465adf3)
names = ["sd-master-465adf3-bin-win-cuda12-x64.zip", "cudart-sd-bin-win-cu12-x64.zip", "sd-master-465adf3-bin-win-cpu-x64.zip",
         "sd-master-465adf3-bin-win-vulkan-x64.zip", "sd-master-465adf3-bin-Linux-Ubuntu-24.04-x86_64.zip",
         "sd-master-465adf3-bin-Linux-Ubuntu-24.04-x86_64-vulkan.zip"]
assets = [{"name": n, "browser_download_url": "http://x/" + n} for n in names]
pick = lambda nv, win=True: [a["name"] for a in setup_ai.pick_image_assets(assets, nv, win)]
assert pick(True) == ["sd-master-465adf3-bin-win-cuda12-x64.zip", "cudart-sd-bin-win-cu12-x64.zip"], pick(True)
assert pick(False) == ["sd-master-465adf3-bin-win-cpu-x64.zip"] and pick(False, False) == ["sd-master-465adf3-bin-Linux-Ubuntu-24.04-x86_64.zip"]
assert setup_ai.pick_image_assets(assets[1:2], True) == [] and all("huggingface.co" in f["url"] and f["url"].startswith("https://") for f in visual.FILES)

# install from a stand-in for GitHub and Hugging Face
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("sd-cli", helpers.FAKE_SD); z.writestr("libstable-diffusion.so", "x")
engine_zip = buf.getvalue()
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        if self.path == "/releases/latest":
            b = json.dumps({"tag_name": "master-9-abc", "assets": [{"name": "sd-master-abc-bin-Linux-Ubuntu-24.04-x86_64.zip", "browser_download_url": base + "/engine.zip"},
                                                                    {"name": "sd-master-abc-bin-Linux-Ubuntu-24.04-x86_64-vulkan.zip", "browser_download_url": base + "/wrong.zip"}]}).encode()
        elif self.path == "/engine.zip":
            b = engine_zip
        elif self.path.startswith("/file/"):
            b = self.path.encode() * 400
        else:
            self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"
setup_ai.IMAGE_API = base
real_install = setup_ai.install_image_engine
setup_ai.install_image_engine = lambda say=print, cancelled=lambda: False: real_install(say, cancelled, api=base)
for item in visual.FILES:
    item["url"] = f"{base}/file/{item['file']}"
said = []
visual.install(said.append)
st = visual.status(cfg)
assert st["ready"] and st["missing_gb"] == 0 and visual.find_cli().name == "sd-cli" and os.access(visual.find_cli(), os.X_OK), st
assert "master-9-abc" in (visual.ENGINE_DIR / "VERSION.txt").read_text() and not list(visual.MODEL_DIR.glob("*.part"))
assert any("picture engine" in x.lower() for x in said) and said[-1] == "The Visualizer is ready." and any("Z-Image Turbo" in x for x in said)
said.clear(); visual.install(said.append); assert said == ["The Visualizer is ready."], "nothing is downloaded twice"
print("install ok")

# a picture: progress step by step, file and details in the visuals folder, chat model taken off the card
helpers.install_fake_ai(llm)
llm.chat(cfg, [{"role": "user", "content": "hello"}]); assert llm.ENGINE.running
steps, notes = [], []
info = visual.generate(cfg, "  a red fox\n reading a book ", 1024, 576, 8, 1234, say=notes.append, on_step=lambda d, t: steps.append((d, t)))
assert steps == [(i, 8) for i in range(1, 9)] and notes and "Loading" in notes[0], steps
assert info["prompt"] == "a red fox reading a book" and info["seed"] == 1234 and (info["width"], info["height"], info["steps"]) == (1024, 576, 8)
picture = visual.OUT_DIR / info["file"]
assert picture.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and "a red fox reading a book" in picture.name and picture.with_suffix(".json").is_file()
assert not llm.ENGINE.running, "the chat model leaves the graphics card before a picture is made"
assert not (visual.OUT_DIR / ".work").exists() and "offload True" in (core.LOG_DIR / "visualizer.log").read_text()
other = visual.generate(cfg, "a blue bird")
assert other["seed"] != 1234 and other["file"] != info["file"] and (other["width"], other["height"]) == (768, 768)
time.sleep(0.05); os.utime(visual.OUT_DIR / other["file"])
assert [p["file"] for p in visual.pictures()] == [other["file"], info["file"]] and visual.pictures()[1]["prompt"] == "a red fox reading a book"
print("pictures ok")

# things that go wrong are said in plain words
for bad, words in ((dict(prompt="   "), "Describe the picture"), (dict(prompt="x", width=500), "divisible by 16"), (dict(prompt="x", steps=0), "Steps must"),
                   (dict(prompt="x" * 3001), "too long")):
    try:
        visual.generate(cfg, **bad); raise AssertionError(bad)
    except ValueError as exc:
        assert words in str(exc), exc
for prompt, words in (("out of memory please", "ran out of memory"), ("crash now", "code 3")):
    try:
        visual.generate(cfg, prompt); raise AssertionError(prompt)
    except RuntimeError as exc:
        assert words in str(exc), exc
assert "something broke badly" in (core.LOG_DIR / "visualizer.log").read_text() and len(visual.pictures()) == 2
os.environ["FAKE_SD_REJECT"] = "1"      # an engine that no longer knows an option: the basic ones still work
assert visual.generate(cfg, "after a refused option")["file"] and "offload False" in (core.LOG_DIR / "visualizer.log").read_text()
del os.environ["FAKE_SD_REJECT"]
print("errors ok")

# cancel stops the engine; only one picture at a time
result = {}
def slow():
    try:
        visual.generate(cfg, "a slow picture", steps=12)
    except Exception as exc:
        result["exc"] = exc
worker = threading.Thread(target=slow); worker.start()
for _ in range(100):
    if visual.status(cfg)["busy"] and visual._proc is not None:
        break
    time.sleep(0.05)
try:
    visual.generate(cfg, "a second one"); raise AssertionError("two at once")
except ValueError as exc:
    assert "already being made" in str(exc)
time.sleep(0.6); visual.cancel(); worker.join(timeout=20)
assert isinstance(result.get("exc"), visual.Cancelled) and not visual.status(cfg)["busy"] and len(visual.pictures()) == 3, result
assert visual.generate(cfg, "works again after a cancel")["file"]
print("cancel ok")

# change a picture of your own: any size in, exactly the same size out
before_changes = len(visual.pictures())
assert [visual.work_size(*d) for d in ((1920, 1080), (1080, 1920), (4000, 3000), (640, 480), (400, 200), (1024, 1024))] == \
    [(1024, 576), (576, 1024), (1024, 768), (640, 480), (512, 256), (1024, 1024)]
src = visual.add_source(helpers.png_bytes(1000, 562), "my room.png")
assert (src["width"], src["height"], src["work"]) == (1000, 562, "992 x 560") and visual.source_path(src["id"]).is_file(), src
steps.clear()
changed = visual.generate(cfg, "the same room at night", steps=10, source=src["id"], strength=0.6, on_step=lambda d, t: steps.append((d, t)))
result = visual.OUT_DIR / changed["file"]
assert visual.png_size(result) == (1000, 562) and (changed["width"], changed["height"]) == (1000, 562) and changed["changed"] and changed["strength"] == 0.6
assert steps == [(i, 6) for i in range(1, 7)] and "img2img strength 0.6" in (core.LOG_DIR / "visualizer.log").read_text(), steps
for size in ((3000, 2000), (768, 512), (333, 517)):       # bigger than the engine can take, exactly fitting, odd numbers
    big = visual.add_source(helpers.png_bytes(*size), "x.png")
    assert visual.png_size(visual.OUT_DIR / visual.generate(cfg, "a change", source=big["id"])["file"]) == size, size
os.environ["FAKE_SD_OLD_NAMES"] = "1"   # an engine that spells the start-picture option differently
assert visual.png_size(visual.OUT_DIR / visual.generate(cfg, "other spelling", source=src["id"])["file"]) == (1000, 562)
del os.environ["FAKE_SD_OLD_NAMES"]
for bad in (dict(source="nope"), dict(source="../x"), dict(source=src["id"], strength=3)):
    try:
        visual.generate(cfg, "x", **bad); raise AssertionError(bad)
    except ValueError:
        pass
for junk in (b"not a picture", b""):
    try:
        visual.add_source(junk, "x.png"); raise AssertionError("junk accepted")
    except ValueError:
        pass
old = visual.source_path(src["id"]); os.utime(old, (time.time() - 3 * 86400,) * 2)
visual.add_source(helpers.png_bytes(64, 64), "small.png"); assert not old.exists(), "starting pictures are working copies, gone after a day"
assert not list(visual.SOURCE_DIR.glob("*.upload*")) and len(visual.pictures()) == before_changes + 5, len(visual.pictures())
for extra in visual.pictures()[:5]:
    visual.delete(extra["file"])
print("changing a picture ok")

# files: only pictures of the visuals folder can be read or deleted
for bad in ("../data/config.json", "nothing.png", info["file"].replace(".png", ".json"), ""):
    try:
        visual.picture_path(bad); raise AssertionError(bad)
    except ValueError:
        pass
visual.delete(info["file"]); assert not picture.exists() and not picture.with_suffix(".json").exists()
cfg2 = helpers.fresh_config(core); cfg2["visual"]["model_file"] = "missing.gguf"
assert visual.model_files(cfg2)["model"] is None and not visual.status(cfg2)["ready"]
(visual.MODEL_DIR / visual.FILES[0]["file"]).rename(visual.MODEL_DIR / "z_image_turbo-Q3_K.gguf")
assert visual.model_files(cfg)["model"].name == "z_image_turbo-Q3_K.gguf" and visual.status(cfg)["ready"], "another size of the model is picked up"
llm.ENGINE.stop()
print("VISUALIZER TESTS PASSED")
