"""Application chrome for the document view: header, toolbar, status bar, focus pill."""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import flet as ft

from ..core.formatting import format_zoom
from ..core.layout import ZOOM_PRESETS
from .theme import (
    HEADER_H,
    STATUSBAR_H,
    TABBAR_H,
    TOOLBAR_H,
    Palette,
    hex_rgba,
)
from .tabs import tab_labels
from .widgets import brand_logo, ghost_button, icon_btn, menu_button, menu_item, v_divider

if TYPE_CHECKING:  # pragma: no cover
    from .app import PDFHeroApp

FIT_LABELS = {"fit_width": "Fit width", "fit_page": "Fit page", "custom": "Custom"}


def _popup_trigger(p: Palette, children: list[ft.Control], *, bgcolor: Optional[str] = None, padding_h: float = 8) -> ft.Container:
    """Compact pill-shaped content used as the trigger for toolbar menus."""
    return ft.Container(
        height=32,
        padding=ft.Padding.symmetric(horizontal=padding_h),
        border_radius=10,
        bgcolor=bgcolor,
        alignment=ft.Alignment.CENTER,
        content=ft.Row(children, spacing=2, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )


def _menu_style(p: Palette) -> ft.ButtonStyle:
    return ft.ButtonStyle(
        shape=ft.RoundedRectangleBorder(radius=10),
        padding=0,
        overlay_color={ft.ControlState.HOVERED: hex_rgba(p.primary, 0.08), ft.ControlState.PRESSED: hex_rgba(p.primary, 0.14)},
    )


# --------------------------------------------------------------------------- header
def build_header(app: "PDFHeroApp") -> ft.Control:
    p = app.palette
    session = app.session
    assert session is not None
    filename = session.path.name
    title = app.doc_title
    meta_bits: list[str] = [f"{session.page_count} page{'s' if session.page_count != 1 else ''}", app.file_size_text]
    if title and title.casefold() != filename.casefold() and title.casefold() != session.path.stem.casefold():
        subtitle = f"{title} · " + " · ".join(meta_bits)
    else:
        subtitle = " · ".join(meta_bits)

    left_controls: list[ft.Control] = [
        brand_logo(p, 30),
        ft.Container(width=10),
        v_divider(p),
        ft.Container(width=6),
        ghost_button(
            p,
            "Open",
            app.pick_file,
            icon=ft.Icons.FOLDER_OPEN_ROUNDED,
            color=p.on_primary_soft,
            bgcolor=p.primary_soft,
            height=34,
            padding_h=12,
            tooltip="Open another PDF in a new tab (Ctrl+O)",
        ),
        ft.Container(width=10),
        ft.Container(
            expand=True,
            content=ft.Row(
                controls=[
                    ft.Icon(ft.Icons.PICTURE_AS_PDF_ROUNDED, size=20, color=p.primary),
                    ft.Column(
                        controls=[
                            ft.Text(filename, size=14, weight=ft.FontWeight.W_600, color=p.text, no_wrap=True,
                                    overflow=ft.TextOverflow.ELLIPSIS, tooltip=str(session.path)),
                            ft.Text(subtitle, size=11.5, color=p.text_muted, no_wrap=True, overflow=ft.TextOverflow.ELLIPSIS),
                        ],
                        spacing=0,
                        tight=True,
                        expand=True,
                    ),
                ],
                spacing=10,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        ),
        ft.Container(width=8),
        icon_btn(
            p,
            ft.Icons.DARK_MODE_ROUNDED if not app.dark else ft.Icons.LIGHT_MODE_ROUNDED,
            app.toggle_theme,
            tooltip="Switch to dark theme" if not app.dark else "Switch to light theme",
        ),
        icon_btn(p, ft.Icons.HELP_OUTLINE_ROUNDED, app.show_help, tooltip="Help & Guide (F1)"),
        menu_button(
            p,
            [
                menu_item(p, "Open in new tab…", app.pick_file, icon=ft.Icons.FOLDER_OPEN_OUTLINED, shortcut="Ctrl+O"),
                menu_item(p, "Close tab", app.close_document, icon=ft.Icons.CLOSE_ROUNDED, shortcut="Ctrl+W"),
                menu_item(p, "Set as default PDF viewer", app.make_default_viewer, icon=ft.Icons.STAR_ROUNDED),
                menu_item(
                    p,
                    "Remove bookmark" if app.is_current_bookmarked() else "Bookmark this page",
                    app.toggle_bookmark,
                    icon=ft.Icons.BOOKMARK_REMOVE_OUTLINED if app.is_current_bookmarked() else ft.Icons.BOOKMARK_ADD_OUTLINED,
                    shortcut="B",
                ),
                menu_item(p, "Copy page text", app.copy_page_text, icon=ft.Icons.CONTENT_COPY_ROUNDED),
                menu_item(p, "Export page as PNG…", app.export_page_png, icon=ft.Icons.SAVE_ALT_ROUNDED),
                menu_item(p, "Document properties", app.show_properties, icon=ft.Icons.INFO_OUTLINE_ROUNDED),
                menu_item(p, "Page tone: Paper", lambda e: app.set_tone("paper"), icon=ft.Icons.DESCRIPTION_OUTLINED,
                          selected=app.tone == "paper"),
                menu_item(p, "Page tone: Sepia", lambda e: app.set_tone("sepia"), icon=ft.Icons.WB_SUNNY_OUTLINED,
                          selected=app.tone == "sepia"),
                menu_item(p, "Page tone: Night", lambda e: app.set_tone("night"), icon=ft.Icons.DARK_MODE_OUTLINED,
                          selected=app.tone == "night"),
                menu_item(p, "Presentation mode", app.enter_focus_mode, icon=ft.Icons.SLIDESHOW_ROUNDED, shortcut="F11"),
                menu_item(p, "Help & Guide", app.show_help, icon=ft.Icons.HELP_OUTLINE_ROUNDED, shortcut="F1"),
                menu_item(p, "About PDFHero", app.show_about, icon=ft.Icons.AUTO_AWESOME_ROUNDED),
            ],
            icon=ft.Icons.MORE_VERT_ROUNDED,
            tooltip="More options",
        ),
    ]

    return ft.Container(
        height=HEADER_H,
        bgcolor=p.surface,
        border=ft.Border.only(bottom=ft.BorderSide(1, p.border)),
        padding=ft.Padding.only(left=16, right=10),
        content=ft.Row(controls=left_controls, spacing=2, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )


# --------------------------------------------------------------------------- toolbar
def build_toolbar(app: "PDFHeroApp") -> ft.Control:
    p = app.palette
    session = app.session
    assert session is not None
    n = session.page_count
    current = app.current_page

    # Sidebar toggle
    sidebar_btn = icon_btn(
        p,
        ft.Icons.VIEW_SIDEBAR_ROUNDED,
        app.toggle_sidebar,
        tooltip="Hide sidebar" if app.sidebar_open else "Show sidebar",
        selected=app.sidebar_open,
    )

    # Page navigation
    app.prev_page_btn = icon_btn(
        p,
        ft.Icons.KEYBOARD_ARROW_UP_ROUNDED,
        lambda e: app.prev_page(),
        tooltip="Previous page (Page Up)",
        disabled=current <= 0,
        icon_size=22,
    )
    app.next_page_btn = icon_btn(
        p,
        ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED,
        lambda e: app.next_page(),
        tooltip="Next page (Page Down)",
        disabled=current >= n - 1,
        icon_size=22,
    )
    app.page_field = ft.TextField(
        value=str(current + 1),
        width=48,
        height=32,
        text_size=13,
        text_align=ft.TextAlign.CENTER,
        text_vertical_align=-0.2,
        color=p.text,
        cursor_color=p.primary,
        selection_color=hex_rgba(p.primary, 0.25),
        filled=True,
        fill_color=p.surface_alt,
        border=ft.NoInputBorder(),
        border_radius=9,
        border_width=0,
        focused_border_width=0,
        content_padding=ft.Padding.only(left=2, right=2, top=4, bottom=8),
        dense=True,
        keyboard_type=ft.KeyboardType.NUMBER,
        input_filter=ft.NumbersOnlyInputFilter(),
        tooltip="Go to page (Ctrl+G)",
        on_submit=app.on_page_field_submit,
        on_focus=lambda e: app.set_page_field_focus(True),
        on_blur=lambda e: app.set_page_field_focus(False),
    )
    app.bookmark_btn = icon_btn(
        p,
        ft.Icons.BOOKMARK_ROUNDED if app.is_current_bookmarked() else ft.Icons.BOOKMARK_BORDER_ROUNDED,
        app.toggle_bookmark,
        tooltip="Remove bookmark (B)" if app.is_current_bookmarked() else "Bookmark this page (B)",
        color=p.primary if app.is_current_bookmarked() else None,
        icon_size=21,
    )

    # Zoom controls
    zoom_pct = format_zoom(app.zoom)
    zoom_items = [
        menu_item(p, "Fit width", lambda e: app.set_fit_mode("fit_width"), icon=ft.Icons.FIT_SCREEN_ROUNDED,
                  shortcut="Ctrl+1", selected=app.zoom_mode == "fit_width"),
        menu_item(p, "Fit page", lambda e: app.set_fit_mode("fit_page"), icon=ft.Icons.FIT_SCREEN_ROUNDED,
                  shortcut="Ctrl+2", selected=app.zoom_mode == "fit_page"),
        menu_item(p, "Actual size (100%)", lambda e: app.set_zoom_preset(1.0), icon=ft.Icons.CROP_ORIGINAL_ROUNDED,
                  shortcut="Ctrl+0", selected=app.zoom_mode == "custom" and abs(app.zoom - 1.0) < 0.004),
    ]
    for preset in ZOOM_PRESETS:
        zoom_items.append(
            menu_item(
                p,
                f"{round(preset * 100)}%",
                lambda e, z=preset: app.set_zoom_preset(z),
                selected=app.zoom_mode == "custom" and abs(app.zoom - preset) < 0.004,
            )
        )
    zoom_menu = menu_button(
        p,
        zoom_items,
        content=_popup_trigger(
            p,
            [
                ft.Text(zoom_pct, size=12.5, weight=ft.FontWeight.W_700, color=p.text, width=42, text_align=ft.TextAlign.CENTER),
                ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=18, color=p.text_muted),
            ],
            padding_h=4,
        ),
        tooltip="Zoom presets",
    )
    zoom_menu.style = _menu_style(p)
    zoom_menu.width = 76
    zoom_menu.height = 34
    fit_menu = menu_button(
        p,
        [
            menu_item(p, "Fit width", lambda e: app.set_fit_mode("fit_width"), icon=ft.Icons.SWAP_HORIZ_ROUNDED,
                      shortcut="Ctrl+1", selected=app.zoom_mode == "fit_width"),
            menu_item(p, "Fit page", lambda e: app.set_fit_mode("fit_page"), icon=ft.Icons.FIT_SCREEN_ROUNDED,
                      shortcut="Ctrl+2", selected=app.zoom_mode == "fit_page"),
            menu_item(p, "Actual size (100%)", lambda e: app.set_zoom_preset(1.0), icon=ft.Icons.CROP_ORIGINAL_ROUNDED,
                      shortcut="Ctrl+0", selected=app.zoom_mode == "custom" and abs(app.zoom - 1.0) < 0.004),
        ],
        content=_popup_trigger(
            p,
            [
                ft.Icon(ft.Icons.FIT_SCREEN_ROUNDED, size=17, color=p.primary),
                ft.Text(FIT_LABELS.get(app.zoom_mode, "Custom"), size=12.5, weight=ft.FontWeight.W_600, color=p.text),
                ft.Icon(ft.Icons.ARROW_DROP_DOWN_ROUNDED, size=18, color=p.text_muted),
            ],
            bgcolor=p.surface_alt,
        ),
        tooltip="Zoom mode: Fit width, Fit page or Actual size",
    )
    fit_menu.style = _menu_style(p)
    fit_menu.height = 34
    fit_menu.width = 122

    tone_menu = menu_button(
        p,
        [
            menu_item(p, "Paper", lambda e: app.set_tone("paper"), icon=ft.Icons.DESCRIPTION_OUTLINED, selected=app.tone == "paper"),
            menu_item(p, "Sepia", lambda e: app.set_tone("sepia"), icon=ft.Icons.WB_SUNNY_OUTLINED, selected=app.tone == "sepia"),
            menu_item(p, "Night (inverted)", lambda e: app.set_tone("night"), icon=ft.Icons.DARK_MODE_OUTLINED, selected=app.tone == "night"),
        ],
        icon=ft.Icons.CONTRAST_ROUNDED,
        tooltip=f"Page tone: {app.tone.capitalize()}",
        icon_color=p.primary if app.tone != "paper" else p.text_secondary,
        width=36,
        height=36,
    )
    tone_menu.style = _menu_style(p)

    search_btn = icon_btn(
        p,
        ft.Icons.SEARCH_ROUNDED,
        app.open_search_tab,
        tooltip="Find in document (Ctrl+F)",
        selected=app.sidebar_open and app.sidebar_tab == "search",
    )

    rotate_btn = icon_btn(
        p,
        ft.Icons.ROTATE_RIGHT_ROUNDED,
        lambda e: app.rotate_view(90),
        tooltip="Rotate clockwise (R) · Shift+R rotates back",
    )

    right_controls: list[ft.Control] = []
    if session.is_protected:
        right_controls.append(
            ft.Container(
                margin=ft.Padding.only(right=6),
                padding=ft.Padding.symmetric(horizontal=9, vertical=4),
                border_radius=999,
                bgcolor=p.accent_soft,
                content=ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.LOCK_ROUNDED, size=13, color=p.accent),
                        ft.Text("Protected", size=11, weight=ft.FontWeight.W_600, color=p.accent),
                    ],
                    spacing=4,
                    tight=True,
                ),
                tooltip="This PDF is encrypted",
            )
        )
    right_controls.append(
        icon_btn(p, ft.Icons.SLIDESHOW_ROUNDED, app.enter_focus_mode, tooltip="Presentation mode (F11)")
    )

    controls: list[ft.Control] = [
        sidebar_btn,
        v_divider(p),
        ft.Container(width=2),
        app.prev_page_btn,
        app.page_field,
        ft.Text(f"/ {n}", size=12.5, color=p.text_secondary, weight=ft.FontWeight.W_500),
        app.next_page_btn,
        ft.Container(width=2),
        app.bookmark_btn,
        v_divider(p),
        ft.Container(width=2),
        icon_btn(p, ft.Icons.REMOVE_ROUNDED, lambda e: app.zoom_out(), tooltip="Zoom out (Ctrl+-)", icon_size=19),
        zoom_menu,
        icon_btn(p, ft.Icons.ADD_ROUNDED, lambda e: app.zoom_in(), tooltip="Zoom in (Ctrl++)", icon_size=19),
        ft.Container(width=4),
        fit_menu,
        v_divider(p),
        ft.Container(width=2),
        rotate_btn,
        tone_menu,
        search_btn,
        ft.Container(expand=True),
        *right_controls,
    ]
    return ft.Container(
        height=TOOLBAR_H,
        bgcolor=p.surface,
        border=ft.Border.only(bottom=ft.BorderSide(1, p.border)),
        padding=ft.Padding.only(left=10, right=12),
        content=ft.Row(controls=controls, spacing=2, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )


# --------------------------------------------------------------------------- status bar
def build_statusbar(app: "PDFHeroApp") -> ft.Control:
    p = app.palette
    session = app.session
    assert session is not None

    def dot() -> ft.Control:
        return ft.Container(width=3, height=3, border_radius=2, bgcolor=p.border_strong)

    app.status_page_text = ft.Text(
        f"Page {app.current_page + 1} of {session.page_count}",
        size=12,
        color=p.text_secondary,
        weight=ft.FontWeight.W_500,
    )
    app.status_meta_text = ft.Text(app.page_meta_text(), size=12, color=p.text_muted)

    fit = FIT_LABELS.get(app.zoom_mode, "Custom")
    view_text = f"{fit} · {format_zoom(app.zoom)}" if app.zoom_mode != "custom" else format_zoom(app.zoom)
    tone_text = {"paper": "Paper tone", "sepia": "Sepia tone", "night": "Night tone"}[app.tone]

    left = ft.Row(
        controls=[app.status_page_text, dot(), app.status_meta_text],
        spacing=9,
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    right = ft.Row(
        controls=[
            ft.Text(tone_text, size=12, color=p.text_muted),
            dot(),
            ft.Text(view_text, size=12, color=p.text_muted),
            dot(),
            ft.Text(app.file_size_text, size=12, color=p.text_muted),
        ],
        spacing=9,
        tight=True,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    return ft.Container(
        height=STATUSBAR_H,
        bgcolor=p.surface,
        border=ft.Border.only(top=ft.BorderSide(1, p.border)),
        padding=ft.Padding.only(left=16, right=16),
        content=ft.Row(
            controls=[left, ft.Container(expand=True), right],
            spacing=8,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


# --------------------------------------------------------------------------- focus pill
def build_focus_bar(app: "PDFHeroApp") -> ft.Control:
    """Floating control pill shown in presentation mode."""
    p = app.palette
    session = app.session
    assert session is not None
    app.focus_label = ft.Text(
        f"{app.current_page + 1} / {session.page_count}",
        size=13,
        weight=ft.FontWeight.W_700,
        color=p.text,
        width=84,
        text_align=ft.TextAlign.CENTER,
    )
    pill = ft.Container(
        bgcolor=hex_rgba(p.surface_raised, 0.95),
        border=ft.Border.all(1, p.border_strong if p.dark else p.border),
        border_radius=999,
        padding=ft.Padding.symmetric(horizontal=10, vertical=6),
        shadow=[
            ft.BoxShadow(
                blur_radius=30,
                offset=ft.Offset(0, 12),
                color=hex_rgba("#000000", 0.42 if p.dark else 0.22),
            )
        ],
        content=ft.Row(
            controls=[
                icon_btn(p, ft.Icons.KEYBOARD_ARROW_UP_ROUNDED, lambda e: app.prev_page(), tooltip="Previous page (Page Up)",
                         disabled=app.current_page <= 0, icon_size=22, width=38, height=38),
                app.focus_label,
                icon_btn(p, ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, lambda e: app.next_page(), tooltip="Next page (Page Down)",
                         disabled=app.current_page >= session.page_count - 1, icon_size=22, width=38, height=38),
                v_divider(p, 24),
                icon_btn(p, ft.Icons.REMOVE_ROUNDED, lambda e: app.zoom_out(), tooltip="Zoom out", icon_size=19, width=38, height=38),
                ft.Container(
                    width=58,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Text(format_zoom(app.zoom), size=12.5, weight=ft.FontWeight.W_700, color=p.text),
                ),
                icon_btn(p, ft.Icons.ADD_ROUNDED, lambda e: app.zoom_in(), tooltip="Zoom in", icon_size=19, width=38, height=38),
                v_divider(p, 24),
                icon_btn(p, ft.Icons.FULLSCREEN_EXIT_ROUNDED, lambda e: app.exit_focus_mode(), tooltip="Exit presentation mode (Esc)",
                         icon_size=21, width=38, height=38),
            ],
            spacing=2,
            tight=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )
    return ft.Container(
        left=0,
        right=0,
        bottom=26,
        alignment=ft.Alignment.CENTER,
        content=ft.Row(alignment=ft.MainAxisAlignment.CENTER, controls=[pill]),
    )

# --------------------------------------------------------------------------- tab bar
def build_tab_bar(app: "PDFHeroApp") -> ft.Control:
    """Document tab strip: one pill per open PDF plus a new-tab button."""
    p = app.palette
    tab_controls: list[ft.Control] = []
    labels = tab_labels(app.tabs)
    for tab, title in zip(app.tabs, labels):
        active = tab is app.active
        close_btn = icon_btn(
            p,
            ft.Icons.CLOSE_ROUNDED,
            lambda e, t=tab: app.page.run_task(app.close_tab, t),
            tooltip="Close tab (Ctrl+W)",
            icon_size=14,
            width=24,
            height=24,
            radius=7,
            color=p.text_secondary if active else p.text_muted,
        )
        tab_controls.append(
            ft.Container(
                height=32,
                padding=ft.Padding.only(left=10, right=3),
                border_radius=10,
                bgcolor=p.surface if active else "#00000000",
                border=ft.Border.all(1, p.border) if active else None,
                shadow=[
                    ft.BoxShadow(
                        blur_radius=8,
                        offset=ft.Offset(0, 2),
                        color=hex_rgba(p.page_shadow, 0.10 if not p.dark else 0.35),
                    )
                ] if active else None,
                on_click=lambda e, t=tab: app.page.run_task(app.activate_tab, t),
                tooltip=f"{tab.filename}\n{tab.session.path}",
                content=ft.Row(
                    controls=[
                        ft.Icon(ft.Icons.PICTURE_AS_PDF_ROUNDED, size=16, color=p.primary if active else p.text_muted),
                        ft.Text(
                            title,
                            size=12.5,
                            weight=ft.FontWeight.W_600 if active else ft.FontWeight.W_500,
                            color=p.text if active else p.text_secondary,
                            no_wrap=True,
                        ),
                        close_btn,
                    ],
                    spacing=5,
                    tight=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
            )
        )
    new_tab_btn = icon_btn(
        p,
        ft.Icons.ADD_ROUNDED,
        lambda e: app.pick_file(),
        tooltip="Open a PDF in a new tab (Ctrl+T)",
        icon_size=18,
        width=30,
        height=30,
        radius=9,
    )
    tab_row = ft.Row(
        controls=tab_controls,
        spacing=4,
        scroll=ft.ScrollMode.AUTO,
        on_scroll=app.on_tab_strip_scroll,
        scroll_interval=40,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )
    app._tab_strip = tab_row
    strip = ft.Container(expand=True, content=tab_row)
    return ft.Container(
        height=TABBAR_H,
        bgcolor=p.bg,
        border=ft.Border.only(bottom=ft.BorderSide(1, p.border)),
        padding=ft.Padding.only(left=10, right=10, top=5, bottom=5),
        content=ft.Row(controls=[strip, new_tab_btn], spacing=4, vertical_alignment=ft.CrossAxisAlignment.CENTER),
    )
