"""Plant fixtures: a Panda3D off-screen probe shared by the ``gpu`` tests."""

from __future__ import annotations

import pytest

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
