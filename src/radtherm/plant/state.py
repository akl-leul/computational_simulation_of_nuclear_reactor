"""Plant state snapshots: immutable, published every physics step on the state bus.

The renderer (``plant3d``), the Qt console and the trends read these objects only. Everything a
view shows comes from here, so views and the info cards always agree.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from radtherm.plant.config import PCM

__all__ = ["HotRodStatus", "PlantState"]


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
class PlantState:
    """The whole plant at one instant (SI units, K).

    Core: relative fission power ``n``, normalised precursors, decay-heat groups, lumped fuel
    and moderator temperatures, core inlet temperature and flow, rod-bank insertion (0 out … 1
    in) with targets and speeds, external reactivity and the reactivity components.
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
    tripped: bool = False
    trip_cause: str = ""
    trip_time_s: float | None = None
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
