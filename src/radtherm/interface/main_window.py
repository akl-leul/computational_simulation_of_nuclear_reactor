"""Main window: parameter dock, result tabs, menus, status bar, About and error dialogs.

The window owns one :class:`TimeCursor` shared by every result tab and one :class:`RunController`.
Exports go through :class:`ExportService`; each menu action asks for a target with a file dialog
and then calls a path-taking method (``export_csv(dir)`` …) that tests call directly.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QFileDialog,
    QLabel,
    QMainWindow,
    QProgressDialog,
    QVBoxLayout,
    QWidget,
)

from radtherm.interface.blueprint_view import BlueprintTab
from radtherm.interface.dashboard import SummaryTab
from radtherm.interface.error_dialog import ErrorDialog
from radtherm.interface.flow_view import FlowTab, RecordingJob
from radtherm.interface.log_viewer import LogViewer
from radtherm.interface.parameters import ParameterPanel
from radtherm.interface.plant.handoff import HandoffBanner, RodHandoff
from radtherm.interface.plant.plant_tab import PlantTab
from radtherm.interface.plot_widgets import PlotsTab
from radtherm.interface.results_view import DataTab, ResultsView, TimeCursor
from radtherm.interface.settings import AppSettings
from radtherm.interface.shortcuts import ShortcutsDialog, key_for
from radtherm.interface.simulation_controls import SimulationControls
from radtherm.interface.theme import Theme, apply_theme
from radtherm.interface.viewer_3d import Viewer3D
from radtherm.interface.workers import RunController, RunState
from radtherm.services.errors import ErrorReport, describe, report_for_message
from radtherm.services.export_service import ExportService
from radtherm.services.plant_service import PLANT_DISCLAIMER
from radtherm.services.presets import PresetService
from radtherm.services.simulation_service import Mode
from radtherm.services.types import RadthermCase, RadthermError, Result, TransientResult
from radtherm.version import __version__
from radtherm.visualization.blueprint import THEMES
from radtherm.visualization.recording import PNG_SCALES
from radtherm.visualization.recording import save_png as save_scene_png
from radtherm.visualization.style import TemperatureUnit

__all__ = [
    "DEFAULT_PRESET",
    "DISCLAIMER",
    "NOT_CFD",
    "TEAM",
    "AboutDialog",
    "MainWindow",
    "icon_path",
]

_LOG = logging.getLogger(__name__)
_T = TypeVar("_T")
DEFAULT_PRESET = "pwr_reference"
WINDOW_TITLE = "RADTHERM: PWR fuel-channel thermal-hydraulics (educational)"
WINDOW_SIZE = (1440, 900)
DOCK_WIDTH_PX = 380
RESOURCES = Path(__file__).with_name("resources")
DISCLAIMER = (
    "Educational tool: not for licensing, safety qualification or operational decisions. "
    "Results are checked by numerical verification only."
)
NOT_CFD = "The flow animation is a visualization of the 1D model, not CFD."
TEAM: tuple[tuple[str, str], ...] = (
    ("Leul A. Kassahun", "project lead and software integration"),
    ("Geleta S. Jarso", "thermal modelling"),
    ("Imran N. Abajebal", "fluid mechanics"),
    ("Mulisa T. Chali", "numerical methods and verification"),
    ("Siyam S. Buzuneh", "visualization and documentation"),
)
AFFILIATION = "Group 3, Dept. of Nuclear Engineering, Shaggar Institute of Technology"
TAB_SUMMARY = "Summary"
RESULT_WARNING_MS = 15_000
TAB_PLOTS = "2D Plots"
TAB_BLUEPRINT = "Blueprint"
TAB_3D = "3D View"
TAB_FLOW = "Flow / Ride the Flow"
TAB_DATA = "Data Table"
TAB_PLANT = "Power Plant"


def icon_path() -> Path:
    """The application icon (SVG)."""
    return RESOURCES / "radtherm.svg"


class AboutDialog(QDialog):
    """Version, run ID, disclaimer and team credits."""

    def __init__(self, run_id: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("About RADTHERM")
        team = "".join(f"<li><b>{name}</b>: {role}</li>" for name, role in TEAM)
        run = f"<p>Last run ID: <code>{run_id}</code></p>" if run_id else ""
        self.text = (
            f"<h2>RADTHERM {__version__}</h2>"
            "<p>Thermal-hydraulics of a simplified PWR fuel channel: fuel, gap, cladding and a "
            "1D single-phase coolant subchannel, and (v2.0) a generic simplified power plant "
            "around it.</p>"
            f"{run}<p><b>{DISCLAIMER}</b></p><p><b>{PLANT_DISCLAIMER}</b></p><p>{NOT_CFD}</p>"
            f"<p>Team:</p><ul>{team}</ul><p>{AFFILIATION}</p>"
        )
        label = QLabel(self.text)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.RichText)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(self.accept)
        lay = QVBoxLayout(self)
        lay.addWidget(label)
        lay.addWidget(buttons)


class MainWindow(QMainWindow):
    """RADTHERM main window."""

    def __init__(
        self, parent: QWidget | None = None, *, settings: AppSettings | None = None
    ) -> None:
        super().__init__(parent)
        self.settings = settings if settings is not None else AppSettings()
        self.theme = Theme.LIGHT
        self.setWindowTitle(WINDOW_TITLE)
        self.resize(*WINDOW_SIZE)
        if icon_path().is_file():
            self.setWindowIcon(QIcon(str(icon_path())))
        self.presets = PresetService()
        self.exports = ExportService()
        self.controller = RunController()
        self.time_cursor = TimeCursor()
        self.loaded_case: RadthermCase | None = None
        self.last_error: str | None = None
        self.last_report: ErrorReport | None = None
        self.error_dialog: ErrorDialog | None = None
        self.recording: RecordingJob | None = None
        self.unit = TemperatureUnit.CELSIUS

        # dock: presets, parameters, run controls
        self.preset_box = QComboBox()
        self.preset_box.setAccessibleName("Preset")
        for name in self.presets.names():
            self.preset_box.addItem(name, name)
        self.panel = ParameterPanel()
        self.controls = SimulationControls()
        dock_body = QWidget()
        dock_lay = QVBoxLayout(dock_body)
        dock_lay.addWidget(QLabel("Preset"))
        dock_lay.addWidget(self.preset_box)
        dock_lay.addWidget(self.panel, 1)
        dock_lay.addWidget(self.controls)
        self.dock = QDockWidget("Parameters", self)
        self.dock.setObjectName("parametersDock")
        self.dock.setWidget(dock_body)
        self.dock.setMinimumWidth(DOCK_WIDTH_PX)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dock)

        # central result tabs
        self.results = ResultsView(self.time_cursor)
        self.summary = SummaryTab(self.time_cursor)
        self.plots = PlotsTab(self.time_cursor)
        self.blueprint = BlueprintTab()
        self.viewer = Viewer3D(self.time_cursor)
        self.flow = FlowTab(self.time_cursor)
        self.data = DataTab(self.time_cursor)
        self.plant = PlantTab(settings=self.settings)
        for widget, title in (
            (self.summary, TAB_SUMMARY),
            (self.plots, TAB_PLOTS),
            (self.blueprint, TAB_BLUEPRINT),
            (self.viewer, TAB_3D),
            (self.flow, TAB_FLOW),
            (self.data, TAB_DATA),
            (self.plant, TAB_PLANT),
        ):
            self.results.add(widget, title)
        self.handoff_banner = HandoffBanner()
        central = QWidget()
        central_lay = QVBoxLayout(central)
        central_lay.setContentsMargins(0, 0, 0, 0)
        central_lay.addWidget(self.handoff_banner)
        central_lay.addWidget(self.results, 1)
        self.setCentralWidget(central)
        self.rod_handoff = RodHandoff(
            self.time_cursor, self.results, self.plant, self.viewer, self.flow, self.handoff_banner
        )
        self.rod_handoff.failed.connect(
            lambda msg: self.statusBar().showMessage(msg, RESULT_WARNING_MS)
        )
        self.status_label = QLabel()
        self.statusBar().addPermanentWidget(self.status_label)

        self._build_menus()
        self.flow_play = QShortcut(QKeySequence(key_for("flow_play")), self.flow)
        self.flow_play.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.flow_play.activated.connect(self.flow.toggle_play)
        self.preset_box.activated.connect(lambda _: self.load_preset(self._preset_choice()))
        self.panel.caseChanged.connect(lambda _: self._case_changed())
        self.controls.modeChanged.connect(lambda _: self._mode_changed())
        self.controls.runRequested.connect(lambda mode: self.start_run(mode))
        self.controls.pauseRequested.connect(self.controller.pause)
        self.controls.resumeRequested.connect(self.controller.resume)
        self.controls.cancelRequested.connect(self.controller.cancel)
        self.controls.resetRequested.connect(self.reset)
        self.controller.stateChanged.connect(self._state_changed)
        self.controller.progress.connect(self.controls.set_progress)
        self.controller.finished.connect(self._run_done)
        self.controller.cancelled.connect(self._run_done)
        self.controller.failed.connect(self._run_failed)
        self.time_cursor.resultChanged.connect(lambda _: self._update_actions())
        self._mode_changed()
        self._update_actions()

    # -- menus --------------------------------------------------------------------------------
    def _action(
        self, menu: Any, text: str, slot: Callable[[], object], shortcut: str | None = None
    ) -> QAction:
        """A menu action; ``shortcut`` names an entry of the shortcut table."""
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QKeySequence(key_for(shortcut)))
            self.shortcut_actions[shortcut] = action
        action.triggered.connect(lambda *_: slot())
        menu.addAction(action)
        return action

    @staticmethod
    def _click(button: Any) -> None:
        if button.isEnabled():
            button.click()

    def _build_menus(self) -> None:
        self.shortcut_actions: dict[str, QAction] = {}
        bar = self.menuBar()
        file_menu = bar.addMenu("&File")
        self._action(file_menu, "&Open case…", self._open_case, "open")
        self.save_case_action = self._action(file_menu, "&Save case as…", self._save_case, "save")
        preset_menu = file_menu.addMenu("Load &preset")
        for name in self.presets.names():
            self._action(preset_menu, name, lambda n=name: self.load_preset(n))  # type: ignore[misc]
        file_menu.addSeparator()
        self._action(file_menu, "E&xit", self.close, "quit")

        sim = bar.addMenu("&Simulation")
        c = self.controls
        self._action(sim, "&Run", lambda: self._click(c.run_button), "run")
        self._action(sim, "&Pause / resume", lambda: self._click(c.pause_button), "pause")
        self._action(sim, "&Cancel", lambda: self._click(c.cancel_button), "cancel")
        self._action(sim, "Re&set", lambda: self._click(c.reset_button), "reset")

        export = bar.addMenu("&Export")
        self.result_actions: list[QAction] = [
            self._action(export, "Results as &CSV…", lambda: self._ask_dir(self.export_csv)),
            self._action(export, "Results as &JSON…", self._export_json_dialog),
            self._action(export, "Results as &Excel…", self._export_excel_dialog),
        ]
        png = export.addMenu("&PNG of the current view")
        self.png_actions = [
            self._action(png, f"{scale}×…", lambda s=scale: self._export_png_dialog(s))  # type: ignore[misc]
            for scale in PNG_SCALES
        ]
        self.blueprint_action = self._action(
            export, "&Blueprints (PDF)…", lambda: self._ask_dir(self.export_blueprints)
        )
        self.mp4_action = self._action(export, "Flow view as &MP4…", self._export_mp4_dialog)
        export.addSeparator()
        self.result_actions.append(
            self._action(
                export,
                "Full results &folder…",
                lambda: self._ask_dir(self.export_folder),
                "export_folder",
            )
        )

        view = bar.addMenu("&View")
        dock_action = self.dock.toggleViewAction()
        dock_action.setShortcut(QKeySequence(key_for("dock")))
        self.shortcut_actions["dock"] = dock_action
        view.addAction(dock_action)
        tabs = view.addMenu("Go to &tab")
        for n in range(1, self.results.count() + 1):
            self._action(
                tabs,
                self.results.tabText(n - 1),
                lambda i=n - 1: self.results.setCurrentIndex(i),  # type: ignore[misc]
                f"tab{n}",
            )
        themes = view.addMenu("T&heme")
        for theme in Theme:
            self._action(themes, theme.label, lambda t=theme: self.set_theme(t))  # type: ignore[misc]
        self._action(
            themes, "Toggle light / dark", lambda: self.set_theme(self.theme.toggled()), "theme"
        )
        self._action(view, "&Full screen", self.toggle_full_screen, "fullscreen")
        units = view.addMenu("Temperature &unit")
        for unit in TemperatureUnit:
            self._action(units, unit.value, lambda u=unit: self.set_unit(u))  # type: ignore[misc]

        plant = bar.addMenu("&Plant")
        self._action(
            plant, "Show the &Power Plant", lambda: self.results.setCurrentWidget(self.plant)
        )
        open_window = self._action(
            plant, "Open 3D in &separate window", lambda: self.plant.start("window")
        )
        open_window.setEnabled(self.plant.available)

        help_menu = bar.addMenu("&Help")
        self._action(help_menu, "&Keyboard shortcuts", self.show_shortcuts, "shortcuts")
        self._action(help_menu, "Run &log…", self.show_log, "log")
        self._action(help_menu, "&About RADTHERM", self.show_about)

    def _update_actions(self) -> None:
        has_result = self.time_cursor.result is not None
        for action in self.result_actions:
            action.setEnabled(has_result)
        self.mp4_action.setEnabled(has_result)
        self.blueprint_action.setEnabled(self.panel.case is not None)
        self.save_case_action.setEnabled(self.panel.case is not None)

    # -- cases --------------------------------------------------------------------------------
    def _preset_choice(self) -> str:
        return str(self.preset_box.currentData())

    def load_preset(self, name: str) -> bool:
        """Load a bundled preset into the panel (False and an error dialog if it fails)."""
        case = self._guard(lambda: self.presets.load(name), "load preset")
        if case is None:
            return False
        self.load_case(case)
        self.settings.remember_preset(name)
        index = self.preset_box.findData(name)
        if index >= 0:
            self.preset_box.setCurrentIndex(index)
        return True

    def load_case(self, case: RadthermCase) -> None:
        """Put ``case`` in the panel (Reset returns to it)."""
        self.loaded_case = case
        self.panel.set_case(case)

    def open_case(self, path: Path) -> bool:
        """Load a case TOML file (False and an error dialog if it fails)."""
        case = self._guard(lambda: self.presets.load_file(path), "open case")
        if case is None:
            return False
        self.load_case(case)
        self.settings.remember_case_file(path)
        return True

    def restore_session(self, preset: str | None = None) -> None:
        """Window layout, theme, unit and the last case (or ``preset``) from the settings."""
        if (geometry := self.settings.geometry) is not None:
            self.restoreGeometry(geometry)
        if (state := self.settings.state) is not None:
            self.restoreState(state)
        theme = self.settings.theme
        self.set_theme(Theme(theme) if theme in tuple(Theme) else Theme.LIGHT)
        unit = next((u for u in TemperatureUnit if u.value == self.settings.unit), None)
        if unit is not None:
            self.set_unit(unit)
        if preset is not None:
            self.load_preset(preset)
            return
        last_file = self.settings.last_case_file
        if last_file is not None:
            if last_file.is_file() and self._quietly(lambda: self.open_case(last_file)):
                return
            self.statusBar().showMessage(
                f"Last case file {last_file} could not be loaded: using {DEFAULT_PRESET}",
                RESULT_WARNING_MS,
            )
        last = self.settings.last_preset
        if last is not None and last in self.presets.names() and self.load_preset(last):
            return
        self.load_preset(DEFAULT_PRESET)

    def _quietly(self, action: Callable[[], bool]) -> bool:
        """Run ``action`` and close any error dialog it opened (used at start-up)."""
        ok = action()
        if not ok and self.error_dialog is not None:
            self.error_dialog.close()
        return ok

    def save_case(self, path: Path) -> Path | None:
        """Save the panel's case as TOML (None if the case is invalid)."""
        case = self.panel.case
        if case is None:
            return None
        return self._guard(lambda: self.presets.save_file(case, path), "save case")

    def _open_case(self) -> None:
        name, _ = QFileDialog.getOpenFileName(self, "Open case", "", "Case files (*.toml)")
        if name:
            self.open_case(Path(name))

    def _save_case(self) -> None:
        name, _ = QFileDialog.getSaveFileName(self, "Save case as", "", "Case files (*.toml)")
        if name:
            self.save_case(Path(name))

    def _case_changed(self) -> None:
        case = self.panel.case
        self.blueprint.set_case(case)
        self._refresh_can_run()
        self._update_actions()

    def _mode_changed(self) -> None:
        self.panel.set_transient_fields_enabled(self.controls.mode == "transient")
        self._refresh_can_run()

    def _refresh_can_run(self) -> None:
        case = self.panel.case
        if case is None:
            n = len(self.panel.errors)
            self.controls.set_can_run(False, f"{n} invalid parameter(s)" if n else "no case")
        elif self.controls.mode == "transient" and case.scenario.kind == "none":
            self.controls.set_can_run(False, "transient mode needs a scenario")
        else:
            self.controls.set_can_run(True)
        self._update_status()

    # -- runs ---------------------------------------------------------------------------------
    def start_run(self, mode: Mode) -> str | None:
        """Start a run of the panel's case; returns its run ID (None if it cannot run)."""
        case = self.panel.case
        if case is None or self.controller.running:
            return None
        if mode == "transient" and case.scenario.kind == "none":
            self.show_error("Transient mode needs a scenario: choose one under the scenario group.")
            return None
        return self.controller.start(case, mode)

    def _state_changed(self, state: RunState) -> None:
        self.controls.set_state(state)
        self._update_status()

    def _run_done(self, result: Result) -> None:
        self.summary.set_runtime(self.controller.elapsed_s)
        self.time_cursor.set_result(result)
        self.blueprint.set_result(result)
        run = self.controller.run_id
        if not isinstance(result, TransientResult):
            complete = True
            text = f"Steady state done in {self.controller.elapsed_s:.2f} s (run {run})"
        elif result.completed:
            complete = True
            text = f"Transient done in {self.controller.elapsed_s:.2f} s (run {run})"
        else:
            complete = False
            text = f"Cancelled at t = {float(result.times_s[-1]):.4g} s: partial result shown"
        self.controls.set_outcome(text, complete=complete)
        n_warn = len(result.summary.warnings)
        if n_warn:
            self.statusBar().showMessage(
                f"{n_warn} result warning(s): see the Summary tab", RESULT_WARNING_MS
            )
        self.results.setCurrentWidget(self.summary)
        self._update_status()

    def _run_failed(self, report: ErrorReport) -> None:
        self.controls.set_outcome(f"Run failed: {report.title}", complete=False)
        self.show_error(report)

    def reset(self) -> None:
        """Back to the loaded case, no result, controls idle."""
        if self.controller.running:
            return
        if self.loaded_case is not None:
            self.panel.set_case(self.loaded_case)
        self.time_cursor.set_result(None)
        self.blueprint.set_result(None)
        self.summary.set_runtime(None)
        self.controller.reset()

    def _update_status(self) -> None:
        case = self.panel.case
        state = self.controller.state.name.lower()
        name = case.metadata.name if case is not None else "invalid case"
        run = f" · run {self.controller.run_id}" if self.controller.run_id else ""
        self.status_label.setText(f"{name} · {state}{run}")

    # -- view ---------------------------------------------------------------------------------
    def set_theme(self, theme: Theme) -> None:
        """Switch the light / dark theme (persisted)."""
        self.theme = theme
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, theme)
        self.settings.theme = theme.value

    def toggle_full_screen(self) -> None:
        """Full screen on / off."""
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def show_shortcuts(self) -> ShortcutsDialog:
        """Help → Keyboard shortcuts (non-modal)."""
        dialog = ShortcutsDialog(self)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.show()
        return dialog

    def set_unit(self, unit: TemperatureUnit) -> None:
        """Display temperatures in ``unit`` (data stay in kelvin; persisted)."""
        self.unit = unit
        self.settings.unit = unit.value
        self.summary.unit = unit
        self.plots.unit = unit
        self.summary.refresh()
        self.plots.refresh()

    def show_about(self) -> AboutDialog:
        """Open the About dialog (non-blocking)."""
        dialog = AboutDialog(self.controller.run_id, self)
        dialog.open()
        return dialog

    def show_log(self) -> LogViewer:
        """Open the run-log viewer on the last run (non-modal)."""
        viewer = LogViewer(self.controller.run_id or None, parent=self)
        viewer.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        viewer.show()
        return viewer

    def show_error(self, error: ErrorReport | BaseException | str) -> ErrorDialog:
        """Friendly, non-blocking error dialog (the log keeps the traceback)."""
        if isinstance(error, ErrorReport):
            report = error
        elif isinstance(error, BaseException):
            report = describe(error)
        else:
            report = report_for_message(error)
        self.last_report = report
        self.last_error = report.text
        dialog = ErrorDialog(report, self)
        self.error_dialog = dialog
        dialog.destroyed.connect(lambda *_: self._dialog_gone(dialog))
        dialog.open()
        return dialog

    def _dialog_gone(self, dialog: ErrorDialog) -> None:
        if self.error_dialog is dialog:
            self.error_dialog = None

    def _guard(self, action: Callable[[], _T], what: str) -> _T | None:
        """Run ``action``; show a dialog (and log) on failure."""
        try:
            return action()
        except RadthermError as exc:
            _LOG.warning("%s failed: %s", what, exc, exc_info=True)
            self.show_error(exc)
        except Exception as exc:  # unexpected: generic dialog, traceback to the log
            _LOG.exception("%s failed", what)
            self.show_error(exc)
        return None

    # -- exports ------------------------------------------------------------------------------
    def _ask_dir(self, export: Callable[[Path], object]) -> None:
        start = self.settings.export_dir
        name = QFileDialog.getExistingDirectory(self, "Choose an output folder", start)
        if name:
            self.settings.export_dir = name
            export(Path(name))

    def _ask_file(self, title: str, pattern: str) -> Path | None:
        start = self.settings.export_dir
        name, _ = QFileDialog.getSaveFileName(self, title, start, pattern)
        if not name:
            return None
        self.settings.export_dir = str(Path(name).parent)
        return Path(name)

    def _export_json_dialog(self) -> None:
        path = self._ask_file("Export JSON", "JSON (*.json)")
        if path is not None:
            self.export_json(path)

    def _export_excel_dialog(self) -> None:
        path = self._ask_file("Export Excel", "Excel workbook (*.xlsx)")
        if path is not None:
            self.export_excel(path)

    def _export_png_dialog(self, scale: int) -> None:
        path = self._ask_file(f"Export PNG ({scale}×)", "PNG image (*.png)")
        if path is not None:
            self.export_png(path, scale)

    def _export_mp4_dialog(self) -> None:
        path = self._ask_file("Record the Flow view", "MP4 video (*.mp4)")
        if path is not None:
            self.export_mp4(path)

    def _done(self, paths: list[Path] | Path | None) -> None:
        if paths is None:
            return
        items = paths if isinstance(paths, list) else [paths]
        self.statusBar().showMessage(f"Exported {len(items)} file(s)", 5000)

    def export_csv(self, out_dir: Path) -> list[Path] | None:
        """CSV tables of the current result."""
        result = self.time_cursor.result
        if result is None:
            return None
        paths = self._guard(lambda: self.exports.csv(result, out_dir), "export CSV")
        self._done(paths)
        return paths

    def export_json(self, path: Path) -> Path | None:
        """JSON summary of the current result."""
        result = self.time_cursor.result
        if result is None:
            return None
        out = self._guard(lambda: self.exports.json(result, path), "export JSON")
        self._done(out)
        return out

    def export_excel(self, path: Path) -> Path | None:
        """Excel workbook of the current result."""
        result = self.time_cursor.result
        if result is None:
            return None
        out = self._guard(lambda: self.exports.excel(result, path), "export Excel")
        self._done(out)
        return out

    def export_folder(self, out_root: Path) -> list[Path] | None:
        """Full results folder ``<name>_<run id>/``."""
        result = self.time_cursor.result
        if result is None:
            return None
        paths = self._guard(
            lambda: self.exports.results_folder(result, out_root), "export results folder"
        )
        self._done(paths)
        return paths

    def export_blueprints(self, out_dir: Path) -> list[Path] | None:
        """Blueprint PDF of the panel's case, with the tab's theme and overlay."""
        case = self.panel.case
        if case is None:
            return None
        bp = self.blueprint
        overlay = bp.overlay_result if bp.overlay.isChecked() else None
        theme = THEMES[str(bp.theme_box.currentData())]
        paths = self._guard(
            lambda: self.exports.blueprints(
                case, out_dir, result=overlay, theme=theme, overlay=overlay is not None
            ),
            "export blueprints",
        )
        self._done(paths)
        return paths

    def export_png(self, path: Path, scale: int = 1) -> Path | None:
        """PNG of the current tab's figure or 3D view (None if the tab has none)."""
        current = self.results.currentWidget()
        figure = None
        scene = None
        if current is self.plots:
            figure = self.plots.view.figure
        elif current is self.blueprint:
            figure = self.blueprint.figure
        elif current is self.summary:
            figure = self.summary.canvas.figure if self.summary.canvas is not None else None
        elif current is self.viewer:
            scene = self.viewer.scene
        elif current is self.flow:
            scene = self.flow.scene
        if figure is not None:
            fig = figure
            out = self._guard(lambda: self.exports.figure_png(fig, path, scale=scale), "save PNG")
        elif scene is not None:
            sc = scene
            out = self._guard(lambda: (save_scene_png(sc, path, scale=scale), path)[1], "save PNG")
        else:
            self.show_error("This tab has no figure or 3D view to save.")
            return None
        self._done(out)
        return out

    def export_mp4(self, path: Path) -> RecordingJob | None:
        """Record the Flow view to MP4 (timer-driven chunks, progress dialog with Cancel)."""
        if self.time_cursor.result is None or self.recording is not None:
            return None
        if self.flow.stale:
            self.flow.rebuild()
        job = self.flow.start_recording(path)
        if job is None:
            return None
        self.recording = job
        dialog = QProgressDialog("Recording the Flow view…", "Cancel", 0, job.total, self)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        job.progress.connect(lambda done, _total: dialog.setValue(done))
        dialog.canceled.connect(job.cancel)

        def finish(report: ErrorReport | None) -> None:
            self.recording = None
            dialog.reset()
            if report is not None:
                self.show_error(report)

        def finished(path: str) -> None:
            finish(None)
            self._done(Path(path))

        job.finished.connect(finished)
        job.failed.connect(lambda report: finish(report))
        job.cancelled.connect(lambda: finish(None))
        return job

    # -- shutdown -----------------------------------------------------------------------------
    def closeEvent(self, event: QCloseEvent) -> None:
        """Cancel an active run or recording, then release the 3D hosts."""
        if self.recording is not None:
            self.recording.cancel()
        if self.controller.running:
            self.controller.resume()
            self.controller.cancel()
            self.controller.wait()
        self.summary.timer.stop()
        self.flow.timer.stop()
        self.plant.stop()
        self.viewer.host.close()
        self.flow.host.close()
        self.settings.save_window(self.saveGeometry(), self.saveState())
        self.settings.sync()
        super().closeEvent(event)
