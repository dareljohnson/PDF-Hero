"""Register PDFHero as a PDF handler and help the user make it the default viewer.

Each operating system treats "default app" differently:

* **Linux** — freedesktop.org allows any application to become the default
  handler for a MIME type through ``xdg-mime``.  PDFHero installs a desktop
  entry for the current user and points ``application/pdf`` and
  ``application/x-pdf`` at it.  The bundled ``.deb`` additionally registers
  system-wide defaults.
* **Windows** — applications register a ProgID, ``OpenWithProgids`` entry and
  ``Capabilities`` so they appear in *Settings → Default apps*.  Since Windows
  8, Microsoft protects the per-user ``UserChoice`` hash, so a program cannot
  silently take over an existing choice.  When no choice exists yet PDFHero
  sets itself as the ``.pdf`` handler directly; otherwise it opens the Windows
  Default Apps settings page so the user can confirm in one click.
* **macOS** — the app bundle declares ``CFBundleDocumentTypes`` for PDF and
  registers with LaunchServices.  LaunchServices deliberately offers no API
  to change the default handler; the user confirms via *Get Info → Open With →
  Change All…*.  PDFHero returns those exact steps.

Nothing here touches Flet, so every helper is unit-testable on any platform.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

APP_ID = "pdfhero"
DESKTOP_ID = "pdfhero.desktop"
PROG_ID = "PDFHero.pdf"
CAPABILITIES_KEY = r"Software\PDFHero\Capabilities"
REGISTERED_APPS_KEY = r"Software\RegisteredApplications"
MIME_TYPES = ("application/pdf", "application/x-pdf")
#: GTK/desktop identity shared by `flet pack --bundle-id` and the .desktop files.
GTK_APP_ID = "com.dareljohnson.PDFHero"


@dataclass
class DefaultViewerResult:
    """Outcome of a request to make PDFHero the default PDF viewer."""

    ok: bool = True
    changed: bool = False  # True when PDFHero is now the default
    needs_user_action: bool = False
    title: str = "Default PDF viewer"
    message: str = ""
    steps: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- pure helpers
def build_launch_command(exe_path: str, frozen: bool, python_executable: Optional[str] = None) -> str:
    """Command line that opens a PDF with PDFHero (``%1``/``%f`` is the file)."""
    if frozen:
        return f'"{exe_path}"'
    python = python_executable or sys.executable
    return f'"{python}" -m pdfhero'


def desktop_entry_text(exe_path: str, icon_path: Optional[str] = None, *, frozen: bool = True) -> str:
    """Contents of a freedesktop.org ``.desktop`` file for PDFHero."""
    exec_cmd = build_launch_command(exe_path, frozen=frozen)
    icon_line = f"Icon={icon_path}\n" if icon_path else "Icon=pdfhero\n"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        "Name=PDFHero\n"
        "GenericName=PDF Viewer\n"
        "Comment=Fast, private PDF reader\n"
        f"Exec={exec_cmd} %f\n"
        f"{icon_line}"
        "Terminal=false\n"
        "Categories=Office;Viewer;\n"
        "MimeType=application/pdf;application/x-pdf;\n"
        "StartupNotify=true\n"
        f"StartupWMClass={GTK_APP_ID}\n"
    )


def merge_mimeapps(existing: str, desktop_id: str = DESKTOP_ID) -> str:
    """Return ``mimeapps.list`` content with PDF types defaulting to ``desktop_id``.

    Unrelated entries, comments and section order are preserved.  ``desktop_id``
    is placed first in the ``[Default Applications]`` list for both PDF MIME
    types and recorded under ``[Added Associations]``.
    """
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    current: Optional[str] = None
    for line in existing.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            current = stripped
            sections.append((current, []))
        elif current is None:
            preamble.append(line)
        else:
            sections[-1][1].append(line)

    def ensure_section(name: str) -> list[str]:
        for header, body in sections:
            if header == name:
                return body
        sections.append((name, []))
        return sections[-1][1]

    for name, prefer_first in (("[Default Applications]", True), ("[Added Associations]", False)):
        body = ensure_section(name)
        for mime in MIME_TYPES:
            replaced = False
            new_body: list[str] = []
            for line in body:
                key, sep, value = line.partition("=")
                if sep and not line.lstrip().startswith("#") and key.strip() == mime:
                    items = [item.strip() for item in value.split(";") if item.strip() and item.strip() != desktop_id]
                    ordered = [desktop_id, *items] if prefer_first else [*items, desktop_id]
                    new_body.append(f"{mime}={';'.join(ordered)};")
                    replaced = True
                else:
                    new_body.append(line)
            if not replaced:
                insert_at = len(new_body)
                while insert_at > 0 and new_body[insert_at - 1].strip() == "":
                    insert_at -= 1
                new_body.insert(insert_at, f"{mime}={desktop_id};")
            body[:] = new_body

    out: list[str] = list(preamble)
    while out and not out[-1].strip():
        out.pop()
    for header, body in sections:
        trimmed = list(body)
        while trimmed and not trimmed[-1].strip():
            trimmed.pop()
        if out:
            out.append("")
        out.append(header)
        out.extend(trimmed)
    return "\n".join(out).rstrip("\n") + "\n"


def windows_open_command(exe_path: str, frozen: bool = True) -> str:
    """Value for ``PDFHero.pdf\\shell\\open\\command`` (default value)."""
    return f'{build_launch_command(exe_path, frozen)} "%1"'


def macos_default_steps(app_name: str = "PDFHero.app") -> list[str]:
    return [
        "Open Finder and locate a PDF file.",
        "Select the PDF, then choose File → Get Info (⌘I).",
        "In “Open with”, pick " + app_name + " and click “Change All…”.",
        "Confirm with “Use PDFHero” — every PDF will now open in PDFHero.",
    ]


def macos_app_bundle_path() -> Optional[str]:
    """Path of the running ``.app`` bundle on macOS (frozen builds only)."""
    if not sys.platform == "darwin" or not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    for parent in exe.parents:
        if parent.suffix == ".app":
            return str(parent)
    return None


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def launch_executable() -> str:
    """The user-visible executable that should appear in shortcuts/desktop files.

    Inside an AppImage ``sys.executable`` points into a temporary mount that
    changes on every launch; the AppImage runtime exposes the real file path in
    ``$APPIMAGE``, which is what desktop entries must reference.
    """
    appimage = os.environ.get("APPIMAGE", "").strip()
    if appimage:
        return appimage
    return sys.executable


def app_icon_path() -> Optional[str]:
    """Best icon path for registry/desktop entries."""
    if not is_frozen():
        return None
    exe = Path(sys.executable)
    if sys.platform == "darwin":
        return None
    if sys.platform.startswith("win"):
        return str(exe)
    appdir = os.environ.get("APPDIR", "").strip()
    if appdir:
        for candidate in (Path(appdir) / f"{APP_ID}.png", Path(appdir) / "usr/share/icons/hicolor/512x512/apps/pdfhero.png"):
            if candidate.exists():
                return str(candidate)
    candidate = exe.parent / f"{APP_ID}.png"
    if candidate.exists():
        return str(candidate)
    return str(exe)


# --------------------------------------------------------------------------- Windows
def _windows_register_current_user(exe_path: str, frozen: bool) -> bool:
    """Create ProgID, OpenWithProgids and Capabilities entries under HKCU."""
    try:
        import winreg
    except ImportError:
        return False
    try:
        exe_for_icon = exe_path if frozen else sys.executable
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{PROG_ID}") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "PDF Document")
            winreg.SetValueEx(key, "Content Type", 0, winreg.REG_SZ, "application/pdf")
            winreg.SetValueEx(key, "PerceivedType", 0, winreg.REG_SZ, "document")
            winreg.SetValueEx(key, "FriendlyTypeName", 0, winreg.REG_SZ, "PDF Document")
            with winreg.CreateKey(key, "DefaultIcon") as icon_key:
                winreg.SetValueEx(icon_key, "", 0, winreg.REG_SZ, f"{exe_for_icon},0")
            with winreg.CreateKey(key, r"shell\open\command") as cmd_key:
                winreg.SetValueEx(cmd_key, "", 0, winreg.REG_SZ, windows_open_command(exe_path, frozen))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.pdf\OpenWithProgids") as key:
            winreg.SetValueEx(key, PROG_ID, 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\Applications\PDFHero.exe\shell\open\command") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, windows_open_command(exe_path, frozen))
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CAPABILITIES_KEY) as key:
            winreg.SetValueEx(key, "ApplicationName", 0, winreg.REG_SZ, "PDFHero")
            winreg.SetValueEx(key, "ApplicationDescription", 0, winreg.REG_SZ, "Fast, private PDF viewer")
            winreg.SetValueEx(key, "ApplicationIcon", 0, winreg.REG_SZ, f"{exe_for_icon},0")
            with winreg.CreateKey(key, "FileAssociations") as assoc:
                winreg.SetValueEx(assoc, ".pdf", 0, winreg.REG_SZ, PROG_ID)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REGISTERED_APPS_KEY) as key:
            winreg.SetValueEx(key, "PDFHero", 0, winreg.REG_SZ, CAPABILITIES_KEY)
        return True
    except OSError:
        logger.warning("Windows association registration failed", exc_info=True)
        return False


def _windows_has_user_choice() -> bool:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.pdf\UserChoice",
        ):
            return True
    except FileNotFoundError:
        return False
    except OSError:
        return False


def _windows_set_pdf_default(exe_path: str, frozen: bool) -> bool:
    """Set PDFHero as the .pdf default when Windows has no protected UserChoice yet."""
    try:
        import ctypes
        import winreg
    except ImportError:
        return False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.pdf") as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, PROG_ID)
            winreg.SetValueEx(key, "Content Type", 0, winreg.REG_SZ, "application/pdf")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.pdf\OpenWithProgids") as key:
            winreg.SetValueEx(key, PROG_ID, 0, winreg.REG_SZ, "")
        # Tell Explorer that associations changed (SHCNE_ASSOCCHANGED).
        try:
            ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
        except Exception:
            pass
        return True
    except OSError:
        logger.warning("Setting the .pdf default failed", exc_info=True)
        return False


def _windows_open_default_apps() -> bool:
    targets = ("ms-settings:defaultapps?registeredAppUser=PDFHero", "ms-settings:defaultapps")
    for target in targets:
        try:
            os.startfile(target)  # type: ignore[attr-defined]
            return True
        except Exception:
            continue
    return False


def _windows_set_default(exe_path: str, frozen: bool, *, open_settings: bool = True) -> DefaultViewerResult:
    registered = _windows_register_current_user(exe_path, frozen)
    steps = [
        "Windows Settings → Apps → Default apps will open.",
        "Find PDFHero (or search for “.pdf” under “Choose defaults by file type”).",
        "Select PDFHero as the app that opens .pdf files.",
    ]
    if not registered:
        return DefaultViewerResult(
            ok=False,
            title="Default PDF viewer",
            message="PDFHero couldn't update the Windows app registration. Try installing PDFHero with its installer.",
            steps=steps,
        )
    if not _windows_has_user_choice():
        if _windows_set_pdf_default(exe_path, frozen):
            if open_settings:
                _windows_open_default_apps()
            return DefaultViewerResult(
                ok=True,
                changed=True,
                needs_user_action=False,
                title="PDFHero is your default PDF viewer",
                message="Windows now opens PDF files with PDFHero. You can review or change this any time in Settings → Apps → Default apps.",
                steps=[],
            )
    if open_settings:
        _windows_open_default_apps()
    return DefaultViewerResult(
        ok=True,
        changed=False,
        needs_user_action=True,
        title="Make PDFHero the default viewer",
        message="Windows keeps default apps under your control. PDFHero is registered — confirm it in Default Apps:",
        steps=steps,
    )


# --------------------------------------------------------------------------- macOS
def _macos_register(exe_path: str, frozen: bool) -> bool:
    bundle = macos_app_bundle_path()
    if not bundle:
        return False
    lsregister = (
        "/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/"
        "Support/lsregister"
    )
    if not os.path.exists(lsregister):
        return False
    try:
        subprocess.run([lsregister, "-f", bundle], check=False, timeout=20, capture_output=True)
        return True
    except Exception:
        logger.warning("LaunchServices registration failed", exc_info=True)
        return False


def _macos_set_default(exe_path: str, frozen: bool) -> DefaultViewerResult:
    _macos_register(exe_path, frozen)
    return DefaultViewerResult(
        ok=True,
        changed=False,
        needs_user_action=True,
        title="Make PDFHero the default viewer",
        message="macOS asks you to confirm which app opens PDFs. PDFHero is ready to be chosen:",
        steps=macos_default_steps(),
    )


# --------------------------------------------------------------------------- Linux
def _linux_data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "applications"


def _linux_config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base)


def _linux_install_desktop_entry(exe_path: str, frozen: bool) -> Optional[Path]:
    try:
        apps = _linux_data_dir()
        apps.mkdir(parents=True, exist_ok=True)
        target = apps / DESKTOP_ID
        icon = app_icon_path()
        target.write_text(desktop_entry_text(exe_path, icon, frozen=frozen), encoding="utf-8")
        try:
            target.chmod(0o755)
        except OSError:
            pass
        return target
    except OSError:
        logger.warning("Could not write the desktop entry", exc_info=True)
        return None


def _linux_update_mimeapps(desktop_id: str = DESKTOP_ID) -> bool:
    """Fallback when xdg-mime isn't installed: edit ~/.config/mimeapps.list directly."""
    try:
        directory = _linux_config_dir()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "mimeapps.list"
        existing = path.read_text(encoding="utf-8") if path.exists() else ""
        path.write_text(merge_mimeapps(existing, desktop_id), encoding="utf-8")
        return True
    except OSError:
        logger.warning("Could not update mimeapps.list", exc_info=True)
        return False


def _linux_set_default(exe_path: str, frozen: bool, *, prefer_xdg_mime: bool = True) -> DefaultViewerResult:
    entry = _linux_install_desktop_entry(exe_path, frozen)
    if entry is None:
        return DefaultViewerResult(
            ok=False,
            title="Default PDF viewer",
            message="PDFHero couldn't write its desktop entry to your applications folder.",
        )
    xdg_mime = shutil.which("xdg-mime") if prefer_xdg_mime else None
    success = False
    if xdg_mime:
        try:
            results = [
                subprocess.run([xdg_mime, "default", DESKTOP_ID, mime], check=False, timeout=15, capture_output=True)
                for mime in MIME_TYPES
            ]
            success = all(r.returncode == 0 for r in results)
            # Also make sure the desktop database knows about the new entry.
            update_db = shutil.which("update-desktop-database")
            if update_db:
                subprocess.run([update_db, str(entry.parent)], check=False, timeout=15, capture_output=True)
        except Exception:
            logger.warning("xdg-mime failed", exc_info=True)
            success = False
    if not success:
        success = _linux_update_mimeapps()
    if not success:
        return DefaultViewerResult(
            ok=False,
            title="Default PDF viewer",
            message="PDFHero couldn't update your default applications. Install the xdg-utils package (xdg-mime) and try again.",
        )
    return DefaultViewerResult(
        ok=True,
        changed=True,
        needs_user_action=False,
        title="PDFHero is your default PDF viewer",
        message="PDF files will now open in PDFHero. Some desktop environments ask for confirmation the first time — simply choose PDFHero.",
    )


# --------------------------------------------------------------------------- public API
def register_pdf_handler(*, frozen: Optional[bool] = None) -> bool:
    """Best-effort registration of PDFHero as a PDF handler (no default change).

    Called silently at start-up.  In development (not frozen) this is a no-op
    unless ``PDFHERO_FORCE_REGISTER=1`` is set, so running from source never
    modifies the machine's file associations.
    """
    frozen_flag = is_frozen() if frozen is None else frozen
    if not frozen_flag and os.environ.get("PDFHERO_FORCE_REGISTER") != "1":
        return False
    exe_path = launch_executable()
    try:
        if sys.platform.startswith("win"):
            return _windows_register_current_user(exe_path, frozen_flag)
        if sys.platform == "darwin":
            return _macos_register(exe_path, frozen_flag)
        if sys.platform.startswith("linux"):
            return _linux_install_desktop_entry(exe_path, frozen_flag) is not None
    except Exception:
        logger.warning("PDF handler registration failed", exc_info=True)
    return False


def set_default_pdf_viewer(*, frozen: Optional[bool] = None) -> DefaultViewerResult:
    """Ask the platform to make PDFHero the default PDF viewer."""
    frozen_flag = is_frozen() if frozen is None else frozen
    exe_path = launch_executable()
    try:
        if sys.platform.startswith("win"):
            return _windows_set_default(exe_path, frozen_flag)
        if sys.platform == "darwin":
            return _macos_set_default(exe_path, frozen_flag)
        if sys.platform.startswith("linux"):
            return _linux_set_default(exe_path, frozen_flag)
    except Exception:
        logger.exception("Setting the default PDF viewer failed")
    return DefaultViewerResult(
        ok=False,
        title="Default PDF viewer",
        message="Default viewer registration isn't supported on this platform. Open a PDF with “Open with…” and choose PDFHero.",
    )
