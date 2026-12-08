"""Render quality presets for the 3D plant, and a GPU probe that recommends one.

Pure Python (no Panda3D), so the rules are unit-tested. A preset sets what the engine opens with
(PBR, shadows, multisampling), how far away the detailed LODs stay (an LOD distance scale) and
how often the Qt timer asks for a frame. The probe reads the renderer string the driver reports
after the window opens. Its rules are a heuristic, not a benchmark: software rasterisers get
Low, integrated GPUs Medium, discrete GPUs High, anything unknown Medium.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

__all__ = [
    "DEFAULT_QUALITY",
    "QUALITY_NAMES",
    "QUALITY_PRESETS",
    "QualityChoice",
    "QualityName",
    "QualityPreset",
    "recommend_quality",
    "resolve_quality",
]

QualityName = Literal["low", "medium", "high"]
QualityChoice = Literal["auto", "low", "medium", "high"]
QUALITY_NAMES: tuple[QualityName, ...] = ("low", "medium", "high")
DEFAULT_QUALITY: QualityName = "medium"
"""Used when the GPU is not known yet (``auto`` before the first probe)."""

MIN_PBR_GL = (3, 2)
"""simplepbr needs OpenGL 3.2 or newer; older drivers fall back to fixed-function shading."""


@dataclass(frozen=True)
class QualityPreset:
    """What one quality level turns on."""

    name: QualityName
    pbr: bool
    shadows: bool
    msaa: Literal[0, 2, 4, 8, 16]
    lod_scale: float
    """Multiplies every LOD switch distance (< 1: coarser levels sooner)."""
    frame_interval_ms: int
    """Qt timer interval between frames (16 ms ≈ 60 fps, 33 ms ≈ 30 fps)."""
    render_scale: float
    """Rendered pixels per physical screen pixel of the view (Qt scales the image up)."""


QUALITY_PRESETS: dict[QualityName, QualityPreset] = {
    "low": QualityPreset("low", pbr=True, shadows=False, msaa=0, lod_scale=0.5,
                         frame_interval_ms=33, render_scale=0.5),
    "medium": QualityPreset("medium", pbr=True, shadows=True, msaa=2, lod_scale=1.0,
                            frame_interval_ms=16, render_scale=0.75),
    "high": QualityPreset("high", pbr=True, shadows=True, msaa=4, lod_scale=1.5,
                          frame_interval_ms=16, render_scale=1.0),
}  # fmt: skip

_SOFTWARE = ("llvmpipe", "softpipe", "swiftshader", "gdi generic", "basic render", "software")
_INTEGRATED = ("intel", "iris", "uhd graphics", "hd graphics", "vega", "radeon graphics",
               "radeon(tm) graphics", "apple m", "mali", "adreno")  # fmt: skip
_DISCRETE = ("geforce", "rtx", "gtx", "quadro", "radeon rx", "radeon pro", "arc a")
_GL_VERSION = re.compile(r"(\d+)\.(\d+)")


def _gl_version(text: str) -> tuple[int, int] | None:
    match = _GL_VERSION.search(text)
    return (int(match.group(1)), int(match.group(2))) if match else None


def recommend_quality(renderer: str, gl_version: str = "") -> QualityName:
    """The quality level for the GPU the driver reports.

    Args:
        renderer: The driver's renderer string (``GL_RENDERER``).
        gl_version: The driver's version string (``GL_VERSION``); empty if unknown.

    Returns:
        ``"low"`` for software rasterisers or OpenGL older than :data:`MIN_PBR_GL`, ``"high"``
        for known discrete GPUs, ``"medium"`` for integrated or unknown GPUs.
    """
    text = renderer.lower()
    version = _gl_version(gl_version)
    if any(k in text for k in _SOFTWARE) or (version is not None and version < MIN_PBR_GL):
        return "low"
    if any(k in text for k in _DISCRETE):
        return "high"
    if any(k in text for k in _INTEGRATED):
        return "medium"
    return DEFAULT_QUALITY


def resolve_quality(choice: str | None, detected: str | None) -> QualityName:
    """The preset to open with: an explicit choice, else the last probe, else the default.

    Unknown strings (an edited settings file) count as ``auto``.
    """
    if choice in QUALITY_NAMES:
        return choice
    if detected in QUALITY_NAMES:
        return detected
    return DEFAULT_QUALITY
