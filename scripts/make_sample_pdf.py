"""Generate docs/PDFHero-Sample.pdf - a small, licence-free showcase document.

The PDF exercises features that PDFHero supports: headings and body text,
a clickable table of contents and web links, a table, a landscape page with
its own /Rotate, and plenty of searchable words ("hero", "search", "bookmark").

Usage::

    python scripts/make_sample_pdf.py [output.pdf]
"""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "docs" / "PDFHero-Sample.pdf"

W, H = 595, 842
M = 64
INK = (0.07, 0.09, 0.16)
MUTED = (0.38, 0.43, 0.52)
PRIMARY = (0.31, 0.27, 0.90)
ACCENT = (0.55, 0.36, 0.98)
ORANGE = (0.93, 0.35, 0.12)
CARD = (0.95, 0.96, 0.99)
LINE = (0.87, 0.89, 0.94)
WHITE = (1, 1, 1)

BODY_FONT = "helv"
BOLD_FONT = "hebo"
ITALIC_FONT = "heit"
MONO_FONT = "cour"


def text(page: pymupdf.Page, x: float, y: float, value: str, size: float = 11.5, font: str = BODY_FONT,
         color: tuple = INK) -> None:
    page.insert_text((x, y), value, fontsize=size, fontname=font, color=color)


def wrapped(page: pymupdf.Page, rect: tuple, value: str, size: float = 11.5, font: str = BODY_FONT,
            color: tuple = INK, lineheight: float = 1.5, align: int = 0) -> float:
    """Insert wrapped text into ``rect`` and return the y coordinate after the text."""
    rc = pymupdf.Rect(*rect)
    rc.y1 = 5000  # let the textbox grow; we compute the used height below
    spare = page.insert_textbox(rc, value, fontsize=size, fontname=font, color=color, lineheight=lineheight, align=align)
    # inserted height = rect height - spare; recompute with exact box
    total = rc.height - spare
    return rect[1] + total


def chrome(page: pymupdf.Page, doc: pymupdf.Document, number: int, section: str) -> None:
    """Header label and footer shared by content pages."""
    text(page, M, 46, "PDFHERO FIELD GUIDE", 7.5, BOLD_FONT, PRIMARY)
    text(page, W - M - 90, 46, section.upper(), 7.5, BOLD_FONT, MUTED)
    page.draw_line((M, 56), (W - M, 56), color=LINE, width=0.8)
    page.draw_line((M, H - 52), (W - M, H - 52), color=LINE, width=0.8)
    text(page, M, H - 36, "A sample PDF for PDFHero", 8, BODY_FONT, MUTED)
    text(page, W - M - 46, H - 36, f"Page {number}", 8, BOLD_FONT, MUTED)


def heading(page: pymupdf.Page, y: float, kicker: str, title: str) -> float:
    text(page, M, y, kicker.upper(), 8.5, BOLD_FONT, ORANGE)
    text(page, M, y + 34, title, 27, BOLD_FONT, INK)
    return y + 56


def card(page: pymupdf.Page, rect: tuple, fill: tuple = CARD, stroke: tuple | None = None, radius: float = 0.06) -> None:
    page.draw_rect(pymupdf.Rect(*rect), color=stroke, fill=fill, width=0.8, radius=radius)


def new_page(doc: pymupdf.Document, number: int, section: str) -> pymupdf.Page:
    page = doc.new_page(width=W, height=H)
    chrome(page, doc, number, section)
    return page


def build(out_path: Path) -> None:
    doc = pymupdf.open()
    pending_links: list[tuple[int, dict]] = []  # (page index, link dict), inserted once every page exists

    # ---------------------------------------------------------------- cover (1)
    cover = doc.new_page(width=W, height=H)
    cover.draw_rect(pymupdf.Rect(0, 0, W, H), color=None, fill=(0.055, 0.07, 0.14))
    cover.draw_rect(pymupdf.Rect(0, 0, W, 10), color=None, fill=PRIMARY)
    # decorative bolt / page mark
    cover.draw_rect(pymupdf.Rect(M, 86, M + 54, 86 + 54), color=None, fill=PRIMARY, radius=0.22)
    cover.draw_polyline([(M + 31, 96), (M + 17, 116), (M + 27, 116), (M + 22, 132), (M + 39, 108), (M + 29, 108), (M + 35, 96)],
                        color=WHITE, width=1.6, closePath=True, fill=WHITE)
    text(cover, M, 190, "PDFHERO FIELD GUIDE", 10, BOLD_FONT, (0.62, 0.65, 1.0))
    text(cover, M, 258, "Reading PDFs", 44, BOLD_FONT, WHITE)
    text(cover, M, 308, "beautifully.", 44, BOLD_FONT, (0.62, 0.65, 1.0))
    wrapped(cover, (M, 340, W - M - 40, 420),
            "A sample document for exploring PDFHero. Flip through illustrated pages, try the search, "
            "bookmark a page, switch to sepia or night tone, and open the outline to jump around.",
            size=13, color=(0.78, 0.81, 0.90), lineheight=1.55)
    # small stat cards
    for i, (big, small) in enumerate([("10", "pages to explore"), ("3", "reading tones"), ("1", "fast viewer")]):
        x = M + i * 158
        card(cover, (x, 470, x + 146, 556), fill=(0.10, 0.12, 0.22), stroke=(0.20, 0.23, 0.36), radius=0.09)
        text(cover, x + 16, 510, big, 24, BOLD_FONT, WHITE)
        text(cover, x + 16, 534, small, 9.5, BODY_FONT, (0.68, 0.72, 0.84))
    text(cover, M, H - 96, "Jump to the interactive contents on page 2  ->", 11, BOLD_FONT, (0.62, 0.65, 1.0))
    text(cover, M, H - 66, "Published with PDFHero · github.com/dareljohnson/PDF-Hero", 9, BODY_FONT, (0.48, 0.52, 0.66))
    pending_links.append((0, {"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(M, H - 114, 360, H - 86), "page": 1, "to": pymupdf.Point(0, 60)}))
    pending_links.append((0, {"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(M, H - 80, 330, H - 58), "uri": "https://github.com/dareljohnson/PDF-Hero"}))

    # ---------------------------------------------------------------- contents (2)
    p = new_page(doc, 2, "Contents")
    y = heading(p, 100, "What's inside", "Contents")
    toc_entries = [
        ("01", "Why a PDF reader should feel calm", 3),
        ("02", "Setting the page: layout and typography", 4),
        ("03", "Find anything with search", 5),
        ("04", "The colours of a good reading session", 6),
        ("05", "A table of keyboard-friendly habits", 7),
        ("06", "Marking your place", 8),
        ("07", "A landscape interlude", 9),
        ("08", "Closing notes & links", 10),
    ]
    y += 14
    for num, title, target in toc_entries:
        card(p, (M, y, W - M, y + 50), fill=CARD, radius=0.10)
        text(p, M + 18, y + 31, num, 12, BOLD_FONT, PRIMARY)
        text(p, M + 52, y + 31, title, 12.5, BOLD_FONT, INK)
        text(p, W - M - 22 - len(f"Page {target}") * 5.2, y + 31, f"Page {target}", 9.5, BOLD_FONT, MUTED)
        pending_links.append((1, {"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(M, y, W - M, y + 50), "page": target - 1, "to": pymupdf.Point(0, 60)}))
        y += 60

    # ---------------------------------------------------------------- page 3
    p = new_page(doc, 3, "Calm reading")
    y = heading(p, 100, "Chapter one", "Why a PDF reader should feel calm")
    body = (
        "A good PDF viewer disappears behind the document. The page is the hero: crisp text, honest colours and a quiet "
        "frame around it. Everything else - the toolbar, thumbnails and status bar - should be there when you look for it "
        "and out of the way when you do not.\n\n"
        "PDFHero renders every page as the hero of its own canvas. Pages appear as you scroll towards them, so a long "
        "document opens instantly. When you zoom in, the page is redrawn from vectors rather than stretched, which keeps "
        "small print sharp on high-resolution screens.\n\n"
        "Try it now: press Ctrl and + a couple of times, or choose a preset from the zoom menu. Then press Ctrl+1 to "
        "return to Fit width. The document itself is never modified by zooming, rotating or changing the reading tone."
    )
    y = wrapped(p, (M, y + 20, W - M, 0), body, size=11.5, lineheight=1.6)
    card(p, (M, y + 24, W - M, y + 150), fill=(0.93, 0.94, 1.0), stroke=(0.80, 0.82, 0.99), radius=0.07)
    text(p, M + 22, y + 56, "TRY THIS", 8.5, BOLD_FONT, PRIMARY)
    wrapped(p, (M + 22, y + 68, W - M - 22, 0),
            "Press R to rotate the view and Shift+R to rotate it back. Nothing is saved to the file - rotation is only a "
            "way of looking at the page. A hero always keeps a cool head.", size=11, color=INK, lineheight=1.5)

    # ---------------------------------------------------------------- page 4
    p = new_page(doc, 4, "Layout")
    y = heading(p, 100, "Chapter two", "Setting the page")
    y = wrapped(p, (M, y + 20, W - M, 0),
                "Typography is the quiet hero of a readable document. Generous margins, a clear hierarchy and a measure of "
                "roughly 65 to 75 characters per line make long reading effortless.", size=11.5, lineheight=1.6) + 18
    # three sample cards
    cards = [("Heading", "hebo", 22, "Bold and confident"), ("Body text", "helv", 11.5, "Calm and steady on the eye"),
             ("Caption", "heit", 10, "Small italic details")]
    for i, (label, font, size, desc) in enumerate(cards):
        x = M + i * 158
        card(p, (x, y, x + 146, y + 98), fill=CARD, radius=0.09)
        text(p, x + 14, y + 40, "Aa", size + 8, BOLD_FONT if font == "hebo" else font, PRIMARY)
        text(p, x + 14, y + 66, label, 10.5, BOLD_FONT, INK)
        text(p, x + 14, y + 82, desc, 8.5, BODY_FONT, MUTED)
    y += 122
    y = wrapped(p, (M, y, W - M, 0),
                "Good layout also survives the trip between devices. A page designed at A4 stays proportional when the "
                "window narrows; Fit width reflows the zoom while Fit page keeps the whole sheet in view.\n\n"
                "Search for the word layout in this sample - every chapter mentions it at least once. Use the outline "
                "(the second icon in the sidebar) to jump between chapters without scrolling.", size=11.5, lineheight=1.6)

    # ---------------------------------------------------------------- page 5 (search)
    p = new_page(doc, 5, "Search")
    y = heading(p, 100, "Chapter three", "Find anything with search")
    y = wrapped(p, (M, y + 20, W - M, 0),
                "Press Ctrl+F and type a word. Results appear as you type, with a short snippet for every match. "
                "The current match is highlighted in orange on the page and the remaining matches glow yellow.", size=11.5, lineheight=1.6) + 12
    card(p, (M, y, W - M, y + 58), fill=(0.06, 0.07, 0.12), radius=0.10)
    text(p, M + 20, y + 35, "Search in document", 11.5, BODY_FONT, (0.62, 0.66, 0.80))
    text(p, W - M - 70, y + 35, "hero", 11.5, BOLD_FONT, (0.62, 0.65, 1.0))
    y += 84
    paragraphs = [
        "A hero search is fast. PDFHero builds one text index per page and reuses it for every query, so even long books answer in a fraction of a second.",
        "Search looks for real text only. If a document is a pile of scanned images, there is nothing to find until OCR has added a text layer.",
        "Use F3 and Shift+F3 to walk through the results without touching the mouse. Press Escape to clear the highlights and return to reading.",
        "Every match keeps its context. Snippets show the hero word inside its sentence so you can decide whether it is the passage you wanted.",
        "Search survives zooming and rotating. Highlight rectangles are mapped into the displayed page, so they stay on the hero word at every zoom level.",
        "Try searching for bookmark, tone, thumbnail or layout in this document. Each returns several useful passages to explore.",
    ]
    for para in paragraphs:
        text(p, M, y, "•", 14, BOLD_FONT, PRIMARY)
        y = wrapped(p, (M + 18, y - 11, W - M, 0), para, size=11.5, lineheight=1.55) + 12

    # ---------------------------------------------------------------- page 6 (tones)
    p = new_page(doc, 6, "Reading tones")
    y = heading(p, 100, "Chapter four", "The colours of a good reading session")
    y = wrapped(p, (M, y + 20, W - M, 0),
                "The Page tone menu, marked with a half-filled circle in the toolbar, redraws pages in one of three palettes. "
                "Reading tones are independent of the app's light or dark theme.", size=11.5, lineheight=1.6) + 22
    swatches = [
        ("Paper", "The original colours, exactly as the author intended.", WHITE, INK, LINE),
        ("Sepia", "Warm parchment tones that soften bright screens and late evenings.", (0.984, 0.945, 0.867), (0.36, 0.25, 0.12), (0.86, 0.78, 0.62)),
        ("Night", "Inverted pages: light text on a dark sheet for low-light reading.", (0.075, 0.09, 0.13), (0.88, 0.90, 0.95), (0.22, 0.26, 0.36)),
    ]
    for i, (name, desc, bg, fg, stroke) in enumerate(swatches):
        x = M + i * 158
        page_rect = pymupdf.Rect(x, y, x + 146, y + 184)
        p.draw_rect(page_rect, color=stroke, fill=bg, width=0.8, radius=0.07)
        text(p, x + 14, y + 30, "Aa", 24, BOLD_FONT, fg if name != "Paper" else INK)
        text(p, x + 14, y + 58, name, 11.5, BOLD_FONT, fg if name != "Paper" else INK)
        wrapped(p, (x + 14, y + 72, x + 134, 0), desc, size=9, color=fg if name != "Paper" else MUTED, lineheight=1.45)
    y += 212
    y = wrapped(p, (M, y, W - M, 0),
                "Highlights keep working in every tone, and switching tones re-renders only the pages currently on screen. "
                "Your choice is remembered for the next time you open PDFHero.", size=11.5, lineheight=1.6)

    # ---------------------------------------------------------------- page 7 (table)
    p = new_page(doc, 7, "Shortcuts")
    y = heading(p, 100, "Chapter five", "Keyboard-friendly habits")
    y = wrapped(p, (M, y + 20, W - M, 0),
                "A short list of the shortcuts that make a hero reader fast. The full guide lives under Help (F1) in the app.",
                size=11.5, lineheight=1.6) + 20
    rows = [
        ("Ctrl + O", "Open a PDF"),
        ("Ctrl + F", "Search the document"),
        ("F3 / Shift + F3", "Next / previous match"),
        ("Page Down / Page Up", "Next / previous page"),
        ("Home / End", "First / last page"),
        ("B", "Bookmark the current page"),
        ("R / Shift + R", "Rotate clockwise / back"),
        ("Ctrl + 1 / 2 / 0", "Fit width / page / 100%"),
        ("F11", "Presentation mode"),
    ]
    row_h = 42
    card(p, (M, y, W - M, y + row_h * len(rows) + 34), fill=CARD, radius=0.05)
    text(p, M + 18, y + 22, "SHORTCUT", 8, BOLD_FONT, MUTED)
    text(p, M + 208, y + 22, "WHAT IT DOES", 8, BOLD_FONT, MUTED)
    for i, (keys, desc) in enumerate(rows):
        ry = y + 34 + i * row_h
        p.draw_line((M + 14, ry), (W - M - 14, ry), color=LINE, width=0.7)
        p.draw_rect(pymupdf.Rect(M + 16, ry + 9, M + 176, ry + 33), color=LINE, fill=WHITE, width=0.7, radius=0.25)
        text(p, M + 26, ry + 25, keys, 9.5, BOLD_FONT, INK)
        text(p, M + 208, ry + 25, desc, 10.5, BODY_FONT, INK)
    text(p, M, y + row_h * len(rows) + 62, "Mac users: use Command (Cmd) wherever Ctrl is shown.", 9, ITALIC_FONT, MUTED)

    # ---------------------------------------------------------------- page 8 (bookmarks)
    p = new_page(doc, 8, "Bookmarks")
    y = heading(p, 100, "Chapter six", "Marking your place")
    y = wrapped(p, (M, y + 20, W - M, 0),
                "There are two kinds of signposts in PDFHero. The Outline tab shows the bookmarks the author embedded in the "
                "PDF. The Saved tab holds your own bookmarks: press B on a page you want to revisit and it appears there with "
                "its first line as a label.", size=11.5, lineheight=1.6) + 24
    items = [
        ("Outline", "Author-provided chapters and sections. Click any entry to jump straight to it."),
        ("Saved", "Your personal bookmarks, remembered per file between sessions."),
        ("Thumbnails", "A visual map of the whole document. The page you are reading is highlighted."),
    ]
    for name, desc in items:
        card(p, (M, y, W - M, y + 64), fill=CARD, radius=0.08)
        p.draw_rect(pymupdf.Rect(M + 18, y + 18, M + 46, y + 46), color=None, fill=(0.93, 0.94, 1.0), radius=0.25)
        text(p, M + 27, y + 37, "•", 12, BODY_FONT, PRIMARY)
        text(p, M + 60, y + 30, name, 12, BOLD_FONT, INK)
        text(p, M + 60, y + 48, desc, 9.5, BODY_FONT, MUTED)
        y += 76
    wrapped(p, (M, y + 10, W - M, 0),
            "A bookmark is a small promise to your future self. Make one on this page and find it later under Saved - "
            "the hero of your reading session deserves a shortcut back.", size=11.5, lineheight=1.6)

    # ---------------------------------------------------------------- page 9 (landscape, intrinsic rotation)
    land = doc.new_page(width=842, height=595)
    # This page is authored in landscape and then rotated 90°, so viewers show it as portrait.
    text(land, 60, 70, "A LANDSCAPE INTERLUDE", 9, BOLD_FONT, ORANGE)
    text(land, 60, 112, "Wide pages welcome too", 30, BOLD_FONT, INK)
    wrapped(land, (60, 140, 780, 0),
            "Some documents mix page sizes and orientations. PDFHero lays every page out at its own dimensions, applies each "
            "page's built-in rotation, and still fits the whole book to your window. This page was drawn wide, then rotated "
            "a quarter turn - the viewer handles it without breaking a sweat, and search highlights still land on the hero words.",
            size=12.5, lineheight=1.55)
    for i, (big, label) in enumerate([("100%", "offline"), ("3", "reading tones"), ("All", "bookmarks"), ("F11", "presentation")]):
        x = 60 + i * 184
        land.draw_rect(pymupdf.Rect(x, 330, x + 168, 430), color=(0.82, 0.84, 0.92), fill=(0.95, 0.96, 0.99), width=0.8, radius=0.08)
        text(land, x + 16, 376, big, 22, BOLD_FONT, PRIMARY)
        text(land, x + 16, 404, label, 10.5, BODY_FONT, MUTED)
    text(land, 60, 500, "Rotate the view with R to read this interlude either way round.", 10, ITALIC_FONT, MUTED)
    land.set_rotation(90)

    # ---------------------------------------------------------------- page 10 (closing)
    p = new_page(doc, 10, "Closing notes")
    y = heading(p, 100, "Chapter eight", "Closing notes & links")
    y = wrapped(p, (M, y + 20, W - M, 0),
                "Thank you for reading this sample. Everything you tried here - lazy rendering, search, tones, bookmarks, "
                "thumbnails, rotation and presentation mode - ships in PDFHero and works completely offline.", size=11.5, lineheight=1.6) + 20
    # link cards
    links = [
        ("Project home", "github.com/dareljohnson/PDF-Hero", "https://github.com/dareljohnson/PDF-Hero"),
        ("Releases & installers", "Windows, macOS (Intel) and Linux packages", "https://github.com/dareljohnson/PDF-Hero/releases"),
    ]
    for title, sub, url in links:
        card(p, (M, y, W - M, y + 62), fill=CARD, radius=0.08)
        text(p, M + 18, y + 27, title, 12, BOLD_FONT, PRIMARY)
        text(p, M + 18, y + 46, sub, 9.5, BODY_FONT, MUTED)
        pending_links.append((9, {"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(M, y, W - M, y + 62), "uri": url}))
        y += 74
    y = wrapped(p, (M, y + 12, W - M, 0),
                "PDFHero is free and open source under the AGPL-3.0-or-later licence. It is built with Flet for the interface "
                "and PyMuPDF (MuPDF) for rendering and text extraction. Your documents never leave your computer.", size=11.5, lineheight=1.6)
    card(p, (M, y + 26, W - M, y + 118), fill=(0.055, 0.07, 0.14), radius=0.07)
    text(p, M + 22, y + 60, "Read PDFs beautifully.", 17, BOLD_FONT, WHITE)
    text(p, M + 22, y + 84, "PDFHero - fast, private and yours.", 10, BODY_FONT, (0.66, 0.70, 0.86))

    # ---------------------------------------------------------------- links, outline & metadata
    for page_index, link in pending_links:
        doc[page_index].insert_link(link)
    doc.set_toc([
        [1, "Cover", 1],
        [1, "Contents", 2],
        [1, "Why a PDF reader should feel calm", 3],
        [1, "Setting the page", 4],
        [1, "Find anything with search", 5],
        [2, "Search tips", 5],
        [1, "The colours of a good reading session", 6],
        [1, "Keyboard-friendly habits", 7],
        [2, "Bookmarks", 8],
        [1, "A landscape interlude", 9],
        [1, "Closing notes & links", 10],
    ])
    doc.set_metadata({
        "title": "PDFHero Field Guide",
        "author": "PDFHero",
        "subject": "A sample document for exploring the PDFHero viewer",
        "keywords": "pdf, pdfhero, sample, viewer, guide",
        "creator": "PDFHero make_sample_pdf.py",
        "producer": "PyMuPDF",
        "creationDate": "D:20261216090000Z",
        "modDate": "D:20261216090000Z",
    })
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out_path), garbage=3, deflate=True)
    doc.close()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT
    build(target)
    print(f"Wrote {target} ({target.stat().st_size:,} bytes)")
