#!/bin/bash
# Builds "강의 노트 설치.app": double-click and it opens Terminal and runs the one-line install
#   curl -fsSL https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.sh | bash
# Nothing is bundled; the installer downloads the latest code. Used by .github/workflows/installers.yml:
#   installer/build_mac_app.sh OUTDIR      -> OUTDIR/LectureNotes-Setup-Mac.zip
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-dist}"
mkdir -p "$OUT"
WORK="$(mktemp -d)"
APP="$WORK/강의 노트 설치.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"

cat > "$APP/Contents/MacOS/setup" <<'SCRIPT'
#!/bin/bash
# Terminal runs the installer so its questions (Claude Code, sign-in) can be answered there.
exec osascript <<'APPLESCRIPT'
tell application "Terminal"
  activate
  do script "curl -fsSL https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.sh | bash"
end tell
APPLESCRIPT
SCRIPT
chmod +x "$APP/Contents/MacOS/setup"

cat > "$APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>강의 노트 설치</string>
  <key>CFBundleDisplayName</key><string>강의 노트 설치</string>
  <key>CFBundleIdentifier</key><string>io.github.hong-iron.lecture-notes.setup</string>
  <key>CFBundleExecutable</key><string>setup</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>1.0</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSArchitecturePriority</key><array><string>arm64</string></array>
  <key>NSAppleEventsUsageDescription</key><string>터미널을 열어 강의 노트 설치 명령을 실행합니다.</string>
</dict></plist>
PLIST

icons="$WORK/AppIcon.iconset"
mkdir -p "$icons"
for s in 16 32 128 256 512; do
  sips -z $s $s studio/web/logo.png --out "$icons/icon_${s}x${s}.png" >/dev/null
  sips -z $((s * 2)) $((s * 2)) studio/web/logo.png --out "$icons/icon_${s}x${s}@2x.png" >/dev/null
done
iconutil -c icns "$icons" -o "$APP/Contents/Resources/AppIcon.icns"
codesign --force --deep -s - "$APP"          # ad hoc: seals the bundle so it is not reported as damaged
plutil -lint "$APP/Contents/Info.plist" >/dev/null
ditto -c -k --keepParent "$APP" "$OUT/LectureNotes-Setup-Mac.zip"
rm -rf "$WORK"
echo "$OUT/LectureNotes-Setup-Mac.zip"
