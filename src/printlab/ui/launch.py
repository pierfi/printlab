"""``printlab ui``: start the Streamlit interface on this machine only (ADR-003, R-13).

Every option that matters for privacy and safety is passed as a command-line flag, which beats
any ``config.toml`` of the user: listen on 127.0.0.1 only, no usage statistics, no e-mail prompt,
no external IP lookup, no file watcher.
"""

import os
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final

HOST: Final = "127.0.0.1"
DEFAULT_PORT: Final = 8501
APP: Final = Path(__file__).with_name("app.py")


def url(port: int) -> str:
    return f"http://{HOST}:{port}"


def streamlit_args(port: int = DEFAULT_PORT, app: Path = APP) -> list[str]:
    """The command that starts the interface (pure: tested without starting anything)."""
    if not 1024 <= port <= 65535:
        raise ValueError(f"porta non valida: {port} (usa un numero fra 1024 e 65535)")
    return [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app),
        f"--server.address={HOST}",
        f"--server.port={port}",
        "--server.headless=true",
        "--server.showEmailPrompt=false",
        "--server.fileWatcherType=none",
        "--server.runOnSave=false",
        # a list option takes one flag per value (a comma would be part of the name)
        f"--server.allowedHosts={HOST}",
        "--server.allowedHosts=localhost",
        "--browser.gatherUsageStats=false",
        f"--browser.serverAddress={HOST}",
        f"--browser.serverPort={port}",
        "--client.toolbarMode=viewer",
    ]


def child_env(experiments: Path | None, base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environment of the Streamlit process: the experiments folder travels as
    ``$PRINTLAB_EXPERIMENTS``, read by :func:`printlab.config.experiments_root`; usage statistics
    are also switched off through the environment, in case a flag is ever dropped."""
    from printlab.config import EXPERIMENTS_ENV

    env = dict(os.environ if base is None else base)
    env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
    if experiments is not None:
        env[EXPERIMENTS_ENV] = str(experiments.expanduser().resolve())
    return env


def in_wsl(osrelease: Path = Path("/proc/sys/kernel/osrelease")) -> bool:
    if os.environ.get("WSL_DISTRO_NAME"):
        return True
    try:
        return "microsoft" in osrelease.read_text().lower()
    except OSError:
        return False


def open_in_windows(address: str) -> bool:
    """Open the address in the default Windows browser from WSL (``explorer.exe``, whose exit
    code is 1 even when it works). Returns ``False`` outside WSL or without ``explorer.exe``."""
    if not in_wsl():
        return False
    try:
        subprocess.Popen(
            ["explorer.exe", address],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return False
    return True


def wait_until_listening(port: int, timeout_s: float = 60.0, poll_s: float = 0.25) -> bool:
    """``True`` once something accepts connections on ``127.0.0.1:port`` (Streamlit needs a few
    seconds to import its libraries), ``False`` after ``timeout_s``."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((HOST, port), timeout=poll_s):
                return True
        except OSError:
            time.sleep(poll_s)
    return False


def run(
    port: int = DEFAULT_PORT,
    experiments: Path | None = None,
    on_ready: Callable[[], None] | None = None,
) -> int:
    """Start Streamlit and wait; Ctrl+C stops it cleanly. ``on_ready`` (e.g. opening the
    browser) runs once the server listens. Returns the exit code."""
    proc = subprocess.Popen(streamlit_args(port), env=child_env(experiments))
    try:
        if on_ready is not None and wait_until_listening(port) and proc.poll() is None:
            on_ready()
        return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        try:
            return proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            return proc.wait()
