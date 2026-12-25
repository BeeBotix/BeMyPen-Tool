# 11 Troubleshooting

First steps for any problem: start BeMyPen with `scripts\debug.bat` (shows messages) and
look at `data\logs\bemypen.log`.

| Problem | Try this |
|---|---|
| The window opens off-screen or too big | Fixed in V1.1.0: it now fits the screen and opens in the middle. Use the show/hide hotkey twice to bring it back. |
| Button texts are missing | Fixed in V1.1.0 (the window was taller than the screen). Update. |
| The Models page jumps back to the top while a model downloads | Fixed in V1.1.1: replace `bemypen\webapp\app.js` and reload the page. The download itself was never affected. |
| After an update everything looks the same | Look at the version at the bottom left of the BeMyPen window. If it is still the old number, the update was not applied: put `BeMyPen-patch.bat` into the BeMyPen folder (next to `install.bat`) and double-click it. If the number is new: Chat room and study files are on the AI web page in the browser, not in the app window; open `http://localhost:7777` and press Ctrl+F5. |
| Telegram: the bot does not answer | BeMyPen must be running and the AI web page switched on. The Telegram page shows "Connected and listening" when all is well, or the reason when not. |
| Telegram: "another program is already using this bot key" | The same key is in use by a second BeMyPen or another bot program. Close the other one, or make a new key with @BotFather (`/revoke`). |
| Telegram: the bot says an access code is needed | Press New access code on the Telegram page and send the eight digits within ten minutes. After five wrong codes the bot ignores that chat for ten minutes. |
| Visualizer: "ran out of memory" | Choose 512 x 512 and close other programs that use the graphics card. If it keeps failing, use the smaller model file `z_image_turbo-Q3_K.gguf` (see [13 Visualizer](13-visualizer.md)). |
| Visualizer: a picture takes many minutes | Normal on a 4 GB card: the model is bigger than the card and is loaded in parts. Smaller sizes and fewer steps are quicker. |
| Visualizer: the engine stops with another message | The engine's full output is in `data\logs\visualizer.log`. |
| Chat room: "Conversation roles must alternate user/assistant" | Fixed in V1.2.2. Until you have it: press **Clear** in the Chat room and talk again. |
| Chat room: long holds between sentences, slow voice | Update to V1.2.3 (speech is recognised on the processor so the AI model has the graphics card to itself). Close other programs that use the graphics card. If the natural voice still cannot keep up, choose **Voice: quick** at the top of the Chat room. A smaller AI model (Gemma 3 4B) answers faster than a bigger one. |
| Chat room: nothing happens when I talk | The browser must be allowed to use the microphone: click the icon left of the address and allow it, then press Start talking again. Check that the right microphone is the default one in Windows. The purple bar moves when sound comes in. |
| Chat room: BeMyPen answers its own voice | Use headphones, or use Hold to talk. |
| Chat room: it stops listening too early or too late | Use Hold to talk (button or space bar): it records exactly while you hold. |
| A PDF gives "no text was found in this file" | It is a scanned PDF (pictures of pages). BeMyPen cannot read those yet. |
| "No suitable engine file was found in the newest llama.cpp release" | Fixed in V1.1.2. llama.cpp changed how it publishes its downloads. Quit BeMyPen, replace `bemypen\setup_ai.py`, start BeMyPen and press Install again. By hand: from the newest entry on https://github.com/ggml-org/llama.cpp/releases take `llama-...-bin-win-cuda-12.4-x64.zip` and `cudart-llama-bin-win-cuda-12.4-x64.zip` (without an NVIDIA card: `llama-...-bin-win-cpu-x64.zip`) and unzip them into `models\engine`. |
| Answers show `<|im_end|>` or `<|im_start|>`, the AI goes on writing "user" and "assistant" lines by itself, or it answers everything with program code | A coding model is in use, and its file does not mark the end of its turn properly. On the Models page press **Use this** next to a general model (Gemma) for study and summaries. From V1.1.3 an answer ends at such a marker, and a model you add no longer becomes the one in use by itself. |
| No text appears in Live notes | The meeting sound must play through the default speaker or headphones. After changing the sound device, Stop notes and Start notes again. |
| Text is far behind | Use a smaller speech model (`"model": "base"`), or run `scripts\install_gpu.bat`. |
| Wrong language in the notes | Set `"language"` instead of `auto`. |
| Hotkeys do nothing | They do not work while a program running "as administrator" is in front. |
| `http://localhost:7777` does not open | BeMyPen must be running (tray icon). Check the *AI web page* screen: the page may be turned off, or another program uses the port (change `"port"` under `"web"`). |
| "The local AI is not installed yet" | *System* page, Install local AI; or the *Models* web page. |
| The AI could not start | Look at `data\logs\llama-server.log`. A model that is too big for RAM plus graphics card will not load; pick a smaller one. |
| The AI is slow | Use the small model, or close other programs that use the graphics card. |
| Teacher says the class has no material | Add a file first. Scanned PDFs have no text and cannot be read. |
| Reading uses a robotic voice | The natural voice needs Python 3.11 to 3.13. Install Python 3.13 and run `install.bat` again. |
| Screen recording does not start | Look at `data\logs\ffmpeg.log`. |
| Graphics card is not used for speech | Run `scripts\install_gpu.bat` again and update the NVIDIA driver. The *System* page shows the reason. |
