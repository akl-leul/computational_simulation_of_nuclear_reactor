"""Plant state snapshots: immutable, published every physics step on the state bus.

The renderer (``plant3d``), the Qt console and the trends read these objects only. Everything a
view shows comes from here, so views and the info cards always agree.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from radtherm.plant.config import PCM

__all__ = [
    "AlarmWindow",
    "HotRodStatus",
    "PlantState",
    "PressurizerState",
    "RcsState",
    "SecondaryState",
]


@dataclass(frozen=True)
class HotRodStatus:
    """Latest result of the hot-rod adapter (numbers only; fields live in the service).

    Attributes:
        time_s: Plant time the rod has been advanced to (s).
        peak_fuel_K, peak_clad_K, outlet_K: From the last completed chunk.
        frozen: True once the rod left the single-phase model; the values stay at the last
            valid chunk while the plant runs on.
        message: Why it froze ("" while valid).
    """

    time_s: float
    peak_fuel_K: float
    peak_clad_K: float
    outlet_K: float
    frozen: bool = False
    message: str = ""


@dataclass(frozen=True)
class AlarmWindow:
    """One annunciator window: condition now, latched (lit), acknowledged, first-out."""

    id: str
    active: bool = False
    latched: bool = False
    acked: bool = True
    first_out: bool = False

    @property
    def flashing(self) -> bool:
        """Lit and not acknowledged."""
        return self.latched and not self.acked


@dataclass(frozen=True)
class RcsState:
    """Reactor coolant system (per-loop tuples have one entry per loop).

    Attributes:
        upper_plenum_K: Upper plenum (vessel outlet mixing) temperature.
        hot_leg_K, sg_inlet_K, sg_outlet_K, cold_leg_K: Loop node temperatures.
        loop_flow_kg_s: Loop flows.
        pump_speed: Pump speed fractions (coasting pumps: W/W_n).
        pump_running: Whether each pump motor is on.
        sg_heat_W: Heat into each SG secondary over the last step.
    """

    upper_plenum_K: float
    hot_leg_K: tuple[float, ...]
    sg_inlet_K: tuple[float, ...]
    sg_outlet_K: tuple[float, ...]
    cold_leg_K: tuple[float, ...]
    loop_flow_kg_s: tuple[float, ...]
    pump_speed: tuple[float, ...]
    pump_running: tuple[bool, ...]
    sg_heat_W: tuple[float, ...]

    @property
    def average_K(self) -> float:
        """Loop T_avg = mean over loops of (T_hot + T_cold)/2 (the T_avg program's variable)."""
        n = len(self.hot_leg_K)
        return sum(0.5 * (h + c) for h, c in zip(self.hot_leg_K, self.cold_leg_K, strict=True)) / n

    @property
    def total_flow_kg_s(self) -> float:
        """Σ loop flows."""
        return float(sum(self.loop_flow_kg_s))


@dataclass(frozen=True)
class PressurizerState:
    """Pressurizer: pressure, liquid inventory, level, heaters, spray and the last surge."""

    pressure_Pa: float
    liquid_mass_kg: float
    level_fraction: float
    heater_W: float
    spray_kg_s: float
    surge_kg_s: float


@dataclass(frozen=True)
class SecondaryState:
    """Steam generators (per-loop tuples), turbine-generator and condenser."""

    steam_pressure_Pa: tuple[float, ...]
    water_kg: tuple[float, ...]
    swell_lag: tuple[float, ...]
    level_fraction: tuple[float, ...]
    turbine_flow_kg_s: tuple[float, ...]
    dump_flow_kg_s: tuple[float, ...]
    feed_flow_kg_s: tuple[float, ...]
    feed_integral_kg_s: tuple[float, ...]
    feed_auto: tuple[bool, ...]
    feed_manual_kg_s: tuple[float, ...]
    valve: float
    load_setpoint: float
    load_reference: float
    turbine_input_W: float
    electric_W: float
    condenser_W: float
    turbine_speed: float
    turbine_tripped: bool = False

    @property
    def steam_flow_kg_s(self) -> float:
        """Total steam to the turbine."""
        return float(sum(self.turbine_flow_kg_s))

    @property
    def steam_temperature_K(self) -> tuple[float, ...]:
        """Saturation temperature of each SG's steam (IF97, from its pressure)."""
        from radtherm.plant.water import t_sat_K

        return tuple(t_sat_K(p) for p in self.steam_pressure_Pa)


@dataclass(frozen=True)
class PlantState:
    """The whole plant at one instant (SI units, K).

    Core: relative fission power ``n``, normalised precursors, decay-heat groups, lumped fuel
    and moderator temperatures, core inlet temperature (the downcomer) and heated-core flow,
    rod-bank insertion (0 out … 1 in) with targets and speeds, external reactivity and the
    reactivity components. Then the RCS, the pressurizer and the secondary side.
    """

    time_s: float
    n: float
    precursors: tuple[float, ...]
    decay: tuple[float, ...]
    fuel_K: float
    moderator_K: float
    core_inlet_K: float
    core_flow_kg_s: float
    rod_insertion: tuple[float, ...]
    rod_target: tuple[float, ...]
    rod_speed_per_s: tuple[float, ...]
    rho_rods: float
    rho_doppler: float
    rho_moderator: float
    rho_external: float
    thermal_power_W: float
    nominal_power_W: float
    rcs: RcsState
    pressurizer: PressurizerState
    secondary: SecondaryState
    tripped: bool = False
    trip_cause: str = ""
    trip_time_s: float | None = None
    rod_auto: bool = False
    pressure_auto: bool = True
    trip_timers: tuple[float, ...] = ()
    alarms: tuple[AlarmWindow, ...] = ()
    hot_rod: HotRodStatus | None = None
    events: tuple[str, ...] = field(default=())

    # -- derived --------------------------------------------------------------------------
    @property
    def reactivity(self) -> float:
        """Total reactivity (Δk/k)."""
        return self.rho_rods + self.rho_doppler + self.rho_moderator + self.rho_external

    @property
    def reactivity_pcm(self) -> float:
        """Total reactivity in pcm."""
        return self.reactivity / PCM

    @property
    def power_fraction(self) -> float:
        """Thermal power / full power (fission + decay heat)."""
        return self.thermal_power_W / self.nominal_power_W

    @property
    def decay_heat_fraction(self) -> float:
        """Decay heat / full power."""
        return float(sum(self.decay))

    @property
    def core_outlet_K(self) -> float:
        """T_out = 2 T_m − T_in."""
        return 2.0 * self.moderator_K - self.core_inlet_K

    @property
    def average_coolant_K(self) -> float:
        """T_avg of the core coolant (= T_m)."""
        return self.moderator_K
