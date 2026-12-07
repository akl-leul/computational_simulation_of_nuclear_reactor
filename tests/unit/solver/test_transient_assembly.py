import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.solver.assembly import (
    TransientCoefficients,
    solid_capacities,
    transient_matrix,
    transient_rhs,
)
from radtherm.solver.spatial_grid import build_mesh
from radtherm.utils.exceptions import PhysicsRangeError


def _setup(nz: int = 6, dt: float = 0.1) -> tuple[object, object, TransientCoefficients]:
    case = load_preset("pwr_reference")
    _, grid = build_mesh(case)
    coef = TransientCoefficients(
        h_W_m2K=np.full(nz, 3.4e4),
        coolant_capacity_J_mK=np.full(nz, 726.0 * 8.79e-5 * 5500.0),
        flow_capacity_W_K=np.full(nz, 0.3 * 5500.0),
        dz_m=np.full(nz, 3.66 / nz),
        dt_s=dt,
    )
    return case, grid, coef


def test_uniform_state_is_preserved_without_source() -> None:
    case, grid, coef = _setup()
    a = transient_matrix(grid, case.materials, coef)  # type: ignore[arg-type]
    n = grid.n_nodes + 1  # type: ignore[attr-defined]
    old = np.full((6, n), 580.0)
    b = transient_rhs(grid, case.materials, coef, np.zeros(6), 580.0, old)  # type: ignore[arg-type]
    x = np.linalg.solve(a.toarray(), b)
    assert np.max(np.abs(x - 580.0)) < 1e-10
    assert a.shape == (6 * n, 6 * n)


def test_large_dt_reduces_to_steady() -> None:
    case, grid, coef = _setup(dt=1e30)
    caps = solid_capacities(grid, case.materials)  # type: ignore[arg-type]
    assert np.all(caps > 0.0)
    a = transient_matrix(grid, case.materials, coef).toarray()  # type: ignore[arg-type]
    n = grid.n_nodes  # type: ignore[attr-defined]
    # coolant row of cell 1: ṁc_p/Δz (T1 − T0) = G_conv (T_co − T1)
    row = a[(n + 1) + n]
    mcp_dz = 0.3 * 5500.0 / (3.66 / 6)
    assert row[n] == pytest.approx(-mcp_dz)
    assert row[(n + 1) + n - 1] == pytest.approx(-2 * np.pi * 4.75e-3 * 3.4e4, rel=1e-3)


def test_invalid_coefficients() -> None:
    case, grid, coef = _setup()
    bad = TransientCoefficients(
        coef.h_W_m2K, coef.coolant_capacity_J_mK, -coef.flow_capacity_W_K, coef.dz_m, 0.1
    )
    with pytest.raises(PhysicsRangeError, match="flow capacity"):
        transient_matrix(grid, case.materials, bad)  # type: ignore[arg-type]
    zero_dt = TransientCoefficients(
        coef.h_W_m2K, coef.coolant_capacity_J_mK, coef.flow_capacity_W_K, coef.dz_m, 0.0
    )
    with pytest.raises(PhysicsRangeError, match="time step"):
        transient_matrix(grid, case.materials, zero_dt)  # type: ignore[arg-type]
    with pytest.raises(PhysicsRangeError, match="do not match"):
        transient_rhs(grid, case.materials, coef, np.zeros(6), 580.0, np.zeros((5, 3)))  # type: ignore[arg-type]
