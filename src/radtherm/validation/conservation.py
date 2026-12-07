"""Energy-balance and conservation checks (V4, V5).

Owner: Mulisa T. Chali.

Steady global balance (eq. 12): Q_gen = ṁ c_p (T_out − T_in). These helpers recompute both sides
independently of the solver's own summary, from the case inputs and the result fields.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from radtherm.domain._arrays import FloatArray
from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.physics.heat_generation import power_factor, total_power_W
from radtherm.solver.spatial_grid import make_radial_grid

__all__ = [
    "ZERO_POWER_ABS_TOL_W",
    "SteadyEnergyBalance",
    "steady_energy_balance",
    "transient_energy_balance",
]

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


def transient_energy_balance(result: TransientResult) -> FloatArray:
    """Per-step energy-balance error recomputed from snapshots stored at every step (V5).

    For each step k ≥ 1 (constant coolant properties from the case):

        Q_gen(t_k) = ṁ_k c_p (T_out,k − T_in,k) + dU/dt,
        dU/dt = Σ_cells Δz [Σ_nodes ρ c_p V (T_k − T_{k−1}) + ρ A c_p (T_b,k − T_b,k−1)] / Δt

    Returns:
        Relative errors |Q_gen − convected − dU/dt| / Q_gen per step, shape (N_t − 1,).

    Raises:
        ValueError: If snapshots were not stored at every step or the case does not use
            constant coolant properties.
    """
    if result.n_times != result.n_steps + 1:
        raise ValueError("snapshots must be stored at every step (output_interval_s = Δt)")
    if result.case.materials.coolant.model != "constant":
        raise ValueError("the independent check assumes constant coolant properties")
    case = result.case
    mat, geo, cool = case.materials, case.geometry, case.materials.coolant
    grid = make_radial_grid(
        geo.fuel_radius_m,
        geo.clad_inner_radius_m,
        geo.clad_outer_radius_m,
        result.mesh.n_fuel,
        result.mesh.n_clad,
    )
    c_fuel = mat.fuel.density_kg_m3 * mat.fuel.specific_heat_J_kgK * grid.fuel_volumes_m2
    c_clad = mat.cladding.density_kg_m3 * mat.cladding.specific_heat_J_kgK * grid.clad_volumes_m2
    c_cool = cool.density_kg_m3 * geo.flow_area_m2 * cool.specific_heat_J_kgK
    dz = np.diff(result.mesh.z_faces_m)
    q0 = case.operating.linear_heat_rate_avg_W_m * geo.heated_length_m
    errors = np.empty(result.n_times - 1)
    for k in range(1, result.n_times):
        dt = float(result.times_s[k] - result.times_s[k - 1])
        stored = (
            float(
                np.sum(dz * ((result.T_fuel_K[k] - result.T_fuel_K[k - 1]) @ c_fuel))
                + np.sum(dz * ((result.T_clad_K[k] - result.T_clad_K[k - 1]) @ c_clad))
                + np.sum(dz * c_cool * (result.T_bulk_K[k] - result.T_bulk_K[k - 1]))
            )
            / dt
        )
        convected = (
            result.mass_flow_kg_s[k]
            * cool.specific_heat_J_kgK
            * (result.T_bulk_K[k, -1] - result.inlet_temperature_K[k])
        )
        generated = q0 * power_factor(float(result.times_s[k]), case.scenario)
        balance = SteadyEnergyBalance(generated, convected + stored, 0.0)
        errors[k - 1] = balance.relative_error
    return errors
