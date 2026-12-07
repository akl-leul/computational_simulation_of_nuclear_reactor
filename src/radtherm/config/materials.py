"""Material and coolant property inputs (constant, SI units).

Owner: Leul A. Kassahun (model) · values reviewed by Geleta S. Jarso (solids, gap) and
Imran N. Abajebal (coolant).
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from radtherm.config._base import FrozenModel

__all__ = ["CoolantProperties", "GapModel", "Materials", "SolidMaterial"]


class SolidMaterial(FrozenModel):
    """Constant thermophysical properties of a solid region (fuel or cladding).

    Attributes:
        conductivity_W_mK: Thermal conductivity k (W/(m·K)).
        density_kg_m3: Density ρ (kg/m³).
        specific_heat_J_kgK: Specific heat c_p (J/(kg·K)).
    """

    conductivity_W_mK: float = Field(gt=0.0)
    density_kg_m3: float = Field(gt=0.0)
    specific_heat_J_kgK: float = Field(gt=0.0)


class GapModel(FrozenModel):
    """Effective gap conductance (equation 4); the gap has no heat capacity.

    Attributes:
        conductance_W_m2K: Gap conductance h_gap (W/(m²·K)).
    """

    conductance_W_m2K: float = Field(gt=0.0)


class CoolantProperties(FrozenModel):
    """Coolant property model selection and constant property values.

    The constant values are always required: they are used by ``model = "constant"`` and as the
    fallback when CoolProp is requested but not installed.

    Attributes:
        model: ``"constant"`` (default) or ``"coolprop"`` (local T, P evaluation; Phase 04).
        density_kg_m3: ρ (kg/m³).
        specific_heat_J_kgK: c_p (J/(kg·K)).
        conductivity_W_mK: k (W/(m·K)).
        viscosity_Pa_s: Dynamic viscosity μ (Pa·s).
    """

    model: Literal["constant", "coolprop"] = "constant"
    density_kg_m3: float = Field(gt=0.0)
    specific_heat_J_kgK: float = Field(gt=0.0)
    conductivity_W_mK: float = Field(gt=0.0)
    viscosity_Pa_s: float = Field(gt=0.0)


class Materials(FrozenModel):
    """All material inputs of a case."""

    fuel: SolidMaterial
    cladding: SolidMaterial
    gap: GapModel
    coolant: CoolantProperties
