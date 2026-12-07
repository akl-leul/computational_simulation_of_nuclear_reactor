"""r–z heat map: control volumes, blank gap, colour scale, hot spot."""

import numpy as np
import pytest
from matplotlib.collections import QuadMesh

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.style import COLORMAP, TemperatureUnit
from radtherm.visualization.temperature_map import control_volume_edges, rz_temperature_map


def test_control_volume_edges() -> None:
    edges = control_volume_edges(np.array([0.0, 1.0, 3.0]), 0.0, 3.0)
    assert edges == pytest.approx([0.0, 0.5, 2.0, 3.0])


def test_rz_map_meshes_and_gap(steady: SteadyResult) -> None:
    fig = rz_temperature_map(steady, unit=TemperatureUnit.KELVIN)
    ax, cbar_ax = fig.axes
    meshes = [c for c in ax.collections if isinstance(c, QuadMesh)]
    assert len(meshes) == 2  # fuel and cladding, nothing in the gap
    fuel, clad = meshes
    m = steady.mesh
    assert np.asarray(fuel.get_array()).size == m.n_axial * m.n_fuel
    assert np.asarray(clad.get_array()).size == m.n_axial * m.n_clad
    fuel_r = fuel.get_coordinates()[0, :, 0]
    clad_r = clad.get_coordinates()[0, :, 0]
    g = steady.case.geometry
    assert fuel_r[-1] == pytest.approx(g.fuel_radius_m * 1e3)
    assert clad_r[0] == pytest.approx(g.clad_inner_radius_m * 1e3)  # gap R_f..r_ci left blank
    assert fuel.get_cmap().name == COLORMAP
    assert fuel.norm.vmax == pytest.approx(np.max(steady.field.T_fuel_K))
    assert fuel.norm.vmin == pytest.approx(
        min(steady.field.T_clad_K.min(), steady.field.T_fuel_K.min())
    )
    assert cbar_ax.get_ylabel() == "T (K)"
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("r (mm)", "z (m)")
    assert "not to scale" in ax.get_title()


def test_rz_map_hot_spot_and_contours(steady: SteadyResult) -> None:
    ax = rz_temperature_map(steady).axes[0]
    k = int(np.argmax(steady.field.T_fuel_K[:, 0]))
    marker = next(ln for ln in ax.get_lines() if str(ln.get_label()).startswith("hot spot"))
    assert marker.get_ydata()[0] == pytest.approx(steady.mesh.z_m[k])
    assert f"{steady.field.T_fuel_K[k, 0] - 273.15:.1f} °C" in str(marker.get_label())
    with_contours = len(ax.collections)
    without = len(rz_temperature_map(steady, contours=False).axes[0].collections)
    assert with_contours > without == 2


def test_rz_map_transient_title(transient: TransientResult) -> None:
    ax = rz_temperature_map(transient, time_s=0.0).axes[0]
    assert "t = 0 s" in ax.get_title()
