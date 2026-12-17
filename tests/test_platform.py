"""Tests for default-viewer registration helpers and CLI argument parsing."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from pdfhero.app import initial_path_from_argv
from pdfhero.core import platform as plat


def test_build_launch_command():
    assert plat.build_launch_command(r"C:\Apps\PDFHero\PDFHero.exe", frozen=True) == '"C:\\Apps\\PDFHero\\PDFHero.exe"'
    assert (
        plat.build_launch_command(r"C:\Apps\PDFHero\PDFHero.exe", frozen=False, python_executable=r"C:\Py\python.exe")
        == '"C:\\Py\\python.exe" -m pdfhero'
    )
    assert plat.windows_open_command(r"C:\Apps\PDFHero\PDFHero.exe", frozen=True) == '"C:\\Apps\\PDFHero\\PDFHero.exe" "%1"'


def test_desktop_entry_text():
    text = plat.desktop_entry_text("/opt/pdfhero/pdfhero", "/opt/pdfhero/pdfhero.png")
    assert text.startswith("[Desktop Entry]\n")
    assert 'Exec="/opt/pdfhero/pdfhero" %f\n' in text
    assert "Icon=/opt/pdfhero/pdfhero.png\n" in text
    assert "MimeType=application/pdf;application/x-pdf;\n" in text
    assert "Terminal=false\n" in text
    assert "Categories=Office;Viewer;\n" in text
    # Without an explicit icon the themed icon name is used
    assert "Icon=pdfhero\n" in plat.desktop_entry_text("/usr/bin/pdfhero", None)
    # Development launch command
    assert "-m pdfhero %f" in plat.desktop_entry_text(sys.executable, None, frozen=False)


def test_merge_mimeapps_from_empty():
    out = plat.merge_mimeapps("")
    assert "[Default Applications]" in out
    assert "application/pdf=pdfhero.desktop;" in out
    assert "application/x-pdf=pdfhero.desktop;" in out
    assert "[Added Associations]" in out


def test_merge_mimeapps_preserves_unrelated_entries_and_orders_defaults():
    existing = (
        "# my mimeapps\n"
        "[Added Associations]\n"
        "application/pdf=evince.desktop;org.gnome.Evince.desktop;\n"
        "text/plain=gedit.desktop;\n"
        "\n"
        "[Default Applications]\n"
        "text/html=firefox.desktop;\n"
        "application/pdf=evince.desktop;org.gnome.Evince.desktop;\n"
    )
    out = plat.merge_mimeapps(existing)
    assert "# my mimeapps" in out
    assert "text/plain=gedit.desktop;" in out
    assert "text/html=firefox.desktop;" in out
    # PDFHero becomes the first default handler, existing handlers are kept
    assert "application/pdf=pdfhero.desktop;evince.desktop;org.gnome.Evince.desktop;" in out
    assert "application/x-pdf=pdfhero.desktop;" in out
    # ...and stays in Added Associations
    assert "application/pdf=evince.desktop;org.gnome.Evince.desktop;pdfhero.desktop;" in out
    # Idempotent
    assert plat.merge_mimeapps(out) == out
    # Defaults live in the Default Applications section
    defaults = out.split("[Default Applications]")[1].split("[")[0]
    assert "application/pdf=pdfhero.desktop;" in defaults


def test_merge_mimeapps_custom_desktop_id():
    out = plat.merge_mimeapps("[Default Applications]\napplication/pdf=okular.desktop;\n", "com.example.PDFHero.desktop")
    assert "application/pdf=com.example.PDFHero.desktop;okular.desktop;" in out


def test_macos_default_steps_mention_change_all():
    steps = plat.macos_default_steps()
    assert any("Change All" in step for step in steps)
    assert any("Get Info" in step for step in steps)


def test_register_pdf_handler_is_noop_in_development(monkeypatch):
    monkeypatch.delenv("PDFHERO_FORCE_REGISTER", raising=False)
    assert plat.register_pdf_handler(frozen=False) is False


def test_linux_set_default_without_xdg_mime(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(plat.sys, "platform", "linux")
    exe = str(tmp_path / "PDFHero.AppImage")
    result = plat._linux_set_default(exe, True, prefer_xdg_mime=False)
    assert result.ok and result.changed and not result.needs_user_action
    desktop = tmp_path / "data" / "applications" / "pdfhero.desktop"
    assert desktop.exists()
    text = desktop.read_text(encoding="utf-8")
    assert f'Exec="{exe}" %f' in text
    assert "MimeType=application/pdf;application/x-pdf;" in text
    mimeapps = (tmp_path / "config" / "mimeapps.list").read_text(encoding="utf-8")
    assert "application/pdf=pdfhero.desktop;" in mimeapps
    assert "application/x-pdf=pdfhero.desktop;" in mimeapps


def test_linux_set_default_unwritable_reports_failure(monkeypatch, tmp_path: Path):
    blocker = tmp_path / "blocker"
    blocker.write_text("file", encoding="utf-8")
    monkeypatch.setenv("XDG_DATA_HOME", str(blocker))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(blocker))
    monkeypatch.setattr(plat.sys, "platform", "linux")
    result = plat._linux_set_default(str(tmp_path / "app"), True, prefer_xdg_mime=False)
    assert result.ok is False
    assert "couldn't" in result.message.lower()


def test_macos_set_default_requires_user_confirmation(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(plat.sys, "platform", "darwin")
    result = plat._macos_set_default(str(tmp_path / "PDFHero"), True)
    assert result.ok and result.needs_user_action and not result.changed
    assert len(result.steps) >= 3


def test_windows_set_default_without_user_choice(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(plat.sys, "platform", "win32")
    registered = {"called": False, "settings": 0}
    monkeypatch.setattr(plat, "_windows_register_current_user", lambda exe, frozen: registered.update(called=True) or True)
    monkeypatch.setattr(plat, "_windows_has_user_choice", lambda: False)
    monkeypatch.setattr(plat, "_windows_set_pdf_default", lambda exe, frozen: True)
    monkeypatch.setattr(plat, "_windows_open_default_apps", lambda: registered.update(settings=registered["settings"] + 1) or True)
    result = plat._windows_set_default(str(tmp_path / "PDFHero.exe"), True)
    assert registered["called"] is True
    assert result.ok and result.changed and not result.needs_user_action
    assert registered["settings"] == 1


def test_windows_set_default_respects_existing_user_choice(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(plat.sys, "platform", "win32")
    monkeypatch.setattr(plat, "_windows_register_current_user", lambda exe, frozen: True)
    monkeypatch.setattr(plat, "_windows_has_user_choice", lambda: True)
    opened = {"n": 0}
    monkeypatch.setattr(plat, "_windows_open_default_apps", lambda: opened.update(n=opened["n"] + 1) or True)
    monkeypatch.setattr(plat, "_windows_set_pdf_default", lambda exe, frozen: pytest.fail("must not override UserChoice"))
    result = plat._windows_set_default(str(tmp_path / "PDFHero.exe"), False)
    assert result.ok and result.needs_user_action and not result.changed
    assert opened["n"] == 1
    assert any(".pdf" in step for step in result.steps)


def test_initial_path_from_argv(tmp_path: Path):
    pdf = tmp_path / "My Doc.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    assert initial_path_from_argv(["PDFHero.exe", str(pdf)]) == str(pdf)
    assert initial_path_from_argv(["PDFHero.exe", "--flag", f'"{pdf}"']) == str(pdf)
    assert initial_path_from_argv(["PDFHero.exe", str(tmp_path / "missing.pdf")]) == str(tmp_path / "missing.pdf")
    assert initial_path_from_argv(["PDFHero.exe"]) is None
    assert initial_path_from_argv(["PDFHero.exe", "--help"]) is None
    txt = tmp_path / "notes.txt"
    txt.write_text("hi", encoding="utf-8")
    assert initial_path_from_argv(["PDFHero.exe", str(txt)]) == str(txt)
