"""Secondary side: steam generators, turbine-generator, condenser, feedwater, steam dump.

**SG secondary (eq. P10), per loop:** a lumped saturated inventory (water + the metal taking
part) at T_s = T_sat(p_s):

    (M_w c_w + C_metal) dT_s/dt = Q_SG − ṁ_out h_fg − ṁ_fw c_w (T_s − T_fw)
    dM_w/dt = ṁ_fw − ṁ_out,        ṁ_out = ṁ_turbine + ṁ_dump

and p_s follows from ΔT_s through dT_sat/dp. Narrow-range level: nominal + (M_w − M_w,0)/span
+ a swell term g (f − x), where f is the steam-flow fraction and x lags f (time constant τ_sw),
so the level swells on a load increase and recovers.

**Steam flow:** ṁ_turbine = k_v v p_s (choked control valve, opening v), ṁ_dump proportional
above an opening pressure (to the condenser).

**Turbine-generator (eq. P11):** turbine input P_in = Σ ṁ_turbine (h_fg + c_w (T_s − T_fw)) (the
steam's energy above feedwater), P_e = η P_in. The load reference ramps toward the setpoint at a
limited rate; the valve moves at governor_gain × (reference − P_e/P_e,100). A turbine trip
closes the valves over the closing time; the rotor then coasts down.

**Condenser (eq. P12):** Q_rej = P_in − P_e + the dumped steam's energy (energy balance form).

**Feedwater:** per SG, auto = steam flow + PI on the level error; manual = a fixed flow.

Explicit Euler (the secondary time constants are ≫ Δt; stable for the configured values).

Owner: Imran N. Abajebal.
"""

from __future__ import annotations

from dataclasses import dataclass

from radtherm.plant.config import PlantConfig
from radtherm.plant.water import check_pressure, saturation_slope_K_Pa
from radtherm.utils.exceptions import PlantRangeError

__all__ = ["SecondaryParameters", "SgStep", "TurbineStep", "sg_step", "turbine_step"]

_SECONDS_PER_MINUTE = 60.0
_PERCENT = 100.0
VALVE_MAX = 1.0
"""Valve opening is 0 … 1 (1 = the full-power opening)."""


@dataclass(frozen=True)
class SecondaryParameters:
    """Constants of the secondary side; flows are per SG."""

    latent_heat_J_kg: float
    water_cp_J_kgK: float
    metal_J_K: float
    feedwater_K: float
    water_mass_0_kg: float
    level_nominal: float
    level_span_kg: float
    swell_gain: float
    swell_tau_s: float
    steam_flow_100_kg_s: float
    valve_coefficient_kg_s_Pa: float
    dump_opening_Pa: float
    dump_band_Pa: float
    dump_capacity_kg_s: float
    feed_gain_kg_s: float
    feed_integral_kg_s2: float
    feed_max_kg_s: float
    efficiency: float
    electric_100_W: float
    ramp_per_s: float
    governor_gain_per_s: float
    trip_closing_time_s: float
    rotor_tau_s: float

    @classmethod
    def from_config(
        cls, cfg: PlantConfig, steam_flow_100_kg_s: float, steam_pressure_100_Pa: float
    ) -> SecondaryParameters:
        """Parameters; the full-power steam flow per SG and pressure set the valve coefficient."""
        sg, tb, fw, sd = cfg.steam_generators, cfg.turbine, cfg.feedwater, cfg.steam_dump
        return cls(
            latent_heat_J_kg=sg.latent_heat_J_kg,
            water_cp_J_kgK=sg.water_specific_heat_J_kgK,
            metal_J_K=sg.metal_heat_capacity_J_K,
            feedwater_K=fw.temperature_K,
            water_mass_0_kg=sg.water_mass_kg,
            level_nominal=sg.nominal_level_fraction,
            level_span_kg=sg.level_span_kg,
            swell_gain=sg.swell_gain,
            swell_tau_s=sg.swell_time_constant_s,
            steam_flow_100_kg_s=steam_flow_100_kg_s,
            valve_coefficient_kg_s_Pa=steam_flow_100_kg_s / steam_pressure_100_Pa,
            dump_opening_Pa=sd.opening_pressure_Pa,
            dump_band_Pa=sd.proportional_band_Pa,
            dump_capacity_kg_s=sd.capacity_fraction * steam_flow_100_kg_s,
            feed_gain_kg_s=fw.level_gain_kg_s,
            feed_integral_kg_s2=fw.level_integral_kg_s2,
            feed_max_kg_s=fw.max_flow_fraction * steam_flow_100_kg_s,
            efficiency=tb.efficiency,
            electric_100_W=tb.efficiency * cfg.core.thermal_power_W,
            ramp_per_s=tb.load_ramp_per_min / _PERCENT / _SECONDS_PER_MINUTE,
            governor_gain_per_s=tb.governor_gain_per_s,
            trip_closing_time_s=tb.trip_closing_time_s,
            rotor_tau_s=tb.rotor_coastdown_time_constant_s,
        )

    def steam_enthalpy_above_feed_J_kg(self, steam_K: float) -> float:
        """h_fg + c_w (T_s − T_fw): energy one kg of steam carries above the feedwater."""
        return self.latent_heat_J_kg + self.water_cp_J_kgK * (steam_K - self.feedwater_K)

    def dump_flow_kg_s(self, pressure_Pa: float) -> float:
        """Proportional steam dump above the opening pressure."""
        frac = (pressure_Pa - self.dump_opening_Pa) / self.dump_band_Pa
        return self.dump_capacity_kg_s * min(max(frac, 0.0), 1.0)

    def level(self, water_kg: float, swell: float) -> float:
        """Narrow-range level fraction."""
        return self.level_nominal + (water_kg - self.water_mass_0_kg) / self.level_span_kg + swell


@dataclass(frozen=True)
class SgStep:
    """One SG after a step."""

    pressure_Pa: float
    water_kg: float
    swell_lag: float
    level: float
    turbine_flow_kg_s: float
    dump_flow_kg_s: float
    feed_flow_kg_s: float
    feed_integral_kg_s: float


def sg_step(
    p: SecondaryParameters,
    heat_W: float,
    pressure_Pa: float,
    steam_K: float,
    water_kg: float,
    swell_lag: float,
    feed_integral_kg_s: float,
    feed_auto: bool,
    feed_manual_kg_s: float,
    valve: float,
    dt_s: float,
) -> SgStep:
    """Advance one SG (explicit Euler; flows from the start-of-step pressure).

    ``steam_K`` is T_sat at ``pressure_Pa`` (computed once by the caller).

    Raises:
        PlantRangeError: If the SG boils dry or its pressure leaves the saturation line.
    """
    t_s = steam_K
    m_turb = p.valve_coefficient_kg_s_Pa * valve * pressure_Pa
    m_dump = p.dump_flow_kg_s(pressure_Pa)
    m_out = m_turb + m_dump
    frac = m_out / p.steam_flow_100_kg_s
    lag = swell_lag + dt_s * (frac - swell_lag) / p.swell_tau_s
    level = p.level(water_kg, p.swell_gain * (frac - lag))
    integral = feed_integral_kg_s
    if feed_auto:
        error = p.level_nominal - level
        integral += dt_s * p.feed_integral_kg_s2 * error
        m_fw = m_out + p.feed_gain_kg_s * error + integral
    else:
        m_fw = feed_manual_kg_s
    m_fw = min(max(m_fw, 0.0), p.feed_max_kg_s)
    capacity = water_kg * p.water_cp_J_kgK + p.metal_J_K
    d_t = (
        dt_s
        * (heat_W - m_out * p.latent_heat_J_kg - m_fw * p.water_cp_J_kgK * (t_s - p.feedwater_K))
        / capacity
    )
    water = water_kg + dt_s * (m_fw - m_out)
    if water <= 0.0:
        raise PlantRangeError("a steam generator boiled dry: outside the plant model")
    p_new = check_pressure(pressure_Pa + d_t / saturation_slope_K_Pa(pressure_Pa))
    return SgStep(p_new, water, lag, level, m_turb, m_dump, m_fw, integral)


@dataclass(frozen=True)
class TurbineStep:
    """Turbine-generator and condenser after a step."""

    valve: float
    load_reference: float
    turbine_input_W: float
    electric_W: float
    condenser_W: float
    speed: float


def turbine_step(
    p: SecondaryParameters,
    valve: float,
    load_reference: float,
    load_setpoint: float,
    speed: float,
    tripped: bool,
    turbine_flows_kg_s: tuple[float, ...],
    dump_flows_kg_s: tuple[float, ...],
    steam_K: tuple[float, ...],
    dt_s: float,
) -> TurbineStep:
    """Governor, generator and condenser for one step (flows from :func:`sg_step`)."""
    h = [p.steam_enthalpy_above_feed_J_kg(t) for t in steam_K]
    p_in = sum(m * hk for m, hk in zip(turbine_flows_kg_s, h, strict=True))
    q_dump = sum(m * hk for m, hk in zip(dump_flows_kg_s, h, strict=True))
    step = p.ramp_per_s * dt_s
    ref = load_reference + min(max(load_setpoint - load_reference, -step), step)
    if tripped:
        electric = 0.0
        valve = max(valve - dt_s / p.trip_closing_time_s, 0.0)
        speed = speed / (1.0 + dt_s / p.rotor_tau_s)
    else:
        electric = p.efficiency * p_in
        error = ref - electric / p.electric_100_W
        valve = min(max(valve + dt_s * p.governor_gain_per_s * error, 0.0), VALVE_MAX)
    return TurbineStep(valve, ref, p_in, electric, p_in - electric + q_dump, speed)
