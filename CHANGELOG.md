# Changelog

All notable changes to BeMyPen are listed here. Versions follow MAJOR.MINOR.PATCH:
PATCH for fixes, MINOR for new features, MAJOR for changes that break old notes or settings.

## [2.0.2] - 2026-12-25

### Added
- **Licence: GNU General Public License version 3.** `LICENSE` holds the full text; the README
  has the copyright notice (Copyright (C) 2026 BeeBotix).
- **`check_before_push.bat`** (and `scripts/check_before_push.py`): checks that Git would upload
  nothing personal. It looks at the tracked files, at what `git add .` would take next, at every
  older commit, and inside files for keys (Telegram bot key, private keys, API keys). It answers
  SAFE TO PUSH or lists the problems with the commands that fix them.
- A Git hook (`scripts/githooks/pre-push`), switched on by the check: a push that would upload
  notes, study files, chats, pictures, models, settings or keys is stopped before anything
  leaves the PC.

## [2.0.1] - 2026-12-25

### Added
- `docs/index.html`: the whole documentation as one web page for GitHub Pages (repository
  Settings > Pages > Deploy from a branch > main, folder /docs). It is made from the Markdown
  pages by `scripts/make_site.py`, needs no other web site, and works on phones.
- A detailed `README.md`: what BeMyPen is for, every feature, requirements, install and update,
  a quick tour, models, privacy, folders, what to check before a push, how to publish the
  documentation, and what has and has not been tested.

### Changed
- `.gitignore` rewritten and widened: the personal folders (notes, models, classroom, visuals),
  `data/` with settings and the Telegram key, keys and secret files of any name, the Python
  environment, model files of every common type, recordings, patch and update files. Checked
  in a test repository: after installing and using BeMyPen, `git status` shows nothing to push.

## [2.0.0] - 2026-12-25

### Added
- **Telegram** (new page on the AI web page): chat with BeMyPen and make pictures from the
  Telegram app. You add the key of your own bot (from @BotFather); it is stored only in
  `data/telegram.json`. The bot is locked: an account must send an access code that you make in
  BeMyPen (eight digits, valid once and for ten minutes; five wrong tries lock a chat for ten
  minutes). Everyone else is told that an access code is needed. Text is answered by the AI on
  this PC, `/img ...` makes a picture, a photo with a caption is changed and sent back, also as
  a file in the size it came in. `/new`, `/stop`, `/help`, `/logout`. Private chats only.
  Note: what you send in Telegram passes through Telegram's servers; the AI still runs here.
- **Visualizer: change a picture of your own.** "Start from a picture" takes a PNG, JPG or WebP,
  you describe how it should look afterwards and choose how much it may change (a little,
  medium, a lot). The result has exactly the width and height of the picture you gave; inside,
  the engine works at a size that fits a 4 GB card. "Change this picture" does the same with a
  picture from the gallery.

### Changed
- Pictures never overwrite an earlier picture with the same name.

## [1.3.0] - 2026-12-25

### Added
- **Visualizer**, a new page on the AI web page: describe a picture and the graphics card of
  this PC draws it. Uses the stable-diffusion.cpp engine with the Z-Image Turbo model, which
  its makers describe as usable on 4 GB cards. One button installs the engine (about 0.95 GB)
  and the three model files (about 6.5 GB). Size, steps and seed can be chosen; progress is
  shown step by step and can be cancelled. Pictures are kept in the new `visuals` folder with
  the description and seed they were made from, and shown in a gallery.
- Before a picture is made, the chat model and the speech model are taken off the graphics
  card, because they do not fit there together with the picture model.
- BeMyPen adds no filter of its own to the Visualizer: the installed model decides what it
  draws.

### Changed
- Patches and updates treat `visuals` as a personal folder and add a missing folder note
  (`README.txt`) without ever replacing an existing file there.

## [1.2.4] - 2026-12-25

### Added
- Chat room: **Add files** and **Add folder** under the ball. BeMyPen answers your spoken
  questions from those files (PDF, Word, PowerPoint, text) and lists the file it looked at. The
  files are kept in memory only, like the rest of the room; they can be combined with a class.
- A **speaker icon** at the end of every AI answer (Chat, Incognito, Classroom, Chat room) reads
  that answer aloud, in the natural voice or the quick Windows voice chosen in the Chat room.
  A second click stops it.

## [1.2.3] - 2026-12-25

### Changed
- Chat room, new look: a ball made of points sits at the top. It is calm when idle, follows your
  voice while BeMyPen listens, and shakes with BeMyPen's voice while it speaks. Under it one
  microphone icon switches the microphone on and off; a stop icon (or a click on the ball)
  interrupts. The conversation is listed below. Hold-to-talk is on the space bar.
- Chat room, faster answers: your speech is now turned into text on the processor, so the
  graphics card stays free for the AI model (setting `voice.speech_on`). Before, both shared
  the card; on a 4 GB card that pushed part of the AI model into normal memory and made the
  answer and the voice slow. Switching the microphone on now loads the speech model, the voice
  and the AI model right away. Sentences are unpacked as they arrive and start without a gap,
  and the short silence the voice adds around a sentence is cut.
- Chat room: **Voice: quick** uses the Windows voice of the browser. It needs no computing time,
  for PCs where the natural voice cannot keep up.

## [1.2.2] - 2026-12-25

### Fixed
- Chat room: "Conversation roles must alternate user/assistant" (error 400 with Gemma). A turn
  that got no answer, for example after Interrupt or an error, stayed in the conversation, so
  the next turn had two user messages in a row, which Gemma's template refuses, and every turn
  after it failed too. Turns without an answer are now forgotten, and every conversation is put
  in strict user/assistant order before it goes to the model, in all parts of BeMyPen.

## [1.2.1] - 2026-12-25

### Added
- One-file patches: `scripts/make_patch.py` makes `BeMyPen-patch.bat`, a single file that
  carries the changed program files. Put it into the BeMyPen folder, double-click it: it closes
  BeMyPen, keeps the replaced files in `data/backups`, writes the new ones and starts BeMyPen
  again. No full zip is needed.

### Fixed
- `update.bat` could be replaced by the update while Windows was still running it.

## [1.2.0] - 2026-12-25

### Added
- **Chat room** on the AI web page: two-way voice chat. You talk, BeMyPen turns your speech into
  text with the same speech model that writes the notes, the local AI answers, and the answer is
  spoken sentence by sentence in the natural voice (the browser's own voice when that one is not
  installed). Hands-free with automatic end-of-turn, hold-to-talk (button or space bar),
  Interrupt, and "Talk about" a class so Teacher answers from that class's material. Nothing
  from the room is saved.
- **Study files in Chat and Incognito**: add files or a whole folder (PDF, Word, PowerPoint,
  text, code). The AI answers from them, names the file it used, and can teach, summarise or
  quiz from them. Files of saved chats are kept as text in `data/attachments`; Incognito files
  stay in memory only.
- **Add folder** in the Classroom.
- **`update.bat`**: updates BeMyPen from a new BeMyPen zip (put it in Downloads or drag it onto
  the file). Replaces program files only, keeps a backup of the old ones in `data/backups`,
  installs changed Python parts, shows what is new and restarts BeMyPen.
  `python -m bemypen.update --undo` goes back.

### Changed
- The natural voice is loaded once and shared by the reader and the Chat room.
- While the Chat room is in use, the speech model stays loaded next to the AI model.

## [1.1.3] - 2026-12-25

### Fixed
- Some models (seen with DolphinCoder) wrote their turn markers such as `<|im_end|>` and
  `<|im_start|>` as plain text and then went on inventing the user's next messages and their own
  replies. An answer now ends at the first turn marker: the engine is asked to stop there and
  BeMyPen cuts the text itself as well, in the app and on the AI web page.

### Changed
- When no model was chosen with **Use this**, BeMyPen's own general model (Gemma 3) is used if it
  is installed. Before, the biggest file in `models/llm` was used, so adding a bigger coding model
  silently made it the one that answers and summarises.

Only `bemypen/llm.py` changed in the app itself. BeMyPen must be restarted after replacing it.

## [1.1.2] - 2026-12-25

### Fixed
- Installing the AI engine failed with "No suitable engine file was found in the newest llama.cpp
  release". llama.cpp now marks a version milestone (v1.x) as its latest release and attaches no
  program files to it; the builds that carry them (tags like b13557) are pre-releases. The
  installer now looks in three places: the latest release, the build that release names in its
  `nightly-tag.txt`, and the newest build in the release list that has the files.
- Clearer messages when GitHub cannot be reached or limits requests, each with the exact files to
  download by hand.

Only `bemypen/setup_ai.py` changed in the app itself. BeMyPen must be restarted after replacing it.

## [1.1.1] - 2026-12-25

### Fixed
- AI web page, Models: while a model was downloading, the page jumped back to the top every few
  seconds. Progress is now updated in place and the scroll position is kept.

### Changed
- AI web page, Models: a running download shows a percentage, a progress bar, the speed and the
  time left, in a card at the top of the page and next to the link box. The left side bar shows
  the percentage on every page. A note explains that one download runs at a time.

Only `bemypen/webapp/app.js` changed in the app itself; reloading the page is enough, BeMyPen
does not need a restart.

## [1.1.0] - 2026-12-25

### Added
- **Local AI web page** at http://localhost:7777 (served only to this PC): Chat with saved
  conversations, Incognito chat that is never saved, Classroom, and Models.
- **Classroom with Teacher**: create a class, add your own material (PDF, Word, PowerPoint,
  text, web pages, BeMyPen notes); Teacher teaches from it, answers with the source file,
  quizzes, summarises and makes flashcards.
- **Models page**: choose the active model, download the ready-made choices, or add any
  .gguf model from a link.
- **AI web page screen** in the app: the link, on/off switch, "Unload AI now", and
  start-with-Windows (hidden in the tray).
- Docs folder with one page per topic.

### Changed
- The window now sizes itself to the screen and opens in the middle of it; tall pages scroll
  and the Library adapts to narrow windows.
- New red pixel-art logo. Button icons are now clean line icons instead of pixel art.
- Theme: red for the brand and actions, purple for information, on black.
- Folders: `notes/`, `models/` (all AI models in one place) and `classroom/` are now at the
  top level for easy access. An existing V1.0.0 install is moved over automatically.
- `.gitignore` covers everything created after installation.

### Fixed
- Buttons on the System page lost their text when the window was taller than the screen.

## [1.0.0] - 2026-12-25

First release as BeMyPen, made by Beebotix.

### Added
- Live notes: captures the PC's speaker output and writes a timestamped transcript
  with a speech model that runs on this PC (processor or NVIDIA graphics card).
- Screen recording of a selected area with the same sound, with a red frame and a
  REC badge on screen for the whole recording.
- Library: reader for all notes, find, read aloud with a natural voice, "Brief me".
- Tutor ("Ask your notes"): questions, explanations, quizzes and regenerated answers
  from a local AI.
- Built-in AI engine (llama.cpp) that shares a model between the graphics card and
  RAM; installer for a small and a large model; any .gguf model can be used.
- Automatic summary when notes stop; "Summarise" to write it again.
- Copy notes, copy summary, copy as a prompt for another AI; export to Markdown,
  plain text or a web page.
- Qt interface: dark theme with purple and red, pixel icons and logo, no gradients.
- install.bat, uninstall.bat, Desktop and Start menu shortcuts, user guide that
  opens after installation.
- All personal data in the data/ folder, which Git ignores.
