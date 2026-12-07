"""Operating conditions: pressure, inlet state, flow, power and loss coefficients (SI units).

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import itertools
from typing import Literal, Self

from pydantic import Field, computed_field, field_validator, model_validator

from radtherm.config._base import FrozenModel
from radtherm.config.constants import (
    CRITICAL_PRESSURE_PA,
    MIN_MASS_FLOW_KG_S,
    MIN_PRESSURE_PA,
    WATER_TRIPLE_POINT_K,
)

__all__ = ["AxialProfile", "LocalLosses", "OperatingConditions"]


class AxialProfile(FrozenModel):
    """Axial power shape F(z) selection (equation 2; implemented in Phase 02).

    Attributes:
        shape: ``"sine"`` (default), ``"uniform"`` or ``"chopped_cosine"``.
        extrapolation_length_m: Extrapolation length beyond each end of the heated length (m);
            required for, and only allowed with, ``"chopped_cosine"``.
    """

    shape: Literal["sine", "uniform", "chopped_cosine"] = "sine"
    extrapolation_length_m: float | None = Field(default=None, ge=0.0)

    @model_validator(mode="after")
    def _check_extrapolation(self) -> Self:
        if self.shape == "chopped_cosine" and self.extrapolation_length_m is None:
            raise ValueError("extrapolation_length_m is required for shape 'chopped_cosine'")
        if self.shape != "chopped_cosine" and self.extrapolation_length_m is not None:
            raise ValueError(
                f"extrapolation_length_m only applies to shape 'chopped_cosine' "
                f"(shape is '{self.shape}')"
            )
        return self


class LocalLosses(FrozenModel):
    """Local (form) loss coefficients K, applied as ΔP = K ρu²/2 (equation 11).

    Attributes:
        inlet_loss_coefficient: K at the channel inlet (-).
        outlet_loss_coefficient: K at the channel outlet (-).
        spacer_grid_loss_coefficient: K per spacer grid (-).
        spacer_grid_count: Number of spacer grids.
        spacer_grid_positions_m: Optional axial grid positions (m), ascending; if given, their
            number must equal ``spacer_grid_count``.
    """

    inlet_loss_coefficient: float = Field(default=0.5, ge=0.0)
    outlet_loss_coefficient: float = Field(default=1.0, ge=0.0)
    spacer_grid_loss_coefficient: float = Field(default=0.0, ge=0.0)
    spacer_grid_count: int = Field(default=0, ge=0)
    spacer_grid_positions_m: tuple[float, ...] = ()

    @model_validator(mode="after")
    def _check_positions(self) -> Self:
        positions = self.spacer_grid_positions_m
        if positions and len(positions) != self.spacer_grid_count:
            raise ValueError(
                f"spacer_grid_positions_m has {len(positions)} entries but spacer_grid_count "
                f"is {self.spacer_grid_count}"
            )
        if any(b <= a for a, b in itertools.pairwise(positions)):
            raise ValueError("spacer_grid_positions_m must be strictly ascending")
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_loss_coefficient(self) -> float:
        """Sum of all local loss coefficients ΣK (-)."""
        return (
            self.inlet_loss_coefficient
            + self.outlet_loss_coefficient
            + self.spacer_grid_count * self.spacer_grid_loss_coefficient
        )


class OperatingConditions(FrozenModel):
    """Steady operating point of the channel.

    Attributes:
        pressure_Pa: System pressure (Pa), in [0.1 MPa, 22.064 MPa).
        inlet_temperature_K: Coolant inlet temperature (K); must be below T_sat(P) (case check).
        mass_flow_kg_s: Subchannel mass flow ṁ (kg/s); ≥ MIN_MASS_FLOW_KG_S.
        linear_heat_rate_avg_W_m: Axially averaged linear heat rate q'_avg (W/m); 0 allowed.
        axial_profile: Axial power shape selection.
        local_losses: Local loss coefficients.
    """

    pressure_Pa: float = Field(ge=MIN_PRESSURE_PA, lt=CRITICAL_PRESSURE_PA)
    inlet_temperature_K: float = Field(gt=WATER_TRIPLE_POINT_K)
    mass_flow_kg_s: float
    linear_heat_rate_avg_W_m: float = Field(ge=0.0)
    axial_profile: AxialProfile = AxialProfile()
    local_losses: LocalLosses = LocalLosses()

    @field_validator("mass_flow_kg_s")
    @classmethod
    def _check_mass_flow(cls, value: float) -> float:
        if value <= 0.0:
            raise ValueError(
                f"mass flow must be positive (got {value} kg/s): zero or reversed flow "
                f"(natural circulation) is outside the RADTHERM model"
            )
        if value < MIN_MASS_FLOW_KG_S:
            raise ValueError(
                f"mass flow {value} kg/s is below the minimum of {MIN_MASS_FLOW_KG_S} kg/s"
            )
        return value
