"""
BeMyPen engine: speaker capture, local speech-to-text, notes files, screen recording.

Everything here runs on this PC. The windows are in ui.py, the reading voice in tts.py,
and the local AI (summaries and the tutor) in llm.py.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

import numpy as np

from . import APP_NAME, AUTHOR, __version__  # noqa: E402,F401

ROOT = Path(__file__).resolve().parent.parent           # the BeMyPen folder (the Git repository)
PKG_DIR = Path(__file__).resolve().parent               # program files

# Personal folders. They sit next to the program for easy access and are never part of Git.
HOME = Path(os.environ.get("BEMYPEN_HOME") or ROOT)
NOTES_DIR = HOME / "notes"          # your notes and screen recordings
MODELS_DIR = HOME / "models"        # every AI model in one place: speech, voice, llm, engine
CLASS_DIR = HOME / "classroom"      # study material you give to Teacher
VISUALS_DIR = HOME / "visuals"      # pictures made by the Visualizer
DATA_DIR = HOME / "data"            # settings, logs, saved chats
LOG_DIR = DATA_DIR / "logs"


def _migrate_old_layout() -> None:
    """V1.0.0 kept models and notes inside data/. Move them to the new top-level folders once."""
    moves = [(DATA_DIR / "models" / name, MODELS_DIR / name) for name in ("speech", "voice", "llm")]
    moves += [(DATA_DIR / "runtime" / "llama", MODELS_DIR / "engine"), (DATA_DIR / "notes", NOTES_DIR)]
    for old, new in moves:
        try:
            if not old.is_dir():
                continue
            new.parent.mkdir(parents=True, exist_ok=True)
            if not new.exists():
                os.replace(old, new)
            else:  # the new folder already exists: move the files that are not there yet
                for item in old.iterdir():
                    if not (new / item.name).exists():
                        os.replace(item, new / item.name)
        except OSError:
            pass  # in use or on another drive: leave it, nothing is lost


_migrate_old_layout()
for _d in (NOTES_DIR, MODELS_DIR, CLASS_DIR, DATA_DIR, LOG_DIR):
    _d.mkdir(parents=True, exist_ok=True)
IS_WIN = sys.platform == "win32"
SR = 16000  # sample rate the speech model expects

os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")  # avoids a known OpenMP clash on Windows



def _add_nvidia_dirs() -> list:
    """Make the NVIDIA libraries installed by scripts/install_gpu.bat findable by the speech engine."""
    found: list = []
    if not IS_WIN:
        return found
    import sysconfig
    for key in ("purelib", "platlib"):
        base = Path(sysconfig.get_paths()[key]) / "nvidia"
        if base.is_dir():
            found += [str(d) for d in sorted(base.glob("*/bin")) if str(d) not in found]
    for folder in found:
        os.environ["PATH"] = folder + os.pathsep + os.environ.get("PATH", "")
        try:
            os.add_dll_directory(folder)
        except OSError:
            pass
    return found


NVIDIA_DIRS = _add_nvidia_dirs()

# ----------------------------------------------------------------------------
# Logging (pythonw has no console, so everything goes to bemypen.log)
# ----------------------------------------------------------------------------
LOG_PATH = LOG_DIR / "bemypen.log"
try:
    if LOG_PATH.exists() and LOG_PATH.stat().st_size > 2_000_000:
        LOG_PATH.unlink()
except OSError:
    pass
logging.basicConfig(
    filename=str(LOG_PATH),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    encoding="utf-8",
)
log = logging.getLogger(APP_NAME)
if sys.stdout is None or sys.stderr is None:  # started with pythonw
    _sink = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _sink
    sys.stderr = sys.stderr or _sink

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
DEFAULTS = {
    "notes_dir": "",
    "model": "small",
    "device": "auto",
    "compute_type": "auto",
    "cpu_threads": 0,
    "language": "auto",
    "mixed_languages": False,
    "translate_to_english": False,
    "vocabulary_hint": "",
    "beam_size": 1,
    "min_chunk_seconds": 8,
    "max_chunk_seconds": 24,
    "always_on_top": False,
    "tts": {"voice": "af_heart", "hindi_voice": "hf_alpha", "speed": 1.0},
    "hotkeys": {
        "show_hide": "<ctrl>+<alt>+n",
        "library": "<ctrl>+<alt>+l",
        "notes": "<ctrl>+<alt>+t",
        "record": "<ctrl>+<alt>+r",
        "mark": "<ctrl>+<alt>+m",
    },
    "screen": {"fps": 12, "quality_crf": 28},
    "web": {"enabled": True, "port": 7777},
    "voice": {"speech_on": "cpu"},
    "visual": {"model_file": "", "text_file": "", "vae_file": "", "extra_args": [], "edit_longest_side": 1024},
    "telegram": {"picture_size": "768 x 768", "steps": 8, "change": 0.6},
    "ai": {"summary_on_stop": True, "model_file": "", "context": 8192, "gpu_layers": "auto",
           "idle_minutes": 10, "answer_tokens": 900},
}


def _deep_update(base: dict, new: dict) -> None:
    for key, value in new.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_update(base[key], value)
        else:
            base[key] = value


def load_config() -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    path = DATA_DIR / "config.json"
    if path.exists():
        try:
            _deep_update(cfg, json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            log.exception("config.json could not be read; using defaults")
    else:
        try:
            path.write_text(json.dumps(DEFAULTS, indent=2), encoding="utf-8")
        except OSError:
            log.exception("could not write default config.json")
    return cfg


def save_config(cfg: dict) -> None:
    """Write the current settings back to data/config.json."""
    try:
        (DATA_DIR / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except OSError:
        log.exception("could not save the settings")


def notes_dir(cfg: dict) -> Path:
    path = Path(cfg.get("notes_dir") or NOTES_DIR).expanduser()
    if not path.is_absolute():
        path = HOME / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def fmt_time(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def safe_name(text: str) -> str:
    text = re.sub(r"[^\w\- ]+", "", text, flags=re.UNICODE).strip()
    return re.sub(r"\s+", "_", text)[:60] or "Meeting"


# ----------------------------------------------------------------------------
# Audio: speaker capture
# ----------------------------------------------------------------------------
class Resampler:
    """Streaming mono resampler to 16 kHz (block averaging or linear interpolation)."""

    def __init__(self, src_rate: int, dst_rate: int = SR):
        self.step = src_rate / dst_rate
        self.k = src_rate // dst_rate if src_rate % dst_rate == 0 else 0
        self.carry = np.zeros(0, dtype=np.float32)
        self.pos = 0.0

    def process(self, x: np.ndarray) -> np.ndarray:
        buf = np.concatenate([self.carry, x.astype(np.float32, copy=False)])
        if self.k:  # whole-number ratio, e.g. 48000 -> 16000
            m = len(buf) // self.k
            out = buf[: m * self.k].reshape(m, self.k).mean(axis=1)
            self.carry = buf[m * self.k:]
            return out.astype(np.float32, copy=False)
        if len(buf) < 2 or self.pos > len(buf) - 1:
            self.carry = buf
            return np.zeros(0, dtype=np.float32)
        n_out = int(np.floor((len(buf) - 1 - self.pos) / self.step)) + 1
        idx = self.pos + np.arange(n_out) * self.step
        out = np.interp(idx, np.arange(len(buf)), buf)
        next_pos = self.pos + n_out * self.step
        keep_from = min(int(np.floor(next_pos)), len(buf))
        self.carry = buf[keep_from:]
        self.pos = next_pos - keep_from
        return out.astype(np.float32)


class AudioCapture:
    """Captures what the default output device is playing.

    Windows only delivers loopback audio while something is playing, so quiet
    stretches are filled with silence here. That keeps every consumer on a real
    clock: transcript timestamps stay true and recordings stay in sync.
    """

    def __init__(self):
        self.rate = 48000
        self.channels = 2
        self.device_name = ""
        self._ctl_lock = threading.Lock()
        self._data_lock = threading.Lock()
        self._sinks: list = []
        self._pa = None
        self._stream = None
        self._run = False
        self._t0 = 0.0
        self._delivered = 0
        self._gen = 0

    def open(self) -> None:
        with self._ctl_lock:
            if self._stream is not None:
                return
            try:
                import pyaudiowpatch as pyaudio
            except ImportError as exc:
                raise RuntimeError(
                    "Speaker capture needs the PyAudioWPatch package (Windows only). "
                    "Run install.bat again."
                ) from exc
            pa = pyaudio.PyAudio()
            try:
                dev = pa.get_default_wasapi_loopback()
                self.rate = int(dev["defaultSampleRate"])
                self.channels = max(1, int(dev["maxInputChannels"]))
                self.device_name = str(dev["name"])
                self._t0 = time.monotonic()
                self._delivered = 0
                self._run = True
                self._stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=self.channels,
                    rate=self.rate,
                    input=True,
                    input_device_index=dev["index"],
                    frames_per_buffer=max(256, self.rate // 20),
                    stream_callback=self._callback,
                )
            except Exception:
                self._run = False
                pa.terminate()
                raise
            self._pa = pa
            log.info("capturing %s (%d Hz, %d ch)", self.device_name, self.rate, self.channels)
            self._gen += 1
            threading.Thread(target=self._tick, args=(self._gen,), daemon=True).start()

    def add_sink(self, fn) -> None:
        self.open()
        with self._data_lock:
            self._sinks.append(fn)

    def remove_sink(self, fn) -> None:
        with self._data_lock:
            if fn in self._sinks:
                self._sinks.remove(fn)
            idle = not self._sinks
        if idle:
            self.close()

    def close(self) -> None:
        with self._ctl_lock:
            self._run = False
            stream, pa = self._stream, self._pa
            self._stream = self._pa = None
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    log.exception("closing audio stream")
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    log.exception("closing audio system")

    # -- internals ------------------------------------------------------------
    def _callback(self, in_data, frame_count, time_info, status):
        try:
            if in_data:
                self._push(np.frombuffer(in_data, dtype=np.int16).reshape(-1, self.channels))
        except Exception:
            log.exception("audio callback")
        return (None, 0)  # 0 = paContinue

    def _tick(self, gen: int) -> None:
        while self._run and self._gen == gen:
            time.sleep(0.5)
            try:
                self._push(None)
            except Exception:
                log.exception("audio ticker")

    def _push(self, frames) -> None:
        with self._data_lock:
            if not self._run:
                return
            n = 0 if frames is None else len(frames)
            expected = int((time.monotonic() - self._t0) * self.rate)
            gap = expected - self._delivered - n
            if gap > self.rate * 30:  # the PC slept: skip that time instead of inventing silence
                self._t0 += (gap - self.rate) / self.rate
                gap = self.rate
            if gap > self.rate // 2:
                self._emit(np.zeros((gap, self.channels), dtype=np.int16))
            if n:
                self._emit(frames)

    def _emit(self, frames) -> None:
        self._delivered += len(frames)
        for fn in list(self._sinks):
            try:
                fn(frames)
            except Exception:
                log.exception("audio consumer failed")


# ----------------------------------------------------------------------------
# Speech model
# ----------------------------------------------------------------------------
_model = None
_model_key = None
_model_device = "cpu"
_model_lock = threading.Lock()
_gpu_state = None


def _probe_gpu() -> tuple:
    try:
        import ctranslate2
        if ctranslate2.get_cuda_device_count() < 1:
            return False, "no NVIDIA graphics card (or NVIDIA driver) was found"
    except Exception as exc:
        return False, f"the speech engine could not look for a graphics card ({exc})"
    if IS_WIN:
        folders = [d for d in os.environ.get("PATH", "").split(os.pathsep) if d]
        for name in ("cublas64_12.dll", "cudnn_ops64_9.dll", "cudnn_cnn64_9.dll"):
            path = next((Path(d) / name for d in folders if (Path(d) / name).is_file()), None)
            if path is None:
                return False, f"the NVIDIA library {name} is not installed (run scripts/install_gpu.bat)"
            try:
                os.add_dll_directory(str(path.parent))
                ctypes.WinDLL(str(path))
            except OSError as exc:
                return False, f"{name} could not be loaded ({exc}); updating the NVIDIA driver usually fixes this"
    return True, "the NVIDIA graphics card is ready"


def gpu_status() -> tuple:
    """(usable, explanation). Checked once per run."""
    global _gpu_state
    if _gpu_state is None:
        _gpu_state = _probe_gpu()
        log.info("graphics card check: %s", _gpu_state[1])
    return _gpu_state


def pick_device(cfg: dict, status=lambda text: None) -> str:
    want = str(cfg.get("device") or "auto").lower()
    if want == "cpu":
        return "cpu"
    usable, why = gpu_status()
    if usable:
        return "cuda"
    if want == "cuda":
        status(f"Graphics card not used: {why}. Using the processor instead.")
    return "cpu"


def get_model(cfg: dict, status=lambda text: None, force_cpu: bool = False):
    """Load the speech model once. Tries the local copy first, downloads only if missing."""
    global _model, _model_key, _model_device, _gpu_state
    with _model_lock:
        if force_cpu:  # the graphics card failed while in use: stay on the processor
            _gpu_state = (False, "the graphics card failed while transcribing")
        device = pick_device(cfg, status)
        wanted = str(cfg.get("compute_type") or "auto").lower()
        key = (cfg["model"], device, wanted)
        if _model is not None and _model_key == key:
            return _model
        from faster_whisper import WhisperModel

        def load(dev: str):
            if wanted == "auto" or (dev == "cpu" and "float16" in wanted):
                compute = "float16" if dev == "cuda" else "int8"
            else:
                compute = wanted
            kw = dict(
                device=dev,
                compute_type=compute,
                cpu_threads=int(cfg.get("cpu_threads") or 0),
                download_root=str(MODELS_DIR / "speech"),
            )
            where = "graphics card" if dev == "cuda" else "processor"
            try:
                status(f"Loading the speech model on the {where}...")
                return WhisperModel(cfg["model"], local_files_only=True, **kw)
            except Exception:
                status("Downloading the speech model (first time only, needs internet once)...")
                return WhisperModel(cfg["model"], **kw)

        try:
            model = load(device)
        except Exception:
            if device == "cpu":
                raise
            log.exception("could not load the model on the graphics card, using the processor")
            _gpu_state = (False, "the model could not be loaded on the graphics card")
            device = "cpu"
            model = load("cpu")
        _model, _model_key, _model_device = model, key, device
        log.info("speech model %s loaded on %s", cfg["model"], device)
        return model


_active_sessions = 0
_keep_until = 0.0


_voice_model = None
_voice_key = None
_voice_lock = threading.Lock()


def get_voice_model(cfg: dict, status=lambda text: None):
    """Speech model for the voice chat room.

    By default it runs on the processor: the graphics card then stays free for the AI model (the
    two do not both fit on a 4 GB card, and an AI model pushed into normal memory answers
    slowly). A few seconds of speech are quick enough on the processor. With
    "voice": {"speech_on": "gpu"} the model of the live notes is shared instead.
    """
    global _voice_model, _voice_key
    if str((cfg.get("voice") or {}).get("speech_on") or "cpu").lower() != "cpu":
        keep_speech_model()
        return get_model(cfg, status)
    with _voice_lock:
        if _voice_model is not None and _voice_key == cfg["model"]:
            return _voice_model
        from faster_whisper import WhisperModel
        kw = dict(device="cpu", compute_type="int8", cpu_threads=int(cfg.get("cpu_threads") or 0),
                  download_root=str(MODELS_DIR / "speech"))
        status("Loading the speech model for the chat room...")
        try:
            model = WhisperModel(cfg["model"], local_files_only=True, **kw)
        except Exception:
            status("Downloading the speech model (first time only, needs internet once)...")
            model = WhisperModel(cfg["model"], **kw)
        _voice_model, _voice_key = model, cfg["model"]
        log.info("chat room speech model %s loaded on the processor", cfg["model"])
        return model


def keep_speech_model(seconds: float = 900.0) -> None:
    """The voice chat room uses the speech model outside meetings: keep it loaded for a while."""
    global _keep_until
    _keep_until = time.monotonic() + seconds


def release_model_if_idle() -> None:
    """Free the graphics card for the local AI when no meeting is being transcribed."""
    global _model, _model_key
    with _model_lock:
        if _active_sessions == 0 and time.monotonic() >= _keep_until and _model is not None and _model_device == "cuda":
            _model, _model_key = None, None
            import gc
            gc.collect()
            log.info("speech model released from the graphics card")


def listening_text() -> str:
    where = "graphics card" if _model_device == "cuda" else "processor"
    return f"Listening to your speakers... (speech model on the {where})"


def transcribe_array(model, cfg: dict, audio) -> tuple[float, str]:
    """Returns (start offset in seconds of the first speech, text)."""
    lang = cfg.get("language") or "auto"
    kwargs = dict(
        language=None if lang == "auto" else lang,
        task="translate" if cfg.get("translate_to_english") else "transcribe",
        beam_size=int(cfg.get("beam_size") or 1),
        vad_filter=True,
        condition_on_previous_text=False,
    )
    if cfg.get("vocabulary_hint"):
        kwargs["initial_prompt"] = str(cfg["vocabulary_hint"])
    if cfg.get("mixed_languages"):
        kwargs["multilingual"] = True
    segments, _info = model.transcribe(audio, **kwargs)
    first, texts = None, []
    for seg in segments:
        text = seg.text.strip()
        if text:
            if first is None:
                first = float(seg.start)
            texts.append(text)
    return (first or 0.0), " ".join(texts)


# ----------------------------------------------------------------------------
# Notes files
# ----------------------------------------------------------------------------
def split_notes(text: str) -> tuple:
    """Split a notes file into (header, summary, transcript, footer)."""
    footer = ""
    k = text.rfind("\n---\n")
    if k >= 0:
        text, footer = text[: k + 1], text[k + 1:]
    t = text.find("## Transcript")
    if t < 0:
        return text, "", "", footer
    head, transcript = text[:t], text[t + len("## Transcript"):].strip("\n")
    summary = ""
    sm = head.find("## Summary")
    if sm >= 0:
        head, summary = head[:sm], head[sm + len("## Summary"):].strip()
    return head, summary, transcript, footer


def notes_plain(text: str) -> str:
    """Notes without Markdown marks, for plain-text export."""
    out = []
    for line in text.splitlines():
        line = re.sub(r"\*\*\[(\d\d:\d\d:\d\d)\]\*\*", r"[\1]", line)
        line = re.sub(r"^#+\s*", "", line).replace("**", "")
        line = re.sub(r"^>\s*★?\s*", "* ", line)
        out.append("-" * 40 if line.strip() == "---" else line)
    return "\n".join(out).strip() + "\n"


def notes_html(text: str) -> str:
    """Notes as a small stand-alone web page, for export."""
    import html
    body, in_list = [], False

    def inline(s: str) -> str:
        return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(s))

    title = "Notes"
    for raw in text.splitlines():
        line = raw.strip()
        bullet = line[:2] in ("- ", "* ")
        if in_list and not bullet:
            body.append("</ul>")
            in_list = False
        if not line:
            continue
        if line.startswith("# "):
            title = line[2:]
            body.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("## "):
            body.append(f"<h2>{inline(line[3:])}</h2>")
        elif line == "---":
            body.append("<hr>")
        elif line.startswith(">"):
            body.append(f'<p class="mark">{inline(line.lstrip("> ★").strip())}</p>')
        elif bullet:
            if not in_list:
                body.append("<ul>")
                in_list = True
            body.append(f"<li>{inline(line[2:])}</li>")
        else:
            m = re.match(r"\*\*\[(\d\d:\d\d:\d\d)\]\*\*\s*(.*)", line)
            body.append(f'<p><span class="ts">{m[1]}</span> {inline(m[2])}</p>' if m else f"<p>{inline(line)}</p>")
    if in_list:
        body.append("</ul>")
    style = ("body{font-family:Segoe UI,Arial,sans-serif;max-width:820px;margin:40px auto;padding:0 20px;"
             "line-height:1.55;color:#1b1b22}h2{color:#6d3fe0;margin-top:1.6em}"
             ".ts{font-family:Consolas,monospace;color:#77778a;margin-right:.6em}"
             ".mark{background:#fde8ea;color:#b3262b;padding:4px 10px;font-weight:600}"
             "hr{border:0;border-top:1px solid #ccc}")
    return (f"<!doctype html><html><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title>"
            f"<style>{style}</style></head><body>\n" + "\n".join(body) + "\n</body></html>\n")


def join_notes(header: str, summary: str, transcript: str, footer: str) -> str:
    parts = [header.rstrip("\n") + "\n\n"]
    if summary.strip():
        parts.append(f"## Summary\n\n{summary.strip()}\n\n")
    parts.append("## Transcript\n\n" + (transcript.strip("\n") + "\n\n" if transcript.strip() else ""))
    parts.append(footer)
    return "".join(parts)


# ----------------------------------------------------------------------------
# A note-taking session
# ----------------------------------------------------------------------------
class NotesSession:
    def __init__(self, cfg: dict, capture: AudioCapture, title: str, emit):
        self.cfg, self.capture, self.emit = cfg, capture, emit
        self.title = title.strip() or "Meeting"
        self.min_s = float(cfg["min_chunk_seconds"])
        self.max_s = max(self.min_s + 2, float(cfg["max_chunk_seconds"]))
        self._lock = threading.Lock()
        self._parts: list = []
        self._received = 0  # 16 kHz samples heard so far
        self._consumed = 0  # 16 kHz samples handed to the model so far
        self._marks: list = []
        self._body: list = []
        self._stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.path: Path | None = None
        self._header = ""
        self._released = False

    # -- control ---------------------------------------------------------------
    def start(self) -> None:
        self.capture.open()
        self._resampler = Resampler(self.capture.rate)
        self.started = dt.datetime.now()
        folder = notes_dir(self.cfg)
        self.path = folder / f"{self.started:%Y-%m-%d_%H-%M}_{safe_name(self.title)}.md"
        self._header = (
            f"# {self.title}\n\n"
            f"- Date: {self.started:%A, %d %B %Y}\n"
            f"- Started: {self.started:%H:%M}\n"
            f"- Audio source: {self.capture.device_name}\n"
            f"- Speech model: {self.cfg['model']} (runs on this PC)\n\n"
        )
        self.path.write_text(self._header + "## Transcript\n\n", encoding="utf-8")
        global _active_sessions
        _active_sessions += 1
        self.capture.add_sink(self._on_audio)
        self.thread.start()

    def stop(self) -> None:
        self.capture.remove_sink(self._on_audio)
        self._stop.set()

    def mark(self) -> None:
        with self._lock:
            t = self._received / SR
            self._marks.append(t)
        self.emit("text", f"MARK [{fmt_time(t)}] Marked as important")

    def elapsed(self) -> float:
        return self._received / SR

    # -- audio in --------------------------------------------------------------
    def _on_audio(self, frames) -> None:
        mono = frames.astype(np.float32).mean(axis=1) / 32768.0
        out = self._resampler.process(mono)
        if len(out):
            with self._lock:
                self._parts.append(out)
                self._received += len(out)

    # -- chunking --------------------------------------------------------------
    def _find_cut(self, audio) -> int | None:
        """Pick a cut point at a pause, so words are not split between chunks."""
        win = audio[: int(SR * self.max_s)]
        frame = SR // 10
        nf = len(win) // frame
        if nf < 2:
            return len(win)
        rms = np.sqrt((win[: nf * frame].reshape(nf, frame) ** 2).mean(axis=1))
        thr = max(0.003, 0.25 * float(np.percentile(rms, 75)))
        first = min(int(self.min_s * 10), nf - 1)
        quiet = np.where(rms[first:] < thr)[0]
        if len(quiet):
            return (first + int(quiet[-1])) * frame + frame // 2
        if len(audio) >= SR * self.max_s:
            lo = max(first, nf - 50)
            return (lo + int(np.argmin(rms[lo:]))) * frame + frame // 2
        return None

    def _take_chunk(self, final: bool):
        with self._lock:
            if not self._parts:
                return None, 0.0
            audio = np.concatenate(self._parts) if len(self._parts) > 1 else self._parts[0]
            self._parts = [audio]
            n = len(audio)
            if n < SR * self.min_s and not final:
                return None, 0.0
            cut = n if (final and n <= SR * self.max_s) else self._find_cut(audio)
            if cut is None:
                return None, 0.0
            cut = max(1, min(cut, n))
            self._parts = [audio[cut:]] if cut < n else []
            offset = self._consumed / SR
            self._consumed += cut
            return audio[:cut], offset

    # -- worker ----------------------------------------------------------------
    def _run(self) -> None:
        try:
            model = get_model(self.cfg, lambda text: self.emit("status", text))
            self.emit("status", listening_text())
        except Exception as exc:
            log.exception("speech model could not be loaded")
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                pass
            self._release()
            self.emit("failed", (self, "The speech model could not be loaded.\n\n"
                                       f"{exc}\n\nThe very first start needs internet once, "
                                       "to download the model. Details are in data/logs/bemypen.log."))
            return
        while True:
            stopping = self._stop.is_set()
            chunk, offset = self._take_chunk(final=stopping)
            if chunk is None:
                if stopping:
                    break
                time.sleep(0.3)
                continue
            try:
                self._transcribe(model, chunk, offset)
            except Exception:
                log.exception("transcription failed for one chunk")
                if _model_device == "cuda":
                    try:
                        self.emit("status", "The graphics card failed; continuing on the processor...")
                        model = get_model(self.cfg, lambda text: self.emit("status", text), force_cpu=True)
                        self._transcribe(model, chunk, offset)
                    except Exception:
                        log.exception("retry on the processor failed")
            if not stopping:
                behind = (self._received - self._consumed) / SR
                if behind > 90:
                    self.emit("status", f"Listening... (writing is {int(behind)} s behind; "
                                        "a smaller model in config.json is faster)")
                else:
                    self.emit("status", listening_text())
        self._finish()

    def _transcribe(self, model, chunk, offset: float) -> None:
        end = offset + len(chunk) / SR
        if float(np.abs(chunk).max()) >= 0.004:  # skip pure silence
            start, text = transcribe_array(model, self.cfg, chunk)
            if text:
                self._append(f"**[{fmt_time(offset + start)}]** {text}\n\n")
                self.emit("text", f"[{fmt_time(offset + start)}] {text}")
        self._flush_marks(end)

    def _flush_marks(self, up_to: float) -> None:
        with self._lock:
            due = [t for t in self._marks if t <= up_to]
            self._marks = [t for t in self._marks if t > up_to]
        for t in due:
            self._append(f"> **[{fmt_time(t)}] Marked as important**\n\n")

    def _append(self, text: str) -> None:
        self._body.append(text)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(text)

    def _finish(self) -> None:
        try:
            self._flush_marks(float("inf"))
            ended = dt.datetime.now()
            footer = f"---\nEnded {ended:%H:%M} · length {fmt_time(self._received / SR)}\n"
            body = "".join(self._body)
            self._release()
            summary = None
            if (self.cfg.get("ai") or {}).get("summary_on_stop", True):
                from . import llm
                summary = llm.summarize(self.cfg, body, lambda text: self.emit("status", text))
            parts = [self._header]
            if summary:
                parts.append(f"## Summary\n\n{summary}\n\n")
            parts += ["## Transcript\n\n", body or "_No speech was heard._\n\n", footer]
            self.path.write_text("".join(parts), encoding="utf-8")
        except Exception:
            log.exception("finishing the notes file")
        self._release()
        self.emit("done", str(self.path))

    def _release(self) -> None:
        global _active_sessions
        if not self._released:
            self._released = True
            _active_sessions = max(0, _active_sessions - 1)


# ----------------------------------------------------------------------------
# Screen recording (ffmpeg) with the same speaker audio
# ----------------------------------------------------------------------------
def find_ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
    raise RuntimeError("ffmpeg was not found. Run install.bat again (it installs imageio-ffmpeg).")


def virtual_screen(root=None) -> tuple[int, int, int, int]:
    """x, y, width, height of the whole desktop (all monitors), in real pixels."""
    if IS_WIN:
        metric = ctypes.windll.user32.GetSystemMetrics
        return metric(76), metric(77), metric(78), metric(79)
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def primary_screen(root=None) -> tuple[int, int, int, int]:
    if IS_WIN:
        metric = ctypes.windll.user32.GetSystemMetrics
        return 0, 0, metric(0), metric(1)
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


class ScreenRecorder:
    def __init__(self, cfg: dict, capture: AudioCapture, emit):
        self.cfg, self.capture, self.emit = cfg, capture, emit
        self.thread: threading.Thread | None = None
        self._proc = None
        self._wav = None

    def command(self, ffmpeg: str, region, out: Path) -> list[str]:
        x, y, w, h = region
        s = self.cfg.get("screen") or {}
        return [
            ffmpeg, "-hide_banner", "-loglevel", "warning", "-y",
            "-f", "gdigrab", "-framerate", str(int(s.get("fps", 12))), "-draw_mouse", "1",
            "-offset_x", str(x), "-offset_y", str(y), "-video_size", f"{w}x{h}",
            "-i", "desktop",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", str(int(s.get("quality_crf", 28))),
            "-pix_fmt", "yuv420p", str(out),
        ]

    def start(self, region) -> None:
        ffmpeg = find_ffmpeg()
        vx, vy, vw, vh = virtual_screen()
        x, y, w, h = region
        x, y = max(vx, x), max(vy, y)
        w, h = min(w, vx + vw - x), min(h, vy + vh - y)
        w, h = w - w % 2, h - h % 2  # the video encoder needs even sizes
        if w < 16 or h < 16:
            raise RuntimeError("The selected area is too small.")
        stamp = dt.datetime.now()
        base = notes_dir(self.cfg) / f"{stamp:%Y-%m-%d_%H-%M-%S}_screen"
        self.out = base.with_suffix(".mp4")
        self.video = base.with_suffix(".video.mkv")
        self.audio = base.with_suffix(".audio.wav")
        self._ffmpeg = ffmpeg
        self._fflog = open(LOG_DIR / "ffmpeg.log", "a", encoding="utf-8")
        try:
            self.capture.open()
            self._proc = subprocess.Popen(
                self.command(ffmpeg, (x, y, w, h), self.video),
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=self._fflog,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            time.sleep(0.4)
            if self._proc.poll() is not None:
                raise RuntimeError("The screen recorder could not start. "
                                   "Details are in data/logs/ffmpeg.log.")
            self._wav = wave.open(str(self.audio), "wb")
            self._wav.setnchannels(self.capture.channels)
            self._wav.setsampwidth(2)
            self._wav.setframerate(self.capture.rate)
            self.capture.add_sink(self._on_audio)
        except Exception:
            if self._proc is not None and self._proc.poll() is None:
                self._proc.kill()
            self._fflog.close()
            self.capture.remove_sink(self._on_audio)  # also releases the speakers if nobody else listens
            raise

    def _on_audio(self, frames) -> None:
        self._wav.writeframes(frames.tobytes())

    def stop(self) -> None:
        self.capture.remove_sink(self._on_audio)
        self._wav.close()
        self.thread = threading.Thread(target=self._finalize, daemon=True)
        self.thread.start()

    def _finalize(self) -> None:
        proc = self._proc
        try:
            proc.stdin.write(b"q")
            proc.stdin.flush()
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=10)
        self.emit("status", "Saving the screen recording...")
        try:
            result = subprocess.run(
                [self._ffmpeg, "-hide_banner", "-loglevel", "warning", "-y",
                 "-i", str(self.video), "-i", str(self.audio),
                 "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                 "-movflags", "+faststart", str(self.out)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self._fflog,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if result.returncode == 0 and self.out.exists():
                self.video.unlink(missing_ok=True)
                self.audio.unlink(missing_ok=True)
                self.emit("status", f"Screen recording saved: {self.out.name}")
            else:
                self.emit("status", "Could not join video and sound; both parts were kept in the notes folder.")
        except Exception:
            log.exception("joining the screen recording")
            self.emit("status", "Could not join video and sound; both parts were kept in the notes folder.")
        finally:
            self._fflog.close()


# ----------------------------------------------------------------------------
# Entry points
# ----------------------------------------------------------------------------
def transcribe_file(cfg: dict, source: str) -> Path:
    """Turn an existing audio or video file into a notes file."""
    src = Path(source)
    model = get_model(cfg, print)
    lang = cfg.get("language") or "auto"
    segments, _info = model.transcribe(
        str(src),
        language=None if lang == "auto" else lang,
        task="translate" if cfg.get("translate_to_english") else "transcribe",
        beam_size=int(cfg.get("beam_size") or 1),
        vad_filter=True,
    )
    lines = []
    for seg in segments:
        text = seg.text.strip()
        if text:
            line = f"**[{fmt_time(seg.start)}]** {text}\n\n"
            lines.append(line)
            print(line.strip())
    body = "".join(lines)
    from . import llm
    summary = llm.summarize(cfg, body, print)
    out = notes_dir(cfg) / f"{dt.datetime.now():%Y-%m-%d_%H-%M}_{safe_name(src.stem)}.md"
    parts = [f"# {src.stem}\n\n- Source file: {src.name}\n\n"]
    if summary:
        parts.append(f"## Summary\n\n{summary}\n\n")
    parts += ["## Transcript\n\n", body or "_No speech was heard._\n"]
    out.write_text("".join(parts), encoding="utf-8")
    print(f"Saved: {out}")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(prog="bemypen", description=f"{APP_NAME} {__version__} by {AUTHOR}")
    parser.add_argument("--file", help="transcribe an existing audio or video file, then exit")
    parser.add_argument("--check-gpu", action="store_true", help="say whether the graphics card can be used")
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    parser.add_argument("--tray", action="store_true", help="start hidden in the tray (used by autostart)")
    args = parser.parse_args()
    if args.version:
        print(f"{APP_NAME} V{__version__}")
        return
    if args.check_gpu:
        usable, why = gpu_status()
        print()
        print("  Graphics card check:", why + ".")
        print("  The speech model will run on the", "GRAPHICS CARD." if usable else "PROCESSOR (CPU).")
        return
    cfg = load_config()
    if args.file:
        transcribe_file(cfg, args.file)
        return

    if IS_WIN:
        try:  # own taskbar identity instead of the generic Python one
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Beebotix.BeMyPen")
        except Exception:
            pass
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        globals()["_single_instance"] = kernel32.CreateMutexW(None, False, "BeMyPen_single_instance")
        if ctypes.get_last_error() == 183:  # already running
            ctypes.windll.user32.MessageBoxW(
                None, "BeMyPen is already running. Look for its icon near the clock, "
                      "or press the show/hide hotkey.", APP_NAME, 0x40)
            return
    try:
        from . import ui
    except ImportError as exc:
        raise SystemExit(f"The window could not be loaded ({exc}). Run install.bat again.")
    try:
        ui.run(cfg, hidden=args.tray)
    except Exception:
        log.exception("fatal error")
        raise
