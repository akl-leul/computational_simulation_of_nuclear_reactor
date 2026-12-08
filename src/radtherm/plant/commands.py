"""Operator and runtime commands (frozen dataclasses), queued and applied between physics steps.

Each command is either reversible (it has an inverse, for undo) or needs a confirmation in the
GUI (``needs_confirmation``). The plant model applies the plant commands; the runtime handles
the time-control ones (pause, step, time scale).

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import ClassVar

__all__ = [
    "COMMANDS",
    "TIME_SCALES",
    "AckAlarm",
    "Command",
    "LatchTurbine",
    "MoveRodBank",
    "Pause",
    "ReactorTrip",
    "ResetAlarm",
    "ResetReactorTrip",
    "Resume",
    "SetExternalReactivity",
    "SetFeedwater",
    "SetLoadSetpoint",
    "SetPressureControl",
    "SetPressurizerHeaters",
    "SetRodControl",
    "SetSpray",
    "SetTimeScale",
    "StartRCP",
    "Step",
    "StopRCP",
    "TurbineTrip",
]

TIME_SCALES: tuple[float, ...] = (1.0, 2.0, 5.0, 10.0, 60.0)
"""Allowed plant-time / wall-time ratios."""


@dataclass(frozen=True)
class Command:
    """Base class of all commands."""

    needs_confirmation: ClassVar[bool] = False

    def describe(self) -> str:
        """One line for the event log."""
        return type(self).__name__


@dataclass(frozen=True)
class MoveRodBank(Command):
    """Drive a rod bank toward ``target_insertion`` (0 out … 1 in) at its normal speed."""

    bank: str
    target_insertion: float

    def describe(self) -> str:  # noqa: D102
        return f"rod bank {self.bank} → {self.target_insertion:.3f} inserted"


@dataclass(frozen=True)
class SetExternalReactivity(Command):
    """Set the external reactivity ρ_ext (pcm); used by scenarios and the verification tests."""

    pcm: float

    def describe(self) -> str:  # noqa: D102
        return f"external reactivity {self.pcm:+.1f} pcm"


@dataclass(frozen=True)
class ReactorTrip(Command):
    """Manual reactor trip: every bank drops fully in over the rod-drop time."""

    reason: str = "manual trip"
    needs_confirmation: ClassVar[bool] = True

    def describe(self) -> str:  # noqa: D102
        return f"reactor trip ({self.reason})"


@dataclass(frozen=True)
class StartRCP(Command):
    """Start reactor coolant pump ``loop`` (1-based); its speed ramps up over the start time."""

    loop: int

    def describe(self) -> str:  # noqa: D102
        return f"RCP {self.loop} start"


@dataclass(frozen=True)
class StopRCP(Command):
    """Stop reactor coolant pump ``loop`` (1-based); its loop flow coasts down."""

    loop: int
    needs_confirmation: ClassVar[bool] = True

    def describe(self) -> str:  # noqa: D102
        return f"RCP {self.loop} stop"


@dataclass(frozen=True)
class SetLoadSetpoint(Command):
    """Turbine load setpoint as a fraction of full electric power (0 … 1)."""

    fraction: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.fraction <= 1.0:
            raise ValueError("load setpoint must be within 0 … 1")

    def describe(self) -> str:  # noqa: D102
        return f"load setpoint {100.0 * self.fraction:.1f} %"


@dataclass(frozen=True)
class SetPressurizerHeaters(Command):
    """Pressurizer heater power (W), limited to the installed power."""

    power_W: float

    def describe(self) -> str:  # noqa: D102
        return f"pressurizer heaters {self.power_W / 1e3:.0f} kW"


@dataclass(frozen=True)
class SetSpray(Command):
    """Pressurizer spray flow (kg/s), limited to the spray capacity."""

    flow_kg_s: float

    def describe(self) -> str:  # noqa: D102
        return f"pressurizer spray {self.flow_kg_s:.1f} kg/s"


@dataclass(frozen=True)
class SetFeedwater(Command):
    """Feedwater of SG ``sg`` (1-based): automatic level control, or a manual flow."""

    sg: int
    auto: bool
    flow_kg_s: float = 0.0

    def describe(self) -> str:  # noqa: D102
        mode = "auto" if self.auto else f"manual {self.flow_kg_s:.0f} kg/s"
        return f"feedwater SG {self.sg} {mode}"


@dataclass(frozen=True)
class TurbineTrip(Command):
    """Trip the turbine: stop valves close, the generator breaker opens."""

    reason: str = "manual turbine trip"
    needs_confirmation: ClassVar[bool] = True

    def describe(self) -> str:  # noqa: D102
        return f"turbine trip ({self.reason})"


@dataclass(frozen=True)
class LatchTurbine(Command):
    """Reset the turbine trip and synchronise the generator (simplified: at once)."""

    def describe(self) -> str:  # noqa: D102
        return "turbine latched and synchronised"


@dataclass(frozen=True)
class SetRodControl(Command):
    """Rod control mode: automatic on the T_avg program, or manual bank moves."""

    auto: bool

    def describe(self) -> str:  # noqa: D102
        return f"rod control {'auto' if self.auto else 'manual'}"


@dataclass(frozen=True)
class SetPressureControl(Command):
    """Pressurizer pressure control: automatic heaters/spray, or manual."""

    auto: bool

    def describe(self) -> str:  # noqa: D102
        return f"pressurizer pressure control {'auto' if self.auto else 'manual'}"


@dataclass(frozen=True)
class AckAlarm(Command):
    """Acknowledge one annunciator window (``None``: all)."""

    alarm_id: str | None = None

    def describe(self) -> str:  # noqa: D102
        return f"acknowledge {self.alarm_id or 'all alarms'}"


@dataclass(frozen=True)
class ResetAlarm(Command):
    """Reset cleared annunciator windows (``None``: all)."""

    alarm_id: str | None = None

    def describe(self) -> str:  # noqa: D102
        return f"reset {self.alarm_id or 'all alarms'}"


@dataclass(frozen=True)
class ResetReactorTrip(Command):
    """Reset the reactor trip (only when no trip signal is present); the rods stay in."""

    needs_confirmation: ClassVar[bool] = True

    def describe(self) -> str:  # noqa: D102
        return "reactor trip reset"


@dataclass(frozen=True)
class SetTimeScale(Command):
    """Plant time per wall time (one of :data:`TIME_SCALES`)."""

    scale: float

    def __post_init__(self) -> None:
        if self.scale not in TIME_SCALES:
            raise ValueError(f"time scale must be one of {TIME_SCALES}")


@dataclass(frozen=True)
class Pause(Command):
    """Stop advancing plant time."""


@dataclass(frozen=True)
class Resume(Command):
    """Continue advancing plant time."""


@dataclass(frozen=True)
class Step(Command):
    """While paused: advance ``steps`` physics steps."""

    steps: int = 1

    def __post_init__(self) -> None:
        if self.steps < 1:
            raise ValueError("steps must be ≥ 1")


COMMANDS: dict[str, type[Command]] = {
    c.__name__: c
    for c in (
        MoveRodBank,
        SetExternalReactivity,
        ReactorTrip,
        StartRCP,
        StopRCP,
        SetLoadSetpoint,
        SetPressurizerHeaters,
        SetSpray,
        SetFeedwater,
        TurbineTrip,
        LatchTurbine,
        SetRodControl,
        SetPressureControl,
        AckAlarm,
        ResetAlarm,
        ResetReactorTrip,
    )
}
"""Plant commands by class name (the scenario files refer to them by name)."""
