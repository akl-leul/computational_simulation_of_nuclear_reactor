"""The 3D channel scene on an off-screen plotter (skipped with a reason when there is no GL)."""

from pathlib import Path
from typing import Any

import numpy as np
import pytest

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.camera import CameraPreset
from radtherm.visualization.reactor_3d import (
    NOT_CFD_LABEL,
    ChannelScene,
    ColorMode,
    add_time_slider,
)
from radtherm.visualization.scene.assembly_context import ASSEMBLY_LABEL
from radtherm.visualization.scene.quality import QualityLevel
from radtherm.visualization.snapshots import field_at
from radtherm.visualization.style import TemperatureUnit

pytestmark = pytest.mark.render3d

BLUEPRINT_BLUE = (0x0B / 255, 0x3D / 255, 0x91 / 255)


def _scene(plotter: Any, result: Any, **kwargs: Any) -> ChannelScene:
    kwargs.setdefault("quality", QualityLevel.LOW)
    return ChannelScene(plotter, result, **kwargs)


def _mapper(scene: ChannelScene, name: str) -> Any:
    return scene.plotter.actors[name].mapper


def test_shared_scalar_range(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    k_lo = min(steady.field.T_clad_K.min(), steady.field.T_fuel_K.min())
    assert scene.solid_range == (k_lo - 273.15, steady.field.T_fuel_K.max() - 273.15)
    assert tuple(_mapper(scene, "fuel").scalar_range) == pytest.approx(scene.solid_range)
    assert tuple(_mapper(scene, "clad").scalar_range) == pytest.approx(scene.solid_range)
    fuel = scene.mesh("fuel")
    ids = np.asarray(fuel.point_data["vtkOriginalPointIds"])
    kelvin = np.asarray(scene.geometry.fuel.point_data["temperature_K"])[ids]  # type: ignore[union-attr]
    assert np.array_equal(fuel.point_data["temperature"], kelvin - 273.15)
    kelvin_scene = _scene(render_plotter, steady, unit=TemperatureUnit.KELVIN)
    assert kelvin_scene.solid_range[1] == steady.field.T_fuel_K.max()


def test_color_modes(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady, mode=ColorMode.REALISTIC)
    assert not _mapper(scene, "fuel").scalar_visibility
    assert "pellet_count" not in scene.mesh("fuel").field_data  # LOW: one body
    assert scene.plotter.scalar_bars.keys() == set()
    scene.set_mode(ColorMode.THERMAL)
    assert _mapper(scene, "fuel").scalar_visibility
    assert scene.mesh("fuel").active_scalars_name == "temperature"
    assert set(scene.plotter.scalar_bars.keys()) == {"T (°C)", "T_b (°C)"}
    scene.set_mode(ColorMode.GLOW)
    fuel = scene.mesh("fuel")
    assert fuel.active_scalars_name == "rgb" and fuel.point_data["rgb"].dtype == np.uint8
    assert scene.mesh("coolant").active_scalars_name == "temperature"


def test_cutaway_in_scene(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    scene.set_cutaway(True)
    for name in ("fuel", "clad", "coolant", "gap", "end_caps"):
        pts = scene.mesh(name).points
        assert not np.any((pts[:, 0] > 1e-12) & (pts[:, 1] < -1e-12))
    scene.set_cutaway(False)
    pts = scene.mesh("clad").points
    assert np.any((pts[:, 0] > 1e-6) & (pts[:, 1] < -1e-6))


def test_slice(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    mesh = steady.mesh
    k = 4
    z = 0.5 * (mesh.z_m[k] + mesh.z_m[k + 1])  # halfway between two cell centres
    scene.set_slice(float(z))
    cut = scene.slice_mesh()
    assert cut is not None
    pts = np.asarray(cut.points)
    assert np.allclose(pts[:, 2], z * scene.axial_scale, rtol=0, atol=1e-12)
    r = np.hypot(pts[:, 0], pts[:, 1])
    fuel = r < steady.case.geometry.fuel_radius_m * (1 - 1e-9)
    assert np.count_nonzero(fuel) > 0
    expected_K = np.interp(
        r[fuel], mesh.r_fuel_m, 0.5 * (steady.field.T_fuel_K[k] + steady.field.T_fuel_K[k + 1])
    )
    got = np.asarray(cut.point_data["temperature"])[fuel]
    assert np.max(np.abs(got - (expected_K - 273.15))) <= 1e-10
    with pytest.raises(ValueError, match="outside the heated length"):
        scene.set_slice(-0.1)
    scene.set_slice(None)
    assert scene.slice_mesh() is None


def test_exploded_labels(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    scene.set_exploded(True)
    texts = scene.texts()
    for label in ("UO2 fuel", "He gap", "Zircaloy cladding", "coolant (water)"):
        assert label in texts
    fuel_x = scene.mesh("fuel").bounds[1]
    gap_x = scene.mesh("gap").bounds[0]
    assert fuel_x < gap_x  # separated
    scene.set_exploded(False)
    assert "UO2 fuel" not in scene.texts()


def test_assembly_toggle(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    scene.set_assembly(True)
    assert ASSEMBLY_LABEL in scene.texts()
    assert "simulated rod (this model)" in scene.texts()
    assert scene.assembly_context is not None
    assert len(scene.assembly_context.fuel_positions) == 263
    for name in ("assembly_rods", "assembly_guides", "assembly_grids", "simulated_highlight"):
        assert name in scene.plotter.actors
    scene.set_blueprint(True)
    assert "assembly_rods" in scene.plotter.actors
    scene.set_assembly(False)
    assert ASSEMBLY_LABEL not in scene.texts()
    assert "assembly_rods" not in scene.plotter.actors


def test_blueprint_3d_toggle(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady, mode=ColorMode.THERMAL)
    scene.set_blueprint(True)
    assert tuple(scene.plotter.background_color.float_rgb) == pytest.approx(BLUEPRINT_BLUE)
    fuel = scene.plotter.actors["fuel"]
    assert fuel.prop.style == "Wireframe" and not fuel.mapper.scalar_visibility
    assert "fuel_edges" in scene.plotter.actors and "grid_floor" in scene.plotter.actors
    assert NOT_CFD_LABEL in scene.texts()
    scene.set_blueprint(False)
    fuel = scene.plotter.actors["fuel"]
    assert fuel.prop.style == "Surface" and fuel.mapper.scalar_visibility
    assert scene.mode is ColorMode.THERMAL
    assert "grid_floor" not in scene.plotter.actors


def test_set_time_updates_in_place(render_plotter: Any, transient: TransientResult) -> None:
    scene = _scene(render_plotter, transient, time_s=0.0)
    assert scene.time_s == 0.0
    meshes = {name: id(scene.mesh(name)) for name in ("fuel", "clad", "coolant")}
    n_actors = len(scene.plotter.actors)
    ranges = (scene.solid_range, scene.coolant_range)
    t = float(transient.times_s[-1])
    scene.set_time(t)
    assert scene.time_s == t
    assert {n: id(scene.mesh(n)) for n in meshes} == meshes  # same meshes
    assert len(scene.plotter.actors) == n_actors
    assert (scene.solid_range, scene.coolant_range) == ranges  # fixed over the playback
    fuel = scene.mesh("fuel")
    ids = np.asarray(fuel.point_data["vtkOriginalPointIds"])
    n_theta = scene.geometry.theta.size  # type: ignore[union-attr]
    n_r, n_z = transient.mesh.r_fuel_m.size, transient.mesh.z_m.size + 2
    expected = field_at(transient, t).T_fuel_K.T  # (r, z)
    full = np.broadcast_to(expected[:, None, :], (n_r, n_theta, n_z - 2))
    grid_K = np.asarray(scene.geometry.fuel.point_data["temperature_K"])  # type: ignore[union-attr]
    assert np.array_equal(grid_K.reshape((n_r, n_theta, n_z), order="F")[:, :, 1:-1], full)
    assert np.array_equal(fuel.point_data["temperature"], grid_K[ids] - 273.15)
    assert f"t = {t:.2f} s" in scene.texts()
    scene.set_mode(ColorMode.GLOW)
    scene.set_slice(1.0)
    scene.set_time(0.0)
    assert "t = 0.00 s" in scene.texts()


def test_set_time_needs_transient(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    with pytest.raises(ValueError, match="transient"):
        scene.set_time(1.0)
    with pytest.raises(ValueError, match="transient"):
        add_time_slider(scene)


def test_time_slider(render_plotter: Any, transient: TransientResult) -> None:
    import vtk

    scene = _scene(render_plotter, transient, time_s=0.0)
    slider = add_time_slider(scene)
    rep = slider.GetRepresentation()
    assert rep.GetMinimumValue() == transient.times_s[0]
    assert rep.GetMaximumValue() == transient.times_s[-1]
    target = float(transient.times_s[-1])
    rep.SetValue(target)
    slider.InvokeEvent(vtk.vtkCommand.EndInteractionEvent)
    assert scene.time_s == target


def test_camera_to(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    before = scene.plotter.camera_position
    frames = scene.camera_to(CameraPreset.SIDE, frames=10)
    assert len(frames) == 10
    assert scene.plotter.camera_position == before  # the caller's timer applies the frames
    (target,) = scene.camera_to(CameraPreset.SIDE)
    assert frames[-1] == target
    assert np.allclose(scene.plotter.camera_position[0], target.position)
    scene.set_slice(1.0)
    (top,) = scene.camera_to(CameraPreset.TOP)
    assert top.focal_point[2] == pytest.approx(1.0 * scene.axial_scale)
    near, _ = scene.plotter.camera.clipping_range
    distance = np.linalg.norm(np.subtract(top.position, top.focal_point))
    assert near < distance and near > 0.9 * distance  # the near plane cuts just above the slice


def test_axial_scale_and_label(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    assert "axial scale 1:20 (radii true)" in scene.texts()
    scene.set_axial_scale(1.0)
    assert "axial scale 1:1 (true)" in scene.texts()
    zmax = scene.mesh("fuel").bounds[5]
    assert zmax == pytest.approx(steady.case.geometry.heated_length_m)
    with pytest.raises(ValueError, match="axial_scale"):
        scene.set_axial_scale(2.0)
    with pytest.raises(ValueError, match="axial_scale"):
        _scene(render_plotter, steady, axial_scale=0.0)


def test_not_cfd_label(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    for mode in ColorMode:
        scene.set_mode(mode)
        assert NOT_CFD_LABEL in scene.texts()
    scene.set_blueprint(True)
    assert NOT_CFD_LABEL in scene.texts()


@pytest.mark.parametrize("quality", [QualityLevel.LOW, QualityLevel.MEDIUM])
def test_render_smoke(
    render_plotter: Any, steady: SteadyResult, tmp_path: Path, quality: QualityLevel
) -> None:
    scene = _scene(render_plotter, steady, quality=quality, mode=ColorMode.REALISTIC)
    assert scene.quality in (quality, QualityLevel.LOW)  # detection may only lower it
    assert scene.settings.level is scene.quality
    realistic = scene.screenshot(tmp_path / "realistic.png")
    assert realistic.shape == (240, 320, 3)
    assert (tmp_path / "realistic.png").stat().st_size > 0
    scene.set_mode(ColorMode.THERMAL)
    thermal = scene.screenshot(tmp_path / "thermal.png")
    assert realistic.std() > 0.0
    assert not np.array_equal(realistic, thermal)
