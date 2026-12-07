"""Time-stepping utilities: the step grid and a backward-Euler linear stepper with LU reuse.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu

from radtherm.domain._arrays import FloatArray, freeze_array
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["MIN_STEP_S", "BackwardEulerStepper", "TimeGrid", "build_time_grid"]

#: Step boundaries closer than this (s) are merged.
MIN_STEP_S = 1.0e-9
#: Relative tolerance for recognising a nominal (uniform) step in the presence of round-off.
_STEP_RTOL = 1.0e-9


@dataclass(frozen=True, eq=False)
class TimeGrid:
    """Step boundaries and snapshot positions of a transient run.

    Attributes:
        times_s: Step boundaries t⁰ = 0 < t¹ < … < t^N = end (N + 1,).
        snapshot_indices: Indices into ``times_s`` at which the state is stored (always include
            0 and N).
        nominal_step_s: The requested Δt.
    """

    times_s: FloatArray
    snapshot_indices: tuple[int, ...]
    nominal_step_s: float

    def __post_init__(self) -> None:
        object.__setattr__(
            self, "times_s", freeze_array("times_s", self.times_s, (np.size(self.times_s),))
        )

    @property
    def steps_s(self) -> FloatArray:
        """Step sizes (N,), with round-off-level deviations from Δt removed.

        Steps equal to Δt up to round-off are returned as exactly Δt, so identical steps give
        bit-identical matrices (LU reuse).
        """
        d = np.diff(self.times_s)
        exact = np.isclose(d, self.nominal_step_s, rtol=_STEP_RTOL, atol=0.0)
        return np.asarray(np.where(exact, self.nominal_step_s, d), dtype=np.float64)

    @property
    def n_steps(self) -> int:
        """Number of time steps N."""
        return int(self.times_s.size - 1)


def build_time_grid(
    end_time_s: float,
    time_step_s: float,
    *,
    event_times_s: Iterable[float] = (),
    output_interval_s: float | None = None,
) -> TimeGrid:
    """Uniform steps of Δt with the event times and the end time inserted as step boundaries.

    Boundaries closer than :data:`MIN_STEP_S` to an event or the end are dropped, so no tiny
    steps appear. Snapshots: t = 0, the first boundary on or after each multiple of the output
    interval (default Δt), and the end.

    Raises:
        PhysicsRangeError: If Δt, the end time or the output interval is not positive.
    """
    for name, value in (("end time", end_time_s), ("time step", time_step_s)):
        if not (math.isfinite(value) and value > 0.0):
            raise PhysicsRangeError(f"{name} must be > 0 (got {value} s)")
    interval = time_step_s if output_interval_s is None else output_interval_s
    if not (math.isfinite(interval) and interval > 0.0):
        raise PhysicsRangeError(f"output interval must be > 0 (got {interval} s)")

    n_uniform = math.floor(end_time_s / time_step_s + MIN_STEP_S)
    uniform = time_step_s * np.arange(n_uniform + 1)
    pinned = sorted({0.0, end_time_s, *(t for t in event_times_s if 0.0 < t < end_time_s)})
    keep = [t for t in uniform if t < end_time_s and all(abs(t - p) >= MIN_STEP_S for p in pinned)]
    times = np.array(sorted({*keep, *pinned}))

    targets = interval * np.arange(1, math.floor(end_time_s / interval + MIN_STEP_S) + 1)
    snaps = {0, times.size - 1}
    for target in targets:
        snaps.add(int(np.searchsorted(times, target - MIN_STEP_S, side="left")))
    return TimeGrid(
        times_s=times, snapshot_indices=tuple(sorted(snaps)), nominal_step_s=time_step_s
    )


class BackwardEulerStepper:
    """Solves A x = b, refactorizing A only when its identifying key changes."""

    def __init__(self) -> None:
        """Start with no factorization."""
        self._key: Hashable | None = None
        self._lu: Any = None
        self.factorizations = 0

    def solve(self, key: Hashable, build_matrix: Callable[[], Any], rhs: FloatArray) -> FloatArray:
        """Solve for ``rhs``; ``build_matrix()`` is called only if ``key`` is new.

        Args:
            key: Identity of the matrix (equal keys ⇒ identical matrices).
            build_matrix: Zero-argument callable returning the sparse matrix.
            rhs: Right-hand side.
        """
        if self._lu is None or key != self._key:
            self._lu = splu(sparse.csc_matrix(build_matrix()))
            self._key = key
            self.factorizations += 1
        solution = self._lu.solve(np.asarray(rhs, dtype=np.float64))
        return np.asarray(solution, dtype=np.float64)
