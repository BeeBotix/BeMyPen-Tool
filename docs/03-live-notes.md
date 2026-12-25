# 03 Live notes

BeMyPen listens to whatever plays on your default speakers or headphones and turns the
speech into text.

## Steps

1. Open **Live notes** and type a title (optional).
2. Press **Start notes** or `Ctrl+Alt+T`. The top bar shows LISTENING with a timer.
3. Press **Mark** or `Ctrl+Alt+M` when something important is said.
4. Press **Stop notes**. The file is saved in the `notes` folder. If the local AI is
   installed, a summary is written on top.

Text appears about 10 to 30 seconds after it is spoken.

## What the notes file looks like

```
# Maths class

- Date: Friday, 25 December 2026
- Started: 10:00

## Summary
**Key points**
- ...

## Transcript
**[00:00:05]** So today we continue with chapter four ...
> **[00:02:40] Marked as important**
```

It is a plain Markdown file. You can open it with Notepad.

## Good to know

- The first Start notes downloads the speech model once (about 0.5 GB for `small`).
- Only what you **hear** is written. Your own voice goes to the microphone.
- If you change the sound device during a meeting (for example plug in headphones),
  press Stop notes and Start notes again.
- For better accuracy set `"language"` in the settings (for example `"en"` or `"hi"`).
- An existing recording can be turned into notes:
  `scripts\debug.bat --file "C:\path\lecture.mp4"`
