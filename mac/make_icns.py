"""Render the app icon into build/Monotone.iconset (+ .icns via iconutil on macOS)."""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication(sys.argv)
from monotone.theme import logo_pixmap  # noqa: E402

out = Path(__file__).resolve().parent.parent / "build"
iconset = out / "Monotone.iconset"
iconset.mkdir(parents=True, exist_ok=True)
for size in (16, 32, 128, 256, 512):
    for scale, suffix in ((1, ""), (2, "@2x")):
        px = size * scale
        logo_pixmap(px, plate=True, signature=px >= 256, dpr=1.0).save(
            str(iconset / f"icon_{size}x{size}{suffix}.png"))
if sys.platform == "darwin":
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out / "Monotone.icns")], check=True)
    print(out / "Monotone.icns")
