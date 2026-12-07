from typing import Any

import pytest
from pydantic import ValidationError

from radtherm.config import parse_case


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("geometry", "fuel_radius_m"), 1.0),
        (("operating", "mass_flow_kg_s"), 1.0),
        (("materials", "fuel", "conductivity_W_mK"), 1.0),
        (("numerics", "n_axial"), 10),
        (("metadata", "name"), "x"),
    ],
)
def test_assignment_rejected(ref_data: dict[str, Any], path: tuple[str, ...], value: Any) -> None:
    obj: Any = parse_case(ref_data)
    for key in path[:-1]:
        obj = getattr(obj, key)
    with pytest.raises(ValidationError, match="frozen"):
        setattr(obj, path[-1], value)


def test_case_is_hashable(ref_data: dict[str, Any]) -> None:
    case = parse_case(ref_data)
    assert hash(case.geometry) == hash(parse_case(ref_data).geometry)
