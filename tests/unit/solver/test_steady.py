import logging
import math
import sys
import time
import types
from typing import Any

import numpy as np
import pytest

from radtherm.config import RadthermCase, load_preset
from radtherm.domain.results import SteadyResult
from radtherm.physics.properties import ConstantProperties, CoolPropProperties
from radtherm.solver.radial import solve_radial_steady
from radtherm.solver.spatial_grid import build_radial_grid
from radtherm.solver.steady import SteadySolver, solve_steady
from radtherm.utils.exceptions import ConvergenceError, PhysicsRangeError
from tests.steady_case import LinearProvider, modified

T_OUT_REF = 565.15 + 17.8e3 * 3.66 / (0.30 * 5500.0)


@pytest.fixture(scope="module")
def case() -> RadthermCase:
    return load_preset("pwr_reference")


@pytest.fixture(scope="module")
def result(case: RadthermCase) -> SteadyResult:
    return solve_steady(case, run_id="test-run")


def test_steady_reference(result: SteadyResult) -> None:
    s = result.summary
    assert s.run_id == "test-run"
    assert s.outlet_temperature_K == pytest.approx(T_OUT_REF, rel=1e-12)
    assert s.inlet_temperature_K == 565.15
    assert s.power_W == pytest.approx(65148.0, rel=1e-13)
    assert s.pressure_drop_total_Pa == pytest.approx(75289.7435, rel=1e-8)
    assert s.energy_balance_rel_error < 1e-12
    assert result.convergence.converged
    assert result.convergence.iterations <= 3
    assert np.ptp(result.heat_transfer_coefficient_W_m2K) == 0.0
    f = result.field
    assert np.all(f.T_fuel_K[:, 0] > f.T_fuel_K[:, -1])
    assert np.all(f.T_fuel_K[:, -1] > f.T_clad_K[:, 0])
    assert np.all(f.T_clad_K[:, 0] > f.T_wall_K)
    assert np.all(f.T_wall_K > f.T_bulk_K)
    peak = int(np.argmax(f.T_fuel_K[:, 0]))
    assert 0.3 < result.mesh.z_m[peak] / 3.66 < 0.7
    assert result.property_provider == "constant"
    assert result.regimes == ("turbulent",) * 50
    assert result.saturation_temperature_K == pytest.approx(617.941552, rel=1e-8)
    assert any("coolant properties: constant" in c for c in s.correlations)


def test_steady_radial_consistency(case: RadthermCase, result: SteadyResult) -> None:
    from radtherm.solver.coupling import cell_volumetric_heat_W_m3

    grid = build_radial_grid(case.geometry, case.numerics)
    q3 = cell_volumetric_heat_W_m3(case, result.mesh.z_faces_m)
    rad = solve_radial_steady(
        grid, case.materials, q3, result.heat_transfer_coefficient_W_m2K, result.field.T_bulk_K
    )
    assert np.max(np.abs(rad.T_fuel_K - result.field.T_fuel_K)) < 1e-9
    assert np.max(np.abs(rad.T_clad_K - result.field.T_clad_K)) < 1e-9


def test_summary_metrics(case: RadthermCase, result: SteadyResult) -> None:
    grid = build_radial_grid(case.geometry, case.numerics)
    dz = np.diff(result.mesh.z_faces_m)
    w = np.outer(dz, grid.fuel_volumes_m2)
    avg = float((result.field.T_fuel_K * w).sum() / w.sum())
    s = result.summary
    assert s.avg_fuel_temperature_K == pytest.approx(avg, rel=1e-12)
    assert s.max_fuel_temperature_K == pytest.approx(result.field.T_fuel_K.max(), rel=0)
    assert s.max_clad_temperature_K == pytest.approx(result.field.T_clad_K.max(), rel=0)
    assert s.reynolds_inlet == result.reynolds[0]
    assert s.reynolds_outlet == result.reynolds[-1]
    assert s.reynolds_avg == pytest.approx(result.reynolds.mean(), rel=1e-12)
    perimeter = 2 * math.pi * case.geometry.clad_outer_radius_m
    assert result.linear_heat_rate_W_m == pytest.approx(
        perimeter * result.heat_flux_W_m2, rel=1e-12
    )


def test_wall_saturation_warning(result: SteadyResult, case: RadthermCase) -> None:
    # Reference hot spot: wall ≈ 618.97 K > T_sat = 617.94 K → warning, not an error.
    assert result.field.T_wall_K.max() > result.saturation_temperature_K
    assert any("subcooled boiling" in w for w in result.summary.warnings)
    low = solve_steady(modified(case, **{"operating.linear_heat_rate_avg_W_m": 10.0e3}))
    assert not any("subcooled boiling" in w for w in low.summary.warnings)


def test_picard_nonlinear_provider(case: RadthermCase) -> None:
    r1 = solve_steady(case, LinearProvider())
    r_half = solve_steady(modified(case, **{"numerics.under_relaxation": 0.5}), LinearProvider())
    assert r1.convergence.iterations > 2
    assert r_half.convergence.iterations > r1.convergence.iterations
    assert np.max(np.abs(r1.field.T_fuel_K - r_half.field.T_fuel_K)) < 1e-5
    assert np.max(np.abs(r1.field.T_bulk_K - r_half.field.T_bulk_K)) < 1e-6
    assert r1.summary.energy_balance_rel_error < 1e-6
    assert np.ptp(r1.heat_transfer_coefficient_W_m2K) > 0.0
    assert r1.property_provider == "linear-test"


def test_nonconvergence(case: RadthermCase) -> None:
    one = modified(case, **{"numerics.picard_max_iterations": 1})
    with pytest.raises(ConvergenceError) as info:
        solve_steady(one)
    assert info.value.iterations == 1
    assert info.value.residual > info.value.tolerance


def test_bulk_saturation_raises(case: RadthermCase) -> None:
    with pytest.raises(PhysicsRangeError, match="saturation"):
        solve_steady(case, LinearProvider(cp_scale=0.2))


def test_coolprop_fallback_warning(case: RadthermCase, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "CoolProp", None)
    monkeypatch.setitem(sys.modules, "CoolProp.CoolProp", None)
    res = SteadySolver().solve(modified(case, **{"materials.coolant.model": "coolprop"}))
    assert res.property_provider == "constant"
    assert any("CoolProp requested" in w for w in res.summary.warnings)


def test_picard_coolprop_fake(case: RadthermCase, monkeypatch: pytest.MonkeyPatch) -> None:
    lin = LinearProvider()

    def props_si(out: str, k1: str, t: float, k2: str, p: float, fluid: str) -> float:
        s = lin.coolant(t, p)
        table: dict[str, Any] = {
            "D": s.density_kg_m3,
            "C": s.specific_heat_J_kgK,
            "L": s.conductivity_W_mK,
            "V": s.viscosity_Pa_s,
        }
        return float(table[out][0])

    pkg = types.ModuleType("CoolProp")
    sub = types.ModuleType("CoolProp.CoolProp")
    sub.PropsSI = props_si  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "CoolProp", pkg)
    monkeypatch.setitem(sys.modules, "CoolProp.CoolProp", sub)
    res = solve_steady(modified(case, **{"materials.coolant.model": "coolprop"}))
    assert res.property_provider == "coolprop"
    ref = solve_steady(case, LinearProvider())
    assert np.max(np.abs(res.field.T_fuel_K - ref.field.T_fuel_K)) < 1e-9
    assert isinstance(CoolPropProperties(), CoolPropProperties)


def test_logging(case: RadthermCase, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="radtherm"):
        solve_steady(case, ConstantProperties(case.materials.coolant))
    msgs = [r.getMessage() for r in caplog.records]
    assert any("steady solve converged" in m for m in msgs)
    assert sum("correlation: Nu" in m for m in msgs) == 1
    assert any(
        r.levelno == logging.WARNING and "subcooled" in r.getMessage() for r in caplog.records
    )


def test_steady_runtime(case: RadthermCase) -> None:
    times = []
    for _ in range(3):
        t0 = time.perf_counter()
        solve_steady(case)
        times.append(time.perf_counter() - t0)
    assert sorted(times)[1] < 1.0
