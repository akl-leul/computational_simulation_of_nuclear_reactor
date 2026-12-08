"""Automatic control (PLAN §4.5): rods on the T_avg program, pressurizer pressure.

**Rods (auto).** T_ref = T_avg program at the turbine load (turbine input / full power; the
no-load value when the turbine is off line). With e = T_avg − T_ref, the control banks move at

    v = v_max · clip((|e| − deadband) / (e_full − deadband), 0, 1)

inward when e > 0. The control banks act as one position X = Σ insertions, inserted in the
reverse of their configuration order (the last bank first) with no overlap (simplified).

**Pressurizer pressure (auto).** Proportional heaters about the setpoint (the base power equals
the heat loss at the setpoint, zero a band above it, full a band below), spray proportional
between two pressures above the setpoint.

The SG level (feedwater PI) and the turbine load (governor) are in ``secondary``.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

from collections.abc import Sequence

from radtherm.plant.config import ControlConfig, PressurizerConfig

__all__ = [
    "distribute_control_insertion",
    "heater_power_W",
    "rod_speed_per_s",
    "spray_flow_kg_s",
    "total_control_insertion",
]


def _clip01(x: float) -> float:
    return min(max(x, 0.0), 1.0)


def rod_speed_per_s(error_K: float, ctl: ControlConfig, max_speed_per_s: float) -> float:
    """Signed speed of X (insertion per s): > 0 inserts. Zero inside the deadband."""
    span = ctl.rod_full_speed_error_K - ctl.rod_deadband_K
    v = max_speed_per_s * _clip01((abs(error_K) - ctl.rod_deadband_K) / span)
    return v if error_K > 0.0 else -v


def total_control_insertion(insertions: Sequence[float]) -> float:
    """X = Σ insertions of the control banks."""
    return float(sum(insertions))


def distribute_control_insertion(x: float, n_banks: int) -> tuple[float, ...]:
    """Bank insertions for a total X: the last bank goes in first, each fully before the next."""
    x = min(max(x, 0.0), float(n_banks))
    out = [0.0] * n_banks
    for j in range(n_banks):
        out[n_banks - 1 - j] = _clip01(x - j)
    return tuple(out)


def heater_power_W(
    pressure_Pa: float, setpoint_Pa: float, ctl: ControlConfig, pz: PressurizerConfig
) -> float:
    """Proportional heaters: the heat loss at the setpoint, full a band below, 0 a band above."""
    dev = (setpoint_Pa - pressure_Pa) / ctl.heater_band_Pa
    if dev >= 0.0:
        return pz.heat_loss_W + (pz.max_heater_W - pz.heat_loss_W) * _clip01(dev)
    return pz.heat_loss_W * _clip01(1.0 + dev)


def spray_flow_kg_s(
    pressure_Pa: float, setpoint_Pa: float, ctl: ControlConfig, pz: PressurizerConfig
) -> float:
    """Proportional spray between setpoint + start and setpoint + full."""
    frac = (pressure_Pa - setpoint_Pa - ctl.spray_start_Pa) / (
        ctl.spray_full_Pa - ctl.spray_start_Pa
    )
    return pz.max_spray_kg_s * _clip01(frac)
