"""
Makes a one-file patch: BeMyPen-patch.bat.

The person who gets it puts that single file into their BeMyPen folder (next to install.bat) and
double-clicks it. It carries the changed program files inside itself, closes BeMyPen, backs up
the files it replaces (data/backups), writes the new ones and starts BeMyPen again. Notes,
models, classes and settings are never touched. No full zip is needed.

    python scripts/make_patch.py --base ../BeMyPen-1.2.0.zip      only files that differ from that release
    python scripts/make_patch.py                                 every program file (works on any older install)
    python scripts/make_patch.py --out some/folder/BeMyPen-patch.bat

The file is a batch file and a Python script in one: Windows runs the few batch lines at the top,
which start BeMyPen's own Python on the same file.
"""
from __future__ import annotations

import argparse
import base64
import io
import re
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = ("notes", "models", "classroom", "data", ".venv", ".git", "__pycache__")

HEAD = r'''@echo off
rem = r"""
cd /d "%~dp0"
title BeMyPen patch
if not exist ".venv\Scripts\python.exe" (
  echo This file must be inside the BeMyPen folder, next to install.bat.
  echo Move it there and start it again.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -x "%~f0" %*
echo.
pause
exit /b
"""
# ---- from here on this is Python; the lines above are for Windows ----
import base64, datetime, io, os, subprocess, sys, time, zipfile
from pathlib import Path

VERSION = "__VERSION__"
NOTES = """__NOTES__"""
USER_DIRS = ("notes", "models", "classroom", "visuals", "data")
NEVER = (".venv", ".git")


def safe(rel):
    parts = Path(rel).parts
    return bool(parts) and not Path(rel).is_absolute() and ".." not in parts and ":" not in rel and parts[0] not in NEVER + USER_DIRS


def close_bemypen():
    if os.name != "nt":
        return
    command = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match '-m bemypen(?![.\\w])' } | "
               "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; "
               "$here = (Get-Location).Path; Get-Process llama-server -ErrorAction SilentlyContinue | "
               "Where-Object { $_.Path -and $_.Path.StartsWith($here, [System.StringComparison]::OrdinalIgnoreCase) } | "
               "Stop-Process -Force -ErrorAction SilentlyContinue")
    try:
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command], timeout=60)
        time.sleep(2)
    except Exception as exc:
        print("  (could not close BeMyPen automatically: %s)" % exc)


def main():
    root = Path(sys.argv[0]).resolve().parent
    if not (root / "bemypen" / "__init__.py").is_file():
        print("This is not the BeMyPen folder:\n  %s\n\nPut this file into the BeMyPen folder (next to install.bat) and start it again." % root)
        return 1
    try:
        old = (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        old = "?"
    print("BeMyPen patch %s  (installed now: %s)\n" % (VERSION, old))
    print("Closing BeMyPen if it is running...")
    close_bemypen()
    package = zipfile.ZipFile(io.BytesIO(base64.b64decode(DATA)))
    names = [n for n in package.namelist() if safe(n) or (n.count("/") == 1 and n.split("/")[0] in USER_DIRS[:4]
                                                        and n.endswith("/README.txt") and not (root / n).exists())]   # a missing folder note
    todo = [n for n in names if not ((root / n).is_file() and (root / n).read_bytes() == package.read(n))]
    if not todo:
        print("Everything in this patch is already in place. Nothing was changed.")
    else:
        existing = [n for n in todo if (root / n).is_file()]
        if existing:
            folder = root / "data" / "backups"
            folder.mkdir(parents=True, exist_ok=True)
            kept = folder / ("code-%s-%s.zip" % (old, datetime.datetime.now().strftime("%Y%m%d-%H%M%S")))
            with zipfile.ZipFile(kept, "w", zipfile.ZIP_DEFLATED) as z:
                for n in existing:
                    z.write(root / n, n)
        for n in todo:
            target = root / n
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".updating")
            temp.write_bytes(package.read(n))
            os.replace(temp, target)
        print("%d file%s updated:" % (len(todo), "" if len(todo) == 1 else "s"))
        for n in todo[:40]:
            print("   " + n)
        if len(todo) > 40:
            print("   ... and %d more" % (len(todo) - 40))
        if existing:
            print("\nThe files of before are kept in data\\backups\\%s" % kept.name)
    manifest = root / "data" / "installed-files.txt"
    if manifest.is_file():   # keep the updater's list of program files complete
        known = [line.strip() for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip()]
        manifest.write_text("\n".join(dict.fromkeys(known + names)) + "\n", encoding="utf-8")
    try:
        now = (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        now = "?"
    print("\nBeMyPen is now version %s. Your notes, models, classes and settings were not touched." % now)
    if NOTES.strip():
        print("\nWhat is new\n-----------\n" + NOTES.strip())
    pythonw = root / ".venv" / "Scripts" / "pythonw.exe"
    if os.name == "nt" and pythonw.is_file():
        print("\nStarting BeMyPen...")
        subprocess.Popen([str(pythonw), "-m", "bemypen"], cwd=str(root), creationflags=0x00000008 | 0x00000200)
    return 0


DATA = """
__DATA__
"""

if __name__ == "__main__":
    try:
        code = main()
    except Exception as exc:
        print("\nThe patch stopped: %s\nQuit BeMyPen completely (Quit in its menu) and start this file again." % exc)
        code = 1
    sys.exit(code)
'''


def tracked(root: Path) -> list:
    """Program files: what Git tracks, or (without Git) everything outside the personal folders."""
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, timeout=30)
        if out.returncode == 0 and out.stdout.strip():
            return [n for n in out.stdout.splitlines() if (root / n).is_file()]
    except (OSError, subprocess.SubprocessError):
        pass
    files = []
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(root).parts) and not rel.endswith((".zip", ".pyc", ".log")):
            files.append(rel)
    return files


def _key(version: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", version)[:4])


def notes_for(root: Path, version: str, since: str | None = None) -> str:
    """The changelog entry of this version, or every entry newer than `since`."""
    blocks = []
    for block in re.split(r"(?m)^(?=## \[)", (root / "CHANGELOG.md").read_text(encoding="utf-8")):
        m = re.match(r"## \[([\d.]+)\]", block)
        if m and (m.group(1) == version if since is None else _key(since) < _key(m.group(1)) <= _key(version)):
            blocks.append(block.strip())
    text = "\n\n".join(blocks).replace("\\", "/").replace('"""', "'''")
    return text.encode("ascii", "replace").decode("ascii")


def build(root: Path, out: Path, base: Path | None = None, only: list | None = None, since: str | None = None) -> list:
    """Write the patch file. Returns the program files it carries."""
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    before = {}
    if base is not None:
        with zipfile.ZipFile(base) as z:
            marker = next(n for n in z.namelist() if n.endswith("bemypen/__init__.py"))
            prefix = marker[:-len("bemypen/__init__.py")]
            before = {n[len(prefix):]: z.read(n) for n in z.namelist() if n.startswith(prefix) and not n.endswith("/")}
        since = since or before.get("VERSION", b"").decode("utf-8").strip() or None
    files = [n for n in (only or tracked(root))
             if (n.split("/")[0] not in ("notes", "models", "classroom", "visuals", "data") or n.count("/") == 1 and n.endswith("/README.txt"))
             and (root / n).read_bytes() != before.get(n)]
    if "VERSION" not in files:
        files.append("VERSION")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in files:
            z.write(root / n, n)
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    lines = "\n".join(data[i:i + 100] for i in range(0, len(data), 100))
    text = HEAD.replace("__VERSION__", version).replace("__NOTES__", notes_for(root, version, since)).replace("__DATA__", lines)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("ascii"))
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description="Make a one-file BeMyPen patch")
    parser.add_argument("--base", help="zip of the release the patch starts from (only changed files are packed)")
    parser.add_argument("--since", help="show the changelog entries newer than this version (default: the base release, or only the newest entry)")
    parser.add_argument("--out", default=str(ROOT.parent / "BeMyPen-patch.bat"))
    args = parser.parse_args()
    files = build(ROOT, Path(args.out), Path(args.base) if args.base else None, since=args.since)
    size = Path(args.out).stat().st_size / 1024
    print(f"{args.out}: {len(files)} files, {size:.0f} KB")
    for n in files:
        print("  ", n)


if __name__ == "__main__":
    main()
