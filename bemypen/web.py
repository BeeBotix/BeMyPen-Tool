"""
The local AI web page: Chat, Incognito chat, voice Chat room, Classroom with Teacher, and Models.

BeMyPen serves this page only to this PC (address 127.0.0.1), on http://localhost:7777 by
default. It works while BeMyPen is running, also when hidden in the tray, and can be
switched off. The page talks to the same local AI engine as the rest of BeMyPen.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import queue
import re
import secrets
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import APP_NAME, __version__, classroom, core, icons, llm, telegram, visual
from .core import IS_WIN, log

WEB_DIR = core.PKG_DIR / "webapp"
CHATS_DIR = core.DATA_DIR / "chats"
ATTACH_DIR = core.DATA_DIR / "attachments"
ALLOWED_HOSTS = {"localhost", "127.0.0.1", "bemypen.localhost", "[::1]"}
STATIC = {"/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("style.css", "text/css; charset=utf-8"),
          "/logo.png": ("../assets/logo.png", "image/png")}

ASSISTANT = (
    "You are the assistant on BeMyPen's local AI page. You run entirely on the user's own PC. Help with "
    "programming questions and everyday questions. Be direct and practical: give the answer first, then a "
    "short explanation. For code, give a complete example in a fenced code block with the language named, "
    "and say how to run it. If you are not sure about something, say so. Use Markdown. No emoji."
)


STUDY = (
    "\n\nThe user attached study material to this chat. When a question is about it, answer from the MATERIAL "
    "below and name the file you used in square brackets, like [notes.pdf]. You can teach it step by step, "
    "summarise it, or quiz the user when asked. If the material does not cover the question, say so in one "
    "sentence and then answer from what you know.\n\nMATERIAL\n--------\n"
)
VOICE = (
    "You are BeMyPen's voice partner in a spoken conversation on the user's own PC. Your words are read aloud, "
    "so talk like a person: one to three short sentences, plain words, no Markdown, no lists, no code, no "
    "emoji, no stage directions. Answer in the language the user speaks. What the user said comes from speech "
    "recognition and may contain small mistakes; if it makes no sense, ask them to say it again."
)
VOICE_FILES = (
    " The user added study files. Explain from the MATERIAL when the question is about it, name the file in "
    "passing (for example: your notes say ...), and say so when the material does not cover it."
)
VOICE_CLASS = (
    " You are Teacher for the class named below. Explain from the MATERIAL when the question is about it, and "
    "say so when the material does not cover it.\n\n"
)


def fit_messages(cfg: dict, system: str, messages: list) -> list:
    """System prompt plus as many of the newest messages as fit the model's context window."""
    ai = cfg.get("ai") or {}
    budget = int(ai.get("context") or 8192) - int(ai.get("answer_tokens") or 900) - llm.est_tokens(system) - 120
    kept: list = []
    for m in reversed(messages):
        role, content = m.get("role"), str(m.get("content") or "")
        if role not in ("user", "assistant") or not content.strip():
            continue
        cost = llm.est_tokens(content) + 8
        if kept and cost > budget:
            break
        if cost > budget:  # one huge message: keep its end
            content = content[-max(500, int(budget * 3)):]
            cost = budget
        kept.append({"role": role, "content": content})
        budget -= cost
    while kept and kept[-1]["role"] != "user":  # a conversation must start with the user
        kept.pop()
    return [{"role": "system", "content": system}] + kept[::-1]


def model_url(url: str) -> tuple:
    """Check a model link and return (download url, file name). Hugging Face page links are converted."""
    url = url.strip()
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.netloc:
        raise ValueError("The link must start with https://")
    name = urllib.parse.unquote(parts.path.rsplit("/", 1)[-1])
    if not name.lower().endswith(".gguf"):
        raise ValueError("The link must point to a .gguf model file (the file name ends with .gguf).")
    path = parts.path
    if parts.netloc.lower().endswith("huggingface.co") and "/blob/" in path:
        path = path.replace("/blob/", "/resolve/", 1)
    name = re.sub(r'[\\/:*?"<>|]', "_", name)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "download=true", "")), name


class Downloads:
    """One model download at a time, with progress the page can show."""

    def __init__(self):
        self.state = dict(active=False, file="", text="", error="")
        self._cancel = False

    def start(self, url: str) -> str:
        if self.state["active"]:
            raise ValueError("A download is already running.")
        link, name = model_url(url)
        target = llm.LLM_DIR / name
        if target.exists():
            raise ValueError(f"{name} is already in the models folder.")
        self._cancel = False
        self.state = dict(active=True, file=name, text="Starting the download...", error="")

        def work() -> None:
            from . import setup_ai
            try:
                setup_ai.download(link, target, lambda text: self.state.update(text=text), name,
                                  lambda: self._cancel)
                self.state.update(active=False, text=f"{name} was added.")
            except Exception as exc:
                log.exception("model download failed")
                target.with_name(target.name + ".part").unlink(missing_ok=True)
                self.state.update(active=False, text="", error="cancelled" if self._cancel else str(exc))

        threading.Thread(target=work, daemon=True).start()
        return name

    def start_engine(self) -> None:
        """Download the AI engine (llama.cpp) that suits this PC."""
        if self.state["active"]:
            raise ValueError("A download is already running.")
        self._cancel = False
        self.state = dict(active=True, file="AI engine", text="Looking up the newest AI engine...", error="")

        def work() -> None:
            from . import setup_ai
            try:
                setup_ai.install_engine(lambda text: self.state.update(text=text), lambda: self._cancel)
                self.state.update(active=False, text="The AI engine was installed.")
            except Exception as exc:
                log.exception("engine download failed")
                self.state.update(active=False, text="", error="cancelled" if self._cancel else str(exc))

        threading.Thread(target=work, daemon=True).start()

    def start_visual(self) -> None:
        """Download what the Visualizer still misses: the picture engine and the three model files."""
        if self.state["active"]:
            raise ValueError("A download is already running.")
        self._cancel = False
        self.state = dict(active=True, file="Visualizer", text="Getting the Visualizer ready...", error="")

        def work() -> None:
            try:
                visual.install(lambda text: self.state.update(text=text), lambda: self._cancel)
                self.state.update(active=False, text="The Visualizer was installed.")
            except Exception as exc:
                log.exception("visualizer download failed")
                for part in visual.MODEL_DIR.glob("*.part"):
                    part.unlink(missing_ok=True)
                self.state.update(active=False, text="", error="cancelled" if self._cancel else str(exc))

        threading.Thread(target=work, daemon=True).start()

    def cancel(self) -> None:
        self._cancel = True


class Attachments:
    """Study files attached to a chat. Only their text is kept: in data/attachments for saved
    chats, in memory for the Incognito chat (gone when BeMyPen closes)."""

    def __init__(self):
        self.memory: dict = {}
        self.lock = threading.Lock()

    def add(self, filename: str, data: bytes, keep: bool) -> dict:
        name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", Path(filename).name).strip() or "file.txt"
        if len(data) > classroom.MAX_FILE_BYTES:
            raise ValueError("this file is larger than 80 MB")
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / name
            target.write_bytes(data)
            try:
                text = classroom.extract_text(target)
            except ValueError:
                raise
            except Exception as exc:
                log.exception("could not read %s", name)
                raise ValueError(f"this file could not be read ({exc})") from exc
        if not text.strip():
            raise ValueError("no text was found in this file (a scanned PDF has only pictures of pages)")
        item = dict(id=f"{dt.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}", name=name, chars=len(text),
                    chunks=classroom.make_chunks(text))
        if keep:
            ATTACH_DIR.mkdir(parents=True, exist_ok=True)
            (ATTACH_DIR / f"{item['id']}.json").write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
        else:
            with self.lock:
                while len(self.memory) >= 60:   # the Incognito chat keeps at most 60 files in memory
                    self.memory.pop(next(iter(self.memory)))
                self.memory[item["id"]] = item
        return dict(id=item["id"], name=name, chars=len(text), passages=len(item["chunks"]))

    def get(self, file_id: str) -> dict | None:
        if not re.fullmatch(r"[\w\-]{1,60}", file_id or ""):
            return None
        with self.lock:
            if file_id in self.memory:
                return self.memory[file_id]
        try:
            return json.loads((ATTACH_DIR / f"{file_id}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def remove(self, file_id: str) -> None:
        if re.fullmatch(r"[\w\-]{1,60}", file_id or ""):
            with self.lock:
                self.memory.pop(file_id, None)
            (ATTACH_DIR / f"{file_id}.json").unlink(missing_ok=True)

    def material(self, ids: list, question: str, budget_tokens: int) -> tuple:
        """(matching passages with their sources, files used, number of attached files that are gone)."""
        passages, lost = [], 0
        for file_id in ids[:60]:
            item = self.get(str(file_id))
            if item is None:
                lost += 1
                continue
            passages += [(item["name"], n + 1, text) for n, text in enumerate(item["chunks"])]
        picked = llm.pick_relevant(question, [p[2] for p in passages], budget_tokens)
        blocks, sources = [], []
        for i in picked:
            name, n, text = passages[i]
            blocks.append(f"[source: {name}, part {n}]\n{text}")
            if name not in sources:
                sources.append(name)
        return "\n\n".join(blocks), sources, lost


def natural_voice() -> bool:
    """Is the natural reading voice (Kokoro) installed? Otherwise the browser's own voice speaks."""
    try:
        import importlib.util
        from . import tts
        return importlib.util.find_spec("kokoro_onnx") is not None and tts.files_ready()
    except Exception:
        return False


def cut_sentences(text: str, final: bool = False) -> tuple:
    """(complete sentences ready to be spoken, the unfinished rest). Very short pieces wait for more text."""
    out, start = [], 0
    for m in re.finditer(r"[.!?\u0964]+[\"')\]]*\s+|\n+", text):
        piece = text[start:m.end()].strip()
        if len(piece) >= 12:
            out.append(piece)
            start = m.end()
    rest = text[start:]
    if final and rest.strip():
        out.append(rest.strip())
        rest = ""
    return out, rest


class Handler(BaseHTTPRequestHandler):
    server_version = "BeMyPen"
    hub: "Hub" = None  # set by Hub.start

    def log_message(self, *args) -> None:  # keep the log file quiet; nothing about chats is logged
        pass

    # -- helpers ------------------------------------------------------------------
    def _guard(self) -> bool:
        """Only this PC's own browser may talk to the page."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        origin = self.headers.get("Origin")
        ok = host in ALLOWED_HOSTS
        if ok and origin:
            ok = (urllib.parse.urlsplit(origin).hostname or "").lower() in {h.strip("[]") for h in ALLOWED_HOSTS}
        if not ok:
            self._json({"error": "not allowed"}, 403)
        return ok

    def _json(self, obj, code: int = 200) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _file(self, path: Path, kind: str, replace: dict | None = None) -> None:
        data = path.read_bytes()
        for key, value in (replace or {}).items():
            data = data.replace(key.encode(), value.encode("utf-8"))
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self, limit: int = classroom.MAX_FILE_BYTES + 1024) -> bytes:
        size = int(self.headers.get("Content-Length") or 0)
        if size > limit:
            raise ValueError("too large")
        return self.rfile.read(size) if size else b""

    def _data(self) -> dict:
        raw = self._body(8 * 1024 * 1024)
        return json.loads(raw.decode("utf-8")) if raw else {}

    def _stream(self):
        """Start a line-by-line JSON stream. Returns (send, gone)."""
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        alive, lock = [True], threading.Lock()

        def send(obj) -> None:
            with lock:   # the voice chat room writes from two threads (answer text and spoken sentences)
                if alive[0]:
                    try:
                        self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
                        self.wfile.flush()
                    except OSError:
                        alive[0] = False  # the browser stopped listening (Stop button or closed tab)

        return send, (lambda: not alive[0])

    # -- GET ------------------------------------------------------------------------
    def do_GET(self) -> None:
        if not self._guard():
            return
        path = urllib.parse.urlsplit(self.path).path
        cfg = self.hub.cfg
        try:
            if path in ("/", "/index.html"):
                self._file(WEB_DIR / "index.html", "text/html; charset=utf-8",
                           {"__ICONS__": json.dumps(icons.ICONS), "__VERSION__": __version__})
            elif path in STATIC:
                name, kind = STATIC[path]
                self._file((WEB_DIR / name).resolve(), kind)
            elif path == "/api/status":
                self._json(self.hub.status())
            elif path == "/api/chats":
                self._json(list_chats())
            elif path.startswith("/api/chats/"):
                self._json(load_chat(path.rsplit("/", 1)[1]))
            elif path == "/api/classes":
                self._json(dict(classes=classroom.list_classes(), quick=list(classroom.QUICK),
                                notes=[f.name for f in sorted(core.notes_dir(cfg).glob("*.md"),
                                                              key=lambda f: f.stat().st_mtime, reverse=True)]))
            elif path.startswith("/api/classes/"):
                self._json(classroom.info(path.rsplit("/", 1)[1]))
            elif path == "/api/telegram":
                self._json(self.hub.telegram.status())
            elif path == "/api/visual/list":
                self._json(visual.pictures())
            elif path.startswith("/visual-source/"):
                self._file(visual.source_path(path[len("/visual-source/"):]), "image/png")
            elif path.startswith("/visual/"):
                picture = visual.picture_path(urllib.parse.unquote(path[len("/visual/"):]))
                kind = {".png": "image/png", ".webp": "image/webp"}.get(picture.suffix.lower(), "image/jpeg")
                self._file(picture, kind)
            else:
                self._json({"error": "not found"}, 404)
        except ValueError as exc:
            self._json({"error": str(exc)}, 404 if path.startswith(("/visual/", "/visual-source/")) else 400)
        except Exception as exc:
            log.exception("web page request failed: %s", path)
            self._json({"error": str(exc)}, 500)

    # -- POST -----------------------------------------------------------------------
    def do_POST(self) -> None:
        if not self._guard():
            return
        split = urllib.parse.urlsplit(self.path)
        path, query = split.path, urllib.parse.parse_qs(split.query)
        cfg = self.hub.cfg
        try:
            if path == "/api/chat":
                data = self._data()
                send, gone = self._stream()
                try:
                    sources, lost = self._chat(data.get("messages") or [], [str(i) for i in data.get("attachments") or []],
                                               send, gone)
                    send({"done": True, "sources": sources, "lost": lost})
                except Exception as exc:
                    send({"error": str(exc)})
            elif path == "/api/attach":
                name = (query.get("name") or ["file.txt"])[0]
                keep = (query.get("incognito") or ["0"])[0] != "1"
                self._json(self.hub.attachments.add(name, self._body(), keep))
            elif re.fullmatch(r"/api/attach/[\w\-]+/delete", path):
                self.hub.attachments.remove(path.split("/")[3])
                self._json({"ok": True})
            elif path == "/api/visual/generate":
                data = self._data()
                send, gone = self._stream()
                try:
                    info = visual.generate(cfg, data.get("prompt"), data.get("width") or 768, data.get("height") or 768,
                                           data.get("steps") or 8, data.get("seed"), say=lambda text: send({"say": text}),
                                           on_step=lambda done, total: send({"step": done, "of": total}), cancelled=gone,
                                           source=data.get("source") or None, strength=data.get("strength") or 0.6)
                    send({"done": True, "picture": info})
                except visual.Cancelled:
                    send({"cancelled": True})
                except Exception as exc:
                    if not isinstance(exc, ValueError):
                        log.exception("picture failed")
                    send({"error": str(exc)})
            elif path == "/api/telegram/key":
                self._json(self.hub.telegram.set_key(self._data().get("key")))
            elif path == "/api/telegram/forget":
                self.hub.telegram.forget_key()
                self._json(self.hub.telegram.status())
            elif path == "/api/telegram/enable":
                self.hub.telegram.set_enabled(bool(self._data().get("on")))
                self._json(self.hub.telegram.status())
            elif path == "/api/telegram/code":
                self._json(self.hub.telegram.new_code())
            elif path == "/api/telegram/remove":
                self.hub.telegram.remove_user(self._data().get("id"))
                self._json(self.hub.telegram.status())
            elif path == "/api/visual/source":       # a picture to start from: the file itself is the body
                self._json(visual.add_source(self._body(41 * 1024 * 1024), (query.get("name") or ["picture.png"])[0]))
            elif path == "/api/visual/source-from":  # start from a picture that is already in the gallery
                picture = visual.picture_path(str(self._data().get("file") or ""))
                self._json(visual.add_source(picture.read_bytes(), picture.name))
            elif path == "/api/visual/cancel":
                visual.cancel()
                self._json({"ok": True})
            elif path == "/api/visual/delete":
                visual.delete(str(self._data().get("file") or ""))
                self._json({"ok": True})
            elif path == "/api/visual/install":
                self.hub.downloads.start_visual()
                self._json({"ok": True})
            elif path == "/api/speak":
                self._speak(str(self._data().get("text") or "")[:30000])
            elif path == "/api/voice/turn":
                self._voice_turn(query)
            elif path == "/api/voice/warm":
                threading.Thread(target=self.hub.warm_voice, args=((query.get("voice") or [""])[0] != "browser",), daemon=True).start()
                self._json({"ok": True})
            elif path == "/api/voice/reset":
                self.hub.voice.pop(self._sid(query), None)
                self._json({"ok": True})
            elif path == "/api/chats/save":
                self._json(save_chat(self._data()))
            elif re.fullmatch(r"/api/chats/[\w\-]+/delete", path):
                try:
                    for f in load_chat(path.split("/")[3]).get("files") or []:
                        self.hub.attachments.remove(str(f.get("id") or ""))
                except ValueError:
                    pass
                chat_path(path.split("/")[3]).unlink(missing_ok=True)
                self._json({"ok": True})
            elif path == "/api/classes/create":
                self._json({"id": classroom.create(str(self._data().get("name") or ""))})
            elif re.fullmatch(r"/api/classes/[\w\-]+/\w+", path):
                self._class_action(path.split("/")[3], path.split("/")[4], query)
            elif path == "/api/models/select":
                name = str(self._data().get("file") or "")
                if name and not (llm.LLM_DIR / Path(name).name).is_file():
                    raise ValueError("That model file is not in the models folder.")
                cfg.setdefault("ai", {})["model_file"] = Path(name).name if name else ""
                core.save_config(cfg)
                llm.ENGINE.stop()  # the next question loads the chosen model
                self._json(self.hub.status())
            elif path == "/api/models/download":
                self._json({"file": self.hub.downloads.start(str(self._data().get("url") or ""))})
            elif path == "/api/engine/install":
                self.hub.downloads.start_engine()
                self._json({"ok": True})
            elif path == "/api/models/cancel":
                self.hub.downloads.cancel()
                self._json({"ok": True})
            elif path == "/api/engine/stop":
                llm.ENGINE.stop()
                self._json(self.hub.status())
            elif path == "/api/open":
                what = str(self._data().get("what") or "")
                folder = {"models": llm.LLM_DIR, "notes": core.notes_dir(cfg), "classroom": core.CLASS_DIR,
                          "visuals": visual.OUT_DIR, "image-models": visual.MODEL_DIR}.get(what)
                if folder is None:
                    raise ValueError("unknown folder")
                folder.mkdir(parents=True, exist_ok=True)
                if IS_WIN:
                    os.startfile(str(folder))  # noqa: S606 - opens one of BeMyPen's own folders
                self._json({"ok": True, "path": str(folder)})
            else:
                self._json({"error": "not found"}, 404)
        except ValueError as exc:
            self._json({"error": str(exc)}, 400)
        except Exception as exc:
            log.exception("web page request failed: %s", path)
            try:
                self._json({"error": str(exc)}, 500)
            except OSError:
                pass

    def _chat(self, messages: list, ids: list, send, gone) -> tuple:
        """Answer in the Chat page, using the attached files when there are any. Returns (files used, files gone)."""
        cfg = self.hub.cfg
        ai = cfg.get("ai") or {}
        question = next((str(m.get("content") or "") for m in reversed(messages) if m.get("role") == "user"), "")
        room = int(ai.get("context") or 8192) - int(ai.get("answer_tokens") or 900) - llm.est_tokens(ASSISTANT + STUDY)
        budget = max(400, int((room - llm.est_tokens(question) - 300) * 0.7))   # the rest stays for the conversation
        system, sources, lost = ASSISTANT, [], 0
        for attempt in range(3):
            if ids:
                material, sources, lost = self.hub.attachments.material(ids, question, budget)
                system = ASSISTANT + STUDY + material if material else ASSISTANT
            try:
                llm.chat(cfg, fit_messages(cfg, system, messages), on_token=lambda t: send({"t": t}), cancelled=gone,
                         say=lambda s: send({"say": s}), temperature=0.6)
                break
            except llm.TooLong:   # the size estimate was too optimistic: send less of the material and try again
                if not ids or attempt == 2:
                    raise
                budget = int(budget * 0.55)
        return sources, lost

    def _speak(self, text: str) -> None:
        """Read a text aloud for the web page: one line per sentence, as sound in the natural voice or, when that
        voice is not installed, as text for the browser's own voice."""
        from . import tts
        sentences = tts.split_sentences(tts.clean_for_speech(text))
        if not sentences:
            raise ValueError("There is nothing to read.")
        send, gone = self._stream()
        try:
            for sentence in sentences:
                if gone():
                    return
                wav = tts.synth_wav(self.hub.cfg, sentence)
                if wav is None:
                    send({"speak": sentence})
                elif wav:
                    send({"audio": base64.b64encode(wav).decode("ascii")})
            send({"done": True})
        except Exception as exc:
            log.exception("reading aloud failed")
            send({"error": str(exc)})

    @staticmethod
    def _sid(query: dict) -> str:
        return re.sub(r"[^\w\-]", "", (query.get("sid") or [""])[0])[:40] or "default"

    def _voice_turn(self, query: dict) -> None:
        """One turn in the voice chat room: the user's speech in (16 kHz mono 16-bit samples), the heard text,
        the answer as text and, sentence by sentence, as sound. Nothing of it is written to disk."""
        cfg = self.hub.cfg
        class_id = (query.get("class") or [""])[0]
        browser_voice = (query.get("voice") or [""])[0] == "browser"   # the user chose the quick Windows voice
        pcm = self._body(60 * 1024 * 1024)
        if len(pcm) < 16000 * 2 * 0.3:
            raise ValueError("That was too short to hear.")
        class_name = classroom.info(class_id)["name"] if class_id else ""   # raises for an unknown class
        send, gone = self._stream()
        try:
            import numpy as np
            from . import tts
            audio = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
            model = core.get_voice_model(cfg, lambda text: send({"say": text}))
            _start, heard = core.transcribe_array(model, cfg, audio)
            heard = heard.strip()
            send({"heard": heard})
            if not heard:
                send({"done": True})
                return
            history = self.hub.voice.setdefault(self._sid(query), [])
            history.append({"role": "user", "content": heard})
            del history[:-16]
            answered = False
            system, sources = VOICE, []
            file_ids = [f for f in (query.get("files") or [""])[0].split(",") if f]
            ai = cfg.get("ai") or {}
            budget = max(400, int((int(ai.get("context") or 8192) - 1600) * 0.6))
            parts = []
            if class_id:
                material, sources = classroom.material_for(class_id, heard, budget // 2 if file_ids else budget)
                parts.append(material)
            if file_ids:
                material, used, _lost = self.hub.attachments.material(file_ids, heard, budget // 2 if class_id else budget)
                parts.append(material)
                sources = sources + [name for name in used if name not in sources]
            material = "\n\n".join(p for p in parts if p)
            if material:
                system = (VOICE + (VOICE_CLASS + f"CLASS: {class_name}" if class_id else VOICE_FILES)
                          + f"\n\nMATERIAL\n--------\n{material}")

            spoken: queue.Queue = queue.Queue()

            def speak() -> None:   # turns finished sentences into sound while the answer is still being written
                while True:
                    sentence = spoken.get()
                    if sentence is None:
                        return
                    if gone():
                        continue
                    wav = None if browser_voice else tts.synth_wav(cfg, sentence)
                    if wav is None:   # quick voice chosen, or natural voice not installed: the browser reads the sentence
                        send({"speak": tts.clean_for_speech(sentence)})
                    elif wav:
                        send({"audio": base64.b64encode(wav).decode("ascii"), "text": sentence})

            worker = threading.Thread(target=speak, daemon=True)
            worker.start()
            pending = [""]

            def on_token(piece: str) -> None:
                send({"t": piece})
                done, pending[0] = cut_sentences(pending[0] + piece)
                for sentence in done:
                    spoken.put(sentence)

            try:
                answer = llm.chat(cfg, fit_messages(cfg, system, history), on_token=on_token, cancelled=gone,
                                  say=lambda text: send({"say": text}), temperature=0.5, max_tokens=260)
                for sentence in cut_sentences(pending[0], final=True)[0]:
                    spoken.put(sentence)
            finally:
                spoken.put(None)
                worker.join()
            if answer:
                history.append({"role": "assistant", "content": answer})
                answered = True
            send({"done": True, "sources": sources})
        except Exception as exc:
            log.exception("voice turn failed")
            send({"error": str(exc)})
        finally:
            # a turn without an answer (error, or interrupted before the first word) leaves no trace
            if "answered" in locals() and not answered and history and history[-1]["role"] == "user":
                history.pop()

    def _class_action(self, class_id: str, action: str, query: dict) -> None:
        cfg = self.hub.cfg
        if action == "upload":
            name = (query.get("name") or ["file.txt"])[0]
            self._json(classroom.add_file(class_id, name, self._body()))
        elif action == "add_note":
            note = core.notes_dir(cfg) / Path(str(self._data().get("file") or "")).name
            if not note.is_file():
                raise ValueError("That note was not found.")
            self._json(classroom.add_file(class_id, note.name, note.read_bytes()))
        elif action == "remove_file":
            classroom.remove_file(class_id, str(self._data().get("name") or ""))
            self._json({"ok": True})
        elif action == "clear_chat":
            classroom.clear_chat(class_id)
            self._json({"ok": True})
        elif action == "delete":
            classroom.delete(class_id)
            self._json({"ok": True})
        elif action == "ask":
            data = self._data()
            shown = str(data.get("question") or "").strip()
            question = classroom.QUICK.get(shown, shown)
            if not question:
                raise ValueError("Type a question first.")
            classroom.info(class_id)  # raises for an unknown class before the stream starts
            send, gone = self._stream()
            try:
                _answer, sources = classroom.ask(cfg, class_id, question, shown, on_token=lambda t: send({"t": t}),
                                                 cancelled=gone, say=lambda s: send({"say": s}))
                send({"done": True, "sources": sources})
            except Exception as exc:
                send({"error": str(exc)})
        else:
            self._json({"error": "not found"}, 404)


# ----------------------------------------------------------------------------
# Saved chats (the Incognito chat never comes here)
# ----------------------------------------------------------------------------
def chat_path(chat_id: str) -> Path:
    if not re.fullmatch(r"[\w\-]{1,60}", chat_id or ""):
        raise ValueError("unknown chat")
    return CHATS_DIR / f"{chat_id}.json"


def list_chats() -> list:
    CHATS_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(CHATS_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            out.append(dict(id=f.stem, title=data.get("title") or "Chat", updated=data.get("updated", "")))
        except (OSError, ValueError):
            continue
    return out


def load_chat(chat_id: str) -> dict:
    try:
        return json.loads(chat_path(chat_id).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError("unknown chat") from exc


def save_chat(data: dict) -> dict:
    CHATS_DIR.mkdir(parents=True, exist_ok=True)
    messages = []
    for m in data.get("messages") or []:
        if m.get("role") in ("user", "assistant"):
            entry = dict(role=m["role"], content=str(m["content"]))
            if m.get("sources"):
                entry["sources"] = [str(x) for x in m["sources"]][:30]
            messages.append(entry)
    files = [dict(id=str(f.get("id")), name=str(f.get("name"))) for f in data.get("files") or [] if f.get("id")][:60]
    chat_id = str(data.get("id") or "") or f"{dt.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
    first = next((m["content"] for m in messages if m["role"] == "user"), "Chat")
    title = str(data.get("title") or re.sub(r"\s+", " ", first).strip()[:60] or "Chat")
    record = dict(id=chat_id, title=title, updated=dt.datetime.now().isoformat(timespec="seconds"), messages=messages,
                  files=files)
    chat_path(chat_id).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return dict(id=chat_id, title=title)


# ----------------------------------------------------------------------------
# The server
# ----------------------------------------------------------------------------
class Hub:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.downloads = Downloads()
        self.attachments = Attachments()
        self.telegram = telegram.Bot(cfg)
        self.voice: dict = {}   # voice chat room conversations, by page session; memory only
        self._server: ThreadingHTTPServer | None = None
        self.error = ""

    def warm_voice(self, natural: bool) -> None:
        """Get the chat room's three parts ready while the user is still thinking about what to say."""
        try:
            core.get_voice_model(self.cfg)
            if natural:
                from . import tts
                tts.synth_wav(self.cfg, "Ready.")
            if llm.ready(self.cfg):
                llm.ENGINE.hold(+1)
                try:
                    llm.ENGINE.start(self.cfg)
                finally:
                    llm.ENGINE.hold(-1)
        except Exception:
            log.exception("chat room warm-up failed")

    @property
    def port(self) -> int:
        return int((self.cfg.get("web") or {}).get("port") or 7777)

    @property
    def url(self) -> str:
        return f"http://localhost:{self.port}"

    @property
    def running(self) -> bool:
        return self._server is not None

    def start(self) -> bool:
        if self.running:
            return True
        handler = type("BoundHandler", (Handler,), {"hub": self})
        try:
            self._server = ThreadingHTTPServer(("127.0.0.1", self.port), handler)
        except OSError as exc:
            self.error = (f"The address {self.url} is used by another program. Change \"port\" under \"web\" "
                          f"in the settings file. ({exc})")
            log.error(self.error)
            return False
        self.error = ""
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        try:
            self.telegram.start()      # answers in Telegram while the AI web page is on (if a bot key was added)
        except Exception:
            log.exception("telegram could not be started")
        log.info("local AI page running at %s", self.url)
        return True

    def stop(self) -> None:
        self.telegram.stop()
        server, self._server = self._server, None
        if server is not None:
            server.shutdown()
            server.server_close()
            log.info("local AI page stopped")

    def status(self) -> dict:
        ai = llm.status(self.cfg)
        models = []
        if llm.LLM_DIR.is_dir():
            active = llm.find_model(self.cfg)
            for f in sorted(llm.LLM_DIR.glob("*.gguf")):
                if not f.name.lower().startswith("mmproj"):
                    models.append(dict(file=f.name, gb=round(f.stat().st_size / 1e9, 2),
                                       active=active is not None and f == active))
        ai_cfg = self.cfg.get("ai") or {}
        return dict(app=APP_NAME, version=__version__, engine=ai["engine"], model=ai["model"], detail=ai["detail"],
                    loaded=llm.ENGINE.running, busy=llm.ENGINE.busy > 0, models=models,
                    engine_installed=llm.find_server() is not None,
                    chosen=str(ai_cfg.get("model_file") or ""), idle_minutes=ai_cfg.get("idle_minutes", 10),
                    download=self.downloads.state, models_folder=str(llm.LLM_DIR),
                    types=sorted(classroom.TEXT_TYPES | classroom.DOC_TYPES), natural_voice=natural_voice(),
                    visual=visual.status(self.cfg),
                    offers=[dict(key=k, name=v["name"], gb=v["size_gb"], note=v["note"], url=v["url"],
                                 installed=(llm.LLM_DIR / v["file"]).is_file()) for k, v in llm.MODELS.items()])
