"""Pressurizer (eq. P9): a lumped saturated liquid + steam volume on hot leg 1.

* **Surge.** The RCS nodes have fixed volumes, so their thermal expansion is pushed into the
  pressurizer: ṁ_surge Δt = Σ_i M_i β ΔT_i (β the volumetric expansion coefficient). The
  pressurizer liquid mass gains exactly what the RCS loses, M_RCS(T) = Σ M_i [1 − β (T_i − T_i,0)]
  (mass conservation, PV10).
* **Pressure.** Liquid and steam stay in equilibrium at T = T_sat(p). Heat into the liquid
  raises T_sat and so p; the liquid's heat capacity sets the rate. A level change ΔV_l condenses
  (in-surge) or flashes (out-surge) the steam mass ρ_g ΔV_l, whose latent heat goes into (or
  comes from) the liquid:

      Δp = (Q_net Δt + h_fg ρ_g ΔV_l) / (M_l c_l · dT_sat/dp)

  with Q_net = heaters − heat loss − spray condensation (cold-leg water heated to T_sat) −
  in-surge cooling (hot-leg water heated to T_sat).

This is the plan's eq. P9, dp/dt = (∂p/∂U)(…) + (∂p/∂V)(−V̇_steam), with
∂p/∂U = 1/(M_l c_l dT_sat/dp) and ∂p/∂V_steam = −h_fg ρ_g ∂p/∂U (equilibrium two-phase
compression). The level follows the surge only (the condensed or flashed mass, ρ_g/ρ_l of the
volume, is neglected in the level). Valid while the level stays between empty and solid
(checked).

Owner: Imran N. Abajebal.
"""

from __future__ import annotations

from dataclasses import dataclass

from radtherm.plant.config import PressurizerConfig
from radtherm.plant.water import check_pressure, saturation_slope_K_Pa, t_sat_K
from radtherm.utils.exceptions import PlantRangeError

__all__ = ["MIN_VOLUME_FRACTION", "PressurizerStep", "pressurizer_step"]

MIN_VOLUME_FRACTION = 0.02
"""Liquid or steam volume below this fraction of the vessel: outside the model."""


@dataclass(frozen=True)
class PressurizerStep:
    """Result of one pressurizer step."""

    pressure_Pa: float
    liquid_mass_kg: float
    level_fraction: float
    surge_kg_s: float
    net_heat_W: float


def pressurizer_step(
    cfg: PressurizerConfig,
    pressure_Pa: float,
    liquid_mass_kg: float,
    surge_mass_kg: float,
    heater_W: float,
    spray_kg_s: float,
    hot_leg_K: float,
    cold_leg_K: float,
    coolant_cp_J_kgK: float,
    dt_s: float,
) -> PressurizerStep:
    """Advance the pressurizer by one step.

    Args:
        cfg: Pressurizer configuration.
        pressure_Pa: Pressure at the start of the step.
        liquid_mass_kg: Liquid mass at the start.
        surge_mass_kg: In-surge mass over the step (< 0 for an out-surge).
        heater_W: Heater power.
        spray_kg_s: Spray flow from the cold leg.
        hot_leg_K: Temperature of the in-surge water (hot leg of loop 1).
        cold_leg_K: Temperature of the spray water (cold leg of loop 1).
        coolant_cp_J_kgK: c_p of the RCS water (surge and spray).
        dt_s: Step (s).

    Raises:
        PlantRangeError: If the pressurizer empties or fills solid, or p leaves the model.
    """
    t_sat = t_sat_K(pressure_Pa)
    v = cfg.volume_m3
    liquid = liquid_mass_kg + surge_mass_kg
    v_l = liquid / cfg.liquid_density_kg_m3
    v_g = v - v_l
    if v_l < MIN_VOLUME_FRACTION * v:
        raise PlantRangeError("the pressurizer emptied: outside the plant model")
    if v_g < MIN_VOLUME_FRACTION * v:
        raise PlantRangeError("the pressurizer filled solid: outside the plant model")
    q_spray = spray_kg_s * coolant_cp_J_kgK * max(t_sat - cold_leg_K, 0.0)
    q_insurge = max(surge_mass_kg, 0.0) / dt_s * coolant_cp_J_kgK * max(t_sat - hot_leg_K, 0.0)
    q_net = heater_W - cfg.heat_loss_W - q_spray - q_insurge
    dv_l = surge_mass_kg / cfg.liquid_density_kg_m3
    latent = cfg.latent_heat_J_kg * cfg.steam_density_kg_m3 * dv_l
    capacity = liquid * cfg.liquid_specific_heat_J_kgK
    p_new = check_pressure(
        pressure_Pa + (q_net * dt_s + latent) / (capacity * saturation_slope_K_Pa(pressure_Pa))
    )
    return PressurizerStep(
        pressure_Pa=p_new,
        liquid_mass_kg=liquid,
        level_fraction=v_l / v,
        surge_kg_s=surge_mass_kg / dt_s,
        net_heat_W=q_net,
    )
