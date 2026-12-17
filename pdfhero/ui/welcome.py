"""Welcome screen: hero call-to-action, recent files and feature highlights."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import flet as ft

from .. import APP_LICENSE, __version__
from ..core.formatting import human_size, relative_time
from .theme import hex_rgba
from .widgets import asset_bytes, brand_logo, ghost_button, icon_btn, primary_button

if TYPE_CHECKING:  # pragma: no cover
    from .app import PDFHeroApp

MAX_RECENT_CARDS = 6


def _hero(app: "PDFHeroApp") -> ft.Control:
    p = app.palette
    icon = ft.Container(
        width=104,
        height=104,
        border_radius=28,
        bgcolor=p.surface,
        alignment=ft.Alignment.CENTER,
        shadow=[
            ft.BoxShadow(blur_radius=38, offset=ft.Offset(0, 16), color=hex_rgba(p.primary, 0.34)),
            ft.BoxShadow(blur_radius=6, offset=ft.Offset(0, 2), color=hex_rgba(p.page_shadow, 0.10)),
        ],
        content=ft.Image(src=asset_bytes("icon_256.png"), width=92, height=92, filter_quality=ft.FilterQuality.HIGH),
    )
    return ft.Column(
        controls=[
            icon,
            ft.Container(height=10),
            ft.Text("Read PDFs beautifully.", size=36, weight=ft.FontWeight.W_800, color=p.text,
                    text_align=ft.TextAlign.CENTER),
            ft.Container(
                width=560,
                content=ft.Text(
                    "A fast, private PDF reader for your desktop. Crisp pages, instant search, thumbnails, outlines and "
                    "reading tones — everything works offline.",
                    size=15,
                    color=p.text_secondary,
                    text_align=ft.TextAlign.CENTER,
                    style=ft.TextStyle(height=1.5),
                ),
            ),
            ft.Container(height=14),
            ft.Row(
                controls=[
                    primary_button(p, "Open PDF", app.pick_file, icon=ft.Icons.FOLDER_OPEN_ROUNDED, height=48, padding_h=26),
                    ghost_button(
                        p,
                        "Help & shortcuts",
                        app.show_help,
                        icon=ft.Icons.KEYBOARD_OUTLINED,
                        height=48,
                        padding_h=18,
                        color=p.text_secondary,
                        bgcolor=p.surface,
                        border=p.border,
                    ),
                ],
                spacing=12,
                alignment=ft.MainAxisAlignment.CENTER,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Container(height=4),
            ft.Text("or press Ctrl+O · double-click any PDF opened with PDFHero", size=12, color=p.text_muted),
        ],
        spacing=10,
        tight=True,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )


def _recent_card(app: "PDFHeroApp", entry: dict) -> ft.Control:
    p = app.palette
    path = normalize_recent_path(entry.get("path", ""))
    exists = bool(path) and os.path.isfile(path)
    name = Path(path).name if path else str(entry.get("path", ""))
    title = str(entry.get("title") or Path(name).stem)
    parent = str(Path(path).parent) if path else ""
    pages = int(entry.get("pages") or 0)
    size = int(entry.get("size") or 0)
    opened = relative_time(entry.get("opened", ""))
    last_page = int(entry.get("last_page") or 0)

    meta_parts: list[str] = []
    if opened:
        meta_parts.append(opened)
    if pages:
        meta_parts.append(f"{pages} page{'s' if pages != 1 else ''}")
    if size:
        meta_parts.append(human_size(size))
    if exists:
        meta = " · ".join(meta_parts) + (f" · {parent}" if parent else "")
    else:
        meta = f"File not found · {parent}" if parent else "File not found"

    trailing: list[ft.Control] = []
    if exists and last_page > 0:
        trailing.append(
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=9, vertical=4),
                border_radius=999,
                bgcolor=p.primary_soft,
                content=ft.Text(f"Resume p. {last_page + 1}", size=11, weight=ft.FontWeight.W_600, color=p.on_primary_soft),
            )
        )
    trailing.append(
        icon_btn(
            p,
            ft.Icons.CLOSE_ROUNDED,
            lambda e, pth=path: app.remove_recent(pth),
            tooltip="Remove from recent files",
            icon_size=16,
            width=30,
            height=30,
            color=p.text_muted,
        )
    )

    leading = ft.Container(
        width=42,
        height=42,
        border_radius=12,
        bgcolor=p.primary_soft if exists else p.danger_soft,
        alignment=ft.Alignment.CENTER,
        content=ft.Icon(
            ft.Icons.PICTURE_AS_PDF_ROUNDED if exists else ft.Icons.LINK_OFF_ROUNDED,
            size=21,
            color=p.primary if exists else p.danger,
        ),
    )
    text_block = ft.Column(
        controls=[
            ft.Text(title if exists else f"{title} (missing)", size=13.5, weight=ft.FontWeight.W_600,
                    color=p.text if exists else p.text_secondary, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
            ft.Text(meta, size=11.5, color=p.text_muted, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
        ],
        spacing=2,
        tight=True,
        expand=True,
    )
    return ft.Container(
        bgcolor=p.surface,
        border=ft.Border.all(1, p.border),
        border_radius=14,
        padding=ft.Padding.only(left=12, right=8, top=9, bottom=9),
        ink=True,
        on_click=lambda e, pth=path: app.open_recent(pth),
        tooltip=path,
        shadow=[ft.BoxShadow(blur_radius=14, offset=ft.Offset(0, 4), color=hex_rgba(p.page_shadow, 0.07 if not p.dark else 0.30))],
        content=ft.Row(
            controls=[leading, text_block, *trailing],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def normalize_recent_path(path: str) -> str:
    """Best-effort absolute path for display; keeps the original if resolution fails."""
    if not path:
        return ""
    try:
        return str(Path(path).expanduser().resolve())
    except OSError:
        return path


def _recents(app: "PDFHeroApp") -> ft.Control:
    p = app.palette
    entries = app.settings.recents[:MAX_RECENT_CARDS]
    header = ft.Row(
        controls=[
            ft.Text("Recent files", size=15, weight=ft.FontWeight.W_700, color=p.text),
            ft.Container(
                padding=ft.Padding.symmetric(horizontal=8, vertical=2),
                border_radius=999,
                bgcolor=p.surface_alt,
                content=ft.Text(str(len(app.settings.recents)), size=11, weight=ft.FontWeight.W_600, color=p.text_secondary),
            ),
            ft.Container(expand=True),
            ghost_button(
                p,
                "Clear all",
                app.confirm_clear_recents,
                icon=ft.Icons.DELETE_SWEEP_OUTLINED,
                height=30,
                padding_h=10,
                bgcolor="#00000000",
                color=p.text_secondary,
            ),
        ],
        spacing=8,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    cards = [_recent_card(app, entry) for entry in entries]
    return ft.Container(
        width=760,
        margin=ft.Padding.only(top=40),
        content=ft.Column(controls=[header, *cards], spacing=8),
    )


def _feature_chip(app: "PDFHeroApp", icon: str, text: str) -> ft.Control:
    p = app.palette
    return ft.Container(
        padding=ft.Padding.symmetric(horizontal=12, vertical=8),
        border_radius=12,
        bgcolor=p.surface,
        border=ft.Border.all(1, p.border),
        content=ft.Row(
            controls=[
                ft.Icon(icon, size=16, color=p.primary),
                ft.Text(text, size=12, weight=ft.FontWeight.W_500, color=p.text_secondary),
            ],
            spacing=7,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def _features(app: "PDFHeroApp") -> ft.Control:
    chips = [
        _feature_chip(app, ft.Icons.WIFI_OFF_ROUNDED, "Works fully offline"),
        _feature_chip(app, ft.Icons.BOLT_ROUNDED, "Crisp, lazy page rendering"),
        _feature_chip(app, ft.Icons.SEARCH_ROUNDED, "Instant full-text search"),
        _feature_chip(app, ft.Icons.BOOKMARK_ROUNDED, "Bookmarks & reading progress"),
        _feature_chip(app, ft.Icons.CONTRAST_ROUNDED, "Paper, sepia & night tones"),
        _feature_chip(app, ft.Icons.SLIDESHOW_ROUNDED, "Presentation mode"),
    ]
    return ft.Container(
        width=760,
        margin=ft.Padding.only(top=34),
        content=ft.Row(controls=chips, wrap=True, spacing=10, run_spacing=10, alignment=ft.MainAxisAlignment.CENTER),
    )


def build_welcome(app: "PDFHeroApp") -> ft.Control:
    """Build the full welcome screen."""
    p = app.palette
    header = ft.Container(
        height=64,
        padding=ft.Padding.only(left=28, right=20),
        content=ft.Row(
            controls=[
                brand_logo(p, 32),
                ft.Container(expand=True),
                icon_btn(
                    p,
                    ft.Icons.DARK_MODE_ROUNDED if not app.dark else ft.Icons.LIGHT_MODE_ROUNDED,
                    app.toggle_theme,
                    tooltip="Switch to dark theme" if not app.dark else "Switch to light theme",
                    width=38,
                    height=38,
                ),
                icon_btn(p, ft.Icons.HELP_OUTLINE_ROUNDED, app.show_help, tooltip="Help & Guide (F1)", width=38, height=38),
                icon_btn(p, ft.Icons.INFO_OUTLINE_ROUNDED, app.show_about, tooltip="About PDFHero", width=38, height=38),
            ],
            spacing=4,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )

    blocks: list[ft.Control] = [ft.Container(height=8), _hero(app)]
    if app.settings.recents:
        blocks.append(_recents(app))
    blocks.append(_features(app))
    blocks.append(
        ft.Container(
            margin=ft.Padding.only(top=16),
            content=ghost_button(
                p,
                "Make PDFHero the default PDF viewer",
                app.make_default_viewer,
                icon=ft.Icons.STAR_ROUNDED,
                height=34,
                padding_h=12,
                bgcolor="#00000000",
                color=p.text_secondary,
                tooltip="Register PDFHero as your default PDF viewer",
            ),
        )
    )
    blocks.append(
        ft.Container(
            margin=ft.Padding.only(top=28, bottom=18),
            content=ft.Text(
                f"PDFHero {__version__} · Free & open source · {APP_LICENSE}",
                size=11.5,
                color=p.text_muted,
            ),
        )
    )
    body = ft.Container(
        expand=True,
        alignment=ft.Alignment.TOP_CENTER,
        content=ft.Column(
            controls=blocks,
            scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=0,
        ),
    )
    return ft.Container(
        expand=True,
        bgcolor=p.bg,
        content=ft.Column(controls=[header, body], spacing=0, expand=True),
    )
