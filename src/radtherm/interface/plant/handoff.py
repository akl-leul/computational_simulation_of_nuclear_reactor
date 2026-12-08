"""Zoom level 5: "Enter fuel rod" hands the plant's hot rod to the existing PyVista rod scene.

The plant's hot-rod adapter keeps the field result of its latest chunk (the steady result before
the first one). Entering the rod puts **that result object** on the window's shared time cursor,
so the 3D View (``ChannelScene``) and Flow / Ride the Flow show exactly the hot channel the plant
reports, and switches to the 3D View. A banner offers Ride the Flow and **Back to plant**, which
restores the run result that was shown before and the plant camera exactly where it was.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QWidget

from radtherm.services.plant_service import SavedView

if TYPE_CHECKING:
    from radtherm.interface.plant.plant_tab import PlantTab

__all__ = ["HandoffBanner", "RodHandoff"]

NO_ROD_MESSAGE = "The plant has no hot rod running (start the Power Plant tab first)."


class HandoffBanner(QFrame):
    """Shown above the result tabs while the plant's rod is on display."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("rodHandoffBanner")
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.ride_button = QPushButton("Ride the Flow")
        self.back_button = QPushButton("Back to plant")
        lay = QHBoxLayout(self)
        lay.addWidget(self.label, 1)
        lay.addWidget(self.ride_button)
        lay.addWidget(self.back_button)
        self.hide()


@dataclass
class _Saved:
    result: Any
    view: SavedView | None


class RodHandoff(QObject):
    """Moves between the plant tab and the rod scene.

    Args:
        cursor: The window's shared time cursor (``set_result`` / ``result``).
        tabs: The result tab widget (``setCurrentWidget``).
        plant: The Power Plant tab.
        rod_view: The 3D View tab (PyVista ``ChannelScene``).
        flow_view: The Flow tab (``set_ride``).
        banner: The banner with Ride the Flow and Back to plant.

    Signals:
        failed(str): The hand-off could not start (shown in the status bar).
    """

    failed = Signal(str)

    def __init__(
        self,
        cursor: Any,
        tabs: Any,
        plant: PlantTab,
        rod_view: QWidget,
        flow_view: Any,
        banner: HandoffBanner,
    ) -> None:
        super().__init__(plant)
        self.cursor = cursor
        self.tabs = tabs
        self.plant = plant
        self.rod_view = rod_view
        self.flow_view = flow_view
        self.banner = banner
        self.saved: _Saved | None = None
        self.shown: Any = None
        self.status: Any = None
        plant.enterRodRequested.connect(self.enter)
        banner.ride_button.clicked.connect(self.ride)
        banner.back_button.clicked.connect(self.back)

    @property
    def active(self) -> bool:
        """Whether the plant's rod is on display."""
        return self.saved is not None

    def enter(self) -> bool:
        """Show the plant's hot rod in the 3D View. Returns False (and emits why) if none."""
        session = self.plant.session
        snapshot = session.hot_rod_result() if session is not None else None
        if snapshot is None:
            self.failed.emit(NO_ROD_MESSAGE)
            return False
        result, status = snapshot
        if self.saved is None:
            self.saved = _Saved(self.cursor.result, self.plant.view3d.save_view())
        self.shown, self.status = result, status
        self.cursor.set_result(result)
        self.banner.label.setText(
            f"Plant hot rod at plant time {status.time_s:.0f} s: peak fuel "
            f"{status.peak_fuel_K - 273.15:.0f} °C, peak cladding "
            f"{status.peak_clad_K - 273.15:.0f} °C"
            + (" (frozen: outside the single-phase model)" if status.frozen else "")
        )
        self.banner.show()
        self.tabs.setCurrentWidget(self.rod_view)
        return True

    def ride(self) -> None:
        """Ride the Flow through the same rod."""
        if self.active:
            self.tabs.setCurrentWidget(self.flow_view)  # builds the rod's flow scene
            self.flow_view.ride_button.setChecked(True)

    def back(self) -> None:
        """Restore the previous result and the plant camera, and show the Power Plant tab."""
        saved = self.saved
        if saved is None:
            return
        self.saved = None
        self.shown = self.status = None
        self.banner.hide()
        if self.flow_view.ride_button.isChecked():
            self.flow_view.ride_button.setChecked(False)
        self.cursor.set_result(saved.result)
        self.tabs.setCurrentWidget(self.plant)
        if saved.view is not None and self.plant.view3d.is_open:
            self.plant.view3d.restore_view(saved.view)
