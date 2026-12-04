#!/bin/bash
# Opens the lecture studio window (download, transcript, keyframes, document).
cd "$(dirname "$0")" || exit 1

if [ ! -x ./venv/bin/python ] || [ ! -x ./stt-venv/bin/python ]; then
  echo "설치가 아직 끝나지 않았습니다. setup_studio.command 를 먼저 더블클릭하세요."
  read -n 1 -s -r -p "아무 키나 누르면 닫힙니다."; echo
  exit 1
fi

exec ./venv/bin/python eclass_studio.py
