import math
from typing import Any

import pytest

from radtherm.config import Geometry
from radtherm.utils.exceptions import ConfigError

REL = 1e-9
# Hand-calculated values for the reference geometry (phase-01 plan §5).
A_REF = 8.787781575e-05
PW_REF = 2.984513021e-02
DH_REF = 1.177784317e-02


def _geom(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "fuel_radius_m": 4.096e-3,
        "clad_inner_radius_m": 4.180e-3,
        "clad_outer_radius_m": 4.750e-3,
        "rod_pitch_m": 12.6e-3,
        "heated_length_m": 3.66,
        "wall_roughness_m": 1.5e-6,
    }
    base.update(overrides)
    return base


def test_derived_reference() -> None:
    g = Geometry.from_mapping(_geom())
    assert g.flow_area_m2 == pytest.approx(A_REF, rel=REL)
    assert g.wetted_perimeter_m == pytest.approx(PW_REF, rel=REL)
    assert g.hydraulic_diameter_m == pytest.approx(DH_REF, rel=REL)
    assert g.gap_thickness_m == pytest.approx(8.4e-5, rel=REL)
    assert g.clad_thickness_m == pytest.approx(5.7e-4, rel=REL)
    assert g.relative_roughness == pytest.approx(1.5e-6 / DH_REF, rel=REL)


def test_derived_simple_square() -> None:
    g = Geometry.from_mapping(
        _geom(
            fuel_radius_m=0.3,
            clad_inner_radius_m=0.4,
            clad_outer_radius_m=0.5,
            rod_pitch_m=2.0,
            wall_roughness_m=0.0,
        )
    )
    area = 4.0 - math.pi / 4.0
    assert g.flow_area_m2 == pytest.approx(area, rel=1e-12)
    assert g.wetted_perimeter_m == pytest.approx(math.pi, rel=1e-12)
    assert g.hydraulic_diameter_m == pytest.approx(4.0 * area / math.pi, rel=1e-12)


def test_computed_fields_in_dump() -> None:
    dumped = Geometry.from_mapping(_geom()).model_dump()
    assert dumped["hydraulic_diameter_m"] == pytest.approx(DH_REF, rel=REL)


@pytest.mark.parametrize(
    ("overrides", "needle"),
    [
        ({"fuel_radius_m": -1e-3}, "fuel_radius_m"),
        ({"heated_length_m": 0.0}, "heated_length_m"),
        ({"wall_roughness_m": -1e-6}, "wall_roughness_m"),
        ({"clad_inner_radius_m": 4.0e-3}, "clad_inner_radius_m"),
        ({"clad_inner_radius_m": 4.096e-3}, "clad_inner_radius_m"),
        ({"clad_outer_radius_m": 4.1e-3}, "clad_outer_radius_m"),
        ({"rod_pitch_m": 9.5e-3}, "rod_pitch_m"),
        ({"wall_roughness_m": 1e-3}, "Colebrook"),
        ({"unknown_key_m": 1.0}, "unknown_key_m"),
    ],
)
def test_rejects_invalid(overrides: dict[str, Any], needle: str) -> None:
    with pytest.raises(ConfigError) as info:
        Geometry.from_mapping(_geom(**overrides))
    assert needle in str(info.value)
    assert info.value.problems


def test_multiple_problems_reported_together() -> None:
    with pytest.raises(ConfigError) as info:
        Geometry.from_mapping(_geom(clad_inner_radius_m=4.0e-3, rod_pitch_m=9.0e-3))
    text = str(info.value)
    assert "clad_inner_radius_m" in text
    assert "rod_pitch_m" in text
