"""Lumped core thermal model (eq. P5–P6): one fuel node, one moderator node.

    C_f dT_f/dt = P − (T_f − T_m)/R_fm                               (P5)
    C_m dT_m/dt = (T_f − T_m)/R_fm − W c_p (T_out − T_in),  T_m = (T_in + T_out)/2   (P6)

so W c_p (T_out − T_in) = 2 W c_p (T_m − T_in). C_f = M_f c_f and C_m = M_m c_m come from the
core geometry and densities; R_fm from the full-power temperatures. The backward-Euler step with
P, W and T_in held over the step is a 2×2 linear system, solved directly.

Valid for single-phase coolant (T_out below saturation, checked by the plant model) and W > 0.

Owner: Geleta S. Jarso.
"""

from __future__ import annotations

from dataclasses import dataclass

from radtherm.plant.config import PlantConfig
from radtherm.utils.exceptions import PlantRangeError

__all__ = ["CoreThermal", "core_outlet_K"]


@dataclass(frozen=True)
class CoreThermal:
    """Lumped parameters of the core (J/K, K/W, J/(kg K))."""

    fuel_capacity_J_K: float
    moderator_capacity_J_K: float
    resistance_K_W: float
    specific_heat_J_kgK: float

    @classmethod
    def from_config(cls, cfg: PlantConfig) -> CoreThermal:
        """Derive the parameters from the plant configuration."""
        return cls(
            fuel_capacity_J_K=cfg.fuel_heat_capacity_J_K,
            moderator_capacity_J_K=cfg.moderator_heat_capacity_J_K,
            resistance_K_W=cfg.fuel_to_moderator_resistance_K_W,
            specific_heat_J_kgK=cfg.coolant.specific_heat_J_kgK,
        )

    def step(
        self,
        fuel_K: float,
        moderator_K: float,
        power_W: float,
        flow_kg_s: float,
        inlet_K: float,
        dt_s: float,
    ) -> tuple[float, float]:
        """One backward-Euler step of P5–P6; returns (T_f⁺, T_m⁺).

        Raises:
            PlantRangeError: If the core flow is not positive.
        """
        if not flow_kg_s > 0.0:
            raise PlantRangeError("core flow must be > 0 (zero flow is outside the model)")
        cf = self.fuel_capacity_J_K / dt_s
        cm = self.moderator_capacity_J_K / dt_s
        g = 1.0 / self.resistance_K_W
        h = 2.0 * flow_kg_s * self.specific_heat_J_kgK
        # [cf + g, −g; −g, cm + g + h] [Tf; Tm] = [cf Tf0 + P; cm Tm0 + h T_in]
        a11, a12, a21, a22 = cf + g, -g, -g, cm + g + h
        b1 = cf * fuel_K + power_W
        b2 = cm * moderator_K + h * inlet_K
        det = a11 * a22 - a12 * a21
        return (b1 * a22 - a12 * b2) / det, (a11 * b2 - a21 * b1) / det


def core_outlet_K(moderator_K: float, inlet_K: float) -> float:
    """T_out = 2 T_m − T_in (from T_m = (T_in + T_out)/2)."""
    return 2.0 * moderator_K - inlet_K
