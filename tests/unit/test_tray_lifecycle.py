"""Tests for tray lifecycle, close-to-tray, and --minimized startup."""

import subprocess
from types import SimpleNamespace

import pytest
from PyQt6.QtWidgets import QApplication

from neoarch.backend.services.settings import DEFAULT_SETTINGS
from neoarch.frontend.components.tray_icon import TrayIcon
from neoarch.frontend.main_window import ArchPkgManagerUniGetUI
from neoarch.main import _parse_args
from neoarch.resources.paths import APP_ICON


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class _FakeTray:
    def __init__(self):
        self.visible = True
        self.hidden = 0
        self.messages = []

    def isVisible(self):
        return self.visible

    def hide(self):
        self.hidden += 1

    def showMessage(self, title, message, icon, timeout):
        self.messages.append((title, message, icon, timeout))


def test_cli_parses_minimized_flags():
    assert _parse_args([]) == (False, None)
    assert _parse_args(["--minimized"]) == (True, None)
    assert _parse_args(["--tray"]) == (True, None)
    assert _parse_args(["--bogus"])[1].startswith("Unknown option")


def test_tray_lifecycle_defaults_are_opt_in():
    assert DEFAULT_SETTINGS["start_minimized"] is False
    assert DEFAULT_SETTINGS["close_to_tray"] is False


def test_close_to_tray_requires_setting_and_visible_tray():
    fake = SimpleNamespace(settings={"close_to_tray": True}, tray_icon=_FakeTray())
    fake.tray_is_active = lambda: ArchPkgManagerUniGetUI.tray_is_active(fake)
    assert ArchPkgManagerUniGetUI.close_to_tray_active(fake) is True

    fake.settings["close_to_tray"] = False
    assert ArchPkgManagerUniGetUI.close_to_tray_active(fake) is False

    fake.settings["close_to_tray"] = True
    fake.tray_icon.visible = False
    assert ArchPkgManagerUniGetUI.close_to_tray_active(fake) is False


def test_tray_notice_is_shown_once_with_custom_icon(qapp, monkeypatch):
    from PyQt6.QtGui import QIcon

    monkeypatch.setattr("shutil.which", lambda name: None)
    fake = SimpleNamespace(
        _tray_notice_shown=False, tray_icon=_FakeTray(),
        tray_is_active=lambda: True)

    ArchPkgManagerUniGetUI.show_tray_notice(fake)
    ArchPkgManagerUniGetUI.show_tray_notice(fake)

    assert len(fake.tray_icon.messages) == 1
    title, _text, icon, timeout = fake.tray_icon.messages[0]
    assert title == "NeoArch is running"
    assert isinstance(icon, QIcon)  # custom logo, not a generic MessageIcon
    assert timeout == 4000


def test_tray_notice_uses_logo_for_desktop_notification(monkeypatch):
    from neoarch.frontend.icon_registry import notification_icon_path

    calls = []

    def _run(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/notify-send")
    monkeypatch.setattr("subprocess.run", _run)

    fake = SimpleNamespace(
        _tray_notice_shown=False, tray_icon=_FakeTray(),
        tray_is_active=lambda: True)

    ArchPkgManagerUniGetUI.show_tray_notice(fake)

    assert len(calls) == 1
    cmd = calls[0]
    assert cmd[:4] == ["notify-send", "-a", "NeoArch", "-i"]
    assert cmd[4] == notification_icon_path()
    assert cmd[5] == "NeoArch is running"
    assert not fake.tray_icon.messages  # the logo-bearing desktop notice won


def test_tray_notice_falls_back_to_qt_icon_when_daemon_missing(qapp, monkeypatch):
    from PyQt6.QtGui import QIcon

    def _run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "no daemon")

    monkeypatch.setattr("shutil.which", lambda name: "/usr/bin/notify-send")
    monkeypatch.setattr("subprocess.run", _run)

    fake = SimpleNamespace(
        _tray_notice_shown=False, tray_icon=_FakeTray(),
        tray_is_active=lambda: True)

    ArchPkgManagerUniGetUI.show_tray_notice(fake)

    assert len(fake.tray_icon.messages) == 1
    assert isinstance(fake.tray_icon.messages[0][2], QIcon)


def test_minimize_shows_tray_notice():
    shown = []

    fake = SimpleNamespace(tray_is_active=lambda: True,
                           show_tray_notice=lambda: shown.append(True))
    ArchPkgManagerUniGetUI._on_window_minimized(fake)
    assert shown == [True]

    fake.tray_is_active = lambda: False
    ArchPkgManagerUniGetUI._on_window_minimized(fake)
    assert shown == [True]


def test_request_quit_bypasses_close_to_tray(monkeypatch):
    fake = SimpleNamespace(
        _force_quit=False, tray_icon=_FakeTray(), closed=False)

    def _close():
        fake.closed = True

    class _FakeApplication:
        def __init__(self):
            self.quit_calls = 0

        def quit(self):
            self.quit_calls += 1

    instance = _FakeApplication()
    monkeypatch.setattr(
        QApplication, "instance", staticmethod(lambda: instance))

    fake.close = _close
    ArchPkgManagerUniGetUI.request_quit(fake)

    assert fake._force_quit is True
    assert fake.tray_icon.hidden == 1
    assert fake.closed is True
    # Closing an already-hidden window does not trigger lastWindowClosed, so
    # request_quit must terminate the event loop explicitly.
    assert instance.quit_calls == 1


def test_single_instance_guard_allows_only_one_server(qapp, monkeypatch):
    import uuid

    from PyQt6.QtNetwork import QLocalServer

    from neoarch import main as main_module

    name = f"neoarch-test-{uuid.uuid4().hex}"
    monkeypatch.setattr(main_module, "_INSTANCE_SERVER_NAME", name)

    server = main_module._start_instance_server()
    assert server is not None
    try:
        assert main_module._notify_running_instance() is True
        assert main_module._start_instance_server() is None
    finally:
        server.close()
        QLocalServer.removeServer(name)


def test_second_launch_activates_the_existing_window(qapp, monkeypatch):
    import uuid

    from PyQt6.QtNetwork import QLocalServer

    from neoarch import main as main_module

    name = f"neoarch-test-{uuid.uuid4().hex}"
    monkeypatch.setattr(main_module, "_INSTANCE_SERVER_NAME", name)

    class _FakeWindow:
        def __init__(self):
            self.calls = []

        def showNormal(self):
            self.calls.append("showNormal")

        def raise_(self):
            self.calls.append("raise")

        def activateWindow(self):
            self.calls.append("activate")

    server = main_module._start_instance_server()
    assert server is not None
    window = _FakeWindow()
    try:
        main_module._bind_instance_server(server, window)
        assert main_module._notify_running_instance() is True
        for _ in range(100):
            qapp.processEvents()
        assert window.calls == ["showNormal", "raise", "activate"]
    finally:
        server.close()
        QLocalServer.removeServer(name)


def test_tray_quit_uses_window_request_quit(qapp):
    class _App:
        def __init__(self):
            self.requested = 0

        def request_quit(self):
            self.requested += 1

    app = _App()
    tray = TrayIcon(app, APP_ICON)
    tray.quit_app()
    assert app.requested == 1
    tray.deleteLater()
