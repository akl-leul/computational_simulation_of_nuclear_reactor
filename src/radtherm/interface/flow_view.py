"""Flow / Ride the Flow tab: the Phase 11 flow animation in the GUI.

The tab has its own :class:`ChannelScene` (Phase 12 Q5) with a :class:`FlowAnimation` driven by a
30 fps ``QTimer``. Modes: Ride the Flow (Qt HUD panel beside the view, "jump to z"), fly-through
(W/S/A/D/Q/E; interactive 3D only) and the guided tour. Under the view, the timeline bar shows a
transient's events; clicking one jumps there and moves the shared time cursor.

MP4 recording (:class:`RecordingJob`) renders frame by frame on the GUI thread in timer-driven
chunks, so the window stays responsive and VTK never leaves the GUI thread (Phase 12 Q7).

Owner: Siyam S. Buzuneh · Leul A. Kassahun.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.hud_overlay import HudOverlay
from radtherm.interface.results_view import TimeCursor
from radtherm.interface.timeline_bar import TimelineBar
from radtherm.interface.viewer_3d import make_host
from radtherm.services.errors import describe
from radtherm.services.types import ExportError, TransientResult
from radtherm.visualization.camera import CameraPreset
from radtherm.visualization.camera.fly_through import FlyThroughCamera
from radtherm.visualization.camera.guided_tour import GuidedTour
from radtherm.visualization.camera.presets import CameraState
from radtherm.visualization.camera.ride_the_flow import RideTheFlow
from radtherm.visualization.flow.particles import (
    DEFAULT_PARTICLES,
    PARTICLE_RANGE,
    ParticleSettings,
)
from radtherm.visualization.flow_visualization import (
    DEFAULT_SPEED,
    FRAME_DT_S,
    SPEED_RANGE,
    FlowAnimation,
    speed_indicator,
)
from radtherm.visualization.reactor_3d import ChannelScene
from radtherm.visualization.recording import Recorder, capture_frame

__all__ = [
    "FLOW_FPS",
    "JITTER_AMPLITUDE",
    "RECORD_CHUNK_FRAMES",
    "FlowTab",
    "RecordingJob",
    "slider_from_speed",
    "speed_from_slider",
]

_LOG = logging.getLogger(__name__)
FLOW_FPS = 30
SPEED_STEPS = 100
"""Speed slider resolution (log scale over SPEED_RANGE)."""
JITTER_AMPLITUDE = 0.05
"""Cosmetic jitter amplitude when the jitter box is ticked (labelled on screen)."""
RECORD_CHUNK_FRAMES = 4
"""Frames rendered per timer tick while recording."""
Z_STEPS = 200
TRANSIENT_RECORD_SPEED = 1.0
"""Transient recordings run the whole scenario in real time."""


def speed_from_slider(value: int) -> float:
    """Playback speed for a slider position (log scale over SPEED_RANGE)."""
    lo, hi = SPEED_RANGE
    return float(lo * (hi / lo) ** (value / SPEED_STEPS))


def slider_from_speed(speed: float) -> int:
    """Slider position for a playback speed."""
    lo, hi = SPEED_RANGE
    return round(SPEED_STEPS * math.log(speed / lo) / math.log(hi / lo))


class RecordingJob(QObject):
    """Records the Flow view to MP4 in chunks of frames on the GUI thread.

    Signals:
        progress(done, total), finished(path), failed(report: ErrorReport), cancelled().
    """

    progress = Signal(int, int)
    finished = Signal(str)
    failed = Signal(object)
    cancelled = Signal()

    def __init__(self, tab: FlowTab, path: Path, n_frames: int) -> None:
        super().__init__(tab)
        self.tab = tab
        self.path = path
        self.total = n_frames
        self.done = 0
        self.recorder = Recorder(path)
        self._stop = False
        self.timer = QTimer(self)
        self.timer.setInterval(0)
        self.timer.timeout.connect(self._chunk)

    def start(self) -> None:
        """Begin (returns at once; frames are rendered on the event loop)."""
        self.timer.start()

    def cancel(self) -> None:
        """Stop after the current chunk; the partial file is kept."""
        self._stop = True

    def _chunk(self) -> None:
        anim = self.tab.animation
        try:
            for _ in range(RECORD_CHUNK_FRAMES):
                if self._stop or self.done >= self.total or anim is None:
                    break
                anim.step()
                self.recorder.add_frame(capture_frame(self.tab.host.plotter))
                self.done += 1
        except ExportError as exc:
            self.timer.stop()
            self.recorder.close()
            self.failed.emit(describe(exc))
            return
        self.progress.emit(self.done, self.total)
        if self._stop or self.done >= self.total or anim is None:
            self.timer.stop()
            self.recorder.close()
            self.tab.host.refresh()
            if self._stop:
                self.cancelled.emit()
            else:
                self.finished.emit(str(self.path))


class FlowTab(QWidget):
    """Flow animation, camera modes, timeline and recording."""

    def __init__(self, cursor: TimeCursor, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.time_cursor = cursor
        self.host = make_host(self)
        self.scene: ChannelScene | None = None
        self.animation: FlowAnimation | None = None
        self.ride: RideTheFlow | None = None
        self.fly: FlyThroughCamera | None = None
        self.tour: GuidedTour | None = None
        self.tour_frames: list[tuple[CameraState, str]] = []
        self.tour_index = 0
        self.recording: RecordingJob | None = None
        self.clock = QElapsedTimer()

        self.play_button = QPushButton("Play")
        self.step_button = QPushButton("Step")
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(0, SPEED_STEPS)
        self.speed_slider.setValue(slider_from_speed(DEFAULT_SPEED))
        self.speed_slider.setAccessibleName("Playback speed")
        self.speed_label = QLabel(speed_indicator(DEFAULT_SPEED))
        self.particles = QSpinBox()
        self.particles.setRange(*PARTICLE_RANGE)
        self.particles.setSingleStep(100)
        self.particles.setValue(DEFAULT_PARTICLES)
        self.particles.setSuffix(" particles")
        self.trails = QCheckBox("Trails")
        self.glyphs = QCheckBox("Velocity glyphs")
        self.band = QCheckBox("Near-wall band")
        self.band.setChecked(True)
        self.pressure = QCheckBox("Pressure band")
        self.jitter = QCheckBox("Cosmetic jitter")
        self.ride_button = QPushButton("Ride the Flow")
        self.fly_button = QPushButton("Fly-through")
        self.tour_button = QPushButton("Guided tour")
        for b in (self.ride_button, self.fly_button, self.tour_button):
            b.setCheckable(True)
        if not self.host.interactive:
            self.fly_button.setEnabled(False)
            self.fly_button.setToolTip("Fly-through needs interactive 3D (keyboard and mouse).")
        self.z_slider = QSlider(Qt.Orientation.Horizontal)
        self.z_slider.setRange(0, Z_STEPS)
        self.z_slider.setAccessibleName("Jump to z")
        self.z_label = QLabel("Jump to z")
        self.hud = HudOverlay()
        self.hud.setVisible(False)
        self.timeline = TimelineBar()
        self.caption = QLabel()
        self.caption.setWordWrap(True)
        self.empty = QLabel("No results yet: set the parameters and press Run.")

        row1 = QHBoxLayout()
        for w in (self.play_button, self.step_button, QLabel("Speed"), self.speed_slider):
            row1.addWidget(w)
        row1.addWidget(self.speed_label)
        row1.addWidget(self.particles)
        row2 = QHBoxLayout()
        for box in (self.trails, self.glyphs, self.band, self.pressure, self.jitter):
            row2.addWidget(box)
        row2.addStretch(1)
        for w in (self.ride_button, self.fly_button, self.tour_button):
            row2.addWidget(w)
        zrow = QHBoxLayout()
        zrow.addWidget(self.z_label)
        zrow.addWidget(self.z_slider, 1)
        view = QHBoxLayout()
        view.addWidget(self.host.widget, 1)
        view.addWidget(self.hud)
        lay = QVBoxLayout(self)
        lay.addLayout(row1)
        lay.addLayout(row2)
        lay.addWidget(self.empty)
        lay.addLayout(view, 1)
        lay.addLayout(zrow)
        lay.addWidget(self.caption)
        lay.addWidget(self.timeline)
        self._show_z(False)

        self.timer = QTimer(self)
        self.timer.setInterval(round(1000 / FLOW_FPS))
        self.timer.timeout.connect(self._tick)
        self.play_button.clicked.connect(self.toggle_play)
        self.step_button.clicked.connect(self.step)
        self.speed_slider.valueChanged.connect(self._speed_changed)
        self.particles.editingFinished.connect(self.rebuild_animation)
        for box in (self.trails, self.glyphs, self.pressure, self.jitter):
            box.toggled.connect(lambda *_: self.rebuild_animation())
        self.band.toggled.connect(self._band_toggled)
        self.ride_button.toggled.connect(self.set_ride)
        self.fly_button.toggled.connect(self.set_fly)
        self.tour_button.toggled.connect(self.set_tour)
        self.z_slider.sliderReleased.connect(self._jump_z)
        self.timeline.markerClicked.connect(self.jump_to_event)
        self.timeline.scrubbed.connect(self.scrub)
        self.stale = True
        cursor.resultChanged.connect(lambda _: self._result_changed())
        cursor.timeChanged.connect(self._cursor_moved)
        self._result_changed()

    # -- building -----------------------------------------------------------------------------
    @property
    def speed(self) -> float:
        """Playback speed from the slider."""
        return speed_from_slider(self.speed_slider.value())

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
        """New scene and animation for the cursor's result."""
        self.stale = False
        self._end_modes()
        self.timer.stop()
        if self.animation is not None:
            self.animation.close()
        self.animation = None
        self.host.plotter.clear()
        self.host.plotter.remove_all_lights()
        self.scene = None
        result = self.time_cursor.result
        self.empty.setVisible(result is None)
        self.timeline.setVisible(isinstance(result, TransientResult))
        if result is None:
            self.host.refresh()
            return
        # A transient's flow starts at the beginning of the run, so Play shows its events.
        start = float(result.times_s[0]) if isinstance(result, TransientResult) else None
        self.scene = ChannelScene(self.host.plotter, result, time_s=start)
        self.scene.cutaway = True
        self.scene.set_blueprint(False)  # one rebuild with the cutaway
        self.scene.camera_to(CameraPreset.ISOMETRIC)
        self.rebuild_animation()

    def rebuild_animation(self) -> None:
        """New particles with the current settings (the scene is kept)."""
        if self.scene is None:
            return
        self._end_modes()
        playing = self.animation.playing if self.animation is not None else False
        if self.animation is not None:
            self.animation.close()
        settings = ParticleSettings(
            count=self.particles.value(),
            jitter=JITTER_AMPLITUDE if self.jitter.isChecked() else 0.0,
        )
        self.animation = FlowAnimation(
            self.scene,
            settings,
            speed=self.speed,
            trails=self.trails.isChecked(),
            glyphs=self.glyphs.isChecked(),
            wall_band=self.band.isChecked(),
            pressure=self.pressure.isChecked(),
        )
        anim = self.animation
        if anim.flow.is_transient:
            start = float(anim.flow.times_s[0])
            self.timeline.set_run(start, anim.flow.end_time_s, anim.events)
            self.timeline.set_time(anim.time_s)
        if playing:
            anim.play()
        self._sync_buttons()
        self.host.refresh()
        self.timer.start()

    # -- playback -----------------------------------------------------------------------------
    def toggle_play(self) -> None:
        """Play / pause the animation."""
        if self.animation is None:
            return
        if self.animation.playing:
            self.animation.pause()
        else:
            self.animation.play()
            self.clock.invalidate()
        self._sync_buttons()

    def step(self) -> None:
        """Advance one frame."""
        if self.animation is not None:
            self.animation.step()
            self._after_frame()

    def jump_to_event(self, index: int) -> None:
        """Jump to timeline event ``index`` and move the shared cursor there."""
        if self.animation is None or not self.animation.events:
            return
        event = self.animation.jump_to_event(index)
        self.time_cursor.set_time(event.time_s)
        self._after_frame()

    def scrub(self, time_s: float) -> None:
        """Move the animation clock (transients)."""
        if self.animation is not None and self.animation.flow.is_transient:
            self.animation.set_time(time_s)
            self._after_frame()

    # -- camera modes -------------------------------------------------------------------------
    def set_ride(self, on: bool) -> None:
        """Start / stop Ride the Flow."""
        if self.animation is None:
            self.ride_button.setChecked(False)
            return
        if on:
            self._end_modes(keep="ride")
            self.ride = RideTheFlow(self.animation, text_hud=False)
            self.ride.attach()
            if self.host.interactive:
                self.ride.bind_controls()
            self.hud.setVisible(True)
            self._show_z(True)
        elif self.ride is not None:
            self.ride.release()
            self.ride = None
            self.hud.setVisible(False)
            self.hud.clear()
            self._show_z(False)
        self._after_frame()

    def set_fly(self, on: bool) -> None:
        """Start / stop the fly-through camera (interactive 3D only)."""
        if self.scene is None:
            self.fly_button.setChecked(False)
            return
        if on:
            self._end_modes(keep="fly")
            self.fly = FlyThroughCamera(self.scene.case, self.scene.axial_scale)
            self.fly.bind_keys(self.host.plotter)
            self.fly.apply(self.host.plotter)
            self.caption.setText("Fly-through: W/S move, A/D turn, Q/E look up/down.")
        else:
            self.fly = None
            self.caption.setText("")
            self.scene.camera_to(CameraPreset.ISOMETRIC)
        self.host.refresh()

    def set_tour(self, on: bool) -> None:
        """Start / stop the guided tour."""
        if self.scene is None:
            self.tour_button.setChecked(False)
            return
        if on:
            self._end_modes(keep="tour")
            self.tour = GuidedTour(self.scene)
            self.tour_frames = list(self.tour.frames())
            self.tour_index = 0
        elif self.tour is not None:
            self.tour.close()
            self.tour = None
            self.caption.setText("")
            self.scene.camera_to(CameraPreset.ISOMETRIC)
            self.host.refresh()

    def _end_modes(self, keep: str = "") -> None:
        if keep != "ride" and self.ride_button.isChecked():
            self.ride_button.setChecked(False)
        if keep != "fly" and self.fly_button.isChecked():
            self.fly_button.setChecked(False)
        if keep != "tour" and self.tour_button.isChecked():
            self.tour_button.setChecked(False)

    # -- recording ----------------------------------------------------------------------------
    def record_frames(self) -> int:
        """Frames for one MP4: one transit (steady) or the whole run in real time (transient)."""
        anim = self.animation
        if anim is None:
            return 0
        if anim.flow.is_transient:
            span = anim.flow.end_time_s - float(anim.flow.times_s[0])
            return math.ceil(span / (TRANSIENT_RECORD_SPEED * FRAME_DT_S))
        return math.ceil(anim.snapshot.transit_time_s / (anim.speed * FRAME_DT_S))

    def start_recording(self, path: Path, n_frames: int | None = None) -> RecordingJob | None:
        """Start an MP4 recording of the view (None if there is nothing to record).

        Args:
            path: Output MP4.
            n_frames: Frames to record; default :meth:`record_frames` (the self-test uses a few).
        """
        anim = self.animation
        if anim is None:
            return None
        anim.pause()
        if anim.flow.is_transient:
            anim.set_speed(TRANSIENT_RECORD_SPEED)
            anim.set_time(float(anim.flow.times_s[0]))
            anim.loop = False
        job = RecordingJob(self, path, self.record_frames() if n_frames is None else n_frames)
        job.finished.connect(lambda _: self._recording_done())
        job.cancelled.connect(self._recording_done)
        job.failed.connect(lambda _: self._recording_done())
        self.recording = job
        self.timer.stop()
        job.start()
        return job

    def _recording_done(self) -> None:
        self.recording = None
        if self.animation is not None:
            self.animation.loop = True
            self.animation.set_speed(self.speed)
        self.host.refresh()
        self.timer.start()

    # -- per frame ----------------------------------------------------------------------------
    def _tick(self) -> None:
        anim = self.animation
        if anim is None or not self.isVisible():
            self.clock.invalidate()
            return
        if self.clock.isValid():
            dt = self.clock.restart() / 1000.0
        else:
            self.clock.start()
            dt = 0.0
        moved = False
        if anim.playing:
            anim.advance(min(dt, 0.25))
            moved = True
        if self.tour is not None and self.tour_index < len(self.tour_frames):
            self.tour.apply_frame(self.tour_frames[self.tour_index])
            self.caption.setText(self.tour.caption)
            self.tour_index += 1
            moved = True
        if moved:
            self._after_frame()

    def _after_frame(self) -> None:
        anim = self.animation
        if anim is None:
            return
        if self.ride is not None and self.scene is not None:
            self.ride.update()
            self.hud.show_state(self.ride.hud(), self.scene.unit)
            z = self.ride.hud().z_m
            self.z_slider.blockSignals(True)
            self.z_slider.setValue(round(Z_STEPS * z / anim.flow.length_m))
            self.z_slider.blockSignals(False)
        if anim.flow.is_transient:
            self.timeline.set_time(anim.time_s)
        self._sync_buttons()
        self.host.refresh()

    def _cursor_moved(self, time_s: float) -> None:
        anim = self.animation
        if not self.stale and anim is not None and anim.flow.is_transient and not anim.playing:
            anim.set_time(time_s)
            self._after_frame()

    def _speed_changed(self, *_: object) -> None:
        speed = self.speed
        self.speed_label.setText(speed_indicator(speed))
        if self.animation is not None:
            self.animation.set_speed(speed)
            self.host.refresh()

    def _band_toggled(self, on: bool) -> None:
        if self.animation is not None:
            self.animation.set_wall_band_visible(on)
            self.host.refresh()

    def _jump_z(self) -> None:
        if self.ride is not None and self.animation is not None:
            self.ride.jump_to(self.animation.flow.length_m * self.z_slider.value() / Z_STEPS)
            self._after_frame()

    def _show_z(self, on: bool) -> None:
        self.z_slider.setVisible(on)
        self.z_label.setVisible(on)

    def _sync_buttons(self) -> None:
        playing = self.animation is not None and self.animation.playing
        self.play_button.setText("Pause" if playing else "Play")

    def texts(self) -> list[str]:
        """Flow labels on screen (for tests and accessibility)."""
        return self.animation.texts() if self.animation is not None else []

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop the timer and release the render window."""
        self.timer.stop()
        self.host.close()
        super().closeEvent(event)
