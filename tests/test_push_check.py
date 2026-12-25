"""The check before a push: personal files, keys and old commits are found; a clean repository passes."""
import importlib.util
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_before_push", ROOT / "scripts" / "check_before_push.py")
guard = importlib.util.module_from_spec(spec); spec.loader.exec_module(guard)

work = Path(tempfile.mkdtemp(prefix="bemypen_push_"))
repo = work / "BeMyPen"
assert guard.check(work)["repo"] is False and guard.report(guard.check(work), quiet=True) == 0, "no repository: nothing can be pushed"

# a copy of the program as it is published, turned into a Git repository
skip = shutil.ignore_patterns("__pycache__", ".pytest_cache", ".venv", "data", "*.pyc", ".git")
shutil.copytree(ROOT, repo, ignore=skip)
for folder in ("notes", "models", "classroom", "visuals"):          # only the folder notes travel
    for extra in (repo / folder).iterdir():
        if extra.name != "README.txt":
            shutil.rmtree(extra) if extra.is_dir() else extra.unlink()


def git(*args, check=True):
    done = subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.com", *args], cwd=repo, capture_output=True, text=True)
    assert not check or done.returncode == 0, (args, done.stdout, done.stderr)
    return done


git("init", "-q", "-b", "main", "."); git("add", "."); git("commit", "-qm", "BeMyPen")
clean = guard.check(repo)
assert clean["repo"] and clean["tracked"] > 80 and clean["problems"] == [] and clean["history"] == [], clean
assert guard.report(clean, quiet=True) == 0

# installing and using BeMyPen adds a lot of personal things: none of them reaches Git
mine = {"notes/2026-12-25 physics.md": "my notes", "notes/class.mp4": "rec", "classroom/physics/chapter1.pdf": "study", "classroom/physics/index.json": "{}",
        "visuals/2026-12-25 fox.png": "pic", "data/config.json": "{}", "data/telegram.json": "{}", "data/chats/c1.json": "{}", "data/attachments/a.json": "{}",
        "models/llm/gemma-3-4b-it-Q4_K_M.gguf": "GGUF", "models/image/ae.safetensors": "x", ".venv/pyvenv.cfg": "x", "BeMyPen-patch.bat": "@echo off",
        "bemypen/__pycache__/web.cpython-313.pyc": "x", "BeMyPen (4).zip": "x"}
for rel, text in mine.items():
    (repo / rel).parent.mkdir(parents=True, exist_ok=True); (repo / rel).write_text(text)
git("add", "."); assert git("status", "--short").stdout == "" and guard.check(repo)["problems"] == [], "ignored, so not even staged"
print("clean repository ok")

# each kind of mistake is found and named
key = "1234567890:" + "AAH" + "x" * 32                               # shaped like a Telegram bot key
(repo / "docs" / "my-setup.md").write_text(f"my bot key is {key}\n")
(repo / "bemypen" / "sample.dat").write_bytes(os.urandom(6 * 1024 * 1024))
git("add", "-f", "notes/2026-12-25 physics.md", "classroom/physics/chapter1.pdf", "data/telegram.json", "models/llm/gemma-3-4b-it-Q4_K_M.gguf",
    "visuals/2026-12-25 fox.png", "docs/my-setup.md", "bemypen/sample.dat")
found = "\n".join(guard.check(repo)["problems"])
for words in ("notes/2026-12-25 physics.md  is in Git: your notes or recordings", "chapter1.pdf  is in Git: your study material",
              "data/telegram.json  is in Git: settings, keys, chats", "gemma-3-4b-it-Q4_K_M.gguf  is in Git: a downloaded model",
              "fox.png  is in Git: your pictures", "docs/my-setup.md  contains what looks like a Telegram bot key", "sample.dat  is in Git and is 6 MB"):
    assert words in found, (words, found)
assert guard.report(guard.check(repo), quiet=True) == 1 and len(guard.check(repo)["problems"]) == 7, guard.check(repo)["problems"]
print("mistakes found ok")

# the check before every push: a push with personal files is stopped, a clean one goes through
remote = work / "online.git"; subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
git("remote", "add", "origin", str(remote)); assert guard.install_hook(repo) and guard.check(repo)["remotes"] == [str(remote)]
git("commit", "-qm", "oops, personal things")
stopped = git("push", "-u", "origin", "main", check=False)
assert stopped.returncode != 0 and "Push stopped by BeMyPen's safety check" in stopped.stdout + stopped.stderr, stopped.stderr
assert subprocess.run(["git", "--git-dir", str(remote), "log", "--oneline"], capture_output=True, text=True).stdout == "", "nothing reached the remote"

# taken out of Git again: the files stay on disk, but the old commit still holds them
git("rm", "-q", "-r", "--cached", "--ignore-unmatch", "models", "data", "notes", "classroom", "visuals", ".venv", "docs/my-setup.md", "bemypen/sample.dat")
(repo / "docs" / "my-setup.md").unlink(); (repo / "bemypen" / "sample.dat").unlink()
git("add", "."); git("commit", "-qm", "Stop tracking local files")
after = guard.check(repo)
assert after["problems"] == [] and (repo / "notes" / "2026-12-25 physics.md").read_text() == "my notes", after["problems"]
assert len(after["history"]) == 5 and any("physics.md" in h for h in after["history"]) and any("telegram.json" in h for h in after["history"]), after["history"]
still = git("push", "-u", "origin", "main", check=False)
assert still.returncode != 0, "old commits with personal files are not pushed either"

# a clean history: now the push goes through, and only program files are online
shutil.rmtree(repo / ".git"); git("init", "-q", "-b", "main", "."); git("add", "."); git("commit", "-qm", "BeMyPen")
git("remote", "add", "origin", str(remote)); guard.install_hook(repo)
assert guard.check(repo)["problems"] == [] and guard.check(repo)["history"] == []
pushed = git("push", "-u", "origin", "main", check=False); assert pushed.returncode == 0, pushed.stderr
online = subprocess.run(["git", "--git-dir", str(remote), "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout.splitlines()
assert len(online) > 80 and "LICENSE" in online and "docs/index.html" in online and not [f for f in online if guard.why_personal(f)], online
assert not [f for f in online if f.startswith(("data/", ".venv/")) or f.endswith((".gguf", ".mp4"))] and sorted(f for f in online if f.startswith("notes/")) == ["notes/README.txt"]
print("push guard ok")

# without the ignore rules the check still notices what 'git add .' is about to take
(repo / ".gitignore").unlink()
unprotected = "\n".join(guard.check(repo)["problems"])
assert "would be added by 'git add .': your notes or recordings" in unprotected and ".gitignore does not cover data/telegram.json" in unprotected
print("PUSH CHECK TESTS PASSED")
