"""The process-wide Panda3D engine: one ShowBase, one render window (embedded, off-screen or own).

Panda3D allows a single ``ShowBase`` per process. :func:`get_engine` creates it on first use, with
no window, and :meth:`Engine.open` opens the one render target:

* ``"embedded"``: a child of a native window handle (the Qt widget's ``winId``, ADR-0004);
* ``"offscreen"``: an off-screen buffer (tests, screenshots, MP4 frames);
* ``"window"``: Panda3D's own top-level window (the fallback when embedding fails).

The caller drives frames with :meth:`Engine.step` (a ``QTimer`` in the Qt view, a loop in
scripts). simplepbr updates its shader inputs from tasks, so a frame is always a task-manager step.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
import time
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np

import radtherm.plant3d  # noqa: F401  (loads the C++ runtime before Panda3D)
from radtherm.utils.exceptions import ExportError, PlantRuntimeError

__all__ = ["Engine", "EngineInfo", "FrameStats", "WindowMode", "get_engine"]

_log = logging.getLogger(__name__)

WindowMode = Literal["embedded", "offscreen", "window"]

_PRC = """
window-type none
load-display pandagl
print-pipe-types false
audio-library-name null
sync-video false
framebuffer-multisample true
multisamples 4
textures-power-2 none
notify-level-glgsg error
notify-level-display error
threading-model /Draw
"""
# threading-model /Draw: Panda3D draws on its own thread, where its OpenGL context is the only
# one and its window-message pump sees only its own windows. On the GUI thread, the VTK views
# of the main window and Qt switch GL contexts and dispatch paints inside Panda's frame, which
# produced "GL error 0x502" until Panda deactivated its renderer (the 3D view froze).
_FRAME_HISTORY = 600
_PBR_TASK = "simplepbr update"
_PERCENTILE_P95 = 95.0
_MS_PER_S = 1000.0
EXPOSURE_EV = -0.8
"""Tone-mapping exposure (EV stops) of the PBR pipeline."""
WATERMARK_FRACTION = 0.022
"""Watermark text height as a fraction of the frame height."""
WATERMARK_MIN_PX = 11.0
WATERMARK_MARGIN_PX = 8.0
WATERMARK_RGBA = (1.0, 1.0, 1.0, 0.75)
WATERMARK_SHADOW_RGBA = (0.0, 0.0, 0.0, 0.6)
WATERMARK_BIN = 10
"""Fixed-bin draw order: above the callouts and caption (bins 0–2)."""


@dataclass(frozen=True)
class EngineInfo:
    """What the engine runs on (for logs, the self-test and the performance report)."""

    mode: WindowMode
    renderer: str
    gl_version: str
    size: tuple[int, int]
    pbr: bool
    shadows: bool


@dataclass(frozen=True)
class FrameStats:
    """Frame-time statistics over the recent frames (ms)."""

    frames: int
    p50_ms: float
    p95_ms: float

    @property
    def fps_p50(self) -> float:
        """Frames per second at the median frame time."""
        return _MS_PER_S / self.p50_ms if self.p50_ms > 0.0 else 0.0


class _ResizeablePipeFlags:
    """``GraphicsPipe`` as ShowBase sees it, with off-screen buffers made resizeable."""

    def __init__(self, real: Any) -> None:
        self._real = real
        self.BFRefuseWindow = real.BFRefuseWindow | real.BFResizeable

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)


@contextmanager
def _resizeable_buffers() -> Iterator[None]:
    """Open ShowBase's off-screen buffer with ``BF_resizeable`` (ShowBase has no option for it).

    The Qt mirror resizes its buffer with the layout instead of rebuilding the 3D world.
    """
    import importlib

    showbase_module: Any = importlib.import_module("direct.showbase.ShowBase")

    real = showbase_module.GraphicsPipe
    showbase_module.GraphicsPipe = _ResizeablePipeFlags(real)
    try:
        yield
    finally:
        showbase_module.GraphicsPipe = real


class Engine:
    """Wrapper around the process's ShowBase. Use :func:`get_engine`."""

    def __init__(self) -> None:
        from panda3d.core import loadPrcFileData

        loadPrcFileData("radtherm", _PRC)
        from direct.showbase.ShowBase import ShowBase

        self.base: Any = ShowBase()
        self.info: EngineInfo | None = None
        self.pipeline: Any = None
        self._frame_times: deque[float] = deque(maxlen=_FRAME_HISTORY)
        self._last: float | None = None
        self._busy = False
        self.watermark_text = ""
        self._watermark: Any = None
        self._ram_frame: Any = None

    # -- window ---------------------------------------------------------------------------
    @property
    def is_open(self) -> bool:
        """Whether a render target is open."""
        return self.base.win is not None

    def open(
        self,
        mode: WindowMode,
        size: tuple[int, int],
        *,
        parent_handle: int | None = None,
        pbr: bool = True,
        shadows: bool = True,
        msaa: Literal[0, 2, 4, 8, 16] = 4,
    ) -> EngineInfo:
        """Open the render target and set up the PBR pipeline.

        Args:
            mode: Embedded in ``parent_handle``, off-screen buffer, or own window.
            size: Width, height (px).
            parent_handle: Native window handle (required for ``"embedded"``).
            pbr: Use simplepbr (False: Panda3D's fixed-function shading, for very old GPUs).
            shadows: Shadow mapping for the sun (needs ``pbr``).
            msaa: Multisample count (0 disables).

        Raises:
            PlantRuntimeError: If a target is already open, the arguments do not fit, or the
                graphics driver refuses the window.
        """
        from panda3d.core import WindowProperties

        if self.is_open:
            raise PlantRuntimeError("the 3D engine already has a window; close it first")
        if mode == "embedded" and parent_handle is None:
            raise PlantRuntimeError("an embedded 3D view needs the parent window handle")
        width, height = max(1, int(size[0])), max(1, int(size[1]))
        props = WindowProperties()
        props.setSize(width, height)
        if mode == "embedded":
            props.setParentWindow(int(parent_handle or 0))
            props.setOrigin(0, 0)
            props.setUndecorated(True)
        elif mode == "window":
            props.setTitle("RADTHERM — Power Plant")
        kind = "offscreen" if mode == "offscreen" else "onscreen"
        with _resizeable_buffers():
            opened = self.base.openDefaultWindow(props=props, type=kind)
        if not opened or self.base.win is None:
            raise PlantRuntimeError(f"the graphics driver refused a {mode} 3D window")
        self.base.disableMouse()
        # the draw thread is pipelined: cycle once so the new target's display regions are
        # visible to the app thread (simplepbr looks for the camera's region right away)
        self.base.graphicsEngine.renderFrame()
        self.base.graphicsEngine.syncFrame()
        if mode == "offscreen":
            # a buffer sends no window event, so ShowBase leaves the lens at whatever aspect the
            # previous (possibly resized) buffer had: set it from this buffer's size
            self.base.camLens.setAspectRatio(width / height)
        if msaa:
            from panda3d.core import AntialiasAttrib

            self.base.render.setAntialias(AntialiasAttrib.MMultisample)
        use_shadows = False
        if pbr:
            import simplepbr

            try:
                self.pipeline = simplepbr.init(
                    enable_shadows=shadows,
                    use_normal_maps=True,
                    use_occlusion_maps=True,
                    enable_fog=True,
                    exposure=EXPOSURE_EV,
                    msaa_samples=msaa,
                )
            except Exception as exc:  # simplepbr / Panda3D raise plain Exception
                regions = [str(r.getCamera()) for r in self.base.win.getDisplayRegions()]
                self.close()
                raise PlantRuntimeError(
                    f"the PBR pipeline could not start on the {mode} window: {exc} "
                    f"(camera {self.base.cam}, display regions {regions})"
                ) from exc
            use_shadows = shadows
        if mode == "offscreen":  # every frame is copied to RAM by the driver (see frame_bgra)
            from panda3d.core import GraphicsOutput, Texture

            self._ram_frame = Texture("plant_frame")
            self.base.win.addRenderTexture(self._ram_frame, GraphicsOutput.RTMCopyRam)
        gsg = self.base.win.getGsg()
        self.info = EngineInfo(
            mode=mode,
            renderer=str(gsg.getDriverRenderer()) if gsg else "unknown",
            gl_version=str(gsg.getDriverVersion()) if gsg else "unknown",
            size=(width, height),
            pbr=pbr,
            shadows=use_shadows,
        )
        _log.info("3D engine open: %s", self.info)
        return self.info

    def set_environment(self, env_map: Any) -> bool:
        """Use a simplepbr ``EnvMap`` for image-based lighting.

        Returns:
            Whether it was applied (False without the PBR pipeline).
        """
        if self.pipeline is None:
            return False
        self.pipeline.env_map = env_map
        return True

    def set_watermark(self, text: str) -> None:
        """Show ``text`` in the top-left corner of every frame ("" removes it).

        It is part of the rendered image, so screenshots and exported videos carry it too.
        """
        self.watermark_text = text
        self._draw_watermark(self.info.size if self.info is not None else None)

    def _draw_watermark(self, size: tuple[int, int] | None) -> None:
        from panda3d.core import TextNode, TransparencyAttrib

        if self._watermark is not None:
            self._watermark.removeNode()
            self._watermark = None
        if not self.watermark_text or not self.is_open or size is None:
            return
        w, h = max(1, size[0]), max(1, size[1])
        node = self.base.render2d.attachNewNode("plant_watermark")
        node.setPos(-1.0, 0.0, 1.0)  # pixel coordinates: origin top-left, z up
        node.setScale(2.0 / w, 1.0, 2.0 / h)
        node.setTransparency(TransparencyAttrib.MAlpha)
        node.setBin("fixed", WATERMARK_BIN)
        px = max(WATERMARK_MIN_PX, WATERMARK_FRACTION * h)
        tn = TextNode("plant_watermark_text")
        tn.setText(self.watermark_text)
        tn.setTextColor(*WATERMARK_RGBA)
        tn.setShadow(0.06, 0.06)
        tn.setShadowColor(*WATERMARK_SHADOW_RGBA)
        text = node.attachNewNode(tn)
        text.setScale(px)
        text.setPos(WATERMARK_MARGIN_PX, 0.0, -WATERMARK_MARGIN_PX - px)
        self._watermark = node

    def resize(self, size: tuple[int, int]) -> None:
        """Follow the host widget's size (an off-screen buffer is resized in place)."""
        from dataclasses import replace

        from panda3d.core import WindowProperties

        if not self.is_open or self.info is None:
            return
        width, height = max(1, int(size[0])), max(1, int(size[1]))
        if (width, height) == self.info.size:
            return
        if self.info.mode == "offscreen":
            self.base.win.setSize(width, height)
            # ShowBase's window-event handler expects a window, so do its two jobs here
            self.base.camLens.setAspectRatio(width / height)
            if self.pipeline is not None:
                self.pipeline._filtermgr.resizeBuffers()
        else:
            props = WindowProperties()
            props.setSize(width, height)
            self.base.win.requestProperties(props)
        self.info = replace(self.info, size=(width, height))
        self._draw_watermark((width, height))

    def close(self) -> None:
        """Close the render target (the ShowBase itself lives on for the process)."""
        self._busy = True  # no frame may start while the pipeline is torn down
        try:
            self._close()
        finally:
            self._busy = False

    def _close(self) -> None:
        if self._watermark is not None:
            self._watermark.removeNode()
            self._watermark = None
        if self.pipeline is not None:
            # simplepbr keeps a filter manager (off-screen buffers bound to the camera) and an
            # update task; both must go before the window, or a reopened window cannot use PBR
            self.pipeline._filtermgr.cleanup()
            self.base.taskMgr.remove(_PBR_TASK)
            self.base.render.clearShader()
            self.base.render.clearMaterial()
        if self.is_open:
            self.base.closeWindow(self.base.win)
            self.base.win = None
            self.base.graphicsEngine.renderFrame()
            self.base.graphicsEngine.syncFrame()  # the draw thread has really closed it
            # with the draw thread, closeWindow cannot tell which cameras belonged to the window
            # (their display regions are already gone in its stage) and keeps them; drop them,
            # or the next window's camera is not ``base.cam`` and simplepbr finds no region
            for cam in list(self.base.camList):
                cam.removeNode()
            self.base.camList = []
            self.base.cam = None  # makeCamera adopts the next window's camera as base.cam
        self.pipeline = None
        self.info = None
        self._ram_frame = None
        self._frame_times.clear()
        self._last = None

    # -- frames ---------------------------------------------------------------------------
    def step(self) -> None:
        """Run one task-manager step (renders one frame) and record its time.

        Re-entrant calls are ignored: an embedded Panda3D window pumps Windows messages during
        its step, which can run a Qt timer that asks for another step.
        """
        if self._busy or not self.is_open:
            return
        self._busy = True
        try:
            self.base.taskMgr.step()
            # wait for the draw thread: the frame read back next shows this step's scene
            self.base.graphicsEngine.syncFrame()
        finally:
            self._busy = False
        now = time.perf_counter()
        if self._last is not None:
            self._frame_times.append(now - self._last)
        self._last = now

    def reset_stats(self) -> None:
        """Forget the recorded frame times."""
        self._frame_times.clear()
        self._last = None

    def stats(self) -> FrameStats:
        """Median and 95th-percentile frame time of the recent frames."""
        if not self._frame_times:
            return FrameStats(0, 0.0, 0.0)
        ms = np.asarray(self._frame_times) * _MS_PER_S
        return FrameStats(
            frames=len(ms),
            p50_ms=float(np.percentile(ms, 50.0)),
            p95_ms=float(np.percentile(ms, _PERCENTILE_P95)),
        )

    def frame_rgb(self) -> np.ndarray[Any, np.dtype[np.uint8]]:
        """The current frame of an **off-screen** view as an ``(h, w, 3)`` uint8 array.

        On-screen views (embedded or own window) are never read back: OpenGL leaves pixels
        undefined where the window is covered, and on Windows such a read returns whatever the
        screen shows there, which can be another program. Images for reports, tests, the MP4 tour
        and the Qt mirror therefore always come from an off-screen buffer.

        Raises:
            ExportError: If no off-screen view is open or no image comes back.
        """
        if not self.is_open or self.info is None:
            raise ExportError("no 3D view is open")
        if self.info.mode != "offscreen":
            raise ExportError(
                "on-screen 3D views are not read back (they could contain other screen content); "
                "use an off-screen view for images"
            )
        tex = self.base.win.getScreenshot()
        if tex is None or not tex.hasRamImage():
            raise ExportError("the 3D view returned no image")
        data = np.frombuffer(tex.getRamImageAs("RGB"), dtype=np.uint8)
        h, w = tex.getYSize(), tex.getXSize()
        return np.flipud(data.reshape(h, w, 3)).copy()

    def frame_bgra(self) -> tuple[memoryview, int, int] | None:
        """The last off-screen frame as raw 8-bit BGRA rows, **bottom row first**, and its size.

        This is the fast path for the Qt mirror: the driver copies each frame to RAM as it is
        rendered, so no extra read or conversion happens here (``frame_rgb`` converts and flips).

        Returns:
            None while there is no frame in RAM (before the first frame, and for a frame after
            the buffer was resized): the mirror keeps its previous image.

        Raises:
            ExportError: If no off-screen view is open, or the frame is not 8-bit BGRA.
        """
        tex = self._ram_frame
        if not self.is_open or tex is None:
            raise ExportError("no off-screen 3D view is open")
        if not tex.hasRamImage():
            return None
        if tex.getNumComponents() != 4 or tex.getComponentWidth() != 1:
            raise ExportError("the 3D frame is not 8-bit BGRA")
        return memoryview(tex.getRamImage()), tex.getXSize(), tex.getYSize()

    def screenshot(self, path: Path) -> Path:
        """Save the current frame as an image (format from the suffix); see :meth:`frame_rgb`.

        Raises:
            ExportError: If nothing is open or the file cannot be written.
        """
        import imageio.v3 as iio

        rgb = self.frame_rgb()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            iio.imwrite(path, rgb)
        except (OSError, ValueError) as exc:
            raise ExportError(f"could not write {path}: {exc}") from exc
        return path


_engine: Engine | None = None


def get_engine() -> Engine:
    """The process-wide engine (created on first call, with no window)."""
    global _engine
    if _engine is None:
        _engine = Engine()
    return _engine
