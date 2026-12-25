# 08 Folders and Git

```
BeMyPen/
  install.bat  uninstall.bat  BeMyPen.bat     install, remove, start
  README.md  CHANGELOG.md  VERSION
  requirements.txt  requirements-voice.txt
  bemypen/        the program (Python)
  docs/           this documentation
  scripts/        extra installers and tools
  tests/          automatic tests

  notes/          YOUR notes and screen recordings
  models/         ALL AI models (speech, voice, llm, engine)
  classroom/      YOUR classes for Teacher
  visuals/        pictures made by the Visualizer
  data/           settings (config.json), the Telegram bot key (telegram.json), logs, saved chats, text of files attached to
                  chats (attachments), program files of before an update (backups)
  .venv/          private Python environment made by install.bat
```

## Easy access

- **Notes folder** in the sidebar of the app opens `notes`.
- The *System* page has buttons for the notes, models and classroom folders and the
  settings file.
- The *Models* web page has **Open the models folder**.

## What goes to Git

Only the top part of the list above: the program, docs, scripts and tests.
That is the state of the folder **before** `install.bat` was run.

`.gitignore` leaves out everything that appears afterwards:

| Ignored | Why |
|---|---|
| `notes/*`, `classroom/*`, `visuals/*` | Your notes, recordings, classes and pictures |
| `data/` | Settings, saved chats, logs, backups and `telegram.json` with your bot key |
| `telegram.json`, `*.key`, `*.pem`, `.env`, `secrets.*`, `credentials.*` | Keys and secrets, wherever they end up |
| `models/*`, `*.gguf`, `*.onnx`, `*.safetensors`, `*.bin` and similar | Gigabytes of downloads |
| `.venv/` | Rebuilt by `install.bat` on every PC |
| `BeMyPen-patch*.bat`, `*.zip`, `*.part`, `*.updating` | Patch and update files you received, unfinished downloads |
| `*.mp4`, `*.wav`, `*.log`, `__pycache__/` | Recordings and leftovers |

Each of `notes`, `models`, `classroom` and `visuals` keeps one small `README.txt` in Git so
the folders exist and explain themselves.

## Check before you push

Double-click **`check_before_push.bat`**. It checks the files Git tracks, what `git add .`
would take next, every older commit, and the inside of files for keys, and answers
**SAFE TO PUSH** or lists what is wrong. It also makes Git run the same check before every
push from this folder, so a push with personal files is stopped by itself.

By hand:

```
git status --short
git check-ignore -v data/telegram.json models/llm
```

`git status` must list only program files. The second command must print one line for
each path, which means Git ignores them.

If something personal was committed earlier, `.gitignore` alone does not remove it. Take
it out of Git while keeping it on your disk:

```
git rm -r --cached models data notes classroom visuals .venv
git add .
git commit -m "Stop tracking local files"
```

If a key was ever pushed, treat it as known to others: for the Telegram bot send `/revoke`
to @BotFather and add the new key in BeMyPen.

## Pushing

```
git init
git add .
git status          (check: no notes, no models, no data, no .venv in the list)
git commit -m "BeMyPen V2.0.2"
git branch -M main
git remote add origin <repository URL>
git push -u origin main
git tag v2.0.2
git push origin v2.0.2
```

## The documentation as a web site

`docs/index.html` holds all documentation pages as one web page. On GitHub: repository
**Settings**, **Pages**, **Deploy from a branch**, branch **main**, folder **/docs**. The
site then appears at `https://<your user name>.github.io/<repository name>/`. After
changing a Markdown page run `python scripts/make_site.py` and push.

## Coming from V1.0.0

V1.0.0 kept notes and models inside `data`. On the first start of V1.1.0 they are moved to
`notes` and `models` automatically.
