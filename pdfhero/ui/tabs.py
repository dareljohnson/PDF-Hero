"""Per-document state for PDFHero's multi-document tabs."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

from ..core.document import PageLink, PdfSession, SearchHit
from ..core.formatting import truncate_middle
from ..core.layout import DocLayout
from .sidebar import SearchState

#: Longest label shown on a tab pill before it is shortened with an ellipsis.
TAB_LABEL_MAX = 26


@dataclass
class TabState:
    """Everything that belongs to one open PDF.

    The controller keeps one :class:`TabState` per tab and exposes its fields
    as properties of the active tab, so all document operations automatically
    act on whichever tab is in front.  Switching tabs therefore costs nothing
    more than swapping ``active`` and rebuilding the view around the saved
    scroll position.
    """

    session: PdfSession
    doc_token: int
    title: str
    filename: str
    file_size_text: str
    layout: Optional[DocLayout] = None
    rotation: int = 0
    zoom_mode: str = "fit_width"
    zoom: float = 1.0
    current_page: int = 0
    scroll_y: float = 0.0
    scroll_x: float = 0.0
    search: SearchState = field(default_factory=SearchState)
    search_pages: dict[int, list[tuple[int, SearchHit]]] = field(default_factory=dict)
    links_cache: dict[int, tuple[PageLink, ...]] = field(default_factory=dict)
    text_cache: dict[int, str] = field(default_factory=dict)
    bookmark_text: dict[int, str] = field(default_factory=dict)

    @property
    def path(self) -> Path:
        return self.session.path


def tab_labels(tabs: Sequence[TabState]) -> list[str]:
    """Short labels for the tab strip.

    A document's metadata title is used when it is unique among the open tabs;
    when several tabs share a title (or have none), the file name is shown
    instead so every tab stays distinguishable.
    """
    titles = [(tab.title or tab.filename).strip() or tab.filename for tab in tabs]
    counts = Counter(titles)
    labels: list[str] = []
    for tab, title in zip(tabs, titles):
        if counts[title] == 1:
            label = title
        else:
            label = Path(tab.filename).stem or tab.filename
        labels.append(truncate_middle(label, TAB_LABEL_MAX))
    return labels


def tab_pill_width(label: str) -> float:
    """Estimated pixel width of a tab pill for ``label`` (used to scroll it into view)."""
    return 62.0 + 7.1 * len(label) + 2.0
