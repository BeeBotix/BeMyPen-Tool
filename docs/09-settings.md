# 09 Settings

*System* page, **Settings file** opens `data\config.json`. Edit it with Notepad and
restart BeMyPen. A missing setting uses its default.

## Speech to text

| Setting | Default | Meaning |
|---|---|---|
| `model` | `small` | `tiny`, `base`, `small`, `medium`, `large-v3-turbo`, `large-v3` |
| `language` | `auto` | Or a code such as `en`, `hi`, `ta`, `te`, `bn`, `mr` |
| `mixed_languages` | `false` | `true` when speakers switch language in one meeting |
| `translate_to_english` | `false` | `true` writes notes in English whatever is spoken |
| `vocabulary_hint` | empty | Names and special words that should be spelled right |
| `device` | `auto` | `auto`, `cpu` or `cuda` |
| `compute_type` | `auto` | `int8` saves graphics card memory |
| `beam_size` | `1` | Higher is slightly more accurate and slower |
| `min_chunk_seconds`, `max_chunk_seconds` | `8`, `24` | How much speech is collected before it is written |

## Local AI (`ai`)

| Setting | Default | Meaning |
|---|---|---|
| `summary_on_stop` | `true` | Write a summary when notes stop |
| `model_file` | empty | File name in `models\llm`, set by **Use this** on the Models page. Empty = BeMyPen's own Gemma model if it is installed, otherwise the biggest model there |
| `context` | `8192` | How much text the AI reads at once. Bigger needs more memory |
| `gpu_layers` | `auto` | `auto`, a number, or `all` |
| `idle_minutes` | `10` | Unload the model after this many idle minutes |
| `answer_tokens` | `900` | Longest answer |

## Web page (`web`)

| Setting | Default | Meaning |
|---|---|---|
| `enabled` | `true` | Whether the page is on at start (the Turn off button changes this) |
| `port` | `7777` | The number in `http://localhost:7777` |

## Chat room (`voice`)

| Setting | Default | Meaning |
|---|---|---|
| `speech_on` | `cpu` | Where the Chat room turns your speech into text. `cpu` keeps the graphics card free for the AI model, which makes answers start sooner on a 4 GB card. `gpu` shares the speech model of the live notes; use it with a card of 8 GB or more |

## Visualizer (`visual`)

| Setting | Default | Meaning |
|---|---|---|
| `model_file` | empty | Picture model file in `models\image`. Empty = the ready-made one, or the one found there |
| `text_file` | empty | Text reader file in `models\image` |
| `vae_file` | empty | Decoder file in `models\image` |
| `extra_args` | `[]` | Extra options for the picture engine, for example `["--vae-tiling"]` |
| `edit_longest_side` | `1024` | The longer side, in pixels, at which the engine works when it changes a picture of yours |

## Telegram (`telegram`)

The bot key and the connected accounts are not here; they are in `data\telegram.json`.

| Setting | Default | Meaning |
|---|---|---|
| `picture_size` | `768 x 768` | Size of pictures made with `/img` |
| `steps` | `8` | Steps for pictures made through Telegram |
| `change` | `0.6` | How far a photo with a caption may change: 0.05 (hardly) to 1 (freely) |

## Reading voice (`tts`)

| Setting | Default | Meaning |
|---|---|---|
| `voice` | `af_heart` | Also `af_bella`, `am_michael`, `bf_emma`, `bm_george` |
| `hindi_voice` | `hf_alpha` | Also `hf_beta`, `hm_omega`, `hm_psi` |
| `speed` | `1.0` | `1.2` is faster |

## Other

| Setting | Default | Meaning |
|---|---|---|
| `hotkeys` | see below | `show_hide`, `notes`, `record`, `mark`, `library` |
| `notes_dir` | empty | Another folder for notes. Empty = the `notes` folder |
| `screen` | `fps 12`, `quality_crf 28` | Lower `quality_crf` = better picture, bigger file |
| `always_on_top` | `false` | Keep the window above other windows |

Default hotkeys: `Ctrl+Alt+N` show/hide, `Ctrl+Alt+T` notes, `Ctrl+Alt+R` record,
`Ctrl+Alt+M` mark, `Ctrl+Alt+L` library. They are written like `"<ctrl>+<alt>+n"`.
