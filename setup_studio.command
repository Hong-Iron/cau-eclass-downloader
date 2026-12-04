#!/bin/bash
# 강의 노트 설치 (Mac, Apple Silicon). Double-click this file, or run install.sh.
# Installs, without Homebrew or an administrator password:
#   uv and Python, the app environment (venv), the speech environment (stt-venv, with ffmpeg),
#   the Korean speech model (about 4.7GB), and the "강의 노트" app in ~/Applications.
#   Optional: Claude Code and its sign-in, for asking Claude inside the app.
# Safe to run again: finished steps are skipped and the app is updated.
#
#   --yes         answer every question with its default (no questions)
#   --no-claude   skip Claude Code
#   --no-open     do not open the app at the end
cd "$(dirname "$0")" || exit 1
ROOT="$(pwd)"

YES=0; CLAUDE=ask; OPEN=1
for a in "$@"; do
  case "$a" in
    --yes) YES=1 ;;
    --no-claude) CLAUDE=no ;;
    --no-open) OPEN=0 ;;
  esac
done
[ -n "${CI:-}" ] && YES=1

pause() { [ "$YES" = 1 ] || { echo; read -n 1 -s -r -p "아무 키나 누르면 닫힙니다."; echo; }; }
fail() { echo; echo "설치하지 못했습니다: $1"; echo "다시 실행하면 끝난 단계는 건너뛰고 이어서 설치합니다."; pause; exit 1; }
step() { echo; echo "== $1"; }
ask() {  # ask "question" default(y/n) -> 0 for yes
  local d="$2" r
  if [ "$YES" = 1 ]; then [ "$d" = y ]; return; fi
  read -r -p "$1 [$([ "$d" = y ] && echo Y/n || echo y/N)] " r
  r="${r:-$d}"; [[ "$r" =~ ^[Yy] ]]
}

[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || fail "강의 노트는 Apple Silicon(M1 이상) Mac에서만 동작합니다."
echo "강의 노트 설치를 시작합니다. 처음에는 모델을 받느라 10~30분쯤 걸립니다."

step "1/6 uv (Python 설치 도구)"
export PATH="$HOME/.local/bin:$PATH"
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh || fail "uv 설치 (인터넷 연결을 확인하세요)"
fi
command -v uv >/dev/null 2>&1 || fail "uv를 찾지 못했습니다"
echo "uv 준비됨"

step "2/6 앱 환경"
[ -x ./venv/bin/python ] || uv venv -q --python 3.12 venv || fail "venv 만들기"
uv pip install -q --python ./venv/bin/python -r requirements.txt -r requirements-studio.txt || fail "앱 패키지 설치"
echo "앱 환경 준비됨"

step "3/6 받아 적기 환경 (ffmpeg 포함)"
[ -x ./stt-venv/bin/python ] || uv venv -q --python 3.12 stt-venv || fail "stt-venv 만들기"
uv pip install -q --python ./stt-venv/bin/python -r requirements-stt.txt || fail "음성 인식 패키지 설치"
echo "받아 적기 환경 준비됨"

step "4/6 한국어 음성 인식 모델 (약 4.7GB, 처음 한 번만)"
MODEL=models/qwen3_asr_1.7b_ko
if [ -f "$MODEL/model.safetensors" ] && [ -f "$MODEL/tokenizer.json" ]; then
  echo "이미 받아 두었습니다"
else
  ./stt-venv/bin/hf download TeamUNIVA/qwen3_asr_1.7b_ko --local-dir "$MODEL" || fail "모델 받기 (인터넷 연결을 확인하세요. 다시 실행하면 이어서 받습니다)"
fi

step "5/6 Claude에게 묻기 (선택)"
echo "앱 안에서 강의 내용을 Claude에게 물으려면 Claude Code와 Claude 계정(Pro 이상 요금제)이 필요합니다."
echo "건너뛰어도 강의 받기, 문서 만들기, 찾기, PDF 저장은 모두 쓸 수 있습니다."
CLAUDE_BIN="$(command -v claude || true)"
[ -z "$CLAUDE_BIN" ] && [ -x "$HOME/.local/bin/claude" ] && CLAUDE_BIN="$HOME/.local/bin/claude"
if [ "$CLAUDE" = no ]; then
  echo "건너뜀"
elif [ -n "$CLAUDE_BIN" ] || ask "Claude Code를 설치할까요?" n; then
  if [ -z "$CLAUDE_BIN" ]; then
    curl -fsSL https://claude.ai/install.sh | bash || echo "Claude Code를 설치하지 못했습니다. 나중에 이 설치 파일을 다시 실행하세요."
    CLAUDE_BIN="$HOME/.local/bin/claude"
  fi
  if [ -x "$CLAUDE_BIN" ]; then
    if "$CLAUDE_BIN" auth status 2>/dev/null | grep -q '"loggedIn": true'; then
      echo "Claude Code에 로그인되어 있습니다"
    elif [ "$YES" = 1 ]; then
      echo "Claude Code 로그인은 나중에: 터미널에서 claude auth login"
    elif ask "지금 Claude 계정으로 로그인할까요? (브라우저가 열립니다)" y; then
      "$CLAUDE_BIN" auth login || echo "로그인하지 못했습니다. 나중에 터미널에서 claude auth login 을 실행하세요."
    fi
  fi
else
  echo "건너뜀. 나중에 쓰려면 이 설치 파일을 다시 실행하세요."
fi

step "6/6 앱 만들기"
APP="$HOME/Applications/강의 노트.app"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cat > "$APP/Contents/MacOS/lecture-notes" <<EOF
#!/bin/bash
cd "$ROOT" || exit 1
exec ./venv/bin/python eclass_studio.py
EOF
chmod +x "$APP/Contents/MacOS/lecture-notes"
cat > "$APP/Contents/Info.plist" <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>강의 노트</string>
  <key>CFBundleDisplayName</key><string>강의 노트</string>
  <key>CFBundleIdentifier</key><string>io.github.hong-iron.lecture-notes</string>
  <key>CFBundleExecutable</key><string>lecture-notes</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
</dict></plist>
EOF
icons="$(mktemp -d)/AppIcon.iconset"; mkdir -p "$icons"
for s in 16 32 128 256 512; do
  sips -z $s $s studio/web/logo.png --out "$icons/icon_${s}x${s}.png" >/dev/null 2>&1
  sips -z $((s * 2)) $((s * 2)) studio/web/logo.png --out "$icons/icon_${s}x${s}@2x.png" >/dev/null 2>&1
done
iconutil -c icns "$icons" -o "$APP/Contents/Resources/AppIcon.icns" 2>/dev/null || true
touch "$APP"
echo "응용 프로그램 폴더(~/Applications)에 '강의 노트' 앱을 만들었습니다. Spotlight(⌘Space)에서 '강의 노트'로 찾을 수 있습니다."

if [ ! -d "/Applications/Google Chrome.app" ] && [ ! -d "$HOME/Applications/Google Chrome.app" ]; then
  echo; echo "주의: Google Chrome이 없습니다. e-class 로그인과 PDF 저장에 필요합니다: https://www.google.com/chrome/"
fi

echo
echo "설치 완료! 데이터(받은 영상, 문서)는 $ROOT 안에 저장됩니다."
if [ "$OPEN" = 1 ] && [ "$YES" = 0 ]; then
  open "$APP"
fi
pause
