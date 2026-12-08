"""Live session log CSV export."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from radtherm.plant.logbook import TREND_FIELDS, write_session_log
from radtherm.plant.runtime import TrendSample
from radtherm.plant.state import PlantState
from radtherm.utils.exceptions import ExportError


def test_session_log_round_trips(
    tmp_path: Path, plant_state: PlantState, tripped_state: PlantState
) -> None:
    trends = [TrendSample.of(plant_state), TrendSample.of(tripped_state)]
    events = [(0.0, "start"), (1.25, "reactor trip: manual, with a comma")]
    trend_path, event_path = write_session_log(trends, events, tmp_path / "log")
    with trend_path.open(encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0][0].startswith("# Live plant session")
    assert tuple(rows[1]) == TREND_FIELDS and TREND_FIELDS[0] == "time_s"
    assert len(rows) == 2 + len(trends)
    for row, sample in zip(rows[2:], trends, strict=True):
        for name, text in zip(TREND_FIELDS, row, strict=True):
            assert float(text) == pytest.approx(getattr(sample, name), rel=1e-8, abs=1e-12)
    with event_path.open(encoding="utf-8") as fh:
        ev = list(csv.reader(fh))
    assert ev == [["time_s", "event"], ["0.000", "start"], ["1.250", events[1][1]]]


def test_unwritable_folder_raises(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(ExportError):
        write_session_log([], [], blocker / "sub")
