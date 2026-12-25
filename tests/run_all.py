"""Run every BeMyPen test:  python tests/run_all.py"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TESTS = ["test_core.py", "test_gpu.py", "test_tts.py", "test_llm.py", "test_web.py", "test_visual.py", "test_telegram.py", "test_update.py", "test_site.py", "test_push_check.py", "test_ui.py", "test_hotkeys.py"]

env = dict(os.environ, QT_QPA_PLATFORM=os.environ.get("QT_QPA_PLATFORM", "offscreen"))
failed = []
for name in TESTS:
    if name == "test_hotkeys.py" and sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        print(f"-- {name}: skipped (needs a display for the keyboard listener; use xvfb-run)")
        continue
    result = subprocess.run([sys.executable, str(HERE / name)], cwd=str(HERE), env=env,
                            capture_output=True, text=True)
    last = (result.stdout.strip().splitlines() or ["(no output)"])[-1]
    print(f"-- {name}: {'ok' if result.returncode == 0 else 'FAILED'} - {last}")
    if result.returncode != 0:
        failed.append(name)
        print(result.stdout[-1500:])
        print(result.stderr[-3000:])
print()
print("ALL TESTS PASSED" if not failed else f"FAILED: {', '.join(failed)}")
sys.exit(1 if failed else 0)
