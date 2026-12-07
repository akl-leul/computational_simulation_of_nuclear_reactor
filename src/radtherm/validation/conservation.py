"""Energy-balance and conservation checks (V4; V5 in Phase 06).

Owner: Mulisa T. Chali.

Steady global balance (eq. 12): Q_gen = ṁ c_p (T_out − T_in). These helpers recompute both sides
independently of the solver's own summary, from the case inputs and the result fields.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from radtherm.domain.results import SteadyResult
from radtherm.physics.heat_generation import power_factor, total_power_W

__all__ = ["ZERO_POWER_ABS_TOL_W", "SteadyEnergyBalance", "steady_energy_balance"]

#: With zero generated power, a convected power below this (W) counts as a perfect balance.
ZERO_POWER_ABS_TOL_W = 1.0e-6


@dataclass(frozen=True)
class SteadyEnergyBalance:
    """Steady global energy balance.

    Attributes:
        generated_W: Q_gen = q'_avg L G(0) from the case inputs (W).
        convected_W: ṁ c_p (T_out − T_in) with the configured constant c_p (W).
        wall_W: Σ q'_i Δz_i, the heat the wall passed to the coolant (W).
    """

    generated_W: float
    convected_W: float
    wall_W: float

    @property
    def relative_error(self) -> float:
        """|Q_gen − ṁ c_p ΔT| / Q_gen (0 if nothing is generated or convected)."""
        diff = abs(self.generated_W - self.convected_W)
        if self.generated_W == 0.0:
            return 0.0 if diff <= ZERO_POWER_ABS_TOL_W else math.inf
        return diff / self.generated_W


def steady_energy_balance(result: SteadyResult) -> SteadyEnergyBalance:
    """Recompute the steady energy balance of a result (constant-c_p form of eq. 12)."""
    case = result.case
    op = case.operating
    q_gen = total_power_W(
        op.linear_heat_rate_avg_W_m,
        case.geometry.heated_length_m,
        power_factor(0.0, case.scenario),
    )
    cp = case.materials.coolant.specific_heat_J_kgK
    rise = float(result.T_bulk_faces_K[-1] - result.T_bulk_faces_K[0])
    wall = float(np.sum(result.linear_heat_rate_W_m * np.diff(result.mesh.z_faces_m)))
    return SteadyEnergyBalance(
        generated_W=q_gen, convected_W=op.mass_flow_kg_s * cp * rise, wall_W=wall
    )
