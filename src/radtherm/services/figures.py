"""Catalogue of the 2D result figures (Phase 08) for the Plots tab and the results folder.

Owner: Siyam S. Buzuneh · Leul A. Kassahun.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from matplotlib.figure import Figure

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.engineering_plots import (
    axial_temperature_figure,
    flow_summary_figure,
    heat_generation_figure,
    pressure_figure,
    radial_profile_figure,
    transient_history_figure,
)
from radtherm.visualization.style import TemperatureUnit
from radtherm.visualization.temperature_map import rz_temperature_map

__all__ = ["PLOTS", "PlotKind", "available_plots", "make_figure"]

Result = SteadyResult | TransientResult


@dataclass(frozen=True)
class PlotKind:
    """One figure kind.

    Attributes:
        key: Stable identifier (also the PNG file stem).
        title: Menu title.
        steady, transient: Which result kinds it supports.
        uses_z: It takes a z position (m).
        uses_time: It takes a snapshot time (transient).
    """

    key: str
    title: str
    steady: bool
    transient: bool
    uses_z: bool = False
    uses_time: bool = False


PLOTS: tuple[PlotKind, ...] = (
    PlotKind("axial_temperatures", "Axial temperatures", True, True, uses_time=True),
    PlotKind("radial_profile", "Radial profile at z", True, True, uses_z=True, uses_time=True),
    PlotKind("rz_map", "r–z temperature map", True, True, uses_time=True),
    PlotKind("heat_generation", "Heat generation and wall heat flux", True, False),
    PlotKind("pressure", "Pressure profile and ΔP terms", True, False),
    PlotKind("flow_summary", "Velocity and Reynolds number", True, False),
    PlotKind("transient_history", "Transient history", False, True),
)
"""Every figure kind, in menu order."""


def available_plots(result: Result) -> list[PlotKind]:
    """The figure kinds that ``result`` supports."""
    transient = isinstance(result, TransientResult)
    return [p for p in PLOTS if (p.transient if transient else p.steady)]


def make_figure(
    key: str,
    result: Result,
    *,
    z_m: float | None = None,
    time_s: float | None = None,
    unit: TemperatureUnit = TemperatureUnit.CELSIUS,
) -> Figure:
    """Build the figure ``key`` for ``result``.

    Raises:
        KeyError: Unknown key.
        ValueError: The figure does not support this result kind.
    """
    kind = next((p for p in PLOTS if p.key == key), None)
    if kind is None:
        raise KeyError(f"unknown plot {key!r}")
    if kind not in available_plots(result):
        raise ValueError(f"{kind.title} is not available for this result")
    t = time_s if isinstance(result, TransientResult) else None
    builders: dict[str, Callable[[], Figure]] = {
        "axial_temperatures": lambda: axial_temperature_figure(result, time_s=t, unit=unit),
        "radial_profile": lambda: radial_profile_figure(result, z_m=z_m, time_s=t, unit=unit),
        "rz_map": lambda: rz_temperature_map(result, time_s=t, unit=unit),
        "heat_generation": lambda: heat_generation_figure(_steady(result)),
        "pressure": lambda: pressure_figure(_steady(result)),
        "flow_summary": lambda: flow_summary_figure(_steady(result)),
        "transient_history": lambda: transient_history_figure(_transient(result), unit=unit),
    }
    return builders[key]()


def _steady(result: Result) -> SteadyResult:
    assert isinstance(result, SteadyResult)
    return result


def _transient(result: Result) -> TransientResult:
    assert isinstance(result, TransientResult)
    return result
