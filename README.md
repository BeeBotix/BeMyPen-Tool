<p>
  <img src="docs/img/logo.png" width="84" alt="BeMyPen logo">
</p>

# BeMyPen

**A private study and meeting companion that runs on your own PC.**
Made by BeeBotix. Version 2.0.2. Windows 10 and 11. Free software under the [GPL v3](LICENSE).

BeMyPen listens to what comes out of your speakers during an online class or meeting and
writes timestamped notes. Afterwards it summarises them, reads them aloud, answers
questions about them, teaches you from your own study files, talks with you by voice, and
draws pictures from a description. Speech-to-text, the AI model, the voice and the picture
model all run on your computer. It is free and needs no account.

![Library with reader and tutor](docs/img/library.png)

**Full documentation:** [docs/index.html](docs/index.html) (the same pages as a web site,
see [Publish the documentation](#publish-the-documentation-as-a-web-site)), or the Markdown
pages in [docs/](docs/README.md).

## Contents

- [What I am trying to do](#what-i-am-trying-to-do)
- [What it can do](#what-it-can-do)
- [What you need](#what-you-need)
- [Install, update, uninstall](#install-update-uninstall)
- [A quick tour](#a-quick-tour)
- [Hotkeys](#hotkeys)
- [Models](#models)
- [Privacy](#privacy)
- [Folders](#folders)
- [Before you push to Git](#before-you-push-to-git)
- [Publish the documentation as a web site](#publish-the-documentation-as-a-web-site)
- [For developers](#for-developers)
- [What has been tested](#what-has-been-tested)
- [Built with](#built-with)
- [Licence](#licence)
- [Good to know](#good-to-know)

## What I am trying to do

In an online class or meeting I cannot listen properly and write everything down at the
same time. And afterwards, when I want to revise, I do not want to read pages of raw
transcript, pay for a cloud service, or upload my classes and my questions to someone
else's server.

BeMyPen is my answer to that. It is one small app that:

1. **writes for me** while I listen: it hears what comes out of the speakers and turns
   it into timestamped notes;
2. **helps me go back over it**: read it, search it, have it read aloud, get a summary;
3. **teaches me**: I can ask about a note, or give "Teacher" my own study files and be
   taught, quizzed and corrected from them;
4. **keeps everything mine**: speech-to-text, the voice and the AI all run on this PC,
   free, with no account, and nothing leaves the machine. (The optional Telegram
   connection is the one exception: what you send there passes through Telegram.)

The goal is a tool that a student or anyone in meetings can install with one double-click
and then simply use.

## What it can do

| Part | What it does |
|---|---|
| **Live notes** | Writes down what your speakers play, with timestamps, while you listen. Works with any meeting or video app |
| **Screen recording** | Records a part of the screen you select, with the same sound, next to the notes. A red frame shows what is being recorded |
| **Library** | All notes in one place: read, search, rename, delete, copy, export |
| **Read aloud** | A natural voice (Kokoro) reads a note to you; English and Hindi voices |
| **Summary and tutor** | Summarises a note and answers questions about it; "Teach me", "Quiz me", "Explain simply" |
| **Copy and export** | Clipboard (also as a ready prompt for another AI), Markdown, text, web page |
| **AI web page** | A page in your browser at `http://localhost:7777` with everything below |
| **Chat** | Programming help and everyday questions, with saved conversations. Add files or a whole folder and it answers from them |
| **Incognito** | The same chat, but nothing is written to disk |
| **Chat room** | Two-way voice chat: you talk, BeMyPen answers aloud. Can use your study files or a class |
| **Visualizer** | Describe a picture and your graphics card draws it, or change a picture of your own; the result keeps its size |
| **Telegram** (optional) | Chat and make pictures from the Telegram app. Only accounts you let in with an access code get answers |
| **Classroom** | Give "Teacher" your PDFs, slides and notes per subject; it teaches, quizzes and explains from them |
| **Models** | Choose the AI model, add any GGUF model from a link, see memory use |
| **Updates** | One small patch file, or `update.bat` with a full zip. Your notes and models are never touched |

![Chat room](docs/img/web_room.png)

## What you need

| | Minimum | Better |
|---|---|---|
| System | Windows 10 or 11, 64-bit | |
| Memory (RAM) | 8 GB | 16 GB |
| Graphics card | none (everything runs on the processor, slowly) | NVIDIA with 4 GB or more |
| Disk | 3 GB for the program and the speech model | 15 GB with an AI model and the Visualizer |
| Internet | once, for the downloads | |

BeMyPen was built for a laptop with an RTX 3050 Ti (4 GB), an i7-H processor and 16 GB of
memory. On a 4 GB card the chat model and the picture model cannot be loaded together;
BeMyPen swaps them by itself.

## Install, update, uninstall

**Install**

1. Get the folder: download the ZIP, or `git clone <repository URL> BeMyPen`.
2. Double-click **`install.bat`**. It sets up Python if needed, installs the program into a
   private `.venv` folder, creates Desktop and Start menu shortcuts, and offers two optional
   downloads: NVIDIA graphics card support and a local AI model.
3. BeMyPen starts and the **user guide** opens in your browser.

**Update**

- With a patch: put `BeMyPen-patch.bat` into the BeMyPen folder, next to `install.bat`, and
  double-click it. It closes BeMyPen, replaces the changed program files, keeps the old ones
  in `data\backups`, tells you what is new and starts BeMyPen again.
- With a full zip: put the new `BeMyPen.zip` into Downloads and double-click `update.bat`.
- With Git: `git pull`; run `install.bat` again only when `requirements.txt` changed.

**Uninstall**: run **`uninstall.bat`**. It asks separately whether to delete the downloaded
models and your own notes, classes and pictures.

Details: [docs/02-install-and-uninstall.md](docs/02-install-and-uninstall.md).

## A quick tour

**During a class or meeting.** Open BeMyPen (or press `Ctrl+Alt+N`), press **Start notes**
and listen. Text appears with timestamps. Press `Ctrl+Alt+M` to mark an important moment.
Press **Stop**; the note is saved and, if the local AI is installed, summarised.

![Live notes](docs/img/live.png)

**Afterwards.** Open the **Library**, pick a note, and read it, search it, have it read
aloud, or ask the tutor about it.

**The AI web page.** Press **AI web page** in the app, or type `http://localhost:7777`
into your browser. It only answers on your own PC.

| Page | Use it for |
|---|---|
| Chat | Questions and programming help. **Add files** or **Add folder** to study from your own material. The speaker icon under an answer reads it aloud |
| Incognito | Questions that should leave no trace on disk |
| Chat room | Click the microphone and talk. BeMyPen answers aloud and listens again. The ball moves with the voices |
| Visualizer | Describe a picture, or press **Start from a picture** to change one of yours |
| Telegram | Connect your own Telegram bot, then chat and make pictures from your phone |
| Classroom | One class per subject. Add files, then ask Teacher to teach, quiz or summarise |
| Models | Install the AI engine, pick or add models, free memory |

![Visualizer changing a picture](docs/img/web_visualizer_change.png)

Not using the web page today? Turn it off on the **AI web page** screen of the app; with
the model unloaded it uses no memory.

## Hotkeys

| Keys | Action |
|---|---|
| `Ctrl+Alt+N` | Show or hide BeMyPen |
| `Ctrl+Alt+T` | Start or stop notes |
| `Ctrl+Alt+R` | Start or stop screen recording |
| `Ctrl+Alt+M` | Mark this moment as important |
| `Ctrl+Alt+L` | Open the library |

They can be changed in the settings file, see [docs/09-settings.md](docs/09-settings.md).

## Models

Nothing large is in this repository. Each model is downloaded on your PC when you first
need it and stays in the `models` folder.

| For | Model | Size | Where it runs |
|---|---|---|---|
| Speech to text | Whisper "small" (faster-whisper) | 0.5 GB | graphics card, or processor |
| Reading voice | Kokoro | 0.3 GB | processor |
| Chat, summaries, Teacher | Gemma 3 4B (ready-made choice) | 2.5 GB | graphics card |
| The same, smarter and slower | Gemma 3 12B | 7.3 GB | graphics card and memory together |
| Pictures | Z-Image Turbo with Qwen3 4B and a decoder | 6.5 GB | graphics card, loaded in parts |
| Engines | llama.cpp (chat) and stable-diffusion.cpp (pictures) | 0.8 GB and 0.95 GB | |

- **Any other chat model** in GGUF format works: paste the link to its `.gguf` file on the
  Models page, or copy the file into `models\llm`, then press **Use this**. Sizes up to
  about your memory plus graphics memory work; bigger is slower.
- A general model (Gemma) is the right one for study and summaries. Coding models answer
  everything with code.
- BeMyPen adds no filter of its own. How a model answers, or what it draws, is decided by
  the model you install.

More: [docs/07-models-and-memory.md](docs/07-models-and-memory.md),
[docs/13-visualizer.md](docs/13-visualizer.md).

## Privacy

- Notes, recordings, classes, chats, pictures and settings stay in the BeMyPen folder on
  your PC.
- The internet is used only for the one-time downloads: Python packages (PyPI), models
  (Hugging Face), engines and the voice (GitHub). After that BeMyPen works offline.
- The AI web page answers only requests from your own PC (`localhost`).
- **Telegram is the one exception**, and it is off until you add a bot key. What you send to
  your bot, and the answers and pictures, pass through Telegram's servers. The AI still
  runs on your PC. The bot answers only accounts that sent an access code made in BeMyPen.

More: [docs/10-privacy.md](docs/10-privacy.md), [docs/14-telegram.md](docs/14-telegram.md).

## Folders

```
BeMyPen/
  install.bat  uninstall.bat  update.bat  BeMyPen.bat     start here
  check_before_push.bat                                   run before you push to Git
  README.md  LICENSE  CHANGELOG.md  VERSION  requirements.txt
  bemypen/        the program (Python)
    webapp/       the AI web page (HTML, CSS, JavaScript)
    assets/       logo
  scripts/        helpers: graphics card support, AI install, shortcuts, patch and site makers
  docs/           documentation: Markdown pages, index.html (web site), guide.html (opens after install)
  tests/          automatic tests

  notes/          your notes and recordings            } personal folders:
  models/         every model and engine               } made and filled on your PC,
  classroom/      your classes and their files         } never uploaded by Git
  visuals/        pictures made by the Visualizer      } (only a small README.txt each)
  data/           settings, Telegram key, chats, logs, backups   never uploaded
  .venv/          the private Python environment               never uploaded
```

More: [docs/08-folders-and-git.md](docs/08-folders-and-git.md).

## Before you push to Git

Two things keep your personal material off the internet:

1. **`.gitignore`** keeps everything that is added after installing out of Git: your notes
   and recordings, classes and study files, saved chats, pictures, settings, the Telegram
   key, models, the Python environment, patch files. The repository holds only the program.
2. **`check_before_push.bat`** checks it. Double-click it before you push. It looks at the
   files Git tracks, at what `git add .` would take next, at every older commit, and inside
   the files for keys. It answers **SAFE TO PUSH** or lists what is wrong and how to fix it.
   It also switches on the same check inside Git: from then on a push that would upload
   something personal is stopped before anything leaves the PC.

By hand, the same check is:

```
git status --short
git check-ignore -v data/telegram.json models/llm notes classroom
```

`git status` must list only program files. The second command must print a line for each
path; that means Git ignores them.

**If something personal was already committed** (before these rules existed), `.gitignore`
alone does not remove it. Take it out of Git while keeping it on your disk:

```
git rm -r --cached models data notes classroom visuals .venv
git add .
git commit -m "Stop tracking local files"
git push
```

The four small `README.txt` files of the personal folders are added back by `git add .`.

**If a key was ever pushed**, treat it as known to others. For the Telegram bot: send
`/revoke` to @BotFather, add the new key in BeMyPen. Removing the file from Git later does
not take it out of the history that others may already have.

To publish a version:

```
git add .
git commit -m "BeMyPen V2.0.2"
git tag v2.0.2
git push origin main
git push origin v2.0.2
```

## Publish the documentation as a web site

`docs/index.html` is the whole documentation as one web page, made from the Markdown pages.
GitHub can show it as a site for free:

1. Push the repository to GitHub.
2. On GitHub open the repository, then **Settings**, then **Pages**.
3. Under **Build and deployment** choose **Deploy from a branch**, branch **main**, folder
   **/docs**, and press **Save**.
4. After a minute the site is at `https://<your user name>.github.io/<repository name>/`.

After changing a Markdown page, make the site again and push:

```
python scripts/make_site.py
```

To show a "View on GitHub" button on the site, pass your repository address once:
`python scripts/make_site.py --repo https://github.com/<user>/<repository>`.

## For developers

```
python tests/run_all.py            all tests (speech, AI, voice, web page, Visualizer, Telegram, updater, interface)
python scripts/make_patch.py --base ../BeMyPen-2.0.0.zip      a one-file patch with what changed since that release
python scripts/make_site.py        docs/index.html from the Markdown pages
scripts\debug.bat                  start BeMyPen with a console window that shows messages
```

The tests use stand-ins for the speech model, the AI engine, the picture engine and
Telegram, so they run without a graphics card or downloads. The web page is tested in a
real Chrome browser when Playwright is installed.

The version is in the `VERSION` file; the app, the installer and the web page read it from
there. Changes are listed in [CHANGELOG.md](CHANGELOG.md). Code layout and release steps:
[docs/12-for-developers.md](docs/12-for-developers.md).

## What has been tested

BeMyPen was written and tested on Linux with automatic tests, then used on one Windows
laptop. That means some parts are proven only by their tests:

| Part | State |
|---|---|
| Notes, library, tutor, web page, updater, patch files | Automatic tests; in use on Windows |
| Chat with real models (llama.cpp) | Tested against the real engine with a tiny test model; in use on Windows with Gemma 3 |
| Reading voice | Real speech made in tests |
| Chat room | Tested in a real browser with a sound file as the microphone |
| Visualizer | Tested with a stand-in for the picture engine. The download links and file names were checked; a real picture was not made in tests |
| Telegram | Tested against a stand-in for Telegram's servers, not against the real service |
| Speaker capture, tray, hotkeys, batch files | Windows only, not covered by the automatic tests |

If something fails, [docs/11-troubleshooting.md](docs/11-troubleshooting.md) lists the
known problems, and `data\logs` holds the details.

## Built with

| Part | Project | Licence |
|---|---|---|
| Speech-to-text | faster-whisper / CTranslate2 (OpenAI Whisper models) | MIT |
| Chat engine | llama.cpp | MIT |
| Ready-made chat models | Google Gemma 3 (GGUF) | Gemma Terms of Use |
| Picture engine | stable-diffusion.cpp | MIT |
| Picture model | Z-Image Turbo (GGUF by leejet), Qwen3 4B text encoder, FLUX decoder | Apache 2.0 |
| Reading voice | Kokoro via kokoro-onnx | Apache 2.0 / MIT |
| Interface | Qt for Python (PySide6) | LGPL |
| Speaker capture | PyAudioWPatch | MIT |
| Hotkeys | pynput | LGPL |
| PDF reading | pypdf | BSD |
| Video and pictures | FFmpeg via imageio-ffmpeg | LGPL/GPL (FFmpeg), BSD (wrapper) |

## Licence

Copyright (C) 2026 BeeBotix

BeMyPen is free software: you can redistribute it and/or modify it under the terms of the
GNU General Public License version 3 as published by the Free Software Foundation.

BeMyPen is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY;
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
See the GNU General Public License for more details. The full text is in the
[LICENSE](LICENSE) file.

In short, and not as legal advice: anyone may use, study, change and share BeMyPen. Whoever
shares a changed version must share its source code under the same licence and keep the
copyright notice.

The licence covers the BeMyPen program in this repository. The models and engines that
BeMyPen downloads onto your PC are separate works with their own licences, listed under
[Built with](#built-with).

## Good to know

- Tell the other people when you record or transcribe a meeting; in many places and
  organisations that is required.
- Speech recognition and small AI models make mistakes. Check important facts.
- BeMyPen adds no filter to a model you install yourself; it answers and draws the way it
  was made. What you make with it is your responsibility.
- With Telegram connected, your messages pass through Telegram. Keep the bot key secret.
