"""Small, dependency-free formatting helpers shared by the UI and tests."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

_MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

_PDF_DATE_RE = re.compile(
    r"^(?:D:)?(?P<y>\d{4})(?P<mo>\d{2})?(?P<d>\d{2})?(?P<h>\d{2})?(?P<mi>\d{2})?(?P<s>\d{2})?"
)


def human_size(num_bytes: Optional[float]) -> str:
    """Format a byte count using binary units (e.g. ``4.9 MB``)."""
    if num_bytes is None:
        return "—"
    size = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            if unit == "B":
                return f"{int(size)} B"
            if size >= 100:
                return f"{size:.0f} {unit}"
            return f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


def format_zoom(zoom: float) -> str:
    """Format a zoom factor as a whole percentage, e.g. ``1.174 -> '117%'``."""
    return f"{round(zoom * 100)}%"


def format_points(value: float) -> str:
    """Format a PDF point measurement without noisy trailing zeros.

    Values within 0.35 pt of a whole number are shown as integers so common
    sizes read naturally (``841.89 -> 842``, ``498.96 -> 499``).
    """
    value = float(value)
    nearest = round(value)
    if abs(value - nearest) <= 0.35:
        return str(int(nearest))
    return f"{value:.1f}"


def page_dims_text(width_pt: float, height_pt: float) -> str:
    """Describe a page size, e.g. ``595 × 842 pt``."""
    return f"{format_points(width_pt)} × {format_points(height_pt)} pt"


def truncate_middle(text: str, max_len: int = 48) -> str:
    """Shorten ``text`` in the middle with an ellipsis so both ends stay visible."""
    if max_len < 3:
        return text[:max_len]
    if len(text) <= max_len:
        return text
    keep = max_len - 1
    head = (keep + 1) // 2
    tail = keep - head
    return f"{text[:head]}…{text[-tail:]}" if tail else f"{text[:head]}…"


def display_title(title: str, filename: str) -> str:
    """Pick a human-friendly document title (metadata title, else file stem)."""
    cleaned = " ".join((title or "").split())
    if cleaned and cleaned.lower() not in {"untitled", "untitled document"}:
        return cleaned
    return Path(filename).stem or filename


def parse_pdf_date(value: Optional[str]) -> Optional[datetime]:
    """Parse a PDF date string such as ``D:20261209122156+00'00'``."""
    if not value:
        return None
    match = _PDF_DATE_RE.match(value.strip())
    if not match:
        return None
    parts = match.groupdict()
    try:
        return datetime(
            int(parts["y"]),
            int(parts["mo"] or 1),
            int(parts["d"] or 1),
            int(parts["h"] or 0),
            int(parts["mi"] or 0),
            int(parts["s"] or 0),
        )
    except ValueError:
        return None


def format_pdf_date(value: Optional[str]) -> str:
    """Render a PDF date as ``Dec 9, 2026, 12:21`` (or ``—`` when unknown)."""
    dt = parse_pdf_date(value)
    if dt is None:
        return "—"
    return f"{_MONTHS[dt.month - 1]} {dt.day}, {dt.year}, {dt.hour:02d}:{dt.minute:02d}"


def _parse_iso(value: object) -> Optional[datetime]:
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    if not isinstance(value, str) or not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def relative_time(value: object, now: Optional[datetime] = None) -> str:
    """Format a past timestamp (ISO string, epoch or datetime) relative to ``now``."""
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    else:
        dt = _parse_iso(value)
    if dt is None:
        return ""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    seconds = max(0, int((now - dt).total_seconds()))
    if seconds < 60:
        return "Just now"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} min ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    if days == 1:
        return "Yesterday"
    if days < 7:
        return f"{days} days ago"
    return f"{_MONTHS[dt.month - 1]} {dt.day}, {dt.year}"


def squash_whitespace(text: str) -> str:
    """Collapse all runs of whitespace to single spaces and strip the ends."""
    return " ".join(text.split())
