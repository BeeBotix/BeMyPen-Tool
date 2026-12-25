"""
Updates BeMyPen from a newer BeMyPen zip.

    update.bat                      looks for the newest BeMyPen*.zip (BeMyPen folder, the folder
                                    above it, Downloads, Desktop)
    update.bat C:\\path\\BeMyPen.zip   or drag the zip onto update.bat
    python -m bemypen.update --undo puts the program files of before the last update back

Only files that belong to the program are replaced. Notes, models, classes, settings, saved chats
and the Python environment are never touched. The old program files are kept as a zip in
data/backups (the newest five).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_DIRS = ("notes", "models", "classroom", "visuals", "data")   # only their README.txt comes from a zip, and only if missing
NEVER = (".venv", ".git")                                      # nothing is ever written here
CODE_DIRS = ("bemypen/", "scripts/", "docs/", "tests/")        # files that vanish from a new version are removed here only
MANIFEST = "data/installed-files.txt"
KEEP_BACKUPS = 5


class UpdateError(Exception):
    pass


def version_key(text: str) -> tuple:
    return tuple(int(n) for n in re.findall(r"\d+", text)[:4]) or (0,)


def current_version(root: Path) -> str:
    try:
        return (root / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "0"


def inspect(zip_path: Path) -> tuple:
    """(folder prefix inside the zip, version, file names). Raises UpdateError when it is not a BeMyPen zip."""
    try:
        with zipfile.ZipFile(zip_path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
            marker = next((n for n in names if n.endswith("bemypen/__init__.py")), None)
            if marker is None:
                raise UpdateError(f"{zip_path.name} is not a BeMyPen program zip.")
            prefix = marker[:-len("bemypen/__init__.py")]
            if prefix + "VERSION" not in names:
                raise UpdateError(f"{zip_path.name} has no VERSION file.")
            return prefix, z.read(prefix + "VERSION").decode("utf-8").strip(), names
    except (zipfile.BadZipFile, OSError) as exc:
        raise UpdateError(f"{zip_path.name} could not be opened ({exc}). Download it again.") from exc


def find_zip(root: Path, places: list | None = None) -> Path | None:
    """The BeMyPen program zip with the highest version in the usual places (old downloads are passed over)."""
    places = places or [root, root.parent, Path.home() / "Downloads", Path.home() / "Desktop"]
    found = []
    for place in places:
        try:
            found += [p for p in place.glob("BeMyPen*.zip") if p.is_file()]
        except OSError:
            continue
    best = None   # the highest version wins; among equal versions the newest file
    for candidate in found:
        try:
            rank = (version_key(inspect(candidate)[1]), candidate.stat().st_mtime)
        except (UpdateError, OSError):
            continue
        if best is None or rank > best[0]:
            best = (rank, candidate)
    return best[1] if best else None


def _safe(rel: str) -> bool:
    parts = Path(rel).parts
    return bool(parts) and not Path(rel).is_absolute() and ".." not in parts and ":" not in rel and parts[0] not in NEVER


def _digest(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


def _requirements(root: Path) -> str:
    return "|".join(_digest(p) for p in sorted(root.glob("requirements*.txt")))


def backup(root: Path, rels: list, version: str) -> Path | None:
    """Zip of the program files that are about to change or go. Returns its path."""
    existing = [r for r in rels if (root / r).is_file()]
    if not existing:
        return None
    folder = root / "data" / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"code-{version}-{dt.datetime.now():%Y%m%d-%H%M%S}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in existing:
            z.write(root / rel, rel)
    others = [p for p in folder.glob("code-*.zip") if p != target]   # the one just made always stays
    for old in sorted(others, key=lambda p: p.stat().st_mtime, reverse=True)[KEEP_BACKUPS - 1:]:
        old.unlink(missing_ok=True)
    return target


def apply(zip_path: Path, root: Path = ROOT, say=print, force: bool = False) -> dict:
    """Put the program files of the zip in place. Returns what happened."""
    prefix, new, names = inspect(zip_path)
    old = current_version(root)
    if version_key(new) < version_key(old) and not force:
        raise UpdateError(f"{zip_path.name} is version {new}, older than the installed {old}. Nothing was changed.")
    plan = []   # (name in the zip, path relative to the BeMyPen folder)
    for name in names:
        rel = name[len(prefix):] if name.startswith(prefix) else ""
        if not rel or not _safe(rel):
            continue
        if rel.split("/")[0] in USER_DIRS and (rel.count("/") != 1 or not rel.endswith("README.txt") or (root / rel).exists()):
            continue   # your own files and folders stay exactly as they are
        plan.append((name, rel))
    rels = [rel for _name, rel in plan]
    try:
        before = [line.strip() for line in (root / MANIFEST).read_text(encoding="utf-8").splitlines() if line.strip()]
    except OSError:
        before = []
    gone = [r for r in before if r not in rels and r.startswith(CODE_DIRS) and _safe(r) and (root / r).is_file()]
    requirements = _requirements(root)
    kept = backup(root, rels + gone, old)
    changed = 0
    with zipfile.ZipFile(zip_path) as z:
        for name, rel in plan:
            data = z.read(name)
            target = root / rel
            if target.is_file() and target.read_bytes() == data:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_name(target.name + ".updating")
            temp.write_bytes(data)
            os.replace(temp, target)
            changed += 1
    for rel in gone:
        (root / rel).unlink(missing_ok=True)
    (root / "data").mkdir(exist_ok=True)
    (root / MANIFEST).write_text("\n".join(rels) + "\n", encoding="utf-8")
    say(f"BeMyPen {old} -> {new}: {changed} file{'' if changed == 1 else 's'} updated"
        + (f", {len(gone)} old file{'' if len(gone) == 1 else 's'} removed" if gone else "") + ".")
    if kept:
        say(f"The files of before are kept in {kept.relative_to(root)}.")
    return dict(old=old, new=new, changed=changed, removed=gone, backup=kept, deps=_requirements(root) != requirements)


def undo(root: Path = ROOT, say=print) -> dict:
    backups = sorted((root / "data" / "backups").glob("code-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not backups:
        raise UpdateError("There is no earlier version to go back to.")
    say(f"Going back to the program files in {backups[0].name}...")
    return apply(backups[0], root, say, force=True)


def whats_new(root: Path, old: str, new: str) -> str:
    """The changelog entries newer than `old`, up to `new`."""
    try:
        text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    out = []
    for block in re.split(r"(?m)^(?=## \[)", text):
        m = re.match(r"## \[([\d.]+)\]", block)
        if m and version_key(old) < version_key(m.group(1)) <= version_key(new):
            out.append(block.strip())
    return "\n\n".join(out)


def install_parts(root: Path, say=print) -> bool:
    """The list of Python parts changed: install what is new. Returns False when pip failed."""
    say("This version needs other Python parts. Installing them (needs the internet)...")
    ok = subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(root / "requirements.txt")]).returncode == 0
    voice = root / "requirements-voice.txt"
    if ok and voice.is_file() and importlib.util.find_spec("kokoro_onnx") is not None:
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(voice)])
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(prog="bemypen.update", description="Update BeMyPen from a newer BeMyPen zip")
    parser.add_argument("zip", nargs="?", help="the new BeMyPen zip (default: the newest one in the BeMyPen folder, Downloads or Desktop)")
    parser.add_argument("--force", action="store_true", help="also accept an older version")
    parser.add_argument("--undo", action="store_true", help="go back to the program files of before the last update")
    parser.add_argument("--no-parts", action="store_true", help="do not install changed Python parts")
    args = parser.parse_args()
    try:
        if args.undo:
            result = undo()
        else:
            source = Path(args.zip.strip('"')) if args.zip else find_zip(ROOT)
            if source is None or not source.is_file():
                print("No new BeMyPen zip was found.\n\nPut the new BeMyPen.zip into your Downloads folder (or drag it onto "
                      "update.bat) and start update.bat again.")
                return 2
            print(f"Updating from {source}\n")
            result = apply(source, ROOT, force=args.force)
    except UpdateError as exc:
        print(f"The update was not done: {exc}")
        return 1
    except OSError as exc:
        print(f"The update stopped: {exc}\nClose BeMyPen completely (Quit in its menu) and start update.bat again.")
        return 1
    news = whats_new(ROOT, result["old"], result["new"])
    if news:
        print("\nWhat is new\n-----------\n" + news)
    if result["deps"] and not args.no_parts and not install_parts(ROOT):
        print("\nThe new Python parts could not be installed. Check the internet connection and run install.bat once.")
        return 1
    print("\nYour notes, models, classes and settings were not touched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
