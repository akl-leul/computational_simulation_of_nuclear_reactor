"""Plant configuration (pydantic, frozen, SI units, temperatures in K).

The reference file is ``configs/plant/generic_4loop_pwr.toml``. Each value there carries a source
comment, and the team must verify every one (see the file header). Derived values (rod count,
average linear heat rate, flow per rod, masses) are computed here from the inputs, never typed
in.

*Generic educational PWR — simplified model — not for operator training or safety analysis.*

Owner: Mulisa T. Chali (structure) · Geleta S. Jarso (core, kinetics) · Imran N. Abajebal (RCS).
"""

from __future__ import annotations

import math
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from radtherm.physics.saturation import saturation_temperature_K
from radtherm.utils.exceptions import PlantConfigError
from radtherm.utils.paths import configs_dir

__all__ = [
    "PCM",
    "AnnunciatorConfig",
    "ControlConfig",
    "CoolantConstants",
    "CoreConfig",
    "CoreThermalConfig",
    "DecayHeatConfig",
    "FeedbackConfig",
    "FeedwaterConfig",
    "HotChannelConfig",
    "KineticsConfig",
    "PlantConfig",
    "PressurizerConfig",
    "ProtectionConfig",
    "PumpConfig",
    "RcsConfig",
    "RodBank",
    "RuntimeConfig",
    "SteamDumpConfig",
    "SteamGeneratorConfig",
    "TurbineConfig",
    "default_plant_path",
    "load_plant_config",
]

PCM = 1.0e-5
"""One per-cent-mille of reactivity (Δk/k)."""

PLANT_CONFIG_DIR = "plant"
DEFAULT_PLANT_FILE = "generic_4loop_pwr.toml"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", validate_default=True)


class CoreConfig(_Model):
    """Core power, layout and rod geometry (rod geometry equals ``pwr_reference``)."""

    thermal_power_W: float = Field(gt=0.0)
    assemblies: int = Field(gt=0)
    fuel_rods_per_assembly: int = Field(gt=0)
    fuel_radius_m: float = Field(gt=0.0)
    clad_inner_radius_m: float = Field(gt=0.0)
    clad_outer_radius_m: float = Field(gt=0.0)
    rod_pitch_m: float = Field(gt=0.0)
    heated_length_m: float = Field(gt=0.0)
    bypass_fraction: float = Field(ge=0.0, lt=0.5)

    @model_validator(mode="after")
    def _check_geometry(self) -> Self:
        if not self.fuel_radius_m < self.clad_inner_radius_m < self.clad_outer_radius_m:
            raise ValueError("radii must satisfy fuel < clad inner < clad outer")
        if self.rod_pitch_m <= 2.0 * self.clad_outer_radius_m:
            raise ValueError("rod pitch must exceed the cladding outer diameter")
        return self

    @property
    def fuel_rods(self) -> int:
        """Total number of fuel rods."""
        return self.assemblies * self.fuel_rods_per_assembly

    @property
    def average_linear_heat_rate_W_m(self) -> float:
        """q'_avg = Q / (N_rods L) (derived)."""
        return self.thermal_power_W / (self.fuel_rods * self.heated_length_m)

    @property
    def fuel_volume_m3(self) -> float:
        """Total pellet volume N π R_f² L."""
        return self.fuel_rods * math.pi * self.fuel_radius_m**2 * self.heated_length_m

    @property
    def coolant_volume_m3(self) -> float:
        """Core coolant volume N (p² − π r_co²) L (active height only)."""
        area = self.rod_pitch_m**2 - math.pi * self.clad_outer_radius_m**2
        return self.fuel_rods * area * self.heated_length_m


class KineticsConfig(_Model):
    """Delayed-neutron data (eq. P1–P2)."""

    groups: Literal["six", "one"] = "six"
    beta_i: tuple[float, ...] = Field(min_length=1)
    lambda_i_per_s: tuple[float, ...] = Field(min_length=1)
    generation_time_s: float = Field(gt=0.0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if len(self.beta_i) != len(self.lambda_i_per_s):
            raise ValueError("beta_i and lambda_i_per_s must have the same length")
        if any(b <= 0.0 for b in self.beta_i) or any(lam <= 0.0 for lam in self.lambda_i_per_s):
            raise ValueError("beta_i and lambda_i_per_s must be > 0")
        if sum(self.beta_i) >= 1.0:
            raise ValueError("total beta must be < 1")
        return self

    @property
    def beta(self) -> float:
        """Total delayed-neutron fraction β."""
        return float(sum(self.beta_i))

    @property
    def one_group_lambda_per_s(self) -> float:
        """Effective one-group decay constant λ = β / Σ(β_i/λ_i)."""
        pairs = zip(self.beta_i, self.lambda_i_per_s, strict=True)
        return self.beta / sum(b / lam for b, lam in pairs)

    def active(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """(β_i, λ_i) of the selected model (six groups, or the one-group equivalent)."""
        if self.groups == "one":
            return (self.beta,), (self.one_group_lambda_per_s,)
        return self.beta_i, self.lambda_i_per_s


class FeedbackConfig(_Model):
    """Temperature reactivity coefficients (eq. P3), in pcm/K; must be ≤ 0 (stable core)."""

    doppler_pcm_per_K: float = Field(le=0.0)
    moderator_pcm_per_K: float = Field(le=0.0)


class RodBank(_Model):
    """One rod bank: integral worth (pcm), initial insertion fraction, role and speed."""

    name: str = Field(min_length=1)
    worth_pcm: float = Field(gt=0.0)
    initial_insertion: float = Field(ge=0.0, le=1.0)
    role: Literal["control", "shutdown"]
    speed_fraction_per_s: float = Field(gt=0.0)


class DecayHeatConfig(_Model):
    """Decay heat (eq. P4): exponential groups fitted to a correlation.

    Way–Wigner, infinite operation: P_d/P_0 = A t^−a (t in s). The group decay constants are a
    fixed log-spaced grid; the amplitudes are fitted (non-negative least squares) at start-up.
    """

    correlation: Literal["way_wigner"] = "way_wigner"
    coefficient: float = Field(gt=0.0)
    exponent: float = Field(gt=0.0, lt=1.0)
    group_lambdas_per_s: tuple[float, ...] = Field(min_length=2)
    fit_window_s: tuple[float, float]

    @model_validator(mode="after")
    def _check(self) -> Self:
        lo, hi = self.fit_window_s
        if not 0.0 < lo < hi:
            raise ValueError("fit_window_s must be (t_min, t_max) with 0 < t_min < t_max")
        if any(lam <= 0.0 for lam in self.group_lambdas_per_s):
            raise ValueError("group decay constants must be > 0")
        return self


class CoolantConstants(_Model):
    """Lumped primary-coolant properties (constant, = ``pwr_reference``)."""

    density_kg_m3: float = Field(gt=0.0)
    specific_heat_J_kgK: float = Field(gt=0.0)


class CoreThermalConfig(_Model):
    """Lumped fuel and moderator nodes (eq. P5–P6)."""

    fuel_density_kg_m3: float = Field(gt=0.0)
    fuel_specific_heat_J_kgK: float = Field(gt=0.0)
    average_fuel_temperature_full_power_K: float = Field(gt=0.0)


class HotChannelConfig(_Model):
    """Hot-rod adapter: peaking factor, chunk length and the v1 preset it starts from."""

    enthalpy_rise_factor: float = Field(ge=1.0)
    chunk_s: float = Field(gt=0.0)
    time_step_s: float = Field(gt=0.0)
    base_preset: str = Field(min_length=1)


class ProtectionConfig(_Model):
    """Simplified reactor protection: rod drop, trip setpoints, delay and permissive."""

    rod_drop_time_s: float = Field(gt=0.0)
    high_flux_fraction: float = Field(gt=1.0)
    high_pressure_Pa: float = Field(gt=0.0)
    low_pressure_Pa: float = Field(gt=0.0)
    low_flow_fraction: float = Field(gt=0.0, lt=1.0)
    high_average_temperature_K: float = Field(gt=0.0)
    otdt_k1: float = Field(gt=1.0)
    otdt_k2_per_K: float = Field(ge=0.0)
    otdt_k3_per_Pa: float = Field(ge=0.0)
    permissive_power_fraction: float = Field(gt=0.0, lt=1.0)
    signal_delay_s: float = Field(ge=0.0)


class ControlConfig(_Model):
    """Automatic rod and pressurizer-pressure control."""

    rod_deadband_K: float = Field(ge=0.0)
    rod_full_speed_error_K: float = Field(gt=0.0)
    heater_band_Pa: float = Field(gt=0.0)
    spray_start_Pa: float = Field(ge=0.0)
    spray_full_Pa: float = Field(gt=0.0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.rod_full_speed_error_K <= self.rod_deadband_K:
            raise ValueError("the rod full-speed error must exceed the deadband")
        if self.spray_full_Pa <= self.spray_start_Pa:
            raise ValueError("the spray must be full above where it starts")
        return self


class AnnunciatorConfig(_Model):
    """Warning thresholds of the annunciator (trip windows use the protection setpoints)."""

    pressure_deviation_Pa: float = Field(gt=0.0)
    pressurizer_level_high: float = Field(gt=0.0, lt=1.0)
    pressurizer_level_low: float = Field(gt=0.0, lt=1.0)
    sg_level_deviation: float = Field(gt=0.0)
    average_temperature_deviation_K: float = Field(gt=0.0)


class RuntimeConfig(_Model):
    """Fixed physics step and the trend buffer."""

    time_step_s: float = Field(gt=0.0)
    trend_interval_s: float = Field(gt=0.0)
    trend_buffer_s: float = Field(gt=0.0)


class RcsConfig(_Model):
    """Reactor coolant system nodes (M3, eq. P5–P6 extended to the loops).

    Coolant masses of the well-mixed nodes: upper plenum and downcomer (with the lower plenum)
    are shared; hot leg, SG primary (split into an inlet and an outlet node) and cold leg (with
    the pump and crossover leg) are per loop. Thermal expansion only drives the pressurizer surge.
    """

    upper_plenum_mass_kg: float = Field(gt=0.0)
    downcomer_mass_kg: float = Field(gt=0.0)
    hot_leg_mass_kg: float = Field(gt=0.0)
    sg_primary_mass_kg: float = Field(gt=0.0)
    cold_leg_mass_kg: float = Field(gt=0.0)
    thermal_expansion_per_K: float = Field(gt=0.0, lt=0.1)


class PumpConfig(_Model):
    """Reactor coolant pumps (eq. P7–P8)."""

    coastdown_time_constant_s: float = Field(gt=0.0)
    start_time_s: float = Field(gt=0.0)
    natural_circulation_fraction: float = Field(ge=0.0, lt=0.5)


class PressurizerConfig(_Model):
    """Lumped saturated pressurizer (eq. P9)."""

    volume_m3: float = Field(gt=0.0)
    initial_level_fraction: float = Field(gt=0.0, lt=1.0)
    liquid_density_kg_m3: float = Field(gt=0.0)
    liquid_specific_heat_J_kgK: float = Field(gt=0.0)
    steam_density_kg_m3: float = Field(gt=0.0)
    latent_heat_J_kg: float = Field(gt=0.0)
    heat_loss_W: float = Field(ge=0.0)
    max_heater_W: float = Field(gt=0.0)
    max_spray_kg_s: float = Field(gt=0.0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.heat_loss_W > self.max_heater_W:
            raise ValueError("the heaters must be able to cover the heat loss")
        if self.steam_density_kg_m3 >= self.liquid_density_kg_m3:
            raise ValueError("the steam must be lighter than the liquid")
        return self


class SteamGeneratorConfig(_Model):
    """U-tube steam generators: lumped saturated secondary (eq. P10), one per loop."""

    full_power_steam_pressure_Pa: float = Field(gt=0.0)
    latent_heat_J_kg: float = Field(gt=0.0)
    water_mass_kg: float = Field(gt=0.0)
    water_specific_heat_J_kgK: float = Field(gt=0.0)
    metal_heat_capacity_J_K: float = Field(ge=0.0)
    nominal_level_fraction: float = Field(gt=0.0, lt=1.0)
    level_span_kg: float = Field(gt=0.0)
    swell_gain: float = Field(ge=0.0)
    swell_time_constant_s: float = Field(gt=0.0)
    no_load_average_temperature_K: float = Field(gt=0.0)


class TurbineConfig(_Model):
    """Turbine-generator and condenser (eq. P11–P12)."""

    efficiency: float = Field(gt=0.0, lt=1.0)
    load_ramp_per_min: float = Field(gt=0.0)
    governor_gain_per_s: float = Field(gt=0.0)
    trip_closing_time_s: float = Field(gt=0.0)
    rotor_coastdown_time_constant_s: float = Field(gt=0.0)


class FeedwaterConfig(_Model):
    """Feedwater: temperature and the PI level controller (one per SG)."""

    temperature_K: float = Field(gt=0.0)
    level_gain_kg_s: float = Field(ge=0.0)
    level_integral_kg_s2: float = Field(ge=0.0)
    max_flow_fraction: float = Field(gt=1.0)


class SteamDumpConfig(_Model):
    """Steam dump / relief: proportional above an opening pressure (removes decay heat)."""

    opening_pressure_Pa: float = Field(gt=0.0)
    proportional_band_Pa: float = Field(gt=0.0)
    capacity_fraction: float = Field(gt=0.0, le=1.0)


class PlantConfig(_Model):
    """The whole plant."""

    name: str
    pressure_Pa: float = Field(gt=0.0)
    cold_leg_temperature_K: float = Field(gt=0.0)
    total_rcs_flow_kg_s: float = Field(gt=0.0)
    loops: int = Field(ge=1)
    core: CoreConfig
    kinetics: KineticsConfig
    feedback: FeedbackConfig
    rod_banks: tuple[RodBank, ...] = Field(min_length=1)
    decay_heat: DecayHeatConfig
    coolant: CoolantConstants
    core_thermal: CoreThermalConfig
    hot_channel: HotChannelConfig
    protection: ProtectionConfig
    runtime: RuntimeConfig
    rcs: RcsConfig
    pumps: PumpConfig
    pressurizer: PressurizerConfig
    steam_generators: SteamGeneratorConfig
    turbine: TurbineConfig
    feedwater: FeedwaterConfig
    steam_dump: SteamDumpConfig
    control: ControlConfig
    annunciator: AnnunciatorConfig

    @model_validator(mode="after")
    def _check_plant(self) -> Self:
        problems = []
        t_sat = saturation_temperature_K(self.pressure_Pa)
        if self.cold_leg_temperature_K >= t_sat:
            problems.append(
                f"cold_leg_temperature_K = {self.cold_leg_temperature_K} K must be below "
                f"T_sat = {t_sat:.2f} K at {self.pressure_Pa / 1e6:.4g} MPa"
            )
        elif self.core_outlet_temperature_K() >= t_sat:
            problems.append(
                f"the core outlet ({self.core_outlet_temperature_K():.2f} K) reaches T_sat "
                f"({t_sat:.2f} K): boiling is outside the plant model"
            )
        if self.core_thermal.average_fuel_temperature_full_power_K <= self.cold_leg_temperature_K:
            problems.append("the full-power fuel temperature must exceed the cold-leg temperature")
        names = [b.name for b in self.rod_banks]
        if len(set(names)) != len(names):
            problems.append("rod bank names must be unique")
        if self.runtime.time_step_s > self.hot_channel.chunk_s:
            problems.append("the hot-rod chunk must be at least one plant time step")
        sg = self.steam_generators
        t_s = saturation_temperature_K(sg.full_power_steam_pressure_Pa)
        if t_s >= self.cold_leg_temperature_K:
            problems.append(
                f"full-power steam temperature T_sat = {t_s:.2f} K must be below the cold leg"
            )
        if self.feedwater.temperature_K >= t_s:
            problems.append("the feedwater must be subcooled at the full-power steam pressure")
        t_avg_100 = 0.5 * (self.cold_leg_temperature_K + self.vessel_outlet_temperature_K())
        if not sg.no_load_average_temperature_K < t_avg_100:
            problems.append("the no-load T_avg must be below the full-power T_avg")
        if self.steam_dump.opening_pressure_Pa <= sg.full_power_steam_pressure_Pa:
            problems.append("the steam dump must open above the full-power steam pressure")
        pr = self.protection
        if not pr.low_pressure_Pa < self.pressure_Pa < pr.high_pressure_Pa:
            problems.append("the pressure trips must lie on both sides of the nominal pressure")
        if pr.high_average_temperature_K <= t_avg_100:
            problems.append("the high-T_avg trip must lie above the full-power T_avg")
        if problems:
            raise ValueError("\n".join(problems))
        return self

    # -- derived values ---------------------------------------------------------------------
    @property
    def core_flow_kg_s(self) -> float:
        """Flow through the heated core, W (1 − bypass)."""
        return self.total_rcs_flow_kg_s * (1.0 - self.core.bypass_fraction)

    @property
    def flow_per_rod_kg_s(self) -> float:
        """Core flow per fuel rod (one subchannel per rod)."""
        return self.core_flow_kg_s / self.core.fuel_rods

    def core_outlet_temperature_K(self, power_fraction: float = 1.0) -> float:
        """Energy balance T_out = T_in + P / (W_core c_p)."""
        return self.cold_leg_temperature_K + power_fraction * self.core.thermal_power_W / (
            self.core_flow_kg_s * self.coolant.specific_heat_J_kgK
        )

    def vessel_outlet_temperature_K(self) -> float:
        """Hot leg after mixing with the bypass: T_in + P / (W_total c_p)."""
        return self.cold_leg_temperature_K + self.core.thermal_power_W / (
            self.total_rcs_flow_kg_s * self.coolant.specific_heat_J_kgK
        )

    @property
    def loop_flow_kg_s(self) -> float:
        """Nominal flow of one loop."""
        return self.total_rcs_flow_kg_s / self.loops

    def average_temperature_program_K(self, load_fraction: float) -> float:
        """T_avg,ref: linear from the no-load value to the full-power loop average."""
        t_100 = 0.5 * (self.cold_leg_temperature_K + self.vessel_outlet_temperature_K())
        t_0 = self.steam_generators.no_load_average_temperature_K
        return t_0 + load_fraction * (t_100 - t_0)

    @property
    def fuel_heat_capacity_J_K(self) -> float:
        """M_f c_f of the whole core."""
        ct = self.core_thermal
        return self.core.fuel_volume_m3 * ct.fuel_density_kg_m3 * ct.fuel_specific_heat_J_kgK

    @property
    def moderator_heat_capacity_J_K(self) -> float:
        """M_m c_m of the core coolant."""
        c = self.coolant
        return self.core.coolant_volume_m3 * c.density_kg_m3 * c.specific_heat_J_kgK

    @property
    def fuel_to_moderator_resistance_K_W(self) -> float:
        """R_fm from the full-power temperatures: (T_f0 − T_m0) / P_0."""
        t_m0 = 0.5 * (self.cold_leg_temperature_K + self.core_outlet_temperature_K())
        dt = self.core_thermal.average_fuel_temperature_full_power_K - t_m0
        if dt <= 0.0:
            raise PlantConfigError(
                "the full-power fuel temperature must exceed the average moderator temperature",
                problems=(f"T_f0 − T_m0 = {dt:.2f} K",),
            )
        return dt / self.core.thermal_power_W


def default_plant_path() -> Path:
    """The bundled reference plant file."""
    return configs_dir() / PLANT_CONFIG_DIR / DEFAULT_PLANT_FILE


def _problems(exc: ValidationError) -> list[str]:
    lines: list[str] = []
    for err in exc.errors(include_url=False):
        where = ".".join(str(p) for p in err["loc"]) or "plant"
        message = str(err["msg"]).removeprefix("Value error, ")
        lines.extend(f"{where}: {part.strip()}" for part in message.splitlines() if part.strip())
    return lines


def parse_plant_config(data: Mapping[str, Any], *, source: str | None = None) -> PlantConfig:
    """Validate a parsed mapping.

    Raises:
        PlantConfigError: With one problem per violation.
    """
    try:
        return PlantConfig.model_validate(data)
    except ValidationError as exc:
        problems = _problems(exc)
        origin = f" in {source}" if source else ""
        raise PlantConfigError(
            f"Invalid plant configuration{origin} ({len(problems)} problem(s))", problems=problems
        ) from exc


def load_plant_config(path: Path | str | None = None) -> PlantConfig:
    """Read and validate a plant TOML (default: the reference plant).

    Raises:
        PlantConfigError: If the file cannot be read, is not TOML, or is invalid.
    """
    file = Path(path) if path is not None else default_plant_path()
    try:
        with file.open("rb") as fh:
            data = tomllib.load(fh)
    except OSError as exc:
        raise PlantConfigError(f"Cannot read plant file {file}: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise PlantConfigError(f"Invalid TOML in {file}: {exc}") from exc
    return parse_plant_config(data, source=str(file))
