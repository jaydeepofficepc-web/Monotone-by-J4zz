"""Filesystem locations and environment fixes. Must not import yt_dlp."""
import os
import sys
from pathlib import Path

from . import APP_NAME


def app_support_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def updates_dir() -> Path:
    d = app_support_dir() / "engine"
    d.mkdir(parents=True, exist_ok=True)
    return d


IS_MAC = sys.platform == "darwin"
IS_WIN = os.name == "nt"
EXE = ".exe" if IS_WIN else ""
FILE_MANAGER = "Finder" if IS_MAC else ("File Explorer" if IS_WIN else "file manager")
MOD = "⌘" if IS_MAC else "Ctrl+"          # for shortcut hints in tooltips


def no_window() -> dict:
    """subprocess kwargs that keep helper tools from flashing a console window
    on Windows (the app has no console of its own)."""
    if not IS_WIN:
        return {}
    import subprocess
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {"creationflags": subprocess.CREATE_NO_WINDOW, "startupinfo": si}


def default_download_dir() -> str:
    d = Path.home() / "Downloads"
    return str(d if d.exists() else Path.home())


def fix_path() -> None:
    """Apps launched from Finder don't inherit the shell PATH. Add the usual
    places where Homebrew / deno / node live so ffmpeg & JS runtimes are found."""
    if IS_WIN:
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        extra = [str(Path.home() / ".deno" / "bin"), str(Path.home() / ".bun" / "bin"),
                 str(local / "Microsoft" / "WinGet" / "Links"),
                 str(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "nodejs")]
    else:
        extra = [
            "/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin",
            str(Path.home() / ".deno" / "bin"), str(Path.home() / ".bun" / "bin"),
            "/usr/bin", "/bin",
        ]
    current = os.environ.get("PATH", "").split(os.pathsep)
    for p in extra:
        if p not in current and os.path.isdir(p):
            current.append(p)
    os.environ["PATH"] = os.pathsep.join(x for x in current if x)


def resource_path(*parts) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


def ssl_context():
    """certifi's CA bundle, plus any extra CA in SSL_CERT_FILE (corporate proxies)."""
    import ssl
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        ctx = ssl.create_default_context()
    extra = os.environ.get("SSL_CERT_FILE")
    if extra and os.path.isfile(extra):
        try:
            ctx.load_verify_locations(extra)
        except Exception:
            pass
    return ctx
