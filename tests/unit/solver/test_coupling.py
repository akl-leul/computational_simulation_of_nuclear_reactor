import math

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.physics.properties import ConstantProperties
from radtherm.solver.coupling import (
    CoupledContext,
    cell_heat_generation_W,
    cell_volumetric_heat_W_m3,
    coupled_evaluation,
)
from radtherm.solver.spatial_grid import axial_faces, build_mesh
from radtherm.utils.exceptions import PhysicsRangeError


def test_cell_heat_sums_to_power() -> None:
    case = load_preset("pwr_reference")
    z = axial_faces(case.geometry.heated_length_m, 37)
    q3 = cell_volumetric_heat_W_m3(case, z)
    gen = cell_heat_generation_W(q3, case.geometry.fuel_radius_m, z)
    assert gen.sum() == pytest.approx(17.8e3 * 3.66, rel=1e-13)
    assert q3[18] > q3[0]


def test_axial_faces_and_mesh() -> None:
    assert axial_faces(2.0, 4) == pytest.approx([0.0, 0.5, 1.0, 1.5, 2.0])
    with pytest.raises(PhysicsRangeError):
        axial_faces(0.0, 4)
    with pytest.raises(PhysicsRangeError):
        axial_faces(1.0, 0)
    case = load_preset("pwr_reference")
    mesh, grid = build_mesh(case)
    assert mesh.n_axial == 50 and mesh.n_fuel == grid.n_fuel == 30
    assert mesh.z_m[0] == pytest.approx(3.66 / 100)


def test_coupled_evaluation_wall_heat_equals_generation() -> None:
    case = load_preset("pwr_reference")
    mesh, grid = build_mesh(case)
    q3 = cell_volumetric_heat_W_m3(case, mesh.z_faces_m)
    ctx = CoupledContext(
        case=case,
        grid=grid,
        z_faces_m=mesh.z_faces_m,
        q3_cells_W_m3=q3,
        provider=ConstantProperties(case.materials.coolant),
        saturation_temperature_K=case.saturation_temperature_K(),
        mass_flow_kg_s=0.3,
    )
    state = coupled_evaluation(ctx, np.full(50, 580.0))
    gen = cell_heat_generation_W(q3, grid.fuel_radius_m, mesh.z_faces_m)
    assert state.cell_heat_W == pytest.approx(gen, rel=1e-10)
    assert state.march.T_outlet_K == pytest.approx(565.15 + 65148.0 / 1650.0, rel=1e-13)
    assert np.all(state.T_bulk_in_K == 580.0)
    assert math.isclose(ctx.dz_m.sum(), 3.66)
