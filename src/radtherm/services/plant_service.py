"""Facade between the GUI / CLI and the Power Plant add-on (``plant``, ``plant3d``).

The Qt side (``interface/plant``) reaches the plant only through this module (ADR-0001). It never
imports Panda3D or the plant model directly. Panda3D is optional: :func:`plant3d_availability`
says whether the 3D world can run, and :class:`PlantView3D` imports the engine only when it is
opened.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
from numpy.typing import NDArray

from radtherm.utils.exceptions import PlantRuntimeError

if TYPE_CHECKING:
    from radtherm.plant3d.engine import Engine, EngineInfo, FrameStats

__all__ = ["PLANT_DISCLAIMER", "PlantView3D", "ViewMode", "plant3d_availability"]

_log = logging.getLogger(__name__)

PLANT_DISCLAIMER = (
    "Generic educational PWR — simplified model — not for operator training or safety analysis."
)
"""Honesty label shown on the splash, About, the plant tab and the 3D watermark."""

ViewMode = Literal["embedded", "offscreen", "window"]


def plant3d_availability() -> tuple[bool, str]:
    """``(True, "")`` if Panda3D and the plant extras are installed, else ``(False, reason)``."""
    from radtherm.plant3d import availability

    return availability()


class PlantView3D:
    """The one 3D plant view of the process (Panda3D allows a single engine).

    Typical use from Qt: :meth:`open` with the host widget's handle, call :meth:`step` from a
    timer, :meth:`resize` on resize events, :meth:`close` when the tab or window closes.
    """

    def __init__(self) -> None:
        self._engine: Engine | None = None
        self.instances = 0

    @property
    def is_open(self) -> bool:
        """Whether the 3D view has a render target."""
        return self._engine is not None and self._engine.is_open

    @property
    def info(self) -> EngineInfo | None:
        """Renderer, mode and size of the open view."""
        return self._engine.info if self._engine is not None else None

    def open(
        self,
        mode: ViewMode,
        size: tuple[int, int],
        *,
        parent_handle: int | None = None,
        pbr: bool = True,
        shadows: bool = True,
        work_dir: Path | None = None,
    ) -> EngineInfo:
        """Open the engine's render target and build the scene.

        Raises:
            PlantRuntimeError: If Panda3D is missing or the driver refuses the window.
        """
        ok, reason = plant3d_availability()
        if not ok:
            raise PlantRuntimeError(reason)
        from radtherm.plant3d.engine import get_engine
        from radtherm.plant3d.world import build_spike_scene

        engine = get_engine()
        if engine.is_open:
            engine.close()
        info = engine.open(mode, size, parent_handle=parent_handle, pbr=pbr, shadows=shadows)
        self._engine = engine
        scene = build_spike_scene(engine.base, work_dir)
        self._scene_root: Any = scene.root
        self.instances = scene.instances
        return info

    def step(self) -> None:
        """Render one frame (no-op when closed)."""
        if self.is_open and self._engine is not None:
            self._engine.step()

    def resize(self, size: tuple[int, int]) -> None:
        """Follow the host widget size."""
        if self._engine is not None:
            self._engine.resize(size)

    def stats(self) -> FrameStats | None:
        """Frame-time statistics, or None when closed."""
        return self._engine.stats() if self.is_open and self._engine is not None else None

    def frame_rgb(self) -> NDArray[np.uint8]:
        """The last frame as an ``(h, w, 3)`` array (for mirroring into Qt and for tests).

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        if not self.is_open or self._engine is None:
            raise PlantRuntimeError("the 3D plant view is not open")
        return self._engine.frame_rgb()

    def screenshot(self, path: Path) -> Path:
        """Save the last frame (PNG / JPG by suffix).

        Raises:
            PlantRuntimeError: If the view is closed.
        """
        if not self.is_open or self._engine is None:
            raise PlantRuntimeError("the 3D plant view is not open")
        return self._engine.screenshot(path)

    def close(self) -> None:
        """Close the render target and drop the scene."""
        if self._engine is not None:
            root = getattr(self, "_scene_root", None)
            if root is not None:
                root.removeNode()
                self._scene_root = None
            self._engine.close()
        self._engine = None
