"""Shared pytest fixtures: programmatically generated PDFs (no binary blobs)."""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _build_rich_pdf(path: Path) -> None:
    doc = pymupdf.open()
    doc.new_page(width=595, height=842)  # p0
    doc.new_page(width=595, height=842)  # p1
    doc.new_page(width=842, height=595)  # p2 (landscape, rotated 90 -> portrait display)
    p0, p1, p2 = doc[0], doc[1], doc[2]

    p0.insert_text((72, 90), "PDFHero Test Document", fontsize=24, fontname="hebo")
    p0.insert_text((72, 130), "The quick brown fox jumps over the lazy dog. PDF viewer test.", fontsize=12)
    p0.insert_text((72, 150), "Second line with the word Hero and hero and HERO.", fontsize=12)
    p0.insert_text((72, 170), "Link to page 2: click here", fontsize=12)
    p0.insert_link(
        {
            "kind": pymupdf.LINK_GOTO,
            "from": pymupdf.Rect(72, 156, 240, 174),
            "page": 1,
            "to": pymupdf.Point(0, 0),
        }
    )
    p0.insert_link(
        {"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 180, 300, 200), "uri": "https://flet.dev"}
    )
    p1.insert_text((72, 90), "Page Two - landscape next", fontsize=20)
    p1.insert_text((72, 120), "More text about heroism and the quick brown fox.", fontsize=12)
    p2.insert_text((72, 90), "Page Three Landscape", fontsize=20)
    p2.insert_text((72, 120), "Rotated content check: HERO", fontsize=12)
    p2.set_rotation(90)

    doc.set_toc([[1, "Chapter 1", 1], [2, "Section 1.1", 1], [1, "Chapter 2", 2], [1, "Landscape", 3]])
    doc.set_metadata(
        {
            "title": "PDFHero Test Document",
            "author": "PDFHero QA",
            "subject": "Test suite",
            "keywords": "pdf, test",
            "creator": "PyMuPDF",
            "producer": "PyMuPDF",
        }
    )
    doc.save(str(path))
    doc.close()


@pytest.fixture
def rich_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "rich.pdf"
    _build_rich_pdf(path)
    return path


@pytest.fixture
def locked_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "locked.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Secret hero content", fontsize=14)
    doc.save(
        str(path),
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="hero123",
        owner_pw="owner-secret",
        permissions=pymupdf.PDF_PERM_PRINT,
    )
    doc.close()
    return path


@pytest.fixture
def owner_locked_pdf(tmp_path: Path) -> Path:
    path = tmp_path / "owner_locked.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Owner locked only", fontsize=14)
    doc.save(
        str(path),
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner-secret",
        user_pw="",
        permissions=pymupdf.PDF_PERM_PRINT,
    )
    doc.close()
    return path
