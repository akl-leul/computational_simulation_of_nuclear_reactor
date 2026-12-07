"""Every GUI error path opens the friendly ErrorDialog with the right title."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from pytestqt.qtbot import QtBot

from radtherm import app as app_module
from radtherm.interface.error_dialog import ErrorDialog
from radtherm.interface.main_window import MainWindow
from radtherm.services.types import ConvergenceError, ExportError, Result
from radtherm.visualization.recording import Recorder
from tests.gui.conftest import RUN_TIMEOUT_MS

pytestmark = [pytest.mark.gui, pytest.mark.render3d]

Run = Callable[[MainWindow, str], Result]


def _dialog(window: MainWindow) -> ErrorDialog:
    dialog = window.error_dialog
    assert isinstance(dialog, ErrorDialog) and dialog.isVisible()
    return dialog


def test_run_failure_dialog(
    window: MainWindow, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: Any, **__: Any) -> Result:
        raise ConvergenceError("Picard stalled", iterations=7, residual=2.0, tolerance=1e-6)

    monkeypatch.setattr(window.controller.service, "run", fail)
    with qtbot.waitSignal(window.controller.failed, timeout=RUN_TIMEOUT_MS):
        window.start_run("steady")
    dialog = _dialog(window)
    assert dialog.report.title == "The solver did not converge"
    assert "iterations: 7" in dialog.body.text()
    assert dialog.details_button.isEnabled()
    dialog.details_button.click()
    assert dialog.details.isVisible() and "ConvergenceError" in dialog.details.toPlainText()
    assert window.controls.status.text() == "Run failed: The solver did not converge"


def test_export_failure_dialog(window: MainWindow, run_to_end: Run, tmp_path: Path) -> None:
    run_to_end(window, "steady")
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    window.export_excel(blocker / "r.xlsx")
    assert _dialog(window).report.title == "Export failed"


def test_open_case_and_preset_failure_dialogs(window: MainWindow, tmp_path: Path) -> None:
    window.open_case(tmp_path / "missing.toml")
    assert _dialog(window).report.title == "Invalid parameters"
    window.load_preset("no_such_preset")
    assert window.last_report is not None and window.last_report.kind == "ConfigError"


def test_mp4_failure_dialog(
    window: MainWindow,
    qtbot: QtBot,
    run_to_end: Run,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_to_end(window, "steady")

    def broken(self: Recorder, frame: object) -> None:
        raise ExportError("disk full")

    monkeypatch.setattr(Recorder, "add_frame", broken)
    job = window.export_mp4(tmp_path / "f.mp4")
    assert job is not None
    with qtbot.waitSignal(job.failed, timeout=RUN_TIMEOUT_MS):
        pass
    dialog = _dialog(window)
    assert dialog.report.title == "Export failed" and dialog.report.details == ("disk full",)
    assert window.recording is None


def test_excepthook_dialog(window: MainWindow) -> None:
    previous = app_module.install_excepthook(window)
    try:
        try:
            raise KeyError("lost")
        except KeyError as exc:
            sys.excepthook(type(exc), exc, exc.__traceback__)
    finally:
        sys.excepthook = previous
    dialog = _dialog(window)
    assert dialog.report.title == "Unexpected error"
    assert "KeyError" in dialog.report.traceback


def test_unexpected_run_failure_dialog(
    window: MainWindow, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crash(*_: Any, **__: Any) -> Result:
        raise ZeroDivisionError("division by zero")

    monkeypatch.setattr(window.controller.service, "run", crash)
    with qtbot.waitSignal(window.controller.failed, timeout=RUN_TIMEOUT_MS):
        window.start_run("steady")
    report = _dialog(window).report
    assert report.title == "Unexpected error" and report.kind == "ZeroDivisionError"
    assert window.controller.state.name == "DONE"
