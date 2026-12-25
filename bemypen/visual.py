"""
The Visualizer: pictures from a written description, made on this PC.

BeMyPen starts the stable-diffusion.cpp program (sd-cli) for each picture, as a hidden process,
with the Z-Image Turbo model. The program loads each part of the model when it is needed and
lets go of it afterwards, which is what makes it work on a graphics card with 4 GB. Before a
picture is made, the chat model and the speech model are taken off the graphics card.

Engine:   models/image-engine     Model files: models/image     Pictures: visuals/
"""
from __future__ import annotations

import datetime as dt
import json
import os
import random
import re
import secrets
import shutil
import struct
import subprocess
import threading
import time
from pathlib import Path

from . import core, llm
from .core import IS_WIN, log

ENGINE_DIR = core.MODELS_DIR / "image-engine"
MODEL_DIR = core.MODELS_DIR / "image"
OUT_DIR = core.VISUALS_DIR
HF = "https://huggingface.co/"
FILES = [
    dict(key="model", name="Z-Image Turbo, the picture model", file="z_image_turbo-Q4_0.gguf", gb=3.68,
         url=HF + "leejet/Z-Image-Turbo-GGUF/resolve/main/z_image_turbo-Q4_0.gguf?download=true"),
    dict(key="text", name="Qwen3 4B, reads your description", file="Qwen3-4B-Instruct-2507-Q4_K_M.gguf", gb=2.5,
         url=HF + "unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/main/Qwen3-4B-Instruct-2507-Q4_K_M.gguf?download=true"),
    dict(key="vae", name="Decoder, turns the result into a picture", file="ae.safetensors", gb=0.34,
         url=HF + "Comfy-Org/z_image_turbo/resolve/main/split_files/vae/ae.safetensors?download=true"),
]
SIZES = [(512, 512), (768, 768), (1024, 1024), (1024, 576), (576, 1024)]
PICTURE_TYPES = (".png", ".jpg", ".jpeg", ".webp")
SOURCE_DIR = OUT_DIR / ".sources"     # pictures you gave as a starting point, kept as PNG for a day
STRENGTHS = {"a little": 0.45, "medium": 0.6, "a lot": 0.8}

_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_stop = threading.Event()


class Cancelled(Exception):
    pass


def find_cli() -> Path | None:
    if not ENGINE_DIR.is_dir():
        return None
    for name in (("sd-cli.exe", "sd.exe") if IS_WIN else ("sd-cli", "sd")):
        hits = sorted(ENGINE_DIR.rglob(name), key=lambda p: len(p.parts))
        if hits:
            return hits[0]
    return None


def model_files(cfg: dict) -> dict:
    """The three files a picture needs: {'model', 'text', 'vae'} -> path or None. A file named in the
    settings wins; otherwise the ready-made one, otherwise a fitting file found in models/image."""
    chosen = cfg.get("visual") or {}
    found = {}
    for item, setting, patterns in ((FILES[0], "model_file", ("z_image*.gguf", "z-image*.gguf")),
                                    (FILES[1], "text_file", ("Qwen3*.gguf", "qwen3*.gguf", "qwen_3*.safetensors")),
                                    (FILES[2], "vae_file", ("ae.safetensors", "ae.sft"))):
        wanted = str(chosen.get(setting) or "").strip()
        options = [MODEL_DIR / Path(wanted).name] if wanted else [MODEL_DIR / item["file"]]
        if not wanted and MODEL_DIR.is_dir():
            for pattern in patterns:
                options += sorted(MODEL_DIR.glob(pattern), key=lambda p: p.stat().st_size, reverse=True)
        found[item["key"]] = next((p for p in options if p.is_file()), None)
    return found


def status(cfg: dict) -> dict:
    have = model_files(cfg)
    files = [dict(key=f["key"], name=f["name"], file=(have[f["key"]] or Path(f["file"])).name, gb=f["gb"],
                  installed=have[f["key"]] is not None) for f in FILES]
    engine = find_cli() is not None
    missing = round(sum(f["gb"] for f in files if not f["installed"]) + (0 if engine else 0.95), 1)
    return dict(engine=engine, files=files, ready=engine and all(f["installed"] for f in files), busy=_lock.locked(),
                missing_gb=missing, folder=str(OUT_DIR), sizes=[f"{w} x {h}" for w, h in SIZES], strengths=STRENGTHS)


def install(say=print, cancelled=lambda: False) -> None:
    """Download whatever is missing: the engine first, then the three model files."""
    from . import setup_ai
    if find_cli() is None:
        setup_ai.install_image_engine(say, cancelled)
    for item in FILES:
        target = MODEL_DIR / item["file"]
        if not target.is_file():
            setup_ai.download(item["url"], target, say, f"{item['name']} ({item['gb']} GB)", cancelled)
    say("The Visualizer is ready.")


# ----------------------------------------------------------------------------
# Starting from your own picture
# ----------------------------------------------------------------------------
def ffmpeg(*args: str) -> None:
    """Run the ffmpeg that comes with BeMyPen (it reads and resizes pictures). Raises ValueError when it fails."""
    done = subprocess.run([core.find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True,
                          stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=120)
    if done.returncode != 0:
        raise ValueError("This picture could not be read. Use a PNG, JPG or WebP file.")


def png_size(path: Path) -> tuple:
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    return struct.unpack(">II", head[16:24])


def work_size(width: int, height: int, longest: int = 1024) -> tuple:
    """The size the engine works at for a picture of width x height: the same shape, the longer side at most
    `longest`, both sides divisible by 16 and at least 256."""
    scale = min(1.0, longest / max(width, height))
    if min(width, height) * scale < 256:          # small or very narrow pictures are enlarged for the engine
        scale = 256 / min(width, height)
    fit = lambda v: min(1536, max(256, int(round(v * scale / 16)) * 16))
    return fit(width), fit(height)


def add_source(data: bytes, name: str = "picture") -> dict:
    """Keep a picture as a starting point. Returns {'id', 'width', 'height', 'work'}; the result of a change
    made from it will have exactly width x height."""
    if not data:
        raise ValueError("That file is empty.")
    if len(data) > 40 * 1024 * 1024:
        raise ValueError("That picture is larger than 40 MB.")
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    for old in SOURCE_DIR.iterdir():   # starting pictures are working copies: gone after a day
        if time.time() - old.stat().st_mtime > 86400:
            old.unlink(missing_ok=True)
    source_id = f"{dt.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    raw = SOURCE_DIR / f"{source_id}.upload{Path(name).suffix.lower()[:6] or '.bin'}"
    target = SOURCE_DIR / f"{source_id}.png"
    raw.write_bytes(data)
    try:
        ffmpeg("-i", str(raw), "-frames:v", "1", str(target))   # any picture type in, PNG out, turned upright
        width, height = png_size(target)
    except Exception as exc:
        target.unlink(missing_ok=True)
        raise ValueError(str(exc) if isinstance(exc, ValueError) else "This picture could not be read.") from exc
    finally:
        raw.unlink(missing_ok=True)
    if min(width, height) < 64 or max(width, height) > 12000:
        target.unlink(missing_ok=True)
        raise ValueError("The picture must be between 64 and 12000 pixels on each side.")
    return dict(id=source_id, width=width, height=height, work="%d x %d" % work_size(width, height))


def source_path(source_id: str) -> Path:
    path = SOURCE_DIR / f"{source_id}.png"
    if not re.fullmatch(r"[\w\-]{1,60}", str(source_id or "")) or not path.is_file():
        raise ValueError("That starting picture is no longer there. Add it again.")
    return path


def command(cli: Path, files: dict, prompt: str, width: int, height: int, steps: int, seed: int, extra: list,
            minimal: bool, start: Path | None = None, strength: float = 0.6, start_option: str = "-i") -> list:
    args = [str(cli), "--diffusion-model", str(files["model"]), "--vae", str(files["vae"]), "--llm", str(files["text"]),
            "-p", prompt, "--cfg-scale", "1.0", "--steps", str(steps), "-H", str(height), "-W", str(width),
            "--seed", str(seed)]
    if start is not None:   # redraw an existing picture; strength says how far it may move away from it
        args += [start_option, str(start), "--strength", f"{strength:.2f}"]
    if not minimal:   # as in the engine's own instructions for 4 GB cards: keep the parts in normal memory between uses
        args += ["--offload-to-cpu"] + [str(a) for a in extra]
    return args


def explain(output: str, code) -> str:
    """A failed run in words the user can act on."""
    tail = [line.strip() for line in output.splitlines() if line.strip()][-4:]
    if re.search(r"out of memory|failed to allocate|alloc.*fail|CUDA error|std::bad_alloc|not enough memory", output, re.I):
        return ("The PC ran out of memory for this picture. Choose a smaller size (512 x 512), close other programs "
                "that use the graphics card, and try again.")
    return f"The picture engine stopped (code {code}). Its last lines: " + " | ".join(tail)[-700:]


def cancel() -> None:
    _stop.set()
    proc = _proc
    if proc is not None and proc.poll() is None:
        proc.kill()


def generate(cfg: dict, prompt: str, width: int = 768, height: int = 768, steps: int = 8, seed: int | None = None,
             say=lambda text: None, on_step=lambda done, total: None, cancelled=lambda: False,
             source: str | None = None, strength: float = 0.6) -> dict:
    """Make one picture. Returns {'file', 'prompt', 'seed', 'width', 'height', 'steps', 'seconds', 'made'}.

    With `source` (the id from add_source) the picture is made from that one: the engine works at a size it can
    handle and the result is brought back to exactly the size of the picture you gave."""
    global _proc
    prompt = re.sub(r"\s+", " ", str(prompt or "")).strip()
    if not prompt:
        raise ValueError("Describe the picture first.")
    if len(prompt) > 3000:
        raise ValueError("The description is too long (3000 letters at most).")
    final = None
    if source:
        start_from = source_path(source)
        final = png_size(start_from)
        longest = int((cfg.get("visual") or {}).get("edit_longest_side") or 1024)
        width, height = work_size(*final, longest=max(256, min(1536, longest)))
        strength = float(strength)
        if not 0.05 <= strength <= 1.0:
            raise ValueError("How much to change must be between 0.05 and 1.")
    width, height, steps = int(width), int(height), int(steps)
    if not (256 <= width <= 1536 and 256 <= height <= 1536) or width % 16 or height % 16:
        raise ValueError("Width and height must be between 256 and 1536 and divisible by 16.")
    if not 1 <= steps <= 50:
        raise ValueError("Steps must be between 1 and 50.")
    seed = random.randrange(1, 2**31 - 1) if seed in (None, "", -1) else int(seed)
    if not _lock.acquire(blocking=False):
        raise ValueError("A picture is already being made. Wait for it, or cancel it first.")
    job = OUT_DIR / ".work"
    try:
        cli, files = find_cli(), model_files(cfg)
        if cli is None or not all(files.values()):
            raise RuntimeError("The Visualizer is not installed yet. Press Install on the Visualizer page.")
        _stop.clear()
        llm.ENGINE.stop()                 # the chat model and the picture model do not fit on the card together
        core.release_model_if_idle()
        shutil.rmtree(job, ignore_errors=True)
        job.mkdir(parents=True)
        start = None
        if source:
            start = job / "start.png"
            if final == (width, height):
                shutil.copy(start_from, start)
            else:
                ffmpeg("-i", str(start_from), "-vf", f"scale={width}:{height}:flags=lanczos", str(start))
        core.LOG_DIR.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env["PATH"] = os.pathsep.join([str(cli.parent), str(ENGINE_DIR), env.get("PATH", "")])
        extra = list((cfg.get("visual") or {}).get("extra_args") or [])
        started, output, picture = time.monotonic(), "", None
        say("Loading the picture model. The first steps take the longest...")
        tries = [(False, "-i"), (True, "-i")] + ([(True, "--init-img")] if start else [])
        for attempt, (minimal, start_option) in enumerate(tries):   # later tries: only the basic options, other spelling
            output = ""
            shown = [0]
            _proc = subprocess.Popen(command(cli, files, prompt, width, height, steps, seed, extra, minimal, start, strength, start_option),
                                     cwd=str(job), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            proc = _proc

            def read() -> None:
                nonlocal output
                for block in iter(lambda: proc.stdout.read1(4096), b""):
                    text = block.decode("utf-8", "replace")
                    output = (output + text)[-20000:]
                    # "3/8 - 2.5s/it" is a step; with a starting picture the engine does fewer steps than asked
                    for done, total, rate in re.findall(r"(?<![\d.])(\d{1,3})/(\d{1,3})(?![\d.])(\s*-\s*[\d.]+\s*(?:s/it|it/s))?", text):
                        if (int(total) == steps or (rate and int(total) <= steps)) and shown[0] < int(done) <= int(total):
                            shown[0] = int(done)
                            on_step(shown[0], int(total))

            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            while proc.poll() is None:
                if cancelled() or _stop.is_set():
                    proc.kill()
                time.sleep(0.2)
            reader.join(timeout=5)
            (core.LOG_DIR / "visualizer.log").write_text(output, encoding="utf-8", errors="replace")
            if cancelled() or _stop.is_set():
                raise Cancelled("cancelled")
            made = sorted((p for p in job.iterdir() if p.suffix.lower() in PICTURE_TYPES and p != start),
                          key=lambda p: p.stat().st_mtime)
            if proc.returncode == 0 and made:
                picture = made[-1]
                break
            if attempt + 1 < len(tries) and re.search(r"unknown (argument|option)|unrecogni[sz]ed|invalid (argument|option)", output, re.I):
                log.warning("picture engine refused an option, trying the basic ones")
                continue
            raise RuntimeError(explain(output, proc.returncode))
        words = re.sub(r"[^\w ]+", "", prompt)[:48].strip() or "picture"
        target = OUT_DIR / f"{dt.datetime.now():%Y-%m-%d %H%M%S} {words}{picture.suffix.lower()}"
        number = 1
        while target.exists() or target.with_suffix(".png").exists():   # never write over an earlier picture
            number += 1
            target = target.with_name(f"{target.stem.split(' #')[0]} #{number}{target.suffix}")
        if final and final != (width, height):   # back to exactly the size of the picture that was given
            target = target.with_suffix(".png")
            ffmpeg("-i", str(picture), "-vf", f"scale={final[0]}:{final[1]}:flags=lanczos", str(target))
            width, height = final
        else:
            shutil.move(str(picture), str(target))
        info = dict(file=target.name, prompt=prompt, seed=seed, width=width, height=height, steps=steps,
                    seconds=round(time.monotonic() - started), made=dt.datetime.now().isoformat(timespec="seconds"),
                    model=files["model"].name)
        if source:
            info.update(changed=True, strength=strength)
        target.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
        log.info("picture made in %s s: %s", info["seconds"], target.name)
        return info
    finally:
        _proc = None
        shutil.rmtree(job, ignore_errors=True)
        _lock.release()


def picture_path(name: str) -> Path:
    """The file of one picture in the visuals folder. Raises ValueError for anything else."""
    path = OUT_DIR / Path(str(name)).name
    if Path(str(name)).name != str(name) or path.suffix.lower() not in PICTURE_TYPES or not path.is_file():
        raise ValueError("unknown picture")
    return path


def pictures(limit: int = 80) -> list:
    """The newest pictures with what they were made from."""
    if not OUT_DIR.is_dir():
        return []
    out = []
    for path in sorted((p for p in OUT_DIR.iterdir() if p.suffix.lower() in PICTURE_TYPES and p.is_file()),
                       key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        try:
            info = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            info = {}
        out.append(dict(info, file=path.name))
    return out


def delete(name: str) -> None:
    path = picture_path(name)
    path.unlink(missing_ok=True)
    path.with_suffix(".json").unlink(missing_ok=True)
