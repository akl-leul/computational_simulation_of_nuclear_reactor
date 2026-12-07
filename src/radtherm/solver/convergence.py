"""Convergence monitoring and under-relaxation for the Picard iteration.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

import logging
import math

import numpy as np
from numpy.typing import ArrayLike

from radtherm.domain._arrays import FloatArray
from radtherm.domain.results import ConvergenceHistory
from radtherm.utils.exceptions import ConvergenceError

__all__ = ["ConvergenceMonitor", "max_abs_change", "relax"]

_LOG = logging.getLogger(__name__)
#: Number of trailing residuals quoted in a ConvergenceError message.
_TAIL = 5


def relax(old: ArrayLike, new: ArrayLike, omega: float) -> FloatArray:
    """Under-relaxed update x = x_old + ω (x_new − x_old), 0 < ω ≤ 1.

    Raises:
        ValueError: If ω is outside (0, 1].
    """
    if not 0.0 < omega <= 1.0:
        raise ValueError(f"relaxation factor must be in (0, 1] (got {omega})")
    a = np.asarray(old, dtype=np.float64)
    b = np.asarray(new, dtype=np.float64)
    return np.asarray(a + omega * (b - a), dtype=np.float64)


def max_abs_change(pairs: list[tuple[ArrayLike, ArrayLike]]) -> float:
    """Largest |new − old| over several pairs of equally shaped arrays."""
    return max(
        float(np.max(np.abs(np.asarray(n, dtype=np.float64) - np.asarray(o, dtype=np.float64))))
        for o, n in pairs
    )


class ConvergenceMonitor:
    """Records residuals and decides convergence against a tolerance and an iteration limit."""

    def __init__(self, tolerance: float, max_iterations: int, *, label: str = "Picard") -> None:
        """Create a monitor.

        Args:
            tolerance: Convergence threshold on the residual (> 0).
            max_iterations: Maximum number of iterations (≥ 1).
            label: Name used in log and error messages.
        """
        if not (math.isfinite(tolerance) and tolerance > 0.0):
            raise ValueError(f"tolerance must be > 0 (got {tolerance})")
        if max_iterations < 1:
            raise ValueError(f"max_iterations must be ≥ 1 (got {max_iterations})")
        self.tolerance = tolerance
        self.max_iterations = max_iterations
        self.label = label
        self._residuals: list[float] = []

    @property
    def residuals(self) -> tuple[float, ...]:
        """Residuals recorded so far."""
        return tuple(self._residuals)

    @property
    def iterations(self) -> int:
        """Iterations recorded so far."""
        return len(self._residuals)

    def update(self, residual: float) -> bool:
        """Record one residual; return True if converged.

        Raises:
            ConvergenceError: If the residual is not finite, or if the limit is reached without
                convergence.
        """
        self._residuals.append(residual)
        _LOG.debug("%s iteration %d: residual %.3e", self.label, self.iterations, residual)
        if not math.isfinite(residual):
            raise ConvergenceError(
                f"{self.label} iteration diverged (non-finite residual)",
                iterations=self.iterations,
                residual=residual,
                tolerance=self.tolerance,
            )
        if residual < self.tolerance:
            return True
        if self.iterations >= self.max_iterations:
            tail = ", ".join(f"{r:.3e}" for r in self._residuals[-_TAIL:])
            raise ConvergenceError(
                f"{self.label} iteration did not converge in {self.iterations} iterations "
                f"(last residuals: {tail}); try under-relaxation or more iterations",
                iterations=self.iterations,
                residual=residual,
                tolerance=self.tolerance,
            )
        return False

    def history(self, *, converged: bool) -> ConvergenceHistory:
        """The recorded residuals as an immutable :class:`ConvergenceHistory`."""
        return ConvergenceHistory(np.array(self._residuals, dtype=np.float64), converged=converged)
