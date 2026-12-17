"""Tests for the PyMuPDF document session."""

from __future__ import annotations

import io
import threading
from pathlib import Path

import pytest
from PIL import Image

from pdfhero.core.document import (
    PdfError,
    PdfPasswordIncorrect,
    PdfPasswordRequired,
    PdfSession,
    display_size,
    rotate_base_point,
    rotate_rect,
)


def _image(png: bytes) -> Image.Image:
    return Image.open(io.BytesIO(png)).convert("RGB")


def test_open_metadata_and_sizes(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        assert s.page_count == 3
        assert s.metadata["title"] == "PDFHero Test Document"
        assert s.metadata["author"] == "PDFHero QA"
        assert s.format_version.startswith("PDF")
        assert s.encryption is None and not s.is_protected
        assert s.file_size > 0
        # Page 2 is 842x595 with /Rotate 90 -> displayed as portrait 595x842
        assert s.sizes[2].rotation == 90
        assert s.display_sizes(0) == [(595.0, 842.0), (595.0, 842.0), (595.0, 842.0)]
        # App rotation 90 turns every page landscape
        assert s.display_sizes(90) == [(842.0, 595.0), (842.0, 595.0), (842.0, 595.0)]
        assert s.display_size(0, 180) == (595.0, 842.0)
        assert s.display_size(2, 270) == (842.0, 595.0)


def test_outline(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        assert [i.title for i in s.toc] == ["Chapter 1", "Section 1.1", "Chapter 2", "Landscape"]
        assert [i.level for i in s.toc] == [1, 2, 1, 1]
        assert [i.page for i in s.toc] == [0, 0, 1, 2]
        # Destinations survive rotation mapping and stay inside the page
        for rot in (0, 90, 180, 270):
            for item in s.toc:
                y = s.outline_target_y(item, rot)
                disp_h = s.display_size(item.page, rot)[1]
                assert 0.0 <= y < disp_h


def test_search_case_insensitive_and_snippets(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        hits = s.search("hero")
        assert len(hits) == 6
        assert [h.page for h in hits] == [0, 0, 0, 0, 1, 2]
        matched = [h.snippet[h.match_start : h.match_end] for h in hits]
        assert matched == ["Hero", "Hero", "hero", "HERO", "hero", "HERO"]
        assert hits[1].snippet == "Second line with the word Hero and hero and HERO."
        assert hits[2].match_start == 35
        assert hits[3].match_start == 44


def test_search_match_case(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        lower = s.search("hero", match_case=True)
        # "PDFHero" and "HERO" are skipped; "hero" and "heroism" match.
        assert [h.page for h in lower] == [0, 1]
        assert [h.snippet[h.match_start : h.match_end] for h in lower] == ["hero", "hero"]
        upper = s.search("HERO", match_case=True)
        assert [h.page for h in upper] == [0, 2]
        assert [h.snippet[h.match_start : h.match_end] for h in upper] == ["HERO", "HERO"]
        assert len(s.search("quick brown fox", match_case=True)) == 2
        assert s.search("HERO", match_case=True)[-1].page == 2


def test_search_phrase_and_empty(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        hits = s.search("  quick   brown fox ")
        assert [h.page for h in hits] == [0, 1]
        assert all(h.snippet[h.match_start : h.match_end] == "quick brown fox" for h in hits)
        assert s.search("") == []
        assert s.search("   ") == []
        assert s.search("zzzz-not-present") == []


def test_search_rotation_maps_rects(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        hits0 = s.search("LANDSCAPE", rotation=0)
        assert [h.page for h in hits0] == [1, 2]
        hits90 = s.search("LANDSCAPE", rotation=90)
        assert [h.page for h in hits90] == [1, 2]
        # Page 1 is portrait; after a 90 degree app rotation its displayed size is 842x595
        x0, y0, x1, y1 = hits90[0].rects[0]
        assert 0 <= x0 < x1 <= 842.0
        assert 0 <= y0 < y1 <= 595.0
        # Page 2's displayed size is also 842x595 after rotating the landscape page
        x0, y0, x1, y1 = hits90[1].rects[0]
        assert 0 <= x0 < x1 <= 842.0
        assert 0 <= y0 < y1 <= 595.0
        # Snippets still resolve text correctly under rotation
        assert hits90[1].snippet[hits90[1].match_start : hits90[1].match_end] == "Landscape"
        # 270 degrees flips the rects back to the opposite corner
        hits270 = s.search("LANDSCAPE", rotation=270)
        assert hits270[0].rects[0][0] == pytest.approx(842.0 - hits90[0].rects[0][2])


def test_search_cancellation(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        calls = {"n": 0}

        def cancelled() -> bool:
            calls["n"] += 1
            return calls["n"] > 2

        hits = s.search("hero", cancelled=cancelled)
        assert len(hits) <= 6


def test_links_and_rotation(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        links = s.links(0)
        assert [link.kind for link in links] == ["goto", "uri"]
        goto, uri = links
        assert goto.page == 1 and goto.target_y == 0.0
        assert goto.rect == pytest.approx((72.0, 156.0, 240.0, 174.0))
        assert uri.uri == "https://flet.dev"
        assert uri.rect == pytest.approx((72.0, 180.0, 300.0, 200.0))
        # Rotated 90 degrees clockwise: rect (x0,y0,x1,y1) -> (H-y1, x0, H-y0, x1)
        rotated = s.links(0, rotation=90)
        x0, y0, x1, y1 = rotated[0].rect
        assert (x0, y0, x1, y1) == pytest.approx((842 - 174.0, 72.0, 842 - 156.0, 240.0))
        assert s.links(1) == ()
        assert s.links(99) == ()


def test_page_text(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        text = s.page_text(0)
        assert "PDFHero Test Document" in text
        assert "hero" in text.lower()
        assert s.page_text(2).strip().startswith("Page Three Landscape")
        assert s.page_text(-1) == "" and s.page_text(10) == ""


def test_render_page_basic(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        png = s.render_page(0, 1.0)
        assert png is not None and png[:8] == b"\x89PNG\r\n\x1a\n"
        img = _image(png)
        assert img.size == (595, 842)
        png2 = s.render_page(0, 1.5)
        assert _image(png2).size == (893, 1263)  # PyMuPDF rounds 892.5 up


def test_render_page_rotation_swaps_dimensions(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        assert _image(s.render_page(0, 1.0, rotation=90)).size == (842, 595)
        assert _image(s.render_page(0, 1.0, rotation=180)).size == (595, 842)
        assert _image(s.render_page(0, 1.0, rotation=270)).size == (842, 595)
        assert _image(s.render_page(2, 1.0, rotation=90)).size == (842, 595)


def test_render_tones_and_highlights(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        paper = _image(s.render_page(0, 1.0, tone="paper"))
        sepia = _image(s.render_page(0, 1.0, tone="sepia"))
        night = _image(s.render_page(0, 1.0, tone="night"))
        # Paper background pixel is near white; sepia warm; night dark
        assert paper.getpixel((10, 700)) == (255, 255, 255)
        r, g, b = sepia.getpixel((10, 700))
        assert r > g > b and r < 255
        r, g, b = night.getpixel((10, 700))
        assert r < 40 and g < 40 and b < 40
        # Night is an inversion of paper
        assert abs(night.getpixel((10, 700))[0] - (255 - paper.getpixel((10, 700))[0])) < 30

        hits = s.search("hero")
        rects = [h.rects[0] for h in hits if h.page == 0]
        plain = _image(s.render_page(0, 1.0))
        marked = _image(s.render_page(0, 1.0, highlights=rects, active_highlight=1))
        assert plain.tobytes() != marked.tobytes()
        # A pixel inside the active highlight should turn orange-ish.
        ax0, ay0, ax1, ay1 = rects[1]
        px = marked.getpixel((int((ax0 + ax1) / 2), int(ay0 + 3)))
        assert px[0] > px[2] + 40
        # Highlights change the active rendering too
        other_active = _image(s.render_page(0, 1.0, highlights=rects, active_highlight=0))
        assert marked.tobytes() != other_active.tobytes()
        # Rotated highlight render still produces a valid image of rotated size
        rot_png = s.render_page(0, 1.0, rotation=90, highlights=[(10, 10, 100, 50)], active_highlight=0)
        assert _image(rot_png).size == (842, 595)


def test_thumbnail_render(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        png = s.render_thumbnail(0, 0.25)
        img = _image(png)
        assert img.size[0] <= 200 and img.size[1] <= 300


def test_render_failures_return_none(rich_pdf: Path):
    s = PdfSession(rich_pdf)
    assert s.render_page(99, 1.0) is None
    assert s.render_page(-1, 1.0) is None
    s.close()
    assert s.render_page(0, 1.0) is None
    assert s.search("hero") == []
    assert s.links(0) == ()
    assert s.page_text(0) == ""
    s.close()  # idempotent


def test_concurrent_render_and_search(rich_pdf: Path):
    with PdfSession(rich_pdf) as s:
        errors: list[Exception] = []
        results: list[bytes | None] = []

        def worker(page_index: int) -> None:
            try:
                for rot in (0, 90, 180, 270):
                    results.append(s.render_page(page_index, 0.5, rotation=rot))
                    s.search("hero", rotation=rot)
            except Exception as exc:  # pragma: no cover
                errors.append(exc)

        threads = [threading.Thread(target=worker, args=(i % 3,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors
        assert len(results) == 24
        assert all(r is not None for r in results)


def test_encrypted_document_requires_and_accepts_password(locked_pdf: Path):
    with pytest.raises(PdfPasswordRequired):
        PdfSession(locked_pdf)
    with pytest.raises(PdfPasswordIncorrect):
        PdfSession(locked_pdf, "wrong")
    with PdfSession(locked_pdf, "hero123") as s:
        assert s.page_count == 1
        assert s.is_protected and s.encryption and "AES" in s.encryption.upper()
        assert "Secret hero content" in s.page_text(0)
        assert len(s.search("secret")) == 1


def test_owner_password_only_document(owner_locked_pdf: Path):
    with PdfSession(owner_locked_pdf) as s:
        assert s.page_count == 1
        assert s.is_protected
        assert "Owner locked only" in s.page_text(0)


def test_invalid_missing_and_empty_files(tmp_path: Path):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"this is definitely not a pdf")
    with pytest.raises(PdfError) as err:
        PdfSession(bad)
    assert "valid PDF" in err.value.message

    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    with pytest.raises(PdfError):
        PdfSession(empty)

    with pytest.raises(PdfError) as err2:
        PdfSession(tmp_path / "missing.pdf")
    assert "could not be found" in err2.value.message

    folder = tmp_path / "folder.pdf"
    folder.mkdir()
    with pytest.raises(PdfError):
        PdfSession(folder)


def test_geometry_helpers():
    assert rotate_rect((10, 20, 30, 40), 100, 200, 0) == (10, 20, 30, 40)
    assert rotate_rect((10, 20, 30, 40), 100, 200, 90) == (160, 10, 180, 30)
    assert rotate_rect((10, 20, 30, 40), 100, 200, 180) == (70, 160, 90, 180)
    assert rotate_rect((10, 20, 30, 40), 100, 200, 270) == (20, 70, 40, 90)
    assert rotate_base_point(10, 20, 100, 200, 0) == (10, 20)
    assert rotate_base_point(10, 20, 100, 200, 90) == (180, 10)
    assert rotate_base_point(10, 20, 100, 200, 180) == (90, 180)
    assert rotate_base_point(10, 20, 100, 200, 270) == (20, 90)
    # display_size on a PageSize-like object
    class _S:
        width0, height0, rotation = 842.0, 595.0, 90

    assert display_size(_S, 0) == (595.0, 842.0)
    assert display_size(_S, 90) == (842.0, 595.0)
