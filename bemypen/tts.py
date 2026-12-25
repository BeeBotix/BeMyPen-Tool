"""
Read-aloud voice for BeMyPen.

Uses Kokoro, a small neural voice that runs on this PC, when it is installed. Its two
voice files (about 340 MB) are downloaded once from the project's GitHub releases and
kept in models/voice. If Kokoro is not available, the basic Windows voice is used instead.
Nothing you listen to leaves the PC.
"""
from __future__ import annotations

import io
import os
import queue
import re
import subprocess
import tempfile
import threading
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np

from . import core
from .core import IS_WIN, log

TTS_DIR = core.MODELS_DIR / "voice"
RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")


# ----------------------------------------------------------------------------
# Text preparation
# ----------------------------------------------------------------------------
def clean_for_speech(text: str) -> str:
    """Remove Markdown and timestamps so only the words are spoken."""
    text = re.sub(r"\*\*\[\d\d:\d\d:\d\d\]\*\*", " ", text)
    text = re.sub(r"\[\d\d:\d\d:\d\d\]", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # [label](link) -> label
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"^[\s>#*\-•★]+", "", text)
    text = text.replace("**", "").replace("__", "").replace("`", "").replace("★", "")
    return re.sub(r"\s+", " ", text).strip()


def split_sentences(text: str, limit: int = 260) -> list:
    """Split into sentences, and long sentences into shorter parts at commas."""
    out = []
    for sentence in re.split(r"(?<=[.!?।])\s+", text.strip()):
        sentence = sentence.strip()
        while len(sentence) > limit:
            cut = max(sentence.rfind(", ", 0, limit), sentence.rfind("; ", 0, limit), sentence.rfind(" - ", 0, limit))
            if cut < 40:
                cut = sentence.rfind(" ", 0, limit)
            if cut < 40:
                cut = limit
            out.append(sentence[: cut + 1].strip())
            sentence = sentence[cut + 1:].strip()
        if sentence:
            out.append(sentence)
    return out


def pick_voice(cfg: dict, text: str) -> tuple:
    """(voice, language code) for a piece of text: Hindi script gets the Hindi voice."""
    t = cfg.get("tts") or {}
    if DEVANAGARI.search(text):
        return str(t.get("hindi_voice") or "hf_alpha"), "hi"
    voice = str(t.get("voice") or "af_heart")
    lang = {"a": "en-us", "b": "en-gb", "e": "es", "f": "fr-fr", "h": "hi", "i": "it", "p": "pt-br"}.get(voice[:1], "en-us")
    return voice, lang


# ----------------------------------------------------------------------------
# Voice files
# ----------------------------------------------------------------------------
def files_ready() -> bool:
    return all((TTS_DIR / name).is_file() for name in FILES)


def download_files(status=lambda text: None, cancelled=lambda: False) -> None:
    TTS_DIR.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target = TTS_DIR / name
        if target.is_file():
            continue
        part = target.with_suffix(target.suffix + ".part")
        with urllib.request.urlopen(RELEASE + name, timeout=60) as resp, open(part, "wb") as fh:
            total = int(resp.headers.get("Content-Length") or 0)
            done, last = 0, 0.0
            while True:
                if cancelled():
                    raise RuntimeError("cancelled")
                block = resp.read(1 << 18)
                if not block:
                    break
                fh.write(block)
                done += len(block)
                if time.monotonic() - last > 0.7:
                    last = time.monotonic()
                    size = f" of {total // 1_000_000} MB" if total else " MB"
                    status(f"Downloading the natural voice (first time only): {done // 1_000_000}{size}")
        os.replace(part, target)


# ----------------------------------------------------------------------------
# The natural voice, loaded once and shared by the reader and the voice chat room
# ----------------------------------------------------------------------------
_shared = None
_shared_lock = threading.Lock()
_synth_lock = threading.Lock()


def shared_kokoro():
    """Raises ImportError or FileNotFoundError when the natural voice is not installed."""
    global _shared
    with _shared_lock:
        if _shared is None:
            from kokoro_onnx import Kokoro
            if not files_ready():
                raise FileNotFoundError("the voice files are not downloaded yet")
            _shared = Kokoro(str(TTS_DIR / FILES[0]), str(TTS_DIR / FILES[1]))
        return _shared


def trim_silence(samples, rate: int, lead: float = 0.03, tail: float = 0.14, floor: float = 0.012):
    """Cut the silence the voice puts before and after a sentence, so sentences follow each other
    without long holds. A short breath is left at the end."""
    loud = np.flatnonzero(np.abs(samples) > floor)
    if loud.size == 0:
        return samples[:0]
    start = max(0, int(loud[0]) - int(rate * lead))
    end = min(len(samples), int(loud[-1]) + 1 + int(rate * tail))
    return samples[start:end]


def synth_wav(cfg: dict, sentence: str) -> bytes | None:
    """One sentence as a WAV file in the natural voice. None when that voice is not installed."""
    text = clean_for_speech(sentence).strip()
    try:
        kokoro = shared_kokoro()
    except Exception:
        return None
    if not text:
        return b""
    voice, lang = pick_voice(cfg, text)
    speed = float((cfg.get("tts") or {}).get("speed") or 1.0)
    with _synth_lock:
        samples, rate = kokoro.create(text, voice=voice, speed=speed, lang=lang)
    samples = trim_silence(np.asarray(samples, dtype=np.float32), rate)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
    out = io.BytesIO()
    with wave.open(out, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(pcm.tobytes())
    return out.getvalue()


# ----------------------------------------------------------------------------
# Playback
# ----------------------------------------------------------------------------
def write_wav(path: Path, samples, rate: int) -> float:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(rate)
        fh.writeframes(pcm.tobytes())
    return len(pcm) / rate


def play_wav(path: Path, seconds: float, cancelled) -> None:
    """Play a WAV file and return when it has finished or was cancelled."""
    if IS_WIN:
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if cancelled():
                winsound.PlaySound(None, winsound.SND_PURGE)
                return
            time.sleep(0.03)
    else:  # only used when developing on another system
        end = time.monotonic() + seconds
        while time.monotonic() < end and not cancelled():
            time.sleep(0.03)


# ----------------------------------------------------------------------------
# The speaker
# ----------------------------------------------------------------------------
class Speaker:
    """Reads a list of (key, text) items aloud. emit("tts_pos", key) says which item is being read."""

    def __init__(self, cfg: dict, emit):
        self.cfg, self.emit = cfg, emit
        self._gen = 0
        self._kokoro = None
        self._proc = None
        self._thread: threading.Thread | None = None
        self.engine = ""

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def speak(self, items: list) -> None:
        self.stop()
        self._gen += 1
        self._thread = threading.Thread(target=self._run, args=(self._gen, list(items)), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._gen += 1
        proc = self._proc
        if proc is not None and proc.poll() is None:
            try:
                proc.kill()
            except Exception:
                pass
        if IS_WIN:
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass

    # -- internals ------------------------------------------------------------
    def _status(self, text: str) -> None:
        self.emit("tts_status", text)

    def _load_kokoro(self, cancelled):
        if self._kokoro is not None:
            return self._kokoro
        __import__("kokoro_onnx")  # ImportError -> the Windows voice is used
        if not files_ready():
            download_files(self._status, cancelled)
        self._status("Loading the natural voice...")
        self._kokoro = shared_kokoro()
        return self._kokoro

    def _run(self, gen: int, items: list) -> None:
        cancelled = lambda: gen != self._gen  # noqa: E731
        try:
            try:
                kokoro = self._load_kokoro(cancelled)
                self.engine = "natural voice"
            except Exception as exc:
                if cancelled():
                    return
                log.warning("natural voice not available (%s); using the Windows voice", exc)
                kokoro = None
                self.engine = "basic Windows voice"
            if kokoro is not None:
                self._run_kokoro(kokoro, items, cancelled)
            elif IS_WIN:
                self._status("Reading with the basic Windows voice (run install.bat again to get the natural voice).")
                self._run_windows(items, cancelled)
            else:
                self._status("No voice is available on this system.")
        except Exception:
            log.exception("reading aloud failed")
            self._status("Reading aloud failed. Details are in data/logs/bemypen.log.")
        finally:
            if not cancelled():
                self.emit("tts_done", None)

    def _run_kokoro(self, kokoro, items: list, cancelled) -> None:
        speed = float((self.cfg.get("tts") or {}).get("speed") or 1.0)
        ready: queue.Queue = queue.Queue(maxsize=4)

        def produce() -> None:  # makes the next sentences while the current one plays
            try:
                for key, text in items:
                    sentences = split_sentences(clean_for_speech(text))
                    for n, sentence in enumerate(sentences):
                        if cancelled():
                            return
                        voice, lang = pick_voice(self.cfg, sentence)
                        samples, rate = kokoro.create(sentence, voice=voice, speed=speed, lang=lang)
                        pause = 0.55 if n == len(sentences) - 1 else 0.22
                        samples = np.concatenate([samples, np.zeros(int(rate * pause), dtype=np.float32)])
                        while not cancelled():
                            try:
                                ready.put((key, samples, rate), timeout=0.2)
                                break
                            except queue.Full:
                                pass
            except Exception:
                log.exception("making speech failed")
            finally:
                while not cancelled():
                    try:
                        ready.put(None, timeout=0.2)
                        break
                    except queue.Full:
                        pass

        threading.Thread(target=produce, daemon=True).start()
        folder = Path(tempfile.gettempdir())
        n, announced = 0, False
        while not cancelled():
            try:
                item = ready.get(timeout=0.2)
            except queue.Empty:
                continue
            if item is None:
                break
            key, samples, rate = item
            if not announced:
                announced = True
                self._status("Reading aloud with the natural voice.")
            self.emit("tts_pos", key)
            path = folder / f"bemypen_say_{os.getpid()}_{n % 2}.wav"  # two files, used in turn
            n += 1
            play_wav(path, write_wav(path, samples, rate), cancelled)

    def _run_windows(self, items: list, cancelled) -> None:
        rate = max(-10, min(10, round((float((self.cfg.get("tts") or {}).get("speed") or 1.0) - 1.0) * 10)))
        script = ("Add-Type -AssemblyName System.Speech; "
                  "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  f"$s.Rate = {rate}; $s.Speak($env:BEMYPEN_SAY)")
        for key, text in items:
            if cancelled():
                return
            text = clean_for_speech(text)
            if not text:
                continue
            self.emit("tts_pos", key)
            env = dict(os.environ, BEMYPEN_SAY=text[:30000])
            self._proc = subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            while self._proc.poll() is None:
                if cancelled():
                    self._proc.kill()
                    return
                time.sleep(0.05)
