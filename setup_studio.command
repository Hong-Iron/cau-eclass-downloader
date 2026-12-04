#!/bin/bash
# One-time setup of the lecture studio (강의 노트) on a Mac with Apple Silicon.
# Installs: the app environment (venv), the speech environment (stt-venv), ffmpeg and
# the Korean speech model (about 4.7GB). Safe to run again: finished steps are skipped.
cd "$(dirname "$0")" || exit 1

pause() { echo; read -n 1 -s -r -p "아무 키나 누르면 닫힙니다."; echo; }
fail() { echo; echo "설치하지 못했습니다: $1"; pause; exit 1; }
step() { echo; echo "== $1"; }

[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || fail "강의 노트는 Apple Silicon(M1 이상) Mac에서만 동작합니다."

step "1/5 Homebrew와 ffmpeg"
if ! command -v brew >/dev/null 2>&1 && [ -x /opt/homebrew/bin/brew ]; then eval "$(/opt/homebrew/bin/brew shellenv)"; fi
if ! command -v ffmpeg >/dev/null 2>&1; then
  command -v brew >/dev/null 2>&1 || fail "Homebrew가 없습니다. https://brew.sh 의 안내대로 설치한 뒤 다시 실행하세요."
  brew install ffmpeg || fail "ffmpeg 설치"
fi
echo "ffmpeg 준비됨"

step "2/5 uv (Python 환경 도구)"
if ! command -v uv >/dev/null 2>&1; then
  [ -x "$HOME/.local/bin/uv" ] || { command -v brew >/dev/null 2>&1 && brew install uv; } || fail "uv 설치 (brew install uv)"
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || fail "uv를 찾지 못했습니다"

step "3/5 앱 환경 (venv)"
[ -x ./venv/bin/python ] || uv venv --python 3.12 venv || fail "venv 만들기"
uv pip install --python ./venv/bin/python -r requirements.txt -r requirements-studio.txt || fail "앱 패키지 설치"

step "4/5 받아 적기 환경 (stt-venv)"
[ -x ./stt-venv/bin/python ] || uv venv --python 3.12 stt-venv || fail "stt-venv 만들기"
uv pip install --python ./stt-venv/bin/python -r requirements-stt.txt || fail "음성 인식 패키지 설치"

step "5/5 한국어 음성 인식 모델 (약 4.7GB, 처음 한 번만)"
if [ -f models/qwen3_asr_1.7b_ko/model.safetensors ]; then
  echo "이미 받아 두었습니다"
else
  ./stt-venv/bin/hf download TeamUNIVA/qwen3_asr_1.7b_ko --local-dir models/qwen3_asr_1.7b_ko || fail "모델 받기 (인터넷 연결을 확인하세요)"
fi

if [ ! -d "/Applications/Google Chrome.app" ] && [ ! -d "/Applications/Microsoft Edge.app" ]; then
  echo; echo "주의: Google Chrome이 보이지 않습니다. e-class 로그인과 PDF 저장에 필요합니다: https://www.google.com/chrome/"
fi

echo
echo "설치 완료! 이제 run_studio.command 를 더블클릭하세요."
echo "(선택) 앱 안에서 Claude에게 물으려면 Claude Code를 설치하고 로그인하세요: curl -fsSL https://claude.ai/install.sh | bash"
pause
