# 02 Install and uninstall

BeMyPen needs Windows 10 or 11. An NVIDIA graphics card is optional and makes it faster.

## Install

1. Put the BeMyPen folder somewhere permanent, for example `C:\BeMyPen`.
   Either download the ZIP from the Git page and unzip it, or run
   `git clone <repository URL> BeMyPen`.
2. Double-click **`install.bat`**.
3. If Python is missing, the installer offers to install Python 3.13. After that, run
   `install.bat` once more.
4. The installer creates a private Python environment in `.venv`, installs the program,
   and puts shortcuts on the Desktop and in the Start menu.
5. It then asks two optional questions:
   - **Graphics card support** (only when an NVIDIA card is found, about 1.1 GB).
   - **Local AI model**: small (2.5 GB), large (7.3 GB) or not now.
6. BeMyPen starts and the user guide opens in your browser.

Nothing is installed outside the BeMyPen folder except the shortcuts (and Python itself,
if you let the installer add it).

### On another PC

Do exactly the same there. The Git repository contains only the program; each PC
downloads its own models during or after installation.

### Keep it handy

- **Taskbar:** right-click the Desktop shortcut, then *Pin to taskbar*.
- **Start with Windows:** inside BeMyPen open *AI web page* and turn on *Start with
  Windows*. BeMyPen then starts hidden in the tray.

## Update

**With a patch file (small):** put `BeMyPen-patch.bat` into the BeMyPen folder, next to
`install.bat`, and double-click it. That one file carries the changed program files. It
closes BeMyPen, replaces those files, tells you what is new and starts BeMyPen again.
If Windows shows a warning for a downloaded file, choose *More info* and *Run anyway*.

**With a full zip:**

1. Put the new `BeMyPen.zip` into your Downloads folder (or drag it onto `update.bat`).
2. Double-click **`update.bat`** in the BeMyPen folder.

It closes BeMyPen, replaces the program files, installs new Python parts when a version
needs them, shows what is new, and starts BeMyPen again. Your notes, classes, models,
settings and chats are not touched. The program files of before are kept as a zip in
`data\backups` (the newest five); `.venv\Scripts\python.exe -m bemypen.update --undo`
puts them back.

With Git instead: `git pull`, then `update.bat` is not needed; run `install.bat` again only
when `requirements.txt` changed.

## Uninstall

Run **`uninstall.bat`**. It removes the shortcuts and the `.venv` folder, then asks
separately whether to delete the downloaded models and your own things (notes, classes,
settings, chats). Afterwards delete the BeMyPen folder.

## Optional extras later

| What | How |
|---|---|
| Graphics card support | `scripts\install_gpu.bat` |
| Local AI model | *System* page in the app, the *Models* page in the browser, or `scripts\install_ai.bat` |
