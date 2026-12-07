"""The plant model: initial state, command application and one fixed physics step.

Integrator (PLAN §4.6): fixed-step, linearly implicit backward Euler. Within a step:

1. rod banks move toward their targets (end-of-step positions);
2. reactivity from the new rod positions and the start-of-step temperatures (feedback lagged
   one step, as the v1 transient solver lags properties);
3. point kinetics (implicit, exact elimination), then the decay-heat groups (implicit);
4. thermal power P = P_0 [(1 − Σ a_j) n + Σ D_j];
5. lumped core thermal nodes (implicit 2×2).

M2 scope: the core with a fixed cold-leg temperature and core flow (the RCS, pumps and the
secondary side drive these from M3 on).

Owner: Mulisa T. Chali (integrator) · Geleta S. Jarso (core physics).
"""

from __future__ import annotations

import dataclasses

import numpy as np

from radtherm.plant.commands import Command, MoveRodBank, ReactorTrip, SetExternalReactivity
from radtherm.plant.config import PCM, PlantConfig
from radtherm.plant.core_thermal import CoreThermal
from radtherm.plant.decay_heat import DecayGroups, decay_heat_step, fit_decay_groups
from radtherm.plant.kinetics import equilibrium_precursors, kinetics_step
from radtherm.plant.reactivity import reactivity
from radtherm.plant.state import PlantState
from radtherm.utils.exceptions import PlantConfigError

__all__ = ["PlantModel"]

_FULL_INSERTION = 1.0


class PlantModel:
    """Stateless stepping of :class:`PlantState` for one plant configuration."""

    def __init__(self, cfg: PlantConfig) -> None:
        self.cfg = cfg
        self.beta_i, self.lambda_i = cfg.kinetics.active()
        self.generation_time_s = cfg.kinetics.generation_time_s
        self.thermal = CoreThermal.from_config(cfg)
        self.decay: DecayGroups = fit_decay_groups(cfg.decay_heat)
        self.nominal_power_W = cfg.core.thermal_power_W
        self.fuel_ref_K = cfg.core_thermal.average_fuel_temperature_full_power_K
        self.moderator_ref_K = 0.5 * (cfg.cold_leg_temperature_K + cfg.core_outlet_temperature_K())
        self.bank_names = tuple(b.name for b in cfg.rod_banks)
        self.normal_speed = tuple(b.speed_fraction_per_s for b in cfg.rod_banks)
        self.trip_speed = _FULL_INSERTION / cfg.protection.rod_drop_time_s

    # -- initial state ----------------------------------------------------------------------
    def initial_state(self) -> PlantState:
        """Full-power equilibrium: critical, precursors and decay heat saturated (PV4)."""
        cfg = self.cfg
        insertion = tuple(b.initial_insertion for b in cfg.rod_banks)
        c0 = equilibrium_precursors(1.0, self.beta_i, self.lambda_i, self.generation_time_s)
        return PlantState(
            time_s=0.0,
            n=1.0,
            precursors=tuple(float(v) for v in c0),
            decay=tuple(float(v) for v in self.decay.amplitudes),
            fuel_K=self.fuel_ref_K,
            moderator_K=self.moderator_ref_K,
            core_inlet_K=cfg.cold_leg_temperature_K,
            core_flow_kg_s=cfg.core_flow_kg_s,
            rod_insertion=insertion,
            rod_target=insertion,
            rod_speed_per_s=self.normal_speed,
            rho_rods=0.0,
            rho_doppler=0.0,
            rho_moderator=0.0,
            rho_external=0.0,
            thermal_power_W=self.nominal_power_W,
            nominal_power_W=self.nominal_power_W,
        )

    # -- commands ---------------------------------------------------------------------------
    def bank_index(self, name: str) -> int:
        """Index of rod bank ``name``.

        Raises:
            PlantConfigError: If there is no such bank.
        """
        try:
            return self.bank_names.index(name)
        except ValueError:
            raise PlantConfigError(
                f"no rod bank named {name!r}", problems=(f"banks: {', '.join(self.bank_names)}",)
            ) from None

    def apply(self, state: PlantState, command: Command) -> PlantState:
        """The state after a plant command (time-control commands are the runtime's)."""
        if isinstance(command, MoveRodBank):
            if state.tripped:
                return _with_event(state, f"ignored while tripped: {command.describe()}")
            i = self.bank_index(command.bank)
            target = list(state.rod_target)
            target[i] = min(_FULL_INSERTION, max(0.0, command.target_insertion))
            return dataclasses.replace(
                _with_event(state, command.describe()), rod_target=tuple(target)
            )
        if isinstance(command, SetExternalReactivity):
            return dataclasses.replace(
                _with_event(state, command.describe()), rho_external=command.pcm * PCM
            )
        if isinstance(command, ReactorTrip):
            return self.trip(state, command.reason)
        return state

    def trip(self, state: PlantState, cause: str) -> PlantState:
        """All banks to full insertion at the drop speed; the first cause is kept (first-out)."""
        if state.tripped:
            return state
        n = len(self.bank_names)
        return dataclasses.replace(
            _with_event(state, f"REACTOR TRIP: {cause}"),
            tripped=True,
            trip_cause=cause,
            trip_time_s=state.time_s,
            rod_target=(_FULL_INSERTION,) * n,
            rod_speed_per_s=(self.trip_speed,) * n,
        )

    # -- one step ---------------------------------------------------------------------------
    def step(
        self,
        state: PlantState,
        dt_s: float,
        *,
        core_inlet_K: float | None = None,
        core_flow_kg_s: float | None = None,
    ) -> PlantState:
        """Advance ``dt_s`` (eq. P1–P6). Inlet temperature and flow default to the state's.

        Raises:
            PlantRangeError: If the state leaves the model's range (prompt critical, negative
                power, zero flow).
        """
        t_in = state.core_inlet_K if core_inlet_K is None else core_inlet_K
        flow = state.core_flow_kg_s if core_flow_kg_s is None else core_flow_kg_s
        # 1. rods
        insertion = tuple(
            _move(x, target, speed * dt_s)
            for x, target, speed in zip(
                state.rod_insertion, state.rod_target, state.rod_speed_per_s, strict=True
            )
        )
        # 2. reactivity (feedback from the start-of-step temperatures)
        rho = reactivity(
            self.cfg.rod_banks,
            insertion,
            self.cfg.feedback,
            state.fuel_K,
            self.fuel_ref_K,
            state.moderator_K,
            self.moderator_ref_K,
            state.rho_external,
        )
        # 3. kinetics and decay heat
        n_new, c_new = kinetics_step(
            state.n,
            np.asarray(state.precursors),
            rho.total,
            dt_s,
            self.beta_i,
            self.lambda_i,
            self.generation_time_s,
        )
        d_new = decay_heat_step(np.asarray(state.decay), n_new, self.decay, dt_s)
        # 4. thermal power
        power = self.nominal_power_W * ((1.0 - self.decay.total) * n_new + float(d_new.sum()))
        # 5. core thermal nodes
        fuel, mod = self.thermal.step(state.fuel_K, state.moderator_K, power, flow, t_in, dt_s)
        return dataclasses.replace(
            state,
            time_s=state.time_s + dt_s,
            n=n_new,
            precursors=tuple(float(v) for v in c_new),
            decay=tuple(float(v) for v in d_new),
            fuel_K=fuel,
            moderator_K=mod,
            core_inlet_K=t_in,
            core_flow_kg_s=flow,
            rod_insertion=insertion,
            rho_rods=rho.rods,
            rho_doppler=rho.doppler,
            rho_moderator=rho.moderator,
            thermal_power_W=power,
            events=(),
        )


def _move(x: float, target: float, max_step: float) -> float:
    if abs(target - x) <= max_step:
        return target
    return x + max_step if target > x else x - max_step


def _with_event(state: PlantState, text: str) -> PlantState:
    return dataclasses.replace(state, events=(*state.events, text))
