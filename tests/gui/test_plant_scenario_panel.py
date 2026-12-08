"""Scenario panel (headless runs on a worker thread) and the event log view."""

from __future__ import annotations

from pathlib import Path

from pytestqt.qtbot import QtBot

from radtherm.interface.plant.scenario_panel import EventLogView, ScenarioPanel
from radtherm.services.plant_controls import SCENARIO_LABEL, ScenarioResult
from radtherm.services.plant_service import list_plant_scenarios, run_plant_scenario
from radtherm.utils.exceptions import PlantConfigError

RUN_TIMEOUT_MS = 120_000


def test_runs_a_scenario_and_saves_its_csv(qtbot: QtBot, tmp_path: Path) -> None:
    panel = ScenarioPanel(choose_dir=lambda: tmp_path / "out")
    qtbot.addWidget(panel)
    assert panel.list.count() == len(list_plant_scenarios()) > 0
    assert SCENARIO_LABEL in panel.status.text()
    stems = [s for s, _ in list_plant_scenarios()]
    panel.list.setCurrentRow(stems.index("08_manual_trip_decay_heat"))
    with qtbot.waitSignal(panel.done, timeout=RUN_TIMEOUT_MS) as sig:
        assert panel.run(save=True)
        assert panel.running and not panel.run(save=False)  # one at a time
    result = sig.args[0]
    assert isinstance(result, ScenarioResult) and not panel.running
    assert panel.table.rowCount() == len(result.checks)
    assert {p.name for p in panel.files} == {"trends.csv", "events.csv", "checks.csv"}
    assert all(p.parent == tmp_path / "out" for p in panel.files)
    n_ok = sum(c.passed for c in result.checks)
    assert f"{n_ok}/{len(result.checks)} checks passed" in panel.status.text()
    stem = panel.stems[panel.list.currentRow()]
    direct, _ = run_plant_scenario(stem)
    assert [c.passed for c in direct.checks] == [c.passed for c in result.checks]


def test_cancelled_folder_and_failures(qtbot: QtBot) -> None:
    def broken(stem: str, out_dir: Path | None) -> tuple[ScenarioResult, list[Path]]:
        raise PlantConfigError("no such scenario: test")

    panel = ScenarioPanel(broken, choose_dir=lambda: None)
    qtbot.addWidget(panel)
    assert not panel.run(save=True)  # folder dialog cancelled
    assert panel.run(save=False)
    qtbot.waitUntil(lambda: not panel.running, timeout=RUN_TIMEOUT_MS)
    assert panel.status.text().startswith("The scenario failed")
    assert panel.run_button.isEnabled()
    panel.list.setCurrentRow(-1)
    assert not panel.run(save=False)


def test_event_log_appends_only_new_entries(qtbot: QtBot) -> None:
    view = EventLogView()
    qtbot.addWidget(view)
    view.set_events([])
    view.set_events([(0.0, "start"), (1.0, "trip")])
    view.set_events([(0.0, "start"), (1.0, "trip"), (2.0, "rods in")])
    lines = view.toPlainText().splitlines()
    assert len(lines) == 3 and lines[-1].endswith("rods in")
    view.set_events([(1.0, "trip"), (2.0, "rods in"), (3.0, "RCP stop")])  # bounded buffer
    assert view.toPlainText().splitlines()[-1].endswith("RCP stop") and view.shown == 4
    view.set_events([(0.0, "new session")])
    assert view.toPlainText().splitlines() == ["      0.0 s  new session"]
