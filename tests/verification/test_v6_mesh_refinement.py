"""V6 — mesh refinement: clad order 2, fuel exact, upwind coolant order 1, coupled convergence."""

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.solver.steady import solve_steady
from radtherm.validation.suite import RefinementStudy, SuiteSettings, check_v6_mesh_refinement

pytestmark = pytest.mark.verification


@pytest.fixture(scope="module")
def v6() -> dict[str, RefinementStudy]:
    res = solve_steady(load_preset("pwr_reference"))
    checks, studies = check_v6_mesh_refinement(res, SuiteSettings())
    assert all(c.passed for c in checks), [c for c in checks if not c.passed]
    return {s.name: s for s in studies}


def test_v6_clad_radial_order(v6: dict[str, RefinementStudy]) -> None:
    orders = v6["v6_clad_radial"].orders
    assert orders.size == 3
    assert np.all(np.abs(orders - 2.0) < 0.1), orders


def test_v6_fuel_radial_exact(v6: dict[str, RefinementStudy]) -> None:
    s = v6["v6_fuel_radial"]
    assert np.all(s.errors < 1e-10), s.errors
    assert s.expected_order is None  # plan Q1: no order is measurable from round-off


def test_v6_coolant_axial_order(v6: dict[str, RefinementStudy]) -> None:
    orders = v6["v6_coolant_axial"].orders
    assert np.all(np.abs(orders - 1.0) < 0.1), orders


def test_v6_coupled_monotone(v6: dict[str, RefinementStudy]) -> None:
    s = v6["v6_coupled_axial"]
    assert np.all(np.diff(s.errors) < 0.0), s.errors
    assert s.passed
    extrapolated = s.extrapolated_value
    assert extrapolated is not None
    # the Richardson estimate lies beyond the finest grid, in the direction of convergence
    assert (extrapolated - s.values[-1]) * (s.values[-1] - s.values[-2]) > 0.0


def test_v6_reported_only_studies(v6: dict[str, RefinementStudy]) -> None:
    for name in ("v6_coupled_axial_peak", "v6_coupled_radial"):
        s = v6[name]
        assert s.order_band is None and s.exact_tol is None and not s.require_monotone
        assert s.passed  # nothing asserted
        assert s.extrapolated_value is None
