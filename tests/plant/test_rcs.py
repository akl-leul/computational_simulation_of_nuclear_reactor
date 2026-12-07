"""RCS nodes and pumps, saturation helpers, pressurizer and secondary-side components."""

from __future__ import annotations

import dataclasses
import math

import numpy as np
import pytest

from radtherm.physics.saturation import saturation_temperature_K
from radtherm.plant.config import load_plant_config
from radtherm.plant.model import PlantModel
from radtherm.plant.pressurizer import pressurizer_step
from radtherm.plant.rcs import (
    PrimaryTemperatures,
    coastdown_flow,
    pump_flow_step,
    sg_node_coupling,
    solve_primary,
)
from radtherm.plant.secondary import sg_step, turbine_step
from radtherm.plant.water import saturation_pressure_Pa, saturation_slope_K_Pa, t_sat_K
from radtherm.utils.exceptions import PlantRangeError

CFG = load_plant_config()
MODEL = PlantModel(CFG)
P = MODEL.primary
SP = MODEL.secondary
DT = CFG.runtime.time_step_s


# ---------------------------------------------------------------- water
@pytest.mark.parametrize("p", [1.0e5, 6.9e6, 15.5e6, 20.0e6])
def test_saturation_inverse_and_slope(p: float) -> None:
    t = t_sat_K(p)
    assert t == saturation_temperature_K(p)
    assert saturation_pressure_Pa(t) == pytest.approx(p, rel=1e-10)
    h = 1.0e-3 * p
    fd = (t_sat_K(p + h) - t_sat_K(p - h)) / (2 * h)
    assert saturation_slope_K_Pa(p) == pytest.approx(fd, rel=1e-5)


def test_saturation_range_errors() -> None:
    with pytest.raises(PlantRangeError):
        t_sat_K(30.0e6)
    with pytest.raises(PlantRangeError):
        saturation_pressure_Pa(700.0)


# ---------------------------------------------------------------- SG coupling and nodes
def test_sg_node_coupling_satisfies_both_balances() -> None:
    th, tc, ts = 600.0, 565.0, 558.0
    t1, x = sg_node_coupling(th, tc, ts)
    assert th - t1 == pytest.approx(x * (t1 - ts))
    assert t1 - tc == pytest.approx(x * (tc - ts))
    with pytest.raises(PlantRangeError):
        sg_node_coupling(560.0, 565.0, 558.0)


def test_temperature_vector_round_trip() -> None:
    t = np.arange(4 + 4 * CFG.loops, dtype=np.float64) + 500.0
    assert np.array_equal(PrimaryTemperatures.from_vector(t, CFG.loops).vector(), t)


def test_primary_step_conserves_energy_exactly() -> None:
    s = MODEL.initial_state()
    temps0 = PrimaryTemperatures(
        s.fuel_K,
        s.moderator_K,
        s.rcs.upper_plenum_K,
        s.core_inlet_K,
        s.rcs.hot_leg_K,
        s.rcs.sg_inlet_K,
        s.rcs.sg_outlet_K,
        s.rcs.cold_leg_K,
    )
    flows = (4350.0, 1000.0, 4350.0, 3000.0)
    steam = (555.0, 560.0, 550.0, 558.0)
    power = 2.0e9
    new, q = solve_primary(P, temps0, power, flows, steam, DT)
    d_e = float(np.sum(P.capacities_J_K * (new.vector() - temps0.vector())))
    assert d_e / DT == pytest.approx(power - sum(q), rel=1e-9)
    with pytest.raises(PlantRangeError):
        solve_primary(P, temps0, power, (0.0, 1.0, 1.0, 1.0), steam, DT)


def test_pump_holds_nominal_flow_and_ramps_toward_it() -> None:
    wn = P.nominal_loop_flow_kg_s
    assert pump_flow_step(wn, 1.0, True, P, DT) == pytest.approx(wn, rel=1e-12)
    low = pump_flow_step(0.5 * wn, 1.0, True, P, DT)
    assert 0.5 * wn < low < wn
    assert pump_flow_step(wn, 1.0, False, P, DT) < wn
    assert pump_flow_step(0.0, 0.0, False, P, DT) == P.natural_circulation_kg_s


def test_coastdown_reference_function() -> None:
    assert coastdown_flow(0.0, 100.0, 10.0) == 100.0
    np.testing.assert_allclose(coastdown_flow(np.array([10.0, 30.0]), 100.0, 10.0), [50.0, 25.0])


# ---------------------------------------------------------------- pressurizer
PZ = CFG.pressurizer
M_L = PZ.initial_level_fraction * PZ.volume_m3 * PZ.liquid_density_kg_m3


def _pz(**kw: float):  # type: ignore[no-untyped-def]
    args = {
        "pressure_Pa": CFG.pressure_Pa,
        "liquid_mass_kg": M_L,
        "surge_mass_kg": 0.0,
        "heater_W": PZ.heat_loss_W,
        "spray_kg_s": 0.0,
        "hot_leg_K": 600.0,
        "cold_leg_K": 565.0,
    }
    args.update(kw)
    return pressurizer_step(PZ, coolant_cp_J_kgK=5500.0, dt_s=DT, **args)  # type: ignore[arg-type]


def test_pressurizer_is_steady_with_base_heaters() -> None:
    r = _pz()
    assert r.pressure_Pa == CFG.pressure_Pa and r.net_heat_W == 0.0
    assert r.level_fraction == pytest.approx(PZ.initial_level_fraction)


def test_pressurizer_heat_and_surge_effects() -> None:
    assert _pz(heater_W=PZ.max_heater_W).pressure_Pa > CFG.pressure_Pa
    assert _pz(spray_kg_s=10.0).pressure_Pa < CFG.pressure_Pa
    insurge = _pz(surge_mass_kg=50.0, hot_leg_K=t_sat_K(CFG.pressure_Pa))
    assert insurge.pressure_Pa > CFG.pressure_Pa
    assert insurge.liquid_mass_kg == M_L + 50.0 and insurge.surge_kg_s == 50.0 / DT
    cold_insurge = _pz(surge_mass_kg=50.0, hot_leg_K=560.0)
    assert cold_insurge.pressure_Pa < insurge.pressure_Pa
    assert _pz(surge_mass_kg=-50.0).pressure_Pa < CFG.pressure_Pa


def test_pressurizer_heat_matches_the_saturation_line() -> None:
    q = 1.0e6
    r = _pz(heater_W=PZ.heat_loss_W + q)
    d_t = t_sat_K(r.pressure_Pa) - t_sat_K(CFG.pressure_Pa)
    assert d_t * M_L * PZ.liquid_specific_heat_J_kgK == pytest.approx(q * DT, rel=1e-4)


def test_pressurizer_limits() -> None:
    with pytest.raises(PlantRangeError, match="solid"):
        _pz(surge_mass_kg=PZ.volume_m3 * PZ.liquid_density_kg_m3)
    with pytest.raises(PlantRangeError, match="emptied"):
        _pz(surge_mass_kg=-M_L)


# ---------------------------------------------------------------- secondary
def _sg(state_k: int = 0, **kw: object):  # type: ignore[no-untyped-def]
    s = MODEL.initial_state().secondary
    args: dict[str, object] = {
        "heat_W": CFG.core.thermal_power_W / CFG.loops,
        "pressure_Pa": s.steam_pressure_Pa[state_k],
        "steam_K": t_sat_K(s.steam_pressure_Pa[state_k]),
        "water_kg": s.water_kg[state_k],
        "swell_lag": s.swell_lag[state_k],
        "feed_integral_kg_s": 0.0,
        "feed_auto": True,
        "feed_manual_kg_s": 0.0,
        "valve": s.valve,
    }
    args.update(kw)
    return sg_step(SP, dt_s=DT, **args)  # type: ignore[arg-type]


def test_sg_full_power_is_steady() -> None:
    r = _sg()
    assert r.pressure_Pa == pytest.approx(CFG.steam_generators.full_power_steam_pressure_Pa)
    assert r.feed_flow_kg_s == pytest.approx(SP.steam_flow_100_kg_s)
    assert r.level == pytest.approx(SP.level_nominal)
    assert r.dump_flow_kg_s == 0.0


def test_sg_responds_to_heat_valve_and_feed() -> None:
    p0 = CFG.steam_generators.full_power_steam_pressure_Pa
    assert _sg(heat_W=0.0).pressure_Pa < p0
    assert _sg(valve=0.5).pressure_Pa > p0
    manual = _sg(feed_auto=False, feed_manual_kg_s=1.0e6)
    assert manual.feed_flow_kg_s == SP.feed_max_kg_s
    high = _sg(water_kg=CFG.steam_generators.water_mass_kg + 2000.0)
    assert high.feed_flow_kg_s < SP.steam_flow_100_kg_s
    with pytest.raises(PlantRangeError, match="dry"):
        _sg(water_kg=1.0, feed_auto=False)


def test_steam_dump_is_proportional() -> None:
    sd = CFG.steam_dump
    assert SP.dump_flow_kg_s(sd.opening_pressure_Pa) == 0.0
    half = SP.dump_flow_kg_s(sd.opening_pressure_Pa + 0.5 * sd.proportional_band_Pa)
    assert half == pytest.approx(0.5 * SP.dump_capacity_kg_s)
    assert SP.dump_flow_kg_s(20e6) == SP.dump_capacity_kg_s


def test_turbine_governor_trip_and_condenser() -> None:
    sec = MODEL.initial_state().secondary
    steam = (t_sat_K(sec.steam_pressure_Pa[0]),) * CFG.loops
    flows = sec.turbine_flow_kg_s
    ok = turbine_step(SP, sec.valve, 1.0, 1.0, 1.0, False, flows, (0.0,) * 4, steam, DT)
    assert ok.electric_W == pytest.approx(SP.electric_100_W)
    assert ok.valve == pytest.approx(1.0) and ok.speed == 1.0
    assert ok.condenser_W == pytest.approx(ok.turbine_input_W - ok.electric_W)
    down = turbine_step(SP, sec.valve, 1.0, 0.0, 1.0, False, flows, (0.0,) * 4, steam, DT)
    assert down.load_reference == pytest.approx(1.0 - SP.ramp_per_s * DT)
    assert down.valve < 1.0
    trip = turbine_step(SP, 1.0, 1.0, 1.0, 1.0, True, flows, (10.0,) * 4, steam, DT)
    assert trip.electric_W == 0.0
    assert trip.valve == pytest.approx(1.0 - DT / CFG.turbine.trip_closing_time_s)
    assert trip.speed == pytest.approx(
        1.0 / (1.0 + DT / CFG.turbine.rotor_coastdown_time_constant_s)
    )
    h = SP.steam_enthalpy_above_feed_J_kg(steam[0])
    assert trip.condenser_W == pytest.approx(trip.turbine_input_W + 40.0 * h)


def test_level_includes_swell() -> None:
    assert SP.level(SP.water_mass_0_kg, 0.0) == SP.level_nominal
    assert SP.level(SP.water_mass_0_kg + SP.level_span_kg, 0.1) == pytest.approx(
        SP.level_nominal + 1.1
    )
    assert math.isfinite(SP.steam_enthalpy_above_feed_J_kg(558.0))


def test_secondary_parameters_follow_config() -> None:
    assert SP.electric_100_W == pytest.approx(CFG.turbine.efficiency * CFG.core.thermal_power_W)
    assert dataclasses.is_dataclass(SP)
