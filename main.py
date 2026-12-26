from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Optional

import httpx
import psutil
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT
CONFIG_PATH = APP_DIR / "config.json"
DEFAULTS = {
    "models_dir": str(Path.home() / "AI-Models"),
    "llama_server": "",
    "port": 8081,
}

def load_config():
    try:
        if CONFIG_PATH.exists():
            return {**DEFAULTS, **json.loads(CONFIG_PATH.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        pass
    return DEFAULTS.copy()

config = load_config()
server_process: Optional[subprocess.Popen] = None
process_lock = threading.Lock()

app = FastAPI(title="LLMS Runner", version="0.2.0")
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")


class Settings(BaseModel):
    models_dir: str
    llama_server: str = ""
    port: int = Field(default=8081, ge=1024, le=65535)


class LaunchRequest(BaseModel):
    model_path: str
    context: int = Field(default=2048, ge=256, le=1048576)
    threads: int = Field(default=0, ge=0, le=512)
    gpu_layers: int = Field(default=0, ge=0, le=999)
    port: int = Field(default=8081, ge=1024, le=65535)


def find_server() -> Optional[str]:
    configured = Path(config.get("llama_server", "")).expanduser()
    if configured.is_file():
        return str(configured.resolve())
    bundled = APP_DIR / "llama.cpp" / "llama-server.exe"
    if bundled.is_file():
        return str(bundled.resolve())
    return shutil.which("llama-server") or shutil.which("llama-server.exe")


def stop_server_process():
    global server_process
    with process_lock:
        proc = server_process
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        server_process = None


@app.on_event("shutdown")
def on_shutdown():
    stop_server_process()


@app.get("/")
def index():
    return FileResponse(str(ROOT / "static" / "index.html"))


@app.get("/api/config")
def get_config():
    return config


@app.post("/api/config")
def save_config(settings: Settings):
    global config
    folder = Path(settings.models_dir).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    config = settings.model_dump()
    CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return {"ok": True, "config": config}


@app.get("/api/system")
def system_info():
    mem = psutil.virtual_memory()
    return {
        "platform": platform.platform(),
        "cpu": platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", "Unknown CPU"),
        "physical_cores": psutil.cpu_count(logical=False) or 1,
        "logical_threads": psutil.cpu_count(logical=True) or 1,
        "ram_total_gb": round(mem.total / 1024**3, 2),
        "ram_available_gb": round(mem.available / 1024**3, 2),
        "ram_used_percent": mem.percent,
        "suggested_context": 2048 if mem.total <= 10 * 1024**3 else 4096,
    }


@app.get("/api/models")
def list_models():
    folder = Path(config["models_dir"]).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    models = []
    for file in folder.rglob("*.gguf"):
        try:
            if file.is_file():
                size = file.stat().st_size
                models.append({
                    "name": file.name,
                    "path": str(file.resolve()),
                    "size_gb": round(size / 1024**3, 2),
                })
        except OSError:
            continue
    models.sort(key=lambda item: item["name"].lower())
    return {"directory": str(folder.resolve()), "models": models}


@app.post("/api/analyze")
def analyze_model(payload: dict):
    model = Path(str(payload.get("model_path", ""))).expanduser()
    if not model.is_file() or model.suffix.lower() != ".gguf":
        raise HTTPException(400, "בחר קובץ GGUF קיים.")
    size_gb = model.stat().st_size / 1024**3
    available = psutil.virtual_memory().available / 1024**3
    # Heuristic only; context/KV cache and backend can materially change memory use.
    minimum = size_gb * 1.15 + 2.0
    recommended = size_gb * 1.30 + 3.0
    return {
        "name": model.name,
        "path": str(model.resolve()),
        "size_gb": round(size_gb, 2),
        "estimated_min_ram_gb": round(minimum, 1),
        "recommended_ram_gb": round(recommended, 1),
        "available_ram_gb": round(available, 1),
        "fits_estimate": available >= minimum,
        "warning": "הערכה גסה ושמרנית בלבד. במחשב עם 8GB RAM מומלץ להתחיל ב-Context 2048 ולבחור מודל GGUF קטן ומכומת. Context גדול, KV cache, ארכיטקטורה, מערכת ההפעלה ו-backend עלולים להגדיל משמעותית את הצריכה."
    }


@app.get("/api/runtime")
def runtime_status():
    alive = server_process is not None and server_process.poll() is None
    return {
        "running": alive,
        "pid": server_process.pid if alive else None,
        "port": config.get("port", 8081),
        "executable": find_server(),
    }


@app.post("/api/start")
def start_model(request: LaunchRequest):
    global server_process
    model = Path(request.model_path).expanduser()
    if not model.is_file() or model.suffix.lower() != ".gguf":
        raise HTTPException(400, "קובץ GGUF לא נמצא.")
    executable = find_server()
    if not executable:
        raise HTTPException(400, "לא נמצא llama-server.exe. הגדר את הנתיב המלא בהגדרות.")
    stop_server_process()
    threads = request.threads or (psutil.cpu_count(logical=False) or 4)
    command = [
        executable, "-m", str(model.resolve()),
        "--host", "127.0.0.1", "--port", str(request.port),
        "-c", str(request.context), "-t", str(threads),
        "-ngl", str(request.gpu_layers),
    ]
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        with process_lock:
            server_process = subprocess.Popen(
                command,
                cwd=str(Path(executable).resolve().parent),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
    except OSError as exc:
        raise HTTPException(500, f"לא ניתן להפעיל llama-server: {exc}")
    config["port"] = request.port
    CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return {"ok": True, "pid": server_process.pid, "api": f"http://127.0.0.1:{request.port}/v1"}


@app.post("/api/stop")
def stop_model():
    stop_server_process()
    return {"ok": True}


@app.get("/api/health")
async def model_health():
    status = runtime_status()
    if not status["running"]:
        return {"running": False, "ready": False}
    try:
        async with httpx.AsyncClient(timeout=2) as client:
            response = await client.get(f"http://127.0.0.1:{status['port']}/health")
        return {"running": True, "ready": response.status_code == 200}
    except httpx.HTTPError:
        return {"running": True, "ready": False}


@app.post("/api/chat")
async def chat(payload: dict):
    status = runtime_status()
    if not status["running"]:
        raise HTTPException(503, "אין מודל פעיל.")
    url = f"http://127.0.0.1:{status['port']}/v1/chat/completions"
    try:
        async with httpx.AsyncClient(timeout=None) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            return response.json()
    except httpx.ConnectError:
        raise HTTPException(503, "שרת המודל עדיין נטען או שאינו זמין.")
    except httpx.HTTPStatusError as exc:
        raise HTTPException(exc.response.status_code, exc.response.text)


if __name__ == "__main__":
    import webbrowser
    import uvicorn

    threading.Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8765")).start()
    uvicorn.run(app, host="127.0.0.1", port=8765, log_level="info")
