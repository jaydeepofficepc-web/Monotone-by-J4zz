"""Render the app icon into build/Monotone.ico (Windows) with every size Windows uses."""
import os
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

app = QGuiApplication(sys.argv)
from monotone.theme import logo_pixmap  # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
images = []
for size in SIZES:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    logo_pixmap(size, plate=True, signature=size >= 256, dpr=1.0).save(buf, "PNG")
    images.append((size, bytes(ba)))

# ICO = header + one directory entry per image + PNG data (PNG entries are valid since Vista).
out = Path(__file__).resolve().parent.parent / "build" / "Monotone.ico"
out.parent.mkdir(parents=True, exist_ok=True)
offset = 6 + 16 * len(images)
header = struct.pack("<HHH", 0, 1, len(images))
entries, blobs = b"", b""
for size, data in images:
    s = 0 if size >= 256 else size
    entries += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(data), offset + len(blobs))
    blobs += data
out.write_bytes(header + entries + blobs)
print(out)
