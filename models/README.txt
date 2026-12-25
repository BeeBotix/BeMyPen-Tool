BeMyPen - MODELS
================

Every AI model BeMyPen uses lives in this one folder:

  llm\      chat models (.gguf) for summaries, the tutor, the web chat and Teacher
            -> to add a model, copy its .gguf file into this folder
  speech\   the speech-to-text model (downloaded on first Start notes)
  voice\    the reading voice (downloaded on first Read aloud)
  engine\   the llama.cpp program that runs the chat models

These files are large (gigabytes). Git ignores everything in this folder except this file.
