"""Sensitivity helper: exact responses of the constant-property model and bookkeeping."""

import math

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.solver.steady import solve_steady
from radtherm.validation.sensitivity import (
    DEFAULT_FACTORS,
    PointStatus,
    SensitivityParameter,
    SensitivityPoint,
    SensitivitySweep,
    sensitivity_study,
    sensitivity_sweep,
)
from tests.steady_case import LinearProvider, modified

P = SensitivityParameter


@pytest.fixture(scope="module")
def coarse():  # type: ignore[no-untyped-def]
    return modified(
        **{"numerics.n_axial": 20, "numerics.n_radial_fuel": 10, "numerics.n_radial_clad": 4}
    )


def test_sensitivity_gap_linear_in_inverse_h(coarse) -> None:  # type: ignore[no-untyped-def]
    ref = solve_steady(coarse)
    k = int(np.argmax(ref.field.T_fuel_K[:, 0]))
    slope = ref.linear_heat_rate_W_m[k] / (2.0 * math.pi * coarse.geometry.fuel_radius_m)
    values = [4000.0, 5700.0, 8000.0]
    sweep = sensitivity_sweep(coarse, P.GAP_CONDUCTANCE, values)
    fuel = sweep.series("peak_fuel_K")
    for v, t in zip(values, fuel, strict=True):
        expected = ref.summary.max_fuel_temperature_K + slope * (1.0 / v - 1.0 / 5700.0)
        assert t == pytest.approx(expected, rel=1e-9)
    clad = sweep.series("peak_clad_K")
    assert np.ptp(clad) < 1e-9  # the gap does not affect the cladding or the coolant


def test_sensitivity_inlet_shift(coarse) -> None:  # type: ignore[no-untyped-def]
    t_in = coarse.operating.inlet_temperature_K
    sweep = sensitivity_sweep(coarse, P.INLET_TEMPERATURE, [t_in - 20.0, t_in, t_in + 5.0])
    for q in ("peak_fuel_K", "peak_clad_K", "outlet_K"):
        y = sweep.series(q)
        assert y[0] == pytest.approx(y[1] - 20.0, abs=1e-9)
        assert y[2] == pytest.approx(y[1] + 5.0, abs=1e-9)
    assert sweep.normalised_coefficient("peak_fuel_K") == pytest.approx(1.0, abs=1e-9)


def test_sensitivity_power_scaling(coarse) -> None:  # type: ignore[no-untyped-def]
    q0 = coarse.operating.linear_heat_rate_avg_W_m
    sweep = sensitivity_sweep(coarse, P.LINEAR_HEAT_RATE, [0.5 * q0, q0, 1.2 * q0])
    t_in = coarse.operating.inlet_temperature_K
    for q in ("peak_fuel_K", "peak_clad_K", "outlet_K"):
        rise_per_w = (sweep.series(q) - t_in) / sweep.values
        assert rise_per_w == pytest.approx(np.full(3, rise_per_w[1]), rel=1e-9)
        assert sweep.normalised_coefficient(q) == pytest.approx(1.0, rel=1e-9)


def test_sensitivity_mass_flow_monotone(coarse) -> None:  # type: ignore[no-untyped-def]
    sweep = sensitivity_sweep(coarse, P.MASS_FLOW, [0.25, 0.3, 0.35, 0.4])
    for q in ("peak_fuel_K", "peak_clad_K", "outlet_K"):
        assert np.all(np.diff(sweep.series(q)) < 0.0)
    # T_out rise ∝ 1/ṁ: S → −1 (central difference over ±17 %: slightly below −1)
    assert sweep.normalised_coefficient("outlet_K") == pytest.approx(-1.0, abs=0.05)


def test_sensitivity_invalid_point_recorded(coarse) -> None:  # type: ignore[no-untyped-def]
    sweep = sensitivity_sweep(coarse, P.MASS_FLOW, [0.15, 0.3])
    bad, good = sweep.points
    assert bad.status is PointStatus.INVALID
    assert "saturation" in bad.message
    assert math.isnan(bad.peak_fuel_K)
    assert good.status is PointStatus.OK
    assert sweep.rejected == (bad,)


def test_sensitivity_out_of_range_point_recorded(coarse) -> None:  # type: ignore[no-untyped-def]
    # c_p × 0.8 in the solver: the config estimate (nominal c_p) passes, the march hits T_sat
    t_in = coarse.operating.inlet_temperature_K
    sweep = sensitivity_sweep(
        coarse, P.INLET_TEMPERATURE, [t_in, t_in + 10.0], provider=LinearProvider(cp_scale=0.8)
    )
    assert sweep.points[0].status is PointStatus.OK
    assert sweep.points[1].status is PointStatus.OUT_OF_RANGE
    assert math.isnan(sweep.points[1].outlet_K)


def _sweep(parameter: SensitivityParameter, xs: list[float], ys: list[float]) -> SensitivitySweep:
    pts = tuple(SensitivityPoint(x, y, y, y) for x, y in zip(xs, ys, strict=True))
    return SensitivitySweep(parameter, xs[1], 500.0, pts)


def test_normalised_coefficient() -> None:
    # y − T_in = 2x: rise ∝ x, S = 1
    s = _sweep(P.MASS_FLOW, [1.0, 2.0, 3.0], [502.0, 504.0, 506.0])
    assert s.normalised_coefficient("peak_fuel_K") == pytest.approx(1.0, rel=1e-12)
    # T_in: plain slope
    t = _sweep(P.INLET_TEMPERATURE, [490.0, 500.0, 510.0], [700.0, 710.0, 720.0])
    assert t.normalised_coefficient("outlet_K") == pytest.approx(1.0, rel=1e-12)
    # nominal not bracketed by valid points
    nan_point = SensitivityPoint(1.0, math.nan, math.nan, math.nan, PointStatus.INVALID, "x")
    gap = SensitivitySweep(P.MASS_FLOW, 2.0, 500.0, (nan_point, *s.points[1:]))
    assert math.isnan(gap.normalised_coefficient("peak_fuel_K"))
    with pytest.raises(ValueError, match="unknown quantity"):
        s.series("max_wall_K")


def test_parameter_metadata() -> None:
    case = load_preset("pwr_reference")
    assert P.MASS_FLOW.nominal(case) == 0.3
    assert P.GAP_CONDUCTANCE.nominal(case) == 5700.0
    assert P.INLET_TEMPERATURE.label == "T_in (K)"
    assert all(p.label for p in P)


def test_sensitivity_study_shape(coarse) -> None:  # type: ignore[no-untyped-def]
    sweeps = sensitivity_study(coarse, factors=(0.9, 1.0, 1.1), inlet_offsets_K=(-5.0, 0.0, 5.0))
    assert [s.parameter for s in sweeps] == list(P)
    assert sweeps[0].values == pytest.approx([0.27, 0.3, 0.33])
    assert sweeps[3].values == pytest.approx(
        coarse.operating.inlet_temperature_K + np.array([-5, 0, 5])
    )
    assert all(s.rejected == () for s in sweeps)
    assert len(DEFAULT_FACTORS) == 7 and 1.0 in DEFAULT_FACTORS
