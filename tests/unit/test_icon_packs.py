"""Tests for user-selectable icon packs and pack resolution."""

import json

import pytest
from PyQt6.QtWidgets import QApplication

from neoarch.frontend import icon_packs
from neoarch.frontend.icon_registry import icon_path, render_pixmap
from neoarch.frontend.themes import _normalise
from neoarch.resources.paths import ICONS_DIR


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture(autouse=True)
def restore_builtin_pack():
    yield
    icon_packs.set_icon_pack(icon_packs.BUILTIN_PACK_ID)
    icon_packs.reload_icon_packs()


def _write_pack(root, pack_id, name=None, icons=None):
    pack_dir = root / pack_id
    pack_dir.mkdir(parents=True)
    (pack_dir / "iconpack.json").write_text(json.dumps({
        "id": pack_id,
        "name": name or pack_id.title(),
        "license": "MIT",
        "tint": "theme",
    }), encoding="utf-8")
    for rel, body in (icons or {}).items():
        target = pack_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
    return pack_dir


def test_bundled_pack_is_always_available():
    packs = icon_packs.available_icon_packs()
    assert icon_packs.BUILTIN_PACK_ID in packs
    assert packs[icon_packs.BUILTIN_PACK_ID]["builtin"] is True


def test_lucide_pack_ships_with_the_app():
    pack = icon_packs.get_icon_pack("lucide")
    assert pack is not None
    assert pack["license"] == "ISC"
    assert (pack["dir"] / "ui" / "search.svg").is_file()
    assert (pack["dir"] / "LICENSE").is_file()


def test_bootstrap_pack_ships_with_the_app():
    pack = icon_packs.get_icon_pack("bootstrap")
    assert pack is not None
    assert pack["license"] == "MIT"
    assert (pack["dir"] / "ui" / "search.svg").is_file()
    assert (pack["dir"] / "LICENSE").is_file()


def test_switching_packs_changes_resolved_paths(qapp):
    icon_packs.set_icon_pack("lucide")
    assert "iconpacks/lucide" in icon_path("discover")
    assert not render_pixmap("discover", 16, "#FFFFFF").isNull()

    icon_packs.set_icon_pack(icon_packs.BUILTIN_PACK_ID)
    assert "iconpacks" not in icon_path("discover")


def test_pack_icons_get_a_default_theme_tint(qapp):
    from PyQt6.QtGui import QColor, QImage

    from neoarch.frontend.tokens import icon_tint

    icon_packs.set_icon_pack("lucide")
    pixmap = render_pixmap("ui/search", 32)
    assert not pixmap.isNull()

    image = pixmap.toImage().convertToFormat(QImage.Format.Format_ARGB32)
    opaque = [
        image.pixelColor(x, y)
        for x in range(image.width())
        for y in range(image.height())
        if image.pixelColor(x, y).alpha()
    ]
    assert opaque
    expected = QColor(icon_tint())
    assert any(color.rgb() == expected.rgb() for color in opaque)


def test_switching_packs_invalidates_rendered_pixmaps(
        tmp_path, monkeypatch, qapp):
    pack_dir = _write_pack(tmp_path, "demo", icons={
        "ui/search.svg": (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            '<rect width="24" height="24" fill="currentColor"/></svg>'),
    })
    monkeypatch.setattr(icon_packs, "PACKS", {
        "demo": {
            "id": "demo", "name": "Demo", "dir": pack_dir,
            "builtin": False, "tint": "theme",
        },
    })

    first = render_pixmap("ui/search", 24, "#FFFFFF")
    icon_packs.set_icon_pack("demo")
    second = render_pixmap("ui/search", 24, "#FFFFFF")

    assert icon_path("ui/search").startswith(str(pack_dir))
    assert second.cacheKey() != first.cacheKey()


def test_reload_clears_rendered_cache(tmp_path, monkeypatch, qapp):
    pack_dir = _write_pack(tmp_path, "demo", icons={
        "ui/search.svg": (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
            '<rect width="24" height="24" fill="currentColor"/></svg>'),
    })
    monkeypatch.setattr(icon_packs, "PACKS", {
        "demo": {
            "id": "demo", "name": "Demo", "dir": pack_dir,
            "builtin": False, "tint": "theme",
        },
    })
    icon_packs.set_icon_pack("demo")

    first = render_pixmap("ui/search", 24, "#FFFFFF")
    (pack_dir / "ui" / "search.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        '<circle cx="12" cy="12" r="10" fill="currentColor"/></svg>',
        encoding="utf-8")
    icon_packs.reload_icon_packs([tmp_path])
    second = render_pixmap("ui/search", 24, "#FFFFFF")

    assert icon_packs.active_icon_pack_id() == "demo"
    assert second.cacheKey() != first.cacheKey()


def test_reload_falls_back_when_active_pack_disappears(tmp_path, monkeypatch):
    pack_dir = _write_pack(tmp_path, "demo")
    monkeypatch.setattr(icon_packs, "PACKS", {
        "demo": {
            "id": "demo", "name": "Demo", "dir": pack_dir,
            "builtin": False, "tint": "theme",
        },
    })
    icon_packs.set_icon_pack("demo")
    assert icon_packs.active_icon_pack_id() == "demo"

    icon_packs.reload_icon_packs([tmp_path / "empty"])

    assert icon_packs.active_icon_pack_id() == icon_packs.BUILTIN_PACK_ID


def test_missing_pack_icon_falls_back_to_bundled(qapp):
    icon_packs.set_icon_pack("lucide")
    # Brand PNGs are intentionally not part of the Lucide pack.
    assert icon_path("app/icon").endswith("assets/icons/app/icon.png")
    # An unlisted relative path also falls back.
    assert icon_path("ui/does-not-exist.svg").endswith(
        "assets/icons/ui/does-not-exist.svg")


def test_pack_discovery_uses_later_directories(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    _write_pack(first, "demo", name="First")
    _write_pack(second, "demo", name="Second")

    packs = icon_packs.load_icon_packs([first, second])

    assert packs["demo"]["name"] == "Second"


def test_invalid_manifests_are_ignored(tmp_path):
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "iconpack.json").write_text("{ not json", encoding="utf-8")
    bad_id = tmp_path / "bad-id"
    bad_id.mkdir()
    (bad_id / "iconpack.json").write_text(
        json.dumps({"id": "../escape"}), encoding="utf-8")

    packs = icon_packs.load_icon_packs([tmp_path])

    assert packs == {}


def test_pack_paths_cannot_escape_the_pack(tmp_path, monkeypatch):
    pack_dir = _write_pack(
        tmp_path, "demo", icons={"ui/ok.svg": "<svg/>"})
    pack = {
        "id": "demo", "name": "Demo", "dir": pack_dir,
        "builtin": False, "tint": "theme",
    }
    monkeypatch.setattr(icon_packs, "PACKS", {"demo": pack})
    icon_packs.set_icon_pack("demo")

    assert icon_packs.icon_pack_path("demo", "../../etc/passwd") == \
        str(ICONS_DIR)
    assert icon_packs.icon_pack_path(
        "demo", "ui/ok.svg") == str(pack_dir / "ui" / "ok.svg")


def test_resolve_follows_theme_then_user_override():
    themes = {"demo-theme": {"icon_pack": "lucide"}}
    monkey = pytest.MonkeyPatch()
    try:
        import neoarch.frontend.themes as themes_module
        monkey.setattr(themes_module, "THEMES", themes)
        assert icon_packs.resolve_icon_pack(
            "auto", "demo-theme") == "lucide"
        assert icon_packs.resolve_icon_pack(
            icon_packs.BUILTIN_PACK_ID, "demo-theme") == \
            icon_packs.BUILTIN_PACK_ID
        assert icon_packs.resolve_icon_pack(
            "auto", "missing-theme") == icon_packs.BUILTIN_PACK_ID
        assert icon_packs.resolve_icon_pack(
            "not-a-pack") == icon_packs.BUILTIN_PACK_ID
    finally:
        monkey.undo()


def test_theme_normalisation_keeps_icon_pack():
    theme = _normalise("demo", {"icon_pack": "lucide", "colors": {}}, None)
    assert theme["icon_pack"] == "lucide"
