"""Persistent user settings: theme, view preferences, recents and bookmarks.

Stored as a single JSON document in the platform's per-user configuration
directory.  Every write is atomic (temp file + replace) and failures are
swallowed so a read-only or full disk can never crash the viewer.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

APP_DIR_NAME = "PDFHero"
MAX_RECENTS = 12
VALID_TABS = ("pages", "outline", "saved", "search")
VALID_TONES = ("paper", "sepia", "night")
VALID_ZOOM_MODES = ("fit_width", "fit_page", "custom")


def config_dir() -> Path:
    """Return the per-user config directory, honouring ``PDFHERO_CONFIG_DIR``."""
    override = os.environ.get("PDFHERO_CONFIG_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_DIR_NAME


def normalize_path(path: str | os.PathLike[str]) -> str:
    """Absolute, normalized path string used as a key for recents/bookmarks."""
    try:
        return str(Path(path).expanduser().resolve())
    except OSError:
        return os.path.abspath(os.path.expanduser(str(path)))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _as_float(value: Any, default: float = 1.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if result > 0 else default


class Settings:
    """In-memory settings model with JSON persistence."""

    def __init__(self, path: Optional[Path] = None) -> None:
        self.path: Path = Path(path) if path else config_dir() / "settings.json"
        self.theme: str = "auto"  # "auto" | "light" | "dark"
        self.sidebar_open: bool = True
        self.sidebar_tab: str = "pages"
        self.tone: str = "paper"  # "paper" | "sepia" | "night"
        self.zoom_mode: str = "fit_width"  # "fit_width" | "fit_page" | "custom"
        self.zoom: float = 1.0
        self.last_dir: str = ""
        self.recents: list[dict[str, Any]] = []
        self.bookmarks: dict[str, list[dict[str, Any]]] = {}

    # ------------------------------------------------------------------ load/save
    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Settings":
        """Load settings from ``path`` (or the default location), tolerating corruption."""
        settings = cls(path)
        try:
            raw = json.loads(settings.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return settings
        except (OSError, ValueError):
            logger.warning("Could not read settings file %s; using defaults", settings.path)
            return settings
        if not isinstance(raw, dict):
            return settings
        settings._apply(raw)
        return settings

    def _apply(self, raw: dict[str, Any]) -> None:
        theme = raw.get("theme", "auto")
        self.theme = theme if theme in ("auto", "light", "dark") else "auto"
        self.sidebar_open = bool(raw.get("sidebar_open", True))
        tab = raw.get("sidebar_tab", "pages")
        self.sidebar_tab = tab if tab in VALID_TABS else "pages"
        tone = raw.get("tone", "paper")
        self.tone = tone if tone in VALID_TONES else "paper"
        mode = raw.get("zoom_mode", "fit_width")
        self.zoom_mode = mode if mode in VALID_ZOOM_MODES else "fit_width"
        self.zoom = min(6.0, max(0.25, _as_float(raw.get("zoom"), 1.0)))
        last_dir = raw.get("last_dir", "")
        self.last_dir = last_dir if isinstance(last_dir, str) else ""

        recents: list[dict[str, Any]] = []
        for item in raw.get("recents", []) or []:
            if not isinstance(item, dict) or not item.get("path"):
                continue
            recents.append(
                {
                    "path": str(item["path"]),
                    "title": str(item.get("title") or Path(str(item["path"])).stem),
                    "pages": max(0, _as_int(item.get("pages"))),
                    "size": max(0, _as_int(item.get("size"))),
                    "last_page": max(0, _as_int(item.get("last_page"))),
                    "opened": str(item.get("opened") or ""),
                }
            )
        self.recents = recents[:MAX_RECENTS]

        bookmarks: dict[str, list[dict[str, Any]]] = {}
        raw_bookmarks = raw.get("bookmarks", {})
        if isinstance(raw_bookmarks, dict):
            for key, entries in raw_bookmarks.items():
                if not isinstance(entries, list):
                    continue
                clean: list[dict[str, Any]] = []
                seen: set[int] = set()
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    page = _as_int(entry.get("page"), -1)
                    if page < 0 or page in seen:
                        continue
                    seen.add(page)
                    clean.append(
                        {
                            "page": page,
                            "label": str(entry.get("label") or f"Page {page + 1}"),
                            "created": str(entry.get("created") or ""),
                        }
                    )
                if clean:
                    bookmarks[str(key)] = sorted(clean, key=lambda b: b["page"])
        self.bookmarks = bookmarks

    def save(self) -> None:
        """Persist settings atomically; never raises for I/O problems."""
        data = {
            "version": 1,
            "theme": self.theme,
            "sidebar_open": self.sidebar_open,
            "sidebar_tab": self.sidebar_tab,
            "tone": self.tone,
            "zoom_mode": self.zoom_mode,
            "zoom": round(self.zoom, 4),
            "last_dir": self.last_dir,
            "recents": self.recents[:MAX_RECENTS],
            "bookmarks": self.bookmarks,
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = json.dumps(data, indent=2, ensure_ascii=False)
            fd, tmp_name = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=str(self.path.parent))
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.replace(tmp_name, self.path)
            except BaseException:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise
        except OSError:
            logger.warning("Could not save settings to %s", self.path, exc_info=True)

    # ------------------------------------------------------------------ recents
    def add_recent(self, path: str, title: str, pages: int, size: int, last_page: int = 0) -> None:
        """Insert or refresh a recent entry, moving it to the front."""
        key = normalize_path(path)
        self.recents = [r for r in self.recents if normalize_path(r["path"]) != key]
        self.recents.insert(
            0,
            {
                "path": key,
                "title": title or Path(key).stem,
                "pages": max(0, int(pages)),
                "size": max(0, int(size)),
                "last_page": max(0, int(last_page)),
                "opened": _now_iso(),
            },
        )
        del self.recents[MAX_RECENTS:]

    def update_recent_page(self, path: str, page: int) -> None:
        """Remember the current page of an already-recorded recent file."""
        key = normalize_path(path)
        for entry in self.recents:
            if normalize_path(entry["path"]) == key:
                entry["last_page"] = max(0, int(page))
                return

    def remove_recent(self, path: str) -> None:
        key = normalize_path(path)
        self.recents = [r for r in self.recents if normalize_path(r["path"]) != key]

    def clear_recents(self) -> None:
        self.recents = []

    # ---------------------------------------------------------------- bookmarks
    def bookmarks_for(self, path: str) -> list[dict[str, Any]]:
        """Bookmarks for ``path`` sorted by page number."""
        return list(self.bookmarks.get(normalize_path(path), []))

    def is_bookmarked(self, path: str, page: int) -> bool:
        return any(int(b["page"]) == int(page) for b in self.bookmarks_for(path))

    def add_bookmark(self, path: str, page: int, label: str) -> None:
        key = normalize_path(path)
        entries = self.bookmarks.setdefault(key, [])
        if any(int(b["page"]) == int(page) for b in entries):
            return
        entries.append({"page": int(page), "label": label, "created": _now_iso()})
        entries.sort(key=lambda b: int(b["page"]))

    def remove_bookmark(self, path: str, page: int) -> None:
        key = normalize_path(path)
        entries = self.bookmarks.get(key)
        if not entries:
            return
        remaining = [b for b in entries if int(b["page"]) != int(page)]
        if remaining:
            self.bookmarks[key] = remaining
        else:
            self.bookmarks.pop(key, None)

    def toggle_bookmark(self, path: str, page: int, label: str) -> bool:
        """Add or remove a bookmark; returns ``True`` if the page is now bookmarked."""
        if self.is_bookmarked(path, page):
            self.remove_bookmark(path, page)
            return False
        self.add_bookmark(path, page, label)
        return True
