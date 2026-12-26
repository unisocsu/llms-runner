# LLMS Runner

A portable local Windows dashboard for running GGUF models with **llama.cpp**.

## Download a ready-to-run build

Open the [Releases page](https://github.com/unisocsu/llms-runner/releases) and download the latest `LLMS-Runner-Windows-x64.zip`.

The release includes:
- `LLMS-Runner.exe` — the desktop-local web dashboard launcher.
- `llama.cpp/llama-server.exe` and its required runtime DLLs — bundled, so a separate llama.cpp installation is not needed.
- The Hebrew web interface and required Python runtime dependencies.

**No language model is included.** Place your own `.gguf` files in `%USERPROFILE%\\AI-Models` (or choose another folder in Settings).

## Run

1. Extract the ZIP to a writable folder.
2. Double-click `LLMS-Runner.exe`.
3. Open http://127.0.0.1:8765 in your browser.
4. Select a local GGUF model and press Start. The bundled llama.cpp server is detected automatically.

The app binds to localhost only. The OpenAI-compatible model API is available at `http://127.0.0.1:8081/v1` by default.

## Build

GitHub Actions builds a Windows x64 portable package and publishes it as a GitHub Release whenever a commit is pushed to `main`. The workflow compiles llama.cpp from source and packages its server executable and runtime DLLs alongside the PyInstaller app.

## Features

- Recursively scans a local directory for GGUF files and also accepts a full file path.
- Shows CPU and available RAM.
- Configurable context length, CPU threads, GPU layers and server port.
- Conservative defaults for low-memory computers (2K context; CPU-only by default).
- Starts/stops the bundled `llama-server.exe`.
- Local chat UI using the OpenAI-compatible chat-completions endpoint.

## Model size

There is no hard-coded model-size limit. Whether a model fits depends on available RAM/VRAM, quantization, context/KV cache, model architecture and OS overhead. On an 8GB RAM computer, start with a small quantized model (often 1B–3B at Q4, depending on architecture) and a 2048-token context. Larger models may fail to load or cause Windows to run out of memory. The displayed estimate is a heuristic, not a guarantee.
