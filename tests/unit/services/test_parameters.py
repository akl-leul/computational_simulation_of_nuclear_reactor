"""services.parameters: field specs, display <-> SI conversion and error mapping."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from radtherm.config.loader import case_to_dict
from radtherm.services.parameters import (
    GROUPS,
    SCENARIO_KINDS,
    SPECS,
    FieldSpec,
    build_case,
    case_values,
    spec,
    spec_key,
    validate,
)
from radtherm.services.presets import PresetService
from radtherm.services.types import RadthermCase

NON_EDITABLE = (
    "metadata.",
    "operating.local_losses.spacer_grid_positions_m",
)
"""Case leaves the panel deliberately does not edit (kept from the loaded case)."""


def _leaves(data: Mapping[str, Any], prefix: str = "") -> Iterator[str]:
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, Mapping):
            yield from _leaves(value, path)
        else:
            yield path


def _case_for(kind: str, base: RadthermCase) -> RadthermCase:
    values = case_values(base) | {"scenario.kind": kind}
    case = validate(values, base).case
    assert case is not None, kind
    return case


@pytest.mark.parametrize("preset", ["pwr_reference", "low_flow", "high_power"])
def test_field_specs_round_trip(preset: str) -> None:
    """display -> SI -> display is exact for every spec, and the values rebuild the same case."""
    case = PresetService().load(preset)
    values = case_values(case)
    for s in SPECS:
        display = values[spec_key(s)]
        if display is not None:
            assert s.to_display(s.to_si(display)) == display, spec_key(s)
    assert validate(values, case).case == case


@given(st.floats(min_value=1e-6, max_value=1e6, allow_nan=False))
def test_spec_conversion_round_trip_property(value: float) -> None:
    for s in SPECS:
        if s.kind != "float":
            continue
        assert s.to_display(s.to_si(value)) == pytest.approx(value, rel=1e-12)


def test_every_editable_field_has_exactly_one_spec(reference_case: RadthermCase) -> None:
    covered: set[str] = set()
    for kind in SCENARIO_KINDS:
        case = _case_for(kind, reference_case)
        active = [s.path for s in SPECS if s.scenario in (None, kind)]
        assert len(active) == len(set(active)), f"duplicate spec for {kind}"
        leaves = {p for p in _leaves(case_to_dict(case)) if not p.startswith(NON_EDITABLE)}
        missing = leaves - set(active)
        assert missing == set(), f"{kind}: no spec for {sorted(missing)}"
        covered |= leaves
    optional = {s.path for s in SPECS if s.optional}
    assert {s.path for s in SPECS} - covered <= optional


def test_spec_lookup_and_groups() -> None:
    assert spec("geometry.fuel_radius_m").unit == "mm"
    assert spec("scenario.time_s", "mass_flow_step").scenario == "mass_flow_step"
    assert {s.group for s in SPECS} == set(GROUPS)
    with pytest.raises(KeyError):
        spec("geometry.nope")


def test_celsius_and_choice_conversion() -> None:
    t_in = spec("operating.inlet_temperature_K")
    assert t_in.to_si(0.0) == pytest.approx(273.15)
    assert t_in.to_display(373.15) == pytest.approx(100.0)
    shape = spec("operating.axial_profile.shape")
    assert shape.to_si("sine") == "sine"
    assert FieldSpec("x", "x", GROUPS[0], kind="int").to_si(3.0) == 3


def _errors(base: RadthermCase, **changes: Any) -> set[str]:
    outcome = validate(case_values(base) | changes, base)
    assert not outcome.ok
    assert outcome.summary
    return {e.key for e in outcome.errors}


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        (
            {"geometry.clad_inner_radius_m": 4.0},  # r_ci <= R_f (4.096 mm)
            {"geometry.fuel_radius_m", "geometry.clad_inner_radius_m"},
        ),
        (
            {"geometry.rod_pitch_m": 9.0},  # pitch <= 2 r_co (9.5 mm)
            {"geometry.rod_pitch_m", "geometry.clad_outer_radius_m"},
        ),
        ({"operating.mass_flow_kg_s": 0.0}, {"operating.mass_flow_kg_s"}),
        ({"operating.inlet_temperature_K": 350.0}, {"operating.inlet_temperature_K"}),
    ],
    ids=["r_ci<=R_f", "pitch<=2r_co", "mdot=0", "T_in>=T_sat"],
)
def test_validate_maps_errors_to_fields(
    reference_case: RadthermCase, changes: dict[str, Any], expected: set[str]
) -> None:
    assert expected <= _errors(reference_case, **changes)


def test_validate_valid_values_give_the_preset(reference_case: RadthermCase) -> None:
    outcome = validate(case_values(reference_case), reference_case)
    assert outcome.ok
    assert outcome.errors == ()
    assert outcome.case == PresetService().load("pwr_reference")


def test_build_case_keeps_non_editable_parts(reference_case: RadthermCase) -> None:
    data = build_case(case_values(reference_case), reference_case)
    assert data["metadata"]["name"] == reference_case.metadata.name
    assert data["scenario"] == {"kind": "none"}
