"""Hot-rod adapter: drives the v1 fuel-channel solver from the plant model (PLAN §4.2, ADR-0002).

The hot rod is one fuel rod of the average-flow subchannel with an enthalpy-rise peaking factor:

    P_rod(t) = P_core(t)/N_rods · F_ΔH,   ṁ_rod(t) = W_core(t)/N_rods,   T_in(t) = core inlet,
    p = the plant pressure; geometry, materials and numerics from the v1 base preset.

Its case is the base preset at the hot rod's full-power values. Each chunk is a ``tabulated``
scenario (power factor, flow factor and inlet temperature sampled from the plant history at the
v1 time steps), advanced with ``TransientSolver.solve(initial_state=last)``. No solver code is
copied.

If the rod leaves the single-phase model (the case is rejected, or the solver reports
saturation), the adapter **freezes** the last valid rod state and reports why; the plant runs on.

This is the only plant module that imports the v1 core (config, domain, solver).

Owner: Geleta S. Jarso.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np

from radtherm.config.case import RadthermCase
from radtherm.config.loader import load_preset
from radtherm.domain.fields import FieldState
from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.plant.config import PlantConfig
from radtherm.plant.state import HotRodStatus, PlantState
from radtherm.solver.steady import SteadySolver
from radtherm.solver.transient import TransientSolver
from radtherm.utils.exceptions import ConfigError, ConvergenceError, PhysicsRangeError

__all__ = ["BoundarySample", "HotChannelAdapter", "RodResult", "hot_rod_case"]

RodResult = SteadyResult | TransientResult
"""A hot-rod field result (the steady start, then the latest transient chunk)."""

_log = logging.getLogger(__name__)

FROZEN_ALARM = "hot rod outside single-phase model"
"""Annunciator text when the adapter freezes."""

_V1_LOGGER_PREFIXES = ("radtherm.config", "radtherm.physics", "radtherm.solver", "radtherm.domain")
_quiet = threading.local()


class _QuietChunks(logging.Filter):
    """Drops v1 solver records below ERROR on a thread that runs hot-rod chunks.

    Every 1 s chunk would otherwise log the same correlation choices and range warnings again.
    The first chunk logs them normally; other threads (the GUI's own runs) are never affected.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        return not (getattr(_quiet, "on", False) and record.levelno < logging.ERROR)


_FILTER = _QuietChunks()


def _install_filter() -> None:
    for name in list(logging.root.manager.loggerDict):
        if name.startswith(_V1_LOGGER_PREFIXES):
            logger = logging.getLogger(name)
            if _FILTER not in logger.filters:
                logger.addFilter(_FILTER)


@contextmanager
def _quiet_v1_logs(enabled: bool) -> Iterator[None]:
    previous = getattr(_quiet, "on", False)
    _quiet.on = enabled
    try:
        yield
    finally:
        _quiet.on = previous


@dataclass(frozen=True)
class BoundarySample:
    """Plant values the hot rod needs, at one plant time."""

    time_s: float
    power_fraction: float
    flow_fraction: float
    inlet_K: float

    @classmethod
    def from_state(cls, state: PlantState, nominal_flow_kg_s: float) -> BoundarySample:
        """Sample a plant state."""
        return cls(
            state.time_s,
            state.power_fraction,
            state.core_flow_kg_s / nominal_flow_kg_s,
            state.core_inlet_K,
        )


def hot_rod_case(cfg: PlantConfig, base: BoundarySample | None = None) -> RadthermCase:
    """The hot rod at the plant conditions ``base`` (default: full power), steady (``none``)."""
    if base is None:
        base = BoundarySample(0.0, 1.0, 1.0, cfg.cold_leg_temperature_K)
    preset = load_preset(cfg.hot_channel.base_preset)
    op = preset.operating.model_dump(round_trip=True)
    op.update(
        pressure_Pa=cfg.pressure_Pa,
        inlet_temperature_K=base.inlet_K,
        mass_flow_kg_s=cfg.flow_per_rod_kg_s * base.flow_fraction,
        linear_heat_rate_avg_W_m=cfg.core.average_linear_heat_rate_W_m
        * cfg.hot_channel.enthalpy_rise_factor
        * base.power_fraction,
    )
    geo = preset.geometry.model_dump(round_trip=True)
    geo.update(
        fuel_radius_m=cfg.core.fuel_radius_m,
        clad_inner_radius_m=cfg.core.clad_inner_radius_m,
        clad_outer_radius_m=cfg.core.clad_outer_radius_m,
        rod_pitch_m=cfg.core.rod_pitch_m,
        heated_length_m=cfg.core.heated_length_m,
    )
    numerics = preset.numerics.model_dump(round_trip=True)
    numerics.update(time_step_s=cfg.hot_channel.time_step_s, end_time_s=cfg.hot_channel.chunk_s)
    return preset.replace(operating=op, geometry=geo, numerics=numerics, scenario={"kind": "none"})


class HotChannelAdapter:
    """Advances the hot rod chunk by chunk from recorded plant samples.

    Not thread-safe by itself: the runtime calls it from one worker thread.
    """

    def __init__(self, cfg: PlantConfig, base: BoundarySample | None = None) -> None:
        """Steady hot rod at ``base`` (default: full power); chunks scale relative to it.

        Raises:
            PhysicsRangeError: If the starting rod is outside the v1 model.
        """
        self.cfg = cfg
        self.base = base or BoundarySample(0.0, 1.0, 1.0, cfg.cold_leg_temperature_K)
        self.case = hot_rod_case(cfg, self.base)
        self.nominal_flow_kg_s = cfg.core_flow_kg_s
        self.steady: SteadyResult = SteadySolver().solve(self.case)
        self.field: FieldState = self.steady.field
        self.last_result: TransientResult | None = None
        self.time_s = 0.0
        self.frozen = False
        self.message = ""
        self.chunks = 0
        self.solver_warnings: tuple[str, ...] = self.steady.summary.warnings
        _install_filter()
        self.status = HotRodStatus(
            time_s=0.0,
            peak_fuel_K=float(np.max(self.field.T_fuel_K)),
            peak_clad_K=float(np.max(self.field.T_clad_K)),
            outlet_K=float(self.field.T_bulk_K[-1]),  # last cell, as the v1 transient reports
        )

    def chunk_case(self, samples: Sequence[BoundarySample]) -> RadthermCase:
        """The ``tabulated`` case for the chunk starting at :attr:`time_s`.

        The plant samples are interpolated to the v1 time steps of the chunk, so the table's
        breakpoints fall on the solver's own step boundaries.

        Raises:
            ConfigError: If the rod's boundary history is outside the v1 model (saturation).
        """
        chunk = self.cfg.hot_channel.chunk_s
        dt = self.cfg.hot_channel.time_step_s
        t = np.asarray([s.time_s for s in samples]) - self.time_s
        grid = np.linspace(0.0, chunk, round(chunk / dt) + 1)
        power = np.interp(grid, t, [s.power_fraction for s in samples]) / self.base.power_fraction
        flow = np.interp(grid, t, [s.flow_fraction for s in samples]) / self.base.flow_fraction
        t_in = np.interp(grid, t, [s.inlet_K for s in samples])
        return self.case.replace(
            scenario={
                "kind": "tabulated",
                "times_s": grid.tolist(),
                "power_factor": power.tolist(),
                "flow_factor": flow.tolist(),
                "inlet_temperature_K": t_in.tolist(),
            }
        )

    def advance(self, samples: Sequence[BoundarySample]) -> HotRodStatus:
        """Advance one chunk using ``samples`` covering [time_s, time_s + chunk].

        Returns:
            The new status (frozen and unchanged once the rod left the model).
        """
        chunk = self.cfg.hot_channel.chunk_s
        if self.frozen:
            self.time_s += chunk
            self.status = HotRodStatus(
                self.time_s,
                self.status.peak_fuel_K,
                self.status.peak_clad_K,
                self.status.outlet_K,
                frozen=True,
                message=self.message,
            )
            return self.status
        try:
            with _quiet_v1_logs(self.chunks > 0):
                case = self.chunk_case(samples)
                result = TransientSolver().solve(case, initial_state=self.field)
        except (ConfigError, PhysicsRangeError, ConvergenceError) as exc:
            self.frozen = True
            self.message = f"{FROZEN_ALARM}: {str(exc).splitlines()[-1].strip(' -')}"
            _log.warning("hot rod frozen at t = %.1f s: %s", self.time_s, exc)
            return self.advance(samples)
        self.last_result = result
        self.chunks += 1
        self.solver_warnings = result.summary.warnings
        last = result.state_at(result.n_times - 1)
        self.field = FieldState(
            mesh=last.mesh,
            time_s=0.0,
            T_fuel_K=last.T_fuel_K,
            T_clad_K=last.T_clad_K,
            T_bulk_K=last.T_bulk_K,
            T_wall_K=last.T_wall_K,
        )
        self.time_s += chunk
        self.status = HotRodStatus(
            time_s=self.time_s,
            peak_fuel_K=float(np.max(last.T_fuel_K)),
            peak_clad_K=float(np.max(last.T_clad_K)),
            outlet_K=float(last.T_bulk_K[-1]),
        )
        return self.status
