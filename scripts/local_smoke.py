"""Local Qwen integration or private development server. Never contacts a remote LLM."""

import os
import secrets
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

runtime = Path(".runtime")
server = runtime / "cpu" / ("llama-server.exe" if os.name == "nt" else "llama-server")
key = secrets.token_urlsafe(32)
serve = "--serve" in sys.argv
env = {
    **os.environ,
    "LLM_BASE_URL": "http://127.0.0.1:8188/v1",
    "LLM_ENABLED": "true",
    "LLM_MODEL": "qwen",
    "COMPACT_REPORT": "true",
    "LLM_API_KEY": key,
    "ALLOW_REMOTE_EMBEDDING": "false",
    "EMBEDDING_MODEL": "local-e5",
    "LANGSMITH_TRACING": "false",
    "LANGCHAIN_TRACING_V2": "false",
    "NO_PROXY": "localhost,127.0.0.1",
}
if not server.is_file() or not (runtime / "qwen.gguf").is_file():
    raise SystemExit("需要先准备本地模型和 CPU 运行时，见 README。")
with (runtime / "server.log").open("w") as log:
    proc = subprocess.Popen(
        [
            str(server),
            "-m",
            str(runtime / "qwen.gguf"),
            "-a",
            "qwen",
            "--host",
            "127.0.0.1",
            "--port",
            "8188",
            "-c",
            "8192",
            "-np",
            "1",
            "--reasoning",
            "off",
            "--no-webui",
            "--jinja",
            "-t",
            "4",
            "-n",
            "700",
        ],
        env={**os.environ, "LLAMA_API_KEY": key},
        stdout=log,
        stderr=log,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for _ in range(60):
            if proc.poll() is not None:
                raise RuntimeError("server stopped")
            try:
                with opener.open("http://127.0.0.1:8188/health", timeout=1) as r:
                    if r.status == 200:
                        break
            except OSError:
                time.sleep(1)
        else:
            raise TimeoutError("server start")
        args = (
            [
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                "8765",
                "--no-access-log",
            ]
            if serve
            else [
                "scripts/live_e2e.py"
                if "--e2e" in sys.argv
                else "scripts/verify_local.py"
            ]
        )
        subprocess.run(
            [sys.executable, *args], env=env, check=True, timeout=None if serve else 260
        )
    finally:
        proc.terminate()
        proc.wait(timeout=10)
