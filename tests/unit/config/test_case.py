import logging
from collections.abc import Callable
from typing import Any

import pytest

from radtherm.config import RadthermCase, parse_case
from radtherm.utils.exceptions import ConfigError

Mutate = Callable[..., dict[str, Any]]
T_SAT_15_5_MPA = 617.941552


def test_reference_case(ref_data: dict[str, Any]) -> None:
    case = parse_case(ref_data)
    assert case.saturation_temperature_K() == pytest.approx(T_SAT_15_5_MPA, abs=1e-5)
    # T_out = T_in + q' L / (m cp) = 565.15 + 17800*3.66/(0.30*5500)
    assert case.estimated_max_outlet_temperature_K() == pytest.approx(
        565.15 + 17800.0 * 3.66 / (0.30 * 5500.0), rel=1e-12
    )


def test_inlet_at_saturation_rejected(mutate: Mutate) -> None:
    with pytest.raises(ConfigError, match="saturation"):
        parse_case(mutate(**{"operating.inlet_temperature_K": 620.0}))


def test_outlet_estimate_reaching_saturation_rejected(mutate: Mutate) -> None:
    with pytest.raises(ConfigError, match="estimated outlet temperature"):
        parse_case(mutate(**{"operating.mass_flow_kg_s": 0.15}))


def test_small_margin_warns(mutate: Mutate, caplog: pytest.LogCaptureFixture) -> None:
    # T_out = 565.15 + 65148/(0.228*5500) = 617.10 K, 0.84 K below T_sat
    with caplog.at_level(logging.WARNING, logger="radtherm.config.case"):
        parse_case(mutate(**{"operating.mass_flow_kg_s": 0.228}))
    assert "below saturation" in caplog.text


def test_power_step_uses_max_power(mutate: Mutate) -> None:
    data = mutate(scenario={"kind": "power_step", "time_s": 10.0, "power_factor": 1.5})
    with pytest.raises(ConfigError, match="estimated outlet temperature"):
        parse_case(data)


def test_flow_step_below_minimum(mutate: Mutate) -> None:
    data = mutate(
        **{"operating.linear_heat_rate_avg_W_m": 0.0},
        scenario={"kind": "mass_flow_step", "time_s": 10.0, "flow_factor": 0.01},
    )
    with pytest.raises(ConfigError, match="reduces the mass flow"):
        parse_case(data)


def test_inlet_step_above_saturation(mutate: Mutate) -> None:
    data = mutate(
        scenario={"kind": "inlet_temperature_step", "time_s": 1.0, "new_inlet_temperature_K": 630}
    )
    with pytest.raises(ConfigError, match="scenario.new_inlet_temperature_K"):
        parse_case(data)


def test_event_after_end_time(mutate: Mutate) -> None:
    data = mutate(scenario={"kind": "power_step", "time_s": 200.0, "power_factor": 1.05})
    with pytest.raises(ConfigError, match="not before numerics.end_time_s"):
        parse_case(data)


def test_spacer_grid_outside_length(mutate: Mutate) -> None:
    data = mutate(
        **{
            "operating.local_losses.spacer_grid_count": 2,
            "operating.local_losses.spacer_grid_positions_m": [1.0, 4.0],
        }
    )
    with pytest.raises(ConfigError, match="outside the heated length"):
        parse_case(data)


def test_all_problems_in_one_error(mutate: Mutate) -> None:
    data = mutate(
        **{"operating.inlet_temperature_K": 630.0},
        scenario={"kind": "power_step", "time_s": 500.0, "power_factor": 1.05},
    )
    with pytest.raises(ConfigError) as info:
        parse_case(data)
    assert len(info.value.problems) == 2
    assert "inlet_temperature_K" in str(info.value)
    assert "end_time_s" in str(info.value)


def test_field_errors_from_several_sections(mutate: Mutate) -> None:
    data = mutate(
        **{"geometry.fuel_radius_m": -1.0, "operating.mass_flow_kg_s": 0.0, "numerics.n_axial": 1}
    )
    with pytest.raises(ConfigError) as info:
        parse_case(data, source="test.toml")
    text = str(info.value)
    assert "test.toml" in text
    for needle in ("geometry.fuel_radius_m = -1.0", "natural circulation", "numerics.n_axial"):
        assert needle in text


def test_missing_section(ref_data: dict[str, Any]) -> None:
    del ref_data["geometry"]
    with pytest.raises(ConfigError, match="geometry"):
        parse_case(ref_data)


def test_replace_revalidates(ref_data: dict[str, Any]) -> None:
    case = parse_case(ref_data)
    renamed = case.replace(metadata={"name": "copy"})
    assert renamed.metadata.name == "copy"
    assert renamed.geometry == case.geometry
    with pytest.raises(ConfigError):
        case.replace(metadata={"name": ""})


def test_defaults_for_optional_sections(ref_data: dict[str, Any]) -> None:
    for key in ("metadata", "numerics", "scenario"):
        del ref_data[key]
    case = RadthermCase.from_mapping(ref_data)
    assert case.metadata.name == "unnamed"
    assert case.scenario.kind == "none"
    assert case.numerics.n_axial == 50
