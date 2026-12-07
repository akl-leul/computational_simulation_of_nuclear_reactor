"""Core types the GUI needs, re-exported so ``interface/`` never imports the core directly.

ADR-0001: the interface talks to the core only through ``services``. Annotations and
``isinstance`` checks in the GUI use these names.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from radtherm.config.case import RadthermCase
from radtherm.config.constants import MIN_MASS_FLOW_KG_S
from radtherm.domain.results import ResultSummary, SteadyResult, TransientResult
from radtherm.solver.transient import TransientProgress
from radtherm.utils.exceptions import (
    ConfigError,
    ConvergenceError,
    ExportError,
    PhysicsRangeError,
    RadthermError,
)
from radtherm.utils.units import ZERO_CELSIUS_K, kelvin_to_celsius

__all__ = [
    "MIN_MASS_FLOW_KG_S",
    "ZERO_CELSIUS_K",
    "ConfigError",
    "ConvergenceError",
    "ExportError",
    "PhysicsRangeError",
    "RadthermCase",
    "RadthermError",
    "Result",
    "ResultSummary",
    "SteadyResult",
    "TransientProgress",
    "TransientResult",
    "kelvin_to_celsius",
]

Result = SteadyResult | TransientResult
"""A steady or transient result."""
