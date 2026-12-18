"""Unit tests for multi-document tab helpers (no GUI required)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from pdfhero.ui.tabs import TAB_LABEL_MAX, TabState, tab_labels, tab_pill_width


def _tab(title: str, filename: str) -> TabState:
    return TabState(
        session=SimpleNamespace(path=Path("/docs") / filename),  # type: ignore[arg-type]
        doc_token=1,
        title=title,
        filename=filename,
        file_size_text="1.0 KB",
    )


def test_tab_state_defaults():
    tab = _tab("Title", "file.pdf")
    assert tab.rotation == 0
    assert tab.zoom_mode == "fit_width" and tab.zoom == 1.0
    assert tab.current_page == 0 and tab.scroll_y == 0.0 and tab.scroll_x == 0.0
    assert tab.search.hits == [] and tab.search.query == ""
    assert tab.search_pages == {} and tab.links_cache == {} and tab.text_cache == {}
    assert tab.bookmark_text == {}
    assert tab.path == Path("/docs/file.pdf")
    # Each tab owns independent state objects
    other = _tab("Other", "other.pdf")
    tab.search.query = "hero"
    tab.search_pages[0] = []
    assert other.search.query == "" and other.search_pages == {}


def test_tab_labels_prefers_unique_titles():
    tabs = [
        _tab("PDFHero Field Guide", "PDFHero-Sample.pdf"),
        _tab("Quarterly Report", "report.pdf"),
        _tab("", "notes.pdf"),  # no metadata title -> filename
    ]
    assert tab_labels(tabs) == ["PDFHero Field Guide", "Quarterly Report", "notes.pdf"]


def test_tab_labels_disambiguates_duplicate_titles_with_filenames():
    tabs = [
        _tab("PDFHero Test Document", "Report-Q1-2026.pdf"),
        _tab("PDFHero Test Document", "Report-Q2-2026.pdf"),
        _tab("Unique Title", "unique.pdf"),
        _tab("PDFHero Test Document", "Report-Q3-2026.pdf"),
    ]
    labels = tab_labels(tabs)
    assert labels == ["Report-Q1-2026", "Report-Q2-2026", "Unique Title", "Report-Q3-2026"]


def test_tab_labels_truncates_long_labels():
    long_title = "A Very Long Document Title That Will Definitely Not Fit On A Tab Pill"
    labels = tab_labels([_tab(long_title, "long.pdf"), _tab("Short", "short.pdf")])
    assert len(labels[0]) == TAB_LABEL_MAX
    assert "…" in labels[0]
    assert labels[1] == "Short"
    # Duplicate long titles fall back to (possibly truncated) file stems too
    dup = tab_labels([_tab(long_title, "a-really-long-file-name-for-testing.pdf"), _tab(long_title, "b.pdf")])
    assert dup[1] == "b"
    assert len(dup[0]) == TAB_LABEL_MAX and "…" in dup[0]
    assert dup[0].startswith("a-really-lo") and dup[0].endswith("r-testing")


def test_tab_pill_width_grows_with_label_length():
    assert tab_pill_width("A") < tab_pill_width("A longer tab label")
    assert tab_pill_width("Report-Q1") > 60
