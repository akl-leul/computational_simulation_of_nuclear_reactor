"""Plant control-room vocabulary for the GUI (M9, ADR-0001).

The operator console, annunciator, mimic and trends work with the plant's command objects,
alarm windows, state snapshots and trend samples. The GUI may not import ``radtherm.plant``,
so this module re-exports exactly those types.
"""

from __future__ import annotations

from radtherm.plant.annunciator import ALARMS, AlarmDef
from radtherm.plant.commands import (
    TIME_SCALES,
    AckAlarm,
    Command,
    LatchTurbine,
    MoveRodBank,
    Pause,
    ReactorTrip,
    ResetAlarm,
    ResetReactorTrip,
    Resume,
    SetLoadSetpoint,
    SetPressureControl,
    SetRodControl,
    SetTimeScale,
    StartRCP,
    StopRCP,
    TurbineTrip,
)
from radtherm.plant.runtime import TrendSample
from radtherm.plant.scenarios import LABEL as SCENARIO_LABEL
from radtherm.plant.scenarios import ScenarioResult
from radtherm.plant.state import AlarmWindow, PlantState

__all__ = [
    "ALARMS",
    "SCENARIO_LABEL",
    "TIME_SCALES",
    "AckAlarm",
    "AlarmDef",
    "AlarmWindow",
    "Command",
    "LatchTurbine",
    "MoveRodBank",
    "Pause",
    "PlantState",
    "ReactorTrip",
    "ResetAlarm",
    "ResetReactorTrip",
    "Resume",
    "ScenarioResult",
    "SetLoadSetpoint",
    "SetPressureControl",
    "SetRodControl",
    "SetTimeScale",
    "StartRCP",
    "StopRCP",
    "TrendSample",
    "TurbineTrip",
]
