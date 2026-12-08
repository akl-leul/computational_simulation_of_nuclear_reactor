"""ADR-0002: the ``tabulated`` scenario kind (validation, interpolation, equivalence)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from radtherm.config import RadthermCase, Tabulated
from radtherm.config.loader import load_preset
from radtherm.physics.boundary_conditions import inlet_temperature_K, mass_flow_factor
from radtherm.physics.heat_generation import power_factor
from radtherm.solver.transient import TransientSolver
from radtherm.utils.exceptions import ConfigError

EQUIVALENCE_TOL_K = 1e-10
END_S = 2.0


def _case(scenario: dict[str, Any]) -> RadthermCase:
    base = load_preset("pwr_reference")
    numerics = base.numerics.model_dump() | {
        "n_axial": 8,
        "n_radial_fuel": 6,
        "n_radial_clad": 3,
        "time_step_s": 0.1,
        "end_time_s": END_S,
    }
    return base.replace(numerics=numerics, scenario=scenario)


def _table(**cols: Any) -> dict[str, Any]:
    return {"kind": "tabulated", **cols}


def test_interpolation_and_hold() -> None:
    sc = Tabulated(
        times_s=(0.0, 1.0, 3.0),
        power_factor=(1.0, 0.5, 0.1),
        flow_factor=(1.0, 1.0, 0.4),
        inlet_temperature_K=(565.0, 560.0, 560.0),
    )
    assert power_factor(0.5, sc) == pytest.approx(0.75)
    np.testing.assert_allclose(power_factor([2.0, 10.0], sc), [0.3, 0.1])
    assert mass_flow_factor(2.0, sc) == pytest.approx(0.7)
    assert mass_flow_factor(99.0, sc) == pytest.approx(0.4)
    case = _case(
        _table(
            times_s=[0.0, 1.0],
            power_factor=[1.0, 1.0],
            flow_factor=[1.0, 1.0],
            inlet_temperature_K=[565.15, 560.15],
        )
    )
    assert inlet_temperature_K(0.5, case) == pytest.approx(562.65)
    no_tin = _case(_table(times_s=[0.0, 1.0], power_factor=[1.0, 1.0], flow_factor=[1.0, 1.0]))
    assert inlet_temperature_K(0.5, no_tin) == no_tin.operating.inlet_temperature_K
    assert sc.event_times_s() == (1.0,)
    assert sc.max_power_factor() == 1.0 and sc.min_flow_factor() == 0.4
    assert sc.inlet_temperatures_K() == (565.0, 560.0, 560.0)
    assert sc.operating_points()[2] == (0.1, 0.4, 560.0)


@pytest.mark.parametrize(
    ("cols", "message"),
    [
        ({"times_s": [0.5, 1.0], "power_factor": [1, 1], "flow_factor": [1, 1]}, "start at 0"),
        ({"times_s": [0.0, 0.0], "power_factor": [1, 1], "flow_factor": [1, 1]}, "increasing"),
        ({"times_s": [0.0, 1.0], "power_factor": [1, 1, 1], "flow_factor": [1, 1]}, "3 values"),
        ({"times_s": [0.0, 1.0], "power_factor": [-1, 1], "flow_factor": [1, 1]}, "≥ 0"),
        ({"times_s": [0.0, 1.0], "power_factor": [1, 1], "flow_factor": [1, 0]}, "zero flow"),
        (
            {
                "times_s": [0.0, 1.0],
                "power_factor": [1, 1],
                "flow_factor": [1, 1],
                "inlet_temperature_K": [565.0, 100.0],
            },
            "exceed",
        ),
        ({"times_s": [0.0], "power_factor": [1], "flow_factor": [1]}, "at least 2"),
    ],
)
def test_bad_tables_are_rejected(cols: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        Tabulated(**cols)


def test_outlet_estimate_uses_breakpoints_not_the_worst_combination() -> None:
    # coast-down: flow falls to 30 % while power has already fallen to 10 %
    table = _table(times_s=[0.0, 1.0], power_factor=[1.0, 0.1], flow_factor=[1.0, 0.3])
    case = _case(table)
    op = case.operating
    q = op.linear_heat_rate_avg_W_m * case.geometry.heated_length_m
    cp = case.materials.coolant.specific_heat_J_kgK
    expected = op.inlet_temperature_K + q / (op.mass_flow_kg_s * cp)
    assert case.estimated_max_outlet_temperature_K() == pytest.approx(expected)
    # the step kinds keep the conservative combination
    step = _case({"kind": "mass_flow_step", "time_s": 1.0, "flow_factor": 0.8})
    assert step.scenario.operating_points() is None
    assert step.estimated_max_outlet_temperature_K() == pytest.approx(
        op.inlet_temperature_K + q / (0.8 * op.mass_flow_kg_s * cp)
    )


def test_table_events_after_the_end_are_rejected() -> None:
    with pytest.raises(ConfigError, match="not before numerics.end_time_s"):
        _case(
            _table(
                times_s=[0.0, END_S + 1.0, END_S + 2.0],
                power_factor=[1, 1, 1],
                flow_factor=[1, 1, 1],
            )
        )


@pytest.mark.parametrize(
    ("reference", "table"),
    [
        (
            {
                "kind": "power_ramp",
                "start_time_s": 0.5,
                "end_time_s": 1.5,
                "final_power_factor": 0.6,
            },
            _table(
                times_s=[0.0, 0.5, 1.5, END_S],
                power_factor=[1, 1, 0.6, 0.6],
                flow_factor=[1, 1, 1, 1],
            ),
        ),
        (
            {"kind": "power_step", "time_s": 0.0, "power_factor": 0.7},
            _table(times_s=[0.0, END_S], power_factor=[0.7, 0.7], flow_factor=[1, 1]),
        ),
        (
            {"kind": "mass_flow_step", "time_s": 0.0, "flow_factor": 0.8},
            _table(times_s=[0.0, END_S], power_factor=[1, 1], flow_factor=[0.8, 0.8]),
        ),
        (
            {"kind": "inlet_temperature_step", "time_s": 0.0, "new_inlet_temperature_K": 560.0},
            _table(
                times_s=[0.0, END_S],
                power_factor=[1, 1],
                flow_factor=[1, 1],
                inlet_temperature_K=[560.0, 560.0],
            ),
        ),
    ],
    ids=["power_ramp", "power_step", "mass_flow_step", "inlet_temperature_step"],
)
def test_tabulated_reproduces_the_step_and_ramp_kinds(
    reference: dict[str, Any], table: dict[str, Any]
) -> None:
    solver = TransientSolver()
    ref = solver.solve(_case(reference))
    tab = solver.solve(_case(table))
    np.testing.assert_array_equal(ref.times_s, tab.times_s)
    for a, b in (
        (ref.T_fuel_K, tab.T_fuel_K),
        (ref.T_clad_K, tab.T_clad_K),
        (ref.T_bulk_K, tab.T_bulk_K),
    ):
        assert float(np.max(np.abs(a - b))) < EQUIVALENCE_TOL_K


def test_tabulated_case_round_trips_through_toml(tmp_path: Any) -> None:
    from radtherm.config.loader import load_case, save_case

    case = _case(
        _table(
            times_s=[0.0, 1.0],
            power_factor=[1.0, 0.9],
            flow_factor=[1.0, 0.95],
            inlet_temperature_K=[565.15, 564.0],
        )
    )
    path = save_case(case, tmp_path / "tab.toml")
    assert load_case(path) == case
