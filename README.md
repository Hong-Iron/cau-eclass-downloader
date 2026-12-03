# CAU e-class 영상 다운로더

중앙대학교 e-class(`eclass3.cau.ac.kr`)에서 **내가 수강 중인(또는 수강했던) 과목의 강의 영상**을 골라서 내려받는 프로그램입니다.
학기 → 과목 → 주차 순서로 펼쳐지는 목록에서 체크박스로 고르면 됩니다.

> 비공식 도구입니다. 중앙대학교 및 e-class 운영사와 관계가 없습니다.
> 사용 전에 [주의사항](#주의사항)을 꼭 읽어 주세요.

## 이럴 때 쓰세요

- 학기가 끝나기 전에 들은 강의 영상을 개인 학습용으로 보관하고 싶을 때
- 인터넷이 불안정한 곳에서 오프라인으로 보고 싶을 때

## 설치

### Windows (Python 필요 없음)

1. [Releases](../../releases)에서 `eclass-downloader-windows.zip`을 받습니다.
2. 압축을 풀고 **쓰기 가능한 폴더**(바탕화면, 문서 등)에 둡니다. `Program Files` 안은 피하세요.
3. `eclass-downloader.exe`를 실행합니다.

Windows가 "알 수 없는 앱" 경고를 띄우면 *추가 정보 → 실행*을 누르세요. 코드 서명이 없는 프로그램이라 나오는 경고입니다.
Google Chrome 또는 Microsoft Edge가 설치되어 있어야 합니다(Windows 10/11에는 Edge가 기본으로 있습니다).

### macOS

1. [Python](https://www.python.org/downloads/)(공식 설치 파일)과 [Google Chrome](https://www.google.com/chrome/)을 설치합니다.
2. 이 저장소를 내려받아 압축을 풉니다(Code → Download ZIP).
3. `setup_mac.command`를 **한 번만** 더블클릭해서 설치합니다.
4. 이후에는 `run_mac.command`를 더블클릭하면 실행됩니다.

"확인되지 않은 개발자" 경고가 뜨면 파일을 우클릭 → *열기*를 누르세요. 더블클릭이 안 되면 터미널에서 `chmod +x *.command`를 한 번 실행하세요.

### 소스에서 직접 실행 (macOS / Windows / Linux)

```bash
python -m venv venv
venv/bin/pip install -r requirements.txt     # Windows: venv\Scripts\pip ...
venv/bin/python eclass_gui.py
```

Windows에서 소스로 실행하려면 `setup_windows.bat` → `run_windows.bat`을 쓰면 됩니다.

## 사용법

1. 프로그램을 열고 오른쪽 위 **목록 갱신**을 누릅니다.
2. 처음에는 Chrome(또는 Edge) 창이 뜹니다. **그 창에서 직접 e-class에 로그인**하세요. 로그인이 확인되면 창은 자동으로 진행되고, 약 2분 안에 영상 목록을 가져옵니다.
3. 목록에서 받을 영상을 체크합니다. 학기·과목·주차를 누르면 그 아래 전체가 선택됩니다.
4. **다운로드**를 누릅니다. 이미 받은 영상은 건너뜁니다. **중지**로 멈출 수 있습니다.

다음부터는 로그인 창 없이 갱신됩니다(세션이 만료되면 다시 로그인 창이 뜹니다).

### 저장 위치

프로그램 옆 `eclass_downloads` 폴더에 학기/과목/주차 순서로 저장됩니다.

```
eclass_downloads/
  2026년 2학기/
    ○○○ 02분반/
      1주차/
        ○○○ 02분반_1주차_1.mp4
        ○○○ 02분반_1주차_2.mp4
```

같은 주차에 영상이 여러 개면 e-class 순서대로 `_1`, `_2`가 붙습니다.

## 받을 수 없는 영상

받을 수 있는 건 **내 계정으로 e-class에서 볼 수 있는 영상**뿐입니다.

- 열람 기간이 끝나 학교가 숨긴 영상은 목록에 나오지 않습니다.
- Zoom 녹화, YouTube 같은 **외부 링크**로 올라온 영상은 지원하지 않습니다.
- 서버에서 삭제된 영상은 "실패"로 표시됩니다.
- 영상 파일이 아닌 자료(PDF, 첨부파일)는 받지 않습니다.

## 개인정보와 보안

- 아이디·비밀번호는 이 프로그램이 읽거나 저장하지 않습니다. 로그인은 브라우저 창에서 직접 합니다.
- 로그인 세션은 프로그램 옆 `.browser_profile` 폴더(전용 브라우저 프로필)에 남습니다. **이 폴더와 `videos.json`(내 수강 목록)은 다른 사람에게 보내지 마세요.** 이 저장소의 `.gitignore`는 둘 다 올라가지 않도록 막아 둡니다.
- 평소 쓰는 Chrome의 프로필·쿠키는 건드리지 않습니다.
- 모든 요청은 e-class 서버와 영상 서버로만 갑니다. 외부로 보내는 데이터는 없습니다.

## 주의사항

- **개인 학습 용도로만** 쓰세요. 강의 영상의 저작권은 교수자·학교에 있으며, 내려받은 파일을 공유하거나 재배포하면 안 됩니다.
- 학교 정책이나 e-class 이용약관이 영상 내려받기를 제한할 수 있습니다. **사용 여부와 결과에 대한 책임은 사용자에게 있습니다.**
- 영상 주소를 얻는 방식이 e-class의 공식 기능이 아니라 사이트가 내부에서 쓰는 방식을 따라가는 것이라, 학교가 사이트를 바꾸면 갑자기 동작하지 않을 수 있습니다.
- 서버에 부담을 주지 않도록 요청은 소수만 동시에 보냅니다. 임의로 늘리지 마세요.

## 문제 해결

| 증상 | 확인할 것 |
|---|---|
| 목록 갱신에서 "Chrome 또는 Edge를 실행하지 못했습니다" | Chrome/Edge 설치 여부, 갱신이 이미 실행 중인지 확인 |
| 로그인 창이 안 보임 | 다른 창 뒤에 있을 수 있습니다. 작업 표시줄/Dock을 확인하세요 |
| 로그인했는데 갱신이 안 끝남 | 5분 안에 로그인해야 합니다. 시간이 지나면 다시 목록 갱신을 누르세요 |
| 특정 영상이 "실패" | 서버에서 삭제되었거나 접근이 막힌 영상일 수 있습니다 |
| 경로가 너무 길다는 오류(Windows) | 프로그램을 `C:\eclass` 같은 짧은 경로에 두세요 |

## 강의 노트 (macOS, Apple Silicon)

로그인 → 영상 받기 → 키프레임 → 글로 옮기기를 한 창에서 하고, 슬라이드마다 화면(1280×720)과 그때 한 말을 나란히 읽는 앱입니다.

준비(한 번만):

```bash
brew install ffmpeg
venv/bin/pip install -r requirements.txt -r requirements-studio.txt
uv venv --python 3.12 stt-venv && uv pip install --python stt-venv/bin/python 'mlx-audio[stt]'
```

전사 모델 [TeamUNIVA/qwen3_asr_1.7b_ko](https://huggingface.co/TeamUNIVA/qwen3_asr_1.7b_ko)(약 4.7GB)는 `models/qwen3_asr_1.7b_ko/`에 둡니다.

실행: `run_studio.command`를 더블클릭합니다. 문서는 `eclass_documents/`에 저장되고, 시각(또는 **이 슬라이드부터 재생**)을 누르면 받아 둔 영상이 그 부분부터 나옵니다. **HTML로 저장**을 누르면 이미지가 포함된 파일 하나가 만들어집니다. 전사는 이 맥 안에서만 이루어집니다. 음성 인식 결과에는 오류가 있을 수 있습니다.

## 개발

- `eclass_gui.py` — 화면(트리 + 다운로드)
- `eclass_refresh.py` — 로그인된 브라우저로 영상 목록 수집 → `videos.json`
- `eclass_video_downloader.py` — 영상 주소 확인, 저장 경로 규칙, 명령줄 다운로더(`--check`로 주소만 확인)
- Windows 빌드: `.github/workflows/build-windows.yml` (GitHub Actions, 태그 `v*`를 푸시하면 Release에 올라갑니다)

## 라이선스

[MIT](LICENSE)
