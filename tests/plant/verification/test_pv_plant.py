"""Plant-level numerical verification PV1, PV6, PV10 (docs/plant/PLAN.md §4.7).

Numerical verification of the model's own balances and analytic limits, not experimental
validation.
"""

from __future__ import annotations

import numpy as np
import pytest

from radtherm.plant.commands import ReactorTrip, SetPressurizerHeaters, StopRCP, TurbineTrip
from radtherm.plant.config import load_plant_config
from radtherm.plant.model import PlantModel
from radtherm.plant.rcs import coastdown_flow
from radtherm.plant.water import t_sat_K

pytestmark = pytest.mark.plantverification

CFG = load_plant_config()
MODEL = PlantModel(CFG)
DT = CFG.runtime.time_step_s
TOL = 0.005


@pytest.mark.parametrize("f", [1.0, 0.75, 0.5])
def test_pv1_steady_heat_balance(f: float) -> None:
    """Core = Σ SG = turbine input (+ dump); P_e = η × turbine input, after 60 s, < 0.5 %."""
    s = MODEL.initial_state(f)
    for _ in range(round(60.0 / DT)):
        s = MODEL.step(s, DT)
    sec = s.secondary
    core = s.thermal_power_W
    sg = sum(s.rcs.sg_heat_W)
    steam_K = [t_sat_K(p) for p in sec.steam_pressure_Pa]
    h = [MODEL.secondary.steam_enthalpy_above_feed_J_kg(t) for t in steam_K]
    dumped = sum(m * hk for m, hk in zip(sec.dump_flow_kg_s, h, strict=True))
    assert core == pytest.approx(f * CFG.core.thermal_power_W, rel=TOL)
    assert sg == pytest.approx(core, rel=TOL)
    assert sec.turbine_input_W + dumped == pytest.approx(sg, rel=TOL)
    assert sec.electric_W == pytest.approx(CFG.turbine.efficiency * sec.turbine_input_W, rel=TOL)
    assert sec.condenser_W == pytest.approx(core - sec.electric_W, rel=TOL)


def test_pv6_pump_coastdown_matches_analytic() -> None:
    """Loop 1 flow after its pump stops vs W_0/(1 + t/τ), 0–60 s, < 1 %."""
    s = MODEL.apply(MODEL.initial_state(), StopRCP(1))
    times, flows = [], []
    for i in range(1, round(60.0 / DT) + 1):
        s = MODEL.step(s, DT)
        if i % 50 == 0:
            times.append(s.time_s)
            flows.append(s.rcs.loop_flow_kg_s[0])
    ref = coastdown_flow(np.asarray(times), CFG.loop_flow_kg_s, CFG.pumps.coastdown_time_constant_s)
    assert float(np.max(np.abs(np.asarray(flows) / ref - 1.0))) < 0.01


def test_pv10_rcs_and_pressurizer_conserve_mass_and_energy() -> None:
    """Trip transient: coolant inventory constant; ΔE = ∫(P − ΣQ_SG) dt; pressurizer heat
    balance on the saturation line. Each < 0.5 %."""
    s = MODEL.apply(MODEL.initial_state(), ReactorTrip("PV10"))
    s = MODEL.apply(s, TurbineTrip("PV10"))
    m0 = MODEL.coolant_inventory_kg(s)
    e0 = MODEL.coolant_energy_J(s)
    surge = 0.0
    net = 0.0
    for _ in range(round(120.0 / DT)):
        s1 = MODEL.step(s, DT)
        net += (s1.thermal_power_W - sum(s1.rcs.sg_heat_W)) * DT
        surge += abs(s1.pressurizer.surge_kg_s) * DT
        s = s1
    assert surge > 1000.0  # the transient really moves water
    assert abs(MODEL.coolant_inventory_kg(s) - m0) < TOL * surge
    d_e = MODEL.coolant_energy_J(s) - e0
    assert abs(d_e - net) < TOL * abs(d_e)
    # pressurizer: heaters on at steady state (no surge)
    pz = CFG.pressurizer
    s = MODEL.apply(MODEL.initial_state(), SetPressurizerHeaters(pz.max_heater_W))
    stored = 0.0
    for _ in range(round(60.0 / DT)):
        s1 = MODEL.step(s, DT)
        d_t = t_sat_K(s1.pressurizer.pressure_Pa) - t_sat_K(s.pressurizer.pressure_Pa)
        stored += d_t * s.pressurizer.liquid_mass_kg * pz.liquid_specific_heat_J_kgK
        s = s1
    supplied = (pz.max_heater_W - pz.heat_loss_W) * 60.0
    assert stored == pytest.approx(supplied, rel=TOL)
