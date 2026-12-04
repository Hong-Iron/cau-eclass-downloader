<p align="center">
  <img src="studio/web/logo.png" width="96" height="96" alt="">
</p>

<h1 align="center">강의 노트 · CAU e-class</h1>

<p align="center">
  중앙대학교 e-class 강의 영상을 받아, <b>슬라이드마다 화면과 그때 교수님이 한 말</b>을 나란히 읽는 문서로 만듭니다.<br>
  시각을 누르면 그 부분부터 영상이 나오고, 모든 강의에서 찾고, Claude에게 물어볼 수 있습니다.
</p>

<p align="center">
  <a href="#설치-한-줄">설치</a> ·
  <a href="#사용법">사용법</a> ·
  <a href="#claude에게-묻기-선택">Claude에게 묻기</a> ·
  <a href="#영상만-받기-e-class-영상-다운로더">영상만 받기</a> ·
  <a href="#주의사항">주의사항</a>
</p>

![강의 노트: 슬라이드와 그때 한 말을 나란히 읽는 화면](docs/screenshots/document.png)

> 비공식 도구입니다. 중앙대학교 및 e-class 운영사와 관계가 없습니다.
> 사용 전에 [주의사항](#주의사항)을 꼭 읽어 주세요. 이 README의 화면은 설명용으로 만든 데모 강의입니다.

**Mac(Apple Silicon)과 Windows 10/11**에서 동작합니다. 받아 적기와 슬라이드 글자 읽기는 내 컴퓨터 안에서만 하고, 아이디·비밀번호는 읽거나 저장하지 않습니다. 학과와 상관없이 e-class에 영상이 올라오는 과목이면 쓸 수 있습니다.

## 설치 (한 줄)

아래 한 줄이 앱, 파이썬, ffmpeg, 한국어 음성 인식 모델(약 4.7GB)을 설치하고 앱 바로 가기를 만듭니다. 원하면 앱 안에서 Claude에게 묻기 위한 Claude Code 설치와 로그인까지 이어서 합니다. 관리자 권한은 필요 없습니다.

**설치 파일로 (더블클릭)**

| | 받기 | 실행 |
|---|---|---|
| Windows 10/11 (64비트) | [LectureNotes-Setup-Windows.exe](https://github.com/Hong-Iron/cau-eclass-downloader/releases/latest/download/LectureNotes-Setup-Windows.exe) | 더블클릭. “Windows의 PC 보호”가 뜨면 **추가 정보 → 실행** |
| Mac (Apple Silicon, M1 이상) | [LectureNotes-Setup-Mac.zip](https://github.com/Hong-Iron/cau-eclass-downloader/releases/latest/download/LectureNotes-Setup-Mac.zip) | 압축을 풀고 **강의 노트 설치** 열기. 확인할 수 없다는 경고가 뜨면 **시스템 설정 → 개인정보 보호 및 보안 → 그래도 열기**, 터미널 제어를 물으면 **허용** |

설치 파일은 코드 서명이 없어서 처음 열 때 경고가 나옵니다. 하는 일은 아래 한 줄과 똑같습니다(창을 열어 그 줄을 실행). 경고가 꺼려지면 아래 한 줄을 쓰세요.

**또는 한 줄로**

**Mac (Apple Silicon, M1 이상):** 터미널에 붙여 넣기

```bash
curl -fsSL https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.sh | bash
```

**Windows 10/11 (64비트):** PowerShell에 붙여 넣기

```powershell
irm https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.ps1 | iex
```

- 사용자 폴더의 `LectureNotes`에 설치되고, 받은 영상과 문서도 그 안에 저장됩니다. 같은 줄을 다시 실행하면 새 버전으로 바뀌고, 받은 영상·문서·설정은 그대로 남습니다.
- 끝나면 Mac은 응용 프로그램 폴더(Spotlight에서 '강의 노트'), Windows는 바탕 화면과 시작 메뉴에 **강의 노트**가 생깁니다.
- 설치 파일과 한 줄 설치는 모두 GitHub의 최신 코드를 받아 설치합니다. 설치 파일은 `installer/`에서 GitHub Actions(`.github/workflows/installers.yml`)가 만들고, Windows 설치 파일은 매번 새 Windows에서 실제로 실행해 확인합니다.
- ZIP으로 받았다면 압축을 풀고 Mac은 `setup_studio.command`(Control-클릭 → 열기), Windows는 `setup_studio.bat`을 실행해도 같습니다.
- Windows에서 받아 적기는 NVIDIA 그래픽카드가 있으면 그것으로, 없으면 CPU로 합니다. CPU로는 강의 길이보다 오래 걸릴 수 있습니다.
- 처음 쓰는 컴퓨터에서 Windows 설치 전 과정은 GitHub Actions(`.github/workflows/studio-windows.yml`)가 매번 확인합니다.

## 사용법

### 1. 로그인하고 강의 목록 받기

**강의 노트**를 열고 왼쪽 위 **e-class 로그인**을 누릅니다. Chrome 창이 뜨면 **그 창에서 직접** e-class에 로그인하세요. 로그인이 확인되면 수강 중인(또는 수강했던) 과목의 강의 목록을 가져옵니다(2분쯤). 다음부터는 **강의 목록 새로 받기**만 누르면 되고, 세션이 끝났을 때만 다시 로그인 창이 뜹니다.

왼쪽에서 학기와 과목을 고르면 주차별 강의가 나옵니다. 강의마다 상태가 표시됩니다: **받기 전** → **영상 받음** → **문서 있음**.

### 2. 문서 만들기

강의를 누르고 **문서 만들기**를 누르면 네 단계가 차례로 진행됩니다.

1. **로그인** 확인 → 2. **영상 받기** → 3. **키프레임**(슬라이드가 바뀌는 순간마다 1280×720 화면을 뽑고 슬라이드 글자를 읽음) → 4. **글로 옮기기**(한국어 음성 인식)

그 전에 **전공 용어** 칸에 이 강의에 나올 용어를 쉼표로 넣어 두면(예: 체크섬, 단편화) 그 용어를 더 잘 받아 적습니다.

시간은 M 시리즈 Mac에서 55분 강의 하나에 15분 안팎입니다. 만드는 동안 다른 강의의 **문서 만들기**를 누르면 대기열에 들어가 차례로 만들어지고, 왼쪽의 **문서 없는 강의 모두 만들기**로 과목 전체를 한 번에 넣을 수 있습니다. 작업 중에는 컴퓨터가 잠들지 않고, 하나씩 끝날 때마다 알림이 옵니다. 영상만 필요하면 **영상만 받기**를 누르세요.

### 3. 읽고 듣기

슬라이드마다 화면(손글씨 포함)과 그 슬라이드를 띄워 둔 동안 한 말이 시각과 함께 놓입니다. 시각이나 **이 슬라이드부터 재생**을 누르면 받아 둔 영상이 그 부분부터 작은 창으로 나오고, 지금 듣는 문단에 형광펜이 칠해집니다. 영상 창은 끌어서 옮기거나 크기를 바꿀 수 있고, 스페이스로 재생과 멈춤을 바꿉니다.

![시각을 누르면 그 부분부터 영상이 나오고 듣는 문단이 칠해진다](docs/screenshots/player.png)

### 4. 모든 강의에서 찾기

위쪽 찾기 칸(Mac ⌘F, Windows Ctrl+F)은 **모든 강의**의 받아 적은 말과 슬라이드 글자에서 찾습니다. 띄어쓰기는 무시합니다. 음성 인식은 영어 용어를 한글로 적기도 해서(CIDR → 사이더) 슬라이드 글자도 함께 찾습니다. 결과를 누르면 그 강의의 그 부분으로 갑니다.

![찾기: 여러 강의의 슬라이드 글자와 받아 적은 말에서 찾은 결과](docs/screenshots/search.png)

### 5. 틀린 글 고치기, PDF로 저장

- **고치기:** 음성 인식이라 전공 용어가 틀리기도 합니다. 문단 위에 마우스를 올려 **고치기**를 누르고 바로잡은 뒤 ⌘Enter(Windows Ctrl+Enter)로 저장합니다. 고친 문단에는 **고침** 표시가 붙고, 처음 받아 적은 글은 따로 남아 **처음 글로 되돌리기**로 돌아갈 수 있습니다. 문서를 **다시 만들기** 하면 고친 글은 사라집니다.
- **PDF로 저장:** 출력용 A4 PDF를 만듭니다. 슬라이드 한 장이 한 쪽 위에, 그때 한 말이 아래에 시각과 함께 들어갑니다. Chrome이 필요합니다.

### 6. Claude에게 묻기

오른쪽 위 **Claude에게 묻기**를 누르고 “이 슬라이드 기준으로 설명해 줘”, “이 강의 핵심만 정리해 줘”처럼 물어보세요. Claude가 지금 보는 강의와 슬라이드(손글씨 포함)를 직접 읽고 답하며, 답 속 시각을 누르면 그 부분부터 재생됩니다. **지난 대화**에서 예전 대화를 다시 열어 이어 물을 수 있고, **새 대화**로 새로 시작합니다. 준비 방법은 [Claude에게 묻기](#claude에게-묻기-선택)에 있습니다.

![Claude에게 묻기: 슬라이드를 근거로 답하고 시각을 붙인다](docs/screenshots/claude.png)

### 7. 설정

왼쪽 아래 **설정**에서 고릅니다.

- **테마:** 종이(기본), 라일락, 숲, 밤
- **문서 모양:** 슬라이드 아래 글(기본), 슬라이드 옆에 글, 창 크기에 맞춤, 슬라이드만 모아보기, 글만 읽기
- **강의 목록**(왼쪽, 오른쪽, 숨기기)과 **영상**(띄우기, 오른쪽에 고정, 위에 고정) 위치
- **답하는 모델:** Sonnet(기본), Opus, Haiku
- **Claude 데스크톱 앱 연결**

강의 목록, 영상, Claude 창, 슬라이드와 글 사이 경계는 끌어서 크기를 바꿀 수 있고, 고른 배치와 크기는 다음에 켜도 유지됩니다.

<table>
  <tr>
    <td width="50%"><img src="docs/screenshots/settings.png" alt="설정: 테마, 화면 배치, 답하는 모델"></td>
    <td width="50%"><img src="docs/screenshots/night.png" alt="밤 테마"></td>
  </tr>
  <tr>
    <td align="center">설정</td>
    <td align="center">밤 테마</td>
  </tr>
</table>

### 파일은 어디에

모두 설치 폴더(사용자 폴더의 `LectureNotes`) 안에 있습니다.

| 폴더·파일 | 내용 |
|---|---|
| `eclass_downloads/` | 받은 영상 (학기/과목/주차) |
| `eclass_documents/` | 강의 문서 (슬라이드 그림, 받아 적은 글, 고친 글) |
| `ask_history.json` | Claude와 나눈 대화 (최근 200개) |
| `.browser_profile/`, `videos.json` | 로그인 세션과 내 수강 목록. **다른 사람에게 보내지 마세요** |

## 영상만 받기 (e-class 영상 다운로더)

강의 노트 없이 영상만 받는 가벼운 프로그램도 있습니다. 학기 → 과목 → 주차 순서로 펼쳐지는 목록에서 체크박스로 고르면 됩니다.

### 이럴 때 쓰세요

- 학기가 끝나기 전에 들은 강의 영상을 개인 학습용으로 보관하고 싶을 때
- 인터넷이 불안정한 곳에서 오프라인으로 보고 싶을 때

### 설치

#### Windows (Python 필요 없음)

1. [Releases](../../releases)에서 `eclass-downloader-windows.zip`을 받습니다.
2. 압축을 풀고 **쓰기 가능한 폴더**(바탕화면, 문서 등)에 둡니다. `Program Files` 안은 피하세요.
3. `eclass-downloader.exe`를 실행합니다.

Windows가 "알 수 없는 앱" 경고를 띄우면 *추가 정보 → 실행*을 누르세요. 코드 서명이 없는 프로그램이라 나오는 경고입니다.
Google Chrome 또는 Microsoft Edge가 설치되어 있어야 합니다(Windows 10/11에는 Edge가 기본으로 있습니다).

#### macOS

1. [Python](https://www.python.org/downloads/)(공식 설치 파일)과 [Google Chrome](https://www.google.com/chrome/)을 설치합니다.
2. 이 저장소를 내려받아 압축을 풉니다(Code → Download ZIP).
3. `setup_mac.command`를 **한 번만** 더블클릭해서 설치합니다.
4. 이후에는 `run_mac.command`를 더블클릭하면 실행됩니다.

"확인되지 않은 개발자" 경고가 뜨면 파일을 우클릭 → *열기*를 누르세요. 더블클릭이 안 되면 터미널에서 `chmod +x *.command`를 한 번 실행하세요.

#### 소스에서 직접 실행 (macOS / Windows / Linux)

```bash
python -m venv venv
venv/bin/pip install -r requirements.txt     # Windows: venv\Scripts\pip ...
venv/bin/python eclass_gui.py
```

Windows에서 소스로 실행하려면 `setup_windows.bat` → `run_windows.bat`을 쓰면 됩니다.

### 다운로더 사용법

1. 프로그램을 열고 오른쪽 위 **목록 갱신**을 누릅니다.
2. 처음에는 Chrome(또는 Edge) 창이 뜹니다. **그 창에서 직접 e-class에 로그인**하세요. 로그인이 확인되면 창은 자동으로 진행되고, 약 2분 안에 영상 목록을 가져옵니다.
3. 목록에서 받을 영상을 체크합니다. 학기·과목·주차를 누르면 그 아래 전체가 선택됩니다.
4. **다운로드**를 누릅니다. 이미 받은 영상은 건너뜁니다. **중지**로 멈출 수 있습니다.

다음부터는 로그인 창 없이 갱신됩니다(세션이 만료되면 다시 로그인 창이 뜹니다).

#### 저장 위치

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

### 받을 수 없는 영상

받을 수 있는 건 **내 계정으로 e-class에서 볼 수 있는 영상**뿐입니다.

- 열람 기간이 끝나 학교가 숨긴 영상은 목록에 나오지 않습니다.
- Zoom 녹화, YouTube 같은 **외부 링크**로 올라온 영상은 지원하지 않습니다.
- 서버에서 삭제된 영상은 "실패"로 표시됩니다.
- 영상 파일이 아닌 자료(PDF, 첨부파일)는 받지 않습니다.

## 개인정보와 보안

- 아이디·비밀번호는 이 프로그램이 읽거나 저장하지 않습니다. 로그인은 브라우저 창에서 직접 합니다.
- 로그인 세션은 프로그램 옆 `.browser_profile` 폴더(전용 브라우저 프로필)에 남습니다. **이 폴더와 `videos.json`(내 수강 목록)은 다른 사람에게 보내지 마세요.** 이 저장소의 `.gitignore`는 둘 다 올라가지 않도록 막아 둡니다.
- 평소 쓰는 Chrome의 프로필·쿠키는 건드리지 않습니다.
- 모든 요청은 e-class 서버와 영상 서버로만 갑니다. 외부로 보내는 데이터는 없습니다. 예외로 **강의 노트** 앱은 시작할 때 GitHub에 최신 버전 번호를 묻고(개인 정보는 보내지 않습니다), Claude에게 물을 때(앱 안에서 또는 연결한 Claude 앱에서) Claude가 읽은 강의의 글과 슬라이드가 Anthropic으로 전송됩니다.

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

## 강의 노트가 하는 일

설치는 [한 줄](#설치-한-줄)로 합니다. 앱 환경(`venv`), 받아 적기 환경(`stt-venv`), 한국어 음성 인식 모델 [TeamUNIVA/qwen3_asr_1.7b_ko](https://huggingface.co/TeamUNIVA/qwen3_asr_1.7b_ko)(`models/qwen3_asr_1.7b_ko/`)를 차례로 설치하고, 다시 실행해도 끝난 단계는 건너뜁니다.

- **슬라이드 나누기:** 영상에서 화면이 바뀌는 순간을 찾아 슬라이드마다 1280×720 키프레임을 남깁니다. 펜으로 쓰기만 한 것은 같은 슬라이드로, 제목이 같아도 본문이 바뀌면 새 슬라이드로 봅니다.
- **슬라이드 글자:** Mac은 Vision, Windows는 Windows 문자 인식으로 읽습니다. 찾기와 Claude가 씁니다.
- **받아 적기:** 같은 모델을 Mac에서는 MLX, Windows에서는 PyTorch(`qwen-asr`, NVIDIA 그래픽카드가 있으면 CUDA)로 돌립니다. 문서 만들기 전에 넣은 **전공 용어**를 힌트로 줍니다.

받아 적기와 슬라이드 글자 읽기는 내 컴퓨터 안에서만 이루어집니다. 음성 인식 결과에는 오류가 있을 수 있습니다.

### Claude에게 묻기 (선택)

두 가지 방법이 있고, 둘 다 API 키가 필요 없습니다. Claude는 강의 목록 보기, 받아 적은 글 읽기, 슬라이드 보기, 찾기만 할 수 있고 아무것도 바꾸지 않습니다.

1. **앱 안에서:** 오른쪽 위 **Claude에게 묻기**. [한 줄 설치](#설치-한-줄)에서 Claude Code 설치와 로그인을 고르면 바로 쓸 수 있습니다. 건너뛰었다면 [Claude Code](https://docs.claude.com/en/docs/claude-code/setup)를 설치하고 터미널(Windows는 PowerShell)에서 `claude`를 한 번 실행해 로그인하세요. Claude Pro 이상 요금제나 Anthropic Console 계정이 필요합니다. 그러면 앱이 그 Claude Code를 대신 실행합니다(`claude -p`, 강의 읽기 도구만 허용, 셸·파일·웹 도구는 끔). 질문은 내 Claude 요금제 사용량에서 나갑니다. 지금 보는 강의와 슬라이드를 기준으로 답하고, 답 속 시각을 누르면 그 부분부터 재생됩니다. 답하는 모델은 기본이 Sonnet이고 **설정**에서 Opus나 Haiku로 바꿀 수 있습니다(Claude Code 자체 설정은 건드리지 않습니다). 주고받은 대화는 내 컴퓨터의 `ask_history.json`에 남아 **지난 대화**에서 다시 열고 이어서 물을 수 있습니다(최근 200개, 저장소에는 올라가지 않습니다).
2. **Claude 데스크톱 앱에서:** **설정 → Claude 데스크톱 앱 연결 → Claude 앱에 연결**을 누르면 Claude 앱 설정(`claude_desktop_config.json`)에 `lecture-notes` MCP 서버가 추가됩니다. 이전 설정 파일은 `.bak`으로 남기고 다른 항목은 건드리지 않습니다. Claude 앱을 완전히 끄고(Mac ⌘Q, Windows는 알림 영역 아이콘에서 종료) 다시 켠 뒤 “강의 노트에서 컴퓨터통신 4장-8을 요약해 줘”처럼 물어보세요. 프로젝트 폴더를 옮겼다면 다시 연결해야 합니다.

Claude에게 물으면 Claude가 읽은 글과 슬라이드가 **Anthropic으로 전송됩니다.** 강의 자료의 저작권과 수업 규정을 확인하고 쓰세요. 이 기능은 내 컴퓨터에서 내 Claude 계정으로 쓰는 개인 학습용입니다.

앱을 켤 때마다 GitHub 릴리스에서 최신 버전 번호를 확인하고, 새 버전이 있으면 알려 줍니다(개인 정보는 보내지 않습니다). 설치는 자동으로 하지 않습니다. 버전 기록은 [CHANGELOG.md](CHANGELOG.md)와 앱의 **정보** 화면에 있습니다. 새 버전을 낼 때는 `studio/updates.py`의 `VERSION`과 `CHANGELOG.md`를 고친 뒤 `v` 태그로 릴리스합니다.

## 개발

- `eclass_gui.py` — 화면(트리 + 다운로드)
- `eclass_refresh.py` — 로그인된 브라우저로 영상 목록 수집 → `videos.json`
- `eclass_video_downloader.py` — 영상 주소 확인, 저장 경로 규칙, 명령줄 다운로더(`--check`로 주소만 확인)
- Windows 빌드: `.github/workflows/build-windows.yml` (GitHub Actions, 태그 `v*`를 푸시하면 Release에 올라갑니다)
- 강의 노트: `eclass_studio.py`(창) → `studio/server.py`(로컬 서버, 대기열, 찾기, 고치기, PDF), `studio/pipeline.py`(키프레임, 슬라이드 글자, 전사), `studio/ocr.py`, `studio/ask.py`(Claude Code 실행), `studio/mcp_server.py`(읽기 전용 MCP), `studio/web/`(화면)
- 설치: `install.sh`/`install.ps1`(최신 코드를 받아 아래를 실행) → `setup_studio.command`/`setup_studio.ps1`. `--yes`(`-Yes`)는 질문 없이 기본값, `--no-claude`(`-NoClaude`)는 Claude Code 건너뛰기. `LECTURE_NOTES_DIR`로 설치 폴더를 바꿀 수 있습니다.
- Windows 확인: `.github/workflows/studio-windows.yml`이 `install.ps1`로 새로 설치하고, 테스트와 `tests/smoke_windows.py`(합성 음성으로 만든 짧은 강의 → 문서, 앱 서버, Claude Code 실행)를 돌립니다.
- 테스트: `venv/bin/python -m unittest discover -s tests`, 슬라이드 감지는 `stt-venv/bin/python -m unittest discover -s tests -p "test_pipeline.py"`. 가짜 작업과 임시 폴더만 쓰고 아무것도 받거나 보내지 않습니다.

## 라이선스

[MIT](LICENSE)
