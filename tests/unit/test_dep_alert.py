"""Dependency-alert behavior: required deps always alert.

Optional components (flatpak, npm, docker, fwupd, pipx, ...) degrade
gracefully. They get an orange first-run notice, become neutral after the
user opens Diagnostics, and re-arm only when a new optional dep appears.
"""

import pytest

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from neoarch.frontend.mixins.views import _ViewsMixin


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _catalog(pacman=True, fwupdmgr=False, pipx=False):
    return [
        {"name": "pacman", "pkg": "pacman", "required": True,
         "feature": "core", "present": pacman},
        {"name": "fwupdmgr", "pkg": "fwupd", "required": False,
         "feature": "firmware", "present": fwupdmgr},
        {"name": "pipx", "pkg": "pipx", "required": False,
         "feature": "pipx apps", "present": pipx},
    ]


def _set_catalog(monkeypatch, **kw):
    monkeypatch.setattr(
        "neoarch.backend.sys_utils.get_dependency_catalog",
        lambda: _catalog(**kw))


class _NavBtn:
    def setToolTip(self, text):
        self.tip = text


class _AboutView:
    def __init__(self):
        self.required = []
        self.optional = []

    def set_dep_alert(self, required, optional=()):
        self.required = list(required)
        self.optional = list(optional)


class _Badge:
    def __init__(self):
        self.visible = False
        self.text = None
        self.stylesheet = ""

    def setText(self, text):
        self.text = text

    def setStyleSheet(self, css):
        self.stylesheet = css

    def adjustSize(self):
        self.adjust_count = getattr(self, "adjust_count", 0) + 1

    def setFixedSize(self, w, h):
        self.fixed_size = (w, h)

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False


class _Label:
    def __init__(self):
        self.pixmaps = []

    def setPixmap(self, pixmap):
        self.pixmaps.append(pixmap)


class _IconRecorder:
    def __init__(self):
        self.calls = []

    def __call__(self, path, size=18, tint=None):
        self.calls.append((path, size, tint))
        return QIcon()


def _make_app(seen=None):
    app = object.__new__(_ViewsMixin)
    app._about_icon_label = _Label()
    app.nav_buttons = {"about": _NavBtn()}
    app.about_view = _AboutView()
    app._about_dep_badge = _Badge()
    app.get_svg_icon = _IconRecorder()
    app.settings = {"optional_deps_seen": list(seen or [])}
    return app


def test_optional_missing_shows_green_icon_and_badge(monkeypatch):
    from neoarch.frontend.tokens import Colors

    _set_catalog(monkeypatch, pacman=True, fwupdmgr=False, pipx=False)
    app = _make_app()
    app._update_dep_alert(["fwupdmgr", "pipx"])
    assert app._dep_missing == []
    assert app._dep_optional_missing == ["fwupdmgr", "pipx"]
    assert app._about_dep_badge.visible is True
    assert app._about_dep_badge.text == "2"
    assert "background-color: " + str(Colors.GREEN) in app._about_dep_badge.stylesheet
    icon_call = app.get_svg_icon.calls[-1]
    assert icon_call[2] == Colors.GREEN
    assert app.nav_buttons["about"].tip == "About \u2014 optional components missing"
    assert app.about_view.required == []
    assert app.about_view.optional == ["fwupdmgr", "pipx"]

    path = str(icon_call[0]).replace("\\", "/")
    assert path.endswith("about.svg")


def test_seen_optional_missing_is_muted(monkeypatch):
    _set_catalog(monkeypatch, pacman=True, fwupdmgr=False, pipx=False)
    app = _make_app(seen=["fwupdmgr", "pipx"])
    app._update_dep_alert(["fwupdmgr", "pipx"])
    assert app._dep_missing == []
    assert app._dep_optional_missing == ["fwupdmgr", "pipx"]
    assert app._dep_optional_outstanding == []
    assert app._about_dep_badge.visible is False
    assert app.get_svg_icon.calls[-1][2] is None
    assert app.nav_buttons["about"].tip == "About"
    assert app.about_view.required == []
    assert app.about_view.optional == []


def test_new_optional_missing_rearms_notice(monkeypatch):
    from neoarch.frontend.tokens import Colors

    _set_catalog(monkeypatch, pacman=True, fwupdmgr=False, pipx=False)
    app = _make_app(seen=["fwupdmgr"])
    app._update_dep_alert(["fwupdmgr", "pipx"])
    assert app._dep_optional_outstanding == ["pipx"]
    assert app._about_dep_badge.visible is True
    assert app._about_dep_badge.text == "1"
    assert app.get_svg_icon.calls[-1][2] == Colors.GREEN
    assert app.nav_buttons["about"].tip == "About \u2014 optional components missing"
    assert app.about_view.optional == ["pipx"]


def test_acknowledge_optional_deps_persists(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "neoarch.frontend.mixins.views.save_settings",
        lambda settings, log=None: calls.append(dict(settings)),
        raising=False)
    app = _make_app(seen=["fwupdmgr"])

    def save():
        calls.append(dict(app.settings))

    app.save_settings = save
    app._acknowledge_optional_deps(["pipx"])
    assert app.settings["optional_deps_seen"] == ["fwupdmgr", "pipx"]
    assert calls

    app._acknowledge_optional_deps(["pipx"])
    assert len(calls) == 1


def test_required_missing_alerts(monkeypatch):
    from neoarch.frontend.tokens import Colors

    _set_catalog(monkeypatch, pacman=False, fwupdmgr=False)
    app = _make_app()
    app._update_dep_alert(["pacman", "fwupdmgr"])
    assert app._dep_missing == ["pacman"]
    assert app._dep_optional_missing == ["fwupdmgr"]
    assert app._about_dep_badge.visible is True
    assert app._about_dep_badge.text == "1"
    assert "background-color: " + str(Colors.RED) in app._about_dep_badge.stylesheet
    assert app.get_svg_icon.calls[-1][2] == Colors.RED
    assert app.about_view.required == ["pacman"]
    assert app.about_view.optional == ["fwupdmgr"]


def test_required_plus_optional_alerts_only_required(monkeypatch):
    _set_catalog(monkeypatch, pacman=False, pipx=False)
    app = _make_app()
    app._update_dep_alert(["pipx", "pacman", "fwupdmgr"])
    assert app._dep_missing == ["pacman"]
    assert app._dep_optional_missing == ["pipx", "fwupdmgr"]
    assert app._about_dep_badge.text == "1"


def test_no_missing_no_alert(monkeypatch):
    _set_catalog(monkeypatch, pacman=True)
    app = _make_app()
    app._update_dep_alert([])
    assert app._dep_missing == []
    assert app._dep_optional_missing == []
    assert app._about_dep_badge.visible is False
    assert app.get_svg_icon.calls[-1][2] is None


def test_catalog_failure_falls_back_to_all_missing(monkeypatch):
    from neoarch.frontend.tokens import Colors

    def boom():
        raise RuntimeError("catalog unavailable")

    monkeypatch.setattr("neoarch.backend.sys_utils.get_dependency_catalog", boom)
    app = _make_app()
    app._update_dep_alert(["fwupdmgr", "pipx"])
    assert app._dep_missing == ["fwupdmgr", "pipx"]
    assert app._dep_optional_missing == []
    assert app._about_dep_badge.visible is True
    assert app.get_svg_icon.calls[-1][2] == Colors.RED


def test_pipx_and_fwupd_are_optional_in_catalog():
    from neoarch.backend.sys_utils import get_dependency_catalog
    catalog = {d["name"]: d for d in get_dependency_catalog()}
    assert catalog["pipx"]["required"] is False
    assert catalog["fwupdmgr"]["required"] is False
    assert catalog["npm"]["required"] is False


def test_pipx_resolves_to_real_pacman_package():
    # `pacman -Ss pipx` ships python-pipx; installing a literal `pipx`
    # target-not-found fails silently while still claiming "Setup finished".
    from neoarch.backend.sys_utils import resolve_pkg_names
    assert resolve_pkg_names(["pipx"]) == ["python-pipx"]


def test_diagnostics_first_visit_warns_then_mutes(monkeypatch, qapp):
    from PyQt6.QtWidgets import QLabel
    from neoarch.frontend.tokens import Colors, Fonts
    from neoarch.frontend.components.about_tab import _DiagnosticsTab

    class _DiagApp:
        def __init__(self):
            self.settings = {"optional_deps_seen": []}
            self.alerts = []

        def _acknowledge_optional_deps(self, names):
            seen = set(self.settings["optional_deps_seen"])
            self.settings["optional_deps_seen"] = sorted(seen | set(names))

        def _update_dep_alert(self, missing):
            self.alerts.append(list(missing))

    _set_catalog(monkeypatch, pacman=True, fwupdmgr=False, pipx=False)
    app = _DiagApp()
    tab = _DiagnosticsTab(main_app=app)

    tab._refresh_deps()
    assert app.settings["optional_deps_seen"] == ["fwupdmgr", "pipx"]
    assert "optional component(s) missing" in tab._dep_summary.text()
    assert str(Colors.ORANGE) in tab._dep_summary.styleSheet()
    assert app.alerts

    tab._refresh_deps()
    assert tab._dep_summary.text() == "2 optional integration(s) not installed"
    assert str(Colors.TEXT_3) in tab._dep_summary.styleSheet()
    labels = [w.text() for w in tab.findChildren(QLabel)]
    assert "\u2022 not installed" in labels


def _tiered_catalog(pacman=True, checkupdates=False, snapshots=False):
    return [
        {"name": "pacman", "pkg": "pacman", "required": True, "tier": 0,
         "feature": "core", "present": pacman, "probes": ["pacman"]},
        {"name": "pacman-contrib", "pkg": "pacman-contrib", "required": False,
         "tier": 1, "feature": "fresh updates",
         "present": checkupdates, "probes": ["checkupdates"]},
        {"name": "timeshift", "pkg": "timeshift", "required": False, "tier": 3,
         "feature": "snapshots", "present": snapshots, "probes": ["timeshift"]},
    ]


def test_recommended_missing_alerts_even_after_seen(monkeypatch):
    from neoarch.frontend.tokens import Colors

    monkeypatch.setattr(
        "neoarch.backend.sys_utils.get_dependency_catalog",
        lambda: _tiered_catalog(checkupdates=False))
    app = _make_app(seen=["pacman-contrib", "timeshift"])
    app._update_dep_alert(["pacman-contrib", "timeshift"])
    # Recommended is not muted by optional_deps_seen.
    assert app._dep_missing == ["pacman-contrib"]
    assert app._dep_optional_missing == []
    assert app._about_dep_badge.visible is True
    assert app.get_svg_icon.calls[-1][2] == Colors.RED
    assert app.about_view.required == ["pacman-contrib"]


def test_advanced_missing_never_alerts(monkeypatch):
    monkeypatch.setattr(
        "neoarch.backend.sys_utils.get_dependency_catalog",
        lambda: _tiered_catalog(snapshots=False))
    app = _make_app()
    app._update_dep_alert(["timeshift"])
    assert app._dep_missing == []
    assert app._dep_optional_missing == []
    assert app._about_dep_badge.visible is False


def test_catalog_marks_checkupdates_recommended():
    from neoarch.backend.sys_utils import (
        dependency_tier, get_dependency_catalog)
    catalog = {d["name"]: d for d in get_dependency_catalog()}
    dep = catalog["pacman-contrib"]
    assert dependency_tier(dep) == 1
    assert dep["pkg"] == "pacman-contrib"
    assert dep["probes"] == ["checkupdates"]
    assert dependency_tier(catalog["fakeroot"]) == 1
    # Snapshot/toolchain extras must stay out of the nagging tiers.
    assert dependency_tier(catalog["timeshift"]) == 3
    assert dependency_tier(catalog["cargo"]) == 3


def test_missing_helpers_split_by_tier(monkeypatch):
    from neoarch.backend import sys_utils

    monkeypatch.setattr(
        sys_utils, "get_dependency_catalog",
        lambda: _tiered_catalog(pacman=False, checkupdates=False,
                                snapshots=False))
    assert sys_utils.get_missing_required() == ["pacman"]
    assert sys_utils.get_missing_recommended() == ["pacman-contrib"]
    assert sys_utils.get_missing_optional() == []
    assert sys_utils.get_missing_critical() == ["pacman", "pacman-contrib"]


def test_alert_nav_button_dot_states(qapp):
    from neoarch.frontend.tokens import Colors
    from neoarch.frontend.components.about_tab import _AlertNavButton

    btn = _AlertNavButton("Diagnostics")
    assert btn._dot.isHidden()

    btn.set_alert("error")
    assert not btn._dot.isHidden()
    assert str(Colors.RED) in btn._dot.styleSheet()

    btn.set_alert("warn")
    assert not btn._dot.isHidden()
    assert str(Colors.GREEN) in btn._dot.styleSheet()

    btn.set_alert(None)
    assert btn._dot.isHidden()

    btn.set_alert(True)
    assert not btn._dot.isHidden()
    assert str(Colors.RED) in btn._dot.styleSheet()