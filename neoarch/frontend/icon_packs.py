"""User-selectable icon packs for NeoArch.

An icon pack is a directory containing ``iconpack.json`` plus SVG files using
the same relative layout as ``assets/icons`` (``ui/search.svg``,
``sources/pacman.svg``, ...).  Files a pack does not provide fall back to the
bundled NeoArch Classic set, so partial packs are safe.

Packs are discovered in the same spirit as themes: built-in packs ship in
``assets/iconpacks`` and user packs can be dropped into
``~/.local/share/neoarch/iconpacks`` or ``~/.config/neoarch/iconpacks``.
Later directories win, so a user pack can override a built-in with the same
``id``.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, Optional

from neoarch.resources.paths import ASSETS_DIR, ICONS_DIR

__all__ = [
    "AUTO_PACK_ID",
    "BUILTIN_PACK_ID",
    "BUILTIN_PACK_DIR",
    "ICONPACK_DIRS",
    "PACKS",
    "active_icon_pack_id",
    "available_icon_packs",
    "get_icon_pack",
    "icon_pack_path",
    "icon_pack_search_paths",
    "load_icon_packs",
    "reload_icon_packs",
    "resolve_icon_pack",
    "set_icon_pack",
]

AUTO_PACK_ID = "auto"
BUILTIN_PACK_ID = "neoarch-classic"
BUILTIN_PACK_DIR = ASSETS_DIR / "iconpacks"
_PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def icon_pack_search_paths() -> list[Path]:
    """Return icon-pack directories in increasing priority order."""
    return [
        BUILTIN_PACK_DIR,
        Path.home() / ".local" / "share" / "neoarch" / "iconpacks",
        Path.home() / ".config" / "neoarch" / "iconpacks",
    ]


ICONPACK_DIRS = icon_pack_search_paths()


def _builtin_pack() -> dict:
    """Describe the always-available bundled icon set."""
    return {
        "id": BUILTIN_PACK_ID,
        "name": "NeoArch Classic",
        "description": "The outline icons bundled with NeoArch.",
        "author": "NeoArch",
        "license": "GPL-3.0-or-later",
        "tint": "theme",
        "dir": ICONS_DIR,
        "builtin": True,
    }


def _read_pack(entry: Path) -> Optional[dict]:
    """Load and validate one pack directory, or return ``None``."""
    manifest = entry / "iconpack.json"
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    pack_id = str(data.get("id") or entry.name).strip().lower()
    pack_id = re.sub(r"\s+", "-", pack_id)
    if not _PACK_ID_RE.match(pack_id) or pack_id == BUILTIN_PACK_ID:
        return None

    tint = str(data.get("tint") or "theme").strip().lower()
    if tint not in ("theme", "none"):
        tint = "theme"

    return {
        "id": pack_id,
        "name": str(data.get("name") or pack_id).strip() or pack_id,
        "description": str(data.get("description") or "").strip(),
        "author": str(data.get("author") or "").strip(),
        "license": str(data.get("license") or "").strip(),
        "tint": tint,
        "dir": entry,
        "builtin": False,
    }


def load_icon_packs(paths: Optional[Iterable] = None) -> Dict[str, dict]:
    """Load every valid pack under *paths* (default: the search path)."""
    packs: Dict[str, dict] = {}
    roots = ICONPACK_DIRS if paths is None else paths
    for root in roots:
        root = Path(root)
        try:
            entries = sorted(p for p in root.iterdir() if p.is_dir())
        except OSError:
            continue
        for entry in entries:
            pack = _read_pack(entry)
            if pack is not None:
                packs[pack["id"]] = pack
    return packs


PACKS: Dict[str, dict] = load_icon_packs()
_active_id = BUILTIN_PACK_ID


def available_icon_packs() -> Dict[str, dict]:
    """Return the built-in pack plus every discovered pack."""
    packs = {BUILTIN_PACK_ID: _builtin_pack()}
    packs.update(PACKS)
    return packs


def get_icon_pack(pack_id: str) -> Optional[dict]:
    """Return a pack descriptor by id, or ``None`` when it is unknown."""
    value = str(pack_id or "")
    if value == BUILTIN_PACK_ID:
        return _builtin_pack()
    return PACKS.get(value)


def active_icon_pack_id() -> str:
    """Return the id of the pack currently used for icon lookups."""
    return _active_id


def _safe_relative(relative: str) -> Optional[str]:
    """Normalise a relative icon path and reject traversal attempts."""
    rel = str(relative or "").replace("\\", "/").strip()
    if not rel:
        return None
    parts = [part for part in rel.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        return None
    if ":" in parts[0]:
        return None
    return "/".join(parts)


def _is_within(root: Path, candidate: Path) -> bool:
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def icon_pack_path(pack_id: str, relative: str) -> str:
    """Absolute path for *relative* in *pack_id*, falling back to bundled."""
    rel = _safe_relative(relative)
    if rel is None:
        return str(ICONS_DIR)
    pack = get_icon_pack(pack_id)
    if pack is not None and not pack.get("builtin"):
        root = Path(pack["dir"])
        candidate = root / rel
        if candidate.is_file() and _is_within(root, candidate):
            return str(candidate)
    return str(ICONS_DIR / rel)


def set_icon_pack(pack_id: str) -> str:
    """Make *pack_id* active, clearing rendered-icon caches."""
    global _active_id
    pack = get_icon_pack(pack_id)
    _active_id = pack["id"] if pack is not None else BUILTIN_PACK_ID
    registry = sys.modules.get("neoarch.frontend.icon_registry")
    clear = getattr(registry, "clear_icon_cache", None)
    if callable(clear):
        clear()
    return _active_id


def resolve_icon_pack(setting: Optional[str],
                      theme_id: Optional[str] = None) -> str:
    """Resolve the saved setting (``auto`` means "follow the theme")."""
    value = str(setting or AUTO_PACK_ID).strip()
    if value and value != AUTO_PACK_ID:
        return value if get_icon_pack(value) is not None else BUILTIN_PACK_ID
    if theme_id:
        try:
            from neoarch.frontend.themes import THEMES
            theme = THEMES.get(theme_id) or {}
            preferred = str(theme.get("icon_pack") or "").strip()
            if preferred and get_icon_pack(preferred) is not None:
                return preferred
        except Exception:
            pass
    return BUILTIN_PACK_ID


def reload_icon_packs(paths: Optional[Iterable] = None) -> Dict[str, dict]:
    """Re-scan the pack directories and return the new mapping."""
    global PACKS
    PACKS = load_icon_packs(paths)
    # Re-apply the active pack (or fall back if it disappeared) and drop
    # cached renders so edited SVG files are picked up immediately.
    set_icon_pack(_active_id)
    return PACKS
