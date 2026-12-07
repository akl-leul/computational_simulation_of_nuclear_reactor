import itertools
import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.integrate import quad

from radtherm.config import (
    AxialProfile,
    InletTemperatureStep,
    MassFlowStep,
    PowerRamp,
    PowerStep,
    SteadyOnly,
    load_preset,
)
from radtherm.physics.heat_generation import (
    axial_peaking_factor,
    axial_shape,
    axial_shape_cell_average,
    linear_heat_rate_avg_W_m,
    power_factor,
    reference_volumetric_heat_rate_W_m3,
    total_power_W,
    volumetric_heat_rate_W_m3,
)
from radtherm.utils.exceptions import PhysicsRangeError

L = 3.66
SINE = AxialProfile(shape="sine")
UNIFORM = AxialProfile(shape="uniform")


def chopped(lam: float) -> AxialProfile:
    return AxialProfile(shape="chopped_cosine", extrapolation_length_m=lam)


PROFILES = [SINE, UNIFORM, *(chopped(lam) for lam in (0.0, 0.05, 0.1, 0.3, 1.0))]
IDS = ["sine", "uniform", "chop0", "chop0.05", "chop0.1", "chop0.3", "chop1.0"]


def _average(length: float, profile: AxialProfile) -> float:
    value, _ = quad(
        lambda z: float(axial_shape(z, length, profile)), 0.0, length, epsabs=0, epsrel=1e-13
    )
    return value / length


# ------------------------------------------------------------------------------ F(z)
@pytest.mark.parametrize("profile", PROFILES, ids=IDS)
def test_unit_average(profile: AxialProfile) -> None:
    assert abs(_average(L, profile) - 1.0) < 1e-10


@settings(max_examples=50, deadline=None)
@given(length=st.floats(0.5, 5.0), lam=st.floats(0.0, 2.0))
def test_unit_average_property(length: float, lam: float) -> None:
    assert abs(_average(length, chopped(lam)) - 1.0) < 1e-10


def test_chopped_reduces_to_sine() -> None:
    z = np.linspace(0.0, L, 201)
    np.testing.assert_allclose(axial_shape(z, L, chopped(0.0)), axial_shape(z, L, SINE), atol=1e-12)


@pytest.mark.parametrize("profile", PROFILES, ids=IDS)
def test_symmetry(profile: AxialProfile) -> None:
    z = np.linspace(0.0, L, 101)
    np.testing.assert_allclose(
        axial_shape(z, L, profile), axial_shape(L - z, L, profile), atol=1e-12
    )


@pytest.mark.parametrize(
    ("profile", "expected"),
    [
        (SINE, math.pi / 2),
        (UNIFORM, 1.0),
        (chopped(0.1), 1.494354541691834),
        (chopped(0.3), 1.3832728411301378),
    ],
)
def test_peaking_factor(profile: AxialProfile, expected: float) -> None:
    peak = axial_peaking_factor(L, profile)
    assert peak == pytest.approx(expected, rel=1e-10)
    fine = axial_shape(np.linspace(0.0, L, 100_001), L, profile)
    assert float(np.max(fine)) == pytest.approx(peak, rel=1e-10)


def test_sine_endpoints_zero() -> None:
    assert axial_shape(np.array([0.0, L]), L, SINE) == pytest.approx([0.0, 0.0], abs=1e-15)


def test_scalar_input_returns_array() -> None:
    value = axial_shape(L / 2, L, SINE)
    assert value.shape == ()
    assert float(value) == pytest.approx(math.pi / 2)


# ------------------------------------------------------------------------------ cell averages
def _grids() -> dict[str, np.ndarray]:
    rng = np.random.default_rng(1234)
    interior = np.sort(rng.uniform(0.0, L, 37))
    return {
        "uniform50": np.linspace(0.0, L, 51),
        "random": np.concatenate(([0.0], interior, [L])),
        "one_cell": np.array([0.0, L]),
    }


@pytest.mark.parametrize("grid", ["uniform50", "random", "one_cell"])
@pytest.mark.parametrize("profile", PROFILES, ids=IDS)
def test_cell_average_sum(grid: str, profile: AxialProfile) -> None:
    faces = _grids()[grid]
    fbar = axial_shape_cell_average(faces, L, profile)
    assert fbar.shape == (faces.size - 1,)
    assert float(np.sum(fbar * np.diff(faces))) == pytest.approx(L, rel=1e-12)


@pytest.mark.parametrize("profile", [SINE, chopped(0.2)], ids=["sine", "chop0.2"])
def test_cell_average_matches_quad(profile: AxialProfile) -> None:
    faces = _grids()["random"]
    fbar = axial_shape_cell_average(faces, L, profile)
    for i, (a, b) in enumerate(itertools.pairwise(faces)):
        ref, _ = quad(lambda z: float(axial_shape(z, L, profile)), a, b, epsabs=0, epsrel=1e-13)
        assert fbar[i] == pytest.approx(ref / (b - a), rel=1e-10)


def test_cell_average_converges_to_point() -> None:
    errors = []
    for n in (20, 40, 80):
        faces = np.linspace(0.0, L, n + 1)
        centres = 0.5 * (faces[:-1] + faces[1:])
        diff = axial_shape_cell_average(faces, L, SINE) - axial_shape(centres, L, SINE)
        errors.append(float(np.max(np.abs(diff))))
    orders = [math.log2(errors[i] / errors[i + 1]) for i in range(2)]
    for order in orders:
        assert abs(order - 2.0) < 0.1


@pytest.mark.parametrize(
    "faces",
    [np.array([0.0, 2.0, 1.0, L]), np.array([0.0]), np.array([[0.0, L]]), np.array([0.0, 4.0])],
)
def test_bad_faces(faces: np.ndarray) -> None:
    with pytest.raises(PhysicsRangeError):
        axial_shape_cell_average(faces, L, SINE)


# ------------------------------------------------------------------------------ G(t)
def test_power_factor_step() -> None:
    step = PowerStep(time_s=10.0, power_factor=1.2)
    assert power_factor(0.0, step) == 1.0
    assert power_factor(9.999, step) == 1.0
    assert power_factor(10.0, step) == 1.2
    assert power_factor(50.0, step) == 1.2
    np.testing.assert_array_equal(power_factor(np.array([5.0, 10.0, 15.0]), step), [1.0, 1.2, 1.2])
    assert isinstance(power_factor(1.0, step), float)


def test_power_factor_ramp() -> None:
    ramp = PowerRamp(start_time_s=10.0, end_time_s=20.0, final_power_factor=0.5)
    assert power_factor(0.0, ramp) == 1.0
    assert power_factor(10.0, ramp) == pytest.approx(1.0, abs=1e-14)
    assert power_factor(15.0, ramp) == pytest.approx(0.75, abs=1e-14)
    assert power_factor(20.0, ramp) == pytest.approx(0.5, abs=1e-14)
    assert power_factor(30.0, ramp) == pytest.approx(0.5, abs=1e-14)
    eps = 1e-9
    assert power_factor(10.0 + eps, ramp) == pytest.approx(1.0, abs=1e-9)
    assert power_factor(20.0 - eps, ramp) == pytest.approx(0.5, abs=1e-9)


@pytest.mark.parametrize(
    "scenario",
    [
        SteadyOnly(),
        MassFlowStep(time_s=1.0, flow_factor=0.8),
        InletTemperatureStep(time_s=1.0, new_inlet_temperature_K=560.0),
    ],
)
def test_power_factor_other_scenarios(scenario: object) -> None:
    times = np.linspace(0.0, 100.0, 11)
    np.testing.assert_array_equal(power_factor(times, scenario), np.ones(11))  # type: ignore[arg-type]


@pytest.mark.parametrize("t", [-1.0, float("nan"), float("inf")])
def test_power_factor_bad_time(t: float) -> None:
    with pytest.raises(PhysicsRangeError):
        power_factor(t, SteadyOnly())


# ------------------------------------------------------------------------------ conversions
def test_reference_values() -> None:
    case = load_preset("pwr_reference")
    q3 = reference_volumetric_heat_rate_W_m3(17.8e3, case.geometry.fuel_radius_m)
    assert q3 == pytest.approx(3.37714909e8, rel=1e-6)
    assert total_power_W(17.8e3, L) == pytest.approx(65148.0, rel=1e-12)
    assert total_power_W(17.8e3, L, g=1.1) == pytest.approx(71662.8, rel=1e-12)


@given(q=st.floats(0.0, 1e6), r=st.floats(1e-4, 1e-2))
def test_conversions_roundtrip(q: float, r: float) -> None:
    back = linear_heat_rate_avg_W_m(reference_volumetric_heat_rate_W_m3(q, r), r)
    assert back == pytest.approx(q, rel=1e-14, abs=1e-300)


def test_total_power_from_q3() -> None:
    case = load_preset("pwr_reference")
    area = math.pi * case.geometry.fuel_radius_m**2
    power, _ = quad(
        lambda z: float(volumetric_heat_rate_W_m3(z, 0.0, case)[()]) * area,
        0.0,
        L,
        epsabs=0,
        epsrel=1e-13,
    )
    assert power == pytest.approx(17.8e3 * L, rel=1e-10)


@pytest.mark.parametrize("profile", PROFILES, ids=IDS)
def test_total_power_discrete(profile: AxialProfile) -> None:
    case = load_preset("pwr_reference")
    r_f = case.geometry.fuel_radius_m
    faces = np.linspace(0.0, L, case.numerics.n_axial + 1)
    q3 = reference_volumetric_heat_rate_W_m3(17.8e3, r_f)
    power = float(np.sum(q3 * axial_shape_cell_average(faces, L, profile) * np.diff(faces)))
    assert power * math.pi * r_f**2 == pytest.approx(17.8e3 * L, rel=1e-10)


def test_q3_zt() -> None:
    case = load_preset("pwr_reference").replace(
        scenario={"kind": "power_step", "time_s": 5.0, "power_factor": 1.05}
    )
    z = np.linspace(0.0, L, 7)
    q3_ref = reference_volumetric_heat_rate_W_m3(17.8e3, case.geometry.fuel_radius_m)
    np.testing.assert_allclose(
        volumetric_heat_rate_W_m3(z, 6.0, case), q3_ref * 1.05 * axial_shape(z, L, SINE), rtol=1e-14
    )
    np.testing.assert_allclose(
        volumetric_heat_rate_W_m3(z, 1.0, case), q3_ref * axial_shape(z, L, SINE), rtol=1e-14
    )


def test_zero_power() -> None:
    case = load_preset("pwr_reference").replace(
        operating={
            **load_preset("pwr_reference").operating.model_dump(round_trip=True),
            "linear_heat_rate_avg_W_m": 0.0,
        }
    )
    z = np.linspace(0.0, L, 11)
    assert np.all(volumetric_heat_rate_W_m3(z, 0.0, case) == 0.0)


# ------------------------------------------------------------------------------ ranges
@pytest.mark.parametrize("z", [-1e-3, L + 1e-3, float("nan")])
def test_z_out_of_range(z: float) -> None:
    with pytest.raises(PhysicsRangeError):
        axial_shape(z, L, SINE)


def test_z_roundoff_tolerated() -> None:
    assert float(axial_shape(L * (1 + 1e-14), L, SINE)) == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize(
    "call",
    [
        lambda: axial_shape(0.0, 0.0, SINE),
        lambda: axial_peaking_factor(-1.0, SINE),
        lambda: reference_volumetric_heat_rate_W_m3(-1.0, 4e-3),
        lambda: reference_volumetric_heat_rate_W_m3(1.0, 0.0),
        lambda: linear_heat_rate_avg_W_m(-1.0, 4e-3),
        lambda: linear_heat_rate_avg_W_m(1.0, -4e-3),
        lambda: total_power_W(-1.0, L),
        lambda: total_power_W(1.0, L, g=-0.5),
    ],
)
def test_invalid_arguments(call: object) -> None:
    with pytest.raises(PhysicsRangeError):
        call()  # type: ignore[operator]
