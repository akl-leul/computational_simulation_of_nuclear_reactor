"""The Panda3D engine and the M1 spike scene, off-screen (``gpu`` marker)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from radtherm.services.plant_service import PlantView3D
from radtherm.utils.exceptions import ExportError, PlantRuntimeError

pytestmark = pytest.mark.gpu

SIZE = (320, 200)


@pytest.fixture
def view(require_panda: None, tmp_path: Path) -> PlantView3D:
    v = PlantView3D()
    v.open("offscreen", SIZE, work_dir=tmp_path)
    yield v  # type: ignore[misc]
    v.close()


def test_spike_scene_renders_with_pbr_and_shadows(view: PlantView3D, tmp_path: Path) -> None:
    assert view.instances == 1000
    info = view.info
    assert info is not None and info.mode == "offscreen" and info.pbr and info.shadows
    assert info.size == SIZE
    for _ in range(5):
        view.step()
    frame = view.frame_rgb()
    assert frame.shape == (SIZE[1], SIZE[0], 3) and frame.dtype == np.uint8
    assert frame.std() > 5.0, "the frame is not a flat colour"
    # sky at the top, ground lower down: the scene, not just the clear colour
    assert not np.allclose(frame[2].mean(axis=0), frame[-3].mean(axis=0), atol=10)
    png = view.screenshot(tmp_path / "shot.png")
    assert png.stat().st_size > 1000
    stats = view.stats()
    assert stats is not None and stats.frames == 4 and stats.p50_ms > 0.0


def test_glb_scene_was_written(view: PlantView3D, tmp_path: Path) -> None:
    assert (tmp_path / "spike_site.glb").is_file()
    assert (tmp_path / "rod.glb").is_file()


def test_reopen_and_errors(require_panda: None, tmp_path: Path) -> None:
    from radtherm.plant3d.engine import get_engine

    engine = get_engine()
    assert get_engine() is engine
    v = PlantView3D()
    with pytest.raises(PlantRuntimeError, match="not open"):
        v.frame_rgb()
    with pytest.raises(PlantRuntimeError, match="not open"):
        v.screenshot(tmp_path / "x.png")
    assert v.stats() is None and v.info is None
    v.step()  # no-op while closed
    v.open("offscreen", (64, 48), pbr=False, work_dir=tmp_path)
    with pytest.raises(PlantRuntimeError, match="already has a window"):
        engine.open("offscreen", (64, 48))
    with pytest.raises(PlantRuntimeError, match="handle"):
        v.close() or engine.open("embedded", (64, 48))
    # opening again replaces the previous target
    v.open("offscreen", (64, 48), pbr=False, work_dir=tmp_path)
    v.open("offscreen", (80, 60), pbr=False, work_dir=tmp_path)
    v.resize((100, 100))  # ignored off-screen
    assert v.info is not None and v.info.size == (80, 60) and not v.info.shadows
    v.close()
    assert not v.is_open
    with pytest.raises(ExportError):
        engine.screenshot(tmp_path / "y.png")
    with pytest.raises(ExportError):
        engine.frame_rgb()
    assert engine.stats().frames == 0 and engine.stats().fps_p50 == 0.0


def test_missing_panda_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    import radtherm.services.plant_service as svc

    monkeypatch.setattr(svc, "plant3d_availability", lambda: (False, "no panda here"))
    with pytest.raises(PlantRuntimeError, match="no panda here"):
        PlantView3D().open("offscreen", (64, 48))
