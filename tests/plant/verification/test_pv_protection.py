"""PV9 — protection and control behave as specified (numerical verification, generic plant).

* trip → fission + decay power below 10 % within 5 s;
* loss of RCS flow → the low-flow trip is the first-out cause;
* load ramp → T_avg stays inside the T_avg-deviation alarm band of the program.
"""

from __future__ import annotations

import pytest

from tests.plant.scenario_cache import CFG, scenario_result, trip_time_s

pytestmark = [pytest.mark.verification, pytest.mark.slow]

POWER_AFTER_TRIP = 0.10
TRIP_WINDOW_S = 5.0


def _value_at(stem: str, key: str, t: float) -> float:
    r = scenario_result(stem)
    i = min(range(len(r.times_s)), key=lambda j: abs(r.times_s[j] - t))
    return r.trends[key][i]


@pytest.mark.parametrize("stem", ["05_single_rcp_trip", "07_turbine_trip", "06_all_rcp_trip"])
def test_pv9_power_below_10_percent_within_5_s(stem: str) -> None:
    t_trip = trip_time_s(scenario_result(stem))
    assert t_trip is not None
    assert _value_at(stem, "power_fraction", t_trip + TRIP_WINDOW_S) < POWER_AFTER_TRIP


def test_pv9_loss_of_flow_trips_on_low_flow() -> None:
    r = scenario_result("05_single_rcp_trip")
    t_trip = trip_time_s(r)
    assert t_trip is not None
    i = r.times_s.index(t_trip)
    assert r.trip_causes[i] == "low RCS flow"
    # the pump stopped at 10 s; the trip comes once the loop flow passed the setpoint (+ delay)
    assert 10.0 < t_trip < 10.0 + TRIP_WINDOW_S


def test_pv9_load_ramp_tavg_follows_program() -> None:
    band = CFG.annunciator.average_temperature_deviation_K
    for stem in ("02_load_follow", "03_power_ramp"):
        err = scenario_result(stem).trends["tavg_error_K"]
        assert max(abs(e) for e in err) < band, stem
