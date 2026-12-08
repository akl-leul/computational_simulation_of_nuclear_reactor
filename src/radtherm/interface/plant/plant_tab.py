"""The "Power Plant" tab (ADR-0003): the 3D plant world, embedded in Qt (ADR-0004).

The 3D engine starts the first time the tab is shown, so the v1 tabs and tests never pay for it.
Three ways to show it, tried in this order:

* **embedded**: Panda3D draws into a native child widget (``winId``) on a real desktop;
* **mirror**: Panda3D renders off-screen and each frame is copied into a ``QLabel``. This is used
  on Qt's ``offscreen`` / ``minimal`` platforms (tests, CI) and if embedding fails;
* **window**: Panda3D's own window (Plant → Open in separate window).

A ``QTimer`` drives the frames; it stops while the tab is hidden.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QGuiApplication, QHideEvent, QImage, QPixmap, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from radtherm.services.plant_service import (
    PLANT_DISCLAIMER,
    PlantSession,
    PlantView3D,
    plant3d_availability,
)
from radtherm.utils.exceptions import RadthermError

__all__ = ["FRAME_INTERVAL_MS", "PlantTab", "uses_mirror"]

_log = logging.getLogger(__name__)

FRAME_INTERVAL_MS = 16
"""Timer interval driving the 3D frames (about 60 Hz)."""
STATS_INTERVAL_FRAMES = 60
_HEADLESS_PLATFORMS = ("offscreen", "minimal")
_MIN_VIEW_PX = (320, 240)


def uses_mirror() -> bool:
    """Whether the Qt platform cannot host a native child window (tests, CI)."""
    return QGuiApplication.platformName() in _HEADLESS_PLATFORMS


class _NativeHost(QWidget):
    """A native child widget that Panda3D draws into; Qt never paints it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_NativeWindow)
        self.setAttribute(Qt.WidgetAttribute.WA_PaintOnScreen)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setMinimumSize(*_MIN_VIEW_PX)

    def paintEngine(self) -> None:  # type: ignore[override]
        """No Qt painting: the native window belongs to Panda3D."""
        return None


class PlantTab(QWidget):
    """The Power Plant workspace: the running plant shown in the 3D view, and a status line.

    Args:
        parent: Parent widget.
        work_dir: Folder for the generated 3D assets (default: the per-user cache).
        hot_rod: Run the hot-rod fuel-channel solver alongside the plant.
    """

    def __init__(
        self, parent: QWidget | None = None, *, work_dir: Path | None = None, hot_rod: bool = True
    ) -> None:
        super().__init__(parent)
        self.view3d = PlantView3D()
        self.session: PlantSession | None = None
        self.hot_rod = hot_rod
        self.work_dir = work_dir
        self.mode: str | None = None
        self.failure: str = ""
        self._frames = 0
        self.available, self.unavailable_reason = plant3d_availability()

        self.banner = QLabel(PLANT_DISCLAIMER)
        self.banner.setObjectName("plantDisclaimer")
        self.banner.setWordWrap(True)
        self.status = QLabel()
        self.status.setObjectName("plantStatus")
        self.window_button = QPushButton("Open in separate window")
        self.window_button.setEnabled(self.available)
        self.window_button.clicked.connect(lambda: self.start("window"))
        top = QHBoxLayout()
        top.addWidget(self.banner, 1)
        top.addWidget(self.window_button)

        self.host = _NativeHost()
        self.mirror = QLabel()
        self.mirror.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mirror.setMinimumSize(*_MIN_VIEW_PX)
        self.message = QLabel(self.unavailable_reason)
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.host, 1)
        lay.addWidget(self.mirror, 1)
        lay.addWidget(self.message, 1)
        lay.addWidget(self.status)
        self.host.hide()
        self.mirror.hide()
        self.message.setVisible(not self.available)

        self.timer = QTimer(self)
        self.timer.setInterval(FRAME_INTERVAL_MS)
        self.timer.timeout.connect(self._tick)

    # -- lifecycle ----------------------------------------------------------------------------
    def start(self, mode: str | None = None) -> bool:
        """Open the 3D view (``mode`` None: embedded, or mirror when that is not possible).

        Returns:
            True if a view is running. On failure the reason is shown in the tab.
        """
        if not self.available:
            return False
        wanted = mode or ("mirror" if uses_mirror() else "embedded")
        self.stop()
        order = [wanted] if wanted != "embedded" else ["embedded", "mirror"]
        for candidate in order:
            try:
                self._open(candidate)
            except RadthermError as exc:
                self.failure = f"{candidate}: {exc}"
                _log.warning("3D plant view (%s) failed: %s", candidate, exc)
                self.view3d.close()
                continue
            self.mode = candidate
            self._start_session()
            self.timer.start()
            self._show_status()
            return True
        self.message.setText(f"The 3D plant view could not start. {self.failure}")
        self.message.show()
        return False

    def _open(self, mode: str) -> None:
        self.host.setVisible(mode == "embedded")
        self.mirror.setVisible(mode == "mirror")
        self.message.hide()
        if mode == "embedded":
            self.host.show()
            QGuiApplication.processEvents()
            self.view3d.open(
                "embedded",
                self._size(self.host),
                parent_handle=int(self.host.winId()),
                work_dir=self.work_dir,
            )
        elif mode == "mirror":
            self.view3d.open("offscreen", self._size(self.mirror), work_dir=self.work_dir)
        else:
            self.view3d.open("window", (1280, 720), work_dir=self.work_dir)
            self.message.setText("The 3D plant is open in its own window.")
            self.message.show()

    @staticmethod
    def _size(widget: QWidget) -> tuple[int, int]:
        ratio = widget.devicePixelRatioF()
        width = max(widget.width(), _MIN_VIEW_PX[0])
        height = max(widget.height(), _MIN_VIEW_PX[1])
        return int(width * ratio), int(height * ratio)

    def _start_session(self) -> None:
        if self.session is None:
            self.session = PlantSession(self.view3d.cfg, hot_rod=self.hot_rod)
        if not self.session.running:
            self.session.start()

    def stop(self) -> None:
        """Stop the frames and the plant, and close the 3D view."""
        self.timer.stop()
        if self.session is not None:
            self.session.stop()
            self.session = None
        self.view3d.close()
        self.mode = None

    # -- frames -------------------------------------------------------------------------------
    def _tick(self) -> None:
        try:
            if self.session is not None:
                self.view3d.update(self.session.latest())
            self.view3d.step()
            if self.mode == "mirror":
                self._mirror_frame()
        except RadthermError as exc:
            self.timer.stop()
            self.failure = str(exc)
            self.message.setText(f"The 3D plant view stopped: {exc}")
            self.message.show()
            return
        self._frames += 1
        if self._frames % STATS_INTERVAL_FRAMES == 0:
            self._show_status()

    def _mirror_frame(self) -> None:
        rgb = self.view3d.frame_rgb()
        h, w, _ = rgb.shape
        image = QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self.mirror.setPixmap(QPixmap.fromImage(image))

    def _show_status(self) -> None:
        info = self.view3d.info
        stats = self.view3d.stats()
        if info is None:
            self.status.setText("")
            return
        fps = (
            f"{stats.fps_p50:.0f} fps (p95 {stats.p95_ms:.1f} ms)" if stats and stats.frames else ""
        )
        self.status.setText(f"{info.mode} · {info.renderer} · {fps}")

    # -- Qt events ----------------------------------------------------------------------------
    def showEvent(self, event: QShowEvent) -> None:
        """Start the 3D view on first show; resume the frames afterwards."""
        super().showEvent(event)
        if not self.available:
            return
        if self.mode is None:
            QTimer.singleShot(0, self.start)
        else:
            self.timer.start()

    def hideEvent(self, event: QHideEvent) -> None:
        """Pause the frames while the tab is hidden."""
        self.timer.stop()
        super().hideEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep the embedded window the size of its host."""
        super().resizeEvent(event)
        if self.mode == "embedded":
            self.view3d.resize(self._size(self.host))
