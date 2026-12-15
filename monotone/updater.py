"""Keeps every component of Monotone up to date, safely.

* Python packages (yt-dlp and everything it depends on) are fetched from PyPI
  as wheels built for this computer, SHA-256 verified, unpacked into Application
  Support, test-imported in a separate process, and loaded on next launch
  ahead of the bundled copies.
* Tools (deno, ffmpeg) are taken from their PyPI wheels, verified by running
  them, and used on next launch.
* The Qt framework is upgraded with pip when running from source; inside the
  packaged .app it ships with the app itself.
* Versions are resolved against each package's own requirements (e.g. yt-dlp
  pins yt-dlp-ejs), so an update never installs a combination that clashes.
* Boot guard: if a launch with new components doesn't finish starting, the
  next launch automatically goes back to the last set that worked.

Must not import yt_dlp or PySide6 at module level."""
import hashlib
import importlib.abc
import importlib.machinery
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .paths import EXE, no_window, ssl_context, updates_dir

FROZEN = bool(getattr(sys, "frozen", False))
_MANIFEST = "manifest.json"
_lock = threading.Lock()
_ACTIVE = {"packages": {}, "tools": {}}


class Component:
    def __init__(self, dist, label, desc, kind="python", module=None, tool=None, member=None, extras=()):
        self.dist, self.label, self.desc, self.kind = dist, label, desc, kind
        self.module, self.tool, self.member, self.extras = module, tool, member, extras


# Order matters: packages come before the packages they constrain.
COMPONENTS = [
    Component("yt-dlp", "yt-dlp", "Download engine", module="yt_dlp", extras=("default",)),
    Component("yt-dlp-ejs", "yt-dlp-ejs", "YouTube challenge solver", module="yt_dlp_ejs"),
    Component("requests", "Requests", "Web requests", module="requests"),
    Component("urllib3", "urllib3", "Connections", module="urllib3"),
    Component("certifi", "certifi", "Security certificates", module="certifi"),
    Component("charset-normalizer", "charset-normalizer", "Text encodings", module="charset_normalizer"),
    Component("idna", "idna", "International addresses", module="idna"),
    Component("websockets", "websockets", "Live streams", module="websockets"),
    Component("mutagen", "Mutagen", "Audio tags & cover art", module="mutagen"),
    Component("brotli", "Brotli", "Compression", module="brotli"),
    Component("pycryptodomex", "PyCryptodome", "Stream decryption", module="Cryptodome"),
    Component("packaging", "packaging", "Version checks", module="packaging"),
    Component("deno", "Deno", "JavaScript runtime", kind="tool", tool="deno",
              member=lambda n: n.endswith((".data/scripts/deno", ".data/scripts/deno.exe"))),
    Component("imageio-ffmpeg", "ffmpeg", "Merging & audio conversion", kind="tool", tool="ffmpeg",
              member=lambda n: "/binaries/ffmpeg" in n and not n.endswith(".md")),
    Component("PySide6", "Qt (PySide6)", "Interface & video playback", kind="framework", module="PySide6"),
]
BY_DIST = {c.dist: c for c in COMPONENTS}

UP_TO_DATE, AVAILABLE, UPDATING, READY, FAILED, BUNDLED, SYSTEM, CHECKING, NO_BUILD = (
    "Up to date", "Update available", "Updating…", "Restart to apply", "Failed",
    "Included with app", "Using system copy", "Checking…", "Up to date")


# ================================================================ manifest
def _load() -> dict:
    try:
        m = json.loads((updates_dir() / _MANIFEST).read_text("utf-8"))
    except Exception:
        m = {}
    m.setdefault("packages", {})
    m.setdefault("tools", {})
    m.setdefault("latest", {})
    return m


def _save(m: dict) -> None:
    p = updates_dir() / _MANIFEST
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(m, indent=2), "utf-8")
    tmp.replace(p)


def _valid(entries: dict, kind: str) -> dict:
    out = {}
    for dist, e in (entries or {}).items():
        p = Path(e.get("path", ""))
        if (kind == "packages" and p.is_dir()) or (kind == "tools" and p.is_file()):
            out[dist] = e
    return out


# ================================================================ boot
class _StagedFinder(importlib.abc.MetaPathFinder):
    """Sends imports of updated packages to their new location. Needed because
    a packaged app's own importer runs before sys.path would be consulted."""

    def __init__(self, roots):
        self.roots = roots

    def find_spec(self, fullname, path=None, target=None):
        top = fullname.partition(".")[0]
        root = self.roots.get(top)
        if root is None:
            return None
        search = [root] if "." not in fullname else path
        return importlib.machinery.PathFinder.find_spec(fullname, search)


def _top_levels(root: Path):
    for child in root.iterdir():
        n = child.name
        if n.endswith((".dist-info", ".data")) or n.startswith((".", "__pycache__")):
            continue
        if child.is_dir() and ((child / "__init__.py").exists() or any(child.glob("*.py"))):
            yield n
        elif child.is_file() and child.suffix in (".py", ".so", ".pyd"):
            yield n.split(".")[0]


def _install_paths(paths):
    roots = {}
    for p in paths:
        root = Path(p)
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        for top in _top_levels(root):
            roots[top] = str(root)
    if roots:
        sys.meta_path.insert(0, _StagedFinder(roots))


def activate() -> dict:
    """Call first thing at launch, before yt_dlp is imported."""
    info = {"rolled_back": False}
    try:
        m = _load()
        crashed = m.get("booting") or {}
        if (m.get("boot") == "starting" and crashed.get("packages") == m["packages"]
                and crashed.get("tools") == m["tools"]):
            # The previous launch used exactly this set and never finished
            # starting: go back to the last set that worked, and remember the
            # culprit versions so they aren't installed again.
            good = m.get("good") or {}
            gp, gt = _valid(good.get("packages"), "packages"), _valid(good.get("tools"), "tools")
            if m["packages"] != gp or m["tools"] != gt:
                bad = m.setdefault("bad", {})
                for kind, gset in (("packages", gp), ("tools", gt)):
                    for d, e in m[kind].items():
                        if gset.get(d) != e:
                            bad[d] = e["version"]
                m["packages"], m["tools"] = gp, gt
                info["rolled_back"] = True
            fw = m.get("framework") or {}
            if fw.get("pending") and fw.get("previous") and not FROZEN:
                _pip(["install", f"PySide6=={fw['previous']}"], timeout=1800)
                info["rolled_back"] = True
            m["framework"] = {}
        m["packages"] = _valid(m["packages"], "packages")
        m["tools"] = _valid(m["tools"], "tools")
        m["boot"] = "starting"
        m["booting"] = {"packages": m["packages"], "tools": m["tools"]}
        _save(m)
        _ACTIVE["packages"] = dict(m["packages"])
        _ACTIVE["tools"] = dict(m["tools"])
        _install_paths(e["path"] for e in m["packages"].values())
    except Exception:
        pass
    return info


def mark_good() -> None:
    """Call once the app has started properly."""
    with _lock:
        try:
            m = _load()
            m["boot"] = "ok"
            m["good"] = {"packages": _ACTIVE["packages"], "tools": _ACTIVE["tools"]}
            if (m.get("framework") or {}).get("pending"):
                m["framework"] = {}
            _save(m)
            _cleanup(m)
        except Exception:
            pass


def _cleanup(m):
    keep = set()
    for src in (m["packages"], m["tools"], (m.get("good") or {}).get("packages") or {},
                (m.get("good") or {}).get("tools") or {}, _ACTIVE["packages"], _ACTIVE["tools"]):
        for e in src.values():
            p = Path(e["path"])
            keep.add(p if p.is_dir() else p.parent)
    for legacy in updates_dir().iterdir():  # layout of the first release
        if legacy.is_dir() and legacy.name not in ("py", "tools", "tmp"):
            shutil.rmtree(legacy, ignore_errors=True)
    for sub in ("py", "tools"):
        d = updates_dir() / sub
        if d.is_dir():
            for child in d.iterdir():
                if child not in keep:
                    shutil.rmtree(child, ignore_errors=True)


def active_tool(name: str):
    for dist, e in _ACTIVE["tools"].items():
        if BY_DIST.get(dist) and BY_DIST[dist].tool == name and os.access(e["path"], os.X_OK):
            return e["path"]
    return None


def restart_pending() -> bool:
    m = _load()
    return (m["packages"] != _ACTIVE["packages"] or m["tools"] != _ACTIVE["tools"]
            or bool((m.get("framework") or {}).get("restart")))


def reset() -> None:
    """Go back to the versions bundled with the app (after restart)."""
    with _lock:
        m = _load()
        m["packages"], m["tools"], m["bad"] = {}, {}, {}
        _save(m)


# ================================================================ versions
def _V(v):
    from packaging.version import InvalidVersion, Version
    try:
        return Version(str(v))
    except (InvalidVersion, TypeError):
        return Version("0")


def installed_version(dist: str) -> str:
    """Version this process is running (bundled or activated update)."""
    act = _ACTIVE["packages"].get(dist) or _ACTIVE["tools"].get(dist)
    if act:
        return act["version"]
    try:
        from importlib.metadata import version
        return version(dist)
    except Exception:
        pass
    c = BY_DIST.get(dist)
    try:
        if c and c.module:
            mod = __import__(c.module)
            v = getattr(mod, "__version__", None) or getattr(mod, "version", None)
            if isinstance(v, str):
                return v
    except Exception:
        pass
    return ""


def staged_version(dist: str) -> str:
    m = _load()
    e = m["packages"].get(dist) or m["tools"].get(dist)
    return e["version"] if e else ""


def current_version(dist: str) -> str:
    """Newest version on disk: staged update if any, else the running one."""
    return staged_version(dist) or installed_version(dist)


# ================================================================ PyPI
def _get(url: str, timeout=30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Monotone-Updater"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r:
        return r.read()


def _download(url, sha256, dest: Path, timeout=300):
    req = urllib.request.Request(url, headers={"User-Agent": "Monotone-Updater"})
    h = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=timeout, context=ssl_context()) as r, open(dest, "wb") as f:
        while True:
            buf = r.read(256 * 1024)
            if not buf:
                break
            h.update(buf)
            f.write(buf)
    if h.hexdigest() != sha256:
        dest.unlink(missing_ok=True)
        raise IOError("checksum mismatch")


_tag_rank = None


def _best_wheel(files):
    """The wheel built for this exact computer and Python, or None."""
    global _tag_rank
    from packaging.specifiers import SpecifierSet
    from packaging.tags import sys_tags
    from packaging.utils import parse_wheel_filename
    if _tag_rank is None:
        _tag_rank = {t: i for i, t in enumerate(sys_tags())}
    pyver = platform.python_version()
    best, best_rank = None, None
    for f in files or []:
        if f.get("packagetype") != "bdist_wheel" or f.get("yanked"):
            continue
        rp = f.get("requires_python")
        try:
            if rp and pyver not in SpecifierSet(rp):
                continue
            tags = parse_wheel_filename(f["filename"])[3]
        except Exception:
            continue
        rank = min((_tag_rank.get(t, 10 ** 6) for t in tags), default=10 ** 6)
        if rank < 10 ** 6 and (best_rank is None or rank < best_rank):
            best, best_rank = f, rank
    return best


def _requires(data):
    from packaging.requirements import Requirement
    out = []
    for r in (data.get("info") or {}).get("requires_dist") or []:
        try:
            out.append(Requirement(r))
        except Exception:
            pass
    return out


def _pip(args, timeout=1800):
    return subprocess.run([sys.executable, "-m", "pip", "--disable-pip-version-check", *args], **no_window(),
                          capture_output=True, text=True, timeout=timeout)


def self_command():
    if FROZEN:
        return [sys.executable]
    return [sys.executable, str(Path(__file__).resolve().parent.parent / "run.py")]


def verify_python(paths, modules) -> bool:
    payload = json.dumps({"paths": list(paths), "modules": list(modules)})
    try:
        r = subprocess.run(self_command() + ["--verify-components", payload], **no_window(),
                           capture_output=True, text=True, timeout=120)
        return r.returncode == 0 and "VERIFY-OK" in r.stdout
    except Exception:
        return False


def run_verification(payload: str) -> int:
    """Entry for --verify-components (runs in a child process)."""
    try:
        data = json.loads(payload)
        _install_paths(data.get("paths") or [])
        for mod in data.get("modules") or []:
            __import__(mod)
        if "yt_dlp" in (data.get("modules") or []):
            import yt_dlp
            yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True}).close()
        print("VERIFY-OK")
        return 0
    except Exception as e:
        print(f"VERIFY-FAIL {e!r}")
        return 1


# ================================================================ check / install
def states() -> dict:
    """Offline snapshot for the UI."""
    m = _load()
    out = {}
    for c in COMPONENTS:
        cur = installed_version(c.dist)
        staged = staged_version(c.dist)
        latest = m["latest"].get(c.dist, "")
        if c.kind == "framework" and FROZEN:
            status = BUNDLED
        elif staged and staged != cur:
            status = READY
        elif latest and _V(latest) > _V(cur):
            status = AVAILABLE
        else:
            status = UP_TO_DATE if latest else ""
        if c.tool == "ffmpeg" and shutil.which("ffmpeg"):
            status = SYSTEM
        out[c.dist] = {"label": c.label, "desc": c.desc, "current": cur, "staged": staged,
                       "latest": latest, "status": status, "detail": ""}
    return out


def last_checked():
    return _load().get("last_check")


def check(install=True, progress=None, include_framework=True) -> dict:
    """Look up every component and (optionally) install what's newer.
    Returns {"staged": [...], "available": [...], "failed": [...], "errors": n}."""
    if not _lock.acquire(blocking=False):
        return {"staged": [], "available": [], "failed": [], "busy": True}
    try:
        return _check(install, progress or (lambda *a: None), include_framework)
    finally:
        _lock.release()


def _check(install, progress, include_framework):
    from packaging.specifiers import SpecifierSet
    from packaging.utils import canonicalize_name

    summary = {"staged": [], "available": [], "failed": [], "errors": 0}
    for c in COMPONENTS:
        progress(c.dist, CHECKING, "")

    def fetch(c):
        try:
            return c.dist, json.loads(_get(f"https://pypi.org/pypi/{c.dist}/json"))
        except Exception as e:
            return c.dist, e

    with ThreadPoolExecutor(6) as ex:
        index = dict(ex.map(fetch, COMPONENTS))
    vcache = {}

    def version_data(dist, ver):
        data = index[dist]
        if (data.get("info") or {}).get("version") == ver:
            return data
        key = (dist, ver)
        if key not in vcache:
            try:
                vcache[key] = json.loads(_get(f"https://pypi.org/pypi/{dist}/{ver}/json"))
            except Exception:
                vcache[key] = {}
        return vcache[key]

    constraints = {}
    plan = []  # (component, target_version, wheel)
    m = _load()
    bad = m.get("bad") or {}
    for c in COMPONENTS:
        data = index.get(c.dist)
        cur = current_version(c.dist)
        if isinstance(data, Exception) or not data:
            summary["errors"] += 1
            progress(c.dist, FAILED, "Couldn't reach PyPI")
            continue
        spec = constraints.get(canonicalize_name(c.dist), SpecifierSet())
        target, wheel = None, None
        releases = data.get("releases") or {}
        for ver in sorted(releases, key=_V, reverse=True)[:40]:
            v = _V(ver)
            if v.is_prerelease or str(v) == "0" or ver not in spec or bad.get(c.dist) == ver:
                continue
            files = releases[ver]
            if all(f.get("yanked") for f in files):
                continue
            w = _best_wheel(files)
            if w:
                target, wheel = ver, w
                break
        m["latest"][c.dist] = target or (data.get("info") or {}).get("version", "")
        effective = target if (target and _V(target) > _V(cur)) else cur
        # constraints from whichever version will be in use
        if effective:
            vd = version_data(c.dist, effective)
            for req in _requires(vd):
                env_ok = (req.marker is None or any(req.marker.evaluate({"extra": e})
                                                    for e in ("", *c.extras)))
                if env_ok:
                    key = canonicalize_name(req.name)
                    constraints[key] = constraints.get(key, SpecifierSet()) & req.specifier
        if c.tool == "ffmpeg" and shutil.which("ffmpeg"):
            progress(c.dist, SYSTEM, "Homebrew / system ffmpeg is used")
            continue
        if c.kind == "framework" and FROZEN:
            progress(c.dist, BUNDLED, f"Latest {m['latest'][c.dist]} · updates with the app")
            continue
        if not target or _V(target) <= _V(cur):
            if staged_version(c.dist) and staged_version(c.dist) != installed_version(c.dist):
                progress(c.dist, READY, staged_version(c.dist))
            else:
                progress(c.dist, UP_TO_DATE, "")
            continue
        if c.kind == "framework" and not include_framework:
            progress(c.dist, AVAILABLE, target)
            summary["available"].append(c.dist)
            continue
        plan.append((c, target, wheel))
        progress(c.dist, AVAILABLE, target)
        summary["available"].append(c.dist)
    m["last_check"] = time.time()
    with _manifest_lock:
        mm = _load()
        mm["latest"], mm["last_check"] = m["latest"], m["last_check"]
        _save(mm)

    if not install or not plan:
        return summary

    new_py = {}
    for c, ver, wheel in plan:
        progress(c.dist, UPDATING, ver)
        try:
            if c.kind == "python":
                new_py[c.dist] = (ver, _stage_python(c, ver, wheel))
            elif c.kind == "tool":
                path = _stage_tool(c, ver, wheel)
                _commit("tools", c.dist, ver, str(path))
                summary["staged"].append((c.dist, ver))
                progress(c.dist, READY, ver)
            elif c.kind == "framework":
                _update_framework(c, ver)
                summary["staged"].append((c.dist, ver))
                progress(c.dist, READY, ver)
        except Exception as e:
            summary["failed"].append(c.dist)
            progress(c.dist, FAILED, str(e)[:120])

    if new_py:
        # Test-import the new packages together with what's already staged.
        base = {d: e["path"] for d, e in _load()["packages"].items()}

        def ok(dists):
            paths = dict(base)
            paths.update({d: str(new_py[d][1]) for d in dists})
            mods = [BY_DIST[d].module for d in paths if BY_DIST.get(d) and BY_DIST[d].module]
            return verify_python(paths.values(), mods + ["yt_dlp"])

        accepted = list(new_py)
        if not ok(accepted):
            accepted = [d for d in new_py if ok([d])]
        for d, (ver, path) in new_py.items():
            if d in accepted:
                _commit("packages", d, ver, str(path))
                summary["staged"].append((d, ver))
                progress(d, READY, ver)
            else:
                shutil.rmtree(path, ignore_errors=True)
                summary["failed"].append(d)
                progress(d, FAILED, "New version didn't pass the start-up test; kept the current one")
    return summary


_manifest_lock = threading.Lock()


def _commit(kind, dist, ver, path):
    with _manifest_lock:
        m = _load()
        m[kind][dist] = {"version": ver, "path": path}
        _save(m)


def _fetch_wheel(c, ver, wheel) -> Path:
    tmpdir = updates_dir() / "tmp"
    tmpdir.mkdir(exist_ok=True)
    whl = tmpdir / wheel["filename"]
    _download(wheel["url"], wheel["digests"]["sha256"], whl)
    return whl


def _stage_python(c, ver, wheel) -> Path:
    whl = _fetch_wheel(c, ver, wheel)
    target = updates_dir() / "py" / f"{c.dist}-{ver}"
    tmp = target.with_name(target.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        with zipfile.ZipFile(whl) as z:
            z.extractall(tmp)
        for data in tmp.glob("*.data"):
            for sub in ("purelib", "platlib"):
                if (data / sub).is_dir():
                    for item in (data / sub).iterdir():
                        shutil.move(str(item), str(tmp / item.name))
        if c.module and not (tmp / c.module.split(".")[0]).exists() and not any(tmp.glob(c.module + ".*")):
            raise IOError("package contents missing")
        shutil.rmtree(target, ignore_errors=True)
        tmp.rename(target)
        return target
    finally:
        whl.unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)


def _stage_tool(c, ver, wheel) -> Path:
    whl = _fetch_wheel(c, ver, wheel)
    target_dir = updates_dir() / "tools" / f"{c.dist}-{ver}"
    shutil.rmtree(target_dir, ignore_errors=True)
    target_dir.mkdir(parents=True)
    try:
        with zipfile.ZipFile(whl) as z:
            member = next((n for n in z.namelist() if c.member(n)), None)
            if not member:
                raise IOError("binary not found in package")
            dest = target_dir / (c.tool + EXE)
            with z.open(member) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
        dest.chmod(dest.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        flag = "--version" if c.tool == "deno" else "-version"
        r = subprocess.run([str(dest), flag], capture_output=True, text=True, timeout=60, **no_window())
        if r.returncode != 0:
            raise IOError(f"{c.tool} didn't run on this computer")
        return dest
    except Exception:
        shutil.rmtree(target_dir, ignore_errors=True)
        raise
    finally:
        whl.unlink(missing_ok=True)


def _update_framework(c, ver):
    prev = installed_version(c.dist)
    with _manifest_lock:
        m = _load()
        m["framework"] = {"pending": True, "previous": prev, "restart": True}
        _save(m)
    r = _pip(["install", "--upgrade", f"{c.dist}=={ver}"])
    if r.returncode != 0:
        with _manifest_lock:
            m = _load()
            m["framework"] = {}
            _save(m)
        tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or ["pip failed"]
        raise IOError(tail[0][:120])
    if not verify_python([], ["PySide6.QtWidgets", "PySide6.QtMultimedia"]):
        _pip(["install", f"{c.dist}=={prev}"])
        with _manifest_lock:
            m = _load()
            m["framework"] = {}
            _save(m)
        raise IOError("New Qt didn't pass the start-up test; kept the current one")
