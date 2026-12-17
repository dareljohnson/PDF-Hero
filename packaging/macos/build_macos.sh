#!/usr/bin/env bash
# Build PDFHero for macOS (Intel x86_64) as a .app bundle and a .dmg disk image.
#
# Run this on an Intel Mac (or GitHub's macos-15-intel runner):
#   chmod +x packaging/macos/build_macos.sh
#   ./packaging/macos/build_macos.sh
#
# Outputs:
#   dist/PDFHero.app
#   dist/PDFHero-<version>-macos-x64.dmg   (drag PDFHero to Applications)
#   dist/PDFHero-<version>-macos-x64.zip   (plain zipped app bundle)
#
# The bundle declares itself as a PDF viewer (CFBundleDocumentTypes /
# LSHandlerRank) and is registered with LaunchServices.  macOS requires the
# user to confirm a default-handler change, so the app guides them through
# Finder's Get Info > Open With > Change All... flow.
#
# Note: the build is ad-hoc signed (codesign --sign -).  It is not notarized,
# so on first launch macOS may ask you to confirm opening an app downloaded
# from the internet (System Settings > Privacy & Security > Open Anyway, or
# right-click > Open).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-python3}"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' pdfhero/__init__.py | head -1)"
VERSION="${VERSION:-1.0.0}"
BUNDLE_ID="com.dareljohnson.pdfhero"
PLIST_BUDDY="/usr/libexec/PlistBuddy"

step() { printf '\n==> %s\n' "$1"; }

if [ "$(uname -s)" != "Darwin" ]; then
  echo "This script must run on macOS (use the GitHub Actions workflow or an Intel Mac)." >&2
  exit 1
fi

step "Building PDFHero $VERSION for macOS ($(uname -m)) with $PYTHON"
if [ "${SKIP_DEPS:-0}" != "1" ]; then
  "$PYTHON" -m pip install --disable-pip-version-check -q -r requirements-dev.txt
fi

"$PYTHON" scripts/make_icon.py

step "Cleaning previous build output"
rm -rf build dist
mkdir -p build dist

step "Packaging the app bundle with flet pack (PyInstaller)"
"$PYTHON" -c "from flet.cli import main; main()" pack run.py \
  --name PDFHero \
  --icon pdfhero/assets/icon.icns \
  --bundle-id "$BUNDLE_ID" \
  --product-name PDFHero \
  --product-version "$VERSION" \
  --copyright "AGPL-3.0-or-later" \
  --add-data "pdfhero/assets:pdfhero/assets" \
  -y

APP="dist/PDFHero.app"
if [ ! -d "$APP" ]; then
  echo "Build failed: $APP was not produced. Contents of dist/:" >&2
  ls -la dist >&2
  exit 1
fi
PLIST="$APP/Contents/Info.plist"
[ -f "$PLIST" ] || { echo "Missing $PLIST" >&2; exit 1; }

step "Declaring PDF document support in Info.plist"
plist_set() {
  # plist_set KEY TYPE VALUE  (works whether or not KEY already exists)
  "$PLIST_BUDDY" -c "Set :$1 $3" "$PLIST" >/dev/null 2>&1 || "$PLIST_BUDDY" -c "Add :$1 $2 $3" "$PLIST"
}
"$PLIST_BUDDY" -c "Delete :CFBundleDocumentTypes" "$PLIST" >/dev/null 2>&1 || true
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes array" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0 dict" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0:CFBundleTypeName string PDF Document" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0:CFBundleTypeRole string Viewer" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0:LSHandlerRank string Default" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes array" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0:LSItemContentTypes:0 string com.adobe.pdf" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0:CFBundleTypeExtensions array" "$PLIST"
"$PLIST_BUDDY" -c "Add :CFBundleDocumentTypes:0:CFBundleTypeExtensions:0 string pdf" "$PLIST"
plist_set CFBundleDisplayName string "PDFHero"
plist_set CFBundleName string "PDFHero"
plist_set CFBundleIdentifier string "$BUNDLE_ID"
plist_set CFBundleShortVersionString string "$VERSION"
plist_set CFBundleVersion string "$VERSION"
plist_set LSMinimumSystemVersion string "11.0"
plist_set NSHighResolutionCapable bool true
plist_set NSRequiresAquaSystemAppearance bool false

step "Signing (ad-hoc) and registering with LaunchServices"
codesign --force --deep --sign - "$APP"
LSREGISTER="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
if [ -x "$LSREGISTER" ]; then
  "$LSREGISTER" -f "$APP" || true
fi

step "Creating the DMG disk image"
STAGE="build/dmg"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/PDFHero.app"
ln -s /Applications "$STAGE/Applications"
cp LICENSE "$STAGE/LICENSE.txt"
cp README.md "$STAGE/README.md" 2>/dev/null || true

DMG="dist/PDFHero-${VERSION}-macos-x64.dmg"
rm -f "$DMG"
hdiutil create -volname "PDFHero $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG" >/dev/null
echo "Built $DMG"

step "Creating a zipped app bundle"
ZIP="dist/PDFHero-${VERSION}-macos-x64.zip"
rm -f "$ZIP"
( cd dist && ditto -c -k --sequesterRsrc --keepParent "PDFHero.app" "PDFHero-${VERSION}-macos-x64.zip" )
echo "Built $ZIP"

step "macOS artifacts"
ls -lh "$DMG" "$ZIP"
