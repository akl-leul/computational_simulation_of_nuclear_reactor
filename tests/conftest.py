"""Shared pytest configuration.

Headless defaults are set before any Qt / PyVista import so GUI and 3D tests run off-screen on
CI and on developer machines alike.
"""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")
# GUI settings go to a throw-away file: tests never read or write the user's real settings.
os.environ["RADTHERM_SETTINGS_FILE"] = str(
    Path(tempfile.mkdtemp(prefix="radtherm-test-settings-")) / "radtherm-gui.ini"
)


@pytest.fixture
def tmp_log_dir(tmp_path: Path) -> Iterator[Path]:
    """A temporary log directory; closes radtherm log handlers afterwards (Windows file locks)."""
    log_dir = tmp_path / "logs"
    yield log_dir
    logger = logging.getLogger("radtherm")
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)


_GL_STATUS: str | None = None
"""Empty string once an off-screen OpenGL context worked; otherwise the skip reason."""


def _probe_gl() -> str:
    """Try one off-screen render (starting Xvfb on Linux without a display)."""
    import sys

    import pyvista as pv

    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        try:
            pv.start_xvfb()
        except OSError as exc:  # Xvfb not installed
            return f"no display and Xvfb could not start: {exc}"
    try:
        plotter = pv.Plotter(off_screen=True, window_size=[64, 48])
        plotter.add_mesh(pv.Sphere())
        image = plotter.screenshot()
        plotter.close()
    except Exception as exc:  # any VTK/GL failure means no usable context
        return f"no off-screen OpenGL context: {exc}"
    if image is None or image.size == 0:
        return "off-screen render returned an empty image"
    return ""


@pytest.fixture
def render_plotter() -> Iterator[object]:
    """A small off-screen PyVista plotter; the test is skipped (with the reason) without GL."""
    global _GL_STATUS
    if _GL_STATUS is None:
        _GL_STATUS = _probe_gl()
    if _GL_STATUS:
        pytest.skip(_GL_STATUS)
    import pyvista as pv

    plotter = pv.Plotter(off_screen=True, window_size=[320, 240])
    yield plotter
    plotter.close()


@pytest.fixture
def require_gl() -> None:
    """Skip (with the reason) when no off-screen OpenGL context is available."""
    global _GL_STATUS
    if _GL_STATUS is None:
        _GL_STATUS = _probe_gl()
    if _GL_STATUS:
        pytest.skip(_GL_STATUS)


from tests.service_results import (  # noqa: E402  (after the headless env defaults)
    reference_case,
    steady_result,
    transient_result,
)

__all__ = ["reference_case", "require_gl", "steady_result", "transient_result"]


@pytest.fixture(autouse=True, scope="session")
def _isolated_user_data(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """The generated plant assets go to a temp folder, never the real per-user cache."""
    from radtherm.plant3d import assets

    data = tmp_path_factory.mktemp("plant-assets")
    patch = pytest.MonkeyPatch()
    patch.setattr(assets, "default_asset_dir", lambda: data)
    yield
    patch.undo()
