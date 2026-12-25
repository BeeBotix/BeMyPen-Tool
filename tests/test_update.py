"""The updater: program files are replaced from a new zip, your own files are never touched."""
import os
import sys
import tempfile
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bemypen import update

work = Path(tempfile.mkdtemp(prefix="bemypen_update_"))
root = work / "BeMyPen"


def make_zip(path, version, files, prefix="BeMyPen/"):
    base = {"VERSION": version + "\n", "bemypen/__init__.py": "# package\n", "requirements.txt": "numpy\n",
            "CHANGELOG.md": "# Changelog\n\n## [1.2.0] - x\n\n- voice room\n\n## [1.1.3] - x\n\n- markers\n\n## [1.1.0] - x\n\n- web page\n",
            "notes/README.txt": "notes go here\n", "models/README.txt": "models go here\n"}
    base.update(files)
    with zipfile.ZipFile(path, "w") as z:
        for name, text in base.items():
            z.writestr(prefix + name, text)
    return path


# an installed BeMyPen 1.1.0 with the user's own things in it
for rel, text in {"VERSION": "1.1.0\n", "bemypen/__init__.py": "# package\n", "bemypen/web.py": "old web\n", "bemypen/old_only.py": "gone later\n",
                  "requirements.txt": "numpy\n", "notes/2026-12-25 class.md": "my notes\n", "notes/README.txt": "my own readme\n",
                  "models/llm/gemma.gguf": "GGUF" * 100, "data/config.json": "{}", "classroom/physics/index.json": "{}",
                  ".venv/pyvenv.cfg": "home = x\n"}.items():
    (root / rel).parent.mkdir(parents=True, exist_ok=True); (root / rel).write_text(text)
mine = {rel: (root / rel).read_bytes() for rel in ("notes/2026-12-25 class.md", "notes/README.txt", "models/llm/gemma.gguf", "data/config.json",
                                                    "classroom/physics/index.json", ".venv/pyvenv.cfg")}
untouched = lambda: all((root / rel).read_bytes() == data for rel, data in mine.items())

# 1.1.0 -> 1.1.3: changed, new and placeholder files; attempts to write outside or into your folders are ignored
said = []
z113 = make_zip(work / "BeMyPen-113.zip", "1.1.3", {"bemypen/web.py": "new web\n", "bemypen/old_only.py": "still here\n", "bemypen/update.py": "updater\n",
                                                   "update.bat": "@echo off\n", "../evil.txt": "x", "notes/planted.md": "x", "models/llm/planted.gguf": "x",
                                                   ".venv/Scripts/python.exe": "x", "data/config.json": "{\"hacked\": 1}"})
r = update.apply(z113, root, said.append)
assert (r["old"], r["new"]) == ("1.1.0", "1.1.3") and r["changed"] == 7 and not r["removed"] and not r["deps"], r
assert (root / "bemypen/web.py").read_text() == "new web\n" and (root / "update.bat").is_file() and update.current_version(root) == "1.1.3"
assert untouched() and (root / "models/README.txt").read_text() == "models go here\n", "your files stay; a missing README is added"
assert not (work / "evil.txt").exists() and not (root / "notes/planted.md").exists() and not (root / "models/llm/planted.gguf").exists()
assert not (root / ".venv/Scripts").exists() and not list(root.rglob("*.updating"))
with zipfile.ZipFile(r["backup"]) as z:
    assert z.read("bemypen/web.py") == b"old web\n" and z.read("VERSION") == b"1.1.0\n" and "notes/2026-12-25 class.md" not in z.namelist()
assert "1.1.0 -> 1.1.3: 7 files updated" in said[0] and "data" in said[1]
print("update ok")

# 1.1.3 -> 1.2.0: a file that left the program is removed, changed requirements are reported, what's new is found
z120 = make_zip(work / "BeMyPen-120.zip", "1.2.0", {"bemypen/web.py": "newer web\n", "bemypen/update.py": "updater\n", "update.bat": "@echo off\n",
                                                   "requirements.txt": "numpy\npypdf\n"}, prefix="")
r = update.apply(z120, root, said.append)
assert r["removed"] == ["bemypen/old_only.py"] and not (root / "bemypen/old_only.py").exists() and r["deps"] and untouched()
news = update.whats_new(root, "1.1.3", "1.2.0"); assert "voice room" in news and "markers" not in news and "web page" not in news
assert "markers" in update.whats_new(root, "1.1.0", "1.2.0")
again = update.apply(z120, root, said.append); assert again["changed"] == 0 and not again["deps"], "the same zip twice changes nothing"
print("removed files, parts and what's new ok")

# older zips are refused; undo brings the files of before back
try:
    update.apply(z113, root, said.append); raise AssertionError("older version accepted")
except update.UpdateError as exc:
    assert "older than the installed 1.2.0" in str(exc) and (root / "bemypen/web.py").read_text() == "newer web\n"
time.sleep(1.1)
(root / "bemypen/web.py").write_text("broken by hand\n")
back = update.undo(root, said.append)
assert back["new"] == "1.2.0" and (root / "bemypen/web.py").read_text() == "newer web\n" and untouched()
for i in range(8):
    os.utime(update.backup(root, ["VERSION"], f"9.{i}"), (time.time() + i, time.time() + i))
assert len(list((root / "data/backups").glob("code-*.zip"))) == update.KEEP_BACKUPS, "only the newest backups are kept"
print("refusal and undo ok")

# finding the zip: the newest real BeMyPen zip wins; other zips are passed over
other = work / "dl"; other.mkdir()
with zipfile.ZipFile(other / "BeMyPen-photos.zip", "w") as z:
    z.writestr("holiday.txt", "x")
(other / "BeMyPen-broken.zip").write_bytes(b"not a zip")
assert update.find_zip(root, [other]) is None
os.utime(z113, (time.time() - 100, time.time() - 100)); os.utime(z120, (time.time() - 500, time.time() - 500))
assert update.find_zip(root, [other, work]) == z120, "the highest version wins, also when an older download is the newer file"
import shutil
copy = Path(shutil.copy(z120, work / "BeMyPen (2).zip"))
assert update.find_zip(root, [other, work]) == copy, "same version: the newest file"
for bad, words in ((other / "BeMyPen-photos.zip", "not a BeMyPen program zip"), (other / "BeMyPen-broken.zip", "could not be opened")):
    try:
        update.apply(bad, root); raise AssertionError(bad)
    except update.UpdateError as exc:
        assert words in str(exc)
assert update.version_key("1.10.0") > update.version_key("1.9.3") and untouched()
print("finding the zip ok")

# one-file patch: made from a source tree, applied by running the file itself in the install folder
import importlib.util
import subprocess
spec = importlib.util.spec_from_file_location("make_patch", Path(__file__).resolve().parent.parent / "scripts" / "make_patch.py")
make_patch = importlib.util.module_from_spec(spec); spec.loader.exec_module(make_patch)
src = work / "src"
for rel, text in {"VERSION": "1.3.0\n", "bemypen/__init__.py": "# package\n", "bemypen/web.py": "web of 1.3\n", "bemypen/webapp/app.js": "page of 1.3\n",
                  "update.bat": "@echo off\n", "docs/img/pic.png": "\x89PNG binary \x00\x01", "notes/README.txt": "from the source tree\n",
                  "visuals/README.txt": "pictures go here\n", "visuals/mine.png": "must never travel",
                  "CHANGELOG.md": "# Changelog\n\n## [1.3.0] - x\n\n- patch files, kept in data\\backups\n\n## [1.2.0] - x\n\n- older\n"}.items():
    (src / rel).parent.mkdir(parents=True, exist_ok=True); (src / rel).write_bytes(text.encode("latin-1"))
patch = root / "BeMyPen-patch.bat"
packed = make_patch.build(src, patch, only=["VERSION", "bemypen/__init__.py", "bemypen/web.py", "bemypen/webapp/app.js", "update.bat", "docs/img/pic.png",
                                             "notes/README.txt", "visuals/README.txt", "visuals/mine.png", "CHANGELOG.md"])
head = patch.read_bytes()
assert head.startswith(b"@echo off\r\nrem = r") and b'-x "%~f0"' in head[:600] and "notes/README.txt" in packed and head.isascii()
ran = subprocess.run([sys.executable, "-x", str(patch)], capture_output=True, text=True, cwd=str(work))
assert ran.returncode == 0, ran.stdout + ran.stderr
assert "now version 1.3.0" in ran.stdout and "bemypen/webapp/app.js" in ran.stdout and "patch files, kept in data/backups" in ran.stdout, ran.stdout
assert (root / "bemypen/web.py").read_text() == "web of 1.3\n" and (root / "docs/img/pic.png").read_bytes() == b"\x89PNG binary \x00\x01"
assert untouched() and (root / "notes/README.txt").read_text() == "my own readme\n", "a patch never writes into your folders"
assert (root / "visuals/README.txt").read_text() == "pictures go here\n" and not (root / "visuals/mine.png").exists() and "visuals/mine.png" not in packed, "only a missing folder note is added"
newest = max((root / "data/backups").glob("code-1.2.0-*.zip"), key=lambda p: p.stat().st_mtime)
with zipfile.ZipFile(newest) as z:
    assert z.read("bemypen/web.py") == b"newer web\n"
assert "bemypen/webapp/app.js" in (root / update.MANIFEST).read_text(), "the updater's file list learns the new files"
again = subprocess.run([sys.executable, "-x", str(patch)], capture_output=True, text=True, cwd=str(work))
assert "Nothing was changed" in again.stdout and again.returncode == 0
stray = work / "elsewhere"; stray.mkdir(); shutil.copy(patch, stray / "BeMyPen-patch.bat")
lost = subprocess.run([sys.executable, "-x", str(stray / "BeMyPen-patch.bat")], capture_output=True, text=True)
assert lost.returncode == 1 and "not the BeMyPen folder" in lost.stdout
smaller = make_patch.build(src, work / "small.bat", base=make_zip(work / "base.zip", "1.2.9", {"bemypen/web.py": "web of 1.3\n"}),
                           only=["VERSION", "bemypen/__init__.py", "bemypen/web.py", "bemypen/webapp/app.js"])
assert sorted(smaller) == ["VERSION", "bemypen/webapp/app.js"], smaller   # only what differs from the base release
print("one-file patch ok")
print("UPDATE TESTS PASSED")
