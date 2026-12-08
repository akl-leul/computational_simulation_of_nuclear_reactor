"""The Panda3D engine and the plant world, off-screen (``gpu`` marker).

M6 replaced the M1 spike scene (1000 instanced rods, ``spike_site.glb``) with the generated plant
world; these tests now check that world, its zones and the PBR environment.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from radtherm.plant.state import PlantState
from radtherm.services.plant_service import ZONES, PlantView3D
from radtherm.utils.exceptions import ExportError, PlantRuntimeError

pytestmark = pytest.mark.gpu

SIZE = (320, 200)
ASSEMBLIES = 193
MIN_FRAME_STD = 5.0
FRAMES = 5
LOD_TIMING_FRAMES = 15


@pytest.fixture
def view(require_panda: None, plant_work_dir: Path) -> PlantView3D:
    v = PlantView3D()
    v.open("offscreen", SIZE, work_dir=plant_work_dir)
    yield v  # type: ignore[misc]
    v.close()


def _frame(view: PlantView3D) -> np.ndarray:
    for _ in range(FRAMES):
        view.step()
    return view.frame_rgb()


def test_plant_world_renders_with_pbr_and_shadows(view: PlantView3D, tmp_path: Path) -> None:
    assert view.world is not None
    assert view.world.counts["fuel_assembly"] == ASSEMBLIES
    assert view.instances == sum(view.world.counts.values())
    info = view.info
    assert info is not None and info.mode == "offscreen" and info.pbr and info.shadows
    assert info.size == SIZE
    frame = _frame(view)
    assert frame.shape == (SIZE[1], SIZE[0], 3) and frame.dtype == np.uint8
    assert frame.std() > MIN_FRAME_STD, "the frame is not a flat colour"
    # sky at the top, ground lower down: the scene, not just the clear colour
    assert not np.allclose(frame[2].mean(axis=0), frame[-3].mean(axis=0), atol=10)
    png = view.screenshot(tmp_path / "shot.png")
    assert png.stat().st_size > 1000
    stats = view.stats()
    assert stats is not None and stats.frames == FRAMES - 1 and stats.p50_ms > 0.0


def test_environment_is_applied(view: PlantView3D) -> None:
    engine = view._engine
    assert engine is not None and engine.pipeline is not None
    pipe = engine.pipeline
    assert pipe.use_normal_maps and pipe.use_occlusion_maps and pipe.enable_fog
    assert pipe.env_map is not None and bool(pipe.env_map)
    assert view.world is not None and not view.world.root.find("**/skybox").isEmpty()


def test_every_zone_renders_a_different_view(view: PlantView3D, plant_state: PlantState) -> None:
    frames = {}
    for zone in ZONES:
        view.set_zone(zone)
        view.update(plant_state)
        frames[zone] = _frame(view).astype(np.float64)
        assert frames[zone].std() > MIN_FRAME_STD, zone
    zones = list(frames)
    for i, a in enumerate(zones):
        for b in zones[i + 1 :]:
            assert np.abs(frames[a] - frames[b]).mean() > 2.0, (a, b)


def test_update_needs_an_open_view(plant_state: PlantState) -> None:
    v = PlantView3D()
    with pytest.raises(PlantRuntimeError, match="not open"):
        v.update(plant_state)
    with pytest.raises(PlantRuntimeError, match="not open"):
        v.set_zone("site")


def test_assets_are_generated_in_the_work_dir(view: PlantView3D, plant_work_dir: Path) -> None:
    assets = plant_work_dir / "assets"
    assert (assets / "containment.glb").is_file()
    assert (assets / "textures" / "concrete_basecolor.png").is_file()


def test_reopen_and_errors(require_panda: None, plant_work_dir: Path, tmp_path: Path) -> None:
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
    v.open("offscreen", (64, 48), pbr=False, work_dir=plant_work_dir)
    with pytest.raises(PlantRuntimeError, match="already has a window"):
        engine.open("offscreen", (64, 48))
    with pytest.raises(PlantRuntimeError, match="handle"):
        v.close() or engine.open("embedded", (64, 48))
    # opening again replaces the previous target
    v.open("offscreen", (64, 48), pbr=False, work_dir=plant_work_dir)
    v.open("offscreen", (80, 60), pbr=False, work_dir=plant_work_dir)
    assert v.info is not None and v.info.size == (80, 60) and not v.info.shadows
    v.resize((100, 100))  # M10: an off-screen buffer is resized in place (the Qt mirror)
    assert v.info.size == (100, 100) and v.frame_rgb().shape == (100, 100, 3)
    assert not engine.set_environment(None), "no env map without the PBR pipeline"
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


# --------------------------------------------------------------------------- navigation (M7)
def _cam(view: PlantView3D) -> tuple[float, float, float]:
    assert view._engine is not None
    p = view._engine.base.cam.getPos()
    return (p.x, p.y, p.z)


def test_camera_follows_the_navigator(view: PlantView3D) -> None:
    from radtherm.services.plant_service import NavInput

    pose = view.camera_pose()
    assert pose is not None and _cam(view) == pytest.approx(pose.pos, abs=1e-3)
    moved = view.navigate(NavInput(wheel=3.0), 0.016)
    assert moved is not None and moved.distance < pose.distance
    assert _cam(view) == pytest.approx(moved.pos, abs=1e-3)
    assert view.navigate(None, 0.016) is not None, "off-screen: no Panda window to poll"


def test_zones_teleports_and_levels(view: PlantView3D) -> None:
    from radtherm.services.plant_service import teleport_names

    view.set_zone("assembly", animate=True)
    assert view.zone == "assembly" and view.nav is not None and view.nav.moving
    for _ in range(200):
        view.navigate(None, 0.016)
    assert not view.nav.moving
    assert view.up_one_level() == "vessel" and view.zone == "vessel"
    view.set_zone("site")
    assert view.up_one_level() is None
    for name in teleport_names():
        view.teleport(name)
        assert view.camera_pose() is not None
    view.teleport("Containment floor (walk)")
    assert view.zone == "containment" and view.nav_mode == "walk"
    pose = view.camera_pose()
    assert pose is not None and pose.pos[2] == pytest.approx(1.7)
    view.set_nav_mode("fly")
    assert view.nav_mode == "fly"


def test_saved_view_is_restored_exactly(view: PlantView3D) -> None:
    from radtherm.services.plant_service import NavInput

    view.teleport("Turbine floor (walk)")
    view.navigate(NavInput(keys=frozenset({"w"})), 0.05)
    saved = view.save_view()
    assert saved is not None
    view.teleport("Reactor vessel")
    view.restore_view(saved)
    assert view.zone == saved.zone and view.nav_mode == saved.mode == "walk"
    pose = view.camera_pose()
    assert pose is not None
    assert pose.pos == pytest.approx(saved.pose.pos) and _cam(view) == pytest.approx(
        saved.pose.pos, abs=1e-3
    )


def test_minimap_click_moves_the_view(view: PlantView3D) -> None:
    from radtherm.services.plant_service import minimap_shapes

    extent, shapes = minimap_shapes("site")
    assert extent[0] < extent[2] and any(s.name == "containment" for s in shapes)
    view.set_zone("site")
    view.go_to_xy(60.0, -40.0)
    for _ in range(200):
        view.navigate(None, 0.016)
    pose = view.camera_pose()
    assert pose is not None and pose.target[:2] == pytest.approx((60.0, -40.0))


def test_navigation_needs_an_open_view() -> None:
    v = PlantView3D()
    assert v.navigate(None, 0.1) is None and v.camera_pose() is None and v.save_view() is None
    assert v.nav_mode == "orbit"
    with pytest.raises(PlantRuntimeError, match="not open"):
        v.teleport("Site overview")


# ------------------------------------------------------------------------- quality (M10)
def test_low_quality_preset_watermark_and_lod_scale(
    require_panda: None, plant_work_dir: Path
) -> None:
    from radtherm.services.plant_service import PLANT_DISCLAIMER

    v = PlantView3D()
    v.open("offscreen", SIZE, work_dir=plant_work_dir, quality="low")
    try:
        info = v.info
        assert info is not None and info.pbr and not info.shadows
        assert v.quality.name == "low" and v.quality.msaa == 0
        assert v.recommended_quality in ("low", "medium", "high")
        engine = v._engine
        assert engine is not None and engine.watermark_text == PLANT_DISCLAIMER
        assert engine._watermark is not None and not engine._watermark.isEmpty()
        assert v.world is not None
        lods = v.world.root.findAllMatches("**/+LODNode")
        assert lods.getNumPaths() > 0
        # Low halves the switch distances; Panda's factor scales the camera distance, so it is 2
        assert all(lods[i].node().getLodScale() == 2.0 for i in range(lods.getNumPaths()))
        before = _frame(v)
        engine.set_watermark("")
        assert engine._watermark is None
        after = _frame(v)
        assert not np.array_equal(before[:12, :120], after[:12, :120]), "watermark not drawn"
    finally:
        v.close()
    assert engine._watermark is None


def test_pbr_failure_falls_back_to_fixed_function(
    require_panda: None, plant_work_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from radtherm.plant3d.engine import get_engine

    engine = get_engine()
    real_open = engine.open
    calls: list[bool] = []

    def flaky(*args: object, **kwargs: object) -> object:
        calls.append(bool(kwargs.get("pbr")))
        if kwargs.get("pbr"):
            raise PlantRuntimeError("the PBR pipeline could not start on the offscreen window")
        return real_open(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(engine, "open", flaky)
    v = PlantView3D()
    v.open("offscreen", SIZE, work_dir=plant_work_dir)
    try:
        assert calls == [True, False]
        assert v.info is not None and not v.info.pbr and not v.info.shadows
        assert _frame(v).std() > MIN_FRAME_STD
    finally:
        v.close()


def test_other_open_failures_are_not_retried(
    require_panda: None, plant_work_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from radtherm.plant3d.engine import get_engine

    engine = get_engine()

    def refuse(*_a: object, **_k: object) -> object:
        raise PlantRuntimeError("the graphics driver refused a offscreen 3D window")

    monkeypatch.setattr(engine, "open", refuse)
    with pytest.raises(PlantRuntimeError, match="refused"):
        PlantView3D().open("offscreen", SIZE, work_dir=plant_work_dir)


# ------------------------------------------------------------- mirror fast path (M10)
def test_low_quality_draws_coarser_core_than_high(
    require_panda: None, plant_work_dir: Path
) -> None:
    """Behaviour, not the factor: in the assembly zone Low must render the core faster."""
    import time

    times = {}
    for quality in ("high", "low"):
        v = PlantView3D()
        v.open("offscreen", (960, 540), work_dir=plant_work_dir, quality=quality)
        try:
            v.set_zone("assembly")
            for _ in range(5):
                v.step()
            t0 = time.perf_counter()
            for _ in range(LOD_TIMING_FRAMES):
                v.step()
            times[quality] = time.perf_counter() - t0
        finally:
            v.close()
    assert times["low"] < times["high"], times


def test_offscreen_buffer_resizes_in_place_and_ram_frame_matches(
    view: PlantView3D, plant_work_dir: Path
) -> None:
    engine = view._engine
    assert engine is not None
    world = view.world
    _frame(view)
    frame = view.frame_bgra()
    assert frame is not None
    data, w, h = frame
    assert (w, h) == SIZE and len(data) == w * h * 4
    bgra = np.frombuffer(data, dtype=np.uint8).reshape(h, w, 4)
    rgb = view.frame_rgb()
    # same image: BGRA rows bottom-first vs RGB rows top-first
    np.testing.assert_allclose(np.flipud(bgra[:, :, 2::-1]), rgb, atol=2)
    view.resize((400, 120))
    assert view.world is world, "the world is kept"
    assert view.info is not None and view.info.size == (400, 120)
    assert engine.base.camLens.getAspectRatio() == pytest.approx(400 / 120)
    frame = _frame(view)
    assert frame.shape == (120, 400, 3) and frame.std() > MIN_FRAME_STD
    frame = view.frame_bgra()
    assert frame is not None and frame[1:] == (400, 120)
    view.resize((400, 120))  # same size: nothing to do
    assert view.info.size == (400, 120)
    view.close()
    view.open("offscreen", SIZE, work_dir=plant_work_dir)  # a new buffer gets its own aspect
    assert engine.base.camLens.getAspectRatio() == pytest.approx(SIZE[0] / SIZE[1])


def test_model_cache_is_written_and_reused(require_panda: None, plant_work_dir: Path) -> None:
    import os

    from radtherm.plant3d.assets import bam_path, ensure_assets, load_asset, load_manifest
    from radtherm.plant3d.engine import get_engine

    folder = ensure_assets(plant_work_dir / "assets")
    entry = load_manifest().asset[0]
    glb = folder / f"{entry.id}.glb"
    bam = bam_path(glb)
    bam.unlink(missing_ok=True)
    loader = get_engine().base.loader
    first = load_asset(loader, glb, entry)
    assert bam.is_file()
    second = load_asset(loader, glb, entry)  # from the cache
    assert second.node().getNumChildren() == first.node().getNumChildren()
    assert len(second.findAllTextures()) == len(first.findAllTextures())
    assert tuple(second.getTightBounds()[1]) == pytest.approx(
        tuple(first.getTightBounds()[1]), abs=1e-4
    )
    # a rebuilt .glb (newer) invalidates the cache
    old = bam.stat().st_mtime - 100.0
    os.utime(bam, (old, old))
    os.utime(glb, (old + 50.0, old + 50.0))
    load_asset(loader, glb, entry)
    assert bam.stat().st_mtime > glb.stat().st_mtime, "the stale cache was rewritten"
