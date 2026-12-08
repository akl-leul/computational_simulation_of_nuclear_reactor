"""The GUI-facing plant session: a runtime on its threads behind the service layer."""

from __future__ import annotations

import time
from collections.abc import Callable

from radtherm.plant.commands import ReactorTrip
from radtherm.plant.config import PlantConfig
from radtherm.services.plant_service import PlantSession

WAIT_S = 30.0


def _wait(cond: Callable[[], bool], timeout_s: float = WAIT_S) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_session_runs_and_takes_commands(plant_cfg: PlantConfig) -> None:
    session = PlantSession(plant_cfg, hot_rod=False)
    assert not session.running
    first = session.latest()
    session.start()
    try:
        assert session.running
        assert _wait(lambda: session.latest().time_s > first.time_s)
        session.submit(ReactorTrip(reason="manual"))
        assert _wait(lambda: session.latest().tripped)
    finally:
        session.stop()
    assert not session.running


def test_session_defaults_to_the_bundled_plant() -> None:
    session = PlantSession(hot_rod=False)
    assert session.cfg.loops == len(session.latest().rcs.hot_leg_K)
