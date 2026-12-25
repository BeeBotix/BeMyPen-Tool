"""
Installs the local AI for BeMyPen: the llama.cpp engine and one model file.

Run from the System page inside BeMyPen, or:  python -m bemypen.setup_ai --model small
Everything is saved in the models folder (engine in models/engine, model in models/llm).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from . import APP_NAME, __version__, llm
from .core import IS_WIN, log

REPO_API = "https://api.github.com/repos/ggml-org/llama.cpp"
RELEASES_PAGE = "https://github.com/ggml-org/llama.cpp/releases"
AGENT = {"User-Agent": f"{APP_NAME}/{__version__}"}


def has_nvidia() -> bool:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return False
    try:
        return subprocess.run([exe, "-L"], capture_output=True, timeout=15,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
    except Exception:
        return False


def pick_assets(assets: list, nvidia: bool, windows: bool = True) -> list:
    """Choose the release files to download. assets: [{'name', 'browser_download_url', 'size'}, ...]."""
    names = {a["name"]: a for a in assets}

    def first(pattern: str):
        hits = sorted(n for n in names if re.fullmatch(pattern, n))
        return names[hits[-1]] if hits else None

    if not windows:  # development on Linux
        found = first(r"llama-.*-bin-ubuntu-x64\.(zip|tar\.gz)")
        return [found] if found else []
    if nvidia:
        engine = first(r"llama-.*-bin-win-cuda-12\.\d+-x64\.zip") or first(r"llama-.*-bin-win-cuda-\d+\.\d+-x64\.zip")
        if engine:
            version = re.search(r"cuda-(\d+\.\d+)", engine["name"]).group(1)
            runtime = names.get(f"cudart-llama-bin-win-cuda-{version}-x64.zip")
            return [engine] + ([runtime] if runtime else [])
    found = first(r"llama-.*-bin-win-cpu-x64\.zip")
    return [found] if found else []


def download(url: str, target: Path, say, label: str, cancelled=lambda: False) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    req = urllib.request.Request(url, headers=AGENT)
    with urllib.request.urlopen(req, timeout=60) as resp, open(part, "wb") as fh:
        total = int(resp.headers.get("Content-Length") or 0)
        done, last = 0, 0.0
        while True:
            if cancelled():
                raise RuntimeError("cancelled")
            block = resp.read(1 << 20)
            if not block:
                break
            fh.write(block)
            done += len(block)
            if time.monotonic() - last > 0.8:
                last = time.monotonic()
                of = f" of {total / 1e9:.2f} GB" if total > 5e8 else (f" of {total // 1_000_000} MB" if total else "")
                amount = f"{done / 1e9:.2f}" if total > 5e8 else f"{done // 1_000_000}"
                say(f"Downloading {label}: {amount}{of}")
    os.replace(part, target)


def _get(url: str, as_json: bool = True):
    req = urllib.request.Request(url, headers=dict(AGENT, Accept="application/vnd.github+json" if as_json else "*/*"))
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read(8_000_000).decode("utf-8", "replace")
    return json.loads(data) if as_json else data


def by_hand(nvidia: bool) -> str:
    """What to download when the automatic way fails."""
    files = ("the two files llama-...-bin-win-cuda-12.4-x64.zip and cudart-llama-bin-win-cuda-12.4-x64.zip"
             if nvidia else "the file llama-...-bin-win-cpu-x64.zip")
    return (f"To do it by hand: open {RELEASES_PAGE}, take {files} from the newest entry "
            f"(under Assets) and unzip into {llm.RUNTIME_DIR}.")


def find_release(nvidia: bool, api: str = REPO_API, say=lambda text: None, pick=None, hand=None) -> tuple[dict, list]:
    """Find a llama.cpp release that carries the program files for this PC: (release, files to download).

    llama.cpp publishes a build for every change (tags like b13557, marked pre-release). The release
    GitHub calls "latest" is a version milestone and may carry no program files at all, so three
    places are tried: 1. the latest release itself, 2. the build that release points to in its
    nightly-tag.txt, 3. the newest build in the release list that has the files.
    """
    pick, hand = pick or pick_assets, hand or by_hand

    def usable(release):
        chosen = pick((release or {}).get("assets") or [], nvidia, windows=IS_WIN)
        return (release, chosen) if chosen else None

    problem = None
    try:
        latest = _get(f"{api}/releases/latest")
        if usable(latest):
            return usable(latest)
        pointer = next((a for a in latest.get("assets") or [] if a.get("name") == "nightly-tag.txt"), None)
        if pointer:
            tag = _get(pointer["browser_download_url"], as_json=False).strip()
            if re.fullmatch(r"[\w.\-]{1,60}", tag):
                say(f"Version {latest.get('tag_name', '')} uses build {tag}...")
                found = usable(_get(f"{api}/releases/tags/{tag}"))
                if found:
                    return found
    except (OSError, ValueError, KeyError) as exc:   # no "latest" release, or it could not be read: try the list
        problem = exc
        log.warning("llama.cpp latest release not usable: %s", exc)
    try:
        for release in _get(f"{api}/releases?per_page=20"):
            if not release.get("draft") and usable(release):
                return usable(release)
        problem = None   # the list was read; it just holds nothing for this PC
    except (OSError, ValueError) as exc:
        problem = exc
    if isinstance(problem, urllib.error.HTTPError) and problem.code in (403, 429):
        raise RuntimeError("GitHub is not answering right now (too many requests from this internet connection). "
                           "Try again in an hour. " + hand(nvidia))
    if problem is not None:
        raise RuntimeError(f"The download page of the engine could not be read ({problem}). Check the internet "
                           "connection and try again. " + hand(nvidia))
    raise RuntimeError("No suitable engine file was found in the recent releases. " + hand(nvidia))


def install_engine(say=print, cancelled=lambda: False, api: str = REPO_API) -> Path:
    """Download and unpack the newest llama.cpp build that suits this PC. Returns the llama-server path."""
    say("Looking up the newest AI engine (llama.cpp)...")
    nvidia = has_nvidia()
    release, chosen = find_release(nvidia, api, say)
    staging = llm.RUNTIME_DIR.with_name("engine.new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    for asset in chosen:
        archive = staging / asset["name"]
        download(asset["browser_download_url"], archive, say, asset["name"], cancelled)
        say(f"Unpacking {asset['name']}...")
        if archive.name.endswith(".zip"):
            with zipfile.ZipFile(archive) as z:
                z.extractall(staging)
        else:
            shutil.unpack_archive(archive, staging)
        archive.unlink()
    (staging / "VERSION.txt").write_text(
        f"llama.cpp {release.get('tag_name', '?')} ({'NVIDIA CUDA' if nvidia and IS_WIN else 'CPU'} build)\n",
        encoding="utf-8")
    llm.ENGINE.stop()
    shutil.rmtree(llm.RUNTIME_DIR, ignore_errors=True)
    os.replace(staging, llm.RUNTIME_DIR)
    server = llm.find_server()
    if server is None:
        raise RuntimeError("The engine was unpacked but llama-server was not found inside it.")
    if not IS_WIN:
        server.chmod(0o755)
    say(f"AI engine installed: llama.cpp {release.get('tag_name', '')} "
        f"({'uses your NVIDIA graphics card' if nvidia and IS_WIN else 'processor version'}).")
    return server


# ----------------------------------------------------------------------------
# The picture engine of the Visualizer (stable-diffusion.cpp)
# ----------------------------------------------------------------------------
IMAGE_API = "https://api.github.com/repos/leejet/stable-diffusion.cpp"
IMAGE_PAGE = "https://github.com/leejet/stable-diffusion.cpp/releases"


def pick_image_assets(assets: list, nvidia: bool, windows: bool = True) -> list:
    """The stable-diffusion.cpp release files for this PC (names as published in late 2026)."""
    def first(pattern: str):
        return next((a for a in assets if re.fullmatch(pattern, a.get("name", ""))), None)

    if windows:
        if nvidia:
            program, runtime = first(r"sd-.*-bin-win-cuda12-x64\.zip"), first(r"cudart-sd-bin-win-cu12-x64\.zip")
            if program and runtime:
                return [program, runtime]
        program = first(r"sd-.*-bin-win-cpu-x64\.zip") or first(r"sd-.*-bin-win-avx2-x64\.zip")
        return [program] if program else []
    program = next((a for a in assets if re.fullmatch(r"sd-.*-bin-[Ll]inux.*\.zip", a.get("name", ""))
                    and not re.search(r"vulkan|cuda|rocm|sycl", a["name"], re.I)), None)
    return [program] if program else []


def image_by_hand(nvidia: bool) -> str:
    files = ("the two files sd-...-bin-win-cuda12-x64.zip and cudart-sd-bin-win-cu12-x64.zip"
             if nvidia else "the file sd-...-bin-win-cpu-x64.zip")
    return (f"To do it by hand: open {IMAGE_PAGE}, take {files} from the newest entry (under Assets) "
            f"and unzip into {llm.core.MODELS_DIR / 'image-engine'}.")


def install_image_engine(say=print, cancelled=lambda: False, api: str = IMAGE_API) -> Path:
    """Download and unpack the newest stable-diffusion.cpp build for this PC. Returns the folder."""
    from . import visual
    say("Looking up the newest picture engine (stable-diffusion.cpp)...")
    nvidia = has_nvidia()
    release, chosen = find_release(nvidia, api, say, pick=pick_image_assets, hand=image_by_hand)
    staging = visual.ENGINE_DIR.with_name("image-engine.new")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    for asset in chosen:
        archive = staging / asset["name"]
        download(asset["browser_download_url"], archive, say, asset["name"], cancelled)
        say(f"Unpacking {asset['name']}...")
        with zipfile.ZipFile(archive) as z:
            z.extractall(staging)
        archive.unlink()
    (staging / "VERSION.txt").write_text(
        f"stable-diffusion.cpp {release.get('tag_name', '?')} ({'NVIDIA CUDA' if nvidia and IS_WIN else 'CPU'} build)\n",
        encoding="utf-8")
    shutil.rmtree(visual.ENGINE_DIR, ignore_errors=True)
    os.replace(staging, visual.ENGINE_DIR)
    program = visual.find_cli()
    if program is None:
        raise RuntimeError("The picture engine was unpacked but its program (sd-cli) was not found inside it.")
    if not IS_WIN:
        program.chmod(0o755)
    say(f"Picture engine installed: stable-diffusion.cpp {release.get('tag_name', '')}.")
    return visual.ENGINE_DIR


def install_model(key: str = "small", say=print, cancelled=lambda: False) -> Path:
    info = llm.MODELS[key]
    target = llm.LLM_DIR / info["file"]
    if target.is_file():
        say(f"The model {info['name']} is already installed.")
        return target
    download(info["url"], target, say, f"the AI model {info['name']} ({info['size_gb']} GB)", cancelled)
    say(f"AI model installed: {info['name']}.")
    return target


def install(model: str = "small", say=print, cancelled=lambda: False, engine: bool = True) -> None:
    """Engine (if missing or engine=True) plus one model."""
    if engine or llm.find_server() is None:
        install_engine(say, cancelled)
    if model in llm.MODELS:
        install_model(model, say, cancelled)
    say("The local AI is ready. Summaries and the tutor now work without the internet.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="bemypen.setup_ai", description="Install the local AI for BeMyPen")
    parser.add_argument("--model", choices=[*llm.MODELS, "none"], default="small",
                        help="small = " + llm.MODELS["small"]["note"] + "; large = " + llm.MODELS["large"]["note"])
    parser.add_argument("--keep-engine", action="store_true", help="do not download the engine again if it is there")
    args = parser.parse_args()
    try:
        install(args.model, print, engine=not args.keep_engine)
    except Exception as exc:
        log.exception("local AI setup failed")
        print(f"\n  The local AI could not be installed: {exc}")
        print("  Check your internet connection and try again. BeMyPen works without it;")
        print("  only summaries and the tutor need it.")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
