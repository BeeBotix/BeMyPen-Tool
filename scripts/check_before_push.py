"""
Checks that nothing personal would be uploaded by Git: no notes, classes, study files, chats,
pictures, models, settings or keys. Run it before you push (or double-click
check_before_push.bat). It looks at four things:

  1. the files Git tracks now (what a push uploads),
  2. files that "git add ." would add next,
  3. everything that was ever committed (old commits are uploaded too),
  4. the text of tracked files, for keys such as a Telegram bot key.

    python scripts/check_before_push.py                 the report
    python scripts/check_before_push.py --install-hook  also make Git run this check before every push
    python scripts/check_before_push.py --quiet         only problems (used by the hook)

It changes nothing in your files. Exit code 0 means safe to push, 1 means problems were found.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PERSONAL = ("notes", "models", "classroom", "visuals")        # only their README.txt belongs in Git
PRIVATE = ("data", ".venv", "venv", "env")                     # nothing of these belongs in Git
HEAVY = (".gguf", ".ggml", ".onnx", ".safetensors", ".sft", ".ckpt", ".pt", ".pth", ".bin",
         ".mp4", ".mkv", ".webm", ".avi", ".mov", ".wav", ".mp3", ".flac", ".zip", ".7z")
SECRET_NAMES = ("telegram.json", ".env")
SECRET_ENDS = (".key", ".pem", ".token")
BIG = 5 * 1024 * 1024
KEYS = [   # what a key looks like inside a file
    ("a Telegram bot key", re.compile(r"(?<![\w-])\d{8,10}:[A-Za-z0-9_-]{35}(?![\w-])")),
    ("a private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("a Hugging Face key", re.compile(r"(?<![\w-])hf_[A-Za-z0-9]{30,}")),
    ("a GitHub key", re.compile(r"(?<![\w-])gh[pousr]_[A-Za-z0-9]{36,}")),
    ("an API key", re.compile(r"(?<![\w-])sk-[A-Za-z0-9_-]{32,}")),
]
SAMPLES = ["data/config.json", "data/telegram.json", "data/chats/a.json", "notes/class.md", "classroom/physics/index.json",
           "visuals/picture.png", "models/llm/model.gguf", ".venv/pyvenv.cfg", "BeMyPen-patch.bat"]


def git(*args: str, root: Path = ROOT) -> tuple:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout


def why_personal(path: str) -> str | None:
    """Why this path should not be in Git, or None when it is an ordinary program file."""
    parts = path.replace("\\", "/").split("/")
    name, low = parts[-1], path.lower()
    if parts[0] in PRIVATE:
        return "settings, keys, chats or the Python environment"
    if parts[0] in PERSONAL and not (len(parts) == 2 and name == "README.txt"):
        return {"notes": "your notes or recordings", "models": "a downloaded model or engine",
                "classroom": "your study material", "visuals": "your pictures"}[parts[0]]
    if name.lower() in SECRET_NAMES or low.endswith(SECRET_ENDS) or name.lower().startswith(("secrets.", "credentials.")):
        return "a file that usually holds keys"
    if low.endswith(HEAVY):
        return "a model, recording or archive"
    if re.fullmatch(r"bemypen-patch.*\.bat", name.lower()):
        return "a patch file you received"
    return None


def check(root: Path = ROOT) -> dict:
    """{'repo': bool, 'tracked': n, 'problems': [text], 'history': [text], 'remotes': [text]}"""
    code, _out = git("rev-parse", "--is-inside-work-tree", root=root)
    if code != 0:
        return dict(repo=False, tracked=0, problems=[], history=[], remotes=[])
    problems, history = [], []
    tracked = [p for p in git("ls-files", "-z", root=root)[1].split("\0") if p]
    for path in tracked:
        reason = why_personal(path)
        file = root / path
        if reason:
            problems.append(f"{path}  is in Git: {reason}")
            continue
        try:
            size = file.stat().st_size
        except OSError:
            continue
        if size > BIG:
            problems.append(f"{path}  is in Git and is {size // (1024 * 1024)} MB: too big to be program code")
        elif size < 2 * 1024 * 1024:
            try:
                text = file.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for what, pattern in KEYS:
                if pattern.search(text):
                    problems.append(f"{path}  contains what looks like {what}")
    for path in [p for p in git("ls-files", "--others", "--exclude-standard", "-z", root=root)[1].split("\0") if p]:
        reason = why_personal(path)
        if reason:
            problems.append(f"{path}  would be added by 'git add .': {reason} (the .gitignore file is missing or was changed)")
    for sample in SAMPLES:   # the ignore rules themselves
        if git("check-ignore", "-q", "--no-index", sample, root=root)[0] != 0:
            problems.append(f".gitignore does not cover {sample}  (put the .gitignore of BeMyPen back)")
    seen = set(tracked)
    for path in sorted({p for p in git("log", "--all", "--pretty=format:", "--name-only", root=root)[1].splitlines() if p.strip()}):
        reason = why_personal(path)
        if reason and path not in seen:
            history.append(f"{path}  ({reason})")
    remotes = sorted({line.split()[1] for line in git("remote", "-v", root=root)[1].splitlines() if len(line.split()) > 1})
    return dict(repo=True, tracked=len(tracked), problems=problems, history=history, remotes=remotes)


def install_hook(root: Path = ROOT) -> bool:
    """Make Git run this check before every push from this folder (a setting of this copy only)."""
    hook = root / "scripts" / "githooks" / "pre-push"
    try:
        hook.chmod(hook.stat().st_mode | 0o111)   # Linux and macOS only run hooks that are marked executable
    except OSError:
        pass
    return hook.is_file() and git("config", "core.hooksPath", "scripts/githooks", root=root)[0] == 0


def report(result: dict, quiet: bool = False) -> int:
    say = print
    if not result["repo"]:
        if not quiet:
            say("This folder is not a Git repository yet, so nothing can be pushed from it.\n"
                "After 'git init' and 'git add .', run this check again before the first push.")
        return 0
    if not quiet:
        say(f"Git tracks {result['tracked']} files in this folder.")
        if result["remotes"]:
            say("A push goes to: " + ", ".join(result["remotes"]))
    if result["problems"]:
        say("\nNOT SAFE TO PUSH. These would be uploaded:\n")
        for line in result["problems"][:60]:
            say("  " + line)
        if len(result["problems"]) > 60:
            say(f"  ... and {len(result['problems']) - 60} more")
        say("\nTake them out of Git (they stay on your disk), then check again:\n\n"
            "  git rm -r --cached --ignore-unmatch models data notes classroom visuals .venv\n"
            "  git rm --cached --ignore-unmatch <any other file listed above>\n"
            "  git add .\n"
            '  git commit -m "Stop tracking local files"\n\n'
            "If a key is listed, make a new one (Telegram: send /revoke to @BotFather) and never commit the old one.")
    if result["history"]:
        say("\nIN OLDER COMMITS. These are not in the current files, but they are still in the history,\n"
            "and a push uploads the history too:\n")
        for line in result["history"][:40]:
            say("  " + line)
        if len(result["history"]) > 40:
            say(f"  ... and {len(result['history']) - 40} more")
        say("\nIf this was never pushed: start a clean history. Close BeMyPen, delete the hidden .git folder\n"
            "in this folder, then:  git init   git add .   git commit -m \"BeMyPen\"   and add your remote again.\n"
            "If it was already pushed, it is online: change any key that was in it, and consider deleting the\n"
            "online repository and pushing the clean one.")
    if not result["problems"] and not result["history"]:
        if not quiet:
            say("\nSAFE TO PUSH. No notes, classes, study files, chats, pictures, models, settings or keys are in Git,\n"
                "not in the current files and not in older commits.")
        return 0
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Check that Git would upload nothing personal")
    parser.add_argument("--quiet", action="store_true", help="print only problems")
    parser.add_argument("--install-hook", action="store_true", help="make Git run this check before every push")
    args = parser.parse_args()
    try:
        sys.stdout.reconfigure(errors="replace")   # a file name the console cannot show must not stop the check
    except (AttributeError, ValueError):
        pass
    result = check()
    code = report(result, args.quiet)
    if args.install_hook and result["repo"]:
        if install_hook():
            print("\nFrom now on Git runs this check by itself before every push from this folder, and stops the push if it finds something.")
        else:
            print("\nThe automatic check before a push could not be switched on.")
    return code


if __name__ == "__main__":
    sys.exit(main())
