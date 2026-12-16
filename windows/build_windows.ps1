# Builds Monotone for Windows into windows\dist:
#   Monotone for Windows\                 the folder people download (zipped as Monotone-Windows.zip)
#       Install Monotone.exe               installer (admin, Program Files, PATH, shortcuts)
#       Monotone (portable)\Monotone.exe   runs without installing
#       READ ME.txt
#   Monotone-Windows.zip                  that folder, zipped
#   Monotone-Setup-Windows.exe            the installer on its own (used by in-app updates)
# Missing tools (Python, Inno Setup) are installed with winget when possible.
# Usage:  double-click windows\build_windows.bat   (or: powershell -ExecutionPolicy Bypass -File windows\build_windows.ps1)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent   # repository root: the app code is shared with Mac
Set-Location $root

function Run($exe, [string[]]$argv) {
    & $exe @argv
    if ($LASTEXITCODE -ne 0) { throw "$exe failed (exit $LASTEXITCODE)" }
}

function Find-Python {
    if ($env:PYTHON) { return $env:PYTHON }
    foreach ($c in @("py", "python")) {
        if (Get-Command $c -ErrorAction SilentlyContinue) {
            & $c -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { return $c }
        }
    }
    return $null
}

$py = Find-Python
if (-not $py -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "==> Installing Python 3.12 (needed to build)"
    winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $py = Find-Python
}
if (-not $py) { throw "Python 3.10+ is required. Install it from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this again." }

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

function Find-Iscc {
    $c = (Get-Command iscc -ErrorAction SilentlyContinue).Source
    if ($c) { return $c }
    foreach ($p in @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

$iscc = Find-Iscc
if (-not $iscc -and (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "==> Installing Inno Setup (needed to make the installer)"
    winget install -e --id JRSoftware.InnoSetup --silent --accept-package-agreements --accept-source-agreements
    $iscc = Find-Iscc
}
if (-not $iscc) { throw "Inno Setup 6 is needed to make the installer. Get it from https://jrsoftware.org/isinfo.php, then run this again." }

Write-Host "==> Building installer"
Run $iscc @("/Q", "/DAppVersion=$version", "windows\Monotone.iss")

Write-Host "==> Putting everything in one folder"
$pkg = "windows\dist\Monotone for Windows"
if (Test-Path $pkg) { Remove-Item $pkg -Recurse -Force }
New-Item -ItemType Directory -Force -Path $pkg | Out-Null
Copy-Item "windows\dist\Monotone-Setup-Windows.exe" "$pkg\Install Monotone.exe"
Copy-Item "windows\dist\Monotone" "$pkg\Monotone (portable)" -Recurse
(Get-Content "windows\READ ME.txt" -Raw).Replace("{VERSION}", $version) | Set-Content "$pkg\READ ME.txt" -Encoding UTF8
$zip = "windows\dist\Monotone-Windows.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path $pkg -DestinationPath $zip -CompressionLevel Optimal

Write-Host ""
Write-Host "Done. Monotone $version for Windows:"
Write-Host "  $pkg\Install Monotone.exe     <- double-click to install"
Write-Host "  $zip               <- the same folder, zipped, to share"
