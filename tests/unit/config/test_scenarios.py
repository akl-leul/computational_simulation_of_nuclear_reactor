from typing import Any

import pytest
from pydantic import TypeAdapter

from radtherm.config import (
    InletTemperatureStep,
    MassFlowStep,
    PowerRamp,
    PowerStep,
    Scenario,
    SteadyOnly,
)
from radtherm.utils.exceptions import ConfigError

ADAPTER: TypeAdapter[Scenario] = TypeAdapter(Scenario)


@pytest.mark.parametrize(
    ("data", "cls"),
    [
        ({"kind": "none"}, SteadyOnly),
        ({"kind": "power_step", "time_s": 1.0, "power_factor": 1.1}, PowerStep),
        (
            {"kind": "power_ramp", "start_time_s": 1, "end_time_s": 5, "final_power_factor": 0.5},
            PowerRamp,
        ),
        ({"kind": "mass_flow_step", "time_s": 2.0, "flow_factor": 0.8}, MassFlowStep),
        (
            {"kind": "inlet_temperature_step", "time_s": 2.0, "new_inlet_temperature_K": 560.0},
            InletTemperatureStep,
        ),
    ],
)
def test_discriminated_union(data: dict[str, Any], cls: type) -> None:
    assert isinstance(ADAPTER.validate_python(data), cls)


def test_scenario_queries() -> None:
    assert SteadyOnly().event_times_s() == ()
    assert SteadyOnly().max_power_factor() == 1.0
    assert PowerStep(time_s=1.0, power_factor=0.5).max_power_factor() == 1.0
    assert PowerStep(time_s=1.0, power_factor=1.2).max_power_factor() == 1.2
    ramp = PowerRamp(start_time_s=1.0, end_time_s=3.0, final_power_factor=1.3)
    assert ramp.event_times_s() == (1.0, 3.0)
    assert ramp.max_power_factor() == 1.3
    flow = MassFlowStep(time_s=2.0, flow_factor=0.7)
    assert flow.min_flow_factor() == 0.7
    assert flow.event_times_s() == (2.0,)
    inlet = InletTemperatureStep(time_s=2.0, new_inlet_temperature_K=570.0)
    assert inlet.inlet_temperatures_K() == (570.0,)
    assert inlet.event_times_s() == (2.0,)


def test_ramp_order() -> None:
    with pytest.raises(ConfigError, match="must be after"):
        PowerRamp.from_mapping({"start_time_s": 5, "end_time_s": 5, "final_power_factor": 1})


def test_unknown_kind(ref_data: dict[str, Any]) -> None:
    from radtherm.config import parse_case

    ref_data["scenario"] = {"kind": "loca"}
    with pytest.raises(ConfigError, match="scenario"):
        parse_case(ref_data)
