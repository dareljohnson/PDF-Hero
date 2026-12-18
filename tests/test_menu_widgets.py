"""Regression tests for popup menu construction (no GUI required).

Flet 1.1.4's ``PopupMenuButton.items`` must contain ``ft.PopupMenuItem``
controls; passing ``ft.MenuItemButton`` entries (which belong to MenuBar)
silently breaks every popup menu, which is what happened to the zoom, page
tone and overflow menus before this guard existed.
"""

from __future__ import annotations

import dataclasses

import flet as ft

from pdfhero.ui import chrome, widgets
from pdfhero.ui.theme import DARK, LIGHT


def test_menu_item_returns_popup_menu_item():
    for palette in (LIGHT, DARK):
        item = widgets.menu_item(palette, "Night", lambda e: None, icon=ft.Icons.DARK_MODE_OUTLINED,
                                 shortcut="Ctrl+2", selected=True)
        assert isinstance(item, ft.PopupMenuItem)
        assert item.on_click is not None
        assert item.height == 38


def test_menu_button_accepts_popup_menu_items():
    palette = LIGHT
    items = [
        widgets.menu_item(palette, "Paper", lambda e: None, selected=True),
        widgets.menu_item(palette, "Sepia", lambda e: None),
        widgets.menu_item(palette, "Night", lambda e: None, danger=False, shortcut="R"),
    ]
    button = widgets.menu_button(palette, items, icon=ft.Icons.CONTRAST_ROUNDED, tooltip="Page tone")
    assert isinstance(button, ft.PopupMenuButton)
    assert button.items == items
    assert all(isinstance(entry, ft.PopupMenuItem) for entry in button.items)
    # And the popup's declared item type really is PopupMenuItem in this Flet version.
    items_field = next(f for f in dataclasses.fields(ft.PopupMenuButton) if f.name == "items")
    assert "PopupMenuItem" in str(items_field.type)


def test_builders_never_emit_menu_item_buttons():
    """Every PopupMenuButton built by the chrome must receive PopupMenuItem entries."""
    built: list[ft.PopupMenuButton] = []

    class _FakePage:
        def run_task(self, *args, **kwargs):  # pragma: no cover - not clicked in this test
            return None

        def update(self):  # pragma: no cover
            return None

    class _FakeApp:
        palette = LIGHT
        dark = False
        tone = "paper"
        zoom_mode = "fit_width"
        zoom = 1.0
        rotation = 0
        current_page = 0
        sidebar_open = True
        sidebar_tab = "pages"
        focus_mode = False
        page = _FakePage()
        doc_title = "Sample"
        file_size_text = "1.0 MB"
        tabs: list = []
        active = None
        prev_page_btn = None
        next_page_btn = None
        page_field = None
        bookmark_btn = None

        class session:  # noqa: N801 - simple namespace stand-in
            page_count = 10
            is_protected = False
            path = type("P", (), {"name": "sample.pdf", "stem": "sample"})()

        def is_current_bookmarked(self): return False
        def pick_file(self, e=None): return None
        def close_document(self, e=None): return None
        def make_default_viewer(self, e=None): return None
        def toggle_bookmark(self, e=None): return None
        def copy_page_text(self, e=None): return None
        def export_page_png(self, e=None): return None
        def show_properties(self, e=None): return None
        def set_tone(self, tone, e=None): return None
        def enter_focus_mode(self, e=None): return None
        def show_help(self, e=None): return None
        def show_about(self, e=None): return None
        def toggle_theme(self, e=None): return None
        def toggle_sidebar(self, e=None): return None
        def prev_page(self, e=None): return None
        def next_page(self, e=None): return None
        def zoom_in(self, e=None): return None
        def zoom_out(self, e=None): return None
        def set_fit_mode(self, mode, e=None): return None
        def set_zoom_preset(self, zoom, e=None): return None
        def rotate_view(self, delta=90, e=None): return None
        def open_search_tab(self, e=None): return None
        def on_page_field_submit(self, e=None): return None
        def set_page_field_focus(self, focused): return None

    app = _FakeApp()

    def collect(control):
        if isinstance(control, ft.PopupMenuButton):
            built.append(control)
        for attr in ("controls",):
            for child in getattr(control, attr, None) or []:
                collect(child)
        for attr in ("content", "leading", "trailing", "title"):
            child = getattr(control, attr, None)
            if isinstance(child, ft.Control):
                collect(child)

    collect(chrome.build_header(app))
    collect(chrome.build_toolbar(app))
    assert len(built) >= 3, "expected overflow, zoom-preset, zoom-mode and tone popup menus in the toolbar/header"
    for button in built:
        assert button.items, "popup menu has no items"
        for entry in button.items:
            assert isinstance(entry, ft.PopupMenuItem), f"bad popup entry type: {type(entry).__name__}"
