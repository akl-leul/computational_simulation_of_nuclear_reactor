"""The Power Plant tab (ADR-0003): mirror mode on the offscreen Qt platform."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QPixmap
from pytestqt.qtbot import QtBot

from radtherm.interface.main_window import TAB_PLANT, MainWindow
from radtherm.interface.plant import plant_tab
from radtherm.interface.plant.plant_tab import PlantTab, uses_mirror
from radtherm.interface.shortcuts import key_for
from radtherm.services.plant_service import PLANT_DISCLAIMER

FRAME_TIMEOUT_MS = 30_000


@pytest.fixture
def _panda(request: pytest.FixtureRequest) -> None:
    from tests.plant.conftest import _probe_panda

    reason = _probe_panda()
    if reason:
        pytest.skip(reason)


def test_plant_tab_is_seventh_with_ctrl_7(window: MainWindow) -> None:
    assert window.results.tabText(6) == TAB_PLANT
    assert window.results.widget(6) is window.plant
    assert key_for("tab7") == "Ctrl+7"
    window.shortcut_actions["tab7"].trigger()
    assert window.results.currentWidget() is window.plant


def test_tab_starts_in_mirror_mode_and_shows_frames(
    window: MainWindow, qtbot: QtBot, _panda: None
) -> None:
    assert uses_mirror()
    tab = window.plant
    assert tab.banner.text() == PLANT_DISCLAIMER
    window.results.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: tab.mode == "mirror", timeout=FRAME_TIMEOUT_MS)
    qtbot.waitUntil(
        lambda: tab.mirror.pixmap() is not None and not tab.mirror.pixmap().isNull(),
        timeout=FRAME_TIMEOUT_MS,
    )
    assert tab.view3d.world is not None and tab.view3d.world.counts["fuel_assembly"] == 193
    assert tab.session is not None and tab.session.running
    qtbot.waitUntil(
        lambda: tab.view3d.visual is not None and tab.view3d.visual.time_s > 0.0,
        timeout=FRAME_TIMEOUT_MS,
    )  # the running plant drives the view
    qtbot.waitUntil(
        lambda: tab._frames >= plant_tab.STATS_INTERVAL_FRAMES, timeout=FRAME_TIMEOUT_MS
    )
    assert "offscreen" in tab.status.text() and "fps" in tab.status.text()
    window.results.setCurrentIndex(0)  # hidden → frames pause
    assert not tab.timer.isActive()
    window.results.setCurrentWidget(tab)
    assert tab.timer.isActive()
    tab.stop()
    assert tab.mode is None and not tab.view3d.is_open and tab.session is None


def test_tab_without_panda_explains(qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        plant_tab, "plant3d_availability", lambda: (False, "Install radtherm[plant]")
    )
    tab = PlantTab()
    qtbot.addWidget(tab)
    tab.show()
    assert not tab.available and not tab.window_button.isEnabled()
    assert tab.message.text() == "Install radtherm[plant]"
    assert tab.start() is False and tab.mode is None


def test_failed_start_is_shown_not_raised(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, _panda: None
) -> None:
    from radtherm.utils.exceptions import PlantRuntimeError

    tab = PlantTab()
    qtbot.addWidget(tab)

    def refuse(*_a: object, **_k: object) -> None:
        raise PlantRuntimeError("driver said no")

    monkeypatch.setattr(tab.view3d, "open", refuse)
    assert tab.start("mirror") is False
    assert "driver said no" in tab.message.text()
    assert tab.mode is None


# ------------------------------------------------------------------- navigation & hand-off (M7)
def _open_plant(window: MainWindow, qtbot: QtBot) -> PlantTab:
    tab = window.plant
    window.results.setCurrentWidget(tab)
    qtbot.waitUntil(lambda: tab.mode == "mirror", timeout=FRAME_TIMEOUT_MS)
    assert tab.nav_bar.isEnabled()
    return tab


def test_navigation_bar_drives_the_view(window: MainWindow, qtbot: QtBot, _panda: None) -> None:
    from PySide6.QtCore import QPoint, Qt

    tab = _open_plant(window, qtbot)
    assert [b.text() for b in tab.crumb_buttons] == ["Site"]
    assert not tab.up_button.isEnabled() and not tab.rod_button.isEnabled()
    tab.teleport_actions["Fuel assembly"].trigger()
    assert tab.view3d.zone == "assembly" and tab.rod_button.isEnabled()
    assert len(tab.crumb_buttons) == 4 and not tab.crumb_buttons[-1].isEnabled()
    tab.crumb_buttons[1].click()  # → containment, animated
    assert tab.view3d.zone == "containment" and not tab.rod_button.isEnabled()
    tab.up_button.click()
    assert tab.view3d.zone == "site"
    tab.mode_box.setCurrentIndex(tab.mode_box.findData("fly"))
    assert tab.view3d.nav_mode == "fly"
    tab.teleport_actions["Turbine floor (walk)"].trigger()
    qtbot.waitUntil(lambda: tab.mode_box.currentData() == "walk", timeout=FRAME_TIMEOUT_MS)
    # keys on the mirror move the walker
    start = tab.view3d.camera_pose()
    tab.mirror.setFocus()
    qtbot.keyPress(tab.mirror, Qt.Key.Key_W)
    qtbot.waitUntil(lambda: tab.view3d.camera_pose() != start, timeout=FRAME_TIMEOUT_MS)
    qtbot.keyRelease(tab.mirror, Qt.Key.Key_W)
    assert "w" not in tab.nav_input.keys
    # a minimap click moves there
    tab.teleport_actions["Site overview"].trigger()
    qtbot.mouseClick(tab.minimap, Qt.MouseButton.LeftButton, pos=QPoint(20, 20))
    assert tab.view3d.nav is not None and tab.view3d.nav.moving


def test_enter_fuel_rod_and_back(window: MainWindow, qtbot: QtBot, _panda: None) -> None:
    import numpy as np

    tab = _open_plant(window, qtbot)
    handoff = window.rod_handoff
    assert window.time_cursor.result is None and not window.handoff_banner.isVisible()
    tab.teleport_actions["Fuel assembly"].trigger()
    for _ in range(3):
        tab._tick()
    saved = tab.view3d.save_view()
    tab.rod_button.click()
    assert handoff.active and window.handoff_banner.isVisible()
    assert window.results.currentWidget() is window.viewer
    shown = window.time_cursor.result
    assert shown is handoff.shown and shown is not None
    # the rod scene shows exactly the hot channel the plant reports
    status = handoff.status
    field = shown.field if hasattr(shown, "field") else shown.state_at(shown.n_times - 1)
    assert status.peak_fuel_K == float(np.max(field.T_fuel_K))
    assert "peak fuel" in window.handoff_banner.label.text()
    window.handoff_banner.ride_button.click()
    assert window.results.currentWidget() is window.flow
    assert window.flow.ride_button.isChecked() and window.flow.ride is not None
    window.handoff_banner.back_button.click()
    assert not handoff.active and not window.handoff_banner.isVisible()
    assert window.time_cursor.result is None, "the previous (empty) result is back"
    assert window.results.currentWidget() is tab
    assert not window.flow.ride_button.isChecked()
    assert saved is not None and tab.view3d.zone == saved.zone
    pose = tab.view3d.camera_pose()
    assert pose is not None and pose.pos == pytest.approx(saved.pose.pos)
    assert pose.target == pytest.approx(saved.pose.target)


def test_enter_fuel_rod_without_a_plant_explains(window: MainWindow, qtbot: QtBot) -> None:
    window.plant.stop()
    with qtbot.waitSignal(window.rod_handoff.failed) as blocker:
        assert window.rod_handoff.enter() is False
    assert "no hot rod" in blocker.args[0]
    window.rod_handoff.back()  # no-op when not active
    assert window.time_cursor.result is None


def test_click_a_part_shows_its_card_and_tools_work(
    window: MainWindow, qtbot: QtBot, _panda: None
) -> None:
    from PySide6.QtCore import QPoint, Qt

    tab = _open_plant(window, qtbot)
    view = tab.view3d
    tab.teleport_actions["Containment interior"].trigger()
    view.focus("vessel", animate=False)
    tab._tick()  # a fresh mirror frame of the framed vessel
    centre = QPoint(tab.mirror.width() // 2, tab.mirror.height() // 2)
    qtbot.mouseClick(tab.mirror, Qt.MouseButton.LeftButton, pos=centre)
    qtbot.waitUntil(lambda: tab.card.key == "vessel", timeout=FRAME_TIMEOUT_MS)
    assert not tab.card.isHidden() and tab.card.title.text() == "Reactor pressure vessel"
    assert view.interaction is not None and view.interaction.selected == ("vessel",)
    # live values on the card are the shown snapshot's values
    state = view.state
    assert state is not None
    assert tab.card.value_text("core.tripped") == ("yes" if state.tripped else "no")
    tab.card.focus_button.click()
    assert view.nav is not None and view.nav.moving
    assert tab.card.cutaway_button.isEnabled()
    tab.card.cutaway_button.click()
    assert view.is_cut("vessel")
    tab.xray_button.click()
    assert view.xray
    tab.labels_button.click()
    tab._tick()
    assert view.interaction.shown_callouts
    tab.labels_button.click()
    tab._tick()
    assert view.interaction.overlay is None
    tab.system_box.setCurrentIndex(tab.system_box.findData("primary"))
    assert tab.card.isHidden() and "pressurizer" in view.interaction.selected
    tab.select_part("sg2")
    assert tab.system_box.currentIndex() == 0 and view.interaction.selected == ("sg2",)
    tab.card.close_card()
    assert view.interaction.selected == ()
    tab.stop()
    assert not tab.xray_button.isChecked() and tab.card.isHidden()


def test_mirror_click_outside_the_picture_is_ignored(
    window: MainWindow, qtbot: QtBot, _panda: None
) -> None:
    tab = _open_plant(window, qtbot)
    qtbot.waitUntil(
        lambda: tab.mirror.pixmap() is not None and not tab.mirror.pixmap().isNull(),
        timeout=FRAME_TIMEOUT_MS,
    )  # a picture to map clicks onto
    assert tab._mirror_ndc(None) is None
    assert tab._mirror_ndc((-50.0, -50.0)) is None
    assert tab._mirror_ndc((tab.mirror.width() / 2, tab.mirror.height() / 2)) == (
        pytest.approx(0.0, abs=0.05),
        pytest.approx(0.0, abs=0.05),
    )
    tab.stop()


def test_control_room_panel_runs_the_live_plant(
    window: MainWindow, qtbot: QtBot, _panda: None, tmp_path: pytest.TempPathFactory
) -> None:
    from pathlib import Path

    from radtherm.interface.plant.control_room import TAB_TITLES

    tab = _open_plant(window, qtbot)
    room = tab.control_room
    assert room is not None and tab.session is not None
    assert [room.tabs.tabText(i) for i in range(room.tabs.count())] == list(TAB_TITLES)
    qtbot.waitUntil(lambda: room.mimic.state is not None, timeout=FRAME_TIMEOUT_MS)
    # "Show in mimic" from a card, and a mimic click back into the 3D selection
    qtbot.waitUntil(lambda: tab.view3d.state is not None, timeout=FRAME_TIMEOUT_MS)
    tab.select_part("sg2")
    assert tab.card.mimic_button.isEnabled()
    tab.card.mimic_button.click()
    assert room.tabs.currentWidget() is room.mimic and room.mimic.highlighted == "sg1"
    room.mimic.partClicked.emit("pressurizer")
    assert tab.card.key == "pressurizer"
    # trip from the console: the rods drop and the power falls (PV9: < 10 % within 5 s)
    room.console.confirm = lambda _c: True
    room.console.trip_button.click()
    qtbot.waitUntil(lambda: tab.session.latest().tripped, timeout=FRAME_TIMEOUT_MS)
    tripped_at = tab.session.latest().time_s
    qtbot.waitUntil(
        lambda: tab.session.latest().time_s >= tripped_at + 5.0, timeout=FRAME_TIMEOUT_MS
    )
    state = tab.session.latest()
    assert min(state.rod_insertion) > 0.95 and state.power_fraction < 0.10
    room.tabs.setCurrentWidget(room.trends)
    room.refresh()
    _, power = room.trends.series("power_fraction")
    assert power and power[-1] < 10.0
    qtbot.waitUntil(
        lambda: room.annunciator.state_of("REACTOR TRIPPED") != "dark", timeout=FRAME_TIMEOUT_MS
    )
    assert any("trip" in line.lower() for line in room.log.toPlainText().splitlines())
    files = room.save_log(Path(str(tmp_path)) / "log")
    assert [f.name for f in files] == ["session_trends.csv", "session_events.csv"]
    tab.stop()
    assert tab.control_room is None and not tab.card.mimic_button.isEnabled()


def test_tour_plays_and_exports(window: MainWindow, qtbot: QtBot, _panda: None) -> None:
    from pathlib import Path

    tab = _open_plant(window, qtbot)
    qtbot.waitUntil(lambda: tab.view3d.state is not None, timeout=FRAME_TIMEOUT_MS)
    tab.tour_button.click()
    assert tab.tour is not None and tab.view3d.interaction is not None
    assert tab.view3d.interaction.caption
    tab.tour.t_s = tab.tour.timeline.duration_s - 0.001
    tab._tick()  # passes the end
    qtbot.waitUntil(lambda: tab.tour is None, timeout=FRAME_TIMEOUT_MS)
    assert not tab.tour_button.isChecked() and tab.view3d.interaction.caption == ""
    calls: list[Path] = []

    def fake_export(path: Path, state_at: object, **_: object) -> int:
        calls.append(path)
        return 42

    tab.view3d.export_tour = fake_export  # type: ignore[method-assign]
    assert tab.export_tour(Path("tour.mp4")) == 42 and calls == [Path("tour.mp4")]
    assert "42 frames" in tab.status.text() and tab.timer.isActive()

    from radtherm.utils.exceptions import ExportError

    def failing(path: Path, state_at: object, **_: object) -> int:
        raise ExportError("disk full")

    tab.view3d.export_tour = failing  # type: ignore[method-assign]
    assert tab.export_tour(Path("tour.mp4")) == 0
    assert "could not be written" in tab.status.text()
    tab.stop()
    assert tab.export_tour(Path("tour.mp4")) == 0  # closed: nothing to render


# ------------------------------------------------------------------------- quality (M10)
def test_quality_choice_is_saved_and_reopens_the_view(
    window: MainWindow, qtbot: QtBot, _panda: None
) -> None:
    tab = _open_plant(window, qtbot)
    settings = window.settings
    assert tab.quality_box.currentData() == "auto"
    detected = settings.plant_detected_quality
    assert detected in ("low", "medium", "high")  # the probe ran on first open
    assert tab.view3d.quality.name == detected  # auto follows the probe
    session = tab.session
    tab.xray_button.setChecked(True)
    other = "low" if detected != "low" else "high"
    tab.quality_box.setCurrentIndex(tab.quality_box.findData(other))
    wanted = tab.quality_box.currentData()
    assert tab.view3d.quality.name == wanted and tab.mode == "mirror"
    assert tab.session is session and session is not None and session.running  # plant kept
    assert not tab.xray_button.isChecked()  # the view's controls were reset
    assert settings.plant_quality == wanted
    assert tab.timer.interval() == tab.view3d.quality.frame_interval_ms
    qtbot.waitUntil(lambda: tab.view3d.stats() is not None and tab.view3d.stats().frames > 1)
    tab._show_status()
    assert f"· {wanted} ·" in tab.status.text()


def test_full_screen_shows_the_frames_in_its_own_window(
    window: MainWindow, qtbot: QtBot, _panda: None
) -> None:
    tab = _open_plant(window, qtbot)
    assert tab.full_button.isEnabled()
    home = tab.mirror.parentWidget()
    tab.full_button.setChecked(True)
    assert tab.is_full_screen and tab.full_window is not None and tab.full_window.isVisible()
    assert tab.view_label is tab.full_mirror and tab.full_mirror is not None
    assert tab.full_mirror.window() is tab.full_window
    assert tab.mirror.parentWidget() is home  # nothing of the tab is moved
    full = tab.full_mirror
    full.setPixmap(QPixmap())  # forget the copied picture: the next frames must land here
    qtbot.waitUntil(
        lambda: full.pixmap() is not None and not full.pixmap().isNull(), timeout=FRAME_TIMEOUT_MS
    )
    view = tab.view3d

    def buffer_follows_the_label() -> None:
        assert view.info is not None, f"view closed: {tab.failure}"
        assert view.info.size == tab._mirror_size(), (
            f"buffer {view.info.size}, wanted {tab._mirror_size()} for label {full.size()}"
            f" at dpr {full.devicePixelRatioF()}, quality {view.quality.name};"
            f" frames running {tab.timer.isActive()}, tab visible {tab.isVisible()},"
            f" full={tab.is_full_screen}, mode {tab.mode}"
        )

    qtbot.waitUntil(buffer_follows_the_label, timeout=FRAME_TIMEOUT_MS)
    tab.set_full_screen(False)  # what Esc / F11 / the Exit button do
    assert not tab.is_full_screen and not tab.full_button.isChecked()
    assert tab.view_label is tab.mirror and not tab.full_window.isVisible()
    tab.full_button.setChecked(True)
    tab.full_window.close()  # closing the window also leaves full screen
    qtbot.waitUntil(lambda: not tab.is_full_screen)
    tab.full_button.setChecked(True)
    tab.stop()  # stopping leaves full screen
    assert not tab.is_full_screen and not tab.full_button.isEnabled()
    tab.set_full_screen(True)  # no mirrored view: nothing happens
    assert not tab.is_full_screen


def test_mirror_frame_is_opaque(window: MainWindow, qtbot: QtBot, _panda: None) -> None:
    from PySide6.QtGui import QImage

    tab = _open_plant(window, qtbot)
    qtbot.waitUntil(lambda: tab.mirror.pixmap() is not None and not tab.mirror.pixmap().isNull())
    image = tab.mirror.pixmap().toImage()
    assert not image.hasAlphaChannel() or image.format() == QImage.Format.Format_RGB32


def test_tab_fits_a_small_window(window: MainWindow, qtbot: QtBot, _panda: None) -> None:
    tab = _open_plant(window, qtbot)
    assert tab.control_room is not None
    assert tab.minimumSizeHint().height() < 700  # the long pages scroll instead of clipping
