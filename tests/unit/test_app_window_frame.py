"""Wallpaper-enabled window frame tests."""

from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication

from neoarch.frontend.components.app_window_frame import AppWindowFrame
from neoarch.frontend.themes import BUILTIN_THEME_DIR


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_frame_loads_and_clears_wallpaper(qapp):
    image = Path(BUILTIN_THEME_DIR) / "backgrounds" / "neoarch-pro.jpg"
    frame = AppWindowFrame()
    frame.resize(320, 180)

    frame.set_theme_background({
        "image": str(image),
        "blur": 4,
        "opacity": 1.0,
        "position": "center",
        "scrim": "rgba(0, 0, 0, 0.4)",
    })

    assert frame._source is not None
    assert frame._blurred is not None
    assert not frame.grab().isNull()

    frame.set_theme_background(None)

    assert frame._source is None
    assert frame._blurred is None


def test_frame_ignores_missing_wallpaper(qapp):
    frame = AppWindowFrame()
    frame.resize(200, 120)

    frame.set_theme_background({
        "image": "/missing/neoarch-background.jpg",
        "blur": 8,
    })

    assert frame._source is None
    assert not frame.grab().isNull()


def test_frame_applies_window_opacity_to_wallpaper(qapp):
    from PyQt6.QtCore import Qt

    from neoarch.frontend import tokens

    image = Path(BUILTIN_THEME_DIR) / "backgrounds" / "neoarch-pro.jpg"
    old_opacity = tokens.WINDOW_OPACITY
    try:
        alphas = []
        for opacity in (1.0, 0.25):
            tokens.WINDOW_OPACITY = opacity
            frame = AppWindowFrame()
            frame.resize(320, 180)
            frame.setAttribute(
                Qt.WidgetAttribute.WA_TranslucentBackground, True)
            frame.setStyleSheet("background: transparent;")
            frame.set_theme_background({
                "image": str(image),
                "blur": 4,
                "opacity": 1.0,
                "position": "center",
                "scrim": "rgba(0, 0, 0, 0.4)",
            })
            alphas.append(frame.grab().toImage().pixelColor(160, 90).alpha())

        assert alphas[0] > 240
        assert alphas[1] < 120
    finally:
        tokens.WINDOW_OPACITY = old_opacity


def test_frame_applies_window_opacity_to_plain_background(qapp):
    from PyQt6.QtCore import Qt

    from neoarch.frontend import tokens

    old_opacity = tokens.WINDOW_OPACITY
    old_radius = tokens.WINDOW_RADIUS
    try:
        tokens.WINDOW_RADIUS = 8
        alphas = []
        for opacity in (1.0, 0.25):
            tokens.WINDOW_OPACITY = opacity
            frame = AppWindowFrame()
            frame.resize(320, 180)
            frame.setAttribute(
                Qt.WidgetAttribute.WA_TranslucentBackground, True)
            frame.setStyleSheet("background: transparent;")
            alphas.append(frame.grab().toImage().pixelColor(160, 90).alpha())

        assert alphas[0] > 240
        assert alphas[1] < 120
    finally:
        tokens.WINDOW_OPACITY = old_opacity
        tokens.WINDOW_RADIUS = old_radius


def test_glow_rim_is_painted_above_opaque_children(qapp):
    """The rim must not be hidden by the sidebar/content backgrounds."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QColor, QPalette
    from PyQt6.QtWidgets import QVBoxLayout, QWidget

    from neoarch.frontend import tokens

    old = (tokens.WINDOW_GLOW, tokens.WINDOW_GLOW_COLOR,
           tokens.WINDOW_GLOW_WIDTH, tokens.WINDOW_GLOW_OPACITY,
           tokens.WINDOW_RADIUS)
    try:
        tokens.WINDOW_GLOW = True
        tokens.WINDOW_GLOW_COLOR = "#ff0000"
        tokens.WINDOW_GLOW_WIDTH = 2.0
        tokens.WINDOW_GLOW_OPACITY = 1.0
        tokens.WINDOW_RADIUS = 8

        frame = AppWindowFrame()
        frame.resize(200, 150)
        frame.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground, True)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        child = QWidget()
        child.setAutoFillBackground(True)
        palette = child.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor("black"))
        child.setPalette(palette)
        layout.addWidget(child)

        frame.show()
        qapp.processEvents()
        frame.refresh_glow()
        qapp.processEvents()

        image = frame.grab().toImage()
        # Both sides (and top/bottom) keep the full rim colour even though
        # the child widget paints an opaque black background underneath.
        for x, y in ((0, 75), (1, 75), (199, 75), (198, 75),
                     (100, 0), (100, 1), (100, 149), (100, 148)):
            color = image.pixelColor(x, y)
            assert color.red() > 200, (x, y, color.getRgb())
            assert color.green() < 60, (x, y, color.getRgb())
            assert color.blue() < 60, (x, y, color.getRgb())
        interior = image.pixelColor(100, 75)
        assert max(interior.red(), interior.green(), interior.blue()) < 20
        # Children are inset by the rim width so it never blends with them.
        assert layout.contentsMargins().left() == 2
        frame.close()
    finally:
        (tokens.WINDOW_GLOW, tokens.WINDOW_GLOW_COLOR,
         tokens.WINDOW_GLOW_WIDTH, tokens.WINDOW_GLOW_OPACITY,
         tokens.WINDOW_RADIUS) = old
        tokens.rebuild_stylesheet()


def test_refresh_glow_resets_padding_when_disabled(qapp):
    from PyQt6.QtWidgets import QVBoxLayout

    from neoarch.frontend import tokens

    old = (tokens.WINDOW_GLOW, tokens.WINDOW_GLOW_WIDTH,
           tokens.WINDOW_RADIUS)
    try:
        frame = AppWindowFrame()
        frame.resize(200, 150)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)

        tokens.WINDOW_GLOW = True
        tokens.WINDOW_GLOW_WIDTH = 1.5
        frame.refresh_glow()
        assert layout.contentsMargins().left() == 2

        tokens.WINDOW_GLOW = False
        frame.refresh_glow()
        assert layout.contentsMargins().left() == 0
        assert frame._glow_overlay.isHidden()
    finally:
        (tokens.WINDOW_GLOW, tokens.WINDOW_GLOW_WIDTH,
         tokens.WINDOW_RADIUS) = old
        tokens.rebuild_stylesheet()
