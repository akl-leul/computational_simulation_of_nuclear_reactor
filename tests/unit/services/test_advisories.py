"""validate() returns input-range advisories (warnings that do not invalidate the case)."""

from __future__ import annotations

from radtherm.services.parameters import case_values, validate
from radtherm.services.types import RadthermCase


def test_validate_advisories(reference_case: RadthermCase) -> None:
    assert validate(case_values(reference_case), reference_case).advisories == ()
    near = case_values(reference_case) | {"operating.inlet_temperature_K": 305.0}
    outcome = validate(near, reference_case)
    assert outcome.ok
    assert len(outcome.advisories) == 1
    assert "below saturation" in outcome.advisories[0]


def test_invalid_case_has_errors_not_advisories(reference_case: RadthermCase) -> None:
    boiling = case_values(reference_case) | {"operating.inlet_temperature_K": 320.0}
    outcome = validate(boiling, reference_case)
    assert not outcome.ok and outcome.errors and outcome.advisories == ()
