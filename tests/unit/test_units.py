from hypothesis import given
from hypothesis import strategies as st

from radtherm.utils.units import ZERO_CELSIUS_K, celsius_to_kelvin, kelvin_to_celsius

TOL_K = 1e-9


def test_known_values() -> None:
    assert celsius_to_kelvin(0.0) == ZERO_CELSIUS_K
    assert abs(celsius_to_kelvin(292.0) - 565.15) < TOL_K
    assert abs(kelvin_to_celsius(373.15) - 100.0) < TOL_K


@given(st.floats(min_value=-273.15, max_value=5000.0, allow_nan=False))
def test_round_trip(temp_c: float) -> None:
    assert abs(kelvin_to_celsius(celsius_to_kelvin(temp_c)) - temp_c) < TOL_K
