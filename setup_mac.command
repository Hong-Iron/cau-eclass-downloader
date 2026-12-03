#!/bin/bash
# One-time setup for macOS: creates a private Python environment and installs what the app needs.
cd "$(dirname "$0")" || exit 1

pause() { echo; read -n 1 -s -r -p "아무 키나 누르면 닫힙니다."; echo; }

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3가 설치되어 있지 않습니다."
  echo "https://www.python.org/downloads/ 에서 설치한 뒤 이 파일을 다시 실행하세요."
  pause; exit 1
fi

if ! python3 -c "import tkinter" >/dev/null 2>&1; then
  echo "이 Python에는 창(tkinter) 기능이 없습니다."
  echo "https://www.python.org/downloads/ 의 공식 설치 파일로 Python을 설치한 뒤 다시 실행하세요."
  pause; exit 1
fi

if ! { [ -d "/Applications/Google Chrome.app" ] || [ -d "/Applications/Microsoft Edge.app" ]; }; then
  echo "주의: Google Chrome(또는 Microsoft Edge)이 보이지 않습니다. 로그인 창을 띄우려면 필요합니다."
  echo "https://www.google.com/chrome/ 에서 설치해 주세요."
fi

echo "설치 중입니다. 몇 분 걸릴 수 있습니다..."
python3 -m venv venv && ./venv/bin/python -m pip install --upgrade pip && ./venv/bin/pip install -r requirements.txt
if [ $? -ne 0 ]; then echo "설치에 실패했습니다. 위 메시지를 확인하세요."; pause; exit 1; fi

echo
echo "설치 완료! 이제 run_mac.command 를 더블클릭해서 실행하세요."
pause
