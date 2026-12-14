import json
from dataclasses import asdict, dataclass, fields

from PySide6.QtCore import QObject, Signal

from .paths import app_support_dir, default_download_dir


@dataclass
class _Data:
    theme: str = "dark"                 # "dark" | "light"
    ask_every_download: bool = False
    download_dir: str = ""
    max_concurrent: int = 3
    playback_quality: str = "1080"       # max height for playback, or "auto"
    autoplay_next: bool = True
    embed_metadata: bool = True
    cookies_browser: str = ""            # "", "safari", "chrome", "firefox", ...
    auto_update_engine: bool = True      # install component updates automatically
    update_interval_hours: int = 6       # 0 = only at launch
    volume: int = 80
    library_dir: str = ""                # where offline copies of saved videos go
    offline_quality: str = "1080"        # "720" | "1080" | "best"
    account_name: str = ""               # last known YouTube account name (display only)
    last_seen_version: str = ""          # for the "What's new" note after updates


class Settings(QObject):
    changed = Signal(str)  # key

    def __init__(self):
        super().__init__()
        self._path = app_support_dir() / "settings.json"
        self._d = _Data()
        try:
            raw = json.loads(self._path.read_text("utf-8"))
            names = {f.name for f in fields(_Data)}
            for k, v in raw.items():
                if k in names and type(v) is type(getattr(self._d, k)):
                    setattr(self._d, k, v)
        except Exception:
            pass
        if not self._d.download_dir:
            self._d.download_dir = default_download_dir()
        self._d.max_concurrent = max(1, min(10, self._d.max_concurrent))

    def __getattr__(self, name):
        d = self.__dict__.get("_d")
        if d is not None and hasattr(d, name):
            return getattr(d, name)
        raise AttributeError(name)

    def set(self, key: str, value) -> None:
        if getattr(self._d, key) == value:
            return
        setattr(self._d, key, value)
        self.save()
        self.changed.emit(key)

    def save(self) -> None:
        try:
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(asdict(self._d), indent=2), "utf-8")
            tmp.replace(self._path)
        except Exception:
            pass
