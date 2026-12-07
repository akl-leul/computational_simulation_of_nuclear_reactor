import pytest
from hypothesis import given
from hypothesis import strategies as st

from radtherm.physics.saturation import (
    CRITICAL_PRESSURE_PA,
    TRIPLE_POINT_PRESSURE_PA,
    saturation_temperature_K,
)
from radtherm.utils.exceptions import PhysicsRangeError

# IAPWS-IF97 Table 35 check values.
IF97_CHECKS = [(0.1e6, 372.755919), (1.0e6, 453.035632), (10.0e6, 584.149488)]


@pytest.mark.parametrize(("pressure", "expected"), IF97_CHECKS)
def test_if97_check_values(pressure: float, expected: float) -> None:
    assert abs(saturation_temperature_K(pressure) - expected) < 1e-6


def test_reference_pressure() -> None:
    assert saturation_temperature_K(15.5e6) == pytest.approx(617.94, abs=0.01)


@pytest.mark.parametrize("pressure", [TRIPLE_POINT_PRESSURE_PA, CRITICAL_PRESSURE_PA])
def test_range_limits_accepted(pressure: float) -> None:
    assert 273.0 < saturation_temperature_K(pressure) < 648.0


@pytest.mark.parametrize("pressure", [0.0, 600.0, 22.1e6, -1.0])
def test_out_of_range(pressure: float) -> None:
    with pytest.raises(PhysicsRangeError):
        saturation_temperature_K(pressure)


@given(
    st.floats(TRIPLE_POINT_PRESSURE_PA, CRITICAL_PRESSURE_PA),
    st.floats(TRIPLE_POINT_PRESSURE_PA, CRITICAL_PRESSURE_PA),
)
def test_monotonic(p1: float, p2: float) -> None:
    lo, hi = sorted((p1, p2))
    assert saturation_temperature_K(lo) <= saturation_temperature_K(hi)
