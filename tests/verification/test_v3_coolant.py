"""V3 — coolant bulk temperature vs the analytical sine-profile solution (numerical verification).

Primary metric (Phase 05 plan Q1): upwind face temperatures, error normalized by the coolant
rise. The donor-cell values are first order at the cell centres (order test below).
"""

import itertools
import math

import numpy as np
import pytest

from radtherm.config import RadthermCase, load_preset
from radtherm.domain.results import SteadyResult
from radtherm.solver.steady import solve_steady
from radtherm.validation.analytical import coolant_temperature_sine_K
from tests.steady_case import modified


def _analytical(case: RadthermCase, z: np.ndarray) -> np.ndarray:
    op = case.operating
    return coolant_temperature_sine_K(
        z,
        op.inlet_temperature_K,
        op.linear_heat_rate_avg_W_m,
        case.geometry.heated_length_m,
        op.mass_flow_kg_s,
        case.materials.coolant.specific_heat_J_kgK,
    )


@pytest.fixture(scope="module")
def ref() -> tuple[RadthermCase, SteadyResult]:
    case = load_preset("pwr_reference")
    return case, solve_steady(case)


def test_v3_coolant_sine(ref: tuple[RadthermCase, SteadyResult]) -> None:
    case, res = ref
    exact = _analytical(case, res.mesh.z_faces_m)
    rise = exact[-1] - exact[0]
    err = np.max(np.abs(res.T_bulk_faces_K - exact)) / rise
    assert err < 0.005
    assert err < 1e-10  # conservative scheme + exact cell integrals: round-off level


def test_v3_cell_values(ref: tuple[RadthermCase, SteadyResult]) -> None:
    case, res = ref
    exact = _analytical(case, res.mesh.z_m)
    rel_K = np.max(np.abs(res.field.T_bulk_K - exact) / exact)
    assert rel_K < 0.005
    rise = 17.8e3 * 3.66 / (0.3 * 5500.0)
    rel_rise = np.max(np.abs(res.field.T_bulk_K - exact)) / rise
    # first-order donor-cell offset at N_z = 50: ≈ π/(2·50)·½ of the rise ≈ 1.6 %
    assert rel_rise == pytest.approx(math.pi / 200.0, rel=0.02)


def test_coolant_axial_order() -> None:
    errors = []
    sizes = (25, 50, 100, 200)
    for n in sizes:
        case = modified(
            **{"numerics.n_axial": n, "numerics.n_radial_fuel": 5, "numerics.n_radial_clad": 3}
        )
        res = solve_steady(case)
        errors.append(float(np.max(np.abs(res.field.T_bulk_K - _analytical(case, res.mesh.z_m)))))
    orders = [math.log2(a / b) for a, b in itertools.pairwise(errors)]
    assert all(0.9 < p < 1.1 for p in orders), orders
