from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

VERIFIER_DIR = Path(__file__).resolve().parent
REPO_ROOT = VERIFIER_DIR.parents[1]
WORKTREE = Path(os.environ.get("FIXLOOP_WORKTREE", str(REPO_ROOT))).resolve()


def free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as playwright:
        launched = playwright.chromium.launch(channel="msedge", headless=True)
        yield launched
        launched.close()


@pytest.fixture
def base_url(tmp_path):
    port = free_port()
    database = tmp_path / "e2e.db"
    env = os.environ.copy()
    env["FIXLOOP_DATABASE_URL"] = "sqlite:///" + database.as_posix()
    env["FIXLOOP_SEED"] = "1"
    env["FIXLOOP_NOW"] = "2026-12-21T06:00:00Z"
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    log_path = tmp_path / "uvicorn.log"
    log_file = open(log_path, "w", encoding="utf-8")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "fixloop.main:create_app",
            "--factory",
            "--app-dir",
            str(WORKTREE / "workspace" / "backend"),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=str(WORKTREE / "workspace"),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 40
    ready = False
    try:
        while time.time() < deadline:
            if process.poll() is not None:
                break
            try:
                with urllib.request.urlopen(url + "/api/health", timeout=2) as response:
                    if response.status == 200:
                        ready = True
                        break
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                time.sleep(0.3)
        if not ready:
            log_file.flush()
            details = log_path.read_text(encoding="utf-8", errors="replace")
            raise RuntimeError(f"候选应用未能在 {url} 启动：\n{details}")
        yield url
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        log_file.close()


@pytest.fixture
def page(browser):
    context = browser.new_context(
        viewport={"width": 1440, "height": 900}, locale="zh-CN"
    )
    tab = context.new_page()
    errors = []
    tab.on("pageerror", lambda error: errors.append(str(error)))
    tab._errors = errors  # type: ignore[attr-defined]
    yield tab
    context.close()
