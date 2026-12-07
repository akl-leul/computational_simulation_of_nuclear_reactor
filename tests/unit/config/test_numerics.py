from typing import Any

import pytest

from radtherm.config import Numerics
from radtherm.utils.exceptions import ConfigError


def test_defaults_match_spec() -> None:
    n = Numerics()
    assert (n.n_radial_fuel, n.n_radial_clad, n.n_axial) == (30, 8, 50)
    assert n.picard_tolerance_K == 1e-6
    assert n.picard_max_iterations == 100
    assert n.time_step_s == 0.1
    assert n.effective_output_interval_s == 0.1


def test_output_interval() -> None:
    assert Numerics(output_interval_s=1.0).effective_output_interval_s == 1.0


@pytest.mark.parametrize(
    ("data", "needle"),
    [
        ({"n_radial_fuel": 2}, "n_radial_fuel"),
        ({"n_radial_clad": 1}, "n_radial_clad"),
        ({"n_axial": 1}, "n_axial"),
        ({"under_relaxation": 0.0}, "under_relaxation"),
        ({"under_relaxation": 1.5}, "under_relaxation"),
        ({"picard_tolerance_K": 0.0}, "picard_tolerance_K"),
        ({"end_time_s": 0.05}, "end_time_s"),
        ({"output_interval_s": 0.01}, "output_interval_s"),
        ({"n_axial": 2.5}, "n_axial"),
    ],
)
def test_invalid(data: dict[str, Any], needle: str) -> None:
    with pytest.raises(ConfigError, match=needle):
        Numerics.from_mapping(data)
