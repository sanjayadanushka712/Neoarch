"""Tests for guarded npm privilege escalation."""

from types import SimpleNamespace

from neoarch.backend.package import npm_privilege


class Log:
    def __init__(self):
        self.lines = []

    def __call__(self, message):
        self.lines.append(message)


def test_permission_hint_points_at_user_mode_without_offering_sudo():
    hint = npm_privilege.npm_permission_hint()
    assert "Use npm user mode" in hint
    assert "~/.npm-global" in hint
    assert "did not retry with sudo" in hint


def test_escalation_denied_when_no_ui_confirmation_available():
    log = Log()
    app = SimpleNamespace(log=log)

    assert npm_privilege.confirm_npm_system_escalation(
        app, "update", ["tool"]) is False
    assert any("no UI confirmation" in line for line in log.lines)


def test_escalation_uses_confirmation_dialog(monkeypatch):
    seen = {}

    def _confirm(parent, title, message, danger=False):
        seen.update(parent=parent, title=title, message=message, danger=danger)
        return True

    monkeypatch.setattr(
        "neoarch.frontend.components.dark_dialogs.dark_confirm", _confirm)
    app = SimpleNamespace(log=Log(), ui_call=object())

    assert npm_privilege.confirm_npm_system_escalation(
        app, "uninstall", ["tool"]) is True
    assert seen["parent"] is app
    assert "tool" in seen["message"]
    assert "root" in seen["message"]
    assert seen["danger"] is True


def test_manual_command_logged_for_skipped_package():
    log = Log()
    app = SimpleNamespace(log=log)

    npm_privilege.log_npm_manual_command(app, "update", ["a", "b"])

    assert any("sudo npm update -g a b" in line for line in log.lines)
