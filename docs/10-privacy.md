# 10 Privacy

## What stays on the PC

Everything about your meetings, classes, questions and files: the sound, the transcript,
recordings, summaries, chats, classroom material. BeMyPen has no account, no telemetry and
no server of its own.

## What uses the internet

Only one-time downloads of the parts BeMyPen needs:

| Part | From | When |
|---|---|---|
| Python packages | PyPI | `install.bat` |
| Speech model | Hugging Face | first Start notes |
| Reading voice | GitHub (kokoro-onnx releases) | first Read aloud |
| AI engine | GitHub (llama.cpp releases) | when you install the local AI |
| AI model | Hugging Face | when you install or add a model |
| Graphics card libraries | PyPI | `scripts\install_gpu.bat` |
| Picture engine and picture model | GitHub (stable-diffusion.cpp releases), Hugging Face | when you install the Visualizer |

After that BeMyPen works with the network cable unplugged. The optional Telegram
connection is the exception: it needs the internet all the time it is on.

## Telegram (optional, off until you add a bot key)

This is the one part of BeMyPen where your words leave the PC. What you send to your bot in
Telegram, and the answers and pictures, pass through Telegram's servers; chats with bots
are not end-to-end encrypted. The AI still runs on your PC. The bot key is stored only in
`data\telegram.json`. Only accounts that sent a valid access code get answers. See
[14 Telegram](14-telegram.md).

## The web page

`http://localhost:7777` is answered only for this PC (address 127.0.0.1). Other devices on
your network cannot open it, and other websites cannot send requests to it.

- **Chat** conversations are saved in `data\chats` until you delete them.
- **Study files** added to a chat: only their text is kept, in `data\attachments`, until you
  remove the file or delete the chat.
- **Incognito** conversations are never written to disk; study files added there stay in memory.
- **Visualizer**: descriptions and pictures stay in the `visuals` folder on this PC. Only the
  one-time download of the engine (GitHub) and the model files (Hugging Face) uses the internet.
- **Chat room**: the microphone sound goes from your browser to BeMyPen on this PC, is turned
  into text there, and is not saved. The conversation is kept in memory only.
- **Classroom** material and Teacher chats are saved in `classroom`.

## Publishing the code

If you put BeMyPen on GitHub, `.gitignore` keeps your notes, classes, chats, pictures,
settings, keys and models out of it, and `check_before_push.bat` checks that before you
push. See [08 Folders and Git](08-folders-and-git.md).

## Things that are your responsibility

- Tell the other people when you record or transcribe a meeting. In many places and
  organisations that is required.
- "Copy as a prompt for another AI" puts your notes on the clipboard. If you paste them
  into an online service, they go to that service.
- A model you add yourself behaves the way its makers built it. BeMyPen adds no filter.
