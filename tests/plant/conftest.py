"""Plant fixtures: a Panda3D off-screen probe shared by the ``gpu`` tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState

_PANDA_STATUS: str | None = None
"""Empty once an off-screen Panda3D buffer worked; otherwise the skip reason."""


def _probe_panda() -> str:
    from radtherm.plant3d import availability

    ok, reason = availability()
    if not ok:
        return reason
    from radtherm.plant3d.engine import get_engine
    from radtherm.utils.exceptions import PlantRuntimeError

    engine = get_engine()
    try:
        engine.open("offscreen", (64, 48), pbr=False)
        engine.step()
    except PlantRuntimeError as exc:
        return f"no off-screen Panda3D buffer: {exc}"
    finally:
        engine.close()
    return ""


@pytest.fixture
def require_panda() -> None:
    """Skip unless Panda3D can render off-screen here."""
    global _PANDA_STATUS
    if _PANDA_STATUS is None:
        _PANDA_STATUS = _probe_panda()
    if _PANDA_STATUS:
        pytest.skip(_PANDA_STATUS)


@pytest.fixture(scope="session")
def plant_work_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A work folder whose ``assets`` sub-folder holds the generated plant assets (built once)."""
    from radtherm.plant3d.assets import ensure_assets

    work = tmp_path_factory.mktemp("plant3d")
    ensure_assets(work / "assets")
    return work


@pytest.fixture(scope="session")
def plant_cfg() -> PlantConfig:
    """The bundled generic plant configuration."""
    from radtherm.plant.config import load_plant_config

    return load_plant_config()


@pytest.fixture(scope="session")
def plant_state(plant_cfg: PlantConfig) -> PlantState:
    """The full-power steady state."""
    from radtherm.plant.model import PlantModel

    return PlantModel(plant_cfg).initial_state()


TRIP_SETTLE_S = 20.0


@pytest.fixture(scope="session")
def tripped_state(plant_cfg: PlantConfig, plant_state: PlantState) -> PlantState:
    """The plant 20 s after a manual reactor trip from full power."""
    from radtherm.plant.commands import ReactorTrip
    from radtherm.plant.model import PlantModel

    model = PlantModel(plant_cfg)
    dt = plant_cfg.runtime.time_step_s
    state = model.apply(plant_state, ReactorTrip(reason="manual"))
    for _ in range(round(TRIP_SETTLE_S / dt)):
        state = model.step(state, dt)
    return state
