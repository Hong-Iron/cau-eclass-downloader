#!/bin/bash
# Starts the downloader window (run setup_mac.command once before the first start).
cd "$(dirname "$0")" || exit 1

if [ ! -x ./venv/bin/python ]; then
  echo "먼저 setup_mac.command 를 한 번 실행해서 설치하세요."
  read -n 1 -s -r -p "아무 키나 누르면 닫힙니다."; echo
  exit 1
fi

exec ./venv/bin/python eclass_gui.py
