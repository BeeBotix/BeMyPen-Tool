# 07 Models and memory

All AI models live in one folder: **`models`**.

| Subfolder | Model | Used for | Size |
|---|---|---|---|
| `models\speech` | Whisper (faster-whisper) | Speech to text | 0.1 to 3 GB, by the `model` setting |
| `models\voice` | Kokoro | Reading aloud | about 340 MB |
| `models\llm` | Chat models (`.gguf`) | Summaries, tutor, web chat, Teacher | 2.5 GB and up |
| `models\engine` | llama.cpp | The program that runs the chat models | 30 to 800 MB |

## Chat models

Two ready-made choices can be installed from the *System* page, the *Models* web page, or
`scripts\install_ai.bat`:

| Model | Download | Notes |
|---|---|---|
| Gemma 3 4B | 2.5 GB | Fast. Fits almost fully on a 4 GB graphics card. |
| Gemma 3 12B | 7.3 GB | Better answers. Shared between graphics card and RAM; needs 16 GB RAM. |

### Adding your own model

Any model in **GGUF** format works.

- Copy the `.gguf` file into `models\llm`, or
- on the *Models* web page paste the link to the `.gguf` file and press **Download**.

Then press **Use this** next to the model. BeMyPen adds no filter of its own, so a model
answers the way it was made to answer. Which model you run is your choice.

Rule of thumb for size: the model file should be smaller than your RAM plus your graphics
card memory, with a few GB to spare.

## Graphics card and RAM together

The engine puts as many layers of the model as fit on the graphics card and keeps the rest
in normal memory. A model bigger than the card therefore still runs; the part in RAM is
slower. Nothing needs to be configured. To force it, set `"gpu_layers"` under `"ai"` to a
number or to `"all"`.

## When memory is used

- A chat model is loaded on the first question and unloaded after 10 idle minutes
  (`"idle_minutes"`).
- **Unload now** frees it at once.
- When notes start, the chat model is unloaded so the speech model can have the card.

## Speech model and graphics card

`scripts\install_gpu.bat` lets the speech model use an NVIDIA card.

| Card memory | Good `model` setting |
|---|---|
| none (processor) | `small`, or `base` on a slow PC |
| 4 GB | `medium` or `large-v3-turbo` |
| 6 GB or more | `large-v3-turbo` or `large-v3` |
