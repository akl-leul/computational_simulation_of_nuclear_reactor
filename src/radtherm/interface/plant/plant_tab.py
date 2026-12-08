"""The "Power Plant" tab (ADR-0003): the 3D plant world, embedded in Qt (ADR-0004).

The 3D engine starts the first time the tab is shown, so the v1 tabs and tests never pay for it.
Three ways to show it, tried in this order:

* **mirror** (the default): Panda3D renders off-screen and the driver copies each frame to RAM;
  the frame is shown, scaled to fit, in a ``QLabel``. It works on every platform, follows the
  layout (the buffer is resized in place) and renders at the quality preset's render scale;
* **embedded** (``RADTHERM_PLANT_EMBED=1``): Panda3D draws into a native child widget
  (``winId``). On some Windows / Qt set-ups the child window stays black although Panda3D
  renders (seen on Windows 11, Qt 6.12, Iris Xe), so it is opt-in, with mirror as fallback;
* **window**: Panda3D's own window (Plant → Open in separate window).

A ``QTimer`` drives the frames; it stops while the tab is hidden.

Navigation (M7): orbit / fly / walk, a teleport menu, breadcrumbs of the zoom levels, Up one
level (Backspace), a clickable minimap and **Enter fuel rod**, which asks the main window to show
the plant's hot rod in the existing PyVista rod scene (:mod:`radtherm.interface.plant.handoff`).

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
import math
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QGuiApplication,
    QHideEvent,
    QImage,
    QKeySequence,
    QPixmap,
    QResizeEvent,
    QShortcut,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.plant.control_room import ControlRoomPanel
from radtherm.interface.plant.info_card import InfoCardPanel
from radtherm.interface.plant.minimap import Minimap
from radtherm.interface.plant.nav_input import NavInputCollector
from radtherm.interface.settings import AppSettings
from radtherm.services.plant_service import (
    NAV_MODES,
    PLANT_DISCLAIMER,
    QUALITY_NAMES,
    QUALITY_PRESETS,
    SYSTEMS,
    PlantSession,
    PlantView3D,
    QualityName,
    TourTimeline,
    breadcrumbs,
    minimap_shapes,
    plant3d_availability,
    resolve_quality,
    teleport_names,
)
from radtherm.utils.exceptions import RadthermError

if TYPE_CHECKING:
    from radtherm.services.plant_service import Pose


@dataclass
class TourRun:
    """A tour being played: its timeline, the stop poses and the tour time."""

    timeline: TourTimeline
    poses: list[Pose] = field(default_factory=list)
    t_s: float = 0.0


__all__ = ["FRAME_INTERVAL_MS", "PlantTab", "uses_mirror"]

_log = logging.getLogger(__name__)

FRAME_INTERVAL_MS = 16
"""Timer interval driving the 3D frames (about 60 Hz)."""
STATS_INTERVAL_FRAMES = 60
_HEADLESS_PLATFORMS = ("offscreen", "minimal")
_MIN_VIEW_PX = (320, 240)
ROD_ZONES = ("vessel", "assembly")
"""Zones from which "Enter fuel rod" is offered (the next level down is the rod)."""
UP_KEY = "Backspace"
CRUMB_SEP = "> "
HOVER_EVERY_FRAMES = 6
"""Hover picking runs every this many frames (a ray cast against the whole plant)."""
CARD_REFRESH_FRAMES = 10
"""The info card's live values refresh every this many frames."""
VIEW_SHARE = 0.62
"""Share of the tab's height the 3D view gets when the control room first opens."""
CONTROL_REFRESH_FRAMES = 15
"""The control-room views (console, alarms, mimic, trends, log) refresh every this many frames."""
ZONE_TITLES = {
    "site": "Site",
    "containment": "Containment",
    "vessel": "Vessel",
    "assembly": "Fuel assembly",
    "turbine_hall": "Turbine hall",
    "control_room": "Control room",
}


EMBED_ENV = "RADTHERM_PLANT_EMBED"
"""Set to 1 to try the embedded native window first (mirror is the default)."""
MIRROR_RESIZE_MS = 120
_MS_PER_S = 1000.0
"""The off-screen buffer follows the view's size this long after the last resize."""


FULL_EXIT_KEY = "Esc"
"""Key that leaves the full-screen 3D view."""


def uses_mirror() -> bool:
    """Whether the view starts in mirror mode.

    Always, unless ``RADTHERM_PLANT_EMBED=1`` on a platform that can host a native child window.
    """
    if QGuiApplication.platformName() in _HEADLESS_PLATFORMS:
        return True
    return os.environ.get(EMBED_ENV, "") != "1"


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

    Signals:
        enterRodRequested: The user asked to enter the fuel rod (hand-off to the rod scene).

    Args:
        parent: Parent widget.
        work_dir: Folder for the generated 3D assets (default: the per-user cache).
        hot_rod: Run the hot-rod fuel-channel solver alongside the plant.
        settings: Where the quality choice and the GPU probe result are kept (None: this
            session only).
    """

    enterRodRequested = Signal()

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        work_dir: Path | None = None,
        hot_rod: bool = True,
        settings: AppSettings | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.detected_quality: str | None = (
            settings.plant_detected_quality if settings is not None else None
        )
        self.view3d = PlantView3D()
        self.session: PlantSession | None = None
        self._last_frame_s: float | None = None
        self._shown_zone = ""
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
        self.quality_box = QComboBox()
        self.quality_box.addItem("Quality: Auto", "auto")
        for q in QUALITY_NAMES:
            self.quality_box.addItem(f"Quality: {q.capitalize()}", q)
        choice = settings.plant_quality if settings is not None else "auto"
        self.quality_box.setCurrentIndex(max(0, self.quality_box.findData(choice)))
        self.quality_box.setToolTip(
            "Render quality (shadows, anti-aliasing, detail distance, frame rate). Auto picks"
            " one from the graphics card."
        )
        self.quality_box.currentIndexChanged.connect(self._quality_changed)
        top = QHBoxLayout()
        top.addWidget(self.banner, 1)
        top.addWidget(self.quality_box)
        top.addWidget(self.window_button)
        self.full_button = QPushButton("Full screen")
        self.full_button.setCheckable(True)
        self.full_button.setEnabled(False)  # on while the mirrored view runs
        self.full_button.setToolTip(f"Show the 3D view full screen ({FULL_EXIT_KEY} to leave)")
        self.full_button.toggled.connect(self.set_full_screen)
        top.addWidget(self.full_button)
        self.full_window: QWidget | None = None
        self._full_on = False

        self.host = _NativeHost()
        self.nav_input = NavInputCollector(self)
        self.mirror = self._make_view_label()
        self.full_mirror: QLabel | None = None  # the full-screen window's own picture
        # when the buffer first stopped matching the view (perf_counter s), for the debounce
        self._size_stale_since: float | None = None

        self.mode_box = QComboBox()
        for m in NAV_MODES:
            self.mode_box.addItem(m.capitalize(), m)
        self.mode_box.setToolTip(
            "Orbit: drag to turn, right-drag to pan, wheel to zoom · Fly: drag to look, WASD, Q/E"
            " · Walk: WASD, drag to look, Space jump, C crouch, Shift run"
        )
        self.mode_box.currentIndexChanged.connect(self._mode_changed)
        self.teleport_button = QToolButton()
        self.teleport_button.setText("Teleport")
        self.teleport_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.teleport_button)
        self.teleport_actions: dict[str, QAction] = {}
        for name in teleport_names():
            act = menu.addAction(name)
            act.triggered.connect(lambda _=False, n=name: self.teleport(n))
            self.teleport_actions[name] = act
        self.teleport_button.setMenu(menu)
        self.up_button = QPushButton("Up one level")
        self.up_button.setToolTip(f"Up one zoom level ({UP_KEY})")
        self.up_button.clicked.connect(self.up_one_level)
        self.rod_button = QPushButton("Enter fuel rod")
        self.rod_button.setToolTip("Show the plant's hot rod in the 3D rod scene and Ride the Flow")
        self.rod_button.clicked.connect(self.enterRodRequested.emit)
        self.crumbs = QHBoxLayout()
        self.crumb_buttons: list[QPushButton] = []
        self.minimap = Minimap()
        self.minimap.clicked.connect(self._map_clicked)
        nav = QHBoxLayout()
        nav.addWidget(QLabel("Navigate"))
        nav.addWidget(self.mode_box)
        nav.addWidget(self.teleport_button)
        nav.addWidget(self.up_button)
        nav.addLayout(self.crumbs)
        nav.addStretch(1)
        nav.addWidget(self.rod_button)
        self.xray_button = QPushButton("X-ray")
        self.xray_button.setCheckable(True)
        self.xray_button.setToolTip("See through the containment, turbine hall and vessel shells")
        self.xray_button.toggled.connect(self._xray_toggled)
        self.labels_button = QPushButton("Labels")
        self.labels_button.setCheckable(True)
        self.labels_button.setToolTip("Callout labels on the major parts of this zone")
        self.system_box = QComboBox()
        self.system_box.addItem("Highlight: none", None)
        for system in SYSTEMS:
            self.system_box.addItem(f"Highlight: {system}", system)
        self.system_box.currentIndexChanged.connect(self._system_changed)
        self.tour_button = QPushButton("Tour")
        self.tour_button.setCheckable(True)
        self.tour_button.setToolTip("A guided tour with captions from the live plant values")
        self.tour_button.toggled.connect(self._tour_toggled)
        self.export_tour_button = QPushButton("Export tour video…")
        self.export_tour_button.clicked.connect(self._export_tour_clicked)
        nav.addWidget(self.tour_button)
        nav.addWidget(self.export_tour_button)
        nav.addWidget(self.xray_button)
        nav.addWidget(self.labels_button)
        nav.addWidget(self.system_box)
        self.nav_bar = QWidget()
        self.nav_bar.setLayout(nav)
        self.nav_bar.setEnabled(False)
        self.up_shortcut = QShortcut(QKeySequence(UP_KEY), self)
        self.up_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.up_shortcut.activated.connect(self.up_one_level)
        self.message = QLabel(self.unavailable_reason)
        self.message.setWordWrap(True)
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.nav_bar)
        view = QHBoxLayout()
        view.addWidget(self.host, 1)
        view.addWidget(self.mirror, 1)
        view.addWidget(self.message, 1)
        side = QVBoxLayout()
        side.addWidget(self.minimap)
        self.card = InfoCardPanel()
        self.card.setMaximumWidth(320)
        self.card.focusRequested.connect(self._focus)
        self.card.cutawayToggled.connect(self._cutaway)
        self.card.closed.connect(self._card_closed)
        self.card.showInMimic.connect(self._show_in_mimic)
        self.control_room: ControlRoomPanel | None = None
        self.tour: TourRun | None = None
        side.addWidget(self.card)
        side.addStretch(1)
        view.addLayout(side)
        self.view_box = QWidget()
        self.view_box.setLayout(view)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(self.view_box)
        self.splitter.setChildrenCollapsible(False)
        self._layout = lay
        lay.addWidget(self.splitter, 1)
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
            self._probe_quality()
            self._start_session()
            self.nav_bar.setEnabled(True)
            self.full_button.setEnabled(self.mode == "mirror")
            self._sync_nav()
            self.timer.setInterval(self.view3d.quality.frame_interval_ms)
            self.timer.start()
            self._show_status()
            return True
        self.message.setText(f"The 3D plant view could not start. {self.failure}")
        self.message.show()
        return False

    @property
    def quality(self) -> QualityName:
        """The quality preset the view opens with (the choice, else the probe, else medium)."""
        return resolve_quality(self.quality_box.currentData(), self.detected_quality)

    def _probe_quality(self) -> None:
        """On Auto, remember the probe's recommendation and reopen once if it differs."""
        recommended = self.view3d.recommended_quality
        if recommended is None or self.detected_quality == recommended:
            return
        self.detected_quality = recommended
        if self.settings is not None:
            self.settings.plant_detected_quality = recommended
        if self.quality_box.currentData() == "auto" and self.view3d.quality.name != recommended:
            _log.info("3D plant: GPU probe recommends %s quality; reopening", recommended)
            self._reopen_view()

    def _quality_changed(self) -> None:
        choice = str(self.quality_box.currentData())
        if self.settings is not None:
            self.settings.plant_quality = choice
        if self.mode is not None and self.view3d.quality.name != self.quality:
            self._reopen_view()

    def _reset_view_controls(self) -> None:
        self.end_tour()
        self.nav_input.clear()
        self.card.blockSignals(True)
        self.card.close_card()
        self.card.blockSignals(False)
        for b in (self.xray_button, self.labels_button):
            b.blockSignals(True)
            b.setChecked(False)
            b.blockSignals(False)
        self.system_box.blockSignals(True)
        self.system_box.setCurrentIndex(0)
        self.system_box.blockSignals(False)

    def _reopen_view(self) -> None:
        """Reopen the 3D view with the current quality; the plant session keeps running."""
        mode = self.mode
        if mode is None:
            return
        self.timer.stop()
        self._reset_view_controls()
        self.view3d.close()
        try:
            self._open(mode)
        except RadthermError as exc:
            self.failure = f"{mode}: {exc}"
            _log.warning("3D plant view (%s) failed to reopen: %s", mode, exc)
            self.view3d.close()
            self.set_full_screen(False)
            self.mode = None
            self.nav_bar.setEnabled(False)
            self.full_button.setEnabled(False)
            self.message.setText(f"The 3D plant view could not restart. {self.failure}")
            self.message.show()
            return
        self._shown_zone = ""
        self._sync_nav()
        self.timer.setInterval(self.view3d.quality.frame_interval_ms)
        self.timer.start()
        self._show_status()

    def _open(self, mode: str) -> None:
        self.host.setVisible(mode == "embedded")
        self.mirror.setVisible(mode == "mirror")
        self.message.hide()
        quality = self.quality
        if mode == "embedded":
            self.host.show()
            QGuiApplication.processEvents()
            self.view3d.open(
                "embedded",
                self._size(self.host),
                parent_handle=int(self.host.winId()),
                work_dir=self.work_dir,
                quality=quality,
            )
        elif mode == "mirror":
            self.view3d.open(
                "offscreen", self._mirror_size(quality), work_dir=self.work_dir, quality=quality
            )
        else:
            self.view3d.open("window", (1280, 720), work_dir=self.work_dir, quality=quality)
            self.message.setText("The 3D plant is open in its own window.")
            self.message.show()

    def _mirror_size(self, quality: QualityName | None = None) -> tuple[int, int]:
        """The off-screen buffer size: the view's physical pixels × the render scale."""
        scale = QUALITY_PRESETS[quality or self.view3d.quality.name].render_scale
        w, h = self._size(self.view_label)
        return max(1, round(w * scale)), max(1, round(h * scale))

    def _follow_mirror_size(self) -> None:
        if self.mode == "mirror" and self.view3d.is_open:
            self.view3d.resize(self._mirror_size())

    def _check_mirror_size(self) -> None:
        """Resize the buffer once it has not matched the visible label for MIRROR_RESIZE_MS.

        Checked every frame (a debounce, so dragging a window edge does not rebuild the buffer
        on every step). A separate QTimer is not used: on Windows a coarse timer is delivered
        as WM_TIMER, which is only generated when the message queue is empty, and a busy frame
        timer can starve it, so the buffer never followed the window.
        """
        info = self.view3d.info
        if info is None or info.size == self._mirror_size():
            self._size_stale_since = None
            return
        now = time.perf_counter()
        if self._size_stale_since is None:
            self._size_stale_since = now
        elif (now - self._size_stale_since) * _MS_PER_S >= MIRROR_RESIZE_MS:
            self._size_stale_since = None
            self._follow_mirror_size()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        """Leave full screen when its window is closed (the frame loop follows the size)."""
        if watched is self.full_window and event.type() == QEvent.Type.Close:
            QTimer.singleShot(0, self._leave_full_screen)
        return False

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
        if self.control_room is None:
            cfg = self.view3d.cfg
            self.control_room = ControlRoomPanel(
                self.session, tuple(b.name for b in cfg.rod_banks), cfg.loops
            )
            self.control_room.partClicked.connect(self._mimic_clicked)
            self.splitter.addWidget(self.control_room)
            self.splitter.setStretchFactor(0, 3)
            self.splitter.setStretchFactor(1, 2)
            total = max(self.splitter.height(), 1)
            self.splitter.setSizes([round(total * VIEW_SHARE), round(total * (1 - VIEW_SHARE))])
        self.card.mimic_button.setEnabled(True)
        self.card.mimic_button.setToolTip("Highlight this part on the mimic diagram")

    # -- full screen --------------------------------------------------------------------------
    def _make_view_label(self) -> QLabel:
        """A label that shows the mirrored frames and feeds mouse/keys to the navigation."""
        label = QLabel()
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setMinimumSize(*_MIN_VIEW_PX)
        label.setScaledContents(True)  # the frame fills the view (same aspect ratio)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        label.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        label.setMouseTracking(True)
        label.installEventFilter(self.nav_input)
        label.installEventFilter(self)
        return label

    @property
    def view_label(self) -> QLabel:
        """The label that shows the frames now: the full-screen one while full screen is on."""
        if self._full_on and self.full_mirror is not None:
            return self.full_mirror
        return self.mirror

    @property
    def is_full_screen(self) -> bool:
        """True while the 3D view is shown in its own full-screen window."""
        return self._full_on

    def _make_full_window(self) -> QWidget:
        # The tab's own widgets are not moved: the native 3D host makes them native windows,
        # which Windows does not repaint in another top-level window. The full-screen window
        # has its own label for the same off-screen frames. It is owned by the tab (still a
        # separate top-level window) and reused, so it never outlives the tab.
        win = QWidget(self, Qt.WindowType.Window)
        win.setWindowTitle("RADTHERM — power plant 3D (educational)")
        exit_button = QPushButton(f"Exit full screen ({FULL_EXIT_KEY})")
        exit_button.clicked.connect(self._leave_full_screen)
        bar = QHBoxLayout()
        bar.addWidget(QLabel(PLANT_DISCLAIMER), 1)
        bar.addWidget(exit_button)
        self.full_mirror = self._make_view_label()
        box = QVBoxLayout(win)
        box.setContentsMargins(4, 4, 4, 4)
        box.addLayout(bar)
        box.addWidget(self.full_mirror, 1)
        for key in (FULL_EXIT_KEY, "F11"):
            QShortcut(QKeySequence(key), win).activated.connect(self._leave_full_screen)
        win.installEventFilter(self)
        return win

    def _leave_full_screen(self) -> None:
        self.set_full_screen(False)

    def set_full_screen(self, on: bool) -> None:
        """Show the 3D view in a full-screen window (mirror mode only), or leave it."""
        on = on and self.mode == "mirror"
        if on != self._full_on:
            self._full_on = on
            self.nav_input.clear()
            if on:
                if self.full_window is None:
                    self.full_window = self._make_full_window()
                current = self.mirror.pixmap()
                if self.full_mirror is not None and current is not None:
                    self.full_mirror.setPixmap(current)
                self.full_window.showFullScreen()
                self.full_window.activateWindow()
                self.view_label.setFocus()
            elif self.full_window is not None:
                self.full_window.hide()
            self._follow_mirror_size()
        self.full_button.blockSignals(True)
        self.full_button.setChecked(self._full_on)
        self.full_button.blockSignals(False)

    def stop(self) -> None:
        """Stop the frames and the plant, and close the 3D view."""
        self.set_full_screen(False)
        self.full_button.setEnabled(False)
        self.timer.stop()
        self.nav_bar.setEnabled(False)
        self._reset_view_controls()
        if self.session is not None:
            self.session.stop()
            self.session = None
        if self.control_room is not None:
            self.control_room.scenarios.wait_idle()
            self.control_room.setParent(None)
            self.control_room.deleteLater()
            self.control_room = None
        self.card.mimic_button.setEnabled(False)
        self.view3d.close()
        self.mode = None

    # -- frames -------------------------------------------------------------------------------
    def _tick(self) -> None:
        now = time.perf_counter()
        dt = now - self._last_frame_s if self._last_frame_s is not None else 0.0
        self._last_frame_s = now
        try:
            if self.session is not None:
                self.view3d.update(self.session.latest())
            inp = self.nav_input.take() if self.mode == "mirror" else None
            if self.tour is not None:
                self._advance_tour(dt)
            else:
                self.view3d.navigate(inp, dt)
            self._sync_nav()
            self._pointer()
            if self.labels_button.isChecked():
                self.view3d.show_labels(True)
            elif self.view3d.interaction is not None and self.view3d.interaction.overlay:
                self.view3d.show_labels(False)
            if self.control_room is not None and self._frames % CONTROL_REFRESH_FRAMES == 0:
                self.control_room.refresh()
            if self.card.key is not None and self._frames % CARD_REFRESH_FRAMES == 0:
                self.card.refresh(self.view3d.card(self.card.key), self.view3d.card_history())
            self.view3d.step()
            if self.mode == "mirror":
                self._mirror_frame()
                self._check_mirror_size()
        except RadthermError as exc:
            self.timer.stop()
            self.failure = str(exc)
            self.message.setText(f"The 3D plant view stopped: {exc}")
            self.message.show()
            return
        except KeyboardInterrupt:  # Ctrl+C in the terminal: Panda raises it inside a frame
            self.timer.stop()
            QApplication.quit()
            return
        self._frames += 1
        if self._frames % STATS_INTERVAL_FRAMES == 0:
            self._show_status()

    # -- guided tour (M9) ---------------------------------------------------------------------
    def _tour_toggled(self, on: bool) -> None:
        if on and self.view3d.is_open and self.view3d.state is not None:
            timeline = TourTimeline()
            self.tour = TourRun(timeline, self.view3d.tour_poses(timeline))
            self.view3d.show_tour(self.tour.timeline, self.tour.poses, 0.0)
            self._sync_nav()
        else:
            self.end_tour()

    def _advance_tour(self, dt: float) -> None:
        tour = self.tour
        assert tour is not None
        tour.t_s += dt
        if tour.t_s > tour.timeline.duration_s:
            self.end_tour()
            return
        self.view3d.show_tour(tour.timeline, tour.poses, tour.t_s)

    def end_tour(self) -> None:
        """Stop the guided tour (the camera stays where the tour left it)."""
        self.tour = None
        self.view3d.end_tour()
        if self.tour_button.isChecked():
            self.tour_button.blockSignals(True)
            self.tour_button.setChecked(False)
            self.tour_button.blockSignals(False)

    def export_tour(self, path: Path) -> int:
        """Render the tour to an MP4 file with the live plant's current snapshot."""
        if not self.view3d.is_open or self.session is None:
            return 0
        session = self.session
        self.end_tour()
        self.timer.stop()
        self.status.setText("Rendering the tour video…")
        try:
            frames = self.view3d.export_tour(path, lambda _t: session.latest())
        except RadthermError as exc:
            self.status.setText(f"The tour video could not be written: {exc}")
            return 0
        finally:
            if self.isVisible():
                self.timer.start()
        self.status.setText(f"Tour video saved: {path} ({frames} frames)")
        return frames

    def _export_tour_clicked(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, "Tour video", "plant_tour.mp4", "MP4 (*.mp4)")
        if name:
            self.export_tour(Path(name))

    # -- interaction (M8) ---------------------------------------------------------------------
    def _mirror_ndc(self, pos: tuple[float, float] | None) -> tuple[float, float] | None:
        """Mirror-label pixel → view point (−1 … 1, y up), None outside the picture."""
        pix = self.view_label.pixmap()
        if pos is None or pix is None or pix.isNull():
            return None
        w, h = max(self.view_label.width(), 1), max(self.view_label.height(), 1)  # scaled to fill
        nx, ny = 2.0 * pos[0] / w - 1.0, 1.0 - 2.0 * pos[1] / h
        return (nx, ny) if abs(nx) <= 1.0 and abs(ny) <= 1.0 else None

    def _pointer(self) -> None:
        if self.mode == "mirror":
            click = self._mirror_ndc(self.nav_input.take_click())
            hover = self._mirror_ndc(self.nav_input.hover_pos)
        else:
            click, hover = self.view3d.take_pointer()
        if click is not None:
            self.pick_at(*click)
        if self._frames % HOVER_EVERY_FRAMES == 0:
            self.view3d.hover(self.view3d.pick(*hover) if hover is not None else None)

    def pick_at(self, nx: float, ny: float) -> str | None:
        """Select the part under a view point and show its card (empty space closes it)."""
        key = self.view3d.pick(nx, ny)
        self.select_part(key)
        return key

    def select_part(self, key: str | None) -> None:
        """Show a part's card (None closes the card)."""
        if key is None:
            self.card.close_card()
            return
        if self.system_box.currentIndex() != 0:
            self.system_box.blockSignals(True)
            self.system_box.setCurrentIndex(0)
            self.system_box.blockSignals(False)
        card = self.view3d.select(key)
        assert card is not None
        self.card.show_card(card, can_cut=self.view3d.has_cutaway(key), cut=self.view3d.is_cut(key))

    def _show_in_mimic(self, key: str) -> None:
        if self.control_room is not None:
            self.control_room.show_in_mimic(key)

    def _mimic_clicked(self, key: str) -> None:
        if self.view3d.is_open and self.view3d.state is not None:
            self.select_part(key)

    def _card_closed(self) -> None:
        if self.view3d.is_open:
            self.view3d.select(None)

    def _focus(self, key: str) -> None:
        if self.view3d.is_open:
            self.view3d.focus(key)

    def _cutaway(self, key: str, on: bool) -> None:
        if self.view3d.is_open:
            self.view3d.set_cutaway(key, on)

    def _xray_toggled(self, on: bool) -> None:
        if self.view3d.is_open:
            self.view3d.set_xray(on)

    def _system_changed(self) -> None:
        if not self.view3d.is_open:
            return
        system = self.system_box.currentData()
        if system is not None:
            self.card.blockSignals(True)
            self.card.close_card()
            self.card.blockSignals(False)
        self.view3d.highlight_system(system)

    # -- navigation ---------------------------------------------------------------------------
    def _mode_changed(self) -> None:
        mode = self.mode_box.currentData()
        if self.view3d.is_open and mode != self.view3d.nav_mode:
            self.view3d.set_nav_mode(mode)
            self.view_label.setFocus()

    def teleport(self, name: str) -> None:
        """Jump to a place of the teleport menu."""
        if self.view3d.is_open:
            self.view3d.teleport(name)
            self._sync_nav()

    def up_one_level(self) -> None:
        """Go one zoom level up (no-op at the site)."""
        if self.view3d.is_open:
            self.view3d.up_one_level()
            self._sync_nav()

    def go_to_zone(self, zone: str) -> None:
        """Go to a zone smoothly (breadcrumbs)."""
        if self.view3d.is_open:
            self.view3d.set_zone(zone, animate=True)  # type: ignore[arg-type]
            self._sync_nav()

    def _map_clicked(self, x: float, y: float) -> None:
        if self.view3d.is_open:
            self.view3d.go_to_xy(x, y)

    def _sync_nav(self) -> None:
        """Bring the navigation bar and minimap in line with the view."""
        zone = self.view3d.zone
        if zone != self._shown_zone:
            self._shown_zone = zone
            self._rebuild_crumbs(zone)
            extent, shapes = minimap_shapes(zone)
            self.minimap.set_map(extent, shapes)
            self.up_button.setEnabled(zone != "site")
            self.rod_button.setEnabled(zone in ROD_ZONES)
        mode = self.view3d.nav_mode
        if self.mode_box.currentData() != mode:
            self.mode_box.blockSignals(True)
            self.mode_box.setCurrentIndex(self.mode_box.findData(mode))
            self.mode_box.blockSignals(False)
        pose = self.view3d.camera_pose()
        if pose is not None:
            d = pose.direction
            heading = math.degrees(math.atan2(-float(d[0]), float(d[1])))
            self.minimap.set_marker(pose.pos[0], pose.pos[1], heading)

    def _rebuild_crumbs(self, zone: str) -> None:
        for b in self.crumb_buttons:
            self.crumbs.removeWidget(b)
            b.deleteLater()
        self.crumb_buttons = []
        trail = breadcrumbs(zone)
        for i, level in enumerate(trail):
            b = QPushButton((CRUMB_SEP if i else "") + ZONE_TITLES.get(level, level))
            b.setFlat(True)
            b.setEnabled(level != zone)
            b.clicked.connect(lambda _=False, z=level: self.go_to_zone(z))
            self.crumbs.addWidget(b)
            self.crumb_buttons.append(b)

    def _mirror_frame(self) -> None:
        frame = self.view3d.frame_bgra()
        if frame is None:  # just resized: keep the previous image for this frame
            return
        data, w, h = frame
        # BGRA bytes are Qt's ARGB32 on little-endian machines; rows come bottom first
        image = QImage(data, w, h, 4 * w, QImage.Format.Format_RGB32)
        self.view_label.setPixmap(QPixmap.fromImage(image.flipped(Qt.Orientation.Vertical)))

    def _show_status(self) -> None:
        info = self.view3d.info
        stats = self.view3d.stats()
        if info is None:
            self.status.setText("")
            return
        fps = (
            f"{stats.fps_p50:.0f} fps (p95 {stats.p95_ms:.1f} ms)" if stats and stats.frames else ""
        )
        self.status.setText(f"{info.mode} · {info.renderer} · {self.view3d.quality.name} · {fps}")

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
        self.nav_input.clear()
        self._last_frame_s = None
        super().hideEvent(event)

    def resizeEvent(self, event: QResizeEvent) -> None:
        """Keep the embedded window the size of its host."""
        super().resizeEvent(event)
        if self.mode == "embedded":
            self.view3d.resize(self._size(self.host))
