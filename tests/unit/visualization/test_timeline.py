"""Timeline events and the flow state shown on screen."""

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.config.constants import MIN_MASS_FLOW_KG_S
from radtherm.validation.suite import with_values
from radtherm.visualization.timeline import (
    FLOWING_FRACTION,
    FlowState,
    flow_state,
    flow_states,
    timeline_events,
)

BASE = load_preset("pwr_reference")


@pytest.mark.parametrize(
    ("scenario", "times", "needle"),
    [
        ({"kind": "power_step", "time_s": 10.0, "power_factor": 1.1}, [10.0], "power step"),
        (
            {
                "kind": "power_ramp",
                "start_time_s": 10.0,
                "end_time_s": 40.0,
                "final_power_factor": 0.7,
            },
            [10.0, 40.0],
            "power ramp",
        ),
        ({"kind": "mass_flow_step", "time_s": 5.0, "flow_factor": 0.85}, [5.0], "×0.85"),
        (
            {"kind": "inlet_temperature_step", "time_s": 2.0, "new_inlet_temperature_K": 570.15},
            [2.0],
            "297.0 °C",
        ),
    ],
)
def test_timeline_events(scenario: dict[str, object], times: list[float], needle: str) -> None:
    events = timeline_events(with_values(BASE, scenario=scenario))
    assert [e.time_s for e in events] == times
    assert needle in events[0].label


def test_no_events_for_steady_case() -> None:
    assert timeline_events(BASE) == ()


def test_flow_state() -> None:
    nominal = 0.3
    assert flow_state(nominal, nominal, nominal) is FlowState.FLOWING
    assert flow_state(FLOWING_FRACTION * nominal, nominal, nominal) is FlowState.FLOWING
    assert flow_state(0.5 * nominal, nominal, nominal) is FlowState.REDUCED
    assert flow_state(0.5 * nominal, nominal, 0.6 * nominal) is FlowState.REDUCED
    assert flow_state(0.5 * nominal, nominal, 0.4 * nominal) is FlowState.STARTING
    assert flow_state(0.5 * MIN_MASS_FLOW_KG_S, nominal, nominal) is FlowState.STOPPED


def test_flow_states_series() -> None:
    m = np.array([0.3, 0.3, 0.24, 0.24, 0.27, 0.3])
    assert flow_states(m, 0.3) == [
        FlowState.FLOWING,
        FlowState.FLOWING,
        FlowState.REDUCED,
        FlowState.REDUCED,
        FlowState.STARTING,
        FlowState.FLOWING,
    ]
