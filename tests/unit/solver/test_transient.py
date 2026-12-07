import logging
import time

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.solver.steady import solve_steady
from radtherm.solver.transient import TransientProgress, TransientSolver, solve_transient
from radtherm.utils.exceptions import PhysicsRangeError
from tests.steady_case import LinearProvider, modified

SHORT = {"numerics.end_time_s": 20.0, "numerics.n_axial": 20, "numerics.n_radial_fuel": 10}


def _steady_at(**changes: object) -> np.ndarray:
    return solve_steady(modified(**{**SHORT, **changes})).field.T_fuel_K


def test_power_step_direction_and_final_state() -> None:
    case = modified(
        **{**SHORT, "numerics.end_time_s": 80.0},
        scenario={"kind": "power_step", "time_s": 1.0, "power_factor": 1.1},
    )
    res = solve_transient(case)
    centre_max = res.T_fuel_K[:, :, 0].max(axis=1)
    after = centre_max[res.times_s >= 1.0]
    assert np.all(np.diff(after) >= -1e-9)
    target = _steady_at(
        **{"operating.linear_heat_rate_avg_W_m": 17.8e3 * 1.1, "numerics.end_time_s": 80.0}
    )
    assert np.max(np.abs(res.T_fuel_K[-1] - target)) < 0.1
    assert res.power_W[-1] == pytest.approx(1.1 * 65148.0)


def test_flow_step_raises_outlet() -> None:
    case = modified(**SHORT, scenario={"kind": "mass_flow_step", "time_s": 1.0, "flow_factor": 0.8})
    res = solve_transient(case)
    assert res.T_bulk_K[-1, -1] > res.T_bulk_K[0, -1] + 5.0
    assert res.mass_flow_kg_s[-1] == pytest.approx(0.24)
    assert res.n_factorizations == 2


def test_inlet_step_reaches_outlet_after_transit() -> None:
    case = modified(
        **SHORT,
        scenario={
            "kind": "inlet_temperature_step",
            "time_s": 1.0,
            "new_inlet_temperature_K": 575.15,
        },
    )
    res = solve_transient(case)
    t_out = res.T_bulk_K[:, -1]
    assert t_out[-1] == pytest.approx(t_out[0] + 10.0, abs=0.05)
    assert res.inlet_temperature_K[-1] == 575.15


def test_ramp_and_lu_reuse() -> None:
    case = modified(
        **SHORT,
        scenario={
            "kind": "power_ramp",
            "start_time_s": 2.0,
            "end_time_s": 6.0,
            "final_power_factor": 0.5,
        },
    )
    res = solve_transient(case)
    assert res.n_factorizations == 1
    assert res.power_W[-1] == pytest.approx(0.5 * 65148.0)
    assert res.summary.energy_balance_rel_error < 1e-10


def test_progress_and_cancel() -> None:
    case = modified(**SHORT)
    seen: list[TransientProgress] = []
    res = TransientSolver().solve(case, progress=seen.append)
    assert len(seen) == res.n_steps == 200
    assert seen[-1].fraction == 1.0 and res.completed
    calls = {"n": 0}

    def cancel() -> bool:
        calls["n"] += 1
        return calls["n"] >= 15

    part = TransientSolver().solve(case, cancel=cancel)
    assert not part.completed
    assert part.n_steps == 15
    assert part.times_s[-1] == pytest.approx(1.5)
    assert part.T_fuel_K.shape[0] == part.n_times


def test_cancel_on_last_step_counts_as_completed() -> None:
    case = modified(**{**SHORT, "numerics.end_time_s": 0.3})
    res = TransientSolver().solve(case, cancel=lambda: True)
    assert res.n_steps == 1 and not res.completed
    calls = {"n": 0}

    def cancel_second() -> bool:
        calls["n"] += 1
        return calls["n"] >= 2

    res2 = TransientSolver().solve(
        modified(**{**SHORT, "numerics.end_time_s": 0.2}), cancel=cancel_second
    )
    assert res2.n_steps == 2 and res2.completed


def test_output_interval() -> None:
    res = solve_transient(modified(**SHORT, **{"numerics.output_interval_s": 2.5}))
    assert res.times_s.tolist() == pytest.approx([0.0, 2.5, 5, 7.5, 10, 12.5, 15, 17.5, 20])


def test_saturation_during_transient() -> None:
    # Nominal steady state is subcooled (T_out ≈ 612.7 K with this provider); the +20 % power
    # step then drives the coolant past T_sat = 617.94 K during the time loop.
    case = modified(**SHORT, scenario={"kind": "power_step", "time_s": 1.0, "power_factor": 1.2})
    provider = LinearProvider(cp_scale=0.8)
    assert solve_steady(modified(**SHORT), provider).summary.outlet_temperature_K < 617.0
    with pytest.raises(PhysicsRangeError, match=r"saturation .* at t = "):
        TransientSolver(provider).solve(case)


def test_zero_power_transient() -> None:
    res = solve_transient(modified(**SHORT, **{"operating.linear_heat_rate_avg_W_m": 0.0}))
    assert np.max(res.energy_balance_rel_error) == 0.0
    assert np.max(np.abs(res.T_fuel_K - res.case.operating.inlet_temperature_K)) < 1e-9


def test_nonlinear_provider_transient() -> None:
    case = modified(**SHORT, scenario={"kind": "power_step", "time_s": 1.0, "power_factor": 1.1})
    res = solve_transient(case, LinearProvider())
    assert res.summary.energy_balance_rel_error < 1e-8
    assert res.n_factorizations > 2


def test_initial_state_mismatch() -> None:
    other = solve_steady(modified(**{"numerics.n_axial": 10}))
    with pytest.raises(PhysicsRangeError, match="initial_state"):
        solve_transient(modified(**SHORT), initial_state=other.field)


def test_fallback_and_logging(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "CoolProp", None)
    monkeypatch.setitem(sys.modules, "CoolProp.CoolProp", None)
    case = modified(**{**SHORT, "numerics.end_time_s": 1.0, "materials.coolant.model": "coolprop"})
    with caplog.at_level(logging.INFO, logger="radtherm"):
        res = solve_transient(case)
    assert any("CoolProp requested" in w for w in res.summary.warnings)
    assert any("subcooled boiling" in w for w in res.summary.warnings)
    assert any("transient finished" in r.getMessage() for r in caplog.records)


def test_transient_runtime() -> None:
    case = load_preset("pwr_reference").replace(
        scenario={"kind": "power_step", "time_s": 10.0, "power_factor": 1.1}
    )
    t0 = time.perf_counter()
    res = solve_transient(case)
    elapsed = time.perf_counter() - t0
    assert res.n_steps == 1000
    assert elapsed < 30.0
