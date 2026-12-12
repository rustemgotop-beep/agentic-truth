"""Start the development servers together on loopback. Keep the model key in Python."""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def main():
    os.chdir(ROOT)
    for port in (3000, 8000):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                sys.exit(f"Порт {port} занят. Остановите предыдущий запуск.")
    token = os.environ.get("AT_API_TOKEN", dotenv_values(".env").get("AT_API_TOKEN")) or ""
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("AT_", "GIGACHAT_", "TAVILY_", "LANGSMITH_", "LANGCHAIN_"))}
    env.update(BACKEND_URL="http://127.0.0.1:8000", BACKEND_TOKEN=token, PORT="3000")
    children = []

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        children.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1",
             "--port", "8000", "--workers", "1"], start_new_session=True))
        check = Request(env["BACKEND_URL"] + "/api/v1/health",
                        headers={"Authorization": "Bearer " + token} if token else {})
        for _ in range(120):
            if children[0].poll() is not None:
                sys.exit("Не удалось запустить API.")
            try:
                with urlopen(check, timeout=2):
                    break
            except OSError:
                time.sleep(.5)
        else:
            sys.exit("API не ответил при запуске.")
        children.append(subprocess.Popen(
            ["node", "node_modules/next/dist/bin/next", "dev", "--hostname", "127.0.0.1",
             "--port", "3000"], cwd=ROOT / "frontend", env=env, start_new_session=True))
        print("Тетрадь — http://127.0.0.1:3000 · Остановка обоих процессов — Ctrl+C", flush=True)
        while all(child.poll() is None for child in children):
            time.sleep(.4)
        sys.exit("Один из процессов остановлен.")
    finally:
        for child in children:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        for child in children:
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


if __name__ == "__main__":
    main()
