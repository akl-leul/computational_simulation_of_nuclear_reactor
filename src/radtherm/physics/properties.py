"""Coolant property providers: constant values or optional CoolProp (spec §2.6).

Owner: Imran N. Abajebal.

A provider maps local coolant states (T, p) to arrays of density ρ, specific heat c_p,
conductivity k and dynamic viscosity μ (all SI). ``ConstantProperties`` (default) broadcasts the
configured constants. ``CoolPropProperties`` evaluates IAPWS water through ``CoolProp.PropsSI``
and is only available when the optional ``coolprop`` extra is installed. Validity: single-phase
subcooled liquid only (T < T_sat(p)); anything else raises ``PhysicsRangeError``.

Physics functions never log. ``make_property_provider`` is the one exception: the fallback from
CoolProp to constant properties is a run-level event and is logged once at WARNING.
"""

from __future__ import annotations

import importlib
import logging
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import ArrayLike

from radtherm.config.materials import CoolantProperties
from radtherm.domain._arrays import FloatArray, freeze_array
from radtherm.physics.saturation import saturation_temperature_K
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = [
    "ConstantProperties",
    "CoolPropProperties",
    "CoolantState",
    "PropertyProvider",
    "ProviderInfo",
    "make_property_provider",
]

_LOG = logging.getLogger(__name__)

#: CoolProp fluid name and PropsSI output keys (density, c_p, conductivity, viscosity).
COOLPROP_FLUID = "Water"
COOLPROP_KEYS = ("D", "C", "L", "V")

PropsSIFunc = Callable[[str, str, float, str, float, str], float]


@dataclass(frozen=True, eq=False)
class CoolantState:
    """Coolant properties at n axial locations (read-only arrays, SI units).

    Attributes:
        density_kg_m3: ρ (kg/m³), shape (n,).
        specific_heat_J_kgK: c_p (J/(kg·K)), shape (n,).
        conductivity_W_mK: k (W/(m·K)), shape (n,).
        viscosity_Pa_s: μ (Pa·s), shape (n,).
    """

    density_kg_m3: FloatArray
    specific_heat_J_kgK: FloatArray
    conductivity_W_mK: FloatArray
    viscosity_Pa_s: FloatArray

    def __post_init__(self) -> None:
        n = np.asarray(self.density_kg_m3).shape
        if len(n) != 1:
            raise PhysicsRangeError(f"coolant property arrays must be 1-D (got shape {n})")
        for name in (
            "density_kg_m3",
            "specific_heat_J_kgK",
            "conductivity_W_mK",
            "viscosity_Pa_s",
        ):
            try:
                arr = freeze_array(name, getattr(self, name), n)
            except ValueError as exc:
                raise PhysicsRangeError(str(exc)) from exc
            if np.any(arr <= 0.0):
                raise PhysicsRangeError(f"{name} must be > 0 everywhere")
            object.__setattr__(self, name, arr)

    @property
    def size(self) -> int:
        """Number of locations n."""
        return int(self.density_kg_m3.shape[0])


@runtime_checkable
class PropertyProvider(Protocol):
    """Anything that maps coolant (T, p) states to a :class:`CoolantState`."""

    @property
    def name(self) -> str:
        """Short provider name recorded in the results ("constant", "coolprop")."""
        ...

    def coolant(self, temperature_K: ArrayLike, pressure_Pa: ArrayLike) -> CoolantState:
        """Evaluate the properties at each (T, p); arrays broadcast to a common 1-D shape."""
        ...


def _states(temperature_K: ArrayLike, pressure_Pa: ArrayLike) -> tuple[FloatArray, FloatArray]:
    T = np.atleast_1d(np.asarray(temperature_K, dtype=np.float64))
    p = np.atleast_1d(np.asarray(pressure_Pa, dtype=np.float64))
    if T.ndim != 1 or p.ndim != 1:
        raise PhysicsRangeError("temperature and pressure must be scalars or 1-D arrays")
    try:
        T, p = np.broadcast_arrays(T, p)
    except ValueError as exc:
        raise PhysicsRangeError(
            f"temperature ({T.shape}) and pressure ({p.shape}) shapes do not broadcast"
        ) from exc
    if not (np.all(np.isfinite(T)) and np.all(np.isfinite(p))):
        raise PhysicsRangeError("coolant temperature and pressure must be finite")
    if np.any(T <= 0.0) or np.any(p <= 0.0):
        raise PhysicsRangeError("coolant temperature and pressure must be > 0")
    return np.array(T), np.array(p)


class ConstantProperties:
    """Constant coolant properties from the configuration, broadcast to every location."""

    def __init__(self, cfg: CoolantProperties) -> None:
        """Store the constant values of ``cfg`` (its ``model`` field is ignored)."""
        self._cfg = cfg

    @property
    def name(self) -> str:
        """Provider name, ``"constant"``."""
        return "constant"

    def coolant(self, temperature_K: ArrayLike, pressure_Pa: ArrayLike) -> CoolantState:
        """Return the configured constants for each (T, p) (T, p only set the size)."""
        T, _ = _states(temperature_K, pressure_Pa)
        ones = np.ones_like(T)
        c = self._cfg
        return CoolantState(
            density_kg_m3=c.density_kg_m3 * ones,
            specific_heat_J_kgK=c.specific_heat_J_kgK * ones,
            conductivity_W_mK=c.conductivity_W_mK * ones,
            viscosity_Pa_s=c.viscosity_Pa_s * ones,
        )


class CoolPropProperties:
    """Water properties from ``CoolProp.PropsSI`` (optional dependency).

    Raises:
        ImportError: At construction, if CoolProp is not installed.
    """

    def __init__(self) -> None:
        """Import CoolProp lazily so the core works without the optional extra."""
        module = importlib.import_module("CoolProp.CoolProp")
        self._props_si: PropsSIFunc = module.PropsSI

    @property
    def name(self) -> str:
        """Provider name, ``"coolprop"``."""
        return "coolprop"

    def coolant(self, temperature_K: ArrayLike, pressure_Pa: ArrayLike) -> CoolantState:
        """Evaluate ρ, c_p, k, μ of subcooled water at each (T, p).

        Raises:
            PhysicsRangeError: If a state is not subcooled liquid (T ≥ T_sat(p)) or CoolProp
                fails or returns a non-physical value.
        """
        T, p = _states(temperature_K, pressure_Pa)
        out = np.empty((len(COOLPROP_KEYS), T.size), dtype=np.float64)
        for j, (t_j, p_j) in enumerate(zip(T, p, strict=True)):
            t_sat = saturation_temperature_K(float(p_j))
            if t_j >= t_sat:
                raise PhysicsRangeError(
                    f"coolant state T = {t_j:.2f} K at p = {p_j:.4g} Pa is not subcooled "
                    f"(T_sat = {t_sat:.2f} K); boiling is outside the model"
                )
            for i, key in enumerate(COOLPROP_KEYS):
                try:
                    value = float(
                        self._props_si(key, "T", float(t_j), "P", float(p_j), COOLPROP_FLUID)
                    )
                except ValueError as exc:
                    raise PhysicsRangeError(
                        f"CoolProp failed for {key} at T = {t_j} K, p = {p_j} Pa: {exc}"
                    ) from exc
                if not (math.isfinite(value) and value > 0.0):
                    raise PhysicsRangeError(
                        f"CoolProp returned {key} = {value} at T = {t_j} K, p = {p_j} Pa"
                    )
                out[i, j] = value
        return CoolantState(
            density_kg_m3=out[0],
            specific_heat_J_kgK=out[1],
            conductivity_W_mK=out[2],
            viscosity_Pa_s=out[3],
        )


@dataclass(frozen=True)
class ProviderInfo:
    """The property provider chosen for a run.

    Attributes:
        provider: The provider instance.
        requested: The model requested in the configuration.
        fell_back: True if CoolProp was requested but unavailable, so constants are used.
    """

    provider: PropertyProvider
    requested: str
    fell_back: bool

    @property
    def name(self) -> str:
        """Name of the provider actually in use."""
        return self.provider.name


def make_property_provider(cfg: CoolantProperties) -> ProviderInfo:
    """Build the property provider requested by ``cfg``.

    If ``cfg.model == "coolprop"`` and CoolProp cannot be imported, a WARNING is logged and the
    constant properties of ``cfg`` are used instead (``fell_back=True``).
    """
    if cfg.model == "coolprop":
        try:
            return ProviderInfo(CoolPropProperties(), requested="coolprop", fell_back=False)
        except ImportError:
            _LOG.warning(
                "CoolProp requested but not installed; falling back to constant coolant "
                "properties (install the 'coolprop' extra to enable it)"
            )
            return ProviderInfo(ConstantProperties(cfg), requested="coolprop", fell_back=True)
    return ProviderInfo(ConstantProperties(cfg), requested="constant", fell_back=False)
