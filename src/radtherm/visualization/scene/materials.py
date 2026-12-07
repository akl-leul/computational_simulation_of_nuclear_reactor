"""PBR material presets for the 3D scene (master prompt §4B.1).

A :class:`MaterialLook` holds both a physically based description (metallic, roughness) and a
classic Phong fallback (specular, specular power) for the LOW quality level, which renders
without PBR.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = [
    "HELIUM_GAP",
    "LOOKS",
    "STEEL",
    "UO2",
    "WATER",
    "ZIRCALOY",
    "MaterialLook",
    "mesh_kwargs",
]


@dataclass(frozen=True)
class MaterialLook:
    """Appearance of one material.

    Attributes:
        name: Identifier.
        color: Base colour (hex).
        metallic: PBR metalness in [0, 1].
        roughness: PBR roughness in [0, 1].
        opacity: Opacity in (0, 1].
        specular: Phong specular weight (non-PBR fallback).
        specular_power: Phong specular exponent (non-PBR fallback).
    """

    name: str
    color: str
    metallic: float
    roughness: float
    opacity: float = 1.0
    specular: float = 0.3
    specular_power: float = 20.0

    def __post_init__(self) -> None:
        for field, value in (
            ("metallic", self.metallic),
            ("roughness", self.roughness),
            ("specular", self.specular),
        ):
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{field} must be in [0, 1], got {value}")
        if not 0.0 < self.opacity <= 1.0:
            raise ValueError(f"opacity must be in (0, 1], got {self.opacity}")


ZIRCALOY = MaterialLook(
    "zircaloy", "#B8BCC2", metallic=0.9, roughness=0.35, specular=0.8, specular_power=40.0
)
"""Brushed zirconium-alloy cladding."""
UO2 = MaterialLook("uo2", "#3B3632", metallic=0.0, roughness=0.7, specular=0.15, specular_power=8.0)
"""Dark sintered ceramic fuel."""
WATER = MaterialLook(
    "water",
    "#7FB8E6",
    metallic=0.0,
    roughness=0.05,
    opacity=0.25,
    specular=0.9,
    specular_power=60.0,
)
"""Translucent light-blue coolant."""
HELIUM_GAP = MaterialLook(
    "helium_gap", "#E8F4FF", metallic=0.0, roughness=0.2, opacity=0.08, specular=0.1
)
"""The fill-gas gap: almost invisible."""
STEEL = MaterialLook(
    "steel", "#9A9EA3", metallic=0.8, roughness=0.45, specular=0.6, specular_power=30.0
)
"""Assembly hardware (nozzles, spacer grids; visual only)."""

LOOKS: dict[str, MaterialLook] = {
    look.name: look for look in (ZIRCALOY, UO2, WATER, HELIUM_GAP, STEEL)
}


def mesh_kwargs(look: MaterialLook, *, pbr: bool) -> dict[str, Any]:
    """Keyword arguments for :meth:`pyvista.Plotter.add_mesh` (PBR or Phong fallback)."""
    kwargs: dict[str, Any] = {
        "color": look.color,
        "opacity": look.opacity,
        "smooth_shading": True,
    }
    if pbr:
        kwargs.update(pbr=True, metallic=look.metallic, roughness=look.roughness)
    else:
        kwargs.update(specular=look.specular, specular_power=look.specular_power)
    return kwargs
