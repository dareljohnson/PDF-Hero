"""Modal dialogs: Help & Guide, document properties, about and confirmations."""

from __future__ import annotations

from typing import Callable, Sequence

import flet as ft

from .. import APP_LICENSE, APP_NAME, APP_REPO_URL, APP_TAGLINE, __version__
from .theme import Palette, hex_rgba
from .widgets import asset_bytes

# --------------------------------------------------------------------------- atoms


def _kbd(p: Palette, text: str) -> ft.Container:
    return ft.Container(
        content=ft.Text(text, size=11.5, weight=ft.FontWeight.W_600, color=p.text, no_wrap=True),
        bgcolor=p.surface_alt,
        border=ft.Border.all(1, p.border_strong),
        border_radius=6,
        padding=ft.Padding.symmetric(horizontal=7, vertical=3),
        shadow=[ft.BoxShadow(blur_radius=0, offset=ft.Offset(0, 1), color=hex_rgba(p.page_shadow, 0.18 if not p.dark else 0.4))],
    )


def _section(p: Palette, icon: str, title: str) -> ft.Control:
    return ft.Container(
        padding=ft.Padding.only(top=18, bottom=6),
        content=ft.Row(
            controls=[
                ft.Container(
                    width=28,
                    height=28,
                    border_radius=8,
                    bgcolor=p.primary_soft,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(icon, size=16, color=p.primary),
                ),
                ft.Text(title, size=14.5, weight=ft.FontWeight.W_700, color=p.text),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
    )


def _para(p: Palette, text: str) -> ft.Control:
    return ft.Container(
        padding=ft.Padding.only(left=38, bottom=4),
        content=ft.Text(text, size=13, color=p.text_secondary, style=ft.TextStyle(height=1.5)),
    )


def _shortcut_row(p: Palette, keys: Sequence[str], description: str) -> ft.Control:
    key_widgets: list[ft.Control] = []
    for i, key in enumerate(keys):
        if i:
            key_widgets.append(ft.Text("or", size=11, color=p.text_muted))
        key_widgets.append(_kbd(p, key))
    return ft.Container(
        padding=ft.Padding.only(left=38, top=3, bottom=3),
        content=ft.Row(
            controls=[
                ft.Container(width=178, content=ft.Row(key_widgets, spacing=5, wrap=True, run_spacing=4)),
                ft.Container(
                    expand=True,
                    content=ft.Text(description, size=13, color=p.text_secondary, style=ft.TextStyle(height=1.35)),
                ),
            ],
            spacing=10,
            vertical_alignment=ft.CrossAxisAlignment.START,
        ),
    )


def _dialog_shell(
    p: Palette,
    page: ft.Page,
    title: str,
    icon: str,
    content: ft.Control,
    actions: list[ft.Control],
    *,
    width: float,
    scrollable: bool = True,
) -> ft.AlertDialog:
    return ft.AlertDialog(
        modal=True,
        scrollable=scrollable,
        bgcolor=p.surface_raised,
        shape=ft.RoundedRectangleBorder(radius=20, side=ft.BorderSide(1, p.border)),
        elevation=24,
        inset_padding=ft.Padding.all(24),
        title_padding=ft.Padding.only(left=24, right=24, top=22, bottom=8),
        content_padding=ft.Padding.only(left=24, right=24, top=4, bottom=8),
        actions_padding=ft.Padding.only(left=24, right=24, top=6, bottom=18),
        actions_alignment=ft.MainAxisAlignment.END,
        title=ft.Row(
            controls=[
                ft.Container(
                    width=36,
                    height=36,
                    border_radius=10,
                    bgcolor=p.primary_soft,
                    alignment=ft.Alignment.CENTER,
                    content=ft.Icon(icon, size=20, color=p.primary),
                ),
                ft.Text(title, size=19, weight=ft.FontWeight.W_700, color=p.text, expand=True),
            ],
            spacing=12,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        ),
        content=ft.Container(width=width, content=content),
        actions=actions,
    )


def _action_button(p: Palette, label: str, on_click: Callable, *, filled: bool = False, danger: bool = False) -> ft.Control:
    if filled:
        return ft.FilledButton(
            content=ft.Text(label, size=13.5, weight=ft.FontWeight.W_600, color=p.on_primary),
            on_click=on_click,
            style=ft.ButtonStyle(
                bgcolor=p.danger if danger else p.primary_fill,
                shape=ft.RoundedRectangleBorder(radius=10),
                padding=ft.Padding.symmetric(horizontal=18, vertical=12),
            ),
        )
    return ft.TextButton(
        content=ft.Text(label, size=13.5, weight=ft.FontWeight.W_600, color=p.danger if danger else p.text_secondary),
        on_click=on_click,
        style=ft.ButtonStyle(
            shape=ft.RoundedRectangleBorder(radius=10),
            padding=ft.Padding.symmetric(horizontal=14, vertical=12),
            overlay_color=hex_rgba(p.danger if danger else p.primary, 0.08),
        ),
    )


# --------------------------------------------------------------------------- help

_SHORTCUT_SECTIONS: list[tuple[str, str, list[tuple[list[str], str]]]] = [
    (
        "KEYBOARD_ROUNDED",
        "Files & tools",
        [
            (["Ctrl", "O"], "Open a PDF in a new tab"),
            (["Ctrl", "T"], "New tab — choose another PDF to open"),
            (["Ctrl", "W"], "Close the current tab (closing the last tab shows the welcome screen)"),
            (["Ctrl", "Tab"], "Switch to the next tab  (Ctrl + Shift + Tab: previous tab)"),
            (["Ctrl", "F"], "Find in the document (opens the Search tab)"),
            (["F3"], "Jump to the next search match"),
            (["Shift", "F3"], "Jump to the previous search match"),
            (["Ctrl", "G"], "Go to a page number"),
            (["B"], "Bookmark / unbookmark the current page"),
            (["F1"], "Open this Help & Guide"),
            (["Esc"], "Close dialogs, leave presentation mode, or clear focus"),
        ],
    ),
    (
        "ZOOM_IN_ROUNDED",
        "Zoom, fit & rotation",
        [
            (["Ctrl", "+"], "Zoom in"),
            (["Ctrl", "-"], "Zoom out"),
            (["Ctrl", "1"], "Fit width — the widest page fills the window"),
            (["Ctrl", "2"], "Fit page — the current page fits entirely"),
            (["Ctrl", "0"], "Actual size (100%)"),
            (["R"], "Rotate the view clockwise by 90°"),
            (["Shift", "R"], "Rotate the view counter-clockwise by 90°"),
        ],
    ),
    (
        "SWAP_VERT_ROUNDED",
        "Moving around",
        [
            (["Page Down"], "Go to the next page"),
            (["Page Up"], "Go to the previous page"),
            (["Home"], "Jump to the first page"),
            (["End"], "Jump to the last page"),
            (["F11"], "Enter or leave presentation mode"),
            (["Space"], "Scroll down one screen (Shift + Space scrolls up)"),
            (["↓", "↑"], "Scroll down / up a little (Arrow keys)"),
        ],
    ),
]


def build_help_dialog(page: ft.Page, p: Palette, on_close: Callable) -> ft.AlertDialog:
    """The in-app Help & Guide. Keep it in sync with every feature change."""
    controls: list[ft.Control] = [
        ft.Container(
            padding=ft.Padding.only(left=38, bottom=2),
            content=ft.Text(
                "PDFHero is a fast, private PDF reader. Everything below works offline — your documents never leave this computer.",
                size=13,
                color=p.text_secondary,
                style=ft.TextStyle(height=1.5),
            ),
        ),
        _section(p, ft.Icons.FOLDER_OPEN_ROUNDED, "Opening documents"),
        _para(
            p,
            "Click Open (or press Ctrl+O) to browse for a PDF; it opens in a new tab. You can also double-click any PDF that is "
            "associated with PDFHero, or pass a file path on the command line (pdfhero my-file.pdf).",
        ),
        _para(
            p,
            "The welcome screen lists your recent files with reading progress. Click a recent file to pick up on the page where you left off, "
            "or use the × button to remove it. Clear all empties the list. Password-protected PDFs ask for their password before opening.",
        ),
        _section(p, ft.Icons.TAB_ROUNDED, "Tabs & multiple documents"),
        _para(
            p,
            "Keep as many PDFs open as you need in one window. Each tab remembers its own zoom, fit mode, rotation, scroll position, "
            "search and highlights, so switching back and forth picks up exactly where you left off. The toolbar, sidebar and status bar "
            "always describe the active tab, and the tab strip under the header shows every open document.",
        ),
        _para(
            p,
            "Open (Ctrl+O) and the + button at the right end of the tab strip add a new tab. Opening a file that is already open simply "
            "brings its tab to the front instead of duplicating it. Click a tab to switch to it, click its × (or press Ctrl+W) to close it, "
            "and use Ctrl+Tab / Ctrl+Shift+Tab to cycle through tabs. Closing the last tab returns to the welcome screen, and each file's "
            "reading position is still remembered in Recent files.",
        ),
        _section(p, ft.Icons.TOUCH_APP_ROUNDED, "Reading & navigating"),
        _para(
            p,
            "Pages are laid out in one continuous, smoothly scrolling column and are rendered only as they come into view. "
            "Use the page box or the up/down arrows in the toolbar to move between pages, or click a thumbnail, outline entry or link inside a page. "
            "Web links open in your default browser; internal links jump to their destination.",
        ),
        _para(
            p,
            "Pages that are wider than the window (for example after zooming in) can be panned sideways with Shift + mouse wheel or the horizontal scrollbar.",
        ),
        _section(p, ft.Icons.ZOOM_IN_ROUNDED, "Zoom, fit & rotation"),
        _para(
            p,
            "The zoom buttons step through preset levels from 25% to 600%. Click the percentage to pick a preset, or use the Fit menu to switch "
            "between Fit width (best for reading), Fit page (whole page visible) and Actual size (100%). In Fit modes the zoom updates "
            "automatically whenever the window or sidebar size changes. The status bar always shows the active mode and effective zoom.",
        ),
        _para(
            p,
            "Rotate spins the whole document clockwise (R) or counter-clockwise (Shift+R) without modifying the file. Rotation affects the view only.",
        ),
        _section(p, ft.Icons.SEARCH_ROUNDED, "Finding text"),
        _para(
            p,
            "Press Ctrl+F (or the search icon) to open the Search tab. Type a word or phrase and press Enter — results are grouped with page numbers "
            "and a short snippet showing each match. Turn on Match case for case-sensitive searches. Click any result, press F3 for the next match "
            "or Shift+F3 for the previous one. Matches are highlighted directly on the page: orange for the current match, yellow for the rest. "
            "Clear the search or press Esc to remove the highlights.",
        ),
        _para(
            p,
            "Search only finds real text. Scanned documents that contain page images need OCR before their text can be found.",
        ),
        _section(p, ft.Icons.VIEW_SIDEBAR_ROUNDED, "The sidebar"),
        _para(
            p,
            "Pages shows thumbnails of every page and highlights the page you are reading. Outline lists the bookmarks embedded in the PDF "
            "(its table of contents); if a document has none, the tab explains that. Saved holds your own page bookmarks for this file. "
            "Search hosts the find-in-document results. Toggle the sidebar with the first toolbar button.",
        ),
        _para(
            p,
            "Bookmarks are your personal place markers. Press B or click the bookmark icon next to the page controls to add the current page; "
            "the icon fills in when a page is bookmarked. Saved bookmarks are remembered between sessions for each file and can be removed from the Saved tab.",
        ),
        _section(p, ft.Icons.CONTRAST_ROUNDED, "Reading tones & app theme"),
        _para(
            p,
            "The Page tone menu changes how pages are drawn: Paper (original colours), Sepia (warm, easy on the eyes) and Night (inverted, "
            "light text on a dark page). Highlights and page rendering continue to work in every tone. Reading tones are independent of the app theme — "
            "switch the interface between light and dark with the sun / moon button in the header.",
        ),
        _section(p, ft.Icons.SLIDESHOW_ROUNDED, "Presentation mode"),
        _para(
            p,
            "Press F11 or the presentation button to hide all panels and read with just the pages on screen. A floating control pill at the bottom "
            "lets you move between pages, zoom and leave. Press Esc or F11 again to return to the normal view, or F1 for help.",
        ),
        _section(p, ft.Icons.HANDYMAN_ROUNDED, "Tools"),
        _para(
            p,
            "The ⋮ menu holds document tools. Copy page text puts the current page's text on the clipboard. Export page as PNG saves a crisp image "
            "of the current page. Document properties shows metadata, page size, PDF version, file size and encryption details. Close tab closes the "
            "current tab (closing the last one returns to the welcome screen).",
        ),
    ]

    for icon, title, rows in _SHORTCUT_SECTIONS:
        controls.append(_section(p, icon, title))
        for keys, description in rows:
            controls.append(_shortcut_row(p, keys, description))

    controls.append(_section(p, ft.Icons.STAR_ROUNDED, "Making PDFHero your default viewer"))
    controls.append(
        _para(
            p,
            "Choose “Set PDFHero as the default PDF viewer” from the ⋮ menu (or the link on the welcome screen). "
            "On Linux PDFHero registers its desktop entry and becomes the default PDF handler immediately. On Windows it registers "
            "itself under Default Apps and opens the right Settings page when Windows needs your confirmation. On macOS the app "
            "declares PDF support to the system and shows the short Finder steps to confirm PDFHero.",
        )
    )
    controls.append(
        _para(
            p,
            "The Windows installer and the Linux packages also register their file associations during installation, so double-clicking "
            "a PDF can open PDFHero right away.",
        )
    )
    controls.append(_section(p, ft.Icons.TIPS_AND_UPDATES_ROUNDED, "Good to know"))
    controls.append(
        _para(
            p,
            "PDFHero remembers your theme, page tone, zoom mode, sidebar state, recent files and bookmarks in a small settings file in your user "
            "configuration folder. Zoom, rotation and tones never change the original PDF. To reload a file that changed on disk, close its tab and open it again.",
        )
    )
    controls.append(
        _para(
            p,
            "On Linux, the Open dialog uses Zenity (or your desktop's file chooser portal); the .deb package installs it automatically. "
            "On all platforms the app works completely offline.",
        )
    )
    controls.append(ft.Container(height=8))

    return _dialog_shell(
        p,
        page,
        "Help & Guide",
        ft.Icons.HELP_OUTLINE_ROUNDED,
        ft.Column(controls=controls, spacing=0, tight=True),
        [_action_button(p, "Got it", on_close, filled=True)],
        width=640,
        scrollable=True,
    )


# --------------------------------------------------------------------------- properties

def build_properties_dialog(
    page: ft.Page,
    p: Palette,
    sections: Sequence[tuple[str, Sequence[tuple[str, str]]]],
    on_close: Callable,
) -> ft.AlertDialog:
    """Read-only list of document metadata grouped into sections."""
    controls: list[ft.Control] = []
    for section_index, (title, rows) in enumerate(sections):
        controls.append(
            ft.Container(
                padding=ft.Padding.only(top=6 if section_index == 0 else 16, bottom=4),
                content=ft.Text(title.upper(), size=11, weight=ft.FontWeight.W_700, color=p.primary, no_wrap=True),
            )
        )
        for label, value in rows:
            controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=8),
                    border=ft.Border.only(bottom=ft.BorderSide(1, p.border)),
                    content=ft.Row(
                        controls=[
                            ft.Text(label, size=12.5, color=p.text_muted, weight=ft.FontWeight.W_500, width=118),
                            ft.Container(
                                expand=True,
                                content=ft.Text(
                                    value if value not in (None, "") else "—",
                                    size=13,
                                    color=p.text if value else p.text_muted,
                                    selectable=True,
                                    style=ft.TextStyle(height=1.35),
                                ),
                            ),
                        ],
                        spacing=12,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                )
            )
    controls.append(ft.Container(height=4))
    return _dialog_shell(
        p,
        page,
        "Document properties",
        ft.Icons.INFO_OUTLINE_ROUNDED,
        ft.Column(controls=controls, spacing=0, tight=True),
        [_action_button(p, "Close", on_close, filled=True)],
        width=540,
    )


# --------------------------------------------------------------------------- about

def build_about_dialog(page: ft.Page, p: Palette, on_close: Callable) -> ft.AlertDialog:
    feature = lambda icon, text: ft.Row(  # noqa: E731
        controls=[
            ft.Icon(icon, size=16, color=p.primary),
            ft.Text(text, size=12.5, color=p.text_secondary, expand=True, style=ft.TextStyle(height=1.35)),
        ],
        spacing=8,
        vertical_alignment=ft.CrossAxisAlignment.START,
    )
    content = ft.Column(
        controls=[
            ft.Row(
                controls=[
                    ft.Container(
                        width=72,
                        height=72,
                        border_radius=20,
                        alignment=ft.Alignment.CENTER,
                        bgcolor=p.surface_alt,
                        shadow=[ft.BoxShadow(blur_radius=18, offset=ft.Offset(0, 6), color=hex_rgba(p.primary, 0.28))],
                        content=ft.Image(src=asset_bytes("icon_256.png"), width=72, height=72),
                    ),
                    ft.Column(
                        controls=[
                            ft.Text(
                                spans=[
                                    ft.TextSpan("PDF", style=ft.TextStyle(color=p.text, weight=ft.FontWeight.W_800)),
                                    ft.TextSpan("Hero", style=ft.TextStyle(color=p.primary, weight=ft.FontWeight.W_800)),
                                ],
                                size=24,
                            ),
                            ft.Text(f"Version {__version__}", size=12.5, color=p.text_muted, weight=ft.FontWeight.W_500),
                        ],
                        spacing=2,
                        tight=True,
                        horizontal_alignment=ft.CrossAxisAlignment.START,
                    ),
                ],
                spacing=16,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            ft.Container(height=4),
            ft.Text(
                "A fast, friendly desktop PDF reader. Crisp vector rendering, instant search, thumbnails, outlines, reading tones and a "
                "distraction-free presentation mode — all completely offline.",
                size=13,
                color=p.text_secondary,
                style=ft.TextStyle(height=1.5),
            ),
            ft.Container(
                margin=ft.Padding.only(top=12, bottom=4),
                padding=ft.Padding.all(14),
                border_radius=14,
                bgcolor=p.surface,
                border=ft.Border.all(1, p.border),
                content=ft.Column(
                    controls=[
                        feature(ft.Icons.BOLT_ROUNDED, "Rendered with MuPDF (PyMuPDF) for sharp text and fast, lazy page loading"),
                        feature(ft.Icons.LAYERS_ROUNDED, "Interface built with Flet (Flutter) for a native desktop experience"),
                        feature(ft.Icons.WIFI_OFF_ROUNDED, "No accounts, no tracking, no network access — your files stay on your device"),
                    ],
                    spacing=9,
                    tight=True,
                ),
            ),
            ft.Container(height=6),
            ft.Row(
                controls=[
                    ft.Text(f"License: {APP_LICENSE}", size=12, color=p.text_muted),
                    ft.Container(expand=True),
                    ft.Text(APP_REPO_URL.replace("https://", ""), size=12, color=p.primary, weight=ft.FontWeight.W_600),
                ],
                spacing=8,
            ),
            ft.Text(APP_TAGLINE, size=12, color=p.text_muted, italic=True),
        ],
        spacing=8,
        tight=True,
    )
    return _dialog_shell(
        p,
        page,
        f"About {APP_NAME}",
        ft.Icons.AUTO_AWESOME_ROUNDED,
        content,
        [_action_button(p, "Close", on_close, filled=True)],
        width=500,
    )


# --------------------------------------------------------------------------- info

def build_info_dialog(
    page: ft.Page,
    p: Palette,
    title: str,
    message: str,
    steps: Sequence[str],
    on_close: Callable,
    *,
    icon: str = "STAR_ROUNDED",
) -> ft.AlertDialog:
    """Informational dialog with an optional numbered list of steps."""
    icon = getattr(ft.Icons, icon, ft.Icons.STAR_ROUNDED)
    controls: list[ft.Control] = [
        ft.Text(message, size=13.5, color=p.text_secondary, style=ft.TextStyle(height=1.5)),
    ]
    if steps:
        controls.append(ft.Container(height=8))
        for number, step in enumerate(steps, start=1):
            controls.append(
                ft.Container(
                    padding=ft.Padding.symmetric(vertical=5),
                    content=ft.Row(
                        controls=[
                            ft.Container(
                                width=24,
                                height=24,
                                border_radius=12,
                                bgcolor=p.primary_soft,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Text(str(number), size=12, weight=ft.FontWeight.W_700, color=p.on_primary_soft),
                            ),
                            ft.Container(
                                expand=True,
                                content=ft.Text(step, size=13, color=p.text, style=ft.TextStyle(height=1.4)),
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.START,
                    ),
                )
            )
    return _dialog_shell(
        p, page, title, icon, ft.Column(controls=controls, spacing=2, tight=True),
        [_action_button(p, "Got it", on_close, filled=True)], width=470, scrollable=False,
    )


# --------------------------------------------------------------------------- confirm

def build_confirm_dialog(
    page: ft.Page,
    p: Palette,
    title: str,
    message: str,
    confirm_label: str,
    on_confirm: Callable,
    on_close: Callable,
    *,
    danger: bool = False,
) -> ft.AlertDialog:
    """A simple yes/no confirmation."""
    content = ft.Text(message, size=13.5, color=p.text_secondary, style=ft.TextStyle(height=1.5))
    return _dialog_shell(
        p,
        page,
        title,
        ft.Icons.HELP_OUTLINE_ROUNDED,
        content,
        [
            _action_button(p, "Cancel", on_close),
            _action_button(p, confirm_label, on_confirm, filled=True, danger=danger),
        ],
        width=400,
        scrollable=False,
    )
