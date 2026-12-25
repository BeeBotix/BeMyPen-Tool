"""Shared test helpers: stand-ins for the speakers, the speech model and the AI engine.

Every test sets BEMYPEN_HOME to a temporary folder before importing bemypen, so tests
never touch real notes or models.
"""
import json
import os
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("BEMYPEN_HOME", tempfile.mkdtemp(prefix="bemypen_test_"))
os.environ.setdefault("BEMYPEN_NO_GUIDE", "1")

import numpy as np  # noqa: E402


class FakeCapture:
    rate, channels, device_name = 48000, 2, "Test speakers"

    def __init__(self):
        self.sinks = []

    def open(self):
        pass

    def close(self):
        pass

    def add_sink(self, fn):
        self.sinks.append(fn)

    def remove_sink(self, fn):
        if fn in self.sinks:
            self.sinks.remove(fn)

    def feed(self, frames):
        for fn in list(self.sinks):
            fn(frames)


class Seg:
    def __init__(self, start, end, text):
        self.start, self.end, self.text = start, end, text


def burst(seconds, amplitude, rng=np.random.default_rng(0)):
    a = (rng.standard_normal(int(48000 * seconds)) * amplitude * 32767).clip(-32767, 32767).astype(np.int16)
    return np.stack([a, a], axis=1)


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def fresh_config(core):
    cfg = json.loads(json.dumps(core.DEFAULTS))
    cfg["web"]["port"] = free_port()   # tests never use the real address
    return cfg


FAKE_SERVER = r'''#!/usr/bin/env python3
"""Stand-in for llama-server: same options and HTTP routes, canned answers."""
import argparse, http.server, json, os, sys
p = argparse.ArgumentParser()
p.add_argument("-m"); p.add_argument("--host"); p.add_argument("--port", type=int); p.add_argument("-c", type=int)
p.add_argument("-np"); p.add_argument("-ngl"); p.add_argument("--no-webui", action="store_true")
a = p.parse_args()
if os.environ.get("FAKE_REJECT_EXTRA") and a.no_webui:
    print("error: unknown argument: --no-webui"); sys.exit(1)
print("fake llama-server: model", a.m, "ctx", a.c, "ngl", a.ngl, flush=True)
calls = {"health": 0}
LIMIT = int(os.environ.get("FAKE_CTX_CHARS", "0"))
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    def log_message(self, *x): pass
    def _json(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        calls["health"] += 1
        if calls["health"] < 3: self._json(503, {"error": {"code": 503, "message": "Loading model"}})
        else: self._json(200, {"status": "ok"})
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        msgs = body["messages"]; total = sum(len(m["content"]) for m in msgs)
        if LIMIT and total > LIMIT:
            return self._json(400, {"error": {"message": "the request exceeds the available context size", "type": "exceed_context_size_error"}})
        turns = [m["role"] for m in msgs if m["role"] != "system"]
        if any(r != ("user", "assistant")[i % 2] for i, r in enumerate(turns)) or any(not m["content"].strip() for m in msgs):
            return self._json(400, {"error": {"code": 400, "type": "invalid_request_error", "message": "Unable to generate parser for this template. "
                                              "Jinja Exception: Conversation roles must alternate user/assistant/user/assistant/..."}})
        last = msgs[-1]["content"]; system = msgs[0]["content"] if msgs[0]["role"] == "system" else ""
        if "TRANSCRIPT PART" in last: answer = "- part point"
        elif "NOTES:" in last or "TRANSCRIPT:" in last: answer = "**Key points**\n- The slope is the rate of change.\n- Three examples were shown.\n\n**Action items / homework**\n- Exercise 4.2 by Monday."
        elif "tangent" in system and "slope" in last.lower(): answer = "The notes say the **slope** of the tangent is the rate of change [00:01:05].\n\n- Step one: pick a point.\n- Step two: draw the tangent.\n\nBeyond the notes: this is called the derivative."
        elif "MATERIAL" in system:
            import re as _re
            src = (_re.findall(r"\[source: ([^,\]]+)", system) or ["?"])[0]
            answer = f"Plants make **glucose** from light, water and carbon dioxide [{src}].\n\n- Light is the energy\n- Chlorophyll catches it\n\nWhat gas do plants release?"
        elif "python" in last.lower(): answer = "Here is a loop:\n\n```python\nfor i in range(3):\n    print(i)\n```\n\nRun it with `python loop.py`."
        elif "runon" in last.lower():   # a model that writes its turn markers as text and then plays both sides
            answer = "Mindtree is an IT company. Use a < b in code.<|im_end|>\n<|im_start|>user\nthank u<|im_end|>\n<|im_start|>assistant\nYou're welcome!"
        elif "stopcheck" in last.lower(): answer = "stop list sent: " + str(len(body.get("stop") or [])) + " <"
        else: answer = f"Answer {len(msgs)} at temperature {body.get('temperature')} about: {last[:40]}"
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        words = list(answer) if "<|im_end|>" in answer else answer.split(" ")   # run-on answers arrive letter by letter
        for i, w in enumerate(words):
            piece = w if "<|im_end|>" in answer else w + (" " if i < len(words) - 1 else "")
            self.wfile.write(("data: " + json.dumps({"choices": [{"delta": {"content": piece}}]}) + "\n\n").encode()); self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")
http.server.ThreadingHTTPServer((a.host, a.port), H).serve_forever()
'''


FAKE_SD = r"""#!/usr/bin/env python3
# Stand-in for sd-cli (stable-diffusion.cpp): same options, step progress on one line, writes ./output.png.
import argparse, os, struct, sys, time, zlib
if os.environ.get("FAKE_SD_REJECT") and "--offload-to-cpu" in sys.argv:
    print("error: unknown argument: --offload-to-cpu"); sys.exit(1)
p = argparse.ArgumentParser()
p.add_argument("--diffusion-model", required=True); p.add_argument("--vae", required=True); p.add_argument("--llm", required=True)
p.add_argument("-p", required=True); p.add_argument("--cfg-scale", type=float); p.add_argument("--steps", type=int, default=20)
p.add_argument("-H", type=int, default=512); p.add_argument("-W", type=int, default=512); p.add_argument("--seed", type=int, default=42)
p.add_argument("--offload-to-cpu", action="store_true")
p.add_argument("-i", "--init-img"); p.add_argument("--strength", type=float, default=0.75)
if os.environ.get("FAKE_SD_OLD_NAMES") and "-i" in sys.argv:
    print("error: unknown argument: -i"); sys.exit(1)
a = p.parse_args()
todo = a.steps
if a.init_img:   # redrawing a picture: it must arrive at the working size, and fewer steps are done
    head = open(a.init_img, "rb").read(24)
    assert struct.unpack(">II", head[16:24]) == (a.W, a.H), "the starting picture must have the working size"
    todo = max(1, int(a.steps * a.strength))
    print("[INFO ] img2img strength", a.strength, flush=True)
for f in (a.diffusion_model, a.vae, a.llm):
    assert os.path.isfile(f), f
print("[INFO ] loading diffusion model", os.path.basename(a.diffusion_model), "offload", a.offload_to_cpu, flush=True)
if "out of memory" in a.p:
    print("[ERROR] ggml_cuda: failed to allocate 3000.00 MiB: out of memory"); sys.exit(1)
if "crash" in a.p:
    print("something broke badly"); sys.exit(3)
for i in range(1, todo + 1):
    time.sleep(0.5 if "slow" in a.p else 0.03)
    sys.stdout.write("\r  |" + "=" * i + ">| %d/%d - 0.03s/it" % (i, todo)); sys.stdout.flush()
w, h = a.W, a.H                                 # a one-colour picture of the asked size; the colour comes from the seed
row = b"\x00" + bytes([a.seed % 256, (a.seed // 7) % 256, 160]) * w
def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(row * h)) + chunk(b"IEND", b"")
open("output.png", "wb").write(png)
print("\n[INFO ] save result image to 'output.png'")
"""


def png_bytes(width, height, colour=(40, 120, 200)):
    """A plain PNG picture of the given size, for tests."""
    import struct, zlib
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    row = b"\x00" + bytes(colour) * width
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * height)) + chunk(b"IEND", b""))


def install_fake_visual(visual):
    """Put a stand-in picture engine and dummy model files where the Visualizer looks for them."""
    visual.ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    cli = visual.ENGINE_DIR / "sd-cli"
    cli.write_text(FAKE_SD, encoding="utf-8"); cli.chmod(0o755)
    visual.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for item in visual.FILES:
        (visual.MODEL_DIR / item["file"]).write_bytes(b"model " * 50)


def install_fake_ai(llm):
    """Put a stand-in engine and a dummy model file where BeMyPen looks for them."""
    llm.RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    server = llm.RUNTIME_DIR / "llama-server"
    server.write_text(FAKE_SERVER.replace("#!/usr/bin/env python3", "#!" + sys.executable), encoding="utf-8")
    server.chmod(server.stat().st_mode | stat.S_IEXEC)
    llm.LLM_DIR.mkdir(parents=True, exist_ok=True)
    (llm.LLM_DIR / "test-model-Q4.gguf").write_bytes(b"GGUF" + b"0" * 2000)
    return server
