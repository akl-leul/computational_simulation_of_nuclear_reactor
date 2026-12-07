"""3D geometry builders and temperature mapping (no rendering needed)."""

import itertools
import math

import numpy as np
import pytest

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.reactor_3d import (
    AXIAL_SCALE_RANGE,
    COOLANT_RADIAL_NODES,
    GLOW_COLOR_SPAN,
    GLOW_COLORMAP,
    build_channel,
    coolant_axial_nodes,
    coolant_values_K,
    exploded_offsets,
    glow_rgb,
    pellet_stack,
    temperature_ranges_K,
    theta_nodes,
)
from radtherm.visualization.scene.quality import PelletDetail
from radtherm.visualization.snapshots import field_at

RES = 16
"""Angular resolution for the tests (a multiple of 8)."""
FLOAT32_REL = 1e-6
"""VTK's extrude_rotate returns float32 points: the illustrative pellet surfaces are checked at
float32 precision (the temperature-carrying grids are float64 and checked at 1e-12)."""


def _radius(points: np.ndarray) -> np.ndarray:
    return np.hypot(points[:, 0], points[:, 1])


def _grid_values(grid, n_r: int, n_theta: int, n_z: int) -> np.ndarray:  # type: ignore[no-untyped-def]
    """Point data as (r, θ, z) (Fortran order, as built)."""
    return np.asarray(grid.point_data["temperature_K"]).reshape((n_r, n_theta, n_z), order="F")


def test_true_radii(steady: SteadyResult) -> None:
    g = steady.case.geometry
    ch = build_channel(steady, resolution=RES)
    rel = 1e-12
    r_fuel = _radius(ch.fuel.points)
    assert r_fuel.min() == pytest.approx(0.0, abs=1e-15)
    assert r_fuel.max() == pytest.approx(g.fuel_radius_m, rel=rel)
    r_gap = _radius(ch.gap.points)
    assert r_gap.min() == pytest.approx(g.fuel_radius_m, rel=rel)
    assert r_gap.max() == pytest.approx(g.clad_inner_radius_m, rel=rel)
    r_clad = _radius(ch.clad.points)
    assert r_clad.min() == pytest.approx(g.clad_inner_radius_m, rel=rel)
    assert r_clad.max() == pytest.approx(g.clad_outer_radius_m, rel=rel)
    cool = ch.coolant.points
    assert _radius(cool).min() == pytest.approx(g.clad_outer_radius_m, rel=rel)
    half = g.rod_pitch_m / 2.0
    assert np.abs(cool[:, 0]).max() == pytest.approx(half, rel=rel)
    assert np.abs(cool[:, 1]).max() == pytest.approx(half, rel=rel)
    # The outer coolant nodes lie on the square boundary.
    outer = cool.reshape((COOLANT_RADIAL_NODES, -1, 3), order="F")[-1]
    assert np.allclose(np.maximum(np.abs(outer[:, 0]), np.abs(outer[:, 1])), half, rtol=rel)


@pytest.mark.parametrize("scale", [AXIAL_SCALE_RANGE[0], 0.05, AXIAL_SCALE_RANGE[1]])
def test_axial_scale(steady: SteadyResult, scale: float) -> None:
    g = steady.case.geometry
    ch = build_channel(steady, axial_scale=scale, resolution=RES)
    for grid in (ch.fuel, ch.clad, ch.coolant):
        zmin, zmax = grid.bounds[4:]
        assert zmin == pytest.approx(0.0, abs=1e-15)
        assert zmax - zmin == pytest.approx(g.heated_length_m * scale, rel=1e-12)
    assert _radius(ch.clad.points).max() == pytest.approx(g.clad_outer_radius_m, rel=1e-12)
    assert ch.axial_scale == scale
    assert ch.end_caps.bounds[4] < 0.0 < g.heated_length_m * scale < ch.plenum.bounds[5]


def test_axial_scale_range(steady: SteadyResult) -> None:
    for bad in (0.005, 1.5):
        with pytest.raises(ValueError, match="axial_scale"):
            build_channel(steady, axial_scale=bad, resolution=RES)


def test_fuel_clad_mapping_equals_field(steady: SteadyResult) -> None:
    mesh = steady.mesh
    ch = build_channel(steady, resolution=RES)
    n_theta, n_z = ch.theta.size, mesh.z_m.size + 2
    for grid, cells in (
        (ch.fuel, steady.field.T_fuel_K),
        (ch.clad, steady.field.T_clad_K),
    ):
        values = _grid_values(grid, cells.shape[1], n_theta, n_z)
        for j in range(n_theta):
            # Interior axial nodes are the cell centres; the ends hold the end cells.
            assert np.max(np.abs(values[:, j, 1:-1] - cells.T)) <= 1e-12
            assert np.max(np.abs(values[:, j, 0] - cells[0])) <= 1e-12
            assert np.max(np.abs(values[:, j, -1] - cells[-1])) <= 1e-12
    z = ch.fuel.points.reshape((-1, n_theta, n_z, 3), order="F")[0, 0, :, 2]
    expected = np.concatenate(([mesh.z_faces_m[0]], mesh.z_m, [mesh.z_faces_m[-1]])) * 0.05
    assert np.allclose(z, expected, rtol=0, atol=1e-15)


def test_coolant_mapping_equals_faces(steady: SteadyResult) -> None:
    ch = build_channel(steady, resolution=RES)
    z_faces = coolant_axial_nodes(steady)
    assert np.array_equal(z_faces, steady.mesh.z_faces_m)
    values = _grid_values(ch.coolant, COOLANT_RADIAL_NODES, ch.theta.size, z_faces.size)
    for i, j in itertools.product(range(COOLANT_RADIAL_NODES), range(ch.theta.size)):
        assert np.max(np.abs(values[i, j] - steady.T_bulk_faces_K)) <= 1e-12


def test_transient_coolant_and_snapshot(transient: TransientResult) -> None:
    k = 3
    coolant = coolant_values_K(transient, k)
    assert coolant[0] == transient.inlet_temperature_K[k]
    assert np.array_equal(coolant[1:-1], transient.T_bulk_K[k])
    assert coolant[-1] == transient.T_bulk_K[k, -1]
    assert np.array_equal(coolant_values_K(transient), coolant_values_K(transient, -1))
    assert coolant_axial_nodes(transient).size == transient.mesh.z_m.size + 2
    t = float(transient.times_s[k])
    ch = build_channel(transient, resolution=RES, time_s=t)
    n_z = transient.mesh.z_m.size + 2
    values = _grid_values(ch.coolant, COOLANT_RADIAL_NODES, ch.theta.size, n_z)
    assert np.array_equal(values[0, 0], coolant)
    fuel = _grid_values(ch.fuel, transient.mesh.r_fuel_m.size, ch.theta.size, n_z)
    assert np.array_equal(fuel[:, 0, 1:-1], field_at(transient, t).T_fuel_K.T)


def test_temperature_ranges(steady: SteadyResult, transient: TransientResult) -> None:
    (lo, hi), (c_lo, c_hi) = temperature_ranges_K(steady)
    assert lo == min(steady.field.T_clad_K.min(), steady.field.T_fuel_K.min())
    assert hi == steady.field.T_fuel_K.max()
    assert (c_lo, c_hi) == (steady.T_bulk_faces_K.min(), steady.T_bulk_faces_K.max())
    (lo, hi), (c_lo, c_hi) = temperature_ranges_K(transient)
    assert hi == transient.T_fuel_K.max()  # over every snapshot: fixed during playback
    assert c_lo == min(transient.inlet_temperature_K.min(), transient.T_bulk_K.min())


def test_cutaway_span(steady: SteadyResult) -> None:
    theta = theta_nodes(RES, cutaway=True)
    assert theta[0] == 0.0 and theta[-1] == pytest.approx(1.5 * math.pi)
    assert theta.size == RES * 3 // 4 + 1
    full = theta_nodes(RES, cutaway=False)
    assert full[-1] == pytest.approx(2.0 * math.pi) and full.size == RES + 1
    ch = build_channel(steady, resolution=RES, cutaway=True)
    eps = 1e-12
    for mesh in (ch.fuel, ch.gap, ch.clad, ch.coolant, ch.pellets, ch.end_caps, ch.plenum):
        pts = mesh.points
        inside = (pts[:, 0] > eps) & (pts[:, 1] < -eps)  # the removed +x, −y quarter
        assert not np.any(inside)
    # The cut faces (θ = 0 and θ = 270°) carry temperatures like every other node.
    values = _grid_values(ch.fuel, steady.mesh.r_fuel_m.size, theta.size, steady.mesh.z_m.size + 2)
    assert np.array_equal(values[:, 0], values[:, -1])
    for bad in (0, 12, -8):
        with pytest.raises(ValueError, match="multiple of 8"):
            theta_nodes(bad, cutaway=False)


def test_pellet_stack(steady: SteadyResult) -> None:
    g = steady.case.geometry
    length, scale = g.heated_length_m, 0.05
    expected = math.ceil(length / 0.0098)  # illustrative pellet height 9.8 mm
    assert expected == 374
    for detail in (PelletDetail.SEGMENTED, PelletDetail.CHAMFERED):
        stack = pellet_stack(
            g.fuel_radius_m, length, axial_scale=scale, detail=detail, resolution=RES
        )
        assert int(stack.field_data["pellet_count"][0]) == expected
        assert stack.bounds[4] == pytest.approx(0.0, abs=1e-15)
        assert stack.bounds[5] == pytest.approx(length * scale, rel=FLOAT32_REL)
        assert stack.n_cells > 0
    single = pellet_stack(
        g.fuel_radius_m, length, axial_scale=scale, detail=PelletDetail.SINGLE, resolution=RES
    )
    assert "pellet_count" not in single.field_data
    assert single.bounds[5] == pytest.approx(length * scale, rel=FLOAT32_REL)
    assert _radius(single.points).max() == pytest.approx(g.fuel_radius_m, rel=FLOAT32_REL)
    exact = pellet_stack(
        g.fuel_radius_m, 0.0098 * 3, axial_scale=1.0, detail=PelletDetail.SEGMENTED, resolution=8
    )
    assert int(exact.field_data["pellet_count"][0]) == 3


def _boxes(steady: SteadyResult, exploded: bool) -> dict[str, tuple[float, ...]]:
    ch = build_channel(steady, resolution=RES, cutaway=True)
    offsets = (
        exploded_offsets(steady.case)
        if exploded
        else dict.fromkeys(("fuel", "gap", "clad", "coolant"), (0.0, 0.0, 0.0))
    )
    grids = {"fuel": ch.fuel, "gap": ch.gap, "clad": ch.clad, "coolant": ch.coolant}
    return {k: grids[k].translate(offsets[k], inplace=False).bounds for k in grids}


def test_exploded_no_overlap(steady: SteadyResult) -> None:
    boxes = _boxes(steady, exploded=True)
    for a, b in itertools.combinations(boxes.values(), 2):
        disjoint_x = a[1] < b[0] or b[1] < a[0]
        disjoint_y = a[3] < b[2] or b[3] < a[2]
        assert disjoint_x or disjoint_y
    offsets = exploded_offsets(steady.case)
    assert offsets["fuel"] == (0.0, 0.0, 0.0)
    shifts = [offsets[k][0] for k in ("fuel", "gap", "clad", "coolant")]
    assert shifts == sorted(shifts)  # laid out inside out
    assert all(dx == dy and dz == 0.0 for dx, dy, dz in offsets.values())
    nested = _boxes(steady, exploded=False)
    for inner, outer in itertools.pairwise(("fuel", "gap", "clad", "coolant")):
        a, b = nested[inner], nested[outer]
        assert b[0] <= a[0] and a[1] <= b[1] and b[2] <= a[2] and a[3] <= b[3]


def test_glow_rgb() -> None:
    from matplotlib import colormaps
    from matplotlib.colors import to_rgb

    base = "#3B3632"
    rgb = glow_rgb(np.array([20.0, 600.0, 900.0, 1200.0]), base, hottest_C=1200.0)
    base_rgb = np.round(np.array(to_rgb(base)) * 255).astype(np.uint8)
    assert np.array_equal(rgb[0], base_rgb) and np.array_equal(rgb[1], base_rgb)  # w = 0
    hot = np.round(np.array(colormaps[GLOW_COLORMAP](GLOW_COLOR_SPAN[1])[:3]) * 255)
    assert np.array_equal(rgb[3], hot.astype(np.uint8))  # w = 1 at T_max
    assert rgb.dtype == np.uint8 and rgb.shape == (4, 3)
    cold = glow_rgb(np.array([300.0]), base, hottest_C=500.0)  # never reaches the onset
    assert np.array_equal(cold[0], base_rgb)
