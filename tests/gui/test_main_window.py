"""Main window: runs, results tabs, exports, About, errors and the app bootstrap."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLabel
from pytestqt.qtbot import QtBot

from radtherm import app as app_module
from radtherm.interface.dashboard import _Card
from radtherm.interface.main_window import (
    DISCLAIMER,
    NOT_CFD,
    TAB_PLOTS,
    TEAM,
    AboutDialog,
    MainWindow,
)
from radtherm.interface.workers import RunState
from radtherm.services.export_service import folder_name
from radtherm.services.figures import available_plots
from radtherm.services.types import Result, SteadyResult, TransientResult
from tests.gui.conftest import RUN_TIMEOUT_MS, set_power_step

pytestmark = [pytest.mark.gui, pytest.mark.render3d]

Run = Callable[[MainWindow, str], Result]
PAUSE_HOLD_MS = 300


def test_run_steady_to_results(window: MainWindow, qtbot: QtBot, run_to_end: Run) -> None:
    ticks: list[int] = []
    timer = QTimer()
    timer.setInterval(0)
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start()
    result = run_to_end(window, "steady")
    timer.stop()
    assert ticks, "the event loop must keep running during a run"
    assert isinstance(result, SteadyResult)
    assert window.controller.state is RunState.DONE
    assert window.results.currentWidget() is window.summary
    assert window.controls.status.text().startswith("Steady state done")

    s = result.summary
    shown = {c.title.text(): c.value.text() for c in window.summary.findChildren(_Card)}
    assert shown["Max fuel temperature"] == f"{s.max_fuel_temperature_K - 273.15:.1f} °C"
    assert shown["Max cladding temperature"] == f"{s.max_clad_temperature_K - 273.15:.1f} °C"
    assert shown["Thermal power"] == f"{s.power_W / 1e3:.2f} kW"
    assert shown["Pressure drop"] == f"{s.pressure_drop_total_Pa / 1e3:.2f} kPa"
    assert shown["Run ID"] == window.controller.run_id == s.run_id
    assert window.summary.correlations.count() == len(s.correlations)

    window.results.setCurrentWidget(window.plots)
    assert window.plots.plot_box.count() == len(available_plots(result))
    assert window.plots.view.figure is not None
    window.results.setCurrentWidget(window.data)
    assert window.data.model.rowCount() == result.case.numerics.n_axial
    assert all(a.isEnabled() for a in window.result_actions)


def test_run_transient_progress_pause_cancel(window: MainWindow, qtbot: QtBot) -> None:
    set_power_step(window, end_time_s=600.0, dt_s=0.05)  # 12 000 steps: time to pause
    steps: list[int] = []
    window.controller.progress.connect(lambda step, *_: steps.append(step))
    controls = window.controls
    window.start_run("transient")
    assert controls.pause_button.isEnabled() and controls.cancel_button.isEnabled()
    assert not controls.run_button.isEnabled() and not controls.reset_button.isEnabled()
    qtbot.waitUntil(lambda: len(steps) >= 3, timeout=RUN_TIMEOUT_MS)

    controls.pause_button.click()
    assert window.controller.state is RunState.PAUSED
    assert controls.pause_button.text() == "Resume"
    qtbot.wait(50)  # drain progress already queued before the pause took effect
    held = len(steps)
    qtbot.wait(PAUSE_HOLD_MS)
    assert len(steps) == held, "progress must stop while paused"

    controls.pause_button.click()  # resume
    assert window.controller.state is RunState.RUNNING
    qtbot.waitUntil(lambda: len(steps) > held + 2, timeout=RUN_TIMEOUT_MS)

    with qtbot.waitSignal(window.controller.cancelled, timeout=RUN_TIMEOUT_MS) as blocker:
        controls.cancel_button.click()
    partial = blocker.args[0]
    qtbot.waitUntil(lambda: window.time_cursor.result is partial)
    assert isinstance(partial, TransientResult)
    assert not partial.completed
    assert steps == sorted(steps)
    assert "Cancelled at t =" in controls.status.text()
    assert controls.run_button.isEnabled() and controls.reset_button.isEnabled()
    assert not controls.pause_button.isEnabled()

    controls.reset_button.click()
    assert window.time_cursor.result is None
    assert window.controller.state is RunState.IDLE
    assert window.panel.case == window.loaded_case


def test_run_transient_to_completion(window: MainWindow, run_to_end: Run) -> None:
    set_power_step(window)
    result = run_to_end(window, "transient")
    assert isinstance(result, TransientResult) and result.completed
    assert window.time_cursor.transient
    assert window.time_cursor.time_s == pytest.approx(3.0)
    assert window.controls.status.text().startswith("Transient done")


def test_run_to_export(
    window: MainWindow, run_to_end: Run, tmp_path: Path, steady_result: SteadyResult
) -> None:
    assert window.export_folder(tmp_path) is None  # nothing to export yet
    assert not window.result_actions[0].isEnabled()
    result = run_to_end(window, "steady")
    written = window.export_folder(tmp_path / "out")
    assert written is not None
    folder = tmp_path / "out" / folder_name(result)
    names = {p.relative_to(folder).as_posix() for p in written}
    reference = {
        p.relative_to(tmp_path / "ref" / folder_name(steady_result)).as_posix()
        for p in window.exports.results_folder(steady_result, tmp_path / "ref")
    }
    assert names == reference
    assert all(p.is_file() for p in written)

    assert window.export_json(tmp_path / "s.json") is not None
    assert window.export_excel(tmp_path / "s.xlsx") is not None
    assert window.export_csv(tmp_path / "csv")
    window.results.setCurrentWidget(window.plots)
    small = window.export_png(tmp_path / "p1.png", 1)
    big = window.export_png(tmp_path / "p2.png", 2)
    assert small is not None and big is not None
    assert big.stat().st_size > small.stat().st_size
    pdfs = window.export_blueprints(tmp_path / "bp")
    assert pdfs is not None and [p.suffix for p in pdfs] == [".pdf"]
    window.results.setCurrentWidget(window.data)
    assert window.export_png(tmp_path / "none.png") is None
    assert window.last_error == "This tab has no figure or 3D view to save."


def test_export_error_shows_dialog(window: MainWindow, run_to_end: Run, tmp_path: Path) -> None:
    run_to_end(window, "steady")
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    assert window.export_json(blocker / "s.json") is None
    assert window.last_error is not None and "cannot write" in window.last_error


def test_open_and_save_case(window: MainWindow, tmp_path: Path) -> None:
    saved = window.save_case(tmp_path / "case.toml")
    assert saved is not None and saved.is_file()
    window.load_preset("high_power")
    window.open_case(saved)
    assert window.panel.case == window.loaded_case
    assert window.panel.case is not None and window.panel.case.metadata.name == "PWR reference"
    window.open_case(tmp_path / "missing.toml")
    assert window.last_error is not None


def test_unit_switch(window: MainWindow, run_to_end: Run) -> None:
    from radtherm.visualization.style import TemperatureUnit

    result = run_to_end(window, "steady")
    window.set_unit(TemperatureUnit.KELVIN)
    shown = {c.title.text(): c.value.text() for c in window.summary.findChildren(_Card)}
    assert shown["Max fuel temperature"] == f"{result.summary.max_fuel_temperature_K:.1f} K"


def test_about_dialog(window: MainWindow) -> None:
    dialog = window.show_about()
    assert isinstance(dialog, AboutDialog)
    text = dialog.findChild(QLabel).text()
    assert DISCLAIMER in text and NOT_CFD in text
    assert "numerical verification" in text and "not CFD" in text
    for name, _ in TEAM:
        assert name in text
    assert "Shaggar Institute of Technology" in text
    dialog.close()


def test_tabs_present(window: MainWindow) -> None:
    titles = [window.results.tabText(i) for i in range(window.results.count())]
    assert titles == [
        "Summary",
        TAB_PLOTS,
        "Blueprint",
        "3D View",
        "Flow / Ride the Flow",
        "Data Table",
        "Power Plant",  # ADR-0003
    ]


def test_app_main_and_excepthook(
    qtbot: QtBot, require_gl: None, monkeypatch: pytest.MonkeyPatch, tmp_log_dir: Path
) -> None:
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)
    monkeypatch.setattr(app_module, "configure_logging", lambda: None)
    windows: list[MainWindow] = []
    real_create = app_module.create_window

    def create(preset: str | None = None) -> MainWindow:
        win = real_create(preset)
        windows.append(win)
        qtbot.addWidget(win)
        return win

    monkeypatch.setattr(app_module, "create_window", create)
    previous = sys.excepthook
    try:
        assert app_module.main() == 0
        win = windows[0]
        assert win.isVisible()
        assert win.panel.case is not None and win.panel.case.metadata.name == "PWR reference"
        sys.excepthook(ValueError, ValueError("boom"), None)
        assert win.last_report is not None
        assert win.last_report.title == "Unexpected error"
        assert win.last_report.details == ("boom",)
    finally:
        sys.excepthook = previous
        for win in windows:
            win.close()
