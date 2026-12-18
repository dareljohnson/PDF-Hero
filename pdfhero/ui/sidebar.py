"""Collapsible sidebar with Pages (thumbnails), Outline, Saved and Search tabs."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

import flet as ft

from ..core.document import OutlineItem, SearchHit
from .theme import RADIUS_MD, RADIUS_SM, SIDEBAR_W, hex_rgba
from .viewer import tone_paper_color
from .widgets import badge, ghost_button, icon_btn

if TYPE_CHECKING:  # pragma: no cover
    from .app import PDFHeroApp

TAB_DEFS: tuple[tuple[str, str, str], ...] = (
    ("pages", ft.Icons.VIEW_AGENDA_OUTLINED, "Pages"),
    ("outline", ft.Icons.TOC_ROUNDED, "Outline"),
    ("saved", ft.Icons.BOOKMARK_BORDER_ROUNDED, "Saved bookmarks"),
    ("search", ft.Icons.SEARCH_ROUNDED, "Search"),
)
TAB_LABELS = {key: label for key, _, label in TAB_DEFS}

THUMB_MAX_W = 126.0
THUMB_MAX_H = 174.0
THUMB_ITEM_H = 226
SEARCH_ROW_H = 76


@dataclass
class SearchState:
    """Everything the UI needs to know about the active search."""

    query: str = ""
    match_case: bool = False
    hits: list[SearchHit] = field(default_factory=list)
    current: int = -1
    busy: bool = False
    done: bool = False
    token: int = 0
    search_id: int = 0
    truncated: bool = False

    def reset_results(self) -> None:
        self.hits = []
        self.current = -1
        self.done = False
        self.busy = False
        self.truncated = False


@dataclass
class ThumbSlot:
    """A reusable thumbnail row currently bound to one page (or parked)."""

    item: ft.Container
    img_box: ft.Container
    label: ft.Text
    page: Optional[int] = None
    width: float = 0.0
    height: float = 0.0
    displayed_key: Optional[tuple] = None


class SidebarPanel:
    """Builds and manages the sidebar for one generation of the UI."""

    def __init__(self, app: "PDFHeroApp") -> None:
        self.app = app
        self.p = app.palette
        self.tab = app.sidebar_tab
        self.gen = app.render_gen
        self.thumb_scroll_y = 0.0
        self.thumb_view_h = 600.0
        self.thumb_stack: Optional[ft.Stack] = None
        self.thumb_assigned: dict[int, ThumbSlot] = {}
        self._thumb_free: list[ThumbSlot] = []
        self._thumb_pool: list[ThumbSlot] = []
        self.thumb_list: Optional[ft.ListView] = None
        self.outline_rows: list[tuple[OutlineItem, ft.Container, ft.Text]] = []
        self.outline_active: int = -1
        self.body = ft.Container(expand=True, padding=0)

        # Search tab widgets (kept alive across result updates so typing isn't interrupted)
        self.search_field: Optional[ft.TextField] = None
        self.search_spinner: Optional[ft.ProgressRing] = None
        self.search_status: Optional[ft.Text] = None
        self.search_nav: Optional[ft.Container] = None
        self.search_nav_label: Optional[ft.Text] = None
        self.search_prev_btn: Optional[ft.IconButton] = None
        self.search_next_btn: Optional[ft.IconButton] = None
        self.search_results: Optional[ft.ListView] = None
        self.search_empty: Optional[ft.Container] = None

        self.tab_buttons: dict[str, ft.IconButton] = {}
        tab_row = ft.Row(
            controls=[
                self._make_tab_button(key, icon, label) for key, icon, label in TAB_DEFS
            ],
            spacing=4,
        )
        self.header = ft.Container(
            padding=ft.Padding.only(left=12, right=10, top=9, bottom=9),
            content=ft.Row(
                controls=[
                    tab_row,
                    ft.Container(expand=True),
                    icon_btn(
                        self.p,
                        ft.Icons.CHEVRON_LEFT_ROUNDED,
                        lambda e: self.app.toggle_sidebar(),
                        tooltip="Collapse sidebar",
                        icon_size=22,
                        width=34,
                        height=34,
                    ),
                ],
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        self.root = ft.Container(
            width=SIDEBAR_W,
            bgcolor=self.p.surface,
            border=ft.Border.only(right=ft.BorderSide(1, self.p.border)),
            content=ft.Column(controls=[self.header, self.body], spacing=0, expand=True),
        )
        self.show_tab(self.tab, focus_search=app.consume_pending_search_focus(self.tab))

    # ------------------------------------------------------------------ frame
    def _make_tab_button(self, key: str, icon: str, label: str) -> ft.IconButton:
        btn = icon_btn(
            self.p,
            icon,
            lambda e, k=key: self.app.set_sidebar_tab(k),
            tooltip=label,
            width=40,
            height=34,
        )
        self.tab_buttons[key] = btn
        return btn

    def _refresh_tab_buttons(self) -> None:
        for key, btn in self.tab_buttons.items():
            selected = key == self.tab
            btn.icon_color = self.p.primary if selected else self.p.text_muted
            btn.bgcolor = self.p.primary_soft if selected else None
        try:
            self.header.update()
        except Exception:
            pass

    def _title_row(self, title: str, count: Optional[int] = None, trailing: Optional[ft.Control] = None) -> ft.Container:
        p = self.p
        row: list[ft.Control] = [
            ft.Text(title, size=13.5, weight=ft.FontWeight.W_700, color=p.text),
        ]
        if count is not None:
            row.append(badge(p, str(count), size=11, padding_h=8, padding_v=2))
        row.append(ft.Container(expand=True))
        if trailing is not None:
            row.append(trailing)
        return ft.Container(
            padding=ft.Padding.only(left=16, right=12, top=4, bottom=8),
            content=ft.Row(row, spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

    def _empty_state(self, icon: str, title: str, text: str) -> ft.Container:
        p = self.p
        return ft.Container(
            padding=ft.Padding.symmetric(horizontal=26, vertical=26),
            content=ft.Column(
                controls=[
                    ft.Container(
                        width=52,
                        height=52,
                        border_radius=16,
                        bgcolor=p.surface_alt,
                        alignment=ft.Alignment.CENTER,
                        content=ft.Icon(icon, size=26, color=p.text_muted),
                    ),
                    ft.Text(title, size=14, weight=ft.FontWeight.W_700, color=p.text, text_align=ft.TextAlign.CENTER),
                    ft.Text(text, size=12.5, color=p.text_secondary, text_align=ft.TextAlign.CENTER, style=ft.TextStyle(height=1.45)),
                ],
                spacing=8,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    # ------------------------------------------------------------------ tabs
    def show_tab(self, tab: str, *, focus_search: bool = False) -> None:
        """Render the given tab into the sidebar body."""
        self.tab = tab
        if tab != "search" or not focus_search:
            # Leaving (or rebuilding) the search tab must release keyboard focus.
            self.app.set_input_focus(False)
        self._refresh_tab_buttons()
        self.thumb_list = None
        self.thumb_stack = None
        self.search_field = None
        self.outline_rows = []
        if tab == "pages":
            self.body.content = self._build_pages()
        elif tab == "outline":
            self.body.content = self._build_outline()
        elif tab == "saved":
            self.body.content = self._build_saved()
        else:
            self.body.content = self._build_search(focus=focus_search)
        try:
            self.body.update()
        except Exception:
            pass
        if tab == "pages":
            self.app.request_thumbs(self.thumb_visible_range())

    # ------------------------------------------------------------------ pages (thumbnails)
    def _thumb_geometry(self, page: int) -> tuple[float, float]:
        session = self.app.session
        assert session is not None
        dw, dh = session.display_size(page, self.app.rotation)
        scale = min(THUMB_MAX_W / dw, THUMB_MAX_H / dh)
        return max(24.0, dw * scale), max(24.0, dh * scale)

    def _build_pages(self) -> ft.Control:
        session = self.app.session
        assert session is not None
        self.thumb_assigned = {}
        self._thumb_free = []
        self._thumb_pool = []
        self.thumb_scroll_y = 0.0
        # One Stack as tall as every thumbnail row, holding only a small pool of
        # recycled row widgets.  This keeps the Pages tab O(visible pages) in
        # Flet controls even for documents with thousands of pages.
        self.thumb_stack = ft.Stack(
            width=SIDEBAR_W - 1,
            height=session.page_count * THUMB_ITEM_H + 16,
            controls=[],
            alignment=ft.Alignment.TOP_LEFT,
        )
        self.thumb_list = ft.ListView(
            controls=[self.thumb_stack],
            expand=True,
            spacing=0,
            padding=0,
            on_scroll=self._on_thumb_scroll,
            scroll_interval=50,
            build_controls_on_demand=False,
        )
        # When the Pages tab is (re)built for a document that is not at the top
        # (a newly activated tab, a theme or zoom change), start the thumbnail
        # strip around the current page instead of at page 1.
        if self.app.current_page >= 2:
            self.app.page.run_task(self._scroll_thumbs_initially, self.thumb_list, self.app.current_page)
        return ft.Column(
            controls=[
                self._title_row("Pages", session.page_count),
                ft.Container(expand=True, content=self.thumb_list),
            ],
            spacing=0,
            expand=True,
        )

    @staticmethod
    async def _scroll_thumbs_initially(control: ft.ListView, page: int) -> None:
        await asyncio.sleep(0.08)
        try:
            await control.scroll_to(offset=max(0.0, page * THUMB_ITEM_H - 60.0), duration=0)
        except Exception:
            pass

    def _make_thumb_slot(self) -> ThumbSlot:
        p = self.p
        img_box = ft.Container(
            width=10,
            height=10,
            border_radius=3,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            alignment=ft.Alignment.CENTER,
            shadow=[
                ft.BoxShadow(
                    blur_radius=10,
                    offset=ft.Offset(0, 3),
                    color=hex_rgba(p.page_shadow, 0.16 if not p.dark else 0.45),
                )
            ],
        )
        label = ft.Text("", size=12, weight=ft.FontWeight.W_500)
        item = ft.Container(
            left=10,
            top=0,
            width=SIDEBAR_W - 20,
            height=THUMB_ITEM_H,
            visible=False,
            padding=ft.Padding.only(top=8),
            alignment=ft.Alignment.TOP_CENTER,
            border_radius=RADIUS_MD,
            bgcolor="#00000000",
            content=ft.Column(
                controls=[img_box, label],
                spacing=6,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        slot = ThumbSlot(item=item, img_box=img_box, label=label)
        item.on_click = lambda e, s=slot: self._thumb_clicked(s)
        self._thumb_pool.append(slot)
        return slot

    def _thumb_clicked(self, slot: ThumbSlot) -> None:
        if slot.page is not None:
            self.app.page.run_task(self.app.on_thumb_clicked, slot.page)

    def _bind_thumb(self, slot: ThumbSlot, page: int) -> None:
        p = self.p
        tw, th = self._thumb_geometry(page)
        selected = page == self.app.current_page
        paper = tone_paper_color(self.app.tone, p)
        slot.page = page
        slot.width = tw
        slot.height = th
        slot.displayed_key = None
        slot.item.top = page * THUMB_ITEM_H + 2
        slot.item.bgcolor = p.primary_soft if selected else "#00000000"
        slot.item.visible = True
        slot.img_box.width = tw
        slot.img_box.height = th
        slot.img_box.bgcolor = paper
        slot.img_box.border = ft.Border.all(2, p.primary) if selected else None
        slot.img_box.content = ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=22, color=hex_rgba(p.text_muted, 0.45))
        slot.label.value = str(page + 1)
        slot.label.color = p.primary if selected else p.text_secondary
        slot.label.weight = ft.FontWeight.W_700 if selected else ft.FontWeight.W_500
        self.thumb_assigned[page] = slot

    def _unbind_thumb(self, slot: ThumbSlot) -> None:
        slot.page = None
        slot.displayed_key = None
        slot.item.visible = False
        slot.img_box.content = None

    def sync_thumb_pages(self, pages: list[int]) -> None:
        """Bind thumbnail slots to ``pages`` and recycle the rest (no-op if unchanged)."""
        if self.tab != "pages" or self.thumb_stack is None:
            return
        desired = set(pages)
        changed = False
        for page in list(self.thumb_assigned.keys()):
            if page not in desired:
                slot = self.thumb_assigned.pop(page)
                self._unbind_thumb(slot)
                self._thumb_free.append(slot)
                changed = True
        for page in pages:
            if page in self.thumb_assigned:
                continue
            slot = self._thumb_free.pop() if self._thumb_free else self._make_thumb_slot()
            if slot.item not in self.thumb_stack.controls:
                self.thumb_stack.controls.append(slot.item)
            self._bind_thumb(slot, page)
            changed = True
        if changed:
            try:
                self.thumb_stack.update()
            except Exception:
                pass

    def _on_thumb_scroll(self, e: ft.OnScrollEvent) -> None:
        self.thumb_scroll_y = float(e.pixels)
        self.thumb_view_h = float(e.viewport_dimension)
        self.app.request_thumbs(self.thumb_visible_range())

    def thumb_visible_range(self) -> list[int]:
        session = self.app.session
        if session is None or self.tab != "pages" or self.thumb_list is None:
            return []
        count = session.page_count
        first = max(0, int(self.thumb_scroll_y // THUMB_ITEM_H) - 1)
        last = min(count - 1, int((self.thumb_scroll_y + self.thumb_view_h) // THUMB_ITEM_H) + 2)
        return list(range(first, last + 1))

    def apply_thumb(self, page: int, key: tuple, png: bytes) -> bool:
        """Display a rendered thumbnail if its page is currently bound to a slot."""
        if self.tab != "pages":
            return False
        slot = self.thumb_assigned.get(page)
        if slot is None or slot.displayed_key == key:
            return False
        slot.img_box.content = ft.Image(
            src=png,
            width=slot.width,
            height=slot.height,
            fit=ft.BoxFit.FILL,
            gapless_playback=True,
            filter_quality=ft.FilterQuality.HIGH,
        )
        slot.displayed_key = key
        try:
            slot.img_box.update()
        except Exception:
            pass
        return True

    def thumb_placeholder_color(self) -> str:
        return tone_paper_color(self.app.tone, self.p)

    def _scroll_thumb_list_to(self, page: int) -> None:
        if self.thumb_list is None or self.tab != "pages":
            return
        top = page * THUMB_ITEM_H + 2
        height = self.thumb_view_h
        if top < self.thumb_scroll_y + 4 or top + THUMB_ITEM_H > self.thumb_scroll_y + height - 4:
            target = max(0.0, top - 60.0)
            self.app.page.run_task(self._scroll_control, self.thumb_list, target)

    @staticmethod
    async def _scroll_control(control: ft.Control, offset: float) -> None:
        try:
            await control.scroll_to(offset=offset, duration=150)
        except Exception:
            pass

    # ------------------------------------------------------------------ outline
    def _build_outline(self) -> ft.Control:
        p = self.p
        session = self.app.session
        assert session is not None
        entries = session.toc
        if not entries:
            return ft.Column(
                controls=[
                    self._title_row("Outline"),
                    self._empty_state(
                        ft.Icons.ACCOUNT_TREE_OUTLINED,
                        "No outline in this PDF",
                        "This document doesn't include a table of contents. You can still bookmark pages yourself — they'll appear in the Saved tab.",
                    ),
                ],
                spacing=0,
                expand=True,
            )
        controls: list[ft.Control] = []
        self.outline_rows = []
        current = self.app.current_page
        active = -1
        for idx, item in enumerate(entries):
            if item.page >= 0 and item.page <= current:
                active = idx
        self.outline_active = active
        indentation = 12.0
        for idx, item in enumerate(entries):
            indent = (max(1, item.level) - 1) * 14.0
            is_active = idx == active
            is_top = item.level <= 1
            enabled = item.page >= 0
            title = ft.Text(
                item.title,
                size=12.5,
                weight=ft.FontWeight.W_600 if (is_top or is_active) else ft.FontWeight.W_400,
                color=(p.primary if is_active else (p.text if is_top else p.text_secondary)) if enabled else p.text_muted,
                max_lines=2,
                overflow=ft.TextOverflow.ELLIPSIS,
                style=ft.TextStyle(height=1.3),
                expand=True,
            )
            row = ft.Container(
                padding=ft.Padding.only(left=indentation + indent, right=12, top=7, bottom=7),
                margin=ft.Padding.only(left=8, right=8, top=1, bottom=1),
                border_radius=RADIUS_SM + 2,
                bgcolor=p.primary_soft if is_active else "#00000000",
                on_click=(lambda e, it=item: self.app.on_outline_clicked(it)) if enabled else None,
                tooltip=f"Go to page {item.page + 1}" if enabled else "No destination",
                content=ft.Row(
                    controls=[
                        ft.Container(
                            width=5,
                            height=5,
                            border_radius=3,
                            bgcolor=(p.primary if (is_top or is_active) else p.border_strong) if enabled else p.border,
                            margin=ft.Padding.only(right=8, top=3),
                        ),
                        title,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.START,
                    spacing=3,
                ),
            )
            self.outline_rows.append((item, row, title))
            controls.append(row)
        listing = ft.ListView(
            controls=controls,
            expand=True,
            spacing=0,
            padding=ft.Padding.only(top=2, bottom=14),
            build_controls_on_demand=True,
        )
        return ft.Column(
            controls=[self._title_row("Outline", len(entries)), ft.Container(expand=True, content=listing)],
            spacing=0,
            expand=True,
        )

    def _refresh_outline_selection(self) -> None:
        p = self.p
        entries = [row[0] for row in self.outline_rows]
        active = -1
        for idx, item in enumerate(entries):
            if item.page >= 0 and item.page <= self.app.current_page:
                active = idx
        if active == self.outline_active:
            return
        old = self.outline_active
        self.outline_active = active
        for idx in (old, active):
            if not (0 <= idx < len(self.outline_rows)):
                continue
            item, row, title = self.outline_rows[idx]
            is_active = idx == active
            is_top = item.level <= 1
            row.bgcolor = p.primary_soft if is_active else "#00000000"
            title.color = p.primary if is_active else (p.text if is_top else p.text_secondary)
            title.weight = ft.FontWeight.W_600 if (is_top or is_active) else ft.FontWeight.W_400
            try:
                row.update()
            except Exception:
                pass

    # ------------------------------------------------------------------ saved bookmarks
    def _build_saved(self) -> ft.Control:
        p = self.p
        session = self.app.session
        assert session is not None
        bookmarks = self.app.settings.bookmarks_for(str(session.path))
        current = self.app.current_page
        is_bookmarked = any(int(b["page"]) == current for b in bookmarks)
        if is_bookmarked:
            toggle = ghost_button(
                p,
                f"Remove bookmark from page {current + 1}",
                lambda e: self.app.toggle_bookmark(),
                icon=ft.Icons.BOOKMARK_REMOVE_OUTLINED,
                color=p.text_secondary,
                bgcolor=p.surface_alt,
                height=38,
            )
        else:
            toggle = ghost_button(
                p,
                f"Bookmark page {current + 1}",
                lambda e: self.app.toggle_bookmark(),
                icon=ft.Icons.BOOKMARK_ADD_OUTLINED,
                color=p.on_primary_soft,
                bgcolor=p.primary_soft,
                height=38,
            )
        controls: list[ft.Control] = [
            self._title_row("Saved bookmarks", len(bookmarks)),
            ft.Container(padding=ft.Padding.only(left=14, right=14, bottom=10), content=ft.Row([ft.Container(expand=True, content=toggle)])),
        ]
        if not bookmarks:
            controls.append(
                self._empty_state(
                    ft.Icons.BOOKMARK_BORDER_ROUNDED,
                    "No saved bookmarks yet",
                    "Press B or use the button above to bookmark the page you're reading. Your bookmarks are remembered for each file.",
                )
            )
            return ft.Column(controls=controls, spacing=0, expand=True)

        rows: list[ft.Control] = []
        for entry in bookmarks:
            page = int(entry["page"])
            selected = page == current
            label = str(entry.get("label") or f"Page {page + 1}")
            rows.append(
                ft.Container(
                    margin=ft.Padding.only(left=8, right=8, top=2, bottom=2),
                    padding=ft.Padding.only(left=10, right=6, top=8, bottom=8),
                    border_radius=RADIUS_MD,
                    bgcolor=p.primary_soft if selected else "#00000000",
                    on_click=lambda e, pg=page: self.app.on_bookmark_clicked(pg),
                    content=ft.Row(
                        controls=[
                            ft.Container(
                                width=34,
                                height=34,
                                border_radius=10,
                                bgcolor=p.surface if selected else p.surface_alt,
                                alignment=ft.Alignment.CENTER,
                                content=ft.Icon(ft.Icons.BOOKMARK_ROUNDED, size=18, color=p.primary),
                            ),
                            ft.Column(
                                controls=[
                                    ft.Text(f"Page {page + 1}", size=13, weight=ft.FontWeight.W_600, color=p.text, no_wrap=True),
                                    ft.Text(label, size=11.5, color=p.text_secondary, max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                                ],
                                spacing=1,
                                tight=True,
                                expand=True,
                            ),
                            icon_btn(
                                p,
                                ft.Icons.CLOSE_ROUNDED,
                                lambda e, pg=page: self.app.remove_bookmark(pg),
                                tooltip="Remove bookmark",
                                icon_size=17,
                                width=30,
                                height=30,
                                color=p.text_muted,
                            ),
                        ],
                        spacing=10,
                        vertical_alignment=ft.CrossAxisAlignment.CENTER,
                    ),
                )
            )
        listing = ft.ListView(controls=rows, expand=True, spacing=0, padding=ft.Padding.only(top=2, bottom=14))
        controls.append(ft.Container(expand=True, content=listing))
        return ft.Column(controls=controls, spacing=0, expand=True)

    def refresh_saved(self) -> None:
        """Re-render the Saved tab after bookmarks change (no-op if another tab shows)."""
        if self.tab != "saved":
            return
        self.body.content = self._build_saved()
        try:
            self.body.update()
        except Exception:
            pass

    # ------------------------------------------------------------------ search
    def _build_search(self, *, focus: bool = False) -> ft.Control:
        p = self.p
        state = self.app.search
        self.search_field = ft.TextField(
            value=state.query,
            hint_text="Search in document",
            prefix_icon=ft.Icons.SEARCH_ROUNDED,
            suffix=icon_btn(
                p,
                ft.Icons.CLOSE_ROUNDED,
                lambda e: self.app.clear_search(),
                tooltip="Clear search",
                icon_size=16,
                width=30,
                height=30,
                color=p.text_muted,
            ),
            text_size=13.5,
            color=p.text,
            hint_style=ft.TextStyle(size=13.5, color=p.text_muted),
            cursor_color=p.primary,
            selection_color=hex_rgba(p.primary, 0.25),
            filled=True,
            fill_color=p.surface_alt,
            border=ft.NoInputBorder(),
            border_radius=RADIUS_MD,
            border_width=0,
            focused_border_width=0,
            content_padding=ft.Padding.only(left=10, right=2, top=13, bottom=12),
            dense=True,
            autofocus=focus,
            on_change=lambda e: self.app.on_search_query_changed(e.control.value or ""),
            on_submit=lambda e: self.app.on_search_submit(e.control.value or ""),
            on_focus=lambda e: self.app.set_input_focus(True),
            on_blur=lambda e: self.app.set_input_focus(False),
        )
        self.match_case_switch = ft.Switch(
            value=state.match_case,
            label="Match case",
            label_position=ft.LabelPosition.RIGHT,
            active_color=p.primary_fill,
            active_track_color=hex_rgba(p.primary_fill, 0.45),
            label_text_style=ft.TextStyle(size=12.5, color=p.text_secondary, weight=ft.FontWeight.W_500),
            on_change=lambda e: self.app.set_search_match_case(bool(e.control.value)),
            scale=0.8,
        )
        self.search_spinner = ft.ProgressRing(width=14, height=14, stroke_width=2.2, color=p.primary, visible=False)
        self.search_status = ft.Text("", size=12, color=p.text_secondary, weight=ft.FontWeight.W_500, expand=True)
        status_row = ft.Container(
            padding=ft.Padding.only(left=16, right=14, top=2, bottom=8),
            content=ft.Row([self.search_spinner, self.search_status], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        self.search_nav_label = ft.Text("", size=12.5, color=p.text, weight=ft.FontWeight.W_600)
        self.search_prev_btn = icon_btn(
            p, ft.Icons.KEYBOARD_ARROW_UP_ROUNDED, lambda e: self.app.prev_match(), tooltip="Previous match (Shift+F3)", width=30, height=30, icon_size=20
        )
        self.search_next_btn = icon_btn(
            p, ft.Icons.KEYBOARD_ARROW_DOWN_ROUNDED, lambda e: self.app.next_match(), tooltip="Next match (F3)", width=30, height=30, icon_size=20
        )
        self.search_nav = ft.Container(
            padding=ft.Padding.only(left=16, right=10, top=0, bottom=6),
            visible=False,
            content=ft.Row(
                controls=[
                    self.search_nav_label,
                    ft.Container(expand=True),
                    self.search_prev_btn,
                    self.search_next_btn,
                ],
                spacing=2,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        self.search_results = ft.ListView(
            controls=[],
            expand=True,
            spacing=0,
            item_extent=SEARCH_ROW_H,
            padding=ft.Padding.only(left=8, right=8, top=0, bottom=14),
            build_controls_on_demand=True,
        )
        self.search_empty = ft.Container(expand=True, content=self._search_prompt())
        results_area = ft.Container(expand=True, content=ft.Column(controls=[self.search_results, self.search_empty], spacing=0, expand=True))
        # Show list when it has rows, otherwise show the empty/prompt panel.
        self.search_results.visible = False
        self.search_empty.visible = True

        column = ft.Column(
            controls=[
                self._title_row("Search"),
                ft.Container(padding=ft.Padding.only(left=14, right=14, bottom=6), content=self.search_field),
                ft.Container(padding=ft.Padding.only(left=18, right=14, bottom=2), content=self.match_case_switch),
                status_row,
                self.search_nav,
                results_area,
            ],
            spacing=0,
            expand=True,
        )
        # Populate initial status without requiring a page update.
        self._update_search_widgets(update=False)
        return column

    def _search_prompt(self) -> ft.Control:
        return self._empty_state(
            ft.Icons.MANAGE_SEARCH_ROUNDED,
            "Find text in this document",
            "Type a word or phrase above. Results appear as you type — press Enter to search immediately. Matches are highlighted right on the page.",
        )

    def _snippet_text(self, hit: SearchHit) -> ft.Text:
        p = self.p
        highlight_bg = "#FDE047" if not p.dark else "#FACC15"
        highlight_fg = "#1F2937"
        spans: list[ft.TextSpan] = []
        if 0 <= hit.match_start < hit.match_end <= len(hit.snippet):
            before = hit.snippet[: hit.match_start]
            match = hit.snippet[hit.match_start : hit.match_end]
            after = hit.snippet[hit.match_end :]
            if before:
                spans.append(ft.TextSpan(before, style=ft.TextStyle(color=p.text_secondary)))
            spans.append(
                ft.TextSpan(
                    match,
                    style=ft.TextStyle(color=highlight_fg, weight=ft.FontWeight.W_700, bgcolor=highlight_bg),
                )
            )
            if after:
                spans.append(ft.TextSpan(after, style=ft.TextStyle(color=p.text_secondary)))
        else:
            spans.append(ft.TextSpan(hit.snippet, style=ft.TextStyle(color=p.text_secondary)))
        return ft.Text(spans=spans, size=12.5, style=ft.TextStyle(height=1.35), max_lines=2, overflow=ft.TextOverflow.ELLIPSIS)

    def _result_row(self, index: int, hit: SearchHit) -> ft.Container:
        p = self.p
        selected = index == self.app.search.current
        return ft.Container(
            height=SEARCH_ROW_H - 2,
            margin=ft.Padding.symmetric(vertical=1),
            padding=ft.Padding.only(left=10, right=10, top=7, bottom=7),
            border_radius=RADIUS_MD,
            bgcolor=p.primary_soft if selected else "#00000000",
            on_click=lambda e, idx=index: self.app.on_search_result_clicked(idx),
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            badge(p, f"Page {hit.page + 1}", bgcolor=p.surface if selected else p.surface_alt,
                                  color=p.primary if selected else p.text_secondary, size=10.5, padding_h=7, padding_v=2),
                        ],
                        spacing=6,
                    ),
                    self._snippet_text(hit),
                ],
                spacing=4,
                tight=True,
            ),
        )

    def _update_search_widgets(self, *, update: bool = True) -> None:
        if self.search_field is None:
            return
        state = self.app.search
        query = state.query.strip()
        if self.search_field.value != state.query:
            # Keep the box in sync when the query changed programmatically
            # (e.g. Enter was pressed, or a search was started from a shortcut).
            self.search_field.value = state.query
        if state.busy:
            self.search_spinner.visible = True
            self.search_status.value = f"Searching for “{query}”…"
        else:
            self.search_spinner.visible = False
            if query and state.done and state.hits:
                pages = len({h.page for h in state.hits})
                extra = "+" if state.truncated else ""
                plural = "es" if len(state.hits) != 1 else ""
                page_word = "page" if pages == 1 else "pages"
                self.search_status.value = f"{len(state.hits)}{extra} match{plural} on {pages} {page_word}"
            elif query and state.done:
                self.search_status.value = f"No matches for “{query}”"
            else:
                self.search_status.value = ""

        has_hits = bool(state.hits) and not state.busy
        self.search_nav.visible = has_hits
        if has_hits:
            self.search_nav_label.value = f"Match {state.current + 1} of {len(state.hits)}{'+' if state.truncated else ''}"
            self.search_prev_btn.disabled = len(state.hits) <= 1
            self.search_next_btn.disabled = len(state.hits) <= 1

        show_results = has_hits
        self.search_results.visible = show_results
        self.search_empty.visible = not show_results
        if show_results:
            self.search_results.controls = [self._result_row(i, hit) for i, hit in enumerate(state.hits)]
        if not show_results:
            if query and state.done and not state.busy:
                self.search_empty.content = self._empty_state(
                    ft.Icons.SEARCH_OFF_ROUNDED,
                    "No matches found",
                    f"Nothing in this document matches “{query}”" + (" with Match case on." if state.match_case else ". Try a different spelling or turn on fewer options."),
                )
            else:
                self.search_empty.content = self._search_prompt()
        if update:
            try:
                self.body.update()
            except Exception:
                pass

    def select_search_result_row(self, old_index: int, new_index: int) -> None:
        """Recolour just the two affected result rows when the active match moves."""
        if self.search_results is None or not self.search_results.visible:
            return
        state = self.app.search
        controls = self.search_results.controls
        for idx in {old_index, new_index}:
            if 0 <= idx < len(controls) and idx < len(state.hits):
                controls[idx] = self._result_row(idx, state.hits[idx])
        try:
            self.search_results.update()
        except Exception:
            pass

    def refresh_search(self) -> None:
        self._update_search_widgets(update=True)
        state = self.app.search
        if state.current >= 0 and state.hits and self.search_results is not None and self.search_results.visible:
            self.scroll_search_to(state.current)

    def scroll_search_to(self, index: int) -> None:
        """Bring result row ``index`` into view in the results list."""
        if self.search_results is None or not self.search_results.visible:
            return
        target = max(0.0, index * SEARCH_ROW_H - 40.0)
        self.app.page.run_task(self._scroll_control, self.search_results, target)

    def focus_search_field(self) -> None:
        if self.search_field is not None:
            self.app.page.run_task(self._focus_control, self.search_field)

    @staticmethod
    async def _focus_control(control: ft.Control) -> None:
        try:
            await control.focus()
        except Exception:
            pass

    # ------------------------------------------------------------------ page changes
    def on_page_changed(self, old_page: int, new_page: int) -> None:
        """Update selection indicators after the current page changed."""
        if old_page == new_page:
            return
        p = self.p
        if self.tab == "pages":
            for page, selected in ((old_page, False), (new_page, True)):
                slot = self.thumb_assigned.get(page)
                if slot is None:
                    continue
                slot.item.bgcolor = p.primary_soft if selected else "#00000000"
                slot.img_box.border = ft.Border.all(2, p.primary) if selected else None
                slot.label.color = p.primary if selected else p.text_secondary
                slot.label.weight = ft.FontWeight.W_700 if selected else ft.FontWeight.W_500
                try:
                    slot.item.update()
                except Exception:
                    pass
            self._scroll_thumb_list_to(new_page)
        elif self.tab == "outline":
            self._refresh_outline_selection()
        elif self.tab == "saved":
            self.refresh_saved()
