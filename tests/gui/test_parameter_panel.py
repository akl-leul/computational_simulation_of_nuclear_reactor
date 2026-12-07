"""Parameter panel: live validation, Run gating and preset loading."""

from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from radtherm.interface.main_window import MainWindow
from radtherm.interface.parameters import INVALID_STYLE, VALIDATION_DELAY_MS
from radtherm.services.parameters import case_values
from radtherm.services.presets import PresetService

pytestmark = [pytest.mark.gui, pytest.mark.render3d]

KEY_RF = "geometry.fuel_radius_m"


def test_parameter_panel_live_validation(window: MainWindow, qtbot: QtBot) -> None:
    panel, controls = window.panel, window.controls
    assert controls.run_button.isEnabled()
    panel.set_value(KEY_RF, 5.0)  # larger than r_ci = 4.18 mm
    qtbot.waitUntil(lambda: panel.case is None, timeout=10 * VALIDATION_DELAY_MS)
    editor = panel.editors[KEY_RF]
    assert INVALID_STYLE in editor.widget.styleSheet()
    tip = editor.widget.toolTip()
    assert "clad_inner_radius" in tip or "fuel_radius" in tip
    assert not controls.run_button.isEnabled()
    assert "invalid" in controls.run_button.toolTip()
    assert not window.save_case_action.isEnabled()

    panel.set_value(KEY_RF, 4.096)
    qtbot.waitUntil(lambda: panel.case is not None, timeout=10 * VALIDATION_DELAY_MS)
    assert INVALID_STYLE not in editor.widget.styleSheet()
    assert controls.run_button.isEnabled()


def test_transient_needs_a_scenario(window: MainWindow) -> None:
    window.controls.set_mode("transient")
    assert not window.controls.run_button.isEnabled()
    assert window.controls.block_reason == "transient mode needs a scenario"
    assert window.start_run("transient") is None


def test_preset_load_fills_panel(window: MainWindow) -> None:
    window.load_preset("low_flow")
    expected = case_values(PresetService().load("low_flow"))
    got = window.panel.values()
    assert set(got) == set(expected)
    for key, value in expected.items():
        if isinstance(value, float):
            assert got[key] == pytest.approx(value, rel=1e-12), key
        else:
            assert got[key] == value, key
    assert window.preset_box.currentData() == "low_flow"
    assert window.panel.case == PresetService().load("low_flow")
