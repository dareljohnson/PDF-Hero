"""PDFHero visual language: palettes, metrics and the Flet theme builder."""

from __future__ import annotations

from dataclasses import dataclass

import flet as ft

# --------------------------------------------------------------------------- metrics
HEADER_H = 56
TABBAR_H = 42
TOOLBAR_H = 48
STATUSBAR_H = 36
SIDEBAR_W = 304
THUMB_W = 156

RADIUS_XS = 6
RADIUS_SM = 8
RADIUS_MD = 12
RADIUS_LG = 16
RADIUS_XL = 22


@dataclass(frozen=True)
class Palette:
    """Every colour the UI uses, for one theme."""

    name: str
    dark: bool
    bg: str
    surface: str
    surface_alt: str
    surface_hover: str
    surface_raised: str
    canvas: str
    border: str
    border_strong: str
    text: str
    text_secondary: str
    text_muted: str
    primary: str
    primary_hover: str
    primary_fill: str
    on_primary: str
    primary_soft: str
    on_primary_soft: str
    accent: str
    accent_soft: str
    success: str
    warning: str
    danger: str
    danger_soft: str
    page_shadow: str
    paper: str
    shimmer: str
    scrollbar: str


LIGHT = Palette(
    name="light",
    dark=False,
    bg="#F3F5FA",
    surface="#FFFFFF",
    surface_alt="#F1F3F9",
    surface_hover="#E9ECF5",
    surface_raised="#FFFFFF",
    canvas="#E4E8F1",
    border="#E3E7F0",
    border_strong="#C9D0E0",
    text="#0F172A",
    text_secondary="#475569",
    text_muted="#8691A6",
    primary="#4F46E5",
    primary_hover="#4338CA",
    primary_fill="#4F46E5",
    on_primary="#FFFFFF",
    primary_soft="#ECEEFF",
    on_primary_soft="#3730A3",
    accent="#7C3AED",
    accent_soft="#F1EAFE",
    success="#059669",
    warning="#B45309",
    danger="#DC2626",
    danger_soft="#FEE2E2",
    page_shadow="#2A3352",  # used with alpha values
    paper="#FFFFFF",
    shimmer="#E8ECF5",
    scrollbar="#B9C1D4",
)

DARK = Palette(
    name="dark",
    dark=True,
    bg="#0B0D13",
    surface="#13161E",
    surface_alt="#1B1F2B",
    surface_hover="#232837",
    surface_raised="#1A1E2A",
    canvas="#06080D",
    border="#232837",
    border_strong="#343B50",
    text="#E8EBF4",
    text_secondary="#A6AFC4",
    text_muted="#6D7791",
    primary="#8F96FF",
    primary_hover="#A8ADFF",
    primary_fill="#5B5FEF",
    on_primary="#FFFFFF",
    primary_soft="#1D2142",
    on_primary_soft="#C9CCFF",
    accent="#B195FF",
    accent_soft="#261E45",
    success="#34D399",
    warning="#FBBF24",
    danger="#F87171",
    danger_soft="#3B1A1F",
    page_shadow="#000000",
    paper="#1A1E29",
    shimmer="#232838",
    scrollbar="#333B52",
)


def palette_for(dark: bool) -> Palette:
    return DARK if dark else LIGHT


def hex_rgba(hex_color: str, alpha: float) -> str:
    """Convert ``#RRGGBB`` + alpha (0..1) into a Flet ``#AARRGGBB`` colour."""
    value = hex_color.lstrip("#")
    if len(value) == 8:
        value = value[2:]
    a = max(0, min(255, int(round(alpha * 255))))
    return f"#{a:02X}{value.upper()}"


def flet_theme(p: Palette) -> ft.Theme:
    """Material theme derived from a :class:`Palette` (for dialogs, menus, inputs)."""
    scheme = ft.ColorScheme(
        primary=p.primary_fill,
        on_primary=p.on_primary,
        primary_container=p.primary_soft,
        on_primary_container=p.on_primary_soft,
        secondary=p.accent,
        on_secondary="#FFFFFF",
        surface=p.surface_raised,
        on_surface=p.text,
        on_surface_variant=p.text_secondary,
        surface_container=p.surface,
        surface_container_high=p.surface_alt,
        surface_container_highest=p.surface_hover,
        surface_container_low=p.surface,
        surface_container_lowest=p.surface_raised,
        outline=p.border_strong,
        outline_variant=p.border,
        error=p.danger,
        on_error="#FFFFFF",
        error_container=p.danger_soft,
        on_error_container=p.danger,
        inverse_surface=p.text,
        on_inverse_surface=p.bg,
        shadow="#000000",
    )
    return ft.Theme(
        color_scheme=scheme,
        visual_density=ft.VisualDensity.COMFORTABLE,
        divider_color=p.border,
        scaffold_bgcolor=p.bg,
        hint_color=p.text_muted,
        splash_color=hex_rgba(p.primary, 0.10),
        highlight_color=hex_rgba(p.primary, 0.08),
        hover_color=hex_rgba(p.primary, 0.06),
        tooltip_theme=ft.TooltipTheme(
            text_style=ft.TextStyle(size=12, color=p.surface if not p.dark else p.text),
            decoration=ft.BoxDecoration(
                bgcolor=p.text if not p.dark else p.surface_alt,
                border_radius=RADIUS_SM,
                border=ft.Border.all(1, p.border) if p.dark else None,
            ),
            padding=ft.Padding.symmetric(vertical=6, horizontal=10),
            wait_duration=400,
        ),
    )


def button_style(
    p: Palette,
    *,
    filled: bool = False,
    text_color: str | None = None,
    radius: int = RADIUS_MD,
    padding: ft.Padding | None = None,
) -> ft.ButtonStyle:
    """Consistent rounded button style with tasteful hover/press overlays."""
    fg = text_color or (p.on_primary if filled else p.text)
    overlay = (
        {ft.ControlState.HOVERED: hex_rgba("#FFFFFF", 0.14), ft.ControlState.PRESSED: hex_rgba("#FFFFFF", 0.22)}
        if filled
        else {ft.ControlState.HOVERED: hex_rgba(p.primary, 0.08), ft.ControlState.PRESSED: hex_rgba(p.primary, 0.14)}
    )
    return ft.ButtonStyle(
        color=fg,
        bgcolor=p.primary_fill if filled else None,
        overlay_color=overlay,
        shape=ft.RoundedRectangleBorder(radius=radius),
        padding=padding or ft.Padding.symmetric(horizontal=16, vertical=10),
        text_style=ft.TextStyle(size=13.5, weight=ft.FontWeight.W_600),
        elevation=0,
    )
