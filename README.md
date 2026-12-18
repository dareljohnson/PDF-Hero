<div align="center">
  <img src="pdfhero/assets/icon.png" width="112" alt="PDFHero icon" />
  <h1>PDFHero</h1>
  <p><strong>Read PDFs beautifully — a fast, private desktop PDF viewer built with Flet and PyMuPDF.</strong></p>
  <p>
    Windows 11 · macOS (Intel) · Linux · Python 3.10 · Free &amp; open source (AGPL-3.0-or-later)
  </p>
</div>

---

PDFHero is an offline desktop PDF reader with crisp vector rendering, instant full-text search, **multi-document tabs**,
page thumbnails, document outlines, personal bookmarks, reading tones (paper, sepia, night), presentation mode and a
calm, modern interface in light and dark themes. Your documents never leave your computer.

![PDFHero reading the sample document in light mode](docs/screenshots/main-light.png)

| Search with live highlights | Outline + night reading tone |
| --- | --- |
| ![Search tab with highlighted matches](docs/screenshots/search-light.png) | ![Dark theme, night page tone and outline sidebar](docs/screenshots/outline-night.png) |
| **Tabs — several PDFs in one window** | **Presentation mode** |
| ![Two PDFs open in tabs with search highlights](docs/screenshots/tabs-search-light.png) | ![Distraction-free presentation mode](docs/screenshots/presentation.png) |

![Welcome screen with recent files and resume progress](docs/screenshots/welcome-recents.png)

## Highlights

- **Tabs** — open as many PDFs as you like in one window. Each tab keeps its own zoom, fit mode, rotation, scroll
  position, search results and highlights. Open with `Ctrl+O` or the **+** button in the tab strip, switch with a click
  or `Ctrl+Tab`, close with `Ctrl+W`; opening an already-open file brings its tab to the front. Closing the last tab
  returns to the welcome screen.
- **Fast, lazy rendering** — pages are rasterised with MuPDF only as they scroll into view, cached in a bounded
  LRU and drawn at native device resolution for razor-sharp text. Zooming re-renders from vectors and shows a
  stretched preview immediately while the crisp bitmap arrives.
- **Continuous scrolling with horizontal panning** — pages of different sizes and orientations are laid out in one
  smooth column. Zoom past the window width and the view pans sideways.
- **Fit width, Fit page, Actual size and zoom presets** (25%–600%) that re-flow automatically when the window or
  sidebar is resized.
- **Find in document** — results appear as you type, with page badges, context snippets, a *Match case* switch and
  `F3` / `Shift+F3` navigation. Matches are painted directly onto the page: orange for the current hit, yellow for
  the rest.
- **Sidebar with four tabs** — *Pages* (lazily rendered thumbnails), *Outline* (the PDF's table of contents),
  *Saved* (your own bookmarks) and *Search*.
- **Bookmarks** — press `B` to bookmark a page; bookmarks are stored per file with a snippet of the page's first
  line.
- **Reading tones** — Paper, Sepia and Night (inverted pages), independent from the app's light/dark theme.
- **Rotation** — spin the view clockwise or counter-clockwise; the file is never modified.
- **Password-protected PDFs** — a clean unlock dialog with inline error feedback for wrong passwords.
- **Clickable links** — internal `go-to` links jump to their destination; web links open in your browser.
- **Document tools** — copy page text, export the current page as a high-resolution PNG, and a properties dialog with
  metadata, page size, PDF version, encryption details and file size.
- **Presentation mode** (`F11`) — full screen, chrome hidden, page fitted, with a floating control pill.
- **Recents & progress** — the welcome screen lists recent files with reading progress and resumes on the page where
  you left off.
- **Default PDF viewer registration** — installer-level file associations plus an in-app *Set as default PDF viewer*
  action on every platform (see below).
- **Private by design** — no network access, no accounts, no telemetry; settings live in a small JSON file in your
  user configuration folder.

An in-app **Help & Guide** (`F1`) documents every feature and shortcut, and stays in sync with the app.

## Install

Pre-built installers are attached to [GitHub Releases](https://github.com/dareljohnson/PDF-Hero/releases):

| Platform | File | Notes |
| --- | --- | --- |
| **Windows 11 (x64)** | `PDFHero-1.1.0-windows-x64-setup.exe` | Per-user install, Start Menu / optional desktop shortcut, registers PDFHero under *Default apps* and *Open with*. |
| **Linux (x64)** | `PDFHero-1.1.0-linux-x64.deb` | For Ubuntu 22.04+, Debian 12+, Linux Mint 21+ and derivatives. Installs `/usr/bin/pdfhero`, desktop entry and icon. |
| **Linux (x64)** | `PDFHero-1.1.0-linux-x64.AppImage` | Portable; `chmod +x` and run. No installation required. |
| **macOS (Intel, x64)** | `PDFHero-1.1.0-macos-x64.dmg` | Drag **PDFHero** into *Applications*. |

> **Notes**
> - Builds are not code-signed with a paid certificate. On macOS, the first launch of the ad-hoc signed app may
>   need *right-click → Open* (or *System Settings → Privacy & Security → Open Anyway*). On Windows SmartScreen may
>   ask you to confirm running the installer.
> - The Linux packages are built on Ubuntu 22.04 (glibc 2.35). The `.deb` depends on GTK 3, OpenGL/EGL, `xdg-utils`
>   and a file chooser (`zenity` or an `xdg-desktop-portal`); the AppImage needs GTK 3 installed on the host, which
>   is present on essentially every desktop distribution.

## Make PDFHero your default PDF viewer

You can always pick **Set as default PDF viewer** from the **⋮** menu inside the app (or the link on the welcome
screen). What happens depends on the operating system's rules:

| Platform | What PDFHero does | What you may need to do |
| --- | --- | --- |
| **Linux** | Writes `~/.local/share/applications/pdfhero.desktop` (or uses the installed one), then runs `xdg-mime default pdfhero.desktop application/pdf` and `application/x-pdf` (falling back to editing `~/.config/mimeapps.list`). The `.deb` also registers system-wide defaults for the installing user and `Exec`/`MimeType` entries. | Nothing — it takes effect immediately. Some desktops ask once when the first PDF is opened. |
| **Windows 11** | Registers the `PDFHero.pdf` ProgID (icon + `"PDFHero.exe" "%1"`), an `.pdf\OpenWithProgids` entry and `Software\PDFHero\Capabilities` under `Software\RegisteredApplications`. If Windows has no protected per-user choice for `.pdf` yet, it also sets the default directly. Otherwise it opens **Settings → Apps → Default apps**. The installer performs the same registration (and can set the default when no `UserChoice` exists). | If Settings opens, pick **PDFHero** for `.pdf` (or use *Choose defaults by file type*). Windows protects existing choices with a per-user hash, so confirmation is required by design. |
| **macOS (Intel)** | The app bundle declares `CFBundleDocumentTypes` for `com.adobe.pdf` with `LSHandlerRank = Default` and is registered with LaunchServices, so PDFHero appears in *Open With* menus. | Confirm once: select any PDF in Finder → **File → Get Info (⌘I)** → choose **PDFHero** under *Open with* → **Change All…**. macOS offers no API for apps to change the default silently. |

The same options are described in the in-app **Help & Guide** (`F1`).

## Keyboard shortcuts

| Keys | Action |
| --- | --- |
| `Ctrl+O` | Open a PDF in a new tab |
| `Ctrl+T` | New tab (choose a PDF) |
| `Ctrl+W` | Close the current tab |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Switch to the next / previous tab |
| `Ctrl+F` / `/` | Open Search (autofocus the search box) |
| `Enter` (in search) | Run the search immediately and return focus to the document |
| `F3` / `Shift+F3` | Next / previous search match |
| `Esc` | Close dialog, clear search, or leave presentation mode |
| `Ctrl+G` | Focus the page-number box |
| `Page Down` / `Page Up` | Next / previous page |
| `Home` / `End` | First / last page |
| `Space` / `Shift+Space` | Scroll down / up one screen |
| `↓` / `↑` | Scroll down / up a little |
| `Ctrl +` / `Ctrl -` | Zoom in / out through preset steps |
| `Ctrl+1` / `Ctrl+2` / `Ctrl+0` | Fit width / Fit page / Actual size (100%) |
| `R` / `Shift+R` | Rotate view clockwise / counter-clockwise |
| `B` | Bookmark / unbookmark the current page |
| `F11` | Enter / leave presentation mode |
| `F1` | Help & Guide |

On macOS the `Command (⌘)` key works in place of `Ctrl`. While a text box is focused, single-letter shortcuts are
disabled (as expected); `Enter` commits the search or page number and hands focus back to the document.

## Try it

Open [`docs/PDFHero-Sample.pdf`](docs/PDFHero-Sample.pdf) — a 10-page guide generated by
[`scripts/make_sample_pdf.py`](scripts/make_sample_pdf.py) with an outline, clickable links, a landscape/rotated page
and plenty of searchable words. Or just open any PDF of your own.

## Run from source

Requirements: **Python 3.10** (64-bit) on Windows 11, macOS (Intel) or Linux with a desktop session.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pdfhero                   # or: python -m pdfhero path/to/file.pdf
```

The Flet desktop client is bundled with `flet-desktop` (on first use in development it is cached under
`~/.flet/client`). Tests use only Python and PyMuPDF:

```bash
python -m pytest
```

## Project layout

```
pdfhero/
  app.py                 entry point: argv handling + ft.run
  core/
    document.py          PdfSession: thread-safe open/auth/render/search/links/text (PyMuPDF + Pillow)
    layout.py            pure geometry: page boxes, fit zoom, scrolling, visible ranges, render scale
    settings.py          atomic JSON persistence: theme, view prefs, recents, bookmarks
    formatting.py        human-readable sizes, dates, zoom labels, snippets
    platform.py          default-viewer registration for Linux / Windows / macOS
  ui/
    app.py               PDFHeroApp controller: state, render queue, shortcuts, dialogs, focus mode
    tabs.py              TabState: per-document session, layout, view, search and caches
    viewer.py            virtualised page column: pooled page slots positioned inside a tall Stack
    sidebar.py           Pages / Outline / Saved / Search tabs and thumbnail pipeline
    chrome.py            header, toolbar, status bar, presentation pill
    welcome.py           welcome screen, recents, feature strip
    dialogs.py           Help & Guide, properties, about, confirm, info
    theme.py, widgets.py design tokens and reusable controls
  assets/                generated icon set (.png, .ico, .icns)
scripts/
  make_icon.py           renders the brand icon into every format
  make_sample_pdf.py     builds docs/PDFHero-Sample.pdf
tests/                   65 unit tests (no GUI required)
packaging/
  windows/               build_windows.ps1 + Inno Setup installer.iss
  linux/                 build_linux.sh + pdfhero.desktop
  macos/                 build_macos.sh (app bundle, Info.plist document types, DMG)
.github/workflows/       build-installers.yml: tests + Windows/Linux/macOS builds + Release
docs/                    PDFHero-Sample.pdf and screenshots
```

## Architecture notes

- **One lock, many callers.** `PdfSession` serialises every PyMuPDF call with an `RLock`, so metadata reads,
  search and rendering can be requested from any thread. Rendering runs on a single background consumer fed by a
  priority queue (visible pages first, then overscan, then thumbnails); stale jobs are dropped by key/token.
- **Tabs share one controller through the active tab.** Every open PDF is a `TabState` holding its session, layout,
  zoom/rotation, scroll position, search state and caches; the controller exposes those fields as properties of the
  active tab, so all document operations work unchanged on whichever tab is in front. Switching tabs swaps the active
  state and rebuilds the view around the saved scroll position. A background tab's layout is recomputed (anchor
  preserved) if the window or sidebar changed while it was hidden, in-flight searches finish into the tab that started
  them, and each tab's unique document token keeps the shared render cache and job queue separated.
- **Virtualised viewer and thumbnails.** The scroll content is a single Stack as tall as the whole document;
  only a small recycled pool of page slots (and thumbnail rows) is bound to the pages around the viewport. Flet's
  widget count is therefore O(visible pages) rather than O(document pages): opening, navigating, zooming or
  re-theming an 18,000-page PDF takes fractions of a second, and jump-to-page is O(log n) layout maths plus a
  scroll-to-offset on a one-child list.
- **Keys everywhere.** A page bitmap is identified by `(document, kind, page, pixel width, rotation, tone, highlight state)`.
  Requests can be satisfied from an exact cache hit, a nearest-resolution preview (stretched immediately while the
  crisp bitmap renders), or queued. Cache entries are bounded to 96 MB (LRU).
- **Coordinates.** PyMuPDF reports search, link and word rectangles in unrotated page space while rendering applies
  the page's `/Rotate`. `core.document.rotate_rect` maps them into displayed page space after combining the page's
  intrinsic rotation with the app-level rotation — highlights and link hotspots stay correct at every rotation.
- **Fast search.** Each page builds one `TextPage`, reused for `search_for` and word extraction; snippets and match
  offsets come from grouped words instead of per-hit text extraction (about 20× faster on text-heavy PDFs).
- **UI is rebuilt, not patched, for structural changes.** Theme, zoom, rotation, tone, sidebar and document changes
  rebuild the control tree from state and restore the scroll anchor; scrolling and search updates patch only the
  widgets that changed. Rebuilding is cheap in Flet and keeps every widget consistent with the model.

## Building the installers

All three installers are built from the same entry point (`run.py`) with `flet pack` (PyInstaller). The
[`Build installers`](.github/workflows/build-installers.yml) workflow runs the tests, then builds every platform
and attaches the results to a GitHub Release when a `v*` tag is pushed (artifacts are also uploaded for pushes to
`main` and manual `workflow_dispatch` runs).

| Platform | Runner | Command | Artifact |
| --- | --- | --- | --- |
| Windows 11 | `windows-latest` + Inno Setup 6 | `pwsh packaging/windows/build_windows.ps1` | `dist/installer/PDFHero-<version>-windows-x64-setup.exe` |
| Linux | `ubuntu-22.04` | `./packaging/linux/build_linux.sh` | `dist/PDFHero-<version>-linux-x64.deb`, `dist/PDFHero-<version>-linux-x64.AppImage` |
| macOS Intel | `macos-15-intel` | `./packaging/macos/build_macos.sh` | `dist/PDFHero-<version>-macos-x64.dmg` (+ `.zip`) |

Local notes:

- **Windows:** install Inno Setup 6 (`winget install JRSoftware.InnoSetup`) or pass `-SkipInstaller` to build only
  the app folder `dist\PDFHero\`.
- **Linux:** the build was verified inside an `ubuntu:22.04` container so the binary targets glibc 2.35. The
  `appimagetool` helper is downloaded automatically; set `SKIP_APPIMAGE=1` to skip it.
- **macOS:** the script must run on macOS; it builds `PDFHero.app`, adds `CFBundleDocumentTypes` to `Info.plist`,
  ad-hoc signs the bundle, registers it with LaunchServices and wraps it in a DMG with an *Applications* shortcut.

To publish a release:

```bash
git tag v1.1.0 && git push origin v1.1.0
```

## License

PDFHero is free software licensed under the **GNU Affero General Public License v3.0 or later**
(see [LICENSE](LICENSE)). It is built with [Flet](https://flet.dev) (Apache-2.0) and
[PyMuPDF / MuPDF](https://pymupdf.readthedocs.io) (AGPL-3.0 / commercial).
