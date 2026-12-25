# 12 For developers

## Code layout

| File | Role |
|---|---|
| `bemypen/__init__.py` | Name, author, version (read from `VERSION`) |
| `bemypen/__main__.py` | `python -m bemypen` |
| `bemypen/core.py` | Folders, settings, speaker capture (WASAPI loopback), speech-to-text (faster-whisper), notes files, screen recording (ffmpeg) |
| `bemypen/llm.py` | llama.cpp engine process, streaming chat, picking relevant passages (BM25), tutor, summaries |
| `bemypen/setup_ai.py` | Downloads the engine release and model files |
| `bemypen/classroom.py` | Classes, reading PDF/Word/PowerPoint/text, passages, Teacher |
| `bemypen/web.py` | Local HTTP server and API for the web page: chat, study files, voice room, classes, models |
| `bemypen/visual.py` | The Visualizer: runs the stable-diffusion.cpp program for each picture, model files, gallery |
| `bemypen/telegram.py` | The Telegram bot: long polling, access codes, chat, pictures |
| `bemypen/update.py` | The updater behind `update.bat` |
| `scripts/check_before_push.py` | The check behind `check_before_push.bat`; `scripts/githooks/pre-push` runs it before every push |
| `scripts/make_site.py` | Makes `docs/index.html`, the documentation web site, from the Markdown pages (`--repo URL` adds a View on GitHub button) |
| `scripts/make_patch.py` | Makes `BeMyPen-patch.bat`, a one-file patch (`--base old-release.zip` packs only what changed) |
| `bemypen/webapp/` | The web page: `index.html`, `style.css`, `app.js` (no outside libraries) |
| `bemypen/tts.py` | Reading voice (Kokoro, with a Windows voice fallback) |
| `bemypen/ui.py` | Qt windows, tray, hotkeys |
| `bemypen/theme.py` | Colours and Qt style sheet |
| `bemypen/icons.py` | Pixel logo grid and SVG line icons (shared by app and web page) |

## How the parts talk

```
speakers -> AudioCapture -> NotesSession -> faster-whisper -> notes/*.md
                         -> ScreenRecorder -> ffmpeg -> notes/*.mp4
Library / web page / Classroom -> llm.chat() -> llama-server (127.0.0.1, random port)
browser -> web.Hub (127.0.0.1:7777) -> llm / classroom
```

Worker threads never touch Qt widgets; they send events through `ui.Bridge`.

## Tests

```
pip install -r requirements.txt
python tests/run_all.py
```

Stand-ins replace the speakers, the speech model and the AI engine, so the tests run
without sound hardware, a graphics card or model downloads, also on Linux
(`QT_QPA_PLATFORM=offscreen`). `tests/test_web.py` also drives the real page in Chrome
when Playwright is installed; for the Chat room, Chrome plays a sound file as the
microphone. `tests/test_tts.py` makes real speech when
`BEMYPEN_TEST_VOICE` points to the voice files.

## Logo and icons

The logo is a 24 x 24 grid in `bemypen/icons.py`. After changing it run
`python scripts/make_assets.py` to rebuild `logo.png` and `logo.ico`.
Icons are SVG snippets in the same file.

## Releasing a version

1. Change `VERSION` (PATCH for fixes, MINOR for features, MAJOR for breaking changes).
2. Add a section to `CHANGELOG.md`; update the version in `README.md` and `docs/guide.html`.
3. Run the tests.
4. Commit, `git tag vX.Y.Z`, push the tag.

## Web API (for the page; local only)

`GET /api/status`, `/api/chats`, `/api/chats/<id>`, `/api/classes`, `/api/classes/<id>`.
`POST /api/chat` (streams one JSON object per line), `/api/chats/save`,
`/api/classes/create`, `/api/classes/<id>/upload|add_note|remove_file|ask|clear_chat|delete`,
`/api/models/select|download|cancel`, `/api/engine/install|stop`, `/api/open`,
`/api/attach?name=..&incognito=0|1` (file body; returns an id to send as `attachments` with
`/api/chat`), `/api/attach/<id>/delete`, `/api/voice/turn?sid=..&class=..` (body: 16 kHz mono
16-bit samples; streams `heard`, `t`, `audio` or `speak`, `done`), `/api/voice/reset?sid=..`, `/api/speak`, `/api/visual/generate` (streams `say`, `step`, `done`),
`/api/visual/cancel|delete|install`, `/api/visual/source` (a picture to start from; then `source` and
`strength` with generate); `GET /api/visual/list` and `/visual/<file>` for the pictures;
`GET /api/telegram`, `POST /api/telegram/key|forget|enable|code|remove`.
Requests with a foreign `Host` or `Origin` header are refused.
