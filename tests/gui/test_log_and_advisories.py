"""Panel advisory line and the run-log viewer."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from radtherm.interface.log_viewer import ALL_RUNS, LogViewer
from radtherm.interface.main_window import MainWindow
from radtherm.services.logs import read_log
from radtherm.services.types import Result
from radtherm.utils import logging_setup

pytestmark = [pytest.mark.gui, pytest.mark.render3d]

Run = Callable[[MainWindow, str], Result]


def test_panel_shows_advisory(window: MainWindow) -> None:
    panel = window.panel
    assert not panel.advisory.isVisible()
    panel.set_value("operating.inlet_temperature_K", 305.0)
    panel.validate_now()
    assert panel.case is not None
    assert panel.advisory.isVisible()
    assert "below saturation" in panel.advisory.text()
    assert window.controls.run_button.isEnabled()
    panel.set_value("operating.inlet_temperature_K", 292.0)
    panel.validate_now()
    assert not panel.advisory.isVisible()


def test_log_viewer_shows_last_run(window: MainWindow, run_to_end: Run, tmp_log_dir: Path) -> None:
    logging_setup.configure_logging(log_dir=tmp_log_dir)
    run_to_end(window, "steady")
    run_id = window.controller.run_id
    for handler in logging_setup.logging.getLogger("radtherm").handlers:
        handler.flush()
    viewer = window.show_log()
    assert isinstance(viewer, LogViewer)
    assert viewer.run_box.currentText() == run_id
    viewer.level_box.setCurrentText("DEBUG")
    expected = read_log(run_id=run_id)
    assert expected, "the run logged records under its own run ID"
    assert len(viewer.shown) == len(expected) == viewer.table.rowCount()
    assert any("result warning" in r.text for r in viewer.shown)
    viewer.search.setText("result warning")
    assert all("result warning" in r.text.lower() for r in viewer.shown)
    viewer.run_box.setCurrentText(ALL_RUNS)
    viewer.search.clear()
    assert len(viewer.shown) > len(expected)
    viewer.close()
