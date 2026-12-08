"""Plant-model numerical verification PV2, PV3, PV4, PV5, PV7, PV8 (docs/plant/PLAN.md §6).

Numerical verification against analytic solutions and the v1 solver, not experimental validation.
"""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from radtherm.plant.commands import SetExternalReactivity
from radtherm.plant.config import PCM, load_plant_config
from radtherm.plant.decay_heat import decay_heat_step, fit_decay_groups, way_wigner
from radtherm.plant.hot_channel import BoundarySample, HotChannelAdapter
from radtherm.plant.kinetics import (
    equilibrium_precursors,
    inhour_omega_per_s,
    kinetics_step,
    one_group_solution,
    prompt_jump_ratio,
)
from radtherm.plant.model import PlantModel
from radtherm.solver.steady import SteadySolver

pytestmark = pytest.mark.plantverification

CFG = load_plant_config()
K = CFG.kinetics
BETA, LAMBDA, LAM1 = K.beta, K.generation_time_s, K.one_group_lambda_per_s
DT = CFG.runtime.time_step_s


@pytest.mark.parametrize("rho_dollars", [0.1, 0.3, 0.5])
def test_pv2_prompt_jump_one_group(rho_dollars: float) -> None:
    """After the prompt transient, n follows the prompt jump β/(β−ρ) on the stable period (<1 %)."""
    rho = rho_dollars * BETA
    n, c = 1.0, equilibrium_precursors(1.0, (BETA,), (LAM1,), LAMBDA)
    steps = 10
    for _ in range(steps):
        n, c = kinetics_step(n, c, rho, DT, (BETA,), (LAM1,), LAMBDA)
    t = steps * DT
    exact = float(one_group_solution(t, rho, BETA, LAM1, LAMBDA))
    omega = inhour_omega_per_s(rho, (BETA,), (LAM1,), LAMBDA)
    jump = prompt_jump_ratio(rho, BETA) * math.exp(omega * t)
    assert abs(n / exact - 1.0) < 0.01
    assert abs(n / jump - 1.0) < 0.01


@pytest.mark.parametrize("pcm", [100.0, 200.0])
def test_pv3_stable_period_matches_inhour(pcm: float) -> None:
    """Six groups: the asymptotic period from the simulation equals 1/ω of the inhour equation."""
    beta_i, lambda_i = K.active()
    rho = pcm * PCM
    n, c = 1.0, equilibrium_precursors(1.0, beta_i, lambda_i, LAMBDA)
    t1, t2 = 120.0, 240.0
    values: dict[float, float] = {}
    for i in range(1, round(t2 / DT) + 1):
        n, c = kinetics_step(n, c, rho, DT, beta_i, lambda_i, LAMBDA)
        for t in (t1, t2):
            if i == round(t / DT):
                values[t] = n
    period = (t2 - t1) / math.log(values[t2] / values[t1])
    expected = 1.0 / inhour_omega_per_s(rho, beta_i, lambda_i, LAMBDA)
    assert abs(period / expected - 1.0) < 0.02


@pytest.mark.slow
def test_pv4_one_hour_at_zero_reactivity_does_not_drift() -> None:
    model = PlantModel(CFG)
    s0 = model.initial_state()
    s = s0
    for _ in range(round(3600.0 / DT)):
        s = model.step(s, DT)
    assert s.time_s == pytest.approx(3600.0)
    assert abs(s.power_fraction - 1.0) < 1e-3
    assert abs(s.fuel_K - s0.fuel_K) < 1e-3 * s0.fuel_K


def test_pv5_decay_groups_follow_way_wigner_after_shutdown() -> None:
    """The integrated groups (n = 0 after an instant shutdown) vs Way–Wigner, 10 s – 1 h, < 1 %."""
    dh = CFG.decay_heat
    groups = fit_decay_groups(dh)
    d = groups.amplitudes.copy()
    checks = np.geomspace(10.0, 3600.0, 12)
    worst, t, i = 0.0, 0.0, 0
    while i < len(checks):
        d = decay_heat_step(d, 0.0, groups, DT)
        t += DT
        if t >= checks[i] - 1e-9:
            ref = float(way_wigner(t, dh.coefficient, dh.exponent))
            worst = max(worst, abs(float(d.sum()) / ref - 1.0))
            i += 1
    assert worst < 0.01


def test_pv7_time_step_refinement_is_first_order() -> None:
    """+100 pcm for 10 s at Δt = 40/20/10/5 ms: differences halve with Δt (order ≈ 1).

    Protection off: the high-flux trip would end the run at a step-dependent instant (a
    discontinuity, not the integrator's error). The trips are verified in PV9.
    """
    model = PlantModel(CFG, protection=False)
    out = []
    for dt in (0.04, 0.02, 0.01, 0.005):
        s = model.apply(model.initial_state(), SetExternalReactivity(100.0))
        for _ in range(round(10.0 / dt)):
            s = model.step(s, dt)
        out.append((s.power_fraction, s.fuel_K))
    for j in (0, 1):
        diffs = [abs(out[i][j] - out[i + 1][j]) for i in range(3)]
        for a, b in itertools.pairwise(diffs):
            assert 1.8 < a / b < 2.2


def test_pv8_hot_rod_steady_matches_standalone_v1() -> None:
    """The adapter's steady rod equals a standalone v1 run, and stays there at constant 100 %."""
    adapter = HotChannelAdapter(CFG)
    standalone = SteadySolver().solve(adapter.case)
    np.testing.assert_allclose(adapter.field.T_fuel_K, standalone.field.T_fuel_K, atol=0.1)
    np.testing.assert_allclose(adapter.field.T_bulk_K, standalone.field.T_bulk_K, atol=0.1)
    samples = [
        BoundarySample(t, 1.0, 1.0, CFG.cold_leg_temperature_K)
        for t in np.linspace(0.0, CFG.hot_channel.chunk_s, 51)
    ]
    status = adapter.advance(samples)
    assert not status.frozen
    assert status.peak_fuel_K == pytest.approx(float(np.max(standalone.field.T_fuel_K)), abs=0.1)
    assert status.outlet_K == pytest.approx(float(standalone.field.T_bulk_K[-1]), abs=0.1)
