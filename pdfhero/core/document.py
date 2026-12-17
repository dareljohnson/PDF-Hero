"""PyMuPDF-backed document session.

All PyMuPDF access goes through :class:`PdfSession`, which serialises calls
with a re-entrant lock so rendering, searching and navigation can safely run
on background threads while the UI thread reads metadata.

Coordinate systems
------------------
PyMuPDF reports text, search hits and link rectangles in the page's
*unrotated* coordinate space, while ``page.get_pixmap()`` renders the page with
its current ``/Rotate`` applied.  PDFHero layers an app-level rotation on top
of each page's intrinsic rotation, so every rectangle returned to the UI is
converted into *displayed* page coordinates (the space of the rendered image).
"""

from __future__ import annotations

import io
import logging
import math
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

import pymupdf
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from .formatting import squash_whitespace

logger = logging.getLogger(__name__)

# Keep MuPDF's repair chatter out of the console.
try:  # pragma: no cover - depends on PyMuPDF build
    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
except Exception:  # pragma: no cover
    pass

RectTuple = tuple[float, float, float, float]


# --------------------------------------------------------------------------- errors
class PdfError(Exception):
    """A problem opening or reading a PDF, with a user-facing message."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class PdfPasswordRequired(PdfError):
    """The document is encrypted and needs a password to open."""

    def __init__(self) -> None:
        super().__init__("This PDF is password protected.")


class PdfPasswordIncorrect(PdfError):
    """The supplied password did not unlock the document."""

    def __init__(self) -> None:
        super().__init__("That password didn't unlock the document. Please try again.")


# --------------------------------------------------------------------------- models
@dataclass(frozen=True)
class PageSize:
    """Base geometry of a page.

    ``width0``/``height0`` are the unrotated dimensions (points, 1/72 inch).
    ``rotation`` is the page's intrinsic ``/Rotate`` value.  Use
    :func:`display_size` to get the on-screen dimensions for an app rotation.
    """

    width0: float
    height0: float
    rotation: int


@dataclass(frozen=True)
class OutlineItem:
    """One table-of-contents entry."""

    level: int
    title: str
    page: int  # 0-based; -1 when the destination is missing/external
    target_y: float = 0.0  # destination point on the target page (base display coords)
    target_x: float = 0.0


@dataclass(frozen=True)
class SearchHit:
    """A single search match."""

    page: int
    rects: tuple[RectTuple, ...]  # display-space rectangles (PDF points)
    snippet: str
    match_start: int = -1
    match_end: int = -1


@dataclass(frozen=True)
class PageLink:
    """A clickable region on a page (internal jump or web link)."""

    kind: str  # "goto" | "uri"
    rect: RectTuple  # display-space rectangle (PDF points)
    page: int = -1  # target page for "goto"
    target_y: float = 0.0  # destination point on the target page (base display coords)
    target_x: float = 0.0
    uri: str = ""


# --------------------------------------------------------------------------- geometry helpers
def display_size(size: PageSize, rotation: int) -> tuple[float, float]:
    """Displayed ``(width, height)`` of a page with app-level ``rotation``."""
    effective = (size.rotation + rotation) % 360
    if effective % 180 == 90:
        return size.height0, size.width0
    return size.width0, size.height0


def rotate_rect(rect: RectTuple, width0: float, height0: float, rotation: int) -> RectTuple:
    """Map an unrotated page rectangle into displayed (clockwise-rotated) space."""
    x0, y0, x1, y1 = rect
    rot = rotation % 360
    if rot == 0:
        out = (x0, y0, x1, y1)
    elif rot == 90:
        out = (height0 - y1, x0, height0 - y0, x1)
    elif rot == 180:
        out = (width0 - x1, height0 - y1, width0 - x0, height0 - y0)
    else:
        out = (y0, width0 - x1, y1, width0 - x0)
    return (float(out[0]), float(out[1]), float(out[2]), float(out[3]))


def rotate_point(x: float, y: float, width0: float, height0: float, rotation: int) -> tuple[float, float]:
    """Map an unrotated point into displayed space."""
    rot = rotation % 360
    if rot == 0:
        return float(x), float(y)
    if rot == 90:
        return float(height0 - y), float(x)
    if rot == 180:
        return float(width0 - x), float(height0 - y)
    return float(y), float(width0 - x)


def rotate_base_point(x: float, y: float, base_w: float, base_h: float, rotation: int) -> tuple[float, float]:
    """Rotate a point given in base display coordinates by app-level ``rotation``.

    Base display coordinates already include the page's intrinsic ``/Rotate``;
    this applies only the additional clockwise rotation chosen in PDFHero.
    """
    rot = rotation % 360
    if rot == 0:
        return float(x), float(y)
    if rot == 90:
        return float(base_h - y), float(x)
    if rot == 180:
        return float(base_w - x), float(base_h - y)
    return float(y), float(base_w - x)


def _clamp_rect(rect: RectTuple, width: float, height: float) -> RectTuple:
    x0, y0, x1, y1 = rect
    x0, x1 = sorted((max(0.0, min(width, x0)), max(0.0, min(width, x1))))
    y0, y1 = sorted((max(0.0, min(height, y0)), max(0.0, min(height, y1))))
    return (x0, y0, x1, y1)


def _truncate_snippet(line: str, match_start: int, match_len: int, max_len: int = 92) -> tuple[str, int, int]:
    """Trim a line around a match, returning ``(snippet, start, end)``."""
    if match_start < 0:
        match_start = 0
    if len(line) <= max_len:
        return line, match_start, min(len(line), match_start + match_len)
    start = max(0, match_start - 30)
    if start + max_len > len(line):
        start = max(0, len(line) - max_len)
    end = start + max_len
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(line) else ""
    snippet = f"{prefix}{line[start:end]}{suffix}"
    new_start = match_start - start + len(prefix)
    return snippet, new_start, new_start + match_len


# --------------------------------------------------------------------------- session
class PdfSession:
    """An open PDF document with thread-safe rendering, search and metadata."""

    def __init__(self, path: str | Path, password: Optional[str] = None) -> None:
        self.path = Path(path).expanduser()
        try:
            self.path = self.path.resolve()
        except OSError:
            self.path = self.path.absolute()
        self._lock = threading.RLock()
        self._closed = False
        self._doc: Optional[pymupdf.Document] = None

        if not self.path.exists():
            raise PdfError("The file could not be found. It may have been moved or deleted.")
        if self.path.is_dir():
            raise PdfError("That's a folder, not a PDF file.")

        try:
            doc = pymupdf.open(str(self.path))
        except PermissionError as exc:
            raise PdfError("PDFHero doesn't have permission to read this file.") from exc
        except Exception as exc:  # PyMuPDF raises several exception types
            raise PdfError("This file isn't a valid PDF, or it may be damaged.") from exc

        self._doc = doc
        try:
            self.was_encrypted = bool(doc.is_encrypted)
            if doc.needs_pass:
                if password is None:
                    raise PdfPasswordRequired()
                if not doc.authenticate(password):
                    raise PdfPasswordIncorrect()

            try:
                page_count = int(doc.page_count)
            except Exception as exc:
                raise PdfError("This PDF couldn't be read. It may be damaged.") from exc
            if page_count <= 0:
                raise PdfError("This PDF has no pages to display.")

            self.page_count = page_count
            self.metadata: dict[str, str] = {
                str(k): ("" if v is None else str(v)) for k, v in (doc.metadata or {}).items()
            }
            # After a successful authentication MuPDF clears ``is_encrypted``,
            # so read the encryption description from the metadata instead.
            enc_label = self.metadata.get("encryption") or ""
            if enc_label:
                self.encryption: Optional[str] = enc_label
            elif self.was_encrypted:
                self.encryption = "Password protected"
            else:
                self.encryption = None
            self.is_protected = self.encryption is not None
            self.format_version: str = self.metadata.get("format") or "PDF"

            sizes: list[PageSize] = []
            for index in range(page_count):
                page = doc.load_page(index)
                rect = page.rect
                rot = int(page.rotation) % 360
                if rot % 180 == 90:
                    width0, height0 = float(rect.height), float(rect.width)
                else:
                    width0, height0 = float(rect.width), float(rect.height)
                if width0 <= 0 or height0 <= 0:
                    width0, height0 = 612.0, 792.0
                sizes.append(PageSize(width0=width0, height0=height0, rotation=rot))
            self._sizes: tuple[PageSize, ...] = tuple(sizes)
            self.toc: tuple[OutlineItem, ...] = self._read_toc()
            try:
                self.file_size = int(self.path.stat().st_size)
            except OSError:
                self.file_size = 0
        except BaseException:
            self._closed = True
            try:
                doc.close()
            except Exception:
                pass
            self._doc = None
            raise

    # ------------------------------------------------------------------ basics
    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def sizes(self) -> tuple[PageSize, ...]:
        return self._sizes

    def display_sizes(self, rotation: int = 0) -> list[tuple[float, float]]:
        """Displayed ``(width, height)`` of every page for ``rotation``."""
        return [display_size(size, rotation) for size in self._sizes]

    def display_size(self, index: int, rotation: int = 0) -> tuple[float, float]:
        return display_size(self._sizes[index], rotation)

    def close(self) -> None:
        """Close the underlying file, waiting for any in-flight operation."""
        with self._lock:
            if self._closed:
                return
            self._closed = True
            doc, self._doc = self._doc, None
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass

    def __enter__(self) -> "PdfSession":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # ------------------------------------------------------------------ internals
    def _read_toc(self) -> tuple[OutlineItem, ...]:
        assert self._doc is not None
        items: list[OutlineItem] = []
        try:
            raw = self._doc.get_toc(simple=False)
        except Exception:
            try:
                raw = [[lvl, title, page, None] for lvl, title, page in self._doc.get_toc(simple=True)]
            except Exception:
                return ()
        for entry in raw:
            try:
                level = int(entry[0])
                title = squash_whitespace(str(entry[1]))
                page_no = int(entry[2])
                dest = entry[3] if len(entry) > 3 else None
            except Exception:
                continue
            if not title:
                continue
            page = page_no - 1 if 1 <= page_no <= self.page_count else -1
            target_x = 0.0
            target_y = 0.0
            if page >= 0 and isinstance(dest, dict):
                to = dest.get("to")
                if to is not None:
                    try:
                        target_x, target_y = float(to.x), float(to.y)
                    except Exception:
                        target_x, target_y = 0.0, 0.0
            items.append(
                OutlineItem(
                    level=max(1, min(level, 12)),
                    title=title,
                    page=page,
                    target_y=target_y,
                    target_x=target_x,
                )
            )
        return tuple(items)

    def _page(self, index: int, rotation: int) -> pymupdf.Page:
        """Load page ``index`` with its effective rotation applied in memory."""
        assert self._doc is not None
        base = self._sizes[index]
        page = self._doc.load_page(index)
        effective = (base.rotation + rotation) % 360
        if int(page.rotation) % 360 != effective:
            page.set_rotation(effective)
        return page

    def _display_rect(self, index: int, rect: RectTuple, rotation: int) -> RectTuple:
        base = self._sizes[index]
        effective = (base.rotation + rotation) % 360
        width, height = display_size(base, rotation)
        mapped = rotate_rect(rect, base.width0, base.height0, effective)
        return _clamp_rect(mapped, width, height)

    # ------------------------------------------------------------------ metadata helpers
    def destination_y(self, page_index: int, target_x: float, target_y: float, rotation: int) -> float:
        """Convert a link/outline destination into displayed page points.

        Returns ``0.0`` (top of page) when the destination is unknown or
        effectively at the page's top edge.
        """
        if page_index < 0 or page_index >= self.page_count or (target_x <= 0 and target_y <= 0):
            return 0.0
        base = self._sizes[page_index]
        base_w, base_h = display_size(base, 0)  # dims after intrinsic rotation only
        _, y = rotate_base_point(target_x, target_y, base_w, base_h, rotation)
        disp_h = display_size(base, rotation)[1]
        if y <= 2.0 or y >= disp_h - 2.0:
            return 0.0
        return float(y)

    def outline_target_y(self, item: OutlineItem, rotation: int) -> float:
        """Display-space destination offset (PDF points) for an outline entry."""
        return self.destination_y(item.page, item.target_x, item.target_y, rotation)

    # ------------------------------------------------------------------ text & links
    def page_text(self, index: int, rotation: int = 0) -> str:
        """Extract the plain text of one page."""
        with self._lock:
            if self._closed or not (0 <= index < self.page_count):
                return ""
            try:
                return self._page(index, rotation).get_text("text") or ""
            except Exception:
                logger.warning("Text extraction failed for page %s", index, exc_info=True)
                return ""

    def links(self, index: int, rotation: int = 0) -> tuple[PageLink, ...]:
        """Interactive links on page ``index`` in display coordinates."""
        with self._lock:
            if self._closed or not (0 <= index < self.page_count):
                return ()
            try:
                page = self._page(index, rotation)
                raw_links = page.get_links()
            except Exception:
                return ()
            out: list[PageLink] = []
            for link in raw_links:
                try:
                    kind = link.get("kind")
                    source = link.get("from")
                    if source is None:
                        continue
                    rect = self._display_rect(index, (source.x0, source.y0, source.x1, source.y1), rotation)
                    if rect[2] - rect[0] < 1 or rect[3] - rect[1] < 1:
                        continue
                    if kind == pymupdf.LINK_GOTO:
                        target = int(link.get("page", -1))
                        if not (0 <= target < self.page_count):
                            continue
                        target_x = target_y = 0.0
                        to = link.get("to")
                        if to is not None:
                            try:
                                target_x, target_y = float(to.x), float(to.y)
                            except Exception:
                                target_x = target_y = 0.0
                        out.append(
                            PageLink(
                                kind="goto",
                                rect=rect,
                                page=target,
                                target_x=target_x,
                                target_y=target_y,
                            )
                        )
                    elif kind == pymupdf.LINK_URI:
                        uri = str(link.get("uri") or "").strip()
                        if uri:
                            out.append(PageLink(kind="uri", rect=rect, uri=uri))
                except Exception:
                    continue
            return tuple(out)

    # ------------------------------------------------------------------ search
    def search(
        self,
        query: str,
        rotation: int = 0,
        match_case: bool = False,
        cancelled: Optional[Callable[[], bool]] = None,
    ) -> list[SearchHit]:
        """Find ``query`` across every page.

        ``cancelled`` is polled between pages; when it returns ``True`` the
        partial result is returned (callers discard it via their own token).
        """
        needle = squash_whitespace(query)
        if not needle:
            return []
        hits: list[SearchHit] = []
        with self._lock:
            if self._closed:
                return []
            for index in range(self.page_count):
                if cancelled is not None and cancelled():
                    return hits
                try:
                    page = self._page(index, rotation)
                    # Build the text page once, then reuse it for searching and
                    # word extraction.  (Per-hit text extraction with
                    # get_textbox is orders of magnitude slower.)
                    textpage = page.get_textpage()
                    raw = page.search_for(needle, textpage=textpage)
                except Exception:
                    continue
                if not raw:
                    continue
                try:
                    words = textpage.extractWORDS()
                except Exception:
                    words = []
                lines = self._group_words_into_lines(words)
                for rect in raw:
                    if cancelled is not None and cancelled():
                        return hits
                    disp = self._display_rect(index, (rect.x0, rect.y0, rect.x1, rect.y1), rotation)
                    if disp[2] - disp[0] < 0.5 or disp[3] - disp[1] < 0.5:
                        continue
                    line_text, char_start = self._line_for_rect(rect, lines)
                    if not line_text:
                        if match_case:
                            continue
                        hits.append(SearchHit(page=index, rects=(disp,), snippet=needle))
                        continue
                    matched = line_text[char_start : char_start + len(needle)]
                    if matched.casefold() != needle.casefold():
                        pos = line_text.casefold().find(needle.casefold())
                        if pos < 0:
                            if match_case:
                                # This hit (e.g. "Hero" for needle "HERO")
                                # is not the exact-case needle.
                                continue
                            pos = 0
                        char_start = pos
                        matched = line_text[char_start : char_start + len(needle)]
                    if match_case and matched != needle:
                        continue
                    snippet, m_start, m_end = _truncate_snippet(line_text, char_start, len(needle))
                    hits.append(
                        SearchHit(
                            page=index,
                            rects=(disp,),
                            snippet=snippet,
                            match_start=m_start,
                            match_end=m_end,
                        )
                    )
        return hits

    @staticmethod
    def _group_words_into_lines(
        words: Sequence[tuple],
    ) -> dict[tuple[int, int], tuple[str, list[tuple[RectTuple, int]]]]:
        """Group MuPDF word tuples into text lines with per-word offsets.

        Returns a mapping ``(block_no, line_no) -> (line_text, [(bbox, char_offset), ...])``.
        """
        grouped: dict[tuple[int, int], list[tuple[float, int, tuple]]] = {}
        for word in words:
            try:
                x0, y0, x1, y1, text, block_no, line_no, word_no = (
                    word[0], word[1], word[2], word[3], word[4], word[5], word[6], word[7]
                )
            except Exception:
                continue
            text = str(text).strip()
            if not text:
                continue
            key = (int(block_no), int(line_no))
            grouped.setdefault(key, []).append((float(word_no), int(x0), (float(x0), float(y0), float(x1), float(y1), text)))
        result: dict[tuple[int, int], tuple[str, list[tuple[RectTuple, int]]]] = {}
        for key, entries in grouped.items():
            entries.sort(key=lambda item: (item[0], item[1]))
            parts: list[str] = []
            offsets: list[tuple[RectTuple, int]] = []
            cursor = 0
            for _, _, (x0, y0, x1, y1, text) in entries:
                if parts:
                    cursor += 1  # single space separator
                offsets.append(((x0, y0, x1, y1), cursor))
                parts.append(text)
                cursor += len(text)
            result[key] = (" ".join(parts), offsets)
        return result

    @staticmethod
    def _line_for_rect(
        rect: pymupdf.Rect,
        lines: dict[tuple[int, int], tuple[str, list[tuple[RectTuple, int]]]],
    ) -> tuple[str, int]:
        """Find the text line and starting character of the match at ``rect``."""
        best_key: Optional[tuple[int, int]] = None
        best_start = 0
        best_overlap = 0.0
        for key, (text, offsets) in lines.items():
            for (x0, y0, x1, y1), char_start in offsets:
                ix0, iy0 = max(rect.x0, x0), max(rect.y0, y0)
                ix1, iy1 = min(rect.x1, x1), min(rect.y1, y1)
                if ix1 <= ix0 or iy1 <= iy0:
                    continue
                overlap = (ix1 - ix0) * (iy1 - iy0)
                # Prefer the first word of the match: the left-most, then top-most.
                score = overlap + (1e6 if (abs(x0 - rect.x0) < 2.0) else 0.0)
                if score > best_overlap:
                    best_overlap = score
                    best_key = key
                    best_start = char_start
        if best_key is None:
            return "", 0
        return lines[best_key][0], best_start

    # ------------------------------------------------------------------ rendering
    def render_page(
        self,
        index: int,
        scale: float,
        rotation: int = 0,
        tone: str = "paper",
        highlights: Optional[Sequence[RectTuple]] = None,
        active_highlight: Optional[int] = None,
        quality: int = 4,
    ) -> Optional[bytes]:
        """Rasterise page ``index`` and return PNG bytes.

        Args:
            index: 0-based page index.
            scale: Image pixels per PDF point.
            rotation: App-level clockwise rotation in degrees.
            tone: ``"paper"``, ``"sepia"`` or ``"night"``.
            highlights: Display-space rectangles (PDF points) to overlay.
            active_highlight: Index into ``highlights`` drawn as the current match.
            quality: PNG compression level (lower is faster and larger).

        Returns:
            PNG bytes, or ``None`` if the session was closed or rendering failed.
        """
        with self._lock:
            if self._closed or self._doc is None or not (0 <= index < self.page_count):
                return None
            scale = max(0.02, float(scale))
            try:
                page = self._page(index, rotation)
                width_pt, height_pt = display_size(self._sizes[index], rotation)
                # Hard safety cap on bitmap size.
                pixels = width_pt * scale * height_pt * scale
                if pixels > 40_000_000:
                    scale *= math.sqrt(40_000_000 / pixels)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                if pix.width <= 0 or pix.height <= 0:
                    return None
                if tone == "paper" and not highlights:
                    return pix.tobytes("png")
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                if tone == "sepia":
                    gray = img.convert("L")
                    img = ImageOps.colorize(
                        gray, black=(41, 29, 15), white=(252, 243, 224), mid=(180, 140, 95)
                    )
                elif tone == "night":
                    img = ImageOps.invert(img)
                    img = ImageEnhance.Brightness(img).enhance(0.92)
                if highlights:
                    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
                    draw = ImageDraw.Draw(overlay)
                    radius = max(2, int(round(2.5 * scale)))
                    for pos, (x0, y0, x1, y1) in enumerate(highlights):
                        box = [x0 * scale, y0 * scale, x1 * scale, y1 * scale]
                        if active_highlight is not None and pos == active_highlight:
                            draw.rounded_rectangle(
                                box,
                                radius=radius,
                                fill=(255, 122, 26, 150),
                                outline=(234, 88, 12, 235),
                                width=max(1, int(round(1.4 * scale))),
                            )
                        else:
                            draw.rounded_rectangle(box, radius=radius, fill=(255, 214, 64, 108))
                    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
                buffer = io.BytesIO()
                img.save(buffer, format="PNG", compress_level=max(0, min(9, quality)))
                return buffer.getvalue()
            except Exception:
                logger.warning("Render failed for page %s", index, exc_info=True)
                return None

    def render_thumbnail(
        self,
        index: int,
        scale: float,
        rotation: int = 0,
        tone: str = "paper",
    ) -> Optional[bytes]:
        """Rasterise a small thumbnail for page ``index``."""
        return self.render_page(index, scale, rotation=rotation, tone=tone, quality=6)
