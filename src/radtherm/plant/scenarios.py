"""Plant scenarios: TOML files with an initial state, an event timeline and trend checks.

Every result is a *simplified educational transient* of a generic plant, not the response of
any real plant. A scenario file (``configs/plant/scenarios/*.toml``)::

    name = "Single RCP trip"
    description = "Briefing text."
    duration_s = 120.0
    record_interval_s = 1.0

    [initial]
    power_fraction = 1.0
    turbine_online = true
    rod_control = "auto"          # or "manual"

    [[events]]
    time_s = 10.0
    command = "StopRCP"
    args = { loop = 1 }

    [[checks]]
    description = "the low-flow trip ends it"
    quantity = "trip_cause"
    op = "contains"
    value = "low RCS flow"
    at_s = 20.0

A check reads one quantity (:data:`QUANTITIES`) at ``at_s``, or its ``stat`` (max / min) over
``from_s`` … ``to_s``, and compares it with ``value`` (``<``, ``>``, ``near`` within
``tolerance``, or ``contains`` for text).

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

import csv
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from radtherm.plant.commands import COMMANDS, Command
from radtherm.plant.config import PlantConfig
from radtherm.plant.model import PlantModel
from radtherm.plant.runtime import PlantRuntime
from radtherm.plant.state import PlantState
from radtherm.utils.exceptions import ExportError, PlantConfigError
from radtherm.utils.paths import configs_dir

__all__ = [
    "LABEL",
    "QUANTITIES",
    "CheckResult",
    "PlantScenario",
    "ScenarioResult",
    "list_scenarios",
    "load_scenario",
    "run_scenario",
    "scenario_dir",
    "write_scenario_result",
]

LABEL = "Simplified educational transient — generic PWR, not any real plant."
SCENARIO_DIR = "scenarios"
_TIME_EPS_S = 1e-9


def _mpa(pa: float) -> float:
    return pa / 1e6


QUANTITIES: dict[str, Callable[[PlantState, PlantModel], float | str]] = {
    "power_fraction": lambda s, m: s.power_fraction,
    "fission_fraction": lambda s, m: s.n,
    "decay_heat_fraction": lambda s, m: s.decay_heat_fraction,
    "reactivity_pcm": lambda s, m: s.reactivity_pcm,
    "fuel_K": lambda s, m: s.fuel_K,
    "core_outlet_K": lambda s, m: s.core_outlet_K,
    "average_temperature_K": lambda s, m: s.rcs.average_K,
    "tavg_error_K": lambda s, m: s.rcs.average_K - m.reference_average_K(s),
    "min_loop_flow_fraction": lambda s, m: min(s.rcs.loop_flow_kg_s) / m.cfg.loop_flow_kg_s,
    "total_flow_fraction": lambda s, m: s.rcs.total_flow_kg_s / m.cfg.total_rcs_flow_kg_s,
    "pressurizer_pressure_MPa": lambda s, m: _mpa(s.pressurizer.pressure_Pa),
    "pressurizer_level": lambda s, m: s.pressurizer.level_fraction,
    "steam_pressure_MPa": lambda s, m: _mpa(max(s.secondary.steam_pressure_Pa)),
    "sg_level_min": lambda s, m: min(s.secondary.level_fraction),
    "sg_level_max": lambda s, m: max(s.secondary.level_fraction),
    "electric_fraction": lambda s, m: s.secondary.electric_W / m.secondary.electric_100_W,
    "control_insertion": lambda s, m: m.control_insertion(s),
    "tripped": lambda s, m: float(s.tripped),
    "turbine_tripped": lambda s, m: float(s.secondary.turbine_tripped),
    "trip_cause": lambda s, m: s.trip_cause,
}
"""Named quantities a check (and the trend CSV) can read."""

TREND_COLUMNS = tuple(k for k in QUANTITIES if k != "trip_cause")


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class InitialConditions(_Model):
    """Where the scenario starts."""

    power_fraction: float = Field(gt=0.0, le=1.0)
    turbine_online: bool = True
    rod_control: Literal["auto", "manual"] = "auto"


class ScenarioEvent(_Model):
    """A command issued at ``time_s``."""

    time_s: float = Field(ge=0.0)
    command: str
    args: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.command not in COMMANDS:
            raise ValueError(
                f"unknown command {self.command!r}; known: {', '.join(sorted(COMMANDS))}"
            )
        self.build()
        return self

    def build(self) -> Command:
        """The command object.

        Raises:
            ValueError: If the arguments do not fit the command.
        """
        try:
            return COMMANDS[self.command](**self.args)
        except TypeError as exc:
            raise ValueError(f"{self.command}: {exc}") from exc


class ScenarioCheck(_Model):
    """One expected-trend check."""

    description: str = ""
    quantity: str
    op: Literal["<", ">", "near", "contains"]
    value: float | str
    tolerance: float = Field(default=0.0, ge=0.0)
    at_s: float | None = Field(default=None, ge=0.0)
    stat: Literal["max", "min"] | None = None
    from_s: float = Field(default=0.0, ge=0.0)
    to_s: float | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.quantity not in QUANTITIES:
            raise ValueError(f"unknown quantity {self.quantity!r}")
        if (self.at_s is None) == (self.stat is None):
            raise ValueError("a check needs either at_s or stat (max / min over a window)")
        text = self.op == "contains"
        if text != isinstance(self.value, str) or (text and self.stat is not None):
            raise ValueError("'contains' compares text at one time; the other ops compare numbers")
        return self


class PlantScenario(_Model):
    """A whole scenario file."""

    name: str
    description: str
    duration_s: float = Field(gt=0.0)
    record_interval_s: float = Field(default=1.0, gt=0.0)
    initial: InitialConditions
    events: tuple[ScenarioEvent, ...] = ()
    checks: tuple[ScenarioCheck, ...] = ()

    @model_validator(mode="after")
    def _check(self) -> Self:
        problems = [
            f"event at {e.time_s} s is after the end ({self.duration_s} s)"
            for e in self.events
            if e.time_s > self.duration_s
        ]
        for c in self.checks:
            t = c.at_s if c.at_s is not None else (c.to_s or self.duration_s)
            if t > self.duration_s or (c.to_s is not None and c.to_s < c.from_s):
                problems.append(f"check {c.quantity!r} looks outside 0 … {self.duration_s} s")
        if problems:
            raise ValueError("\n".join(problems))
        return self


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one check."""

    check: ScenarioCheck
    observed: float | str
    passed: bool


@dataclass(frozen=True)
class ScenarioResult:
    """Recorded trends, the event log and the check outcomes."""

    scenario: PlantScenario
    times_s: tuple[float, ...]
    trends: dict[str, tuple[float, ...]]
    trip_causes: tuple[str, ...]
    events: tuple[tuple[float, str], ...]
    checks: tuple[CheckResult, ...]
    final: PlantState

    @property
    def passed(self) -> bool:
        """All checks passed."""
        return all(c.passed for c in self.checks)


def scenario_dir() -> Path:
    """The bundled scenario folder."""
    return configs_dir() / "plant" / SCENARIO_DIR


def list_scenarios() -> list[tuple[str, str]]:
    """(file stem, scenario name) of the bundled scenarios, sorted by stem."""
    out = []
    for path in sorted(scenario_dir().glob("*.toml")):
        out.append((path.stem, load_scenario(path).name))
    return out


def load_scenario(name_or_path: str | Path) -> PlantScenario:
    """Load a bundled scenario by stem, or a TOML file by path.

    Raises:
        PlantConfigError: If it cannot be found, read or validated.
    """
    path = Path(name_or_path)
    if path.suffix != ".toml":
        path = scenario_dir() / f"{name_or_path}.toml"
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except OSError:
        known = ", ".join(p.stem for p in sorted(scenario_dir().glob("*.toml")))
        raise PlantConfigError(
            f"no plant scenario {str(name_or_path)!r}", problems=(f"bundled: {known}",)
        ) from None
    except tomllib.TOMLDecodeError as exc:
        raise PlantConfigError(f"Invalid TOML in {path}: {exc}") from exc
    return parse_scenario(data, source=str(path))


def parse_scenario(data: Mapping[str, Any], *, source: str | None = None) -> PlantScenario:
    """Validate a parsed scenario.

    Raises:
        PlantConfigError: With one problem per violation.
    """
    try:
        return PlantScenario.model_validate(data)
    except ValidationError as exc:
        problems = [
            f"{'.'.join(str(p) for p in e['loc']) or 'scenario'}: "
            f"{str(e['msg']).removeprefix('Value error, ')}"
            for e in exc.errors(include_url=False)
        ]
        origin = f" in {source}" if source else ""
        raise PlantConfigError(
            f"Invalid plant scenario{origin} ({len(problems)} problem(s))", problems=problems
        ) from exc


def _evaluate(
    check: ScenarioCheck, times: list[float], series: Mapping[str, list[float | str]]
) -> CheckResult:
    values = series[check.quantity]
    if check.at_s is not None:
        i = min(range(len(times)), key=lambda j: abs(times[j] - check.at_s))  # type: ignore[operator]
        observed: float | str = values[i]
    else:
        to = check.to_s if check.to_s is not None else times[-1]
        window = [
            float(v)
            for t, v in zip(times, values, strict=True)
            if check.from_s - _TIME_EPS_S <= t <= to + _TIME_EPS_S
        ]
        observed = max(window) if check.stat == "max" else min(window)
    if check.op == "contains":
        passed = str(check.value) in str(observed)
    else:
        x, ref = float(observed), float(check.value)
        if check.op == "<":
            passed = x < ref
        elif check.op == ">":
            passed = x > ref
        else:
            passed = abs(x - ref) <= check.tolerance
    return CheckResult(check, observed, passed)


def run_scenario(
    scenario: PlantScenario, cfg: PlantConfig, *, hot_rod: bool = False
) -> ScenarioResult:
    """Run a scenario headless (synchronously) and evaluate its checks.

    Raises:
        PlantError: If the model leaves its range.
    """
    runtime = PlantRuntime(
        cfg,
        hot_rod=hot_rod,
        power_fraction=scenario.initial.power_fraction,
        turbine_online=scenario.initial.turbine_online,
        rod_auto=scenario.initial.rod_control == "auto",
    )
    model = runtime.model
    events = scenario.events
    record = scenario.record_interval_s
    times: list[float] = []
    series: dict[str, list[float | str]] = {k: [] for k in QUANTITIES}

    def sample(s: PlantState) -> None:
        times.append(s.time_s)
        for key, fn in QUANTITIES.items():
            series[key].append(fn(s, model))

    sample(runtime.state)
    dt = runtime.dt_s
    n_steps = round(scenario.duration_s / dt)
    every = max(1, round(record / dt))
    by_step: dict[int, list[Command]] = {}
    for e in events:
        by_step.setdefault(round(e.time_s / dt), []).append(e.build())
    for k in range(n_steps):
        for cmd in by_step.get(k, ()):
            runtime.submit(cmd)
        state = runtime.run_for(dt)
        if (k + 1) % every == 0 or k + 1 == n_steps:
            sample(state)
    checks = tuple(_evaluate(c, times, series) for c in scenario.checks)
    return ScenarioResult(
        scenario=scenario,
        times_s=tuple(times),
        trends={k: tuple(float(v) for v in series[k]) for k in TREND_COLUMNS},
        trip_causes=tuple(str(v) for v in series["trip_cause"]),
        events=tuple(runtime.bus.events()),
        checks=checks,
        final=runtime.state,
    )


def write_scenario_result(result: ScenarioResult, out_dir: Path) -> list[Path]:
    """Write ``trends.csv``, ``events.csv`` and ``checks.csv`` (UTF-8, SI units, K).

    Raises:
        ExportError: If the folder or a file cannot be written.
    """
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        trends = out_dir / "trends.csv"
        with trends.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow([f"# {result.scenario.name}. {LABEL}"])
            w.writerow(["time_s", *TREND_COLUMNS, "trip_cause"])
            for j, t in enumerate(result.times_s):
                row = [result.trends[k][j] for k in TREND_COLUMNS]
                w.writerow([f"{t:.3f}", *(f"{v:.9g}" for v in row), result.trip_causes[j]])
        events = out_dir / "events.csv"
        with events.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["time_s", "event"])
            for t, text in result.events:
                w.writerow([f"{t:.3f}", text])
        checks = out_dir / "checks.csv"
        with checks.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["description", "quantity", "op", "value", "observed", "passed"])
            for c in result.checks:
                w.writerow(
                    [
                        c.check.description,
                        c.check.quantity,
                        c.check.op,
                        c.check.value,
                        c.observed,
                        "yes" if c.passed else "NO",
                    ]
                )
    except OSError as exc:
        raise ExportError(f"Cannot write scenario results to {out_dir}: {exc}") from exc
    return [trends, events, checks]
