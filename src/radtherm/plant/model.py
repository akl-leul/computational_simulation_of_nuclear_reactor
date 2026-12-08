"""The plant model: initial state, command application and one fixed physics step.

Integrator (PLAN §4.6): fixed-step, linearly implicit backward Euler with operator splitting.
Within a step:

1. rod banks move toward their targets (end-of-step positions);
2. reactivity from the new rod positions and the start-of-step temperatures (feedback lagged
   one step, as the v1 transient solver lags properties);
3. point kinetics (implicit, exact elimination), then the decay-heat groups (implicit);
4. thermal power P = P_0 [(1 − Σ a_j) n + Σ D_j];
5. pump flows (implicit, exact);
6. all primary thermal nodes in one implicit linear solve, with the SG secondary temperatures
   of the start of the step;
7. pressurizer (surge from the coolant expansion of step 6);
8. steam generators, feedwater and steam dump; then the turbine-generator and condenser.

The core outlet must stay below T_sat at the pressurizer pressure: boiling is outside the model.

Owner: Mulisa T. Chali (integrator) · Geleta S. Jarso (core physics) · Imran N. Abajebal (RCS).
"""

from __future__ import annotations

import dataclasses

import numpy as np
from scipy.optimize import brentq

from radtherm.plant.annunciator import (
    ALARM_TEXT,
    acknowledge,
    alarm_conditions,
    initial_alarms,
    reset,
    update_alarms,
)
from radtherm.plant.commands import (
    AckAlarm,
    Command,
    LatchTurbine,
    MoveRodBank,
    ReactorTrip,
    ResetAlarm,
    ResetReactorTrip,
    SetExternalReactivity,
    SetFeedwater,
    SetLoadSetpoint,
    SetPressureControl,
    SetPressurizerHeaters,
    SetRodControl,
    SetSpray,
    StartRCP,
    StopRCP,
    TurbineTrip,
)
from radtherm.plant.config import PCM, PlantConfig
from radtherm.plant.control import (
    distribute_control_insertion,
    heater_power_W,
    rod_speed_per_s,
    spray_flow_kg_s,
    total_control_insertion,
)
from radtherm.plant.decay_heat import DecayGroups, decay_heat_step, fit_decay_groups
from radtherm.plant.kinetics import equilibrium_precursors, kinetics_step
from radtherm.plant.pressurizer import pressurizer_step
from radtherm.plant.protection import (
    TRIP_SIGNALS,
    trip_conditions,
    tripped_signal,
    update_timers,
)
from radtherm.plant.rcs import (
    PrimaryParameters,
    PrimaryTemperatures,
    pump_flow_step,
    sg_node_coupling,
    solve_primary,
)
from radtherm.plant.reactivity import reactivity, rod_reactivity
from radtherm.plant.secondary import SecondaryParameters, sg_step, turbine_step
from radtherm.plant.state import PlantState, PressurizerState, RcsState, SecondaryState
from radtherm.plant.water import saturation_pressure_Pa, t_sat_K
from radtherm.utils.exceptions import PlantConfigError, PlantRangeError

__all__ = ["PlantModel"]

_FULL_INSERTION = 1.0
_FIXED_POINT_ITERATIONS = 50
_FIXED_POINT_TOL_K = 1e-11


class PlantModel:
    """Stateless stepping of :class:`PlantState` for one plant configuration."""

    def __init__(self, cfg: PlantConfig, *, protection: bool = True) -> None:
        """Model of ``cfg``.

        ``protection=False`` disables the automatic trips (verification of the numerics only).
        """
        self.cfg = cfg
        self.protection = protection
        self.beta_i, self.lambda_i = cfg.kinetics.active()
        self.generation_time_s = cfg.kinetics.generation_time_s
        self.decay: DecayGroups = fit_decay_groups(cfg.decay_heat)
        self.nominal_power_W = cfg.core.thermal_power_W
        self.fuel_ref_K = cfg.core_thermal.average_fuel_temperature_full_power_K
        self.moderator_ref_K = 0.5 * (cfg.cold_leg_temperature_K + cfg.core_outlet_temperature_K())
        self.bank_names = tuple(b.name for b in cfg.rod_banks)
        self.normal_speed = tuple(b.speed_fraction_per_s for b in cfg.rod_banks)
        self.trip_speed = _FULL_INSERTION / cfg.protection.rod_drop_time_s
        self.control_banks = tuple(i for i, b in enumerate(cfg.rod_banks) if b.role == "control")
        self.control_speed = min(cfg.rod_banks[i].speed_fraction_per_s for i in self.control_banks)
        self.loops = cfg.loops
        cp = cfg.coolant.specific_heat_J_kgK
        # calibrate the SG conductance on the full-power steady state
        p_s100 = cfg.steam_generators.full_power_steam_pressure_Pa
        self.steam_100_K = t_sat_K(p_s100)
        _, x = sg_node_coupling(
            cfg.vessel_outlet_temperature_K(), cfg.cold_leg_temperature_K, self.steam_100_K
        )
        self.sg_x = x
        self.primary = PrimaryParameters.from_config(cfg, x * cfg.loop_flow_kg_s * cp)
        sg = cfg.steam_generators
        h_100 = sg.latent_heat_J_kg + sg.water_specific_heat_J_kgK * (
            self.steam_100_K - cfg.feedwater.temperature_K
        )
        self.secondary = SecondaryParameters.from_config(
            cfg, self.nominal_power_W / self.loops / h_100, p_s100
        )
        self._reference_temps = self._steady_temperatures(1.0, 1.0).vector()

    # -- steady states ------------------------------------------------------------------------
    def _steady_temperatures(self, f: float, load: float | None) -> PrimaryTemperatures:
        """Steady node temperatures at power ``f``.

        On the T_avg program at ``load``; or, with ``load`` None (turbine off line), set by the
        steam dump pressure.
        """
        cfg = self.cfg
        cp = cfg.coolant.specific_heat_J_kgK
        q = f * self.nominal_power_W
        d_loop = q / (cfg.total_rcs_flow_kg_s * cp)
        x = self.sg_x
        if load is not None:
            t_avg = cfg.average_temperature_program_K(load)
        else:
            sp = self.secondary
            t_s = self.steam_100_K
            for _ in range(_FIXED_POINT_ITERATIONS):  # dump pressure ↔ steam enthalpy
                m_out = q / self.loops / sp.steam_enthalpy_above_feed_J_kg(t_s)
                if m_out > sp.dump_capacity_kg_s:
                    raise PlantRangeError(f"the steam dump cannot take {100 * f:.0f} % power")
                t_new = t_sat_K(
                    sp.dump_opening_Pa + sp.dump_band_Pa * m_out / sp.dump_capacity_kg_s
                )
                if abs(t_new - t_s) < _FIXED_POINT_TOL_K:
                    t_s = t_new
                    break
                t_s = t_new
            t_avg = t_s + d_loop / (x * (2.0 + x)) + 0.5 * d_loop
        t_hl, t_cl = t_avg + 0.5 * d_loop, t_avg - 0.5 * d_loop
        t_out = t_cl + q / (cfg.core_flow_kg_s * cp)
        t_m = 0.5 * (t_cl + t_out)
        t_f = t_m + q * cfg.fuel_to_moderator_resistance_K_W
        t1 = (t_hl + (1.0 + x) * t_cl) / (2.0 + x)
        n = self.loops
        return PrimaryTemperatures(
            t_f, t_m, t_hl, t_cl, (t_hl,) * n, (t1,) * n, (t_cl,) * n, (t_cl,) * n
        )

    def steam_temperature_K(self, temps: PrimaryTemperatures) -> float:
        """Steady secondary T_s behind loop 1 (from its SG inlet node and cold leg)."""
        x = self.sg_x
        return ((1.0 + x) * temps.cold_leg_K[0] - temps.sg_inlet_K[0]) / x

    def coolant_inventory_kg(self, state: PlantState) -> float:
        """RCS + pressurizer water mass, M_i [1 − β (T_i − T_i,0)] summed + the pressurizer liquid.

        The reference T_i,0 is the full-power steady state; the sum is constant (PV10).
        """
        m = np.asarray(self.primary.node_masses_kg)
        t = _temps(state).vector()
        beta = self.cfg.rcs.thermal_expansion_per_K
        rcs = float(np.sum(m * (1.0 - beta * (t - self._reference_temps))))
        return rcs + state.pressurizer.liquid_mass_kg

    def coolant_energy_J(self, state: PlantState) -> float:
        """Σ C_i T_i of all primary nodes (fuel included), J (constant c_p, reference 0 K)."""
        return float(np.sum(self.primary.capacities_J_K * _temps(state).vector()))

    def _critical_insertion(self, feedback: float) -> tuple[float, ...]:
        """Bank positions whose rod reactivity cancels ``feedback`` (the power defect).

        The control banks move in their insertion sequence from the reference positions, as
        the auto rods would; beyond their range the rest is left to ρ_ext (boron, simplified).
        """
        ref = tuple(b.initial_insertion for b in self.cfg.rod_banks)
        if feedback <= 0.0 or not self.control_banks:
            return ref
        n_ctl = len(self.control_banks)

        def positions(x: float) -> tuple[float, ...]:
            out = list(ref)
            for i, xi in zip(
                self.control_banks, distribute_control_insertion(x, n_ctl), strict=True
            ):
                out[i] = xi
            return tuple(out)

        def residual(x: float) -> float:
            return rod_reactivity(self.cfg.rod_banks, positions(x)) + feedback

        x0 = total_control_insertion([ref[i] for i in self.control_banks])
        if residual(float(n_ctl)) > 0.0:
            return positions(float(n_ctl))
        return positions(float(brentq(residual, x0, float(n_ctl), xtol=1e-13)))

    def reference_average_K(self, state: PlantState) -> float:
        """T_ref of the T_avg program at the turbine load (no-load value when off line)."""
        sec = state.secondary
        load = 0.0 if sec.turbine_tripped else sec.turbine_input_W / self.nominal_power_W
        return self.cfg.average_temperature_program_K(min(max(load, 0.0), 1.0))

    def control_insertion(self, state: PlantState) -> float:
        """X = Σ insertions of the control banks."""
        return total_control_insertion([state.rod_insertion[i] for i in self.control_banks])

    def initial_state(
        self,
        power_fraction: float = 1.0,
        *,
        turbine_online: bool = True,
        rod_auto: bool = False,
    ) -> PlantState:
        """Steady state at ``power_fraction`` (0 < f ≤ 1), critical.

        On line, T_avg is on the program; off line (hot standby, start-up), the turbine is
        tripped and the steam dump takes the steam, which sets the SG pressure. Precursors and
        decay heat are saturated at the power level (PV4). The control banks start where they
        cancel the power defect (the feedback reactivity of the temperatures below full power),
        as the auto rods leave them after a load reduction; ρ_ext (standing in for the boron
        adjustment of a real plant) takes what the banks cannot.

        Raises:
            PlantConfigError: If the fraction is outside (0, 1].
            PlantRangeError: If the steady state is outside the model (steam dump would have to
                take more than the steam).
        """
        f = power_fraction
        if not 0.0 < f <= 1.0:
            raise PlantConfigError(f"initial power fraction {f} must be within (0, 1]")
        cfg = self.cfg
        n_loops = self.loops
        temps = self._steady_temperatures(f, f if turbine_online else None)
        t_s = self.steam_temperature_K(temps)
        p_s = (
            cfg.steam_generators.full_power_steam_pressure_Pa
            if f == 1.0 and turbine_online
            else (saturation_pressure_Pa(t_s))
        )
        sp = self.secondary
        h = sp.steam_enthalpy_above_feed_J_kg(t_s)
        m_out = f * self.nominal_power_W / n_loops / h
        m_dump = sp.dump_flow_kg_s(p_s)
        m_turb = m_out - m_dump if turbine_online else 0.0
        valve = m_turb / (sp.valve_coefficient_kg_s_Pa * p_s)
        if m_turb < 0.0 or valve > 1.0:
            raise PlantRangeError(f"no steady state at {100 * f:.0f} % power in the model")
        electric = sp.efficiency * n_loops * m_turb * h
        load = electric / sp.electric_100_W
        c0 = equilibrium_precursors(f, self.beta_i, self.lambda_i, self.generation_time_s)
        fb = cfg.feedback
        rho_d = fb.doppler_pcm_per_K * PCM * (temps.fuel_K - self.fuel_ref_K)
        rho_m = fb.moderator_pcm_per_K * PCM * (temps.moderator_K - self.moderator_ref_K)
        insertion = self._critical_insertion(rho_d + rho_m)
        rho_rods = rod_reactivity(cfg.rod_banks, insertion)
        pz = cfg.pressurizer
        q_sg = f * self.nominal_power_W / n_loops
        state = PlantState(
            time_s=0.0,
            n=f,
            precursors=tuple(float(v) for v in c0),
            decay=tuple(float(v) * f for v in self.decay.amplitudes),
            fuel_K=temps.fuel_K,
            moderator_K=temps.moderator_K,
            core_inlet_K=temps.downcomer_K,
            core_flow_kg_s=cfg.core_flow_kg_s,
            rod_insertion=insertion,
            rod_target=insertion,
            rod_speed_per_s=self.normal_speed,
            rho_rods=rho_rods,
            rho_doppler=rho_d,
            rho_moderator=rho_m,
            rho_external=-(rho_rods + rho_d + rho_m),
            thermal_power_W=f * self.nominal_power_W,
            nominal_power_W=self.nominal_power_W,
            rcs=RcsState(
                upper_plenum_K=temps.upper_plenum_K,
                hot_leg_K=temps.hot_leg_K,
                sg_inlet_K=temps.sg_inlet_K,
                sg_outlet_K=temps.sg_outlet_K,
                cold_leg_K=temps.cold_leg_K,
                loop_flow_kg_s=(cfg.loop_flow_kg_s,) * n_loops,
                pump_speed=(1.0,) * n_loops,
                pump_running=(True,) * n_loops,
                sg_heat_W=(q_sg,) * n_loops,
            ),
            pressurizer=PressurizerState(
                pressure_Pa=cfg.pressure_Pa,
                liquid_mass_kg=pz.initial_level_fraction * pz.volume_m3 * pz.liquid_density_kg_m3,
                level_fraction=pz.initial_level_fraction,
                heater_W=pz.heat_loss_W,
                spray_kg_s=0.0,
                surge_kg_s=0.0,
            ),
            secondary=SecondaryState(
                steam_pressure_Pa=(p_s,) * n_loops,
                water_kg=(cfg.steam_generators.water_mass_kg,) * n_loops,
                swell_lag=(m_out / sp.steam_flow_100_kg_s,) * n_loops,
                level_fraction=(sp.level_nominal,) * n_loops,
                turbine_flow_kg_s=(m_turb,) * n_loops,
                dump_flow_kg_s=(m_dump,) * n_loops,
                feed_flow_kg_s=(m_out,) * n_loops,
                feed_integral_kg_s=(0.0,) * n_loops,
                feed_auto=(True,) * n_loops,
                feed_manual_kg_s=(m_out,) * n_loops,
                valve=valve,
                load_setpoint=load,
                load_reference=load,
                turbine_input_W=n_loops * m_turb * h,
                electric_W=electric,
                condenser_W=n_loops * m_turb * h - electric + n_loops * m_dump * h,
                turbine_speed=1.0 if turbine_online else 0.0,
                turbine_tripped=not turbine_online,
            ),
            rod_auto=rod_auto,
            trip_timers=(0.0,) * len(TRIP_SIGNALS),
        )
        trips = trip_conditions(state, cfg)
        conditions = alarm_conditions(state, cfg, trips, self.reference_average_K(state))
        return dataclasses.replace(state, alarms=initial_alarms(conditions))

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

    def loop_index(self, number: int) -> int:
        """0-based index of loop / SG ``number`` (1-based).

        Raises:
            PlantConfigError: If there is no such loop.
        """
        if not 1 <= number <= self.loops:
            raise PlantConfigError(f"no loop {number}: the plant has loops 1 … {self.loops}")
        return number - 1

    def apply(self, state: PlantState, command: Command) -> PlantState:
        """The state after a plant command (time-control commands are the runtime's)."""
        if isinstance(command, MoveRodBank):
            if state.tripped:
                return _with_event(state, f"ignored while tripped: {command.describe()}")
            i = self.bank_index(command.bank)
            if state.rod_auto and i in self.control_banks:
                return _with_event(state, f"ignored in auto rod control: {command.describe()}")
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
        if isinstance(command, StartRCP | StopRCP):
            k = self.loop_index(command.loop)
            running = list(state.rcs.pump_running)
            running[k] = isinstance(command, StartRCP)
            rcs = dataclasses.replace(state.rcs, pump_running=tuple(running))
            return dataclasses.replace(_with_event(state, command.describe()), rcs=rcs)
        if isinstance(command, SetFeedwater):
            k = self.loop_index(command.sg)
            sec = state.secondary
            auto = list(sec.feed_auto)
            manual = list(sec.feed_manual_kg_s)
            integral = list(sec.feed_integral_kg_s)
            auto[k] = command.auto
            manual[k] = min(max(command.flow_kg_s, 0.0), self.secondary.feed_max_kg_s)
            if command.auto:  # bumpless: the PI starts from the present flow
                integral[k] = (
                    sec.feed_flow_kg_s[k] - sec.turbine_flow_kg_s[k] - (sec.dump_flow_kg_s[k])
                )
            sec = dataclasses.replace(
                sec,
                feed_auto=tuple(auto),
                feed_manual_kg_s=tuple(manual),
                feed_integral_kg_s=tuple(integral),
            )
            return dataclasses.replace(_with_event(state, command.describe()), secondary=sec)
        if isinstance(command, SetLoadSetpoint):
            sec = dataclasses.replace(state.secondary, load_setpoint=command.fraction)
            return dataclasses.replace(_with_event(state, command.describe()), secondary=sec)
        if isinstance(command, TurbineTrip):
            if state.secondary.turbine_tripped:
                return state
            sec = dataclasses.replace(state.secondary, turbine_tripped=True)
            return dataclasses.replace(_with_event(state, command.describe()), secondary=sec)
        if isinstance(command, SetRodControl):
            return dataclasses.replace(
                _with_event(state, command.describe()), rod_auto=command.auto
            )
        if isinstance(command, SetPressureControl):
            return dataclasses.replace(
                _with_event(state, command.describe()), pressure_auto=command.auto
            )
        if isinstance(command, LatchTurbine):
            if not state.secondary.turbine_tripped:
                return state
            sec = dataclasses.replace(
                state.secondary,
                turbine_tripped=False,
                turbine_speed=1.0,
                load_setpoint=0.0,
                load_reference=0.0,
            )
            return dataclasses.replace(_with_event(state, command.describe()), secondary=sec)
        if isinstance(command, AckAlarm | ResetAlarm):
            try:
                fn = acknowledge if isinstance(command, AckAlarm) else reset
                alarms = fn(state.alarms, command.alarm_id)
            except KeyError:
                raise PlantConfigError(f"no annunciator window {command.alarm_id!r}") from None
            return dataclasses.replace(_with_event(state, command.describe()), alarms=alarms)
        if isinstance(command, ResetReactorTrip):
            if not state.tripped:
                return state
            if any(trip_conditions(state, self.cfg)):
                return _with_event(state, "trip reset refused: a trip signal is present")
            return dataclasses.replace(
                _with_event(state, command.describe()),
                tripped=False,
                trip_cause="",
                trip_time_s=None,
                rod_target=state.rod_insertion,
                rod_speed_per_s=self.normal_speed,
                alarms=tuple(dataclasses.replace(a, first_out=False) for a in state.alarms),
            )
        if isinstance(command, SetPressurizerHeaters | SetSpray):
            state = dataclasses.replace(state, pressure_auto=False)
            pz = self.cfg.pressurizer
            if isinstance(command, SetPressurizerHeaters):
                new = dataclasses.replace(
                    state.pressurizer, heater_W=min(max(command.power_W, 0.0), pz.max_heater_W)
                )
            else:
                new = dataclasses.replace(
                    state.pressurizer,
                    spray_kg_s=min(max(command.flow_kg_s, 0.0), pz.max_spray_kg_s),
                )
            return dataclasses.replace(_with_event(state, command.describe()), pressurizer=new)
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
    def step(self, state: PlantState, dt_s: float) -> PlantState:
        """Advance ``dt_s`` (eq. P1–P12).

        Raises:
            PlantRangeError: If the state leaves the model's range (prompt critical, negative
                power, boiling in the core, pressurizer empty or solid, SG dry).
        """
        cfg = self.cfg
        state = self._control(state, dt_s)
        # 1. rods
        insertion = tuple(
            _move(x, target, speed * dt_s)
            for x, target, speed in zip(
                state.rod_insertion, state.rod_target, state.rod_speed_per_s, strict=True
            )
        )
        # 2. reactivity (feedback from the start-of-step temperatures)
        rho = reactivity(
            cfg.rod_banks,
            insertion,
            cfg.feedback,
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
        # 5. pumps
        rcs = state.rcs
        speeds, flows = [], []
        for k in range(self.loops):
            running = rcs.pump_running[k]
            s = rcs.pump_speed[k]
            if running:
                s = min(1.0, s + dt_s / cfg.pumps.start_time_s)
            w = pump_flow_step(rcs.loop_flow_kg_s[k], s, running, self.primary, dt_s)
            if not running:
                s = min(s, w / self.primary.nominal_loop_flow_kg_s)
            speeds.append(s)
            flows.append(w)
        # 6. primary nodes
        sec = state.secondary
        steam_K = tuple(t_sat_K(p) for p in sec.steam_pressure_Pa)
        old = _temps(state)
        temps, q_sg = solve_primary(self.primary, old, power, tuple(flows), steam_K, dt_s)
        # 7. pressurizer
        beta = cfg.rcs.thermal_expansion_per_K
        surge = beta * float(
            np.sum(np.asarray(self.primary.node_masses_kg) * (temps.vector() - old.vector()))
        )
        pzs = state.pressurizer
        pz = pressurizer_step(
            cfg.pressurizer,
            pzs.pressure_Pa,
            pzs.liquid_mass_kg,
            surge,
            pzs.heater_W,
            pzs.spray_kg_s,
            temps.hot_leg_K[0],
            temps.cold_leg_K[0],
            cfg.coolant.specific_heat_J_kgK,
            dt_s,
        )
        # 8. steam generators, turbine, condenser
        sgs = [
            sg_step(
                self.secondary,
                q_sg[k],
                sec.steam_pressure_Pa[k],
                steam_K[k],
                sec.water_kg[k],
                sec.swell_lag[k],
                sec.feed_integral_kg_s[k],
                sec.feed_auto[k],
                sec.feed_manual_kg_s[k],
                sec.valve,
                dt_s,
            )
            for k in range(self.loops)
        ]
        tb = turbine_step(
            self.secondary,
            sec.valve,
            sec.load_reference,
            sec.load_setpoint,
            sec.turbine_speed,
            sec.turbine_tripped,
            tuple(g.turbine_flow_kg_s for g in sgs),
            tuple(g.dump_flow_kg_s for g in sgs),
            steam_K,
            dt_s,
        )
        core_flow = (1.0 - cfg.core.bypass_fraction) * float(sum(flows))
        t_out = 2.0 * temps.moderator_K - temps.downcomer_K
        if t_out >= t_sat_K(pz.pressure_Pa):
            raise PlantRangeError(
                f"the core outlet ({t_out:.1f} K) reached saturation: boiling is outside the "
                "plant model"
            )
        new = dataclasses.replace(
            state,
            time_s=state.time_s + dt_s,
            n=n_new,
            precursors=tuple(float(v) for v in c_new),
            decay=tuple(float(v) for v in d_new),
            fuel_K=temps.fuel_K,
            moderator_K=temps.moderator_K,
            core_inlet_K=temps.downcomer_K,
            core_flow_kg_s=core_flow,
            rod_insertion=insertion,
            rho_rods=rho.rods,
            rho_doppler=rho.doppler,
            rho_moderator=rho.moderator,
            thermal_power_W=power,
            rcs=RcsState(
                upper_plenum_K=temps.upper_plenum_K,
                hot_leg_K=temps.hot_leg_K,
                sg_inlet_K=temps.sg_inlet_K,
                sg_outlet_K=temps.sg_outlet_K,
                cold_leg_K=temps.cold_leg_K,
                loop_flow_kg_s=tuple(flows),
                pump_speed=tuple(speeds),
                pump_running=rcs.pump_running,
                sg_heat_W=q_sg,
            ),
            pressurizer=dataclasses.replace(
                pzs,
                pressure_Pa=pz.pressure_Pa,
                liquid_mass_kg=pz.liquid_mass_kg,
                level_fraction=pz.level_fraction,
                surge_kg_s=pz.surge_kg_s,
            ),
            secondary=dataclasses.replace(
                sec,
                steam_pressure_Pa=tuple(g.pressure_Pa for g in sgs),
                water_kg=tuple(g.water_kg for g in sgs),
                swell_lag=tuple(g.swell_lag for g in sgs),
                level_fraction=tuple(g.level for g in sgs),
                turbine_flow_kg_s=tuple(g.turbine_flow_kg_s for g in sgs),
                dump_flow_kg_s=tuple(g.dump_flow_kg_s for g in sgs),
                feed_flow_kg_s=tuple(g.feed_flow_kg_s for g in sgs),
                feed_integral_kg_s=tuple(g.feed_integral_kg_s for g in sgs),
                valve=tb.valve,
                load_reference=tb.load_reference,
                turbine_input_W=tb.turbine_input_W,
                electric_W=tb.electric_W,
                condenser_W=tb.condenser_W,
                turbine_speed=tb.speed,
            ),
            events=(),
        )
        return self._protect(new, dt_s)

    # -- control and protection -------------------------------------------------------------
    def _control(self, state: PlantState, dt_s: float) -> PlantState:
        """Automatic rods and pressurizer pressure, from the start-of-step state."""
        cfg = self.cfg
        if state.rod_auto and not state.tripped:
            error = state.rcs.average_K - self.reference_average_K(state)
            v = rod_speed_per_s(error, cfg.control, self.control_speed)
            if v != 0.0:
                x = self.control_insertion(state) + v * dt_s
                target = list(state.rod_target)
                for i, xi in zip(
                    self.control_banks,
                    distribute_control_insertion(x, len(self.control_banks)),
                    strict=True,
                ):
                    target[i] = xi
                state = dataclasses.replace(state, rod_target=tuple(target))
        if state.pressure_auto:
            p = state.pressurizer.pressure_Pa
            pz = dataclasses.replace(
                state.pressurizer,
                heater_W=heater_power_W(p, cfg.pressure_Pa, cfg.control, cfg.pressurizer),
                spray_kg_s=spray_flow_kg_s(p, cfg.pressure_Pa, cfg.control, cfg.pressurizer),
            )
            state = dataclasses.replace(state, pressurizer=pz)
        return state

    def _protect(self, state: PlantState, dt_s: float) -> PlantState:
        """Trip signals, the reactor ↔ turbine trip interlocks and the annunciator."""
        cfg = self.cfg
        trips = trip_conditions(state, cfg)
        if self.protection:
            timers = update_timers(state.trip_timers, trips, dt_s)
            state = dataclasses.replace(state, trip_timers=timers)
            cause = tripped_signal(timers, cfg.protection.signal_delay_s)
            if cause is not None and not state.tripped:
                state = self.trip(state, cause)
            if state.tripped and not state.secondary.turbine_tripped:
                state = self.apply(state, TurbineTrip("reactor trip"))
        conditions = alarm_conditions(state, cfg, trips, self.reference_average_K(state))
        alarms, new = update_alarms(state.alarms, conditions)
        events = (*state.events, *(f"ALARM: {ALARM_TEXT[i]}" for i in new))
        return dataclasses.replace(state, alarms=alarms, events=events)


def _temps(state: PlantState) -> PrimaryTemperatures:
    r = state.rcs
    return PrimaryTemperatures(
        state.fuel_K,
        state.moderator_K,
        r.upper_plenum_K,
        state.core_inlet_K,
        r.hot_leg_K,
        r.sg_inlet_K,
        r.sg_outlet_K,
        r.cold_leg_K,
    )


def _move(x: float, target: float, max_step: float) -> float:
    if abs(target - x) <= max_step:
        return target
    return x + max_step if target > x else x - max_step


def _with_event(state: PlantState, text: str) -> PlantState:
    return dataclasses.replace(state, events=(*state.events, text))
