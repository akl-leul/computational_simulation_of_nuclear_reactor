"""GUI fixtures: a main window with the reference preset (offscreen Qt, static 3D fallback)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from radtherm.app import create_app, create_window
from radtherm.interface.main_window import MainWindow
from radtherm.interface.settings import SETTINGS_ENV
from radtherm.services.types import Result

RUN_TIMEOUT_MS = 120_000


@pytest.fixture
def settings_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fresh, empty settings file for this test."""
    path = tmp_path / "settings" / "radtherm-gui.ini"
    monkeypatch.setenv(SETTINGS_ENV, str(path))
    return path


@pytest.fixture
def window(qtbot: QtBot, require_gl: None, settings_file: Path) -> Iterator[MainWindow]:
    """The main window, shown, with ``pwr_reference`` loaded (fresh settings)."""
    create_app([])
    win = create_window()
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)
    yield win
    win.close()


@pytest.fixture
def run_to_end(qtbot: QtBot) -> Callable[[MainWindow, str], Result]:
    """Start a run in ``mode`` and wait (event loop running) for its result."""

    def run(win: MainWindow, mode: str) -> Result:
        with qtbot.waitSignal(win.time_cursor.resultChanged, timeout=RUN_TIMEOUT_MS) as blocker:
            assert win.start_run(mode) is not None  # type: ignore[arg-type]
        result = blocker.args[0]
        assert result is not None
        return result  # type: ignore[no-any-return]

    return run


def set_power_step(win: MainWindow, end_time_s: float = 3.0, dt_s: float = 0.5) -> None:
    """A short power-step transient in the panel, transient mode selected."""
    panel = win.panel
    panel.set_value("scenario.kind", "power_step")
    panel.set_value("power_step:scenario.time_s", 1.0)
    panel.set_value("numerics.time_step_s", dt_s)
    panel.set_value("numerics.end_time_s", end_time_s)
    panel.validate_now()
    win.controls.set_mode("transient")
    assert win.controls.can_run, win.controls.block_reason
