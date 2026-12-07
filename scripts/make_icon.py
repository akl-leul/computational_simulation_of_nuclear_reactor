"""Render the RADTHERM SVG icon into a multi-size Windows ``.ico`` (PNG-compressed entries).

Usage::

    python scripts/make_icon.py [--out PATH]

Writes ``packaging/assets/radtherm.ico`` by default, with the sizes in :data:`SIZES`. Qt's SVG
renderer draws each size; the ICO container is written here (Windows Vista+ reads PNG entries).
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "src" / "radtherm" / "interface" / "resources" / "radtherm.svg"
DEFAULT_OUT = ROOT / "packaging" / "assets" / "radtherm.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)
ICO_HEADER = struct.Struct("<HHH")
ICO_ENTRY = struct.Struct("<BBBBHHII")


def render_png(svg: Path, size: int) -> bytes:
    """The SVG drawn at ``size`` × ``size`` px with a transparent background, as PNG bytes."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(svg))
    if not renderer.isValid():
        raise SystemExit(f"invalid SVG: {svg}")
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return bytes(data.data())


def ico_bytes(pngs: dict[int, bytes]) -> bytes:
    """An ICO file holding one PNG entry per size (size 256 is stored as 0, per the format)."""
    header = ICO_HEADER.pack(0, 1, len(pngs))
    offset = ICO_HEADER.size + ICO_ENTRY.size * len(pngs)
    entries = b""
    images = b""
    for size, png in sorted(pngs.items()):
        dim = 0 if size >= 256 else size
        entries += ICO_ENTRY.pack(dim, dim, 0, 0, 1, 32, len(png), offset)
        images += png
        offset += len(png)
    return header + entries + images


def read_ico_sizes(path: Path) -> list[int]:
    """The image sizes stored in an ICO file (used by the tests)."""
    data = path.read_bytes()
    _, kind, count = ICO_HEADER.unpack_from(data)
    if kind != 1:
        raise ValueError(f"{path} is not an icon file")
    sizes = []
    for k in range(count):
        width = ICO_ENTRY.unpack_from(data, ICO_HEADER.size + k * ICO_ENTRY.size)[0]
        sizes.append(width or 256)
    return sizes


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication.instance() or QGuiApplication([])
    pngs = {size: render_png(SVG, size) for size in SIZES}
    out: Path = args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(ico_bytes(pngs))
    print(f"wrote {out} ({', '.join(map(str, SIZES))} px, {out.stat().st_size} bytes)")
    del app
    return 0


if __name__ == "__main__":
    sys.exit(main())
