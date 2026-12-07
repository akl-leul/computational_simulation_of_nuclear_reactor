"""Typed, validated, immutable input models (pydantic v2) and the TOML case loader.

Owner: Leul A. Kassahun. Never imports GUI or rendering libraries (ADR-0001).
"""

from radtherm.config.case import CaseMetadata, RadthermCase
from radtherm.config.geometry import Geometry
from radtherm.config.loader import (
    case_to_dict,
    list_presets,
    load_case,
    load_preset,
    parse_case,
    save_case,
)
from radtherm.config.materials import CoolantProperties, GapModel, Materials, SolidMaterial
from radtherm.config.numerics import Numerics
from radtherm.config.operating import AxialProfile, LocalLosses, OperatingConditions
from radtherm.config.scenarios import (
    InletTemperatureStep,
    MassFlowStep,
    PowerRamp,
    PowerStep,
    Scenario,
    SteadyOnly,
    Tabulated,
)

__all__ = [
    "AxialProfile",
    "CaseMetadata",
    "CoolantProperties",
    "GapModel",
    "Geometry",
    "InletTemperatureStep",
    "LocalLosses",
    "MassFlowStep",
    "Materials",
    "Numerics",
    "OperatingConditions",
    "PowerRamp",
    "PowerStep",
    "RadthermCase",
    "Scenario",
    "SolidMaterial",
    "SteadyOnly",
    "Tabulated",
    "case_to_dict",
    "list_presets",
    "load_case",
    "load_preset",
    "parse_case",
    "save_case",
]
