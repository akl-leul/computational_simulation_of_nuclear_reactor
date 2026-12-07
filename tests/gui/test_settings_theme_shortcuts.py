"""Settings persistence, light / dark theme and keyboard shortcuts."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QKeySequence, QPalette
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from radtherm.app import create_window
from radtherm.interface.main_window import DEFAULT_PRESET, MainWindow
from radtherm.interface.settings import AppSettings, default_settings_path
from radtherm.interface.shortcuts import SHORTCUTS, ShortcutsDialog, key_for
from radtherm.interface.theme import Theme, palette_for
from radtherm.interface.workers import RunState
from radtherm.services.types import Result
from radtherm.visualization.style import TemperatureUnit
from tests.gui.conftest import RUN_TIMEOUT_MS, set_power_step

pytestmark = [pytest.mark.gui, pytest.mark.render3d]

Run = Callable[[MainWindow, str], Result]


def _window(qtbot: QtBot) -> MainWindow:
    win = create_window()
    qtbot.addWidget(win)
    win.show()
    qtbot.waitExposed(win)
    return win


def test_settings_file_is_the_test_one(settings_file: Path) -> None:
    assert default_settings_path() == settings_file
    assert AppSettings().path == settings_file


def test_settings_round_trip(window: MainWindow, qtbot: QtBot, settings_file: Path) -> None:
    window.load_preset("low_flow")
    window.set_theme(Theme.DARK)
    window.set_unit(TemperatureUnit.KELVIN)
    window.resize(1000, 700)
    window.removeDockWidget(window.dock)
    window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, window.dock)
    window.dock.show()
    saved = window.size()  # the width is clamped by the minimum layout width
    assert saved.height() == 700
    window.close()
    assert settings_file.is_file()

    again = _window(qtbot)
    try:
        assert again.preset_box.currentData() == "low_flow"
        assert again.panel.case is not None and again.panel.case.metadata.name.startswith("Low")
        assert again.theme is Theme.DARK and again.unit is TemperatureUnit.KELVIN
        assert again.size() == saved
        assert again.dockWidgetArea(again.dock) == Qt.DockWidgetArea.RightDockWidgetArea
    finally:
        again.close()


def test_last_case_file_and_fallback(window: MainWindow, qtbot: QtBot, tmp_path: Path) -> None:
    case_file = window.save_case(tmp_path / "mine.toml")
    assert case_file is not None and window.open_case(case_file)
    window.close()
    again = _window(qtbot)
    assert again.settings.last_case_file == case_file
    assert again.panel.case == again.loaded_case
    again.close()

    case_file.unlink()
    third = _window(qtbot)
    try:
        assert third.preset_box.currentData() == DEFAULT_PRESET
        assert "could not be loaded" in third.statusBar().currentMessage()
        assert third.error_dialog is None
    finally:
        third.close()


def test_bad_settings_values_are_ignored(
    settings_file: Path, qtbot: QtBot, require_gl: None
) -> None:
    settings = AppSettings()
    settings.theme = "purple"
    settings.unit = "°X"
    settings.remember_preset("gone_preset")
    settings.save_window(QByteArray(b"junk"), QByteArray(b"junk"))
    settings.sync()
    win = _window(qtbot)
    try:
        assert win.theme is Theme.LIGHT and win.unit is TemperatureUnit.CELSIUS
        assert win.preset_box.currentData() == DEFAULT_PRESET
    finally:
        win.close()


def test_theme_switch(window: MainWindow) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    window.set_theme(Theme.DARK)
    dark = palette_for(Theme.DARK).color(QPalette.ColorRole.Window)
    assert app.palette().color(QPalette.ColorRole.Window) == dark
    assert "#1E252D" in app.styleSheet()
    window.shortcut_actions["theme"].trigger()
    assert window.theme is Theme.LIGHT
    assert app.palette().color(QPalette.ColorRole.Window) == palette_for(Theme.LIGHT).color(
        QPalette.ColorRole.Window
    )
    assert window.settings.theme == "light"


def test_shortcut_table_is_bound_and_unique(window: MainWindow) -> None:
    keys = [QKeySequence(s.key).toString() for s in SHORTCUTS]
    assert len(keys) == len(set(keys)), "duplicate key sequences"
    for shortcut in SHORTCUTS:
        if shortcut.name == "flow_play":
            assert window.flow_play.key().toString() == QKeySequence(shortcut.key).toString()
            continue
        action = window.shortcut_actions[shortcut.name]
        assert action.shortcut().toString() == QKeySequence(shortcut.key).toString(), shortcut
    assert all(len(s.key) > 1 for s in SHORTCUTS), "no single-letter keys"
    with pytest.raises(KeyError):
        key_for("nope")
    dialog = window.show_shortcuts()
    assert isinstance(dialog, ShortcutsDialog)
    assert all(s.description in dialog.label.text() for s in SHORTCUTS)
    dialog.close()


def test_shortcuts_drive_the_window(window: MainWindow, qtbot: QtBot, run_to_end: Run) -> None:
    window.activateWindow()
    qtbot.keyClick(window, Qt.Key.Key_2, Qt.KeyboardModifier.ControlModifier)
    assert window.results.currentWidget() is window.plots
    with qtbot.waitSignal(window.time_cursor.resultChanged, timeout=RUN_TIMEOUT_MS):
        qtbot.keyClick(window, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    assert window.controller.state is RunState.DONE

    set_power_step(window, end_time_s=600.0, dt_s=0.05)
    steps: list[int] = []
    window.controller.progress.connect(lambda step, *_: steps.append(step))
    qtbot.keyClick(window, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    qtbot.waitUntil(lambda: len(steps) >= 2, timeout=RUN_TIMEOUT_MS)
    with qtbot.waitSignal(window.controller.cancelled, timeout=RUN_TIMEOUT_MS):
        qtbot.keyClick(window, Qt.Key.Key_Period, Qt.KeyboardModifier.ControlModifier)

    shown = window.dock.isVisible()
    qtbot.keyClick(window, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier)
    assert window.dock.isVisible() is not shown
