"""Pure layout math for the continuous page viewer.

The viewer lays pages out in a single vertical column.  Everything in this
module works in *logical pixels* (Flutter's device-independent pixels); PDF
page sizes are given in points (1/72 inch) and converted with ``zoom``:

    displayed_width  = page_width_pt  * zoom
    displayed_height = page_height_pt * zoom

At 100% zoom one PDF point maps to one logical pixel, which matches the
behaviour of mainstream browser-based PDF viewers.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from typing import Iterable, Optional, Sequence

MIN_ZOOM = 0.25
MAX_ZOOM = 6.0

PAGE_GAP = 22.0
PAD_X = 28.0
PAD_Y = 26.0

#: Zoom levels reachable with the zoom-in / zoom-out buttons and shortcuts.
ZOOM_STEPS: tuple[float, ...] = (
    0.25, 0.33, 0.5, 0.67, 0.75, 0.9, 1.0, 1.1, 1.25, 1.5, 1.75, 2.0, 2.5,
    3.0, 4.0, 5.0, 6.0,
)

#: Round presets offered in the zoom drop-down menu.
ZOOM_PRESETS: tuple[float, ...] = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0)

#: Anchor line (fraction of the viewport height) used to decide which page is
#: "current" while scrolling.
CURRENT_PAGE_ANCHOR = 0.35


def clamp(value: float, low: float, high: float) -> float:
    """Clamp ``value`` into ``[low, high]``."""
    return max(low, min(high, value))


def rotated_size(width: float, height: float, rotation: int) -> tuple[float, float]:
    """Return the displayed ``(width, height)`` after applying ``rotation``."""
    if rotation % 180 == 90:
        return height, width
    return width, height


def fit_width_zoom(
    sizes: Iterable[tuple[float, float]],
    rotation: int,
    viewport_width: float,
    pad_x: float = PAD_X,
) -> float:
    """Zoom that makes the widest page exactly fit the viewport width."""
    widths = [rotated_size(w, h, rotation)[0] for w, h in sizes]
    if not widths:
        return 1.0
    available = max(80.0, viewport_width - 2 * pad_x)
    return clamp(available / max(widths), MIN_ZOOM, MAX_ZOOM)


def fit_page_zoom(
    page_size: tuple[float, float],
    rotation: int,
    viewport_width: float,
    viewport_height: float,
    pad_x: float = PAD_X,
    pad_y: float = PAD_Y,
) -> float:
    """Zoom that makes a single page fit entirely inside the viewport."""
    width, height = rotated_size(page_size[0], page_size[1], rotation)
    available_w = max(80.0, viewport_width - 2 * pad_x)
    available_h = max(80.0, viewport_height - 2 * pad_y)
    return clamp(min(available_w / width, available_h / height), MIN_ZOOM, MAX_ZOOM)


def next_zoom_step(current: float, direction: int) -> float:
    """Return the next zoom step above (``direction > 0``) or below ``current``."""
    if direction > 0:
        for step in ZOOM_STEPS:
            if step > current + 0.005:
                return step
        return MAX_ZOOM
    for step in reversed(ZOOM_STEPS):
        if step < current - 0.005:
            return step
    return MIN_ZOOM


def render_scale(
    zoom: float,
    dpr: float,
    page_width_pt: float,
    page_height_pt: float,
    max_dim: int = 4096,
    max_pixels: int = 14_000_000,
) -> float:
    """Rasterisation scale (image pixels per PDF point) for crisp output.

    Targets one image pixel per physical device pixel, then backs off so no
    single page bitmap exceeds ``max_dim`` on either axis or ``max_pixels`` in
    total.  This keeps memory, transfer size and render time bounded when
    zoomed far in or on very large pages.
    """
    if page_width_pt <= 0 or page_height_pt <= 0:
        return 1.0
    scale = max(0.05, zoom * max(dpr, 1.0))
    scale = min(scale, max_dim / page_width_pt, max_dim / page_height_pt)
    area = page_width_pt * page_height_pt
    if area > 0:
        scale = min(scale, math.sqrt(max_pixels / area))
    return max(0.05, scale)


def thumbnail_scale(
    page_width_pt: float,
    dpr: float,
    thumb_width_px: float = 168.0,
    max_px: int = 480,
) -> float:
    """Rasterisation scale for sidebar thumbnails of ``thumb_width_px`` logical px."""
    if page_width_pt <= 0:
        return 0.5
    target = clamp(thumb_width_px * max(dpr, 1.0), 96.0, float(max_px))
    return target / page_width_pt


@dataclass(frozen=True)
class PageBox:
    """Position and displayed size of one page inside the scroll content."""

    index: int
    x: float
    y: float
    width: float
    height: float

    @property
    def bottom(self) -> float:
        return self.y + self.height


@dataclass(frozen=True)
class DocLayout:
    """Geometry of every page for a given zoom, rotation and viewport."""

    zoom: float
    rotation: int
    pages: tuple[PageBox, ...]
    spacing: float
    pad_x: float
    pad_y: float
    viewport_width: float
    viewport_height: float
    content_width: float
    content_height: float
    #: Precomputed tuple of every page's top offset (keeps hit-testing O(log n)
    #: on documents with thousands of pages).
    tops: tuple[float, ...] = ()

    # -- basic lookups -------------------------------------------------
    def __len__(self) -> int:
        return len(self.pages)

    @property
    def page_tops(self) -> tuple[float, ...]:
        return self.tops if self.tops else tuple(p.y for p in self.pages)

    def page(self, index: int) -> PageBox:
        return self.pages[clamp_int(index, 0, len(self.pages) - 1)]

    def slot_height(self, index: int) -> float:
        """Height of a page's list slot, including the gap below it."""
        return self.pages[index].height + self.spacing

    def max_scroll(self, viewport_height: Optional[float] = None) -> float:
        vh = self.viewport_height if viewport_height is None else viewport_height
        return max(0.0, self.content_height - vh)

    # -- scroll <-> page mapping --------------------------------------
    def page_at(self, scroll_y: float, viewport_height: Optional[float] = None) -> int:
        """Index of the page intersected by the anchor line at ``scroll_y``."""
        if not self.pages:
            return 0
        vh = self.viewport_height if viewport_height is None else viewport_height
        anchor_y = scroll_y + vh * CURRENT_PAGE_ANCHOR
        tops = self.page_tops
        idx = bisect_right(tops, anchor_y) - 1
        # Skip over gaps: if the anchor sits below a page's slot, it belongs
        # to the next page.
        idx = clamp_int(idx, 0, len(self.pages) - 1)
        while idx < len(self.pages) - 1 and anchor_y >= self.pages[idx].y + self.slot_height(idx):
            idx += 1
        return idx

    def anchor(self, scroll_y: float, viewport_height: Optional[float] = None) -> tuple[int, float]:
        """Return ``(page_index, fraction)`` for the anchor line's position."""
        if not self.pages:
            return 0, 0.0
        vh = self.viewport_height if viewport_height is None else viewport_height
        idx = self.page_at(scroll_y, vh)
        box = self.pages[idx]
        if box.height <= 0:
            return idx, 0.0
        frac = (scroll_y + vh * CURRENT_PAGE_ANCHOR - box.y) / box.height
        return idx, clamp(frac, 0.0, 1.0)

    def scroll_for_anchor(
        self,
        page_index: int,
        fraction: float,
        viewport_height: Optional[float] = None,
    ) -> float:
        """Inverse of :meth:`anchor`: scroll offset that reproduces it."""
        if not self.pages:
            return 0.0
        vh = self.viewport_height if viewport_height is None else viewport_height
        box = self.pages[clamp_int(page_index, 0, len(self.pages) - 1)]
        return clamp(box.y + fraction * box.height - vh * CURRENT_PAGE_ANCHOR, 0.0, self.max_scroll(vh))

    def scroll_to_page(
        self,
        page_index: int,
        viewport_height: Optional[float] = None,
        page_y_px: Optional[float] = None,
        top_margin: Optional[float] = None,
    ) -> float:
        """Scroll offset that brings ``page_index`` into view.

        Pages shorter than the viewport are centred; taller pages are aligned
        to the top (the layout's own padding and page gap supply the margin).
        ``page_y_px`` optionally targets a point inside the page
        (in logical pixels from the page top), which is placed around 30% down
        the viewport when the page is tall, or centred when it is short.
        """
        if not self.pages:
            return 0.0
        vh = self.viewport_height if viewport_height is None else viewport_height
        margin = self.pad_y if top_margin is None else top_margin
        box = self.pages[clamp_int(page_index, 0, len(self.pages) - 1)]
        if page_y_px is not None:
            target_in_view = vh * 0.3
            offset = box.y + page_y_px - min(target_in_view, vh * 0.3)
            # Keep the page's top edge visible when the match is near the top.
            offset = max(offset, box.y - margin)
            # If the page fits entirely, centre it instead.
            if box.height <= vh - 16:
                offset = box.y - (vh - box.height) / 2.0
            return clamp(offset, 0.0, self.max_scroll(vh))
        if box.height <= vh - 16:
            offset = box.y - (vh - box.height) / 2.0
        else:
            offset = box.y - margin
        return clamp(offset, 0.0, self.max_scroll(vh))

    def visible_range(
        self,
        scroll_y: float,
        viewport_height: Optional[float] = None,
        overscan: float = 0.0,
    ) -> tuple[int, int]:
        """Inclusive ``(first, last)`` page indices intersecting the viewport.

        ``overscan`` extends the range by that fraction of the viewport height
        on both sides.  Returns ``(0, -1)`` when nothing is visible.
        """
        if not self.pages:
            return 0, -1
        vh = self.viewport_height if viewport_height is None else viewport_height
        start_y = scroll_y - overscan * vh
        end_y = scroll_y + vh * (1.0 + overscan)
        tops = self.page_tops
        first = bisect_right(tops, start_y) - 1
        first = clamp_int(first, 0, len(self.pages) - 1)
        # Move forward past pages that end before the visible window starts.
        while first < len(self.pages) - 1 and self.pages[first].y + self.slot_height(first) <= start_y:
            first += 1
        last = bisect_left(tops, end_y) - 1
        last = clamp_int(last, 0, len(self.pages) - 1)
        # A page whose top is beyond the window isn't visible.
        if tops[first] >= end_y:
            return 0, -1
        return first, max(first, last)

    def visible_pages(
        self,
        scroll_y: float,
        viewport_height: Optional[float] = None,
        overscan: float = 0.0,
    ) -> list[int]:
        first, last = self.visible_range(scroll_y, viewport_height, overscan)
        return list(range(first, last + 1)) if last >= first else []


def build_layout(
    sizes: Sequence[tuple[float, float]],
    zoom: float,
    rotation: int,
    viewport_width: float,
    viewport_height: float,
    spacing: float = PAGE_GAP,
    pad_x: float = PAD_X,
    pad_y: float = PAD_Y,
) -> DocLayout:
    """Compute the vertical page column for ``sizes`` at ``zoom``.

    ``sizes`` holds each page's displayed size *without* the app-level
    ``rotation`` (i.e. with the page's intrinsic rotation already applied).
    When pages are wider than the viewport the content grows horizontally so
    the viewer can pan sideways.

    Every page slot is ``page_height + spacing`` tall (the last one included),
    so ``content_height = 2 * pad_y + sum(height + spacing)``.
    """
    rotated = [rotated_size(w, h, rotation) for w, h in sizes]
    widest = max((w for w, _ in rotated), default=0.0) * zoom
    content_width = max(viewport_width, widest + 2 * pad_x) if rotated else viewport_width

    boxes: list[PageBox] = []
    y = pad_y
    for index, (w_pt, h_pt) in enumerate(rotated):
        width = w_pt * zoom
        height = h_pt * zoom
        x = (content_width - width) / 2.0
        boxes.append(PageBox(index=index, x=x, y=y, width=width, height=height))
        y += height + spacing

    content_height = y + pad_y if boxes else pad_y * 2
    return DocLayout(
        zoom=zoom,
        rotation=rotation % 360,
        pages=tuple(boxes),
        spacing=spacing,
        pad_x=pad_x,
        pad_y=pad_y,
        viewport_width=viewport_width,
        viewport_height=viewport_height,
        content_width=content_width,
        content_height=content_height,
        tops=tuple(box.y for box in boxes),
    )


def clamp_int(value: int, low: int, high: int) -> int:
    """Integer clamp that tolerates ``low > high``."""
    if high < low:
        return low
    return max(low, min(high, value))
