"""The document viewport: a virtualised, lazily rendered column of pages.

Structure::

    ListView (horizontal)                  <- pans when zoomed wider than the window
      └─ ListView (vertical, width=content_width)
           └─ Stack (width=content_width, height=content_height)
                ├─ slot 0   (Container positioned at page x/y, reused)
                ├─ slot 1
                └─ ...

The inner list has exactly **one** child — a Stack as tall as the whole
document — so its scroll extent is known up front and scrolling to any page
is instantaneous regardless of page count.  Only a small fixed pool of page
slots exists: pages currently on screen (plus a little overscan) are bound to
slots; when they scroll out their slots are recycled for newly visible pages.

That keeps Flet's widget count constant (O(visible pages)) instead of O(total
pages), which is what makes 5,000-page documents open and jump as quickly as
10-page ones.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

import flet as ft

from ..core.document import PageLink
from ..core.layout import DocLayout
from .theme import Palette, hex_rgba

if TYPE_CHECKING:  # pragma: no cover
    from .app import PDFHeroApp

#: Slots created up front; the pool grows automatically if a viewport ever
#: shows more pages than this (for example at minimum zoom on a tall window).
POOL_INITIAL = 10


def tone_paper_color(tone: str, p: Palette) -> str:
    """Base colour behind a page bitmap while it is loading."""
    if tone == "sepia":
        return "#FBF1DD" if not p.dark else "#E9DCC3"
    if tone == "night":
        return "#0E1118"
    return "#FFFFFF" if not p.dark else "#F8FAFC"


@dataclass
class PageSlot:
    """A reusable page widget currently bound to one page (or parked)."""

    container: ft.Container
    paper: ft.Stack
    bg: ft.Container
    page: Optional[int] = None
    displayed_key: Optional[tuple] = None
    links_loaded: bool = False
    width: float = 0.0
    height: float = 0.0
    link_controls: list[ft.Control] = field(default_factory=list)


class ViewerPanel:
    """Owns the scrollable page view for one generation of the layout."""

    def __init__(self, app: "PDFHeroApp") -> None:
        self.app = app
        self.p = app.palette
        self.layout: DocLayout = app.layout  # type: ignore[assignment]
        self.gen: int = app.render_gen
        self.dpr: float = app.dpr
        self.zoom: float = self.layout.zoom
        self.rotation: int = self.layout.rotation
        self.tone: str = app.tone

        self.assigned: dict[int, PageSlot] = {}
        self._free: list[PageSlot] = []
        self.pool: list[PageSlot] = []

        self.stack = ft.Stack(
            width=self.layout.content_width,
            height=self.layout.content_height,
            controls=[],
            alignment=ft.Alignment.TOP_LEFT,
        )
        for _ in range(POOL_INITIAL):
            slot = self._make_slot()
            self._free.append(slot)
            self.stack.controls.append(slot.container)

        self.inner = ft.ListView(
            controls=[self.stack],
            width=self.layout.content_width,
            spacing=0,
            padding=0,
            on_scroll=self._handle_vscroll,
            scroll_interval=40,
            build_controls_on_demand=False,
        )
        self.outer = ft.ListView(
            controls=[self.inner],
            horizontal=True,
            expand=True,
            spacing=0,
            padding=0,
            on_scroll=self._handle_hscroll,
            on_size_change=self._handle_size,
            size_change_interval=60,
            scroll_interval=80,
            build_controls_on_demand=False,
        )

    # ------------------------------------------------------------------ slot pool
    def _make_slot(self) -> PageSlot:
        p = self.p
        bg = ft.Container(width=10, height=10, alignment=ft.Alignment.CENTER)
        paper = ft.Stack(controls=[bg], width=10, height=10, alignment=ft.Alignment.TOP_LEFT)
        container = ft.Container(
            left=0,
            top=0,
            width=10,
            height=10,
            visible=False,
            bgcolor=tone_paper_color(self.tone, p),
            border_radius=3,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            on_click=self._handle_paper_click,
            ink=False,
            content=paper,
            shadow=[
                ft.BoxShadow(
                    blur_radius=22,
                    offset=ft.Offset(0, 8),
                    color=hex_rgba(p.page_shadow, 0.20 if not p.dark else 0.55),
                ),
                ft.BoxShadow(
                    blur_radius=3,
                    offset=ft.Offset(0, 1),
                    color=hex_rgba(p.page_shadow, 0.10 if not p.dark else 0.35),
                ),
            ],
        )
        slot = PageSlot(container=container, paper=paper, bg=bg)
        self.pool.append(slot)
        return slot

    def _placeholder(self, page: int, width: float, height: float, paper_color: str) -> ft.Control:
        p = self.p
        return ft.Container(
            width=width,
            height=height,
            bgcolor=paper_color,
            alignment=ft.Alignment.CENTER,
            content=ft.Column(
                controls=[
                    ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=30, color=hex_rgba(p.text_muted, 0.55)),
                    ft.Text(str(page + 1), size=12, color=hex_rgba(p.text_muted, 0.8), weight=ft.FontWeight.W_600),
                ],
                spacing=6,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )

    def _bind(self, slot: PageSlot, page: int) -> None:
        box = self.layout.pages[page]
        paper_color = tone_paper_color(self.tone, self.p)
        slot.page = page
        slot.width = box.width
        slot.height = box.height
        slot.displayed_key = None
        slot.links_loaded = False
        slot.link_controls = []

        container = slot.container
        container.left = box.x
        container.top = box.y
        container.width = box.width
        container.height = box.height
        container.bgcolor = paper_color
        container.visible = True

        slot.paper.width = box.width
        slot.paper.height = box.height
        slot.paper.controls = [slot.bg]

        slot.bg.width = box.width
        slot.bg.height = box.height
        slot.bg.content = self._placeholder(page, box.width, box.height, paper_color)
        self.assigned[page] = slot

    def _unbind(self, slot: PageSlot) -> None:
        slot.page = None
        slot.displayed_key = None
        slot.links_loaded = False
        slot.link_controls = []
        slot.container.visible = False
        slot.container.left = 0
        slot.container.top = 0
        slot.bg.content = None
        slot.paper.controls = [slot.bg]

    def sync_pages(self, pages: list[int]) -> None:
        """Bind slots to ``pages`` and recycle slots of pages no longer needed.

        Called on every scroll notification and after layout rebuilds; it is a
        no-op (no Flet update) when the visible set has not changed.
        """
        if self.gen != self.app.render_gen:
            return
        desired = set(pages)
        changed = False
        for page in list(self.assigned.keys()):
            if page not in desired:
                slot = self.assigned.pop(page)
                self._unbind(slot)
                self._free.append(slot)
                changed = True
        for page in pages:
            if page in self.assigned:
                continue
            slot = self._free.pop() if self._free else self._new_pooled_slot()
            self._bind(slot, page)
            changed = True
        if changed:
            try:
                self.stack.update()
            except Exception:
                pass

    def _new_pooled_slot(self) -> PageSlot:
        slot = self._make_slot()
        self.stack.controls.append(slot.container)
        return slot

    # ------------------------------------------------------------------ events
    def _handle_paper_click(self, e) -> None:
        # Clicking the document releases keyboard focus from search / page inputs.
        self.app.page.run_task(self.app.blur_inputs)

    def _handle_vscroll(self, e: ft.OnScrollEvent) -> None:
        if self.app.viewer_panel is not self:
            return
        self.app.on_viewer_scroll(e.pixels, e.viewport_dimension, e.max_scroll_extent)

    def _handle_hscroll(self, e: ft.OnScrollEvent) -> None:
        if self.app.viewer_panel is not self:
            return
        self.app.on_horizontal_scroll(e.pixels)

    def _handle_size(self, e: ft.LayoutSizeChangeEvent) -> None:
        if self.app.viewer_panel is not self:
            return
        self.app.on_viewport_resized(e.width, e.height)

    # ------------------------------------------------------------------ content updates
    def apply_image(self, page: int, key: tuple, png: bytes, *, exact: bool) -> bool:
        """Show ``png`` on ``page``; returns ``True`` if the widget was updated."""
        if self.gen != self.app.render_gen:
            return False
        slot = self.assigned.get(page)
        if slot is None:
            # The page scrolled out of the window before its render finished;
            # the bitmap is cached and will be shown when it comes back.
            return False
        if slot.displayed_key == key:
            return False
        box = self.layout.pages[page]
        slot.bg.content = ft.Image(
            src=png,
            width=box.width,
            height=box.height,
            fit=ft.BoxFit.FILL,
            gapless_playback=True,
            filter_quality=ft.FilterQuality.HIGH,
            anti_alias=True,
        )
        slot.displayed_key = key
        try:
            slot.bg.update()
        except Exception:
            pass
        return True

    def set_links(self, page: int, links: tuple[PageLink, ...]) -> None:
        """Attach clickable hotspots to the slot currently bound to ``page``."""
        if self.gen != self.app.render_gen:
            return
        slot = self.assigned.get(page)
        if slot is None or slot.links_loaded:
            return
        slot.links_loaded = True
        if not links:
            return
        zoom = self.zoom
        p = self.p
        for link in links:
            x0, y0, x1, y1 = link.rect
            width = max(4.0, (x1 - x0) * zoom)
            height = max(4.0, (y1 - y0) * zoom)
            tip = f"Go to page {link.page + 1}" if link.kind == "goto" else link.uri
            tint = ft.Container(
                bgcolor="#00000000",
                border_radius=3,
                tooltip=tip,
                width=width,
                height=height,
            )
            hotspot = ft.GestureDetector(
                left=x0 * zoom,
                top=y0 * zoom,
                width=width,
                height=height,
                mouse_cursor=ft.MouseCursor.CLICK,
                on_tap=lambda e, lnk=link: self.app.on_link_clicked(lnk),
                on_enter=lambda e, c=tint, col=hex_rgba(p.primary, 0.13): self._tint_link(c, col),
                on_exit=lambda e, c=tint: self._tint_link(c, "#00000000"),
                content=tint,
            )
            slot.paper.controls.append(hotspot)
            slot.link_controls.append(hotspot)
        try:
            slot.paper.update()
        except Exception:
            pass

    @staticmethod
    def _tint_link(control: ft.Container, color: str) -> None:
        control.bgcolor = color
        try:
            control.update()
        except Exception:
            pass

    # ------------------------------------------------------------------ scrolling
    async def scroll_to(self, offset: Optional[float] = None, x: Optional[float] = None, duration: int = 0) -> None:
        """Scroll vertically to ``offset`` and optionally horizontally to ``x``."""
        if offset is not None:
            await self.inner.scroll_to(offset=max(0.0, float(offset)), duration=duration)
        if x is not None:
            await self.outer.scroll_to(offset=max(0.0, float(x)), duration=duration)

    @property
    def max_scroll(self) -> Optional[float]:
        return self.app._last_max_scroll
