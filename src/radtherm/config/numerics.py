"""Numerical settings: mesh, Picard iteration and time stepping.

Owner: Mulisa T. Chali. Defaults follow master prompt §3.
"""

from __future__ import annotations

from typing import Self

from pydantic import Field, model_validator

from radtherm.config._base import FrozenModel
from radtherm.config.constants import MIN_N_AXIAL, MIN_N_RADIAL_CLAD, MIN_N_RADIAL_FUEL

__all__ = ["Numerics"]


class Numerics(FrozenModel):
    """Mesh sizes, convergence controls and time-stepping settings.

    Attributes:
        n_radial_fuel: Radial nodes in the fuel pellet.
        n_radial_clad: Radial nodes in the cladding.
        n_axial: Axial coolant cells.
        picard_tolerance_K: Steady coupling tolerance on max |ΔT| (K).
        picard_max_iterations: Maximum Picard iterations.
        under_relaxation: Relaxation factor ω, 0 < ω ≤ 1.
        time_step_s: Transient time step Δt (s).
        end_time_s: Transient end time (s); must exceed Δt.
        output_interval_s: Interval between stored transient snapshots (s); defaults to Δt.
    """

    n_radial_fuel: int = Field(default=30, ge=MIN_N_RADIAL_FUEL)
    n_radial_clad: int = Field(default=8, ge=MIN_N_RADIAL_CLAD)
    n_axial: int = Field(default=50, ge=MIN_N_AXIAL)
    picard_tolerance_K: float = Field(default=1.0e-6, gt=0.0)
    picard_max_iterations: int = Field(default=100, ge=1)
    under_relaxation: float = Field(default=1.0, gt=0.0, le=1.0)
    time_step_s: float = Field(default=0.1, gt=0.0)
    end_time_s: float = Field(default=100.0, gt=0.0)
    output_interval_s: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def _check_times(self) -> Self:
        problems: list[str] = []
        if self.end_time_s <= self.time_step_s:
            problems.append(
                f"end_time_s ({self.end_time_s} s) must be greater than time_step_s "
                f"({self.time_step_s} s)"
            )
        if self.output_interval_s is not None and self.output_interval_s < self.time_step_s:
            problems.append(
                f"output_interval_s ({self.output_interval_s} s) must be at least time_step_s "
                f"({self.time_step_s} s)"
            )
        if problems:
            raise ValueError("\n".join(problems))
        return self

    @property
    def effective_output_interval_s(self) -> float:
        """Snapshot interval actually used (s): ``output_interval_s`` or Δt."""
        return self.output_interval_s if self.output_interval_s is not None else self.time_step_s
