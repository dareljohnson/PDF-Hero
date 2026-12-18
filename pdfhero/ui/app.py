"""PDFHero application controller: state, rendering pipeline and event handlers."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
import webbrowser
from collections import OrderedDict
from pathlib import Path
from typing import Callable, Optional

import flet as ft

from .. import APP_NAME
from ..core import formatting as fmt
from ..core.document import (
    PageLink,
    PdfError,
    PdfPasswordIncorrect,
    PdfPasswordRequired,
    PdfSession,
    SearchHit,
)
from ..core.layout import (
    MAX_ZOOM,
    MIN_ZOOM,
    PAD_X,
    PAD_Y,
    DocLayout,
    build_layout,
    clamp,
    clamp_int,
    fit_page_zoom,
    fit_width_zoom,
    next_zoom_step,
    render_scale,
)
from ..core import platform as platform_integration
from ..core.settings import Settings, normalize_path
from . import chrome, dialogs, welcome
from .sidebar import SearchState, SidebarPanel
from .tabs import TabState, tab_labels, tab_pill_width
from .theme import (
    HEADER_H,
    SIDEBAR_W,
    STATUSBAR_H,
    TABBAR_H,
    TOOLBAR_H,
    LIGHT,
    Palette,
    flet_theme,
    hex_rgba,
    palette_for,
)
from .viewer import ViewerPanel
from .widgets import asset_path, show_snack

logger = logging.getLogger(__name__)

MAX_SEARCH_RESULTS = 500
CACHE_LIMIT_BYTES = 96 * 1024 * 1024
_MODIFIER_KEYS = {
    "Num Lock", "Caps Lock", "Scroll Lock", "Shift", "Control", "Alt", "Meta",
    "Alt Graph", "Fn", "Insert", "undefined",
}
_SAFE_URI_SCHEMES = ("http://", "https://", "mailto:")


class PDFHeroApp:
    """Owns all application state and orchestrates the Flet UI."""

    def __init__(self, page: ft.Page) -> None:
        self.page = page
        self.settings = Settings.load()
        self.palette: Palette = palette_for(False)
        self.dark: bool = False
        self._closing = False

        # Documents: one TabState per open tab.  The active tab's fields are
        # exposed as properties (session, layout, zoom, scroll_y, search, ...)
        # so every document operation naturally acts on the tab in front.
        self.tabs: list[TabState] = []
        self.active: Optional[TabState] = None
        self._doc_seq: int = 0
        self._empty_search: SearchState = SearchState()
        self.tone: str = self.settings.tone if self.settings.tone in ("paper", "sepia", "night") else "paper"

        # View state
        self.sidebar_open: bool = self.settings.sidebar_open
        self.sidebar_tab: str = self.settings.sidebar_tab
        self.focus_mode: bool = False
        self._focus_restore: Optional[dict] = None
        self.win_w: float = 0.0
        self.win_h: float = 0.0
        self.viewport_w: float = 0.0
        self.viewport_h: float = 600.0
        self.dpr: float = 1.0
        self._last_max_scroll: Optional[float] = None

        # UI references (rebuilt often; always reset in _compose_root)
        self.viewer_panel: Optional[ViewerPanel] = None
        self.sidebar_panel: Optional[SidebarPanel] = None
        self.page_field: Optional[ft.TextField] = None
        self.status_page_text: Optional[ft.Text] = None
        self.status_meta_text: Optional[ft.Text] = None
        self.prev_page_btn: Optional[ft.IconButton] = None
        self.next_page_btn: Optional[ft.IconButton] = None
        self.bookmark_btn: Optional[ft.IconButton] = None
        self.focus_label: Optional[ft.Text] = None
        self._tab_strip: Optional[ft.Row] = None
        self._tab_strip_scroll: float = 0.0
        self._tab_strip_view_w: float = 0.0

        # Rendering pipeline
        self._queue: asyncio.PriorityQueue = asyncio.PriorityQueue()
        self.render_gen: int = 0
        self._job_seq: int = 0
        self._pending: set[tuple] = set()
        self._wanted: set[tuple] = set()
        self._wanted_thumbs: set[tuple] = set()
        self._cache: "OrderedDict[tuple, bytes]" = OrderedDict()
        self._cache_bytes: int = 0
        self._render_loop_task: Optional[asyncio.Task] = None

        # Interaction state
        self._search_debounce_due: Optional[float] = None
        self._search_debounce_runner = None
        self._search_focus_pending: bool = False
        self._search_field_focused: bool = False
        self._page_field_focused: bool = False
        self._focus_sink: Optional[ft.KeyboardListener] = None
        self._modal_stack: list[tuple[ft.Control, Optional[Callable]]] = []
        self._reflow_token: int = 0
        self._progress_due: Optional[float] = None
        self._progress_runner = None
        self._opening: bool = False
        self._picker = None
        self._clipboard = None

    # ------------------------------------------------------------------ active-tab proxies
    @property
    def session(self) -> Optional[PdfSession]:
        return self.active.session if self.active is not None else None

    @session.setter
    def session(self, value: Optional[PdfSession]) -> None:
        if self.active is not None and value is not None:
            self.active.session = value

    @property
    def doc_token(self) -> int:
        return self.active.doc_token if self.active is not None else 0

    @property
    def doc_title(self) -> str:
        return self.active.title if self.active is not None else ""

    @doc_title.setter
    def doc_title(self, value: str) -> None:
        if self.active is not None:
            self.active.title = value

    @property
    def file_size_text(self) -> str:
        return self.active.file_size_text if self.active is not None else ""

    @file_size_text.setter
    def file_size_text(self, value: str) -> None:
        if self.active is not None:
            self.active.file_size_text = value

    @property
    def layout(self) -> Optional[DocLayout]:
        return self.active.layout if self.active is not None else None

    @layout.setter
    def layout(self, value: Optional[DocLayout]) -> None:
        if self.active is not None:
            self.active.layout = value

    @property
    def rotation(self) -> int:
        return self.active.rotation if self.active is not None else 0

    @rotation.setter
    def rotation(self, value: int) -> None:
        if self.active is not None:
            self.active.rotation = int(value) % 360

    @property
    def zoom_mode(self) -> str:
        return self.active.zoom_mode if self.active is not None else "fit_width"

    @zoom_mode.setter
    def zoom_mode(self, value: str) -> None:
        if self.active is not None:
            self.active.zoom_mode = value

    @property
    def zoom(self) -> float:
        return self.active.zoom if self.active is not None else 1.0

    @zoom.setter
    def zoom(self, value: float) -> None:
        if self.active is not None:
            self.active.zoom = float(value)

    @property
    def current_page(self) -> int:
        return self.active.current_page if self.active is not None else 0

    @current_page.setter
    def current_page(self, value: int) -> None:
        if self.active is not None:
            self.active.current_page = int(value)

    @property
    def scroll_y(self) -> float:
        return self.active.scroll_y if self.active is not None else 0.0

    @scroll_y.setter
    def scroll_y(self, value: float) -> None:
        if self.active is not None:
            self.active.scroll_y = float(value)

    @property
    def scroll_x(self) -> float:
        return self.active.scroll_x if self.active is not None else 0.0

    @scroll_x.setter
    def scroll_x(self, value: float) -> None:
        if self.active is not None:
            self.active.scroll_x = float(value)

    @property
    def search(self) -> SearchState:
        return self.active.search if self.active is not None else self._empty_search

    @search.setter
    def search(self, value: SearchState) -> None:
        if self.active is not None:
            self.active.search = value

    @property
    def _search_token(self) -> int:
        return self.active.search.token if self.active is not None else 0

    @_search_token.setter
    def _search_token(self, value: int) -> None:
        if self.active is not None:
            self.active.search.token = int(value)

    @property
    def _search_pages(self) -> dict[int, list[tuple[int, SearchHit]]]:
        return self.active.search_pages if self.active is not None else {}

    @_search_pages.setter
    def _search_pages(self, value: dict[int, list[tuple[int, SearchHit]]]) -> None:
        if self.active is not None:
            self.active.search_pages = value

    @property
    def _links_cache(self) -> dict[int, tuple[PageLink, ...]]:
        return self.active.links_cache if self.active is not None else {}

    @_links_cache.setter
    def _links_cache(self, value: dict[int, tuple[PageLink, ...]]) -> None:
        if self.active is not None:
            self.active.links_cache = value

    @property
    def _text_cache(self) -> dict[int, str]:
        return self.active.text_cache if self.active is not None else {}

    @_text_cache.setter
    def _text_cache(self, value: dict[int, str]) -> None:
        if self.active is not None:
            self.active.text_cache = value

    @property
    def _page_text_for_bookmark(self) -> dict[int, str]:
        return self.active.bookmark_text if self.active is not None else {}

    @_page_text_for_bookmark.setter
    def _page_text_for_bookmark(self, value: dict[int, str]) -> None:
        if self.active is not None:
            self.active.bookmark_text = value

    # ================================================================== startup
    async def start(self, initial_path: Optional[str] = None) -> None:
        """Configure the page/window and show the first screen."""
        page = self.page
        self.dark = self._resolve_dark()
        self.palette = palette_for(self.dark)
        self._configure_window()
        page.on_keyboard_event = self.on_key
        page.on_resize = self.on_resize
        page.on_platform_brightness_change = self.on_platform_brightness
        page.on_close = self.on_close
        self._apply_theme()
        self._render_loop_task = asyncio.create_task(self._render_loop())
        # Register as a PDF handler for the current user (no-op in development).
        try:
            asyncio.get_running_loop().run_in_executor(None, platform_integration.register_pdf_handler)
        except Exception:
            pass
        await self._rebuild()
        try:
            await asyncio.sleep(0.08)
            self.win_w = float(page.width or self.win_w or 1280.0)
            self.win_h = float(page.height or self.win_h or 800.0)
            self.dpr = self._get_dpr()
        except Exception:
            pass
        if initial_path:
            await self.open_path(initial_path)

    def _configure_window(self) -> None:
        page = self.page
        page.title = f"{APP_NAME} — PDF Viewer"
        page.padding = 0
        page.spacing = 0
        page.bgcolor = self.palette.bg
        if os.environ.get("PDFHERO_TEST_SCREENSHOTS") == "1":
            page.enable_screenshots = True
        win = page.window
        try:
            win.width = 1320
            win.height = 860
            win.min_width = 980
            win.min_height = 620
            icon_name = "icon.ico" if sys.platform.startswith("win") else "icon.png"
            win.icon = asset_path(icon_name)
        except Exception:
            logger.debug("Window configuration not supported", exc_info=True)

    def _resolve_dark(self) -> bool:
        if self.settings.theme == "dark":
            return True
        if self.settings.theme == "light":
            return False
        brightness = getattr(self.page, "platform_brightness", None)
        dark_values = {getattr(ft.ThemeMode, "DARK", None)}
        if hasattr(ft, "Brightness"):
            dark_values.add(getattr(ft.Brightness, "DARK", None))
        return brightness in dark_values

    def _apply_theme(self) -> None:
        page = self.page
        p = self.palette
        page.theme_mode = ft.ThemeMode.DARK if self.dark else ft.ThemeMode.LIGHT
        page.theme = flet_theme(LIGHT)
        page.dark_theme = flet_theme(palette_for(True))
        page.bgcolor = p.bg
        try:
            page.window.bgcolor = p.bg
        except Exception:
            pass

    def _get_dpr(self) -> float:
        try:
            dpr = float(self.page.media.device_pixel_ratio or 1.0)
            return clamp(dpr, 1.0, 4.0)
        except Exception:
            return 1.0

    def on_platform_brightness(self, e=None) -> None:
        if self.settings.theme != "auto":
            return
        new_dark = self._resolve_dark()
        if new_dark != self.dark:
            self.dark = new_dark
            self.palette = palette_for(new_dark)
            self._apply_theme()
            self.page.run_task(self.rebuild_keep_position)

    async def toggle_theme(self, e=None) -> None:
        self.dark = not self.dark
        self.settings.theme = "dark" if self.dark else "light"
        self.settings.save()
        self.palette = palette_for(self.dark)
        self._apply_theme()
        await self.rebuild_keep_position()

    # ================================================================== helpers
    def _toast(self, message: str, *, error: bool = False, info: bool = False, icon: Optional[str] = None) -> None:
        try:
            show_snack(self.page, self.palette, message, error=error, info=info, icon=icon)
        except Exception:
            logger.debug("Toast failed", exc_info=True)

    def _refresh_window_size(self) -> None:
        try:
            if self.page.width:
                self.win_w = float(self.page.width)
            if self.page.height:
                self.win_h = float(self.page.height)
        except Exception:
            pass

    def _normal_viewport(self) -> tuple[float, float]:
        win_w = self.win_w or float(self.page.width or 1280.0)
        win_h = self.win_h or float(self.page.height or 800.0)
        sb = SIDEBAR_W if self.sidebar_open else 0.0
        chrome_h = HEADER_H + TABBAR_H + TOOLBAR_H + STATUSBAR_H
        return max(200.0, win_w - sb), max(200.0, win_h - chrome_h)

    def on_resize(self, e) -> None:
        try:
            self.win_w = float(e.width)
            self.win_h = float(e.height)
        except Exception:
            pass

    def _update_title(self) -> None:
        if self.session is not None:
            self.page.title = f"{self.doc_title} — {APP_NAME}"
        else:
            self.page.title = f"{APP_NAME} — PDF Viewer"

    # ================================================================== root building
    def _reset_control_refs(self) -> None:
        self.viewer_panel = None
        self.sidebar_panel = None
        self.page_field = None
        self.status_page_text = None
        self.status_meta_text = None
        self.prev_page_btn = None
        self.next_page_btn = None
        self.bookmark_btn = None
        self.focus_label = None
        self._focus_sink = None
        self._tab_strip = None
        self._tab_strip_scroll = 0.0

    def _with_focus_sink(self, root: ft.Control) -> ft.Control:
        """Wrap a root control with an off-screen focus sink used to blur inputs."""
        self._focus_sink = ft.KeyboardListener(content=ft.Container(width=1, height=1), autofocus=False)
        return ft.Stack(
            expand=True,
            fit=ft.StackFit.EXPAND,
            controls=[
                root,
                ft.Container(left=-20, top=-20, width=1, height=1, content=self._focus_sink),
            ],
        )

    def _compose_root(self) -> ft.Control:
        self._reset_control_refs()
        self._update_title()
        if self.session is None:
            return welcome.build_welcome(self)
        p = self.palette
        self.render_gen += 1
        panel_gen = self.render_gen
        self._links_cache = {}

        self.viewer_panel = ViewerPanel(self)
        self.viewer_panel.gen = panel_gen
        viewer_widget = ft.Container(expand=True, bgcolor=p.canvas, clip_behavior=ft.ClipBehavior.HARD_EDGE, content=self.viewer_panel.outer)

        if self.focus_mode:
            self.sidebar_panel = None
            body: ft.Control = ft.Stack(
                expand=True,
                controls=[
                    viewer_widget,
                    chrome.build_focus_bar(self),
                ],
            )
            return self._with_focus_sink(ft.Container(expand=True, bgcolor=p.canvas, content=body))

        if self.sidebar_open:
            self.sidebar_panel = SidebarPanel(self)
            sidebar_widget = self.sidebar_panel.root
            if self.sidebar_panel.tab == "pages":
                self.request_thumbs(self.sidebar_panel.thumb_visible_range())
        else:
            sidebar_widget = None

        row_children: list[ft.Control] = []
        if sidebar_widget is not None:
            row_children.append(sidebar_widget)
        row_children.append(viewer_widget)
        body = ft.Row(controls=row_children, expand=True, spacing=0, vertical_alignment=ft.CrossAxisAlignment.STRETCH)

        return self._with_focus_sink(
            ft.Column(
                controls=[
                    chrome.build_header(self),
                    chrome.build_tab_bar(self),
                    chrome.build_toolbar(self),
                    ft.Container(expand=True, content=body),
                    chrome.build_statusbar(self),
                ],
                spacing=0,
                expand=True,
            )
        )

    def _begin_generation(self) -> None:
        self.render_gen += 1
        self._wanted = set()
        self._wanted_thumbs = set()

    async def _rebuild(
        self,
        *,
        scroll: Optional[float] = None,
        scroll_x: Optional[float] = None,
        anchor: Optional[tuple[int, float]] = None,
        page_target: Optional[tuple[int, Optional[float]]] = None,
    ) -> None:
        """Rebuild the whole control tree from state, restoring scroll position."""
        page = self.page
        if self.session is None or self.layout is None:
            self._reset_control_refs()
            self._wanted = set()
            self._wanted_thumbs = set()
            root = welcome.build_welcome(self)
            page.controls.clear()
            page.controls.append(root)
            page.update()
            return

        layout = self.layout
        vh = self.viewport_h
        if anchor is not None:
            scroll = layout.scroll_for_anchor(anchor[0], anchor[1], vh)
        if page_target is not None:
            idx, y_pt = page_target
            scroll = layout.scroll_to_page(idx, vh, page_y_px=(y_pt * self.zoom) if y_pt else None)
        if scroll is None:
            scroll = self.scroll_y
        scroll = clamp(scroll, 0.0, layout.max_scroll(vh))

        if scroll_x is None:
            if page_target is not None:
                scroll_x = self._center_x_for_page(page_target[0])
            elif anchor is not None:
                scroll_x = self._center_x_for_page(clamp_int(anchor[0], 0, len(layout.pages) - 1))
            else:
                scroll_x = max(0.0, (layout.content_width - self.viewport_w) / 2.0)
        scroll_x = clamp(scroll_x, 0.0, max(0.0, layout.content_width - self.viewport_w))

        self.scroll_y = scroll
        self.scroll_x = scroll_x
        self.current_page = layout.page_at(scroll, vh)

        root = self._compose_root()
        page.controls.clear()
        page.controls.append(root)
        page.update()

        if self.viewer_panel is not None:
            try:
                await self.viewer_panel.scroll_to(scroll, scroll_x)
            except Exception:
                if not self._closing:
                    logger.debug("Scroll restore failed", exc_info=True)
        self._queue_visible()
        if self.tabs and not self.focus_mode:
            self.page.run_task(self._scroll_active_tab_into_view)

    # ------------------------------------------------------------------ tab strip scrolling
    def on_tab_strip_scroll(self, e: ft.OnScrollEvent) -> None:
        self._tab_strip_scroll = float(e.pixels)
        try:
            self._tab_strip_view_w = float(e.viewport_dimension)
        except Exception:
            pass

    async def _scroll_active_tab_into_view(self) -> None:
        """Scroll the tab strip so the active tab pill is fully visible."""
        strip = self._tab_strip
        active = self.active
        if strip is None or active is None or active not in self.tabs or self.focus_mode:
            return
        labels = tab_labels(self.tabs)
        index = self.tabs.index(active)
        left = sum(tab_pill_width(label) + 4.0 for label in labels[:index])
        width = tab_pill_width(labels[index])
        view_w = self._tab_strip_view_w or max(160.0, (self.win_w or 1200.0) - 64.0)
        scroll = self._tab_strip_scroll
        target: Optional[float] = None
        if left < scroll + 4.0:
            target = max(0.0, left - 8.0)
        elif left + width > scroll + view_w - 4.0:
            target = max(0.0, left + width - view_w + 16.0)
        if target is None or abs(target - scroll) < 2.0:
            return
        try:
            await asyncio.sleep(0.06)
            await strip.scroll_to(offset=target, duration=140)
        except Exception:
            pass

    async def rebuild_keep_position(self) -> None:
        """Rebuild for a visual-only change (e.g. theme) and keep the exact scroll offset."""
        await self._rebuild(scroll=self.scroll_y, scroll_x=self.scroll_x)

    def _center_x_for_page(self, page_index: int) -> float:
        layout = self.layout
        if layout is None or not layout.pages:
            return 0.0
        box = layout.pages[clamp_int(page_index, 0, len(layout.pages) - 1)]
        max_x = max(0.0, layout.content_width - self.viewport_w)
        if max_x <= 0:
            return 0.0
        want = box.x + box.width / 2.0 - self.viewport_w / 2.0
        return clamp(want, 0.0, max_x)

    # ================================================================== layout / view state
    def _compute_fit_zoom(self, page_index: Optional[int] = None) -> float:
        session = self.session
        assert session is not None
        if self.zoom_mode == "fit_width":
            return fit_width_zoom(session.display_sizes(0), self.rotation, self.viewport_w, PAD_X)
        if self.zoom_mode == "fit_page":
            idx = self.current_page if page_index is None else page_index
            idx = clamp_int(idx, 0, session.page_count - 1)
            return fit_page_zoom(session.display_size(idx, 0), self.rotation, self.viewport_w, self.viewport_h, PAD_X, PAD_Y)
        return clamp(self.zoom, MIN_ZOOM, MAX_ZOOM)

    def _recompute_layout(self) -> None:
        session = self.session
        assert session is not None
        self.layout = build_layout(
            session.display_sizes(0),
            self.zoom,
            self.rotation,
            self.viewport_w,
            self.viewport_h,
        )

    def _persist_view_prefs(self) -> None:
        self.settings.zoom_mode = self.zoom_mode
        self.settings.zoom = self.zoom if self.zoom_mode == "custom" else self.settings.zoom
        if self.zoom_mode == "custom":
            self.settings.zoom = self.zoom
        self.settings.tone = self.tone
        self.settings.save()

    def _effective_view_label(self) -> str:
        fit = {"fit_width": "Fit width", "fit_page": "Fit page", "custom": "Custom"}.get(self.zoom_mode, "Custom")
        return f"{fit} · {fmt.format_zoom(self.zoom)}" if self.zoom_mode != "custom" else fmt.format_zoom(self.zoom)

    async def _change_view(
        self,
        *,
        mode: Optional[str] = None,
        zoom: Optional[float] = None,
        rotation: Optional[int] = None,
        tone: Optional[str] = None,
        prefer_page_top: Optional[int] = None,
    ) -> None:
        """Apply a zoom / fit-mode / rotation / tone change and rebuild."""
        if self.session is None or self.layout is None:
            return
        await self.blur_inputs()
        anchor = self.layout.anchor(self.scroll_y, self.layout.viewport_height)
        if mode is not None:
            self.zoom_mode = mode
        if zoom is not None:
            self.zoom = clamp(float(zoom), MIN_ZOOM, MAX_ZOOM)
        rotation_changed = False
        if rotation is not None:
            new_rotation = int(rotation) % 360
            rotation_changed = new_rotation != self.rotation
            self.rotation = new_rotation
        if tone is not None and tone != self.tone:
            self.tone = tone
            self.settings.tone = tone
        self.dpr = self._get_dpr()
        if self.zoom_mode in ("fit_width", "fit_page"):
            self.zoom = self._compute_fit_zoom()
        else:
            self.zoom = clamp(self.zoom, MIN_ZOOM, MAX_ZOOM)
        self._recompute_layout()
        self._persist_view_prefs()
        self._reflow_token += 1
        if prefer_page_top is not None:
            await self._rebuild(page_target=(prefer_page_top, None))
        else:
            await self._rebuild(anchor=anchor)
        if rotation_changed and self.search.query.strip():
            # Highlight rectangles depend on rotation; refresh the results so
            # they stay aligned with the rotated page.
            await self.start_search(
                self.search.query,
                self.search.match_case,
                jump=False,
                prefer_index=self.search.current if self.search.current >= 0 else 0,
            )

    async def set_fit_mode(self, mode: str, e=None) -> None:
        if self.session is None or mode not in ("fit_width", "fit_page"):
            return
        center_current = mode == "fit_page" or self.focus_mode
        await self._change_view(mode=mode, prefer_page_top=self.current_page if center_current else None)

    async def set_zoom_preset(self, zoom: float, e=None) -> None:
        if self.session is None:
            return
        new_mode = "custom"
        target = clamp(float(zoom), MIN_ZOOM, MAX_ZOOM)
        await self._change_view(mode=new_mode, zoom=target)

    async def zoom_in(self, e=None) -> None:
        if self.session is None:
            return
        target = next_zoom_step(self.zoom, +1)
        await self._change_view(mode="custom", zoom=target, prefer_page_top=self.current_page if self.focus_mode else None)

    async def zoom_out(self, e=None) -> None:
        if self.session is None:
            return
        target = next_zoom_step(self.zoom, -1)
        await self._change_view(mode="custom", zoom=target, prefer_page_top=self.current_page if self.focus_mode else None)

    async def rotate_view(self, delta: int = 90, e=None) -> None:
        if self.session is None:
            return
        await self._change_view(rotation=(self.rotation + delta) % 360, prefer_page_top=self.current_page if self.focus_mode else None)

    async def set_tone(self, tone: str, e=None) -> None:
        if self.session is None or tone not in ("paper", "sepia", "night") or tone == self.tone:
            return
        await self._change_view(tone=tone)

    def _schedule_reflow(self, anchor: Optional[tuple[int, float]]) -> None:
        self._reflow_token += 1
        token = self._reflow_token
        self.page.run_task(self._reflow_task, token, anchor)

    async def _reflow_task(self, token: int, anchor: Optional[tuple[int, float]]) -> None:
        # Coalesce bursts of resize events.
        await asyncio.sleep(0.045)
        if self._closing or token != self._reflow_token or self.session is None or self.layout is None:
            return
        try:
            await self._rebuild(anchor=anchor)
        except Exception:
            if not self._closing:
                logger.exception("Reflow failed")

    def on_viewport_resized(self, width: float, height: float) -> None:
        """Called by the viewer when its own on-screen size changes."""
        if self.session is None or self.layout is None:
            return
        if self.viewer_panel is None:
            return
        w = float(width)
        h = float(height)
        if w < 50.0 or h < 50.0:
            return
        old_w, old_h = self.viewport_w, self.viewport_h
        if abs(w - old_w) < 0.75 and abs(h - old_h) < 0.75:
            return
        anchor = self.layout.anchor(self.scroll_y, old_h)
        self.viewport_w, self.viewport_h = w, h
        if self.zoom_mode in ("fit_width", "fit_page"):
            self.zoom = self._compute_fit_zoom()
        else:
            self.zoom = clamp(self.zoom, MIN_ZOOM, MAX_ZOOM)
        self._recompute_layout()
        self._schedule_reflow(anchor)

    # ================================================================== sidebar
    async def toggle_sidebar(self, e=None) -> None:
        if self.session is None or self.layout is None or self.focus_mode:
            return
        anchor = self.layout.anchor(self.scroll_y, self.viewport_h)
        self.sidebar_open = not self.sidebar_open
        self.settings.sidebar_open = self.sidebar_open
        self.settings.save()
        self._refresh_window_size()
        self.viewport_w, self.viewport_h = self._normal_viewport()
        if self.zoom_mode in ("fit_width", "fit_page"):
            self.zoom = self._compute_fit_zoom()
        self._recompute_layout()
        self._reflow_token += 1
        await self._rebuild(anchor=anchor)

    def consume_pending_search_focus(self, tab: Optional[str] = None) -> bool:
        if self._search_focus_pending and (tab is None or tab == "search"):
            self._search_focus_pending = False
            return True
        return False

    async def set_sidebar_tab(self, tab: str, *, open_if_closed: bool = False) -> None:
        if self.session is None or self.layout is None or self.focus_mode:
            return
        if tab not in ("pages", "outline", "saved", "search"):
            return
        if not self.sidebar_open:
            if not open_if_closed:
                open_if_closed = True
            anchor = self.layout.anchor(self.scroll_y, self.viewport_h)
            self.sidebar_open = True
            self.sidebar_tab = tab
            self.settings.sidebar_open = True
            self.settings.sidebar_tab = tab
            self.settings.save()
            self._refresh_window_size()
            self.viewport_w, self.viewport_h = self._normal_viewport()
            if self.zoom_mode in ("fit_width", "fit_page"):
                self.zoom = self._compute_fit_zoom()
            self._recompute_layout()
            self._reflow_token += 1
            await self._rebuild(anchor=anchor)
            return
        self.sidebar_tab = tab
        self.settings.sidebar_tab = tab
        self.settings.save()
        focus = self.consume_pending_search_focus(tab)
        if self.sidebar_panel is not None:
            self.sidebar_panel.show_tab(tab, focus_search=focus)
            if focus:
                self.sidebar_panel.focus_search_field()

    async def open_search_tab(self, e=None) -> None:
        if self.session is None:
            return
        self._search_focus_pending = True
        await self.set_sidebar_tab("search", open_if_closed=True)

    # ================================================================== viewport events
    def on_viewer_scroll(self, pixels: float, viewport_dimension: float, max_scroll_extent: float) -> None:
        if self.session is None or self.layout is None or self.viewer_panel is None:
            return
        self.scroll_y = float(pixels)
        self._last_max_scroll = max_scroll_extent
        idx = self.layout.page_at(self.scroll_y, self.viewport_h)
        if idx != self.current_page:
            self._set_current_page(idx)
        self._queue_visible()
        self._schedule_progress_save()

    def on_horizontal_scroll(self, pixels: float) -> None:
        self.scroll_x = float(pixels)

    # ================================================================== page navigation
    def _set_current_page(self, index: int, *, update_sidebar: bool = True) -> None:
        if self.session is None:
            return
        index = clamp_int(index, 0, self.session.page_count - 1)
        old = self.current_page
        self.current_page = index
        self._sync_page_ui(old_page=old, update_sidebar=update_sidebar)

    def _sync_page_ui(self, *, old_page: Optional[int] = None, update_sidebar: bool = True, force: bool = False) -> None:
        if self.session is None:
            return
        p = self.palette
        n = self.session.page_count
        cur = self.current_page
        changed = False
        if self.page_field is not None and (force or not self._page_field_focused):
            if self.page_field.value != str(cur + 1):
                self.page_field.value = str(cur + 1)
                changed = True
        if self.status_page_text is not None:
            self.status_page_text.value = f"Page {cur + 1} of {n}"
            changed = True
        if self.status_meta_text is not None:
            self.status_meta_text.value = self.page_meta_text()
            changed = True
        if self.prev_page_btn is not None:
            self.prev_page_btn.disabled = cur <= 0
            self.prev_page_btn.update()
        if self.next_page_btn is not None:
            self.next_page_btn.disabled = cur >= n - 1
            self.next_page_btn.update()
        if self.focus_label is not None:
            self.focus_label.value = f"{cur + 1} / {n}"
            try:
                self.focus_label.update()
            except Exception:
                pass
        if self.bookmark_btn is not None:
            is_bm = self.is_current_bookmarked()
            self.bookmark_btn.icon = ft.Icons.BOOKMARK_ROUNDED if is_bm else ft.Icons.BOOKMARK_BORDER_ROUNDED
            self.bookmark_btn.icon_color = p.primary if is_bm else p.text_secondary
            self.bookmark_btn.tooltip = "Remove bookmark (B)" if is_bm else "Bookmark this page (B)"
            try:
                self.bookmark_btn.update()
            except Exception:
                pass
        if changed:
            try:
                self.page.update()
            except Exception:
                pass
        if update_sidebar and self.sidebar_panel is not None and old_page is not None:
            try:
                self.sidebar_panel.on_page_changed(old_page, cur)
            except Exception:
                logger.debug("Sidebar page update failed", exc_info=True)

    def page_meta_text(self) -> str:
        if self.session is None:
            return ""
        w, h = self.session.display_size(clamp_int(self.current_page, 0, self.session.page_count - 1), self.rotation)
        text = fmt.page_dims_text(w, h)
        if self.rotation:
            text += f" · Rotated {self.rotation}°"
        return text

    async def go_to_page(self, index: int, *, y_pt: float = 0.0) -> None:
        if self.session is None or self.layout is None:
            return
        await self.blur_inputs()
        index = clamp_int(index, 0, self.session.page_count - 1)
        if self.focus_mode:
            # Fit the target page in presentation mode when page sizes differ.
            new_zoom = fit_page_zoom(
                self.session.display_size(index, 0), self.rotation, self.viewport_w, self.viewport_h, PAD_X, PAD_Y
            )
            if abs(new_zoom - self.zoom) > 0.002:
                self.current_page = index
                self.zoom_mode = "fit_page"
                self.zoom = new_zoom
                self._recompute_layout()
                await self._rebuild(page_target=(index, None))
                return
        page_y_px = (y_pt * self.zoom) if y_pt else None
        target = self.layout.scroll_to_page(index, self.viewport_h, page_y_px=page_y_px)
        target_x = self._center_x_for_page(index)
        self.scroll_y = target
        self.scroll_x = target_x
        self._set_current_page(index)
        if self.viewer_panel is not None:
            await self.viewer_panel.scroll_to(target, target_x)
        self._queue_visible()
        self._schedule_progress_save()

    async def next_page(self, e=None) -> None:
        if self.session is None:
            return
        if self.current_page < self.session.page_count - 1:
            await self.go_to_page(self.current_page + 1)

    async def prev_page(self, e=None) -> None:
        if self.session is None:
            return
        if self.current_page > 0:
            await self.go_to_page(self.current_page - 1)

    async def on_page_field_submit(self, e) -> None:
        if self.session is None:
            return
        raw = (e.control.value or "").strip()
        try:
            number = int(raw)
        except ValueError:
            e.control.value = str(self.current_page + 1)
            e.control.update()
            return
        if number < 1 or number > self.session.page_count:
            e.control.value = str(self.current_page + 1)
            e.control.update()
            self._toast(f"Page number must be between 1 and {self.session.page_count}.", info=True)
            return
        e.control.value = str(number)
        await self.blur_inputs()
        await self.go_to_page(number - 1)

    def set_page_field_focus(self, focused: bool) -> None:
        self._page_field_focused = bool(focused)

    def set_input_focus(self, focused: bool) -> None:
        """Track focus of the search box (called from its on_focus / on_blur)."""
        self._search_field_focused = bool(focused)

    @property
    def input_focused(self) -> bool:
        return self._search_field_focused or self._page_field_focused

    async def blur_inputs(self) -> None:
        """Move keyboard focus off any text input so single-key shortcuts work."""
        if not self.input_focused:
            return
        sink = self._focus_sink
        if sink is not None:
            try:
                await sink.focus()
            except Exception:
                pass

    # ================================================================== progress persistence
    def _schedule_progress_save(self) -> None:
        self._progress_due = time.monotonic() + 1.2
        if self._progress_runner is None or self._progress_runner.done():
            self._progress_runner = self.page.run_task(self._progress_loop)

    @staticmethod
    async def _focus_control(control: ft.Control) -> None:
        try:
            await control.focus()
        except Exception:
            pass

    async def _progress_loop(self) -> None:
        while self._progress_due is not None and not self._closing:
            due = self._progress_due
            wait = due - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            if self._progress_due != due:
                continue
            self._progress_due = None
            self._flush_progress()
            return

    def _flush_progress(self) -> None:
        if self.session is not None:
            try:
                self.settings.update_recent_page(str(self.session.path), self.current_page)
            except Exception:
                pass
        self.settings.tone = self.tone
        self.settings.save()

    # ================================================================== links & thumbnails
    def on_link_clicked(self, link: PageLink) -> None:
        if self.session is None:
            return
        if link.kind == "goto":
            target_y = self.session.destination_y(link.page, link.target_x, link.target_y, self.rotation)
            self.page.run_task(self.go_to_page, link.page, y_pt=target_y)
        elif link.kind == "uri":
            uri = link.uri.strip()
            if uri.lower().startswith(_SAFE_URI_SCHEMES):
                try:
                    webbrowser.open(uri, new=2)
                except Exception:
                    self._toast("Couldn't open the link in your browser.", error=True)
            else:
                self._toast("Only web links (http, https, mailto) can be opened.", info=True)

    async def on_thumb_clicked(self, page_index: int) -> None:
        await self.go_to_page(page_index)

    async def on_outline_clicked(self, item) -> None:
        if self.session is None or item.page < 0:
            return
        y = self.session.outline_target_y(item, self.rotation)
        await self.go_to_page(item.page, y_pt=y)

    async def on_bookmark_clicked(self, page_index: int) -> None:
        await self.go_to_page(page_index)

    def request_thumbs(self, pages: list[int]) -> None:
        session = self.session
        panel = self.sidebar_panel
        if session is None or panel is None or panel.tab != "pages" or self.focus_mode:
            self._wanted_thumbs = set()
            return
        pages = sorted({page for page in pages if 0 <= page < session.page_count})
        panel.sync_thumb_pages(pages)
        dpr = self.dpr
        new_wanted: set[tuple] = set()
        for page in pages:
            slot = panel.thumb_assigned.get(page)
            if slot is None:
                continue
            w_pt, _ = session.display_size(page, self.rotation)
            px_w = int(clamp(round(slot.width * dpr), 48, 480))
            key = (self.doc_token, "thumb", page, px_w, self.rotation % 360, self.tone, None)
            new_wanted.add(key)
            if slot.displayed_key == key:
                continue
            cached, ckey = self._cache_lookup(key)
            if cached is not None:
                panel.apply_thumb(page, ckey, cached)
                if ckey == key:
                    continue
            scale = px_w / max(1.0, w_pt)
            self._queue_job("thumb", key, page, scale, 5.0 + page * 0.01, self.rotation, self.tone, (), None)
        self._wanted_thumbs = new_wanted

    def _get_links(self, page: int) -> tuple[PageLink, ...]:
        """Links for ``page`` at the current rotation, computed at most once per view."""
        cached = self._links_cache.get(page)
        if cached is None:
            try:
                cached = self.session.links(page, self.rotation) if self.session is not None else ()
            except Exception:
                cached = ()
            self._links_cache[page] = cached
        return cached

    # ================================================================== render pipeline
    def _highlight_state(self, page: int) -> tuple[Optional[tuple], tuple, Optional[int]]:
        entries = self._search_pages.get(page)
        if not entries:
            return None, (), None
        rects: list[tuple[float, float, float, float]] = []
        active: Optional[int] = None
        for global_index, hit in entries:
            if global_index == self.search.current:
                active = len(rects)
            rects.extend(hit.rects)
        key = (self.search.search_id, len(entries), active)
        return key, tuple(rects), active

    def _page_request(self, page: int) -> tuple[tuple, float, tuple, Optional[int]]:
        session = self.session
        assert session is not None
        w_pt, h_pt = session.display_size(page, self.rotation)
        scale = render_scale(self.zoom, self.dpr, w_pt, h_pt)
        px_w = max(1, int(round(w_pt * scale)))
        hl_key, rects, active = self._highlight_state(page)
        key = (self.doc_token, "page", page, px_w, self.rotation % 360, self.tone, hl_key)
        return key, scale, rects, active

    def _cache_lookup(self, key: tuple) -> tuple[Optional[bytes], Optional[tuple]]:
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached, key
        doc_token, kind, page, px_w, rot, tone, hl_key = key
        best_key: Optional[tuple] = None
        best_score: Optional[tuple[int, int]] = None
        for candidate in self._cache:
            if (
                candidate[0] == doc_token
                and candidate[1] == kind
                and candidate[2] == page
                and candidate[4] == rot
                and candidate[5] == tone
                and candidate[6] == hl_key
            ):
                cw = candidate[3]
                score = (0, cw - px_w) if cw >= px_w else (1, px_w - cw)
                if best_score is None or score < best_score:
                    best_score = score
                    best_key = candidate
        if best_key is None:
            return None, None
        self._cache.move_to_end(best_key)
        return self._cache[best_key], best_key

    def _cache_put(self, key: tuple, png: bytes) -> None:
        if key in self._cache:
            return
        self._cache[key] = png
        self._cache_bytes += len(png)
        while self._cache_bytes > CACHE_LIMIT_BYTES and len(self._cache) > 1:
            _, old = self._cache.popitem(last=False)
            self._cache_bytes -= len(old)

    def _queue_job(
        self,
        kind: str,
        key: tuple,
        page: int,
        scale: float,
        priority: float,
        rotation: int,
        tone: str,
        highlights: tuple,
        active: Optional[int],
    ) -> None:
        if key in self._pending:
            return
        self._pending.add(key)
        self._job_seq += 1
        job = {
            "kind": kind,
            "key": key,
            "page": page,
            "scale": scale,
            "rotation": rotation % 360,
            "tone": tone,
            "highlights": highlights,
            "active": active,
        }
        self._queue.put_nowait((priority, self._job_seq, job))

    def _queue_visible(self) -> None:
        session = self.session
        layout = self.layout
        panel = self.viewer_panel
        if session is None or layout is None or panel is None or panel.gen != self.render_gen:
            return
        vh = self.viewport_h
        last_index = len(layout.pages) - 1
        first, last = layout.visible_range(self.scroll_y, vh, overscan=0.75)
        if last < first:
            panel.sync_pages([])
            self._wanted = set()
            return
        start = max(0, first - 1)
        end = min(last_index, last + 1)
        pages = list(range(start, end + 1))
        # Bind recycled slots to the pages around the viewport (O(visible pages)).
        panel.sync_pages(pages)
        strict_first, strict_last = layout.visible_range(self.scroll_y, vh, overscan=0.0)
        center_view = self.scroll_y + vh * 0.5
        new_wanted: set[tuple] = set()
        for page in pages:
            key, scale, rects, active = self._page_request(page)
            new_wanted.add(key)
            if strict_last >= strict_first and strict_first <= page <= strict_last:
                panel.set_links(page, self._get_links(page))
            cached, ckey = self._cache_lookup(key)
            if cached is not None:
                panel.apply_image(page, ckey, cached, exact=(ckey == key))
                if ckey == key:
                    continue
            box = layout.pages[page]
            dist = abs((box.y + box.height / 2.0) - center_view)
            outside = 0.0 if (strict_first <= page <= strict_last) else 1.0
            priority = dist / max(1.0, vh) + outside
            self._queue_job("page", key, page, scale, priority, self.rotation, self.tone, rects, active)
        self._wanted = new_wanted

    async def _render_loop(self) -> None:
        while not self._closing:
            try:
                priority, seq, job = await self._queue.get()
            except asyncio.CancelledError:
                break
            key = job["key"]
            kind = job["kind"]
            wanted = (key in self._wanted) if kind == "page" else (key in self._wanted_thumbs)
            if not wanted or self.session is None:
                self._pending.discard(key)
                continue
            session = self.session
            png: Optional[bytes] = None
            try:
                if kind == "page":
                    png = await asyncio.to_thread(
                        session.render_page,
                        job["page"],
                        job["scale"],
                        job["rotation"],
                        job["tone"],
                        job["highlights"],
                        job["active"],
                    )
                else:
                    png = await asyncio.to_thread(
                        session.render_thumbnail,
                        job["page"],
                        job["scale"],
                        job["rotation"],
                        job["tone"],
                    )
            except Exception:
                logger.warning("Render job failed for page %s", job["page"], exc_info=True)
                png = None
            self._pending.discard(key)
            if png is None or self._closing:
                continue
            self._cache_put(key, png)
            if kind == "page":
                if key in self._wanted:
                    self._apply_page_image(key, png)
            else:
                if key in self._wanted_thumbs:
                    self._apply_thumb_image(key, png)
            await asyncio.sleep(0)

    def _apply_page_image(self, key: tuple, png: bytes) -> None:
        if key not in self._wanted or key[0] != self.doc_token:
            return
        panel = self.viewer_panel
        if panel is None or panel.gen != self.render_gen:
            return
        panel.apply_image(key[2], key, png, exact=True)
        # Remember the exact display and nothing else to do here.

    def _apply_thumb_image(self, key: tuple, png: bytes) -> None:
        if key not in self._wanted_thumbs or key[0] != self.doc_token:
            return
        panel = self.sidebar_panel
        if panel is None:
            return
        panel.apply_thumb(key[2], key, png)

    # ================================================================== opening documents
    async def pick_file(self, e=None) -> None:
        try:
            picker = ft.FilePicker()
            self._picker = picker
            files = await picker.pick_files(
                dialog_title="Open PDF",
                initial_directory=self.settings.last_dir or None,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["pdf"],
                allow_multiple=False,
            )
        except Exception:
            logger.warning("File picker failed", exc_info=True)
            self._toast("Couldn't open the file chooser. On Linux, install zenity or xdg-desktop-portal.", error=True)
            return
        if not files:
            return
        chosen = files[0]
        path = chosen.path
        if not path:
            self._toast("That file couldn't be read from disk.", error=True)
            return
        await self.open_path(path)

    async def open_recent(self, path: str, e=None) -> None:
        if not path:
            return
        start_page = 0
        key = normalize_path(path)
        for entry in self.settings.recents:
            if normalize_path(entry.get("path", "")) == key:
                start_page = int(entry.get("last_page") or 0)
                break
        await self.open_path(path, start_page=start_page, is_recent=True)

    async def open_path(
        self,
        path: str | Path,
        *,
        start_page: int = 0,
        is_recent: bool = False,
        password: Optional[str] = None,
    ) -> None:
        """Open ``path``; prompts for a password when the PDF is encrypted."""
        if self._opening:
            return
        self._opening = True
        try:
            path_str = str(path)
            p = Path(path_str).expanduser()
            if not p.exists():
                self._toast("The file could not be found. It may have been moved or deleted.", error=True)
                if is_recent:
                    self._forget_recent(path_str)
                return
            existing = self._find_tab_by_path(p)
            if existing is not None:
                if existing is not self.active:
                    await self.activate_tab(existing)
                self._toast("This PDF is already open — switched to its tab.", info=True, icon=ft.Icons.TAB_ROUNDED)
                return
            try:
                session = await asyncio.to_thread(PdfSession, str(p), password)
            except PdfPasswordRequired:
                self._show_password_dialog(str(p), start_page, is_recent)
                return
            except PdfPasswordIncorrect:
                self._show_password_dialog(str(p), start_page, is_recent)
                return
            except PdfError as exc:
                self._toast(exc.message, error=True)
                if is_recent:
                    self._forget_recent(path_str)
                return
            except Exception:
                logger.exception("Unexpected error opening %s", path_str)
                self._toast("Something went wrong while opening this PDF.", error=True)
                if is_recent:
                    self._forget_recent(path_str)
                return
            await self._activate_session(session, start_page=start_page)
        finally:
            self._opening = False

    def _forget_recent(self, path: str) -> None:
        self.settings.remove_recent(path)
        self.settings.save()
        if self.session is None:
            self.page.run_task(self._rebuild)

    def _show_password_dialog(self, path: str, start_page: int, is_recent: bool) -> None:
        p = self.palette
        name = Path(path).name
        state: dict = {"busy": False}

        field = ft.TextField(
            password=True,
            can_reveal_password=True,
            autofocus=True,
            hint_text="Enter password",
            text_size=14,
            color=p.text,
            cursor_color=p.primary,
            filled=True,
            fill_color=p.bg if self.dark else p.surface_alt,
            border=ft.OutlineInputBorder(side=ft.BorderSide(1, p.border_strong), border_radius=12),
            focused_border_color=p.primary,
            focused_border_width=1.5,
            content_padding=ft.Padding.symmetric(horizontal=14, vertical=14),
            on_submit=lambda e: self.page.run_task(submit),
        )
        error_text = ft.Text("", size=12.5, color=p.danger, visible=False)
        unlock_btn = ft.FilledButton(
            content=ft.Text("Unlock", size=13.5, weight=ft.FontWeight.W_600, color=p.on_primary),
            style=ft.ButtonStyle(bgcolor=p.primary_fill, shape=ft.RoundedRectangleBorder(radius=10),
                                 padding=ft.Padding.symmetric(horizontal=18, vertical=12)),
            on_click=lambda e: self.page.run_task(submit),
        )
        cancel_btn = ft.TextButton(
            content=ft.Text("Cancel", size=13.5, weight=ft.FontWeight.W_600, color=p.text_secondary),
            style=ft.ButtonStyle(shape=ft.RoundedRectangleBorder(radius=10),
                                 padding=ft.Padding.symmetric(horizontal=14, vertical=12),
                                 overlay_color=hex_rgba(p.primary, 0.08)),
            on_click=lambda e: self._close_modal(dialog),
        )
        dialog = ft.AlertDialog(
            modal=True,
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
                        width=36, height=36, border_radius=10, bgcolor=p.primary_soft, alignment=ft.Alignment.CENTER,
                        content=ft.Icon(ft.Icons.LOCK_ROUNDED, size=20, color=p.primary),
                    ),
                    ft.Text("Password required", size=19, weight=ft.FontWeight.W_700, color=p.text, expand=True),
                ],
                spacing=12,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            content=ft.Container(
                width=390,
                content=ft.Column(
                    controls=[
                        ft.Text(f"“{name}” is protected. Enter its password to open the document.", size=13.5,
                                color=p.text_secondary, style=ft.TextStyle(height=1.45)),
                        ft.Container(height=4),
                        field,
                        error_text,
                    ],
                    spacing=8,
                    tight=True,
                ),
            ),
            actions=[cancel_btn, unlock_btn],
        )

        async def submit() -> None:
            if state["busy"] or not dialog.open:
                return
            state["busy"] = True
            unlock_btn.disabled = True
            try:
                unlock_btn.update()
            except Exception:
                pass
            password = field.value or ""
            try:
                session = await asyncio.to_thread(PdfSession, path, password)
            except PdfPasswordIncorrect as exc:
                error_text.value = exc.message
                error_text.visible = True
                state["busy"] = False
                unlock_btn.disabled = False
                try:
                    dialog.update()
                except Exception:
                    pass
                return
            except PdfError as exc:
                self._close_modal(dialog)
                self._toast(exc.message, error=True)
                return
            except Exception:
                logger.exception("Password unlock failed")
                error_text.value = "Something went wrong while unlocking this PDF."
                error_text.visible = True
                state["busy"] = False
                unlock_btn.disabled = False
                try:
                    dialog.update()
                except Exception:
                    pass
                return
            self._close_modal(dialog)
            await self._activate_session(session, start_page=start_page)

        self._show_modal(dialog)

    # ------------------------------------------------------------------ tabs
    def _find_tab_by_path(self, path: str | Path) -> Optional[TabState]:
        key = normalize_path(path)
        for tab in self.tabs:
            try:
                if normalize_path(str(tab.session.path)) == key:
                    return tab
            except Exception:
                continue
        return None

    async def _activate_session(self, session: PdfSession, *, start_page: int = 0) -> None:
        """Open ``session`` in a new tab and make that tab active."""
        self._cancel_pending_search()
        self._flush_progress()
        self.focus_mode = False
        self._focus_restore = None
        self._search_focus_pending = False
        self._search_field_focused = False
        self._page_field_focused = False
        self._progress_due = None
        self._reflow_token += 1
        self.dpr = self._get_dpr()

        self._doc_seq += 1
        filename = session.path.name
        title = fmt.display_title(session.metadata.get("title", ""), filename)
        tab = TabState(
            session=session,
            doc_token=self._doc_seq,
            title=title,
            filename=filename,
            file_size_text=fmt.human_size(session.file_size),
        )
        tab.rotation = 0
        tab.zoom_mode = self.settings.zoom_mode if self.settings.zoom_mode in ("fit_width", "fit_page", "custom") else "fit_width"
        tab.zoom = self.settings.zoom if tab.zoom_mode == "custom" else 1.0
        tab.current_page = clamp_int(start_page, 0, session.page_count - 1)
        self._refresh_window_size()
        self.viewport_w, self.viewport_h = self._normal_viewport()
        self.tabs.append(tab)
        self.active = tab
        tab.zoom = self._compute_fit_zoom()
        tab.layout = build_layout(session.display_sizes(0), tab.zoom, tab.rotation, self.viewport_w, self.viewport_h)
        tab.scroll_y = 0.0
        tab.scroll_x = 0.0

        self.settings.last_dir = str(session.path.parent)
        self.settings.add_recent(str(session.path), tab.title, session.page_count, session.file_size, last_page=tab.current_page)
        self.settings.save()

        await self._rebuild(page_target=(tab.current_page, None))
        self._schedule_progress_save()

    def _reset_transient_after_tab_change(self) -> None:
        self._search_debounce_due = None
        self._search_focus_pending = False
        self._search_field_focused = False
        self._page_field_focused = False
        self._last_max_scroll = None
        self._progress_due = None
        self._reflow_token += 1

    def _prepare_active_layout_for_viewport(self) -> None:
        """Bring the active tab's fit zoom and layout in line with the viewport.

        A tab that sat in the background while the window was resized (or the
        sidebar was toggled) still holds the layout from its old viewport;
        recompute it while keeping the reader's anchor position.
        """
        tab = self.active
        if tab is None:
            return
        exp_w, exp_h = self._normal_viewport()
        layout = tab.layout
        if layout is None:
            self.viewport_w, self.viewport_h = exp_w, exp_h
            tab.zoom = self._compute_fit_zoom()
            tab.layout = build_layout(tab.session.display_sizes(0), tab.zoom, tab.rotation, exp_w, exp_h)
            return
        if abs(layout.viewport_width - exp_w) < 0.75 and abs(layout.viewport_height - exp_h) < 0.75:
            self.viewport_w, self.viewport_h = layout.viewport_width, layout.viewport_height
            return
        anchor = layout.anchor(tab.scroll_y, layout.viewport_height)
        self.viewport_w, self.viewport_h = exp_w, exp_h
        if tab.zoom_mode in ("fit_width", "fit_page"):
            tab.zoom = self._compute_fit_zoom()
        tab.layout = build_layout(tab.session.display_sizes(0), tab.zoom, tab.rotation, exp_w, exp_h)
        tab.scroll_y = tab.layout.scroll_for_anchor(anchor[0], anchor[1], exp_h)
        tab.scroll_x = self._center_x_for_page(tab.current_page)

    async def activate_tab(self, tab: TabState, e=None) -> None:
        """Switch to ``tab``, restoring its zoom, rotation, scroll and search state."""
        if tab is self.active or tab not in self.tabs or self.focus_mode:
            return
        await self.blur_inputs()
        self._cancel_pending_search()
        self._flush_progress()
        self.active = tab
        self._reset_transient_after_tab_change()
        self._prepare_active_layout_for_viewport()
        await self._rebuild(scroll=tab.scroll_y, scroll_x=tab.scroll_x)
        self._update_title()
        self._schedule_progress_save()

    async def activate_relative_tab(self, delta: int) -> None:
        """Cycle to the next (``delta > 0``) or previous tab."""
        if self.active is None or len(self.tabs) < 2 or self.focus_mode:
            return
        index = self.tabs.index(self.active)
        await self.activate_tab(self.tabs[(index + delta) % len(self.tabs)])

    async def close_tab(self, tab: Optional[TabState] = None, e=None) -> None:
        """Close ``tab`` (default: the active tab) and activate a neighbour."""
        target = tab if isinstance(tab, TabState) else self.active
        if target is None or target not in self.tabs:
            return
        self._cancel_pending_search()
        was_active = target is self.active
        try:
            self.settings.update_recent_page(str(target.session.path), target.current_page)
            self.settings.save()
        except Exception:
            pass
        if was_active and self.focus_mode:
            self.focus_mode = False
            self._focus_restore = None
            try:
                self.page.window.full_screen = False
            except Exception:
                pass
        index = self.tabs.index(target)
        self.tabs.remove(target)
        target.search.token += 1  # cancel any in-flight search on the closed tab
        self.page.run_task(self._close_old_session, target.session)
        self._progress_due = None
        if not self.tabs:
            self.active = None
            self._reset_transient_after_tab_change()
            self._reset_control_refs()
            await self._rebuild()
            return
        if was_active:
            self.active = self.tabs[min(index, len(self.tabs) - 1)]
            self._reset_transient_after_tab_change()
            self._prepare_active_layout_for_viewport()
            await self._rebuild(scroll=self.scroll_y, scroll_x=self.scroll_x)
            self._schedule_progress_save()
        else:
            await self.rebuild_keep_position()

    async def close_document(self, e=None) -> None:
        """Menu/keyboard entry point: close the active tab."""
        await self.close_tab(self.active)

    async def _close_old_session(self, session: PdfSession) -> None:
        try:
            await asyncio.to_thread(session.close)
        except Exception:
            pass

    # ================================================================== sidebar misc
    def remove_recent(self, path: str, e=None) -> None:
        self.settings.remove_recent(path)
        self.settings.save()
        if self.session is None:
            self.page.run_task(self._rebuild)

    def confirm_clear_recents(self, e=None) -> None:
        p = self.palette

        def do_clear(ev=None) -> None:
            self._close_modal(dialog)
            self.settings.clear_recents()
            self.settings.save()
            self.page.run_task(self._rebuild)

        dialog = dialogs.build_confirm_dialog(
            self.page, p, "Clear recent files?",
            "This removes every entry from the recent files list. Your PDF files themselves are not touched.",
            "Clear list", do_clear, lambda ev=None: self._close_modal(dialog), danger=True,
        )
        self._show_modal(dialog)

    # ================================================================== bookmarks
    def is_current_bookmarked(self) -> bool:
        if self.session is None:
            return False
        return self.settings.is_bookmarked(str(self.session.path), self.current_page)

    def _bookmark_label(self, page: int) -> str:
        if self.session is None:
            return f"Page {page + 1}"
        if page not in self._page_text_for_bookmark:
            try:
                text = self.session.page_text(page, 0)
            except Exception:
                text = ""
            label = ""
            for line in text.splitlines():
                cleaned = fmt.squash_whitespace(line)
                if cleaned:
                    label = cleaned
                    break
            self._page_text_for_bookmark[page] = label
        label = self._page_text_for_bookmark[page] or f"Page {page + 1}"
        return label[:64] + ("…" if len(label) > 64 else "")

    async def toggle_bookmark(self, e=None) -> None:
        if self.session is None:
            return
        page = self.current_page
        label = self._bookmark_label(page)
        now = self.settings.toggle_bookmark(str(self.session.path), page, label)
        self.settings.save()
        self._refresh_bookmark_ui()
        if now:
            self._toast(f"Bookmarked page {page + 1}", icon=ft.Icons.BOOKMARK_ADDED_ROUNDED)
        else:
            self._toast(f"Removed bookmark from page {page + 1}", info=True, icon=ft.Icons.BOOKMARK_REMOVE_OUTLINED)

    async def remove_bookmark(self, page: int, e=None) -> None:
        if self.session is None:
            return
        self.settings.remove_bookmark(str(self.session.path), page)
        self.settings.save()
        self._refresh_bookmark_ui()
        self._toast(f"Removed bookmark from page {page + 1}", info=True, icon=ft.Icons.BOOKMARK_REMOVE_OUTLINED)

    def _refresh_bookmark_ui(self) -> None:
        if self.session is None:
            return
        p = self.palette
        is_bm = self.is_current_bookmarked()
        if self.bookmark_btn is not None:
            self.bookmark_btn.icon = ft.Icons.BOOKMARK_ROUNDED if is_bm else ft.Icons.BOOKMARK_BORDER_ROUNDED
            self.bookmark_btn.icon_color = p.primary if is_bm else p.text_secondary
            self.bookmark_btn.tooltip = "Remove bookmark (B)" if is_bm else "Bookmark this page (B)"
            try:
                self.bookmark_btn.update()
            except Exception:
                pass
        if self.sidebar_panel is not None:
            self.sidebar_panel.refresh_saved()

    # ================================================================== search
    def _rebuild_search_index(self, tab: Optional[TabState] = None) -> None:
        target = tab or self.active
        if target is None:
            return
        index: dict[int, list[tuple[int, SearchHit]]] = {}
        for global_index, hit in enumerate(target.search.hits):
            index.setdefault(hit.page, []).append((global_index, hit))
        target.search_pages = index

    def on_search_query_changed(self, value: str) -> None:
        value = value or ""
        self.search.query = value
        if not value.strip():
            self._cancel_pending_search()
            self._search_token += 1
            self.search.search_id += 1
            self.search.reset_results()
            self._rebuild_search_index()
            if self.sidebar_panel is not None:
                self.sidebar_panel.refresh_search()
            self._queue_visible()
            return
        self._search_debounce_due = time.monotonic() + 0.38
        if self._search_debounce_runner is None or self._search_debounce_runner.done():
            self._search_debounce_runner = self.page.run_task(self._search_debounce_loop)

    def _cancel_pending_search(self) -> None:
        self._search_debounce_due = None

    async def _search_debounce_loop(self) -> None:
        while self._search_debounce_due is not None:
            due = self._search_debounce_due
            wait = due - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            if self._search_debounce_due != due:
                continue
            self._search_debounce_due = None
            if self.session is not None and self.search.query.strip():
                await self.start_search(self.search.query, self.search.match_case)
            return

    async def on_search_submit(self, value: str) -> None:
        self._cancel_pending_search()
        self.search.query = value or ""
        if self.search.query.strip():
            await self.start_search(self.search.query, self.search.match_case)
            # Enter commits the search: hand keyboard focus back to the document
            # so single-key shortcuts keep working.
            await self.blur_inputs()
        else:
            self.on_search_query_changed("")

    async def set_search_match_case(self, value: bool) -> None:
        self.search.match_case = bool(value)
        if self.search.query.strip():
            self._cancel_pending_search()
            await self.start_search(self.search.query, self.search.match_case)

    async def start_search(
        self,
        query: str,
        match_case: bool,
        *,
        jump: bool = True,
        prefer_index: Optional[int] = None,
    ) -> None:
        """Search the active tab in the background.

        Results are stored on the tab that started the search, so switching
        tabs while a long search is running never loses or mixes up results.
        """
        tab = self.active
        if tab is None:
            return
        session = tab.session
        state = tab.search
        query = query or ""
        state.token += 1
        token = state.token
        state.query = query
        state.match_case = match_case
        state.busy = True
        state.done = False
        state.truncated = False
        state.hits = []
        state.current = -1
        state.search_id += 1
        tab.search_pages = {}
        if self.sidebar_panel is not None:
            self.sidebar_panel.refresh_search()
        rotation = tab.rotation
        hits = await asyncio.to_thread(
            session.search,
            fmt.squash_whitespace(query),
            rotation,
            match_case,
            lambda: token != state.token or session.closed,
        )
        if token != state.token or session.closed:
            return
        truncated = len(hits) > MAX_SEARCH_RESULTS
        if truncated:
            hits = hits[:MAX_SEARCH_RESULTS]
        state.hits = hits
        state.truncated = truncated
        state.busy = False
        state.done = True
        state.current = -1
        index: dict[int, list[tuple[int, SearchHit]]] = {}
        for global_index, hit in enumerate(hits):
            index.setdefault(hit.page, []).append((global_index, hit))
        tab.search_pages = index
        if self.active is not tab:
            # The user switched away while searching: keep the finished results
            # on the tab so they are ready when it returns to the front.
            if hits:
                state.current = clamp_int(prefer_index or 0, 0, len(hits) - 1)
            return
        if not hits:
            if self.sidebar_panel is not None:
                self.sidebar_panel.refresh_search()
            self._queue_visible()
            return
        if prefer_index is not None:
            start_index = clamp_int(prefer_index, 0, len(hits) - 1)
        else:
            start_index = 0
            for i, hit in enumerate(hits):
                if hit.page >= self.current_page:
                    start_index = i
                    break
        if not jump:
            state.current = start_index
            if self.sidebar_panel is not None:
                self.sidebar_panel.refresh_search()
            self._queue_visible()
            return
        await self.select_match(start_index, jump=True, refresh_rows=True)

    async def select_match(self, index: int, *, jump: bool = True, refresh_rows: bool = False) -> None:
        if self.session is None or self.layout is None or not self.search.hits:
            return
        old = self.search.current
        index = index % len(self.search.hits)
        self.search.current = index
        self._rebuild_search_index()
        if self.sidebar_panel is not None:
            if refresh_rows or old < 0:
                self.sidebar_panel.refresh_search()
            else:
                self.sidebar_panel.select_search_result_row(old, index)
                self.sidebar_panel.scroll_search_to(index)
        if jump:
            hit = self.search.hits[index]
            rect = hit.rects[0]
            center_y_pt = (rect[1] + rect[3]) / 2.0
            target = self.layout.scroll_to_page(hit.page, self.viewport_h, page_y_px=center_y_pt * self.zoom)
            target_x = self._center_x_for_page(hit.page)
            self.scroll_y = target
            self.scroll_x = target_x
            if hit.page != self.current_page:
                self._set_current_page(hit.page, update_sidebar=True)
            if self.viewer_panel is not None:
                await self.viewer_panel.scroll_to(target, target_x)
            self._schedule_progress_save()
        self._queue_visible()

    async def on_search_result_clicked(self, index: int) -> None:
        await self.blur_inputs()
        await self.select_match(index, jump=True)

    async def next_match(self, e=None) -> None:
        if self.session is None:
            return
        if not self.search.hits:
            if self.search.query.strip() and not self.search.busy:
                await self.start_search(self.search.query, self.search.match_case)
            elif not self.search.query.strip():
                await self.open_search_tab()
            return
        await self.select_match(self.search.current + 1, jump=True)

    async def prev_match(self, e=None) -> None:
        if self.session is None or not self.search.hits:
            return
        await self.select_match(self.search.current - 1, jump=True)

    async def clear_search(self, e=None, *, unfocus: bool = False) -> None:
        self._cancel_pending_search()
        self._search_token += 1
        self.search.query = ""
        self.search.hits = []
        self.search.current = -1
        self.search.busy = False
        self.search.done = False
        self.search.truncated = False
        self.search.search_id += 1
        self._rebuild_search_index()
        if self.sidebar_panel is not None:
            self.sidebar_panel.refresh_search()
        if unfocus or self._search_field_focused:
            await self.blur_inputs()
        self._queue_visible()

    # ================================================================== document tools
    async def copy_page_text(self, e=None) -> None:
        if self.session is None:
            return
        session = self.session
        page = self.current_page
        text = self._text_cache.get(page)
        if text is None:
            try:
                text = await asyncio.to_thread(session.page_text, page, self.rotation)
            except Exception:
                text = ""
            self._text_cache[page] = text
        if not text.strip():
            self._toast("This page has no extractable text.", info=True)
            return
        try:
            clipboard = ft.Clipboard()
            self._clipboard = clipboard
            await clipboard.set(text)
            self._toast(f"Copied the text of page {page + 1} to the clipboard.", icon=ft.Icons.CONTENT_COPY_ROUNDED)
        except Exception:
            logger.warning("Clipboard copy failed", exc_info=True)
            self._toast("Couldn't copy to the clipboard.", error=True)

    async def export_page_png(self, e=None) -> None:
        if self.session is None:
            return
        session = self.session
        page = self.current_page
        w_pt, h_pt = session.display_size(page, self.rotation)
        scale = render_scale(2.0, 1.0, w_pt, h_pt, max_dim=6000, max_pixels=30_000_000)
        try:
            png = await asyncio.to_thread(session.render_page, page, scale, self.rotation, self.tone, None, None, 6)
        except Exception:
            png = None
        if not png:
            self._toast("Couldn't render this page for export.", error=True)
            return
        file_name = f"{session.path.stem}-page-{page + 1}.png"
        try:
            picker = ft.FilePicker()
            self._picker = picker
            result = await picker.save_file(
                dialog_title="Export page as PNG",
                file_name=file_name,
                file_type=ft.FilePickerFileType.CUSTOM,
                allowed_extensions=["png"],
                src_bytes=png,
            )
        except Exception:
            logger.warning("Save dialog failed", exc_info=True)
            self._toast("Couldn't open the save dialog.", error=True)
            return
        if not result:
            return
        try:
            target = Path(result)
            if not target.exists() or target.stat().st_size != len(png):
                await asyncio.to_thread(target.write_bytes, png)
            self._toast(f"Exported page {page + 1} to {target.name}", icon=ft.Icons.IMAGE_ROUNDED)
        except Exception:
            logger.warning("Writing exported PNG failed", exc_info=True)
            self._toast("Couldn't save the exported image.", error=True)

    def show_properties(self, e=None) -> None:
        if self.session is None:
            return
        session = self.session
        p = self.palette
        sizes = session.display_sizes(0)
        first_w, first_h = session.display_size(0, 0)
        size_text = fmt.page_dims_text(first_w, first_h)
        paper = ""
        if abs(first_w - 595) < 3 and abs(first_h - 842) < 3:
            paper = " (A4)"
        elif abs(first_w - 612) < 3 and abs(first_h - 792) < 3:
            paper = " (US Letter)"
        unique = {(round(w, 1), round(h, 1)) for w, h in sizes}
        if len(unique) > 1:
            size_text += f" · mixed sizes across {len(unique)} layouts"
        else:
            size_text += paper
        meta = session.metadata
        sections = [
            ("File", [
                ("Name", session.path.name),
                ("Location", str(session.path.parent)),
                ("Size", f"{fmt.human_size(session.file_size)} ({session.file_size:,} bytes)"),
                ("Pages", f"{session.page_count}"),
                ("PDF version", session.format_version or "—"),
                ("Encryption", session.encryption or "None"),
            ]),
            ("Document", [
                ("Title", meta.get("title", "")),
                ("Author", meta.get("author", "")),
                ("Subject", meta.get("subject", "")),
                ("Keywords", meta.get("keywords", "")),
                ("Creator", meta.get("creator", "")),
                ("Producer", meta.get("producer", "")),
                ("Created", fmt.format_pdf_date(meta.get("creationDate"))),
                ("Modified", fmt.format_pdf_date(meta.get("modDate"))),
            ]),
            ("Layout", [
                ("First page", size_text),
                ("Rotation", f"{self.rotation}° (view only — the file is not modified)"),
            ]),
        ]
        dialog = dialogs.build_properties_dialog(self.page, p, sections, lambda ev=None: self._close_modal(dialog))
        self._show_modal(dialog)

    async def make_default_viewer(self, e=None) -> None:
        """Register PDFHero as PDF handler and try to make it the default viewer."""
        try:
            result = await asyncio.to_thread(platform_integration.set_default_pdf_viewer)
        except Exception:
            logger.exception("Default viewer request failed")
            self._toast("Couldn't update the default PDF viewer setting.", error=True)
            return
        if result.needs_user_action or not result.ok or result.steps:
            self._show_info_dialog(
                result.title,
                result.message,
                result.steps,
                icon="STAR_ROUNDED" if result.ok else "ERROR_OUTLINE_ROUNDED",
            )
        else:
            self._toast(result.title, icon=ft.Icons.STAR_ROUNDED)

    def _show_info_dialog(self, title: str, message: str, steps: list[str], *, icon: str = "STAR_ROUNDED") -> None:
        dialog = dialogs.build_info_dialog(
            self.page, self.palette, title, message, steps, lambda ev=None: self._close_modal(dialog), icon=icon
        )
        self._show_modal(dialog)

    def show_help(self, e=None) -> None:
        dialog = dialogs.build_help_dialog(self.page, self.palette, lambda ev=None: self._close_modal(dialog))
        self._show_modal(dialog)

    def show_about(self, e=None) -> None:
        dialog = dialogs.build_about_dialog(self.page, self.palette, lambda ev=None: self._close_modal(dialog))
        self._show_modal(dialog)

    # ================================================================== modal helpers
    def _show_modal(self, dialog: ft.Control, on_escape: Optional[Callable] = None) -> None:
        self._modal_stack.append((dialog, on_escape))
        self.page.show_dialog(dialog)

    def _close_modal(self, dialog: Optional[ft.Control] = None) -> None:
        if not self._modal_stack:
            return
        top_dialog, _ = self._modal_stack[-1]
        if dialog is not None and top_dialog is not dialog:
            return
        self._modal_stack.pop()
        try:
            self.page.pop_dialog()
        except Exception:
            pass

    def _handle_modal_escape(self) -> None:
        if not self._modal_stack:
            return
        dialog, handler = self._modal_stack[-1]
        if handler is not None:
            handler()
        else:
            self._close_modal(dialog)

    # ================================================================== presentation mode
    async def toggle_focus_mode(self, e=None) -> None:
        if self.focus_mode:
            await self.exit_focus_mode()
        else:
            await self.enter_focus_mode()

    async def enter_focus_mode(self, e=None) -> None:
        if self.session is None or self.layout is None or self.focus_mode:
            return
        self._focus_restore = {
            "zoom_mode": self.zoom_mode,
            "zoom": self.zoom,
            "sidebar_open": self.sidebar_open,
        }
        self.focus_mode = True
        self.zoom_mode = "fit_page"
        self.viewport_w = max(200.0, float(self.page.width or self.win_w or 1280.0))
        self.viewport_h = max(200.0, float(self.page.height or self.win_h or 800.0))
        self.zoom = self._compute_fit_zoom()
        self._recompute_layout()
        try:
            self.page.window.full_screen = True
        except Exception:
            pass
        self._reflow_token += 1
        await self._rebuild(page_target=(self.current_page, None))

    async def exit_focus_mode(self, e=None) -> None:
        if not self.focus_mode:
            return
        restore = self._focus_restore or {}
        self.focus_mode = False
        try:
            self.page.window.full_screen = False
        except Exception:
            pass
        self.zoom_mode = restore.get("zoom_mode", "fit_width")
        self.zoom = float(restore.get("zoom", 1.0) or 1.0)
        self._refresh_window_size()
        self.viewport_w, self.viewport_h = self._normal_viewport()
        if self.zoom_mode in ("fit_width", "fit_page"):
            self.zoom = self._compute_fit_zoom()
        self._recompute_layout()
        self._reflow_token += 1
        await self._rebuild(page_target=(self.current_page, None))

    # ================================================================== keyboard
    async def on_key(self, e: ft.KeyboardEvent) -> None:
        key = e.key or ""
        if key in _MODIFIER_KEYS:
            return
        ctrl = bool(e.ctrl or e.meta)
        shift = bool(e.shift)
        if self._modal_stack:
            if key == "Escape":
                self._handle_modal_escape()
            return
        if key == "F1":
            self.show_help()
            return
        if key == "F11":
            await self.toggle_focus_mode()
            return
        if self.session is None:
            if ctrl and key.lower() == "o":
                await self.pick_file()
            return
        focused = self.input_focused
        lower = key.lower()
        if ctrl:
            if lower == "o":
                await self.pick_file()
            elif lower == "f":
                await self.open_search_tab()
            elif lower == "g":
                if self.page_field is not None:
                    self.page.run_task(self._focus_control, self.page_field)
            elif key in ("+", "=") or lower in ("add", "numpad add"):
                await self.zoom_in()
            elif key in ("-", "_") or lower in ("subtract", "numpad subtract"):
                await self.zoom_out()
            elif key == "0":
                await self.set_zoom_preset(1.0)
            elif key == "1":
                await self.set_fit_mode("fit_width")
            elif key == "2":
                await self.set_fit_mode("fit_page")
            elif lower == "t":
                if not self.focus_mode:
                    await self.pick_file()
            elif lower == "w":
                if not self.focus_mode:
                    await self.close_tab()
            elif lower == "tab":
                await self.activate_relative_tab(-1 if shift else 1)
            return
        if key == "F3":
            if shift:
                await self.prev_match()
            else:
                await self.next_match()
            return
        if key == "Escape":
            if self.focus_mode:
                await self.exit_focus_mode()
                return
            if self.search.query.strip() and (focused or self.sidebar_tab == "search"):
                await self.clear_search(unfocus=True)
            elif focused:
                await self.blur_inputs()
            return
        if key == "Page Down":
            await self.next_page()
            return
        if key == "Page Up":
            await self.prev_page()
            return
        if key == "Home":
            await self.go_to_page(0)
            return
        if key == "End":
            await self.go_to_page(self.session.page_count - 1)
            return
        if focused:
            return
        if key in ("+", "=", "Add"):
            await self.zoom_in()
        elif key in ("-", "_", "Subtract"):
            await self.zoom_out()
        elif lower == "r":
            await self.rotate_view(-90 if shift else 90)
        elif lower == "b":
            await self.toggle_bookmark()
        elif key == "/":
            await self.open_search_tab()
        elif self.focus_mode and key in ("Arrow Right", "Arrow Down", "Space"):
            await self.next_page()
        elif self.focus_mode and key in ("Arrow Left", "Arrow Up"):
            await self.prev_page()
        elif key == "Space":
            await self.scroll_by(-0.88 if shift else 0.88)
        elif key == "Arrow Down":
            await self.scroll_by(0.20)
        elif key == "Arrow Up":
            await self.scroll_by(-0.20)

    async def scroll_by(self, fraction_of_viewport: float, duration: int = 150) -> None:
        """Smoothly scroll by a fraction of the viewport height (Space / arrow keys)."""
        if self.session is None or self.layout is None:
            return
        await self.blur_inputs()
        target = clamp(
            self.scroll_y + fraction_of_viewport * self.viewport_h,
            0.0,
            self.layout.max_scroll(self.viewport_h),
        )
        if abs(target - self.scroll_y) < 0.5:
            return
        self.scroll_y = target
        idx = self.layout.page_at(target, self.viewport_h)
        if idx != self.current_page:
            self._set_current_page(idx)
        if self.viewer_panel is not None:
            try:
                await self.viewer_panel.scroll_to(target, duration=duration)
            except Exception:
                pass
        self._queue_visible()
        self._schedule_progress_save()

    # ================================================================== shutdown
    def on_close(self, e=None) -> None:
        self._closing = True
        try:
            for tab in self.tabs:
                try:
                    self.settings.update_recent_page(str(tab.session.path), tab.current_page)
                except Exception:
                    pass
            self.settings.tone = self.tone
            self.settings.save()
        except Exception:
            pass
        if self._render_loop_task is not None:
            try:
                self._render_loop_task.cancel()
            except Exception:
                pass
        for tab in list(self.tabs):
            try:
                tab.session.close()
            except Exception:
                pass
        self.tabs.clear()
        self.active = None
