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


def default_download_dir() -> str:
    d = Path.home() / "Downloads"
    return str(d if d.exists() else Path.home())


def fix_path() -> None:
    """Apps launched from Finder don't inherit the shell PATH. Add the usual
    places where Homebrew / deno / node live so ffmpeg & JS runtimes are found."""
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
