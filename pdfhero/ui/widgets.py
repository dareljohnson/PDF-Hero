"""Reusable UI atoms for PDFHero."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Callable, Optional

import flet as ft

from .theme import RADIUS_MD, Palette, hex_rgba

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


@lru_cache(maxsize=None)
def asset_bytes(name: str) -> bytes:
    """Read a bundled asset once and keep its bytes for embedding in controls."""
    return (ASSETS_DIR / name).read_bytes()


def asset_path(name: str) -> str:
    """Filesystem path of a bundled asset (for the OS window icon)."""
    return str(ASSETS_DIR / name)


def brand_logo(p: Palette, size: float = 30, with_wordmark: bool = True) -> ft.Control:
    """The PDFHero mark, optionally followed by the wordmark."""
    mark = ft.Image(src=asset_bytes("icon_64.png"), width=size, height=size, filter_quality=ft.FilterQuality.HIGH)
    if not with_wordmark:
        return mark
    wordmark = ft.Text(
        spans=[
            ft.TextSpan("PDF", style=ft.TextStyle(color=p.text, weight=ft.FontWeight.W_800)),
            ft.TextSpan("Hero", style=ft.TextStyle(color=p.primary, weight=ft.FontWeight.W_800)),
        ],
        size=max(17, size * 0.62),
    )
    return ft.Row(controls=[mark, wordmark], spacing=9, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER)


def icon_btn(
    p: Palette,
    icon: str,
    on_click: Optional[Callable] = None,
    *,
    tooltip: Optional[str] = None,
    size: float = 20,
    icon_size: float = 20,
    color: Optional[str] = None,
    bgcolor: Optional[str] = None,
    hover_color: Optional[str] = None,
    disabled: bool = False,
    selected: bool = False,
    selected_bg: Optional[str] = None,
    selected_color: Optional[str] = None,
    width: float = 36,
    height: float = 36,
    radius: int = 10,
    icon_rotated: Optional[float] = None,
) -> ft.IconButton:
    """A compact, consistently styled icon button with hover feedback."""
    btn = ft.IconButton(
        icon=icon,
        icon_size=icon_size,
        icon_color=(selected_color or p.primary) if selected else (color or p.text_secondary),
        bgcolor=(selected_bg or p.primary_soft) if selected else bgcolor,
        tooltip=tooltip,
        on_click=on_click,
        disabled=disabled,
        width=width,
        height=height,
        padding=0,
        hover_color=hover_color or (p.surface_hover if not selected else p.primary_soft),
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=radius),
            padding=0,
            animation_duration=120,
        ),
    )
    if icon_rotated is not None:
        btn.icon = ft.Icon(icon=icon, size=icon_size, rotate=ft.Rotate(icon_rotated, alignment=ft.Alignment.CENTER))
    return btn


def v_divider(p: Palette, height: float = 22) -> ft.Container:
    return ft.Container(width=1, height=height, bgcolor=p.border, margin=ft.Padding.symmetric(horizontal=4))


def h_divider(p: Palette, height: float = 1) -> ft.Container:
    return ft.Container(height=height, bgcolor=p.border)


def badge(p: Palette, text: str, *, bgcolor: Optional[str] = None, color: Optional[str] = None,
          size: float = 11, padding_h: float = 8, padding_v: float = 3, icon: Optional[str] = None,
          radius: int = 999) -> ft.Container:
    """Small rounded label used for counts, statuses and metadata chips."""
    children: list[ft.Control] = []
    if icon:
        children.append(ft.Icon(icon, size=size + 2, color=color or p.text_secondary))
    children.append(
        ft.Text(text, size=size, weight=ft.FontWeight.W_600, color=color or p.text_secondary, no_wrap=True)
    )
    return ft.Container(
        content=ft.Row(children, spacing=4, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        bgcolor=bgcolor or p.surface_alt,
        padding=ft.Padding.symmetric(horizontal=padding_h, vertical=padding_v),
        border_radius=radius,
    )


def primary_button(
    p: Palette,
    text: str,
    on_click: Callable,
    *,
    icon: Optional[str] = None,
    height: float = 42,
    padding_h: float = 20,
    expand: bool = False,
) -> ft.Control:
    """The main call-to-action button (filled brand colour)."""
    content: list[ft.Control] = []
    if icon:
        content.append(ft.Icon(icon, size=18, color=p.on_primary))
    content.append(ft.Text(text, size=14, weight=ft.FontWeight.W_600, color=p.on_primary))
    return ft.Container(
        height=height,
        expand=expand,
        on_click=on_click,
        ink=True,
        border_radius=RADIUS_MD,
        bgcolor=p.primary_fill,
        padding=ft.Padding.symmetric(horizontal=padding_h),
        alignment=ft.Alignment.CENTER,
        content=ft.Row(content, spacing=8, tight=True, alignment=ft.MainAxisAlignment.CENTER,
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
        shadow=ft.BoxShadow(blur_radius=16, offset=ft.Offset(0, 5), color=hex_rgba(p.primary, 0.30)),
    )


def ghost_button(
    p: Palette,
    text: str,
    on_click: Callable,
    *,
    icon: Optional[str] = None,
    height: float = 38,
    padding_h: float = 14,
    bgcolor: Optional[str] = None,
    color: Optional[str] = None,
    border: Optional[str] = None,
    tooltip: Optional[str] = None,
) -> ft.Control:
    """Secondary button: subtle surface, hover highlight, optional leading icon."""
    fg = color or p.text
    children: list[ft.Control] = []
    if icon:
        children.append(ft.Icon(icon, size=17, color=fg))
    children.append(ft.Text(text, size=13, weight=ft.FontWeight.W_600, color=fg, no_wrap=True))
    control = ft.Container(
        height=height,
        on_click=on_click,
        ink=True,
        tooltip=tooltip,
        border_radius=RADIUS_MD,
        bgcolor=bgcolor or p.surface_alt,
        border=ft.Border.all(1, border) if border else None,
        padding=ft.Padding.symmetric(horizontal=padding_h),
        alignment=ft.Alignment.CENTER,
        content=ft.Row(children, spacing=7, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )
    return control


def menu_item(
    p: Palette,
    label: str,
    on_click: Callable,
    *,
    icon: Optional[str] = None,
    shortcut: Optional[str] = None,
    selected: bool = False,
    danger: bool = False,
    width: float = 236,
) -> ft.PopupMenuItem:
    """A popup menu row with optional icon, shortcut hint and selected check.

    Flet's ``PopupMenuButton`` only accepts ``ft.PopupMenuItem`` entries (the
    ``MenuItemButton`` control belongs to ``MenuBar``/``SubmenuButton``), so
    the row content — icon, label, shortcut and check mark — is composed
    inside :attr:`PopupMenuItem.content`.
    """
    fg = p.danger if danger else p.text
    row_items: list[ft.Control] = []
    if icon:
        row_items.append(
            ft.Icon(
                icon,
                size=18,
                color=p.danger if danger else (p.primary if selected else p.text_secondary),
            )
        )
        row_items.append(ft.Container(width=2))
    row_items.append(ft.Text(label, size=13, color=fg, weight=ft.FontWeight.W_500, no_wrap=True))
    row_items.append(ft.Container(expand=True))
    if shortcut:
        row_items.append(ft.Text(shortcut, size=11.5, color=p.text_muted, no_wrap=True))
    if selected:
        row_items.append(ft.Icon(ft.Icons.CHECK_ROUNDED, size=17, color=p.primary))
    return ft.PopupMenuItem(
        content=ft.Container(
            width=width,
            content=ft.Row(row_items, spacing=6, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        ),
        height=38,
        padding=ft.Padding.symmetric(horizontal=10, vertical=0),
        on_click=on_click,
    )


def menu_button(
    p: Palette,
    items: list[ft.PopupMenuItem],
    *,
    icon: Optional[str] = None,
    content: Optional[ft.Control] = None,
    tooltip: Optional[str] = None,
    icon_size: float = 20,
    icon_color: Optional[str] = None,
    width: Optional[float] = None,
    height: Optional[float] = None,
    bgcolor: Optional[str] = None,
    on_open: Optional[Callable] = None,
) -> ft.PopupMenuButton:
    """A ⋮-style popup menu styled to match the palette."""
    return ft.PopupMenuButton(
        icon=icon,
        content=content,
        tooltip=tooltip,
        items=items,
        icon_size=icon_size,
        icon_color=icon_color or p.text_secondary,
        width=width,
        height=height,
        bgcolor=bgcolor,
        elevation=10,
        padding=6,
        shape=ft.RoundedRectangleBorder(radius=RADIUS_MD + 2),
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=10),
            padding=0,
            overlay_color={ft.ControlState.HOVERED: p.surface_hover, ft.ControlState.PRESSED: p.surface_alt},
        ),
        on_open=on_open,
    )


def show_snack(
    page: ft.Page,
    p: Palette,
    message: str,
    *,
    error: bool = False,
    info: bool = False,
    icon: Optional[str] = None,
) -> None:
    """Show a floating toast-style snackbar (success, info or error accent)."""
    if error:
        accent = p.danger
        glyph = icon or ft.Icons.ERROR_OUTLINE_ROUNDED
    elif info:
        accent = p.primary
        glyph = icon or ft.Icons.INFO_OUTLINE_ROUNDED
    else:
        accent = p.success
        glyph = icon or ft.Icons.CHECK_CIRCLE_ROUNDED
    snack = ft.SnackBar(
        content=ft.Row(
            controls=[
                ft.Icon(glyph, size=19, color=accent),
                ft.Text(message, size=13, color=p.text, weight=ft.FontWeight.W_500),
            ],
            spacing=10,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        bgcolor=p.surface_raised,
        elevation=8,
        behavior=ft.SnackBarBehavior.FLOATING,
        shape=ft.RoundedRectangleBorder(radius=RADIUS_MD, side=ft.BorderSide(1, p.border)),
        duration=2600,
        margin=ft.Padding.only(left=24, right=24, bottom=18),
        padding=ft.Padding.symmetric(horizontal=16, vertical=12),
        dismiss_direction=ft.DismissDirection.DOWN,
    )
    page.show_dialog(snack)


def soft_shadow(p: Palette, blur: float = 24, y: float = 8, alpha: float = 0.12) -> list[ft.BoxShadow]:
    return [ft.BoxShadow(blur_radius=blur, offset=ft.Offset(0, y), color=hex_rgba(p.page_shadow, alpha))]
