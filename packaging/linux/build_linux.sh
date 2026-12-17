#!/usr/bin/env bash
# Build PDFHero for Linux x86_64 and package it as a .deb and an .AppImage.
#
# Recommended build environment: Ubuntu 22.04 (glibc 2.35, Python 3.10) so the
# resulting binaries run on Ubuntu 22.04+, Debian 12+, Fedora 36+ and other
# distributions with glibc >= 2.35.  On other distributions the build still
# works but the minimum glibc version follows the build host.
#
# Environment variables:
#   PYTHON=python3      interpreter to use
#   SKIP_DEPS=1         skip pip install (dependencies already present)
#   SKIP_APPIMAGE=1     only build the .deb
#   APPIMAGETOOL=/path  use a local appimagetool AppImage instead of downloading
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' pdfhero/__init__.py | head -1)"
VERSION="${VERSION:-1.0.0}"
GTK_ID="com.dareljohnson.PDFHero"
DEB_ARCH="amd64"
APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"

step() { printf '\n==> %s\n' "$1"; }

if [ "$(uname -s)" != "Linux" ]; then
  echo "This script must run on Linux (use the GitHub Actions workflow or a Linux container)." >&2
  exit 1
fi

step "Building PDFHero $VERSION for Linux x86_64 with $PYTHON"
if [ "${SKIP_DEPS:-0}" != "1" ]; then
  "$PYTHON" -m pip install --disable-pip-version-check -q -r requirements-dev.txt
fi

"$PYTHON" scripts/make_icon.py

step "Cleaning previous build output"
rm -rf build dist
mkdir -p build dist

step "Packaging the desktop app with flet pack (PyInstaller onedir)"
"$PYTHON" -c "from flet.cli import main; main()" pack run.py \
  --name pdfhero \
  --onedir \
  --icon pdfhero/assets/icon.png \
  --product-name PDFHero \
  --product-version "$VERSION" \
  --bundle-id "$GTK_ID" \
  --company-name PDFHero \
  --copyright "AGPL-3.0-or-later" \
  --add-data "pdfhero/assets:pdfhero/assets" \
  -y

APP="dist/pdfhero"
if [ ! -x "$APP/pdfhero" ]; then
  echo "Build failed: $APP/pdfhero was not produced" >&2
  exit 1
fi
cp pdfhero/assets/icon.png "$APP/pdfhero.png"
echo "App folder ready: $APP"

# ---------------------------------------------------------------------------
# Debian package
# ---------------------------------------------------------------------------
step "Building the .deb package"
DEB_ROOT="build/deb/pdfhero_${VERSION}_${DEB_ARCH}"
rm -rf "$DEB_ROOT"
mkdir -p "$DEB_ROOT/DEBIAN" \
         "$DEB_ROOT/usr/lib/pdfhero" \
         "$DEB_ROOT/usr/bin" \
         "$DEB_ROOT/usr/share/applications" \
         "$DEB_ROOT/usr/share/icons/hicolor/512x512/apps" \
         "$DEB_ROOT/usr/share/doc/pdfhero"

cp -a "$APP/." "$DEB_ROOT/usr/lib/pdfhero/"
rm -f "$DEB_ROOT/usr/lib/pdfhero/pdfhero.png"
chmod +x "$DEB_ROOT/usr/lib/pdfhero/pdfhero"
ln -sf /usr/lib/pdfhero/pdfhero "$DEB_ROOT/usr/bin/pdfhero"
install -m 644 packaging/linux/pdfhero.desktop "$DEB_ROOT/usr/share/applications/pdfhero.desktop"
install -m 644 pdfhero/assets/icon.png "$DEB_ROOT/usr/share/icons/hicolor/512x512/apps/pdfhero.png"
install -m 644 LICENSE "$DEB_ROOT/usr/share/doc/pdfhero/copyright"

SIZE_KB="$(du -sk "$DEB_ROOT/usr" | cut -f1)"
cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: pdfhero
Version: $VERSION
Section: office
Priority: optional
Architecture: $DEB_ARCH
Installed-Size: $SIZE_KB
Depends: libgtk-3-0 | libgtk-3-0t64, libgl1, libegl1, xdg-utils, zenity | xdg-desktop-portal
Recommends: libnss3, libxkbcommon0, fonts-dejavu-core
Maintainer: PDFHero <pdfhero@users.noreply.github.com>
Homepage: https://github.com/dareljohnson/PDF-Hero
Description: Fast, private desktop PDF viewer
 PDFHero is an offline PDF reader with crisp vector rendering, instant
 full-text search, thumbnails, outlines, bookmarks, reading tones and a
 distraction-free presentation mode.
EOF

cat > "$DEB_ROOT/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
# Register PDFHero as the default PDF handler for the user who installed it.
if [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != "root" ] && command -v xdg-mime >/dev/null 2>&1; then
  su - "$SUDO_USER" -c 'xdg-mime default pdfhero.desktop application/pdf >/dev/null 2>&1 || true; xdg-mime default pdfhero.desktop application/x-pdf >/dev/null 2>&1 || true' || true
fi
exit 0
EOF

cat > "$DEB_ROOT/DEBIAN/postrm" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
exit 0
EOF

chmod 755 "$DEB_ROOT/DEBIAN/postinst" "$DEB_ROOT/DEBIAN/postrm"
chmod 644 "$DEB_ROOT/DEBIAN/control"

DEB_FILE="dist/PDFHero-${VERSION}-linux-x64.deb"
if command -v dpkg-deb >/dev/null 2>&1; then
  dpkg-deb --build --root-owner-group "$DEB_ROOT" "$DEB_FILE" >/dev/null
else
  echo "dpkg-deb not found; install dpkg (dpkg-dev) to build the .deb" >&2
  exit 1
fi
echo "Built $DEB_FILE"

# ---------------------------------------------------------------------------
# AppImage
# ---------------------------------------------------------------------------
if [ "${SKIP_APPIMAGE:-0}" = "1" ]; then
  echo "Skipping AppImage (SKIP_APPIMAGE=1)"
else
  step "Building the AppImage"
  APPDIR="build/PDFHero.AppDir"
  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/lib/pdfhero" \
           "$APPDIR/usr/share/applications" \
           "$APPDIR/usr/share/icons/hicolor/512x512/apps"
  cp -a "$APP/." "$APPDIR/usr/lib/pdfhero/"
  rm -f "$APPDIR/usr/lib/pdfhero/pdfhero.png"

  cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/pdfhero/pdfhero" "$@"
EOF
  chmod 755 "$APPDIR/AppRun"
  install -m 644 packaging/linux/pdfhero.desktop "$APPDIR/pdfhero.desktop"
  install -m 644 packaging/linux/pdfhero.desktop "$APPDIR/usr/share/applications/pdfhero.desktop"
  install -m 644 pdfhero/assets/icon.png "$APPDIR/pdfhero.png"
  install -m 644 pdfhero/assets/icon.png "$APPDIR/usr/share/icons/hicolor/512x512/apps/pdfhero.png"

  TOOL="${APPIMAGETOOL:-}"
  if [ -z "$TOOL" ]; then
    mkdir -p build/tools
    TOOL="build/tools/appimagetool-x86_64.AppImage"
    if [ ! -x "$TOOL" ]; then
      echo "Downloading appimagetool..."
      curl -fsSL -o "$TOOL" "$APPIMAGETOOL_URL"
      chmod +x "$TOOL"
    fi
  fi
  APPIMAGE_FILE="dist/PDFHero-${VERSION}-linux-x64.AppImage"
  # --appimage-extract-and-run works without FUSE (CI containers, Docker, ...).
  ARCH=x86_64 "$TOOL" --appimage-extract-and-run "$APPDIR" "$APPIMAGE_FILE"
  chmod +x "$APPIMAGE_FILE"
  echo "Built $APPIMAGE_FILE"
fi

step "Linux artifacts"
ls -lh dist/*.deb dist/*.AppImage 2>/dev/null || ls -lh dist/*.deb
