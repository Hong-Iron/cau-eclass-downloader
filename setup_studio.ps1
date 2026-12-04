# 강의 노트 설치 (Windows 10/11, 64비트). setup_studio.bat 을 더블클릭하거나 install.ps1 로 실행됩니다.
# 관리자 권한 없이 설치합니다:
#   uv와 Python, 앱 환경(venv), 받아 적기 환경(stt-venv: PyTorch, ffmpeg, Windows 문자 인식),
#   한국어 음성 인식 모델(약 4.7GB), 바탕 화면과 시작 메뉴의 '강의 노트' 바로 가기.
#   선택: 앱 안에서 Claude에게 묻기 위한 Claude Code와 로그인.
# 다시 실행해도 됩니다. 끝난 단계는 건너뛰고 앱을 새로 고칩니다.
#
#   -Yes          모든 질문에 기본값으로 답함 (질문 없음)
#   -NoClaude     Claude Code 건너뜀
#   -WithClaude   묻지 않고 Claude Code 설치 (로그인은 하지 않음)
#   -NoOpen       끝난 뒤 앱을 열지 않음
# 이 파일은 UTF-8(BOM)으로 저장해야 Windows PowerShell 5.1에서 한글이 깨지지 않습니다.
param([switch]$Yes, [switch]$NoClaude, [switch]$WithClaude, [switch]$NoOpen)

# "Continue": in Windows PowerShell 5.1 a native program writing to stderr would otherwise stop the
# script. Every step checks $LASTEXITCODE instead.
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONUTF8 = "1"
Set-Location $PSScriptRoot
$Root = $PSScriptRoot
if ($env:CI) { $Yes = $true }

function Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }
function Fail($text) {
    Write-Host ""
    Write-Host "설치하지 못했습니다: $text" -ForegroundColor Red
    Write-Host "다시 실행하면 끝난 단계는 건너뛰고 이어서 설치합니다."
    if (-not $Yes) { Read-Host "Enter를 누르면 닫힙니다" | Out-Null }
    exit 1
}
function Check($what) { if ($LASTEXITCODE -ne 0) { Fail $what } }
function Ask($question, $default) {
    if ($Yes) { return $default -eq "y" }
    $hint = if ($default -eq "y") { "Y/n" } else { "y/N" }
    $r = Read-Host "$question [$hint]"
    if (-not $r) { $r = $default }
    return $r -match "^[Yy]"
}

if (-not [Environment]::Is64BitOperatingSystem) { Fail "64비트 Windows가 필요합니다." }
Write-Host "강의 노트 설치를 시작합니다. 처음에는 모델을 받느라 10~30분쯤 걸립니다."

Step "1/6 uv (Python 설치 도구)"
$env:Path = "$HOME\.local\bin;$env:Path"
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    $env:UV_NO_MODIFY_PATH = "1"
    & powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
    Check "uv 설치 (인터넷 연결을 확인하세요)"
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { Fail "uv를 찾지 못했습니다" }
Write-Host "uv 준비됨"

Step "2/6 앱 환경"
if (-not (Test-Path "venv\Scripts\python.exe")) { & uv venv -q --python 3.12 venv; Check "venv 만들기" }
& uv pip install -q --python "venv\Scripts\python.exe" -r requirements.txt -r requirements-studio.txt
Check "앱 패키지 설치"
Write-Host "앱 환경 준비됨"

Step "3/6 받아 적기 환경 (PyTorch, ffmpeg, 문자 인식)"
if (-not (Test-Path "stt-venv\Scripts\python.exe")) { & uv venv -q --python 3.12 stt-venv; Check "stt-venv 만들기" }
# --torch-backend auto: the NVIDIA (CUDA) build when this PC has an NVIDIA GPU, otherwise the CPU build
& uv pip install -q --python "stt-venv\Scripts\python.exe" --torch-backend auto torch -r requirements-stt-windows.txt
Check "음성 인식 패키지 설치"
$gpu = & "stt-venv\Scripts\python.exe" -c "import torch; print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else '')"
Check "PyTorch 확인"
if ($gpu) { Write-Host "NVIDIA 그래픽카드로 받아 적습니다: $gpu" }
else { Write-Host "그래픽카드 가속 없이 CPU로 받아 적습니다. 강의 길이보다 오래 걸릴 수 있습니다." }
$ocr = & "stt-venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, 'studio'); import ocr; print('ko' if ocr.available() else '')"
if (-not $ocr) {
    Write-Host "Windows 문자 인식을 쓸 수 없어 슬라이드 글자 찾기는 빠집니다. (설정 > 시간 및 언어 > 언어에서 한국어를 추가하면 쓸 수 있습니다)"
}

Step "4/6 한국어 음성 인식 모델 (약 4.7GB, 처음 한 번만)"
$model = "models\qwen3_asr_1.7b_ko"
if ((Test-Path "$model\model.safetensors") -and (Test-Path "$model\tokenizer.json")) {
    Write-Host "이미 받아 두었습니다"
} else {
    & "stt-venv\Scripts\hf.exe" download TeamUNIVA/qwen3_asr_1.7b_ko --local-dir $model
    Check "모델 받기 (인터넷 연결을 확인하세요. 다시 실행하면 이어서 받습니다)"
}

Step "5/6 Claude에게 묻기 (선택)"
Write-Host "앱 안에서 강의 내용을 Claude에게 물으려면 Claude Code와 Claude 계정(Pro 이상 요금제)이 필요합니다."
Write-Host "건너뛰어도 강의 받기, 문서 만들기, 찾기, PDF 저장은 모두 쓸 수 있습니다."
$claude = "$HOME\.local\bin\claude.exe"
if (-not (Test-Path $claude)) {
    $found = Get-Command claude -ErrorAction SilentlyContinue
    if ($found) { $claude = $found.Source }
}
if ($NoClaude) {
    Write-Host "건너뜀"
} elseif ((Test-Path $claude) -or $WithClaude -or (Ask "Claude Code를 설치할까요?" "n")) {
    if (-not (Test-Path $claude)) {
        & powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex"
        $claude = "$HOME\.local\bin\claude.exe"
    }
    if (Test-Path $claude) {
        $status = (& $claude auth status 2>$null) -join ""
        if ($status -match '"loggedIn":\s*true') {
            Write-Host "Claude Code에 로그인되어 있습니다"
        } elseif ($Yes) {
            Write-Host "Claude Code 로그인은 나중에: PowerShell에서 claude auth login"
        } elseif (Ask "지금 Claude 계정으로 로그인할까요? (브라우저가 열립니다)" "y") {
            & $claude auth login
            if ($LASTEXITCODE -ne 0) { Write-Host "로그인하지 못했습니다. 나중에 PowerShell에서 claude auth login 을 실행하세요." }
        }
    } else {
        Write-Host "Claude Code를 설치하지 못했습니다. 나중에 이 설치 파일을 다시 실행하세요."
    }
} else {
    Write-Host "건너뜀. 나중에 쓰려면 이 설치 파일을 다시 실행하세요."
}

Step "6/6 바로 가기 만들기"
$shell = New-Object -ComObject WScript.Shell
$made = 0
foreach ($place in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    if (-not $place -or -not (Test-Path $place)) { continue }
    try {
        # WScript.Shell saves only names in the local code page, so save in English and rename after
        $tmp = Join-Path $place "LectureNotes.lnk"
        $link = $shell.CreateShortcut($tmp)
        $link.TargetPath = Join-Path $Root "venv\Scripts\pythonw.exe"
        $link.Arguments = "`"$(Join-Path $Root 'eclass_studio.py')`""
        $link.WorkingDirectory = $Root
        $link.IconLocation = Join-Path $Root "studio\web\logo.ico"
        $link.Description = "Lecture Notes"
        $link.Save()
        Move-Item -Force -LiteralPath $tmp -Destination (Join-Path $place "강의 노트.lnk")
        $made++
    } catch {
        Write-Host "바로 가기를 만들지 못했습니다 ($place): $($_.Exception.Message)"
    }
}
if ($made -gt 0) { Write-Host "바탕 화면과 시작 메뉴에 '강의 노트' 바로 가기를 만들었습니다." }
else { Write-Host "바로 가기 대신 $Root\run_studio.bat 으로 실행하세요." }

Write-Host ""
Write-Host "설치 완료! 데이터(받은 영상, 문서)는 $Root 안에 저장됩니다." -ForegroundColor Green
if (-not $NoOpen -and -not $Yes) {
    Start-Process -FilePath (Join-Path $Root "venv\Scripts\pythonw.exe") -ArgumentList "`"$(Join-Path $Root 'eclass_studio.py')`"" -WorkingDirectory $Root
    Read-Host "Enter를 누르면 이 창을 닫습니다" | Out-Null
}
exit 0
