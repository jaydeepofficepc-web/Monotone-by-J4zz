# Builds Monotone for Windows in windows\dist
#   windows\dist\Monotone\Monotone.exe           the app (portable folder)
#   windows\dist\Monotone-<ver>-Windows.zip      portable zip
#   windows\dist\Monotone-Setup-<ver>.exe        installer (if Inno Setup is installed)
# Usage:  double-click windows\build_windows.bat   (or: powershell -ExecutionPolicy Bypass -File windows\build_windows.ps1)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent   # repository root: the app code is shared with Mac
Set-Location $root

function Run($exe, [string[]]$argv) {
    & $exe @argv
    if ($LASTEXITCODE -ne 0) { throw "$exe failed (exit $LASTEXITCODE)" }
}

$py = $env:PYTHON
if (-not $py) {
    if (Get-Command py -ErrorAction SilentlyContinue) { $py = "py" } else { $py = "python" }
}
& $py -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"
if ($LASTEXITCODE -ne 0) { throw "Python 3.10+ is required. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH')." }

Write-Host "==> Creating build environment"
Run $py @("-m", "venv", ".venv")
$vpy = Join-Path $root ".venv\Scripts\python.exe"
Run $vpy @("-m", "pip", "install", "-q", "--upgrade", "pip", "wheel")
Run $vpy @("-m", "pip", "install", "-q", "-r", "requirements.txt", "pyinstaller")

Write-Host "==> Rendering icon and version info"
$env:QT_QPA_PLATFORM = "offscreen"
Run $vpy @("windows\make_ico.py")
Run $vpy @("windows\make_version_file.py")
Remove-Item Env:QT_QPA_PLATFORM

New-Item -ItemType Directory -Force -Path build\bin | Out-Null
$deno = & $vpy -c "import deno; print(deno.find_deno_bin())"
$ffmpeg = & $vpy -c "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())"
Copy-Item $deno build\bin\deno.exe -Force
Copy-Item $ffmpeg build\bin\ffmpeg.exe -Force

Write-Host "==> Building Monotone.exe"
Run $vpy @("-m", "PyInstaller", "--noconfirm", "--clean", "--windowed",
    "--distpath", "windows\dist", "--workpath", "build\pyinstaller-win",
    "--name", "Monotone",
    "--icon", "build\Monotone.ico",
    "--version-file", "build\version_info.txt",
    "--add-binary", "build\bin\deno.exe;bin",
    "--add-binary", "build\bin\ffmpeg.exe;bin",
    "--collect-all", "yt_dlp",
    "--collect-all", "yt_dlp_ejs",
    "--collect-data", "certifi",
    "--hidden-import", "mutagen",
    "--collect-submodules", "packaging",
    "--copy-metadata", "yt-dlp", "--copy-metadata", "yt-dlp-ejs", "--copy-metadata", "requests",
    "--copy-metadata", "urllib3", "--copy-metadata", "certifi", "--copy-metadata", "charset-normalizer",
    "--copy-metadata", "idna", "--copy-metadata", "websockets", "--copy-metadata", "mutagen",
    "--copy-metadata", "brotli", "--copy-metadata", "pycryptodomex", "--copy-metadata", "packaging",
    "--copy-metadata", "deno", "--copy-metadata", "imageio-ffmpeg", "--copy-metadata", "PySide6",
    "--exclude-module", "PySide6.QtWebEngineCore",
    "--exclude-module", "PySide6.QtWebEngineWidgets",
    "--exclude-module", "PySide6.Qt3DCore",
    "--exclude-module", "PySide6.QtQuick3D",
    "--exclude-module", "tkinter",
    "--exclude-module", "imageio_ffmpeg",
    "run.py")

$version = & $vpy -c "import monotone; print(monotone.APP_VERSION)"

Write-Host "==> Packaging portable zip"
$zip = "windows\dist\Monotone-$version-Windows.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path windows\dist\Monotone -DestinationPath $zip

$iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
    foreach ($p in @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe")) {
        if (Test-Path $p) { $iscc = $p; break }
    }
}
if ($iscc) {
    Write-Host "==> Building installer"
    Run $iscc @("/Q", "/DAppVersion=$version", "windows\Monotone.iss")
} else {
    Write-Host "(Inno Setup not found - skipping the installer. Get it from https://jrsoftware.org/isinfo.php)"
}

Write-Host ""
Write-Host "Done:"
Write-Host "  windows\dist\Monotone\Monotone.exe"
Write-Host "  $zip"
if ($iscc) { Write-Host "  windows\dist\Monotone-Setup-$version.exe" }
