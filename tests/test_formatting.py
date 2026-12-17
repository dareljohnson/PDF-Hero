"""Unit tests for formatting and settings helpers."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pdfhero.core.formatting import (
    display_title,
    format_pdf_date,
    format_zoom,
    human_size,
    page_dims_text,
    parse_pdf_date,
    relative_time,
    squash_whitespace,
    truncate_middle,
)
from pdfhero.core.settings import Settings, normalize_path


def test_human_size():
    assert human_size(None) == "—"
    assert human_size(0) == "0 B"
    assert human_size(1023) == "1023 B"
    assert human_size(1024) == "1.0 KB"
    assert human_size(5 * 1024 * 1024) == "5.0 MB"
    assert human_size(250 * 1024 * 1024) == "250 MB"
    assert human_size(3 * 1024**4) == "3.0 TB"


def test_format_zoom_and_points():
    assert format_zoom(1.174) == "117%"
    assert format_zoom(1.0) == "100%"
    assert format_zoom(0.255) == "26%"
    assert page_dims_text(595.0, 841.89) == "595 × 842 pt"
    assert page_dims_text(498.96, 708.96) == "499 × 709 pt"
    assert page_dims_text(612.5, 792) == "612.5 × 792 pt"
    assert page_dims_text(498.96, 708.96) == "499 × 709 pt"


def test_truncate_middle():
    assert truncate_middle("short.txt", 20) == "short.txt"
    out = truncate_middle("a-very-long-document-name-that-needs-shortening.pdf", 20)
    assert len(out) == 20
    assert out.startswith("a-very-lo")
    assert out.endswith(".pdf")
    assert "…" in out
    assert truncate_middle("abcdef", 2) == "ab"


def test_display_title():
    assert display_title("My Book", "file.pdf") == "My Book"
    assert display_title("  Untitled  ", "report.pdf") == "report"
    assert display_title("Untitled document", "report.pdf") == "report"
    assert display_title("", "notes.final.pdf") == "notes.final"


def test_pdf_date_parsing():
    dt = parse_pdf_date("D:20261209122156+00'00'")
    assert dt == datetime(2026, 12, 9, 12, 21, 56)
    assert format_pdf_date("D:20261209122156+00'00'") == "Dec 9, 2026, 12:21"
    assert format_pdf_date("D:2026") == "Jan 1, 2026, 00:00"
    assert format_pdf_date("garbage") == "—"
    assert format_pdf_date(None) == "—"
    assert parse_pdf_date("D:20261399") is None  # invalid month/day


def test_relative_time():
    now = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)
    assert relative_time((now - timedelta(seconds=20)).isoformat(), now) == "Just now"
    assert relative_time((now - timedelta(minutes=5)).isoformat(), now) == "5 min ago"
    assert relative_time((now - timedelta(hours=1)).isoformat(), now) == "1 hour ago"
    assert relative_time((now - timedelta(hours=7)).isoformat(), now) == "7 hours ago"
    assert relative_time((now - timedelta(days=1)).isoformat(), now) == "Yesterday"
    assert relative_time((now - timedelta(days=4)).isoformat(), now) == "4 days ago"
    assert relative_time((now - timedelta(days=40)).isoformat(), now) == "Nov 6, 2026"
    assert relative_time("", now) == ""
    assert relative_time("not-a-date", now) == ""
    assert relative_time(now.timestamp(), now) == "Just now"


def test_squash_whitespace():
    assert squash_whitespace("  a \n\t b  c ") == "a b c"


def test_settings_round_trip_and_defaults(tmp_path: Path):
    settings_file = tmp_path / "settings.json"
    s = Settings.load(settings_file)
    assert s.theme == "auto" and s.sidebar_open and s.sidebar_tab == "pages"
    s.theme = "dark"
    s.sidebar_open = False
    s.sidebar_tab = "outline"
    s.tone = "night"
    s.zoom_mode = "custom"
    s.zoom = 1.5
    s.last_dir = str(tmp_path)
    pdf = str(tmp_path / "Book.pdf")
    s.add_recent(pdf, "My Book", 42, 123456, 3)
    s.add_recent(str(tmp_path / "Other.pdf"), "Other", 2, 100)
    s.update_recent_page(pdf, 12)
    s.add_bookmark(pdf, 5, "Chapter five")
    s.add_bookmark(pdf, 2, "Intro")
    s.save()

    loaded = Settings.load(settings_file)
    assert loaded.theme == "dark" and not loaded.sidebar_open
    assert loaded.sidebar_tab == "outline" and loaded.tone == "night"
    assert loaded.zoom_mode == "custom" and loaded.zoom == 1.5
    assert [r["title"] for r in loaded.recents] == ["Other", "My Book"]
    assert loaded.recents[0]["last_page"] == 0
    assert loaded.recents[1]["last_page"] == 12
    assert [b["page"] for b in loaded.bookmarks_for(pdf)] == [2, 5]
    assert loaded.is_bookmarked(pdf, 5)


def test_settings_bookmark_toggle_and_remove(tmp_path: Path):
    s = Settings.load(tmp_path / "s.json")
    pdf = str(tmp_path / "a.pdf")
    assert s.toggle_bookmark(pdf, 0, "Page 1") is True
    assert s.toggle_bookmark(pdf, 0, "Page 1") is False
    assert s.bookmarks_for(pdf) == []
    assert normalize_path(pdf) not in s.bookmarks
    s.add_bookmark(pdf, 1, "One")
    s.remove_bookmark(pdf, 3)  # no-op
    assert len(s.bookmarks_for(pdf)) == 1
    s.clear_recents()
    assert s.recents == []


def test_settings_recents_trim_and_dedupe(tmp_path: Path):
    s = Settings.load(tmp_path / "s.json")
    for i in range(20):
        s.add_recent(str(tmp_path / f"f{i}.pdf"), f"F{i}", i, 10, 0)
    assert len(s.recents) == 12
    assert s.recents[0]["title"] == "F19"
    s.add_recent(str(tmp_path / "f10.pdf"), "F10 renamed", 10, 10, 0)
    assert len(s.recents) == 12
    assert s.recents[0]["title"] == "F10 renamed"
    assert sum(1 for r in s.recents if r["title"].startswith("F10")) == 1
    s.remove_recent(str(tmp_path / "f10.pdf"))
    assert len(s.recents) == 11


def test_settings_tolerates_corrupt_and_invalid_values(tmp_path: Path):
    path = tmp_path / "settings.json"
    path.write_text("{not valid json", encoding="utf-8")
    s = Settings.load(path)
    assert s.theme == "auto" and s.recents == []

    path.write_text(
        json.dumps(
            {
                "theme": "neon",
                "sidebar_tab": "bogus",
                "tone": "plaid",
                "zoom_mode": "warp",
                "zoom": -4,
                "recents": [
                    {"path": "/a.pdf", "pages": "x", "last_page": -3},
                    {"nope": 1},
                    "junk",
                ],
                "bookmarks": {"k": [{"page": "bad"}, {"page": 2, "label": "Two"}, {"page": 2}]},
            }
        ),
        encoding="utf-8",
    )
    s = Settings.load(path)
    assert s.theme == "auto"
    assert s.sidebar_tab == "pages"
    assert s.tone == "paper"
    assert s.zoom_mode == "fit_width"
    assert s.zoom == 1.0  # non-positive zoom falls back to 100%
    assert len(s.recents) == 1 and s.recents[0]["last_page"] == 0
    assert len(s.bookmarks["k"]) == 1 and s.bookmarks["k"][0]["page"] == 2


def test_settings_save_failure_is_silent(tmp_path: Path):
    blocker = tmp_path / "blocker"
    blocker.write_text("file, not a directory", encoding="utf-8")
    s = Settings(blocker / "settings.json")  # parent path is a file
    s.save()  # must not raise
