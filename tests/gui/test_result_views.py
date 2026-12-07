"""Blueprint live update, 3D viewer fallback, Flow tab and timeline."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
import pytest
from matplotlib.text import Text
from pytestqt.qtbot import QtBot

from radtherm.interface.blueprint_view import REDRAW_DELAY_MS
from radtherm.interface.main_window import MainWindow
from radtherm.interface.viewer_3d import STATIC_LABEL, interactive_available
from radtherm.services.types import Result, SteadyResult, TransientResult
from radtherm.visualization.camera.presets import CameraPreset
from radtherm.visualization.hud import hud_lines
from radtherm.visualization.style import TemperatureUnit
from tests.gui.conftest import RUN_TIMEOUT_MS, set_power_step

pytestmark = [pytest.mark.gui, pytest.mark.render3d]

Run = Callable[[MainWindow, str], Result]


def _texts(window: MainWindow) -> list[str]:
    figure = window.blueprint.figure
    assert figure is not None
    return [t.get_text() for t in figure.findobj(Text)]


def test_blueprint_live_update(window: MainWindow, qtbot: QtBot) -> None:
    window.results.setCurrentWidget(window.blueprint)
    window.blueprint.select("subchannel")
    window.blueprint.redraw()
    assert "12.600 mm" in _texts(window)
    before = window.blueprint.redraws
    window.panel.set_value("geometry.rod_pitch_m", 13.0)
    window.panel.validate_now()
    qtbot.waitUntil(lambda: window.blueprint.redraws > before, timeout=20 * REDRAW_DELAY_MS)
    texts = _texts(window)
    assert "13.000 mm" in texts and "12.600 mm" not in texts


def test_blueprint_overlay_needs_matching_result(window: MainWindow, run_to_end: Run) -> None:
    bp = window.blueprint
    assert not bp.overlay.isEnabled()
    run_to_end(window, "steady")
    assert bp.overlay.isEnabled()
    window.panel.set_value("geometry.rod_pitch_m", 13.0)
    window.panel.validate_now()
    assert not bp.overlay.isEnabled()  # the result is for another case


def test_viewer_3d_fallback(window: MainWindow, run_to_end: Run) -> None:
    assert not interactive_available()  # offscreen platform
    run_to_end(window, "steady")
    viewer = window.viewer
    assert viewer.stale  # not built while hidden
    window.results.setCurrentWidget(viewer)
    assert not viewer.stale and viewer.scene is not None
    assert STATIC_LABEL in viewer.texts()
    host = viewer.host
    first = np.array(host.frame, copy=True)
    viewer.camera_buttons[CameraPreset.TOP].click()
    top = np.array(host.frame, copy=True)
    assert top.shape == first.shape and not np.array_equal(top, first)
    viewer.cutaway.toggle()
    assert not np.array_equal(host.frame, top)


def test_flow_tab_and_timeline(window: MainWindow, qtbot: QtBot, run_to_end: Run) -> None:
    set_power_step(window)
    result = run_to_end(window, "transient")
    assert isinstance(result, TransientResult)
    flow = window.flow
    window.results.setCurrentWidget(flow)
    anim = flow.animation
    assert anim is not None and anim.time_s == pytest.approx(float(result.times_s[0]))

    flow.toggle_play()
    assert anim.playing and flow.play_button.text() == "Pause"
    start = anim.time_s
    qtbot.waitUntil(lambda: anim.time_s > start, timeout=5_000)
    flow.toggle_play()

    assert flow.timeline.events, "a power step has one event marker"
    x = flow.timeline.time_to_x(flow.timeline.events[0].time_s)
    assert flow.timeline.marker_at(x) == 0
    flow.timeline.markerClicked.emit(0)
    assert window.time_cursor.time_s == pytest.approx(flow.timeline.events[0].time_s)

    flow.ride_button.click()
    assert flow.ride is not None and flow.hud.isVisible()
    assert flow.hud.lines == hud_lines(flow.ride.hud(), TemperatureUnit.CELSIUS)
    assert len(flow.hud.lines) > 3
    flow.ride_button.click()
    assert flow.ride is None and not flow.hud.isVisible()
    assert any("not CFD" in t for t in flow.texts())


def test_flow_mp4_frame_count(
    window: MainWindow, qtbot: QtBot, run_to_end: Run, tmp_path: Path
) -> None:
    assert isinstance(run_to_end(window, "steady"), SteadyResult)
    path = tmp_path / "flow.mp4"
    job = window.export_mp4(path)
    assert job is not None
    expected = window.flow.record_frames()
    with qtbot.waitSignal(job.finished, timeout=RUN_TIMEOUT_MS):
        pass
    assert window.recording is None
    assert len(imageio.mimread(path, memtest=False)) == expected


def test_hidden_3d_tab_ignores_time_until_rebuilt(window: MainWindow, run_to_end: Run) -> None:
    """Steady scene built, then a transient arrives while the tab is hidden: no error."""
    run_to_end(window, "steady")
    window.results.setCurrentWidget(window.viewer)
    window.results.setCurrentWidget(window.summary)
    set_power_step(window)
    run_to_end(window, "transient")
    window.time_cursor.set_time(1.0)  # must not touch the old steady scene
    assert window.viewer.stale
    window.results.setCurrentWidget(window.viewer)
    assert not window.viewer.stale and window.viewer.scene is not None
    assert window.viewer.scene.result is window.time_cursor.result
