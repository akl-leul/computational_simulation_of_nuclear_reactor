"""Shared helpers for coupled steady-state tests."""

from typing import Any

import numpy as np
from numpy.typing import ArrayLike

from radtherm.config import RadthermCase, load_preset
from radtherm.config.loader import parse_case
from radtherm.physics.properties import CoolantState

T_REF = 580.0


def modified(case: RadthermCase | None = None, **changes: Any) -> RadthermCase:
    """Copy of a case (default: pwr_reference) with dotted-path overrides, re-validated."""
    base = case if case is not None else load_preset("pwr_reference")
    data = base.model_dump(mode="json", round_trip=True, exclude_none=True)
    for dotted, value in changes.items():
        *parents, leaf = dotted.split(".")
        node = data
        for key in parents:
            node = node.setdefault(key, {})
        node[leaf] = value
    return parse_case(data)


class LinearProvider:
    """Test provider with properties linear in T (a genuine Picard nonlinearity)."""

    name = "linear-test"

    def __init__(self, scale_k: float = 1.0, cp_scale: float = 1.0) -> None:
        self.scale_k = scale_k
        self.cp_scale = cp_scale

    def coolant(self, temperature_K: ArrayLike, pressure_Pa: ArrayLike) -> CoolantState:
        t = np.atleast_1d(np.asarray(temperature_K, dtype=np.float64)) - T_REF
        return CoolantState(
            density_kg_m3=726.0 - 1.5 * t,
            specific_heat_J_kgK=self.cp_scale * (5500.0 + 20.0 * t),
            conductivity_W_mK=self.scale_k * (0.56 - 1.0e-3 * t),
            viscosity_Pa_s=9.0e-5 - 3.0e-7 * t,
        )
