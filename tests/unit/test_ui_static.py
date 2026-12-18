"""The interface stays a thin, offline layer (ADR-003): how it is started, and what its code
may not do."""

import re
from pathlib import Path

import pytest

from printlab.ui.launch import HOST, child_env, in_wsl, streamlit_args, url

UI = Path(__file__).resolve().parents[2] / "src" / "printlab" / "ui"
SOURCES = sorted(UI.rglob("*.py"))


def test_launch_flags_keep_everything_local_and_silent() -> None:
    args = streamlit_args(8600)
    assert args[1:4] == ["-m", "streamlit", "run"]
    for flag in (
        "--server.address=127.0.0.1",
        "--server.port=8600",
        "--server.headless=true",
        "--server.showEmailPrompt=false",
        "--browser.gatherUsageStats=false",
        "--browser.serverAddress=127.0.0.1",
        "--server.fileWatcherType=none",
        "--server.allowedHosts=127.0.0.1",
        "--server.allowedHosts=localhost",
    ):
        assert flag in args
    assert not any("0.0.0.0" in a for a in args)
    assert url(8600) == f"http://{HOST}:8600"


@pytest.mark.parametrize("port", [0, 80, 70000])
def test_launch_refuses_bad_ports(port: int) -> None:
    with pytest.raises(ValueError, match="porta"):
        streamlit_args(port)


def test_child_env(tmp_path: Path) -> None:
    env = child_env(tmp_path / "exp", {"PATH": "/bin"})
    assert env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] == "false"
    assert env["PRINTLAB_EXPERIMENTS"] == str((tmp_path / "exp").resolve())
    assert env["PATH"] == "/bin"
    assert "PRINTLAB_EXPERIMENTS" not in child_env(None, {})


def test_in_wsl_reads_the_kernel_release(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WSL_DISTRO_NAME", raising=False)
    release = tmp_path / "osrelease"
    release.write_text("6.18.33.2-microsoft-standard-WSL2\n")
    assert in_wsl(release)
    release.write_text("6.8.0-generic\n")
    assert not in_wsl(release)
    assert not in_wsl(tmp_path / "missing")


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.relative_to(UI).as_posix())
def test_interface_writes_no_files(path: Path) -> None:
    """Writing happens in the modules the CLI uses; the interface only calls them."""
    text = path.read_text(encoding="utf-8")
    for pattern in (
        r"\bopen\(",
        r"write_text",
        r"write_bytes",
        r"tifffile",
        r"write_tiff",
        r"\.mkdir\(",
    ):
        assert not re.search(pattern, text), f"{path.name}: {pattern}"


@pytest.mark.parametrize("path", SOURCES, ids=lambda p: p.relative_to(UI).as_posix())
def test_interface_loads_nothing_from_the_network(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"https?://(?!\{HOST\}|127\.0\.0\.1)", text), path.name
    assert ":material/" not in text, path.name
    assert "st.map" not in text, path.name
    assert "pydeck" not in text, path.name


def test_no_pages_folder_next_to_the_app() -> None:
    """A 'pages/' folder beside app.py switches Streamlit to its old multipage mode."""
    assert not (UI / "pages").exists()


def test_wait_until_listening() -> None:
    """``--open`` waits for the server before starting the browser."""
    import socket

    from printlab.ui.launch import wait_until_listening

    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        port = server.getsockname()[1]
        assert wait_until_listening(port, timeout_s=2)
    assert not wait_until_listening(port, timeout_s=0.3, poll_s=0.1)
