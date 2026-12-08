"""Top-level case model with cross-section physical consistency checks.

Owner: Leul A. Kassahun.

RADTHERM models **single-phase** coolant only. A case is therefore rejected when the inlet
temperature, or the energy-balance estimate of the outlet temperature, reaches the saturation
temperature at the system pressure (IAPWS-IF97). The outlet estimate is

    T_out,est = T_in,max + q'_avg · G_max · L / (ṁ · f_min · c_p)

using the most severe power factor G_max and flow factor f_min of the transient scenario.
"""

from __future__ import annotations

import logging
from typing import Self

from pydantic import Field, model_validator

from radtherm.config._base import FrozenModel
from radtherm.config.constants import MIN_MASS_FLOW_KG_S, SUBCOOLING_WARNING_MARGIN_K
from radtherm.config.geometry import Geometry
from radtherm.config.materials import Materials
from radtherm.config.numerics import Numerics
from radtherm.config.operating import OperatingConditions
from radtherm.config.scenarios import Scenario, SteadyOnly
from radtherm.physics.saturation import saturation_temperature_K
from radtherm.utils.units import kelvin_to_celsius

__all__ = ["CaseMetadata", "RadthermCase"]

_logger = logging.getLogger(__name__)
_PA_PER_MPA = 1.0e6


def _fmt_temp(temp_K: float) -> str:
    return f"{temp_K:.2f} K ({kelvin_to_celsius(temp_K):.2f} °C)"


class CaseMetadata(FrozenModel):
    """Descriptive information about a case."""

    name: str = Field(default="unnamed", min_length=1)
    description: str = ""


class RadthermCase(FrozenModel):
    """A complete, validated simulation case."""

    metadata: CaseMetadata = CaseMetadata()
    geometry: Geometry
    materials: Materials
    operating: OperatingConditions
    numerics: Numerics = Numerics()
    scenario: Scenario = SteadyOnly()

    @model_validator(mode="after")
    def _check_physical_consistency(self) -> Self:
        op = self.operating
        problems: list[str] = []
        t_sat = saturation_temperature_K(op.pressure_Pa)
        p_mpa = op.pressure_Pa / _PA_PER_MPA

        inlet_temps = (op.inlet_temperature_K, *self.scenario.inlet_temperatures_K())
        for label, temp in zip(
            ("operating.inlet_temperature_K", "scenario.new_inlet_temperature_K"),
            inlet_temps,
            strict=False,
        ):
            if temp >= t_sat:
                problems.append(
                    f"{label} = {_fmt_temp(temp)} must be below the saturation temperature "
                    f"{_fmt_temp(t_sat)} at {p_mpa:.4g} MPa (single-phase model)"
                )

        end_time = self.numerics.end_time_s
        for event in self.scenario.event_times_s():
            if event >= end_time:
                problems.append(
                    f"scenario event at {event} s is not before numerics.end_time_s ({end_time} s)"
                )

        min_flow = op.mass_flow_kg_s * self.scenario.min_flow_factor()
        if min_flow < MIN_MASS_FLOW_KG_S:
            problems.append(
                f"scenario reduces the mass flow to {min_flow:.4g} kg/s, below the minimum of "
                f"{MIN_MASS_FLOW_KG_S} kg/s"
            )

        length = self.geometry.heated_length_m
        for pos in op.local_losses.spacer_grid_positions_m:
            if not 0.0 <= pos <= length:
                problems.append(
                    f"spacer grid position {pos} m is outside the heated length [0, {length}] m"
                )

        if not problems:
            t_out = self.estimated_max_outlet_temperature_K()
            if t_out >= t_sat:
                problems.append(
                    f"estimated outlet temperature {_fmt_temp(t_out)} reaches the saturation "
                    f"temperature {_fmt_temp(t_sat)} at {p_mpa:.4g} MPa: boiling is outside the "
                    f"single-phase model (reduce power or increase mass flow)"
                )
            elif t_sat - t_out < SUBCOOLING_WARNING_MARGIN_K:
                _logger.warning(
                    "Estimated outlet temperature %s is only %.2f K below saturation (%s).",
                    _fmt_temp(t_out),
                    t_sat - t_out,
                    _fmt_temp(t_sat),
                )

        if problems:
            raise ValueError("\n".join(problems))
        return self

    def saturation_temperature_K(self) -> float:
        """Saturation temperature at the system pressure (K)."""
        return saturation_temperature_K(self.operating.pressure_Pa)

    def estimated_max_outlet_temperature_K(self) -> float:
        """Energy-balance outlet temperature for the most severe scenario state (K).

        This is a validation estimate only (constant c_p), not a solver result.
        """
        op = self.operating
        points = self.scenario.operating_points()
        if points is not None:
            cp = self.materials.coolant.specific_heat_J_kgK
            q_W = op.linear_heat_rate_avg_W_m * self.geometry.heated_length_m
            return max(
                (op.inlet_temperature_K if t_in is None else t_in)
                + q_W * power / (op.mass_flow_kg_s * flow * cp)
                for power, flow, t_in in points
            )
        power_W = (
            op.linear_heat_rate_avg_W_m
            * self.scenario.max_power_factor()
            * self.geometry.heated_length_m
        )
        flow = op.mass_flow_kg_s * self.scenario.min_flow_factor()
        t_in = max((op.inlet_temperature_K, *self.scenario.inlet_temperatures_K()))
        return t_in + power_W / (flow * self.materials.coolant.specific_heat_J_kgK)
