"""Fuel-rod and subchannel geometry (SI units).

Owner: Leul A. Kassahun (model) · values reviewed by Geleta S. Jarso / Imran N. Abajebal.

Subchannel of a square lattice with pitch ``p`` around one rod of outer radius ``r_co``
(master prompt §2.4)::

    A   = p² − π r_co²        flow area
    P_w = 2π r_co             wetted (and heated) perimeter
    D_h = 4 A / P_w           hydraulic diameter
"""

from __future__ import annotations

import math
from typing import Self

from pydantic import Field, computed_field, model_validator

from radtherm.config._base import FrozenModel
from radtherm.config.constants import MAX_RELATIVE_ROUGHNESS

__all__ = ["Geometry"]


class Geometry(FrozenModel):
    """Geometry of one fuel rod and its coolant subchannel.

    Attributes:
        fuel_radius_m: Fuel pellet radius R_f (m).
        clad_inner_radius_m: Cladding inner radius r_ci (m); must exceed R_f (gap > 0).
        clad_outer_radius_m: Cladding outer radius r_co (m); must exceed r_ci.
        rod_pitch_m: Square-lattice rod pitch p (m); must exceed 2 r_co.
        heated_length_m: Active (heated) length L (m).
        wall_roughness_m: Absolute cladding surface roughness ε (m).
    """

    fuel_radius_m: float = Field(gt=0.0)
    clad_inner_radius_m: float = Field(gt=0.0)
    clad_outer_radius_m: float = Field(gt=0.0)
    rod_pitch_m: float = Field(gt=0.0)
    heated_length_m: float = Field(gt=0.0)
    wall_roughness_m: float = Field(ge=0.0)

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        problems: list[str] = []
        if self.clad_inner_radius_m <= self.fuel_radius_m:
            problems.append(
                f"clad_inner_radius_m ({self.clad_inner_radius_m:.6g} m) must be greater than "
                f"fuel_radius_m ({self.fuel_radius_m:.6g} m): the gap must have positive width"
            )
        if self.clad_outer_radius_m <= self.clad_inner_radius_m:
            problems.append(
                f"clad_outer_radius_m ({self.clad_outer_radius_m:.6g} m) must be greater than "
                f"clad_inner_radius_m ({self.clad_inner_radius_m:.6g} m)"
            )
        if self.rod_pitch_m <= 2.0 * self.clad_outer_radius_m:
            problems.append(
                f"rod_pitch_m ({self.rod_pitch_m:.6g} m) must be greater than the rod diameter "
                f"2·clad_outer_radius_m ({2.0 * self.clad_outer_radius_m:.6g} m)"
            )
        elif self.relative_roughness >= MAX_RELATIVE_ROUGHNESS:
            problems.append(
                f"wall_roughness_m ({self.wall_roughness_m:.6g} m) gives ε/D_h = "
                f"{self.relative_roughness:.4g}, outside the Colebrook range "
                f"(< {MAX_RELATIVE_ROUGHNESS})"
            )
        if problems:
            raise ValueError("\n".join(problems))
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def flow_area_m2(self) -> float:
        """Subchannel flow area A = p² − π r_co² (m²)."""
        return self.rod_pitch_m**2 - math.pi * self.clad_outer_radius_m**2

    @computed_field  # type: ignore[prop-decorator]
    @property
    def wetted_perimeter_m(self) -> float:
        """Wetted perimeter P_w = 2π r_co (m)."""
        return 2.0 * math.pi * self.clad_outer_radius_m

    @computed_field  # type: ignore[prop-decorator]
    @property
    def hydraulic_diameter_m(self) -> float:
        """Hydraulic diameter D_h = 4A / P_w (m)."""
        return 4.0 * self.flow_area_m2 / self.wetted_perimeter_m

    @computed_field  # type: ignore[prop-decorator]
    @property
    def relative_roughness(self) -> float:
        """Relative roughness ε / D_h (-)."""
        return self.wall_roughness_m / self.hydraulic_diameter_m

    @computed_field  # type: ignore[prop-decorator]
    @property
    def gap_thickness_m(self) -> float:
        """Radial gap width r_ci − R_f (m)."""
        return self.clad_inner_radius_m - self.fuel_radius_m

    @computed_field  # type: ignore[prop-decorator]
    @property
    def clad_thickness_m(self) -> float:
        """Cladding wall thickness r_co − r_ci (m)."""
        return self.clad_outer_radius_m - self.clad_inner_radius_m
