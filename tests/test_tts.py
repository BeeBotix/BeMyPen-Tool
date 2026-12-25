"""Reading voice: text clean-up, real speech (when the voice files are present), stopping, download."""
import http.server, json, os, tempfile, threading, time
from pathlib import Path

import helpers

assert helpers.ROOT.is_dir()  # importing helpers also points BeMyPen at a temporary data folder
from bemypen import core, tts

# text preparation
assert tts.clean_for_speech("**[00:01:10]** So **today** we `start` chapter 4. See [the doc](http://x.y/z)") == "So today we start chapter 4. See the doc"
assert tts.clean_for_speech("> **[00:00:11] Marked as important**") == "Marked as important"
assert tts.clean_for_speech("- **Key points**") == "Key points"
s = tts.split_sentences("First one. Second one? Third! " + "word " * 120 + "end. यह पहला वाक्य है। यह दूसरा है।")
assert s[:3] == ["First one.", "Second one?", "Third!"] and all(len(x) <= 261 for x in s) and s[-1] == "यह दूसरा है।", s
cfg = json.loads(json.dumps(core.DEFAULTS))
assert tts.pick_voice(cfg, "Hello there") == ("af_heart", "en-us") and tts.pick_voice(cfg, "नमस्ते दोस्तों") == ("hf_alpha", "hi")
cfg["tts"]["voice"] = "bm_george"; assert tts.pick_voice(cfg, "Hello") == ("bm_george", "en-gb"); cfg["tts"]["voice"] = "af_heart"
print("text preparation ok")

VOICE = Path(os.environ.get("BEMYPEN_TEST_VOICE", ""))   # folder with kokoro-v1.0.onnx and voices-v1.0.bin
if VOICE.is_dir() and (VOICE / tts.FILES[0]).is_file():
    tts.TTS_DIR = VOICE
    # real synthesis with the real voice files; playback replaced by a recorder
    played, events = [], []
    def fake_play(path, seconds, cancelled):
        import wave
        with wave.open(str(path)) as w: played.append((w.getframerate(), w.getnframes() / w.getframerate()))
    tts.play_wav = fake_play
    sp = tts.Speaker(cfg, lambda k, p: events.append((k, p)))
    t0 = time.time()
    sp.speak([(3, "**[00:00:05]** Today we continue with chapter four. The key idea is the slope."), (4, "- Homework is due on Monday."), (5, "आज का विषय ढलान है।")])
    while sp.busy: time.sleep(0.1)
    print(f"spoke 3 items as {len(played)} sentences, {sum(d for _, d in played):.1f}s of audio, made in {time.time()-t0:.1f}s; engine: {sp.engine}")
    pos = [p for k, p in events if k == "tts_pos"]
    assert pos == [3, 3, 4, 5] and events[-1] == ("tts_done", None), events
    assert len(played) == 4 and all(r == 24000 and 0.8 < d < 8 for r, d in played), played

    # stopping in the middle: no "done", and it really stops
    events.clear(); played.clear()
    tts.play_wav = lambda path, seconds, cancelled: [time.sleep(0.05) for _ in range(40) if not cancelled()]
    sp.speak([(i, "This is a fairly long sentence that takes a moment to say out loud.") for i in range(6)])
    deadline = time.time() + 90            # wait for the first sentence however slow this computer is
    while not any(e[0] == "tts_pos" for e in events) and time.time() < deadline:
        time.sleep(0.1)
    time.sleep(0.5); sp.stop(); time.sleep(1.5)
    assert not sp.busy and ("tts_done", None) not in events and 1 <= len([e for e in events if e[0] == "tts_pos"]) < 6, events
    print("stop ok")

else:
    print("real speech skipped (set BEMYPEN_TEST_VOICE to a folder with the voice files to run it)")

# voice download: served from a local stand-in for the release page
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = b"x" * 700_000; self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
tts.TTS_DIR = Path(tempfile.mkdtemp()) / "tts"; tts.RELEASE = f"http://127.0.0.1:{srv.server_port}/"
assert not tts.files_ready(); said = []; tts.download_files(said.append)
assert tts.files_ready() and not list(tts.TTS_DIR.glob("*.part")) and said, said
print("download ok:", said[0])

# notes file helpers used by "Summarise" in the library
text = "# Title\n\n- Date: x\n\n## Transcript\n\n**[00:00:01]** hello world\n\n---\nEnded 10:00 · length 00:01:00\n"
h, sm, tr, ft = core.split_notes(text); assert sm == "" and tr.startswith("**[00:00:01]**") and ft.startswith("---")
again = core.join_notes(h, "- point one", tr, ft)
h2, sm2, tr2, ft2 = core.split_notes(again); assert (h2.strip(), sm2, tr2, ft2) == (h.strip(), "- point one", tr, ft), again
assert core.join_notes(h, "", tr, ft) == text
print("notes split/join ok"); print("TTS TESTS PASSED")
