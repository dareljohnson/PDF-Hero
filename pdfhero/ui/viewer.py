"""The document viewport: a virtualised, lazily rendered column of pages.

Structure::

    ListView (horizontal)            <- pans when zoomed wider than the window
      └─ ListView (vertical, width=content_width)
           ├─ page slot 0  (height = page height + gap)
           ├─ page slot 1
           └─ ...

Only pages intersecting the viewport (plus overscan) are rendered.  Each slot
is a fixed-size "paper" container holding a background layer (placeholder or
``ft.Image`` with PNG bytes) and absolutely positioned link hotspots.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

import flet as ft

from ..core.document import PageLink
from ..core.layout import DocLayout, PageBox
from .theme import Palette, hex_rgba

if TYPE_CHECKING:  # pragma: no cover
    from .app import PDFHeroApp


def tone_paper_color(tone: str, p: Palette) -> str:
    """Base colour behind a page bitmap while it is loading."""
    if tone == "sepia":
        return "#FBF1DD" if not p.dark else "#E9DCC3"
    if tone == "night":
        return "#0E1118"
    return "#FFFFFF" if not p.dark else "#F8FAFC"


@dataclass
class PageSlot:
    """One page's widgets inside the vertical list."""

    index: int
    box: PageBox
    slot: ft.Container
    paper: ft.Stack
    bg: ft.Container
    displayed_key: Optional[tuple] = None
    links_loaded: bool = False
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
        self.slots: list[PageSlot] = [self._make_slot(box) for box in self.layout.pages]

        self.inner = ft.ListView(
            controls=[slot.slot for slot in self.slots],
            width=self.layout.content_width,
            spacing=0,
            padding=0,
            on_scroll=self._handle_vscroll,
            scroll_interval=40,
            build_controls_on_demand=True,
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

    # ------------------------------------------------------------------ construction
    def _make_slot(self, box: PageBox) -> PageSlot:
        p = self.p
        paper_color = tone_paper_color(self.tone, p)
        placeholder = ft.Container(
            width=box.width,
            height=box.height,
            bgcolor=paper_color,
            alignment=ft.Alignment.CENTER,
            content=ft.Column(
                controls=[
                    ft.Icon(ft.Icons.DESCRIPTION_OUTLINED, size=30, color=hex_rgba(p.text_muted, 0.55)),
                    ft.Text(str(box.index + 1), size=12, color=hex_rgba(p.text_muted, 0.8), weight=ft.FontWeight.W_600),
                ],
                spacing=6,
                tight=True,
                horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            ),
        )
        bg = ft.Container(width=box.width, height=box.height, content=placeholder, alignment=ft.Alignment.CENTER)
        paper_stack = ft.Stack(
            controls=[bg],
            width=box.width,
            height=box.height,
            alignment=ft.Alignment.TOP_LEFT,
        )
        paper = ft.Container(
            width=box.width,
            height=box.height,
            bgcolor=paper_color,
            border_radius=3,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
            on_click=self._handle_paper_click,
            ink=False,
            content=paper_stack,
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
        slot = ft.Container(
            width=self.layout.content_width,
            height=box.height + self.layout.spacing,
            padding=ft.Padding.only(left=box.x, top=0, right=0, bottom=self.layout.spacing),
            alignment=ft.Alignment.TOP_LEFT,
            content=paper,
        )
        return PageSlot(index=box.index, box=box, slot=slot, paper=paper_stack, bg=bg)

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
        if not (0 <= page < len(self.slots)):
            return False
        if self.gen != self.app.render_gen:
            return False
        slot = self.slots[page]
        if slot.displayed_key == key:
            return False
        box = slot.box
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
            # The slot may be unmounted (scrolled far away); the content is
            # stored on the Python control and will be sent when it remounts.
            pass
        return True

    def reset_to_placeholder(self, page: int) -> None:
        """Drop a displayed bitmap (used when highlights are cleared)."""
        if not (0 <= page < len(self.slots)) or self.gen != self.app.render_gen:
            return
        slot = self.slots[page]
        if slot.displayed_key is None:
            return
        # Rebuild the placeholder lazily via a fresh copy from the app.
        slot.displayed_key = None

    def set_links(self, page: int, links: tuple[PageLink, ...]) -> None:
        """Attach clickable hotspots for ``page`` (called once per slot)."""
        if not (0 <= page < len(self.slots)):
            return
        slot = self.slots[page]
        if slot.links_loaded:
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
