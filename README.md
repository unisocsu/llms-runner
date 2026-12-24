# LLMS Runner

A local Windows dashboard for selecting and running local GGUF models with **llama.cpp**.

## Requirements
- Windows 10/11
- Python 3.10+
- A llama.cpp build containing `llama-server.exe`
- Local `.gguf` model files

## Run
1. Download a suitable llama.cpp build from https://github.com/ggml-org/llama.cpp/releases
2. Double-click `run.bat`
3. Open http://127.0.0.1:8765
4. In Settings, enter the full path to `llama-server.exe` and your GGUF library directory.
5. Select a model, inspect the rough memory estimate, and start it.

## Features
- Recursively scans a local directory for GGUF files
- Also accepts a full path to a GGUF outside the library
- Shows CPU and available RAM
- Configurable context length, CPU threads, GPU layers and server port
- Starts/stops llama.cpp's `llama-server`
- Local chat UI using the OpenAI-compatible chat-completions endpoint
- Local API base URL: `http://127.0.0.1:8081/v1` by default

## Model size
There is no hard-coded model-size limit. Any GGUF accepted by the installed llama.cpp build can be selected. Whether it fits depends on available RAM/VRAM, quantization, context/KV cache, model architecture and OS overhead. The displayed estimate is only a rough heuristic, not a guarantee.

The dashboard and model server bind to localhost (127.0.0.1) only.
