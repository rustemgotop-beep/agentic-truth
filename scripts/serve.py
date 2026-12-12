"""One private FastAPI worker and one public Next.js process in the same container."""
import os
import secrets
import signal
import subprocess
import sys
import time
from urllib.request import Request, urlopen


def main():
    if not os.getenv("WORKSPACE_USER") or not os.getenv("WORKSPACE_PASSWORD"):
        sys.exit("Set WORKSPACE_USER and WORKSPACE_PASSWORD before starting.")
    port = int(os.getenv("PORT", "3000"))
    api_port = 8000 if port != 8000 else 8001
    url = f"http://127.0.0.1:{api_port}"
    key = secrets.token_hex(32)
    api_env = {k: v for k, v in os.environ.items() if not k.startswith("WORKSPACE_")}
    api_env["AT_API_TOKEN"] = key
    web_env = {k: os.environ[k] for k in ("PATH", "HOME", "WORKSPACE_USER", "WORKSPACE_PASSWORD")}
    web_env.update(HOSTNAME="0.0.0.0", PORT=str(port), NODE_ENV="production",
                   BACKEND_TOKEN=key, BACKEND_URL=url, NEXT_TELEMETRY_DISABLED="1")
    processes = []

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        processes.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1",
             "--port", str(api_port), "--workers", "1", "--no-access-log"], env=api_env))
        check = Request(url + "/api/v1/health", headers={"Authorization": "Bearer " + key})
        for _ in range(120):
            if processes[0].poll() is not None:
                sys.exit("FastAPI stopped during startup")
            try:
                with urlopen(check, timeout=2) as response:
                    if response.status == 200:
                        break
            except OSError:
                pass
            time.sleep(0.5)
        else:
            sys.exit("FastAPI startup timed out")
        processes.append(subprocess.Popen(["node", "server.js"], cwd="frontend", env=web_env))
        while all(p.poll() is None for p in processes):
            time.sleep(0.5)
        sys.exit("A service exited unexpectedly")
    finally:
        for p in reversed(processes):
            if p.poll() is None:
                p.terminate()
        for p in processes:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()


if __name__ == "__main__":
    main()
