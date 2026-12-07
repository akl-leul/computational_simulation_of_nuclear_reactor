"""3D View tab, and the plotter host shared with the Flow tab.

A :class:`PlotterHost` is either

- **interactive**: a ``pyvistaqt.QtInteractor`` (mouse orbit, keys), used when Qt runs on a real
  windowing platform; or
- **static fallback**: an off-screen ``pv.Plotter`` whose frames are copied into a ``QLabel``.
  Camera presets, toggles and the time slider still work; mouse orbit does not. It is used under
  ``QT_QPA_PLATFORM=offscreen`` (where the QtInteractor gets no OpenGL context: measured in the
  Phase 12 plan), when ``RADTHERM_STATIC_3D=1`` is set, or if the interactor cannot be created.

Owner: Siyam S. Buzuneh · Leul A. Kassahun.
"""

from __future__ import annotations

import logging
import os
from typing import Any

import numpy as np
import pyvista as pv
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPixmap, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.results_view import TimeCursor, TimeSlider
from radtherm.services.types import Result
from radtherm.visualization.camera import CameraPreset
from radtherm.visualization.reactor_3d import DEFAULT_AXIAL_SCALE, ChannelScene, ColorMode
from radtherm.visualization.recording import capture_frame
from radtherm.visualization.scene.quality import DEFAULT_QUALITY, QualityLevel

__all__ = [
    "STATIC_ENV",
    "STATIC_LABEL",
    "PlotterHost",
    "Viewer3D",
    "interactive_available",
    "make_host",
]

_LOG = logging.getLogger(__name__)
STATIC_ENV = "RADTHERM_STATIC_3D"
STATIC_LABEL = "interactive 3D unavailable: static rendering"
_NO_GL_PLATFORMS = ("offscreen", "minimal")
DEFAULT_STATIC_SIZE = (800, 600)
SLICE_STEPS = 200


def interactive_available() -> bool:
    """True if a QtInteractor can be used (a real windowing platform, not forced static)."""
    if os.environ.get(STATIC_ENV, "") not in ("", "0"):
        return False
    return QGuiApplication.platformName() not in _NO_GL_PLATFORMS


class PlotterHost:
    """A PyVista plotter embedded in Qt; ``widget`` goes in a layout, ``plotter`` gets the scene.

    Use :func:`make_host`. Call :meth:`refresh` after changing the scene.
    """

    interactive: bool = False
    widget: QWidget
    plotter: Any

    def refresh(self) -> None:
        """Show the current scene."""
        raise NotImplementedError

    def close(self) -> None:
        """Release the render window."""
        self.plotter.close()


class _InteractiveHost(PlotterHost):
    interactive = True

    def __init__(self, parent: QWidget | None) -> None:
        from pyvistaqt import QtInteractor

        self.plotter = QtInteractor(parent)
        self.widget = self.plotter

    def refresh(self) -> None:
        self.plotter.render()


class _StaticLabel(QLabel):
    """Shows the off-screen frames; follows its own size."""

    def __init__(self, host: _StaticHost) -> None:
        super().__init__()
        self.host = host
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(160, 120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName("3D view (static rendering)")

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Render at the new size."""
        super().resizeEvent(event)
        size = event.size()
        if size.width() > 0 and size.height() > 0:
            self.host.resize(size.width(), size.height())


class _StaticHost(PlotterHost):
    interactive = False

    def __init__(self, parent: QWidget | None) -> None:
        self.plotter = pv.Plotter(off_screen=True, window_size=list(DEFAULT_STATIC_SIZE))
        self.label = _StaticLabel(self)
        self.frame: np.ndarray | None = None
        self.widget = QWidget(parent)
        lay = QVBoxLayout(self.widget)
        lay.setContentsMargins(0, 0, 0, 0)
        note = QLabel(STATIC_LABEL)
        note.setObjectName("staticNote")
        lay.addWidget(note)
        lay.addWidget(self.label, 1)

    def resize(self, width: int, height: int) -> None:
        if list(self.plotter.window_size) != [width, height]:
            self.plotter.window_size = [width, height]
            self.refresh()

    def refresh(self) -> None:
        frame = np.ascontiguousarray(capture_frame(self.plotter))
        self.frame = frame
        h, w = frame.shape[:2]
        image = QImage(frame.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        self.label.setPixmap(QPixmap.fromImage(image))


def make_host(parent: QWidget | None = None) -> PlotterHost:
    """Interactive host when possible, else the static fallback (logged)."""
    if interactive_available():
        try:
            return _InteractiveHost(parent)
        except Exception:  # any VTK/Qt failure: fall back, the log keeps why
            _LOG.exception("QtInteractor unavailable; using static 3D rendering")
    return _StaticHost(parent)


class Viewer3D(QWidget):
    """3D View tab: a :class:`ChannelScene` with its toggles, camera presets and time slider."""

    def __init__(self, cursor: TimeCursor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.time_cursor = cursor
        self.host = make_host(self)
        self.scene: ChannelScene | None = None
        self.quality = DEFAULT_QUALITY

        self.mode_box = QComboBox()
        for mode in ColorMode:
            self.mode_box.addItem(mode.value, mode)
        self.mode_box.setCurrentIndex(self.mode_box.findData(ColorMode.THERMAL))
        self.cutaway = QCheckBox("Cutaway")
        self.exploded = QCheckBox("Exploded")
        self.assembly = QCheckBox("Assembly context")
        self.blueprint = QCheckBox("Blueprint 3D")
        self.slice_on = QCheckBox("Slice")
        self.slice_slider = QSlider(Qt.Orientation.Horizontal)
        self.slice_slider.setRange(0, SLICE_STEPS)
        self.slice_slider.setValue(SLICE_STEPS // 2)
        self.scale_box = QDoubleSpinBox()
        self.scale_box.setRange(0.01, 1.0)
        self.scale_box.setSingleStep(0.01)
        self.scale_box.setDecimals(2)
        self.scale_box.setValue(DEFAULT_AXIAL_SCALE)
        self.scale_box.setPrefix("axial × ")
        self.quality_box = QComboBox()
        for level in QualityLevel:
            self.quality_box.addItem(level.value, level)
        self.quality_box.setCurrentIndex(self.quality_box.findData(DEFAULT_QUALITY))
        self.camera_buttons: dict[CameraPreset, QPushButton] = {}
        self.empty = QLabel("No results yet: set the parameters and press Run.")

        controls = QGridLayout()
        controls.addWidget(QLabel("Colour"), 0, 0)
        controls.addWidget(self.mode_box, 0, 1)
        for col, box in enumerate((self.cutaway, self.exploded, self.assembly, self.blueprint)):
            controls.addWidget(box, 0, 2 + col)
        controls.addWidget(self.slice_on, 1, 0)
        controls.addWidget(self.slice_slider, 1, 1, 1, 2)
        controls.addWidget(self.scale_box, 1, 3)
        controls.addWidget(QLabel("Quality"), 1, 4)
        controls.addWidget(self.quality_box, 1, 5)
        cams = QHBoxLayout()
        cams.addWidget(QLabel("Camera"))
        for preset in CameraPreset:
            button = QPushButton(preset.value)
            button.clicked.connect(lambda _=False, p=preset: self.camera_to(p))
            self.camera_buttons[preset] = button
            cams.addWidget(button)
        cams.addStretch(1)
        lay = QVBoxLayout(self)
        lay.addLayout(controls)
        lay.addLayout(cams)
        lay.addWidget(TimeSlider(cursor))
        lay.addWidget(self.empty)
        lay.addWidget(self.host.widget, 1)

        self.mode_box.currentIndexChanged.connect(lambda *_: self._apply(self._set_mode))
        self.cutaway.toggled.connect(lambda on: self._apply(lambda s: s.set_cutaway(on)))
        self.exploded.toggled.connect(lambda on: self._apply(lambda s: s.set_exploded(on)))
        self.assembly.toggled.connect(lambda on: self._apply(lambda s: s.set_assembly(on)))
        self.blueprint.toggled.connect(lambda on: self._apply(lambda s: s.set_blueprint(on)))
        self.slice_on.toggled.connect(lambda *_: self._apply(self._set_slice))
        self.slice_slider.valueChanged.connect(lambda *_: self._apply(self._set_slice))
        self.scale_box.valueChanged.connect(
            lambda v: self._apply(lambda s: s.set_axial_scale(float(v)))
        )
        self.quality_box.currentIndexChanged.connect(lambda *_: self.rebuild())
        self.stale = True
        cursor.resultChanged.connect(lambda _: self._result_changed())
        cursor.timeChanged.connect(lambda t: self._apply(lambda s: s.set_time(t)))
        self._result_changed()

    # -- public -------------------------------------------------------------------------------
    def _result_changed(self) -> None:
        """Rebuild now if visible, else when the tab is next shown (scenes take ~2 s)."""
        self.stale = True
        if self.isVisible():
            self.rebuild()

    def showEvent(self, event: QShowEvent) -> None:
        """Build a stale scene when the tab becomes visible."""
        super().showEvent(event)
        if self.stale:
            self.rebuild()

    def rebuild(self) -> None:
        """New scene for the cursor's result (or clear)."""
        self.stale = False
        result: Result | None = self.time_cursor.result
        self.empty.setVisible(result is None)
        self.host.plotter.clear()
        self.host.plotter.remove_all_lights()
        self.scene = None
        if result is None:
            self.host.refresh()
            return
        level = self.quality_box.currentData()
        self.scene = ChannelScene(
            self.host.plotter,
            result,
            quality=level,
            mode=self.mode_box.currentData(),
            axial_scale=self.scale_box.value(),
            time_s=self.time_cursor.time_s,
        )
        self.scene.cutaway = self.cutaway.isChecked()
        self.scene.exploded = self.exploded.isChecked()
        self.scene.assembly = self.assembly.isChecked()
        self.scene.set_blueprint(self.blueprint.isChecked())  # rebuilds once with all toggles
        self._set_slice(self.scene)
        self.scene.camera_to(CameraPreset.ISOMETRIC)
        self.host.refresh()

    def camera_to(self, preset: CameraPreset) -> None:
        """Move the camera to a preset."""
        self._apply(lambda s: s.camera_to(preset))

    def texts(self) -> list[str]:
        """On-screen labels of the scene (plus the static note)."""
        texts = self.scene.texts() if self.scene is not None else []
        return texts if self.host.interactive else [*texts, STATIC_LABEL]

    def closeEvent(self, event: Any) -> None:
        """Release the render window."""
        self.host.close()
        super().closeEvent(event)

    # -- helpers ------------------------------------------------------------------------------
    def _apply(self, change: Any) -> None:
        # A stale scene belongs to the previous result (e.g. steady): leave it until rebuilt.
        if self.scene is None or self.stale:
            return
        change(self.scene)
        self.host.refresh()

    def _set_mode(self, scene: ChannelScene) -> None:
        scene.set_mode(self.mode_box.currentData())

    def _set_slice(self, scene: ChannelScene) -> None:
        if not self.slice_on.isChecked():
            scene.set_slice(None)
            return
        length = scene.case.geometry.heated_length_m
        scene.set_slice(length * self.slice_slider.value() / SLICE_STEPS)
