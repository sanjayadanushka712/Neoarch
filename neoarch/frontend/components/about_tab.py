"""
About page for NeoArch — full-page view with left sidebar navigation,
mirroring the Settings page design language.
"""

import os
import subprocess
import platform as _platform

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal, QSize
from PyQt6.QtGui import QPixmap, QPainter, QPainterPath, QIcon
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QScrollArea, QGridLayout, QCheckBox,
    QApplication, QStackedWidget,
)

from neoarch.frontend.tokens import Colors, Fonts, Radii, QSS, icon_tint
from neoarch.frontend.styles import Styles
from neoarch.backend.services.i18n import _
from neoarch.resources.paths import APP_VERSION, APP_EDITION, PROJECT_ROOT
from neoarch.frontend.icon_registry import (
    brand_icon_candidates, icon_path, render_pixmap)

__all__ = ["AboutTab"]

_REPO_URL = "https://github.com/sanjayadanushka712/Neoarch"
_SPONSORS_URL = "https://github.com/sponsors/sanjayadanushka712"
_BUYMEACOFFEE_URL = "https://www.buymeacoffee.com/sanjayadanushka"
_WEBSITE_URL = "https://neoarch.dpdns.org"
_AUR_URL = "https://aur.archlinux.org/packages/neoarch-git"
_WIKI_URL = "https://github.com/sanjayadanushka712/Neoarch/wiki"

# ── Sponsors ─────────────────────────────────────────────────────────
# Ordered by contribution — the first entry is honoured as "First Sponsor".
# Drop a portrait at assets/icons/app/<avatar> to use it; otherwise the
# sponsor's initial is shown. A placeholder portrait can be generated with
# scripts/generate_sponsor_avatar.py <Name>.
_SPONSORS = (
    {
        "name": "Ferreol",
        "handle": "ferreol-fr",
        "url": "https://github.com/ferreol-fr",
        "avatar": "sponsor-ferreol.png",
        "copy": "ferreol",
    },
)


def _sponsor_copy(key):
    """Translatable sponsor copy, resolved at render time (not import time)."""
    if key == "ferreol":
        return {
            "role": _("First Sponsor"),
            "link": _("\u2197 GitHub"),
            "note": _("His early backing kept NeoArch alive from day one "
                      "\u2014 the very first person to sponsor the project."),
        }
    return {"role": _("Sponsor"), "link": "", "note": ""}


def _sponsor_row(sponsor, is_first):
    """Build one sponsor row: portrait, name, role chip, note and link."""
    copy = _sponsor_copy(sponsor["copy"])
    row = QHBoxLayout()
    row.setSpacing(14)

    # Portrait — a button, so the avatar opens the sponsor's page too.
    av_path = icon_path(f"app/{sponsor.get('avatar', '')}")
    apm = QPixmap(av_path) if (
        sponsor.get("avatar") and os.path.exists(av_path)
    ) else QPixmap()

    badge = QPushButton()
    badge.setFixedSize(48, 48)
    badge.setCursor(Qt.CursorShape.PointingHandCursor)
    badge.setFlat(True)
    if not apm.isNull():
        badge.setIcon(QIcon(_circular_pixmap(apm, 44)))
        badge.setIconSize(QSize(44, 44))
        badge.setStyleSheet(
            "QPushButton { border: none; border-radius: 24px;"
            " background: transparent; padding: 0; }"
            f"QPushButton:hover {{ background: {Colors.BORDER}; }}")
    else:
        badge.setText((sponsor["name"] or "?")[0].upper())
        badge.setStyleSheet(
            f"QPushButton {{ border: none; border-radius: 24px;"
            f" background: {Colors.ACCENT_SOFT};"
            f" color: {Colors.ACCENT}; font-size: {Fonts.LG};"
            f" font-weight: {Fonts.BOLD}; padding: 0; }}"
            f"QPushButton:hover {{ background: {Colors.BORDER}; }}")
    if sponsor.get("url"):
        link_label = copy.get("link") or _("\u2197 GitHub")
        badge.setToolTip(link_label)
        badge.clicked.connect(
            lambda checked=False, u=sponsor["url"]: _open_url(u))
    row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

    info = QVBoxLayout()
    info.setSpacing(4)

    head = QHBoxLayout()
    head.setSpacing(8)
    name_lbl = QLabel(sponsor["name"])
    name_lbl.setStyleSheet(
        f"font-size: {Fonts.BASE}; font-weight: {Fonts.SEMI};"
        f" color: {Colors.TEXT}; background: transparent; border: none;")
    head.addWidget(name_lbl)
    if sponsor.get("handle"):
        handle_lbl = QLabel(f"@{sponsor['handle']}")
        handle_lbl.setStyleSheet(
            f"font-size: {Fonts.SM}; color: {Colors.TEXT_3};"
            " background: transparent; border: none;")
        head.addWidget(handle_lbl)
    head.addStretch()
    # The first sponsor is marked in gold — the app's coffee colour — so
    # the roll of honour reads at a glance.
    if is_first:
        role = _chip("\u2605 " + copy["role"], f"{Colors.GOLD}",
                     f"{Colors.GOLD_SOFT}", f"{Colors.GOLD_BORDER}")
    else:
        role = _chip(copy["role"], Colors.ACCENT, Colors.ACCENT_SOFT,
                     Colors.ACCENT_BORDER)
    head.addWidget(role)
    info.addLayout(head)

    if copy["note"]:
        note_lbl = QLabel(copy["note"])
        note_lbl.setWordWrap(True)
        note_lbl.setMaximumWidth(560)
        note_lbl.setStyleSheet(
            f"font-size: {Fonts.SM}; color: {Colors.TEXT_3};"
            " background: transparent; border: none;")
        info.addWidget(note_lbl)
    row.addLayout(info, 1)

    if sponsor.get("url"):
        link = _secondary_btn(
            copy.get("link") or _("\u2197 GitHub"),
            lambda checked=False, u=sponsor["url"]: _open_url(u))
        link.setObjectName("sponsorLink")
        icon_name = sponsor.get("url_icon")
        if icon_name:
            link_icon_path = icon_path(f"ui/{icon_name}")
            if os.path.exists(link_icon_path):
                link.setIcon(
                    QIcon(render_pixmap(link_icon_path, 15, Colors.TEXT_2)))
                link.setIconSize(QSize(15, 15))
        row.addWidget(link, 0, Qt.AlignmentFlag.AlignTop)
    return row


_BASE_DIR = os.path.join(os.path.dirname(__file__), "..", "..")


def _open_url(url):
    import webbrowser
    if not isinstance(url, str):
        return
    webbrowser.open(url)


def _run_cmd(cmd, timeout=5):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else None
    except Exception:
        return None


def _git_log_count():
    c = _run_cmd(["git", "-C", str(PROJECT_ROOT), "rev-list", "--count", "HEAD"])
    try:
        return int(c)
    except (TypeError, ValueError):
        return None


def _git_tags():
    out = _run_cmd(["git", "-C", str(PROJECT_ROOT), "tag", "-l",
                     "--sort=-version:refname"])
    if out:
        tags = [t.strip() for t in out.splitlines() if t.strip()]
        if tags:
            return tags
    # Installed packages have no .git; use the shipped changelog so the
    # Releases list is still populated.
    from neoarch.backend.services.release_notes import changelog_versions
    return changelog_versions()


def _release_url(tag):
    """GitHub release URL, accounting for the old ``v``-prefixed tags."""
    if not tag.startswith("v"):
        try:
            major, minor = (int(p) for p in tag.split(".")[:2])
            if (major, minor) < (3, 5):
                tag = f"v{tag}"
        except (TypeError, ValueError):
            pass
    return f"{_REPO_URL}/releases/tag/{tag}"


def _git_recent_log(n=10):
    out = _run_cmd([
        "git", "-C", str(PROJECT_ROOT), "log",
        f"-{n}", "--format=%h|%s|%an|%ad", "--date=short"
    ])
    if not out:
        return []
    result = []
    for line in out.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            result.append({
                "hash": parts[0],
                "message": parts[1],
                "author": parts[2],
                "date": parts[3],
            })
    return result


# ── Shared helpers (match Settings page pattern) ────────────────────

def _page_title(text):
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"font-size: {Fonts.PAGE_TITLE}; font-weight: {Fonts.BOLD};"
        f" color: {Colors.TEXT}; letter-spacing: -0.5px;"
        " background: transparent; border: none;")
    return lbl


def _page_subtitle(text):
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
        " background: transparent; border: none;")
    return lbl


def _card():
    card = QFrame()
    card.setObjectName("settingsCard")
    card.setStyleSheet(QSS.CARD)
    return card


def _card_title(text):
    lbl = QLabel(text)
    lbl.setStyleSheet(
        f"font-size: {Fonts.CARD_TITLE}; font-weight: {Fonts.SEMI};"
        f" color: {Colors.TEXT}; border: none; background: transparent;")
    return lbl


def _card_body(text):
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setStyleSheet(
        f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
        " background: transparent; border: none;")
    return lbl


# ── Community page pieces ───────────────────────────────────────────
# Card icons (assets/icons/ui).
_ICON_USERS = "ui/users"
_ICON_HEART = "ui/heart"
_ICON_COFFEE = "ui/coffee"
_ICON_GIT = "ui/git-branch"


def _circular_pixmap(pm, size):
    """Circular crop of *pm* — portraits read as avatars, not squares."""
    if pm.isNull():
        return pm
    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    scaled = pm.scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation)
    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    painter.setClipPath(path)
    painter.drawPixmap(
        -(scaled.width() - size) // 2, -(scaled.height() - size) // 2, scaled)
    painter.end()
    return out


def _chip(text, color, background=None, border=None):
    """Small pill — the DO / DON'T / WARNED look used across the app."""
    pill = QLabel(text)
    pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
    pill.setStyleSheet(
        f"font-size: {Fonts.XS}; font-weight: {Fonts.SEMI};"
        f" color: {color}; background: {background or 'transparent'};"
        f" border: 1px solid {border or color};"
        f" border-radius: {Radii.FULL}px; padding: 2px 9px;")
    return pill


def _section_header(text, svg_body=None, icon_color=None):
    """Uppercase section label (PEOPLE / SUPPORT / ...)."""
    wrap = QWidget()
    wrap.setStyleSheet("background: transparent;")
    row = QHBoxLayout(wrap)
    row.setContentsMargins(2, 0, 0, 0)
    row.setSpacing(8)
    if svg_body:
        badge = QLabel()
        badge.setFixedSize(18, 18)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setPixmap(_mac_icon_pixmap(
            svg_body, 15, color=icon_color or Colors.TEXT_3))
        row.addWidget(badge)
    lbl = QLabel(text.upper())
    lbl.setStyleSheet(
        f"font-size: {Fonts.XS}; font-weight: {Fonts.BOLD};"
        f" color: {Colors.TEXT_3}; letter-spacing: 1.2px;"
        " background: transparent; border: none;")
    row.addWidget(lbl)
    row.addStretch()
    return wrap


def _icon_card(title, svg_body=None, icon_color=None):
    """Card with a small icon badge + title header (Settings-style)."""
    card = _card()
    lay = QVBoxLayout(card)
    lay.setContentsMargins(20, 18, 20, 20)
    lay.setSpacing(14)

    head = QHBoxLayout()
    head.setSpacing(10)
    if svg_body:
        badge = QLabel()
        badge.setFixedSize(28, 28)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background: {Colors.SURFACE_2}; border: none;"
            f" border-radius: {Radii.MD}px;")
        badge.setPixmap(_mac_icon_pixmap(
            svg_body, 15, color=icon_color or Colors.TEXT_2))
        head.addWidget(badge)
    head.addWidget(_card_title(title))
    head.addStretch()
    lay.addLayout(head)
    return card, lay


def _accent_btn(text, on_click):
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setStyleSheet(f"""
        QPushButton {{
            background-color: {Colors.BORDER};
            color: {Colors.TEXT};
            border: 1px solid {Colors.BORDER_HOVER};
            border-radius: 10px;
            padding: 8px 18px;
            font-size: {Fonts.BASE};
            font-weight: {Fonts.MEDIUM};
        }}
        QPushButton:hover {{
            background-color: {Colors.BORDER_HOVER};
            border-color: {Colors.ACCENT_40};
        }}
        QPushButton:pressed {{
            background-color: {Colors.OVERLAY_14};
        }}
    """)
    btn.clicked.connect(lambda checked=False: on_click())
    return btn


def _secondary_btn(text, on_click):
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setStyleSheet(f"""
        QPushButton {{
            background-color: {Colors.OVERLAY_04};
            color: {Colors.TEXT_2};
            border: 1px solid {Colors.BORDER};
            border-radius: 10px;
            padding: 8px 18px;
            font-size: {Fonts.BASE};
            font-weight: {Fonts.MEDIUM};
        }}
        QPushButton:hover {{
            background-color: {Colors.BORDER_INPUT};
            border-color: {Colors.BORDER_HOVER};
            color: {Colors.TEXT};
        }}
    """)
    btn.clicked.connect(lambda checked=False: on_click())
    return btn


def _link_btn(text, on_click):
    btn = QPushButton(text)
    btn.setCursor(Qt.CursorShape.PointingHandCursor)
    btn.setStyleSheet(f"""
        QPushButton {{
            background: transparent;
            color: {Colors.ACCENT};
            border: none;
            font-size: {Fonts.SM};
            font-weight: {Fonts.SEMI};
            padding: 0;
        }}
        QPushButton:hover {{ color: {Colors.ACCENT_HOVER}; }}
    """)
    btn.clicked.connect(lambda checked=False: on_click())
    return btn


def _scroll_area():
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setStyleSheet(Styles.scrollbar())
    return scroll


def _sep():
    """Thin horizontal separator line."""
    f = QFrame()
    f.setFixedHeight(1)
    f.setStyleSheet(f"background: {Colors.BORDER}; border: none;")
    return f


def _mac_icon_pixmap(icon_name, size=16, color=None):
    """Render a registered stroke icon as a themed monochrome pixmap."""
    return render_pixmap(icon_name, size, color or icon_tint())


def _icon_title_row(icon_name, title):
    """Card title row with a themed macOS-style line-icon badge."""
    row = QHBoxLayout()
    row.setSpacing(10)

    badge = QLabel()
    badge.setFixedSize(28, 28)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setStyleSheet(
        f"background: {Colors.SURFACE_2}; border: none;"
        f"border-radius: {Radii.SM}px;")
    badge.setPixmap(_mac_icon_pixmap(icon_name, 15))
    row.addWidget(badge)

    lbl = _card_title(title)
    row.addWidget(lbl)
    row.addStretch()
    return row


# White macOS-style section icons (assets/icons/ui).
_ICON_SPARKLES = "ui/sparkles"
_ICON_WRENCH = "ui/wrench"
_ICON_ARROW_UP_CIRCLE = "ui/arrow-up-circle"


# ── Tab: Overview ──────────────────────────────────────────────────

class _CommitCountWorker(QThread):
    """Fetch the repo commit count when there is no local .git history."""

    count_ready = pyqtSignal(object)

    def run(self):
        try:
            from neoarch.backend.services.release_notes import commit_count
            self.count_ready.emit(commit_count())
        except Exception:
            self.count_ready.emit(None)


class _OverviewTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)

        layout.addWidget(_page_title(_("Overview")))
        layout.addWidget(_page_subtitle(
            _("Version information, links, and system details")))

        scroll = _scroll_area()
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(20)

        # Hero card
        hero = _card()
        hl = QVBoxLayout(hero)
        hl.setContentsMargins(24, 24, 24, 24)
        hl.setSpacing(16)

        logo_row = QHBoxLayout()
        logo_row.setSpacing(16)
        logo_lbl = QLabel()
        pm = QPixmap()
        for logo_path in brand_icon_candidates():
            if os.path.exists(logo_path):
                candidate = QPixmap(logo_path)
                if not candidate.isNull():
                    pm = candidate
                    break
        if not pm.isNull():
            logo_lbl.setPixmap(pm.scaled(
                64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        else:
            logo_lbl.setText("NA")
            logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            logo_lbl.setStyleSheet(
                f"color: {Colors.ACCENT}; font-size: {Fonts.PAGE_TITLE}; font-weight: 800;"
                "background: transparent; border: none;")
        logo_lbl.setFixedSize(64, 64)
        logo_row.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(4)
        name_lbl = QLabel("NeoArch")
        name_lbl.setStyleSheet(
            f"font-size: {Fonts.HERO}; font-weight: {Fonts.BOLD};"
            f" color: {Colors.TEXT}; background: transparent; border: none;")
        title_col.addWidget(name_lbl)
        ed_lbl = QLabel(_("{edition} Edition").format(edition=APP_EDITION))
        ed_lbl.setStyleSheet(
            f"color: {Colors.TEXT_2}; font-size: {Fonts.BASE}; font-weight: {Fonts.MEDIUM};"
            " background: transparent; border: none;")
        title_col.addWidget(ed_lbl)
        logo_row.addLayout(title_col, 1)
        hl.addLayout(logo_row)

        desc = QLabel(
            _("A modern graphical package manager for Arch Linux — search, install, "
              "and manage packages from pacman, AUR, Flatpak, and npm in one place. "
              "Create bundles, manage Git projects, run Docker containers, and sync "
              "your setup across devices.")
        )
        desc.setWordWrap(True)
        desc.setStyleSheet(
            f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
            " background: transparent; border: none;")
        hl.addWidget(desc)

        links_row = QHBoxLayout()
        links_row.setSpacing(8)
        for label, url in [
            (_("\u2197 Website"), _WEBSITE_URL),
            (_("\u2197 Repository"), _REPO_URL),
            (_("\u2197 AUR Package"), _AUR_URL),
            (_("\u2197 Wiki"), _WIKI_URL),
        ]:
            links_row.addWidget(_accent_btn(label, lambda u=url: _open_url(u)))
        links_row.addStretch()
        hl.addLayout(links_row)

        cl.addWidget(hero)

        # Info cards grid
        grid = QGridLayout()
        grid.setSpacing(12)
        local_commits = _git_log_count()
        cards_data = [
            (_("Version"), APP_VERSION, _("{edition} Edition").format(edition=APP_EDITION), Colors.TEXT),
            (_("License"), "GPL-3.0-or-later", _("Free Software"), Colors.GREEN),
            (_("Platform"), f"{_platform.system()} {_platform.release()}",
             _platform.machine(), Colors.TEXT),
            (_("Python"), _platform.python_version(), _("Runtime"), Colors.TEXT),
            (_("Qt"), "6 (PyQt6)", _("GUI Framework"), Colors.TEXT),
            (_("Commits"),
             str(local_commits) if local_commits is not None else "\u2014",
             _("Total commits"), Colors.TEXT),
        ]
        for i, (title, value, sub, color) in enumerate(cards_data):
            card = _card()
            cl_inner = QVBoxLayout(card)
            cl_inner.setContentsMargins(20, 18, 20, 20)
            cl_inner.setSpacing(4)
            t_lbl = QLabel(title)
            t_lbl.setStyleSheet(
                f"font-size: {Fonts.SM}; font-weight: {Fonts.MEDIUM};"
                f" color: {Colors.TEXT_2}; background: transparent; border: none;")
            cl_inner.addWidget(t_lbl)
            v_lbl = QLabel(str(value))
            v_lbl.setWordWrap(True)
            v_lbl.setStyleSheet(
                f"font-size: {Fonts.CARD_TITLE}; font-weight: {Fonts.BOLD};"
                f" color: {color}; background: transparent; border: none;")
            cl_inner.addWidget(v_lbl)
            if i == 5:
                self._commit_value = v_lbl
            s_lbl = QLabel(sub)
            s_lbl.setStyleSheet(
                f"font-size: {Fonts.XS}; color: {Colors.TEXT_3};"
                " background: transparent; border: none;")
            cl_inner.addWidget(s_lbl)
            grid.addWidget(card, i // 3, i % 3)
        cl.addLayout(grid)

        if local_commits is None:
            self._commit_worker = _CommitCountWorker(self)
            self._commit_worker.count_ready.connect(
                self._set_remote_commit_count)
            self._commit_worker.finished.connect(
                self._commit_worker.deleteLater)
            self._commit_worker.start()

        # Developer attribution
        dev_card = _card()
        dv = QVBoxLayout(dev_card)
        dv.setContentsMargins(20, 14, 20, 14)
        dv.setSpacing(8)

        quote = QLabel(
            _("\u201CUnified system design is not about hiding complex "
              "settings; it is about providing power users with reliable "
              "tools that simplify technical friction.\u201D")
        )
        quote.setWordWrap(True)
        quote.setStyleSheet(
            f"font-size: {Fonts.SM}; font-weight: {Fonts.MEDIUM};"
            f" color: {Colors.TEXT_2}; font-style: italic;"
            " background: transparent; border: none;")
        dv.addWidget(quote)

        dv.addWidget(_sep())

        author_row = QHBoxLayout()
        author_row.setSpacing(10)

        avatar = QLabel()
        avatar.setFixedSize(32, 32)
        avatar.setStyleSheet(
            f"border-radius: 16px; border: none;"
            f" background: {Colors.SURFACE_2};")
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dev_img_path = icon_path("app/developer")
        if os.path.exists(dev_img_path):
            dev_pm = QPixmap(dev_img_path)
            if not dev_pm.isNull():
                scaled = dev_pm.scaled(
                    32, 32,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation)
                avatar.setPixmap(scaled)
            else:
                avatar.setText("SD")
                avatar.setStyleSheet(
                    f"border-radius: 16px; border: none;"
                    f" background: {Colors.ACCENT_SOFT};"
                    f" color: {Colors.ACCENT}; font-size: {Fonts.SM};"
                    f" font-weight: {Fonts.BOLD};")
        else:
            avatar.setText("SD")
            avatar.setStyleSheet(
                f"border-radius: 16px; border: none;"
                f" background: {Colors.ACCENT_SOFT};"
                f" color: {Colors.ACCENT}; font-size: {Fonts.SM};"
                f" font-weight: {Fonts.BOLD};")
        author_row.addWidget(avatar)

        author_info = QVBoxLayout()
        author_info.setSpacing(1)
        author_name = QLabel("Sanjaya Danushka")
        author_name.setStyleSheet(
            f"font-size: {Fonts.BASE}; font-weight: {Fonts.SEMI};"
            f" color: {Colors.TEXT}; background: transparent; border: none;")
        author_info.addWidget(author_name)
        author_role = QLabel(_("NeoArch Core Architectural Manifesto"))
        author_role.setStyleSheet(
            f"font-size: {Fonts.SM}; color: {Colors.TEXT_3};"
            " background: transparent; border: none;")
        author_info.addWidget(author_role)
        author_row.addLayout(author_info, 1)

        author_row.addStretch()
        dv.addLayout(author_row)

        cl.addWidget(dev_card)

        cl.addStretch(1)
        scroll.setWidget(content)

        outer = QVBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll, 1)
        layout.addLayout(outer, 1)

    def _set_remote_commit_count(self, count):
        try:
            if count is not None:
                self._commit_value.setText(str(int(count)))
        except (TypeError, ValueError):
            pass


# ── Tab: Release Notes ─────────────────────────────────────────────

class _ReleaseNotesTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)

        layout.addWidget(_page_title(_("Release Notes")))
        layout.addWidget(_page_subtitle(_("Version history and changes")))

        scroll = _scroll_area()
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(20)

        from neoarch.backend.services.release_notes import (
            parse_changelog, whats_new)
        from neoarch.frontend.components.whats_new_dialog import (
            _rich, pinned_announcement_card)

        cl.addWidget(pinned_announcement_card())

        # Current version card
        ver_card = _card()
        vl = QVBoxLayout(ver_card)
        vl.setContentsMargins(20, 18, 20, 20)
        title_row = QHBoxLayout()
        title_row.addWidget(_card_title(_("Current Version: {version}").format(version=APP_VERSION)))
        title_row.addStretch()
        title_row.addWidget(_link_btn(_("What's New"), self._open_whats_new))
        vl.addLayout(title_row)
        cl.addWidget(ver_card)

        icons = {
            "New Features": _ICON_SPARKLES,
            "Bug Fixes": _ICON_WRENCH,
            "Improvements": _ICON_ARROW_UP_CIRCLE,
        }
        for block in whats_new(parse_changelog(), "", limit=8):
            card = _card()
            ccl = QVBoxLayout(card)
            ccl.setContentsMargins(20, 18, 20, 20)
            ccl.setSpacing(12)

            head = QHBoxLayout()
            version = block.get("version", "")
            if version.lower() == "unreleased":
                title = _("Upcoming release")
            else:
                title = _("Version {version}").format(version=version)
            head.addWidget(_card_title(title))
            head.addStretch()
            date = block.get("date", "")
            if date:
                date_lbl = QLabel(date)
                date_lbl.setStyleSheet(
                    f"font-size: {Fonts.SM}; color: {Colors.TEXT_3};"
                    " background: transparent; border: none;")
                head.addWidget(date_lbl)
            ccl.addLayout(head)

            sections = block.get("sections", {})
            for label in ("New Features", "Bug Fixes", "Improvements"):
                items = sections.get(label)
                if not items:
                    continue
                ccl.addLayout(_icon_title_row(icons[label], _(label)))
                for item in items:
                    row = QHBoxLayout()
                    row.setSpacing(9)
                    dot = QLabel("•")
                    dot.setFixedWidth(10)
                    dot.setStyleSheet(
                        f"color: {Colors.ACCENT}; font-size: {Fonts.BASE};"
                        " background: transparent; border: none;")
                    row.addWidget(dot, 0, Qt.AlignmentFlag.AlignTop)
                    text = QLabel(_rich(item))
                    text.setTextFormat(Qt.TextFormat.RichText)
                    text.setWordWrap(True)
                    text.setStyleSheet(
                        f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
                        " background: transparent; border: none;")
                    row.addWidget(text, 1)
                    ccl.addLayout(row)
            cl.addWidget(card)

        # Tags
        tags = _git_tags()
        if tags:
            tag_card = _card()
            tcl = QVBoxLayout(tag_card)
            tcl.setContentsMargins(20, 18, 20, 20)
            tcl.setSpacing(10)
            tcl.addWidget(_card_title(_("Releases")))
            for tag in tags:
                row = QHBoxLayout()
                row.setSpacing(8)
                t = QLabel(tag)
                t.setStyleSheet(
                    f"font-size: {Fonts.BASE}; font-weight: {Fonts.SEMI};"
                    f" color: {Colors.TEXT}; background: transparent; border: none;")
                row.addWidget(t)
                row.addStretch()
                release_url = _release_url(tag)
                row.addWidget(_link_btn(
                    _("\u2197 View Release"),
                    lambda u=release_url: _open_url(u)))
                tcl.addLayout(row)
                tcl.addWidget(_sep())
            last = tcl.takeAt(tcl.count() - 1)
            if last:
                w = last.widget()
                if w:
                    w.deleteLater()
            cl.addWidget(tag_card)

        cl.addWidget(_accent_btn(
            _("View All Releases on GitHub \u2197"),
            lambda: _open_url(f"{_REPO_URL}/releases")))

        cl.addStretch(1)
        scroll.setWidget(content)

        outer = QVBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll, 1)
        layout.addLayout(outer, 1)

    def _open_whats_new(self):
        """Open the card-style What's New dialog for the current version."""
        from neoarch.resources.paths import APP_VERSION
        from neoarch.backend.services.release_notes import (
            parse_changelog, whats_new)
        from neoarch.frontend.components.whats_new_dialog import WhatIsNewDialog
        blocks = whats_new(parse_changelog(), "", limit=4)
        WhatIsNewDialog(
            blocks, mode="whats_new", current_version=APP_VERSION).exec()


# ── Tab: Documentation ─────────────────────────────────────────────

_DOC_CHECK = "ui/check-line"

# (section, [(num, title, purpose, [(feature, description), ...]), ...])
_DOC_SECTIONS = [
    ("Getting Started", [
        ("01", "Welcome",
         "NeoArch brings every package source and system workflow on Arch "
         "Linux together in one fast, friendly interface.",
         [
             ("Multi-source manager",
              "Search pacman, AUR, Flatpak and npm side by side"),
             ("Unified workflows",
              "Packages, Git, Docker, AppImages and bundles in one app"),
             ("Companion CLI",
              "Automate NeoArch from the terminal with `neo` (or neoarch-cli)"),
             ("Instant theming",
              "Switch appearance anytime from Settings"),
         ]),
    ]),
    ("Package Management", [
        ("02", "Home",
         "Your starting point — search every source and watch what "
         "happens on your system.",
         [
             ("Hero search", "Live results across every source as you type"),
             ("Quick actions", "Update All, refresh databases, clean cache"),
             ("Stat cards", "Installed count, pending updates, source totals"),
             ("Recent activity", "Latest installs and upgrades at a glance"),
             ("Grid or table view", "Toggle how search results are shown"),
             ("Package details", "Inspect any package before installing"),
         ], [
             ("Type what you are looking for — results stream in "
              "from every source", False),
             ("Tick one or many packages right in the results table", False),
             ("Install Selected installs them immediately, grouped by source",
              False),
             ("Or press Add to Bundle to save them into the active bundle",
              False),
             ("Click any row to open the detail card before deciding", False),
         ]),
        ("03", "Installed",
         "Browse and manage every package currently installed on your machine.",
         [
             ("Full inventory", "Complete table of installed packages"),
             ("Bulk uninstall", "Remove several selected packages safely"),
             ("Ignore updates", "Pin packages you never want upgraded"),
             ("Source filters", "Narrow the list by repository"),
             ("Maintenance tools",
              "Remove orphans, manage .pacnew files, purge cache"),
         ]),
        ("04", "Updates",
         "Keep Arch rolling with fast, controlled system updates.",
         [
             ("Update All", "Apply every pending update in one click"),
             ("Selective updates", "Pick exactly which packages to upgrade"),
             ("Sudo session", "Authenticate once, install smoothly after"),
             ("Update badges", "Pending counts stay visible in the sidebar"),
             ("Safe cancellations", "Stop running installations anytime"),
         ]),
        ("05", "Bundles",
         "Group packages into shareable collections and rebuild setups "
         "anywhere.",
         [
             ("Create bundles", "Collect favourite packages into groups"),
             ("Share codes", "Generate codes others import instantly"),
             ("Import & export", "Move bundles via JSON files"),
             ("One-click install", "Set up an entire bundle at once"),
             ("Cloud sync", "Back up bundles to your NeoArch account"),
         ], [
             ("Open Bundles — your first visit creates My Bundle "
              "automatically", False),
             ("Make new bundles anytime with the + button beside BUNDLES",
              False),
             ("In Home, tick packages and press Add to Bundle — items join "
              "the active bundle (switch it in the sidebar here first)",
              False),
             ("Every change auto-saves locally — no save button needed",
              False),
             ("Install Bundle sets up everything offline, grouped by source",
              False),
             ("Share codes and cloud Sync work once you are signed in", True),
         ]),
    ]),
    ("Tools & Workflows", [
        ("06", "Sources",
         "Discover plugins and helper tools that extend what NeoArch can do.",
         [
             ("Plugin catalog", "Browse installable tools as cards"),
             ("One-click states", "Install, open or uninstall each entry"),
             ("Status filters", "Show available or installed only"),
             ("Batch install", "Queue several plugins together"),
         ]),
        ("07", "Git Projects",
         "Clone, build and maintain projects straight from Git repositories.",
         [
             ("Clone dialog", "Fetch any repository by URL"),
             ("Pull & build", "Keep projects current and compiled"),
             ("Build history", "Review recent builds per project"),
             ("Storage overview", "Donut chart of project disk usage"),
             ("Grid or list view", "Organise projects your way"),
         ]),
        ("08", "Docker",
         "Manage containers, images, volumes and networks without the terminal.",
         [
             ("Run container", "Launch containers from any image"),
             ("Lifecycle control", "Start, stop and remove containers"),
             ("Image manager", "Pull images and clear unused ones"),
             ("Volumes & networks", "Create and inspect Docker resources"),
             ("Live logs", "Follow container output and resource usage"),
         ]),
        ("09", "AppImages",
         "Keep your local AppImage library tidy and up to date.",
         [
             ("Add from file or URL", "Import AppImages either way"),
             ("Update checks", "See when an app has a newer release"),
             ("Quick actions", "Open, update or remove entries"),
             ("Search & sort", "Find apps in large libraries fast"),
         ]),
    ]),
    ("System & Account", [
        ("10", "Settings",
         "Configure every part of NeoArch across seven focused categories.",
         [
             ("General", "Language, AUR helper, paths, settings transfer"),
             ("Appearance", "Theme picker applied instantly"),
             ("Auto Update", "Schedules, pre-update backups, Timeshift"),
             ("Notifications", "Channels, events and cooldowns"),
             ("Proxy & Network", "Timeouts, SSL verify, parallel downloads"),
             ("Maintenance", "Orphans, .pacnew, cache hygiene, Arch news"),
         ]),
        ("11", "User Account",
         "Sign in to unlock cloud sync across your devices.",
         [
             ("Cloud sign-in", "Secure browser-based authentication"),
             ("Sync favourites", "Carry starred packages anywhere"),
             ("Cloud bundles", "Back up collections online"),
             ("System info", "Quick view of your machine profile"),
         ], [
             ("Tap your avatar at the bottom of the left sidebar", False),
             ("Choose Sign In — your browser handles secure login, "
              "then NeoArch continues automatically", True),
             ("Use Cloud Bundles from the same menu to restore backups",
              True),
             ("In Bundles, press Sync to upload the active bundle", True),
             ("Manage Bundles in the menu jumps to your local collections",
              False),
         ]),
        ("12", "Help & About",
         "Everything about the app itself — versions, health and the "
         "people behind it.",
         [
             ("Overview", "Version, edition and project links"),
             ("Release notes", "Changelog built from Git history"),
             ("Diagnostics",
              "Dependency list with one-click install, plus system health"),
             ("Contributors & sponsors", "Meet and support the community"),
         ], [
             ("Open About from the bottom of the sidebar — if anything "
              "is missing, its icon turns into a warning bell", False),
             ("Diagnostics opens automatically, listing every dependency "
              "and what it powers", False),
             ("Press Install on any row, or Install All Missing once",
              True),
             ("The red dot clears by itself when every check passes",
              False),
         ]),
    ]),
]


def _doc_feature_card(name, desc):
    f = QFrame()
    f.setObjectName("docFeat")
    f.setStyleSheet(
        f"QFrame#docFeat {{ background: {Colors.SURFACE_2};"
        f" border-radius: {Radii.MD}px; }}")
    lay = QHBoxLayout(f)
    lay.setContentsMargins(12, 10, 12, 10)
    lay.setSpacing(10)

    ic = QLabel()
    ic.setPixmap(_mac_icon_pixmap(_DOC_CHECK, 12))
    ic.setFixedSize(12, 12)
    ic.setStyleSheet("background: transparent; border: none;")
    lay.addWidget(ic, 0, Qt.AlignmentFlag.AlignVCenter)

    col = QVBoxLayout()
    col.setSpacing(1)
    n = QLabel(name)
    n.setWordWrap(True)
    n.setStyleSheet(
        f"font-size: {Fonts.SM}; font-weight: {Fonts.SEMI};"
        f" color: {Colors.TEXT}; background: transparent; border: none;")
    col.addWidget(n)
    d = QLabel(desc)
    d.setWordWrap(True)
    d.setStyleSheet(
        f"font-size: {Fonts.XS}; color: {Colors.TEXT_3};"
        " background: transparent; border: none;")
    col.addWidget(d)
    lay.addLayout(col, 1)
    return f


def _doc_step_row(idx, text, account=False):
    row = QHBoxLayout()
    row.setSpacing(10)

    badge = QLabel(str(idx))
    badge.setFixedSize(20, 20)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setStyleSheet(
        f"background: {Colors.ACCENT_SOFT}; color: {Colors.ACCENT};"
        f" border-radius: 10px; font-size: {Fonts.XS};"
        f" font-weight: {Fonts.BOLD};")
    row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)

    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setStyleSheet(
        f"font-size: {Fonts.SM}; color: {Colors.TEXT_2};"
        " background: transparent; border: none;")
    row.addWidget(lbl, 1)

    if account:
        tag = QLabel(_("SIGN-IN"))
        tag.setStyleSheet(
            f"color: {Colors.ORANGE};"
            f" background: {Colors.ORANGE_SOFT};"
            f" border-radius: 6px; padding: 2px 7px;"
            f" font-size: {Fonts.XS}; font-weight: {Fonts.SEMI};")
        row.addWidget(tag, 0, Qt.AlignmentFlag.AlignVCenter)
    return row


def _doc_chapter_page(num, title, purpose, features, steps=None):
    scroll = _scroll_area()
    content = QWidget()
    cl = QVBoxLayout(content)
    cl.setContentsMargins(32, 26, 32, 26)
    cl.setSpacing(12)

    num_lbl = QLabel(_("CHAPTER {num}").format(num=num))
    num_lbl.setStyleSheet(
        f"color: {Colors.ACCENT}; font-size: {Fonts.XS};"
        f" font-weight: {Fonts.BOLD}; letter-spacing: 2px;"
        " background: transparent; border: none;")
    cl.addWidget(num_lbl)

    t_lbl = QLabel(title)
    t_lbl.setStyleSheet(
        f"font-size: {Fonts.PAGE_TITLE}; font-weight: {Fonts.BOLD};"
        " letter-spacing: -0.5px;"
        f" color: {Colors.TEXT}; background: transparent; border: none;")
    cl.addWidget(t_lbl)

    p_lbl = QLabel(purpose)
    p_lbl.setWordWrap(True)
    p_lbl.setStyleSheet(
        f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
        " background: transparent; border: none;")
    cl.addWidget(p_lbl)

    cl.addSpacing(6)
    cl.addWidget(_sep())
    cl.addSpacing(6)

    fh_lbl = QLabel(_("WHAT YOU CAN DO"))
    fh_lbl.setStyleSheet(
        f"color: {Colors.TEXT_3}; font-size: {Fonts.XS};"
        f" font-weight: {Fonts.BOLD}; letter-spacing: 1.2px;"
        " background: transparent; border: none;")
    cl.addWidget(fh_lbl)

    grid = QGridLayout()
    grid.setContentsMargins(0, 6, 0, 0)
    grid.setSpacing(10)
    for i, (name, desc) in enumerate(features):
        grid.addWidget(_doc_feature_card(_(name), _(desc)), i // 2, i % 2)
    grid.setColumnStretch(0, 1)
    grid.setColumnStretch(1, 1)
    cl.addLayout(grid)

    if steps:
        cl.addSpacing(6)
        sh_lbl = QLabel(_("HOW IT WORKS"))
        sh_lbl.setStyleSheet(
            f"color: {Colors.TEXT_3}; font-size: {Fonts.XS};"
            f" font-weight: {Fonts.BOLD}; letter-spacing: 1.2px;"
            " background: transparent; border: none;")
        cl.addWidget(sh_lbl)

        steps_box = QVBoxLayout()
        steps_box.setContentsMargins(0, 6, 0, 0)
        steps_box.setSpacing(8)
        for i, step in enumerate(steps, 1):
            text, acct = step if isinstance(step, tuple) else (step, False)
            steps_box.addLayout(_doc_step_row(i, _(text), acct))
        cl.addLayout(steps_box)

    cl.addStretch(1)
    scroll.setWidget(content)
    return scroll


class _DocumentationTab(QWidget):
    """Book-style guide: contents index on the left, one chapter page
    per NeoArch screen on the right."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._nav_btns = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)

        layout.addWidget(_page_title(_("Documentation")))
        layout.addWidget(_page_subtitle(
            _("A field guide to every NeoArch page")))

        book = _card()
        bl = QHBoxLayout(book)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(0)

        toc_scroll = _scroll_area()
        toc_scroll.setFixedWidth(236)
        toc_widget = QWidget()
        tl = QVBoxLayout(toc_widget)
        tl.setContentsMargins(14, 16, 10, 16)
        tl.setSpacing(2)

        self._stack = QStackedWidget()
        idx = 0
        first_section = True
        for section, chapters in _DOC_SECTIONS:
            if not first_section:
                tl.addSpacing(10)
            hdr = QLabel(_(section).upper())
            hdr.setStyleSheet(
                f"color: {Colors.TEXT_3}; font-size: {Fonts.XS};"
                f" font-weight: {Fonts.BOLD}; letter-spacing: 1.2px;"
                " padding: 6px 12px 4px 12px;"
                " background: transparent; border: none;")
            tl.addWidget(hdr)
            first_section = False

            for num, title, purpose, feats, *rest in chapters:
                tl.addWidget(self._toc_btn(num, _(title), idx))
                self._stack.addWidget(
                    _doc_chapter_page(num, _(title), _(purpose), feats,
                                      rest[0] if rest else None))
                idx += 1

        tl.addStretch(1)

        wiki_btn = _link_btn(
            _("Full Wiki \u2197"),
            lambda: _open_url(_WIKI_URL))
        tl.addWidget(wiki_btn)

        toc_scroll.setWidget(toc_widget)
        bl.addWidget(toc_scroll)

        edge = QFrame()
        edge.setFixedWidth(1)
        edge.setStyleSheet(f"background: {Colors.BORDER}; border: none;")
        bl.addWidget(edge)

        bl.addWidget(self._stack, 1)

        layout.addWidget(book, 1)
        self._goto(0)

    def _toc_btn(self, num, title, index):
        btn = QPushButton(f"{num}   {title}")
        btn.setCheckable(True)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                text-align: left;
                padding: 7px 12px;
                border: none;
                background-color: transparent;
                color: {Colors.TEXT_2};
                font-size: {Fonts.BASE};
                font-weight: {Fonts.MEDIUM};
                border-radius: {Radii.SM}px;
            }}
            QPushButton:hover {{
                background-color: {Colors.BORDER};
                color: {Colors.TEXT};
            }}
            QPushButton:checked {{
                background-color: {Colors.ACCENT_SOFT};
                color: {Colors.ACCENT};
                font-weight: {Fonts.SEMI};
            }}
        """)
        btn.clicked.connect(lambda _, i=index: self._goto(i))
        self._nav_btns.append(btn)
        return btn

    def _goto(self, index):
        self._stack.setCurrentIndex(index)
        for i, b in enumerate(self._nav_btns):
            b.setChecked(i == index)


# ── Tab: Diagnostics ───────────────────────────────────────────────

class _AlertNavButton(QPushButton):
    """Sidebar nav button with an optional alert dot.

    ``set_alert`` accepts a state: ``"error"`` (required or recommended
    deps missing) or ``"warn"`` (only optional components missing);
    anything else or ``None``/``False`` hides the dot.
    """

    _DOT_COLORS = {"error": Colors.RED, "warn": Colors.GREEN}

    def __init__(self, label, parent=None):
        super().__init__(label, parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dot = QLabel("\u25cf", self)
        self._dot.setStyleSheet(
            f"color: {Colors.RED}; font-size: {Fonts.TINY}; font-weight: {Fonts.BOLD};"
            "background: transparent; border: none;")
        self._dot.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._dot.hide()

    def set_alert(self, state):
        color = self._DOT_COLORS.get(state)
        if isinstance(state, bool):
            color = Colors.RED if state else None
        if color is None:
            self._dot.hide()
            return
        self._dot.setStyleSheet(
            f"color: {color}; font-size: {Fonts.TINY};"
            f" font-weight: {Fonts.BOLD};"
            "background: transparent; border: none;")
        self._dot.show()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._dot.adjustSize()
        self._dot.move(
            self.width() - self._dot.width() - 12,
            (self.height() - self._dot.height()) // 2)


class _DepInstallWorker(QThread):
    """Installs missing dependencies via the main app's setup flow."""

    done = pyqtSignal(list)  # names attempted
    line = pyqtSignal(str)   # status output for the tab console

    def __init__(self, main_app, names):
        super().__init__()
        self._app = main_app
        self._names = list(names)

    def run(self):
        # Never touch GUI/shared state here except queued signals —
        # avoids races between this thread and the main event loop.
        try:
            self.line.emit(
                f"$ neoarch setup \u2192 {', '.join(self._names)}")
            ok = self._app.install_dependencies(self._names)
        except Exception as e:
            self.line.emit(f"\u2717 Setup failed: {e}")
        else:
            if ok:
                self.line.emit("\u2713 Setup finished \u2014 re-checking")
            else:
                self.line.emit(
                    "\u2717 Setup could not complete \u2014 "
                    "check the message above and the log")
        finally:
            try:
                self.done.emit(list(self._names))
            except Exception:
                pass


class _DiagWorker(QThread):
    finished = pyqtSignal(list)

    def run(self):
        results = []
        checks = [
            ("NeoArch Version", APP_VERSION, "ok"),
            ("Python", _platform.python_version(), "ok"),
            ("Platform", f"{_platform.system()} {_platform.release()}", "ok"),
            ("Architecture", _platform.machine(), "ok"),
        ]
        for name, val, status in checks:
            results.append((name, val, status))

        pac_ver = _run_cmd(["pacman", "--version"])
        if pac_ver:
            results.append(("pacman", pac_ver.splitlines()[0], "ok"))
        else:
            results.append(("pacman", "Not found", "error"))

        yay_ver = _run_cmd(["yay", "--version"])
        if yay_ver:
            results.append(("yay (AUR helper)", yay_ver.splitlines()[0], "ok"))
        else:
            results.append(("yay (AUR helper)", "Not installed", "warn"))

        fp_ver = _run_cmd(["flatpak", "--version"])
        results.append(("Flatpak", fp_ver or "Not installed",
                        "ok" if fp_ver else "warn"))

        npm_ver = _run_cmd(["npm", "--version"])
        results.append(("npm", f"v{npm_ver}" if npm_ver else "Not installed",
                        "ok" if npm_ver else "warn"))

        docker_ver = _run_cmd(["docker", "--version"])
        results.append(("Docker", docker_ver or "Not installed",
                        "ok" if docker_ver else "warn"))

        plugins_dir = os.path.expanduser(
            os.path.join("~", ".config", "neoarch", "plugins"))
        plugin_count = 0
        if os.path.isdir(plugins_dir):
            plugin_count = len([
                f for f in os.listdir(plugins_dir) if f.endswith(".py")
            ])
        results.append(("Plugins", f"{plugin_count} installed",
                        "ok" if plugin_count else "warn"))

        self.finished.emit(results)


class _StatusDot(QLabel):
    def __init__(self, status, parent=None):
        super().__init__(parent)
        color_map = {
            "ok": Colors.GREEN,
            "warn": Colors.ORANGE,
            "error": Colors.RED,
            "optional": Colors.TEXT_3,
            "info": Colors.TEXT_2,
        }
        c = color_map.get(status, Colors.TEXT_2)
        label = _("not installed") if status == "optional" else status.upper()
        self.setText(_("\u2022 {status}").format(status=label))
        self.setStyleSheet(
            f"color: {c}; font-size: {Fonts.XS}; font-weight: {Fonts.SEMI};"
            " background: transparent; border: none;")


class _DiagnosticsTab(QWidget):
    def __init__(self, main_app=None, parent=None):
        super().__init__(parent)
        self.main_app = main_app
        self._dep_worker = None
        self._missing_deps = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(16)

        layout.addWidget(_page_title(_("Diagnostics")))
        layout.addWidget(_page_subtitle(
            _("Dependencies, system checks, and diagnostic information")))

        scroll = _scroll_area()
        content = QWidget()
        cl = QVBoxLayout(content)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(14)

        # ── Dependencies card ──
        self._deps_card = _card()
        dpl = QVBoxLayout(self._deps_card)
        dpl.setContentsMargins(20, 18, 20, 20)
        dpl.setSpacing(10)

        dep_head = QHBoxLayout()
        dep_head.setSpacing(12)
        dep_head.addWidget(_card_title(_("Dependencies")))
        dep_head.addStretch()
        self._only_missing_cb = QCheckBox(_("Only missing"))
        self._only_missing_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self._only_missing_cb.toggled.connect(
            lambda checked=False: self._refresh_deps())
        dep_head.addWidget(self._only_missing_cb)
        refresh_btn = _secondary_btn(_("Refresh"), lambda: None)
        refresh_btn.clicked.disconnect()
        refresh_btn.clicked.connect(lambda checked=False: self._refresh_deps())
        dep_head.addWidget(refresh_btn)
        install_all_btn = _accent_btn(_("Install All Missing"), lambda: None)
        install_all_btn.clicked.disconnect()
        install_all_btn.clicked.connect(
            lambda checked=False: self._install_missing())
        dep_head.addWidget(install_all_btn)
        self._install_all_btn = install_all_btn
        dpl.addLayout(dep_head)

        self._dep_summary = QLabel(_("Checking\u2026"))
        self._dep_summary.setStyleSheet(
            f"font-size: {Fonts.SM}; color: {Colors.TEXT_3};"
            "background: transparent; border: none;")
        dpl.addWidget(self._dep_summary)

        self._deps_rows_layout = QVBoxLayout()
        self._deps_rows_layout.setSpacing(6)
        rows_host = QWidget()
        rows_host.setLayout(self._deps_rows_layout)
        rows_host.setStyleSheet("background: transparent;")
        self._deps_rows_scroll = _scroll_area()
        self._deps_rows_scroll.setWidget(rows_host)
        self._deps_rows_scroll.setFixedHeight(300)
        dpl.addWidget(self._deps_rows_scroll)

        # Live output so installs are visibly doing something
        from PyQt6.QtWidgets import QTextEdit
        self._dep_console = QTextEdit()
        self._dep_console.setReadOnly(True)
        self._dep_console.setFixedHeight(110)
        self._dep_console.setPlaceholderText(
            _("Install output appears here \u2014 press Install to begin"))
        self._dep_console.setStyleSheet(f"""
            QTextEdit {{
                background-color: {Colors.BG};
                color: {Colors.TEXT_2};
                border: 1px solid {Colors.BORDER};
                border-radius: {Radii.SM}px;
                font-family: 'monospace';
                font-size: {Fonts.SM};
                padding: 8px;
            }}
        """)
        dpl.addWidget(self._dep_console)

        cl.addWidget(self._deps_card)

        # ── System checks card ──
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        btn_row.addWidget(_accent_btn(_("Run Diagnostics"), lambda: None))
        btn_row.addWidget(_secondary_btn(_("Copy Report"), lambda: None))
        btn_row.addWidget(_secondary_btn(
            _("Report a Bug \u2197"),
            lambda: _open_url(f"{_REPO_URL}/issues/new")))
        btn_row.addStretch()
        cl.addLayout(btn_row)

        self._results_card = _card()
        self._results_layout = QVBoxLayout(self._results_card)
        self._results_layout.setContentsMargins(20, 18, 20, 20)
        self._results_layout.setSpacing(10)

        placeholder = QLabel(_("Click \"Run Diagnostics\" to check your system"))
        placeholder.setStyleSheet(
            f"font-size: {Fonts.BASE}; color: {Colors.TEXT_3};"
            " background: transparent; border: none;")
        placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._results_layout.addWidget(placeholder)
        cl.addWidget(self._results_card)

        self._worker = None
        self._report_text = ""
        self._report_lines = []

        run_btn = btn_row.itemAt(0).widget()
        copy_btn = btn_row.itemAt(1).widget()

        def _run_diag():
            if self._worker and self._worker.isRunning():
                self._worker.finished.disconnect()
                self._worker.quit()
                self._worker.wait(2000)
            while self._results_layout.count():
                item = self._results_layout.takeAt(0)
                w = item.widget()
                if w:
                    w.deleteLater()
            loading = QLabel(_("Running diagnostics\u2026"))
            loading.setStyleSheet(
                f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
                " background: transparent; border: none;")
            loading.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._results_layout.addWidget(loading)
            self._worker = _DiagWorker()
            self._worker.finished.connect(
                lambda r: self._on_results(r, loading))
            self._worker.start()

        run_btn.clicked.disconnect()
        run_btn.clicked.connect(_run_diag)

        def _copy_report():
            if self._report_text and QApplication.instance():
                QApplication.clipboard().setText(self._report_text)

        copy_btn.clicked.disconnect()
        copy_btn.clicked.connect(_copy_report)

        cl.addStretch(1)
        scroll.setWidget(content)

        outer = QVBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll, 1)
        layout.addLayout(outer, 1)

    def _on_results(self, results, loading_lbl):
        try:
            self._results_layout.removeWidget(loading_lbl)
            loading_lbl.deleteLater()
        except Exception:
            pass

        self._report_lines = []
        for name, value, status in results:
            row = QHBoxLayout()
            row.setSpacing(12)
            name_lbl = QLabel(name)
            name_lbl.setStyleSheet(
                f"font-size: {Fonts.BASE}; font-weight: {Fonts.MEDIUM};"
                f" color: {Colors.TEXT}; background: transparent; border: none;")
            name_lbl.setFixedWidth(170)
            row.addWidget(name_lbl)
            val_lbl = QLabel(value)
            val_lbl.setStyleSheet(
                f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
                " background: transparent; border: none;")
            row.addWidget(val_lbl, 1)
            row.addWidget(_StatusDot(status))
            self._results_layout.addLayout(row)
            self._report_lines.append(
                f"{name}: {value} [{status.upper()}]")

        self._report_text = "\n".join(self._report_lines)

    # ── Dependencies ──

    def showEvent(self, event):
        super().showEvent(event)
        if not self._deps_rows_layout.count():
            QTimer.singleShot(0, self._refresh_deps)

    def _clear_dep_rows(self):
        while self._deps_rows_layout.count():
            item = self._deps_rows_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
            elif item.layout():
                child = item.layout()
                while child.count():
                    sub = child.takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()

    def _seen_optional_deps(self):
        settings = getattr(self.main_app, 'settings', None)
        if isinstance(settings, dict):
            try:
                return {str(name) for name in
                        (settings.get('optional_deps_seen') or []) if name}
            except Exception:
                return set()
        try:
            from neoarch.backend.services.settings import get_seen_optional_deps
            return get_seen_optional_deps()
        except Exception:
            return set()

    def _refresh_deps(self):
        try:
            from neoarch.backend.sys_utils import (
                get_dependency_catalog, fake_missing_active, dependency_tier)
            catalog = get_dependency_catalog()
            simulated = fake_missing_active()
        except Exception as e:
            self._dep_summary.setText(_("Check failed: {e}").format(e=e))
            return

        seen_optional = self._seen_optional_deps()
        only_missing = bool(
            getattr(self, "_only_missing_cb", None)
            and self._only_missing_cb.isChecked())
        self._clear_dep_rows()

        missing = []
        installable_missing = []
        unseen_optional = []
        for dep in catalog:
            tier = dependency_tier(dep)
            if not dep["present"]:
                missing.append(dep["name"])
                # Advanced extras are installed individually, not by
                # "Install All Missing", so a toolchain (go/rust/timeshift)
                # is never pulled in unexpectedly.
                if tier <= 2:
                    installable_missing.append(dep["name"])
                if tier == 2 and dep["name"] not in seen_optional:
                    unseen_optional.append(dep["name"])

        titles = {
            0: _("Required"),
            1: _("Recommended"),
            2: _("Optional features"),
            3: _("Advanced features"),
        }
        for tier in (0, 1, 2, 3):
            rows = [d for d in catalog
                    if dependency_tier(d) == tier
                    and (not only_missing or not d["present"])]
            if rows:
                self._add_dep_group(
                    titles[tier], tier, rows, seen_optional,
                    collapsed=(tier == 3))

        self._missing_deps = installable_missing
        req_missing = [d["name"] for d in catalog
                       if dependency_tier(d) == 0 and not d["present"]]
        rec_missing = [d["name"] for d in catalog
                       if dependency_tier(d) == 1 and not d["present"]]
        opt_missing = [d["name"] for d in catalog
                       if dependency_tier(d) == 2 and not d["present"]]
        core_missing = req_missing + rec_missing + opt_missing
        if not core_missing:
            if not missing:
                self._dep_summary.setText(_("All dependencies installed"))
                color = Colors.GREEN
            else:
                self._dep_summary.setText(
                    _("{count} advanced extra(s) not installed").format(
                        count=len(missing)))
                color = Colors.TEXT_3
            self._dep_summary.setStyleSheet(
                f"font-size: {Fonts.SM}; color: {color};"
                f" font-weight: {Fonts.SEMI};"
                "background: transparent; border: none;")
        elif req_missing:
            self._dep_summary.setText(
                _("{count} missing \u2014 {req} required "
                  "for NeoArch to work").format(
                      count=len(missing), req=len(req_missing)))
            self._dep_summary.setStyleSheet(
                f"font-size: {Fonts.SM}; color: {Colors.RED};"
                f" font-weight: {Fonts.SEMI};"
                "background: transparent; border: none;")
        elif rec_missing:
            self._dep_summary.setText(
                _("{count} missing \u2014 {rec} recommended "
                  "(features still work, but some may be degraded)").format(
                      count=len(missing), rec=len(rec_missing)))
            self._dep_summary.setStyleSheet(
                f"font-size: {Fonts.SM}; color: {Colors.ORANGE};"
                f" font-weight: {Fonts.SEMI};"
                "background: transparent; border: none;")
        elif unseen_optional:
            self._dep_summary.setText(
                _("{count} optional component(s) missing \u2014 "
                  "features above will stay hidden until installed").format(
                      count=len(opt_missing)))
            self._dep_summary.setStyleSheet(
                f"font-size: {Fonts.SM}; color: {Colors.ORANGE};"
                f" font-weight: {Fonts.SEMI};"
                "background: transparent; border: none;")
        else:
            self._dep_summary.setText(
                _("{count} optional integration(s) not installed").format(
                    count=len(opt_missing)))
            self._dep_summary.setStyleSheet(
                f"font-size: {Fonts.SM}; color: {Colors.TEXT_3};"
                f" font-weight: {Fonts.MEDIUM};"
                "background: transparent; border: none;")
        self._install_all_btn.setEnabled(bool(installable_missing))

        if simulated and missing:
            self._dep_log_line(
                _("\u26a0 Simulated test mode (NEOARCH_FAKE_MISSING) \u2014 "
                  "these rows never clear; unset the env var for real checks"))

        app = self.main_app
        if unseen_optional:
            if app is not None and hasattr(app, "_acknowledge_optional_deps"):
                app._acknowledge_optional_deps(unseen_optional)
            else:
                try:
                    from neoarch.backend.services.settings import (
                        mark_optional_deps_seen)
                    mark_optional_deps_seen(unseen_optional)
                except Exception:
                    pass
        if app is not None and hasattr(app, "_update_dep_alert"):
            app._update_dep_alert(missing)

    def _add_dep_group(self, title, tier, rows, seen_optional,
                       collapsed=False):
        """Add a collapsible dependency group (header + rows)."""
        missing_count = sum(1 for d in rows if not d["present"])
        if missing_count:
            label = _("{title}  \u00b7  {missing} missing / {total}").format(
                title=title, missing=missing_count, total=len(rows))
        else:
            label = _("{title}  \u00b7  {total} installed").format(
                title=title, total=len(rows))

        header = QPushButton()
        header.setCheckable(True)
        header.setChecked(not collapsed)
        header.setCursor(Qt.CursorShape.PointingHandCursor)
        header.setStyleSheet(f"""
            QPushButton {{
                text-align: left;
                border: none;
                background: transparent;
                padding: 6px 2px 2px 2px;
                color: {Colors.TEXT};
                font-size: {Fonts.SM};
                font-weight: {Fonts.BOLD};
            }}
            QPushButton:hover {{ color: {Colors.ACCENT}; }}
        """)

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(container)
        lay.setContentsMargins(8, 0, 0, 4)
        lay.setSpacing(6)
        for dep in rows:
            self._add_dep_row(lay, dep, tier, seen_optional)

        def _sync(btn=header, box=container, text=label):
            checked = btn.isChecked()
            btn.setText(("\u25be " if checked else "\u25b8 ") + text)
            box.setVisible(checked)

        header.toggled.connect(lambda checked=False: _sync())
        self._deps_rows_layout.addWidget(header)
        self._deps_rows_layout.addWidget(container)
        _sync()

    def _add_dep_row(self, parent_layout, dep, tier, seen_optional):
        """One dependency row: name, what it powers, status, Install."""
        present = dep["present"]
        row = QHBoxLayout()
        row.setSpacing(12)

        name_lbl = QLabel(dep["name"])
        name_lbl.setFixedWidth(170)
        name_lbl.setStyleSheet(
            f"font-size: {Fonts.BASE}; font-weight: {Fonts.MEDIUM};"
            f" color: {Colors.TEXT}; background: transparent;"
            " border: none;")
        row.addWidget(name_lbl)

        feat_lbl = QLabel(dep["feature"])
        feat_lbl.setStyleSheet(
            f"font-size: {Fonts.BASE}; color: {Colors.TEXT_2};"
            "background: transparent; border: none;")
        row.addWidget(feat_lbl, 1)

        if present:
            row.addWidget(_StatusDot("ok"))
        else:
            if tier == 0:
                status = "error"
            elif tier == 1:
                status = "warn"
            elif tier == 2 and dep["name"] not in seen_optional:
                status = "warn"
            else:
                status = "optional"
            row.addWidget(_StatusDot(status))
            install_btn = _secondary_btn(_("Install"), lambda: None)
            install_btn.clicked.disconnect()
            install_btn.clicked.connect(
                lambda checked=False, n=dep["name"]: self._install_missing([n]))
            row.addWidget(install_btn)

        parent_layout.addLayout(row)

    def _install_missing(self, names=None):
        targets = list(names or self._missing_deps)
        app = self.main_app
        if not targets or app is None:
            return
        if self._dep_worker is not None and self._dep_worker.isRunning():
            self._dep_log_line(_("A setup is already running \u2014 wait for it"))
            return

        # Use the standard session auth prompt (same as Updates page).
        # Must run here on the GUI thread; if the user closes it once,
        # do not keep asking.
        if hasattr(app, "ensure_session_auth"):
            self._dep_log_line(_("$ authentication required\u2026"))
            if not app.ensure_session_auth():
                self._dep_log_line(
                    _("\u2717 Cancelled \u2014 authenticate to enable installs"))
                return

        self._install_all_btn.setEnabled(False)
        self._install_all_btn.setText(_("Installing\u2026"))
        self._dep_summary.setText(
            _("Installing {names}\u2026 watch output below").format(
                names=", ".join(targets)))
        self._dep_worker = _DepInstallWorker(app, targets)
        self._dep_worker.line.connect(self._dep_log_line)
        self._dep_worker.done.connect(self._on_install_done)
        self._dep_worker.start()

    def _on_install_done(self, names):
        try:
            self._install_all_btn.setText(_("Install All Missing"))
            if self._missing_deps:
                self._install_all_btn.setEnabled(True)
            self._dep_log_line(
                "\u2500" * 42 + _(" re-checking"))
        except Exception:
            pass
        self._refresh_deps()

    def _dep_log_line(self, text):
        try:
            self._dep_console.append(str(text))
            sb = self._dep_console.verticalScrollBar()
            sb.setValue(sb.maximum())
        except Exception:
            pass


# ── Tab: Community ─────────────────────────────────────────────────

class _CommunityTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(24)

        layout.addWidget(_page_title(_("Community")))
        layout.addWidget(_page_subtitle(
            _("The people behind NeoArch and how to support it")))

        scroll = _scroll_area()
        content = QWidget()
        cl = QVBoxLayout(content)
        # Right padding keeps the cards clear of the scrollbar.
        cl.setContentsMargins(0, 0, 14, 0)
        cl.setSpacing(18)

        # Two columns — the people on the left, the ways to help on the
        # right. Keeps the page short enough to fit without scrolling.
        columns = QHBoxLayout()
        columns.setSpacing(22)
        left = QWidget()
        left.setStyleSheet("background: transparent;")
        left_lay = QVBoxLayout(left)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(18)
        right = QWidget()
        right.setStyleSheet("background: transparent;")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(18)

        left_lay.addWidget(_section_header(
            _("People"), _ICON_USERS, Colors.TEXT_2))
        left_lay.addWidget(self._maintainer_card())
        left_lay.addWidget(_section_header(
            _("Sponsors"), _ICON_HEART, f"{Colors.GOLD}"))
        left_lay.addWidget(self._sponsors_card())
        left_lay.addStretch(1)

        right_lay.addWidget(_section_header(
            _("Support"), _ICON_COFFEE, f"{Colors.GOLD}"))
        right_lay.addWidget(self._support_card())
        right_lay.addWidget(_section_header(
            _("Get involved"), _ICON_GIT, Colors.TEXT_2))
        right_lay.addWidget(self._involve_card())
        right_lay.addStretch(1)

        columns.addWidget(left, 1)
        columns.addWidget(right, 1)
        cl.addLayout(columns)

        cl.addStretch(1)
        scroll.setWidget(content)

        outer = QVBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll, 1)
        layout.addLayout(outer, 1)

    # ── cards ───────────────────────────────────────────────────────

    def _maintainer_card(self):
        """Who builds NeoArch — the founder / lead maintainer."""
        card, lay = _icon_card(_("Maintainer"), _ICON_USERS, Colors.ACCENT)

        row = QHBoxLayout()
        row.setSpacing(14)

        avatar = QLabel()
        avatar.setFixedSize(56, 56)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dev_img = icon_path("app/developer")
        pm = QPixmap(dev_img) if os.path.exists(dev_img) else QPixmap()
        if not pm.isNull():
            avatar.setPixmap(_circular_pixmap(pm, 56))
            avatar.setStyleSheet("border: none; background: transparent;")
        else:
            avatar.setText("SD")
            avatar.setStyleSheet(
                f"border-radius: 28px; border: none;"
                f" background: {Colors.ACCENT_SOFT};"
                f" color: {Colors.ACCENT}; font-size: {Fonts.XL};"
                f" font-weight: {Fonts.BOLD};")
        row.addWidget(avatar, 0, Qt.AlignmentFlag.AlignTop)

        info = QVBoxLayout()
        info.setSpacing(6)
        name_lbl = QLabel("Sanjaya Danushka")
        name_lbl.setStyleSheet(
            f"font-size: {Fonts.CARD_TITLE}; font-weight: {Fonts.BOLD};"
            f" color: {Colors.TEXT}; background: transparent; border: none;")
        info.addWidget(name_lbl)
        role = _chip(_("Founder \u00b7 Lead Developer"), Colors.ACCENT,
                     Colors.ACCENT_SOFT, Colors.ACCENT_BORDER)
        info.addWidget(role, 0, Qt.AlignmentFlag.AlignLeft)
        info.addStretch()
        row.addLayout(info, 1)
        lay.addLayout(row)

        bio = QLabel(
            _("Designs, builds and maintains every part of NeoArch."))
        bio.setWordWrap(True)
        bio.setMaximumWidth(400)
        bio.setStyleSheet(
            f"font-size: {Fonts.SM}; color: {Colors.TEXT_2};"
            " background: transparent; border: none;")
        lay.addWidget(bio)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addWidget(_secondary_btn(
            _("\u2197 GitHub"),
            lambda: _open_url("https://github.com/sanjayadanushka712")))
        actions.addWidget(_secondary_btn(
            _("\u2197 Wiki"),
            lambda: _open_url(_WIKI_URL)))
        actions.addStretch()
        lay.addLayout(actions)
        return card

    def _sponsors_card(self):
        """The sponsor roll — the first entry is the first sponsor."""
        card, lay = _icon_card(_("Sponsors"), _ICON_HEART, f"{Colors.GOLD}")

        sub = QLabel(_("The people who keep NeoArch afloat."))
        sub.setWordWrap(True)
        sub.setStyleSheet(
            f"font-size: {Fonts.SM}; color: {Colors.TEXT_3};"
            " background: transparent; border: none;")
        lay.addWidget(sub)

        for index, sponsor in enumerate(_SPONSORS):
            if index:
                lay.addWidget(_sep())
            lay.addLayout(_sponsor_row(sponsor, index == 0))
        return card

    def _support_card(self):
        """Ways to back the project, with the coffee QR."""
        card, lay = _icon_card(_("Support NeoArch"), _ICON_COFFEE, f"{Colors.GOLD}")

        body = _card_body(
            _("NeoArch is free, open-source and developed independently by "
              "one person. If it saves you time, consider supporting its "
              "continued development."))
        body.setMaximumWidth(400)

        # Body text beside the QR, the ways to help underneath.
        top = QHBoxLayout()
        top.setSpacing(18)
        top.addWidget(body, 1)

        qr = QLabel()
        qr_path = icon_path("app/qr-code")
        qpm = QPixmap(qr_path) if os.path.exists(qr_path) else QPixmap()
        if not qpm.isNull():
            qr.setPixmap(qpm.scaled(
                112, 112, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
            qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
            qr.setStyleSheet(
                f"background: {Colors.WHITE}; border-radius: {Radii.MD}px;"
                " padding: 8px;")
            qr_frame = QVBoxLayout()
            qr_frame.setSpacing(6)
            qr_frame.addWidget(qr, 0, Qt.AlignmentFlag.AlignCenter)
            cap = QLabel(_("Scan to buy me a coffee"))
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cap.setStyleSheet(
                f"font-size: {Fonts.XS}; color: {Colors.TEXT_3};"
                " background: transparent; border: none;")
            qr_frame.addWidget(cap)
        else:
            note = QLabel(
                _("Coffee fund \u2615\nEvery cup keeps development going."))
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            note.setWordWrap(True)
            note.setStyleSheet(
                f"font-size: {Fonts.SM}; color: {Colors.TEXT_2};"
                f" background: {Colors.ACCENT_SOFT};"
                f" border-radius: {Radii.MD}px; padding: 14px;")
            qr_frame = QVBoxLayout()
            qr_frame.addWidget(note)

        top.addLayout(qr_frame, 0)
        lay.addLayout(top)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        bmc_icon = icon_path("ui/buymeacoffee")
        for label, url, color, bg, border, hover, button_icon in [
            (_("\u2665  GitHub Sponsors"), _SPONSORS_URL,
             Colors.RED, Colors.RED_SOFT, Colors.RED_BORDER,
             Colors.RED_30, None),
            (_("Buy Me a Coffee"), _BUYMEACOFFEE_URL,
             Colors.GOLD, Colors.GOLD_SOFT, Colors.GOLD_BORDER,
             Colors.GOLD_BORDER, bmc_icon),
        ]:
            b = QPushButton(label)
            b.setFixedHeight(34)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if button_icon and os.path.exists(button_icon):
                b.setIcon(QIcon(render_pixmap(button_icon, 15, Colors.WHITE)))
                b.setIconSize(QSize(15, 15))
            b.setStyleSheet(f"""
                QPushButton {{
                    background: {bg};
                    color: {color};
                    border: 1px solid {border};
                    border-radius: {Radii.MD}px;
                    padding: 0 16px;
                    font-size: {Fonts.BASE};
                    font-weight: {Fonts.SEMI};
                }}
                QPushButton:hover {{
                    background: {hover};
                }}
            """)
            b.clicked.connect(lambda checked=False, u=url: _open_url(u))
            btn_row.addWidget(b)
        btn_row.addStretch()
        lay.addLayout(btn_row)
        return card

    def _involve_card(self):
        """Links for people who want to contribute."""
        card = _card()
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 6, 20, 6)
        lay.setSpacing(0)

        links = (
            (_("Contributing guide"),
             f"{_REPO_URL}?tab=contributing-ov-file"),
            (_("Report an issue"), f"{_REPO_URL}/issues"),
            (_("Project wiki"), _WIKI_URL),
        )
        for index, (title, url) in enumerate(links):
            if index:
                lay.addWidget(_sep())
            row = QHBoxLayout()
            row.setSpacing(12)
            lbl = QLabel(title)
            lbl.setStyleSheet(
                f"font-size: {Fonts.BASE}; font-weight: {Fonts.MEDIUM};"
                f" color: {Colors.TEXT}; background: transparent; border: none;")
            row.addWidget(lbl)
            row.addStretch()
            row.addWidget(_link_btn(
                _("Open") + " \u2197",
                lambda checked=False, u=url: _open_url(u)))
            wrap = QWidget()
            wrap.setStyleSheet("background: transparent;")
            wrap.setLayout(row)
            lay.addWidget(wrap)
        return card


# ── Main AboutTab ──────────────────────────────────────────────────

class AboutTab(QWidget):
    """Full-page About view — mirrors Settings left-sidebar layout."""

    def __init__(self, main_app, parent=None):
        super().__init__(parent)
        self.main_app = main_app
        self._nav_btns = []
        self._init_ui()

    def _make_nav_btn(self, label, index):
        btn = _AlertNavButton(label)
        btn.clicked.connect(lambda _, i=index: self._switch_tab(i))
        self._nav_btns.append(btn)
        return btn

    def set_dep_alert(self, required, optional=()):
        """Dot on the Diagnostics nav in the About sidebar.

        Red when required or recommended dependencies are missing; green
        for optional integrations the user has not seen yet. Once
        Diagnostics has shown them, only newly missing optional integrations
        re-arm the dot.
        """
        state = "error" if required else ("warn" if optional else None)
        if len(self._nav_btns) > 3:
            self._nav_btns[3].set_alert(state)

    def show_diagnostics(self):
        self._switch_tab(3)
        # Force a fresh dependency check regardless of showEvent timing
        diag = self._stack.widget(3)
        if hasattr(diag, "_refresh_deps"):
            QTimer.singleShot(0, diag._refresh_deps)

    def _switch_tab(self, index):
        self._stack.setCurrentIndex(index)
        for i, b in enumerate(self._nav_btns):
            b.setChecked(i == index)

    def _init_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ── Left nav sidebar (identical to Settings) ──
        sidebar = QFrame()
        sidebar.setObjectName("aboutSidebar")
        sidebar.setMinimumWidth(250)
        sidebar.setMaximumWidth(268)
        sidebar.setStyleSheet(f"""
            QFrame#aboutSidebar {{
                background-color: {Colors.BG};
                border-right: 1px solid {Colors.BORDER};
            }}
            QPushButton {{
                text-align: left;
                padding: 10px 16px;
                border: none;
                background-color: transparent;
                color: {Colors.TEXT_2};
                font-size: {Fonts.BASE};
                font-weight: {Fonts.MEDIUM};
                border-radius: {Radii.MD}px;
                margin: 1px 8px;
            }}
            QPushButton:hover {{
                background-color: {Colors.BORDER};
                color: {Colors.TEXT};
            }}
            QPushButton:checked {{
                background-color: {Colors.ACCENT_SOFT};
                color: {Colors.ACCENT};
                font-weight: {Fonts.SEMI};
            }}
        """)

        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 16, 0, 16)
        sidebar_layout.setSpacing(1)

        header = QLabel(_("ABOUT"))
        header.setStyleSheet(f"""
            color: {Colors.TEXT_3};
            font-size: {Fonts.SM};
            font-weight: {Fonts.BOLD};
            letter-spacing: 1.2px;
            padding: 6px 16px 8px 16px;
        """)
        sidebar_layout.addWidget(header)

        tab_labels = [
            _("Overview"),
            _("Release Notes"),
            _("Documentation"),
            _("Diagnostics"),
            _("Community"),
        ]
        for i, label in enumerate(tab_labels):
            sidebar_layout.addWidget(self._make_nav_btn(label, i))

        sidebar_layout.addStretch()

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(16, 4, 16, 8)
        meta_row.setSpacing(0)

        meta_label = QLabel(_("NeoArch {version} \u00b7").format(version=APP_VERSION))
        meta_label.setStyleSheet(
            f"color: {Colors.TEXT_3}; font-size: {Fonts.XS};"
            f" font-weight: {Fonts.MEDIUM};"
            " background: transparent; border: none;")
        meta_row.addWidget(meta_label)

        meta_row.addSpacing(8)

        ed_badge = QLabel(APP_EDITION)
        ed_badge.setStyleSheet(f"""
            color: {Colors.ACCENT};
            background-color: {Colors.ACCENT_08};
            border: 1px solid {Colors.ACCENT_18};
            font-size: {Fonts.XS};
            font-weight: {Fonts.SEMI};
            letter-spacing: 0.3px;
            padding: 2px 7px;
            border-radius: 6px;
        """)
        ed_badge.setFixedHeight(16)
        meta_row.addWidget(ed_badge)

        meta_row.addStretch()
        sidebar_layout.addLayout(meta_row)

        root.addWidget(sidebar)

        # ── Right content ──
        content = QFrame()
        content.setObjectName("aboutContent")
        content.setStyleSheet(
            f"QFrame#aboutContent {{ background-color: {Colors.BG}; }}")

        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(32, 28, 32, 28)
        content_layout.setSpacing(0)

        self._stack = QStackedWidget()
        tabs = [
            _OverviewTab(), _ReleaseNotesTab(), _DocumentationTab(),
            _DiagnosticsTab(self.main_app), _CommunityTab(),
        ]
        for w in tabs:
            self._stack.addWidget(w)
        content_layout.addWidget(self._stack)

        root.addWidget(content, 1)

        self._switch_tab(0)
