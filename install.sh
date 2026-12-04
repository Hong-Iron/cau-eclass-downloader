#!/bin/bash
# 강의 노트 설치 (Mac, Apple Silicon). Terminal에 이 한 줄을 붙여 넣으세요:
#
#   curl -fsSL https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.sh | bash
#
# The latest code goes to ~/LectureNotes (set LECTURE_NOTES_DIR for another folder), then
# setup_studio.command installs everything else. Running it again updates the app and keeps
# your lectures, documents and settings: they are not part of the download.
set -euo pipefail

REPO="Hong-Iron/cau-eclass-downloader"
BRANCH="${LECTURE_NOTES_BRANCH:-main}"
DIR="${LECTURE_NOTES_DIR:-$HOME/LectureNotes}"

[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || {
  echo "강의 노트는 Apple Silicon(M1 이상) Mac에서만 동작합니다. Windows는 install.ps1을 쓰세요."; exit 1; }

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
if [ -n "${LECTURE_NOTES_SOURCE:-}" ]; then      # a local copy (for testing the installer)
  src="$LECTURE_NOTES_SOURCE"
else
  echo "강의 노트 받는 중 ($REPO, $BRANCH)"
  curl -fsSL "https://codeload.github.com/$REPO/zip/refs/heads/$BRANCH" -o "$tmp/app.zip"
  unzip -q "$tmp/app.zip" -d "$tmp"
  src="$(find "$tmp" -mindepth 1 -maxdepth 1 -type d | head -1)"
fi
mkdir -p "$DIR"
# copy over the old version; your downloads, documents and settings are not in the download
rsync -a --exclude ".git" "$src"/ "$DIR"/
chmod +x "$DIR"/*.command
echo "설치 위치: $DIR"

if [ ! -t 0 ] && (: < /dev/tty) 2>/dev/null; then
  exec bash "$DIR/setup_studio.command" "$@" < /dev/tty   # piped from curl: ask questions on the terminal
else
  exec bash "$DIR/setup_studio.command" "$@"
fi
