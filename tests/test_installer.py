"""Tests for neoarch.backend.workers.strip_ansi and
   neoarch.backend.package.installer pure/mockable helpers."""
import os
import shutil

from unittest.mock import MagicMock

from tests.conftest import FakeCompletedProcess
from neoarch.backend.workers import strip_ansi
from neoarch.backend.package import installer as installer_module
from neoarch.backend.package.installer import (
    _process_pty_buf, _clean_pacman_cache, install_packages)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class Emitter:
    def __init__(self):
        self.calls = []

    def emit(self, *args):
        self.calls.append(args)


class WorkerStub:
    def __init__(self):
        self.output = Emitter()
        self.line_update = Emitter()


# ---------------------------------------------------------------------------
# strip_ansi
# ---------------------------------------------------------------------------

def test_strip_ansi_color_codes():
    assert strip_ansi("\033[31mhello\033[0m") == "hello"


def test_strip_ansi_osc():
    assert strip_ansi("\033]0;title\033\\") == ""


def test_strip_ansi_plain():
    assert strip_ansi("no ansi here") == "no ansi here"


def test_strip_ansi_empty():
    assert strip_ansi("") == ""


# ---------------------------------------------------------------------------
# _process_pty_buf
# ---------------------------------------------------------------------------

def test_process_single_line():
    parse_calls = []
    worker = WorkerStub()

    result = _process_pty_buf(
        "pkg done\n", parse_calls.append, worker
    )

    assert result == ""
    assert parse_calls == ["pkg done"]
    assert worker.output.calls == [("pkg done",)]
    assert worker.line_update.calls == []


def test_process_multiple_lines():
    parse_calls = []
    worker = WorkerStub()

    result = _process_pty_buf(
        "a\nb\n", parse_calls.append, worker
    )

    assert result == ""
    assert parse_calls == ["a", "b"]
    assert worker.output.calls == [("a",), ("b",)]


def test_process_skips_blank():
    parse_calls = []
    worker = WorkerStub()

    result = _process_pty_buf(
        "\n\n", parse_calls.append, worker
    )

    assert result == ""
    assert parse_calls == []
    assert worker.output.calls == []
    assert worker.line_update.calls == []


def test_process_progress_cr():
    parse_calls = []
    worker = WorkerStub()

    result = _process_pty_buf(
        "pre\r50%", parse_calls.append, worker, final=False
    )

    assert parse_calls == ["50%"]
    assert worker.line_update.calls == [("50%",)]
    assert worker.output.calls == []
    assert result == "50%"


def test_process_partial_line_not_final():
    parse_calls = []
    worker = WorkerStub()

    result = _process_pty_buf(
        "half", parse_calls.append, worker, final=False
    )

    assert result == "half"
    assert parse_calls == []
    assert worker.output.calls == []
    assert worker.line_update.calls == []


def test_process_partial_line_final():
    parse_calls = []
    worker = WorkerStub()

    result = _process_pty_buf(
        "half", parse_calls.append, worker, final=True
    )

    assert result == ""
    assert parse_calls == ["half"]
    assert worker.output.calls == [("half",)]
    assert worker.line_update.calls == []


def test_process_crlf_progress_with_ansi():
    parse_calls = []
    worker = WorkerStub()
    buf = "\033[31m50%\033[0m\r\033[32m60%\033[0m"

    _process_pty_buf(
        buf, parse_calls.append, worker, final=False
    )

    assert parse_calls == ["60%"]
    assert worker.line_update.calls == [("60%",)]


def test_process_cr_within_newline():
    parse_calls = []
    worker = WorkerStub()

    result = _process_pty_buf(
        "first\rsecond\n", parse_calls.append, worker
    )

    assert result == ""
    assert parse_calls == ["second"]
    assert worker.output.calls == [("second",)]


# ---------------------------------------------------------------------------
# _clean_pacman_cache
# ---------------------------------------------------------------------------

def test_clean_pacman_cache_calls_sudo_sc(monkeypatch):
    monkeypatch.setattr(
        "neoarch.backend.package.installer.get_askpass_env",
        lambda: {"SUDO_ASKPASS": "/usr/bin/askpass"},
    )
    recorded = []
    monkeypatch.setattr(
        "neoarch.backend.package.installer.subprocess.run",
        lambda cmd, **kw: recorded.append(cmd) or FakeCompletedProcess(),
    )

    _clean_pacman_cache(MagicMock())

    assert recorded == [
        [shutil.which("sudo") or "sudo", "-A", "pacman", "-Sc", "--noconfirm"]
    ]


# ---------------------------------------------------------------------------
# npm privilege escalation
# ---------------------------------------------------------------------------

def test_npm_eacces_does_not_retry_with_sudo(monkeypatch, tmp_path):
    """An EACCES failure must not trigger a silent sudo npm retry."""
    fake_npm = tmp_path / "npm"
    fake_npm.write_text(
        "#!/bin/sh\n"
        "echo 'npm ERR! code EACCES' 1>&2\n"
        "exit 1\n",
        encoding="utf-8",
    )
    fake_npm.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv(
        "PATH", str(tmp_path) + os.pathsep + os.environ.get("PATH", ""))
    monkeypatch.setattr(
        installer_module.sys_utils, "npm_user_mode_enabled", lambda: True)

    class SyncThread:
        def __init__(self, target, daemon=False):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(installer_module, "Thread", SyncThread)

    real_popen = installer_module.subprocess.Popen
    commands = []

    def _recording_popen(cmd, **kwargs):
        commands.append(cmd)
        return real_popen(cmd, **kwargs)

    monkeypatch.setattr(installer_module.subprocess, "Popen", _recording_popen)

    class App:
        def __init__(self):
            self.log_signal = Emitter()
            self.line_updates = []
            self.progress_update = Emitter()
            self.installation_progress = Emitter()
            self.show_message = Emitter()
            self.settings = {}

        def log_line_update(self, msg):
            self.line_updates.append(msg)

    app = App()
    install_packages(app, {"npm": ["tool"]})

    assert len(commands) == 1
    assert commands[0] == ["npm", "install", "-g", "tool"]
    logs = "".join(str(call) for call in app.log_signal.calls)
    assert "Retrying with system privileges" not in logs
    assert "no automatic sudo retry" in logs
    result = app._last_install_result
    assert result.category == "permission_denied"
    assert "did not retry with sudo" in result.message
    assert result.retryable is False


def test_clean_pacman_cache_suppresses_error(monkeypatch):
    monkeypatch.setattr(
        "neoarch.backend.package.installer.get_askpass_env",
        lambda: {},
    )

    def _raise(*a, **kw):
        raise RuntimeError("no sudo")

    monkeypatch.setattr(
        "neoarch.backend.package.installer.subprocess.run", _raise
    )

    _clean_pacman_cache(MagicMock())
