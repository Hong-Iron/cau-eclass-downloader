# Lecture Notes installer for Windows 10/11 (64-bit). Paste this line into PowerShell:
#
#   irm https://raw.githubusercontent.com/Hong-Iron/cau-eclass-downloader/main/install.ps1 | iex
#
# The latest code goes to %USERPROFILE%\LectureNotes (set LECTURE_NOTES_DIR for another folder),
# then setup_studio.ps1 installs everything else. Running it again updates the app and keeps your
# lectures, documents and settings: they are not part of the download.
# (ASCII only on purpose: Windows PowerShell 5.1 reads scripts in the local code page.)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest is very slow with the progress bar
$Repo = "Hong-Iron/cau-eclass-downloader"
$Branch = if ($env:LECTURE_NOTES_BRANCH) { $env:LECTURE_NOTES_BRANCH } else { "main" }
$Dir = if ($env:LECTURE_NOTES_DIR) { $env:LECTURE_NOTES_DIR } else { Join-Path $HOME "LectureNotes" }

if (-not [Environment]::Is64BitOperatingSystem) { throw "Lecture Notes needs 64-bit Windows." }

$tmp = Join-Path ([IO.Path]::GetTempPath()) ("lecture-notes-" + [Guid]::NewGuid())
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    if ($env:LECTURE_NOTES_SOURCE) {   # a local copy (for testing the installer)
        $src = $env:LECTURE_NOTES_SOURCE
    } else {
        Write-Host "Downloading Lecture Notes ($Repo, $Branch)"
        $zip = Join-Path $tmp "app.zip"
        Invoke-WebRequest -UseBasicParsing "https://codeload.github.com/$Repo/zip/refs/heads/$Branch" -OutFile $zip
        # .NET directly, not Expand-Archive: Windows PowerShell started from PowerShell 7 inherits
        # its module path and loads an Expand-Archive that does not work in 5.1
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $out = Join-Path $tmp "src"
        [IO.Compression.ZipFile]::ExtractToDirectory($zip, $out)
        $src = (Get-ChildItem -Directory $out | Select-Object -First 1).FullName
    }
    New-Item -ItemType Directory -Force -Path $Dir | Out-Null
    # copy over the old version; your downloads, documents and settings are not in the download
    & robocopy $src $Dir /E /XD .git /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Could not copy the files to $Dir (robocopy $LASTEXITCODE)" }
    Get-ChildItem -Recurse -File $Dir -Include *.ps1, *.bat, *.py -ErrorAction SilentlyContinue |
        Unblock-File -ErrorAction SilentlyContinue
} finally {
    Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
}
Write-Host "Installed to: $Dir"

$setupArgs = @()
if ($env:LECTURE_NOTES_ARGS) { $setupArgs = $env:LECTURE_NOTES_ARGS -split " " }
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dir "setup_studio.ps1") @setupArgs
if ($LASTEXITCODE -ne 0) { throw "Setup did not finish (exit code $LASTEXITCODE). Run the same line again to continue." }
