"""Vectorized coolant tracer particles (visualization of the 1D model, not CFD).

Each particle has a cross-section position (η, θ) (see :mod:`.velocity_profile`) and an axial
position held as the travel time τ of the mean particle. Over a frame of simulation time Δt it
advances τ ← τ + φ(η)·Δt, and z = τ⁻¹(τ). τ(z) is exact for the cell-wise constant u(z), so the
inlet-to-outlet time of a particle is τ(L)/φ at any frame rate. Particles that pass the outlet
re-enter at the inlet (τ mod τ(L)).

When the flow snapshot changes (transient), each particle keeps its z and τ is re-evaluated
on the new τ(z).

Cosmetic jitter: a small random walk in (η, θ), only in turbulent cells, labelled as cosmetic. It
is clamped to the coolant domain.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from radtherm.visualization.flow.field import FlowField, FlowSnapshot
from radtherm.visualization.flow.velocity_profile import (
    box_radius,
    profile_constants,
    profile_factor,
    wall_coordinate,
)

__all__ = [
    "DEFAULT_PARTICLES",
    "JITTER_LABEL",
    "PARTICLE_RANGE",
    "ParticleSettings",
    "ParticleSystem",
]

DEFAULT_PARTICLES = 2000
PARTICLE_RANGE = (200, 10_000)
DEFAULT_SEED = 20261207
"""Fixed RNG seed: the same case gives the same animation."""
ETA_MIN = 0.02
"""Particles stay this far (in η) off the clad wall, so none sits still on it."""
DEFAULT_TRAIL_LENGTH = 8
JITTER_LABEL = "cosmetic turbulence (not computed)"

FloatArray = NDArray[np.float64]


@dataclass(frozen=True)
class ParticleSettings:
    """Particle options.

    Attributes:
        count: Number of particles (200–10 000).
        seed: RNG seed.
        jitter: Cosmetic jitter amplitude (η per √s of simulation time; 0 = off).
        trail_length: Stored positions per particle for trails (≥ 2).
    """

    count: int = DEFAULT_PARTICLES
    seed: int = DEFAULT_SEED
    jitter: float = 0.0
    trail_length: int = DEFAULT_TRAIL_LENGTH

    def __post_init__(self) -> None:
        lo, hi = PARTICLE_RANGE
        if not lo <= self.count <= hi:
            raise ValueError(f"particle count must be in [{lo}, {hi}], got {self.count}")
        if self.jitter < 0.0:
            raise ValueError(f"jitter must be ≥ 0, got {self.jitter}")
        if self.trail_length < 2:
            raise ValueError(f"trail_length must be ≥ 2, got {self.trail_length}")


class ParticleSystem:
    """Tracer particles of one :class:`FlowField`.

    Public arrays (length n, updated in place): ``eta``, ``theta``, ``tau_s`` (travel time of the
    mean particle at the particle's z), ``z_m``, ``age_s`` (time since the particle last entered
    at the inlet) and ``laps`` (outlet crossings).
    """

    def __init__(
        self, flow: FlowField, settings: ParticleSettings | None = None, *, time_s: float = 0.0
    ) -> None:
        self.flow = flow
        self.settings = settings or ParticleSettings()
        g = flow.case.geometry
        self.r_co = float(g.clad_outer_radius_m)
        self.pitch = float(g.rod_pitch_m)
        self.constants = profile_constants(self.r_co, self.pitch)
        self.rng = np.random.default_rng(self.settings.seed)
        n = self.settings.count
        self.time_s = float(time_s)
        self.snapshot: FlowSnapshot = flow.at(self.time_s)
        self.eta, self.theta = self._seed_cross_section(n)
        # Q2: the channel starts full, uniformly spread in travel time (a developed stream).
        self.tau_s: FloatArray = self.rng.uniform(0.0, self.snapshot.transit_time_s, n)
        self.z_m: FloatArray = self._z_of_tau(self.tau_s)
        self.age_s: FloatArray = self.tau_s / self.phi()
        self.laps: NDArray[np.int64] = np.zeros(n, dtype=np.int64)
        self.trail: FloatArray = np.repeat(
            self.positions(1.0)[None, :, :], self.settings.trail_length, axis=0
        )

    @property
    def count(self) -> int:
        """Number of particles."""
        return int(self.eta.size)

    # -- geometry -----------------------------------------------------------------------------
    def _seed_cross_section(self, n: int) -> tuple[FloatArray, FloatArray]:
        """Uniform over the subchannel area (square minus the rod), η ≥ ETA_MIN."""
        half = self.pitch / 2.0
        xs: list[FloatArray] = []
        ys: list[FloatArray] = []
        have = 0
        while have < n:
            x = self.rng.uniform(-half, half, 2 * n)
            y = self.rng.uniform(-half, half, 2 * n)
            keep = np.hypot(x, y) > self.r_co
            xs.append(x[keep])
            ys.append(y[keep])
            have += int(keep.sum())
        x = np.concatenate(xs)[:n]
        y = np.concatenate(ys)[:n]
        theta = np.mod(np.arctan2(y, x), 2.0 * np.pi)
        eta = wall_coordinate(np.hypot(x, y), theta, self.r_co, self.pitch)
        return np.maximum(eta, ETA_MIN), theta

    def radius(self) -> FloatArray:
        """Distance of each particle from the rod axis (m)."""
        rb = box_radius(self.theta, self.pitch)
        return np.asarray(self.r_co + self.eta * (rb - self.r_co), dtype=np.float64)

    def positions(self, axial_scale: float) -> FloatArray:
        """(n, 3) display coordinates (true cross-section, z × ``axial_scale``)."""
        r = self.radius()
        return np.column_stack(
            [r * np.cos(self.theta), r * np.sin(self.theta), self.z_m * axial_scale]
        )

    def cells(self) -> NDArray[np.intp]:
        """Axial cell of each particle."""
        return self.flow.cell_index(self.z_m)

    def phi(self) -> FloatArray:
        """Profile factor φ = local speed / u(z) of each particle (regime of its current cell)."""
        power_law = self.snapshot.power_law[self.cells()]
        return profile_factor(self.eta, power_law, self.constants)

    def velocities(self) -> FloatArray:
        """Axial speed of each particle (m/s): φ · u(cell)."""
        return np.asarray(self.phi() * self.snapshot.velocity_m_s[self.cells()])

    def bulk_temperature_K(self) -> FloatArray:
        """T_b at each particle's z (linear between the solver's T_b nodes)."""
        snap = self.snapshot
        return np.interp(self.z_m, snap.bulk_z_m, snap.T_bulk_nodes_K)

    def _z_of_tau(self, tau: FloatArray) -> FloatArray:
        snap = self.snapshot
        return np.interp(tau, snap.travel_time_faces_s, self.flow.z_faces_m)

    def _tau_of_z(self, z: FloatArray) -> FloatArray:
        return np.interp(z, self.flow.z_faces_m, self.snapshot.travel_time_faces_s)

    # -- time stepping ------------------------------------------------------------------------
    def set_time(self, time_s: float) -> None:
        """Use the flow snapshot nearest ``time_s``; particles keep their z."""
        self.time_s = float(time_s)
        snapshot = self.flow.at(self.time_s)
        if snapshot is not self.snapshot:
            self.snapshot = snapshot
            self.tau_s = self._tau_of_z(self.z_m)

    def advance(self, dt_s: float) -> None:
        """Advance every particle by ``dt_s`` of simulation time (arrays updated in place)."""
        if dt_s < 0.0:
            raise ValueError(f"dt must be ≥ 0, got {dt_s}")
        if dt_s == 0.0:
            return
        if self.settings.jitter > 0.0:
            self._jitter(dt_s)
        phi = self.phi()
        transit = self.snapshot.transit_time_s
        tau = self.tau_s + phi * dt_s
        laps = np.floor_divide(tau, transit).astype(np.int64)
        wrapped = laps > 0
        tau = np.mod(tau, transit)
        self.tau_s[:] = tau
        self.z_m[:] = self._z_of_tau(tau)
        self.age_s += dt_s
        self.age_s[wrapped] = tau[wrapped] / phi[wrapped]
        self.laps += laps
        self.trail[:-1] = self.trail[1:]
        self.trail[-1] = self.positions(1.0)
        if wrapped.any():  # a recycled particle starts a new trail at the inlet
            self.trail[:, wrapped, :] = self.trail[-1, wrapped, :]

    def _jitter(self, dt_s: float) -> None:
        turbulent = self.snapshot.turbulent[self.cells()]
        if not turbulent.any():
            return
        amp = self.settings.jitter * np.sqrt(dt_s)
        k = int(turbulent.sum())
        self.eta[turbulent] = np.clip(
            self.eta[turbulent] + self.rng.normal(0.0, amp, k), ETA_MIN, 1.0
        )
        self.theta[turbulent] = np.mod(
            self.theta[turbulent] + self.rng.normal(0.0, amp, k), 2.0 * np.pi
        )

    def jump_to(self, index: int, z_m: float) -> None:
        """Move particle ``index`` to height ``z_m`` (Ride the Flow "jump to z")."""
        if not 0.0 <= z_m <= self.flow.length_m:
            raise ValueError(
                f"z = {z_m:g} m is outside the heated length [0, {self.flow.length_m}]"
            )
        self.z_m[index] = z_m
        self.tau_s[index] = float(self._tau_of_z(np.array([z_m]))[0])
        self.age_s[index] = self.tau_s[index] / float(self.phi()[index])
        self.trail[:, index, :] = self.positions(1.0)[index]
