"""RADTHERM exception hierarchy.

All errors raised deliberately by RADTHERM derive from :class:`RadthermError`, so callers
(the CLI, the service layer and the GUI) can catch one base class and show a friendly message
while the log keeps the full traceback.

Hierarchy::

    RadthermError
    ├── ConfigError         invalid or non-physical input / unreadable config file
    ├── PhysicsRangeError   a model or correlation evaluated outside its supported range
    ├── ConvergenceError    an iterative solver failed to converge (carries diagnostics)
    ├── ExportError         writing results, figures or reports failed
    └── PlantError          v2.0 Power Plant add-on
        ├── PlantConfigError    (also a ConfigError) invalid plant config or scenario
        ├── PlantRangeError     (also a PhysicsRangeError) plant model outside its range
        └── PlantRuntimeError   the plant runtime or the 3D engine could not do something
"""

from __future__ import annotations

from collections.abc import Sequence

__all__ = [
    "ConfigError",
    "ConvergenceError",
    "ExportError",
    "PhysicsRangeError",
    "PlantConfigError",
    "PlantError",
    "PlantRangeError",
    "PlantRuntimeError",
    "RadthermError",
]


class RadthermError(Exception):
    """Base class for every error raised deliberately by RADTHERM."""


class ConfigError(RadthermError):
    """Invalid, inconsistent or non-physical configuration input.

    Attributes:
        problems: One human-readable line per violation, so a GUI can list all of them.
    """

    def __init__(self, message: str, *, problems: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.problems: tuple[str, ...] = tuple(problems)


class PhysicsRangeError(RadthermError):
    """A physical model or correlation was evaluated outside its supported range."""


class ConvergenceError(RadthermError):
    """An iterative solver did not converge.

    Attributes:
        iterations: Number of iterations performed before giving up.
        residual: Last value of the convergence measure (e.g. max |ΔT| in K).
        tolerance: Tolerance that was requested.
    """

    def __init__(
        self,
        message: str,
        *,
        iterations: int,
        residual: float,
        tolerance: float,
    ) -> None:
        super().__init__(message)
        self.iterations = iterations
        self.residual = residual
        self.tolerance = tolerance

    def __str__(self) -> str:
        base = super().__str__()
        return (
            f"{base} (iterations={self.iterations}, residual={self.residual:.3e}, "
            f"tolerance={self.tolerance:.3e})"
        )


class ExportError(RadthermError):
    """Writing results, figures, recordings or reports failed."""


class PlantError(RadthermError):
    """Base class for errors of the v2.0 Power Plant add-on."""


class PlantConfigError(PlantError, ConfigError):
    """Invalid or non-physical plant configuration or scenario (lists every problem)."""


class PlantRangeError(PlantError, PhysicsRangeError):
    """A plant component model was evaluated outside its supported range."""


class PlantRuntimeError(PlantError):
    """The plant runtime or the 3D engine could not carry out a request."""
