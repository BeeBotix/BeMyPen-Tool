# 13 Visualizer

The Visualizer makes a picture from a written description, on your own graphics card.
Nothing is sent anywhere. It is a page on the AI web page: open `http://localhost:7777`
and choose **Visualizer**.

![Visualizer setup](img/web_visualizer_setup.png)

## One-time setup

Press **Install the Visualizer**. It downloads, once:

| Part | File | Size | From |
|---|---|---|---|
| Picture engine | stable-diffusion.cpp for Windows (NVIDIA build and its CUDA files) | about 0.95 GB | GitHub, `leejet/stable-diffusion.cpp` |
| Picture model | `z_image_turbo-Q4_0.gguf` (Z-Image Turbo) | 3.68 GB | Hugging Face, `leejet/Z-Image-Turbo-GGUF` |
| Text reader | `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` | 2.5 GB | Hugging Face, `unsloth/Qwen3-4B-Instruct-2507-GGUF` |
| Decoder | `ae.safetensors` | 0.34 GB | Hugging Face, `Comfy-Org/z_image_turbo` |

Together about 7.5 GB. The engine goes to `models\image-engine`, the three model files to
`models\image`. If a download stops, press Install again; complete files are kept.

## Making a picture

1. Describe the picture. Say what is in it, the style and the light, in plain sentences.
2. Choose a size. 768 x 768 is the default; 512 x 512 is the quickest.
3. Press **Make the picture**. The bar shows the steps; **Cancel** stops it.

| Control | Meaning |
|---|---|
| Size | Bigger pictures need more time and more graphics memory |
| Steps | 8 is what Z-Image Turbo is made for. Fewer is quicker and rougher |
| Seed | Empty: a new picture every time. A number: the same description gives the same picture again |
| Use this description and seed | Puts a finished picture's description and seed back, to change one word and compare |

Pictures are saved in the `visuals` folder, each with a small `.json` file that holds its
description, size, steps and seed. **Open the pictures folder** shows them in Explorer.

## Changing a picture of your own

![Changing a picture](img/web_visualizer_change.png)

1. Press **Start from a picture** and choose a PNG, JPG or WebP file. BeMyPen shows it with
   its size.
2. Describe how the picture should look **afterwards**, not only the change. "The same
   room at night, lit by candles" works better than "make it night".
3. Choose how much it may change: **a little** keeps the picture close to yours, **a lot**
   follows the description more freely.
4. Press **Make the picture**.

The result has exactly the width and height of the picture you gave. Inside, the engine
works at a size that fits the graphics card (the longer side at most 1024 pixels) and the
result is brought back to your size, so a very large photo comes back a little softer.

This redraws the whole picture from yours and the description. It cannot follow exact
instructions such as "remove the second chair"; the models that do that need far more
graphics memory. **Change this picture** under a finished picture uses that one as the
start. **Remove picture** goes back to making new pictures.

## What to expect on a 4 GB card

- The engine loads each part of the model when it is needed and lets go of it afterwards.
  That is how a model bigger than the card works, and why a picture takes minutes, not
  seconds. The first picture after starting takes longest.
- The chat model and the picture model do not fit on the card together. BeMyPen unloads
  the chat model before a picture is made; the next chat question loads it again.
- If a picture fails with "ran out of memory": choose 512 x 512, close programs that use
  the graphics card, and try again. If it keeps failing, download the smaller
  `z_image_turbo-Q3_K.gguf` (3.14 GB) from the same Hugging Face page into `models\image`
  and delete the Q4_0 file; BeMyPen uses the model file it finds there.
- Video is not included. The open video models need several times the memory of this card.

## What the model draws

BeMyPen adds no filter of its own. What can and cannot be drawn is decided by the model
you install, and what you make with it is your responsibility.

## Settings

In `data\config.json`, under `"visual"`: `model_file`, `text_file` and `vae_file` name
other files in `models\image`; `extra_args` is a list of extra options passed to the
engine (for example `["--vae-tiling"]`). The engine's output of the last run is in
`data\logs\visualizer.log`.
