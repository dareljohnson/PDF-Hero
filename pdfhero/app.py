"""Application entry point for PDFHero.

Run with ``python -m pdfhero [file.pdf]``, the ``pdfhero`` console script, or
the packaged desktop executable.  Any PDF path passed on the command line is
opened on start-up (this is how file associations launch the app).
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

import flet as ft

from .ui.app import PDFHeroApp


def initial_path_from_argv(argv: list[str]) -> Optional[str]:
    """Return the first existing file path (or .pdf-looking argument)."""
    for raw in argv[1:]:
        arg = (raw or "").strip().strip('"')
        if not arg or arg.startswith("-"):
            continue
        candidate = Path(arg).expanduser()
        try:
            if candidate.suffix.lower() == ".pdf" or candidate.exists():
                return str(candidate)
        except OSError:
            continue
    return None


async def main(page: ft.Page) -> None:
    """Flet entry point."""
    app = PDFHeroApp(page)
    await app.start(initial_path_from_argv(sys.argv))


def run() -> None:
    """Configure logging and start the Flet desktop app."""
    level = os.environ.get("PDFHERO_LOG", "WARNING").upper()
    logging.basicConfig(level=getattr(logging, level, logging.WARNING), format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ft.run(main)


if __name__ == "__main__":  # pragma: no cover
    run()
