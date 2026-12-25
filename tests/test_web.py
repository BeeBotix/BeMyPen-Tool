"""The local AI web page: server rules, chat, saved chats, Classroom with Teacher, models.
With Playwright and Chrome installed it also drives the real page in a browser:
    python tests/test_web.py [folder for screenshots]
"""
import io
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import helpers
from bemypen import classroom, core, llm, web

SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
cfg = helpers.fresh_config(core)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); cfg["web"]["port"] = s.getsockname()[1]
helpers.install_fake_ai(llm)
hub = web.Hub(cfg)
assert hub.start() and hub.running and hub.url == f"http://localhost:{cfg['web']['port']}"
BASE = f"http://127.0.0.1:{cfg['web']['port']}"


def call(path, body=None, raw=None, headers=None, stream=False):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(BASE + path, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=60) as resp:
        text = resp.read().decode("utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()] if stream else (json.loads(text) if text[:1] in "{[" else text)


def refused(path, body=None, headers=None, raw=None):
    try:
        call(path, body, raw, headers)
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode())["error"]
    return None, ""


# ---- pages and safety rules -------------------------------------------------------------
page = call("/")
assert "<title>BeMyPen - Local AI</title>" in page and '"teacher"' in page and "__ICONS__" not in page and "V" + core.__version__ in page
assert "const NAV" in call("/app.js") and "--red" in call("/style.css")
assert refused("/", headers={"Host": "evil.example.com"})[0] == 403, "other host names are refused"
assert refused("/api/chats/save", {"messages": []}, {"Origin": "http://evil.example.com"})[0] == 403, "other sites cannot post"
assert refused("/api/nothing")[0] == 404 and refused("/../core.py")[0] == 404
st = call("/api/status")
assert st["engine"] == "built-in" and st["engine_installed"] and not st["loaded"] and st["models"][0]["active"] and len(st["offers"]) == 2
print("server rules ok")

# ---- chat: streamed answer, saved chats ----------------------------------------------------
events = call("/api/chat", {"messages": [{"role": "user", "content": "Show me a python loop"}]}, stream=True)
answer = "".join(e.get("t", "") for e in events)
assert events[-1] == {"done": True, "sources": [], "lost": 0} and "```python" in answer and any("say" in e for e in events), events[:3]
assert call("/api/status")["loaded"], "the engine stays loaded after an answer"
saved = call("/api/chats/save", {"messages": [{"role": "user", "content": "Show me a python loop"}, {"role": "assistant", "content": answer}]})
again = call("/api/chats/save", {"id": saved["id"], "messages": [{"role": "user", "content": "x"}], "title": "Loops"})
assert again["id"] == saved["id"] and call("/api/chats")[0]["title"] == "Loops" and len(call("/api/chats")) == 1
assert call("/api/chats/" + saved["id"])["messages"][0]["content"] == "x"
call(f"/api/chats/{saved['id']}/delete", {}); assert call("/api/chats") == []
assert refused("/api/chats/..%2F..%2Fconfig")[0] == 400
long = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"message {i} " + "word " * 400} for i in range(40)] + [{"role": "user", "content": "last question"}]
fitted = web.fit_messages(cfg, "SYSTEM", long)
assert fitted[0]["role"] == "system" and fitted[1]["role"] == "user" and fitted[-1]["content"] == "last question" and 3 < len(fitted) < 30
print("chat ok")

# ---- chat with attached study files -----------------------------------------------------
doc = ("Photosynthesis turns light into sugar. " * 30 + "\n\n" + "Chlorophyll is the green pigment in leaves. " * 30).encode()
att = call("/api/attach?name=bio%20notes.txt", raw=doc)
kept = web.ATTACH_DIR / f"{att['id']}.json"
assert att["name"] == "bio notes.txt" and att["passages"] >= 2 and kept.is_file(), att
ask = lambda ids: call("/api/chat", {"messages": [{"role": "user", "content": "What do plants make?"}], "attachments": ids}, stream=True)
events = ask([att["id"]])
assert events[-1] == {"done": True, "sources": ["bio notes.txt"], "lost": 0}, events[-1]
assert "[bio notes.txt]" in "".join(e.get("t", "") for e in events), "the answer is written from the attached file"
inc = call("/api/attach?name=secret.md&incognito=1", raw=b"# Lab\n" + b"The lab door code is tulip. " * 20)
assert inc["id"] in hub.attachments.memory and not (web.ATTACH_DIR / f"{inc['id']}.json").exists(), "Incognito files stay in memory"
assert ask([inc["id"], att["id"]])[-1]["sources"] == ["secret.md", "bio notes.txt"]
gone = ask(["20260101-000000-abcdef"])
assert gone[-1] == {"done": True, "sources": [], "lost": 1} and "Answer" in "".join(e.get("t", "") for e in gone)
assert refused("/api/attach?name=photo.png", raw=b"\x89PNG\r\n\x1a\n\x00\x00\x00\x00" * 50)[0] == 400
assert refused("/api/attach?name=empty.txt", raw=b"   ")[0] == 400
with_files = call("/api/chats/save", {"messages": [{"role": "user", "content": "q"}, {"role": "assistant", "content": "a", "sources": ["bio notes.txt"]}],
                                      "files": [{"id": att["id"], "name": att["name"]}]})
loaded = call("/api/chats/" + with_files["id"])
assert loaded["files"] == [{"id": att["id"], "name": "bio notes.txt"}] and loaded["messages"][1]["sources"] == ["bio notes.txt"]
call(f"/api/chats/{with_files['id']}/delete", {}); assert not kept.exists(), "deleting a chat removes its attached files"
call(f"/api/attach/{inc['id']}/delete", {}); assert inc["id"] not in hub.attachments.memory
assert "types" in call("/api/status") and ".pdf" in call("/api/status")["types"]
print("attached files ok")

# ---- voice chat room: speech in, heard text, answer as text and sound -------------------
import numpy as np
class FakeWhisper:
    def transcribe(self, audio, **kw):
        loud = float(np.abs(audio).max()) > 0.05
        return ([helpers.Seg(0.1, len(audio) / 16000, " What is the slope of a tangent? ")] if loud else []), None
# where the chat room's speech model runs: on the processor by default (the graphics card stays free for the AI model)
import faster_whisper
made = []
class FakeLoaded(FakeWhisper):
    def __init__(self, name, **kw):
        made.append((name, kw["device"], kw["compute_type"]))
real_whisper, faster_whisper.WhisperModel = faster_whisper.WhisperModel, FakeLoaded
core.get_model = lambda cfg, status=None, force_cpu=False: "the live-notes model"
assert isinstance(core.get_voice_model(cfg), FakeLoaded) and made == [("small", "cpu", "int8")], made
assert core.get_voice_model(cfg) is core.get_voice_model(cfg) and len(made) == 1, "loaded once"
assert core.get_voice_model(dict(cfg, voice={"speech_on": "gpu"})) == "the live-notes model"
faster_whisper.WhisperModel = real_whisper
core.get_model = core.get_voice_model = lambda cfg, status=None, force_cpu=False: FakeWhisper()
voice_dir = os.environ.get("BEMYPEN_TEST_VOICE")
if voice_dir:
    import shutil
    from bemypen import tts
    tts.TTS_DIR.mkdir(parents=True, exist_ok=True)
    for name in tts.FILES:
        shutil.copy(Path(voice_dir) / name, tts.TTS_DIR / name)
natural = call("/api/status")["natural_voice"]
tone = (np.sin(np.arange(24000) * 0.2) * 0.4 * 32767).astype("<i2").tobytes()       # 1.5 s of sound
events = call("/api/voice/turn?sid=t1", raw=tone, stream=True)
heard = [e["heard"] for e in events if "heard" in e]; said = "".join(e.get("t", "") for e in events)
sound = [e for e in events if "audio" in e or "speak" in e]
assert heard == ["What is the slope of a tangent?"] and said.startswith("Answer 2 at temperature 0.5") and events[-1]["done"], events[:4]
assert sound and all(("audio" in e) == natural for e in sound), "natural voice when installed, otherwise text for the browser's voice"
if natural:
    import base64
    wav = base64.b64decode(sound[0]["audio"]); assert wav[:4] == b"RIFF" and len(wav) > 20000 and sound[0]["text"]
assert "".join(e.get("t", "") for e in call("/api/voice/turn?sid=t1", raw=tone, stream=True)).startswith("Answer 4"), "the room remembers the talk"
quiet = call("/api/voice/turn?sid=t1", raw=bytes(48000), stream=True)
assert [e for e in quiet if "heard" in e] == [{"heard": ""}] and quiet[-1] == {"done": True} and not any("t" in e for e in quiet)
assert refused("/api/voice/turn?sid=t1", raw=bytes(2000))[0] == 400 and refused("/api/voice/turn?class=nope", raw=tone)[0] == 400
call("/api/voice/reset?sid=t1", {})
assert "".join(e.get("t", "") for e in call("/api/voice/turn?sid=t1", raw=tone, stream=True)).startswith("Answer 2"), "Clear starts a new talk"
assert not list(web.CHATS_DIR.glob("*t1*")) and "t1" in hub.voice, "voice talks stay in memory"
# study files in the room: the spoken answer is made from them
room_file = call("/api/attach?name=cells.txt&incognito=1", raw=b"A cell has a membrane and a nucleus. " * 40)
events = call(f"/api/voice/turn?sid=t7&files={room_file['id']}", raw=tone, stream=True)
assert "[cells.txt]" in "".join(e.get("t", "") for e in events) and events[-1] == {"done": True, "sources": ["cells.txt"]}, events[-1]
vc = call("/api/classes/create", {"name": "Voice class"})["id"]
call(f"/api/classes/{vc}/upload?name=light.txt", raw=b"Light has a wavelength and a speed. " * 40)
both = call(f"/api/voice/turn?sid=t8&files={room_file['id']}&class={vc}", raw=tone, stream=True)
assert sorted(both[-1]["sources"]) == ["cells.txt", "light.txt"], both[-1]
call(f"/api/classes/{vc}/delete", {})
# the Listen button: an answer read aloud sentence by sentence
spoken = call("/api/speak", {"text": "## Heading\n\nThe slope is the **rate of change**. It can be negative.\n\n- one point\n- two points"}, stream=True)
said_parts = [e for e in spoken if "audio" in e or "speak" in e]
assert len(said_parts) >= 2 and spoken[-1] == {"done": True} and all(("audio" in e) == natural for e in said_parts), spoken[-1]
assert refused("/api/speak", {"text": "   "})[0] == 400
quick = call("/api/voice/turn?sid=t9&voice=browser", raw=tone, stream=True)
assert [e for e in quick if "speak" in e] and not [e for e in quick if "audio" in e], "the quick voice is spoken by the browser"
llm.ENGINE.stop(); assert call("/api/voice/warm?voice=natural", {}) == {"ok": True}
for _ in range(100):
    if llm.ENGINE.running:
        break
    time.sleep(0.1)
assert llm.ENGINE.running, "switching the microphone on gets the AI model ready"
if natural:
    from bemypen import tts as _tts
    padded = np.concatenate([np.zeros(12000, np.float32), np.full(2400, 0.5, np.float32), np.zeros(24000, np.float32)])
    cut = _tts.trim_silence(padded, 24000)
    assert 0.2 < len(cut) / 24000 < 0.3 and _tts.trim_silence(np.zeros(1000, np.float32), 24000).size == 0, len(cut)
# a turn that fails must not spoil the next ones (it used to leave two user turns in a row, which Gemma refuses)
real_chat = llm.chat
def broken(*args, **kw):
    raise RuntimeError("engine fell over")
llm.chat = broken
failed = call("/api/voice/turn?sid=t2", raw=tone, stream=True)
assert failed[-1] == {"error": "engine fell over"} and hub.voice["t2"] == [], hub.voice["t2"]
llm.chat = real_chat
hub.voice["t3"] = [{"role": "user", "content": "left from an old failed turn"}, {"role": "user", "content": "and another"}]
for sid, first in (("t2", "Answer 2"), ("t3", "Answer 2")):
    events = call(f"/api/voice/turn?sid={sid}", raw=tone, stream=True)
    assert "".join(e.get("t", "") for e in events).startswith(first) and events[-1].get("done"), events[-2:]
assert [m["role"] for m in hub.voice["t2"]] == ["user", "assistant"]
print(f"voice room ok ({'natural voice' if natural else 'browser voice'})")

# ---- classroom: material in different formats, Teacher answers with sources -----------------------
cid = call("/api/classes/create", {"name": "Biology: plants!"})["id"]
assert cid == "biology-plants" and call("/api/classes/create", {"name": "Biology plants"})["id"] == "biology-plants-2"
call("/api/classes/biology-plants-2/delete", {})
text = ("Photosynthesis is how plants make food.\n\nPlants use light, water and carbon dioxide to make glucose and oxygen.\n\n"
        + "\n\n".join(f"Paragraph {i} about roots, stems and leaves in general." for i in range(40)))
up = call(f"/api/classes/{cid}/upload?name=bio%20notes.txt", raw=text.encode())
assert up["name"] == "bio notes.txt" and up["passages"] >= 2, up


def office(parts):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, xml in parts.items():
            z.writestr(name, xml)
    return buf.getvalue()


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
docx = office({"word/document.xml": f'<w:document {W}><w:body><w:p><w:r><w:t>Chlorophyll is the green </w:t></w:r><w:r><w:t>pigment.</w:t></w:r></w:p><w:p><w:r><w:t>It absorbs light.</w:t></w:r></w:p></w:body></w:document>'})
P = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
slide = lambda t: f'<p:sld {P}><p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>{t}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
pptx = office({"ppt/slides/slide2.xml": slide("Stomata let gases in and out"), "ppt/slides/slide1.xml": slide("Leaf structure"), "ppt/slides/slide10.xml": slide("Summary")})
stream_ = b"BT /F1 12 Tf 72 720 Td (The Calvin cycle builds sugar.) Tj ET"
objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream_) + stream_ + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
pdf, offsets = b"%PDF-1.4\n", []
for i, o in enumerate(objs, 1):
    offsets.append(len(pdf)); pdf += b"%d 0 obj\n" % i + o + b"\nendobj\n"
xref = len(pdf)
pdf += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets) + b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
for name, data, expect in (("cells.docx", docx, "Chlorophyll is the green pigment."), ("leaf.pptx", pptx, "Stomata"), ("calvin.pdf", pdf, "Calvin cycle"),
                           ("page.html", b"<html><style>x{}</style><body><h1>Roots</h1><p>Roots take up water.</p><script>bad()</script></body></html>", "Roots take up water.")):
    call(f"/api/classes/{cid}/upload?name={name}", raw=data)
    assert expect in classroom.extract_text(core.CLASS_DIR / cid / "material" / name), name
assert "bad()" not in classroom.extract_text(core.CLASS_DIR / cid / "material" / "page.html")
slides = classroom.extract_text(core.CLASS_DIR / cid / "material" / "leaf.pptx")
assert slides.index("Leaf structure") < slides.index("Stomata") < slides.index("Summary"), "slides in order"
code, why = refused(f"/api/classes/{cid}/upload?name=photo.jpg", raw=b"\xff\xd8\x00\x00binary")
assert code == 400 and "cannot be read" in why and not (core.CLASS_DIR / cid / "material" / "photo.jpg").exists()
assert refused(f"/api/classes/{cid}/upload?name=..%2F..%2Fevil.txt", raw=b"x")[0] is None and (core.CLASS_DIR / cid / "material" / "evil.txt").exists(), "paths are flattened"
call(f"/api/classes/{cid}/remove_file", {"name": "evil.txt"})
note = core.notes_dir(cfg) / "2026-12-25_10-00_Bio_class.md"; note.write_text("# Bio class\n\n## Transcript\n\n**[00:00:05]** Xylem carries water upward.\n", encoding="utf-8")
assert "2026-12-25_10-00_Bio_class.md" in call("/api/classes")["notes"]
call(f"/api/classes/{cid}/add_note", {"file": note.name})
info = call(f"/api/classes/{cid}")
assert [f["name"] for f in info["files"]] == ["2026-12-25_10-00_Bio_class.md", "bio notes.txt", "calvin.pdf", "cells.docx", "leaf.pptx", "page.html"], info["files"]
material, sources = classroom.material_for(cid, "What does chlorophyll absorb?", 400)
assert "cells.docx" in sources and "[source: cells.docx, part 1]" in material
events = call(f"/api/classes/{cid}/ask", {"question": "How do plants make glucose from light?"}, stream=True)
answer = "".join(e.get("t", "") for e in events)
assert events[-1]["done"] and "bio notes.txt" in events[-1]["sources"] and "[bio notes.txt]" in answer, events[-1]
events = call(f"/api/classes/{cid}/ask", {"question": "Quiz me"}, stream=True)
chat = call(f"/api/classes/{cid}")["chat"]
assert [t["q"] for t in chat] == ["How do plants make glucose from light?", "Quiz me"] and all(t["a"] for t in chat)
call(f"/api/classes/{cid}/clear_chat", {}); assert call(f"/api/classes/{cid}")["chat"] == []
empty = call("/api/classes/create", {"name": "Empty"})["id"]
events = call(f"/api/classes/{empty}/ask", {"question": "hello"}, stream=True); assert "no material yet" in events[-1]["error"]
call(f"/api/classes/{empty}/delete", {}); assert refused(f"/api/classes/{empty}")[0] == 400
assert refused("/api/classes/..%2Fdata/ask", {"question": "x"})[0] in (400, 404)
print("classroom ok")

# ---- models: choose, unload, links -------------------------------------------------------------
(llm.LLM_DIR / "second-model.gguf").write_bytes(b"GGUF" + b"1" * 10)
st = call("/api/models/select", {"file": "second-model.gguf"})
assert not st["loaded"] and st["chosen"] == "second-model.gguf" and [m["file"] for m in st["models"] if m["active"]] == ["second-model.gguf"]
assert json.loads((core.DATA_DIR / "config.json").read_text())["ai"]["model_file"] == "second-model.gguf", "choice is remembered"
assert refused("/api/models/select", {"file": "missing.gguf"})[0] == 400
call("/api/models/select", {"file": ""})
call("/api/chat", {"messages": [{"role": "user", "content": "hi"}]}, stream=True)
assert call("/api/status")["loaded"] and not call("/api/engine/stop", {})["loaded"]
assert web.model_url("https://huggingface.co/u/r/blob/main/My-Model.Q4_K_M.gguf") == ("https://huggingface.co/u/r/resolve/main/My-Model.Q4_K_M.gguf?download=true", "My-Model.Q4_K_M.gguf")
for bad in ("http://huggingface.co/u/r/resolve/main/m.gguf", "https://example.com/file.zip", "ftp://x/m.gguf", "not a link"):
    assert refused("/api/models/download", {"url": bad})[0] == 400, bad
assert refused("/api/open", {"what": "windows"})[0] == 400 and call("/api/open", {"what": "models"})["path"].endswith("llm")
print("models ok")

# ---- Visualizer: setup state, a picture with step-by-step progress, the picture file, delete ----
from bemypen import visual
vs = call("/api/status")["visual"]
assert not vs["ready"] and 7 < vs["missing_gb"] < 8 and len(vs["files"]) == 3 and "768 x 768" in vs["sizes"], vs
no_engine = call("/api/visual/generate", {"prompt": "a fox"}, stream=True)
assert "not installed yet" in no_engine[-1]["error"], no_engine
helpers.install_fake_visual(visual)
assert call("/api/status")["visual"]["ready"]
events = call("/api/visual/generate", {"prompt": "a red fox reading a book", "width": 512, "height": 512, "steps": 6, "seed": 77}, stream=True)
made = events[-1]["picture"]
assert [e["step"] for e in events if "step" in e] == [1, 2, 3, 4, 5, 6] and events[-1]["done"] and made["seed"] == 77 and made["width"] == 512, events
req = urllib.request.Request(f"http://127.0.0.1:{cfg['web']['port']}/visual/" + urllib.parse.quote(made["file"]))
with urllib.request.urlopen(req, timeout=30) as resp:
    assert resp.headers["Content-Type"] == "image/png" and resp.read()[:4] == b"\x89PNG"
assert call("/api/visual/list")[0]["prompt"] == "a red fox reading a book"
assert refused("/visual/..%2Fdata%2Fconfig.json")[0] == 404 and refused("/visual/nothing.png")[0] == 404
assert call("/api/visual/generate", {"prompt": " "}, stream=True)[-1] == {"error": "Describe the picture first."}
assert "ran out of memory" in call("/api/visual/generate", {"prompt": "out of memory"}, stream=True)[-1]["error"]
# start from an uploaded picture: the result has its size
src = call("/api/visual/source?name=holiday%20photo.png", raw=helpers.png_bytes(900, 600))
assert (src["width"], src["height"]) == (900, 600) and refused("/api/visual/source?name=x.png", raw=b"junk")[0] == 400
with urllib.request.urlopen(f"http://127.0.0.1:{cfg['web']['port']}/visual-source/{src['id']}", timeout=30) as resp:
    assert resp.read()[:4] == b"\x89PNG"
edited = call("/api/visual/generate", {"prompt": "the same beach at sunset", "source": src["id"], "strength": 0.45}, stream=True)[-1]["picture"]
assert (edited["width"], edited["height"]) == (900, 600) and edited["changed"] and edited["strength"] == 0.45, edited
again = call("/api/visual/source-from", {"file": edited["file"]}); assert (again["width"], again["height"]) == (900, 600)
assert refused("/visual-source/nothing")[0] == 404 and "no longer there" in call("/api/visual/generate", {"prompt": "x", "source": "gone"}, stream=True)[-1]["error"]
call("/api/visual/delete", {"file": edited["file"]})
call("/api/visual/delete", {"file": made["file"]}); assert call("/api/visual/list") == [] and refused("/api/visual/delete", {"file": "../x.png"})[0] == 400
print("visualizer ok")

# ---- Telegram settings (the bot itself is tested in test_telegram.py) ----
tg = call("/api/telegram")
assert tg["has_key"] is False and tg["users"] == [] and tg["running"] is False and "token" not in tg
assert refused("/api/telegram/key", {"key": "nonsense"})[0] == 400 and refused("/api/telegram/code", {})[0] == 400
assert call("/api/telegram/remove", {"id": 5})["users"] == [] and call("/api/telegram/enable", {"on": True})["enabled"] is True
print("telegram settings ok")

# ---- the real page in a real browser ----------------------------------------------------------------
try:
    from playwright.sync_api import sync_playwright
    import shutil
    chrome = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
except ImportError:
    chrome = None
if not chrome:
    print("browser part skipped (needs Playwright and Chrome)")
else:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        pg = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(hub.url)
        pg.wait_for_selector("#nav button.on")
        assert pg.inner_text("#nav button.on").strip() == "Chat" and "Ask anything" in pg.inner_text("#view")
        pg.fill("#box", "Show me a python loop"); pg.keyboard.press("Enter")
        pg.wait_for_selector(".msg.ai .code pre code")
        pg.wait_for_selector("#send")
        assert "for i in range(3):" in pg.inner_text(".msg.ai .code pre code") and "python loop.py" in pg.inner_text(".msg.ai")
        assert pg.inner_text(".col .item.on").strip() == "Show me a python loop", "the chat is saved and listed"
        assert "Loaded in memory" in pg.inner_text("#engine")
        if SHOTS:
            SHOTS.mkdir(parents=True, exist_ok=True); pg.screenshot(path=str(SHOTS / "web_chat.png"))
        # study files in the chat: one file, then a whole folder (the picture in it is skipped)
        import tempfile
        stuff = Path(tempfile.mkdtemp(prefix="bmp_files_"))
        (stuff / "plants.txt").write_text("Plants make glucose from light. " * 40, encoding="utf-8")
        (stuff / "unit").mkdir(); (stuff / "unit" / "cells.md").write_text("# Cells\n" + "A cell has a membrane. " * 40, encoding="utf-8")
        (stuff / "unit" / "light.txt").write_text("Light has a wavelength. " * 40, encoding="utf-8"); (stuff / "unit" / "photo.png").write_bytes(b"\x89PNG" + bytes(200))
        pg.set_input_files("#att", str(stuff / "plants.txt")); pg.wait_for_selector(".files .file")
        pg.fill("#box", "What do plants make?"); pg.keyboard.press("Enter"); pg.wait_for_selector(".msg.ai .src"); pg.wait_for_selector("#send")
        assert pg.inner_text(".msg.ai .src") == "Looked at: plants.txt" and "[plants.txt]" in pg.inner_text("#msgs")
        # the speaker icon at the end of an answer reads it aloud; a second click stops it
        listen = pg.locator(".msg.ai .tools button").last
        assert pg.locator(".msg.ai .tools button").count() == 2 and pg.locator(".msg.user .tools").count() == 0
        listen.click(); pg.wait_for_function("Say.btn !== null && Say.btn.title === 'Stop reading'")
        pg.wait_for_function("Say.sources.length > 0 || Say.pending > 0", timeout=30000)
        listen.click(); pg.wait_for_function("Say.btn === null")
        assert listen.get_attribute("title") == "Listen to this answer"
        listen.click(); pg.wait_for_function("Say.btn === null && document.querySelectorAll('.msg.ai .tools button.outline').length === 0", timeout=90000)   # read to the end
        pg.set_input_files("#attdir", str(stuff / "unit")); pg.wait_for_function("document.querySelectorAll('.files .file').length === 3")
        assert "1 other file in the folder skipped" in pg.inner_text("#say") and "study files (3)" in pg.inner_text(".files").lower()
        opened = call("/api/chats/" + call("/api/chats")[0]["id"])
        assert sorted(f["name"] for f in opened["files"]) == ["cells.md", "light.txt", "plants.txt"] and opened["messages"][-1]["sources"] == ["plants.txt"], opened
        if SHOTS:
            pg.screenshot(path=str(SHOTS / "web_chat_files.png"))
        pg.click(".files .file button"); pg.wait_for_function("document.querySelectorAll('.files .file').length === 2")
        pg.click("#nav button:nth-child(2)"); pg.wait_for_selector(".banner")
        pg.fill("#box", "<b>tell me something</b>"); pg.click("#send"); pg.wait_for_selector("#send")
        assert "nothing from this chat is written to disk" in pg.inner_text(".banner") and pg.locator(".msg.user b").count() == 0, "typed HTML is shown as text"
        assert len(call("/api/chats")) == 1, "incognito chats are never saved"
        if SHOTS:
            pg.screenshot(path=str(SHOTS / "web_incognito.png"))
        pg.click("text=Clear"); assert pg.locator(".msg").count() == 0
        pg.click("#nav button:has-text('Classroom')"); pg.wait_for_selector(".col .item")
        pg.click(".col .item"); pg.wait_for_selector(".files")
        assert "material (6)" in pg.inner_text(".files").lower() and "Teacher is ready" in pg.inner_text("#msgs")
        pg.once("dialog", lambda d: d.accept("History of Rome"))
        pg.click(".col .head button"); pg.wait_for_selector("text=Add your material")
        up = Path(core.HOME) / "it's rome.txt"; up.write_text("Rome was founded in 753 BC according to legend.\n\nThe Republic began in 509 BC.", encoding="utf-8")
        pg.set_input_files("#up", str(up)); pg.wait_for_selector(".file")
        assert "it's rome.txt" in pg.inner_text(".files") and pg.locator(".quick button").count() == 5
        pg.click(".quick button >> text=Teach me"); pg.wait_for_selector(".msg.teacher .src"); pg.wait_for_selector("#send")
        assert "[it's rome.txt]" in pg.inner_text(".msg.teacher") and "Looked at: it's rome.txt" in pg.inner_text(".msg.teacher .src")
        pg.click(".file button"); pg.wait_for_function("document.querySelectorAll('.file').length === 0")
        assert pg.locator(".quick button").count() == 0, "no quick actions without material"
        pg.click(".col .item >> text=Biology"); pg.wait_for_selector(".files")
        pg.fill("#box", "How do plants make glucose?"); pg.click("#send"); pg.wait_for_selector(".msg.teacher .src"); pg.wait_for_selector("#send")
        if SHOTS:
            pg.screenshot(path=str(SHOTS / "web_classroom.png"))
        pg.click("#nav button:has-text('Models')"); pg.wait_for_selector(".model")
        assert "second-model.gguf" in pg.inner_text("#view") and "IN USE" in pg.inner_text("#view") and "Gemma 3 4B" in pg.inner_text("#view")
        pg.fill("#murl", "https://example.com/not-a-model.zip"); pg.click("text=Download >> nth=-1"); pg.wait_for_function("document.querySelector('#merr').textContent.length > 0")
        assert ".gguf" in pg.inner_text("#merr")
        if SHOTS:
            pg.fill("#murl", ""); pg.screenshot(path=str(SHOTS / "web_models.png"))
        pg.click("#engine button"); pg.wait_for_function("document.querySelector('#engine').innerText.includes('Asleep')")
        # a running download: progress is painted in place, the page must not jump back to the top
        top = "document.querySelector('#view .page').scrollTop"
        pg.set_viewport_size({"width": 1280, "height": 520})
        hub.downloads.state = dict(active=True, file="big.gguf", text="Downloading big.gguf: 1.00 of 4.00 GB", error="")
        pg.evaluate("refreshStatus()"); pg.wait_for_selector("text=Download in progress")
        assert "(25%)" in pg.inner_text("#view") and pg.locator(".dl").count() == 2 and "Downloading 25%" in pg.inner_text("#engine")
        assert pg.locator("#view button:disabled").count() == 3, "the other Download buttons are off while one runs"
        pg.fill("#murl", "https://example.com/next.gguf"); pg.focus("#murl")
        pg.evaluate("document.querySelector('#view .page').scrollTop = 99999"); before = pg.evaluate(top)
        assert before > 100, before
        hub.downloads.state.update(text="Downloading big.gguf: 2.00 of 4.00 GB")
        pg.evaluate("refreshStatus()"); pg.wait_for_function("document.querySelector('#view').innerText.includes('(50%)')")
        assert pg.evaluate(top) == before, "progress must not move the page"
        assert pg.inner_text("#view").count("(50%)") == 2 and "Downloading 50%" in pg.inner_text("#engine")
        pg.evaluate("(() => { const t = Date.now() / 1000; DL.samples = [[t - 10, 1900], [t, 2000]]; paintDownload(); })()")
        assert "10 MB/s, about 3 min left" in pg.inner_text("#view") and pg.evaluate(top) == before
        if SHOTS:
            pg.set_viewport_size({"width": 1280, "height": 800}); pg.evaluate("document.querySelector('#view .page').scrollTop = 0")
            pg.screenshot(path=str(SHOTS / "web_download.png")); pg.set_viewport_size({"width": 1280, "height": 520})
            pg.evaluate("document.querySelector('#view .page').scrollTop = 99999"); before = pg.evaluate(top)
        hub.downloads.state.update(active=False, text="big.gguf was added.")
        pg.evaluate("refreshStatus()"); pg.wait_for_function("document.querySelector('#view').innerText.includes('big.gguf was added.')")
        assert pg.evaluate(top) > 100, "a full redraw keeps the place too"
        assert pg.input_value("#murl") == "https://example.com/next.gguf" and pg.evaluate("document.activeElement.id") == "murl"
        assert pg.locator("#view button:disabled").count() == 0 and "Downloading" not in pg.inner_text("#engine")
        hub.downloads.state.update(text="", error="cancelled")
        pg.evaluate("refreshStatus()"); pg.wait_for_function("document.querySelector('#view').innerText.includes('The download was cancelled.')")
        hub.downloads.state = dict(active=False, file="", text="", error="")
        assert not errors, errors
        # Visualizer in the browser: describe, make, see the picture, make another, gallery
        pg.click("#nav button:has-text('Visualizer')"); pg.wait_for_selector("#vprompt")
        pg.fill("#vprompt", "a slow red fox reading a book"); pg.select_option("select[title='Size in pixels']", "512 x 512")
        pg.click("#vgo"); pg.wait_for_function("document.querySelector('#vstate').textContent.startsWith('Step ')", timeout=30000)
        assert pg.locator("text=Cancel").count() == 1 and pg.is_disabled("#vprompt")
        pg.wait_for_selector("#vimg", timeout=60000); pg.wait_for_selector("#vgo")
        assert pg.evaluate("document.querySelector('#vimg').naturalWidth") == 512 and "512 x 512, 8 steps, seed" in pg.inner_text("#view")
        assert "a slow red fox reading a book" in pg.inner_text("#view") and "Made in" in pg.inner_text("#vstate")
        pg.fill("#vprompt", "a blue bird"); pg.click("#vgo"); pg.wait_for_function("Z.pics.length === 2 && !Z.busy", timeout=60000)
        assert pg.locator("img[data-f]").count() == 2 and pg.input_value("#vprompt") == "a blue bird"
        if SHOTS:
            pg.screenshot(path=str(SHOTS / "web_visualizer.png"))
        pg.click("img[data-f] >> nth=1"); pg.wait_for_function("Z.shown.prompt === 'a slow red fox reading a book'")
        pg.click("text=Use this description and seed"); assert pg.input_value("#vprompt") == "a slow red fox reading a book" and pg.input_value("#vseed") != ""
        # change a picture of your own: upload, describe, the result has the size of the upload
        mine = Path(tempfile.mkdtemp(prefix="bmp_pic_")) / "my desk.png"; mine.write_bytes(helpers.png_bytes(640, 360))
        pg.set_input_files("#vfile", str(mine)); pg.wait_for_selector("text=Changing your picture")
        assert "640 x 360 - the result has the same size" in pg.inner_text("#view") and pg.locator("select[title='Size in pixels']").count() == 0
        pg.fill("#vprompt", "the same desk, tidy, morning light"); pg.select_option("select[title^='How far']", "a lot")
        pg.click("#vgo"); pg.wait_for_function("Z.pics.length === 3 && !Z.busy", timeout=60000)
        pg.wait_for_function("document.querySelector('#vimg') && document.querySelector('#vimg').naturalWidth === 640 && document.querySelector('#vimg').naturalHeight === 360")
        assert "changed from your picture" in pg.inner_text("#view") and call("/api/visual/list")[0]["strength"] == 0.8
        if SHOTS:
            pg.evaluate("document.querySelector('#view .page').scrollTop = 0"); pg.screenshot(path=str(SHOTS / "web_visualizer_change.png"))
        pg.click("text=Remove picture"); pg.wait_for_selector("select[title='Size in pixels']")
        pg.click("text=Change this picture"); pg.wait_for_selector("text=Changing your picture")
        # Telegram page: first the key, then (shown here with made-up data) the code and the connected accounts
        pg.click("#nav button:has-text('Telegram')"); pg.wait_for_selector("#tkey")
        assert "@BotFather" in pg.inner_text("#view") and "travel through Telegram's servers" in pg.inner_text("#view")
        pg.fill("#tkey", "not a key"); pg.click("text=Save and connect"); pg.wait_for_selector("#view .err:has-text('does not look like a bot key')")
        pg.evaluate("clearInterval(T.timer); T.timer = 1; T.error = ''; T.st = { has_key: true, key_hint: '123456...AAAA', enabled: true, running: true, error: '', "
                    "bot: { username: 'mypen_bot', name: 'Pen Bot' }, code: { value: '48151623', seconds: 571 }, "
                    "users: [{ id: 111, name: 'Sukarna', username: 'sukarna', since: '2026-12-25T19:20' }] }; render()")
        view = pg.inner_text("#view")
        assert pg.inner_text("#tcode") == "4815 1623" and "9 min 31 s" in view and "Connected and listening" in view and "@mypen_bot" in view
        assert "Sukarna" in view and "CONNECTED ACCOUNTS (1)" in view.upper() and "123456...AAAA" in view and pg.locator("button:has-text('Disconnect')").count() == 1
        if SHOTS:
            pg.screenshot(path=str(SHOTS / "web_telegram.png"))
        pg.evaluate("T.timer = 0")
        pg.click("#nav button:has-text('Visualizer')"); pg.wait_for_selector("#vprompt")
        pg.evaluate("S.status.visual.ready = false; S.status.visual.engine = false; S.status.visual.files.forEach((f) => { f.installed = false; }); "
                    "S.status.visual.missing_gb = 7.5; render()")
        assert "Install the Visualizer" in pg.inner_text("#view") and "7.5 GB" in pg.inner_text("#view")
        if SHOTS:
            pg.screenshot(path=str(SHOTS / "web_visualizer_setup.png"))
        assert not errors, errors
        browser.close()
    print("browser ok")

    # ---- the voice chat room with a stand-in microphone: Chrome plays a sound file as the microphone
    import wave
    mic = Path(tempfile.mkdtemp(prefix="bmp_mic_")) / "mic.wav"
    rng = np.random.default_rng(1)
    speech = (rng.standard_normal(16000 * 2) * 0.25 * (0.6 + 0.4 * np.sin(np.arange(32000) / 900))).clip(-1, 1)   # 2 s of loud noise
    track = np.concatenate([np.zeros(16000), speech, np.zeros(16000 * 20)])                                        # then a long silence
    with wave.open(str(mic), "wb") as fh:
        fh.setnchannels(1); fh.setsampwidth(2); fh.setframerate(16000); fh.writeframes((track * 32767).astype("<i2").tobytes())
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, args=[
            "--no-sandbox", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
            f"--use-file-for-fake-audio-capture={mic}", "--autoplay-policy=no-user-gesture-required"])
        pg = browser.new_page(viewport={"width": 1280, "height": 800})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(hub.url + "/#room"); pg.wait_for_selector("#rswitch")
        assert pg.inner_text("#nav button.on").strip() == "Chat room" and pg.inner_text("#rstate") == "Microphone off"
        assert "Voice: natural" in pg.inner_text("#view select >> nth=1") and pg.evaluate("getComputedStyle(document.querySelector('#rcut')).visibility") == "hidden"
        assert "micoff" not in pg.inner_html("#rswitch") and pg.locator("#rswitch svg").count() == 1 and pg.inner_text("#rswitch").strip() == "", "the microphone button is an icon only"
        pg.wait_for_function("document.querySelector('#rball').width > 100 && V.dots && V.dots.length === 2600")
        lit = "(() => { const c = document.querySelector('#rball'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 40) n++; return n; })()"
        assert pg.evaluate(lit) > 800, "the ball is drawn"
        cells = Path(tempfile.mkdtemp(prefix="bmp_room_")) / "cells.txt"; cells.write_text("A cell has a membrane and a nucleus. " * 40, encoding="utf-8")
        pg.set_input_files("#att", str(cells)); pg.wait_for_selector(".files .file")
        assert "study files (1)" in pg.inner_text("#view").lower() and pg.evaluate("V.files.length") == 1
        pg.evaluate("(() => { window.seen = []; const set = V.set; V.set = (s, n) => { window.seen.push(s); set(s, n); }; window.amps = {}; "
                    "setInterval(() => { window.amps[V.state] = Math.max(window.amps[V.state] || 0, V.amp); }, 40); })()")
        pg.wait_for_timeout(400)
        pg.click("#rswitch"); pg.wait_for_function("V.on && V.state !== 'off'")
        pg.wait_for_selector(".msg.user", timeout=40000)                       # the page heard the "speech" and sent it
        assert pg.inner_text(".msg.user .body") == "What is the slope of a tangent?" and "YOU SAID" in pg.inner_text(".msg.user")
        pg.wait_for_function("V.turnDone && V.state === 'listening' && V.msgs.length === 2", timeout=60000)
        seen = pg.evaluate("window.seen")
        order = [x for i, x in enumerate(seen) if i == 0 or x != seen[i - 1]]
        assert order[:5] == ["listening", "hearing", "thinking", "speaking", "listening"], order
        amps = pg.evaluate("window.amps")
        assert amps["speaking"] > 3 * amps["off"] and amps["speaking"] > amps["thinking"] > amps["off"], f"the ball shakes when BeMyPen speaks: {amps}"
        assert "[cells.txt]" in pg.inner_text(".msg.ai .body") and pg.inner_text(".msg.ai .src") == "Looked at: cells.txt" and pg.evaluate("V.noise") < 0.01
        if SHOTS:
            pg.screenshot(path=str(SHOTS / "web_room.png"))
        pg.click("text=Clear"); pg.wait_for_function("V.msgs.length === 0"); assert "Talk with BeMyPen" in pg.inner_text("#msgs")
        pg.click("#nav button:has-text('Incognito')"); pg.wait_for_selector(".banner")
        assert pg.evaluate("!V.on && V.stream === null"), "leaving the room switches the microphone off"
        assert not errors, errors
        browser.close()
    print("voice room in the browser ok")

hub.stop(); assert not hub.running
try:
    call("/api/status"); raise AssertionError("the page must be off after stop")
except urllib.error.URLError:
    pass
assert hub.start(), "and can be switched on again"; hub.stop()
llm.ENGINE.stop()
print("WEB TESTS PASSED")
