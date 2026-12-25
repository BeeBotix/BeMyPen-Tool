"""Local AI: engine start/stop, streaming answers, long notes, summaries, installer choices."""
import io
import json
import os
import threading
import time
import zipfile
import http.server

import helpers
from bemypen import core, llm, setup_ai

cfg = helpers.fresh_config(core)
assert llm.status(cfg)["engine"] is None and not llm.ready(cfg)
assert llm.summarize(cfg, "word " * 100) is None, "no AI installed -> no summary, no error"
helpers.install_fake_ai(llm)
st = llm.status(cfg); assert st["engine"] == "built-in" and st["model"] == "test-model-Q4.gguf", st

# engine: starts hidden, waits while the model loads, streams an answer
said, tokens = [], []
t0 = time.time()
answer = llm.chat(cfg, [{"role": "user", "content": "hello there"}], tokens.append, say=said.append)
assert answer.startswith("Answer 1 at temperature 0.3") and "".join(tokens) == answer and len(tokens) > 3, answer
assert llm.ENGINE.running and said and "Starting the local AI" in said[0]
log_text = (core.LOG_DIR / "llama-server.log").read_text()
assert "ctx 8192" in log_text and "ngl None" in log_text, log_text     # GPU/RAM split left to the engine
first_base = llm.ENGINE._base
llm.chat(cfg, [{"role": "user", "content": "again"}]); assert llm.ENGINE._base == first_base, "engine must be reused"
print(f"engine start + streaming ok ({time.time() - t0:.1f}s)")

# a model that prints its turn markers and then invents the rest of the conversation: the answer ends at the marker
tokens.clear()
answer = llm.chat(cfg, [{"role": "user", "content": "runon please"}], tokens.append)
assert answer == "Mindtree is an IT company. Use a < b in code." and "".join(tokens) == answer, (answer, "".join(tokens))
tokens.clear()
answer = llm.chat(cfg, [{"role": "user", "content": "stopcheck"}], tokens.append)   # stop list goes to the engine; a lone "<" at the end is kept
assert answer == f"stop list sent: {len(llm.STOP_MARKERS)} <" and "".join(tokens).strip() == answer, (answer, tokens)
vp = llm.visible_part
assert vp("Hello<|im_end|>\n<|im_start|>user") == ("Hello", True) and vp("Hello<|im_e") == ("Hello", False) and vp("a < b") == ("a < b", False)
assert vp("done.\n### Instruction:\nnext") == ("done.", True) and vp("line\n") == ("line", False) and vp("x </s> y")[0] == "x "
assert vp("<start_of_turn>model") == ("", True) and vp("") == ("", False) and vp("USER: hi") == ("USER: hi", False)
print("turn markers ok")

# models such as Gemma refuse a conversation whose turns do not alternate: BeMyPen puts it in order first
t = llm.tidy_messages
u, a = (lambda text: {"role": "user", "content": text}), (lambda text: {"role": "assistant", "content": text})
assert t([u("one"), u("two"), a("ok"), a(""), u("three")]) == [u("one\n\ntwo"), a("ok"), u("three")]
assert t([{"role": "system", "content": "be kind"}, a("stray answer"), u("hi")]) == [{"role": "system", "content": "be kind"}, u("hi")]
assert t([u(" "), {"role": "tool", "content": "x"}]) == [] and t([u("q"), a("x"), a("y")]) == [u("q"), a("x\n\ny")]
assert llm.chat(cfg, [u("first thing"), u("second thing")]).startswith("Answer 1 at temperature 0.3 about: first thing")
assert llm.chat(cfg, [a("left over"), u("hello"), a("hi"), a("again"), u("bye")]).startswith("Answer 3")
print("turn order ok")

# default model: nothing chosen -> BeMyPen's own general model, not simply the biggest file; a choice always wins
import shutil as _sh
big = llm.LLM_DIR / "zz-coder-15b.gguf"; big.write_bytes(b"x" * 5000)
assert llm.find_model(cfg).name == "zz-coder-15b.gguf", "without a built-in model the biggest file is used"
own = llm.LLM_DIR / llm.MODELS["small"]["file"]; _sh.copy(llm.LLM_DIR / "test-model-Q4.gguf", own)
assert llm.find_model(cfg).name == own.name, "the built-in model is the default"
cfg3 = helpers.fresh_config(core); cfg3["ai"]["model_file"] = "zz-coder-15b.gguf"
assert llm.find_model(cfg3).name == "zz-coder-15b.gguf"
big.unlink(); own.unlink()
print("default model ok")

# explicit GPU layers and a different context size are passed through
cfg2 = helpers.fresh_config(core); cfg2["ai"].update(gpu_layers=20, context=4096)
llm.ENGINE.stop(); assert not llm.ENGINE.running
llm.chat(cfg2, [{"role": "user", "content": "x"}])
assert "ctx 4096" in (core.LOG_DIR / "llama-server.log").read_text() and "ngl 20" in (core.LOG_DIR / "llama-server.log").read_text()
llm.ENGINE.stop()

# an engine that refuses the extra options is started again with only the basic ones
os.environ["FAKE_REJECT_EXTRA"] = "1"
assert llm.chat(cfg, [{"role": "user", "content": "retry please"}]).startswith("Answer 1")
del os.environ["FAKE_REJECT_EXTRA"]; llm.ENGINE.stop()
print("option fallback ok")

# idle shutdown
llm.chat(cfg, [{"role": "user", "content": "x"}]); llm.ENGINE.last_used -= 3600
llm.ENGINE.stop_if_idle(cfg); assert not llm.ENGINE.running
print("idle stop ok")

# picking the relevant parts of long notes
paras = [f"**[00:{i:02d}:05]** Segment {i}: general talk about schedules and rooms and other things." for i in range(60)]
paras[41] = "**[00:41:05]** The derivative is the slope of the tangent line at that point."
picked = llm.pick_relevant("what is the slope of the tangent?", paras, 300)
assert 41 in picked and 40 in picked and 42 in picked and len(picked) < 20 and picked == sorted(picked), picked
assert llm.pick_relevant("anything", paras[:3], 5000) == [0, 1, 2]
assert llm.est_tokens("नमस्ते दोस्तों आज का विषय") > llm.est_tokens("hello friends today"), "Hindi counts as more tokens"
notes = "# Maths\n\n- Date: x\n\n## Summary\n\n- short summary\n\n## Transcript\n\n" + "\n\n".join(paras) + "\n\n---\nEnded 10:00\n"
ctx, partial = llm.notes_context(notes, "slope of the tangent", 500)
assert partial and "slope of the tangent line" in ctx and "short summary" in ctx and "TITLE: Maths" in ctx
print("relevant-part picking ok")

# the tutor: grounded answer, history, regenerate, and shrinking when the notes do not fit
ans = llm.ask(cfg, notes, [], "Explain the slope please")
assert "slope" in ans and "[00:01:05]" in ans and "Beyond the notes:" in ans, ans
ans2 = llm.ask(cfg, notes, [("Explain the slope please", ans)], "And again?", creative=True)
assert ans2.startswith("Answer 4 at temperature 0.8"), ans2
llm.ENGINE.stop(); os.environ["FAKE_CTX_CHARS"] = "9000"
long_notes = notes.replace("general talk", "general talk " * 12)
ans3 = llm.ask(cfg, long_notes, [], "Explain the slope please")
assert "slope" in ans3, "must retry with less context instead of failing"
del os.environ["FAKE_CTX_CHARS"]; llm.ENGINE.stop()
print("tutor ok")

# summaries: single pass, long transcript in parts, writing into the notes file
assert "Key points" in llm.summarize(cfg, "\n\n".join(paras[:10]))
small = helpers.fresh_config(core); small["ai"]["context"] = 2200
said.clear(); s = llm.summarize(small, "\n\n".join(paras), said.append)
assert "Key points" in s and any("part 2 of" in x for x in said), said
f = core.DATA_DIR / "n.md"; f.write_text(notes, encoding="utf-8")
assert llm.resummarize(cfg, f) and "Exercise 4.2" in f.read_text(encoding="utf-8") and "short summary" not in f.read_text(encoding="utf-8")
assert f.read_text(encoding="utf-8").index("## Summary") < f.read_text(encoding="utf-8").index("## Transcript")
assert llm.as_prompt(notes).count("NOTES START") == 1 and "Segment 5" in llm.as_prompt(notes)
llm.ENGINE.stop()
print("summaries ok")

# installer: which release files it chooses (names as published in December 2026)
names = ["cudart-llama-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-13.5-x64.zip", "llama-b13494-bin-win-cpu-x64.zip",
         "llama-b13494-bin-win-cuda-12.4-x64.zip", "llama-b13494-bin-win-cuda-13.5-x64.zip", "llama-b13494-bin-win-vulkan-x64.zip",
         "llama-b13494-bin-ubuntu-x64.zip", "llama-b13494-bin-macos-arm64.zip"]
assets = [{"name": n, "browser_download_url": "http://x/" + n, "size": 1} for n in names]
pick = lambda nv, win=True: [a["name"] for a in setup_ai.pick_assets(assets, nv, win)]
assert pick(True) == ["llama-b13494-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"], pick(True)
assert pick(False) == ["llama-b13494-bin-win-cpu-x64.zip"] and pick(False, False) == ["llama-b13494-bin-ubuntu-x64.zip"]
assert setup_ai.pick_assets([], True) == []
real = """llama-b13557-bin-macos-arm64.tar.gz llama-b13557-xcframework.zip llama-b13557-bin-ubuntu-x64.tar.gz llama-b13557-bin-ubuntu-arm64.tar.gz
llama-b13557-bin-ubuntu-vulkan-x64.tar.gz llama-b13557-bin-ubuntu-cuda-12.8-x64.tar.gz cudart-llama-b13557-bin-ubuntu-cuda-12.8-x64.tar.gz
llama-b13557-bin-win-cpu-x64.zip llama-b13557-bin-win-cpu-arm64.zip llama-b13557-bin-win-opencl-adreno-arm64.zip llama-b13557-bin-win-cuda-12.4-x64.zip
cudart-llama-bin-win-cuda-12.4-x64.zip llama-b13557-bin-win-cuda-13.5-x64.zip cudart-llama-bin-win-cuda-13.5-x64.zip llama-b13557-bin-win-cuda-13.5-arm64.zip
cudart-llama-bin-win-cuda-13.5-arm64.zip llama-b13557-bin-win-vulkan-x64.zip llama-b13557-bin-win-vulkan-arm64.zip llama-b13557-bin-win-sycl-x64.zip
llama-b13557-bin-win-rocm-10.0-x64.zip llama-b13557-ui.tar.gz""".split()   # the file list of the real release b13557
assets = [{"name": n, "browser_download_url": "http://x/" + n, "size": 1} for n in real]
assert pick(True) == ["llama-b13557-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"], pick(True)
assert pick(False) == ["llama-b13557-bin-win-cpu-x64.zip"] and pick(False, False) == ["llama-b13557-bin-ubuntu-x64.tar.gz"]
assert setup_ai.pick_assets([a for a in assets if "ui.tar" in a["name"]], True) == []

# installer: download + unpack from a stand-in release server, replacing the old engine
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("build/bin/llama-server", helpers.FAKE_SERVER); z.writestr("build/bin/libllama.so", "x")
payload = buf.getvalue()
MODE = {"now": "plain"}
class H(http.server.BaseHTTPRequestHandler):
    """Stand-in for the GitHub release API in the shapes llama.cpp has used."""
    def log_message(self, *a): pass
    def do_GET(self):
        base = f"http://127.0.0.1:{self.server.server_port}"
        files = lambda tag: [{"name": f"llama-{tag}-bin-ubuntu-x64.zip", "size": len(payload), "browser_download_url": base + "/file.zip"}]
        mode, code, b = MODE["now"], 200, b""
        if mode == "limit":
            code, b = 403, b'{"message": "API rate limit exceeded"}'
        elif self.path == "/releases/latest":
            if mode == "plain":        # until late 2026: the latest release carries the program files
                b = json.dumps({"tag_name": "b99999", "assets": files("b99999")}).encode()
            elif mode == "pointer":    # a version milestone that names its build in nightly-tag.txt
                b = json.dumps({"tag_name": "v1.0.0", "assets": [{"name": "nightly-tag.txt", "browser_download_url": base + "/nightly-tag.txt"}]}).encode()
            elif mode == "list":       # a milestone with nothing usable attached
                b = json.dumps({"tag_name": "v1.0.0", "assets": []}).encode()
            else:
                code, b = 404, b'{"message": "Not Found"}'
        elif self.path == "/nightly-tag.txt":
            b = b"b88888\n"
        elif self.path == "/releases/tags/b88888":
            b = json.dumps({"tag_name": "b88888", "prerelease": True, "assets": files("b88888")}).encode()
        elif self.path.startswith("/releases?"):
            found = [] if mode == "none" else [
                {"tag_name": "b77779", "draft": True, "assets": files("b77779")},
                {"tag_name": "b77778", "prerelease": True, "assets": [{"name": "llama-b77778-ui.tar.gz", "browser_download_url": base + "/x"}]},
                {"tag_name": "b77777", "prerelease": True, "assets": files("b77777")}]
            b = json.dumps(found).encode()
        else:
            b = payload
        self.send_response(code); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
API = f"http://127.0.0.1:{srv.server_port}"
for mode, tag in (("plain", "b99999"), ("pointer", "b88888"), ("list", "b77777"), ("missing", "b77777")):
    MODE["now"] = mode
    release, chosen = setup_ai.find_release(False, API)
    assert release["tag_name"] == tag and chosen[0]["name"] == f"llama-{tag}-bin-ubuntu-x64.zip", (mode, release["tag_name"])
for mode, words in (("none", "No suitable engine file"), ("limit", "Try again in an hour")):
    MODE["now"] = mode
    try:
        setup_ai.find_release(True, API); raise AssertionError(mode)
    except RuntimeError as exc:
        assert words in str(exc) and "cudart-llama-bin-win-cuda-12.4-x64.zip" in str(exc) and str(llm.RUNTIME_DIR) in str(exc), str(exc)
try:
    setup_ai.find_release(False, "http://127.0.0.1:9"); raise AssertionError("no server")
except RuntimeError as exc:
    assert "could not be read" in str(exc) and "bin-win-cpu-x64.zip" in str(exc)
MODE["now"] = "pointer"      # what GitHub answers since llama.cpp 1.0: the installer must still get an engine
said.clear()
server = setup_ai.install_engine(said.append, api=API)
assert server.name == "llama-server" and "build" in server.parts and os.access(server, os.X_OK)
assert "b88888" in (llm.RUNTIME_DIR / "VERSION.txt").read_text() and not list(llm.RUNTIME_DIR.glob("*.zip"))
assert not llm.RUNTIME_DIR.with_name("engine.new").exists() and any("installed" in x for x in said)
setup_ai.llm.MODELS["small"] = dict(setup_ai.llm.MODELS["small"], url=f"http://127.0.0.1:{srv.server_port}/model", file="dl-test.gguf")
m = setup_ai.install_model("small", said.append); assert m.is_file() and m.stat().st_size == len(payload)
assert all(k in llm.MODELS["large"] for k in ("url", "file", "size_gb", "note")) and llm.MODELS["large"]["url"].startswith("https://huggingface.co/")
print("installer ok")
print("LLM TESTS PASSED")
