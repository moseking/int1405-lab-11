"""Run and stop a real Uvicorn process on a kernel-assigned loopback port."""

import asyncio
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile
import time

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
SERVER_PID = re.compile(r"Started server process \[(\d+)\]")
URL = re.compile(r"Uvicorn running on (http://127\.0\.0\.1:\d+)")


async def serve_until_stopped(stop_file):
    config = uvicorn.Config("app.main:app", host="127.0.0.1", port=0, use_colors=False)
    server = uvicorn.Server(config)

    async def watch():
        while not stop_file.exists():
            await asyncio.sleep(0.05)
        server.should_exit = True

    watcher = asyncio.create_task(watch())
    try:
        await server.serve()
    finally:
        watcher.cancel()


class LiveServer:
    def __init__(self, database, secret, log):
        self.database = database
        self.secret = secret
        self.log = Path(log)
        self.process = None

    def __enter__(self):
        self.control = tempfile.TemporaryDirectory(prefix="lab11-control-")
        self.stop_file = Path(self.control.name) / "stop"
        env = {**os.environ, "LAB11_JWT_SECRET": self.secret, "LAB11_DB_PATH": str(self.database)}
        try:
            with self.log.open("wb") as stream:
                self.process = subprocess.Popen(
                    [sys.executable, "-B", "-m", "tools.live", str(self.stop_file)],
                    cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline and self.process.poll() is None:
                output = self.log.read_text(encoding="utf-8", errors="replace")
                match = URL.search(output)
                server_pid = SERVER_PID.search(output)
                if match and server_pid:
                    self.url = match[1]
                    self.pid = int(server_pid[1])
                    return self
                time.sleep(0.04)
            raise RuntimeError(f"Server did not start:\n{self.log.read_text(encoding='utf-8', errors='replace')}")
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *_error):
        try:
            if self.process is not None and self.process.poll() is None:
                self.stop_file.touch()
                try:
                    # Wait for the actual server through the launcher used by Windows venvs.
                    self.process.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    if os.name == "nt":
                        subprocess.run(["taskkill.exe", "/PID", str(self.process.pid), "/T", "/F"],
                                       creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True, timeout=5)
                    if self.process.poll() is None:
                        self.process.kill()
                    self.process.wait(timeout=5)
        finally:
            self.control.cleanup()


if __name__ == "__main__":
    asyncio.run(serve_until_stopped(Path(sys.argv[1])))

