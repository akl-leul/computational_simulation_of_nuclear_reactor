"""Quality levels and OpenGL capability fallback (master prompt §4B.1).

The level is chosen at startup from the renderer's OpenGL capabilities (software renderers and
OpenGL < 3.2 get LOW) and stepped down at run time if enabling a feature fails. Detection only
ever lowers the requested level.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

import pyvista as pv

__all__ = [
    "DEFAULT_QUALITY",
    "MIN_GL_VERSION",
    "SETTINGS",
    "GLCapabilities",
    "PelletDetail",
    "QualityLevel",
    "QualitySettings",
    "apply_quality",
    "choose_quality",
    "step_down",
]

_logger = logging.getLogger(__name__)

MIN_GL_VERSION = (3, 2)
"""Below this OpenGL version the scene is rendered at LOW."""
SOFTWARE_RENDERERS = ("llvmpipe", "softpipe", "gdi generic", "swiftshader", "software rasterizer")
SSAO_RADIUS_FRACTION = 0.02
"""SSAO sampling radius as a fraction of the scene's bounding-box diagonal."""
SSAO_BIAS_FRACTION = 0.0005
"""SSAO depth bias relative to the scene diagonal (VTK's absolute default is far too big)."""


class QualityLevel(StrEnum):
    """Rendering quality."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


DEFAULT_QUALITY = QualityLevel.MEDIUM


class PelletDetail(StrEnum):
    """How the pellet stack is drawn in the realistic mode."""

    CHAMFERED = "chamfered"
    SEGMENTED = "segmented"
    SINGLE = "single"


@dataclass(frozen=True)
class QualitySettings:
    """Features enabled at one quality level."""

    level: QualityLevel
    pbr: bool
    environment: bool
    shadows: bool
    ssao: bool
    anti_aliasing: Literal["ssaa", "fxaa"]
    angular_resolution: int
    pellets: PelletDetail


SETTINGS: dict[QualityLevel, QualitySettings] = {
    # No level enables shadows: in VTK 9.7 the shadow pass fails to compile the shaders of
    # unlit and line actors (slice, blueprint edges, highlight ring) and, together with SSAO,
    # of any actor added after the first render. The flag stays for newer VTK versions.
    QualityLevel.HIGH: QualitySettings(
        QualityLevel.HIGH, pbr=True, environment=True, shadows=False, ssao=True,
        anti_aliasing="ssaa", angular_resolution=96, pellets=PelletDetail.CHAMFERED,
    ),
    QualityLevel.MEDIUM: QualitySettings(
        QualityLevel.MEDIUM, pbr=True, environment=True, shadows=False, ssao=True,
        anti_aliasing="fxaa", angular_resolution=64, pellets=PelletDetail.SEGMENTED,
    ),
    QualityLevel.LOW: QualitySettings(
        QualityLevel.LOW, pbr=False, environment=False, shadows=False, ssao=False,
        anti_aliasing="fxaa", angular_resolution=32, pellets=PelletDetail.SINGLE,
    ),
}  # fmt: skip

_ORDER = (QualityLevel.HIGH, QualityLevel.MEDIUM, QualityLevel.LOW)


def step_down(level: QualityLevel) -> QualityLevel | None:
    """The next lower level, or None below LOW."""
    index = _ORDER.index(level)
    return _ORDER[index + 1] if index + 1 < len(_ORDER) else None


@dataclass(frozen=True)
class GLCapabilities:
    """OpenGL vendor, renderer and version of the render window."""

    vendor: str
    renderer: str
    version: tuple[int, int]

    @classmethod
    def from_report(cls, report: str) -> GLCapabilities:
        """Parse VTK's ``ReportCapabilities()`` text (missing fields → empty / version 0.0)."""

        def field(name: str) -> str:
            match = re.search(rf"OpenGL {name} string:\s*(.*)", report)
            return match.group(1).strip() if match else ""

        version_match = re.match(r"(\d+)\.(\d+)", field("version"))
        version = (
            (int(version_match.group(1)), int(version_match.group(2))) if version_match else (0, 0)
        )
        return cls(vendor=field("vendor"), renderer=field("renderer"), version=version)

    @classmethod
    def from_plotter(cls, plotter: Any) -> GLCapabilities:
        """Capabilities of a PyVista plotter's render window (renders once if needed)."""
        report = str(plotter.ren_win.ReportCapabilities())
        if "OpenGL" not in report:  # the GL context exists only after a first render
            plotter.ren_win.Render()
            report = str(plotter.ren_win.ReportCapabilities())
        return cls.from_report(report)

    @property
    def is_software(self) -> bool:
        """True for a CPU (software) OpenGL implementation."""
        text = f"{self.vendor} {self.renderer}".lower()
        return any(name in text for name in SOFTWARE_RENDERERS)


def choose_quality(requested: QualityLevel, caps: GLCapabilities) -> QualityLevel:
    """Requested level, lowered to LOW for software renderers or old OpenGL."""
    if caps.is_software or caps.version < MIN_GL_VERSION:
        if requested is not QualityLevel.LOW:
            _logger.warning(
                "OpenGL %d.%d on '%s' (%s): using LOW 3D quality",
                caps.version[0], caps.version[1], caps.renderer or "unknown renderer",
                "software" if caps.is_software else "below 3.2",
            )  # fmt: skip
        return QualityLevel.LOW
    return requested


def _disable_all(plotter: Any) -> None:
    for name in (
        "disable_ssao",
        "disable_shadows",
        "disable_anti_aliasing",
        "remove_environment_texture",
    ):
        try:
            getattr(plotter, name)()
        except Exception:  # best-effort cleanup of optional features
            _logger.debug("could not call %s", name, exc_info=True)


def _probe_render(plotter: Any) -> None:
    """Render once and raise if VTK reports an error (e.g. a shader that fails to compile).

    VTK only logs such errors, so without the probe a broken feature would render silently
    wrong instead of triggering the fallback. Plotters without a render window are skipped.
    """
    ren_win = getattr(plotter, "ren_win", None)
    if ren_win is None:
        return
    with pv.VtkErrorCatcher(raise_errors=True, send_to_logging=False):
        ren_win.Render()


def apply_quality(
    plotter: Any,
    level: QualityLevel,
    *,
    environment: Callable[[], Any] | None = None,
    scene_diagonal: float = 1.0,
    probe: bool = True,
) -> QualityLevel:
    """Enable the render features of ``level``; step down while a feature fails.

    Args:
        plotter: The PyVista plotter.
        level: Requested level.
        environment: Factory of the environment cubemap texture (None: no environment).
        scene_diagonal: Bounding-box diagonal of the scene (sets the SSAO radius and bias).
        probe: Render once after enabling the features and fall back if VTK reports errors.

    Returns:
        The level actually applied.
    """
    current: QualityLevel | None = level
    while current is not None:
        settings = SETTINGS[current]
        try:
            if settings.environment and environment is not None:
                plotter.set_environment_texture(environment(), show_background=False)
            if settings.shadows:
                plotter.enable_shadows()
            if settings.ssao:
                plotter.enable_ssao(
                    radius=SSAO_RADIUS_FRACTION * scene_diagonal,
                    bias=SSAO_BIAS_FRACTION * scene_diagonal,
                )
            plotter.enable_anti_aliasing(settings.anti_aliasing)
            if probe:
                _probe_render(plotter)
        except Exception as exc:  # any GL/VTK failure → fall back
            lower = step_down(current)
            _logger.warning(
                "3D quality %s failed (%s); falling back to %s", current.value, exc,
                lower.value if lower else "no effects",
            )  # fmt: skip
            _disable_all(plotter)
            current = lower
            continue
        return current
    return QualityLevel.LOW
