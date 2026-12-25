"""
Local AI for BeMyPen: summaries and the "ask your notes" tutor.

The AI runs inside BeMyPen. It uses the llama.cpp engine (a small program called
llama-server that BeMyPen starts hidden in the background and stops again) with a model
file (.gguf) from the models/llm folder. The engine puts as much of the model as fits on the
graphics card and keeps the rest in normal memory (RAM), so models bigger than the
card's memory still run. Nothing is sent to the internet.

If the built-in engine is not installed but Ollama happens to be running on this PC,
BeMyPen uses that instead.
"""
from __future__ import annotations

import atexit
import json
import math
import os
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import core
from .core import IS_WIN, log

RUNTIME_DIR = core.MODELS_DIR / "engine"
LLM_DIR = core.MODELS_DIR / "llm"
OLLAMA = "http://127.0.0.1:11434"

# Models the installer can download. Any other .gguf file placed in models/llm works too.
MODELS = {
    "small": dict(
        name="Gemma 3 4B", file="gemma-3-4b-it-Q4_K_M.gguf", size_gb=2.5,
        url="https://huggingface.co/ggml-org/gemma-3-4b-it-GGUF/resolve/main/gemma-3-4b-it-Q4_K_M.gguf?download=true",
        note="fast; fits almost fully on a 4 GB graphics card"),
    "large": dict(
        name="Gemma 3 12B", file="gemma-3-12b-it-Q4_K_M.gguf", size_gb=7.3,
        url="https://huggingface.co/unsloth/gemma-3-12b-it-GGUF/resolve/main/gemma-3-12b-it-Q4_K_M.gguf?download=true",
        note="smarter; shared between graphics card and RAM (needs 16 GB RAM), slower"),
}


# ----------------------------------------------------------------------------
# What is installed
# ----------------------------------------------------------------------------
def find_server() -> Path | None:
    name = "llama-server.exe" if IS_WIN else "llama-server"
    if not RUNTIME_DIR.is_dir():
        return None
    hits = sorted(RUNTIME_DIR.rglob(name), key=lambda p: len(p.parts))
    return hits[0] if hits else None


def find_model(cfg: dict) -> Path | None:
    wanted = str((cfg.get("ai") or {}).get("model_file") or "").strip()
    if wanted:
        for candidate in (Path(wanted), LLM_DIR / wanted):
            if candidate.is_file():
                return candidate
    if not LLM_DIR.is_dir():
        return None
    # nothing chosen: BeMyPen's own general models first (a bigger file added later, such as a coding
    # model, must not take over summaries and the tutor by itself), then the biggest file there is
    for key in ("large", "small"):
        if (LLM_DIR / MODELS[key]["file"]).is_file():
            return LLM_DIR / MODELS[key]["file"]
    files = [f for f in LLM_DIR.glob("*.gguf") if not f.name.lower().startswith("mmproj")]
    return max(files, key=lambda f: f.stat().st_size) if files else None


def _get_json(url: str, timeout: float = 2.0):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # local only, never via a proxy
    with opener.open(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ollama_model() -> str | None:
    try:
        tags = _get_json(OLLAMA + "/api/tags", timeout=1.0)
        return next((m.get("name") for m in tags.get("models", [])), None)
    except Exception:
        return None


def status(cfg: dict) -> dict:
    """What the AI can use right now: {'engine': 'built-in' | 'ollama' | None, 'model': str, 'detail': str}."""
    server, model = find_server(), find_model(cfg)
    if server and model:
        return dict(engine="built-in", model=model.name, detail=f"built-in engine, model {model.name}")
    other = ollama_model()
    if other:
        return dict(engine="ollama", model=other, detail=f"Ollama on this PC, model {other}")
    missing = "the AI engine" if not server else "an AI model"
    if not server and not model:
        missing = "the AI engine and a model"
    return dict(engine=None, model="", detail=f"{missing} not installed yet (System page: Install local AI)")


def ready(cfg: dict) -> bool:
    return status(cfg)["engine"] is not None


# ----------------------------------------------------------------------------
# The engine process
# ----------------------------------------------------------------------------
class Engine:
    """Starts llama-server when needed, keeps it for a while, stops it to free memory."""

    def __init__(self):
        self._lock = threading.RLock()
        self._proc: subprocess.Popen | None = None
        self._base = ""
        self._model_path: Path | None = None
        self._logfile = None
        self.model_name = ""
        self.last_used = time.monotonic()
        self.busy = 0  # answers being written, or the model being loaded
        self._busy_lock = threading.Lock()

    def hold(self, delta: int) -> None:
        """+1 while something uses the engine, -1 when done. A held engine is never stopped as idle."""
        with self._busy_lock:
            self.busy += delta
            self.last_used = time.monotonic()

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def idle_seconds(self) -> float:
        return time.monotonic() - self.last_used if self.running and not self.busy else 0.0

    def _command(self, server: Path, model: Path, port: int, cfg: dict, minimal: bool) -> list:
        ai = cfg.get("ai") or {}
        cmd = [str(server), "-m", str(model), "--host", "127.0.0.1", "--port", str(port),
               "-c", str(int(ai.get("context") or 8192))]
        layers = str(ai.get("gpu_layers", "auto")).strip().lower()
        if layers not in ("", "auto"):
            cmd += ["-ngl", layers]  # a number, or "all". Left out = the engine fits GPU + RAM by itself
        if not minimal:
            cmd += ["-np", "1", "--no-webui"]
        return cmd

    def start(self, cfg: dict, say=lambda text: None) -> tuple:
        """Make sure an engine is available. Returns (base url, model name)."""
        with self._lock:
            server, model = find_server(), find_model(cfg)
            if not (server and model):
                other = ollama_model()
                if other:
                    self.model_name = other
                    return OLLAMA, other
                raise RuntimeError("The local AI is not installed yet. Open the System page and press "
                                   "Install local AI.")
            if self.running and self._model_path == model:
                self.last_used = time.monotonic()
                return self._base, self.model_name
            self.stop()
            core.release_model_if_idle()  # give the graphics card to the AI when no meeting is running
            say(f"Starting the local AI ({model.name}). The first answer takes a little longer...")
            core.LOG_DIR.mkdir(parents=True, exist_ok=True)
            last_error = ""
            for minimal in (False, True):  # second try: only the basic options, for older or newer engines
                port = _free_port()
                self._logfile = open(core.LOG_DIR / "llama-server.log", "w", encoding="utf-8", errors="replace")
                env = dict(os.environ)  # the engine's helper libraries may sit beside it or one folder up
                env["PATH"] = os.pathsep.join([str(server.parent), str(RUNTIME_DIR), env.get("PATH", "")])
                self._proc = subprocess.Popen(
                    self._command(server, model, port, cfg, minimal), cwd=str(server.parent), env=env,
                    stdin=subprocess.DEVNULL, stdout=self._logfile, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self._base = f"http://127.0.0.1:{port}"
                ok, last_error = self._wait_ready()
                if ok:
                    self._model_path, self.model_name = model, model.name
                    self.last_used = time.monotonic()
                    log.info("local AI ready: %s on %s", model.name, self._base)
                    return self._base, self.model_name
                self.stop()
            raise RuntimeError(f"The local AI could not start ({last_error}). Details are in "
                               "data/logs/llama-server.log.")

    def _wait_ready(self, timeout: float = 600.0) -> tuple:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self._proc.poll() is not None:
                return False, f"the engine stopped with code {self._proc.returncode}"
            try:
                if _get_json(self._base + "/health", timeout=2.0).get("status") == "ok":
                    return True, ""
            except urllib.error.HTTPError as exc:
                if exc.code != 503:  # 503 = still loading the model
                    return False, f"health check answered {exc.code}"
            except Exception:
                pass  # not listening yet
            time.sleep(0.4)
        return False, "the model took too long to load"

    def stop(self) -> None:
        with self._lock:
            proc, self._proc = self._proc, None
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    proc.kill()
            if self._logfile is not None:
                try:
                    self._logfile.close()
                except Exception:
                    pass
                self._logfile = None
            self._model_path = None

    def stop_if_idle(self, cfg: dict) -> None:
        minutes = float((cfg.get("ai") or {}).get("idle_minutes") or 10)
        if self.running and not self.busy and self.idle_seconds() > minutes * 60:
            log.info("local AI stopped after being idle")
            self.stop()


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


ENGINE = Engine()
atexit.register(ENGINE.stop)


class TooLong(Exception):
    """The request did not fit in the model's context window."""


# Turn markers of the common chat formats. A model whose file does not mark its end-of-turn sign
# properly writes them out as plain text and then goes on to invent the user's next message and
# its own reply. The answer ends at the first of these: the engine is asked to stop there, and
# the same is done here in case it does not.
STOP_MARKERS = ["<|im_end|>", "<|im_start|>", "<|endoftext|>", "<|eot_id|>", "<|start_header_id|>", "<end_of_turn>",
                "<start_of_turn>", "<|end|>", "<|user|>", "</s>", "[INST]", "\n### Instruction:", "\n### Human:", "\nUSER:"]


def visible_part(text: str) -> tuple:
    """(text that may be shown, True when a turn marker was reached). A possible half marker at the end is held back."""
    cuts = [i for i in (text.find(m) for m in STOP_MARKERS) if i >= 0]
    if cuts:
        return text[:min(cuts)], True
    hold = 0
    for marker in STOP_MARKERS:
        for k in range(min(len(marker) - 1, len(text)), hold, -1):
            if text.endswith(marker[:k]):
                hold = k
                break
    return text[:len(text) - hold], False


def tidy_messages(messages: list) -> list:
    """The conversation in the strict shape many models insist on (Gemma refuses anything else): an optional
    system message, then user and assistant taking turns, starting with the user. Empty messages are dropped
    and two messages in a row from the same side become one."""
    system = "\n\n".join(str(m.get("content") or "").strip() for m in messages if m.get("role") == "system").strip()
    out: list = []
    for m in messages:
        role, content = m.get("role"), str(m.get("content") or "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        if not out and role == "assistant":
            continue   # an answer with no question before it
        if out and out[-1]["role"] == role:
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": role, "content": content})
    return ([{"role": "system", "content": system}] if system else []) + out


def chat(cfg: dict, messages: list, on_token=None, cancelled=lambda: False, say=lambda text: None,
         temperature: float = 0.3, max_tokens: int | None = None) -> str:
    """Send a conversation to the local AI and return the answer. on_token gets each new piece of text."""
    messages = tidy_messages(messages)
    ENGINE.hold(+1)  # from before the engine starts until the answer is complete
    full, shown = "", ""
    try:
        base, model = ENGINE.start(cfg, say)
        payload = dict(model=model, messages=messages, stream=True, temperature=temperature, stop=STOP_MARKERS,
                       max_tokens=int(max_tokens or (cfg.get("ai") or {}).get("answer_tokens") or 900))
        req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            resp = opener.open(req, timeout=900)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:600]
            if exc.code in (400, 413) and re.search(r"context|exceed|too (long|large)|n_ctx", body, re.I):
                raise TooLong(body) from exc
            raise RuntimeError(f"The local AI answered with an error ({exc.code}): {body}") from exc
        ended = False
        with resp:
            for raw in resp:
                if cancelled():
                    break
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    delta = json.loads(data)["choices"][0].get("delta") or {}
                except (ValueError, KeyError, IndexError):
                    continue
                piece = delta.get("content") or ""
                if piece:
                    full += piece
                    ok, ended = visible_part(full)
                    if len(ok) > len(shown):
                        if on_token:
                            on_token(ok[len(shown):])
                        shown = ok
                    if ended:
                        break  # closing the connection makes the engine stop writing
            if not ended and not cancelled() and len(full) > len(shown):   # a held-back tail that was no marker after all
                if on_token:
                    on_token(full[len(shown):])
                shown = full
    finally:
        ENGINE.hold(-1)
    text = shown
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


# ----------------------------------------------------------------------------
# Fitting notes into the model: rough token counts and picking the relevant parts
# ----------------------------------------------------------------------------
def est_tokens(text: str) -> int:
    ascii_chars = sum(1 for ch in text if ord(ch) < 128)
    return int(ascii_chars / 3.6 + (len(text) - ascii_chars) / 1.2) + 1


def paragraphs(transcript: str) -> list:
    return [p.strip() for p in re.split(r"\n\s*\n", transcript) if p.strip()]


_WORD = re.compile(r"[^\W_]+", re.UNICODE)
_STOP = set("the a an and or of to in on for is are was were be been it this that with as at by from we you i "
            "he she they them his her our your my me do does did not no yes so if then than what which who "
            "how why when where can could should would will about into out up down over there here have has had".split())


def _terms(text: str) -> list:
    return [w for w in (m.group(0).lower() for m in _WORD.finditer(text)) if len(w) > 1 and w not in _STOP]


def pick_relevant(question: str, paras: list, budget_tokens: int) -> list:
    """Indexes of the paragraphs that best match the question (BM25 ranking), in their original order."""
    if not paras:
        return []
    sizes = [est_tokens(p) for p in paras]
    if sum(sizes) <= budget_tokens:
        return list(range(len(paras)))
    docs = [_terms(p) for p in paras]
    avg = sum(len(d) for d in docs) / len(docs) or 1.0
    df: dict = {}
    for d in docs:
        for w in set(d):
            df[w] = df.get(w, 0) + 1
    q = set(_terms(question))
    scores = []
    for d in docs:
        tf: dict = {}
        for w in d:
            if w in q:
                tf[w] = tf.get(w, 0) + 1
        score = 0.0
        for w, f in tf.items():
            idf = math.log(1 + (len(docs) - df[w] + 0.5) / (df[w] + 0.5))
            score += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * len(d) / avg))
        scores.append(score)
    chosen: set = set()
    used = 0
    if max(scores) <= 0:  # nothing matches the words of the question: take an even spread
        order = sorted(range(len(paras)), key=lambda i: (i * 7919) % len(paras))
    else:
        order = []
        for i in sorted(range(len(paras)), key=lambda i: -scores[i]):
            if scores[i] <= 0:
                break
            order += [i, i + 1, i - 1]  # a hit plus what was said just after and before it
    for i in order:
        if 0 <= i < len(paras) and i not in chosen and used + sizes[i] <= budget_tokens:
            chosen.add(i)
            used += sizes[i]
    return sorted(chosen)


def notes_context(notes_text: str, question: str, budget_tokens: int) -> tuple:
    """(context text, True if only part of the transcript is included)."""
    header, summary, transcript, _footer = core.split_notes(notes_text)
    title = next((ln[2:].strip() for ln in header.splitlines() if ln.startswith("# ")), "Notes")
    parts = [f"TITLE: {title}"]
    budget = budget_tokens - est_tokens(title) - 20
    if summary:
        parts.append("SUMMARY:\n" + summary)
        budget -= est_tokens(summary)
    paras = paragraphs(transcript)
    picked = pick_relevant(question, paras, max(300, budget))
    partial = len(picked) < len(paras)
    label = "TRANSCRIPT (only the parts that match the question):" if partial else "TRANSCRIPT:"
    parts.append(label + "\n" + "\n\n".join(paras[i] for i in picked))
    return "\n\n".join(parts), partial


# ----------------------------------------------------------------------------
# The tutor
# ----------------------------------------------------------------------------
TUTOR = (
    "You are BeMyPen, a patient tutor. The user attended an online meeting or class and you have their "
    "notes below. The transcript was made by speech recognition, so it may contain wrong words; read it "
    "with that in mind.\n"
    "Rules:\n"
    "1. Answer from the notes first. When the notes mention a time like [00:12:30], cite it.\n"
    "2. If the user asks you to explain or teach something from the notes, explain it step by step in "
    "simple words with a small example. You may add general knowledge, but start that part with "
    "'Beyond the notes:' so it is clear what was actually said.\n"
    "3. If the notes do not cover the question, say so plainly instead of guessing.\n"
    "4. Answer in the language the user writes in. Use short paragraphs and bullet points. No emoji.\n"
)

QUICK = {
    "Explain simply": "Explain the main topic of these notes to me like a good teacher would explain it to a "
                      "beginner: step by step, simple words, one small example for each idea.",
    "Quiz me": "Ask me 5 short questions that test whether I understood these notes. Number them. Put the "
               "answers at the very end under the heading 'Answers'.",
    "Key terms": "List the important terms, names and numbers from these notes. For each one give a one-line "
                 "meaning based on what was said.",
    "Action items": "List every task, deadline, homework or follow-up mentioned in these notes, with who "
                    "should do it and by when if that was said.",
}


def ask(cfg: dict, notes_text: str, history: list, question: str, on_token=None, cancelled=lambda: False,
        say=lambda text: None, creative: bool = False) -> str:
    """Answer a question about one notes file. history: earlier [(question, answer), ...] of this chat."""
    ai = cfg.get("ai") or {}
    context_size = int(ai.get("context") or 8192)
    answer_tokens = int(ai.get("answer_tokens") or 900)
    recent = history[-3:]
    fixed = est_tokens(TUTOR) + est_tokens(question) + sum(est_tokens(q) + est_tokens(a) for q, a in recent) + 200
    budget = max(600, context_size - answer_tokens - fixed)
    last_error: Exception | None = None
    for _attempt in range(3):
        context, _partial = notes_context(notes_text, question, budget)
        messages = [{"role": "system", "content": TUTOR + "\nNOTES\n-----\n" + context}]
        for q, a in recent:
            messages += [{"role": "user", "content": q}, {"role": "assistant", "content": a}]
        messages.append({"role": "user", "content": question})
        try:
            return chat(cfg, messages, on_token, cancelled, say, temperature=0.8 if creative else 0.3,
                        max_tokens=answer_tokens)
        except TooLong as exc:  # the estimate was too optimistic (e.g. Hindi text): send less and retry
            last_error = exc
            budget = int(budget * 0.55)
            recent = recent[-1:]
    raise RuntimeError("These notes are too long for the AI model's memory. Set a bigger \"context\" under "
                       "\"ai\" in the settings file.") from last_error


# ----------------------------------------------------------------------------
# Summaries
# ----------------------------------------------------------------------------
SUMMARY_PROMPT = (
    "Below is a transcript of an online meeting or class, produced by speech recognition, so it may contain "
    "mistakes. Write clear notes in Markdown with these parts: **Key points** (bullets), **Decisions and "
    "conclusions**, **Action items / homework** (who, what, by when, if said), **Open questions**. Use only "
    "what is in the transcript and do not invent anything. Leave out a part if there is nothing for it. "
    "Write in the main language of the transcript. No emoji.\n\nTRANSCRIPT:\n"
)
PART_PROMPT = (
    "Below is one part of a longer meeting or class transcript, produced by speech recognition. List its "
    "important points, decisions, tasks and questions as short bullets. Use only what is in the text.\n\n"
    "TRANSCRIPT PART:\n"
)
COMBINE_PROMPT = (
    "Below are bullet notes from consecutive parts of one meeting or class. Merge them into one set of notes "
    "in Markdown with these parts: **Key points**, **Decisions and conclusions**, **Action items / "
    "homework**, **Open questions**. Remove repetition and do not invent anything. No emoji.\n\nNOTES:\n"
)


def split_by_tokens(text: str, budget_tokens: int) -> list:
    parts, current, used = [], [], 0
    for para in paragraphs(text):
        size = est_tokens(para)
        while size > budget_tokens:  # one huge paragraph: cut it by characters
            cut = max(200, int(len(para) * budget_tokens / size))
            parts.append(para[:cut])
            para = para[cut:]
            size = est_tokens(para)
        if current and used + size > budget_tokens:
            parts.append("\n\n".join(current))
            current, used = [], 0
        current.append(para)
        used += size
    if current:
        parts.append("\n\n".join(current))
    return parts


def summarize(cfg: dict, transcript: str, say=lambda text: None, cancelled=lambda: False) -> str | None:
    """Summary of a transcript, or None when there is no local AI or nothing to summarise."""
    if len(transcript.strip()) < 200 or not ready(cfg):
        return None
    ai = cfg.get("ai") or {}
    budget = max(800, int(ai.get("context") or 8192) - 1100 - est_tokens(SUMMARY_PROMPT))

    def one(prompt: str) -> str:
        return chat(cfg, [{"role": "user", "content": prompt}], None, cancelled, say, temperature=0.2,
                    max_tokens=900)

    try:
        say("Writing the summary with the local AI...")
        for _attempt in range(3):
            try:
                parts = split_by_tokens(transcript, budget)
                if len(parts) == 1:
                    return one(SUMMARY_PROMPT + parts[0]) or None
                partial = []
                for n, part in enumerate(parts, 1):
                    say(f"Writing the summary with the local AI: part {n} of {len(parts)}...")
                    partial.append(one(PART_PROMPT + part))
                    if cancelled():
                        return None
                merged = "\n\n".join(partial)
                while est_tokens(merged) > budget and len(partial) > 1:  # very long meetings: merge in pairs
                    partial = [one(COMBINE_PROMPT + "\n\n".join(partial[i:i + 2])) for i in range(0, len(partial), 2)]
                    merged = "\n\n".join(partial)
                return one(COMBINE_PROMPT + merged) or None
            except TooLong:
                budget = int(budget * 0.55)
        return None
    except Exception:
        log.exception("summary failed")
        return None


def resummarize(cfg: dict, path, say=lambda text: None) -> bool:
    """Write (or refresh) the Summary part of an existing notes file. True if a summary was written."""
    path = Path(path)
    header, _old, transcript, footer = core.split_notes(path.read_text(encoding="utf-8"))
    summary = summarize(cfg, transcript, say)
    if not summary:
        return False
    path.write_text(core.join_notes(header, summary, transcript, footer), encoding="utf-8")
    return True


def as_prompt(notes_text: str) -> str:
    """Notes wrapped in a short instruction, ready to paste into any AI chat."""
    return ("Below are my notes from an online meeting or class. The transcript was made by speech "
            "recognition, so some words may be wrong. Please read them, then help me with my questions "
            "about them.\n\n--- NOTES START ---\n" + notes_text.strip() + "\n--- NOTES END ---\n")
